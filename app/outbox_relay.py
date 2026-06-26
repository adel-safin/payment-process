import asyncio
import logging

from sqlalchemy import select

from app.broker import broker
from app.config import settings
from app.database import async_session
from app.models import OutboxEvent

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("outbox_relay")


async def publish_pending():
    """Берём неопубликованные события и шлём их в RabbitMQ."""
    async with async_session() as session:
        events = await session.scalars(
            select(OutboxEvent).where(OutboxEvent.published.is_(False)).order_by(OutboxEvent.created_at)
        )
        for event in events.all():
            await broker.publish(event.payload, queue=settings.queue_new)
            event.published = True
            log.info("published event %s -> %s", event.id, settings.queue_new)
        await session.commit()


async def main():
    await broker.connect()
    log.info("outbox relay started, poll interval %ss", settings.outbox_poll_interval)
    while True:
        try:
            await publish_pending()
        except Exception:
            log.exception("failed to publish outbox events")
        await asyncio.sleep(settings.outbox_poll_interval)


if __name__ == "__main__":
    asyncio.run(main())
