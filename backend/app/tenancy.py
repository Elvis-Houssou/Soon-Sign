from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.models import Tenant

router = APIRouter()


def _slug_from_host(host: str, platform_domain: str) -> str | None:
    host = host.rsplit(":", 1)[0].lower()
    for suffix in (f".{platform_domain}", ".localhost"):
        slug = host.removesuffix(suffix)
        if slug != host and slug and "." not in slug:
            return slug
    return None


async def current_tenant(request: Request) -> Tenant:
    slug = _slug_from_host(request.headers.get("host", ""), request.app.state.settings.platform_domain)
    if slug is None:
        raise HTTPException(404, "Espace introuvable")
    async for s in db.get_session(None):
        tenant = (await s.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(404, "Espace introuvable")
    if tenant.status == "suspended":
        raise HTTPException(403, "Cet espace est suspendu")
    return tenant


async def tenant_db(tenant: Tenant = Depends(current_tenant)) -> AsyncIterator[AsyncSession]:
    async for s in db.get_session(tenant.id):
        yield s


@router.get("/api/tenant")
async def branding(tenant: Tenant = Depends(current_tenant)) -> dict:
    # logo_url stays None until branding/logos (Task 12).
    return {"name": tenant.name, "app_name": tenant.app_name, "color": tenant.color,
            "mono": tenant.mono, "logo_url": None, "slug": tenant.slug}
