import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone

from faststream import FastStream
from faststream.rabbit import RabbitMessage

from app.broker import broker, dlq_queue, new_queue
from app.config import settings
from app.database import async_session
from app.models import STATUS_FAILED, STATUS_PENDING, STATUS_SUCCEEDED, Payment
from app.webhook import send_webhook

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("consumer")

app = FastStream(broker)


@app.after_startup
async def declare_dlq():
    # Заранее объявляем DLQ, чтобы было куда складывать упавшие сообщения
    await broker.declare_queue(dlq_queue)


async def process(payment_id: str):
    async with async_session() as session:
        payment = await session.get(Payment, uuid.UUID(payment_id))
        if payment is None:
            log.warning("payment %s not found", payment_id)
            return

        # Идемпотентность: если платёж уже обработан, второй раз ничего не делаем
        if payment.status != STATUS_PENDING:
            log.info("payment %s already %s, skip", payment_id, payment.status)
            return

        # Эмуляция обработки
        await asyncio.sleep(random.uniform(2, 5))
        success = random.random() < 0.9

        payment.status = STATUS_SUCCEEDED if success else STATUS_FAILED
        payment.processed_at = datetime.now(timezone.utc)
        await session.commit()
        log.info("payment %s -> %s", payment_id, payment.status)

        if payment.webhook_url:
            await send_webhook(
                payment.webhook_url,
                {"payment_id": str(payment.id), "status": payment.status},
            )


async def retry_or_dlq(body: dict, attempt: int):
    if attempt < settings.max_attempts:
        # экспоненциальная задержка перед повтором
        await asyncio.sleep(2 ** (attempt - 1))
        await broker.publish(body, queue=settings.queue_new, headers={"attempt": attempt + 1})
        log.info("re-queued %s, next attempt %s", body, attempt + 1)
    else:
        await broker.publish(body, queue=settings.queue_dlq)
        log.error("moved %s to DLQ after %s attempts", body, attempt)


@broker.subscriber(new_queue)
async def on_payment(body: dict, msg: RabbitMessage):
    attempt = int(msg.headers.get("attempt", 1))
    try:
        await process(body["payment_id"])
    except Exception:
        log.exception("processing failed for %s (attempt %s)", body, attempt)
        await retry_or_dlq(body, attempt)
