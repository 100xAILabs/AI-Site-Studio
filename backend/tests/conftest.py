import os
from typing import AsyncGenerator, Optional

# Enforce test environment at the top
os.environ["ENVIRONMENT"] = "test"
# setup_db drops commerce tables. Never inherit the developer's commerce URL.
os.environ["COMMERCE_DATABASE_URL"] = os.environ.get("TEST_COMMERCE_DATABASE_URL", "")
# Never let local .env credentials escape into test requests. Provider tests
# should opt in with explicit fakes/mocks instead of creating live resources.
for _external_secret in (
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
    "RAZORPAY_WEBHOOK_SECRET",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "KIMI_API_KEY",
    "ANTHROPIC_API_KEY",
    "BREVO_API_KEY",
    "RESEND_API_KEY",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "SMTP_HOST",
    "GODADDY_PAT",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
):
    os.environ[_external_secret] = ""

import pytest


@pytest.fixture(autouse=True)
def isolate_ai_instance_overrides(monkeypatch):
    # monkeypatching an instance method restores a bound method in __dict__,
    # which can shadow later class-level mocks and accidentally call a provider.
    from app.services.ai_service import ai_service, _groq_model_cooldowns
    original = dict(ai_service.__dict__)
    _groq_model_cooldowns.clear()
    yield
    monkeypatch.undo()
    ai_service.__dict__.clear()
    ai_service.__dict__.update(original)
    _groq_model_cooldowns.clear()

class FakeRedis:
    """In-memory Redis mock for tests."""
    def __init__(self):
        self.store = {}

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> Optional[str]:
        return self.store.get(key)

    async def getdel(self, key: str) -> Optional[str]:
        return self.store.pop(key, None)

    async def set(self, key: str, value: str, ex: int = None) -> None:
        self.store[key] = str(value)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)

    async def incr(self, key: str) -> int:
        val = int(self.store.get(key, "0")) + 1
        self.store[key] = str(val)
        return val

    async def expire(self, key: str, seconds: int) -> bool:
        return True

global_fake_redis = FakeRedis()

async def mock_get_redis(*args, **kwargs):
    return global_fake_redis

# Override redis clients at the module level before any app/route imports
import app.core.redis
app.core.redis.get_redis = mock_get_redis
app.core.redis.get_redis_client = mock_get_redis

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import NullPool
from httpx import AsyncClient, ASGITransport

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.core.redis import get_redis
from app.core.security import create_access_token
from app.models.user import User, UserRole

# Use TEST_DATABASE_URL (PostgreSQL in CI) when provided, falling back to SQLite for fast local runs
import os
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

_engine_kwargs = (
    {"connect_args": {"check_same_thread": False}}
    if TEST_DATABASE_URL.startswith("sqlite")
    # pytest creates a new event loop per test. Do not reuse asyncpg connections.
    else {"poolclass": NullPool}
)
engine = create_async_engine(TEST_DATABASE_URL, **_engine_kwargs)
TestingSessionLocal = async_sessionmaker(engine, expire_on_commit=False)



@pytest.fixture(autouse=True)
def isolate_agent_memory(tmp_path, monkeypatch):
    """Keep generated-site audit tests out of the developer's persistent lessons."""
    from app.services.agent_memory import agent_memory
    monkeypatch.setattr(agent_memory, "memory_file", tmp_path / "agent_learning_memory.json")


