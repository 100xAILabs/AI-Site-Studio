"""
Regression tests for payment, domain-billing, subscription-webhook,
PaymentEngine, and payout-solvency security fixes.
"""

import hmac
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token
from app.models.category import Category
from app.models.deployment import Deployment, Domain
from app.models.license import License
from app.models.marketplace import CreatorEarning, EarningStatus
from app.models.order import Order, OrderItem, OrderStatus
from app.models.subscription import SubscriptionEvent
from app.models.template import Template, TemplateFramework, TemplateStatus
from app.models.user import User, UserRole
from app.models.withdrawal_request import WithdrawalRequest, WithdrawalStatus
from app.services.dns_verification_service import verify_domain_dns_ownership
from app.services.payment_engine import PaymentConfigurationError, PaymentEngine


def _domain_purchase_payload(domain: str, deployment_id: str | None = None, quoted_total_minor: int = 1200) -> dict:
    payload = {
        "domain": domain,
        "period": 1,
        "auto_renew": False,
        "accepted_no_refund_terms": True,
        "accepted_agreements": ["DNRA"],
        "agreement_accepted_at": datetime.now(timezone.utc).isoformat(),
        "quoted_total_minor": quoted_total_minor,
        "quoted_currency": "USD",
        "quoted_renewal_price_minor": 1500,
        "profile": {
            "nameFirst": "Jane",
            "nameLast": "Doe",
            "email": "jane@example.com",
            "phone": {
                "countryCode": "+1",
                "nationalNumber": "5551234567",
            },
            "address": {
                "address1": "123 Market St",
                "city": "Austin",
                "state": "TX",
                "postalCode": "78701",
                "country": "US",
            },
        },
    }
    if deployment_id is not None:
        payload["deployment_id"] = deployment_id
    return payload


@pytest.mark.asyncio
async def test_paid_domain_purchase_fails_503_when_stripe_unconfigured(
    auth_client: AsyncClient, db: AsyncSession, monkeypatch
):
    me = (await auth_client.get("/api/v1/auth/me")).json()
    user = await db.get(User, uuid.UUID(me["id"]))
    user.subscription_tier = "pro"
    user.subscription_status = "active"
    user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    dep = Deployment(user_id=user.id, project_name="Pro Site", subdomain=f"pro-{uuid.uuid4().hex[:6]}", status="live")
    db.add(dep)
    await db.commit()
    await db.refresh(dep)

    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "")
    from app.services.godaddy_domain_service import godaddy_domain_service

    async def _mock_quote(domain: str, period: int = 1):
        return {
            "available": True,
            "domain": domain,
            "quoteToken": "qt_test_123",
            "price": {"value": 1200, "currencyCode": "USD"},
            "renewalPrice": {"value": 1500, "currencyCode": "USD"},
            "fees": [],
            "agreementKeys": ["DNRA"],
        }

    monkeypatch.setattr(godaddy_domain_service, "quote", _mock_quote)

    domain_name = f"paidfail-{uuid.uuid4().hex[:6]}.com"
    res = await auth_client.post(
        "/api/v1/deployments/domains/purchase",
        json=_domain_purchase_payload(domain_name, str(dep.id), quoted_total_minor=1400),
    )
    assert res.status_code == 503
    dom_row = await db.scalar(select(Domain).where(Domain.domain == domain_name))
    assert dom_row is None


