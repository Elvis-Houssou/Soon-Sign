"""Free trial opened from the home page: a real space, whose activation link is emailed. Served on the site's host only."""
import re
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.mailer import Mailer, get_mailer, render
from app.models import Tenant, User
from app.routers.auth import _commit_then_mail, _link, _norm, check_invitee, invitation_mail
from app.routers.console import CONSOLE_DB, free_slug, open_space
from app.security import new_link_token
from app.services.verify import valid_phone

router = APIRouter()

PER_IP, PER_DAY = 5, 100  # spaces opened in 24 hours
# These names go into an email sent to an address nobody has confirmed: no link, no line break.
_NOT_A_NAME = re.compile(r"[\x00-\x1f<>]|https?:|www\.", re.I)


def _site_host(request: Request) -> None:
    host = request.headers.get("host", "").rsplit(":", 1)[0].lower()
    domain = request.app.state.settings.platform_domain
    if host not in {domain, f"www.{domain}", "localhost"}:
        raise HTTPException(404, "Not Found")


class TrialIn(BaseModel):
    company: str = Field(max_length=100)
    full_name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    phone: str = Field(max_length=40)
    plan: Literal["starter", "business", "enterprise"] = "business"


@router.post("/api/trial", status_code=202, dependencies=[Depends(_site_host)])
async def start_trial(body: TrialIn, request: Request, background: BackgroundTasks, session: AsyncSession = CONSOLE_DB,
                      mailer: Mailer = Depends(get_mailer)) -> dict:
    """Same answer whether or not the email already has a space: the page never tells who is a client."""
    company = body.company.strip()
    if not company:
        raise HTTPException(422, "Indiquez le nom de votre entreprise")
    if _NOT_A_NAME.search(company) or _NOT_A_NAME.search(body.full_name):
        raise HTTPException(422, "Le nom ne peut pas contenir de lien")
    check_invitee(body.email, body.full_name)
    if not valid_phone(body.phone):
        raise HTTPException(422, f"Numéro de téléphone invalide : {body.phone}")
    settings, email = request.app.state.settings, _norm(body.email)
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtext('trial'))"))  # one at a time: limits and address hold

    known = (await session.execute(select(User, Tenant).join(Tenant, Tenant.id == User.tenant_id).where(
        User.email == email, User.role == "admin", User.disabled_at.is_(None), Tenant.status != "suspended")
        .order_by(User.created_at.desc()).limit(1))).first()
    if known:
        user, tenant = known
        if user.password_hash:
            html = render("already_client", tenant=tenant, full_name=user.full_name,
                          link=_link(settings, tenant, "connexion", "").rstrip("/"))
            mail = (user.email, f"Vous avez déjà un espace {tenant.app_name}", html)
        else:  # never activated: a fresh link
            token, user.invite_token_hash = new_link_token()
            user.invite_expires_at = clock.now() + timedelta(days=7)
            await session.flush()
            mail = invitation_mail(settings, tenant, user, token)
        await _commit_then_mail(session, background, mailer, tenant, [mail])
        return {"email": email}

    ip = request.client.host if request.client else None
    since = (select(func.count()).select_from(Tenant)
             .where(Tenant.signup_ip.is_not(None), Tenant.created_at > clock.now() - timedelta(days=1)))
    if (await session.scalar(since) >= PER_DAY
            or await session.scalar(since.where(Tenant.signup_ip == ip)) >= PER_IP):
        raise HTTPException(429, "Trop de demandes pour le moment. Réessayez demain ou écrivez-nous.")
    tenant = Tenant(slug=await free_slug(session, company), name=company, app_name=f"{company} Sign", color="#1B2FB3",
                    plan=body.plan, contact_phone=body.phone.strip(), signup_ip=ip)
    mails = await open_space(session, tenant, body.email, body.full_name, settings, trial=True)
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"email": email}
