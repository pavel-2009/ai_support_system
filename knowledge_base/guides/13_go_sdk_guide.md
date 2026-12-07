# Руководство по Go SDK (`cloudpulse-go/v2`)

Официальный модуль `github.com/cloudpulse-io/cloudpulse-go/v2` разработан для высоконагруженных микросервисов на Go и ориентирован на конкурентную отправку данных без блокировки рабочих горутин. SDK инкапсулирует кольцевой буфер, настраиваемый worker pool, экспоненциальный backoff с jitter по заголовку `Retry-After` и поддержку `context.Context` для предсказуемого завершения работы.

## Установка модуля и совместимость версий

Для использования библиотеки требуется компилятор **Go 1.21+** и версия модуля не ниже `v2.1.0`:

```bash
go get github.com/cloudpulse-io/cloudpulse-go/v2@v2.1.0
```

Пакет v2 переведён на новый протокол аутентификации `Authorization: Bearer <key>` и эндпоинты `/v2/events`, `/v2/events/batch` и `/v2/metrics/ingest`. При инициализации важно правильно выбрать ключ и базовый адрес региона:

- Для production-трафика указывайте `cp_live_<32_alnum>`, для стендов тестирования и отладки — `cp_test_<32_alnum>` (не расходует платную месячную квоту, но ограничен `50 RPS` и `100,000` событий в сутки с кодом `ERR_SANDBOX_DAILY_CAP` и сроком хранения `7 days`). Также тестовый ключ запускает исключительно `test`-вебхуки и не срабатывает на производственных алертах.
- Секрет вебхука `whsec_<40_hex>` используется только при проверке подписи; передача его в `Config.APIKey` вернёт `401 ERR_AUTH_WRONG_TOKEN_TYPE`. Аналогично, устаревший заголовок `X-API-Key` в v2 не поддерживается и отклоняется с `401 ERR_AUTH_HEADER_INVALID`.
- Базовый адрес `https://api.cloudpulse.io` (`us-east`) работает на всех тарифах, а `https://eu-central.api.cloudpulse.io` (`eu-central`) доступен только на `Scale` (попытка вызова с `Starter` или `Growth` вернёт HTTP `403` `ERR_REGION_NOT_ALLOWED`).

При плановой ротации ключа через `POST /v2/keys/{key_id}/rotate` действует `grace_period_hours` (`24` часа по умолчанию; максимум `24` на `Starter`, `72` на `Growth`, `168` на `Scale`). Это позволяет выкатить новый секрет в переменные окружения без простоя, однако по окончании окна старый ключ вернёт `401 ERR_AUTH_KEY_REVOKED`, а экстренный отзыв отключает его на edge-узлах за `15` секунд.

## Настройка `Config`, батчинга и worker pool

Конфигурация клиента задаётся структурой `cloudpulse.Config`. Внутри клиента запускается пул воркеров (горутин), которые считывают события из потокобезопасного кольцевого буфера и конкурентно отправляют пакеты на сервер.

```go
package main

import (
	"log"
	"os"
	"time"

	cloudpulse "github.com/cloudpulse-io/cloudpulse-go/v2"
)

func newTelemetryClient() (*cloudpulse.Client, error) {
	cfg := cloudpulse.Config{
		APIKey:        os.Getenv("CLOUDPULSE_API_KEY"),
		BaseURL:       "https://api.cloudpulse.io",
		BatchSize:     500,                   // 100 Starter, 500 Growth, 1000 Scale
		FlushInterval: 2 * time.Second,       // Интервал сброса неполного батча
		MaxQueueSize:  50_000,                // Ёмкость локального кольцевого буфера
		Workers:       4,                     // Размер worker pool для отправки пакетов
		HTTPTimeout:   10 * time.Second,      // Таймаут одного HTTP-запроса
		OnError: func(err error) {
			log.Printf("cloudpulse async error: %v", err)
		},
	}
	return cloudpulse.NewClient(cfg)
}
```

При выборе значений `BatchSize` и `Workers` сверяйтесь с потолками вашего тарифа:

| План | Sustained / Burst RPS | Макс. `BatchSize` и объём пакета | Макс. размер 1 события |
|---|---|---|---|
| `Starter` | `100` / `150 RPS` (10s) | `100` событий / `512 KB` | `64 KB` |
| `Growth` | `1,000` / `1,500 RPS` (10s) | `500` событий / `4 MB` | `256 KB` |
| `Scale` | `5,000` / `10,000 RPS` (10s) | `1,000` событий / `10 MB` | `1 MB` (`1,024 KB`) |

