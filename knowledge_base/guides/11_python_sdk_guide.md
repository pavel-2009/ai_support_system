# Руководство по Python SDK (`cloudpulse-sdk`)

Официальный пакет `cloudpulse-sdk` инкапсулирует авторизацию через `Authorization: Bearer`, локальный кольцевой буфер, автоматическую пакетную отправку на `/v2/events/batch` и `/v2/metrics/ingest`, обработку `Retry-After` при `429`/`503` и верификацию входящих вебхуков. Библиотека предоставляет синхронный `CloudPulseClient` и асинхронный `AsyncCloudPulseClient` с идентичной конфигурацией.

## Требования, установка и базовая инициализация

Для работы SDK требуется **Python 3.10+** и версия пакета не ниже `2.4.0`:

```bash
pip install "cloudpulse-sdk>=2.4.0"
```

При создании клиента укажите API-ключ (`cp_live_...` для production или `cp_test_...` для sandbox-тестирования) и целевой региональный эндпоинт:

```python
import os
from cloudpulse import CloudPulseClient, AsyncCloudPulseClient

# Синхронный клиент (us-east по умолчанию)
sync_client = CloudPulseClient(
    api_key=os.environ["CLOUDPULSE_API_KEY"],
    base_url="https://api.cloudpulse.io",
)

# Асинхронный клиент для EU Data Residency (только тариф Scale)
async_client = AsyncCloudPulseClient(
    api_key=os.environ["CLOUDPULSE_API_KEY"],
    base_url="https://eu-central.api.cloudpulse.io",
)
```

Учитывайте два критических правила конфигурации:

1. Региональный эндпоинт `https://eu-central.api.cloudpulse.io` (`eu-central`) доступен только на тарифе `Scale`. Попытка использовать его с воркспейсом на тарифе `Starter` или `Growth` приведёт к ошибке HTTP `403` `ERR_REGION_NOT_ALLOWED`. Для тарифов `Starter` и `Growth` всегда используйте базовый URL `https://api.cloudpulse.io` (`us-east`).
2. Никогда не передавайте секрет вебхука `whsec_<40_hex>` в параметр `api_key`: при отправке такого заголовка `Authorization: Bearer` сервер вернёт HTTP `401` `ERR_AUTH_WRONG_TOKEN_TYPE`. Точно так же не используйте для отправки событий или чтения ключей management-ключ `cp_mgmt_` там, где требуется обычный ключ приёма: для продакшн-потока предназначен только `cp_live_`, а для отладки в песочнице — `cp_test_` с ограничением `50 RPS`, суточной квотой `100,000` событий (`ERR_SANDBOX_DAILY_CAP`) и сроком хранения `7 days`. Для проверки подписи используйте отдельный хелпер `verify_webhook_signature`.

Отдельное преимущество sandbox-ключа `cp_test_` при разработке на Python заключается в том, что его трафик не списывает оплачиваемую месячную квоту воркспейса и не запускает производственные уведомления или live-вебхуки. В локальных интеграционных тестах достаточно подменить переменную окружения на `cp_test_`, не меняя код инициализации клиента.

## Отправка событий, метрик и параметры батчинга

Чтобы не расходовать лимит RPS одиночными вызовами `POST /v2/events`, клиент по умолчанию накапливает события в локальной очереди и сбрасывает их через `POST /v2/events/batch`. Поведение очереди управляется тремя параметрами конструктора:

| Параметр | Назначение | Рекомендация для `Starter` / `Growth` / `Scale` |
|---|---|---|
| `batch_size` | Максимум событий в одном HTTP-запросе | `100` (`Starter`), `500` (`Growth`), `1000` (`Scale`) |
| `flush_interval_ms` | Максимальная задержка удержания неполного батча | `1000`–`5000` мс для веба, `250`–`500` мс для низкой задержки |
| `max_queue_size` | Ёмкость локального кольцевого буфера в памяти | Например, `10000`–`50000` с учётом доступной RAM |

При формировании событий и метрик следите за ограничениями схемы API v2:

