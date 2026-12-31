import logging
import re
from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, usage
from app.config import Settings
from app.mailer import Mailer, get_mailer, render
from app.models import Tenant, User
from app.security import (COOKIE, current_user, hash_password, hash_token, issue_session, new_link_token,
                          require_admin, verify_password)
from app.sms import phone_states
from app.tenancy import current_tenant, TENANT_DB

router = APIRouter()
log = logging.getLogger(__name__)

# Verified when the user is missing so a wrong email costs as much as a wrong password.
_DUMMY_HASH = hash_password("soon-sign-dummy-password")


class Login(BaseModel):
    email: str
    password: str


class Invite(BaseModel):
    email: str = Field(max_length=254)
    full_name: str = Field(max_length=200)
    role: Literal["admin", "member"]


class SetPassword(BaseModel):
    token: str
    password: str


class Forgot(BaseModel):
    email: str


def _norm(email: str) -> str:
    return email.strip().lower()


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def valid_email(email: str) -> bool:
    """Shared syntax check (fullmatch: no trailing newline sneaks through)."""
    return _EMAIL.fullmatch(email.strip()) is not None


def check_invitee(email: str, full_name: str) -> None:
    if not valid_email(email):
        raise HTTPException(422, f"Adresse email invalide : {email}")
    if not 1 <= len(full_name.strip()) <= 200:
        raise HTTPException(422, "Le nom complet est obligatoire (200 caractères maximum)")


def _link(settings: Settings, tenant: Tenant, path: str, token: str) -> str:
    if settings.link_origin:
        origin = settings.link_origin.format(slug=tenant.slug)
    elif tenant.custom_domain_ok and tenant.pro:
        origin = f"https://{tenant.custom_domain}"
    else:
        origin = f"https://{tenant.slug}.{settings.platform_domain}"
    return f"{origin}/{path}/{token}"


async def _send_quietly(mailer: Mailer, to: str, subject: str, html: str, tenant: Tenant,
                        attachments: list[tuple[str, bytes]] = [], author: str = "") -> None:  # noqa: B006 (never mutated)
    try:
        await mailer.send(to, subject, html, tenant, attachments, author)
    except Exception:
        log.exception("Échec d'envoi de l'email à %s", to)
        return
    await usage.count(tenant.id, "email")


# to, subject, html[, attachments[, author]]
Mail = (tuple[str, str, str] | tuple[str, str, str, list[tuple[str, bytes]]]
        | tuple[str, str, str, list[tuple[str, bytes]], str])


def author_of(user: User) -> str:
    """A colleague who left no longer sends nor receives replies: the organisation does."""
    return "" if user.disabled_at else user.email


class _Collect(Mailer):
    """Keeps the emails so they are sent only once the transaction is committed."""
    def __init__(self) -> None:
        self.mails: list[Mail] = []

    async def send(self, to, subject, html, tenant, attachments=[], author=""):  # noqa: B006
        self.mails.append((to, subject, html))


async def _commit_then_mail(session: AsyncSession, background: BackgroundTasks, mailer: Mailer, tenant: Tenant,
                            mails: list[Mail]) -> None:
    # Explicit commit: a link must never be emailed for a row that could still roll back, and no row lock or
    # pooled connection is held while the provider answers (background tasks run after the response).
    await session.commit()
    for to, subject, html, *rest in mails:
        background.add_task(_send_quietly, mailer, to, subject, html, tenant, *rest)


def invitation_mail(settings: Settings, tenant: Tenant, user: User, token: str) -> Mail:
    html = render("invitation", tenant=tenant, full_name=user.full_name,
                  link=_link(settings, tenant, "invitation", token))
    return user.email, f"Invitation à rejoindre {tenant.app_name}", html


async def invite_user(session: AsyncSession, tenant: Tenant, email: str, full_name: str, role: str,
                      mailer: Mailer, settings: Settings) -> User:
    """Creates the user with a 7-day single-use link and emails it (pass a _Collect). 409 if the email is taken."""
    check_invitee(email, full_name)
    token, token_hash = new_link_token()
    user = User(tenant_id=tenant.id, email=_norm(email), full_name=full_name.strip(), role=role,
                invite_token_hash=token_hash, invite_expires_at=clock.now() + timedelta(days=7))
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "Un collaborateur utilise déjà cet email")
    await mailer.send(*invitation_mail(settings, tenant, user, token), tenant)
    return user


async def _user_by_email(session: AsyncSession, email: str) -> User | None:
    """Active users only: a disabled user can neither log in nor reset a password."""
    q = select(User).where(User.email == _norm(email), User.disabled_at.is_(None))
    return (await session.execute(q)).scalar_one_or_none()