@pytest.mark.asyncio
async def test_paid_domain_purchase_stays_pending_before_stripe_webhook(
    auth_client: AsyncClient, db: AsyncSession, monkeypatch
):
    import stripe

    me = (await auth_client.get("/api/v1/auth/me")).json()
    user = await db.get(User, uuid.UUID(me["id"]))
    user.subscription_tier = "pro"
    user.subscription_status = "active"
    user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
    dep = Deployment(user_id=user.id, project_name="Pending Domain Site", subdomain=f"pend-{uuid.uuid4().hex[:6]}", status="live")
    db.add(dep)
    await db.commit()
    await db.refresh(dep)

    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_mock_domain_123")
    from app.services.godaddy_domain_service import godaddy_domain_service

    async def _mock_quote(domain: str, period: int = 1):
        return {
            "available": True,
            "domain": domain,
            "quoteToken": "qt_test_456",
            "price": {"value": 1400, "currencyCode": "USD"},
            "renewalPrice": {"value": 1800, "currencyCode": "USD"},
            "fees": [],
            "agreementKeys": ["DNRA"],
        }

    monkeypatch.setattr(godaddy_domain_service, "quote", _mock_quote)
    monkeypatch.setattr(
        stripe.checkout.Session,
        "create",
        lambda *args, **kwargs: SimpleNamespace(id="cs_domain_test_123", url="https://checkout.stripe.com/c/pay/cs_domain_test_123"),
    )

    domain_name = f"pendingdom-{uuid.uuid4().hex[:6]}.com"
    res = await auth_client.post(
        "/api/v1/deployments/domains/purchase",
        json=_domain_purchase_payload(domain_name, str(dep.id), quoted_total_minor=1400),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["connected"] is False
    assert body["checkout_url"] == "https://checkout.stripe.com/c/pay/cs_domain_test_123"

    dom_row = await db.scalar(select(Domain).where(Domain.domain == domain_name))
    assert dom_row is not None
    assert dom_row.verification_status == "pending"
    assert dom_row.ssl_status == "pending"
    assert dom_row.registrar_status == "pending_payment"
    await db.refresh(dep)
    assert dep.custom_domain is None


@pytest.mark.asyncio
async def test_domain_purchase_rejects_other_users_domain_and_bad_deployment(
    auth_client: AsyncClient, seller_client: AsyncClient, db: AsyncSession, monkeypatch
):
    me_seller = (await seller_client.get("/api/v1/auth/me")).json()
    me_buyer = (await auth_client.get("/api/v1/auth/me")).json()
    buyer = await db.get(User, uuid.UUID(me_buyer["id"]))
    buyer.subscription_tier = "pro"
    buyer.subscription_status = "active"
    buyer.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)

    owned_domain = f"claimed-{uuid.uuid4().hex[:6]}.com"
    db.add(Domain(
        user_id=uuid.UUID(me_seller["id"]),
        domain=owned_domain,
        domain_type="purchased",
        verification_status="verified",
        ssl_status="active",
        registrar_status="active",
    ))
    buyer_dep = Deployment(user_id=buyer.id, project_name="Buyer Conflict Site", subdomain=f"buydep-{uuid.uuid4().hex[:6]}", status="live")
    db.add(buyer_dep)
    await db.commit()
    await db.refresh(buyer_dep)

    # Unknown deployment_id must return 404 rather than silently picking another deployment
    bad_dep_res = await auth_client.post(
        "/api/v1/deployments/domains/purchase",
        json=_domain_purchase_payload(owned_domain, str(uuid.uuid4())),
    )
    assert bad_dep_res.status_code == 404

    from app.services.godaddy_domain_service import godaddy_domain_service
    monkeypatch.setattr(
        godaddy_domain_service,
        "quote",
        lambda domain, period=1: _async_val({
            "available": True,
            "domain": domain,
            "quoteToken": "qt_123",
            "price": {"value": 1200, "currencyCode": "USD"},
            "renewalPrice": {"value": 1500, "currencyCode": "USD"},
            "fees": [],
            "agreementKeys": ["DNRA"],
        }),
    )
    conflict_res = await auth_client.post(
        "/api/v1/deployments/domains/purchase",
        json=_domain_purchase_payload(owned_domain, str(buyer_dep.id)),
    )
    assert conflict_res.status_code == 409


async def _async_val(val):
    return val


@pytest.mark.asyncio
async def test_patch_domain_blocks_protected_and_hijacked_domains(
    auth_client: AsyncClient, seller_client: AsyncClient, db: AsyncSession
):
    me_buyer = (await auth_client.get("/api/v1/auth/me")).json()
    me_seller = (await seller_client.get("/api/v1/auth/me")).json()
    buyer = await db.get(User, uuid.UUID(me_buyer["id"]))
    buyer.subscription_tier = "pro"
    buyer.subscription_status = "active"
    buyer.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)

    dep = Deployment(user_id=buyer.id, project_name="Patch Domain Site", subdomain=f"patch-{uuid.uuid4().hex[:6]}", status="live")
    db.add(dep)
    other_domain = f"seller-owned-{uuid.uuid4().hex[:6]}.com"
    db.add(Domain(
        user_id=uuid.UUID(me_seller["id"]),
        domain=other_domain,
        domain_type="custom",
        verification_status="verified",
        ssl_status="active",
    ))
    await db.commit()
    await db.refresh(dep)

    res_protected = await auth_client.patch(f"/api/v1/deployments/{dep.id}/domain", params={"custom_domain": "google.com"})
    assert res_protected.status_code == 403

    res_hijack = await auth_client.patch(f"/api/v1/deployments/{dep.id}/domain", params={"custom_domain": other_domain})
    assert res_hijack.status_code == 409