- Максимальный размер одного события — `64 KB` (`Starter`), `256 KB` (`Growth`), `1 MB` (`Scale`), а всего батча — `512 KB`, `4 MB` и `10 MB` соответственно (`413 ERR_PAYLOAD_TOO_LARGE`).
- Глубина вложенности JSON-объекта `properties` не должна превышать `16` уровней (`422 ERR_SCHEMA_VALIDATION_FAILED`).
- Значение `timestamp` должно находиться в интервале от `-72h` в прошлое до `+15m` в будущее (`422 ERR_TIMESTAMP_OUT_OF_RANGE`).

```python
from datetime import datetime, timezone
from cloudpulse import CloudPulseClient

client = CloudPulseClient(
    api_key="cp_live_example_replace_me",
    batch_size=500,
    flush_interval_ms=2000,
    max_queue_size=20000,
)

client.track(
    event="invoice.paid",
    distinct_id="acct_4815",
    timestamp=datetime.now(timezone.utc),
    properties={"plan": "Growth", "amount_usd": 249, "currency": "USD"},
)

client.ingest_metrics([
    {
        "name": "checkout.latency_ms",
        "value": 142.5,
        "tags": {"region": "us-east", "status": "ok"},
        "timestamp": datetime.now(timezone.utc),
    }
])
```

При отправке метрик помните о лимитах активных временных рядов: `50` на `Starter` (`ERR_METRIC_CARDINALITY_LIMIT`), `500` на `Growth` (расширение до `2,000` пакетами по `100` за `$15/мес`) и `5,000` на `Scale` (до `50,000` по `$10/мес` за `100` рядов). Не передавайте в `tags` высококардинальные значения вроде UUID запроса.

## Жизненный цикл клиента: явный flush() и close()

Поскольку `CloudPulseClient` использует фоновый поток-отправщик, а `AsyncCloudPulseClient` — асинхронную фоновую задачу `asyncio`, завершение процесса без сброса буфера приводит к потере накопленных событий.

1. Вызывайте `client.flush()` (или `await async_client.flush()`), когда требуется гарантировать доставку до продолжения выполнения — например, в конце CLI-скрипта, cron-задачи или перед возвратом ответа из критичного обработчика. Метод блокируется до отправки всех буферизованных пакетов или истечения таймаута.
2. Вызывайте `client.close()` (`await async_client.close()`) при остановке приложения. Внутри `close()` автоматически выполняется финальный `flush()`, корректно завершаются фоновые воркеры и закрывается пул HTTP-соединений.
3. Оба клиента поддерживают менеджеры контекста `with CloudPulseClient(...) as client:` и `async with AsyncCloudPulseClient(...) as client:`, что удобно для короткоживущих скриптов.

При получении `429 ERR_RATE_LIMIT_RPS` или `503 ERR_INGEST_QUEUE_BACKPRESSURE` SDK автоматически повторяет запрос с экспоненциальным backoff, jitter и соблюдением `Retry-After`, передавая `Idempotency-Key` (хранится на сервере `24h`). Ошибки конфигурации или квот (`ERR_QUOTA_HARD_LIMIT_EXCEEDED`, `ERR_QUOTA_SPENDING_CAP_REACHED`, `ERR_BILLING_PAYMENT_PAST_DUE`, `ERR_AUTH_KEY_REVOKED`) не ретраятся бесконечно и пробрасываются в обработчик ошибок клиента.

Чтобы не терять диагностическую информацию при асинхронной фоновой отправке, передавайте в конструктор собственный коллбэк `on_error` и настраивайте обработку частичных отказов:

- при ответе `207 Multi-Status` валидные события из батча записываются, а проблемные элементы возвращаются в массиве `errors[]` с указанием индекса и кода (`ERR_SCHEMA_VALIDATION_FAILED`, `ERR_TIMESTAMP_OUT_OF_RANGE`);
- при исчерпании `max_queue_size` во время длительной сетевой деградации (например, при перегрузке очереди с `503 ERR_INGEST_QUEUE_BACKPRESSURE`) новые события вытесняются по политике кольцевого буфера, а коллбэк фиксирует счётчик потерь в локальных метриках;
- при плановой ротации ключа с `grace_period_hours` (`24` на `Starter`, `72` на `Growth`, `168` на `Scale`) перезапустите сервисы с новым ключом до истечения льготного периода, чтобы не получить массовые отказы `401 ERR_AUTH_KEY_REVOKED`.

