import logging

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import any_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.mailer import Mailer, get_mailer, render
from app.models import Document, DocumentVersion, Event, Signer, Tenant, User
from app.routers.documents import Mail, _audit, _commit_then_mail, _invite, author_of, watcher_emails
from app.security import hash_token
from app.services import signing, verify
from app.services.certificate import mask_email
from app.sms import e164, send_phone_code
from app.storage import Storage, get_storage
from app.tenancy import current_tenant, logo_url, TENANT_DB

log = logging.getLogger(__name__)

# Public routes: the signer is identified by the link token alone, inside the tenant of the Host.
router = APIRouter(prefix="/api/sign/{token}")

DEAD = {"cancelled": "Ce document a été annulé", "expired": "Ce document a expiré",
        "refused": "Ce document a été refusé", "completed": "Ce document a déjà été signé par tous les signataires"}


async def _row(token: str, session: AsyncSession) -> tuple[Signer, Document]:
    q = (select(Signer, Document).join(Document, Document.id == Signer.document_id)
         .where(Signer.token_hash == hash_token(token), Document.deleted_at.is_(None)))
    row = (await session.execute(q)).one_or_none()
    if row is None or row[0].role != "signer":  # RLS already hides other tenants' signers
        raise HTTPException(404, "Lien invalide")
    return row[0], row[1]


async def _reader(token: str, session: AsyncSession = TENANT_DB) -> tuple[Signer, Document]:
    """Reading only: also a signer who has signed (an acknowledgement of receipt is read after signing)."""
    signer, doc = await _row(token, session)
    if signer.status == "signed" and doc.status in ("sent", "completed"):
        return signer, doc
    return await _target(token, session)


async def _target(token: str, session: AsyncSession = TENANT_DB) -> tuple[Signer, Document]:
    signer, doc = await _row(token, session)
    if signer.status == "signed":
        raise HTTPException(410, "Vous avez déjà signé ce document")
    if doc.status in DEAD:
        raise HTTPException(410, DEAD[doc.status])
    if doc.expires_at is not None and doc.expires_at < clock.now():  # before the expiry job flips the status
        raise HTTPException(410, DEAD["expired"])
    if signer.status == "pending":
        raise HTTPException(409, "Ce n'est pas encore votre tour de signer. Vous recevrez un email.")
    return signer, doc


def _is_verified(request: Request, signer: Signer, doc: Document) -> bool:
    cookie = request.cookies.get(verify.cookie_name(signer.id))
    return not verify.required(doc) or verify.cookie_ok(request.app.state.settings, signer.id, cookie)


def _require_verified(request: Request, signer: Signer, doc: Document) -> None:
    # A forwarded link shows nothing of the document until its recipient proves who they are.
    if not _is_verified(request, signer, doc):
        raise HTTPException(403, "Vérifiez d'abord votre identité")


async def _verified_reader(request: Request, target: tuple[Signer, Document] = Depends(_reader)) -> tuple[Signer, Document]:
    _require_verified(request, *target)
    return target


async def _verified_target(request: Request, target: tuple[Signer, Document] = Depends(_target)) -> tuple[Signer, Document]:
    _require_verified(request, *target)
    return target


@router.get("")
async def details(request: Request, target: tuple[Signer, Document] = Depends(_reader),
                  tenant: Tenant = Depends(current_tenant), session: AsyncSession = TENANT_DB) -> dict:
    signer, doc = target
    verified = _is_verified(request, signer, doc)
    # conditional update: concurrent first opens record a single 'opened' event; not before verification
    opened = verified and (await session.execute(update(Signer).where(Signer.id == signer.id, Signer.status == "notified")
                                                 .values(status="opened").returning(Signer.id))).first()
    if opened:
        session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="opened",
                          **_audit(request)))
    version = await signing.latest_version(session, doc.id)
    sender = await session.get(User, doc.created_by)
    await session.flush()
    return {
        "document": {"title": doc.title, "ref": doc.ref, "page_count": version.page_count if verified else None,
                     "expires_at": doc.expires_at, "signature_level": doc.signature_level, "mode": doc.mode,
                     "status": doc.status},
        "signer": {"full_name": signer.full_name, "email_masked": mask_email(signer.email) if signer.email else None,
                   "status": signer.status, "channel": signer.channel},
        "verification": {"required": not verified, "checks": verify.checks(signer, doc)},
        "sender": {"full_name": sender.full_name},
        "tenant": {"app_name": tenant.app_name, "color": tenant.color, "mono": tenant.mono,
                   "logo_url": logo_url(tenant)},
    }


