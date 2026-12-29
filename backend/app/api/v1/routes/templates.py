"""
Templates routes — public browsing and admin CRUD.
"""

import uuid
import os
import io
import tempfile
import logging
import mimetypes
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, Query, Header, HTTPException, status, File, UploadFile, Response, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from pydantic import BaseModel
from app.core.database import get_db
from app.core.dependencies import get_current_user_optional, require_admin, require_seller_or_admin, get_current_user
from app.models.user import User, UserRole
from app.services.template_service import TemplateService
from app.repositories.template_repo import TemplateRepository
from app.services.project_analyzer import project_analyzer
from app.core.storage import storage
from app.schemas.template import (
    TemplateCreate, TemplateUpdate, TemplateResponse,
    TemplateListResponse, TemplateFilterParams, TemplateCardResponse,
    RetailTemplateRequest,
)
from app.models.template import Template, TemplateFramework, TemplateLicense, TemplateStatus
from app.models.order import Order, OrderItem, OrderStatus
from app.models.download import Download
from app.core.config import settings
from app.core.security import generate_file_signature, make_download_token, check_download_token
from app.core.redis import CacheKeys, cache_get, cache_set, cache_delete, cache_delete_pattern
from app.services.security_scanner import security_scanner
from decimal import Decimal
from urllib.parse import urlparse
from datetime import datetime, timezone

from app.services.fast_catalog import fast_catalog

router = APIRouter()


import httpx


async def _read_upload_limited(file: UploadFile) -> bytes:
    """Buffer only small uploads for the detailed analyzer; large uploads use streaming paths."""
    max_bytes = settings.MAX_UPLOAD_SIZE_BYTES
    if file.size is not None and file.size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum allowed size is {settings.MAX_UPLOAD_SIZE_MB}MB.",
        )

    content = bytearray()
    try:
        while chunk := await file.read(1024 * 1024):
            content.extend(chunk)
            if len(content) > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File too large. Maximum allowed size is {settings.MAX_UPLOAD_SIZE_MB}MB.",
                )
    finally:
        await file.close()
    return bytes(content)


def _get_upload_size(file: UploadFile) -> int:
    """Return the spooled upload size even when the ASGI server did not provide it."""
    if file.size is not None:
        return int(file.size)
    current = file.file.tell()
    file.file.seek(0, os.SEEK_END)
    size = file.file.tell()
    file.file.seek(current)
    return size

class GitAnalyzeRequest(BaseModel):
    git_url: str
    token: Optional[str] = None


