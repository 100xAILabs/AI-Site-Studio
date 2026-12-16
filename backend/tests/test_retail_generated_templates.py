"""
Tests for Extreme Plan retailing requirements:
- Only Extreme Plan users can retail website templates.
- Only original projects from completed Studio builds can be retailed.
- Non-extreme users are forbidden (403).
- Manual uploads cannot be retailed (400).
- Users can only retail templates they own (403).
"""

import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User, UserRole
from app.models.category import Category
from app.models.template import Template, TemplateStatus
from app.core.security import create_access_token


@pytest.mark.asyncio
async def test_retail_enforcement_matrix(client: AsyncClient, db: AsyncSession):
    # 1. Create a category
    category = Category(
        name=f"Retail Cat {uuid.uuid4().hex[:6]}",
        slug=f"retail-cat-{uuid.uuid4().hex[:6]}",
        description="Category for testing retailing",
    )
    db.add(category)
    await db.flush()

    # 2. Create standard (free) user
    free_user = User(
        email=f"free_{uuid.uuid4().hex[:6]}@example.com",
        username=f"freeuser_{uuid.uuid4().hex[:6]}",
        hashed_password="testpasshash",
        role=UserRole.USER,
        subscription_tier="free",
        is_active=True,
        is_email_verified=True,
    )
    db.add(free_user)

    # 3. Create extreme subscriber user
    extreme_user = User(
        email=f"extreme_{uuid.uuid4().hex[:6]}@example.com",
        username=f"extreme_{uuid.uuid4().hex[:6]}",
        hashed_password="testpasshash",
        role=UserRole.USER,
        subscription_tier="extreme",
        is_active=True,
        is_email_verified=True,
        creator_store_slug=f"store-{uuid.uuid4().hex[:6]}",
        creator_brand_name="Extreme Studio",
    )
    db.add(extreme_user)
    await db.flush()

    # 4. Create an AI-generated template owned by extreme user
    generated_template = Template(
        title="Modern SaaS AI Generator",
        slug=f"modern-saas-{uuid.uuid4().hex[:8]}",
        short_description="A generated SaaS template for testing",
        description="Full rich description for SaaS AI Generator template testing.",
        thumbnail_url="https://example.com/thumb1.png",
        price=0,
        is_free=True,
        seller_id=extreme_user.id,
        category_id=category.id,
        status=TemplateStatus.DRAFT,
        template_origin="studio",
        tags=["studio-project", "ai-generated", "saas"],
    )
    from app.models.stored_file import StoredFile
    package = StoredFile(storage_key="studio-projects/sample.zip", original_filename="sample.zip",
                         content_type="application/zip", data=b"fixture", size=7)
    db.add(package)
    await db.flush()
    generated_template.download_assets = {"zip": f"/api/v1/files/{package.id}"}
    generated_template.is_marketplace = False
    db.add(generated_template)
    await db.flush()
    from app.models.studio_build import StudioBuild
    db.add(StudioBuild(user_id=extreme_user.id, template_id=generated_template.id,
                       status="completed", title="Original", initial_prompt="Generate a site",
                       category="Business", site_type="SaaS"))

    # 5. Create a manual upload template owned by extreme user
    manual_template = Template(
        title="Manual Upload ZIP",
        slug=f"manual-upload-{uuid.uuid4().hex[:8]}",
        short_description="A manual zip template for testing",
        description="Full rich description for manual zip template testing.",
        thumbnail_url="https://example.com/thumb2.png",
        price=0,
        is_free=True,
        seller_id=extreme_user.id,
        category_id=category.id,
        status=TemplateStatus.DRAFT,
        template_origin="manual_zip",
        tags=["uploaded", "zip"],
    )
    manual_template.tags = ["studio-project", "ai-generated"]
    db.add(manual_template)

    # 6. Create a template owned by another user
    other_template = Template(
        title="Other User Template",
        slug=f"other-template-{uuid.uuid4().hex[:8]}",
        short_description="Other user template for testing",
        description="Full rich description for other user template testing.",
        thumbnail_url="https://example.com/thumb3.png",
        price=0,
        is_free=True,
        seller_id=free_user.id,
        category_id=category.id,
        status=TemplateStatus.DRAFT,
        template_origin="studio",
        tags=["studio-project"],
    )
    db.add(other_template)
    await db.commit()

    # Create auth headers
    free_token = create_access_token(subject=str(free_user.id), tv=free_user.token_version)
    extreme_token = create_access_token(subject=str(extreme_user.id), tv=extreme_user.token_version)
    free_headers = {"Authorization": f"Bearer {free_token}"}
    extreme_headers = {"Authorization": f"Bearer {extreme_token}"}

    # --- TEST 1: Free User attempts to retail -> 403 FORBIDDEN ---
    res_free = await client.post(
        "/api/v1/templates/retail",
        json={
            "template_id": str(generated_template.id),
            "retail_price": 49.00,
            "title": "Free User Selling Attempt",
            "category_id": str(category.id),
        },
        headers=free_headers,
    )
    assert res_free.status_code == 403
    assert "Extreme Plan" in res_free.json()["detail"]

    # --- TEST 2: Extreme User attempts to retail a manual upload -> 400 BAD REQUEST ---
    res_manual = await client.post(
        "/api/v1/templates/retail",
        json={
            "template_id": str(manual_template.id),
            "retail_price": 49.00,
            "title": "Manual Zip Selling Attempt",
            "category_id": str(category.id),
        },
        headers=extreme_headers,
    )
    assert res_manual.status_code == 400
    assert "Only AI-generated websites created via Site Studio can be retailed" in res_manual.json()["detail"]

    # --- TEST 3: Extreme User attempts to retail someone else's template -> 403 FORBIDDEN ---
    res_other = await client.post(
        "/api/v1/templates/retail",
        json={
            "template_id": str(other_template.id),
            "retail_price": 49.00,
            "title": "Hijack Attempt",
            "category_id": str(category.id),
        },
        headers=extreme_headers,
    )
    assert res_other.status_code == 403
    assert "You can only retail websites created under your own account" in res_other.json()["detail"]

    manual_template.template_origin = "custom_draft"
    manual_template.forked_from_template_id = generated_template.id
    manual_template.is_marketplace = False
    await db.commit()
    for url, body in [
        ("/api/v1/templates/retail", {"template_id": str(manual_template.id), "retail_price": 39.99,
                                      "title": "Private edits", "category_id": str(category.id)}),
        (f"/api/v1/templates/{manual_template.id}/submit-review", {}),
    ]:
        response = await client.post(url, json=body, headers=extreme_headers)
        assert response.status_code == 400, response.text

    manual_template.forked_from_template_id = None
    await db.commit()

    # A saved edited version of the seller's own generation can be sold separately.
    from app.services.template_service import create_or_get_buyer_draft_copy
    edited = await create_or_get_buyer_draft_copy(db, extreme_user.id, generated_template)
    edited.status = TemplateStatus.REJECTED  # Legacy Studio projects remain sellable.
    await db.commit()
    edited_id = str(edited.id)
    own_projects = await client.get("/api/v1/templates/my-templates", headers=extreme_headers)
    projects = {item["id"]: item for item in own_projects.json()}
    assert projects[edited_id]["studio_kind"] == "edited"
    assert projects[edited_id]["can_retail"] is True
    assert projects[str(generated_template.id)]["studio_kind"] == "raw"
    edited_sale = await client.post("/api/v1/templates/retail", json={
        "template_id": edited_id, "retail_price": 25, "title": "Edited generated site",
        "category_id": str(category.id),
    }, headers=extreme_headers)
    assert edited_sale.status_code == 200, edited_sale.text
    assert edited_sale.json()["studio_kind"] == "edited"
    assert generated_template.status == TemplateStatus.DRAFT
    assert (await client.get(f"/api/v1/templates/{edited_id}")).status_code == 200
    from app.services.template_rights import source_rights, rights_root
    assert (await rights_root(db, edited)).id == edited.id
    assert not (await source_rights(db, free_user, edited))[0]
    order = await client.post("/api/v1/orders", json={
        "items": [{"template_id": edited_id}], "marketplace_cart_checkout": True,
    }, headers=free_headers)
    assert order.status_code in (200, 201), order.text
    from app.models.order import Order, OrderStatus
    placed_order = await db.get(Order, uuid.UUID(order.json()["id"]))
    placed_order.status = OrderStatus.COMPLETED
    await db.commit()
    assert (await source_rights(db, free_user, edited))[0]
    assert not (await source_rights(db, free_user, generated_template))[0]
    # A buyer cannot re-sell a copy of someone else's generation.
    buyer_copy = await create_or_get_buyer_draft_copy(db, free_user.id, edited)
    from app.services.studio_catalog import generated_project_kind
    assert await generated_project_kind(db, buyer_copy, free_user.id) is None
    # Edits after publishing still create a separate private project.
    next_edit = await create_or_get_buyer_draft_copy(db, extreme_user.id, edited)
    assert next_edit.id != edited.id
    assert not next_edit.is_marketplace
    assert await generated_project_kind(db, next_edit, extreme_user.id) == "edited"

    # --- TEST 4: Extreme User retails their own AI-generated website -> 200 OK ---
    res_success = await client.post(
        "/api/v1/templates/retail",
        json={
            "template_id": str(generated_template.id),
            "retail_price": 39.99,
            "title": "SaaS AI Pro Master",
            "short_description": "Clean production-ready SaaS site generated with Site Studio",
            "category_id": str(category.id),
            "tags": ["react", "saas", "tailwind"],
        },
        headers=extreme_headers,
    )
    assert res_success.status_code == 200
    data = res_success.json()
    assert data["title"] == "SaaS AI Pro Master"
    assert float(data["price"]) == 39.99
    assert data["status"] in ("submitted", "published")
    assert "retailed" in data["tags"]
    assert "extreme-creator" in data["tags"]