@pytest.mark.asyncio
async def test_dns_txt_requires_exact_match_and_storefront_ignores_unverified_custom_domain(
    db: AsyncSession, monkeypatch
):
    from app.services import dns_verification_service
    from app.api.v1.routes.storefront import resolve_store
    from fastapi import HTTPException

    async def _fake_dns(host: str, record_type: str = "TXT"):
        if record_type == "TXT":
            return ['"prefix-aisitestudio-verify-12345-suffix"']
        return []

    monkeypatch.setattr(dns_verification_service, "query_public_dns_records", _fake_dns)
    res = await verify_domain_dns_ownership("mybrand.com", "aisitestudio-verify-12345")
    assert res["verified"] is False

    owner = User(email="sfowner@example.com", username="sfowner", role=UserRole.SELLER, is_active=True, is_email_verified=True)
    db.add(owner)
    await db.flush()
    unverified_domain = f"unverified-{uuid.uuid4().hex[:6]}.com"
    db.add(Deployment(
        user_id=owner.id,
        project_name="Unverified Store",
        site_id=f"SITE-{uuid.uuid4().hex[:6].upper()}",
        subdomain=f"unv-{uuid.uuid4().hex[:6]}",
        custom_domain=unverified_domain,
        status="live",
    ))
    await db.commit()

    with pytest.raises(HTTPException) as exc_info:
        await resolve_store(unverified_domain, db)
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_stripe_user_subscription_webhook_succeeds_and_rejects_unpaid(
    client: AsyncClient, auth_client: AsyncClient, db: AsyncSession, monkeypatch
):
    import stripe

    me = (await auth_client.get("/api/v1/auth/me")).json()
    uid = me["id"]
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", "whsec_sub_test_123")

    # 1. Unpaid session must not upgrade user
    unpaid_event = {
        "id": f"evt_sub_unpaid_{uuid.uuid4().hex[:8]}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_sub_unpaid_1",
                "mode": "subscription",
                "status": "complete",
                "payment_status": "unpaid",
                "amount_total": 1900,
                "currency": "usd",
                "subscription": "sub_unpaid_1",
                "metadata": {"purchase_type": "user_subscription", "user_id": uid, "plan_id": "pro", "billing_cycle": "monthly"},
            }
        },
    }
    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda *a, **kw: unpaid_event)
    r_unpaid = await client.post("/api/v1/payment/webhook/stripe", content=b"{}", headers={"Stripe-Signature": "sig"})
    assert r_unpaid.status_code == 200
    assert r_unpaid.json()["status"] == "ignored_unpaid"

    # 2. Missing amount_total must be rejected
    none_amt_event = {
        "id": f"evt_sub_noneamt_{uuid.uuid4().hex[:8]}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_sub_noneamt_1",
                "mode": "subscription",
                "status": "complete",
                "payment_status": "paid",
                "amount_total": None,
                "currency": "usd",
                "subscription": "sub_noneamt_1",
                "metadata": {"purchase_type": "user_subscription", "user_id": uid, "plan_id": "pro", "billing_cycle": "monthly"},
            }
        },
    }
    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda *a, **kw: none_amt_event)
    r_none = await client.post("/api/v1/payment/webhook/stripe", content=b"{}", headers={"Stripe-Signature": "sig"})
    assert r_none.status_code == 200
    assert r_none.json()["status"] == "amount_mismatch"

    # 3. Valid paid session succeeds without UnboundLocalError and sanitizes payload
    evt_id = f"evt_sub_ok_{uuid.uuid4().hex[:8]}"
    ok_event = {
        "id": evt_id,
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_sub_ok_1",
                "mode": "subscription",
                "status": "complete",
                "payment_status": "paid",
                "amount_total": 1900,
                "currency": "usd",
                "customer_email": "testbuyer@gmail.com",
                "customer_details": {"phone": "+15550001111", "email": "testbuyer@gmail.com"},
                "subscription": "sub_ok_1",
                "metadata": {"purchase_type": "user_subscription", "user_id": uid, "plan_id": "pro", "billing_cycle": "monthly"},
            }
        },
    }
    monkeypatch.setattr(stripe.Webhook, "construct_event", lambda *a, **kw: ok_event)
    r_ok = await client.post("/api/v1/payment/webhook/stripe", content=b"{}", headers={"Stripe-Signature": "sig"})
    assert r_ok.status_code == 200

    db.expire_all()
    user = await db.get(User, uuid.UUID(uid))
    assert user.subscription_tier == "pro"
    sub_evt = await db.scalar(select(SubscriptionEvent).where(SubscriptionEvent.provider_event_id == "stripe_checkout:cs_sub_ok_1"))
    assert sub_evt is not None
    assert "customer_details" not in (sub_evt.payload or {}).get("data", {}).get("object", {})