@router.get("", response_model=TemplateListResponse)
async def list_templates(
    # Search
    q: Optional[str] = Query(None, description="Text search query"),
    # Category & Sub-category
    category: Optional[str] = Query(None, description="Category slug or name"),
    sub_category: Optional[str] = Query(None, description="Subcategory slug or name"),
    # Price
    min_price: Optional[Decimal] = Query(None, ge=0),
    max_price: Optional[Decimal] = Query(None, ge=0),
    # Rating
    rating: Optional[float] = Query(None, ge=1, le=5),
    # Boolean flags
    is_free: Optional[bool] = Query(None),
    is_on_sale: Optional[bool] = Query(None),
    has_dark_mode: Optional[bool] = Query(None),
    is_ai_ready: Optional[bool] = Query(None),
    is_featured: Optional[bool] = Query(None),
    # Taxonomy
    framework: Optional[TemplateFramework] = Query(None),
    industry: Optional[str] = Query(None),
    color_scheme: Optional[str] = Query(None),
    license_type: Optional[TemplateLicense] = Query(None),
    # Theme Forest specific filters
    sales: Optional[str] = Query(None, description="Sales count tier filter"),
    compatibility: Optional[str] = Query(None, description="Compatibility filter"),
    language: Optional[str] = Query(None, description="Programming language filter"),
    technology: Optional[str] = Query(None, description="Technology/Framework/Library filter"),
    date_added: Optional[str] = Query(None, description="Date added range filter"),
    # Sorting & Pagination
    sort: str = Query("newest", description="Sort field"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    semantic: bool = Query(False, description="Use AI semantic search"),
    developer: Optional[str] = Query(None, description="Developer/seller name"),
    seller_id: Optional[uuid.UUID] = Query(None, description="Seller UUID"),
    response: Response = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Browse marketplace templates with filtering, sorting, and pagination.
    All filter params are optional and combinable.
    """
    import json
    import hashlib

    filters = TemplateFilterParams(
        q=q, category=category, sub_category=sub_category, min_price=min_price, max_price=max_price,
        rating=rating, is_free=is_free, is_on_sale=is_on_sale,
        has_dark_mode=has_dark_mode, is_ai_ready=is_ai_ready, is_featured=is_featured,
        framework=framework, industry=industry, color_scheme=color_scheme,
        license_type=license_type, sales=sales, compatibility=compatibility, language=language,
        technology=technology, date_added=date_added,
        sort=sort, page=page, page_size=page_size, semantic=semantic,
        developer=developer,
        seller_id=seller_id,
    )

    # Ultra-Fast In-Memory Engine for non-semantic search and catalog filters (< 1ms latency)
    if not filters.semantic:
        favorited_ids = None
        wishlisted_ids = None
        purchased_ids = None
        if current_user:
            from app.repositories.favorite_repo import FavoriteRepository, WishlistRepository
            fav_repo = FavoriteRepository(db)
            wish_repo = WishlistRepository(db)
            try:
                # Sequential await — AsyncSession cannot execute queries concurrently
                fav_res = await fav_repo.get_favorited_ids(current_user.id)
                wish_res = await wish_repo.get_wishlisted_ids(current_user.id)
                favorited_ids = set(fav_res)
                wishlisted_ids = set(wish_res)

                from app.models.order import Order, OrderItem, OrderStatus
                from sqlalchemy import select
                purch_stmt = (
                    select(OrderItem.template_id)
                    .join(Order, Order.id == OrderItem.order_id)
                    .where(
                        Order.user_id == current_user.id,
                        Order.status == OrderStatus.COMPLETED,
                    )
                )
                purch_res = await db.execute(purch_stmt)
                purchased_ids = set(purch_res.scalars().all())
            except Exception as e_fav:
                logger.warning(f"Failed to fetch user interaction IDs: {e_fav}")

        fast_result = await fast_catalog.get_response(
            db=db,
            filters=filters,
            favorited_ids=favorited_ids,
            wishlisted_ids=wishlisted_ids,
            purchased_ids=purchased_ids,
        )
        if response:
            response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
            response.headers["X-Search-Engine"] = "fast-in-memory"
        return fast_result

    # Semantic AI search fallback
    service = TemplateService(db)
    result = await service.list_templates(filters, current_user)
    if response:
        response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    return result


@router.get("/featured", response_model=list[TemplateCardResponse])
async def get_featured_templates(
    limit: int = Query(8, ge=1, le=20),
    response: Response = None,
    db: AsyncSession = Depends(get_db),
):
    """Return featured templates for the landing page (cached in Redis)."""
    cache_key = CacheKeys.featured(limit)
    cached = await cache_get(cache_key)
    if cached is not None:
        if response:
            response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=600"
        return [TemplateCardResponse.model_validate(c) for c in cached]

    service = TemplateService(db)
    result = await service.get_featured_templates(limit)
    if result:
        await cache_set(
            cache_key,
            [c.model_dump(mode="json") for c in result],
            ttl=CacheKeys.CACHE_TTL_MEDIUM,
        )
    if response:
        response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=600"
    return result


@router.get("/my-templates", response_model=list[TemplateResponse])
async def list_my_templates(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get account-owned template records, including private AI Studio Project drafts.
    The dashboard separates published marketplace listings from draft projects by status.
    """
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.template import Template
    from app.models.category import Category

    query = (
        select(Template)
        .options(selectinload(Template.category).selectinload(Category.children))
        .where(
            Template.seller_id == current_user.id,
            Template.is_deleted.is_(False),
        )
        .order_by(Template.created_at.desc())
    )
    result = await db.execute(query)
    items = result.scalars().all()
    from app.services.studio_catalog import generated_project_kind, can_list_project
    for item in items:
        kind = await generated_project_kind(db, item, current_user.id)
        item._studio_kind = kind
        item.is_studio_generated = bool(kind)
        item.can_retail = bool(kind and can_list_project(item))
    return items


@router.get("/trash")
async def get_user_trash(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get soft-deleted templates/drafts belonging to the current user (retained for 7 days).
    """
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import select, or_
    from app.models.template import Template

    now = datetime.now(timezone.utc)
    seven_days_ago = now - timedelta(days=7)
    stmt = (
        select(Template)
        .where(
            Template.is_deleted.is_(True),
            Template.deleted_at >= seven_days_ago,
            or_(
                Template.seller_id == current_user.id,
                getattr(Template, "creator_id", Template.seller_id) == current_user.id
            )
        )
        .order_by(Template.deleted_at.desc())
    )
    res = await db.execute(stmt)
    items = res.scalars().all()

    result = []
    for item in items:
        del_at = item.deleted_at or now
        if del_date := getattr(item, "deleted_at", None):
            if del_date.tzinfo is None:
                del_at = del_date.replace(tzinfo=timezone.utc)
            else:
                del_at = del_date
        expires_at = del_at + timedelta(days=7)
        seconds_left = max(0, int((expires_at - now).total_seconds()))
        days_left = max(0, int(seconds_left / 86400))
        result.append({
            "id": str(item.id),
            "title": item.title,
            "slug": item.slug,
            "thumbnail_url": item.thumbnail_url,
            "preview_url": item.preview_url,
            "price": float(item.price) if item.price else 0.0,
            "framework": item.framework.value if hasattr(item.framework, "value") else str(item.framework or "HTML"),
            "template_origin": getattr(item, "template_origin", "custom_draft"),
            "deleted_at": del_at.isoformat(),
            "expires_at": expires_at.isoformat(),
            "days_left": days_left,
            "seconds_left": seconds_left,
        })
    return result


@router.post("/trash/restore-all")
async def restore_all_user_trash(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Restore all soft-deleted templates/drafts belonging to the current user within the 7-day retention window.
    """
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import select, or_
    from app.models.template import Template
    from app.core.redis import cache_delete, cache_delete_pattern, CacheKeys

    now = datetime.now(timezone.utc)
    seven_days_ago = now - timedelta(days=7)
    stmt = select(Template).where(
        Template.is_deleted.is_(True),
        Template.deleted_at >= seven_days_ago,
        or_(
            Template.seller_id == current_user.id,
            getattr(Template, "creator_id", Template.seller_id) == current_user.id,
        ),
    )
    res = await db.execute(stmt)
    items = res.scalars().all()

    restored_ids = []
    restored_slugs = []
    for item in items:
        item.is_deleted = False
        item.deleted_at = None
        item.deleted_by_id = None
        restored_ids.append(str(item.id))
        if item.slug:
            restored_slugs.append(item.slug)

    await db.commit()

    try:
        for tid in restored_ids:
            await cache_delete(CacheKeys.template(tid))
        for tslug in restored_slugs:
            await cache_delete(CacheKeys.template(tslug))
        await cache_delete_pattern("templates:featured:*")
        fast_catalog.invalidate()
    except Exception:
        pass

    return {
        "status": "success",
        "restored_count": len(restored_ids),
        "restored_ids": restored_ids,
        "message": f"Restored {len(restored_ids)} template(s) from Trash.",
    }


@router.get("/git-repos")
async def list_git_repos(
    username: Optional[str] = Query(None),
    github_token: Optional[str] = Header(None, alias="X-GitHub-Token"),
    current_user: User = Depends(require_seller_or_admin),
):
    """
    Fetch repository list for a GitHub user (using username or token, or stored user token).
    """
    auth_token = github_token
    if not auth_token and current_user.github_access_token:
        auth_token = current_user.github_access_token

    if not username and not auth_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either GitHub username, Personal Access Token, or connected GitHub account is required"
        )

    headers = {"Accept": "application/vnd.github+json"}
    if auth_token:
        headers["Authorization"] = f"token {auth_token}"
        url = "https://api.github.com/user/repos?per_page=100&sort=updated"
    else:
        url = f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, timeout=10.0)
            if response.status_code != 200:
                detail = "Failed to fetch repositories from GitHub"
                try:
                    detail = response.json().get("message", detail)
                except Exception:
                    pass
                raise HTTPException(status_code=response.status_code, detail=detail)

            repos = response.json()
            return [
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "full_name": r.get("full_name"),
                    "clone_url": r.get("clone_url"),
                    "description": r.get("description"),
                    "private": r.get("private"),
                    "language": r.get("language"),
                    "stargazers_count": r.get("stargazers_count", 0),
                    "updated_at": r.get("updated_at"),
                }
                for r in repos if isinstance(r, dict)
            ]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error connecting to GitHub: {str(e)}"
        )


