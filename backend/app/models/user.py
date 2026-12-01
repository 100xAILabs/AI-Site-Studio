"""
User ORM model.
"""

import uuid
import enum
from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Integer, String, Text, Uuid, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import EncryptedJSON
from app.models.base import UUIDMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.order import Order
    from app.models.review import Review
    from app.models.wishlist import WishlistItem
    from app.models.favorite import Favorite
    from app.models.download import Download
    from app.models.template import Template
    from app.models.withdrawal_request import WithdrawalRequest


class UserRole(str, enum.Enum):
    USER = "user"
    BUYER = "buyer"
    SELLER = "seller"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


class User(UUIDMixin, TimestampMixin, Base):
    """Represents an authenticated user synced from Clerk."""

    __tablename__ = "users"

    # OAuth Integrations
    google_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True)
    facebook_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True)
    github_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True)
    _github_access_token: Mapped[Optional[str]] = mapped_column("github_access_token", Text, nullable=True)

    @property
    def github_access_token(self) -> Optional[str]:
        from app.core.security import decrypt_oauth_token
        return decrypt_oauth_token(self._github_access_token)

    @github_access_token.setter
    def github_access_token(self, value: Optional[str]) -> None:
        from app.core.security import encrypt_oauth_token
        self._github_access_token = encrypt_oauth_token(value)

    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Profile
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True)
    full_name: Mapped[Optional[str]] = mapped_column(String(255))
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500))
    bio: Mapped[Optional[str]] = mapped_column(Text)

    # Location & Currency Auto-detection
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    country_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(10), default="USD", nullable=True)
    detected_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)

    # Auth
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole), default=UserRole.USER, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # AI Credits
    ai_credits: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    # Unspent credits purchased as standalone top-up packs. Monthly subscription
    # credits remain in ai_credits - purchased_ai_credits and expire on renewal.
    purchased_ai_credits: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    # Billing, Subscriptions & Stripe Connect
    subscription_tier: Mapped[Optional[str]] = mapped_column(String(50), default="free", server_default="free", nullable=True)
    subscription_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    subscription_status: Mapped[Optional[str]] = mapped_column(String(50), default="active", server_default="active", nullable=True)
    subscription_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    free_domain_claimed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    pro_auto_heal_deployment_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    pro_auto_heal_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(255))
    stripe_connect_account_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    razorpay_customer_id: Mapped[Optional[str]] = mapped_column(String(255))

    @property
    def is_pro_subscriber(self) -> bool:
        tier = (self.subscription_tier or "").lower()
        if tier not in ("pro", "agency", "creator_pro", "enterprise", "extreme"):
            return False
        if self.subscription_expires_at:
            now = datetime.now(timezone.utc)
            expires = (
                self.subscription_expires_at
                if self.subscription_expires_at.tzinfo
                else self.subscription_expires_at.replace(tzinfo=timezone.utc)
            )
            if now > expires:
                return False
        return True

    @property
    def is_extreme_subscriber(self) -> bool:
        tier = (self.subscription_tier or "").lower()
        if tier not in ("extreme", "agency", "enterprise"):
            return False
        if self.subscription_expires_at:
            now = datetime.now(timezone.utc)
            expires = (
                self.subscription_expires_at
                if self.subscription_expires_at.tzinfo
                else self.subscription_expires_at.replace(tzinfo=timezone.utc)
            )
            if now > expires:
                return False
        return True

    @property
    def can_retail_templates(self) -> bool:
        """Only Extreme plan subscribers or platform admins can retail generated templates."""
        role_str = self.role.value if hasattr(self.role, "value") else str(self.role)
        if role_str.lower() in ("admin", "super_admin"):
            return True
        return self.is_extreme_subscriber

    @property
    def is_creator(self) -> bool:
        """Returns True if user has configured creator storefront or brand details."""
        return bool(self.creator_store_slug or self.is_creator_onboarding_completed or self.creator_brand_name)

    # Payout details for Sellers
    payout_bank_name: Mapped[Optional[str]] = mapped_column(String(255))
    _payout_account_number: Mapped[Optional[str]] = mapped_column("payout_account_number", Text, nullable=True)

    @property
    def payout_account_number(self) -> Optional[str]:
        if not self._payout_account_number:
            return None
        from app.core.security import decrypt_oauth_token
        return decrypt_oauth_token(self._payout_account_number)

    @payout_account_number.setter
    def payout_account_number(self, value: Optional[str]) -> None:
        from app.core.security import encrypt_oauth_token
        self._payout_account_number = encrypt_oauth_token(value) if value else None

    payout_ifsc_code: Mapped[Optional[str]] = mapped_column(String(50))
    _payout_account_holder_name: Mapped[Optional[str]] = mapped_column("payout_account_holder_name", Text, nullable=True)

    @property
    def payout_account_holder_name(self) -> Optional[str]:
        if not self._payout_account_holder_name:
            return None
        from app.core.security import decrypt_oauth_token
        return decrypt_oauth_token(self._payout_account_holder_name)

    @payout_account_holder_name.setter
    def payout_account_holder_name(self, value: Optional[str]) -> None:
        from app.core.security import encrypt_oauth_token
        self._payout_account_holder_name = encrypt_oauth_token(value) if value else None

    is_payout_setup_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # ── Extreme Plan Creator Storefront & Multi-Gateway Payouts ──────────────
    creator_brand_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    creator_store_slug: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    creator_logo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    creator_banner_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    creator_tagline: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    creator_bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creator_support_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    creator_website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    creator_social_links: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, nullable=True)
    payout_method: Mapped[Optional[str]] = mapped_column(String(50), default="stripe", nullable=True) # stripe, razorpay, paypal, bank
    payout_stripe_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    payout_paypal_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    payout_razorpay_vpa: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    creator_payout_details: Mapped[Optional[dict]] = mapped_column(EncryptedJSON, default=dict, nullable=True)
    storefront_distribution: Mapped[Optional[str]] = mapped_column(String(50), default="both", nullable=True) # marketplace, storefront, both
    is_creator_onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)

    # ── Creator Client Attribution ──────────────────────────────────────────
    client_of_creator_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    client_of_creator_slug: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    client_of_brand: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    extra_metadata: Mapped[Optional[dict]] = mapped_column(JSON, default=dict, server_default="{}", nullable=True)


    # Relationships
    orders: Mapped[List["Order"]] = relationship(back_populates="user", lazy="select", cascade="all, delete-orphan")
    reviews: Mapped[List["Review"]] = relationship(back_populates="user", lazy="select", cascade="all, delete-orphan")
    wishlist_items: Mapped[List["WishlistItem"]] = relationship(back_populates="user", lazy="select", cascade="all, delete-orphan")
    favorites: Mapped[List["Favorite"]] = relationship(back_populates="user", lazy="select", cascade="all, delete-orphan")
    downloads: Mapped[List["Download"]] = relationship(back_populates="user", lazy="select", cascade="all, delete-orphan")
    # Templates uploaded by this seller — permanently stored per account
    uploaded_templates: Mapped[List["Template"]] = relationship(
        back_populates="seller", lazy="select", foreign_keys="Template.seller_id", cascade="all, delete-orphan"
    )
    withdrawal_requests: Mapped[List["WithdrawalRequest"]] = relationship(
        back_populates="seller", lazy="select", cascade="all, delete-orphan"
    )

    @property
    def has_github_token(self) -> bool:
        return self.github_access_token is not None and len(self.github_access_token.strip()) > 0

    def __repr__(self) -> str:
        return f"<User {self.email} [{self.role}]>"