@pytest.mark.asyncio
async def test_razorpay_subscription_charged_rejects_uncaptured_and_underpaid(
    client: AsyncClient, auth_client: AsyncClient, db: AsyncSession, monkeypatch
):
    me = (await auth_client.get("/api/v1/auth/me")).json()
    uid = me["id"]
    secret = "whsec_rzp_sub_123"
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", secret)

    def _post_rzp(payload_dict: dict, evt_id: str):
        raw = json.dumps(payload_dict).encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        return client.post(
            "/api/v1/payment/webhook/razorpay",
            content=raw,
            headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": evt_id},
        )

    # Uncaptured status
    r1 = await _post_rzp({
        "event": "subscription.charged",
        "payload": {
            "subscription": {"entity": {"id": "sub_rz_1", "notes": {"user_id": uid, "plan_id": "pro", "billing_cycle": "monthly"}}},
            "payment": {"entity": {"id": "pay_rz_1", "status": "authorized", "amount": 160000, "currency": "INR"}},
        },
    }, f"evt_rz_uncap_{uuid.uuid4().hex[:6]}")
    assert r1.status_code == 200
    assert r1.json()["status"] == "ignored_uncaptured"

    # Underpaid amount
    r2 = await _post_rzp({
        "event": "subscription.charged",
        "payload": {
            "subscription": {"entity": {"id": "sub_rz_2", "notes": {"user_id": uid, "plan_id": "extreme", "billing_cycle": "monthly"}}},
            "payment": {"entity": {"id": "pay_rz_2", "status": "captured", "amount": 100, "currency": "INR"}},
        },
    }, f"evt_rz_under_{uuid.uuid4().hex[:6]}")
    assert r2.status_code == 200
    assert r2.json()["status"] == "amount_mismatch"


@pytest.mark.asyncio
async def test_payment_engine_blocks_mock_and_deduplicates_in_db(db: AsyncSession, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "ALLOW_MOCK_PAYMENTS", False)

    eng1 = PaymentEngine()
    with pytest.raises(PaymentConfigurationError):
        eng1.get_adapter(provider="mock", custom_env={"ENVIRONMENT": "development"})

    eng2 = PaymentEngine()
    env = {"ENVIRONMENT": "development", "ALLOW_MOCK_PAYMENTS": "true"}
    body = json.dumps({"id": "evt_db_dedup_001", "type": "payment.captured", "data": {"object": {"metadata": {"order_id": "ord_1"}, "amount_total": 1000}}}).encode("utf-8")
    r1 = await eng1.process_webhook("mock", body, {}, custom_env=env, db=db)
    r2 = await eng2.process_webhook("mock", body, {}, custom_env=env, db=db)
    assert r1["status"] == "processed"
    assert r2["status"] == "already_processed"


