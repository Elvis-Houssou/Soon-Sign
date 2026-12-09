"""Crée une entreprise de test (active) et son administrateur ; affiche {"slug", "email", "password"} en JSON.

Usage (depuis frontend/) : python -m uv run --project ../backend python e2e/seed.py [slug]
Base visée : migrations_database_url du backend (base de développement par défaut).
"""
import asyncio
import json
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.models import Tenant, User
from app.security import hash_password


async def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else f"e2e{int(time.time())}"
    password = secrets.token_urlsafe(12)
    email = f"admin@{slug}.test"
    engine = create_async_engine(Settings().migrations_database_url)
    async with async_sessionmaker(engine)() as s, s.begin():
        tenant = Tenant(slug=slug, name=f"Test {slug}", app_name="Test Sign", color="#0F6B4F", mono="TS",
                        plan="business", status="active")
        s.add(tenant)
        await s.flush()
        s.add(User(tenant_id=tenant.id, email=email, full_name="Aïcha Kouassi", role="admin",
                   password_hash=hash_password(password)))
    await engine.dispose()
    print(json.dumps({"slug": slug, "email": email, "password": password}))


asyncio.run(main())
