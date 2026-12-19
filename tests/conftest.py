"""
Конфигурация и фикстуры для тестов.
Базовые фикстуры для работы с TestClient, БД и пользователями.
"""
import os

# === ТЕСТОВАЯ БД ===
# Тесты работают только на PostgreSQL (pgvector). Перед запуском:
#   docker compose up -d postgres
# База TEST_DATABASE_URL создаётся автоматически, если её нет.
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:password@localhost:5432/ai_support_test",
)
# Приложение при импорте создаёт engine из DATABASE_URL — направляем его на тестовую БД.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest
import asyncio
import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import asyncpg
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import NullPool

from main import app
from app.db import Base, get_async_session
import rag.core.repository.models  # noqa: F401  (регистрирует RAG-таблицы в Base.metadata)
from app.core.cache import Cache
from app.core.dependencies import get_cache, get_uow
from app.core.uow import UnitOfWork
from app.core.rate_limit import limiter
from app.core.redis import get_redis_client
from app.models.user import User, UserRole
from app.core.security import hash_password
from app.core.config import settings
from app.services.token_service import TokenService, _hash_token


class MockRedis:
    def __init__(self):
        self.values = {}
        self.sets = {}

    def get(self, key):
        return self.values.get(key)

    def setex(self, key, _ttl, value):
        self.values[key] = value
        return True

    def delete(self, key):
        deleted = int(key in self.values) + int(key in self.sets)
        self.values.pop(key, None)
        self.sets.pop(key, None)
        return deleted

    def sadd(self, key, *values):
        target = self.sets.setdefault(key, set())
        before = len(target)
        target.update(values)
        return len(target) - before

    def smembers(self, key):
        return set(self.sets.get(key, set()))

    def srem(self, key, *values):
        target = self.sets.get(key, set())
        removed = sum(value in target for value in values)
        target.difference_update(values)
        return removed

    def scard(self, key):
        return len(self.sets.get(key, set()))

    def expire(self, _key, _ttl):
        return True

    def pipeline(self):
        return self

    def execute(self):
        return []


class MockAsyncCacheRedis:
    def __init__(self, values):
        self.values = values

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ex=None):
        self.values[key] = value
        return True

    async def delete(self, key):
        return int(self.values.pop(key, None) is not None)


@pytest.fixture(autouse=True)
def mock_redis(monkeypatch):
    redis = MockRedis()
    redis.cache_values = {}
    redis.cache = Cache(MockAsyncCacheRedis(redis.cache_values))

    app.dependency_overrides[get_redis_client] = lambda: redis
    app.dependency_overrides[get_cache] = lambda: redis.cache

    def issue_refresh(self, user_id: int, jti: str, family_id: str) -> str:
        refresh_token = secrets.token_urlsafe(32)
        token_hash = _hash_token(refresh_token)
        ttl = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600
        expires_at = (datetime.now(timezone.utc) + timedelta(seconds=ttl)).isoformat()
        payload = json.dumps({
            "user_id": user_id,
            "jti": jti,
            "family_id": family_id,
            "expires_at": expires_at,
        })

        pipe = self.redis.pipeline()
        pipe.setex(self._key(token_hash), ttl, payload)
        pipe.sadd(self._family_key(family_id), token_hash)
        pipe.expire(self._family_key(family_id), ttl)
        pipe.sadd(self._user_families_key(user_id), family_id)
        pipe.expire(self._user_families_key(user_id), ttl)
        pipe.execute()
        return refresh_token

    monkeypatch.setattr(TokenService, "_issue_refresh", issue_refresh)
    yield redis
    app.dependency_overrides.pop(get_redis_client, None)
    app.dependency_overrides.pop(get_cache, None)


async def _ensure_test_database() -> None:
    """Создать тестовую БД, если её ещё нет."""
    url = make_url(TEST_DATABASE_URL)
    try:
        conn = await asyncpg.connect(
            user=url.username,
            password=url.password,
            host=url.host,
            port=url.port or 5432,
            database="postgres",
        )
    except (OSError, asyncpg.PostgresError) as exc:
        pytest.exit(
            f"Не удалось подключиться к PostgreSQL ({url.host}:{url.port}): {exc}\n"
            "Запустите базу: docker compose up -d postgres",
            returncode=1,
        )
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()


async def _recreate_schema(db_engine) -> None:
    """Пересоздать схему тестовой БД с нуля."""
    async with db_engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def _truncate_all_tables(db_engine) -> None:
    """Очистить все таблицы между тестами."""
    table_names = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    if not table_names:
        return
    async with db_engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {table_names} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session")
def engine():
    """Тестовый движок PostgreSQL.

    NullPool: каждое соединение живёт только в рамках одной транзакции, поэтому
    сессию можно безопасно использовать из разных event loop-ов
    (pytest-asyncio, TestClient, asyncio.run в синхронных тестах).
    """
    asyncio.run(_ensure_test_database())
    db_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    asyncio.run(_recreate_schema(db_engine))
    yield db_engine


