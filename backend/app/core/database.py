"""
SQLAlchemy async database engine and session factory.
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
    pass


# Create async engine
is_sqlite = settings.DATABASE_URL.startswith("sqlite")

engine_kwargs = {
    "echo": False,
}

if is_sqlite:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs.update({
        "pool_pre_ping": True,
        "pool_recycle": 60,  # Recycle connections every 60s to prevent PostgreSQL serverless idle timeouts
        "pool_size": 10,
        "max_overflow": 20,
        "pool_timeout": 30,
        "connect_args": {
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "command_timeout": 120,
            "server_settings": {
                "application_name": "ai_site_studio",
            },
        },
    })

engine: AsyncEngine = create_async_engine(
    settings.DATABASE_URL,
    **engine_kwargs
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)
async_session_maker = AsyncSessionLocal


async def _ensure_db_service_running() -> None:
    """Helper to auto-start Docker services if PostgreSQL is not yet accepting connections.
    Docker auto-launch is restricted to development/local environments only.
    """
    import asyncio
    import os
    import subprocess
    import sys
    from pathlib import Path
    from sqlalchemy import text

    max_attempts = 10
    for attempt in range(1, max_attempts + 1):
        try:
            async with engine.begin() as conn:
                await conn.execute(text("SELECT 1"))
            return  # Connection successful
        except Exception:
            print(f"[Attempt {attempt}/{max_attempts}] Waiting for PostgreSQL connection...")
            if attempt == 1:
                # Auto-launching Docker Desktop is only safe in local/development environments.
                # In production containers (Kubernetes, Cloud Run, Docker), the DB is external.
                if settings.ENVIRONMENT in ("development", "local"):
                    # 1. Attempt launching Docker Desktop on Windows if active process is not detected
                    if sys.platform == "win32":
                        try:
                            user_docker = os.path.expandvars(r"%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe")
                            prog_docker = r"C:\Program Files\Docker\Docker\Docker Desktop.exe"
                            docker_exe = user_docker if os.path.exists(user_docker) else (prog_docker if os.path.exists(prog_docker) else None)
                            if docker_exe:
                                print(f"[Auto-start] Launching Docker Desktop ({docker_exe})...")
                                subprocess.Popen([docker_exe], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
                        except Exception as err:
                            print(f"Notice: Could not auto-launch Docker Desktop executable: {err}")

                    print("[Auto-start] Starting Docker services (postgres, redis)...")
                    project_root = Path(__file__).resolve().parents[2]
                    for cmd in [
                        ["docker", "compose", "up", "-d", "postgres", "redis"],
                        ["docker-compose", "up", "-d", "postgres", "redis"],
                    ]:
                        try:
                            subprocess.run(cmd, cwd=project_root, capture_output=True, timeout=15)
                            break
                        except Exception:
                            continue
                else:
                    print(f"[Database] PostgreSQL not yet reachable in {settings.ENVIRONMENT} environment. Waiting...")
            await asyncio.sleep(2.0)



async def init_db() -> None:
    """
    Initialize the database connection and ensure tables exist.
    Also automatically seeds core categories if they don't exist.
    """
    import app.models  # noqa: F401 — register all ORM models
    from app.models.category import Category
    from sqlalchemy import select, text

    await _ensure_db_service_running()

    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        try:
            await conn.execute(text("ALTER TYPE paymentgateway ADD VALUE IF NOT EXISTS 'upi';"))
        except Exception:
            pass
        try:
            await conn.execute(text("ALTER TYPE paymentgateway ADD VALUE IF NOT EXISTS 'bank_transfer';"))
        except Exception:
            pass
        for status_val in [
            'DRAFT', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'PUBLISHED', 'SUSPENDED', 'ARCHIVED',
            'draft', 'submitted', 'under_review', 'approved', 'rejected', 'published', 'suspended', 'archived',
        ]:
            try:
                await conn.execute(text(f"ALTER TYPE templatestatus ADD VALUE IF NOT EXISTS '{status_val}';"))
            except Exception:
                pass
        try:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm;"))
        except Exception:
            pass

    # Ensure tables exist
    async with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            await conn.execute(text("SELECT pg_advisory_xact_lock(7812901402)"))
        await conn.run_sync(Base.metadata.create_all)  # Enum type might not exist if using VARCHAR fallback
        
        # Self-healing migration: Ensure deployments table has all multi-tenant columns
        columns_to_add = [
            ("custom_domain", "VARCHAR(255)"),
            ("site_id", "VARCHAR(50)"),
            ("current_version", "VARCHAR(50) DEFAULT 'v1.0'"),
            ("deployment_type", "VARCHAR(50) DEFAULT 'static'"),
            ("health_status", "VARCHAR(50) DEFAULT 'healthy'"),
            ("deployment_path", "VARCHAR(500)"),
            ("env_vars", "JSON"),
            ("is_suspended", "BOOLEAN DEFAULT FALSE"),
            ("hosting_checkout_session_id", "VARCHAR(255)"),
        ]
        for col_name, col_type in columns_to_add:
            try:
                if conn.dialect.name == "sqlite":
                    await conn.execute(text(f"ALTER TABLE deployments ADD COLUMN {col_name} {col_type}"))
                else:
                    await conn.execute(text(f"ALTER TABLE deployments ADD COLUMN IF NOT EXISTS {col_name} {col_type}"))
            except Exception:
                pass  # Column already exists, safe to ignore

        domain_columns_to_add = [
            ("registrar_registration_id", "VARCHAR(100)"),
            ("registrar_status", "VARCHAR(40) DEFAULT 'unregistered' NOT NULL"),
            ("registrar_data_encrypted", "TEXT"),
            ("registrar_expires_at", "TIMESTAMP WITH TIME ZONE"),
            ("registration_price_minor", "INTEGER"),
            ("renewal_price_minor", "INTEGER"),
            ("price_currency", "VARCHAR(3)"),
            ("registration_period_years", "INTEGER"),
            ("stripe_checkout_session_id", "VARCHAR(255)"),
            ("auto_renew", "BOOLEAN DEFAULT FALSE NOT NULL"),
        ]
        for col_name, col_type in domain_columns_to_add:
            try:
                if conn.dialect.name == "sqlite":
                    await conn.execute(text(f"ALTER TABLE domains ADD COLUMN {col_name} {col_type}"))
                else:
                    await conn.execute(text(f"ALTER TABLE domains ADD COLUMN IF NOT EXISTS {col_name} {col_type}"))
            except Exception:
                pass  # Column already exists, safe to ignore

        # Self-healing migration: Ensure users table has location and currency columns
        user_columns_to_add = [
            ("country", "VARCHAR(100)"),
            ("country_code", "VARCHAR(10)"),
            ("city", "VARCHAR(100)"),
            ("currency", "VARCHAR(10) DEFAULT 'USD'"),
            ("detected_ip", "VARCHAR(45)"),
            ("subscription_tier", "VARCHAR(50) DEFAULT 'free'"),
            ("token_version", "INTEGER DEFAULT 0 NOT NULL"),
            ("client_of_creator_id", "UUID"),
            ("client_of_creator_slug", "VARCHAR(100)"),
            ("client_of_brand", "VARCHAR(255)"),
            ("extra_metadata", "JSON DEFAULT '{}'::json"),
        ]
        for col_name, col_type in user_columns_to_add:
            try:
                if conn.dialect.name == "sqlite":
                    await conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}"))
                else:
                    await conn.execute(text(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col_name} {col_type}"))
            except Exception:
                pass  # Column already exists, safe to ignore

        # Self-healing migration: Ensure templates table has marketplace segregation columns
        template_columns_to_add = [
            ("is_marketplace", "BOOLEAN DEFAULT TRUE"),
            ("template_origin", "VARCHAR(50) DEFAULT 'marketplace'"),
            ("rejection_reason", "TEXT"),
            ("admin_notes", "TEXT"),
            ("reviewed_by_id", "UUID"),
            ("reviewed_at", "TIMESTAMP WITH TIME ZONE"),
            ("submitted_at", "TIMESTAMP WITH TIME ZONE"),
            ("source_project_id", "UUID"),
            ("is_deleted", "BOOLEAN DEFAULT FALSE"),
            ("deleted_at", "TIMESTAMP WITH TIME ZONE"),
            ("deleted_by_id", "UUID"),
            ("forked_from_template_id", "UUID"),
        ]
        for col_name, col_type in template_columns_to_add:
            try:
                if conn.dialect.name == "sqlite":
                    await conn.execute(text(f"ALTER TABLE templates ADD COLUMN {col_name} {col_type}"))
                else:
                    await conn.execute(text(f"ALTER TABLE templates ADD COLUMN IF NOT EXISTS {col_name} {col_type}"))
            except Exception:
                pass

        indexes_to_add = [
            "CREATE INDEX IF NOT EXISTS ix_templates_is_marketplace ON templates (is_marketplace);",
            "CREATE INDEX IF NOT EXISTS ix_templates_template_origin ON templates (template_origin);",
            "CREATE INDEX IF NOT EXISTS ix_templates_forked_from_template_id ON templates (forked_from_template_id);",
            "CREATE INDEX IF NOT EXISTS ix_deployments_custom_domain ON deployments (custom_domain);",
            "CREATE INDEX IF NOT EXISTS ix_payments_gateway_order_id ON payments (gateway_order_id);",
            "CREATE INDEX IF NOT EXISTS ix_tamper_alerts_buyer_email ON tamper_alerts (buyer_email);",
            "CREATE INDEX IF NOT EXISTS ix_orders_user_id_status ON orders (user_id, status);",
            "CREATE INDEX IF NOT EXISTS ix_deployments_user_id ON deployments (user_id);",
            "CREATE INDEX IF NOT EXISTS ix_hosting_subscriptions_user_id ON hosting_subscriptions (user_id, status);",
            "CREATE INDEX IF NOT EXISTS ix_usage_ledger_user_id_created_at ON usage_ledger (user_id, created_at);",
        ]
        for idx_sql in indexes_to_add:
            try:
                await conn.execute(text(idx_sql))
            except Exception:
                pass

    print("Database connected and tables verified")

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Category).limit(1))
        existing_cat = result.scalar_one_or_none()
        if not existing_cat:
            print("Categories table is empty. Auto-seeding core categories...")
            CATEGORIES = [
                {"name": "Business", "slug": "business", "icon": "Briefcase", "color": "#6366f1", "description": "Professional business and corporate templates"},
                {"name": "E-Commerce", "slug": "ecommerce", "icon": "ShoppingCart", "color": "#8b5cf6", "description": "Online store and shopping templates"},
                {"name": "Portfolio", "slug": "portfolio", "icon": "Palette", "color": "#ec4899", "description": "Creative portfolio and personal brand templates"},
                {"name": "Restaurant", "slug": "restaurant", "icon": "UtensilsCrossed", "color": "#f59e0b", "description": "Food, cafe, and restaurant templates"},
                {"name": "Healthcare", "slug": "healthcare", "icon": "Heart", "color": "#10b981", "description": "Medical, clinic, and wellness templates"},
                {"name": "Real Estate", "slug": "real-estate", "icon": "Home", "color": "#3b82f6", "description": "Property listing and real estate templates"},
                {"name": "Education", "slug": "education", "icon": "GraduationCap", "color": "#14b8a6", "description": "Course, LMS, and education templates"},
                {"name": "Technology", "slug": "technology", "icon": "Cpu", "color": "#f43f5e", "description": "SaaS, startup, and tech product templates"},
                {"name": "Travel", "slug": "travel", "icon": "Plane", "color": "#06b6d4", "description": "Travel agency, hotel, and tourism templates"},
                {"name": "Agency", "slug": "agency", "icon": "Building2", "color": "#a855f7", "description": "Creative agency and studio templates"},
            ]
            for i, cat_data in enumerate(CATEGORIES):
                cat = Category(
                    name=cat_data["name"],
                    slug=cat_data["slug"],
                    icon=cat_data["icon"],
                    color=cat_data["color"],
                    description=cat_data["description"],
                    is_active=True,
                    is_featured=True,
                    sort_order=i,
                )
                db.add(cat)
            await db.commit()
            print(f"Auto-seeded {len(CATEGORIES)} categories on database initialization.")

        # Auto-seed default MarketplaceSetting if missing
        from decimal import Decimal
        from app.models.marketplace import MarketplaceSetting
        setting_res = await db.execute(select(MarketplaceSetting).where(MarketplaceSetting.id == "default"))
        if not setting_res.scalar_one_or_none():
            db.add(MarketplaceSetting(
                id="default",
                platform_commission_percent=Decimal("20.00"),
                payout_holding_days=7,
                min_payout_amount=Decimal("10.00"),
                is_marketplace_active=True,
            ))
            await db.commit()
            print("Auto-seeded default marketplace settings (commission=20%, hold=7 days).")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that provides an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            try:
                await session.rollback()
            except Exception:
                # Preserve the route's original exception if its connection was lost.
                pass
            raise
