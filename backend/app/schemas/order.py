"""
Order Pydantic schemas.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional, List

from pydantic import BaseModel, Field, computed_field

from app.models.order import OrderStatus


class OrderItemCreate(BaseModel):
    template_id: uuid.UUID
    license_type: str = "regular"


class OrderCreate(BaseModel):
    items: List[OrderItemCreate] = Field(min_length=1, max_length=50)
    coupon_code: Optional[str] = None
    notes: Optional[str] = None
    country_code: Optional[str] = "US"
    creator_slug: Optional[str] = None
    marketplace_cart_checkout: bool = False
    buyer_email: Optional[str] = None
    buyer_name: Optional[str] = None


class OrderItemResponse(BaseModel):
    id: uuid.UUID
    template_id: Optional[uuid.UUID] = None
    quantity: int = 1
    price: Decimal
    price_currency: Optional[str] = "USD"
    title: Optional[str] = "Template Package"
    license_type: Optional[str] = "regular"
    thumbnail_url: Optional[str] = None
    slug: Optional[str] = None
    preview_url: Optional[str] = None
    is_marketplace: Optional[bool] = True
    template_status: Optional[str] = None
    framework: Optional[str] = "HTML"
    developer_name: Optional[str] = "Site Studio Creator"

    @computed_field
    def unique_purchase_no(self) -> str:
        return f"PUR-{str(self.id)[:8].upper()}"

    model_config = {"from_attributes": True}


class OrderUserResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str
    full_name: Optional[str] = None

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    order_number: str
    invoice_number: Optional[str] = None
    status: OrderStatus
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    coupon_code: Optional[str] = None
    notes: Optional[str] = None
    gateway: Optional[str] = None
    extra_metadata: Optional[dict] = None
    items: List[OrderItemResponse] = []
    user: Optional[OrderUserResponse] = None
    auth_token: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