@pytest.fixture(scope="session")
def async_session_factory(engine):
    """Фабрика сессий для тестов."""
    return async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def async_session(async_session_factory, engine):
    """Асинхронная сессия для каждого теста; после теста все таблицы очищаются."""
    async with async_session_factory() as session:
        yield session
    await _truncate_all_tables(engine)


def _override_db_dependencies(session_factory) -> None:
    """Каждый HTTP-запрос получает собственную сессию, как в продакшене."""

    async def override_get_async_session():
        async with session_factory() as session:
            yield session

    async def override_get_uow():
        async with UnitOfWork(session_factory) as uow:
            yield uow

    app.dependency_overrides[get_async_session] = override_get_async_session
    app.dependency_overrides[get_uow] = override_get_uow


# === FIXTURES ДЛЯ CLIENT ===
@pytest.fixture
def client(async_session, async_session_factory):
    """TestClient для HTTP-запросов."""
    _override_db_dependencies(async_session_factory)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    limiter._storage.reset()


def _create_authenticated_client(
    async_session,
    async_session_factory,
    user_email: str,
    user_role: UserRole = UserRole.USER,
):
    """Helper для создания независимого авторизованного клиента."""
    from app.core.security import create_access_token

    _override_db_dependencies(async_session_factory)
    
    test_client = TestClient(app)
    
    # Создаём пользователя в БД
    loop = asyncio.new_event_loop()
    
    async def create_user_in_db():
        from sqlalchemy import delete, insert
        await async_session.execute(delete(User).where(User.email == user_email))
        await async_session.commit()
        
        hashed_pw = hash_password("TestPass123!")
        stmt = insert(User).values(
            email=user_email,
            nickname=user_email.split("@")[0],
            fullname=f"{user_email.split('@')[0]} full",
            hashed_password=hashed_pw,
            role=user_role
        ).returning(User)
        
        result = await async_session.execute(stmt)
        user = result.scalar_one()
        await async_session.commit()
        return user
    
    user = loop.run_until_complete(create_user_in_db())
    loop.close()
    
    # Создаём токены
    access_token = create_access_token({"user_id": user.id, "email": user.email, "role": user.role.value})
    test_client.headers["Authorization"] = f"Bearer {access_token}"
    
    return test_client


@pytest.fixture
def authenticated_client(async_session, async_session_factory):
    """Авторизованный клиент (обычный пользователь)."""
    email = "test@example.com"
    test_client = _create_authenticated_client(async_session, async_session_factory, email, UserRole.USER)
    
    yield test_client
    
    app.dependency_overrides.clear()


@pytest.fixture
def admin_client(async_session, async_session_factory):
    """Клиент с правами администратора."""
    email = f"admin-{uuid4().hex[:8]}@example.com"
    test_client = _create_authenticated_client(async_session, async_session_factory, email, UserRole.ADMIN)
    
    yield test_client
    
    app.dependency_overrides.clear()


@pytest.fixture
def operator_client(async_session, async_session_factory):
    """Клиент с правами оператора."""
    email = f"operator-{uuid4().hex[:8]}@example.com"
    test_client = _create_authenticated_client(async_session, async_session_factory, email, UserRole.OPERATOR)
    
    yield test_client
    
    app.dependency_overrides.clear()


# === FIXTURES ДЛЯ ПОЛЬЗОВАТЕЛЕЙ ===
@pytest.fixture
def create_test_user(async_session):
    """Фикстура для создания тестовых пользователей."""
    loop = asyncio.new_event_loop()

    async def _create_user_async(
        email: str = "test@example.com",
        password: str = "TestPass123!",
        nickname: str | None = None,
        full_name: str | None = None,
        role: UserRole = UserRole.USER
    ):
        from sqlalchemy import delete, insert

        nickname = nickname or email.split("@", maxsplit=1)[0]
        full_name = full_name or f"{nickname} full"
        await async_session.execute(delete(User).where(User.email == email))
        await async_session.execute(delete(User).where(User.nickname == nickname))
        await async_session.execute(delete(User).where(User.fullname == full_name))
        await async_session.commit()
        
        hashed_pw = hash_password(password)
        
        stmt = insert(User).values(
            email=email,
            nickname=nickname,
            fullname=full_name,
            hashed_password=hashed_pw,
            role=role
        ).returning(User)
        
        result = await async_session.execute(stmt)
        
        user = result.scalar_one()
        await async_session.commit()
        
        return user

    def _create_user(**kwargs):
        return asyncio.run(_create_user_async(**kwargs))

    yield _create_user


# === PYTEST CONFIGURATION ===
def pytest_configure(config):
    """Настройка pytest."""
    config.addinivalue_line(
        "markers", "asyncio: mark test as an asyncio test."
    )
