from sqlalchemy import func, select

from app.models import OutboxEvent, Payment


def payment_body():
    return {
        "amount": "100.50",
        "currency": "RUB",
        "description": "test payment",
        "metadata": {"order_id": 42},
        "webhook_url": "http://example.com/hook",
    }


async def test_create_payment_writes_payment_and_outbox(client, db):
    headers = {"X-API-Key": "secret-api-key", "Idempotency-Key": "key-1"}
    resp = await client.post("/api/v1/payments", json=payment_body(), headers=headers)

    assert resp.status_code == 202
    data = resp.json()
    assert data["status"] == "pending"
    assert "payment_id" in data

    async with db() as session:
        payments = await session.scalar(select(func.count()).select_from(Payment))
        events = await session.scalar(select(func.count()).select_from(OutboxEvent))
    assert payments == 1
    assert events == 1


async def test_idempotency_returns_same_payment(client, db):
    headers = {"X-API-Key": "secret-api-key", "Idempotency-Key": "key-2"}
    first = await client.post("/api/v1/payments", json=payment_body(), headers=headers)
    second = await client.post("/api/v1/payments", json=payment_body(), headers=headers)

    assert first.json()["payment_id"] == second.json()["payment_id"]

    async with db() as session:
        count = await session.scalar(select(func.count()).select_from(Payment))
    assert count == 1


async def test_missing_api_key_is_rejected(client):
    resp = await client.post(
        "/api/v1/payments",
        json=payment_body(),
        headers={"Idempotency-Key": "no-auth"},
    )
    assert resp.status_code == 401


async def test_get_payment_returns_details(client):
    headers = {"X-API-Key": "secret-api-key", "Idempotency-Key": "key-3"}
    created = await client.post("/api/v1/payments", json=payment_body(), headers=headers)
    payment_id = created.json()["payment_id"]

    resp = await client.get(f"/api/v1/payments/{payment_id}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == payment_id
    assert data["currency"] == "RUB"
    assert data["metadata"] == {"order_id": 42}


async def test_get_unknown_payment_returns_404(client):
    headers = {"X-API-Key": "secret-api-key"}
    resp = await client.get(
        "/api/v1/payments/00000000-0000-0000-0000-000000000000",
        headers=headers,
    )
    assert resp.status_code == 404
