from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.models import Tenant

router = APIRouter()

RESERVED_SLUGS = {"app", "api", "console", "www", "mail", "admin"}  # platform hosts, never a tenant


def _hostname(host: str) -> str:
    return host.rsplit(":", 1)[0].lower()


def _slug_from_host(host: str, platform_domain: str) -> str | None:
    host = _hostname(host)
    for suffix in (f".{platform_domain}", ".localhost"):
        slug = host.removesuffix(suffix)
        if slug != host and slug and "." not in slug and slug not in RESERVED_SLUGS:
            return slug
    return None


async def current_tenant(request: Request) -> Tenant:
    host = request.headers.get("host", "")
    slug = _slug_from_host(host, request.app.state.settings.platform_domain)
    # Own address: found even while its certificate renews or after a downgrade, so links already sent keep working.
    where = Tenant.slug == slug if slug else Tenant.custom_domain == _hostname(host)
    async for s in db.get_session(None):
        tenant = (await s.execute(select(Tenant).where(where))).scalar_one_or_none()
    if tenant is None:
        raise HTTPException(404, "Espace introuvable")
    if tenant.status == "suspended":
        raise HTTPException(403, "Ce compte est suspendu. Contactez Soon.")
    return tenant


async def tenant_db(tenant: Tenant = Depends(current_tenant)) -> AsyncIterator[AsyncSession]:
    async for s in db.get_session(tenant.id):
        yield s


# scope="function": the commit runs before the response is sent and before background tasks (emails),
# so a failed commit is an error response, never a 2xx. Use this one object everywhere (cache key includes scope).
TENANT_DB = Depends(tenant_db, scope="function")


def logo_url(tenant: Tenant) -> str | None:
    """Key is branding/logo-{uuid8}.ext: the uuid8 busts the cache when the logo changes."""
    if not tenant.logo_key:
        return None
    return f"/api/branding/logo?v={tenant.logo_key.rsplit('logo-', 1)[1].split('.')[0]}"


@router.get("/api/tenant")
async def branding(tenant: Tenant = Depends(current_tenant)) -> dict:
    return {"name": tenant.name, "app_name": tenant.app_name, "color": tenant.color,
            "mono": tenant.mono, "logo_url": logo_url(tenant), "slug": tenant.slug}
