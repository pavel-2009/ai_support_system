# Подписи вебхуков, верификация и безопасность

Поскольку ваш HTTPS-эндпоинт вебхуков открыт для входящих POST-запросов, обработчик обязан криптографически подтверждать, что запрос действительно отправлен платформой CloudPulse, не был подменён по пути и не является повторно отправленным перехваченным пакетом (replay-атакой). В CloudPulse для этого используется подпись `HMAC-SHA256` по сырому телу запроса, временная метка с окном допуска `300` секунд и бесшовная ротация секрета `whsec_` с 12-часовой двойной подписью.

## 1. Заголовки входящего вебхука и формат whsec_

Каждый исходящий HTTP POST запрос вебхука от CloudPulse сопровождается четырьмя каноническими заголовками, обеспечивающими аутентичность, защиту от повторов и идемпотентность:

| Заголовок | Формат значения | Назначение |
|---|---|---|
| `X-CloudPulse-Signature-256` | `v1=<hex>` (при ротации `v1=<new_hex>,v0=<old_hex>`) | Криптографическая подпись `HMAC-SHA256` |
| `X-CloudPulse-Timestamp` | Unix timestamp в секундах (строка целого числа) | Метка времени подписи для защиты от replay-атак |
| `X-CloudPulse-Event-Id` | `evt_<ulid>` | Постоянный идентификатор события на всех ретраях |
| `X-CloudPulse-Delivery-Id` | `del_<ulid>` | Уникальный ID конкретной попытки HTTP-доставки |

Секрет подписи имеет формат `whsec_<40_hex>` и выдаётся отдельно для каждого созданного вебхук-эндпоинта. Напомним критическое правило безопасности: `whsec_` предназначен **только** для вычисления `HMAC-SHA256` на вашем сервере. Передача `whsec_` в заголовке `Authorization: Bearer` при обращении к API CloudPulse всегда отклоняется с HTTP `401` `ERR_AUTH_WRONG_TOKEN_TYPE`. Просматривать и ротировать секрет `live`-вебхуков могут только роли `owner` и `admin`; при попытке `developer` выполнить ротацию live-секрета возвращается HTTP `403` `ERR_RBAC_ADMIN_REQUIRED`.

## 2. Криптографическая формула и защита от replay-атак

Подпись вычисляется алгоритмом `HMAC-SHA256` с использованием секрета `whsec_` в качестве ключа и конкатенации временной метки и сырого тела запроса в виде байтовой строки:

```text
signed_payload = "{timestamp}.{raw_body}"
expected_sig   = HMAC_SHA256(whsec, signed_payload).hexdigest()
```

Обязательный порядок действий при проверке на стороне приёмника состоит из двух этапов:

1. **Защита от replay-атак по времени (`|now - ts| <= 300s`)**: извлеките целое число `ts` из заголовка `X-CloudPulse-Timestamp` и сравните с текущим временем UTC сервера (`now`). Если разница по модулю превышает `300` секунд (`|now - ts| > 300`), отклоните запрос как устаревший или аномальный — стандартная ошибка **`ERR_WEBHOOK_TIMESTAMP_SKEW`**. Убедитесь, что системные часы ваших серверов синхронизируются по NTP: например, в инциденте `INC-2026-012` (`2026-10-04`) дрейф NTP на `+340s` вызвал массовое срабатывание `ERR_WEBHOOK_TIMESTAMP_SKEW` и откладывание `28,400` событий в DLQ.
2. **Сравнение подписи в постоянном времени (constant-time)**: вычислите ожидаемый hex-дайджест и сверьте его со значением `v1` (или `v0` во время ротации) строго через функцию постоянного времени (`hmac.compare_digest` в Python или `crypto.timingSafeEqual` в Node.js), чтобы исключить атаки по сторонним каналам времени (timing attacks).

## 3. Почему перепарсинг JSON ломает подпись

