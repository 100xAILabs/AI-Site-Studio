"""Exercise subscription APIs and signed callbacks with isolated provider transports."""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import stripe
from sqlalchemy import select

from app.core.config import settings, Settings
from app.models.subscription import UserSubscription
from app.models.user import User
from app.services.entitlement_service import EntitlementService, add_months, as_utc

SUB = "/api/v1/subscriptions"
WEBHOOK = "/api/v1/payment/webhook/"
SECRET = "local-signature-fixture"


async def deliver(client, provider, name, obj, event_id):
    data = ({"id": event_id, "object": "event", "type": name, "data": {"object": obj}}
            if provider == "stripe" else {"event": name, "payload": obj})
    body = json.dumps(data).encode()
    ts = str(int(time.time()))
    signed = ts.encode() + b"." + body if provider == "stripe" else body
    sig = hmac.new(SECRET.encode(), signed, hashlib.sha256).hexdigest()
    headers = ({"Stripe-Signature": f"t={ts},v1={sig}"} if provider == "stripe" else
               {"X-Razorpay-Event-Id": event_id, "X-Razorpay-Signature": sig})
    result = await client.post(WEBHOOK + provider, content=body, headers=headers)
    assert result.status_code == 200, result.text
    return result.json()


async def activate_stripe(client, db, monkeypatch, plan="pro", cycle="monthly"):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_local")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setattr(stripe.Customer, "create", lambda **kw: SimpleNamespace(id="cus_local"))
    create = Mock(return_value=SimpleNamespace(id="cs_local", url="https://checkout.stripe.com/local"))
    monkeypatch.setattr(stripe.checkout.Session, "create", create)
    request = {"plan_id": plan, "billing_cycle": cycle, "gateway": "stripe"}
    init = await client.post(SUB + "/checkout", json=request)
    assert init.status_code == 200, init.text
    params = create.call_args.kwargs
    price = params["line_items"][0]["price_data"]
    assert price["recurring"]["interval"] == ("month" if cycle == "monthly" else "year")
    checkout = {"id": "cs_local", "mode": "subscription", "status": "complete", "payment_status": "paid",
                "amount_total": price["unit_amount"], "currency": "usd", "subscription": "sub_local",
                "metadata": params["metadata"], "client_reference_id": params["client_reference_id"]}
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda sid: checkout)
    confirm = await client.post(SUB + "/verify-stripe-session/cs_local")
    assert confirm.json()["status"] == "success", confirm.text
    await deliver(client, "stripe", "checkout.session.completed", checkout, "evt_checkout")
    return await db.scalar(select(User)), await db.scalar(select(UserSubscription))


@pytest.mark.parametrize("topups", [0, 40])
async def test_initial_invoice_and_genuine_renewal(auth_client, db, monkeypatch, topups):
    user, sub = await activate_stripe(auth_client, db, monkeypatch)
    assert user.ai_credits == 150
    user.purchased_ai_credits = topups
    user.ai_credits = 127 + topups
    await db.commit()
    monkeypatch.setattr(stripe.Subscription, "modify", lambda sid, **kw: {"id": sid, **kw})
    assert (await auth_client.post(SUB + "/cancel")).json()["status"] == "cancellation_scheduled"
    invoice = {"id": "in_first", "subscription": "sub_local", "billing_reason": "subscription_create",
               "paid": True, "amount_paid": 1900, "currency": "usd"}
    await deliver(auth_client, "stripe", "invoice.payment_succeeded", invoice, "evt_first")
    await db.refresh(user)
    assert user.ai_credits == 127 + topups and not user.auto_renew and sub.cancel_at_period_end
    assert (await auth_client.post(SUB + "/reactivate")).json()["status"] == "reactivated"
    start = datetime.now(timezone.utc) + timedelta(days=30)
    period = {"start": int(start.timestamp()), "end": int(add_months(start, 1).timestamp())}
    invoice.update(id="in_next", billing_reason="subscription_cycle", lines={"data": [{"period": period}]})
    await deliver(auth_client, "stripe", "invoice.payment_succeeded", invoice, "evt_next")
    await db.refresh(user)
    assert user.ai_credits == 150 + topups
    user.ai_credits -= 12
    await db.commit()
    await deliver(auth_client, "stripe", "invoice.paid", invoice, "evt_next_duplicate")
    await deliver(auth_client, "stripe", "invoice.paid", dict(invoice, id="in_same_cycle"), "evt_same_period")
    await db.refresh(user)
    assert user.ai_credits == 138 + topups
    assert user.purchased_ai_credits == topups