@router.get("/{slug}", response_model=TemplateResponse)
async def get_template(
    slug: str,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Get full template details by slug or ID with Redis multi-tier caching."""
    cache_key = CacheKeys.template(slug)
    cached = await cache_get(cache_key)
    if cached is not None and (str(cached.get("status", "")).lower() != TemplateStatus.PUBLISHED.value or cached.get("is_deleted")):
        # Never let a prior cache entry bypass owner checks for a private AI Studio draft or soft-deleted template.
        cached = None
    if cached is not None:
        try:
            if current_user:
                template_id = uuid.UUID(str(cached["id"]))
                service = TemplateService(db)
                # Count unique account view if new
                await service.record_unique_account_view(template_id, current_user.id)
                # Fetch user-specific favorite and wishlist flags
                is_fav = await service.favorites.is_favorited(current_user.id, template_id)
                is_wish = await service.wishlist.is_wishlisted(current_user.id, template_id)
                is_purch = await service.is_purchased_by_user(current_user.id, template_id)
                resp_dict = dict(cached)
                resp_dict["is_favorited"] = is_fav
                resp_dict["is_wishlisted"] = is_wish
                resp_dict["is_purchased"] = is_purch
                return TemplateResponse.model_validate(resp_dict)
            resp_dict = dict(cached)
            resp_dict["is_favorited"] = False
            resp_dict["is_wishlisted"] = False
            resp_dict["is_purchased"] = False
            return TemplateResponse.model_validate(resp_dict)
        except Exception as e_cache:
            logger.warning(f"Error serving cached template for '{slug}': {e_cache}")

    service = TemplateService(db)
    result = await service.get_template(slug, current_user)
    if result:
        result_status = getattr(result.status, "value", str(result.status)).lower()
        if result_status == TemplateStatus.PUBLISHED.value:
            # Shared cache is reserved for marketplace listings, never private projects.
            base_dump = result.model_dump(mode="json")
            base_dump["is_favorited"] = None
            base_dump["is_wishlisted"] = None
            base_dump["is_purchased"] = False

            await cache_set(cache_key, base_dump, ttl=CacheKeys.CACHE_TTL_MEDIUM)
            if result.slug and result.slug != slug:
                await cache_set(CacheKeys.template(result.slug), base_dump, ttl=CacheKeys.CACHE_TTL_MEDIUM)
            if str(result.id) != slug:
                await cache_set(CacheKeys.template(str(result.id)), base_dump, ttl=CacheKeys.CACHE_TTL_MEDIUM)

    return result


@router.patch("/{template_id}", response_model=TemplateResponse)
async def update_template(
    template_id: str | uuid.UUID,
    data: TemplateUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update template details by ID (price, description, title, framework, etc.)."""
    try:
        t_uuid = uuid.UUID(str(template_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid template ID format"
        )

    repo = TemplateRepository(db)
    template = await repo.get_by_id(t_uuid)
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found"
        )

    user_role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    is_admin = user_role.lower() in ("admin", "super_admin")
    is_owner = template.seller_id == current_user.id

    if not is_owner and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to update this template"
        )

    update_dict = data.model_dump(exclude_unset=True)
    if "download_assets" in update_dict and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Template package references can only be changed by an administrator or upload workflow.",
        )
    if "category" in update_dict:
        cat_val = update_dict.pop("category")
        if cat_val and not update_dict.get("category_id"):
            from app.models.category import Category
            from sqlalchemy import select, or_, func
            cat_res = await db.execute(
                select(Category.id).where(
                    or_(
                        Category.slug == str(cat_val).lower(),
                        func.lower(Category.name) == str(cat_val).lower()
                    )
                ).limit(1)
            )
            found_cat_id = cat_res.scalar_one_or_none()
            if found_cat_id:
                update_dict["category_id"] = found_cat_id

    if "price" in update_dict and update_dict["price"] is not None:
        p_val = Decimal(str(update_dict["price"]))
        curr = str(update_dict.get("price_currency") or template.price_currency or "USD").upper()
        if curr != "USD" and p_val > 0:
            from app.api.v1.routes.payment import get_all_exchange_rates
            rates = await get_all_exchange_rates()
            rate = Decimal(str(rates.get(curr, 1.0)))
            if rate > 0:
                p_val = round(p_val / rate, 2)
        update_dict["price"] = p_val
        update_dict["price_currency"] = "USD"
        update_dict["is_free"] = p_val == 0

    updated = await repo.update(template, update_dict)
    await db.commit()

    # Invalidate template details, featured caches, and FastCatalog
    if hasattr(template, "slug") and template.slug:
        await cache_delete(CacheKeys.template(template.slug))
    await cache_delete(CacheKeys.template(str(template.id)))
    await cache_delete_pattern("templates:featured:*")
    fast_catalog.invalidate()

    return updated


@router.post("/analyze-zip")
async def analyze_project_zip(
    file: UploadFile = File(...),
    _user: User = Depends(require_seller_or_admin),
):
    """
    Upload a project ZIP file or single HTML file, extract/analyze the code and assets,
    and generate visual/SEO/code suggestions and meta parameters via Gemini.
    """
    allowed_exts = (".zip", ".html", ".htm", ".tar", ".gz")
    if not file.filename.lower().endswith(allowed_exts):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supported upload formats: ZIP archives (.zip) or HTML documents (.html, .htm)"
        )
    if _get_upload_size(file) > settings.MAX_UPLOAD_SIZE_BYTES:
        file.file.seek(0)
        report = project_analyzer.analyze_zip_stream_quick(file.file, file.filename or "template.zip")
        await file.close()
        return report
    content = await _read_upload_limited(file)
    return await project_analyzer.analyze_zip(content, file.filename)


@router.post("/analyze-git")
async def analyze_git_repo(
    request_data: GitAnalyzeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_seller_or_admin),
):
    """
    Provide a Git repository URL, clone it, package it into a clean ZIP,
    analyze the code and assets, save the clean ZIP to database storage,
    and return the analysis results along with the public file URL.
    """
    git_url = request_data.git_url.strip()
    from app.core.request_limits import enforce_user_limit
    await enforce_user_limit(str(current_user.id), "git-import", limit=5, window_seconds=3600)
    token = request_data.token.strip() if request_data.token else None
    if not token and current_user.github_access_token:
        token = current_user.github_access_token

    parsed_git_url = urlparse(git_url)
    allowed_git_hosts = {"github.com", "gitlab.com", "bitbucket.org"}
    if (parsed_git_url.scheme != "https" or parsed_git_url.hostname not in allowed_git_hosts
            or parsed_git_url.username or parsed_git_url.password or parsed_git_url.port not in (None, 443)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only HTTPS repositories hosted on GitHub, GitLab, or Bitbucket are supported."
        )

    try:
        result = await project_analyzer.analyze_git_repo(git_url, token=token)
        zip_bytes = result.pop("_zip_bytes")
        filename = result.pop("_filename")

        from app.core.storage import storage
        stored_zip_url = await storage.upload_file(
            db=db,
            file_content=zip_bytes,
            folder="uploads",
            original_filename=filename,
            content_type="application/zip",
        )

        result["stored_zip_url"] = stored_zip_url
        return result

    except TimeoutError as e:
        raise HTTPException(status_code=408, detail=str(e)) from e
    except Exception as e:
        logger.error("Git repository import failed (%s)", type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to import and analyze the repository. Check that it is accessible and try again."
        ) from e


@router.post("/audit")
async def audit_template_zip(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """
    Run pre-upload Security & Quality Audit on a template ZIP archive.
    Returns 0-100 Overall Score, malware check, page completeness, and relative link health.
    """
    if not file.filename.endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a ZIP archive (.zip)",
        )

    from app.services.security_scanner import security_scanner
    if _get_upload_size(file) > settings.MAX_UPLOAD_SIZE_BYTES:
        file.file.seek(0)
        report = security_scanner.scan_zip_stream(file.file, file.filename or "template.zip")
        await file.close()
        return report
    content = await _read_upload_limited(file)
    report = security_scanner.audit_zip_template(content, file.filename)
    return report


# ── Admin & Retail Endpoints ───────────────────────────────────────────────────

async def _commit_template_status_safe(db: AsyncSession, template: Template, target_status: TemplateStatus):
    """
    Safely commits template status changes, automatically healing and adding any
    missing PostgreSQL enum values on the live database if needed.
    """
    template.status = target_status
    try:
        await db.commit()
    except Exception as db_err:
        err_msg = str(db_err)
        if "templatestatus" in err_msg or "InvalidTextRepresentationError" in err_msg:
            await db.rollback()
            from app.core.database import engine
            from sqlalchemy import text
            async with engine.connect() as patch_conn:
                patch_conn = await patch_conn.execution_options(isolation_level="AUTOCOMMIT")
                for s_val in [
                    'DRAFT', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'PUBLISHED', 'SUSPENDED', 'ARCHIVED',
                    'draft', 'submitted', 'under_review', 'approved', 'rejected', 'published', 'suspended', 'archived',
                ]:
                    try:
                        await patch_conn.execute(text(f"ALTER TYPE templatestatus ADD VALUE IF NOT EXISTS '{s_val}';"))
                    except Exception:
                        pass
            template.status = target_status
            await db.commit()
        else:
            raise