Самая частая причина ошибки **`ERR_WEBHOOK_SIGNATURE_MISMATCH`** при первичной интеграции — вычисление подписи от пересохраненного JSON-объекта вместо оригинального потока байтов `raw_body`. Многие веб-фреймворки автоматически запускают JSON-парсер до передачи управления обработчику маршрута.

Если ваш код сперва получает словарь `request.json()`, а затем снова превращает его в строку через `json.dumps(payload)` или `JSON.stringify(req.body)`, байтовое представление неизбежно изменяется по одной или нескольким причинам:

- Меняется порядок ключей в объектах JSON (например, парсер сортирует ключи по алфавиту или меняет порядок вложенных полей);
- Удаляются или добавляются пробелы и переносы строк после двоеточий и запятых;
- Меняется формат чисел с плавающей точкой (`10.0` превращается в `10`) или экранирование Unicode-символов (`\u003c` против `<`).

Так как `HMAC-SHA256` чувствителен к изменению даже одного бита входных данных, полученный хэш никогда не совпадёт с `X-CloudPulse-Signature-256`. Единственно верное решение — считывать необработанный буфер байтов запроса (`raw_body`) до вызова JSON-декодера и подавать в HMAC именно байты `f"{timestamp}.".encode() + raw_body`.

## 4. Полный пример верификации на Python (FastAPI)

В FastAPI объект `Request` позволяет напрямую прочитать сырые байты тела через `await request.body()`. Приведённый ниже код полностью проверяет заголовок `X-CloudPulse-Timestamp` в пределах `300` секунд, поддерживает двойную подпись `v1=` и `v0=` на время ротации секрета и защищён от timing-атак через `hmac.compare_digest`:

```python
import hashlib
import hmac
import json
import os
import time
from fastapi import FastAPI, HTTPException, Request

app = FastAPI()
WEBHOOK_SECRET = os.environ["CLOUDPULSE_WEBHOOK_SECRET"]
MAX_SKEW_SECONDS = 300

def verify_cloudpulse_signature(
    raw_body: bytes, timestamp_header: str | None, signature_header: str | None, secret: str
) -> None:
    if not timestamp_header or not signature_header:
        raise HTTPException(status_code=401, detail="ERR_WEBHOOK_SIGNATURE_MISMATCH")

    try:
        ts = int(timestamp_header)
    except ValueError:
        raise HTTPException(status_code=401, detail="ERR_WEBHOOK_TIMESTAMP_SKEW")

    if abs(int(time.time()) - ts) > MAX_SKEW_SECONDS:
        raise HTTPException(status_code=401, detail="ERR_WEBHOOK_TIMESTAMP_SKEW")

    signed_payload = timestamp_header.encode("utf-8") + b"." + raw_body
    expected_hex = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()

    candidates: list[str] = []
    for part in signature_header.split(","):
        tag, _, value = part.strip().partition("=")
        if tag in ("v1", "v0") and value:
            candidates.append(value)

    if not any(hmac.compare_digest(expected_hex, sig) for sig in candidates):
        raise HTTPException(status_code=401, detail="ERR_WEBHOOK_SIGNATURE_MISMATCH")

@app.post("/webhooks/cloudpulse")
async def handle_webhook(request: Request):
    raw_body = await request.body()
    ts = request.headers.get("X-CloudPulse-Timestamp")
    sig = request.headers.get("X-CloudPulse-Signature-256")
    event_id = request.headers.get("X-CloudPulse-Event-Id")

    verify_cloudpulse_signature(raw_body, ts, sig, WEBHOOK_SECRET)
    payload = json.loads(raw_body.decode("utf-8"))
    # Поместите задачу в очередь с дедупликацией по event_id (evt_<ulid>)
    return {"status": "accepted", "event_id": event_id, "type": payload.get("event_type")}
```

Обратите внимание, что `json.loads` вызывается строго после успешной проверки `verify_cloudpulse_signature`, а HTTP `401` сразу прерывает обработку при подделке подписи.