@pytest.mark.asyncio
async def test_razorpay_subscription_unconfigured_returns_503_not_attribute_error(
    auth_client: AsyncClient, db: AsyncSession, monkeypatch
):
    from fastapi import HTTPException
    from app.services.subscription_service import SubscriptionService

    me = (await auth_client.get("/api/v1/auth/me")).json()
    user = await db.get(User, uuid.UUID(me["id"]))
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "")
    monkeypatch.setattr(settings, "ALLOW_MOCK_PAYMENTS", False)

    svc = SubscriptionService(db)
    with pytest.raises(HTTPException) as exc:
        await svc.initiate_subscription_checkout(user, plan_id="pro", billing_cycle="monthly", gateway="razorpay")
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_zero_total_order_initiate_creates_license(auth_client: AsyncClient, db: AsyncSession):
    cat = Category(name="Free Cat", slug=f"free-cat-{uuid.uuid4().hex[:6]}")
    db.add(cat)
    await db.flush()
    tmpl = Template(
        title="Free Template",
        slug=f"free-tmpl-{uuid.uuid4().hex[:6]}",
        short_description="Free",
        description="Free template",
        price=Decimal("0.00"),
        is_free=True,
        thumbnail_url="https://example.com/thumb-free.png",
        status=TemplateStatus.PUBLISHED,
        framework=TemplateFramework.HTML,
        category_id=cat.id,
        download_assets={"zip": "https://example.com/free.zip"},
    )
    db.add(tmpl)
    await db.commit()

    ord_res = await auth_client.post("/api/v1/orders", json={"items": [{"template_id": str(tmpl.id), "license_type": "regular"}]})
    assert ord_res.status_code == 201
    order_id = ord_res.json()["id"]

    init_res = await auth_client.post("/api/v1/payment/initiate", json={"order_id": order_id, "gateway": "stripe"})
    assert init_res.status_code == 200
    assert init_res.json()["gateway_order_id"] == "free_completed"

    lic = await db.scalar(select(License).where(License.order_id == uuid.UUID(order_id)))
    assert lic is not None


@pytest.mark.asyncio
async def test_admin_stripe_transfer_blocks_after_refund_and_buyer_blocked_from_payout_account(
    auth_client: AsyncClient, admin_client: AsyncClient, db: AsyncSession
):
    # 1. Buyer cannot update /auth/payout-account
    res_buyer = await auth_client.put(
        "/api/v1/auth/payout-account",
        json={
            "payout_bank_name": "HDFC",
            "payout_account_number": "123456789012",
            "payout_ifsc_code": "HDFC0001234",
            "payout_account_holder_name": "Test Buyer",
        },
    )
    assert res_buyer.status_code == 403

    # 2. Admin Stripe Connect transfer blocks if earning was refunded
    seller = User(email=f"sel_{uuid.uuid4().hex[:6]}@example.com", username=f"sel_{uuid.uuid4().hex[:6]}", role=UserRole.SELLER, is_active=True, is_email_verified=True)
    buyer = User(email=f"buy_{uuid.uuid4().hex[:6]}@example.com", username=f"buy_{uuid.uuid4().hex[:6]}", role=UserRole.BUYER, is_active=True, is_email_verified=True)
    cat = Category(name="Payout Cat", slug=f"payout-cat-{uuid.uuid4().hex[:6]}")
    db.add_all([seller, buyer, cat])
    await db.flush()

    tmpl = Template(
        title="Paid Payout Template",
        slug=f"paid-payout-{uuid.uuid4().hex[:6]}",
        short_description="Paid",
        description="Paid",
        price=Decimal("50.00"),
        thumbnail_url="https://example.com/thumb-paid.png",
        status=TemplateStatus.PUBLISHED,
        framework=TemplateFramework.HTML,
        category_id=cat.id,
        seller_id=seller.id,
    )
    db.add(tmpl)
    await db.flush()
    order = Order(user_id=buyer.id, order_number=f"ORD-{uuid.uuid4().hex[:6]}", subtotal=Decimal("50.00"), tax=Decimal("0.00"), total=Decimal("50.00"), status=OrderStatus.COMPLETED)
    db.add(order)
    await db.flush()
    item = OrderItem(order_id=order.id, template_id=tmpl.id, price=Decimal("50.00"), license_type="regular")
    db.add(item)
    await db.flush()

    earning = CreatorEarning(
        order_id=order.id,
        order_item_id=item.id,
        template_id=tmpl.id,
        creator_id=seller.id,
        gross_amount=Decimal("50.00"),
        platform_commission_percent=Decimal("0.00"),
        platform_fee=Decimal("0.00"),
        platform_commission_amount=Decimal("0.00"),
        net_creator_earning=Decimal("50.00"),
        creator_net_amount=Decimal("50.00"),
        currency="USD",
        settlement_mode="platform",
        holding_until=datetime.now(timezone.utc) - timedelta(days=1),
        available_at=datetime.now(timezone.utc) - timedelta(days=1),
        status=EarningStatus.REFUNDED,
    )
    w_req = WithdrawalRequest(
        seller_id=seller.id,
        amount=Decimal("50.00"),
        status=WithdrawalStatus.PENDING,
        bank_name="Stripe Connect",
        account_number="acct_mock_123456",
        ifsc_code="STRIPE-CONNECT",
        account_holder_name="Seller",
    )
    db.add_all([earning, w_req])
    await db.commit()

    exec_res = await admin_client.post(f"/api/v1/payouts/admin/withdrawals/{w_req.id}/stripe-transfer")
    assert exec_res.status_code == 400
    assert "Insufficient seller balance" in exec_res.json()["detail"]


