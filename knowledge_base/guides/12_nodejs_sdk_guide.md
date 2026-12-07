# Руководство по Node.js / TypeScript SDK (`@cloudpulse/node`)

Официальный пакет `@cloudpulse/node` предназначен для серверных приложений и бессерверных обработчиков на Node.js и TypeScript. Клиент автоматически добавляет заголовок `Authorization: Bearer`, буферизует события в локальном кольцевом буфере в памяти процесса, группирует их в пакеты для `POST /v2/events/batch`, повторяет запросы при временных ответах `429` и `503` с учётом `Retry-After` и предоставляет утилиты криптографической проверки входящих вебхуков.

## Установка `@cloudpulse/node` и требования к окружению

Библиотека требует среду выполнения **Node.js 18+** (используются встроенные Web/Fetch-примитивы и `node:crypto`) и версию пакета не ниже `3.2.0`:

```bash
npm install "@cloudpulse/node@^3.2.0"
```

Базовая инициализация клиента в TypeScript выглядит следующим образом:

```typescript
import { CloudPulseClient } from '@cloudpulse/node';

export const cloudpulse = new CloudPulseClient({
  apiKey: process.env.CLOUDPULSE_API_KEY!, // cp_live_... или cp_test_...
  baseUrl: 'https://api.cloudpulse.io',  // или https://eu-central.api.cloudpulse.io на Scale
  batchSize: 500,
  flushIntervalMs: 2000,
  maxQueueSize: 25000,
});
```

Перед развёртыванием проверьте три базовых ограничения конфигурации:

1. **Выбор регионального эндпоинта.** Основной адрес `https://api.cloudpulse.io` (`us-east`) работает на всех тарифах (`Starter`, `Growth`, `Scale`). Региональный адрес EU Data Residency `https://eu-central.api.cloudpulse.io` (`eu-central`) разрешён только для воркспейсов на плане `Scale`: вызов с `Starter` или `Growth` вернёт HTTP `403` `ERR_REGION_NOT_ALLOWED`.
2. **Типы API-ключей.** Используйте `cp_live_<32_alnum>` в production-окружении и `cp_test_<32_alnum>` в тестовых стендах (sandbox-ключ не тратит платную квоту, но ограничен `50 RPS` и `100,000` событий в сутки с ошибкой `ERR_SANDBOX_DAILY_CAP` при превышении). Передача секрета вебхука `whsec_<40_hex>` вместо ключа API вызовет ошибку HTTP `401` `ERR_AUTH_WRONG_TOKEN_TYPE`.
3. **Согласование `batchSize` с тарифом.** На `Starter` максимум составляет `100` событий (`512 KB`), на `Growth` — `500` (`4 MB`), на `Scale` — `1,000` (`10 MB`). Превышение числа элементов даёт HTTP `422` `ERR_BATCH_COUNT_EXCEEDED`, а превышение байтового размера — HTTP `413` `ERR_PAYLOAD_TOO_LARGE`.

## TypeScript-типизация событий, свойств и метрик

Начиная с версии `3.2.0`, `@cloudpulse/node` поддерживает строгую параметризацию схемы событий через дженерики TypeScript. Это позволяет на этапе компиляции выявлять опечатки в названиях событий, проверять обязательные поля и предотвращать отправку слишком глубоких объектов.

```typescript
import { CloudPulseClient, type BaseEventMap } from '@cloudpulse/node';

interface AppEvents extends BaseEventMap {
  'subscription.upgraded': {
    workspaceId: string;
    fromPlan: 'Starter' | 'Growth';
    toPlan: 'Growth' | 'Scale';
    annualBilling: boolean;
  };
  'checkout.failed': {
    orderId: string;
    reason: string;
    retryable: boolean;
  };
}

const cp = new CloudPulseClient<AppEvents>({
  apiKey: process.env.CLOUDPULSE_API_KEY!,
  batchSize: 500,
  flushIntervalMs: 2000,
});

cp.track({
  event: 'subscription.upgraded',
  distinctId: 'ws_9102',
  timestamp: new Date().toISOString(),
  idempotencyKey: 'upgrade-ws_9102-20261201',
  properties: {
    workspaceId: 'ws_9102',
    fromPlan: 'Starter',
    toPlan: 'Growth',
    annualBilling: true,
  },
});

cp.ingestMetrics([
  {
    name: 'api.request_duration_ms',
    value: 84.2,
    tags: { service: 'checkout', region: 'us-east' },
    timestamp: Date.now(),
  },
]);
```

