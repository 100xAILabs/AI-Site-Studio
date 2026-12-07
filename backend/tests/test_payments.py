"""
Unit tests for payments flow with Stripe webhook validation.
"""

import pytest
from decimal import Decimal
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from unittest.mock import patch
import stripe
from sqlalchemy import select

from app.models.category import Category
from app.models.template import Template
from app.models.payment import Payment, PaymentGateway
from app.core.config import settings
from app.api.v1.routes.payment import creator_commission_percent


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        ("50.00", "15.00"),
        ("50.01", "10.00"),
        ("100.00", "10.00"),
        ("100.01", "20.00"),
    ],
)
def test_creator_storefront_commission_tiers(price, expected):
    assert creator_commission_percent(Decimal(price), "USD", 95.0) == Decimal(expected)


def test_creator_storefront_commission_normalizes_inr_to_usd_thresholds():
    assert creator_commission_percent(Decimal("4750.00"), "INR", 95.0) == Decimal("15.00")
    assert creator_commission_percent(Decimal("9500.01"), "INR", 95.0) == Decimal("20.00")


@pytest.mark.asyncio
async def test_complete_payment_flow(auth_client: AsyncClient, db: AsyncSession, monkeypatch):
    # Use a fake webhook secret; the test patches Stripe event verification and
    # must never depend on a real provider credential from local .env files.
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", "whsec_test_only")
    # 1. Seed a Category
    category = Category(name="SaaS Templates", slug="saas-templates")
    db.add(category)
    await db.flush()

    # 2. Seed a Template
    template = Template(
        title="Premium SaaS Theme",
        slug="premium-saas-theme",
        short_description="Clean design for business startup",
        description="Premium SaaS Theme with animations and components.",
        price=Decimal("49.00"),
        thumbnail_url="https://picsum.photos/seed/saas/600/400",
        category_id=category.id,
        pages_count=3,
        status="published",
        download_assets={"zip": "https://storage.googleapis.com/test.zip"},
    )
    db.add(template)
    await db.flush()
    await db.commit()

    # 3. Create Order via POST /api/v1/orders
    order_payload = {
        "items": [
            {
                "template_id": str(template.id),
                "license_type": "regular"
            }
        ]
    }
    response = await auth_client.post("/api/v1/orders", json=order_payload)
    assert response.status_code == 201
    order_data = response.json()
    assert order_data["status"] == "pending"
    order_id = order_data["id"]

    # Capture the ACTUAL order total (may include country-based tax)
    # and convert to cents so the webhook amount matches exactly.
    order_total_usd = Decimal(str(order_data["total"]))
    order_amount_cents = int(order_total_usd * 100)

    # 4. Initiate Payment session via POST /api/v1/payment/initiate
    initiate_payload = {
        "order_id": order_id,
        "gateway": "stripe"
    }
    init_res = await auth_client.post("/api/v1/payment/initiate", json=initiate_payload)
    assert init_res.status_code == 200
    init_data = init_res.json()
    assert "gateway_order_id" in init_data
    
    # Since we are in the "test" environment, initiate returns mock keys/ids
    mock_client_secret = init_data["gateway_order_id"]
    gateway_payment_id = mock_client_secret.split("_secret_")[0]

    # 5. Assert client-only confirmations (without webhooks) are rejected
    verify_payload = {
        "order_id": order_id,
        "gateway": "stripe",
        "gateway_payment_id": "pi_real_payment_id_not_mock",
        "gateway_order_id": mock_client_secret,
        "gateway_signature": "mock_sig_val",
    }
    verify_res = await auth_client.post("/api/v1/payment/verify", json=verify_payload)
    # Production/real flow expects captured status in DB. If no webhook ran, it must fail.
    assert verify_res.status_code == 400

    # 6. Simulate Stripe Webhook for succeeded payment intent
    # Mismatched amount webhook should fail (send $25.00 for a $49+ order)
    with patch("stripe.Webhook.construct_event") as mock_construct:
        mock_construct.return_value = {
            "id": "evt_test_underpaid_1",
            "type": "payment_intent.succeeded",
            "data": {
                "object": {
                    "id": gateway_payment_id,
                    "amount": 2500,  # $25.00 — always less than $49.00 base price
                    "amount_received": 2500,
                    "metadata": {
                        "order_id": str(order_id)
                    }
                }
            }
        }
        webhook_res = await auth_client.post(
            "/api/v1/payment/webhook/stripe",
            content=b"{}",
            headers={"stripe-signature": "dummy_sig"}
        )
        assert webhook_res.status_code == 400

    # Invalid signature webhook should fail
    with patch("stripe.Webhook.construct_event", side_effect=stripe.error.SignatureVerificationError("Invalid sig", "sig")):
        webhook_res = await auth_client.post(
            "/api/v1/payment/webhook/stripe",
            content=b"dummy_payload",
            headers={"stripe-signature": "invalid_sig"}
        )
        assert webhook_res.status_code == 400

    # Successful webhook confirmation — use the exact order total (includes tax)
    with patch("stripe.Webhook.construct_event") as mock_construct:
        mock_construct.return_value = {
            "id": "evt_test_paid_2",
            "type": "payment_intent.succeeded",
            "data": {
                "object": {
                    "id": gateway_payment_id,
                    "amount": order_amount_cents,
                    "amount_received": order_amount_cents,
                    "metadata": {
                        "order_id": str(order_id)
                    }
                }
            }
        }
        webhook_res = await auth_client.post(
            "/api/v1/payment/webhook/stripe",
            content=b"{}",
            headers={"stripe-signature": "dummy_sig"}
        )
        assert webhook_res.status_code == 200

    # 7. Verify call should now succeed
    verify_res = await auth_client.post("/api/v1/payment/verify", json=verify_payload)
    assert verify_res.status_code == 200
    assert verify_res.json()["success"] is True

    # 8. Retrieve order to confirm it is COMPLETED now
    get_res = await auth_client.get(f"/api/v1/orders/{order_id}")
    assert get_res.status_code == 200
    assert get_res.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_activate_token_order_route_removed(auth_client: AsyncClient, db: AsyncSession):
    """F-04: Ensure the unverified client activation endpoint is removed and returns 404."""
    import uuid
    random_id = uuid.uuid4()
    res = await auth_client.post(f"/api/v1/payment/activate-token-order/{random_id}")
    assert res.status_code in (404, 405)


