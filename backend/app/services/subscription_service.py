"""
Subscription Service — Handles recurring billing lifecycle, customer mandates,
Stripe Billing, Razorpay Subscriptions, webhook idempotency, and grace periods.
"""

import uuid
import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.plans import get_plan_config, normalize_plan_id, FAIR_USE_POLICY, PLAN_ALIASES
from app.models.user import User
from app.models.subscription import UserSubscription, SubscriptionEvent
from app.services.entitlement_service import EntitlementService, add_months, as_utc

logger = logging.getLogger("subscriptions")


class SubscriptionService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.entitlement_service = EntitlementService(db)

    async def initiate_subscription_checkout(
        self,
        user: User,
        plan_id: str,
        billing_cycle: str = "monthly",
        gateway: str = "razorpay",
    ) -> Dict[str, Any]:
        """
        Initiates a recurring subscription checkout using native recurring payment objects.
        Both providers require a recurring subscription. A one-time order
        cannot replace a mandate when the provider is unavailable.
        """
        if plan_id not in {*PLAN_ALIASES, "free"} or billing_cycle not in ("monthly", "annual") or gateway not in ("stripe", "razorpay"):
            raise HTTPException(400, "Invalid subscription plan, cycle or gateway.")
        normalized_plan = normalize_plan_id(plan_id)
        current = await self.entitlement_service.get_or_create_user_subscription(user)
        if current.provider_subscription_id and current.status in ("active", "past_due") and current.plan_id != "free":
            if normalized_plan == "free":
                return await self.cancel_subscription_at_period_end(user)
            raise HTTPException(409, "You already have a recurring plan. Manage it in Billing before starting another subscription.")
        if normalized_plan == "free":
            # Immediate downgrade/switch to free
            sub = await self.entitlement_service.get_or_create_user_subscription(user)
            sub.plan_id = "free"
            sub.status = "active"
            sub.cancel_at_period_end = False
            sub.is_trial = True
            user.subscription_tier = "free"
            user.subscription_status = "active"
            user.ai_credits = max(0, user.purchased_ai_credits or 0)
            from app.services.entitlement_service import sync_extreme_seller_templates
            await sync_extreme_seller_templates(self.db, user)
            await self.db.commit()
            return {
                "status": "completed",
                "plan_id": "free",
                "message": "Switched to Free Starter tier successfully.",
                "free": True,
            }

        plan_cfg = get_plan_config(normalized_plan)
        is_annual = billing_cycle.lower() == "annual"

        usd_price = plan_cfg["annual_price_usd"] if is_annual else plan_cfg["monthly_price_usd"]
        inr_price = plan_cfg["annual_price_inr"] if is_annual else plan_cfg["monthly_price_inr"]

        # -------------------------------------------------------------------
        # STRIPE SUBSCRIPTION FLOW
        # -------------------------------------------------------------------
        if gateway == "stripe":
            if not settings.STRIPE_SECRET_KEY.startswith(("sk_", "rk_")) or not settings.STRIPE_WEBHOOK_SECRET or settings.STRIPE_WEBHOOK_SECRET.startswith("your-"):
                raise HTTPException(503, "Stripe subscription checkout is not configured.")
            import stripe
            stripe.api_key = settings.STRIPE_SECRET_KEY

            # Ensure Stripe customer exists
            customer_id = user.stripe_customer_id
            if not customer_id:
                try:
                    c = await asyncio.to_thread(
                        stripe.Customer.create,
                        email=user.email,
                        name=user.full_name or user.username or user.email,
                        metadata={"user_id": str(user.id)},
                    )
                    customer_id = c.id
                    user.stripe_customer_id = customer_id
                    self.db.add(user)
                    await self.db.flush()
                except Exception as ex:
                    logger.warning(f"Could not create Stripe customer: {ex}")

            unit_amount_cents = int(usd_price * 100)
            interval = "year" if is_annual else "month"

            session_params = {
                "mode": "subscription",
                "customer": customer_id,
                "customer_email": user.email if not customer_id else None,
                "client_reference_id": str(user.id),
                "metadata": {
                    "purchase_type": "user_subscription",
                    "user_id": str(user.id),
                    "plan_id": normalized_plan,
                    "billing_cycle": billing_cycle,
                },
                "subscription_data": {
                    "metadata": {
                        "user_id": str(user.id),
                        "plan_id": normalized_plan,
                        "billing_cycle": billing_cycle,
                    }
                },
                "line_items": [
                    {
                        "price_data": {
                            "currency": "usd",
                            "product_data": {
                                "name": f"Site Studio {plan_cfg['name']}",
                                "description": f"{plan_cfg['description']} ({billing_cycle.title()})",
                            },
                            "unit_amount": unit_amount_cents,
                            "recurring": {"interval": interval},
                        },
                        "quantity": 1,
                    }
                ],
                "success_url": f"{settings.FRONTEND_URL.rstrip('/')}/dashboard?tab=billing&session_id={{CHECKOUT_SESSION_ID}}&status=success",
                "cancel_url": f"{settings.FRONTEND_URL.rstrip('/')}/pricing?cancelled=true",
            }
            # Clean None kwargs
            clean_params = {k: v for k, v in session_params.items() if v is not None}
            try:
                checkout_session = await asyncio.to_thread(stripe.checkout.Session.create, **clean_params)
            except Exception as exc:
                raise HTTPException(502, "Stripe checkout could not start. Please try again later.") from exc

            return {
                "status": "initiated",
                "gateway": "stripe",
                "checkout_url": checkout_session.url,
                "session_id": checkout_session.id,
                "plan_id": normalized_plan,
                "billing_cycle": billing_cycle,
                "amount_usd": float(usd_price),
            }

        # -------------------------------------------------------------------
        # RAZORPAY SUBSCRIPTION FLOW
        # -------------------------------------------------------------------
        amount_paise = int(inr_price * 100)
        if not (settings.RAZORPAY_KEY_ID.startswith("rzp_") and settings.RAZORPAY_KEY_SECRET
                and settings.RAZORPAY_WEBHOOK_SECRET and not settings.RAZORPAY_WEBHOOK_SECRET.startswith("your-")):
            raise HTTPException(503, "Razorpay subscriptions require API credentials and a configured webhook.")
        try:
            import razorpay
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

            # Create or fetch razorpay recurring plan
            period = "yearly" if is_annual else "monthly"
            plan_res = await asyncio.to_thread(client.plan.create, {
                "period": period,
                "interval": 1,
                "item": {
                    "name": f"Site Studio {plan_cfg['name']}",
                    "amount": amount_paise,
                    "currency": "INR",
                    "description": f"Site Studio {plan_cfg['name']} ({billing_cycle.title()})",
                },
                "notes": {"plan_id": normalized_plan, "billing_cycle": billing_cycle},
            })
            rz_plan_id = plan_res["id"]

            # Create Subscription object
            sub_res = await asyncio.to_thread(client.subscription.create, {
                "plan_id": rz_plan_id,
                "total_count": 12 if is_annual else 36,
                "quantity": 1,
                "customer_notify": 1,
                "notes": {
                    "user_id": str(user.id),
                    "user_email": user.email,
                    "plan_id": normalized_plan,
                    "billing_cycle": billing_cycle,
                },
            })
            rz_sub_id = sub_res["id"]
        except Exception as exc:
            raise HTTPException(502, "Razorpay could not start recurring checkout. Please try again later.") from exc

        # A checkout attempt is not a paid subscription. Only the signed charge
        # event may change the current plan, balance or provider binding.
        self.db.add(SubscriptionEvent(
            provider="razorpay", provider_event_id=f"rzp_intent:{rz_sub_id}",
            provider_event_type="subscription.checkout", subscription_id=rz_sub_id,
            user_id=user.id, status="pending",
            payload={"plan_id": normalized_plan, "billing_cycle": billing_cycle},
        ))
        await self.db.commit()

        return {
            "status": "initiated",
            "gateway": "razorpay",
            "subscription_id": rz_sub_id,
            "key_id": settings.RAZORPAY_KEY_ID,
            "amount": amount_paise,
            "amount_inr": float(inr_price),
            "amount_usd": float(usd_price),
            "currency": "INR",
            "plan_id": normalized_plan,
            "title": plan_cfg["name"],
            "credits": plan_cfg["included_ai_credits"],
            "billing_cycle": billing_cycle,
        }

    # -----------------------------------------------------------------------
    # DURABLE WEBHOOK & SUBSCRIPTION LIFECYCLE PROCESSING
    # -----------------------------------------------------------------------

    async def handle_subscription_payment_success(
        self,
        provider: str,
        event_id: str,
        user_id: Optional[uuid.UUID],
        user_email: Optional[str],
        plan_id: str,
        billing_cycle: str,
        provider_sub_id: Optional[str],
        payload: Optional[dict] = None,
        period_start: Optional[datetime] = None,
        period_end: Optional[datetime] = None,
        renewal: bool = False,
    ) -> Dict[str, Any]:
        """
        Handles verified subscription payment success (initial or renewal).
        - Enforces idempotency via SubscriptionEvent table.
        - Grants monthly credit allowance once per cycle.
        - Updates period boundaries and clears past_due status.
        """
        # Serialize checkout return, webhooks and allowance resets for one account.
        if not provider_sub_id or (not user_id and not user_email):
            raise HTTPException(400, "Missing subscription identity.")
        match = User.id == user_id if user_id else func.lower(User.email) == user_email.strip().lower()
        user = await self.db.scalar(select(User).where(match).with_for_update().execution_options(populate_existing=True))
        if not user:
            raise HTTPException(404, "Subscription account not found.")
        existing = await self.db.scalar(select(SubscriptionEvent).where(SubscriptionEvent.provider_event_id == event_id))
        if existing:
            return {"status": "already_processed", "event_id": event_id}

        user_sub = await self.entitlement_service.get_or_create_user_subscription(user)
        same = user_sub.provider_subscription_id == provider_sub_id and user_sub.payment_provider == provider
        if renewal and not same:
            return {"status": "ignored_stale"}
        if same and user_sub.status == "canceled":
            return {"status": "ignored_stale"}
        if not same and user_sub.provider_subscription_id:
            previous = await self.db.scalar(select(SubscriptionEvent.id).where(
                SubscriptionEvent.subscription_id == provider_sub_id,
                SubscriptionEvent.provider_event_type == "subscription.payment_success",
            ).limit(1))
            if previous or (user_sub.status in ("active", "past_due") and user_sub.plan_id != "free"):
                return {"status": "ignored_stale"}
        if same and period_start and user_sub.last_successful_payment_at and user_sub.current_period_start:
            if period_start <= as_utc(user_sub.current_period_start):
                return {"status": "already_processed", "event_id": event_id}
        if same and not renewal and provider == "stripe" and user_sub.last_successful_payment_at:
            return {"status": "already_processed", "event_id": event_id}

        from app.api.v1.routes.payment import sanitize_gateway_payload
        self.db.add(SubscriptionEvent(
            provider=provider, provider_event_id=event_id, provider_event_type="subscription.payment_success",
            subscription_id=provider_sub_id, user_id=user.id,
            payload={**sanitize_gateway_payload(payload or {}), "plan_id": plan_id, "billing_cycle": billing_cycle},
            status="processed",
        ))

        # 3. Apply Plan Entitlements
        normalized_plan = normalize_plan_id(plan_id)
        plan_cfg = get_plan_config(normalized_plan)
        now = datetime.now(timezone.utc)
        start = period_start or now
        end = period_end or add_months(start, 12 if billing_cycle == "annual" else 1)
        if end <= start or end <= now:
            raise HTTPException(400, "Invalid or expired paid period.")
        scheduled = same and user_sub.cancel_at_period_end

        user.subscription_tier = normalized_plan
        user.subscription_status = "active"
        user.subscription_expires_at = end
        user.auto_renew = not scheduled

        credits_to_grant = plan_cfg["included_ai_credits"]
        # Replace expiring plan credits while carrying the unspent paid top-up bucket.
        user.ai_credits = credits_to_grant + max(0, user.purchased_ai_credits or 0)

        # Update primary UserSubscription
        user_sub.is_trial = False
        user_sub.plan_id = normalized_plan
        user_sub.billing_cycle = billing_cycle
        user_sub.payment_provider = provider
        user_sub.provider_subscription_id = provider_sub_id or user_sub.provider_subscription_id
        user_sub.status = "active"
        from app.services.entitlement_service import sync_extreme_seller_templates
        await sync_extreme_seller_templates(self.db, user)
        user_sub.current_period_start = start
        user_sub.current_period_end = end
        user_sub.next_billing_date = None if scheduled else end
        user_sub.last_successful_payment_at = now
        user_sub.grace_period_end = None
        user_sub.cancel_at_period_end = scheduled
        if not scheduled:
            user_sub.canceled_at = None

        await self.db.commit()

        logger.info(
            f"Successfully activated/renewed {normalized_plan} plan for {user.email}. Granted {credits_to_grant} AI credits. New balance: {user.ai_credits}"
        )
        return {
            "status": "success",
            "user_email": user.email,
            "plan_id": normalized_plan,
            "credits_granted": credits_to_grant,
            "period_end": user_sub.current_period_end.isoformat(),
        }

    async def handle_subscription_payment_failure(
        self,
        provider: str,
        event_id: str,
        user_id: Optional[uuid.UUID],
        user_email: Optional[str],
        provider_sub_id: Optional[str],
        error_reason: str = "Payment declined",
        payload: Optional[dict] = None,
    ) -> Dict[str, Any]:
        """
        Handles payment failure without immediately destroying customer websites:
        - Marks subscription past_due.
        - Sets a 3-day grace period.
        - Preserves existing websites during grace.
        """
        # Idempotency check
        current = None
        if provider_sub_id:
            current = await self.db.scalar(select(UserSubscription).where(
                UserSubscription.provider_subscription_id == provider_sub_id,
                UserSubscription.payment_provider == provider,
            ))
            if not current or current.status in ("canceled", "expired"):
                return {"status": "ignored_stale"}
            user_id = current.user_id
            await self.db.get(User, user_id, with_for_update=True, populate_existing=True)
            await self.db.refresh(current)
            if current.provider_subscription_id != provider_sub_id or current.status in ("canceled", "expired"):
                return {"status": "ignored_stale"}
            invoice = ((payload or {}).get("data") or {}).get("object") or {}
            if provider == "stripe" and invoice.get("id"):
                paid = await self.db.scalar(select(SubscriptionEvent.id).where(
                    SubscriptionEvent.provider_event_id == f"stripe_invoice:{invoice['id']}"))
                if paid or invoice.get("billing_reason") == "subscription_create":
                    return {"status": "ignored_stale"}
        stmt = select(SubscriptionEvent).where(SubscriptionEvent.provider_event_id == event_id)
        res = await self.db.execute(stmt)
        if res.scalar_one_or_none():
            return {"status": "already_processed"}

        from app.api.v1.routes.payment import sanitize_gateway_payload
        sanitized_payload = sanitize_gateway_payload(payload) if payload is not None else None

        sub_event = SubscriptionEvent(
            provider=provider,
            provider_event_id=event_id,
            provider_event_type="subscription.payment_failed",
            subscription_id=provider_sub_id,
            user_id=user_id,
            payload=sanitized_payload,
            status="processed",
            error_message=error_reason,
        )
        self.db.add(sub_event)

        user = None
        if user_id:
            user = await self.db.get(User, user_id)
        if not user and user_email:
            u_res = await self.db.execute(select(User).where(func.lower(User.email) == user_email.strip().lower()))
            user = u_res.scalar_one_or_none()

        if user:
            now = datetime.now(timezone.utc)
            grace_days = FAIR_USE_POLICY["grace_period_days"]
            user_sub = current if provider_sub_id else await self.entitlement_service.get_or_create_user_subscription(user)
            if user_sub.status != "past_due" or not user_sub.grace_period_end:
                user_sub.grace_period_end = now + timedelta(days=grace_days)
            user.subscription_status = user_sub.status = "past_due"
            user_sub.last_failed_payment_at = now
            # Repeated collection attempts cannot keep extending the grace period.
            if not user.subscription_expires_at or as_utc(user.subscription_expires_at) < as_utc(user_sub.grace_period_end):
                user.subscription_expires_at = user_sub.grace_period_end
            await self.db.commit()

            logger.warning(
                f"Subscription payment failed for user {user.email}. Placed in {grace_days}-day grace period until {user_sub.grace_period_end}"
            )

        return {"status": "past_due_recorded", "event_id": event_id}

    async def _set_cancellation(self, user: User, cancel: bool) -> Dict[str, Any]:
        await self.db.refresh(user, with_for_update=True)
        sub = await self.entitlement_service.get_or_create_user_subscription(user)
        if sub.plan_id == "free" or sub.status not in ("active", "past_due"):
            raise HTTPException(409, "There is no active paid subscription to change.")
        sid = sub.provider_subscription_id
        if sub.payment_provider in ("stripe", "razorpay") and not sid:
            raise HTTPException(409, "This purchase has no recurring subscription. It expires at period end.")
        if sub.cancel_at_period_end != cancel:
            try:
                if sub.payment_provider == "stripe":
                    if not settings.STRIPE_SECRET_KEY:
                        raise HTTPException(503, "Stripe is not configured.")
                    import stripe
                    updated = await asyncio.to_thread(
                        stripe.Subscription.modify, sid, api_key=settings.STRIPE_SECRET_KEY,
                        cancel_at_period_end=cancel,
                    )
                    if updated.get("id") != sid or updated.get("cancel_at_period_end") is not cancel:
                        raise HTTPException(502, "Stripe did not confirm this change.")
                elif sub.payment_provider == "razorpay":
                    if not cancel:
                        raise HTTPException(409, "Start a new Razorpay subscription after the current period ends.")
                    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
                        raise HTTPException(503, "Razorpay is not configured.")
                    import razorpay
                    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
                    updated = await asyncio.to_thread(client.subscription.cancel, sid, {"cancel_at_cycle_end": 1})
                    if updated.get("id") != sid:
                        raise HTTPException(502, "Razorpay did not confirm this change.")
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(502, "The billing provider could not confirm the change. Check Billing before retrying.") from exc
            sub.cancel_at_period_end = cancel
            sub.canceled_at = datetime.now(timezone.utc) if cancel else None
            sub.next_billing_date = None if cancel else sub.current_period_end
            user.auto_renew = not cancel
            await self.db.commit()
        return {
            "status": "cancellation_scheduled" if cancel else "reactivated",
            "effective_date": sub.current_period_end.isoformat() if sub.current_period_end else None,
            "message": "Your access continues until the end of this paid period." if cancel else "Automatic renewal is active.",
        }

    async def cancel_subscription_at_period_end(self, user: User) -> Dict[str, Any]:
        return await self._set_cancellation(user, True)

    async def reactivate_subscription(self, user: User) -> Dict[str, Any]:
        return await self._set_cancellation(user, False)

    async def end_subscription(self, provider: str, sid: str) -> dict:
        if not sid:
            return {"status": "ignored"}
        sub = await self.db.scalar(select(UserSubscription).where(
            UserSubscription.payment_provider == provider, UserSubscription.provider_subscription_id == sid,
        ))
        if not sub:
            return {"status": "ignored"}
        user = await self.db.get(User, sub.user_id, with_for_update=True)
        await self.db.refresh(sub)
        if sub.provider_subscription_id != sid or sub.payment_provider != provider:
            return {"status": "ignored"}
        sub.status = user.subscription_status = "canceled"
        sub.plan_id = user.subscription_tier = "free"
        sub.canceled_at = datetime.now(timezone.utc)
        sub.next_billing_date = sub.grace_period_end = None
        sub.cancel_at_period_end = user.auto_renew = False
        user.subscription_expires_at = sub.canceled_at
        user.ai_credits = max(user.purchased_ai_credits or 0, 0)
        from app.services.entitlement_service import sync_extreme_seller_templates
        await sync_extreme_seller_templates(self.db, user)
        await self.db.commit()
        return {"status": "subscription_revoked", "tier": "free"}

