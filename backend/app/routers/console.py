"""Soon platform console: served only on console.{platform_domain} (console.localhost in dev)."""
import re
from collections.abc import AsyncIterator
import unicodedata
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import billing, clock, db
from app.config import Settings
from app.frdates import ABIDJAN, abidjan
from app.mailer import Mailer, get_mailer
from app.models import Document, Event, Payment, PlatformAdmin, Tenant, User
from app.routers.auth import (_DUMMY_HASH, Login, Mail, _Collect, _commit_then_mail, _norm, check_invitee, invitation_mail,
                              invite_user)
from app.routers.branding import check_color
from app.security import new_link_token, verify_password
from app.tenancy import RESERVED_SLUGS


def _console_host(request: Request) -> None:
    host = request.headers.get("host", "").rsplit(":", 1)[0].lower()
    if host not in {f"console.{request.app.state.settings.platform_domain}", "console.localhost"}:
        raise HTTPException(404, "Not Found")


router = APIRouter(prefix="/api/console", dependencies=[Depends(_console_host)])

COOKIE = "ss_console"
SLUG = re.compile(r"[a-z0-9](-?[a-z0-9])*")  # always fullmatch
Plan = Literal["starter", "business", "enterprise"]


async def console_db() -> AsyncIterator[AsyncSession]:
    async for s in db.console_session():
        yield s


CONSOLE_DB = Depends(console_db, scope="function")  # commits before the response, like tenancy.TENANT_DB


async def current_admin(request: Request, session: AsyncSession = CONSOLE_DB) -> PlatformAdmin:
    unauthorized = HTTPException(401, "Session expirée, veuillez vous reconnecter")
    try:
        claims = jwt.decode(request.cookies.get(COOKIE, ""), request.app.state.settings.jwt_secret,
                            algorithms=["HS256"], options={"verify_exp": False, "require": ["typ", "role", "sub", "exp"]})
        admin_id = UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise unauthorized
    if claims["typ"] != "console" or claims["role"] != "platform" or claims["exp"] <= clock.now().timestamp():
        raise unauthorized
    admin = await session.get(PlatformAdmin, admin_id)
    if admin is None:
        raise unauthorized
    return admin


class TenantIn(BaseModel):
    name: str = Field(max_length=200)
    slug: str
    app_name: str | None = Field(None, max_length=200)
    color: str
    plan: Plan
    admin_email: str = Field(max_length=254)
    admin_name: str = Field(max_length=200)
    trial: bool = False


class ResendInvite(BaseModel):
    email: str | None = Field(None, max_length=254)


class TenantPatch(BaseModel):
    status: Literal["trial", "active", "suspended"] | None = None
    plan: Plan | None = None
    retention_years: int | None = Field(None, ge=10, le=50)  # OHADA: commercial records kept at least 10 years
    free: bool | None = None
    monthly_price: int | None = Field(None, ge=0, le=100_000_000)  # 0: back to the price of the plan


def _mono(name: str) -> str:
    words = [w for w in re.findall(r"[^\W\d_]+", name) if len(w) > 2][:2]
    return "".join(w[0] for w in words).upper() or name[0].upper()