@pytest.mark.asyncio
async def test_indian_buyer_can_use_razorpay_for_usd_listing(auth_client: AsyncClient, db: AsyncSession, monkeypatch):
    """USD storefront prices are converted to an authoritative INR Razorpay order."""
    from app.api.v1.routes import payment as payment_routes

    async def fixed_rate():
        return 95.0

    monkeypatch.setattr(payment_routes, "get_usd_to_inr_rate", fixed_rate)
    category = Category(name="India Checkout", slug="india-checkout")
    db.add(category)
    await db.flush()
    template = Template(
        title="USD Template for India",
        slug="usd-template-for-india",
        short_description="USD listing paid in INR",
        description="Payment routing regression test.",
        price=Decimal("49.00"),
        price_currency="USD",
        thumbnail_url="https://picsum.photos/seed/india/600/400",
        category_id=category.id,
        pages_count=1,
        status="published",
        download_assets={"zip": "https://storage.googleapis.com/test.zip"},
    )
    db.add(template)
    await db.flush()
    await db.commit()

    order_res = await auth_client.post("/api/v1/orders", json={
        "items": [{"template_id": str(template.id), "license_type": "regular"}],
        "country_code": "IN",
    })
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]

    payment_res = await auth_client.post("/api/v1/payment/initiate", json={
        "order_id": order_id,
        "gateway": "razorpay",
    })
    assert payment_res.status_code == 200
    payload = payment_res.json()
    assert payload["currency"] == "INR"
    assert payload["amount"] == 49 * 95 * 100

    import uuid
    payment = await db.scalar(select(Payment).where(Payment.order_id == uuid.UUID(order_id)))
    assert payment is not None
    assert payment.gateway == PaymentGateway.RAZORPAY
    assert payment.currency == "INR"
    assert payment.amount == Decimal("4655.00")


