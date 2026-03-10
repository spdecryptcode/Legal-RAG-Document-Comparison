"""Test configuration and shared fixtures."""

import asyncio
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.models.base import Base


# ── Test settings override ───────────────────────────────────────


def get_test_settings() -> Settings:
    """Return settings with test overrides."""
    return Settings(
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        REDIS_URL="redis://localhost:6379/15",
        CELERY_BROKER_URL="redis://localhost:6379/15",
        CELERY_RESULT_BACKEND="redis://localhost:6379/15",
        SECRET_KEY="test-secret-key",
        ENV="test",
        DEBUG=True,
    )


# ── Event loop ───────────────────────────────────────────────────


@pytest.fixture(scope="session")
def event_loop():
    """Create a session-scoped event loop."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ── Database ─────────────────────────────────────────────────────

TEST_ENGINE = create_async_engine("sqlite+aiosqlite:///:memory:")
TestSessionFactory = async_sessionmaker(
    TEST_ENGINE, class_=AsyncSession, expire_on_commit=False
)


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a clean database session for each test."""
    async with TEST_ENGINE.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestSessionFactory() as session:
        yield session

    async with TEST_ENGINE.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ── HTTP client ──────────────────────────────────────────────────


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an async HTTP client for API testing."""
    from app.api.deps import get_db
    from app.main import app

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ── Mock fixtures ────────────────────────────────────────────────


@pytest.fixture
def mock_storage():
    """Mock MinIO storage client."""
    storage = MagicMock()
    storage.upload_file = AsyncMock(return_value=None)
    storage.download_file = AsyncMock(return_value=b"fake file content")
    storage.get_presigned_url = AsyncMock(return_value="http://localhost:9000/fake-url")
    storage.delete_file = AsyncMock(return_value=None)
    storage.file_exists = AsyncMock(return_value=True)
    storage.health_check = AsyncMock(return_value=True)
    return storage


@pytest.fixture
def mock_vector():
    """Mock Qdrant vector client."""
    vector = MagicMock()
    vector.upsert_points = AsyncMock(return_value=None)
    vector.search_dense = AsyncMock(return_value=[])
    vector.search_hybrid = AsyncMock(return_value=[])
    vector.delete_by_contract = AsyncMock(return_value=None)
    vector.health_check = AsyncMock(return_value=True)
    return vector


@pytest.fixture
def mock_llm():
    """Mock LLM client."""
    llm = MagicMock()
    llm.generate = AsyncMock(return_value="Mock LLM response")
    llm.generate_json = AsyncMock(return_value={"changes": [], "overall_assessment": "No changes"})
    llm.health_check = AsyncMock(return_value=True)
    return llm


@pytest.fixture
def mock_redis():
    """Mock Redis client."""
    redis = MagicMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.get_json = AsyncMock(return_value=None)
    redis.set_json = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=True)
    redis.check_rate_limit = AsyncMock(return_value=True)
    redis.health_check = AsyncMock(return_value=True)
    return redis