При проектировании TypeScript-типов учитывайте серверные правила валидации API v2. Максимальная глубина вложенности объекта `properties` равна `16` уровням; при превышении API возвращает `422` `ERR_SCHEMA_VALIDATION_FAILED`. Значение `timestamp` должно укладываться в интервал от `-72h` в прошлое до `+15m` в будущее (`422 ERR_TIMESTAMP_OUT_OF_RANGE`). Размер одного события не может превышать `64 KB` на `Starter`, `256 KB` на `Growth` и `1 MB` (`1,024 KB`) на `Scale`. Заголовок `Idempotency-Key` кэшируется на сервере `24h`, поэтому повторная отправка того же ключа с изменённым телом запроса вернёт HTTP `409` `ERR_IDEMPOTENCY_CONFLICT`.

Для метрик контролируйте число уникальных комбинаций `name` и `tags`: лимит активных рядов составляет `50` на `Starter` (`ERR_METRIC_CARDINALITY_LIMIT`), `500` на `Growth` (расширяемо до `2,000` пакетами по `100` за `$15/мес`) и `5,000` на `Scale` (до `50,000` пакетами по `100` за `$10/мес`). Не помещайте в теги идентификаторы пользователей или запросов.

## Управление очередью, батчингом и graceful shutdown (`SIGTERM` / `SIGINT`)

В долгоживущих HTTP-серверах и фоновых воркерах Node.js клиент `@cloudpulse/node` удерживает события в кольцевом буфере и сбрасывает их по достижении `batchSize` или срабатывании таймера `flushIntervalMs`. Если процесс завершается по сигналу оркестратора без принудительного сброса очереди, все неотправленные события в оперативной памяти пропадают.

Чтобы исключить потери при деплое, перезапуске контейнера или масштабировании вниз, подпишитесь на сигналы `SIGTERM` и `SIGINT` и вызывайте `await client.flush()` с последующим `await client.close()`:

```typescript
import http from 'node:http';
import { cloudpulse } from './telemetry.js';

const server = http.createServer(/* обработчики приложения */);
let isShuttingDown = false;

async function gracefulShutdown(signal: string): Promise<void> {
  if (isShuttingDown) return;
  isShuttingDown = true;
  console.info(`Received ${signal}, draining HTTP server and CloudPulse buffer`);

  await new Promise<void>((resolve) => {
    server.close(() => resolve());
  });

  try {
    await cloudpulse.flush({ timeoutMs: 5000 });
  } finally {
    await cloudpulse.close();
  }
  process.exit(0);
}

process.once('SIGTERM', () => void gracefulShutdown('SIGTERM'));
process.once('SIGINT', () => void gracefulShutdown('SIGINT'));
```

Метод `flush()` отправляет накопленные в буфере пакеты на `/v2/events/batch` и `/v2/metrics/ingest`, дожидаясь подтверждения сервера или ошибки, а `close()` останавливает внутренние интервалы таймера, предотвращая зависание event loop при выходе из Node.js. При получении `429 ERR_RATE_LIMIT_RPS` или `503 ERR_INGEST_QUEUE_BACKPRESSURE` клиент автоматически применяет экспоненциальный backoff с jitter, опираясь на заголовок `Retry-After`. Если же сервер возвращает `207 Multi-Status`, SDK передаёт список ошибочных элементов `errors[]` в пользовательский хук `onError` без повторной отправки уже принятых событий.

## Использование SDK в serverless-функциях

