from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app import clock
from app.main import create_app


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
async def client(app):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


class FrozenTime:
    def __init__(self, start: datetime):
        self.current = start

    def tick(self, **kwargs) -> None:
        self.current += timedelta(**kwargs)


@pytest.fixture
def frozen_time(monkeypatch):
    ft = FrozenTime(datetime(2026, 12, 8, 12, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now", lambda: ft.current)
    return ft
