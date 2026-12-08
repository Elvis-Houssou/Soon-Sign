import asyncio
import os

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.models import Base

config = context.config
# Role passwords for 0001; dev defaults match the role names used by Settings' dev URLs.
config.attributes.setdefault("app_db_password", os.environ.get("SS_APP_DB_PASSWORD", "soonsign_app"))
config.attributes.setdefault("console_db_password", os.environ.get("SS_CONSOLE_DB_PASSWORD", "soonsign_console"))


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def _main() -> None:
    engine = create_async_engine(config.attributes.get("url") or Settings().migrations_database_url,
                                 poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported; run against a database.")
asyncio.run(_main())