Слишком большое число воркеров на тарифе `Starter` (`Workers > 8` при мелких батчах) способно исчерпать лимит `100 RPS` sustained / `150 RPS` burst и спровоцировать `429 ERR_RATE_LIMIT_RPS`. Оптимальная стратегия — увеличивать `BatchSize` ближе к лимиту плана, удерживая `Workers` в диапазоне `2`–`8`, чтобы воркеры эффективно переиспользовали общий пул TCP/TLS-соединений без лишней конкуренции за сокеты. При ответах `429 ERR_RATE_LIMIT_RPS` или `503 ERR_INGEST_QUEUE_BACKPRESSURE` каждый воркер выполняет backoff с jitter и заголовком `Retry-After`, используя `Idempotency-Key` (хранится `24h`; повтор с другим телом вернёт `409 ERR_IDEMPOTENCY_CONFLICT`). Если сервер возвращает `207 Multi-Status`, проблемные элементы `errors[]` передаются в коллбэк `OnError`. При полном заполнении `MaxQueueSize` во время продолжительной недоступности приёма кольцевой буфер ограничивает потребление памяти и предотвращает аварийное завершение процесса по OOM.

## Работа с `context.Context` при отправке событий и метрик

Все публичные методы клиента принимают `context.Context` первым аргументом, однако семантика контекста зависит от того, является ли операция асинхронной постановкой в очередь или синхронным сетевым вызовом.

```go
func handleCheckout(ctx context.Context, cp *cloudpulse.Client, orderID string) error {
	// Если ctx уже отменён до постановки в очередь, Track вернёт ctx.Err().
	// Фоновая отправка батча использует жизненный цикл клиента, а не короткий ctx HTTP-запроса.
	err := cp.Track(ctx, cloudpulse.Event{
		Name:       "order.completed",
		DistinctID: "ord_" + orderID,
		Timestamp:  time.Now().UTC(),
		Properties: map[string]any{
			"order_id": orderID,
			"currency": "USD",
		},
	})
	if err != nil {
		return err
	}

	return cp.IngestMetrics(ctx, []cloudpulse.Metric{
		{
			Name:      "orders.processing_ms",
			Value:     41.8,
			Tags:      map[string]string{"pipeline": "checkout"},
			Timestamp: time.Now().UTC(),
		},
	})
}
```

Учитывайте два важных нюанса при передаче `context.Context`:

1. **Неблокирующий `Track` vs синхронный `Flush(ctx)`.** Метод `Track` проверяет `ctx.Err()` перед записью в кольцевой буфер, но сам HTTP-запрос `/v2/events/batch` выполняют воркеры со своим контекстом (привязанным к `HTTPTimeout`), поэтому отмена контекста HTTP-запроса клиента после возврата ответа не прервёт доставку уже принятого в буфер события. Напротив, метод `Flush(ctx)` синхронно блокируется до полного сброса буфера или истечения дедлайна переданного `ctx`.
2. **Серверные ограничения на поля.** Глубина вложенности `Properties` не должна превышать `16` уровней (`422 ERR_SCHEMA_VALIDATION_FAILED`), а `Timestamp` должен находиться в диапазоне от `-72h` до `+15m` (`422 ERR_TIMESTAMP_OUT_OF_RANGE`). Для метрик следите за лимитом активных рядов (`50` на `Starter` с ошибкой `ERR_METRIC_CARDINALITY_LIMIT`, `500` на `Growth`, `5,000` на `Scale`).

## Корректное завершение работы через `client.Close(ctx)`

При остановке Go-сервиса в контейнере или системном демоне важно дождаться отправки всех событий из кольцевого буфера до выхода из функции `main()`. Для этого используйте `signal.NotifyContext` на сигналы `SIGTERM` и `SIGINT` и передавайте ограниченный по времени контекст в `client.Close(ctx)`:

```go
func main() {
	cp, err := newTelemetryClient()
	if err != nil {
		log.Fatalf("init cloudpulse: %v", err)
	}

	rootCtx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, syscall.SIGINT)
	defer stop()

	// Запуск HTTP-сервера или фоновых обработчиков...
	<-rootCtx.Done()
	log.Println("shutdown signal received, flushing CloudPulse events")

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	if err := cp.Close(shutdownCtx); err != nil {
		log.Printf("cloudpulse graceful close incomplete: %v", err)
	}
}
```

Вызов `client.Close(shutdownCtx)` переводит кольцевой буфер в режим закрытия (новые вызовы `Track` возвращают ошибку закрытого клиента), сигнализирует worker pool отправить оставшиеся события и дожидается завершения всех горутин. Если `shutdownCtx` истекает раньше (например, из-за затянувшегося `503 ERR_INGEST_QUEUE_BACKPRESSURE`), метод возвращает `context.DeadlineExceeded`, предотвращая зависание процесса до жёсткого `SIGKILL`. Для краткоживущих CLI-утилит и одноразовых воркеров рекомендуется сразу после создания клиента регистрировать `defer func() { _ = cp.Close(shutdownCtx) }()`, а при необходимости промежуточного контрольного сброса перед завершением этапа вызывать `cp.Flush(stepCtx)`.

## Middleware проверки `HMAC-SHA256` для `net/http`

Входящие вебхуки CloudPulse подписываются по формуле `HMAC-SHA256(whsec, "{timestamp}.{raw_body}")` и содержат четыре обязательных заголовка: `X-CloudPulse-Signature-256`, `X-CloudPulse-Timestamp`, `X-CloudPulse-Event-Id` (`evt_<ulid>`) и `X-CloudPulse-Delivery-Id` (`del_<ulid>`).

