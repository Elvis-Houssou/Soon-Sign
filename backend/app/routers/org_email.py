"""Email of the organisation (Business and Enterprise plans).

One address: replies go to it at once; emails also leave from it once its domain is validated by DNS records.
Until then (or if the records disappear) they leave from noreply@{platform_domain}, so nothing is ever blocked.
"""
import logging
import re

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.mailer import Mailer, get_mailer
from app.models import Tenant, User
from app.security import require_admin
from app.tenancy import TENANT_DB, current_tenant

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/branding/email")

# Stricter than auth.valid_email: this address ends up in a From header.
ADDRESS = re.compile(r"[a-z0-9._%+-]+@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}")
# Mailbox providers: nobody but them can add DNS records there, so these addresses only receive replies.
PUBLIC = re.compile(r"(yahoo|ymail|hotmail|outlook|live|msn|gmx)\.[a-z.]+|(gmail|googlemail|icloud|me|mac|aol|protonmail)\.com|"
                    r"proton\.me|orange\.(ci|fr)|(aviso|afnet)\.(ci|net)|(free|sfr|wanadoo)\.fr|laposte\.net")


class EmailIn(BaseModel):
    email: str = Field(max_length=254)
    staff: bool = False  # emails leave from (and replies go to) the colleague who sends, not the organisation


def _domain(email: str) -> str:
    return email.rsplit("@", 1)[1]


async def lock_tenant(session: AsyncSession, tenant: Tenant) -> Tenant:
    """Fresh row, locked: two clicks never register the domain twice."""
    return (await session.execute(select(Tenant).where(Tenant.id == tenant.id).with_for_update())).scalar_one()


def _allowed(tenant: Tenant) -> None:
    if not tenant.pro:
        raise HTTPException(403, "Disponible avec les plans Business et Entreprise")


def _state(tenant: Tenant, mailer: Mailer, records: list[dict]) -> dict:
    email = tenant.org_email
    sending = ("none" if not email else "public" if PUBLIC.fullmatch(_domain(email))
               else "active" if tenant.mail_verified else "pending" if tenant.mail_domain_id else "off")
    return {"available": tenant.pro, "email": email, "sending": sending, "staff": tenant.mail_from_staff,
            "platform_email": f"noreply@{mailer.platform_domain}", "records": records}


async def refresh(tenant: Tenant, mailer: Mailer, *, verify: bool = False) -> list[dict]:
    """Updates tenant.mail_verified from the provider; returns the DNS records to show."""
    status, records = await mailer.domain_status(tenant.mail_domain_id, verify=verify)
    tenant.mail_verified = status == "verified"
    return records


@router.get("")
async def read(tenant: Tenant = Depends(current_tenant), _: User = Depends(require_admin),
               session: AsyncSession = TENANT_DB, mailer: Mailer = Depends(get_mailer)) -> dict:
    records = []
    if tenant.pro and tenant.mail_domain_id:
        tenant = await lock_tenant(session, tenant)
        try:
            records = await refresh(tenant, mailer) if tenant.mail_domain_id else []
        except httpx.HTTPError:  # the page still opens, with the last known state
            log.exception("Lecture du domaine %s impossible", tenant.mail_domain)
        await session.flush()
    return _state(tenant, mailer, records)


@router.put("")
async def save(body: EmailIn, request: Request, background: BackgroundTasks, tenant: Tenant = Depends(current_tenant),
               _: User = Depends(require_admin), session: AsyncSession = TENANT_DB,
               mailer: Mailer = Depends(get_mailer)) -> dict:
    """Empty email: back to the default (replies go to the colleague who sent the document)."""
    _allowed(tenant)
    email = body.email.strip().lower()
    if email:
        if not ADDRESS.fullmatch(email):
            raise HTTPException(422, "Adresse email invalide")
        platform = request.app.state.settings.platform_domain
        if f".{_domain(email)}".endswith(f".{platform}"):
            raise HTTPException(422, "Indiquez l'adresse de votre organisation, pas celle de Soon Sign")
    tenant = await lock_tenant(session, tenant)
    tenant.org_email = email or None
    tenant.mail_from_staff = bool(email) and body.staff
    if tenant.mail_domain_id and (not email or _domain(email) != tenant.mail_domain):
        background.add_task(_forget, mailer, tenant.mail_domain_id)
        tenant.mail_domain = tenant.mail_domain_id = None
        tenant.mail_verified = False
    await session.flush()
    records = []
    if tenant.mail_domain_id and not tenant.mail_verified:
        try:
            records = await refresh(tenant, mailer)
        except httpx.HTTPError:
            log.exception("Lecture du domaine %s impossible", tenant.mail_domain)
    return _state(tenant, mailer, records)


async def _forget(mailer: Mailer, domain_id: str) -> None:
    try:
        await mailer.domain_delete(domain_id)
    except httpx.HTTPError:
        log.exception("Suppression du domaine %s impossible chez le fournisseur d'emails", domain_id)


@router.post("/domain")
async def activate(tenant: Tenant = Depends(current_tenant), _: User = Depends(require_admin),
                   session: AsyncSession = TENANT_DB, mailer: Mailer = Depends(get_mailer)) -> dict:
    """First call: gives the DNS records to add. Next calls: checks them."""
    _allowed(tenant)
    tenant = await lock_tenant(session, tenant)
    if not tenant.org_email:
        raise HTTPException(409, "Enregistrez d'abord l'email de votre organisation")
    domain = _domain(tenant.org_email)
    if PUBLIC.fullmatch(domain):
        raise HTTPException(422, "Cette adresse peut recevoir les réponses, mais pas envoyer")
    try:
        if tenant.mail_domain_id:
            records = await refresh(tenant, mailer, verify=True)
        else:
            tenant.mail_domain = domain
            try:
                await session.flush()  # claimed before the provider knows it
            except IntegrityError:
                raise HTTPException(409, "Ce domaine est déjà utilisé par une autre organisation. Contactez Soon Sign.")
            tenant.mail_domain_id, records = await mailer.domain_create(domain)
    except httpx.HTTPError:
        log.exception("Activation du domaine %s impossible", domain)
        raise HTTPException(502, "Activation impossible pour le moment. Vos emails continuent de partir normalement. Réessayez plus tard.")
    await session.flush()
    return _state(tenant, mailer, records)
