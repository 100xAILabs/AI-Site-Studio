"""
Unit tests for Creator Onboarding, Payout Gateway Setup, and Dedicated Storefront routes.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_check_slug_availability(client: AsyncClient):
    # Test valid slug
    res = await client.get("/api/v1/creator/check-slug?slug=apex-studios")
    assert res.status_code == 200
    assert res.json()["available"] is True

    # Test reserved keyword
    res_reserved = await client.get("/api/v1/creator/check-slug?slug=admin")
    assert res_reserved.status_code == 200
    assert res_reserved.json()["available"] is False
    assert "reserved" in res_reserved.json()["reason"]

    # Test invalid slug format
    res_invalid = await client.get("/api/v1/creator/check-slug?slug=-bad-slug-")
    assert res_invalid.status_code == 200
    assert res_invalid.json()["available"] is False


@pytest.mark.asyncio
async def test_creator_profile_free_user_forbidden(auth_client: AsyncClient):
    # Regular free/buyer user tries to save creator profile
    payload = {
        "brand_name": "Freebie Studio",
        "creator_name": "Freebie User",
        "store_slug": "freebie-studio",
        "tagline": "We make cheap sites",
        "payout_method": "stripe",
        "storefront_distribution": "both",
    }
    res = await auth_client.put("/api/v1/creator/profile", json=payload)
    assert res.status_code == 403
    assert "Extreme Plan" in res.json()["detail"]


@pytest.mark.asyncio
async def test_creator_profile_extreme_user_success(admin_client: AsyncClient, db: AsyncSession):
    # Admin / Extreme user setup
    payload = {
        "brand_name": "Apex Digital Labs",
        "creator_name": "Alex Apex",
        "store_slug": "apex-digital",
        "tagline": "Next-gen sleek templates",
        "bio": "Award winning digital boutique creating high-conversion themes.",
        "support_email": "hello@apexdigital.io",
        "website": "https://apexdigital.io",
        "logo_url": "https://images.unsplash.com/photo-logo.png",
        "banner_url": "https://images.unsplash.com/photo-banner.png",
        "social_links": {
            "twitter": "https://x.com/apexdigital",
            "github": "https://github.com/apexdigital"
        },
        "payout_method": "razorpay",
        "payout_razorpay_vpa": "apex@okhdfcbank",
        "storefront_distribution": "both"
    }

    res = await admin_client.put("/api/v1/creator/profile", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["creator_brand_name"] == "Apex Digital Labs"
    assert data["creator_store_slug"] == "apex-digital"
    assert data["payout_method"] == "razorpay"
    assert data["payout_razorpay_vpa"] == "apex@okhdfcbank"
    assert data["storefront_distribution"] == "both"
    assert data["is_creator_onboarding_completed"] is True
    assert data["storefront_url"] == "/creator/apex-digital"

    # Fetch public storefront
    storefront_res = await admin_client.get("/api/v1/creator/storefront/apex-digital")
    assert storefront_res.status_code == 200
    sf_data = storefront_res.json()
    assert sf_data["brand_name"] == "Apex Digital Labs"
    assert sf_data["store_slug"] == "apex-digital"
    assert sf_data["tagline"] == "Next-gen sleek templates"
    assert sf_data["website"] == "https://apexdigital.io"
    assert sf_data["stats"]["total_templates"] >= 0


@pytest.mark.asyncio
async def test_creator_multi_gateway_payment_methods(admin_client: AsyncClient, db: AsyncSession):
    # Setup creator with comprehensive multi-gateway payment methods
    payload = {
        "brand_name": "MultiPay Studio",
        "creator_name": "Jordan Dev",
        "store_slug": "multipay-studio",
        "tagline": "Accepts everything",
        "payout_method": "stripe",
        "enabled_payment_methods": ["stripe", "razorpay", "paypal", "upi", "crypto", "bank"],
        "payout_stripe_payment_link": "https://buy.stripe.com/test_12345",
        "payout_paypal_me": "https://paypal.me/multipaystudio",
        "payout_razorpay_vpa": "multipay@razor",
        "payout_upi_id": "multipay@okhdfcbank",
        "payout_crypto_currency": "USDT",
        "payout_crypto_network": "TRC20",
        "payout_crypto_address": "TL1xYTestAddressTRC20MultiPayStudio",
        "payout_bank_name": "Silicon Valley Bank",
        "payout_account_holder_name": "Jordan Dev LLC",
        "payout_ifsc_code": "SVB0001234",
        "payout_swift_code": "SVBUS33XXX",
        "payout_iban": "US12SVB00012345678901",
        "payout_custom_instructions": "Contact for enterprise licenses",
        "storefront_distribution": "both"
    }

    res = await admin_client.put("/api/v1/creator/profile", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "stripe" in data["enabled_payment_methods"]
    assert "crypto" in data["enabled_payment_methods"]

    # Public storefront checkout advertises only connected, commission-aware gateways.
    sf_res = await admin_client.get("/api/v1/creator/storefront/multipay-studio")
    assert sf_res.status_code == 200
    sf_data = sf_res.json()
    assert "stripe" in sf_data["accepted_payment_methods"]
    assert set(sf_data["accepted_payment_methods"]).issubset({"stripe", "razorpay"})

    opts = sf_data["payment_options"]
    # Public storefront data must not expose a creator's private Stripe email or
    # account login email unless they explicitly publish a support address.
    assert "email" not in opts["stripe"]
    assert sf_data.get("support_email") is None
    assert opts["stripe"]["payment_link"] is None
    assert opts["paypal"]["enabled"] is False
    assert opts["upi"]["enabled"] is False
    assert opts["crypto"]["enabled"] is False
    assert opts["bank_transfer"]["enabled"] is False
    assert opts["custom_instructions"] is None
    assert "vpa" not in opts["upi"]
    assert "address" not in opts["crypto"]


@pytest.mark.asyncio
async def test_razorpay_route_403_falls_back_to_platform_checkout(
    admin_client: AsyncClient,
    auth_client: AsyncClient,
    db: AsyncSession,
    monkeypatch,
):
    from decimal import Decimal
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch
    from sqlalchemy import select
    from app.core.config import settings
    from app.models.category import Category
    from app.models.payment import Payment
    from app.models.template import Template
    from app.models.user import User
    from app.services.gateway_provisioning import GatewayProvisionResult

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_live_platform_test_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_live_platform_secret")

    route_403 = GatewayProvisionResult(
        success=False,
        provider="razorpay",
        error="Razorpay denied Route access for the Site Studio platform account (HTTP 403).",
        technical_detail="Razorpay composite /v2/accounts failed (403): Access is forbidden",
    )

    with patch(
        "app.api.v1.routes.creator.provision_razorpay_account",
        new=AsyncMock(return_value=route_403),
    ):
        # 1. Missing valid Bank/UPI settlement details on Route 403 must still be rejected cleanly (400)
        bad_res = await admin_client.post(
            "/api/v1/creator/connect/razorpay",
            json={
                "brand_name": "Route Fallback Studio",
                "creator_name": "Jordan Dev",
                "email": "testadmin@aisitestudio.com",
                "phone": "+919876543210",
            },
        )
        assert bad_res.status_code == 400

        # 2. Valid Bank/IFSC settlement activates platform-managed Razorpay Checkout cleanly
        ok_res = await admin_client.post(
            "/api/v1/creator/connect/razorpay",
            json={
                "brand_name": "Route Fallback Studio",
                "creator_name": "Jordan Dev",
                "email": "testadmin@aisitestudio.com",
                "phone": "+919876543210",
                "bank_name": "HDFC Bank",
                "account_holder_name": "Jordan Dev",
                "account_number": "50100234567890",
                "ifsc_code": "HDFC0001234",
            },
        )
        assert ok_res.status_code == 200
        ok_data = ok_res.json()
        assert ok_data["success"] is True
        assert ok_data["connected"] is True
        assert ok_data["account_type"] == "platform_checkout"
        assert ok_data["status_label"] == "platform_checkout"

        # 3. Saving creator storefront profile keeps Razorpay enabled in strict mode
        profile_res = await admin_client.put(
            "/api/v1/creator/profile",
            json={
                "brand_name": "Route Fallback Studio",
                "creator_name": "Jordan Dev",
                "store_slug": "fallback-studio",
                "phone": "+919876543210",
                "payout_method": "razorpay",
                "enabled_payment_methods": ["razorpay", "bank"],
                "payout_bank_name": "HDFC Bank",
                "payout_account_holder_name": "Jordan Dev",
                "payout_account_number": "50100234567890",
                "payout_ifsc_code": "HDFC0001234",
            },
        )
        assert profile_res.status_code == 200
        profile_json = profile_res.json()
        assert profile_json["is_payout_setup_completed"] is True
        assert profile_json["gateway_connections"]["razorpay"] is True

    # 4. Storefront public endpoint advertises Razorpay as enabled
    sf_res = await admin_client.get("/api/v1/creator/storefront/fallback-studio")
    assert sf_res.status_code == 200
    sf_data = sf_res.json()
    assert "razorpay" in sf_data["accepted_payment_methods"]
    assert sf_data["payment_options"]["razorpay"]["enabled"] is True

    # 5. Storefront buyer can initiate a real Razorpay order without Route transfers
    seller = await db.scalar(select(User).where(User.creator_store_slug == "fallback-studio"))
    assert seller is not None
    category = Category(name="Fallback Cat", slug="fallback-cat")
    db.add(category)
    await db.flush()
    template = Template(
        title="Fallback Storefront Site",
        slug="fallback-storefront-site",
        short_description="Storefront item using platform Razorpay",
        description="Full verified storefront checkout.",
        price=Decimal("49.00"),
        price_currency="USD",
        thumbnail_url="https://picsum.photos/seed/fallback/600/400",
        category_id=category.id,
        seller_id=seller.id,
        pages_count=2,
        status="published",
        download_assets={"zip": "https://storage.googleapis.com/fallback.zip"},
    )
    db.add(template)
    await db.flush()
    await db.commit()

    order_res = await auth_client.post(
        "/api/v1/orders",
        json={
            "items": [{"template_id": str(template.id), "license_type": "regular"}],
            "creator_slug": "fallback-studio",
            "country_code": "IN",
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.json()["id"]

    captured_payloads = []
    mock_client = MagicMock()

    def _create_order(payload):
        captured_payloads.append(payload)
        return {"id": "order_RzpPlatformFallback01"}

    mock_client.order.create.side_effect = _create_order

    with patch("razorpay.Client", return_value=mock_client):
        init_res = await auth_client.post(
            "/api/v1/payment/initiate",
            json={"order_id": order_id, "gateway": "razorpay"},
        )

    assert init_res.status_code == 200
    init_data = init_res.json()
    assert init_data["gateway"] == "razorpay"
    assert init_data["gateway_order_id"] == "order_RzpPlatformFallback01"
    assert init_data["currency"] == "INR"
    assert len(captured_payloads) == 1
    assert "transfers" not in captured_payloads[0]

    import uuid as _uuid
    pay_row = await db.scalar(select(Payment).where(Payment.order_id == _uuid.UUID(order_id)))
    assert pay_row is not None
    assert pay_row.settlement_mode == "platform"


@pytest.mark.asyncio
async def test_creator_slug_change_deactivates_old_link(admin_client: AsyncClient, db: AsyncSession):
    """Updating a creator storefront slug immediately deactivates the previous URL."""
    base_payload = {
        "brand_name": "Studio Rename Test",
        "creator_name": "Alex Admin",
        "store_slug": "old-store-link",
        "tagline": "Original brand link",
        "payout_method": "razorpay",
        "payout_razorpay_vpa": "rename@okhdfcbank",
        "storefront_distribution": "both",
    }

    res_create = await admin_client.put("/api/v1/creator/profile", json=base_payload)
    assert res_create.status_code == 200
    assert res_create.json()["creator_store_slug"] == "old-store-link"

    old_live = await admin_client.get("/api/v1/creator/storefront/old-store-link")
    assert old_live.status_code == 200
    assert old_live.json()["store_slug"] == "old-store-link"

    # Change storefront slug to a new slug
    res_update = await admin_client.put(
        "/api/v1/creator/profile",
        json={**base_payload, "store_slug": "new-store-link"},
    )
    assert res_update.status_code == 200
    assert res_update.json()["creator_store_slug"] == "new-store-link"
    assert res_update.json()["storefront_url"] == "/creator/new-store-link"

    # New storefront link works
    new_live = await admin_client.get("/api/v1/creator/storefront/new-store-link")
    assert new_live.status_code == 200
    assert new_live.json()["store_slug"] == "new-store-link"

    # Old storefront link is automatically deactivated (404)
    old_dead = await admin_client.get("/api/v1/creator/storefront/old-store-link")
    assert old_dead.status_code == 404

    # Old slug is also released back to the availability check
    avail = await admin_client.get("/api/v1/creator/check-slug?slug=old-store-link")
    assert avail.status_code == 200
    assert avail.json()["available"] is True


@pytest.mark.asyncio
async def test_creator_storefront_contact_sends_dual_email(admin_client: AsyncClient, client: AsyncClient):
    """Submitting the storefront contact form delivers mail to the creator support email and auto-replies to sender."""
    import time
    from app.services.email_engine import email_engine, ConsoleMockEmailAdapter

    setup_res = await admin_client.put(
        "/api/v1/creator/profile",
        json={
            "brand_name": "Bahubali Studio",
            "creator_name": "Bahubali Creator",
            "store_slug": "bahubali-test",
            "support_email": "creator-support@bahubali.dev",
            "payout_method": "stripe",
            "storefront_distribution": "both",
        },
    )
    assert setup_res.status_code == 200

    res = await client.post(
        "/api/v1/creator/storefront/bahubali-test/contact",
        json={
            "name": "Navin",
            "email": "nunnias671@gmail.com",
            "purpose": "Template Customization",
            "subject": "Custom hero section",
            "message": "Need help customizing the hero layout on your storefront template.",
            "website": "",
            "form_loaded_at": time.time() - 2.5,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["status"] == "sent"
    assert data["customer_confirmation_sent"] is True

    adapter = email_engine.get_adapter()
    assert isinstance(adapter, ConsoleMockEmailAdapter)
    creator_msgs = [m for m in adapter.sent_messages if "creator-support@bahubali.dev" in m.to]
    assert len(creator_msgs) >= 1
    assert creator_msgs[-1].reply_to == "nunnias671@gmail.com"
    assert "Bahubali Studio Storefront" in creator_msgs[-1].subject

    buyer_msgs = [m for m in adapter.sent_messages if "nunnias671@gmail.com" in m.to]
    assert len(buyer_msgs) >= 1
    assert buyer_msgs[-1].reply_to == "creator-support@bahubali.dev"


@pytest.mark.asyncio
async def test_creator_storefront_contact_honeypot_and_not_found(client: AsyncClient):
    res_spam = await client.post(
        "/api/v1/creator/storefront/bahubali-test/contact",
        json={
            "name": "Spam Bot",
            "email": "bot@spam.io",
            "message": "Buy followers cheap now!",
            "website": "https://spam.example",
        },
    )
    assert res_spam.status_code == 400

    res_missing = await client.post(
        "/api/v1/creator/storefront/nonexistent-store-xyz/contact",
        json={
            "name": "Real User",
            "email": "real@user.dev",
            "message": "Hello, is anyone there?",
        },
    )
    assert res_missing.status_code == 404


