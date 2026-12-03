"""
AI Site Studio — Payment Engine REST Endpoints
Handles checkout session creation, signature verification, webhook processing, and config diagnostics.
Features:
- Stripe Checkout Session creation (omits payment_method_types per Stripe best practices)
- Razorpay order creation and HMAC-SHA256 signature verification
- Raw webhook verification with idempotency check
- Diagnostic configuration verification
"""

import logging
import uuid
from decimal import Decimal
from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.payment_scaffold import (
    ScaffoldCheckoutRequest,
    ScaffoldCheckoutResponse,
    ScaffoldVerifyRequest,
    ScaffoldVerifyResponse,
    ScaffoldWebhookResponse,
)
from app.services.payment_engine import (
    payment_engine,
    SignatureVerifyPayload,
    OrderStatus,
    PaymentConfigurationError,
)
from app.core.database import get_db
from app.core.dependencies import get_current_user, require_admin
from app.models.user import User
from app.models.order import Order
from app.models.payment import PaymentGateway
from app.schemas.payment import PaymentInitRequest

logger = logging.getLogger("app.api.v1.routes.payment_engine")

router = APIRouter(tags=["Payment Engine & Checkout"])


@router.get(
    "/verify-config",
    summary="Verify Payment Gateway Configuration",
    description="Inspects active Stripe, Razorpay, or Mock payment gateway credentials and readiness.",
)
async def verify_payment_config(current_admin: User = Depends(require_admin)):
    try:
        adapter = payment_engine.get_adapter()
    except PaymentConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return adapter.verify_config()


@router.post(
    "/create-checkout-session",
    response_model=ScaffoldCheckoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Create Checkout Session / Payment Order",
    description="Initializes a Stripe Checkout Session or Razorpay Order with order metadata.",
)
async def create_checkout_session(
    payload: ScaffoldCheckoutRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a checkout only for the authenticated owner's persisted order."""
    if not payload.order_id:
        raise HTTPException(status_code=400, detail="A Site Studio order ID is required.")
    try:
        order_uuid = uuid.UUID(str(payload.order_id))
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid order ID.")

    order = await db.scalar(select(Order).where(Order.id == order_uuid).with_for_update())
    if not order or order.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    if str(getattr(order.status, "value", order.status)).lower() != "pending":
        raise HTTPException(status_code=409, detail="This order is not awaiting payment.")

    order_currency = str((order.extra_metadata or {}).get("currency") or "USD").upper()
    if payload.amount.quantize(Decimal("0.01")) != Decimal(str(order.total)).quantize(Decimal("0.01")):
        raise HTTPException(status_code=400, detail="Checkout amount must match the stored order total.")
    if str(payload.currency or "USD").upper() != order_currency:
        raise HTTPException(status_code=400, detail="Checkout currency must match the stored order currency.")

    # Payout recipients and fees are derived from the purchased template by the
    # canonical payment route. Client-supplied seller/Connect values are ignored.
    provider = str(payload.provider or "stripe").strip().lower()
    try:
        gateway = PaymentGateway(provider)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Unsupported payment provider.") from exc
    if gateway not in (PaymentGateway.STRIPE, PaymentGateway.RAZORPAY):
        raise HTTPException(status_code=400, detail="Choose Stripe or Razorpay for checkout.")
    if gateway == PaymentGateway.STRIPE and order_currency != "USD":
        raise HTTPException(status_code=400, detail="Stripe checkout is configured for USD orders. Choose Razorpay for this order's currency.")

    from app.api.v1.routes.payment import initiate_payment

    payment_response = await initiate_payment(
        PaymentInitRequest(order_id=str(order.id), gateway=gateway),
        request,
        db,
        current_user,
    )
    result_success = bool(payment_response.gateway_order_id and payment_response.gateway_order_id != "free_completed")
    result_provider = gateway.value
    result_session_id = payment_response.gateway_order_id
    result_checkout_url = payment_response.checkout_url or ""
    result_amount = float(Decimal(str(payment_response.amount)) / Decimal("100"))
    result_currency = payment_response.currency
    result_publishable_key = payment_response.key_id
    return ScaffoldCheckoutResponse(
        success=result_success,
        provider=result_provider,
        order_id=str(order.id),
        session_id=result_session_id,
        checkout_url=result_checkout_url,
        amount=result_amount,
        currency=result_currency,
        publishable_key=result_publishable_key,
        metadata={"purchase_type": "marketplace_order", "order_id": str(order.id)},
    )


@router.post(
    "/verify",
    response_model=ScaffoldVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Payment Signature",
    description="Cryptographically verifies payment capture from client redirect or callback.",
)
async def verify_payment_signature(
    payload: ScaffoldVerifyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.models.payment import Payment

    # Ensure authenticated caller owns the order/payment when mapped to a Site Studio record
    try:
        order_uuid = uuid.UUID(str(payload.order_id))
        order = await db.scalar(select(Order).where(Order.id == order_uuid))
    except (ValueError, TypeError):
        order = None

    if not order:
        payment = await db.scalar(
            select(Payment).where(
                (Payment.gateway_order_id == payload.order_id)
                | (Payment.gateway_payment_id == payload.payment_id)
            )
        )
        if payment:
            order = await db.scalar(select(Order).where(Order.id == payment.order_id))

    if not order or order.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Order not found")

    sig_payload = SignatureVerifyPayload(
        order_id=payload.order_id,
        payment_id=payload.payment_id,
        signature=payload.signature,
        provider=payload.provider,
    )
    try:
        result = await payment_engine.verify_signature(sig_payload)
    except PaymentConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return ScaffoldVerifyResponse(
        valid=result.valid,
        order_id=result.order_id,
        payment_id=result.payment_id,
        provider=result.provider,
        status=result.status.value,
        error=result.error,
    )


@router.post(
    "/webhook/{provider}",
    response_model=ScaffoldWebhookResponse,
    status_code=status.HTTP_200_OK,
    summary="Process Payment Gateway Webhook",
    description="Receives raw webhook events, validates cryptographic signatures, and guarantees idempotency.",
)
async def process_payment_webhook(
    provider: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    headers_dict = dict(request.headers)

    try:
        res = await payment_engine.process_webhook(
            provider=provider.lower().strip(),
            raw_body=raw_body,
            headers=headers_dict,
            db=db,
        )
        return ScaffoldWebhookResponse(
            status=res.get("status", "processed"),
            event_id=res.get("event_id"),
            event_type=res.get("event_type"),
            order_id=res.get("order_id"),
            amount=res.get("amount"),
            provider=provider,
        )
    except PaymentConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (ValueError, KeyError, TypeError) as exc:
        logger.warning(f"Webhook validation error for provider '{provider}': {exc}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Webhook verification failed: {str(exc)}",
        ) from exc
    except Exception as exc:
        logger.exception(f"Internal webhook processing error for provider '{provider}': {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook processing failed internally.",
        ) from exc