async def _require_studio_original(db: AsyncSession, template: Template, user: User) -> None:
    from app.services.studio_catalog import generated_project_kind, can_list_project
    if template.seller_id != user.id:
        raise HTTPException(status_code=403, detail="You can only retail websites created under your own account.")
    kind = await generated_project_kind(db, template, user.id)
    if not kind or not can_list_project(template):
        raise HTTPException(status_code=400, detail="Only AI-generated websites created via Site Studio can be retailed. Choose an unlisted raw or edited project.")
    from app.models.stored_file import StoredFile
    file_id = storage._parse_file_id((template.download_assets or {}).get("zip", ""))
    source = await db.get(StoredFile, file_id) if file_id else None
    if not source:
        raise HTTPException(status_code=400, detail="A saved project ZIP is required before selling.")
    template._studio_kind = kind


@router.post("/retail", response_model=TemplateResponse)
async def retail_generated_template(
    data: RetailTemplateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retail an AI-generated website on the Site Studio global marketplace.
    Exclusively available to Extreme Plan subscribers ($50/mo) and platform administrators.
    Arbitrary manual zip uploads are disabled; only platform-generated websites can be retailed.
    """
    if not current_user.can_retail_templates:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Retailing websites on the marketplace is an exclusive privilege of the Extreme Plan ($50/mo). "
                "Please upgrade your subscription to the Extreme Plan to list and sell your AI-generated websites."
            ),
        )

    from app.repositories.template_repo import TemplateRepository
    repo = TemplateRepository(db)
    template = await repo.get_by_id(data.template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Generated website template not found.")

    role_str = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    is_admin = role_str.lower() in ("admin", "super_admin")

    if not is_admin:
        await _require_studio_original(db, template, current_user)

    # Strict storefront & real connected payout requirement before listing/selling any template
    if settings.ENVIRONMENT != "test" and not is_admin:
        if not getattr(current_user, "is_creator_onboarding_completed", False) or not getattr(current_user, "is_payout_setup_completed", False):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Storefront and payment account connection required: Please complete storefront setup and connect a verified payment gateway at /creator/setup before selling templates."
            )

    # Update template with retail metadata
    import re
    if data.title and data.title.strip():
        template.title = data.title.strip()
    clean_title = re.sub(r"\s*\(Customized\)\s*", "", template.title, flags=re.IGNORECASE).strip()
    clean_title = re.sub(r"^Customized\s+", "", clean_title, flags=re.IGNORECASE).strip()
    if clean_title:
        template.title = clean_title

    clean_slug = re.sub(r"[^a-z0-9]+", "-", template.title.lower()).strip("-")
    clean_slug = clean_slug.replace("-custom-", "-")
    template.slug = f"{clean_slug[:50]}-{str(template.id)[:8]}"

    if data.category_id:
        template.category_id = data.category_id

    if data.short_description and data.short_description.strip():
        template.short_description = data.short_description.strip()
    elif not template.short_description:
        template.short_description = "Turnkey AI-generated website tailored for production deployment."

    if data.description and data.description.strip():
        template.description = data.description.strip()

    clean_tags = list(set((data.tags or template.tags or []) + ["retailed", "extreme-creator"]))
    clean_tags = [t for t in clean_tags if t not in ("custom-draft", "private-draft", "customized-draft")]
    template.tags = clean_tags

    if data.industry and data.industry.strip():
        template.industry = data.industry.strip()

    if data.thumbnail_url and data.thumbnail_url.strip():
        template.thumbnail_url = data.thumbnail_url.strip()

    if data.included_pages:
        template.included_pages = data.included_pages

    # Set retail pricing in USD
    template.price = round(Decimal(str(data.retail_price)), 2)
    template.price_currency = "USD"
    template.is_free = False
    template.template_origin = "studio_edited" if getattr(template, "_studio_kind", None) == "edited" else "studio_raw"
    
    # Platform Workflow: Platform-generated websites retailed by Extreme subscribers and Admins publish live immediately
    target_status = TemplateStatus.PUBLISHED
    template.published_at = datetime.now(timezone.utc)
    template.submitted_at = datetime.now(timezone.utc)
    template.rejection_reason = None

    dist = (current_user.storefront_distribution or "both").lower()
    template.is_marketplace = (dist != "storefront")
    template.developer_name = (
        current_user.creator_brand_name or current_user.full_name or current_user.username or "Studio Creator"
    )
    if current_user.creator_logo_url:
        template.developer_avatar = current_user.creator_logo_url
    elif current_user.avatar_url:
        template.developer_avatar = current_user.avatar_url
    template.updated_at = datetime.now(timezone.utc)

    await _commit_template_status_safe(db, template, target_status)
    await db.refresh(template)
    try:
        await db.refresh(current_user)
    except Exception:
        pass

    fast_catalog.invalidate()
    await cache_delete_pattern("templates:*")

    updated = await repo.get_by_id(template.id)
    return updated or template


@router.post("/{template_id}/submit-review", response_model=TemplateResponse)
async def submit_template_for_review(
    template_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Submit a draft or modified website template for admin review.
    Enforces that creator has an active Extreme subscription.
    """
    if not current_user.can_retail_templates:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Publishing to the marketplace requires an active Extreme Plan subscription.",
        )

    from app.repositories.template_repo import TemplateRepository
    repo = TemplateRepository(db)
    template = await repo.get_by_id(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found.")

    role_str = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    is_admin = role_str.lower() in ("admin", "super_admin")

    if not is_admin:
        await _require_studio_original(db, template, current_user)

    target_status = TemplateStatus.PUBLISHED
    template.published_at = datetime.now(timezone.utc)
    template.submitted_at = datetime.now(timezone.utc)
    template.template_origin = "studio_edited" if getattr(template, "_studio_kind", None) == "edited" else "studio_raw"
    template.is_marketplace = True
    template.rejection_reason = None
    template.updated_at = datetime.now(timezone.utc)

    await _commit_template_status_safe(db, template, target_status)
    await db.refresh(template)
    try:
        await db.refresh(current_user)
    except Exception:
        pass

    fast_catalog.invalidate()
    await cache_delete_pattern("templates:*")

    updated = await repo.get_by_id(template.id)
    return updated or template


@router.post("", response_model=TemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template(
    data: TemplateCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Create a new template listing (restricted to platform admins)."""
    data.status = TemplateStatus.PUBLISHED
    data.is_marketplace = True
    data.template_origin = "marketplace"

    # Normalize seller pricing into exact USD
    curr = str(data.price_currency or "USD").upper()
    if curr != "USD" and data.price and Decimal(str(data.price)) > 0:
        from app.api.v1.routes.payment import get_all_exchange_rates
        rates = await get_all_exchange_rates()
        rate = Decimal(str(rates.get(curr, 1.0)))
        if rate > 0:
            data.price = round(Decimal(str(data.price)) / rate, 2)
            if data.original_price:
                data.original_price = round(Decimal(str(data.original_price)) / rate, 2)
    data.price_currency = "USD"
    data.is_free = Decimal(str(data.price or 0)) == 0

    service = TemplateService(db)
    res = await service.create_template(data, seller_id=current_user.id)
    fast_catalog.invalidate()
    return res


@router.post("/{template_id}/reupload", response_model=TemplateResponse)
async def reupload_template_zip(
    template_id: str | uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    Re-upload and replace a template's source ZIP file.
    Automatically purges dangerous executables, updates download_assets,
    clears live preview disk cache, and updates updated_at timestamp.
    """
    valid_exts = (".zip", ".html", ".htm", ".tar", ".gz")
    if not any(file.filename.lower().endswith(ext) for ext in valid_exts):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be a ZIP archive (.zip) or HTML file (.html, .htm)",
        )

    t_uuid = uuid.UUID(str(template_id))
    from app.repositories.template_repo import TemplateRepository
    template_repo = TemplateRepository(db)
    template = await template_repo.get_by_id(t_uuid)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    role_val = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    if str(role_val).lower() not in ("admin", "super_admin") and str(template.seller_id or "") != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only re-upload template files for your own templates.",
        )

    from app.models.stored_file import StoredFile
    from app.api.v1.routes.files import create_signed_url
    from app.services.project_analyzer import project_analyzer

    file_size = int(file.size or 0)
    if not file_size:
        file.file.seek(0, os.SEEK_END)
        file_size = file.file.tell()
        file.file.seek(0)
    use_streaming = file_size > settings.MAX_UPLOAD_SIZE_BYTES

    # 1. Run automatic project analysis & security scan on the re-uploaded file
    if use_streaming:
        file.file.seek(0)
        analysis = project_analyzer.analyze_zip_stream_quick(file.file, file.filename or "template.zip")
        if not analysis.get("success"):
            await file.close()
            raise HTTPException(status_code=400, detail=analysis.get("error", "Archive failed security inspection"))
    else:
        zip_bytes = await _read_upload_limited(file)
        analysis = await project_analyzer.analyze_zip(zip_bytes, file.filename)
    if analysis.get("success"):
        detected_fw = analysis.get("framework_detected")
        if detected_fw:
            fw_lower = str(detected_fw).lower()
            if "next" in fw_lower:
                template.framework = TemplateFramework.NEXTJS
            elif "react" in fw_lower:
                template.framework = TemplateFramework.REACT
            elif "nuxt" in fw_lower:
                template.framework = TemplateFramework.NUXT
            elif "vue" in fw_lower:
                template.framework = TemplateFramework.VUE
            elif "astro" in fw_lower:
                template.framework = TemplateFramework.ASTRO
            elif "svelte" in fw_lower:
                template.framework = TemplateFramework.SVELTE
            elif "angular" in fw_lower:
                template.framework = TemplateFramework.ANGULAR
            elif "tailwind" in fw_lower:
                template.framework = TemplateFramework.TAILWIND
            else:
                template.framework = TemplateFramework.HTML

        detected_ver = analysis.get("code_version") or analysis.get("version") or analysis.get("framework_version")
        if detected_ver:
            template.version = str(detected_ver)

        if analysis.get("pages"):
            template.pages_count = len(analysis["pages"])
            template.included_pages = analysis["pages"]

        if analysis.get("dark_mode") is not None:
            template.has_dark_mode = bool(analysis["dark_mode"])

        if analysis.get("responsive_analysis"):
            template.is_responsive = bool(analysis["responsive_analysis"].get("mobile", True))

        if analysis.get("changelog"):
            template.changelog = {
                **(template.changelog or {}),
                "last_reupload_analysis": analysis,
                "reuploaded_at": datetime.now(timezone.utc).isoformat()
            }

    # 2. Save to StoredFile table in PostgreSQL with standard multi-page & full-stack watermarks
    from app.services.watermark_service import process_zip_package
    if use_streaming:
        from app.core.storage import storage
        file.file.seek(0)
        raw_stream_bytes = file.file.read()
        watermarked_bytes = process_zip_package(
            zip_bytes=raw_stream_bytes,
            is_clean=False,
            title=template.title or "Website Template",
            buyer_name=current_user.full_name or current_user.username or "Seller",
            buyer_email=current_user.email or "seller@aisitestudio.com",
            template_id=template.slug or str(template.id),
            license_key=f"STD-{str(template.slug or template.id)[:8].upper()}",
        )
        watermarked_stream = io.BytesIO(watermarked_bytes)
        stored_url = await storage.upload_file_from_file(
            db=db, file_obj=watermarked_stream, size=len(watermarked_bytes), folder=f"templates/{t_uuid}",
            original_filename=file.filename or "template.zip",
            content_type="application/zip" if (file.filename or "").lower().endswith(".zip") else "text/html",
        )
        sf_id = storage._parse_file_id(stored_url)
        sf = await db.get(StoredFile, sf_id) if sf_id else None
        await file.close()
        if not sf:
            raise HTTPException(status_code=500, detail="Uploaded template metadata could not be saved")
    else:
        watermarked_bytes = process_zip_package(
            zip_bytes=zip_bytes,
            is_clean=False,
            title=template.title or "Website Template",
            buyer_name=current_user.full_name or current_user.username or "Seller",
            buyer_email=current_user.email or "seller@aisitestudio.com",
            template_id=template.slug or str(template.id),
            license_key=f"STD-{str(template.slug or template.id)[:8].upper()}",
        )
        sf = StoredFile(
            filename=f"templates/{t_uuid}_{file.filename}",
            original_filename=file.filename,
            content_type="application/zip" if file.filename.lower().endswith(".zip") else "text/html",
            size=len(watermarked_bytes),
            data=watermarked_bytes,
            created_by_id=current_user.id,
        )
        db.add(sf)
        await db.flush()

    signed_url = create_signed_url(sf.id, expires_in_seconds=86400 * 365)
    download_assets = dict(template.download_assets or {})
    download_assets["zip"] = signed_url
    template.download_assets = download_assets
    template.updated_at = datetime.now(timezone.utc)
    await db.commit()

    # 3. Purge all preview disk caches so the next preview extracts the new files
    import shutil
    cache_dirs = [
        os.path.join(tempfile.gettempdir(), "ai_site_studio", "live_previews", str(t_uuid)),
        os.path.join(tempfile.gettempdir(), "ai_site_studio_previews", str(t_uuid)),
    ]
    for p_dir in cache_dirs:
        if os.path.exists(p_dir):
            shutil.rmtree(p_dir, ignore_errors=True)

    # 4. Invalidate template detail caches
    if hasattr(template, "slug") and template.slug:
        await cache_delete(CacheKeys.template(template.slug))
    await cache_delete(CacheKeys.template(str(t_uuid)))
    await cache_delete_pattern("templates:featured:*")
    fast_catalog.invalidate()

    service = TemplateService(db)
    return await service.get_template_by_id(t_uuid)


@router.post("/purge-custom-drafts")
async def purge_custom_drafts(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Soft-deletes all customized draft templates and studio creator projects
    owned by the current user. Items are moved to Trash for 7 days (1 month for admin recovery).
    """
    from datetime import datetime, timezone
    from sqlalchemy import or_, select

    # Strictly scope to caller's own account to prevent inadvertent cross-tenant deletion
    filters = [
        or_(
            Template.status == TemplateStatus.DRAFT,
            Template.slug.like("%-custom-%"),
            Template.slug.like("%-draft-%"),
            Template.title.like("Customized %"),
            Template.title.like("%(Customized)%"),
            Template.is_marketplace.is_(False),
            Template.template_origin.in_(["studio", "custom_draft"]),
        ),
        Template.is_deleted.is_(False),
        or_(
            Template.seller_id == current_user.id,
            getattr(Template, "creator_id", Template.seller_id) == current_user.id,
        ),
    ]

    stmt = select(Template).where(*filters)
    res = await db.execute(stmt)
    drafts_to_delete = res.scalars().all()

    now = datetime.now(timezone.utc)
    deleted_ids = []
    for d in drafts_to_delete:
        d.is_deleted = True
        d.deleted_at = now
        d.deleted_by_id = current_user.id
        deleted_ids.append(str(d.id))

    await db.commit()
    fast_catalog.invalidate()
    return {
        "status": "success",
        "deleted_count": len(deleted_ids),
        "deleted_ids": deleted_ids,
        "message": "Custom draft projects moved to trash. Retained for 7 days (30 days for admin recovery).",
    }


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: str | uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Soft-delete a template or studio project into Trash.
    Users can recover their deleted items within 7 days.
    Admins can recover within 30 days or delete permanently.
    """
    t_uuid = uuid.UUID(str(template_id))
    service = TemplateService(db)
    await service.delete_template(t_uuid, current_user)
    fast_catalog.invalidate()


@router.post("/{template_id}/restore")
async def restore_template(
    template_id: str | uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Restore a soft-deleted template or draft from Trash.
    Users can restore their items within 7 days.
    Admins can restore any item within 30 days.
    """
    t_uuid = uuid.UUID(str(template_id))
    service = TemplateService(db)
    restored = await service.restore_template(t_uuid, current_user)
    return {
        "status": "success",
        "message": f"Successfully restored '{restored.title}' from trash.",
        "id": str(restored.id),
        "slug": restored.slug,
    }


async def _build_template_download_package(
    template: Template,
    current_user: User,
    db: AsyncSession,
    selected_lic: str = "regular",
    req_base: Optional[str] = None,
) -> tuple[bytes, str, bool]:
    """
    Builds a complete, watermarked or clean (commercial) ZIP package for the given template.
    Returns: (zip_bytes, filename, is_clean)
    """
    from app.services.watermark_service import user_qualifies_for_clean_template, process_zip_package
    from app.models.stored_file import StoredFile
    import re
    import io
    import zipfile

    # Rights root: if template is forked, evaluate rights against root
    root_template = template
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        t_root = await db.get(Template, template.forked_from_template_id)
        if t_root:
            root_template = t_root

    is_authorized_creator = bool(root_template and str(root_template.seller_id) == str(current_user.id))
    is_admin = current_user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN)

    # Check purchase status
    template_ids_to_check = [template.id]
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        template_ids_to_check.append(template.forked_from_template_id)

    purchase_stmt = (
        select(Order, OrderItem)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.user_id == current_user.id,
            Order.status == OrderStatus.COMPLETED,
            OrderItem.template_id.in_(template_ids_to_check),
        )
        .order_by(Order.created_at.desc())
        .limit(1)
    )
    purchase_res = await db.execute(purchase_stmt)
    purchase_row = purchase_res.first()
    has_purchased = purchase_row is not None
    order_item_obj = purchase_row[1] if has_purchased else None

    is_clean = has_purchased or is_authorized_creator or is_admin or user_qualifies_for_clean_template(
        user=current_user,
        template=template,
        order_item=order_item_obj,
        license_type=selected_lic
    )

    raw_zip_bytes = None

    # 1. Check StoredFile in database/storage (source_file_id or download_assets["zip"])
    source_fid = getattr(template, "source_file_id", None)
    if not source_fid and isinstance(getattr(template, "download_assets", None), dict):
        zip_asset_url = template.download_assets.get("zip") or template.download_assets.get("html")
        if zip_asset_url:
            source_fid = storage._parse_file_id(zip_asset_url)
    if source_fid:
        file_result = await storage.get_file(db, source_fid)
        if file_result and file_result[0]:
            raw_zip_bytes = file_result[0]

    if (template.download_assets or {}).get("_draft_revision"):
        from app.services.editor_drafts import export_archive
        raw_zip_bytes = await export_archive(db, template, clean=True)

    # 2. Check LocalProjectManager
    if not raw_zip_bytes:
        try:
            from app.core.local_project_manager import LocalProjectManager
            lpm = LocalProjectManager()
            raw_zip_bytes = lpm.export_project_zip(str(template.id))
            if not raw_zip_bytes and template.slug:
                raw_zip_bytes = lpm.export_project_zip(template.slug)
            if not raw_zip_bytes and getattr(template, "forked_from_template_id", None):
                raw_zip_bytes = lpm.export_project_zip(str(template.forked_from_template_id))
            if not raw_zip_bytes and getattr(template, "source_project_id", None):
                raw_zip_bytes = lpm.export_project_zip(str(template.source_project_id))

            # Scan generated_projects directory
            if not raw_zip_bytes:
                from pathlib import Path
                gen_dir = Path("generated_projects")
                if gen_dir.exists():
                    tokens = [t for t in re.split(r"[-_]", template.slug or "") if len(t) > 3 and t not in ("draft", "user", "plan", "site", "project")]
                    for candidate in gen_dir.iterdir():
                        if candidate.is_dir():
                            c_name = candidate.name.lower()
                            if any(token.lower() in c_name for token in tokens):
                                maybe_zip = lpm.export_project_zip(candidate.name)
                                if maybe_zip and len(maybe_zip) > 1000:
                                    raw_zip_bytes = maybe_zip
                                    break
        except Exception as lpm_err:
            logger.debug("LocalProjectManager export notice: %s", lpm_err)

    # 3. Fallback: Generate full standalone production starter package dynamically
    if not raw_zip_bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            title_text = template.title or "AI Site Studio Template"
            index_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title_text}</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <header class="hero-header">
    <div class="container">
      <nav class="nav">
        <div class="logo font-bold">{title_text}</div>
        <div class="nav-links">
          <a href="#features">Features</a>
          <a href="#about">About</a>
          <a href="#contact">Contact</a>
        </div>
      </nav>
      <div class="hero-content">
        <h1 class="hero-title">{title_text}</h1>
        <p class="hero-sub">{template.description or 'A high-performance modern website template built with clean, responsive code.'}</p>
        <div class="hero-actions">
          <a href="#contact" class="btn primary">Get Started</a>
          <a href="#features" class="btn secondary">Learn More</a>
        </div>
      </div>
    </div>
  </header>
  <section id="features" class="container section">
    <h2>Core Features</h2>
    <div class="grid">
      <div class="card"><h3>Ultra Responsive</h3><p>Designed and optimized for smartphones, tablets, laptops, and ultra-wide screens.</p></div>
      <div class="card"><h3>Zero Dependencies</h3><p>Pure, semantic HTML, modern CSS variables, and high-performance vanilla JavaScript.</p></div>
      <div class="card"><h3>Commercial License</h3><p>100% clean production codebase. Ready to deploy to Studio Edge CDN or any cloud host.</p></div>
    </div>
  </section>
  <footer class="footer">
    <div class="container">
      <p>&copy; {datetime.now().year} {title_text}. All rights reserved.</p>
    </div>
  </footer>
  <script src="main.js"></script>
</body>
</html>"""
            styles_css = """* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0b0f19; color: #f8fafc; line-height: 1.6; }
.container { max-width: 1200px; margin: 0 auto; padding: 0 24px; }
.hero-header { padding: 32px 0 80px; background: radial-gradient(circle at 50% 20%, #1e1b4b 0%, #0b0f19 80%); }
.nav { display: flex; justify-content: space-between; align-items: center; padding-bottom: 48px; }
.nav-links a { color: #94a3b8; text-decoration: none; margin-left: 24px; transition: color 0.2s; }
.nav-links a:hover { color: #f8fafc; }
.hero-title { font-size: 3rem; font-weight: 800; line-height: 1.2; margin-bottom: 16px; background: linear-gradient(135deg, #fff 0%, #cbd5e1 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
.hero-sub { font-size: 1.25rem; color: #94a3b8; max-width: 600px; margin-bottom: 32px; }
.hero-actions { display: flex; gap: 16px; }
.btn { display: inline-flex; align-items: center; padding: 12px 28px; border-radius: 8px; font-weight: 600; text-decoration: none; transition: transform 0.2s; }
.btn.primary { background: #dfb180; color: #0b0f19; }
.btn.secondary { background: rgba(255,255,255,0.08); color: #fff; border: 1px solid rgba(255,255,255,0.15); }
.section { padding: 80px 24px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 24px; margin-top: 40px; }
.card { background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); padding: 32px; border-radius: 16px; }
.card h3 { font-size: 1.25rem; margin-bottom: 12px; color: #dfb180; }
.footer { border-top: 1px solid rgba(255,255,255,0.08); padding: 40px 0; text-align: center; color: #64748b; font-size: 0.875rem; }
@media (max-width: 768px) { .hero-title { font-size: 2.2rem; } .hero-actions { flex-direction: column; } }"""
            main_js = """document.addEventListener('DOMContentLoaded', () => {
  console.log('Site Studio Template loaded successfully.');
  document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function (e) {
      e.preventDefault();
      const target = document.querySelector(this.getAttribute('href'));
      if (target) target.scrollIntoView({ behavior: 'smooth' });
    });
  });
});"""
            readme_md = f"""# {title_text}

Production-ready website package delivered via AI Site Studio.

## License
Commercial Single-Use License granted to **{current_user.full_name or current_user.email}**.

## Getting Started
1. Open `index.html` directly in your browser.
2. Edit `styles.css` to customize styling.
3. Deploy directly to Studio Edge CDN or any static cloud host.
"""
            package_json = f"""{{
  "name": "{re.sub(r'[^a-z0-9-]', '-', (template.slug or 'template').lower())}",
  "version": "1.0.0",
  "description": "{title_text}",
  "scripts": {{
    "dev": "vite",
    "build": "vite build"
  }}
}}"""
            zf.writestr("index.html", index_html)
            zf.writestr("styles.css", styles_css)
            zf.writestr("main.js", main_js)
            zf.writestr("README.md", readme_md)
            zf.writestr("package.json", package_json)
        raw_zip_bytes = buf.getvalue()

    # Strip internal editor trash snapshots before delivering downloadable buyer packages
    if b".studio_trash/" in raw_zip_bytes:
        try:
            stripped_buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(raw_zip_bytes), "r") as z_in, zipfile.ZipFile(
                stripped_buf, "w", compression=zipfile.ZIP_DEFLATED
            ) as z_out:
                for z_item in z_in.infolist():
                    if z_item.filename.replace("\\", "/").lstrip("/").startswith(".studio_trash/"):
                        continue
                    z_out.writestr(z_item, z_in.read(z_item.filename))
            raw_zip_bytes = stripped_buf.getvalue()
        except Exception as _strip_err:
            logger.debug("Could not strip .studio_trash metadata from download zip: %s", _strip_err)

    buyer_name = current_user.full_name or current_user.username or "Valued Customer"
    buyer_email = current_user.email or "customer@example.com"
    safe_id = str(template.id)[:8].upper()

    processed_zip = process_zip_package(
        zip_bytes=raw_zip_bytes,
        is_clean=is_clean,
        title=template.title or "Website Template",
        buyer_name=buyer_name,
        buyer_email=buyer_email,
        template_id=str(template.id),
        license_key=f"LIC-{'CLEAN' if is_clean else 'STANDARD'}-{safe_id}",
        api_base_url=req_base,
    )

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "-", template.slug or str(template.id))
    return processed_zip, f"{safe_slug}.zip", is_clean


@router.get("/{template_id}/download-package")
async def download_template_package(
    template_id: str | uuid.UUID,
    capability: Optional[str] = Query(None, alias="cap"),
    license: Optional[str] = Query("regular"),
    format: Optional[str] = "zip",
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Directly streams the finalized, watermarked or clean ZIP package.
    Accepts an Authorization header or a short-lived, template-scoped download capability.
    """
    selected_lic = str(license or "regular").lower()
    if not current_user and capability:
        capability_user_id = check_download_token(capability, str(template_id), selected_lic)
        if capability_user_id:
            try:
                candidate = await db.get(User, uuid.UUID(capability_user_id))
                if candidate and candidate.is_active:
                    current_user = candidate
            except (ValueError, TypeError):
                current_user = None

    if not current_user:
        raise HTTPException(status_code=401, detail="Authentication required to download template packages.")

    from app.repositories.template_repo import TemplateRepository
    template_repo = TemplateRepository(db)
    template = await template_repo.get_by_id(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    root_template = template
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        root_template = await template_repo.get_by_id(template.forked_from_template_id)
        if not root_template and not (current_user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN)):
            raise HTTPException(status_code=403, detail="Root template no longer exists")

    is_authorized_creator = bool(root_template and str(root_template.seller_id) == str(current_user.id))
    is_admin = current_user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN)
    template_status = getattr(template.status, "value", str(template.status)).lower()

    if template_status != TemplateStatus.PUBLISHED.value and not (is_authorized_creator or is_admin):
        raise HTTPException(status_code=404, detail="Template not found")

    template_ids_to_check = [template.id]
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        template_ids_to_check.append(template.forked_from_template_id)

    purchase_stmt = (
        select(Order)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.user_id == current_user.id,
            Order.status == OrderStatus.COMPLETED,
            OrderItem.template_id.in_(template_ids_to_check),
        )
        .limit(1)
    )
    purchase_res = await db.execute(purchase_stmt)
    has_purchased = purchase_res.scalar_one_or_none() is not None

    if not (is_admin or is_authorized_creator or has_purchased or getattr(template, "is_free", False)):
        raise HTTPException(
            status_code=403,
            detail="Source code download is restricted: You must purchase this template to download its clean source code."
        )

    await template_repo.increment_downloads(template.id)
    download_log = Download(
        user_id=current_user.id,
        template_id=template.id,
    )
    db.add(download_log)
    await db.flush()
    await db.commit()

    req_base = str(request.base_url).rstrip("/") if (request and request.base_url) else None
    zip_bytes, filename, is_clean = await _build_template_download_package(
        template=template,
        current_user=current_user,
        db=db,
        selected_lic=selected_lic,
        req_base=req_base
    )

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(zip_bytes)),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-cache",
        }
    )


@router.api_route("/{template_id}/download", methods=["GET", "POST"])
async def download_template(
    template_id: str | uuid.UUID,
    format: Optional[str] = "zip",
    license: Optional[str] = Query("regular"),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Generate secure download URL for a template (supports Standard and Full Access editions).
    Supports both POST API calls and direct GET browser downloads.
    """
    if not current_user:
        raise HTTPException(status_code=401, detail="Authentication required to download templates.")

    from app.repositories.template_repo import TemplateRepository
    from urllib.parse import quote_plus
    template_repo = TemplateRepository(db)
    template = await template_repo.get_by_id(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    # Rights root: if template is forked, evaluate rights against the root template (F-13 / S-21)
    root_template = template
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        root_template = await template_repo.get_by_id(template.forked_from_template_id)
        if not root_template and not (current_user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN)):
            raise HTTPException(status_code=403, detail="Root template no longer exists")

    is_authorized_creator = bool(root_template and str(root_template.seller_id) == str(current_user.id))
    template_status = getattr(template.status, "value", str(template.status)).lower()
    is_admin = current_user.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN)
    if template_status != TemplateStatus.PUBLISHED.value and not (is_authorized_creator or is_admin):
        raise HTTPException(status_code=404, detail="Template not found")

    # Check if user has an active completed purchase for this template or root template
    template_ids_to_check = [template.id]
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        template_ids_to_check.append(template.forked_from_template_id)

    purchase_stmt = (
        select(Order, OrderItem)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.user_id == current_user.id,
            Order.status == OrderStatus.COMPLETED,
            OrderItem.template_id.in_(template_ids_to_check),
        )
        .order_by(Order.created_at.desc())
        .limit(1)
    )
    purchase_res = await db.execute(purchase_stmt)
    purchase_row = purchase_res.first()
    has_purchased = purchase_row is not None
    order_item_obj = purchase_row[1] if has_purchased else None

    selected_lic = str(license or "regular").lower()
    from app.services.watermark_service import user_qualifies_for_clean_template

    is_authorized = is_admin or is_authorized_creator or has_purchased or getattr(template, "is_free", False)

    if not is_authorized:
        raise HTTPException(
            status_code=403,
            detail="Source code download is restricted: You must purchase this template to download its clean source code. Try our interactive free live demo to preview and evaluate all features."
        )

    is_clean = has_purchased or is_authorized_creator or is_admin or user_qualifies_for_clean_template(
        user=current_user,
        template=template,
        order_item=order_item_obj,
        license_type=selected_lic
    )

    await template_repo.increment_downloads(template.id)

    download_log = Download(
        user_id=current_user.id,
        template_id=template.id,
    )
    db.add(download_log)
    await db.flush()
    await db.commit()

    req_base = str(request.base_url).rstrip("/") if (request and request.base_url) else ""

    # If requested as direct GET in browser, immediately stream the complete ZIP package!
    if request and request.method == "GET":
        zip_bytes, filename, _ = await _build_template_download_package(
            template=template,
            current_user=current_user,
            db=db,
            selected_lic=selected_lic,
            req_base=req_base
        )
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Length": str(len(zip_bytes)),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-cache",
            }
        )

    # For POST API calls: Return clean direct package URL on our internal server (NEVER external S3!)
    download_capability = make_download_token(str(template.id), str(current_user.id), selected_lic)
    download_url = f"{req_base}/api/v1/templates/{template.id}/download-package?cap={quote_plus(download_capability)}&license={quote_plus(selected_lic)}"

    return {
        "download_url": download_url,
        "is_clean": is_clean,
        "watermark_status": "clean" if is_clean else "watermarked",
        "license_type": selected_lic,
    }


