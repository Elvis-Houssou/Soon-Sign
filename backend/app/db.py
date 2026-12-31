from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings

_makers: dict[str, async_sessionmaker[AsyncSession]] = {}


def configure(settings: Settings) -> None:
    for role, url in (("app", settings.database_url), ("console", settings.console_database_url)):
        # pre_ping: a database that went to sleep (Neon) has dropped the idle connections
        _makers[role] = async_sessionmaker(create_async_engine(url, pool_pre_ping=True), expire_on_commit=False)


async def dispose() -> None:
    for maker in _makers.values():
        await maker.kw["bind"].dispose()
    _makers.clear()


def _maker(role: str) -> async_sessionmaker[AsyncSession]:
    if role not in _makers:
        configure(Settings())
    return _makers[role]


async def get_session(tenant_id: UUID | None) -> AsyncIterator[AsyncSession]:
    """Transaction on the RLS-bound app role; without tenant_id, tenant tables look empty."""
    async with _maker("app")() as s, s.begin():
        if tenant_id is not None:
            # is_local=true: the setting dies with the transaction, never leaks via the pool.
            await s.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tenant_id)})
        yield s


async def console_session() -> AsyncIterator[AsyncSession]:
    """Transaction on the platform console role (BYPASSRLS). Never use for tenant requests."""
    async with _maker("console")() as s, s.begin():
        yield s