async def test_stripe_provider_failure_preserves_state(auth_client, db, monkeypatch):
    user, sub = await activate_stripe(auth_client, db, monkeypatch)
    modify = Mock(side_effect=RuntimeError("provider unavailable"))
    monkeypatch.setattr(stripe.Subscription, "modify", modify)
    assert (await auth_client.post(SUB + "/cancel")).status_code == 502
    assert user.auto_renew and not sub.cancel_at_period_end
    modify.side_effect = None
    modify.return_value = {"id": "sub_local", "cancel_at_period_end": True}
    assert (await auth_client.post(SUB + "/cancel")).status_code == 200
    modify.side_effect = RuntimeError("outage")
    assert (await auth_client.post(SUB + "/reactivate")).status_code == 502
    assert not user.auto_renew and sub.cancel_at_period_end


async def test_annual_allowance_and_expiry(auth_client, db, monkeypatch):
    user, sub = await activate_stripe(auth_client, db, monkeypatch, "extreme", "annual")
    start = datetime(2024, 1, 31, 12, tzinfo=timezone.utc)
    sub.current_period_start, sub.current_period_end = start, add_months(start, 12)
    user.ai_credits, user.purchased_ai_credits = 20, 8
    await db.commit()
    service = EntitlementService(db)
    await service.refresh_annual_allowance(user, add_months(start, 1) - timedelta(seconds=1))
    assert user.ai_credits == 20
    await service.refresh_annual_allowance(user, add_months(start, 1))
    assert user.ai_credits == 508
    user.ai_credits = 310
    await db.commit()
    await service.refresh_annual_allowance(user, add_months(start, 1) + timedelta(days=2))
    assert user.ai_credits == 310
    await service.refresh_annual_allowance(user, add_months(start, 9))
    assert user.ai_credits == 508
    user.subscription_expires_at = sub.current_period_end
    await db.commit()
    summary = (await auth_client.get(SUB + "/my-subscription")).json()
    assert summary["plan"] == "free" and summary["available_credits"] == 8


@pytest.mark.parametrize("plan,cycle,paise,credits", [
    ("pro", "monthly", 180000, 150), ("pro", "annual", 1800000, 150),
    ("extreme", "monthly", 450000, 500), ("extreme", "annual", 4500000, 500),
])
async def test_razorpay_mandate(auth_client, db, monkeypatch, plan, cycle, paise, credits):
    import razorpay
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_local")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "fixture")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    gateway = Mock()
    gateway.plan.create.return_value = {"id": "plan_fixture"}
    gateway.subscription.create.return_value = {"id": "sub_fixture"}
    monkeypatch.setattr(razorpay, "Client", lambda **kw: gateway)
    request = {"gateway": "razorpay", "plan_id": plan, "billing_cycle": cycle}
    catalog = (await auth_client.get(SUB + "/plans")).json()["plans"]
    assert next(p for p in catalog if p["id"] == plan)[cycle + "_price_inr"] * 100 == paise
    gateway.subscription.create.side_effect = RuntimeError("mandate failed")
    assert (await auth_client.post(SUB + "/checkout", json=request)).status_code == 502
    gateway.order.create.assert_not_called()
    gateway.subscription.create.side_effect = None
    checkout = await auth_client.post(SUB + "/checkout", json=request)
    assert checkout.json()["subscription_id"] == "sub_fixture"
    assert checkout.json()["amount"] == gateway.plan.create.call_args.args[0]["item"]["amount"] == paise
    status = SUB + "/razorpay-status/sub_fixture"
    assert (await auth_client.get(status)).json()["status"] == "pending"
    mandate = {"id": "sub_fixture", "notes": gateway.subscription.create.call_args.args[0]["notes"]}
    payment = {"id": "pay_first", "amount": paise, "currency": "INR", "status": "captured"}
    payload = {"subscription": {"entity": mandate}, "payment": {"entity": payment}}
    await deliver(auth_client, "razorpay", "subscription.charged", payload, "ev1")
    assert (await auth_client.get(status)).json()["status"] == "active"
    user = await db.scalar(select(User))
    assert user.ai_credits == credits and user.auto_renew
    user.ai_credits = 127
    await db.commit()
    await deliver(auth_client, "razorpay", "subscription.charged", payload, "ev2")
    assert user.ai_credits == 127
    payment["id"] = "pay_next"
    await deliver(auth_client, "razorpay", "subscription.charged", payload, "ev3")
    assert user.ai_credits == credits
    gateway.subscription.cancel.return_value = {"id": "sub_fixture"}
    assert (await auth_client.post(SUB + "/cancel")).status_code == 200
    gateway.subscription.cancel.assert_called_once_with("sub_fixture", {"cancel_at_cycle_end": 1})
    assert not user.auto_renew and user.subscription_tier == plan
    assert (await auth_client.post(SUB + "/reactivate")).status_code == 409
    await deliver(auth_client, "razorpay", "subscription.cancelled", payload, "ev4")
    assert user.subscription_tier == "free"