В среде serverless-функций (бессерверные HTTP-обработчики и краткоживущие воркеры по запросу) действуют принципиально иные правила жизненного цикла, чем в обычном Node-процессе. После того как обработчик возвращает ответ клиенту, платформа немедленно замораживает (freeze) процесс Node.js и приостанавливает все асинхронные таймеры. Из-за этого фоновый интервал `flushIntervalMs` может никогда не выполниться, а события останутся застрявшими в буфере между вызовами или исчезнут при уничтожении тёплого инстанса.

Правильная конфигурация для serverless включает три шага:

1. Инициализируйте `CloudPulseClient` **вне** тела функции-обработчика (на уровне модуля), чтобы переиспользовать TLS-соединения и объект клиента при тёплом старте.
2. Уменьшите `batchSize` (например, `20`–`50`) и отключите или минимизируйте фоновый таймер, делая ставку на явный сброс.
3. Всегда вызывайте `await client.flush()` в блоке `finally` перед возвратом результата из обработчика.

```typescript
import { CloudPulseClient } from '@cloudpulse/node';

const client = new CloudPulseClient({
  apiKey: process.env.CLOUDPULSE_API_KEY!,
  batchSize: 50,
  flushIntervalMs: 0, // Полагаемся на явный flush() перед завершением вызова
  maxQueueSize: 1000,
});

export async function handler(event: { userId: string; action: string }) {
  try {
    client.track({
      event: 'serverless.action_executed',
      distinctId: event.userId,
      properties: { action: event.action },
    });
    return { statusCode: 200, body: JSON.stringify({ ok: true }) };
  } finally {
    await client.flush({ timeoutMs: 2500 });
  }
}
```

Ограничивайте `timeoutMs` при вызове `flush()` так, чтобы он укладывался в остаток бюджета времени функции. При кратковременном `503 ERR_INGEST_QUEUE_BACKPRESSURE` или превышении `100`/`1,000`/`5,000` RPS таймаут `flush()` не даст бессерверной функции повиснуть до жёсткого отключения платформой.

## Проверка `X-CloudPulse-Signature-256` с raw `Buffer` в Express

CloudPulse подписывает каждый исходящий вебхук с помощью `HMAC-SHA256` от строки `"{timestamp}.{raw_body}"`, где `timestamp` берётся из заголовка `X-CloudPulse-Timestamp`, а `raw_body` — это точная немодифицированная последовательность байтов HTTP-тела. Проверка отклоняется с `ERR_WEBHOOK_TIMESTAMP_SKEW`, если `|now - ts| > 300s`, и с `ERR_WEBHOOK_SIGNATURE_MISMATCH`, если подпись не совпадает хотя бы на один байт.

Самая частая ошибка в Express — подключение глобального `app.use(express.json())` перед маршрутом вебхуков. Парсер `express.json()` считывает поток запроса, преобразует его в объект JavaScript и отбрасывает исходные байты. Попытка выполнить `JSON.stringify(req.body)` меняет форматирование, пробелы или порядок ключей, ломая проверку подписи.

Чтобы сохранить исходный `Buffer`, используйте `express.raw({ type: 'application/json' })` на конкретном маршруте вебхука:

```typescript
import express, { type Request, type Response } from 'express';
import { verifyWebhookSignature, WebhookSignatureError } from '@cloudpulse/node';

const app = express();

// Важно: регистрируйте маршрут вебхуков ДО глобального app.use(express.json())
app.post(
  '/webhooks/cloudpulse',
  express.raw({ type: 'application/json', limit: '2mb' }),
  async (req: Request, res: Response) => {
    const rawBody = req.body as Buffer;
    const signature = req.header('X-CloudPulse-Signature-256') ?? '';
    const timestamp = req.header('X-CloudPulse-Timestamp') ?? '';
    const eventId = req.header('X-CloudPulse-Event-Id') ?? '';

    try {
      verifyWebhookSignature({
        rawBody, // Передаём именно Buffer без JSON.parse/stringify
        signatureHeader: signature,
        timestampHeader: timestamp,
        secret: process.env.CLOUDPULSE_WEBHOOK_SECRET!, // whsec_<40_hex>
      });
    } catch (err) {
      if (err instanceof WebhookSignatureError) {
        return res.status(401).json({ error: err.code });
      }
      return res.status(400).json({ error: 'INVALID_WEBHOOK' });
    }

    const payload = JSON.parse(rawBody.toString('utf8'));
    await enqueueForProcessing(eventId, payload); // Идемпотентность по evt_<ulid>
    return res.status(200).json({ ok: true });
  },
);

app.use(express.json());
```