## 5. Полный пример верификации на Node.js (Express raw body)

В Express.js нельзя подключать глобальный middleware `express.json()` перед маршрутом вебхука без сохранения сырого буфера, иначе `req.body` уже будет объектом JavaScript. Используйте `express.raw({ type: "application/json" })` точечно на маршруте вебхука, чтобы `req.body` оставался экземпляром `Buffer`:

```javascript
import crypto from "node:crypto";
import express from "express";

const app = express();
const WEBHOOK_SECRET = process.env.CLOUDPULSE_WEBHOOK_SECRET;
const MAX_SKEW_SECONDS = 300;

function verifySignature(rawBody, timestampHeader, signatureHeader, secret) {
  if (!timestampHeader || !signatureHeader) {
    return { ok: false, code: "ERR_WEBHOOK_SIGNATURE_MISMATCH" };
  }
  const ts = Number.parseInt(timestampHeader, 10);
  const now = Math.floor(Date.now() / 1000);
  if (!Number.isFinite(ts) || Math.abs(now - ts) > MAX_SKEW_SECONDS) {
    return { ok: false, code: "ERR_WEBHOOK_TIMESTAMP_SKEW" };
  }

  const prefix = Buffer.from(`${timestampHeader}.`, "utf8");
  const signedPayload = Buffer.concat([prefix, rawBody]);
  const expectedBuf = crypto
    .createHmac("sha256", secret)
    .update(signedPayload)
    .digest();

  const signatures = signatureHeader
    .split(",")
    .map((item) => item.trim().split("="))
    .filter(([tag, val]) => (tag === "v1" || tag === "v0") && val)
    .map(([, val]) => val);

  const matched = signatures.some((hexSig) => {
    const sigBuf = Buffer.from(hexSig, "hex");
    return sigBuf.length === expectedBuf.length && crypto.timingSafeEqual(expectedBuf, sigBuf);
  });

  return matched ? { ok: true } : { ok: false, code: "ERR_WEBHOOK_SIGNATURE_MISMATCH" };
}

app.post(
  "/webhooks/cloudpulse",
  express.raw({ type: "application/json" }),
  (req, res) => {
    const check = verifySignature(
      req.body,
      req.get("X-CloudPulse-Timestamp"),
      req.get("X-CloudPulse-Signature-256"),
      WEBHOOK_SECRET
    );
    if (!check.ok) {
      return res.status(401).json({ error: check.code });
    }
    const event = JSON.parse(req.body.toString("utf8"));
    const eventId = req.get("X-CloudPulse-Event-Id");
    return res.status(200).json({ received: eventId, eventType: event.event_type });
  }
);
```

Перед вызовом `crypto.timingSafeEqual` обязательно проверяйте совпадение длины буферов `sigBuf.length === expectedBuf.length`, иначе Node.js выбросит исключение `RangeError` при получении обрезанной или некорректной hex-строки от злоумышленника.

## 6. Ротация секрета whsec_ с 12-часовой двойной подписью

Для смены скомпрометированного или устаревшего секрета `whsec_` без остановки доставки событий вызовите `POST /v2/webhooks/{endpoint_id}/rotate-secret`. Право на ротацию секрета `live`-вебхука имеют только роли `owner` и `admin`; при вызове от `developer` API вернёт HTTP `403` `ERR_RBAC_ADMIN_REQUIRED`.

```bash
curl -s -X POST https://api.cloudpulse.io/v2/webhooks/ep_01J9WH123XYZ/rotate-secret \
  -H "Authorization: Bearer cp_mgmt_1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d"
```

Сразу после вызова CloudPulse активирует **12-часовое окно двойной подписи**. В течение ровно 12 часов в каждом заголовке `X-CloudPulse-Signature-256` будут одновременно передаваться две подписи — новая с тегом `v1` и старая с тегом `v0`:

