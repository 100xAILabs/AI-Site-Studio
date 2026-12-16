"""
Payment routes — Razorpay and Stripe payment initiation and verification.
"""

import asyncio
import hashlib
import hmac
import logging
import re
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Any

ALLOWED_PAYLOAD_KEYS = {
    "id", "object", "type", "event", "status", "amount", "amount_received",
    "amount_paid", "amount_refunded", "currency", "method", "created",
    "created_at", "order_id", "payment_intent", "subscription",
    "subscription_id", "invoice", "captured", "error_code", "error_reason",
    "payment_status", "mode", "livemode", "billing_reason"
}
CONTAINER_KEYS = {"data", "object", "payload", "payment", "order", "subscription", "entity"}

def sanitize_gateway_payload(payload: Any) -> Any:
    """Filter provider event payload to only keep allowlisted transaction metadata (F-25)."""
    if isinstance(payload, dict):
        sanitized = {}
        for k, v in payload.items():
            if k in CONTAINER_KEYS and isinstance(v, (dict, list)):
                sanitized[k] = sanitize_gateway_payload(v)
            elif k in ALLOWED_PAYLOAD_KEYS:
                sanitized[k] = sanitize_gateway_payload(v) if isinstance(v, (dict, list)) else v
        return sanitized
    elif isinstance(payload, list):
        return [sanitize_gateway_payload(item) for item in payload]
    return payload

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_current_user_optional
from app.core.security import authenticate_order_checkout_token
from app.models.user import User
from app.models.order import Order, OrderItem, OrderStatus
from app.models.payment import Payment, PaymentGateway, PaymentStatus
from app.models.deployment import Deployment, Domain
from app.models.hosting_subscription import HostingSubscription
from app.models.webhook_event import WebhookEvent
from app.schemas.payment import (
    PaymentInitRequest, PaymentInitResponse,
    PaymentVerifyRequest, PaymentVerifyResponse,
    PurchaseTokensRequest,
    PurchasePlanRequest,
)
from app.services.gateway_provisioning import (  # noqa: E402 - local payload sanitizer is declared above application imports.
    is_razorpay_creator_checkout_ready,
    is_razorpay_route_account_id,
)

router = APIRouter()
logger = logging.getLogger(__name__)


def _mock_payments_allowed() -> bool:
    """Keep simulated gateway confirmations out of staging and production."""
    environment = str(settings.ENVIRONMENT or "").strip().lower()
    if environment in {"test", "testing"}:
        return True
    return environment in {"development", "local"} and bool(settings.ALLOW_MOCK_PAYMENTS)


def _require_secret(secret: Optional[str]) -> str:
    if not secret:
        logger.error("Webhook secret not configured; rejecting request")
        raise HTTPException(status_code=503, detail="Webhook not configured")
    return secret


async def _claim_event(db: AsyncSession, provider: str, event_id: str) -> bool:
    db.add(WebhookEvent(provider=provider, event_id=event_id))
    try:
        await db.flush()
        return True
    except IntegrityError:
        await db.rollback()
        return False


def _minor(amount) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1")))


def calculate_order_inr_amount(order: Order, usd_to_inr_rate: float) -> Decimal:
    """
    Accurately calculate INR amount for an order.
    If templates are in INR, use the exact template price without currency conversion
    to prevent rounding losses (e.g., ₹5 becoming ₹4.80).
    """
    # 1. Check if order or items are explicitly in INR
    is_inr = False
    if order.extra_metadata and str(order.extra_metadata.get("currency", "")).upper() == "INR":
        is_inr = True
    elif order.items and all(item.template and str(getattr(item.template, "price_currency", "USD")).upper() == "INR" for item in order.items):
        is_inr = True

    if is_inr:
        return Decimal(str(order.total)).quantize(Decimal("0.01"))

    # 2. Check individual items for mixed or INR items
    if order.items:
        total_inr = Decimal("0")
        has_inr = False
        for item in order.items:
            curr = str(getattr(item.template, "price_currency", "USD") or "USD").upper() if item.template else "USD"
            if curr == "INR":
                has_inr = True
                total_inr += Decimal(str(item.price))
            else:
                total_inr += Decimal(str(item.price)) * Decimal(str(usd_to_inr_rate))
        if has_inr:
            return total_inr.quantize(Decimal("0.01"))

    # 3. Fallback: USD order converted to INR
    raw_inr = order.total * Decimal(str(usd_to_inr_rate))

    # Anti-rounding loss guard: If seller listed at 5 INR, old frontend converted 5 / 96 = 0.05 USD.
    # 0.05 * 95.48 = 4.77 or 4.80. If order total is 0.05 (or 0.052), restore the original ₹5.00!
    if Decimal("0.045") <= order.total <= Decimal("0.055") and Decimal("4.60") <= raw_inr <= Decimal("5.10"):
        return Decimal("5.00")

    return raw_inr.quantize(Decimal("0.01"))


def creator_commission_percent(price: Decimal, currency: str, usd_to_inr_rate: float) -> Decimal:
    """Seller storefront commission: <=$50 15%, $50-$100 10%, >$100 20%."""
    amount = Decimal(str(price))
    normalized_currency = str(currency or "USD").upper()
    usd_amount = amount / Decimal(str(usd_to_inr_rate)) if normalized_currency == "INR" else amount
    if usd_amount <= Decimal("50.00"):
        return Decimal("15.00")
    if usd_amount <= Decimal("100.00"):
        return Decimal("10.00")
    return Decimal("20.00")