Если в вашем проекте уже используется глобальный `express.json()`, передайте в него опцию `verify: (req, _res, buf) => { req.rawBody = buf; }`, чтобы сохранить исходный `Buffer` в свойстве запроса до парсинга JSON.

## Проверка подписи с raw `Buffer` в Fastify и типовые ошибки приёма

В Fastify встроенный JSON-парсер также читает поток в строку и преобразует её в объект без сохранения буфера. Чтобы получить сырой `Buffer` для верификации `X-CloudPulse-Signature-256`, зарегистрируйте собственный content-type парсер внутри изолированного контекста плагина (`fastify.register`), указав `parseAs: 'buffer'`:

```typescript
import Fastify from 'fastify';
import { verifyWebhookSignature } from '@cloudpulse/node';

const fastify = Fastify({ logger: true });

fastify.register(async function cloudpulseWebhookPlugin(scope) {
  scope.addContentTypeParser(
    'application/json',
    { parseAs: 'buffer' },
    (_req, body, done) => {
      done(null, body); // Передаём в handler исходный Buffer
    },
  );

  scope.post('/webhooks/cloudpulse', async (request, reply) => {
    const rawBody = request.body as Buffer;
    const signature = String(request.headers['x-cloudpulse-signature-256'] ?? '');
    const timestamp = String(request.headers['x-cloudpulse-timestamp'] ?? '');
    const eventId = String(request.headers['x-cloudpulse-event-id'] ?? '');
    const deliveryId = String(request.headers['x-cloudpulse-delivery-id'] ?? '');

    try {
      verifyWebhookSignature({
        rawBody,
        signatureHeader: signature,
        timestampHeader: timestamp,
        secret: process.env.CLOUDPULSE_WEBHOOK_SECRET!,
      });
    } catch {
      return reply.code(401).send({ error: 'ERR_WEBHOOK_SIGNATURE_MISMATCH' });
    }

    const parsed = JSON.parse(rawBody.toString('utf8'));
    request.log.info({ eventId, deliveryId, type: parsed.type }, 'Verified CloudPulse webhook');
    return reply.code(200).send({ accepted: true });
  });
});
```

Соблюдайте четыре операционных правила при эксплуатации приёмника вебхуков на Node.js:

- **Ротация секрета без простоя.** В течение 12-часового окна после вызова `POST /v2/webhooks/{endpoint_id}/rotate-secret` заголовок `X-CloudPulse-Signature-256` содержит обе подписи (`v1=<new_hex>,v0=<old_hex>`). Метод `verifyWebhookSignature` из `@cloudpulse/node` автоматически принимает любую из них.
- **Контроль таймаутов.** Отвечайте HTTP `200` быстрее лимита тарифа (`5s` для `Starter`, `10s` для `Growth`, `15s` для `Scale`), вынося тяжёлую бизнес-логику в фоновые очереди.
- **Запрет редиректов и статуса `410`.** Никогда не отдавайте `301`/`302`/`307`/`308` на URL вебхука — CloudPulse фиксирует ошибку `ERR_WEBHOOK_REDIRECT_NOT_FOLLOWED`. Ответ `410 Gone` мгновенно переводит эндпоинт в состояние `auto_disabled` (`ERR_WEBHOOK_GONE_410`).
- **Дедупликация.** Храните обработанные идентификаторы `X-CloudPulse-Event-Id` (`evt_<ulid>`), так как при ретраях (`5` за `2h`, `8` за `24h`, `12` за `72h`) `X-CloudPulse-Event-Id` остаётся неизменным, а меняется только `X-CloudPulse-Delivery-Id` (`del_<ulid>`).
