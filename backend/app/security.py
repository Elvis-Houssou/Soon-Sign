import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.config import Settings
from app.models import Tenant, User
from app.tenancy import current_tenant, TENANT_DB

COOKIE = "ss_session"
_hasher = PasswordHasher()


def hash_password(pw: str) -> str:
    return _hasher.hash(pw)


def verify_password(pw: str, h: str) -> bool:
    try:
        return _hasher.verify(h, pw)
    except (VerificationError, InvalidHashError):
        return False


def issue_session(user: User, settings: Settings) -> str:
    exp = clock.now() + timedelta(hours=settings.session_hours)
    return jwt.encode({"typ": "session", "sub": str(user.id), "tid": str(user.tenant_id), "exp": int(exp.timestamp())},
                      settings.jwt_secret, algorithm="HS256")


def new_link_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def signer_link_token(signer_id: UUID, settings: Settings) -> str:
    """Deterministic signing-link token: any later email (next turn, reminder) re-derives the same link."""
    mac = hmac.new(settings.jwt_secret.encode(), b"signer-link:" + signer_id.bytes, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def current_user(request: Request, tenant: Tenant = Depends(current_tenant),
                       session: AsyncSession = TENANT_DB) -> User:
    unauthorized = HTTPException(401, "Session expirée, veuillez vous reconnecter")
    try:
        # exp is checked against clock.now() below, not the wall clock, so tests can freeze time.
        claims = jwt.decode(request.cookies.get(COOKIE, ""), request.app.state.settings.jwt_secret,
                            algorithms=["HS256"], options={"verify_exp": False, "require": ["typ", "sub", "tid", "exp"]})
        user_id = UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise unauthorized
    if claims["typ"] != "session" or claims["tid"] != str(tenant.id) or claims["exp"] <= clock.now().timestamp():
        raise unauthorized
    user = await session.get(User, user_id)
    if user is None or user.disabled_at is not None:
        raise unauthorized
    return user


async def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Réservé aux administrateurs")
    return user