@router.post("/api/auth/login", status_code=204)
async def login(body: Login, request: Request, response: Response,
                session: AsyncSession = TENANT_DB) -> None:
    user = await _user_by_email(session, body.email)
    ok = verify_password(body.password, user.password_hash if user and user.password_hash else _DUMMY_HASH)
    if not (ok and user and user.password_hash):
        raise HTTPException(401, "Email ou mot de passe incorrect")
    settings = request.app.state.settings
    response.set_cookie(COOKIE, issue_session(user, settings), max_age=settings.session_hours * 3600,
                        httponly=True, secure=True, samesite="lax", path="/")


@router.post("/api/auth/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, httponly=True, secure=True, samesite="lax", path="/")


@router.get("/api/auth/me")
async def me(request: Request, user: User = Depends(current_user), tenant: Tenant = Depends(current_tenant)) -> dict:
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role,
            **phone_states(request, tenant)}


@router.post("/api/auth/set-password", status_code=204)
async def set_password(body: SetPassword, session: AsyncSession = TENANT_DB) -> None:
    if len(body.password) < 10:
        raise HTTPException(400, "Le mot de passe doit contenir au moins 10 caractères")
    user = (await session.execute(select(User).where(User.invite_token_hash == hash_token(body.token),
                                                     User.disabled_at.is_(None)))).scalar_one_or_none()
    if user is None or user.invite_expires_at is None or user.invite_expires_at <= clock.now():
        raise HTTPException(400, "Lien expiré")
    user.password_hash = hash_password(body.password)
    user.invite_token_hash = user.invite_expires_at = None  # single use
    await session.flush()


@router.post("/api/auth/forgot", status_code=204)
async def forgot(body: Forgot, request: Request, background: BackgroundTasks, tenant: Tenant = Depends(current_tenant),
                 session: AsyncSession = TENANT_DB, mailer: Mailer = Depends(get_mailer)) -> None:
    user = await _user_by_email(session, body.email)
    if user is None:
        return
    token, user.invite_token_hash = new_link_token()
    user.invite_expires_at = clock.now() + timedelta(hours=1)
    await session.flush()
    html = render("reinitialisation", tenant=tenant, full_name=user.full_name,
                  link=_link(request.app.state.settings, tenant, "reinitialiser", token))
    # Sent after the response (and after TENANT_DB's commit) so neither latency nor a provider error reveals that
    # the account exists, and no row lock or connection is held during the provider call.
    background.add_task(_send_quietly, mailer, user.email,
                        f"Réinitialisation de votre mot de passe {tenant.app_name}", html, tenant)


@router.get("/api/team")
async def team(_: User = Depends(require_admin), session: AsyncSession = TENANT_DB) -> list[dict]:
    users = (await session.execute(select(User).order_by(User.created_at, User.email))).scalars()
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": u.role,
             "invited": u.password_hash is None and u.disabled_at is None,
             "status": "disabled" if u.disabled_at else "invited" if u.password_hash is None else "active"}
            for u in users]


@router.get("/api/colleagues")
async def colleagues(user: User = Depends(current_user), session: AsyncSession = TENANT_DB) -> list[dict]:
    """Active colleagues anyone may put on a document as watchers (names only)."""
    q = (select(User.id, User.full_name).where(User.disabled_at.is_(None), User.password_hash.is_not(None),
                                              User.id != user.id).order_by(User.full_name))
    return [{"id": str(uid), "full_name": name} for uid, name in await session.execute(q)]


@router.post("/api/team/invite", status_code=201)
async def invite(body: Invite, request: Request, background: BackgroundTasks, _: User = Depends(require_admin),
                 tenant: Tenant = Depends(current_tenant), session: AsyncSession = TENANT_DB,
                 mailer: Mailer = Depends(get_mailer)) -> dict:
    collect = _Collect()
    user = await invite_user(session, tenant, body.email, body.full_name, body.role, collect,
                             request.app.state.settings)
    await _commit_then_mail(session, background, mailer, tenant, collect.mails)
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role,
            "invited": True, "status": "invited"}


@router.delete("/api/team/{user_id}", status_code=204)
async def remove(user_id: UUID, admin: User = Depends(require_admin),
                 session: AsyncSession = TENANT_DB) -> None:
    # Never deleted: the row stays for the evidence (documents.created_by, events). The self guard also protects the
    # last active admin, since the caller is always an active admin.
    if user_id == admin.id:
        raise HTTPException(409, "Vous ne pouvez pas supprimer votre propre compte")
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise HTTPException(404, "Collaborateur introuvable")
    if user.disabled_at is None:
        user.disabled_at = clock.now()
        user.password_hash = user.invite_token_hash = user.invite_expires_at = None
    await session.flush()