## Проверка подписи входящих вебхуков через verify_webhook_signature

Каждый исходящий вебхук CloudPulse подписывается алгоритмом `HMAC-SHA256` по формуле `HMAC-SHA256(whsec, "{timestamp}.{raw_body}")`. В заголовках запроса передаются:

- `X-CloudPulse-Signature-256` — подпись вида `v1=<hex>` (а во время 12-часового окна ротации секрета через `/v2/webhooks/{endpoint_id}/rotate-secret` — пара `v1=<new_hex>,v0=<old_hex>`);
- `X-CloudPulse-Timestamp` — Unix timestamp в секундах;
- `X-CloudPulse-Event-Id` — `evt_<ulid>` (постоянен на всех ретраях);
- `X-CloudPulse-Delivery-Id` — `del_<ulid>` (уникален для каждой попытки).

Функция `verify_webhook_signature` принимает **сырые байты** HTTP-тела (`bytes`) и проверяет как криптографическую подпись, так и допустимое отклонение времени `|now - ts| <= 300s`:

```python
from cloudpulse.webhooks import verify_webhook_signature, WebhookVerificationError

def handle_raw_webhook(raw_body: bytes, headers: dict[str, str], webhook_secret: str) -> None:
    try:
        verify_webhook_signature(
            payload=raw_body,
            signature_header=headers["X-CloudPulse-Signature-256"],
            timestamp_header=headers["X-CloudPulse-Timestamp"],
            secret=webhook_secret,  # whsec_<40_hex>
            tolerance_seconds=300,
        )
    except WebhookVerificationError as exc:
        # Ошибка может означать ERR_WEBHOOK_SIGNATURE_MISMATCH или ERR_WEBHOOK_TIMESTAMP_SKEW
        raise ValueError(f"Webhook rejected: {exc.code}") from exc
```

Критически важно передавать в `payload` именно исходный `raw_body`, а не результат `json.dumps(parsed_body)`: повторная сериализация меняет порядок ключей или пробелы и вызывает `ERR_WEBHOOK_SIGNATURE_MISMATCH`. Если разница времени превышает `300s`, функция отклоняет запрос с `ERR_WEBHOOK_TIMESTAMP_SKEW` (защита от replay-атак).

Обратите внимание на два важных эксплуатационных сценария:

1. **Двойная подпись при ротации секрета.** После вызова `/v2/webhooks/{endpoint_id}/rotate-secret` в течение 12-часового переходного окна заголовок `X-CloudPulse-Signature-256` содержит две подписи через запятую (`v1=<new_hex>,v0=<old_hex>`). Функция `verify_webhook_signature` проверяет оба тега в константном времени, позволяя обновить переменную окружения на сервере без простоя.
2. **Контроль системного времени.** В инциденте `INC-2026-012` рассинхронизация часов на `+340s` вызвала ложные ошибки `ERR_WEBHOOK_TIMESTAMP_SKEW` и накопление доставок в DLQ. Убедитесь, что на хостах с вашим Python-бэкендом включена синхронизация времени, чтобы локальные часы не расходились с эталонным UTC-временем.

## Интеграция с FastAPI: lifespan и приёмник вебхуков

В FastAPI рекомендуется создавать один экземпляр `AsyncCloudPulseClient` на процесс внутри обработчика `lifespan` и сохранять его в `app.state`. Такой подход переиспользует HTTP/2/keep-alive соединения и гарантирует выполнение `flush()` и `close()` при перезапуске воркера Uvicorn.

