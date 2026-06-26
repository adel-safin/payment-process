import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models import STATUS_PENDING, OutboxEvent, Payment
from app.schemas import PaymentAccepted, PaymentCreate, PaymentOut
from app.security import require_api_key

app = FastAPI(title="Payments Service")


async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session


@app.post(
    "/api/v1/payments",
    response_model=PaymentAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_api_key)],
)
async def create_payment(
    data: PaymentCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_session),
):
    # Если платёж с таким ключом уже есть — возвращаем его, нового не создаём
    existing = await session.scalar(
        select(Payment).where(Payment.idempotency_key == idempotency_key)
    )
    if existing:
        return PaymentAccepted(
            payment_id=existing.id,
            status=existing.status,
            created_at=existing.created_at,
        )

    payment = Payment(
        amount=data.amount,
        currency=data.currency,
        description=data.description,
        payment_metadata=data.metadata,
        status=STATUS_PENDING,
        idempotency_key=idempotency_key,
        webhook_url=data.webhook_url,
    )
    session.add(payment)
    # Получаем сгенерированный id, не завершая транзакцию
    await session.flush()

    # Событие пишем в той же транзакции, что и платёж
    session.add(
        OutboxEvent(
            event_type="payments.new",
            payload={"payment_id": str(payment.id)},
        )
    )
    await session.commit()
    await session.refresh(payment)

    return PaymentAccepted(
        payment_id=payment.id,
        status=payment.status,
        created_at=payment.created_at,
    )


@app.get(
    "/api/v1/payments/{payment_id}",
    response_model=PaymentOut,
    dependencies=[Depends(require_api_key)],
)
async def get_payment(
    payment_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    payment = await session.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return payment