@router.get("/pdf")
async def pdf(target: tuple[Signer, Document] = Depends(_verified_reader), session: AsyncSession = TENANT_DB,
              storage: Storage = Depends(get_storage)) -> Response:
    _, doc = target
    if doc.status == "completed":  # the signer's own copy: the sealed version
        version = (await session.execute(select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.kind == "final"))).scalar_one()
    else:
        version = await signing.latest_version(session, doc.id)
    data = await run_in_threadpool(storage.get, version.storage_key)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{doc.ref}.pdf"'})


class ViewedIn(BaseModel):
    page: int


@router.post("/viewed", status_code=204)
async def viewed(body: ViewedIn, request: Request, target: tuple[Signer, Document] = Depends(_verified_target),
                 session: AsyncSession = TENANT_DB) -> None:
    signer, doc = target
    if not 1 <= body.page <= (await signing.latest_version(session, doc.id)).page_count:
        raise HTTPException(422, "Cette page n'existe pas")
    # appended in SQL, only if absent, so concurrent calls never duplicate a page
    added = await session.execute(update(Signer).where(Signer.id == signer.id, ~(any_(Signer.pages_viewed) == body.page))
                          .values(pages_viewed=func.array_append(Signer.pages_viewed, body.page))
                          .execution_options(synchronize_session=False))
    if added.rowcount:  # first view of this page only: re-posts never grow the immutable log
        session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="page_viewed",
                          data={"page": body.page}, **_audit(request)))
    await session.flush()


@router.post("/otp", status_code=204)
async def otp(request: Request, background: BackgroundTasks, target: tuple[Signer, Document] = Depends(_reader),
              tenant: Tenant = Depends(current_tenant), session: AsyncSession = TENANT_DB,
              mailer: Mailer = Depends(get_mailer)) -> None:
    signer, doc = target
    settings = request.app.state.settings
    methods = verify.methods_for(signer, doc)
    if methods == ["phone_match"]:
        raise HTTPException(400, "Ce document ne nécessite pas de code")
    audit = _audit(request)
    code = await signing.request_otp(session, signer, settings, audit["ip"], audit["user_agent"])
    mails: list[Mail] = []
    if "email_code" in methods:
        html = render("otp", tenant=tenant, code=code[:6], full_name=signer.full_name, title=doc.title,
                      minutes=settings.otp_ttl_minutes)
        mails.append((signer.email, f"{tenant.app_name} : votre code pour ouvrir le document", html))
    await _commit_then_mail(session, background, mailer, tenant, mails)  # not emailed if the phone fails below
    if methods[-1] in ("sms_code", "whatsapp_code"):
        to, name = e164(signer.phone) or "", "SMS" if doc.phone_via == "sms" else "message WhatsApp"
        # committed above, so counted even if the provider fails: a message costs money
        try:
            await send_phone_code(request, tenant, doc.phone_via, to, code[-6:], settings.otp_ttl_minutes)
        except httpx.HTTPError:
            log.exception("%s non envoyé au %s", name, verify.mask_phone(to))
            raise HTTPException(502, f"Le {name} n'a pas pu partir. Réessayez dans une minute, "
                                     "ou vérifiez votre numéro avec l'expéditeur.")


class VerifyIn(BaseModel):
    code: str | None = Field(None, max_length=12)
    phone: str | None = Field(None, max_length=40)