@pytest.mark.asyncio
async def test_purchase_plan_verify_razorpay_upgrades_user_without_datetime_error(
    auth_client: AsyncClient, db: AsyncSession, monkeypatch
):
    """POST /payment/purchase-plan followed by /payment/verify must fulfill Extreme plan cleanly."""
    from app.models.user import User

    monkeypatch.setattr(settings, "ALLOW_MOCK_PAYMENTS", True)
    init_res = await auth_client.post(
        "/api/v1/payment/purchase-plan",
        json={"plan_id": "extreme", "billing_cycle": "annual", "gateway": "razorpay"},
    )
    assert init_res.status_code == 200, init_res.text
    init_data = init_res.json()

    verify_res = await auth_client.post(
        "/api/v1/payment/verify",
        json={
            "order_id": init_data["order_id"],
            "gateway": "razorpay",
            "gateway_order_id": init_data["gateway_order_id"],
            "gateway_payment_id": "pay_mock_plan_123",
            "gateway_signature": "mock_sig",
        },
    )
    assert verify_res.status_code == 200, verify_res.text
    assert verify_res.json()["success"] is True

    me = (await auth_client.get("/api/v1/auth/me")).json()
    assert me["subscription_tier"] == "extreme"
    assert me["ai_credits"] == 500


@pytest.mark.asyncio
async def test_downgrade_closes_storefront_but_keeps_marketplace_sales(
    client: AsyncClient, db: AsyncSession,
):
    """Downgrading disables storefront checkout while retaining marketplace orders."""
    import uuid
    from decimal import Decimal
    from sqlalchemy import select
    from app.models.user import User, UserRole
    from app.models.category import Category
    from app.models.template import Template, TemplateStatus
    from app.services.entitlement_service import (
        EXTREME_PAUSE_REASON,
        sync_extreme_seller_templates,
    )

    seller_slug = f"extremeseller{uuid.uuid4().hex[:8]}"
    seller = User(
        id=uuid.uuid4(),
        email=f"{seller_slug}@example.com",
        username=seller_slug,
        hashed_password="hashed",
        full_name="Extreme Seller",
        role=UserRole.USER,
        subscription_tier="extreme",
    )
    cat = Category(
        id=uuid.uuid4(),
        name=f"SaaS-{uuid.uuid4().hex[:6]}",
        slug=f"saas-{uuid.uuid4().hex[:6]}",
    )
    db.add_all([seller, cat])
    await db.flush()

    tpl = Template(
        id=uuid.uuid4(),
        seller_id=seller.id,
        category_id=cat.id,
        title="Extreme Market Kit",
        slug=f"extreme-market-kit-{uuid.uuid4().hex[:8]}",
        short_description="Marketplace template",
        description="Marketplace template description",
        price=Decimal("49.00"),
        thumbnail_url="https://example.com/thumb.png",
        status=TemplateStatus.PUBLISHED,
        is_marketplace=True,
        is_deleted=False,
        tags=["retailed", "extreme-creator"],
    )
    db.add(tpl)
    await db.commit()

    # 0. Active Extreme: visible in both Marketplace and Storefront
    mkt_active = await client.get("/api/v1/templates", params={"search": tpl.title})
    assert mkt_active.status_code == 200, mkt_active.text
    assert any(item["id"] == str(tpl.id) for item in mkt_active.json().get("items", []))

    sf_active = await client.get(f"/api/v1/creator/storefront/{seller_slug}")
    assert sf_active.status_code == 200, sf_active.text
    assert any(item["id"] == str(tpl.id) for item in sf_active.json().get("templates", []))

    # An existing marketplace listing stays sellable. Storefront-only inventory pauses.
    private_listing = Template(
        seller_id=seller.id, category_id=cat.id, title="Store only", slug=f"store-{uuid.uuid4().hex}",
        short_description="Store only", description="Store only", price=Decimal("25.00"),
        thumbnail_url=tpl.thumbnail_url, status=TemplateStatus.PUBLISHED, is_marketplace=False,
    )
    db.add(private_listing)
    await db.flush()
    seller.subscription_tier = "free"
    assert await sync_extreme_seller_templates(db, seller) == 1
    await db.commit()
    assert private_listing.status == TemplateStatus.SUSPENDED
    assert private_listing.rejection_reason == EXTREME_PAUSE_REASON
    assert tpl.status == TemplateStatus.PUBLISHED
    mkt = await client.get("/api/v1/templates", params={"search": tpl.title})
    assert any(item["id"] == str(tpl.id) for item in mkt.json()["items"])
    assert (await client.get(f"/api/v1/creator/storefront/{seller_slug}")).status_code == 404
    options = await client.get(f"/api/v1/creator/checkout-options/{seller_slug}")
    assert options.status_code == 200 and "templates" not in options.json()
    buyer = User(email="buyer-after-downgrade@example.com", username="buyer-free", role=UserRole.BUYER,
                 is_active=True, is_email_verified=True)
    db.add(buyer)
    await db.commit()
    from app.core.security import create_access_token
    headers = {"Authorization": "Bearer " + create_access_token(subject=str(buyer.id))}
    payload = {"items": [{"template_id": str(tpl.id)}], "marketplace_cart_checkout": True}
    order = await client.post("/api/v1/orders", headers=headers, json=payload)
    assert order.status_code in (200, 201), order.text
    payload.update(creator_slug=seller_slug, marketplace_cart_checkout=False)
    assert (await client.post("/api/v1/orders", headers=headers, json=payload)).status_code == 404
    seller.subscription_tier = "extreme"
    assert await sync_extreme_seller_templates(db, seller) == 1
    await db.commit()
    assert private_listing.status == TemplateStatus.PUBLISHED
    assert tpl.status == TemplateStatus.PUBLISHED

    mkt_restored = await client.get("/api/v1/templates", params={"search": tpl.title})
    assert mkt_restored.status_code == 200, mkt_restored.text
    assert any(item["id"] == str(tpl.id) for item in mkt_restored.json().get("items", []))

    sf_restored = await client.get(f"/api/v1/creator/storefront/{seller_slug}")
    assert sf_restored.status_code == 200, sf_restored.text
    assert any(item["id"] == str(tpl.id) for item in sf_restored.json().get("templates", []))