В стандартном `net/http` чтение `r.Body` исчерпывает поток `io.ReadCloser`. Поэтому middleware должен считать сырые байты (ограничив их через `io.LimitReader`), проверить отклонение времени (`<= 300s`), сверить `HMAC-SHA256` через `hmac.Equal` и восстановить `r.Body` для последующего декодирования JSON в хендлере:

```go
package webhooks

import (
	"bytes"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"
	"time"
)

func VerifySignatureMiddleware(secret string, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		rawBody, err := io.ReadAll(io.LimitReader(r.Body, 2<<20))
		if err != nil {
			http.Error(w, "failed to read body", http.StatusBadRequest)
			return
		}
		_ = r.Body.Close()

		tsHeader := r.Header.Get("X-CloudPulse-Timestamp")
		sigHeader := r.Header.Get("X-CloudPulse-Signature-256")
		tsUnix, err := strconv.ParseInt(tsHeader, 10, 64)
		if err != nil {
			http.Error(w, "ERR_WEBHOOK_TIMESTAMP_SKEW", http.StatusUnauthorized)
			return
		}

		diff := time.Since(time.Unix(tsUnix, 0))
		if diff < -300*time.Second || diff > 300*time.Second {
			http.Error(w, "ERR_WEBHOOK_TIMESTAMP_SKEW", http.StatusUnauthorized)
			return
		}

		mac := hmac.New(sha256.New, []byte(secret))
		_, _ = fmt.Fprintf(mac, "%s.", tsHeader)
		_, _ = mac.Write(rawBody)
		expectedMAC := mac.Sum(nil)

		if !matchAnySignature(sigHeader, expectedMAC) {
			http.Error(w, "ERR_WEBHOOK_SIGNATURE_MISMATCH", http.StatusUnauthorized)
			return
		}

		// Восстанавливаем исходные байты для дальнейшего json.NewDecoder(r.Body)
		r.Body = io.NopCloser(bytes.NewReader(rawBody))
		next.ServeHTTP(w, r)
	})
}

func matchAnySignature(header string, expected []byte) bool {
	for _, part := range strings.Split(header, ",") {
		kv := strings.SplitN(strings.TrimSpace(part), "=", 2)
		if len(kv) != 2 || (kv[0] != "v1" && kv[0] != "v0") {
			continue
		}
		sigBytes, err := hex.DecodeString(kv[1])
		if err == nil && hmac.Equal(sigBytes, expected) {
			return true
		}
	}
	return false
}
```

Поддержка обоих тегов `v1=` и `v0=` в `matchAnySignature` необходима для бесшовной ротации секрета `whsec_` через `POST /v2/webhooks/{endpoint_id}/rotate-secret`: в течение 12-часового окна CloudPulse отправляет оба значения через запятую (`v1=<new_hex>,v0=<old_hex>`).

## Идемпотентность приёмника, таймауты и отладка подписи

Чтобы ваш Go-приёмник стабильно проходил ретраи (`5` за `2h` на `Starter`, `8` за `24h` на `Growth`, `12` за `72h` на `Scale`) и не переводился в состояние `auto_disabled`, придерживайтесь четырёх правил эксплуатации:

1. **Быстрый ответ без тяжёлых операций.** Отвечайте HTTP `200`/`202` быстрее таймаута вашего тарифа (`5s` на `Starter`, `10s` на `Growth`, `15s` на `Scale`), складывая верифицированный JSON во внутреннюю очередь обработки.
2. **Идемпотентность по `X-CloudPulse-Event-Id`.** Значение `evt_<ulid>` не меняется при повторных попытках, тогда как `X-CloudPulse-Delivery-Id` (`del_<ulid>`) уникально для каждого запроса.
3. **Запрет HTTP-редиректов и `410 Gone`.** Не ставьте перед приёмником URL-нормализацию с `301`/`302`/`307`/`308` (даёт `ERR_WEBHOOK_REDIRECT_NOT_FOLLOWED`) и не возвращайте `410` (немедленно отключает эндпоинт с `ERR_WEBHOOK_GONE_410`).
4. **Синхронизация часов сервера.** Во время инцидента `INC-2026-012` (`2026-10-04`) смещение времени на `+340s` привело к массовым отказам `ERR_WEBHOOK_TIMESTAMP_SKEW` и накоплению `28,400` событий в DLQ (которые были полностью доставлены после реплея). Регулярно контролируйте системное время на серверах-приёмниках.

Если из-за длительного простоя или ошибок счётчик подряд идущих сбоев достиг порога (`25` на `Starter`, `50` на `Growth`, `100` на `Scale`), эндпоинт переходит в `auto_disabled` (`ERR_WEBHOOK_ENDPOINT_DISABLED`). После устранения неполадки в Go-сервисе роль `admin` или `owner` должна повторно активировать приёмник через `POST /v2/webhooks/{endpoint_id}/enable`, а недоставленные события можно заново отправить через `POST /v2/webhooks/{endpoint_id}/dlq/replay` в пределах окна хранения DLQ (`7 days` на `Growth`, `30 days` на `Scale`; позже возвращается `ERR_DLQ_RETENTION_EXPIRED`).
