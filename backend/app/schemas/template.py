"""
Pydantic schemas for Template entity.
"""

import uuid
import re
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any, Union

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings
from app.models.template import TemplateFramework, TemplateLicense, TemplateStatus
from app.schemas.category import CategoryResponse


class TemplateBase(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    short_description: str = Field(..., max_length=500)
    description: str
    price: Union[Decimal, float, int] = Field(..., ge=0)
    price_currency: Optional[str] = "USD"
    original_price: Optional[Union[Decimal, float, int]] = None
    is_free: bool = False
    is_on_sale: bool = False
    thumbnail_url: str
    preview_url: Optional[str] = None
    video_url: Optional[str] = None
    gallery_images: Optional[List[str]] = None
    category_id: uuid.UUID
    tags: Optional[List[str]] = None
    industry: Optional[str] = None
    color_scheme: Optional[str] = None
    framework: Optional[TemplateFramework] = None
    pages_count: int = Field(1, ge=1)
    has_dark_mode: bool = False
    is_responsive: bool = True
    is_rtl_supported: bool = False
    is_ai_ready: bool = False
    compatibility: Optional[List[str]] = None
    version: str = "1.0.0"
    license_type: TemplateLicense = TemplateLicense.REGULAR
    is_featured: bool = False
    is_bestseller: bool = False
    is_marketplace: bool = True
    template_origin: str = "marketplace"
    developer_name: Optional[str] = None
    developer_avatar: Optional[str] = None
    included_pages: Optional[List[str]] = None
    seo_keywords: Optional[List[str]] = None

    @field_validator("license_type", mode="before")
    @classmethod
    def parse_license_type(cls, v):
        if v is None:
            return TemplateLicense.REGULAR
        if isinstance(v, TemplateLicense):
            return v
        s = str(v).lower()
        if "extended" in s or "unlimited" in s:
            return TemplateLicense.EXTENDED
        return TemplateLicense.REGULAR

    @field_validator("thumbnail_url", "developer_avatar", "preview_url", mode="before")
    @classmethod
    def normalize_template_urls(cls, v):
        if not v or not isinstance(v, str):
            return v
        base = settings.RESOLVED_STORAGE_BASE_URL
        return re.sub(r"^https?://(localhost|127\.0\.0\.1):8000/api/v1/files", base, v)

    @field_validator("gallery_images", mode="before")
    @classmethod
    def normalize_gallery_images(cls, v):
        if not v or not isinstance(v, list):
            return v
        base = settings.RESOLVED_STORAGE_BASE_URL
        return [
            re.sub(r"^https?://(localhost|127\.0\.0\.1):8000/api/v1/files", base, img) if isinstance(img, str) else img
            for img in v
        ]


class TemplateCreate(TemplateBase):
    slug: str
    status: TemplateStatus = TemplateStatus.DRAFT
    download_assets: Optional[Dict[str, str]] = None
    changelog: Optional[Dict[str, Any]] = None
    included_pages: Optional[List[str]] = None
    seo_keywords: Optional[List[str]] = None

    @field_validator("license_type", mode="before")
    @classmethod
    def parse_license_type(cls, v):
        if v is None:
            return None
        if isinstance(v, TemplateLicense):
            return v
        s = str(v).lower()
        if "extended" in s or "unlimited" in s:
            return TemplateLicense.EXTENDED
        return TemplateLicense.REGULAR


class TemplateUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    slug: Optional[str] = None
    short_description: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    price: Optional[Union[Decimal, float, int]] = Field(None, ge=0)
    price_currency: Optional[str] = None
    original_price: Optional[Union[Decimal, float, int]] = None
    is_free: Optional[bool] = None
    is_on_sale: Optional[bool] = None
    thumbnail_url: Optional[str] = None
    preview_url: Optional[str] = None
    video_url: Optional[str] = None
    gallery_images: Optional[List[str]] = None
    category_id: Optional[uuid.UUID] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    industry: Optional[str] = None
    color_scheme: Optional[str] = None
    framework: Optional[TemplateFramework] = None
    pages_count: Optional[int] = None
    has_dark_mode: Optional[bool] = None
    is_responsive: Optional[bool] = None
    is_rtl_supported: Optional[bool] = None
    is_ai_ready: Optional[bool] = None
    compatibility: Optional[List[str]] = None
    version: Optional[str] = None
    license_type: Optional[TemplateLicense] = None
    download_assets: Optional[Dict[str, str]] = None
    changelog: Optional[Dict[str, Any]] = None
    included_pages: Optional[List[str]] = None
    seo_keywords: Optional[List[str]] = None

    @field_validator("license_type", mode="before")
    @classmethod
    def parse_license_type(cls, v):
        if v is None:
            return None
        if isinstance(v, TemplateLicense):
            return v
        s = str(v).lower()
        if "extended" in s or "unlimited" in s:
            return TemplateLicense.EXTENDED
        return TemplateLicense.REGULAR


class TemplateAdminUpdate(TemplateUpdate):
    status: Optional[TemplateStatus] = None
    is_featured: Optional[bool] = None
    is_bestseller: Optional[bool] = None
    developer_name: Optional[str] = None
    developer_avatar: Optional[str] = None
    seller_id: Optional[uuid.UUID] = None


class TemplateResponse(BaseModel):
    studio_kind: Optional[str] = None
    is_studio_generated: bool = False
    can_retail: bool = False
    id: uuid.UUID
    title: str
    slug: str
    short_description: str
    description: str
    price: Union[Decimal, float, int]
    price_currency: Optional[str] = "USD"
    original_price: Optional[Union[Decimal, float, int]] = None
    is_free: bool
    is_on_sale: bool
    thumbnail_url: str
    preview_url: Optional[str] = None
    video_url: Optional[str] = None
    gallery_images: Optional[List[str]] = None
    category_id: uuid.UUID
    category: Optional[CategoryResponse] = None
    tags: Optional[List[str]] = None
    industry: Optional[str] = None
    color_scheme: Optional[str] = None
    framework: Optional[TemplateFramework] = None
    pages_count: int
    included_pages: Optional[List[str]] = None
    has_dark_mode: bool
    is_responsive: bool
    is_rtl_supported: bool
    is_ai_ready: bool
    compatibility: Optional[List[str]] = None
    version: str
    license_type: TemplateLicense
    status: TemplateStatus
    is_featured: bool
    is_bestseller: bool
    is_new: bool
    is_marketplace: bool = True
    template_origin: str = "marketplace"
    downloads_count: int
    views_count: int
    likes_count: int
    rating_avg: float
    rating_count: int
    developer_name: Optional[str] = None
    developer_avatar: Optional[str] = None
    included_pages: Optional[List[str]] = None
    changelog: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    # User-specific (populated when authenticated)
    is_favorited: Optional[bool] = None
    is_wishlisted: Optional[bool] = None
    is_purchased: Optional[bool] = None

    # Seller / Ownership & Moderation
    seller_id: Optional[uuid.UUID] = None
    seller_templates_count: Optional[int] = 0
    seller_total_sales: Optional[int] = 0
    rejection_reason: Optional[str] = None
    admin_notes: Optional[str] = None
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    source_project_id: Optional[uuid.UUID] = None

    model_config = {"from_attributes": True}


class TemplateCardResponse(BaseModel):
    """Lightweight response for marketplace card display."""
    id: uuid.UUID
    title: str
    slug: str
    short_description: str
    price: Union[Decimal, float, int]
    original_price: Optional[Union[Decimal, float, int]] = None
    is_free: bool
    is_on_sale: bool
    thumbnail_url: str
    video_url: Optional[str] = None
    category_id: uuid.UUID
    tags: Optional[List[str]] = None
    framework: Optional[TemplateFramework] = None
    pages_count: int
    included_pages: Optional[List[str]] = None
    has_dark_mode: bool
    is_featured: bool
    is_bestseller: bool
    is_new: bool
    is_marketplace: bool = True
    template_origin: str = "marketplace"
    downloads_count: int
    rating_avg: float
    rating_count: int
    developer_name: Optional[str] = None
    seller_id: Optional[uuid.UUID] = None
    is_favorited: Optional[bool] = None
    is_wishlisted: Optional[bool] = None
    is_purchased: Optional[bool] = None

    model_config = {"from_attributes": True}


class TemplateListResponse(BaseModel):
    """Paginated template list response."""
    items: List[TemplateCardResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TemplateFilterParams(BaseModel):
    """Query parameters for marketplace filtering."""
    category: Optional[str] = None
    sub_category: Optional[str] = None
    min_price: Optional[Decimal] = None
    max_price: Optional[Decimal] = None
    rating: Optional[float] = None
    is_free: Optional[bool] = None
    is_on_sale: Optional[bool] = None
    framework: Optional[TemplateFramework] = None
    has_dark_mode: Optional[bool] = None
    is_ai_ready: Optional[bool] = None
    industry: Optional[str] = None
    color_scheme: Optional[str] = None
    tags: Optional[List[str]] = None
    license_type: Optional[TemplateLicense] = None
    is_featured: Optional[bool] = None
    sales: Optional[str] = None
    compatibility: Optional[str] = None
    language: Optional[str] = None
    technology: Optional[str] = None
    date_added: Optional[str] = None
    sort: str = "newest"  # newest | best_sellers | best_rated | trending | lowest_price | highest_price | most_downloaded
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    q: Optional[str] = None  # text search query
    semantic: Optional[bool] = False
    developer: Optional[str] = None
    seller_id: Optional[uuid.UUID] = None


class RetailTemplateRequest(BaseModel):
    template_id: uuid.UUID
    retail_price: Decimal = Field(..., ge=1, le=5000, description="Retail price in USD")
    title: Optional[str] = Field(None, max_length=255)
    category_id: Optional[uuid.UUID] = None
    short_description: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    industry: Optional[str] = None
    thumbnail_url: Optional[str] = None
    included_pages: Optional[List[str]] = None


class TemplateReviewDecisionRequest(BaseModel):
    status: str = Field(..., description="approved, rejected, published, suspended, under_review")
    rejection_reason: Optional[str] = None
    admin_notes: Optional[str] = None