@pytest.mark.asyncio
async def test_deployment_env_vars_encrypted_masked_and_owner_only(
    client: AsyncClient, db: AsyncSession
):
    """Deployment secret keys must be encrypted at rest, masked in owner responses, and inaccessible to other users."""
    from app.models.deployment import Deployment
    from app.models.user import User, UserRole
    from app.core.security import create_access_token

    owner = User(
        id=uuid.uuid4(),
        email=f"deploy-owner-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="hashed",
        full_name="Deploy Owner",
        role=UserRole.USER,
        is_email_verified=True,
    )
    other = User(
        id=uuid.uuid4(),
        email=f"deploy-other-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="hashed",
        full_name="Other User",
        role=UserRole.USER,
        is_email_verified=True,
    )
    db.add_all([owner, other])
    await db.flush()

    dep = Deployment(
        id=uuid.uuid4(),
        user_id=owner.id,
        site_id=f"SITE-{uuid.uuid4().hex[:6].upper()}",
        project_name="Tea Shop Deploy",
        subdomain=f"tea-{uuid.uuid4().hex[:6]}",
        provider="local",
        status="live",
        env_vars={"__creator_branding__": {"brand_name": "Tea House"}},
    )
    db.add(dep)
    await db.commit()

    owner_headers = {"Authorization": f"Bearer {create_access_token(owner.id)}"}
    other_headers = {"Authorization": f"Bearer {create_access_token(other.id)}"}

    # 1. Owner updates Stripe secret & publishable keys
    patch_res = await client.patch(
        f"/api/v1/deployments/{dep.id}/env",
        json={
            "env_vars": {
                "STRIPE_SECRET_KEY": "sk_live_secret_9876",
                "VITE_STRIPE_PUBLISHABLE_KEY": "pk_live_1234",
            }
        },
        headers=owner_headers,
    )
    assert patch_res.status_code == 200, patch_res.text
    assert patch_res.json()["env_vars"]["STRIPE_SECRET_KEY"] in ("********", "••••••••••••")
    assert patch_res.json()["env_vars"]["VITE_STRIPE_PUBLISHABLE_KEY"] in ("********", "pk_live_1234")

    # 2. Verify DB stores encrypted secret and preserves __creator_branding__
    await db.refresh(dep)
    assert dep.env_vars["STRIPE_SECRET_KEY"].startswith("enc::")
    assert dep.env_vars["__creator_branding__"]["brand_name"] == "Tea House"

    # 3. Owner full-details returns masked secret
    owner_det = await client.get(f"/api/v1/deployments/{dep.id}/full-details", headers=owner_headers)
    assert owner_det.status_code == 200
    assert owner_det.json()["is_owner"] is True
    assert owner_det.json()["env_vars"]["STRIPE_SECRET_KEY"] == "••••••••••••"

    # 4. Another user cannot view or edit the owner's keys
    other_det = await client.get(f"/api/v1/deployments/{dep.id}/full-details", headers=other_headers)
    assert other_det.status_code == 404
    other_patch = await client.patch(
        f"/api/v1/deployments/{dep.id}/env",
        json={"env_vars": {"STRIPE_SECRET_KEY": "hacked"}},
        headers=other_headers,
    )
    assert other_patch.status_code == 404


