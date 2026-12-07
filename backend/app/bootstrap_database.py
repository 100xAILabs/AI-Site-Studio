"""Initialize a fresh database or upgrade an existing Alembic-managed database."""

from __future__ import annotations

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

import app.models  # noqa: F401 -- register every model on Base.metadata
from app.core.database import Base, engine


_FRESH_DATABASE_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_normalized ON users (lower(trim(email)))",
    "CREATE INDEX IF NOT EXISTS ix_order_items_order_id ON order_items (order_id)",
    "CREATE INDEX IF NOT EXISTS ix_order_items_template_id ON order_items (template_id)",
    "CREATE INDEX IF NOT EXISTS ix_ai_history_created_at ON ai_history (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_analytics_events_created_at ON analytics_events (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_deployment_logs_timestamp ON deployment_logs (timestamp)",
    "CREATE INDEX IF NOT EXISTS ix_site_incidents_created_at ON site_incidents (created_at)",
    "CREATE INDEX IF NOT EXISTS ix_studio_builds_finished_at ON studio_builds (finished_at)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_captured_gateway_payment_id "
    "ON payments (gateway_payment_id) WHERE gateway_payment_id IS NOT NULL "
    "AND lower(status) IN ('captured', 'paid', 'succeeded')",
)

_RLS_TABLES = (
    "users",
    "categories",
    "templates",
    "orders",
    "order_items",
    "payments",
    "reviews",
    "wishlist_items",
    "favorites",
    "downloads",
    "ai_history",
    "analytics_events",
    "licenses",
    "follows",
    "preview_sessions",
    "stored_files",
    "deployments",
    "withdrawal_requests",
)


def _table_names(connection) -> set[str]:
    return set(inspect(connection).get_table_names())


async def _initialize_fresh_database() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        for statement in _FRESH_DATABASE_INDEXES:
            await connection.execute(text(statement))

        if connection.dialect.name == "postgresql":
            for table in _RLS_TABLES:
                await connection.execute(text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))
            await connection.execute(text("""
                DO $$
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM pg_proc p
                        JOIN pg_namespace n ON p.pronamespace = n.oid
                        WHERE n.nspname = 'public' AND p.proname = 'handle_updated_at'
                    ) THEN
                        EXECUTE 'ALTER FUNCTION public.handle_updated_at() SET search_path = public, pg_temp;';
                    END IF;
                END $$;
            """))


def _alembic_config() -> Config:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    return config


async def bootstrap_database() -> None:
    async with engine.connect() as connection:
        existing_tables = await connection.run_sync(_table_names)

    config = _alembic_config()
    if not existing_tables or existing_tables == {"alembic_version"}:
        await _initialize_fresh_database()
        await engine.dispose()
        # Fresh databases are created from current ORM metadata. Stamp every
        # migration head so future runs apply only migrations added afterward.
        command.stamp(config, "heads")
        print("Fresh database initialized from current models and stamped at all Alembic heads.")
    else:
        await engine.dispose()
        command.upgrade(config, "heads")
        print("Existing database upgraded to all Alembic heads.")

    from app.core.commerce_database import init_commerce_db

    await init_commerce_db()


if __name__ == "__main__":
    asyncio.run(bootstrap_database())
