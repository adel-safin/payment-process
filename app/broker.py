from faststream.rabbit import RabbitBroker, RabbitQueue

from app.config import settings

broker = RabbitBroker(settings.rabbitmq_url)

# Основная очередь
new_queue = RabbitQueue(
    settings.queue_new,
    durable=True,
    arguments={
        "x-dead-letter-exchange": "",
        "x-dead-letter-routing-key": settings.queue_dlq,
    },
)

dlq_queue = RabbitQueue(settings.queue_dlq, durable=True)
