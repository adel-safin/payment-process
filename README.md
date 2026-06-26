# Payments service

Сервис, который принимает платежи, кладёт их в очередь и
асинхронно обрабатывает. Когда платёж прошёл (или упал), клиент получает webhook.

Стек: FastAPI, SQLAlchemy 2.0 async, PostgreSQL, RabbitMQ (FastStream), Alembic, Docker.

## Как это устроено

Клиент шлёт `POST /api/v1/payments`. API сохраняет платёж и событие в таблицу `outbox`
в одной транзакции — если сервис упадёт сразу после записи, событие не потеряется.

Отдельный процесс `outbox-relay` раз в секунду читает неопубликованные события и
отправляет их в очередь `payments.new`.

Consumer забирает сообщение, ждёт 2–5 секунд (эмуляция шлюза), с вероятностью 90%
ставит `succeeded`, иначе `failed`, и шлёт webhook. Если webhook не доехал — три
повторные попытки с задержкой 1с / 2с / 4с. Если сама обработка падает три раза
подряд — сообщение уходит в `payments.dlq`.

Три процесса приложения: `api`, `consumer`, `outbox-relay`.

После старта:

- API — http://localhost:8000 (документация на /docs)
- RabbitMQ UI — http://localhost:15672, логин `guest` / `guest`

Миграции применяются автоматически сервисом `migrate` перед запуском остальных.

## Переменные окружения

| Переменная             | По умолчанию                      | Зачем                             |
| ---------------------- | --------------------------------- | --------------------------------- |
| `DATABASE_URL`         | postgres в docker-сети            | подключение к БД                  |
| `RABBITMQ_URL`         | amqp://guest:guest@rabbitmq:5672/ | брокер                            |
| `API_KEY`              | secret-api-key                    | значение заголовка X-API-Key      |
| `QUEUE_NEW`            | payments.new                      | очередь новых платежей            |
| `QUEUE_DLQ`            | payments.dlq                      | dead letter queue                 |
| `MAX_ATTEMPTS`         | 3                                 | попыток обработки до DLQ          |
| `OUTBOX_POLL_INTERVAL` | 1.0                               | как часто relay опрашивает outbox |

## Тесты

Тесты гоняются на SQLite в памяти, Docker для них не нужен:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest
```

Покрыто: создание платежа + запись в outbox, идемпотентность, проверка API-ключа,
получение платежа и 404.

## Локальный запуск без Docker

Нужны PostgreSQL и RabbitMQ. Дальше:

```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
python -m app.outbox_relay
faststream run app.consumer:app
```

В `.env` поменять `DATABASE_URL` и `RABBITMQ_URL` на localhost.