def build_creator_commission_snapshot(
    order: Order,
    settlement_currency: str,
    usd_to_inr_rate: float,
) -> dict:
    """Freeze per-template commission and seller net for this checkout attempt."""
    currency = str(settlement_currency or "USD").upper()
    rate = Decimal(str(usd_to_inr_rate))
    item_snapshots = {}
    total_fee = Decimal("0.00")
    for item in order.items or []:
        listed_currency = str(getattr(item.template, "price_currency", "USD") or "USD").upper()
        unit_price = Decimal(str(item.price))
        listed_amount = unit_price * Decimal(str(max(1, item.quantity or 1)))
        percent = creator_commission_percent(unit_price, listed_currency, usd_to_inr_rate)
        if currency == "INR":
            gross = listed_amount if listed_currency == "INR" else listed_amount * rate
        else:
            gross = listed_amount if listed_currency == "USD" else listed_amount / rate
        gross = gross.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        fee = (gross * percent / Decimal("100.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        item_snapshots[str(item.id)] = {
            "percent": str(percent),
            "gross": str(gross),
            "fee": str(fee),
            "currency": currency,
        }
        total_fee += fee

    return {
        "items": item_snapshots,
        "total_fee": str(total_fee.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "currency": currency,
        "usd_to_inr_rate": str(rate),
    }


_cached_rates = {}
_cached_time = 0.0


async def _resolve_order_buyer(
    request: Request,
    db: AsyncSession,
    order: Order,
    current_user: Optional[User],
) -> User:
    """Authorize the owner with either an account session or this order's guest capability."""
    if current_user:
        if current_user.id != order.user_id:
            raise HTTPException(status_code=404, detail="Order not found")
        return current_user

    auth_header = request.headers.get("authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    if not token:
        raise HTTPException(status_code=401, detail="Sign in or use the checkout session for this order.")

    guest_user = await authenticate_order_checkout_token(db, token, order.id)
    if guest_user.id != order.user_id:
        raise HTTPException(status_code=404, detail="Order not found")
    return guest_user


async def get_all_exchange_rates(force_refresh: bool = False) -> dict:
    """Fetch real-time global exchange rates for all currencies from live FX APIs."""
    import time
    import httpx
    global _cached_rates, _cached_time
    now = time.time()
    if not force_refresh and _cached_rates and (now - _cached_time < 60):
        return _cached_rates

    fallback_rates = {
        "USD": 1.0,
        "INR": 95.48,
        "EUR": 0.92,
        "GBP": 0.78,
        "CAD": 1.36,
        "AUD": 1.52,
        "JPY": 154.20,
        "SGD": 1.34,
        "AED": 3.67,
        "BRL": 5.65,
    }
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.get("https://open.er-api.com/v6/latest/USD")
            if response.status_code == 200:
                data = response.json()
                rates = data.get("rates", {})
                if rates:
                    _cached_rates = rates
                    _cached_time = now
                    return rates
            # Backup live FX provider
            backup = await client.get("https://api.frankfurter.app/latest?from=USD")
            if backup.status_code == 200:
                bdata = backup.json()
                brates = bdata.get("rates", {})
                if brates:
                    brates["USD"] = 1.0
                    _cached_rates = brates
                    _cached_time = now
                    return brates
    except Exception:
        pass

    # Never cache stale fallback rates so the next request retries live FX APIs immediately.
    return _cached_rates or fallback_rates


async def get_usd_to_inr_rate() -> float:
    """Fetch the real-time USD to INR exchange rate from open.er-api.com with fallback."""
    rates = await get_all_exchange_rates()
    return float(rates.get("INR", 95.48))


class ExchangeRateResponse(BaseModel):
    rate: float
    currency: str = "INR"


class AllRatesResponse(BaseModel):
    base: str = "USD"
    rates: dict
    symbols: dict


@router.get("/exchange-rate", response_model=ExchangeRateResponse)
async def get_exchange_rate():
    """Fetch live USD to INR exchange rate."""
    rate = await get_usd_to_inr_rate()
    return ExchangeRateResponse(rate=rate, currency="INR")


@router.get("/exchange-rates", response_model=AllRatesResponse)
async def get_exchange_rates(base: str = "USD"):
    """Fetch live real-time exchange rates for all global currencies."""
    rates = await get_all_exchange_rates()
    symbols = {
        "USD": "$",
        "INR": "₹",
        "EUR": "€",
        "GBP": "£",
        "CAD": "CA$",
        "AUD": "A$",
        "JPY": "¥",
        "SGD": "S$",
        "AED": "AED ",
        "BRL": "R$",
    }
    return AllRatesResponse(base=base.upper(), rates=rates, symbols=symbols)


@router.get("/tax-rates")
async def get_country_tax_rates():
    """Return supported country tax rates and definitions."""
    from app.api.v1.routes.orders import COUNTRY_TAX_RATES
    return {
        code: {
            "name": val["name"],
            "rate": float(val["rate"]),
            "label": val["label"]
        }
        for code, val in COUNTRY_TAX_RATES.items()
    }



@router.post("/initiate", response_model=PaymentInitResponse)
async def initiate_payment(
    data: PaymentInitRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Create a payment order with Razorpay.
    Returns Razorpay credentials needed by the frontend to open the payment modal.
    """
    order_uuid = uuid.UUID(data.order_id)
    result = await db.execute(
        select(Order)
        .options(selectinload(Order.items).selectinload(OrderItem.template))
        .where(Order.id == order_uuid)
        .with_for_update()
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    current_user = await _resolve_order_buyer(request, db, order, current_user)
    authenticated_buyer = True
    order_currency = str((order.extra_metadata or {}).get("currency") or "USD").upper()
    order_metadata = order.extra_metadata or {}
    # Only dedicated storefront checkouts use seller-direct settlement. Standard
    # marketplace listings are paid through the Site Studio platform account.
    is_creator_store_order = bool(order_metadata.get("creator_slug"))
    if is_creator_store_order and data.gateway not in (PaymentGateway.STRIPE, PaymentGateway.RAZORPAY):
        raise HTTPException(status_code=409, detail="Creator storefront checkout requires connected Stripe or Razorpay so the seller payment and Site Studio commission can be split automatically.")
    if not is_creator_store_order and data.gateway not in (PaymentGateway.STRIPE, PaymentGateway.RAZORPAY):
        raise HTTPException(
            status_code=400,
            detail="Site Studio checkout supports Razorpay and Stripe. Creator storefront payment methods are configured separately.",
        )

    creator_id_meta = (order.extra_metadata or {}).get("creator_id")
    if creator_id_meta:
        try:
            c_res = await db.execute(select(User).where(User.id == uuid.UUID(creator_id_meta)))
            c_user = c_res.scalar_one_or_none()
            if c_user and not is_creator_store_order and not getattr(c_user, "is_payout_setup_completed", False):
                # Inform creator dashboard to connect their bank / payout method
                try:
                    c_meta = dict(c_user.extra_metadata or {})
                    existing_alerts = list(c_meta.get("payout_alerts") or [])
                    new_alert = {
                        "id": str(uuid.uuid4())[:8],
                        "type": "checkout_blocked_unlinked_bank",
                        "title": "Customer Checkout Paused - Payout Setup Needed",
                        "message": f"A customer attempted to purchase from your store for Order #{order.order_number}, but checkout is paused until you connect your bank or payout method.",
                        "order_number": str(order.order_number),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                    c_meta["payout_alerts"] = [new_alert] + existing_alerts[:19]
                    c_user.extra_metadata = c_meta
                    await db.commit()
                except Exception as alert_err:
                    logger.warning("Failed to record creator alert: %s", alert_err)

                raise HTTPException(
                    status_code=400,
                    detail=f"Purchasing from {c_user.creator_brand_name or 'this creator'} is temporarily paused: creator has not connected their bank account yet."
                )
        except HTTPException:
            raise
        except Exception:
            pass
    if order.status == OrderStatus.COMPLETED or order.total == Decimal("0"):
        if order.status != OrderStatus.COMPLETED:
            order.status = OrderStatus.COMPLETED
            await _fulfill_order_licenses(db, order)
            await db.commit()
        return PaymentInitResponse(
            gateway=data.gateway,
            gateway_order_id="free_completed",
            amount=0,
            currency=order_currency,
            key_id="free",
            order_id=str(order.id),
        )
    if order.status != OrderStatus.PENDING:
        raise HTTPException(status_code=400, detail="Order is not in PENDING state")

    if data.gateway == PaymentGateway.STRIPE and order_currency != "USD":
        raise HTTPException(status_code=400, detail="Stripe checkout is configured for USD orders. Choose Razorpay for this order's currency.")
    if data.gateway == PaymentGateway.RAZORPAY and order_currency not in {"USD", "INR"}:
        raise HTTPException(status_code=400, detail="Razorpay checkout supports USD-listed and INR-listed orders only.")

    is_mock_allowed = _mock_payments_allowed()

    # Resolve seller attribution for marketplace payment routing & earning split
    seller = None
    seller_id = (order.extra_metadata or {}).get("seller_id") or (order.extra_metadata or {}).get("creator_id")
    if seller_id:
        try:
            s_uuid = uuid.UUID(str(seller_id))
            s_res = await db.execute(select(User).where(User.id == s_uuid))
            seller = s_res.scalar_one_or_none()
        except Exception:
            pass

    if not seller and order.items:
        for item in order.items:
            if item.template and item.template.seller_id:
                s_res = await db.execute(select(User).where(User.id == item.template.seller_id))
                seller = s_res.scalar_one_or_none()
                if seller:
                    seller_id = str(seller.id)
                    break

    if is_creator_store_order and not seller:
        raise HTTPException(status_code=409, detail="This storefront order has no valid seller account. Payment cannot be routed safely.")

    existing_payment_result = await db.execute(
        select(Payment).where(Payment.order_id == order.id).with_for_update()
    )
    current_payment = existing_payment_result.scalar_one_or_none()
    if (
        current_payment
        and current_payment.gateway != data.gateway
        and current_payment.status in (PaymentStatus.PENDING, PaymentStatus.AUTHORIZED, PaymentStatus.CAPTURED)
    ):
        if current_payment.status != PaymentStatus.PENDING:
            raise HTTPException(status_code=409, detail="A payment has already been authorized for this order. Wait for confirmation before retrying.")
        # Stripe Checkout sessions can be safely closed before changing methods.
        # For other open methods there is no safe remote cancellation path, so do
        # not create a second payable checkout for the same order.
        if (
            current_payment.gateway == PaymentGateway.STRIPE
            and current_payment.gateway_order_id
            and current_payment.gateway_order_id.startswith("cs_")
            and settings.STRIPE_SECRET_KEY
        ):
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY
                old_options = {}
                if is_creator_store_order and seller:
                    old_options["stripe_account"] = (seller.creator_payout_details or {}).get("stripe_account_id")
                old_session = await asyncio.to_thread(stripe.checkout.Session.retrieve, current_payment.gateway_order_id, **old_options)
                old_status = getattr(old_session, "status", None)
                if old_status == "open":
                    await asyncio.to_thread(stripe.checkout.Session.expire, current_payment.gateway_order_id)
                elif old_status != "expired":
                    raise ValueError("Stripe session is no longer open")
                current_payment.status = PaymentStatus.FAILED
                await db.flush()
            except Exception:
                raise HTTPException(status_code=409, detail="A Stripe checkout is still active for this order. Finish or cancel it before choosing another payment method.")
        else:
            raise HTTPException(
                status_code=409,
                detail="A payment attempt is already open for this order. Finish or cancel it before choosing another payment method.",
            )

    # Enforce creator storefront payment settings on the API as well as in the
    # browser. Platform-owned Site Studio orders remain limited to its own two
    # gateways above; storefront gateways must be connected by that creator.
    if is_creator_store_order and seller and settings.ENVIRONMENT != "test":
        seller_payout = dict(seller.creator_payout_details or {})
        accepted = set(seller_payout.get("enabled_methods") or [])
        if not accepted and seller.payout_method:
            accepted.add(str(seller.payout_method))
        gateway_name = str(getattr(data.gateway, "value", data.gateway)).lower()
        if gateway_name not in accepted:
            raise HTTPException(status_code=409, detail="This payment method is not enabled for the creator storefront.")
        if data.gateway == PaymentGateway.STRIPE:
            stripe_id = str(seller_payout.get("stripe_account_id") or "")
            if not (
                stripe_id.startswith("acct_")
                and seller_payout.get("stripe_details_submitted")
                and seller_payout.get("stripe_charges_enabled")
            ):
                raise HTTPException(status_code=409, detail="The creator's Stripe account is not fully connected for storefront checkout.")
        elif data.gateway == PaymentGateway.RAZORPAY:
            if not is_razorpay_creator_checkout_ready(seller, seller_payout):
                raise HTTPException(
                    status_code=409,
                    detail="The creator must complete Razorpay setup (Bank/UPI settlement or Razorpay Route linked account) before storefront checkout.",
                )
        elif data.gateway == PaymentGateway.UPI and not (
            seller.payout_razorpay_vpa or seller_payout.get("upi_id") or seller_payout.get("razorpay_vpa")
        ):
            raise HTTPException(status_code=409, detail="The creator has not configured a UPI account for this storefront.")

    # Offline bank transfers reveal creator bank details only to the authenticated
    # buyer who owns this order. Orders stay pending until the creator reconciles the
    # submitted transfer reference against the creator's bank statement.
    if data.gateway == PaymentGateway.BANK_TRANSFER:
        if not authenticated_buyer:
            raise HTTPException(status_code=401, detail="Sign in to the buyer account for this order to view bank transfer details.")
        if not seller:
            raise HTTPException(status_code=400, detail="Bank transfer is available only for creator storefront orders.")
        seller_details = dict(seller.creator_payout_details or {})
        account_number = seller.payout_account_number
        if (
            "bank" not in (seller_details.get("enabled_methods") or [])
            and "bank_transfer" not in (seller_details.get("enabled_methods") or [])
            and seller.payout_method != "bank"
        ):
            raise HTTPException(status_code=409, detail="This creator has not enabled bank transfer payments.")
        if (
            not seller.payout_bank_name
            or not account_number
            or not seller.payout_account_holder_name
            or not (seller.payout_ifsc_code or seller_details.get("iban") or seller_details.get("swift_code"))
        ):
            raise HTTPException(status_code=409, detail="This creator has not completed bank transfer setup.")

        currency = str((order.extra_metadata or {}).get("currency") or "USD").upper()[:3]
        creator_country = str(seller_details.get("country") or "").upper()
        local_currency = {"IN": "INR", "US": "USD", "GB": "GBP", "DE": "EUR", "CA": "CAD", "AU": "AUD", "SG": "SGD"}.get(creator_country)
        if local_currency and currency != local_currency and not (seller_details.get("swift_code") or seller_details.get("iban")):
            raise HTTPException(
                status_code=409,
                detail=f"This order is in {currency}, but the creator's bank is configured for {local_currency}. The creator must add valid SWIFT/BIC or IBAN details for an international transfer, or enable a compatible payment processor.",
            )
        existing_result = await db.execute(select(Payment).where(Payment.order_id == order.id).with_for_update())
        payment = existing_result.scalar_one_or_none()
        if payment and payment.gateway != PaymentGateway.BANK_TRANSFER:
            if payment.status != PaymentStatus.PENDING:
                raise HTTPException(status_code=409, detail="A different payment method has already been used for this order.")
            payment.gateway = PaymentGateway.BANK_TRANSFER
            payment.gateway_payment_id = None
            payment.gateway_signature = None
            payment.gateway_response = None
            payment.gateway_order_id = f"bank_{order.id}"
            payment.amount = order.total
            payment.currency = currency
            payment.settlement_mode = "external"
        elif payment and payment.status == PaymentStatus.FAILED:
            payment.status = PaymentStatus.PENDING
            payment.gateway_payment_id = None
            payment.gateway_signature = None
            payment.gateway_response = None
        elif not payment:
            payment = Payment(
                order_id=order.id,
                gateway=PaymentGateway.BANK_TRANSFER,
                gateway_order_id=f"bank_{order.id}",
                amount=order.total,
                currency=currency,
                settlement_mode="external",
            )
            db.add(payment)
        await db.commit()
        return PaymentInitResponse(
            gateway=PaymentGateway.BANK_TRANSFER,
            gateway_order_id=payment.gateway_order_id,
            amount=_minor(order.total),
            currency=currency,
            key_id="",
            order_id=str(order.id),
            merchant_name=seller.creator_brand_name or seller.full_name or seller.username,
            bank_transfer_details={
                "bank_name": seller.payout_bank_name,
                "account_holder_name": seller.payout_account_holder_name,
                "account_number": account_number,
                "ifsc_code": seller.payout_ifsc_code,
                "swift_code": seller_details.get("swift_code"),
                "iban": seller_details.get("iban"),
            },
        )

    # ── 1. STRIPE PAYMENT INITIATION ──
    if data.gateway == PaymentGateway.STRIPE:
        usd_amount = Decimal(str(order.total)).quantize(Decimal("0.01"))
        amount_in_cents = int(usd_amount * 100)

        existing_result = await db.execute(select(Payment).where(Payment.order_id == order.id))
        existing_payment = existing_result.scalar_one_or_none()
        if (
            existing_payment
            and existing_payment.gateway == PaymentGateway.RAZORPAY
            and existing_payment.status == PaymentStatus.PENDING
        ):
            raise HTTPException(
                status_code=409,
                detail="A Razorpay checkout is already open for this order. Finish or cancel that checkout before choosing Stripe.",
            )
        if (
            existing_payment
            and existing_payment.gateway != PaymentGateway.STRIPE
            and existing_payment.status == PaymentStatus.PENDING
        ):
            raise HTTPException(
                status_code=409,
                detail="A payment attempt is already open for this order. Finish or cancel it before choosing Stripe.",
            )
        if (
            existing_payment
            and existing_payment.gateway == PaymentGateway.STRIPE
            and existing_payment.gateway_order_id
            and existing_payment.gateway_order_id.startswith("cs_")
            and settings.STRIPE_SECRET_KEY
        ):
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY
                existing_options = {}
                if is_creator_store_order and seller:
                    existing_options["stripe_account"] = (seller.creator_payout_details or {}).get("stripe_account_id")
                existing_sess = await asyncio.to_thread(stripe.checkout.Session.retrieve, existing_payment.gateway_order_id, **existing_options)
                if getattr(existing_sess, "status", None) == "open" and getattr(existing_sess, "url", None):
                    return PaymentInitResponse(
                        gateway=PaymentGateway.STRIPE,
                        gateway_order_id=existing_sess.id,
                        amount=amount_in_cents,
                        currency="USD",
                        key_id=settings.STRIPE_PUBLISHABLE_KEY or "",
                        order_id=str(order.id),
                        checkout_url=existing_sess.url,
                    )
            except Exception as ex_s_err:
                logger.info(f"Existing Stripe session could not be reused ({ex_s_err}); creating fresh session.")

        is_stripe_configured = bool(
            settings.STRIPE_SECRET_KEY
            and not settings.STRIPE_SECRET_KEY.startswith(("sk_test_...", "your-"))
            and "mock" not in settings.STRIPE_SECRET_KEY.lower()
        )

        stripe_session_id = None
        checkout_url = None

        creator_direct_checkout = bool(is_creator_store_order and seller and settings.ENVIRONMENT != "test")
        creator_commission_snapshot = None
        if creator_direct_checkout:
            fx_rate = await get_usd_to_inr_rate()
            creator_commission_snapshot = build_creator_commission_snapshot(order, "USD", fx_rate)
            order.extra_metadata = {
                **(order.extra_metadata or {}),
                "creator_commission_snapshot": creator_commission_snapshot,
            }
            seller_payout = dict(seller.creator_payout_details or {})
            stripe_account_id = str(seller_payout.get("stripe_account_id") or "")
            if not stripe_account_id.startswith("acct_"):
                raise HTTPException(status_code=409, detail="The creator's connected Stripe account is not available.")

        creator_slug_meta = (order.extra_metadata or {}).get("creator_slug")
        marketplace_cart_checkout = bool((order.extra_metadata or {}).get("marketplace_cart_checkout"))
        if creator_slug_meta and not marketplace_cart_checkout:
            success_url = f"{settings.FRONTEND_URL}/creator/{creator_slug_meta}/checkout?success=true&order_id={order.id}&session_id={{CHECKOUT_SESSION_ID}}"
            cancel_url = f"{settings.FRONTEND_URL}/creator/{creator_slug_meta}/checkout?cancelled=true"
            mock_checkout_url = f"{settings.FRONTEND_URL}/creator/{creator_slug_meta}/checkout?mock_stripe=true&order_id={order.id}"
        else:
            success_url = f"{settings.FRONTEND_URL}/checkout?success=true&order_id={order.id}&session_id={{CHECKOUT_SESSION_ID}}"
            cancel_url = f"{settings.FRONTEND_URL}/checkout?cancelled=true"
            mock_checkout_url = f"{settings.FRONTEND_URL}/checkout?mock_stripe=true&order_id={order.id}"

        if is_stripe_configured:
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY
                session_params = {
                    "line_items": [{
                        "price_data": {
                            "currency": "usd",
                            "product_data": {
                                "name": f"AI Site Studio Order #{order.order_number}",
                                "description": f"Templates Lifetime Commercial License ({len(order.items)} item(s))",
                            },
                            "unit_amount": amount_in_cents,
                        },
                        "quantity": 1,
                    }],
                    "mode": "payment",
                    "client_reference_id": str(order.id),
                    "customer_email": current_user.email,
                    "success_url": success_url,
                    "cancel_url": cancel_url,
                    "metadata": {
                        "purchase_type": "marketplace_order",
                        "order_id": str(order.id),
                        "order_number": str(order.order_number),
                        "user_id": str(current_user.id),
                        "seller_id": str(seller_id) if seller_id else "",
                    }
                }
                if creator_direct_checkout:
                    session_params["payment_intent_data"] = {
                        "application_fee_amount": _minor(Decimal(creator_commission_snapshot["total_fee"])),
                        "metadata": {
                            "order_id": str(order.id),
                            "seller_id": str(seller.id),
                            "site_studio_commission_percent": "tiered",
                        },
                    }
                try:
                    if creator_direct_checkout:
                        session = await asyncio.to_thread(
                            stripe.checkout.Session.create, **session_params, stripe_account=stripe_account_id
                        )
                    else:
                        session = await asyncio.to_thread(stripe.checkout.Session.create, **session_params)
                    stripe_session_id = session.id
                    checkout_url = session.url
                except Exception as create_err:
                    err_msg = str(create_err)
                    # NEVER divert creator storefront funds to the platform account.
                    # Only retry on platform account if this is a platform-owned order without an external creator.
                    if not seller and ("destination" in err_msg.lower() or "transfer_data" in err_msg.lower() or "payment method" in err_msg.lower()):
                        logger.warning(f"Platform Stripe retry triggered: {err_msg}. Retrying Checkout on the platform account with Dashboard-configured payment methods...")
                        session = await asyncio.to_thread(stripe.checkout.Session.create, **session_params)
                        stripe_session_id = session.id
                        checkout_url = session.url
                    else:
                        raise create_err
            except Exception as s_err:
                err_text = str(s_err)
                logger.warning(f"Stripe session creation failed: {err_text}")

                # Only creator-storefront payments should create seller alerts.
                # Standard marketplace checkout always uses Site Studio's Stripe account.
                if seller and creator_slug_meta:
                    try:
                        s_meta = dict(seller.extra_metadata or {})
                        existing_alerts = list(s_meta.get("payout_alerts") or [])
                        if "payment method" in err_text.lower():
                            alert_msg = (
                                f"Action Required: A customer tried to purchase for Order #{order.order_number}, "
                                f"but your Stripe account has no active payment methods for USD. Please activate Card payments in your Stripe Dashboard or update your payout methods in Creator Setup."
                            )
                        elif "destination" in err_text.lower():
                            alert_msg = (
                                f"Action Required: A customer tried to pay for Order #{order.order_number}, "
                                f"but your connected Stripe account ID was rejected by Stripe. Please update your Stripe Connected Account ID in Creator Setup."
                            )
                        else:
                            alert_msg = (
                                f"Payment attempt for Order #{order.order_number} encountered a gateway error: {err_text[:120]}. "
                                f"Please review and update your payment method settings in Creator Setup."
                            )

                        new_alert = {
                            "id": str(uuid.uuid4())[:8],
                            "type": "payment_gateway_configuration_error",
                            "title": "Payment Method Update Required",
                            "message": alert_msg,
                            "order_number": str(order.order_number),
                            "created_at": datetime.now(timezone.utc).isoformat(),
                        }
                        s_meta["payout_alerts"] = [new_alert] + existing_alerts[:19]
                        seller.extra_metadata = s_meta
                        await db.commit()
                    except Exception as alert_err:
                        logger.warning(f"Failed to record seller payout alert: {alert_err}")

                if is_mock_allowed:
                    mock_pi = f"pi_mock_{uuid.uuid4().hex[:12]}"
                    stripe_session_id = f"{mock_pi}_secret_{uuid.uuid4().hex[:12]}"
                    checkout_url = mock_checkout_url
                else:
                    error_type = type(s_err).__name__
                    if error_type in ("AuthenticationError", "PermissionError"):
                        detail = "Site Studio Stripe credentials were rejected. Check the platform STRIPE_SECRET_KEY configuration."
                    elif "no valid payment method types" in err_text.lower():
                        detail = "Site Studio Stripe has no payment method enabled for USD. Enable Cards or another USD-compatible method in the platform Stripe Dashboard under Settings → Payments."
                    elif error_type == "InvalidRequestError":
                        detail = "Stripe rejected this checkout configuration. Check the platform account's Checkout and currency settings."
                    else:
                        detail = "Stripe could not create checkout right now. Check the Site Studio Stripe API logs and try again."
                    raise HTTPException(
                        status_code=502,
                        detail=detail,
                    )
        else:
            if is_mock_allowed:
                mock_pi = f"pi_mock_{uuid.uuid4().hex[:12]}"
                stripe_session_id = f"{mock_pi}_secret_{uuid.uuid4().hex[:12]}"
                checkout_url = mock_checkout_url
            else:
                raise HTTPException(
                    status_code=503,
                    detail="Site Studio Stripe is not configured. Add the platform Stripe API credentials to the backend environment.",
                )

        if existing_payment:
            existing_payment.gateway = PaymentGateway.STRIPE
            existing_payment.gateway_order_id = stripe_session_id
            existing_payment.gateway_payment_id = None
            existing_payment.gateway_signature = None
            existing_payment.gateway_response = None
            existing_payment.amount = usd_amount
            existing_payment.currency = "USD"
            existing_payment.status = PaymentStatus.PENDING
            existing_payment.settlement_mode = "external" if creator_direct_checkout else "platform"
        else:
            payment = Payment(
                order_id=order.id,
                gateway=PaymentGateway.STRIPE,
                gateway_order_id=stripe_session_id,
                amount=usd_amount,
                currency="USD",
                settlement_mode="external" if (order.extra_metadata or {}).get("creator_slug") else "platform",
            )
            db.add(payment)
        await db.flush()
        await db.commit()

        return PaymentInitResponse(
            gateway=PaymentGateway.STRIPE,
            gateway_order_id=stripe_session_id,
            amount=amount_in_cents,
            currency="USD",
            key_id=settings.STRIPE_PUBLISHABLE_KEY or "pk_test_mock",
            order_id=str(order.id),
            checkout_url=checkout_url,
        )

    # ── 2. DIRECT UPI PAYMENT INITIATION ──
    if data.gateway == PaymentGateway.UPI:
        upi_vpa = None
        if seller:
            upi_vpa = (
                getattr(seller, "payout_razorpay_vpa", None)
                or (seller.creator_payout_details or {}).get("upi_id")
                or (seller.creator_payout_details or {}).get("razorpay_vpa")
            )
        if not upi_vpa:
            if seller:
                try:
                    s_meta = dict(seller.extra_metadata or {})
                    existing_alerts = list(s_meta.get("payout_alerts") or [])
                    new_alert = {
                        "id": str(uuid.uuid4())[:8],
                        "type": "missing_upi_id",
                        "title": "UPI Payment Method Missing",
                        "message": f"A customer selected Direct UPI for Order #{order.order_number}, but you have not configured a UPI ID yet. Please add your UPI ID in Creator Setup.",
                        "order_number": str(order.order_number),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
                    s_meta["payout_alerts"] = [new_alert] + existing_alerts[:19]
                    seller.extra_metadata = s_meta
                    await db.commit()
                except Exception as alert_err:
                    logger.warning("Failed to record seller UPI alert: %s", alert_err)

            raise HTTPException(
                status_code=400,
                detail=f"{getattr(seller, 'creator_brand_name', 'The creator')} has not configured a UPI ID for direct payments."
            )

        clean_vpa = str(upi_vpa).strip().lower()
        brand_name = getattr(seller, "creator_brand_name", "") or getattr(seller, "full_name", "") or "AI Site Studio"

        usd_to_inr_rate = await get_usd_to_inr_rate()
        inr_amount = calculate_order_inr_amount(order, usd_to_inr_rate)
        amount_in_paise = int(inr_amount * 100)

        import urllib.parse
        encoded_brand = urllib.parse.quote(brand_name[:30])
        encoded_note = urllib.parse.quote(f"Order #{order.order_number}")
        upi_uri = f"upi://pay?pa={clean_vpa}&pn={encoded_brand}&am={inr_amount}&cu=INR&tn={encoded_note}"

        existing_result = await db.execute(select(Payment).where(Payment.order_id == order.id))
        existing_payment = existing_result.scalar_one_or_none()
        if existing_payment:
            existing_payment.gateway = PaymentGateway.UPI
            existing_payment.gateway_order_id = f"upi_{order.id}"
            existing_payment.amount = inr_amount
            existing_payment.currency = "INR"
            existing_payment.settlement_mode = "external"
        else:
            payment = Payment(
                order_id=order.id,
                gateway=PaymentGateway.UPI,
                gateway_order_id=f"upi_{order.id}",
                amount=inr_amount,
                currency="INR",
                status=PaymentStatus.PENDING,
                settlement_mode="external",
            )
            db.add(payment)

        await db.flush()
        await db.commit()

        return PaymentInitResponse(
            gateway=PaymentGateway.UPI,
            gateway_order_id=f"upi_{order.id}",
            amount=amount_in_paise,
            currency="INR",
            key_id=clean_vpa,
            order_id=str(order.id),
            checkout_url=upi_uri,
            upi_uri=upi_uri,
            vpa=clean_vpa,
        )

    # ── 2. RAZORPAY PAYMENT INITIATION ──
    usd_to_inr_rate = await get_usd_to_inr_rate()
    inr_amount = calculate_order_inr_amount(order, usd_to_inr_rate)
    amount_in_paise = int(inr_amount * 100)
    creator_direct_checkout = bool(is_creator_store_order and seller and settings.ENVIRONMENT != "test")
    creator_commission_snapshot = None
    seller_payout = dict(seller.creator_payout_details or {}) if (creator_direct_checkout and seller) else {}
    has_route_linked_account = bool(
        creator_direct_checkout
        and is_razorpay_route_account_id(seller_payout.get("razorpay_account_id"))
        and str(seller_payout.get("razorpay_status") or "").lower() != "error"
    )
    if creator_direct_checkout:
        creator_commission_snapshot = build_creator_commission_snapshot(order, "INR", usd_to_inr_rate)
        order.extra_metadata = {
            **(order.extra_metadata or {}),
            "creator_commission_snapshot": creator_commission_snapshot,
        }
        if not is_razorpay_creator_checkout_ready(seller, seller_payout):
            raise HTTPException(
                status_code=409,
                detail="The creator must complete Razorpay setup (Bank/UPI settlement or Razorpay Route linked account) before storefront checkout.",
            )

    # Re-use existing Razorpay payment record if already initiated
    existing_result = await db.execute(select(Payment).where(Payment.order_id == order.id))
    existing_payment = existing_result.scalar_one_or_none()
    if (
        existing_payment
        and existing_payment.gateway == PaymentGateway.RAZORPAY
        and existing_payment.gateway_order_id
    ):
        # A Razorpay order's amount is immutable. Reuse the original quoted amount
        # for retries instead of updating the DB to a new FX rate that the gateway
        # order does not actually charge.
        inr_amount = Decimal(str(existing_payment.amount)).quantize(Decimal("0.01"))
        amount_in_paise = _minor(inr_amount)
        return PaymentInitResponse(
            gateway=PaymentGateway.RAZORPAY,
            gateway_order_id=existing_payment.gateway_order_id,
            amount=amount_in_paise,
            currency="INR",
            key_id=(
                "rzp_test_mockkey"
                if existing_payment.gateway_order_id.startswith("rzp_mock_")
                else (settings.RAZORPAY_KEY_ID or "rzp_test_mockkey")
            ),
            order_id=str(order.id),
        )

    if (
        existing_payment
        and existing_payment.gateway == PaymentGateway.STRIPE
        and existing_payment.status == PaymentStatus.PENDING
        and existing_payment.gateway_order_id
        and existing_payment.gateway_order_id.startswith("cs_")
    ):
        if not settings.STRIPE_SECRET_KEY:
            raise HTTPException(status_code=409, detail="A Stripe checkout is already open for this order. Finish or cancel it before choosing Razorpay.")
        try:
            import stripe
            stripe.api_key = settings.STRIPE_SECRET_KEY
            options = {}
            if is_creator_store_order and seller:
                options["stripe_account"] = (seller.creator_payout_details or {}).get("stripe_account_id")
            await asyncio.to_thread(stripe.checkout.Session.expire, existing_payment.gateway_order_id, **options)
            existing_payment.status = PaymentStatus.FAILED
            await db.flush()
        except Exception:
            raise HTTPException(
                status_code=409,
                detail="A Stripe checkout is still open for this order. Finish or cancel it before choosing Razorpay.",
            )
    elif (
        existing_payment
        and existing_payment.gateway != PaymentGateway.RAZORPAY
        and existing_payment.status == PaymentStatus.PENDING
    ):
        raise HTTPException(
            status_code=409,
            detail="A payment attempt is already open for this order. Finish or cancel it before choosing Razorpay.",
        )

    # Mocking check for sandbox/local test execution
    is_mock_key = (
        not settings.RAZORPAY_KEY_ID
        or settings.RAZORPAY_KEY_ID.startswith(("rzp_test_...", "your-"))
        or "change-me" in settings.RAZORPAY_KEY_ID
        or "mock" in settings.RAZORPAY_KEY_ID.lower()
    )

    if is_mock_key:
        if not is_mock_allowed:
            raise HTTPException(
                status_code=503,
                detail="There is some issue connecting to Razorpay right now. Please try again later.",
            )
        mock_order_id = f"rzp_mock_{uuid.uuid4().hex[:12]}"
        if existing_payment:
            existing_payment.gateway = PaymentGateway.RAZORPAY
            existing_payment.gateway_order_id = mock_order_id
            existing_payment.gateway_payment_id = None
            existing_payment.gateway_signature = None
            existing_payment.gateway_response = None
            existing_payment.amount = inr_amount
            existing_payment.currency = "INR"
            existing_payment.status = PaymentStatus.PENDING
            existing_payment.settlement_mode = "external" if has_route_linked_account else "platform"
        else:
            db.add(Payment(
                order_id=order.id,
                gateway=PaymentGateway.RAZORPAY,
                gateway_order_id=mock_order_id,
                amount=inr_amount,
                currency="INR",
                settlement_mode="external" if has_route_linked_account else "platform",
            ))
        await db.flush()
        await db.commit()
        return PaymentInitResponse(
            gateway=PaymentGateway.RAZORPAY,
            gateway_order_id=mock_order_id,
            amount=amount_in_paise,
            currency="INR",
            key_id="rzp_test_mockkey",
            order_id=str(order.id),
        )

    rz_order_id = None
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=UserWarning)
            import razorpay
        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        rzp_order_payload = {
            "amount": amount_in_paise,
            "currency": "INR",
            "receipt": str(order.id)[:40],
            "notes": {
                "order_id": str(order.id),
                "order_number": order.order_number,
                "seller_id": str(seller_id) if seller_id else "",
            }
        }
        if has_route_linked_account:
            seller_net_paise = amount_in_paise - _minor(Decimal(creator_commission_snapshot["total_fee"]))
            if seller_net_paise <= 0:
                raise HTTPException(status_code=400, detail="The seller payout must be greater than zero after commission.")
            rzp_order_payload["transfers"] = [{
                "account": seller_payout["razorpay_account_id"],
                "amount": seller_net_paise,
                "currency": "INR",
                "on_hold": False,
                "notes": {"order_id": str(order.id), "order_number": str(order.order_number)},
            }]
        rz_order = await asyncio.to_thread(client.order.create, rzp_order_payload)
        rz_order_id = rz_order["id"]
    except Exception as rz_err:
        logger.warning(f"Razorpay order create failed: {rz_err}")
        if seller:
            try:
                s_meta = dict(seller.extra_metadata or {})
                existing_alerts = list(s_meta.get("payout_alerts") or [])
                s_meta["payout_alerts"] = [{
                    "id": str(uuid.uuid4())[:8],
                    "type": "razorpay_gateway_error",
                    "title": "Razorpay Checkout Error",
                    "message": f"A customer attempted Razorpay checkout for Order #{order.order_number}, but Razorpay returned: {str(rz_err)[:120]}. Please check your Razorpay setup.",
                    "order_number": str(order.order_number),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }] + existing_alerts[:19]
                seller.extra_metadata = s_meta
                await db.commit()
            except Exception:
                pass
        if is_mock_allowed:
            rz_order_id = f"rzp_mock_{uuid.uuid4().hex[:12]}"
        else:
            raise HTTPException(
                status_code=502,
                detail="There is some issue connecting to Razorpay right now. Please try again later.",
            )

    if existing_payment:
        existing_payment.gateway = PaymentGateway.RAZORPAY
        existing_payment.gateway_order_id = rz_order_id
        existing_payment.gateway_payment_id = None
        existing_payment.gateway_signature = None
        existing_payment.gateway_response = None
        existing_payment.amount = inr_amount
        existing_payment.currency = "INR"
        existing_payment.status = PaymentStatus.PENDING
        existing_payment.settlement_mode = "external" if has_route_linked_account else "platform"
    else:
        db.add(Payment(
            order_id=order.id,
            gateway=PaymentGateway.RAZORPAY,
            gateway_order_id=rz_order_id,
            amount=inr_amount,
            currency="INR",
            settlement_mode="external" if has_route_linked_account else "platform",
        ))
    await db.flush()
    await db.commit()

    return PaymentInitResponse(
        gateway=PaymentGateway.RAZORPAY,
        gateway_order_id=rz_order_id,
        amount=amount_in_paise,
        currency="INR",
        key_id=settings.RAZORPAY_KEY_ID if not is_mock_key else "rzp_test_mockkey",
        order_id=str(order.id),
    )


async def _fulfill_order_licenses(db: AsyncSession, order: Order, user_email: Optional[str] = None):
    """
    Idempotently creates License records for all order items and dispatches delivery emails.
    Works for both real webhook fulfillment and development test verifications.
    """
    from app.models.license import License, LicenseType
    from app.models.order import OrderItem
    from app.models.user import User
    from app.tasks.email_tasks import send_license_delivery
    import random, string

    recipient_email = user_email
    if not recipient_email and order.user_id:
        user_res = await db.execute(select(User).where(User.id == order.user_id))
        user = user_res.scalar_one_or_none()
        if user:
            recipient_email = user.email

    items_res = await db.execute(select(OrderItem).where(OrderItem.order_id == order.id))
    items = items_res.scalars().all()
    sale_payment_res = await db.execute(select(Payment).where(Payment.order_id == order.id))
    sale_payment = sale_payment_res.scalar_one_or_none()
    if items:
        t_ids = [it.template_id for it in items]
        item_ids = [it.id for it in items]

        existing_lics_res = await db.execute(
            select(License.template_id).where(License.order_id == order.id, License.template_id.in_(t_ids))
        )
        existing_lic_tids = set(existing_lics_res.scalars().all())

        from app.models.template import Template
        from app.models.marketplace import CreatorEarning, MarketplaceSetting, EarningStatus

        tmpls_res = await db.execute(select(Template).where(Template.id.in_(t_ids)))
        tmpls_by_id = {t.id: t for t in tmpls_res.scalars().all()}

        existing_earnings_res = await db.execute(
            select(CreatorEarning.order_item_id).where(CreatorEarning.order_item_id.in_(item_ids))
        )
        existing_earning_item_ids = set(existing_earnings_res.scalars().all())

        setting_res = await db.execute(select(MarketplaceSetting).where(MarketplaceSetting.id == "default"))
        m_setting = setting_res.scalar_one_or_none()
        comm_rate = m_setting.platform_commission_percent if m_setting else Decimal("20.00")
        hold_days = m_setting.payout_holding_days if m_setting else 7

        for item in items:
            # Check if license already generated (idempotent for webhook retries)
            if item.template_id in existing_lic_tids:
                continue

            license_key = f"LIC-{''.join(random.choices(string.ascii_uppercase + string.digits, k=12))}"
            lic = License(
                user_id=order.user_id,
                template_id=item.template_id,
                order_id=order.id,
                license_key=license_key,
                license_type=LicenseType.REGULAR if item.license_type != "extended" else LicenseType.EXTENDED,
                is_active=True,
            )

            # Store private template draft copy directly under the buyer's account in database & disk
            tmpl = tmpls_by_id.get(item.template_id)
            if tmpl:
                try:
                    from app.services.template_service import create_or_get_buyer_draft_copy
                    buyer_draft = await create_or_get_buyer_draft_copy(db, order.user_id, tmpl)
                    lic.notes = f"custom_draft_id={buyer_draft.id}"
                except Exception as e_draft:
                    logger.warning("Could not create buyer draft for order item %s: %s", item.id, e_draft)

            db.add(lic)
            existing_lic_tids.add(item.template_id)
            if recipient_email:
                try:
                    send_license_delivery.delay(recipient_email, license_key, f"Template {item.template_id}")
                except Exception as mail_err:
                    logger.warning("Could not enqueue license delivery email for order %s: %s", order.id, mail_err)

            # Create CreatorEarning ledger entry if template was created by a creator
            tmpl = tmpls_by_id.get(item.template_id)
            if tmpl:
                tmpl.downloads_count = (tmpl.downloads_count or 0) + 1
                if tmpl.seller_id and tmpl.seller_id != order.user_id:
                    # Check if earning record already created (idempotent)
                    if item.id not in existing_earning_item_ids:
                        seller_obj = None
                        if tmpl.seller_id:
                            s_res = await db.execute(select(User).where(User.id == tmpl.seller_id))
                            seller_obj = s_res.scalar_one_or_none()
                        is_seller_extreme = bool(
                            seller_obj and (
                                getattr(seller_obj, "is_extreme_subscriber", False)
                                or getattr(seller_obj, "can_retail_templates", False)
                                or str(getattr(seller_obj, "subscription_tier", "")).lower() in ("extreme", "agency", "enterprise")
                            )
                        )
                        commission_snapshot = (order.extra_metadata or {}).get("creator_commission_snapshot", {})
                        item_snapshot = (commission_snapshot.get("items") or {}).get(str(item.id), {})
                        is_direct_settlement = bool(
                            sale_payment and getattr(sale_payment, "settlement_mode", "") == "external"
                            and (order.extra_metadata or {}).get("creator_slug")
                        )
                        effective_comm_rate = (
                            Decimal(str(item_snapshot.get("percent", "0")))
                            if is_direct_settlement else Decimal("0.00") if is_seller_extreme else comm_rate
                        )
                        gross = Decimal(str(item_snapshot.get("gross", item.price)))
                        platform_fee = Decimal(str(item_snapshot.get("fee", "0"))) if is_direct_settlement else round(gross * (effective_comm_rate / Decimal("100.00")), 2)
                        net_earning = gross - platform_fee
                        now_utc = datetime.now(timezone.utc)
                        holding_until = now_utc + timedelta(days=0 if is_seller_extreme else hold_days)

                        creator_earning = CreatorEarning(
                            order_id=order.id,
                            order_item_id=item.id,
                            template_id=tmpl.id,
                            creator_id=tmpl.seller_id,
                            gross_amount=gross,
                            platform_commission_percent=effective_comm_rate,
                            platform_fee=platform_fee,
                            platform_commission_amount=platform_fee,
                            net_creator_earning=net_earning,
                            creator_net_amount=net_earning,
                            currency=str(item_snapshot.get("currency") or getattr(tmpl, "price_currency", "USD") or "USD"),
                            settlement_mode=getattr(sale_payment, "settlement_mode", "legacy"),
                            holding_until=holding_until,
                            available_at=holding_until,
                            status=EarningStatus.AVAILABLE if (is_seller_extreme or is_direct_settlement) else EarningStatus.PENDING,
                        )
                        db.add(creator_earning)
                        existing_earning_item_ids.add(item.id)

    # Credit AI tokens ONLY if this order is a standalone credit pack (NOT a subscription plan)
    is_subscription = bool(order.extra_metadata and order.extra_metadata.get("type") == "subscription_plan")
    if order.extra_metadata and order.extra_metadata.get("credits_to_add") and not is_subscription:
        credits_to_add = int(order.extra_metadata["credits_to_add"])
        if not order.extra_metadata.get("credits_credited"):
            user_res = await db.execute(select(User).where(User.id == order.user_id))
            target_user = user_res.scalar_one_or_none()
            if target_user:
                target_user.ai_credits = (target_user.ai_credits or 0) + credits_to_add
                target_user.purchased_ai_credits = (target_user.purchased_ai_credits or 0) + credits_to_add
                order.extra_metadata = {**order.extra_metadata, "credits_credited": True}
                logger.info("Credited %d AI tokens to user %s. New balance: %d", credits_to_add, target_user.email, target_user.ai_credits)

    # Upgrade user subscription tier if this order is a Pro/Agency subscription
    if is_subscription:
        plan_id = str(order.extra_metadata.get("plan_id") or "pro").lower()
        billing_cycle = str(order.extra_metadata.get("billing_cycle") or "monthly").lower()
        user_res = await db.execute(select(User).where(User.id == order.user_id))
        target_user = user_res.scalar_one_or_none()
        if target_user:
            now_utc = datetime.now(timezone.utc)
            days = 365 if billing_cycle == "annual" else 30
            target_user.subscription_tier = plan_id
            target_user.subscription_expires_at = now_utc + timedelta(days=days)
            target_user.subscription_status = "active"
            # Legacy order purchases have no recurring mandate.
            target_user.auto_renew = False
            target_user.subscription_id = str(order.order_number)

            from app.core.plans import get_plan_config
            plan_cfg = get_plan_config(plan_id)
            sub_credits = int(order.extra_metadata.get("credits_to_add") or plan_cfg.get("included_ai_credits", 0))
            target_user.ai_credits = sub_credits + max(0, target_user.purchased_ai_credits or 0)
            order.extra_metadata = {**order.extra_metadata, "credits_credited": True}

            from app.services.entitlement_service import EntitlementService
            ent_svc = EntitlementService(db)
            sub = await ent_svc.get_or_create_user_subscription(target_user)
            sub.plan_id = plan_id
            sub.billing_cycle = billing_cycle
            pay_gw = await db.scalar(select(Payment.gateway).where(Payment.order_id == order.id).limit(1))
            sub.payment_provider = (
                pay_gw.value if pay_gw and hasattr(pay_gw, "value")
                else (str(pay_gw) if pay_gw else "razorpay")
            )
            sub.status = "active"
            sub.is_trial = False
            sub.cancel_at_period_end = False
            sub.current_period_start = now_utc
            sub.current_period_end = target_user.subscription_expires_at
            sub.next_billing_date = None
            sub.provider_subscription_id = None
            sub.last_successful_payment_at = now_utc
            sub.grace_period_end = None
            from app.services.entitlement_service import sync_extreme_seller_templates
            await sync_extreme_seller_templates(db, target_user)

            logger.info(
                "Upgraded user %s subscription tier to %s (Expires: %s, AI credits: %s)",
                target_user.email, plan_id, target_user.subscription_expires_at, target_user.ai_credits
            )


async def _adjust_order_earnings_for_refund(
    db: AsyncSession,
    order_id: uuid.UUID,
    previous_refund_ratio: Decimal,
    refund_ratio: Decimal,
) -> None:
    """Apply a cumulative refund change to the seller's remaining ledger balance."""
    from app.models.marketplace import CreatorEarning, EarningStatus

    ratio = min(Decimal("1"), max(Decimal("0"), Decimal(refund_ratio)))
    previous_ratio = min(Decimal("1"), max(Decimal("0"), Decimal(previous_refund_ratio)))
    previous_remaining = Decimal("1") - previous_ratio
    remaining = Decimal("1") - ratio
    if ratio <= previous_ratio:
        return
    multiplier = remaining / previous_remaining if previous_remaining else Decimal("0")
    result = await db.execute(select(CreatorEarning).where(CreatorEarning.order_id == order_id).with_for_update())
    for earning in result.scalars().all():
        for field in ("gross_amount", "platform_fee", "platform_commission_amount", "net_creator_earning", "creator_net_amount"):
            value = getattr(earning, field, None)
            if value is not None:
                setattr(earning, field, (Decimal(str(value)) * multiplier).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        if remaining == 0:
            earning.status = EarningStatus.REFUNDED


async def _revoke_order_licenses(db: AsyncSession, order_id: uuid.UUID) -> None:
    from app.models.license import License

    licenses = await db.execute(select(License).where(License.order_id == order_id).with_for_update())
    for license_record in licenses.scalars().all():
        license_record.is_active = False


@router.post("/verify", response_model=PaymentVerifyResponse)
async def verify_payment(
    data: PaymentVerifyRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Verify payment from the client-side.
    Note: Order status is finalized via webhook. The verify endpoint checks
    if the order and payment have been successfully confirmed/captured in the DB.
    """
    order_uuid = uuid.UUID(data.order_id)
    result = await db.execute(select(Order).where(Order.id == order_uuid).with_for_update())
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    current_user = await _resolve_order_buyer(request, db, order, current_user)

    if order.status == OrderStatus.COMPLETED:
        return PaymentVerifyResponse(
            success=True,
            message="Order is already completed.",
            order_id=str(order.id),
        )

    result = await db.execute(
        select(Payment).where(Payment.order_id == order.id).with_for_update()
    )
    payment = result.scalar_one_or_none()

    # 1. Direct client-side Razorpay signature verification
    if (
        data.gateway == PaymentGateway.RAZORPAY
        and data.gateway_order_id
        and data.gateway_payment_id
        and data.gateway_signature
        and settings.RAZORPAY_KEY_SECRET
        and not data.gateway_order_id.startswith("rzp_mock_")
        and not data.gateway_payment_id.startswith("pay_mock_")
        and data.gateway_signature != "mock_signature_verified"
    ):
        # Validate that order has an initiated payment and matches stored gateway order ID
        if not payment or not payment.gateway_order_id:
            raise HTTPException(status_code=400, detail="No initiated payment record found for this order.")

        if payment.gateway_order_id != data.gateway_order_id:
            raise HTTPException(status_code=400, detail="Gateway order ID mismatch. Order cannot be verified.")

        # Replay prevention: check if this gateway_payment_id was already captured on another order
        dup_check = await db.execute(
            select(Payment.id).where(
                Payment.gateway_payment_id == data.gateway_payment_id,
                Payment.order_id != order.id,
                Payment.status == PaymentStatus.CAPTURED,
            ).limit(1)
        )
        if dup_check.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Payment transaction has already been captured for another order.")

        # Compute HMAC strictly over stored payment.gateway_order_id
        msg = f"{payment.gateway_order_id}|{data.gateway_payment_id}".encode("utf-8")
        generated_signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
            msg,
            hashlib.sha256
        ).hexdigest()

        if hmac.compare_digest(generated_signature, data.gateway_signature):
            # In real non-test runtime, also query Razorpay Payments API to confirm capture/amount
            if settings.ENVIRONMENT != "test" and settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
                try:
                    import warnings
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", category=UserWarning)
                        import razorpay
                    rz_client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
                    rz_pay = await asyncio.to_thread(rz_client.payment.fetch, data.gateway_payment_id)
                    rz_status = str(rz_pay.get("status") or "").lower()
                    rz_ord_id = rz_pay.get("order_id")
                    rz_amt = int(rz_pay.get("amount") or 0)

                    if rz_ord_id and rz_ord_id != payment.gateway_order_id:
                        raise HTTPException(status_code=400, detail="Razorpay payment does not belong to this order.")
                    expected_paise = _minor(payment.amount)
                    if rz_amt and abs(rz_amt - expected_paise) > 5:
                        raise HTTPException(status_code=400, detail="Razorpay payment amount mismatch.")
                    if rz_status == "authorized":
                        await asyncio.to_thread(rz_client.payment.capture, data.gateway_payment_id, rz_amt)
                        rz_status = "captured"
                    if rz_status != "captured":
                        raise HTTPException(status_code=400, detail=f"Payment has not been captured by Razorpay (status: {rz_status}).")
                except HTTPException:
                    raise
                except Exception as fetch_err:
                    logger.warning(f"Razorpay payment.fetch verification failed: {fetch_err}")
                    raise HTTPException(
                        status_code=400,
                        detail="Could not verify captured transaction with Razorpay. Please try again.",
                    )

            payment.status = PaymentStatus.CAPTURED
            payment.gateway = PaymentGateway.RAZORPAY
            payment.gateway_payment_id = data.gateway_payment_id
            payment.gateway_signature = data.gateway_signature

            order.status = OrderStatus.COMPLETED
            await _fulfill_order_licenses(db, order, user_email=current_user.email if current_user else None)
            await db.flush()
            await db.commit()
            return PaymentVerifyResponse(
                success=True,
                message="Payment verified successfully via Razorpay signature.",
                order_id=str(order.id),
            )
        else:
            raise HTTPException(status_code=400, detail="Razorpay signature verification failed. Invalid signature.")

    is_mock_allowed = _mock_payments_allowed()

    # 2. Stripe payment verification (Client-side Session verification)
    if data.gateway == PaymentGateway.STRIPE:
        mock_reference_prefixes = ("cs_mock_", "pi_mock_", "pay_mock_")
        has_mock_reference = any(
            value and value.startswith(mock_reference_prefixes)
            for value in (data.gateway_order_id, data.gateway_payment_id)
        )
        all_references_are_mock = all(
            not value or value.startswith(mock_reference_prefixes)
            for value in (data.gateway_order_id, data.gateway_payment_id)
        )
        is_stripe_mock = bool(
            has_mock_reference
            and all_references_are_mock
            and (
                data.gateway_signature in ("mock_signature_verified", "stripe_mock_sig")
                or (data.gateway_order_id and data.gateway_payment_id)
            )
        )

        if is_stripe_mock:
            if not is_mock_allowed:
                raise HTTPException(
                    status_code=400,
                    detail="Mock or demo Stripe confirmations are disabled. Please complete payment via Stripe Checkout.",
                )
            if not payment:
                payment = Payment(
                    order_id=order.id,
                    gateway=PaymentGateway.STRIPE,
                    status=PaymentStatus.CAPTURED,
                    gateway_payment_id=data.gateway_payment_id or f"pi_mock_{uuid.uuid4().hex[:12]}",
                    gateway_order_id=data.gateway_order_id or f"cs_mock_{uuid.uuid4().hex[:12]}",
                    amount=order.total,
                    currency="USD",
                    settlement_mode="platform",
                )
                db.add(payment)
            else:
                payment.status = PaymentStatus.CAPTURED
                payment.gateway = PaymentGateway.STRIPE
                payment.gateway_payment_id = data.gateway_payment_id or f"pi_mock_{uuid.uuid4().hex[:12]}"

            order.status = OrderStatus.COMPLETED
            await _fulfill_order_licenses(db, order, user_email=current_user.email if current_user else None)
            await db.flush()
            await db.commit()
            return PaymentVerifyResponse(
                success=True,
                message="Payment verified successfully via Stripe (Test).",
                order_id=str(order.id),
            )

        target_session_id = data.gateway_order_id or (payment.gateway_order_id if payment else None)
        if (
            not payment
            or payment.gateway != PaymentGateway.STRIPE
            or payment.status != PaymentStatus.PENDING
            or not payment.gateway_order_id
            or not target_session_id
            or str(target_session_id) != str(payment.gateway_order_id)
        ):
            raise HTTPException(status_code=400, detail="Stripe session does not match the payment created for this order.")

        if settings.STRIPE_SECRET_KEY and str(target_session_id).startswith("cs_"):
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY
                session = await asyncio.to_thread(stripe.checkout.Session.retrieve, target_session_id)
                sess_order_id = (getattr(session, "metadata", None) or {}).get("order_id") or getattr(session, "client_reference_id", None)
                if not sess_order_id or str(sess_order_id) != str(order.id):
                    raise HTTPException(status_code=400, detail="Stripe session does not match this order.")

                if (
                    getattr(session, "status", None) == "complete"
                    and getattr(session, "mode", None) == "payment"
                    and getattr(session, "payment_status", None) == "paid"
                ):
                    expected_cents = _minor(payment.amount)
                    paid_cents = getattr(session, "amount_total", None)
                    expected_ccy = str(payment.currency or "USD").lower()
                    if paid_cents is None or int(paid_cents) != expected_cents:
                        raise HTTPException(status_code=400, detail="Stripe payment amount mismatch.")
                    if str(getattr(session, "currency", "") or "").lower() != expected_ccy:
                        raise HTTPException(status_code=400, detail="Stripe payment currency mismatch.")

                    payment.status = PaymentStatus.CAPTURED
                    payment.gateway_payment_id = session.payment_intent or session.id
                    payment.gateway_response = sanitize_gateway_payload(dict(session))

                    order.status = OrderStatus.COMPLETED
                    await _fulfill_order_licenses(db, order, user_email=current_user.email if current_user else None)
                    await db.flush()
                    await db.commit()
                    return PaymentVerifyResponse(
                        success=True,
                        message="Payment verified successfully via Stripe Checkout.",
                        order_id=str(order.id),
                    )
                else:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Stripe payment is not completed. Status: {getattr(session, 'payment_status', 'unknown')}",
                    )
            except HTTPException:
                raise
            except Exception as st_err:
                logger.warning(f"Stripe checkout retrieve failed: {st_err}")
                raise HTTPException(status_code=400, detail=f"Stripe verification failed: {st_err}")

    # Bank transfers are offline and cannot be automatically verified from a
    # reference string. Record the reference, but do not capture or fulfill until
    # the creator confirms receipt in their bank account.
    if data.gateway == PaymentGateway.BANK_TRANSFER:
        if not payment or payment.gateway != PaymentGateway.BANK_TRANSFER:
            raise HTTPException(status_code=400, detail="Start bank transfer checkout before submitting a transfer reference.")
        if payment.status != PaymentStatus.PENDING:
            raise HTTPException(status_code=409, detail="This bank transfer has already been reviewed.")
        if (payment.gateway_payment_id or "").startswith("BANKREF:"):
            raise HTTPException(status_code=409, detail="A transfer reference is already awaiting review for this order.")
        if data.gateway_order_id != payment.gateway_order_id:
            raise HTTPException(status_code=400, detail="Bank transfer order reference mismatch.")
        raw_reference = (data.gateway_payment_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{8,40}", raw_reference):
            raise HTTPException(status_code=400, detail="Enter the 8–40 character transfer reference shown by your bank.")
        if any(bad in raw_reference.lower() for bad in ("test", "mock", "demo", "fake")):
            raise HTTPException(status_code=400, detail="Enter the genuine transfer reference from your bank.")
        bank_ref = f"BANKREF:{raw_reference}"
        dup = await db.execute(select(Payment.id).where(Payment.gateway_payment_id == bank_ref, Payment.order_id != order.id).limit(1))
        if dup.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="This transfer reference has already been submitted.")
        payment.gateway_payment_id = bank_ref
        await db.commit()
        return PaymentVerifyResponse(
            success=True,
            message="Transfer reference received. Your order will be completed after the payment is confirmed.",
            order_id=str(order.id),
        )

    # 3. Direct UPI reference submission. Reference format is not proof of receipt;
    # an administrator must reconcile it against the seller's bank before fulfillment.
    if data.gateway == PaymentGateway.UPI:
        raw_utr = (
            data.upi_utr
            or data.gateway_payment_id
            or data.gateway_signature
            or ""
        ).strip().upper()
        if not raw_utr or not re.fullmatch(r"[A-Z0-9]{10,35}", raw_utr):
            raise HTTPException(
                status_code=400,
                detail="Please enter the 10–35 character UPI transaction reference shown in your payment app.",
            )
        lower_utr = raw_utr.lower()
        if any(bad in lower_utr for bad in ("test", "mock", "demo", "fake")) or lower_utr in ("1234567890", "123456789012", "000000000000"):
            raise HTTPException(
                status_code=400,
                detail="Invalid UTR reference. Please provide the genuine UTR / reference number from your UPI app.",
            )
        dup_utr = await db.execute(
            select(Payment.id).where(
                func.upper(Payment.gateway_payment_id).in_([raw_utr, f"UTR:{raw_utr}"]),
                Payment.order_id != order.id,
                Payment.status.in_([PaymentStatus.PENDING, PaymentStatus.CAPTURED]),
            ).limit(1)
        )
        if dup_utr.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail="This UPI UTR / Transaction Reference has already been used for another order.",
            )

        if not payment or payment.gateway != PaymentGateway.UPI:
            raise HTTPException(status_code=400, detail="Start UPI checkout before submitting a transfer reference.")
        if payment.status != PaymentStatus.PENDING:
            raise HTTPException(status_code=409, detail="This UPI payment has already been reviewed.")
        if data.gateway_order_id != payment.gateway_order_id:
            raise HTTPException(status_code=400, detail="UPI order reference mismatch.")
        if (payment.gateway_payment_id or "").startswith("UTR:"):
            raise HTTPException(status_code=409, detail="A UPI reference is already awaiting review for this order.")

        payment.gateway_payment_id = f"UTR:{raw_utr}"
        payment.status = PaymentStatus.PENDING
        await db.commit()
        return PaymentVerifyResponse(
            success=True,
            status="pending_review",
            message="UPI reference received. The payment will be reviewed against the seller's bank records before downloads are released.",
            order_id=str(order.id),
        )

    # 4. Simulated card flow (strictly limited to test environment)
    is_card_mock = (
        data.gateway == PaymentGateway.RAZORPAY
        and (
            (data.gateway_order_id and data.gateway_order_id.startswith("rzp_mock_"))
            or (data.gateway_payment_id and data.gateway_payment_id.startswith("pay_mock_"))
            or (data.gateway_signature in ("mock_signature_verified", "rzp_mock_sig"))
        )
    )

    if is_card_mock:
        if not is_mock_allowed:
            raise HTTPException(status_code=400, detail="Mock or demo payments are disabled. Complete real Razorpay Checkout to verify payment.")
        if not payment:
            payment = Payment(
                order_id=order.id,
                gateway=PaymentGateway.RAZORPAY,
                status=PaymentStatus.CAPTURED,
                gateway_payment_id=data.gateway_payment_id or f"pay_mock_{uuid.uuid4().hex[:12]}",
                gateway_order_id=data.gateway_order_id or f"rzp_mock_{uuid.uuid4().hex[:12]}",
                amount=order.total,
                currency="INR",
                settlement_mode="external" if (order.extra_metadata or {}).get("creator_slug") else "platform",
            )
            db.add(payment)
        else:
            payment.status = PaymentStatus.CAPTURED
            payment.gateway = PaymentGateway.RAZORPAY
            payment.gateway_payment_id = data.gateway_payment_id or payment.gateway_payment_id or f"pay_mock_{uuid.uuid4().hex[:12]}"
            
        order.status = OrderStatus.COMPLETED
        await _fulfill_order_licenses(db, order, user_email=current_user.email if current_user else None)

        await db.flush()
        await db.commit()
        return PaymentVerifyResponse(
            success=True,
            message="Payment verified successfully in test sandbox.",
            order_id=str(order.id),
        )


    # 3. In production/staging with webhooks, check if captured
    if not payment or payment.status != PaymentStatus.CAPTURED:
        raise HTTPException(
            status_code=400,
            detail="Payment not confirmed. Please wait for webhook processing or check payment status."
        )

    return PaymentVerifyResponse(
        success=True,
        message="Payment verified successfully",
        order_id=str(order.id),
    )


@router.get("/status/{order_id}")
async def get_payment_status(
    order_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Check status of a payment for dynamic polling (e.g. UPI QR code)."""
    try:
        order_uuid = uuid.UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order_id format")

    result = await db.execute(select(Order).where(Order.id == order_uuid))
    order = result.scalar_one_or_none()
    if not order or order.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Order not found")

    pay_res = await db.execute(select(Payment).where(Payment.order_id == order.id))
    payment = pay_res.scalar_one_or_none()

    is_paid = order.status == OrderStatus.COMPLETED or (payment and payment.status == PaymentStatus.CAPTURED)

    return {
        "order_id": str(order.id),
        "order_status": order.status.value,
        "payment_status": payment.status.value if payment else "pending",
        "is_paid": is_paid,
        "upi_utr": (order.extra_metadata or {}).get("upi_utr") if order.extra_metadata else None,
    }


# ── Webhook Endpoints ────────────────────────────────────────────────────────
from fastapi import Request

async def _record_billing_adjustment(db, provider, event_id, kind, obj, *, payment_id=None):
    """Retain non-order refunds and disputes for reconciliation without minting credits."""
    from app.models.subscription import SubscriptionEvent
    ref = obj.get("invoice")
    if provider == "razorpay" and payment_id:
        original = await db.scalar(select(SubscriptionEvent).where(
            SubscriptionEvent.provider_event_id == f"razorpay_payment:{payment_id}"))
    elif provider == "stripe" and ref:
        original = await db.scalar(select(SubscriptionEvent).where(
            SubscriptionEvent.provider == provider,
            SubscriptionEvent.provider_event_type == "subscription.payment_success",
            (SubscriptionEvent.provider_event_id == f"stripe_invoice:{ref}")
            | (SubscriptionEvent.payload["invoice"].as_string() == ref)
            | (SubscriptionEvent.payload["data"]["object"]["invoice"].as_string() == ref),
        ).limit(1))
    else:
        original = None
    db.add(SubscriptionEvent(
        provider=provider, provider_event_id=f"adjustment:{provider}:{event_id}",
        provider_event_type=kind, user_id=original.user_id if original else None,
        subscription_id=original.subscription_id if original else None,
        payload=sanitize_gateway_payload(obj), status="review_required",
    ))
    await db.commit()
    return {"status": "review_required"}


def _invoice_subscription(invoice):
    details = (invoice.get("parent") or {}).get("subscription_details") or {}
    return invoice.get("subscription") or details.get("subscription")


def _timestamp(seconds):
    return datetime.fromtimestamp(int(seconds), timezone.utc) if seconds else None


def _service_period(invoice):
    for line in (invoice.get("lines") or {}).get("data", []):
        period = line.get("period") or {}
        if period.get("start") and period.get("end") and not line.get("proration"):
            return _timestamp(period["start"]), _timestamp(period["end"])
    return None, None


@router.post("/webhook/stripe")
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Handle Stripe payment success webhooks."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    
    if not sig_header:
        raise HTTPException(status_code=400, detail="Missing signature header")

    # Connect events are signed with the Connect endpoint's own secret. Select
    # by event account only after parsing the untrusted payload; Stripe verifies
    # the signature against the chosen configured secret below.
    try:
        import json
        unverified_event = json.loads(payload)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid payload")
    connected_account_event = bool(unverified_event.get("account"))
    secret = _require_secret(
        settings.STRIPE_CONNECT_WEBHOOK_SECRET if connected_account_event else settings.STRIPE_WEBHOOK_SECRET
    )

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, secret
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid signature")

    event_id = str(event.get("id") or "")
    if event_id and not await _claim_event(db, "stripe", event_id):
        return {"status": "already_processed", "event_id": event_id}

    if event["type"] in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
        checkout_session = event["data"]["object"]
        metadata = checkout_session.get("metadata") or {}
        paid_cents = checkout_session.get("amount_total")
        is_marketplace_checkout = (
            metadata.get("purchase_type") == "marketplace_order"
            or (not metadata.get("purchase_type") and bool(metadata.get("order_id")))
        )
        if is_marketplace_checkout:
            order_id_str = metadata.get("order_id")
            if order_id_str:
                try:
                    order_uuid = uuid.UUID(order_id_str)
                    order_res = await db.execute(select(Order).where(Order.id == order_uuid).with_for_update())
                    order = order_res.scalar_one_or_none()
                    if order and order.status != OrderStatus.COMPLETED:
                        pay_res = await db.execute(select(Payment).where(Payment.order_id == order.id).with_for_update())
                        payment = pay_res.scalar_one_or_none()
                        if (
                            not payment
                            or payment.gateway != PaymentGateway.STRIPE
                            or payment.status != PaymentStatus.PENDING
                            or str(payment.gateway_order_id or "") != str(checkout_session.get("id") or "")
                        ):
                            logger.error("Ignoring Stripe session without its matching pending payment for order %s", order.id)
                            await db.commit()
                            return {"status": "payment_session_mismatch"}

                        expected_cents = _minor(payment.amount)
                        expected_ccy = (payment.currency or "USD").upper()
                        paid_ccy = (checkout_session.get("currency") or "USD").upper()

                        if (
                            checkout_session.get("status") != "complete"
                            or checkout_session.get("mode") != "payment"
                            or checkout_session.get("payment_status") != "paid"
                            or paid_cents is None
                            or paid_cents != expected_cents
                            or paid_ccy != expected_ccy
                        ):
                            logger.error(
                                "Stripe payment status/amount/currency mismatch for order %s: paid %s %s, expected %s %s",
                                order.id, paid_cents, paid_ccy, expected_cents, expected_ccy
                            )
                            await db.commit()
                            return {"status": "amount_mismatch"}

                        order.status = OrderStatus.COMPLETED
                        payment.status = PaymentStatus.CAPTURED
                        payment.gateway_payment_id = checkout_session.get("payment_intent") or checkout_session.get("id")
                        payment.gateway_response = sanitize_gateway_payload(event)
                        await _fulfill_order_licenses(db, order)
                        await db.commit()
                except Exception as ex:
                    await db.rollback()
                    logger.exception(f"Error fulfilling Stripe checkout order: {ex}")
                    raise HTTPException(status_code=500, detail=f"Failed to fulfill order: {str(ex)}")
        elif metadata.get("purchase_type") == "domain_registration":
            from app.services.domain_purchase_service import fulfill_domain_checkout
            await fulfill_domain_checkout(checkout_session, db)
        elif metadata.get("purchase_type") == "user_subscription":
            from app.core.plans import PLANS
            from app.services.subscription_service import SubscriptionService

            if checkout_session.get("payment_status") not in ("paid", "no_payment_required"):
                logger.info("Ignoring unpaid Stripe user_subscription session %s", checkout_session.get("id"))
                return {"status": "ignored_unpaid"}

            sub_id = checkout_session.get("subscription")
            user_id_str = metadata.get("user_id")
            plan_id = (metadata.get("plan_id") or "").lower()
            billing_cycle = (metadata.get("billing_cycle") or "monthly").lower()
            if (plan_id not in ("pro", "extreme") or not sub_id or not user_id_str
                    or billing_cycle not in ("annual", "monthly") or checkout_session.get("mode") != "subscription"):
                logger.error("Ignoring Stripe subscription checkout with invalid plan_id=%s", plan_id)
                return {"status": "invalid_plan"}
            plan_cfg = PLANS[plan_id]
            expected_usd = plan_cfg["annual_price_usd"] if billing_cycle == "annual" else plan_cfg["monthly_price_usd"]
            expected_cents = int(expected_usd * 100)
            paid_ccy = str(checkout_session.get("currency") or "USD").upper()
            if paid_ccy != "USD" or paid_cents is None or int(paid_cents) < expected_cents:
                logger.error(
                    "Stripe subscription amount/currency mismatch for plan %s: paid %s %s, expected >= %s USD",
                    plan_id, paid_cents, paid_ccy, expected_cents,
                )
                return {"status": "amount_mismatch"}

            sub_service = SubscriptionService(db)
            await sub_service.handle_subscription_payment_success(
                provider="stripe",
                event_id=f"stripe_checkout:{checkout_session.get('id') or event['id']}",
                user_id=uuid.UUID(user_id_str) if user_id_str else None,
                user_email=checkout_session.get("customer_email"),
                plan_id=plan_id,
                billing_cycle=billing_cycle,
                provider_sub_id=sub_id,
                payload=sanitize_gateway_payload(event),
            )
        elif metadata.get("purchase_type") == "hosting_subscription":
            if checkout_session.get("payment_status") not in ("paid", "no_payment_required"):
                logger.info("Ignoring unpaid Stripe hosting_subscription session %s", checkout_session.get("id"))
                return {"status": "ignored_unpaid"}
            subscription_id = checkout_session.get("subscription")
            if subscription_id:
                stripe_subscription = await asyncio.to_thread(stripe.Subscription.retrieve, subscription_id)
                sub_metadata = stripe_subscription.get("metadata") or metadata
                deployment_id = sub_metadata.get("deployment_id") or metadata.get("deployment_id")
                user_id = sub_metadata.get("user_id") or metadata.get("user_id")
                if deployment_id and user_id:
                    row_result = await db.execute(select(HostingSubscription).where(
                        (HostingSubscription.stripe_subscription_id == subscription_id)
                        | (HostingSubscription.deployment_id == uuid.UUID(deployment_id))
                    ))
                    row = row_result.scalar_one_or_none()
                    if not row:
                        row = HostingSubscription(
                            deployment_id=uuid.UUID(deployment_id),
                            user_id=uuid.UUID(user_id),
                            stripe_subscription_id=subscription_id,
                            stripe_customer_id=checkout_session.get("customer"),
                            status=stripe_subscription.get("status", "active"),
                        )
                        db.add(row)
                    else:
                        row.stripe_subscription_id = subscription_id
                        row.user_id = uuid.UUID(user_id)
                        row.status = stripe_subscription.get("status", row.status)
                    period_end = stripe_subscription.get("current_period_end")
                    if period_end:
                        from datetime import datetime, timezone
                        row.current_period_end = datetime.fromtimestamp(period_end, timezone.utc)
                    deployment_result = await db.execute(select(Deployment).where(Deployment.id == uuid.UUID(deployment_id)))
                    hosting_deployment = deployment_result.scalar_one_or_none()
                    if hosting_deployment and hosting_deployment.hosting_checkout_session_id == checkout_session.get("id"):
                        hosting_deployment.hosting_checkout_session_id = None
                    await db.commit()

    elif event["type"] in {"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"}:
        subscription_data = event["data"]["object"]
        subscription_id = subscription_data["id"]
        sub_metadata = subscription_data.get("metadata") or {}
        from app.models.subscription import UserSubscription
        account_sub = await db.scalar(select(UserSubscription).where(
            UserSubscription.payment_provider == "stripe",
            UserSubscription.provider_subscription_id == subscription_id,
        ))
        if account_sub:
            if event["type"] == "customer.subscription.deleted" or subscription_data.get("status") == "canceled":
                from app.services.subscription_service import SubscriptionService
                return await SubscriptionService(db).end_subscription("stripe", subscription_id)
            if event["type"] == "customer.subscription.updated" and "cancel_at_period_end" in subscription_data:
                account = await db.get(User, account_sub.user_id, with_for_update=True)
                await db.refresh(account_sub)
                if account_sub.provider_subscription_id == subscription_id and account_sub.status != "canceled":
                    account_sub.cancel_at_period_end = bool(subscription_data["cancel_at_period_end"])
                    account.auto_renew = not account_sub.cancel_at_period_end
                    account_sub.next_billing_date = account_sub.current_period_end if account.auto_renew else None
                    await db.commit()
            return {"status": "success"}
        deployment_id = sub_metadata.get("deployment_id")
        row_result = await db.execute(select(HostingSubscription).where(
            HostingSubscription.stripe_subscription_id == subscription_id
        ))
        row = row_result.scalar_one_or_none()
        stale_subscription_event = False
        if not row and deployment_id:
            deployment_row_result = await db.execute(select(HostingSubscription).where(
                HostingSubscription.deployment_id == uuid.UUID(deployment_id)
            ))
            candidate = deployment_row_result.scalar_one_or_none()
            if candidate and candidate.stripe_subscription_id != subscription_id:
                terminal_states = {"canceled", "unpaid", "incomplete_expired"}
                if event["type"] == "customer.subscription.deleted" or candidate.status not in terminal_states:
                    stale_subscription_event = True
                else:
                    row = candidate
            else:
                row = candidate
        deployment = None
        if not row and not stale_subscription_event and event["type"] != "customer.subscription.deleted" and sub_metadata.get("deployment_id") and sub_metadata.get("user_id"):
            row = HostingSubscription(
                deployment_id=uuid.UUID(sub_metadata["deployment_id"]),
                user_id=uuid.UUID(sub_metadata["user_id"]),
                stripe_subscription_id=subscription_id,
                stripe_customer_id=subscription_data.get("customer"),
                status=subscription_data.get("status", "incomplete"),
            )
            db.add(row)
        if row:
            row.stripe_subscription_id = subscription_id
            row.status = subscription_data.get("status", row.status)
            row.stripe_customer_id = subscription_data.get("customer") or row.stripe_customer_id
            row.cancel_at_period_end = bool(subscription_data.get("cancel_at_period_end", False))
            if row.status in {"active", "trialing"}:
                row.last_payment_failed_at = None
            if row.status == "past_due":
                from datetime import datetime, timezone, timedelta
                if not row.last_payment_failed_at:
                    row.last_payment_failed_at = datetime.now(timezone.utc)
                failed_at = row.last_payment_failed_at
                if failed_at.tzinfo is None:
                    failed_at = failed_at.replace(tzinfo=timezone.utc)
                try:
                    from app.tasks.hosting_tasks import cancel_unpaid_hosting_after_grace
                    cancel_unpaid_hosting_after_grace.apply_async(
                        args=[str(row.id)],
                        countdown=max(0, int((failed_at + timedelta(days=max(0, settings.HOSTING_GRACE_PERIOD_DAYS)) - datetime.now(timezone.utc)).total_seconds())),
                    )
                except Exception:
                    logger.exception("Could not queue hosting grace-period cancellation")
            period_end = subscription_data.get("current_period_end")
            if period_end:
                from datetime import datetime, timezone
                row.current_period_end = datetime.fromtimestamp(period_end, timezone.utc)
            deployment_result = await db.execute(select(Deployment).where(Deployment.id == row.deployment_id))
            deployment = deployment_result.scalar_one_or_none()
            if deployment and row.status in {"unpaid", "canceled", "incomplete_expired"}:
                from app.services.deployment_providers import get_deployment_provider
                provider = get_deployment_provider(deployment.provider)
                if deployment.status != "suspended":
                    await provider.stop(deployment.site_id)
                    deployment.status = "suspended"
                    deployment.is_suspended = True
            elif deployment and row.status in {"active", "trialing"} and deployment.is_suspended:
                from app.services.deployment_providers import get_deployment_provider
                provider = get_deployment_provider(deployment.provider)
                ok, _ = await provider.rollback(deployment.site_id, deployment.current_version)
                if ok:
                    deployment.status = "live"
                    deployment.is_suspended = False
            await db.commit()

    elif event["type"] in {"checkout.session.async_payment_failed", "checkout.session.expired"}:
        checkout_session = event["data"]["object"]
        metadata = checkout_session.get("metadata") or {}
        if metadata.get("purchase_type") == "hosting_subscription":
            deployment_id = metadata.get("deployment_id")
            if deployment_id:
                deployment_result = await db.execute(select(Deployment).where(Deployment.id == uuid.UUID(deployment_id)))
                hosting_deployment = deployment_result.scalar_one_or_none()
                if hosting_deployment and hosting_deployment.hosting_checkout_session_id == checkout_session.get("id"):
                    hosting_deployment.hosting_checkout_session_id = None
                    await db.commit()
        if metadata.get("purchase_type") == "domain_registration":
            domain_result = await db.execute(select(Domain).where(Domain.id == uuid.UUID(metadata["domain_id"])))
            domain = domain_result.scalar_one_or_none()
            if domain and domain.registrar_status == "pending_payment":
                domain.registrar_status = "payment_failed" if event["type"].endswith("failed") else "checkout_expired"
                domain.verification_status = domain.registrar_status
                await db.commit()

    elif event["type"] == "invoice.payment_failed":
        invoice = event["data"]["object"]
        subscription_id = _invoice_subscription(invoice)
        if subscription_id:
            row_result = await db.execute(select(HostingSubscription).where(
                HostingSubscription.stripe_subscription_id == subscription_id
            ))
            row = row_result.scalar_one_or_none()
            if row:
                from datetime import datetime, timezone, timedelta
                if not row.last_payment_failed_at:
                    row.status = "past_due"
                    row.last_payment_failed_at = datetime.now(timezone.utc)
                else:
                    row.status = "past_due"
                failed_at = row.last_payment_failed_at
                if failed_at.tzinfo is None:
                    failed_at = failed_at.replace(tzinfo=timezone.utc)
                try:
                    from app.tasks.hosting_tasks import cancel_unpaid_hosting_after_grace
                    cancel_unpaid_hosting_after_grace.apply_async(
                        args=[str(row.id)],
                        countdown=max(0, int((failed_at + timedelta(days=max(0, settings.HOSTING_GRACE_PERIOD_DAYS)) - datetime.now(timezone.utc)).total_seconds())),
                    )
                except Exception:
                    logger.exception("Could not queue hosting grace-period cancellation")
                await db.commit()

            from app.models.subscription import UserSubscription
            u_sub_res = await db.execute(select(UserSubscription).where(
                UserSubscription.provider_subscription_id == subscription_id
            ))
            u_sub = u_sub_res.scalar_one_or_none()
            if u_sub:
                from app.services.subscription_service import SubscriptionService
                sub_svc = SubscriptionService(db)
                await sub_svc.handle_subscription_payment_failure(
                    provider="stripe",
                    event_id=event["id"],
                    user_id=u_sub.user_id,
                    user_email=None,
                    provider_sub_id=subscription_id,
                    payload=sanitize_gateway_payload(event),
                )

    elif event["type"] in ("invoice.payment_succeeded", "invoice.paid"):
        invoice = event["data"]["object"]
        if not (invoice.get("paid") or invoice.get("status") == "paid") or int(invoice.get("amount_paid") or 0) <= 0:
            logger.info("Ignoring unpaid/zero invoice.payment_succeeded event %s", event.get("id"))
            return {"status": "ignored_unpaid"}
        subscription_id = _invoice_subscription(invoice)
        if subscription_id:
            row_result = await db.execute(select(HostingSubscription).where(
                HostingSubscription.stripe_subscription_id == subscription_id
            ))
            row = row_result.scalar_one_or_none()
            if row:
                row.status = "active"
                row.last_payment_failed_at = None
                await db.commit()

            from app.models.subscription import UserSubscription
            u_sub_res = await db.execute(select(UserSubscription).where(
                UserSubscription.provider_subscription_id == subscription_id
            ))
            u_sub = u_sub_res.scalar_one_or_none()
            if u_sub:
                from app.services.subscription_service import SubscriptionService
                # Checkout owns the initial allowance. Only a new billing cycle
                # earns another one, independently of webhook delivery order.
                if invoice.get("billing_reason") != "subscription_cycle" or not invoice.get("id"):
                    return {"status": "ignored_non_renewal"}
                from app.core.plans import PLANS
                from app.models.subscription import SubscriptionEvent
                plan = u_sub.plan_id
                if plan == "free" and u_sub.status == "expired":
                    last = await db.scalar(select(SubscriptionEvent).where(
                        SubscriptionEvent.subscription_id == subscription_id,
                        SubscriptionEvent.provider_event_type == "subscription.payment_success",
                    ).order_by(SubscriptionEvent.processed_at.desc()).limit(1))
                    plan = (last.payload or {}).get("plan_id") if last else None
                if plan not in ("pro", "extreme") or u_sub.payment_provider != "stripe":
                    return {"status": "ignored"}
                expected = PLANS[plan][f"{u_sub.billing_cycle}_price_usd"]
                if invoice.get("currency", "").lower() != "usd" or int(invoice["amount_paid"]) < _minor(expected):
                    return {"status": "amount_mismatch"}
                start, end = _service_period(invoice)
                return await SubscriptionService(db).handle_subscription_payment_success(
                    provider="stripe", event_id=f"stripe_invoice:{invoice['id']}",
                    user_id=u_sub.user_id, user_email=None, plan_id=plan,
                    billing_cycle=u_sub.billing_cycle, provider_sub_id=subscription_id,
                    payload=invoice, renewal=True, period_start=start, period_end=end,
                )

    elif event["type"] == "payment_intent.succeeded":
        intent = event["data"]["object"]
        payment_intent_id = intent["id"]
        order_id_str = (intent.get("metadata") or {}).get("order_id")
        amount_received_cents = intent.get("amount_received")
        paid_ccy = str(intent.get("currency") or "USD").upper()

        if not order_id_str:
            raise HTTPException(status_code=400, detail="Missing order_id in payment metadata")

        try:
            order_uuid = uuid.UUID(order_id_str)
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="Invalid order_id format in payment metadata")

        order_res = await db.execute(select(Order).where(Order.id == order_uuid).with_for_update())
        order = order_res.scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        expected_ccy = str((order.extra_metadata or {}).get("currency") or "USD").upper()
        expected_cents = _minor(order.total)
        if (
            amount_received_cents is None
            or int(amount_received_cents) != expected_cents
            or paid_ccy != expected_ccy
        ):
            logger.error(
                "Stripe payment_intent amount/currency mismatch for order %s: paid %s %s, expected %s %s",
                order.id, amount_received_cents, paid_ccy, expected_cents, expected_ccy,
            )
            raise HTTPException(status_code=400, detail="Amount or currency mismatch detected")

        pay_res = await db.execute(select(Payment).where(Payment.order_id == order.id).with_for_update())
        payment = pay_res.scalar_one_or_none()
        if payment and payment.gateway != PaymentGateway.STRIPE:
            raise HTTPException(status_code=400, detail="Gateway mismatch on stored payment")

        if not payment:
            raise HTTPException(status_code=409, detail="No pending Stripe payment is associated with this order")
        if payment.status != PaymentStatus.PENDING:
            raise HTTPException(status_code=409, detail="Order payment is already in a terminal state")
        if payment.gateway_payment_id and payment.gateway_payment_id != payment_intent_id:
            raise HTTPException(status_code=409, detail="Stripe payment intent does not match the pending order payment")

        payment.status = PaymentStatus.CAPTURED
        payment.gateway_payment_id = payment_intent_id
        payment.gateway_response = sanitize_gateway_payload(event)
        payment.settlement_mode = "external" if (order.extra_metadata or {}).get("creator_slug") else "platform"

        if order.status != OrderStatus.COMPLETED:
            order.status = OrderStatus.COMPLETED
            await _fulfill_order_licenses(db, order)
        await db.flush()
        await db.commit()

    elif event["type"] in ("charge.refunded", "charge.dispute.created", "charge.dispute.closed"):
        obj = event["data"]["object"]
        pi_id = obj.get("payment_intent") or obj.get("charge")
        if event["type"].startswith("charge.dispute.") and obj.get("status") != "lost":
            # An open dispute (or a win) is not a completed refund.
            return await _record_billing_adjustment(db, "stripe", event_id, event["type"], obj)
        if pi_id:
            pay_res = await db.execute(
                select(Payment).where(Payment.gateway_payment_id == str(pi_id)).with_for_update()
            )
            payment = pay_res.scalar_one_or_none()
            if not payment:
                return await _record_billing_adjustment(db, "stripe", event_id, event["type"], obj)
            if payment:
                order_obj = await db.scalar(select(Order).where(Order.id == payment.order_id).with_for_update())
                if (
                    event["type"] == "charge.refunded"
                    and payment.settlement_mode == "external"
                    and event.get("account")
                ):
                    fee_value = obj.get("application_fee")
                    fee_id = fee_value.get("id") if isinstance(fee_value, dict) else fee_value
                    if fee_id:
                        try:
                            fee = await asyncio.to_thread(stripe.ApplicationFee.retrieve, fee_id)
                            charge_amount = int(obj.get("amount") or 0)
                            refunded_amount = int(obj.get("amount_refunded") or 0)
                            fee_amount = int(fee.get("amount") or 0)
                            already_refunded = int(fee.get("amount_refunded") or 0)
                            target_fee_refund = (fee_amount * refunded_amount // charge_amount) if charge_amount else fee_amount
                            refund_due = max(0, min(fee_amount - already_refunded, target_fee_refund - already_refunded))
                            if refund_due:
                                await asyncio.to_thread(
                                    stripe.ApplicationFee.create_refund,
                                    fee_id,
                                    amount=refund_due,
                                    idempotency_key=f"connect-fee-refund-{event.get('id')}",
                                )
                        except Exception as fee_err:
                            logger.exception("Could not refund Stripe application fee for payment %s", pi_id)
                            raise HTTPException(status_code=502, detail="Stripe refunded the buyer, but Site Studio could not reverse its seller commission. The webhook will retry.") from fee_err
                charge_total = int(obj.get("amount") or 0) if event["type"] == "charge.refunded" else _minor(payment.amount)
                reversed_total = int(obj.get("amount_refunded" if event["type"] == "charge.refunded" else "amount") or 0)
                if charge_total <= 0 or reversed_total <= 0:
                    return {"status": "ignored_invalid_adjustment"}
                order_meta = dict(order_obj.extra_metadata or {}) if order_obj else {}
                previous_ratio = Decimal(str(order_meta.get("refunded_ratio") or "0"))
                refund_ratio = max(previous_ratio, min(Decimal("1"), Decimal(reversed_total) / Decimal(charge_total)))
                payment.status = PaymentStatus.REFUNDED if refund_ratio >= 1 else PaymentStatus.CAPTURED
                payment.gateway_response = sanitize_gateway_payload(event)
                if order_obj:
                    order_obj.status = OrderStatus.REFUNDED if refund_ratio >= 1 else OrderStatus.COMPLETED
                    order_meta["refunded_ratio"] = str(refund_ratio)
                    order_obj.extra_metadata = order_meta
                    await _adjust_order_earnings_for_refund(db, order_obj.id, previous_ratio, refund_ratio)
                    if refund_ratio >= 1:
                        await _revoke_order_licenses(db, order_obj.id)
                await db.commit()
                logger.warning("Stripe %s processed for payment %s (order %s)", event["type"], pi_id, payment.order_id)

    return {"status": "success"}


@router.post("/webhook/razorpay")
async def razorpay_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Production-grade Razorpay webhook receiver.
    Subscribed events:
    - payment.captured: Automatically confirms payments even if the user closed their tab before /verify.
    - payment.failed: Logs failure details and flags payment as failed.
    - order.paid: Confirms order completion and generates licenses / tier upgrades.
    - subscription.charged: Grants or extends Pro / Extreme subscription tier & credits AI tokens.
    - subscription.halted / subscription.cancelled / subscription.completed: Downgrades tier to free.
    - subscription.authenticated: Confirms mandate setup.
    """
    payload = await request.body()
    signature = request.headers.get("x-razorpay-signature") or request.headers.get("X-Razorpay-Signature")
    
    if not signature:
        raise HTTPException(status_code=400, detail="Missing X-Razorpay-Signature header")

    webhook_secret = _require_secret(settings.RAZORPAY_WEBHOOK_SECRET)
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(expected, signature):
        logger.warning("Razorpay webhook signature verification failed")
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    import json
    try:
        data = json.loads(payload.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Deduplicate event ID AFTER cryptographic signature validation
    event_id = request.headers.get("x-razorpay-event-id") or request.headers.get("X-Razorpay-Event-Id") or hashlib.sha256(payload).hexdigest()
    if not await _claim_event(db, "razorpay", event_id):
        return {"status": "already_processed", "event_id": event_id}

    event = data.get("event")
    payload_data = data.get("payload", {})
    
    rz_payment = payload_data.get("payment", {}).get("entity", {})
    rz_order = payload_data.get("order", {}).get("entity", {})
    
    gateway_order_id = rz_order.get("id") or rz_payment.get("order_id")
    gateway_payment_id = rz_payment.get("id")

    # Locate Payment record with row lock
    payment = None
    if gateway_order_id:
        pay_res = await db.execute(select(Payment).where(Payment.gateway_order_id == gateway_order_id).with_for_update())
        payment = pay_res.scalar_one_or_none()
    
    if not payment and gateway_payment_id:
        pay_res = await db.execute(select(Payment).where(Payment.gateway_payment_id == gateway_payment_id).with_for_update())
        payment = pay_res.scalar_one_or_none()

    if event in ("payment.captured", "order.paid"):
        if not payment:
            logger.warning(f"Razorpay webhook: No matching payment found for order={gateway_order_id}, payment={gateway_payment_id}")
            await db.commit()
            return {"status": "ignored_no_order", "event": event}

        # Idempotent check: if already captured, do not re-fulfill
        if payment.status == PaymentStatus.CAPTURED:
            await db.commit()
            return {"status": "already_captured", "order_id": str(payment.order_id), "payment_id": payment.gateway_payment_id}

        # Validate paid amount and currency against expected payment amount
        paid = int(rz_payment.get("amount") or rz_order.get("amount_paid") or 0)
        ccy = (rz_payment.get("currency") or rz_order.get("currency") or "").upper()
        expected_minor = _minor(payment.amount)
        expected_ccy = (payment.currency or "INR").upper()

        if paid != expected_minor or ccy != expected_ccy:
            logger.error(
                "Razorpay webhook amount/currency mismatch for payment %s: paid %s %s, expected %s %s",
                payment.id, paid, ccy, expected_minor, expected_ccy
            )
            await db.commit()
            return {"status": "amount_mismatch"}

        try:
            payment.status = PaymentStatus.CAPTURED
            if gateway_payment_id:
                payment.gateway_payment_id = gateway_payment_id
            payment.gateway_signature = signature
            payment.gateway_response = sanitize_gateway_payload(data)

            order_res = await db.execute(
                select(Order)
                .options(selectinload(Order.user), selectinload(Order.items).selectinload(OrderItem.template))
                .where(Order.id == payment.order_id)
                .with_for_update()
            )
            order = order_res.scalar_one_or_none()
            if order and order.status != OrderStatus.COMPLETED:
                order.status = OrderStatus.COMPLETED
                await _fulfill_order_licenses(db, order, user_email=order.user.email if order.user else None)

            await db.flush()
            await db.commit()
            logger.info(f"Razorpay webhook: Payment {gateway_payment_id} successfully captured for order {payment.order_id}")
            return {"status": "captured_and_fulfilled", "order_id": str(payment.order_id), "payment_id": gateway_payment_id}
        except Exception as ex:
            await db.rollback()
            logger.exception("Failed to fulfill Razorpay order %s: %s", payment.order_id, ex)
            raise HTTPException(status_code=500, detail="Failed to fulfill payment")

    elif event == "payment.failed":
        if payment:
            if payment.status in (PaymentStatus.CAPTURED, PaymentStatus.REFUNDED):
                return {"status": "ignored_terminal_payment", "payment_id": payment.gateway_payment_id}
            payment.status = PaymentStatus.FAILED
            if gateway_payment_id and not payment.gateway_payment_id:
                payment.gateway_payment_id = gateway_payment_id
            payment.gateway_response = sanitize_gateway_payload(data)
            await db.commit()
            logger.info(f"Razorpay webhook: Marked payment {gateway_payment_id} as FAILED")
            return {"status": "failed_recorded", "payment_id": gateway_payment_id}
        return {"status": "ignored_failed_no_record", "event": event}

    elif event == "subscription.charged":
        rz_sub = payload_data.get("subscription", {}).get("entity", {})
        rz_sub_payment = payload_data.get("payment", {}).get("entity", {})
        sub_notes = rz_sub.get("notes", {}) or rz_sub_payment.get("notes", {})
        user_email = sub_notes.get("user_email") or rz_sub_payment.get("email")
        user_id_str = sub_notes.get("user_id")
        plan_id = (sub_notes.get("plan_id") or "").lower()
        billing_cycle = (sub_notes.get("billing_cycle") or "monthly").lower()
        sub_id = rz_sub.get("id") or rz_sub_payment.get("subscription_id")

        rz_pay_status = str(rz_sub_payment.get("status") or "").lower()
        if rz_pay_status != "captured" or not rz_sub_payment.get("id") or not sub_id:
            logger.warning("Ignoring uncaptured Razorpay subscription.charged event %s (status=%s)", event_id, rz_pay_status)
            return {"status": "ignored_uncaptured"}

        from app.core.plans import PLANS
        if plan_id not in ("pro", "extreme") or billing_cycle not in ("monthly", "annual"):
            logger.error("Ignoring Razorpay subscription.charged with invalid plan_id=%s", plan_id)
            return {"status": "invalid_plan"}
        plan_cfg = PLANS[plan_id]
        expected_inr = plan_cfg["annual_price_inr"] if billing_cycle == "annual" else plan_cfg["monthly_price_inr"]
        expected_paise = int(expected_inr * 100)
        paid_ccy = str(rz_sub_payment.get("currency") or "").upper()
        paid_paise = int(rz_sub_payment.get("amount") or 0)
        if paid_ccy != "INR" or paid_paise < expected_paise:
            logger.error(
                "Razorpay subscription.charged amount/currency mismatch for plan %s: paid %s %s, expected >= %s INR",
                plan_id, paid_paise, paid_ccy, expected_paise,
            )
            return {"status": "amount_mismatch"}

        from app.services.subscription_service import SubscriptionService
        sub_svc = SubscriptionService(db)
        parsed_user_id = None
        if user_id_str:
            try:
                parsed_user_id = uuid.UUID(user_id_str)
            except Exception:
                pass

        from app.models.subscription import SubscriptionEvent
        intent = await db.scalar(select(SubscriptionEvent).where(
            SubscriptionEvent.provider_event_id == f"rzp_intent:{sub_id}"))
        if intent and (intent.user_id != parsed_user_id or intent.payload.get("plan_id") != plan_id
                       or intent.payload.get("billing_cycle") != billing_cycle):
            return {"status": "intent_mismatch"}
        if intent and intent.status == "pending":
            intent.status = "processed"
        res = await sub_svc.handle_subscription_payment_success(
            provider="razorpay",
            event_id=f"razorpay_payment:{rz_sub_payment['id']}",
            period_start=_timestamp(rz_sub.get("current_start")),
            period_end=_timestamp(rz_sub.get("current_end")),
            user_id=parsed_user_id,
            user_email=user_email,
            plan_id=plan_id,
            billing_cycle=billing_cycle,
            provider_sub_id=sub_id,
            payload=sanitize_gateway_payload(payload_data),
        )
        if isinstance(res, dict) and res.get("status") == "success":
            res["status"] = "subscription_charged"
            res["tier"] = res.get("plan_id", plan_id)
        return res

    elif event in ("subscription.halted", "subscription.completed", "subscription.cancelled", "subscription.pending"):
        from app.services.subscription_service import SubscriptionService
        from app.models.subscription import UserSubscription
        sid = payload_data.get("subscription", {}).get("entity", {}).get("id")
        service = SubscriptionService(db)
        if event == "subscription.pending" and sid:
            sub = await db.scalar(select(UserSubscription).where(
                UserSubscription.payment_provider == "razorpay", UserSubscription.provider_subscription_id == sid))
            if sub:
                return await service.handle_subscription_payment_failure(
                    "razorpay", event_id, sub.user_id, None, sid, payload=payload_data)
            return {"status": "ignored"}
        return await service.end_subscription("razorpay", sid)

    elif event == "subscription.authenticated":
        logger.info("Razorpay webhook: subscription.authenticated received")
        return {"status": "subscription_authenticated", "event": event}

    elif event == "refund.processed":
        refund_entity = payload_data.get("refund", {}).get("entity", {})
        rz_pay_id = refund_entity.get("payment_id") or gateway_payment_id
        if rz_pay_id:
            pay_res = await db.execute(
                select(Payment).where(Payment.gateway_payment_id == str(rz_pay_id)).with_for_update()
            )
            rz_pay = pay_res.scalar_one_or_none()
            if rz_pay:
                order_obj = await db.scalar(select(Order).where(Order.id == rz_pay.order_id).with_for_update())
                paid_total = _minor(rz_pay.amount)
                refunded_total = int(refund_entity.get("amount") or 0)
                if order_obj and rz_pay.settlement_mode != "external":
                    meta = dict(order_obj.extra_metadata or {})
                    refunds = dict(meta.get("razorpay_refunds") or {})
                    refund_id = refund_entity.get("id")
                    if not refund_id or refunded_total <= 0:
                        return {"status": "ignored_invalid_adjustment"}
                    refunds[refund_id] = refunded_total
                    order_obj.extra_metadata = {**meta, "razorpay_refunds": refunds}
                    refunded_total = max(sum(refunds.values()), int(rz_payment.get("amount_refunded") or 0))
                if rz_pay.settlement_mode == "external" and order_obj:
                    try:
                        import warnings
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore", category=UserWarning)
                            import razorpay
                        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
                        remote_payment = await asyncio.to_thread(client.payment.fetch, str(rz_pay_id))
                        paid_total = int(remote_payment.get("amount") or paid_total)
                        refunded_total = int(remote_payment.get("amount_refunded") or refund_entity.get("amount") or 0)
                        transfer_response = await asyncio.to_thread(client.payment.transfers, str(rz_pay_id), {})
                        transfers = transfer_response.get("items", []) if isinstance(transfer_response, dict) else []
                        for transfer in transfers:
                            transfer_amount = int(transfer.get("amount") or 0)
                            already_reversed = int(transfer.get("amount_reversed") or 0)
                            target_reverse = transfer_amount if paid_total <= 0 else transfer_amount * refunded_total // paid_total
                            reverse_amount = max(0, min(transfer_amount - already_reversed, target_reverse - already_reversed))
                            if reverse_amount:
                                await asyncio.to_thread(
                                    client.transfer.reverse,
                                    transfer["id"],
                                    {"amount": reverse_amount},
                                )
                    except Exception as reversal_err:
                        logger.exception("Could not reverse Razorpay Route transfer for payment %s", rz_pay_id)
                        raise HTTPException(status_code=502, detail="Razorpay refunded the buyer, but Site Studio could not reverse the seller transfer. The webhook will retry.") from reversal_err
                refund_ratio = min(Decimal("1"), Decimal(refunded_total) / Decimal(paid_total)) if paid_total else Decimal("1")
                rz_pay.status = PaymentStatus.REFUNDED if refund_ratio >= 1 else PaymentStatus.CAPTURED
                rz_pay.gateway_response = sanitize_gateway_payload(data)
                if order_obj:
                    order_meta = dict(order_obj.extra_metadata or {})
                    previous_ratio = Decimal(str(order_meta.get("refunded_ratio") or "0"))
                    order_meta["refunded_ratio"] = str(max(previous_ratio, refund_ratio))
                    order_obj.extra_metadata = order_meta
                    await _adjust_order_earnings_for_refund(db, order_obj.id, previous_ratio, refund_ratio)
                    order_obj.status = OrderStatus.REFUNDED if refund_ratio >= 1 else OrderStatus.COMPLETED
                    if refund_ratio >= 1:
                        await _revoke_order_licenses(db, order_obj.id)
                await db.commit()
                logger.warning("Razorpay refund.processed handled for payment %s (order %s)", rz_pay_id, rz_pay.order_id)
                return {"status": "refund_recorded", "order_id": str(rz_pay.order_id)}
        return await _record_billing_adjustment(db, "razorpay", event_id, event, refund_entity, payment_id=rz_pay_id)

    return {"status": "unhandled_event", "event": event}



@router.get("/billing-report")
async def get_billing_report(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Consolidated billing & payment report for the authenticated user.
    Aggregates:
    - Real completed & pending orders (template purchases, token compute packs)
    - Active & historical recurring hosting subscriptions
    - Current Gemini AI token balance & quota
    - Financial aggregates (total spent, active subscriptions, total orders)
    """
    orders_res = await db.execute(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.template),
            selectinload(Order.payment)
        )
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
    )
    orders = orders_res.scalars().all()

    subs_res = await db.execute(
        select(HostingSubscription)
        .where(HostingSubscription.user_id == current_user.id)
        .order_by(HostingSubscription.created_at.desc())
    )
    subscriptions = subs_res.scalars().all()

    deployment_ids = [s.deployment_id for s in subscriptions]
    deployments_map = {}
    if deployment_ids:
        deps_res = await db.execute(select(Deployment).where(Deployment.id.in_(deployment_ids)))
        deployments_map = {d.id: d for d in deps_res.scalars().all()}

    completed_orders = [o for o in orders if o.status == OrderStatus.COMPLETED]
    total_spent_usd = sum((Decimal(str(o.total or 0)) for o in completed_orders), Decimal("0.00"))
    active_subs = [s for s in subscriptions if s.status in ("active", "trialing")]
    monthly_hosting_cost = len(active_subs) * 12.00

    order_records = []
    for o in orders:
        items_desc = []
        is_token_order = bool(o.extra_metadata and o.extra_metadata.get("type") == "ai_credits")
        credits_to_add = (o.extra_metadata or {}).get("credits_to_add", 0)

        if is_token_order:
            items_desc.append(f"Site Studio AI Compute Pack (+{credits_to_add} Credits)")
        elif o.items:
            for it in o.items:
                t_title = it.template.title if it.template else "Template Package"
                items_desc.append(f"{t_title} ({it.license_type or 'Standard'})")
        else:
            items_desc.append(o.notes or "Digital Product / Service")

        order_records.append({
            "id": str(o.id),
            "order_number": o.order_number,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "status": o.status.value if hasattr(o.status, "value") else str(o.status),
            "total": float(o.total),
            "subtotal": float(o.subtotal),
            "tax": float(o.tax),
            "currency": (o.extra_metadata or {}).get("currency", "USD"),
            "gateway": (
                o.payment.gateway.value if (o.payment and hasattr(o.payment.gateway, "value"))
                else ("UPI" if (o.extra_metadata or {}).get("upi_utr") else "Stripe")
            ),
            "items_summary": ", ".join(items_desc) if items_desc else "Site Studio Order",
            "receipt_url": f"/dashboard/receipt/{o.id}",
            "is_token_purchase": is_token_order,
            "credits_added": credits_to_add,
        })

    sub_records = []
    for s in subscriptions:
        dep = deployments_map.get(s.deployment_id)
        sub_records.append({
            "id": str(s.id),
            "deployment_id": str(s.deployment_id),
            "site_title": dep.title if dep else "Studio Hosted Website",
            "subdomain": dep.subdomain if dep else None,
            "custom_domain": dep.custom_domain if dep else None,
            "status": s.status,
            "monthly_price": 12.00,
            "currency": "USD",
            "stripe_subscription_id": s.stripe_subscription_id,
            "current_period_end": s.current_period_end.isoformat() if s.current_period_end else None,
            "cancel_at_period_end": s.cancel_at_period_end,
        })

    ai_credits = current_user.ai_credits if current_user.ai_credits is not None else 10

    return {
        "summary": {
            "total_spent_usd": float(total_spent_usd.quantize(Decimal("0.01"))),
            "total_orders_count": len(orders),
            "completed_orders_count": len(completed_orders),
            "active_hosting_subscriptions": len(active_subs),
            "monthly_recurring_spend_usd": round(monthly_hosting_cost, 2),
            "current_ai_credits": ai_credits,
            "user_email": current_user.email,
            "user_currency": current_user.currency or "USD",
        },
        "orders": order_records,
        "subscriptions": sub_records,
        "token_packs": [
            {
                "id": "tokens_50",
                "name": "Starter Compute Pack",
                "credits": 50,
                "price_usd": 5.00,
                "badge": "Entry",
                "description": "50 Site Studio AI Credits for autonomous repairs, code analysis, and AI Fill edits.",
                "popular": False,
            },
            {
                "id": "tokens_200",
                "name": "Pro Creator Pack",
                "credits": 200,
                "price_usd": 15.00,
                "badge": "Popular - Save 25%",
                "description": "200 Site Studio AI Credits for heavy multi-site workflows, instant AI Doctor auto-healing, and copy generation.",
                "popular": True,
            },
            {
                "id": "tokens_500",
                "name": "Studio Enterprise Pack",
                "credits": 500,
                "price_usd": 30.00,
                "badge": "Best Value - Save 40%",
                "description": "500 Site Studio AI Credits for high-volume agency builds, multi-agent synthesis, and production deployments.",
                "popular": False,
            },
        ],
    }


@router.post("/purchase-tokens")
async def purchase_tokens(
    payload: PurchaseTokensRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Initialize purchase of a Site Studio AI Token Compute Pack via Razorpay.
    Creates an official Order and initializes a Razorpay order.
    """
    user_tier = str(getattr(current_user, "subscription_tier", "free") or "free").lower()
    
    # Tier-based token pricing:
    # 1. Free users pay standard token rates
    # 2. Pro users get 40% discount on token packs
    # 3. Extreme users get 60% discount on token packs
    if user_tier in ("extreme", "agency", "enterprise"):
        tier_pricing = {
            "tokens_50": {"credits": 50, "price": Decimal("4.00"), "title": "50 Site Studio AI Credits (Extreme 60% OFF)"},
            "tokens_200": {"credits": 200, "price": Decimal("12.00"), "title": "200 Site Studio AI Credits (Extreme 60% OFF)"},
            "tokens_500": {"credits": 500, "price": Decimal("24.00"), "title": "500 Site Studio AI Credits (Extreme 60% OFF)"},
        }
    elif user_tier in ("pro", "creator_pro"):
        tier_pricing = {
            "tokens_50": {"credits": 50, "price": Decimal("6.00"), "title": "50 Site Studio AI Credits (Pro Discount - 40% OFF)"},
            "tokens_200": {"credits": 200, "price": Decimal("18.00"), "title": "200 Site Studio AI Credits (Pro Discount - 40% OFF)"},
            "tokens_500": {"credits": 500, "price": Decimal("35.00"), "title": "500 Site Studio AI Credits (Pro Discount - 42% OFF)"},
        }
    else:
        tier_pricing = {
            "tokens_50": {"credits": 50, "price": Decimal("10.00"), "title": "50 Site Studio AI Credits (Free Tier Rate)"},
            "tokens_200": {"credits": 200, "price": Decimal("30.00"), "title": "200 Site Studio AI Credits (Free Tier Rate)"},
            "tokens_500": {"credits": 500, "price": Decimal("60.00"), "title": "500 Site Studio AI Credits (Free Tier Rate)"},
        }

    pack = tier_pricing.get(payload.pack_id)
    if not pack:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid pack_id '{payload.pack_id}'. Choose from: {list(tier_pricing.keys())}"
        )

    usd_to_inr_rate = await get_usd_to_inr_rate()
    inr_amount = (pack["price"] * Decimal(str(usd_to_inr_rate))).quantize(Decimal("0.01"))
    amount_in_paise = int(inr_amount * 100)

    import random, string
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    order_num = f"TOK-{suffix}"

    order = Order(
        user_id=current_user.id,
        order_number=order_num,
        status=OrderStatus.PENDING,
        subtotal=pack["price"],
        discount=Decimal("0"),
        tax=Decimal("0"),
        total=pack["price"],
        notes=f"AI Compute Top-Up: {pack['title']}",
        extra_metadata={
            "type": "ai_credits",
            "pack_id": payload.pack_id,
            "credits_to_add": pack["credits"],
            "currency": "USD",
            "inr_amount": float(inr_amount),
        },
    )
    db.add(order)
    await db.flush()

    is_mock_allowed = _mock_payments_allowed()

    # ── 1. STRIPE TOKEN PACK CHECKOUT ──
    if payload.gateway == PaymentGateway.STRIPE:
        price_usd = pack["price"]
        amount_in_cents = int(price_usd * 100)
        is_stripe_configured = bool(
            settings.STRIPE_SECRET_KEY
            and not settings.STRIPE_SECRET_KEY.startswith(("sk_test_...", "your-"))
            and "mock" not in settings.STRIPE_SECRET_KEY.lower()
        )
        stripe_session_id = None
        checkout_url = None

        if is_stripe_configured:
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY
                session = await asyncio.to_thread(
                    stripe.checkout.Session.create,
                    line_items=[{
                        "price_data": {
                            "currency": "usd",
                            "product_data": {
                                "name": f"AI Site Studio Token Top-Up: {pack['title']}",
                                "description": f"{pack['credits']} AI Automation & Synthesis Tokens",
                            },
                            "unit_amount": amount_in_cents,
                        },
                        "quantity": 1,
                    }],
                    mode="payment",
                    client_reference_id=str(order.id),
                    customer_email=current_user.email,
                    success_url=f"{settings.FRONTEND_URL}/dashboard?tab=ai-tokens&success=true&order_id={order.id}&session_id={{CHECKOUT_SESSION_ID}}",
                    cancel_url=f"{settings.FRONTEND_URL}/dashboard?tab=ai-tokens&cancelled=true",
                    metadata={
                        "order_id": str(order.id),
                        "order_number": str(order.order_number),
                        "user_id": str(current_user.id),
                        "type": "ai_credits",
                        "pack_id": payload.pack_id,
                        "credits_to_add": str(pack["credits"]),
                    }
                )
                stripe_session_id = session.id
                checkout_url = session.url
            except Exception as s_err:
                logger.warning(f"Stripe token pack session create failed: {s_err}")
                if is_mock_allowed:
                    stripe_session_id = f"cs_mock_tok_{uuid.uuid4().hex[:12]}"
                    checkout_url = f"{settings.FRONTEND_URL}/dashboard?tab=ai-tokens&mock_stripe=true&order_id={order.id}"
                else:
                    raise HTTPException(status_code=502, detail="There is some issue processing your Stripe payment right now. Please try again later.")
        else:
            if not is_mock_allowed:
                raise HTTPException(status_code=503, detail="Stripe payment gateway is unavailable right now. Please try again later.")
            stripe_session_id = f"cs_mock_tok_{uuid.uuid4().hex[:12]}"
            checkout_url = f"{settings.FRONTEND_URL}/dashboard?tab=ai-tokens&mock_stripe=true&order_id={order.id}"

        payment = Payment(
            order_id=order.id,
            gateway=PaymentGateway.STRIPE,
            status=PaymentStatus.PENDING,
            amount=price_usd,
            currency="USD",
            gateway_order_id=stripe_session_id,
        )
        db.add(payment)
        await db.commit()
        await db.refresh(order)

        return {
            "status": "initiated",
            "order_id": str(order.id),
            "order_number": order.order_number,
            "gateway": "stripe",
            "gateway_order_id": stripe_session_id,
            "amount": amount_in_cents,
            "amount_usd": float(price_usd),
            "currency": "USD",
            "checkout_url": checkout_url,
            "key_id": settings.STRIPE_PUBLISHABLE_KEY or "pk_test_mock",
            "pack_id": payload.pack_id,
            "title": pack["title"],
            "credits": pack["credits"],
        }

    # ── 2. RAZORPAY SUBSCRIPTION CHECKOUT ──
    is_mock_key = (
        not settings.RAZORPAY_KEY_ID
        or settings.RAZORPAY_KEY_ID.startswith(("rzp_test_...", "your-"))
        or "change-me" in settings.RAZORPAY_KEY_ID
        or "mock" in settings.RAZORPAY_KEY_ID.lower()
    )

    rz_order_id = None
    if not is_mock_key:
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=UserWarning)
                import razorpay
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            rz_order = await asyncio.to_thread(
                client.order.create,
                {
                    "amount": amount_in_paise,
                    "currency": "INR",
                    "receipt": str(order.id)[:40],
                    "notes": {
                        "type": "ai_credits",
                        "pack_id": payload.pack_id,
                        "user_email": current_user.email,
                    }
                }
            )
            rz_order_id = rz_order["id"]
        except Exception as err:
            logger.warning(f"Could not create Razorpay order for token pack: {err}")
            if is_mock_allowed:
                rz_order_id = f"rzp_mock_tok_{uuid.uuid4().hex[:12]}"
            else:
                raise HTTPException(status_code=502, detail="There is some issue connecting to Razorpay right now. Please try again later.")
    else:
        if not is_mock_allowed:
            raise HTTPException(status_code=503, detail="Razorpay payment gateway is unavailable right now. Please try again later.")
        rz_order_id = f"rzp_mock_tok_{uuid.uuid4().hex[:12]}"

    payment = Payment(
        order_id=order.id,
        gateway=PaymentGateway.RAZORPAY,
        status=PaymentStatus.PENDING,
        amount=inr_amount,
        currency="INR",
        settlement_mode="platform",
        gateway_order_id=rz_order_id,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(order)

    return {
        "status": "initiated",
        "order_id": str(order.id),
        "order_number": order.order_number,
        "gateway": "razorpay",
        "gateway_order_id": rz_order_id,
        "amount": amount_in_paise,
        "amount_inr": float(inr_amount),
        "amount_usd": float(pack["price"]),
        "currency": "INR",
        "key_id": settings.RAZORPAY_KEY_ID if not is_mock_key else "rzp_test_mockkey",
        "credits": pack["credits"],
        "title": pack["title"],
    }


@router.post("/purchase-plan")
async def purchase_plan(
    payload: PurchasePlanRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Initialize purchase of a Studio Pro or Extreme subscription plan via Razorpay.
    Creates an official Order and initializes a Razorpay order.
    """
    from app.core.plans import get_plan_config, normalize_plan_id
    from app.core.plans import PLAN_ALIASES
    if payload.plan_id not in {*PLAN_ALIASES, "free"} or payload.billing_cycle not in ("monthly", "annual"):
        raise HTTPException(400, "Invalid plan or billing cycle.")
    from app.models.subscription import UserSubscription
    active = await db.scalar(select(UserSubscription).where(UserSubscription.user_id == current_user.id))
    clean_plan_id = normalize_plan_id(payload.plan_id)
    if active and active.provider_subscription_id and active.status in ("active", "past_due") and active.plan_id != "free":
        if clean_plan_id == "free":
            from app.services.subscription_service import SubscriptionService
            return await SubscriptionService(db).cancel_subscription_at_period_end(current_user)
        raise HTTPException(409, "Manage the current subscription in Billing first.")
    plan_cfg = get_plan_config(clean_plan_id)

    # Free plan instant switch
    if clean_plan_id == "free":
        current_user.subscription_tier = "free"
        current_user.subscription_expires_at = None
        current_user.subscription_status = "canceled"
        current_user.auto_renew = False
        current_user.ai_credits = max(0, current_user.purchased_ai_credits or 0)
        from app.services.entitlement_service import (
            EntitlementService,
            sync_extreme_seller_templates,
        )
        ent_svc = EntitlementService(db)
        sub = await ent_svc.get_or_create_user_subscription(current_user)
        sub.plan_id = "free"
        sub.status = "active"
        sub.cancel_at_period_end = False
        await sync_extreme_seller_templates(db, current_user)
        await db.commit()
        return {
            "status": "completed",
            "plan_id": "free",
            "title": plan_cfg["name"],
            "message": "Switched to Free plan successfully.",
            "free": True,
        }

    is_annual = payload.billing_cycle.lower() == "annual"
    total_price = plan_cfg["annual_price_usd"] if is_annual else plan_cfg["monthly_price_usd"]
    inr_amount = plan_cfg["annual_price_inr"] if is_annual else plan_cfg["monthly_price_inr"]
    amount_in_paise = int(inr_amount * 100)

    import random, string
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    order_num = f"SUB-{suffix}"

    order = Order(
        user_id=current_user.id,
        order_number=order_num,
        status=OrderStatus.PENDING,
        subtotal=total_price,
        discount=Decimal("0"),
        tax=Decimal("0"),
        total=total_price,
        notes=f"Subscription: {plan_cfg['name']} ({payload.billing_cycle.title()})",
        extra_metadata={
            "type": "subscription_plan",
            "plan_id": clean_plan_id,
            "billing_cycle": payload.billing_cycle,
            "credits_to_add": plan_cfg["included_ai_credits"],
            "currency": "USD",
            "inr_amount": float(inr_amount),
        },
    )
    db.add(order)
    await db.flush()

    is_mock_allowed = _mock_payments_allowed()

    # ── 1. STRIPE SUBSCRIPTION CHECKOUT ──
    if payload.gateway == PaymentGateway.STRIPE:
        amount_in_cents = int(total_price * 100)
        is_stripe_configured = bool(
            settings.STRIPE_SECRET_KEY
            and not settings.STRIPE_SECRET_KEY.startswith(("sk_test_...", "your-"))
            and "mock" not in settings.STRIPE_SECRET_KEY.lower()
        )
        stripe_session_id = None
        checkout_url = None

        if is_stripe_configured:
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY
                session = await asyncio.to_thread(
                    stripe.checkout.Session.create,
                    line_items=[{
                        "price_data": {
                            "currency": "usd",
                            "product_data": {
                                "name": f"AI Site Studio {plan_cfg['name']} Subscription",
                                "description": f"{payload.billing_cycle.title()} membership — {plan_cfg['included_ai_credits']} Monthly Automation Tokens",
                            },
                            "unit_amount": amount_in_cents,
                        },
                        "quantity": 1,
                    }],
                    mode="payment",
                    client_reference_id=str(order.id),
                    customer_email=current_user.email,
                    success_url=f"{settings.FRONTEND_URL}/subscribe?success=true&order_id={order.id}&session_id={{CHECKOUT_SESSION_ID}}",
                    cancel_url=f"{settings.FRONTEND_URL}/subscribe?cancelled=true",
                    metadata={
                        "order_id": str(order.id),
                        "order_number": str(order.order_number),
                        "user_id": str(current_user.id),
                        "type": "subscription_plan",
                        "plan_id": clean_plan_id,
                        "billing_cycle": payload.billing_cycle,
                    }
                )
                stripe_session_id = session.id
                checkout_url = session.url
            except Exception as s_err:
                logger.warning(f"Stripe subscription session create failed: {s_err}")
                if is_mock_allowed:
                    stripe_session_id = f"cs_mock_sub_{uuid.uuid4().hex[:12]}"
                    checkout_url = f"{settings.FRONTEND_URL}/subscribe?mock_stripe=true&order_id={order.id}"
                else:
                    raise HTTPException(status_code=502, detail="There is some issue connecting to Stripe right now. Please try again later.")
        else:
            if not is_mock_allowed:
                raise HTTPException(status_code=503, detail="Stripe payment gateway is unavailable right now. Please try again later.")
            stripe_session_id = f"cs_mock_sub_{uuid.uuid4().hex[:12]}"
            checkout_url = f"{settings.FRONTEND_URL}/subscribe?mock_stripe=true&order_id={order.id}"

        payment = Payment(
            order_id=order.id,
            gateway=PaymentGateway.STRIPE,
            status=PaymentStatus.PENDING,
            amount=total_price,
            currency="USD",
            gateway_order_id=stripe_session_id,
        )
        db.add(payment)
        await db.commit()
        await db.refresh(order)

        return {
            "status": "initiated",
            "order_id": str(order.id),
            "order_number": order.order_number,
            "gateway": "stripe",
            "gateway_order_id": stripe_session_id,
            "amount": amount_in_cents,
            "amount_usd": float(total_price),
            "currency": "USD",
            "checkout_url": checkout_url,
            "key_id": settings.STRIPE_PUBLISHABLE_KEY or "pk_test_mock",
            "plan_id": clean_plan_id,
            "billing_cycle": payload.billing_cycle,
            "title": f"{plan_cfg['name']} ({payload.billing_cycle.title()})",
        }

    # ── 2. RAZORPAY SUBSCRIPTION CHECKOUT ──
    is_mock_key = (
        not settings.RAZORPAY_KEY_ID
        or settings.RAZORPAY_KEY_ID.startswith(("rzp_test_...", "your-"))
        or "change-me" in settings.RAZORPAY_KEY_ID
        or "mock" in settings.RAZORPAY_KEY_ID.lower()
    )

    rz_order_id = None
    if not is_mock_key:
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=UserWarning)
                import razorpay
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            rz_order = await asyncio.to_thread(
                client.order.create,
                {
                    "amount": amount_in_paise,
                    "currency": "INR",
                    "receipt": str(order.id)[:40],
                    "notes": {
                        "type": "subscription_plan",
                        "plan_id": clean_plan_id,
                        "user_email": current_user.email,
                    }
                }
            )
            rz_order_id = rz_order["id"]
        except Exception as err:
            logger.warning(f"Could not create Razorpay order for subscription: {err}")
            if is_mock_allowed:
                rz_order_id = f"rzp_mock_sub_{uuid.uuid4().hex[:12]}"
            else:
                raise HTTPException(status_code=502, detail="There is some issue connecting to Razorpay right now. Please try again later.")
    else:
        if not is_mock_allowed:
            raise HTTPException(status_code=503, detail="Razorpay payment gateway is unavailable right now. Please try again later.")
        rz_order_id = f"rzp_mock_sub_{uuid.uuid4().hex[:12]}"

    payment = Payment(
        order_id=order.id,
        gateway=PaymentGateway.RAZORPAY,
        status=PaymentStatus.PENDING,
        amount=inr_amount,
        currency="INR",
        settlement_mode="platform",
        gateway_order_id=rz_order_id,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(order)

    return {
        "status": "initiated",
        "order_id": str(order.id),
        "order_number": order.order_number,
        "gateway": "razorpay",
        "gateway_order_id": rz_order_id,
        "amount": amount_in_paise,
        "amount_inr": float(inr_amount),
        "amount_usd": float(total_price),
        "currency": "INR",
        "key_id": settings.RAZORPAY_KEY_ID if not is_mock_key else "rzp_test_mockkey",
        "plan_id": clean_plan_id,
        "title": plan_cfg["name"],
        "credits": plan_cfg["included_ai_credits"],
        "billing_cycle": payload.billing_cycle,
    }


@router.get("/subscription-status")
async def get_subscription_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns the user's active subscription tier, expiration timestamp,
    days remaining, auto_renew state, and live deployment allowances.
    """
    now = datetime.now(timezone.utc)
    is_pro = current_user.is_pro_subscriber
    tier = (current_user.subscription_tier or "free").lower()
    expires_at = current_user.subscription_expires_at

    days_remaining = 0
    is_expired = False
    if expires_at:
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        if exp > now:
            days_remaining = max(0, (exp - now).days)
        else:
            is_expired = True

    # Count user's current live deployments
    from app.models.deployment import Deployment
    dep_res = await db.execute(
        select(func.count(Deployment.id)).where(
            Deployment.user_id == current_user.id,
            Deployment.status == "live",
        )
    )
    active_deployments_count = dep_res.scalar_one() or 0

    if tier in ("extreme", "agency"):
        max_deployments = 999
    elif is_pro:
        max_deployments = 3
    else:
        max_deployments = 1

    return {
        "tier": tier,
        "is_pro": is_pro,
        "is_expired": is_expired,
        "status": current_user.subscription_status or ("active" if is_pro else "free"),
        "expires_at": expires_at.isoformat() if expires_at else None,
        "days_remaining": days_remaining,
        "auto_renew": current_user.auto_renew,
        "max_deployments": max_deployments,
        "active_deployments": active_deployments_count,
        "included_hosting": is_pro or tier in ("extreme", "agency"),
        "hosting_cost_per_extra_site": 12.00,
    }