@router.post("/verify", status_code=204)
async def verify_identity(body: VerifyIn, request: Request, target: tuple[Signer, Document] = Depends(_reader),
                          session: AsyncSession = TENANT_DB) -> Response:
    signer, doc = target
    settings = request.app.state.settings
    if not verify.required(doc):
        raise HTTPException(400, "Ce document ne nécessite pas de vérification")
    methods = verify.methods_for(signer, doc)
    if "phone_match" in methods:  # first: a right code is spent at once
        await signing.check_phone(session, signer, doc, body.phone)
    if methods != ["phone_match"]:
        await signing.check_code(session, signer, body.code, settings)
    now = clock.now()  # the same for both checks: the certificate groups them by it
    session.add_all(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="identity_verified",
                          created_at=now, data=check, **_audit(request)) for check in verify.checks(signer, doc))
    await session.flush()
    response = Response(status_code=204)
    response.set_cookie(verify.cookie_name(signer.id), verify.issue_cookie(settings, signer.id),
                        max_age=verify.COOKIE_HOURS * 3600, httponly=True, secure=True, samesite="lax", path="/api/sign")
    return response


@router.post("/sign")
async def sign(body: signing.SignIn, request: Request, background: BackgroundTasks,
               target: tuple[Signer, Document] = Depends(_verified_target), tenant: Tenant = Depends(current_tenant),
               session: AsyncSession = TENANT_DB, storage: Storage = Depends(get_storage),
               mailer: Mailer = Depends(get_mailer)) -> dict:
    signer, _ = target
    audit = _audit(request)
    doc = await signing.sign(session, signer, body, audit["ip"], audit["user_agent"], storage=storage,
                             settings=request.app.state.settings)
    sender = await session.get(User, doc.created_by)
    name = body.full_name.strip()
    mails: list[Mail] = []
    watchers = await watcher_emails(session, doc.id)
    if doc.status != "completed":  # on completion the sender and watchers get the final copies instead
        mails += [(email, f"{name} a signé « {doc.title} »",
                   render("signed_notice", tenant=tenant, sender=who, full_name=name, title=doc.title, ref=doc.ref))
                  for email, who in [(sender.email, sender.full_name), *watchers]]
    nxt = await signing.notify_next(session, doc)
    if nxt is not None and (mail := _invite(request.app.state.settings, tenant, sender, doc, nxt)):
        mails.append(mail)
    if doc.status == "completed":
        files = await signing.final_copies(session, doc, storage)
        everyone = (await session.execute(select(Signer).where(Signer.document_id == doc.id)
                                          .order_by(Signer.position))).scalars()
        recipients = {s.email.lower(): s.full_name for s in everyone if s.email}  # signers and cc; link signers may have none
        recipients.setdefault(sender.email.lower(), sender.full_name)
        for email, who in watchers:
            recipients.setdefault(email.lower(), who)
        mails += [(email, f"« {doc.title} » est signé par tous",
                   render("completed", tenant=tenant, full_name=full_name, title=doc.title, ref=doc.ref), files, author_of(sender))
                  for email, full_name in recipients.items()]
    await session.flush()
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"status": signer.status, "document_status": doc.status}


class RefuseIn(BaseModel):
    reason: str


@router.post("/refuse")
async def refuse(body: RefuseIn, request: Request, background: BackgroundTasks,
                 target: tuple[Signer, Document] = Depends(_verified_target), tenant: Tenant = Depends(current_tenant),
                 session: AsyncSession = TENANT_DB, mailer: Mailer = Depends(get_mailer)) -> dict:
    signer, _ = target
    audit = _audit(request)
    doc = await signing.refuse(session, signer, body.reason, audit["ip"], audit["user_agent"])
    sender = await session.get(User, doc.created_by)
    html = render("refused_notice", tenant=tenant, sender=sender.full_name, full_name=signer.full_name,
                  title=doc.title, ref=doc.ref, reason=signer.refuse_reason)
    await _commit_then_mail(session, background, mailer, tenant,
                            [(sender.email, f"{signer.full_name} a refusé de signer « {doc.title} »", html)])
    return {"status": signer.status, "document_status": doc.status}