@pytest.mark.asyncio
async def test_fix_deployment_checklist_item_deducts_15_tokens_and_updates_html(
    client: AsyncClient, db: AsyncSession, tmp_path
):
    """POST /deployments/{id}/fix-checklist-item must deduct 15 tokens and patch the deployed index.html."""
    from pathlib import Path
    from app.models.deployment import Deployment
    from app.models.user import User, UserRole
    from app.core.security import create_access_token

    owner = User(
        id=uuid.uuid4(),
        email=f"chk-owner-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="hashed",
        full_name="Checklist Owner",
        role=UserRole.USER,
        is_email_verified=True,
        ai_credits=25,
    )
    db.add(owner)
    await db.flush()

    site_id = f"SITE-{uuid.uuid4().hex[:6].upper()}"
    dep = Deployment(
        id=uuid.uuid4(),
        user_id=owner.id,
        site_id=site_id,
        project_name="Checklist Demo",
        subdomain=f"chk-{uuid.uuid4().hex[:6]}",
        provider="local",
        status="live",
    )
    db.add(dep)
    await db.commit()

    static_dir = Path(__file__).resolve().parents[1] / "static" / "deployments" / site_id / "current"
    static_dir.mkdir(parents=True, exist_ok=True)
    idx = static_dir / "index.html"
    idx.write_text("<html><head><title>Test</title></head><body><h1>Hi</h1></body></html>", encoding="utf-8")

    headers = {"Authorization": f"Bearer {create_access_token(owner.id)}"}
    try:
        res = await client.post(
            f"/api/v1/deployments/{dep.id}/fix-checklist-item",
            json={"item_id": "chk-viewport"},
            headers=headers,
        )
        assert res.status_code == 200, res.text
        assert res.json()["ai_credits"] == 10
        assert 'name="viewport"' in idx.read_text(encoding="utf-8")

        # Second call with only 10 tokens remaining must fail with 402
        res2 = await client.post(
            f"/api/v1/deployments/{dep.id}/fix-checklist-item",
            json={"item_id": "chk-seo"},
            headers=headers,
        )
        assert res2.status_code == 402
    finally:
        import shutil
        shutil.rmtree(static_dir.parent, ignore_errors=True)