async def free_slug(session: AsyncSession, name: str) -> str:
    """Address of a space opened without us: 'Koné & Fils' -> kone-fils, then kone-fils-2 if taken."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name)[:25].strip("-")
    if len(base) < 3 or base in RESERVED_SLUGS:
        base = f"{base}-sign".strip("-")
    taken = set((await session.execute(select(Tenant.slug).where(Tenant.slug.startswith(base)))).scalars())
    return next(s for s in (base, *(f"{base}-{n}" for n in range(2, len(taken) + 3))) if s not in taken)


async def open_space(session: AsyncSession, tenant: Tenant, email: str, full_name: str, settings: Settings, *,
                     trial: bool) -> list[Mail]:
    """Saves the new tenant and invites its first administrator; the caller commits, then sends the emails."""
    tenant.mono = _mono(tenant.name)
    tenant.status = "trial" if trial else "active"
    tenant.trial_ends_at = clock.now() + timedelta(days=billing.TRIAL_DAYS) if trial else None
    session.add(tenant)
    try:
        await session.flush()
    except IntegrityError:  # lost a race on the unique slug
        raise HTTPException(409, "Cette adresse est déjà prise")
    collect = _Collect()
    await invite_user(session, tenant, email, full_name, "admin", collect, settings)
    return collect.mails


def _tenant(t: Tenant) -> dict:
    return {"id": str(t.id), "slug": t.slug, "name": t.name, "app_name": t.app_name, "color": t.color, "mono": t.mono,
            "plan": t.plan, "status": t.status, "retention_years": t.retention_years, "trial_ends_at": t.trial_ends_at,
            "free": t.free, "monthly_price": t.monthly_price}


@router.post("/login", status_code=204)
async def login(body: Login, request: Request, response: Response, session: AsyncSession = CONSOLE_DB) -> None:
    admin = (await session.execute(select(PlatformAdmin).where(PlatformAdmin.email == _norm(body.email)))
             ).scalar_one_or_none()
    ok = verify_password(body.password, admin.password_hash if admin else _DUMMY_HASH)
    if not (ok and admin):
        raise HTTPException(401, "Email ou mot de passe incorrect")
    settings = request.app.state.settings
    exp = clock.now() + timedelta(hours=settings.session_hours)
    token = jwt.encode({"typ": "console", "role": "platform", "sub": str(admin.id), "exp": int(exp.timestamp())},
                       settings.jwt_secret, algorithm="HS256")
    response.set_cookie(COOKIE, token, max_age=settings.session_hours * 3600,
                        httponly=True, secure=True, samesite="strict", path="/api/console")


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, httponly=True, secure=True, samesite="strict", path="/api/console")


@router.get("/tenants")
async def list_tenants(_: PlatformAdmin = Depends(current_admin), session: AsyncSession = CONSOLE_DB) -> list[dict]:
    month_start = clock.now().astimezone(ABIDJAN).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    users = select(func.count()).where(User.tenant_id == Tenant.id).scalar_subquery()
    sent = select(func.count()).where(Document.tenant_id == Tenant.id, Document.sent_at >= month_start).scalar_subquery()
    paid = select(func.max(Payment.covers_until)).where(Payment.tenant_id == Tenant.id).scalar_subquery()
    # shortcut: scans the events of each tenant; add an index on events (tenant_id, created_at) when this page slows down
    seen = select(func.max(Event.created_at)).where(Event.tenant_id == Tenant.id).scalar_subquery()
    pending = ~exists().where(User.tenant_id == Tenant.id, User.password_hash.is_not(None))
    contact = (select(User.email).where(User.tenant_id == Tenant.id, User.role == "admin", User.disabled_at.is_(None))
               .order_by(User.created_at).limit(1).scalar_subquery())
    rows = await session.execute(select(Tenant, users, sent, paid, seen, pending, contact)
                                 .order_by(Tenant.created_at, Tenant.slug))
    today = abidjan(clock.now()).date()
    return [{"id": str(t.id), "slug": t.slug, "name": t.name, "plan": t.plan, "status": t.status, "users": u,
             "sent_this_month": n, "trial_ends_at": t.trial_ends_at, "created_at": t.created_at,
             "retention_years": t.retention_years, "billing": billing.state(t, until, today), "paid_until": until,
             "price": billing.price(t), "monthly_price": t.monthly_price, "free": t.free, "last_activity": last,
             "never_activated": never, "contact_email": email, "contact_phone": t.contact_phone,
             "from_site": t.signup_ip is not None}
            for t, u, n, until, last, never, email in rows]


class PaymentIn(BaseModel):
    amount: int = Field(gt=0, le=1_000_000_000)
    method: Literal["mobile_money", "card", "transfer", "cash", "cheque"]
    reference: str = Field("", max_length=200)
    paid_on: date
    months: int = Field(1, ge=1, le=36)


def _payment(p: Payment) -> dict:
    return {"id": str(p.id), "tenant_id": str(p.tenant_id), "amount": p.amount, "method": p.method,
            "reference": p.reference, "paid_on": p.paid_on, "months": p.months, "covers_from": p.covers_from,
            "covers_until": p.covers_until}


@router.get("/payments")
async def list_payments(_: PlatformAdmin = Depends(current_admin), session: AsyncSession = CONSOLE_DB) -> list[dict]:
    """Newest first, with the client's name: the dashboard adds them up by month."""
    # shortcut: every payment at once; page it past a few thousand
    rows = await session.execute(select(Payment, Tenant.name).join(Tenant, Tenant.id == Payment.tenant_id)
                                 .order_by(Payment.paid_on.desc(), Payment.created_at.desc()))
    return [_payment(p) | {"tenant_name": name} for p, name in rows]