```http
X-CloudPulse-Signature-256: v1=9a8b7c6d5e...,v0=1f2e3d4c5b...
```

Чтобы выполнить ротацию с нулевым простоем (zero-downtime), придерживайтесь следующей последовательности:

1. Убедитесь, что ваш обработчик разбивает заголовок по запятой `,` и проверяет **все** подписи `v1` и `v0` (как показано в примерах FastAPI и Express выше), а не жёстко ищет только первый элемент.
2. Вызовите `POST /v2/webhooks/{endpoint_id}/rotate-secret` и сохраните новый `whsec_<40_hex>`. В этот момент старый секрет продолжает проходить проверку через `v0=`.
3. В течение 12 часов обновите переменную окружения `CLOUDPULSE_WEBHOOK_SECRET` на всех инстансах приёмника и выполните перезапуск серверов. Сразу после обновления приёмник начнёт подтверждать трафик по `v1=`.
4. По истечении 12 часов CloudPulse автоматически прекращает добавлять `v0=<old_hex>`, оставляя исключительно `v1=<new_hex>`.

## 7. Локальная отладка подписи и справочник ошибок безопасности

Перед выкладкой обработчика в продакшн протестируйте валидацию HMAC-SHA256 локально с помощью тестового вебхука и ключа `cp_test_` (события от `cp_test_` вызывают исключительно `test`-эндпоинты). Простой способ проверить FastAPI или Express на локальной машине — сгенерировать корректные заголовки `X-CloudPulse-Timestamp` и `X-CloudPulse-Signature-256` прямо в скрипте:

```bash
RAW_BODY='{"event_type":"order.paid","user_id":"usr_101"}'
TS=$(date +%s)
SIG=$(python3 -c "import hmac,hashlib; print(hmac.new(b'whsec_test_012345', f'$TS.$RAW_BODY'.encode(), hashlib.sha256).hexdigest())")

curl -i -X POST http://localhost:8000/webhooks/cloudpulse \
  -H "Content-Type: application/json" \
  -H "X-CloudPulse-Timestamp: $TS" \
  -H "X-CloudPulse-Signature-256: v1=$SIG" \
  -H "X-CloudPulse-Event-Id: evt_01J9WH00000000000000000001" \
  -H "X-CloudPulse-Delivery-Id: del_01J9WH00000000000000000001" \
  -d "$RAW_BODY"
```

Для разбора проблем безопасности и доставки вебхуков используйте следующую сводку ошибок:

| Код ошибки | Причина и способ устранения |
|---|---|
| `ERR_WEBHOOK_SIGNATURE_MISMATCH` | Неверный секрет `whsec_`, перепарсинг JSON вместо `raw_body` или игнорирование `v0` при ротации. |
| `ERR_WEBHOOK_TIMESTAMP_SKEW` | Разница `|now - ts| > 300s` (replay-атака или сбой NTP, как в `INC-2026-012` с `+340s`). |
| `ERR_WEBHOOK_TLS_HANDSHAKE` | Сервер приёмника не поддерживает TLS 1.2+ или отдаёт неполную цепочку сертификатов (`3` попытки). |
| `ERR_AUTH_WRONG_TOKEN_TYPE` | Секрет `whsec_` по ошибке передан в `Authorization: Bearer` при вызове API (`401`). |
| `ERR_RBAC_ADMIN_REQUIRED` | Пользователь `developer` попытался ротировать `whsec_` на `live`-вебхуке (`403`). |

Кроме проверки подписи и окна `300s`, настройте мониторинг отклонений системных часов (NTP) на всех серверах-приёмниках и сохраняйте `X-CloudPulse-Event-Id` (`evt_<ulid>`) в защищённой таблице идемпотентности. Это предотвратит ложные отказы по `ERR_WEBHOOK_TIMESTAMP_SKEW` и гарантирует безопасную повторную обработку событий после любого DLQ replay без дублирования бизнес-действий.
