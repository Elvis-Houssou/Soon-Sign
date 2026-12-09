from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def next_ref(session: AsyncSession, year: int) -> str:
    """SS-YYYY-NNNNN, one platform-wide counter per year; the upsert is atomic under concurrency."""
    n = (await session.execute(text(
        "INSERT INTO ref_counter (year, last) VALUES (:y, 1) "
        "ON CONFLICT (year) DO UPDATE SET last = ref_counter.last + 1 RETURNING last"), {"y": year})).scalar_one()
    return f"SS-{year}-{n:05d}"