async def test_failed_renewal_and_recovery(auth_client, db, monkeypatch):
    user, sub = await activate_stripe(auth_client, db, monkeypatch)
    invoice = {"id": "in_2", "billing_reason": "subscription_cycle",
               "parent": {"subscription_details": {"subscription": "sub_local"}}}
    await deliver(auth_client, "stripe", "invoice.payment_failed", invoice, "fail")
    grace = sub.grace_period_end
    assert grace and sub.status == "past_due"
    await deliver(auth_client, "stripe", "invoice.payment_failed", invoice, "fail_again")
    # SQLite drops timezone metadata on reload. Compare the actual UTC instants.
    assert as_utc(sub.grace_period_end) == as_utc(grace)
    invoice.update(status="paid", amount_paid=1900, currency="usd")
    await deliver(auth_client, "stripe", "invoice.paid", invoice, "recovered")
    assert sub.status == "active" and sub.grace_period_end is None
    await deliver(auth_client, "stripe", "invoice.payment_failed", invoice, "delayed_failure")
    assert sub.status == "active" and sub.grace_period_end is None
    await deliver(auth_client, "stripe", "customer.subscription.deleted", {"id": "sub_local"}, "deleted")
    assert user.subscription_tier == "free" and not user.auto_renew


async def test_prevent_second_plan_and_cancel_to_free(auth_client, db, monkeypatch):
    user, sub = await activate_stripe(auth_client, db, monkeypatch)
    request = {"gateway": "stripe", "plan_id": "extreme", "billing_cycle": "annual"}
    assert (await auth_client.post(SUB + "/checkout", json=request)).status_code == 409
    monkeypatch.setattr(stripe.Subscription, "modify", lambda sid, **kw: {"id": sid, **kw})
    request["plan_id"] = "free"
    assert (await auth_client.post(SUB + "/checkout", json=request)).json()["status"] == "cancellation_scheduled"
    assert user.subscription_tier == "pro" and sub.cancel_at_period_end and not user.auto_renew


async def test_unconfigured_gateways_do_not_simulate_success(auth_client):
    for gateway in ("stripe", "razorpay"):
        result = await auth_client.post(SUB + "/checkout", json={"plan_id": "pro", "gateway": gateway})
        assert result.status_code == 503
    assert (await auth_client.get(SUB + "/my-subscription")).json()["plan"] == "free"


def test_local_live_keys_disabled():
    cfg = Settings(_env_file=None, ENVIRONMENT="development", STRIPE_SECRET_KEY="sk_live_fixture",
                   RAZORPAY_KEY_ID="rzp_test_local")
    assert not cfg.STRIPE_SECRET_KEY and cfg.RAZORPAY_KEY_ID == "rzp_test_local"


async def test_razorpay_partial_refunds_and_duplicate(client, db, monkeypatch):
    from tests.test_webhooks_hardening import _seed_test_order
    from app.models.payment import PaymentStatus
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", SECRET)
    _, _, order, payment = await _seed_test_order(db)
    payment.gateway_payment_id = "pay_refund"
    payment.status = PaymentStatus.CAPTURED
    await db.commit()
    for event, refund_id in [("e1", "r1"), ("e2", "r1"), ("e3", "r2")]:
        payload = {"refund": {"entity": {"id": refund_id, "amount": 245000, "payment_id": "pay_refund"}}}
        await deliver(client, "razorpay", "refund.processed", payload, event)
        await db.refresh(payment)
        assert payment.status == (PaymentStatus.REFUNDED if event == "e3" else PaymentStatus.CAPTURED)


async def test_open_dispute_then_final_loss(client, db, monkeypatch):
    from tests.test_webhooks_hardening import _seed_test_order
    from app.models.payment import PaymentStatus, PaymentGateway
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET)
    _, _, order, payment = await _seed_test_order(db)
    payment.gateway_payment_id = "pi_disputed"
    payment.gateway = PaymentGateway.STRIPE
    payment.status = PaymentStatus.CAPTURED
    await db.commit()
    obj = {"id": "dp_1", "payment_intent": "pi_disputed", "amount": 490000, "status": "needs_response"}
    await deliver(client, "stripe", "charge.dispute.created", obj, "evt_open")
    assert payment.status == PaymentStatus.CAPTURED
    await deliver(client, "stripe", "charge.dispute.closed", dict(obj, status="lost"), "evt_lost")
    assert payment.status == PaymentStatus.REFUNDED


async def test_one_time_order_cannot_be_reactivated(auth_client, db):
    user = await db.scalar(select(User))
    user.subscription_tier = "pro"
    db.add(UserSubscription(user_id=user.id, plan_id="pro", status="active", payment_provider="razorpay"))
    await db.commit()
    assert (await auth_client.post(SUB + "/reactivate")).status_code == 409
    assert not (await auth_client.get(SUB + "/my-subscription")).json()["auto_renew"]
