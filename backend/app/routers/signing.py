from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import any_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.mailer import Mailer, get_mailer, render
from app.models import Document, Event, Signer, Tenant, User
from app.routers.documents import Mail, _audit, _commit_then_mail, _invite
from app.security import hash_token
from app.services import signing
from app.services.certificate import mask_email
from app.storage import Storage, get_storage
from app.tenancy import current_tenant, tenant_db

# Public routes: the signer is identified by the link token alone, inside the tenant of the Host.
router = APIRouter(prefix="/api/sign/{token}")

DEAD = {"cancelled": "Ce document a été annulé", "expired": "Ce document a expiré",
        "refused": "Ce document a été refusé", "completed": "Ce document a déjà été signé par tous les signataires"}


async def _target(token: str, session: AsyncSession = Depends(tenant_db)) -> tuple[Signer, Document]:
    q = (select(Signer, Document).join(Document, Document.id == Signer.document_id)
         .where(Signer.token_hash == hash_token(token), Document.deleted_at.is_(None)))
    row = (await session.execute(q)).one_or_none()
    if row is None or row[0].role != "signer":  # RLS already hides other tenants' signers
        raise HTTPException(404, "Lien invalide")
    signer, doc = row
    if signer.status == "signed":
        raise HTTPException(410, "Vous avez déjà signé ce document")
    if doc.status in DEAD:
        raise HTTPException(410, DEAD[doc.status])
    if doc.expires_at is not None and doc.expires_at < clock.now():  # before the expiry job flips the status
        raise HTTPException(410, DEAD["expired"])
    if signer.status == "pending":
        raise HTTPException(409, "Ce n'est pas encore votre tour de signer. Vous recevrez un email.")
    return signer, doc


@router.get("")
async def details(request: Request, target: tuple[Signer, Document] = Depends(_target),
                  tenant: Tenant = Depends(current_tenant), session: AsyncSession = Depends(tenant_db)) -> dict:
    signer, doc = target
    # conditional update: concurrent first opens record a single 'opened' event
    opened = (await session.execute(update(Signer).where(Signer.id == signer.id, Signer.status == "notified")
                                    .values(status="opened").returning(Signer.id))).first()
    if opened:
        session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="opened",
                          **_audit(request)))
    version = await signing.latest_version(session, doc.id)
    sender = await session.get(User, doc.created_by)
    await session.flush()
    return {
        "document": {"title": doc.title, "ref": doc.ref, "page_count": version.page_count,
                     "expires_at": doc.expires_at, "signature_level": doc.signature_level},
        "signer": {"full_name": signer.full_name, "email_masked": mask_email(signer.email)},
        "sender": {"full_name": sender.full_name},
        # logo_url stays None until branding/logos (Task 12), as in /api/tenant.
        "tenant": {"app_name": tenant.app_name, "color": tenant.color, "mono": tenant.mono, "logo_url": None},
    }


@router.get("/pdf")
async def pdf(target: tuple[Signer, Document] = Depends(_target), session: AsyncSession = Depends(tenant_db),
              storage: Storage = Depends(get_storage)) -> Response:
    _, doc = target
    version = await signing.latest_version(session, doc.id)
    data = await run_in_threadpool(storage.get, version.storage_key)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{doc.ref}.pdf"'})


class ViewedIn(BaseModel):
    page: int


@router.post("/viewed", status_code=204)
async def viewed(body: ViewedIn, request: Request, target: tuple[Signer, Document] = Depends(_target),
                 session: AsyncSession = Depends(tenant_db)) -> None:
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
async def otp(request: Request, background: BackgroundTasks, target: tuple[Signer, Document] = Depends(_target),
              tenant: Tenant = Depends(current_tenant), session: AsyncSession = Depends(tenant_db),
              mailer: Mailer = Depends(get_mailer)) -> None:
    signer, doc = target
    settings = request.app.state.settings
    audit = _audit(request)
    code = await signing.request_otp(session, signer, settings, audit["ip"], audit["user_agent"])
    html = render("otp", tenant=tenant, code=code, full_name=signer.full_name, title=doc.title,
                  minutes=settings.otp_ttl_minutes)
    await _commit_then_mail(session, background, mailer, tenant,
                            [(signer.email, f"{tenant.app_name} : votre code de signature", html)])


@router.post("/sign")
async def sign(body: signing.SignIn, request: Request, background: BackgroundTasks,
               target: tuple[Signer, Document] = Depends(_target), tenant: Tenant = Depends(current_tenant),
               session: AsyncSession = Depends(tenant_db), storage: Storage = Depends(get_storage),
               mailer: Mailer = Depends(get_mailer)) -> dict:
    signer, _ = target
    audit = _audit(request)
    doc = await signing.sign(session, signer, body, audit["ip"], audit["user_agent"], storage=storage,
                             settings=request.app.state.settings)
    sender = await session.get(User, doc.created_by)
    name = body.full_name.strip()
    mails: list[Mail] = []
    if doc.status != "completed":  # on completion the sender gets the final copies instead
        mails.append((sender.email, f"{name} a signé « {doc.title} »",
                      render("signed_notice", tenant=tenant, sender=sender.full_name, full_name=name,
                             title=doc.title, ref=doc.ref)))
    nxt = await signing.notify_next(session, doc)
    if nxt is not None:
        mails.append(_invite(request, tenant, sender, doc, nxt))
    if doc.status == "completed":
        files = await signing.final_copies(session, doc, storage)
        everyone = (await session.execute(select(Signer).where(Signer.document_id == doc.id)
                                          .order_by(Signer.position))).scalars()
        recipients = {s.email.lower(): s.full_name for s in everyone}  # signers and cc
        recipients.setdefault(sender.email.lower(), sender.full_name)
        mails += [(email, f"« {doc.title} » est signé par tous",
                   render("completed", tenant=tenant, full_name=full_name, title=doc.title, ref=doc.ref), files)
                  for email, full_name in recipients.items()]
    await session.flush()
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"status": signer.status, "document_status": doc.status}


class RefuseIn(BaseModel):
    reason: str


@router.post("/refuse")
async def refuse(body: RefuseIn, request: Request, background: BackgroundTasks,
                 target: tuple[Signer, Document] = Depends(_target), tenant: Tenant = Depends(current_tenant),
                 session: AsyncSession = Depends(tenant_db), mailer: Mailer = Depends(get_mailer)) -> dict:
    signer, _ = target
    audit = _audit(request)
    doc = await signing.refuse(session, signer, body.reason, audit["ip"], audit["user_agent"])
    sender = await session.get(User, doc.created_by)
    html = render("refused_notice", tenant=tenant, sender=sender.full_name, full_name=signer.full_name,
                  title=doc.title, ref=doc.ref, reason=signer.refuse_reason)
    await _commit_then_mail(session, background, mailer, tenant,
                            [(sender.email, f"{signer.full_name} a refusé de signer « {doc.title} »", html)])
    return {"status": signer.status, "document_status": doc.status}
