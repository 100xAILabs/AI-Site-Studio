"""
Orders routes.
"""

import uuid
from datetime import datetime, timezone
import random
import string
import logging
from typing import List, Optional
from decimal import Decimal 

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)

from app.core.database import get_db
from app.core.config import settings
from app.core.dependencies import get_current_user, get_current_user_optional
from app.models.user import User
from app.models.template import Template, TemplateStatus
from app.models.order import Order, OrderItem, OrderStatus
from app.schemas.order import OrderCreate, OrderResponse
from app.services.gateway_provisioning import is_razorpay_route_account_id

router = APIRouter()


COUNTRY_TAX_RATES = {
    "IN": {"name": "India", "rate": Decimal("0.18"), "label": "GST (18%)"},
    "US": {"name": "United States", "rate": Decimal("0.08"), "label": "Sales Tax (8%)"},
    "GB": {"name": "United Kingdom", "rate": Decimal("0.20"), "label": "VAT (20%)"},
    "DE": {"name": "Germany", "rate": Decimal("0.19"), "label": "EU VAT (19%)"},
    "FR": {"name": "France", "rate": Decimal("0.20"), "label": "EU VAT (20%)"},
    "ES": {"name": "Spain", "rate": Decimal("0.21"), "label": "EU VAT (21%)"},
    "IT": {"name": "Italy", "rate": Decimal("0.22"), "label": "EU VAT (22%)"},
    "NL": {"name": "Netherlands", "rate": Decimal("0.21"), "label": "EU VAT (21%)"},
    "CA": {"name": "Canada", "rate": Decimal("0.13"), "label": "HST/GST (13%)"},
    "AU": {"name": "Australia", "rate": Decimal("0.10"), "label": "GST (10%)"},
    "SG": {"name": "Singapore", "rate": Decimal("0.09"), "label": "GST (9%)"},
    "JP": {"name": "Japan", "rate": Decimal("0.10"), "label": "JCT (10%)"},
    "AE": {"name": "United Arab Emirates", "rate": Decimal("0.05"), "label": "VAT (5%)"},
    "BR": {"name": "Brazil", "rate": Decimal("0.10"), "label": "Digital Tax (10%)"},
}

def calculate_country_tax(subtotal: Decimal, country_code: Optional[str] = None) -> tuple[Decimal, Decimal, str, float]:
    """Tax-inclusive pricing: all prices are all-inclusive with zero extra tax added."""
    return Decimal("0.00"), subtotal, "Tax Included (0%)", 0.0