@router.post("/tenants/{tenant_id}/payments", status_code=201)
async def record_payment(tenant_id: UUID, body: PaymentIn, admin: PlatformAdmin = Depends(current_admin),
                         session: AsyncSession = CONSOLE_DB) -> dict:
    # locked: two payments recorded together follow each other instead of covering the same months
    tenant = await session.get(Tenant, tenant_id, with_for_update=True)
    if tenant is None:
        raise HTTPException(404, "Entreprise introuvable")
    if body.paid_on > abidjan(clock.now()).date():
        raise HTTPException(422, "La date du paiement ne peut pas être dans le futur")
    until = await session.scalar(select(func.max(Payment.covers_until)).where(Payment.tenant_id == tenant.id))
    start, end = billing.covers(tenant, until, body.paid_on, body.months)
    payment = Payment(tenant_id=tenant.id, recorded_by=admin.id, covers_from=start, covers_until=end,
                      **body.model_dump() | {"reference": body.reference.strip()})
    session.add(payment)
    if tenant.status == "trial":
        tenant.status = "active"  # a paying client; a suspended one is reopened by hand
    await session.flush()
    return _payment(payment)


@router.delete("/payments/{payment_id}", status_code=204)
async def delete_payment(payment_id: UUID, _: PlatformAdmin = Depends(current_admin),
                         session: AsyncSession = CONSOLE_DB) -> None:
    """Typing mistake. The last one only: the following ones were counted from its end."""
    payment = await session.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(404, "Paiement introuvable")
    await session.get(Tenant, payment.tenant_id, with_for_update=True)
    if await session.scalar(select(func.count()).where(Payment.tenant_id == payment.tenant_id,
                                                       Payment.covers_until > payment.covers_until)):
        raise HTTPException(409, "Supprimez d'abord les paiements enregistrés après celui-ci")
    await session.delete(payment)
    await session.flush()


@router.post("/tenants", status_code=201)
async def create_tenant(body: TenantIn, request: Request, background: BackgroundTasks,
                        _: PlatformAdmin = Depends(current_admin), session: AsyncSession = CONSOLE_DB,
                        mailer: Mailer = Depends(get_mailer)) -> dict:
    if not (3 <= len(body.slug) <= 30 and SLUG.fullmatch(body.slug)) or body.slug in RESERVED_SLUGS:
        raise HTTPException(422, "Adresse invalide : 3 à 30 caractères, minuscules, chiffres et tirets isolés")
    name = body.name.strip()
    if not name or not body.admin_name.strip() or not body.admin_email.strip():
        raise HTTPException(422, "Le nom de l'entreprise et l'administrateur sont obligatoires")
    check_invitee(body.admin_email, body.admin_name)
    if await session.scalar(select(Tenant.id).where(Tenant.slug == body.slug)):
        raise HTTPException(409, "Cette adresse est déjà prise")
    tenant = Tenant(slug=body.slug, name=name, app_name=(body.app_name or "").strip() or f"{name} Sign",
                    color=check_color(body.color), plan=body.plan)
    mails = await open_space(session, tenant, body.admin_email, body.admin_name, request.app.state.settings, trial=body.trial)
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return _tenant(tenant)


@router.patch("/tenants/{tenant_id}")
async def update_tenant(tenant_id: UUID, body: TenantPatch, _: PlatformAdmin = Depends(current_admin),
                        session: AsyncSession = CONSOLE_DB) -> dict:
    values = body.model_dump(exclude_none=True)
    if not values:
        raise HTTPException(422, "Aucune modification fournie")
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Entreprise introuvable")
    if "monthly_price" in values:
        values["monthly_price"] = values["monthly_price"] or None
    for k, v in values.items():
        setattr(tenant, k, v)
    await session.flush()
    return _tenant(tenant)


@router.post("/tenants/{tenant_id}/resend-invite")
async def resend_invite(tenant_id: UUID, body: ResendInvite, request: Request, background: BackgroundTasks,
                        _: PlatformAdmin = Depends(current_admin), session: AsyncSession = CONSOLE_DB,
                        mailer: Mailer = Depends(get_mailer)) -> dict:
    """New 7-day invitation for the tenant admin who has not set a password yet; optionally fixes a mistyped email."""
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(404, "Entreprise introuvable")
    q = (select(User).where(User.tenant_id == tenant.id, User.role == "admin", User.password_hash.is_(None),
                            User.disabled_at.is_(None)).order_by(User.created_at).limit(1).with_for_update())
    admin = (await session.execute(q)).scalar_one_or_none()
    if admin is None:
        raise HTTPException(409, "Aucun administrateur en attente d'activation pour cette entreprise")
    if body.email is not None:
        check_invitee(body.email, admin.full_name)
        admin.email = _norm(body.email)
    token, admin.invite_token_hash = new_link_token()
    admin.invite_expires_at = clock.now() + timedelta(days=7)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "Un collaborateur utilise déjà cet email")
    await _commit_then_mail(session, background, mailer, tenant,
                            [invitation_mail(request.app.state.settings, tenant, admin, token)])
    return {"id": str(admin.id), "email": admin.email}
