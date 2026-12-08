from datetime import timedelta
from typing import Literal
from uuid import UUID

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.config import Settings
from app.mailer import Mailer, get_mailer, render
from app.models import Tenant, User
from app.security import (COOKIE, current_user, hash_password, hash_token, issue_session, new_link_token,
                          require_admin, verify_password)
from app.tenancy import current_tenant, tenant_db

router = APIRouter()
log = logging.getLogger(__name__)

# Verified when the user is missing so a wrong email costs as much as a wrong password.
_DUMMY_HASH = hash_password("soon-sign-dummy-password")


class Login(BaseModel):
    email: str
    password: str


class Invite(BaseModel):
    email: str
    full_name: str
    role: Literal["admin", "member"]


class SetPassword(BaseModel):
    token: str
    password: str


class Forgot(BaseModel):
    email: str


def _norm(email: str) -> str:
    return email.strip().lower()


def _link(settings: Settings, tenant: Tenant, path: str, token: str) -> str:
    return f"https://{tenant.slug}.{settings.platform_domain}/{path}/{token}"


async def _send_quietly(mailer: Mailer, to: str, subject: str, html: str, tenant: Tenant,
                        attachments: list[tuple[str, bytes]] = []) -> None:  # noqa: B006 (never mutated)
    try:
        await mailer.send(to, subject, html, tenant, attachments)
    except Exception:
        log.exception("Échec d'envoi de l'email à %s", to)


async def invite_user(session: AsyncSession, tenant: Tenant, email: str, full_name: str, role: str,
                      mailer: Mailer, settings: Settings) -> User:
    """Creates the user with a 7-day single-use link and emails it. 409 if the email is taken."""
    token, token_hash = new_link_token()
    user = User(tenant_id=tenant.id, email=_norm(email), full_name=full_name.strip(), role=role,
                invite_token_hash=token_hash, invite_expires_at=clock.now() + timedelta(days=7))
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(409, "Un collaborateur utilise déjà cet email")
    html = render("invitation", tenant=tenant, full_name=user.full_name,
                  link=_link(settings, tenant, "invitation", token))
    await mailer.send(user.email, f"Invitation à rejoindre {tenant.app_name}", html, tenant)
    return user


async def _user_by_email(session: AsyncSession, email: str) -> User | None:
    return (await session.execute(select(User).where(User.email == _norm(email)))).scalar_one_or_none()


@router.post("/api/auth/login", status_code=204)
async def login(body: Login, request: Request, response: Response,
                session: AsyncSession = Depends(tenant_db)) -> None:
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
async def me(user: User = Depends(current_user)) -> dict:
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role}


@router.post("/api/auth/set-password", status_code=204)
async def set_password(body: SetPassword, session: AsyncSession = Depends(tenant_db)) -> None:
    if len(body.password) < 10:
        raise HTTPException(400, "Le mot de passe doit contenir au moins 10 caractères")
    user = (await session.execute(select(User).where(User.invite_token_hash == hash_token(body.token)))
            ).scalar_one_or_none()
    if user is None or user.invite_expires_at is None or user.invite_expires_at <= clock.now():
        raise HTTPException(400, "Lien expiré")
    user.password_hash = hash_password(body.password)
    user.invite_token_hash = user.invite_expires_at = None  # single use
    await session.flush()


@router.post("/api/auth/forgot", status_code=204)
async def forgot(body: Forgot, request: Request, background: BackgroundTasks, tenant: Tenant = Depends(current_tenant),
                 session: AsyncSession = Depends(tenant_db), mailer: Mailer = Depends(get_mailer)) -> None:
    user = await _user_by_email(session, body.email)
    if user is None:
        return
    token, user.invite_token_hash = new_link_token()
    user.invite_expires_at = clock.now() + timedelta(hours=1)
    await session.flush()
    html = render("reinitialisation", tenant=tenant, full_name=user.full_name,
                  link=_link(request.app.state.settings, tenant, "reinitialiser", token))
    # Sent after the response so neither latency nor a provider error reveals that the account exists.
    background.add_task(_send_quietly, mailer, user.email,
                        f"Réinitialisation de votre mot de passe {tenant.app_name}", html, tenant)


@router.get("/api/team")
async def team(_: User = Depends(require_admin), session: AsyncSession = Depends(tenant_db)) -> list[dict]:
    users = (await session.execute(select(User).order_by(User.created_at, User.email))).scalars()
    return [{"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": u.role,
             "invited": u.password_hash is None} for u in users]


@router.post("/api/team/invite", status_code=201)
async def invite(body: Invite, request: Request, _: User = Depends(require_admin),
                 tenant: Tenant = Depends(current_tenant), session: AsyncSession = Depends(tenant_db),
                 mailer: Mailer = Depends(get_mailer)) -> dict:
    user = await invite_user(session, tenant, body.email, body.full_name, body.role, mailer,
                             request.app.state.settings)
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": user.role,
            "invited": True}


@router.delete("/api/team/{user_id}", status_code=204)
async def remove(user_id: UUID, admin: User = Depends(require_admin),
                 session: AsyncSession = Depends(tenant_db)) -> None:
    if user_id == admin.id:
        raise HTTPException(409, "Vous ne pouvez pas supprimer votre propre compte")
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Collaborateur introuvable")
    await session.delete(user)
    try:
        await session.flush()
    except IntegrityError:  # still referenced (documents created by this user)
        raise HTTPException(409, "Ce collaborateur est lié à des documents et ne peut pas être supprimé")