def _generate_order_number() -> str:
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    return f"ASS-{suffix}"


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    data: OrderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Create a new order. Supports both authenticated users and direct creator storefront buyers."""
    from app.models.license import License
    from app.models.user import UserRole
    guest_account_created = False

    # Handle unauthenticated buyer on direct creator storefront
    if not current_user:
        if not data.buyer_email or "@" not in str(data.buyer_email):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Please sign in or provide a valid email address to complete your order.",
            )
        clean_email = data.buyer_email.strip().lower()
        u_res = await db.execute(select(User).where(User.email == clean_email))
        buyer = u_res.scalar_one_or_none()
        if buyer:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sign in to the existing account to continue checkout with this email address.",
            )

        buyer = User(
            email=clean_email,
            username=clean_email.split("@")[0] + "_" + uuid.uuid4().hex[:4],
            full_name=data.buyer_name.strip() if data.buyer_name else clean_email.split("@")[0],
            role=UserRole.BUYER,
            is_active=True,
            # A checkout email is not proof of inbox ownership. Keep guest-created
            # accounts unverified until the normal email verification flow succeeds.
            is_email_verified=False,
        )
        db.add(buyer)
        await db.flush()
        current_user = buyer
        guest_account_created = True

    subtotal = Decimal("0")
    order_items = []

    # Batch prefetch templates and licenses to eliminate query loops
    template_ids = [item.template_id for item in data.items]
    t_res = await db.execute(
        select(Template).where(Template.id.in_(template_ids), Template.is_deleted.is_(False))
    )
    tmpls_by_id = {t.id: t for t in t_res.scalars().all()}

    lics_res = await db.execute(
        select(License.template_id).where(
            License.user_id == current_user.id,
            License.template_id.in_(template_ids),
            License.is_active == True,
        )
    )
    owned_ids = set(lics_res.scalars().all())

    for item_data in data.items:
        template = tmpls_by_id.get(item_data.template_id)
        if not template:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Template {item_data.template_id} not found",
            )
        if (template.status != TemplateStatus.PUBLISHED or (template.forked_from_template_id and not template.is_studio_listing)
                or template.template_origin == "custom_draft"):
            raise HTTPException(status_code=404, detail="This template is not available for purchase.")
        if template.seller_id == current_user.id:
            raise HTTPException(status_code=400, detail="You cannot purchase your own template.")

        # Commercial licensing allows purchasing additional deployment licenses.
        # Log repeat purchases so multiple deployments receive unique license keys.
        if template.id in owned_ids:
            logger.info(
                "User %s purchasing additional commercial license for already-owned template %s (%s)",
                current_user.id,
                template.id,
                template.title,
            )

        subtotal += template.price
        # The listing defines the entitlement. Never let a buyer promote a regular
        # checkout to an extended license by editing the request payload.
        order_items.append((template, template.license_type.value))

    # Detect primary template currency (e.g. INR for ₹5 template)
    currencies = [str(getattr(t, "price_currency", "USD") or "USD").upper() for t, _ in order_items]
    if len(set(currencies)) != 1 or currencies[0] not in {"USD", "INR"}:
        raise HTTPException(status_code=400, detail="All items in an order must use the same supported currency (USD or INR).")
    primary_currency = currencies[0]

    country_code = (data.country_code or getattr(current_user, "country", None) or "US").upper()
    tax_amount, total_amount, tax_label, tax_rate_val = calculate_country_tax(subtotal, country_code)

    # The seller is derived only from the purchased templates. A request slug
    # can describe a storefront, but it cannot select the payment recipient.
    seller_ids = {template.seller_id for template, _ in order_items}
    if len(seller_ids) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please check out templates from one creator at a time.",
        )

    canonical_seller_id = next(iter(seller_ids), None)
    creator_obj = None
    if data.creator_slug:
        c_slug = str(data.creator_slug).strip().lower()
        c_res = await db.execute(
            select(User).where(func.lower(User.creator_store_slug) == c_slug)
        )
        requested_creator = c_res.scalar_one_or_none()
        if requested_creator and requested_creator.id != canonical_seller_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The selected storefront does not own every template in this order.",
            )

    if canonical_seller_id and canonical_seller_id != current_user.id:
        s_res = await db.execute(select(User).where(User.id == canonical_seller_id))
        creator_obj = s_res.scalar_one_or_none()

    if creator_obj and not creator_obj.can_retail_templates:
        storefront_request = data.creator_slug and not data.marketplace_cart_checkout
        if storefront_request or any(not template.is_marketplace for template, _ in order_items):
            raise HTTPException(status_code=404, detail="This storefront is closed.")

    # A connected payment processor is sufficient for storefront checkout; a
    # separate manual bank payout setup is not required for direct settlement.
    creator_payout_details = dict(creator_obj.creator_payout_details or {}) if creator_obj else {}
    creator_has_checkout_gateway = bool(
        (
            str(creator_payout_details.get("stripe_account_id") or "").startswith("acct_")
            and creator_payout_details.get("stripe_details_submitted")
            and creator_payout_details.get("stripe_charges_enabled")
        )
        or (
            is_razorpay_route_account_id(creator_payout_details.get("razorpay_account_id"))
            and str(creator_payout_details.get("razorpay_status") or "").lower() != "error"
        )
    )
    if (
        creator_obj
        and creator_obj.id != current_user.id
        and not getattr(creator_obj, "is_payout_setup_completed", False)
        and not creator_has_checkout_gateway
        and settings.ENVIRONMENT != "test"
    ):
        try:
            meta = dict(creator_obj.extra_metadata or {})
            existing_alerts = list(meta.get("payout_alerts") or [])
            tmpl_names = [t.title for t, _ in order_items] if order_items else ["Website Template"]
            buyer_email = str(current_user.email or "")
            if "@" in buyer_email:
                email_name, email_domain = buyer_email.rsplit("@", 1)
                masked_buyer_email = f"{email_name[:1]}***@{email_domain}"
            else:
                masked_buyer_email = "[redacted]"
            new_alert = {
                "id": str(uuid.uuid4())[:8],
                "type": "checkout_blocked_unlinked_gateway",
                "title": "Customer Checkout Attempt Paused",
                "message": f"A customer ({masked_buyer_email}) attempted to purchase {', '.join(tmpl_names[:2])} for ${float(total_amount):.2f}, but checkout was blocked because your Stripe or Razorpay account is not connected.",
                "buyer_email": masked_buyer_email,
                "amount": float(total_amount),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            meta["payout_alerts"] = [new_alert] + existing_alerts[:19]
            creator_obj.extra_metadata = meta
            await db.commit()
        except Exception as e_alert:
            logger.warning("Failed to record payout alert on creator: %s", e_alert)

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Purchasing from {creator_obj.creator_brand_name or 'this creator'} is temporarily paused: the creator has not connected Stripe or Razorpay yet."
        )

    # Auto-attribute client in user database if not already linked
    if creator_obj and creator_obj.id != current_user.id and not current_user.client_of_creator_id:
        current_user.client_of_creator_id = creator_obj.id
        current_user.client_of_creator_slug = creator_obj.creator_store_slug
        current_user.client_of_brand = creator_obj.creator_brand_name or creator_obj.username
        meta = dict(current_user.extra_metadata or {})
        meta["client_of_creator_id"] = str(creator_obj.id)
        meta["client_of_creator_slug"] = creator_obj.creator_store_slug
        meta["client_of_brand"] = creator_obj.creator_brand_name or creator_obj.username
        current_user.extra_metadata = meta

    order_meta = {
        "currency": primary_currency,
        "country_code": country_code,
        "tax_label": tax_label,
        "tax_rate": tax_rate_val,
    }
    if data.marketplace_cart_checkout:
        order_meta["marketplace_cart_checkout"] = True
    if creator_obj:
        order_meta["creator_id"] = str(creator_obj.id)
        order_meta["seller_id"] = str(creator_obj.id)
        order_meta["creator_slug"] = creator_obj.creator_store_slug
        order_meta["creator_brand_name"] = creator_obj.creator_brand_name or creator_obj.username
    elif order_items and order_items[0][0].seller_id:
        order_meta["seller_id"] = str(order_items[0][0].seller_id)

    order = Order(
        user_id=current_user.id,
        order_number=_generate_order_number(),
        status=OrderStatus.PENDING,
        subtotal=subtotal,
        discount=Decimal("0"),
        tax=tax_amount,
        total=total_amount,
        coupon_code=data.coupon_code,
        notes=data.notes,
        extra_metadata=order_meta,
    )
    db.add(order)
    await db.flush()

    for template, license_type in order_items:
        item = OrderItem(
            order_id=order.id,
            template_id=template.id,
            price=template.price,
            license_type=license_type,
        )
        db.add(item)

    await db.flush()
    await db.commit()
    
    refreshed = await db.execute(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.template),
            selectinload(Order.payment),
            selectinload(Order.user),
        )
        .where(Order.id == order.id)
    )
    order_obj = refreshed.scalar_one()
    resp = OrderResponse.model_validate(order_obj)
    # Keep guest checkout auto-session for newly created buyers, but never mint
    # a token for an existing account based only on an unverified email.
    if guest_account_created:
        from app.core.security import create_order_checkout_token
        resp.auth_token = create_order_checkout_token(
            subject=str(current_user.id),
            order_id=str(order_obj.id),
            tv=getattr(current_user, "token_version", 0),
        )
    return resp


@router.get("", response_model=List[OrderResponse])
async def list_orders(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all orders for the current user."""
    result = await db.execute(
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.template),
            selectinload(Order.payment),
            selectinload(Order.user),
        )
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    return [OrderResponse.model_validate(o) for o in orders]


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Get a specific order by UUID or order_number."""
    order_uuid = None
    try:
        order_uuid = uuid.UUID(str(order_id))
    except (ValueError, TypeError):
        pass

    query = (
        select(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.template),
            selectinload(Order.user),
            selectinload(Order.payment),
        )
    )
    if order_uuid:
        query = query.where(or_(Order.id == order_uuid, Order.order_number == str(order_id)))
    else:
        query = query.where(Order.order_number == str(order_id))

    result = await db.execute(query)
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    scoped_guest = False
    if current_user:
        user_role = getattr(current_user.role, "value", str(current_user.role)).lower()
        is_admin = user_role in ("admin", "super_admin")
        is_buyer = str(order.user_id) == str(current_user.id)
        is_seller_of_item = any(
            item.template and str(item.template.seller_id) == str(current_user.id)
            for item in (order.items or [])
        )
        if not (is_buyer or is_admin or is_seller_of_item):
            raise HTTPException(status_code=403, detail="Access denied to this order receipt")
    else:
        auth_header = request.headers.get("authorization", "")
        token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        if not token:
            raise HTTPException(status_code=401, detail="Sign in or use the checkout session for this order.")
        from app.core.security import authenticate_order_checkout_token
        guest_user = await authenticate_order_checkout_token(db, token, order.id)
        if guest_user.id != order.user_id:
            raise HTTPException(status_code=404, detail="Order not found")
        scoped_guest = True

    # Persist immutable invoice metadata if missing
    meta = dict(order.extra_metadata or {})
    changed = False
    if "invoice_number" not in meta:
        meta["invoice_number"] = order.order_number
        meta["invoice_issued_at"] = order.created_at.isoformat() if order.created_at else None
        changed = True
    if changed and not scoped_guest:
        order.extra_metadata = meta
        await db.commit()
        refreshed = await db.execute(query)
        order = refreshed.scalar_one()

    resp = OrderResponse.model_validate(order)
    if not resp.items:
        item_title = order.notes or "Official AI Site Studio License Package"
        if order.extra_metadata and order.extra_metadata.get("type") == "ai_credits":
            credits = order.extra_metadata.get("credits_to_add", "")
            item_title = f"Site Studio AI Compute Pack (+{credits} Credits)"
        elif order.extra_metadata and order.extra_metadata.get("type") == "subscription_plan":
            plan_id = order.extra_metadata.get("plan_id", "Pro")
            item_title = f"Site Studio Subscription: {str(plan_id).title()}"
        
        from app.schemas.order import OrderItemResponse
        resp.items = [
            OrderItemResponse(
                id=order.id,
                template_id=None,
                quantity=1,
                price=order.total,
                price_currency=(order.extra_metadata or {}).get("currency", "USD"),
                title=item_title,
                license_type="commercial",
                framework="Production Codebase",
                developer_name="Site Studio Creator",
            )
        ]

    return resp