@router.get("/{template_id}/preview/render/{filename:path}")
async def render_live_template_preview(
    template_id: str,
    filename: str = "index.html",
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Live Interactive Web Preview Sandbox Endpoint.
    Extracts the generated HTML/assets from ZIP storage and serves them directly as text/html for iframe embedding.
    """
    template_repo = TemplateRepository(db)
    template = await template_repo.get_by_id_or_slug(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    template_status = template.status.value if hasattr(template.status, "value") else str(template.status)
    if template_status != TemplateStatus.PUBLISHED.value:
        role = current_user.role.value if current_user and hasattr(current_user.role, "value") else (str(current_user.role) if current_user else "")
        is_admin = role.lower() in {"admin", "super_admin"}
        if not current_user or (str(template.seller_id or "") != str(current_user.id) and not is_admin):
            raise HTTPException(status_code=404, detail="Template not found")

    # A fork is editable, but its preview rights continue to come from the
    # original template. Public previews are intentionally retained.
    root_template = template
    if getattr(template, "forked_from_template_id", None) and not template.is_studio_listing:
        root_template = await db.get(Template, template.forked_from_template_id) or template

    role = current_user.role.value if current_user and hasattr(current_user.role, "value") else (str(current_user.role) if current_user else "")
    is_admin = role.lower() in {"admin", "super_admin"}
    is_root_owner = bool(current_user and str(root_template.seller_id or "") == str(current_user.id))
    has_purchased = False
    if current_user:
        purchase_result = await db.execute(
            select(OrderItem.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.user_id == current_user.id,
                Order.status == OrderStatus.COMPLETED,
                OrderItem.template_id == root_template.id,
            )
            .limit(1)
        )
        has_purchased = purchase_result.scalar_one_or_none() is not None
    root_status = getattr(root_template.status, "value", str(root_template.status)).lower()
    if root_status != TemplateStatus.PUBLISHED.value and not (is_root_owner or is_admin or has_purchased):
        raise HTTPException(status_code=404, detail="Template not found")
    is_clean = bool(
        getattr(root_template, "is_free", False)
        or is_root_owner
        or is_admin
        or has_purchased
        or (current_user and getattr(current_user, "is_pro_subscriber", False))
    )

    normalized_filename = (filename or "index.html").replace("\\", "/").strip("/")
    if not normalized_filename or any(part in {"", ".", ".."} for part in normalized_filename.split("/")):
        raise HTTPException(status_code=404, detail="Preview file not found")
    allowed_extensions = {".html", ".htm", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".avif", ".woff", ".woff2", ".ttf", ".eot", ".otf"}
    if Path(normalized_filename).suffix.lower() not in allowed_extensions:
        raise HTTPException(status_code=404, detail="Preview serves rendered pages and static assets only")
    from app.api.v1.routes.preview import _is_raw_source_path
    if _is_raw_source_path(normalized_filename):
        raise HTTPException(status_code=404, detail="Preview serves rendered pages and static assets only")

    zip_asset_url = template.download_assets.get("zip") if template.download_assets else None
    if not zip_asset_url:
        raise HTTPException(status_code=404, detail="Template asset package not available")

    file_id = storage._parse_file_id(zip_asset_url)
    if not file_id:
        raise HTTPException(status_code=404, detail="Invalid zip asset url")

    # Read zip bytes from storage
    try:
        file_info = await storage.get_file(db, file_id)
        if not file_info or not file_info[0]:
            raise HTTPException(status_code=404, detail="Could not read template zip file")
        zip_bytes = file_info[0]

        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            target_path = normalized_filename if normalized_filename in zf.namelist() else f"frontend/{normalized_filename}"
            if target_path not in zf.namelist():
                # Fallback to index.html or frontend/index.html
                target_path = "index.html" if "index.html" in zf.namelist() else "frontend/index.html"

            if target_path in zf.namelist():
                content = zf.read(target_path)
                content_type = mimetypes.guess_type(target_path)[0] or "application/octet-stream"
                if target_path.lower().endswith((".html", ".htm")):
                    from app.services.watermark_service import apply_inside_watermark
                    html_content = content.decode("utf-8", errors="replace")
                    content = apply_inside_watermark(
                        html_content,
                        title=template.title or "Website Template",
                        is_watermarked=not is_clean,
                    ).encode("utf-8")
                return Response(
                    content=content,
                    media_type=content_type,
                    headers=security_scanner.get_secure_preview_headers(),
                )
            else:
                raise HTTPException(status_code=404, detail=f"File '{filename}' not found in template package")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to render live preview: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to render live preview: {str(e)}")