```python
import json
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, HTTPException, Request, BackgroundTasks
from cloudpulse import AsyncCloudPulseClient
from cloudpulse.webhooks import verify_webhook_signature, WebhookVerificationError

@asynccontextmanager
async def lifespan(app: FastAPI):
    client = AsyncCloudPulseClient(
        api_key=os.environ["CLOUDPULSE_API_KEY"],
        batch_size=500,
        flush_interval_ms=2000,
        max_queue_size=30000,
    )
    app.state.cloudpulse = client
    try:
        yield
    finally:
        await client.flush()
        await client.close()

app = FastAPI(lifespan=lifespan)

@app.post("/orders")
async def create_order(request: Request):
    request.app.state.cloudpulse.track(
        event="order.created",
        distinct_id="usr_9021",
        properties={"source": "checkout_api"},
    )
    return {"status": "accepted"}

@app.post("/webhooks/cloudpulse")
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_cloudpulse_signature_256: str = Header(...),
    x_cloudpulse_timestamp: str = Header(...),
    x_cloudpulse_event_id: str = Header(...),
):
    raw_body = await request.body()
    try:
        verify_webhook_signature(
            payload=raw_body,
            signature_header=x_cloudpulse_signature_256,
            timestamp_header=x_cloudpulse_timestamp,
            secret=os.environ["CLOUDPULSE_WEBHOOK_SECRET"],
        )
    except WebhookVerificationError as exc:
        raise HTTPException(status_code=401, detail=exc.code) from exc

    event_data = json.loads(raw_body)
    # Долгую обработку переносим в фон, чтобы уложиться в таймаут (5s/10s/15s)
    background_tasks.add_task(process_event_idempotently, x_cloudpulse_event_id, event_data)
    return {"received": True, "event_id": x_cloudpulse_event_id}
```

Всегда возвращайте HTTP `200`/`202` максимально быстро: таймаут ожидания вебхука составляет `5s` на `Starter`, `10s` на `Growth` и `15s` на `Scale`, а ответ `410 Gone` мгновенно переведёт эндпоинт в `auto_disabled` (`ERR_WEBHOOK_GONE_410`). Кроме того, настройте веб-сервер и обратный прокси так, чтобы эндпоинт приёма не отдавал HTTP-редиректы (`301`/`302`/`307`/`308`): CloudPulse не переходит по перенаправлениям и фиксирует ошибку `ERR_WEBHOOK_REDIRECT_NOT_FOLLOWED`. Используйте `X-CloudPulse-Event-Id` в качестве ключа идемпотентности (например, в таблице обработанных событий базы данных) для дедупликации повторных доставок, а `X-CloudPulse-Delivery-Id` сохраняйте только для трассировки конкретной сетевой попытки.

## Интеграция с Celery-воркерами и многопроцессной моделью

Воркеры Celery по умолчанию работают в режиме `prefork`: родительский процесс порождает дочерние через `fork()`. Инициализировать `CloudPulseClient` на уровне модуля до форка небезопасно — фоновые потоки отправки и сетевые сокеты не наследуются корректно дочерними процессами, из-за чего очередь перестаёт сбрасываться.

Правильный шаблон — создавать `CloudPulseClient` строго в сигнале `worker_process_init` и закрывать его в `worker_process_shutdown`:

```python
import os
from celery import Celery
from celery.signals import worker_process_init, worker_process_shutdown, task_postrun
from cloudpulse import CloudPulseClient

celery_app = Celery("billing_tasks", broker="redis://localhost:6379/0")
_cp_client: CloudPulseClient | None = None

@worker_process_init.connect
def init_cloudpulse_worker(**kwargs) -> None:
    global _cp_client
    _cp_client = CloudPulseClient(
        api_key=os.environ["CLOUDPULSE_API_KEY"],
        batch_size=100,
        flush_interval_ms=1000,
        max_queue_size=10000,
    )

@worker_process_shutdown.connect
def shutdown_cloudpulse_worker(**kwargs) -> None:
    global _cp_client
    if _cp_client is not None:
        _cp_client.flush()
        _cp_client.close()
        _cp_client = None

@task_postrun.connect
def flush_after_critical_task(task=None, **kwargs) -> None:
    if _cp_client is not None and getattr(task, "flush_telemetry", False):
        _cp_client.flush()

@celery_app.task(bind=True)
def sync_invoice(self, invoice_id: str) -> None:
    if _cp_client is not None:
        _cp_client.track(
            event="worker.invoice_synced",
            distinct_id=invoice_id,
            properties={"worker": self.request.hostname},
        )
```

Если в вашей конфигурации включён `max_tasks_per_child`, Celery регулярно пересоздаёт дочерние процессы; наличие `worker_process_shutdown` с вызовом `flush()` и `close()` гарантирует, что ни одно событие из кольцевого буфера не потеряется при ротации воркера. Для особо редких или финансовых задач дополнительно используйте `flush()` в блоке `finally` самой задачи.