@pytest.fixture(autouse=True)
def mock_smtp_email(monkeypatch):
    """Ensure tests never attempt real SMTP delivery."""
    monkeypatch.setattr("app.api.v1.routes.auth.send_smtp_email_sync", lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def mock_celery_email_enqueue(monkeypatch):
    """Keep mail-task enqueueing from requiring a live Redis/Celery broker."""
    from app.tasks import email_tasks

    monkeypatch.setattr(email_tasks.send_license_delivery, "delay", lambda *args, **kwargs: None)


@pytest.fixture(autouse=True)
def mock_deployment_task_enqueue(monkeypatch):
    """Keep deployment API tests from requiring a live Celery broker."""
    from app.api.v1.routes import deployments

    monkeypatch.setattr(deployments, "_enqueue_deployment_pipeline", lambda *args, **kwargs: None)

@pytest.fixture(autouse=True)
def invalidate_fast_catalog():
    """
    Reset the fast catalog in-memory cache before every test so the
    test's SQLite DB session is used for catalog queries instead of
    the production AsyncSessionLocal.
    """
    from app.services.fast_catalog import fast_catalog
    fast_catalog.invalidate()
    yield
    fast_catalog.invalidate()

@pytest.fixture(autouse=True)
async def setup_db():
    """Create and drop all database tables per test to ensure total isolation."""
    from app.core.commerce_database import CommerceBase, commerce_engine
    import app.models.commerce  # noqa: F401 -- register store_customers on CommerceBase.metadata

    if engine.dialect.name == "postgresql":
        # PostgreSQL teardown needs a name for separately created foreign keys.
        # Limit this convention to test metadata, leaving deployed schemas alone.
        for table in Base.metadata.tables.values():
            for fk in table.foreign_key_constraints:
                if fk.use_alter and not fk.name:
                    fk.name = f"fk_{table.name}_{'_'.join(fk.column_keys)}"

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    if commerce_engine is not None:
        async with commerce_engine.begin() as c_conn:
            await c_conn.run_sync(CommerceBase.metadata.create_all)
    yield
    if commerce_engine is not None:
        async with commerce_engine.begin() as c_conn:
            await c_conn.run_sync(CommerceBase.metadata.drop_all)
        await commerce_engine.dispose()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with TestingSessionLocal() as session:
        yield session


@pytest.fixture
async def fake_redis() -> FakeRedis:
    global_fake_redis.store.clear()
    return global_fake_redis



@pytest.fixture
async def client(db: AsyncSession, fake_redis: FakeRedis) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db

    async def override_get_redis():
        return fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def auth_client(db: AsyncSession, fake_redis: FakeRedis) -> AsyncGenerator[AsyncClient, None]:
    """Fixture that returns a client authenticated as a standard buyer."""
    # Seed a standard verified user
    user = User(
        email="testbuyer@gmail.com",
        username="testbuyer",
        full_name="Test Buyer",
        role=UserRole.BUYER,
        is_active=True,
        is_email_verified=True,
    )
    db.add(user)
    await db.flush()
    await db.commit()
    await db.refresh(user)

    token = create_access_token(subject=str(user.id))
    
    async def override_get_db():
        yield db

    async def override_get_redis():
        return fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    
    headers = {"Authorization": f"Bearer {token}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def admin_client(db: AsyncSession, fake_redis: FakeRedis) -> AsyncGenerator[AsyncClient, None]:
    """Fixture that returns a client authenticated as a super admin."""
    # Seed a super admin user
    user = User(
        email="testadmin@aisitestudio.com",
        username="testadmin",
        full_name="Test Admin",
        role=UserRole.SUPER_ADMIN,
        is_active=True,
        is_email_verified=True,
    )
    db.add(user)
    await db.flush()
    await db.commit()
    await db.refresh(user)

    token = create_access_token(subject=str(user.id))
    
    async def override_get_db():
        yield db

    async def override_get_redis():
        return fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    
    headers = {"Authorization": f"Bearer {token}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def seller_client(db: AsyncSession, fake_redis: FakeRedis) -> AsyncGenerator[AsyncClient, None]:
    """Fixture that returns a client authenticated as a seller."""
    user = User(
        email="testseller@gmail.com",
        username="testseller",
        full_name="Test Seller",
        role=UserRole.SELLER,
        subscription_tier="extreme",
        is_active=True,
        is_email_verified=True,
        is_payout_setup_completed=False,
    )
    db.add(user)
    await db.flush()
    await db.commit()
    await db.refresh(user)

    token = create_access_token(subject=str(user.id))
    
    async def override_get_db():
        yield db

    async def override_get_redis():
        return fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    
    headers = {"Authorization": f"Bearer {token}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers) as ac:
        yield ac
    app.dependency_overrides.clear()


