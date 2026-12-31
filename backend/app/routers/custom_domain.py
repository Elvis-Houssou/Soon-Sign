"""Own address of the space (Business and Enterprise plans): signe.client.com instead of {slug}.{platform_domain}.

The client adds one CNAME record. The platform address keeps working for ever, so nothing breaks before or after.
"""
import logging
import re

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.domains import Domains, get_domains
from app.models import Tenant, User
from app.routers.org_email import PUBLIC, lock_tenant
from app.security import require_admin
from app.tenancy import TENANT_DB, current_tenant

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/branding/domain")

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
HOST = re.compile(rf"(?:{_LABEL}\.)+[a-z]{{2,}}")
# emetis.co.ci is a whole domain name, not a sub-address of co.ci
WHOLE = re.compile(rf"{_LABEL}\.(?:(?:co|com|org|net|edu|ed|ac|go|gouv|or|asso|int)\.[a-z]{{2}}|[a-z]{{2,}})")


class DomainIn(BaseModel):
    domain: str = Field(max_length=300)


def _allowed(tenant: Tenant, domains: Domains | None) -> Domains:
    if not tenant.pro:
        raise HTTPException(403, "Disponible avec les plans Business et Entreprise")
    if domains is None:
        raise HTTPException(409, "Cette option n'est pas encore ouverte. Contactez Soon Sign.")
    return domains


def _clean(raw: str, platform: str) -> str:
    """Accepts what people paste: 'https://Signe.Emetis.com/'."""
    host = re.sub(r"^https?://", "", raw.strip().lower()).split("/", 1)[0].rstrip(".")
    if len(host) > 253 or not HOST.fullmatch(host):
        raise HTTPException(422, "Adresse invalide. Exemple : signe.votre-entreprise.com")
    if f".{host}".endswith(f".{platform}"):
        raise HTTPException(422, "Indiquez une adresse de votre entreprise, pas celle de Soon Sign")
    if WHOLE.fullmatch(host) or host.startswith("www."):  # would take the place of their website
        base = host.removeprefix("www.")
        raise HTTPException(422, f"Ajoutez un mot devant, par exemple signe.{base}. Votre site web garde ainsi son adresse.")
    return host


def _state(tenant: Tenant, domains: Domains | None, settings: Settings) -> dict:
    mail = (tenant.org_email or "").rpartition("@")[2]
    domain = tenant.custom_domain
    return {
        "available": tenant.pro, "open": domains is not None, "domain": domain,
        "status": "none" if not domain else "active" if tenant.custom_domain_ok else "pending",
        "platform_host": f"{tenant.slug}.{settings.platform_domain}",
        "suggestion": f"signe.{mail}" if mail and not PUBLIC.fullmatch(mail) else None,
        "record": domain and {"type": "CNAME", "name": domain.split(".", 1)[0], "value": settings.domains_target
                              or f"clients.{settings.platform_domain}"},
    }


async def refresh_domain(tenant: Tenant, domains: Domains, *, verify: bool = False) -> None:
    tenant.custom_domain_ok = await domains.active(tenant.custom_domain_id, verify=verify)


@router.get("")
async def read(request: Request, tenant: Tenant = Depends(current_tenant), _: User = Depends(require_admin),
               session: AsyncSession = TENANT_DB, domains: Domains | None = Depends(get_domains)) -> dict:
    if domains and tenant.custom_domain_id:
        tenant = await lock_tenant(session, tenant)
        try:
            if tenant.custom_domain_id:
                await refresh_domain(tenant, domains)
        except httpx.HTTPError:  # the page still opens, with the last known state
            log.exception("Lecture de l'adresse %s impossible", tenant.custom_domain)
        await session.flush()
    return _state(tenant, domains, request.app.state.settings)


@router.post("")
async def claim(body: DomainIn, request: Request, tenant: Tenant = Depends(current_tenant),
                _: User = Depends(require_admin), session: AsyncSession = TENANT_DB,
                domains: Domains | None = Depends(get_domains)) -> dict:
    domains = _allowed(tenant, domains)
    settings = request.app.state.settings
    host = _clean(body.domain, settings.platform_domain)
    tenant = await lock_tenant(session, tenant)
    if tenant.custom_domain:
        raise HTTPException(409, "Retirez d'abord l'adresse actuelle")
    tenant.custom_domain, tenant.custom_domain_ok = host, False
    try:
        await session.flush()  # claimed before the provider knows it
    except IntegrityError:
        raise HTTPException(409, "Cette adresse est déjà utilisée par une autre organisation. Contactez Soon Sign.")
    try:
        tenant.custom_domain_id = await domains.create(host)
    except httpx.HTTPError:
        log.exception("Création de l'adresse %s impossible", host)
        raise HTTPException(502, "Impossible pour le moment. Votre adresse actuelle fonctionne toujours. Réessayez plus tard.")
    await session.flush()
    return _state(tenant, domains, settings)


@router.post("/check")
async def check(request: Request, tenant: Tenant = Depends(current_tenant), _: User = Depends(require_admin),
                session: AsyncSession = TENANT_DB, domains: Domains | None = Depends(get_domains)) -> dict:
    domains = _allowed(tenant, domains)
    tenant = await lock_tenant(session, tenant)
    if not tenant.custom_domain_id:
        raise HTTPException(409, "Enregistrez d'abord une adresse")
    try:
        await refresh_domain(tenant, domains, verify=True)
    except httpx.HTTPError:
        log.exception("Vérification de l'adresse %s impossible", tenant.custom_domain)
        raise HTTPException(502, "Vérification impossible pour le moment. Réessayez plus tard.")
    await session.flush()
    return _state(tenant, domains, request.app.state.settings)


async def _forget(domains: Domains, domain_id: str) -> None:
    try:
        await domains.delete(domain_id)
    except httpx.HTTPError:
        log.exception("Suppression de l'adresse %s impossible chez le fournisseur", domain_id)


@router.delete("")
async def remove(request: Request, background: BackgroundTasks, tenant: Tenant = Depends(current_tenant),
                 _: User = Depends(require_admin), session: AsyncSession = TENANT_DB,
                 domains: Domains | None = Depends(get_domains)) -> dict:
    """Allowed on any plan: a downgraded organisation may still clean up."""
    tenant = await lock_tenant(session, tenant)
    if domains and tenant.custom_domain_id:
        background.add_task(_forget, domains, tenant.custom_domain_id)
    tenant.custom_domain = tenant.custom_domain_id = None
    tenant.custom_domain_ok = False
    await session.flush()
    return _state(tenant, domains, request.app.state.settings)
