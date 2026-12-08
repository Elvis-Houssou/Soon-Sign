import ipaddress
import re
from datetime import UTC, date, datetime, time
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.mailer import Mailer, get_mailer, render
from app.models import Document, DocumentVersion, Event, Folder, Signer, Tenant, User
from app.refs import next_ref
from app.routers.auth import _link, _send_quietly
from app.security import current_user, hash_token, signer_link_token
from app.services import convert
from app.storage import Storage, get_storage, version_key
from app.tenancy import current_tenant, tenant_db

router = APIRouter()


MAX_FILES = 50


def _convert(uploads: list[tuple[str, bytes]]) -> tuple[bytes, int]:
    pdf = convert.to_pdf(uploads)
    return pdf, convert.page_count(pdf)


@router.post("/api/documents", status_code=201)
async def create_document(
    request: Request,
    title: Annotated[str, Form(min_length=1, max_length=300)],
    folder_id: Annotated[UUID | None, Form()] = None,
    files: Annotated[list[UploadFile], File()] = [],
    user: User = Depends(current_user),
    session: AsyncSession = Depends(tenant_db),
    storage: Storage = Depends(get_storage),
) -> dict:
    title = title.strip()
    if not title:
        raise HTTPException(422, "Le titre est obligatoire.")
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"Trop de fichiers ({MAX_FILES} maximum)")
    max_mb = request.app.state.settings.max_upload_mb
    uploads = []
    for f in files:
        data = await f.read(max_mb * 1024 * 1024 + 1)  # bounded read: the body is already spooled to disk
        if len(data) > max_mb * 1024 * 1024:
            raise HTTPException(413, f"Fichier trop volumineux ({max_mb} Mo maximum)")
        uploads.append((f.filename or "", data))
    kinds = [convert.kind(data) for _, data in uploads]
    if not (kinds in (["pdf"], ["docx"]) or (kinds and all(k == "image" for k in kinds))):
        raise HTTPException(415, "Format non pris en charge. Utilisez PDF, Word, JPG ou PNG.")
    if folder_id is not None and await session.get(Folder, folder_id) is None:
        raise HTTPException(404, "Dossier introuvable")

    pdf, pages = await run_in_threadpool(_convert, uploads)
    doc = Document(tenant_id=user.tenant_id, folder_id=folder_id, ref=await next_ref(session, clock.now().year),
                   title=title, created_by=user.id)
    session.add(doc)
    await session.flush()
    key = version_key(doc.tenant_id, doc.id, 1, "original")
    # shortcut: a DB failure after this put leaves an orphan blob; add a sweeper if it ever matters.
    sha = await run_in_threadpool(storage.put, key, pdf, "application/pdf")
    label = "Scan original" if kinds[0] == "image" else "Fichier importé"
    session.add_all([
        DocumentVersion(tenant_id=doc.tenant_id, document_id=doc.id, seq=1, kind="original", storage_key=key,
                        sha256=sha, page_count=pages, label=label),
        Event(tenant_id=doc.tenant_id, document_id=doc.id, type="created", data={"user_id": str(user.id)},
              **_audit(request)),
    ])
    await session.flush()
    return {"id": str(doc.id), "ref": doc.ref, "title": doc.title, "status": doc.status, "page_count": pages}


class PagesIn(BaseModel):
    order: list[int]
    rotate: dict[int, Literal[90, 180, 270]] = {}


@router.post("/api/documents/{document_id}/pages")
async def reorder_pages(
    document_id: UUID,
    body: PagesIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(tenant_db),
    storage: Storage = Depends(get_storage),
) -> dict:
    # FOR UPDATE serialises concurrent edits so two requests never race for the same seq.
    q = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None)).with_for_update()
    doc = (await session.execute(q)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(404, "Document introuvable")
    if doc.status != "draft":
        raise HTTPException(409, "Seul un brouillon peut être modifié.")
    latest = (await session.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
                                    .order_by(DocumentVersion.seq.desc()).limit(1))).scalar_one()
    order = body.order
    if not order or len(set(order)) != len(order) or not all(1 <= n <= latest.page_count for n in order):
        raise HTTPException(422, "Ordre des pages invalide")
    if not set(body.rotate) <= set(order):
        raise HTTPException(422, "Rotation demandée sur une page absente")

    pdf = await run_in_threadpool(storage.get, latest.storage_key)
    pdf = await run_in_threadpool(convert.reorder_pages, pdf, order, body.rotate)
    seq = latest.seq + 1
    key = version_key(doc.tenant_id, doc.id, seq, "original")
    sha = await run_in_threadpool(storage.put, key, pdf, "application/pdf")
    session.add(DocumentVersion(tenant_id=doc.tenant_id, document_id=doc.id, seq=seq, kind="original",
                                storage_key=key, sha256=sha, page_count=len(order), label="Pages réorganisées"))
    await session.flush()
    return {"page_count": len(order)}


class FieldIn(BaseModel):
    page: int
    x: float
    y: float
    w: float
    h: float


class SignerIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=254)
    phone: str | None = Field(None, max_length=40)
    role: Literal["signer", "cc"] = "signer"
    field: FieldIn | None = None


class SendIn(BaseModel):
    signers: list[SignerIn] = Field(min_length=1, max_length=50)
    signature_level: Literal["simple", "advanced"] = "advanced"
    placement: Literal["auto", "manual"] = "auto"
    sequential: bool = False
    initials_each_page: bool = False
    message: str = Field("", max_length=2000)
    expires_at: date | None = None
    folder_id: UUID | None = None


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
Mail = tuple[str, str, str]  # to, subject, html


async def _locked_doc(session: AsyncSession, document_id: UUID) -> Document:
    # FOR UPDATE serialises concurrent send/remind/cancel on the same document.
    q = select(Document).where(Document.id == document_id, Document.deleted_at.is_(None)).with_for_update()
    doc = (await session.execute(q)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(404, "Document introuvable")
    return doc


def _sign_url(request: Request, tenant: Tenant, signer: Signer) -> str:
    settings = request.app.state.settings
    return _link(settings, tenant, "s", signer_link_token(signer.id, settings))


def _audit(request: Request) -> dict:
    """ip = first X-Forwarded-For element (the client behind our proxy), else the socket peer."""
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    try:
        ipaddress.ip_address(ip)
    except ValueError:  # absent or garbage: the INET column would reject it
        ip = request.client.host if request.client else None
    return {"ip": ip, "user_agent": request.headers.get("user-agent")}


def _invite(request: Request, tenant: Tenant, sender: User, doc: Document, signer: Signer) -> Mail:
    html = render("invite", tenant=tenant, full_name=signer.full_name, sender=sender.full_name, title=doc.title,
                  message=doc.message, link=_sign_url(request, tenant, signer))
    return signer.email, f"{tenant.app_name} : {sender.full_name} vous invite à signer « {doc.title} »", html


async def _commit_then_mail(session: AsyncSession, background: BackgroundTasks, mailer: Mailer, tenant: Tenant,
                            mails: list[Mail]) -> None:
    # tenant_db commits only after background tasks have run (FastAPI request-scoped teardown),
    # so commit here: a link must never be emailed for a row that could still roll back.
    await session.commit()
    for to, subject, html in mails:
        background.add_task(_send_quietly, mailer, to, subject, html, tenant)


def _check_send(body: SendIn, page_count: int) -> None:
    if not any(s.role == "signer" for s in body.signers):
        raise HTTPException(422, "Ajoutez au moins un signataire")
    for s in body.signers:
        if not s.full_name.strip():
            raise HTTPException(422, "Le nom de chaque destinataire est obligatoire")
        if not _EMAIL.fullmatch(s.email.strip()):
            raise HTTPException(422, f"Adresse email invalide : {s.email}")
    if len({s.email.strip().lower() for s in body.signers}) != len(body.signers):
        raise HTTPException(422, "Chaque destinataire doit avoir une adresse email différente")
    for s in body.signers:
        f = s.field
        if f is None:
            if body.placement == "manual" and s.role == "signer":
                raise HTTPException(422, "Placez le champ de signature de chaque signataire")
        elif not (1 <= f.page <= page_count and 0 <= f.x and 0 <= f.y and 0 < f.w and 0 < f.h
                  and f.x + f.w <= 1 and f.y + f.h <= 1):
            raise HTTPException(422, "Emplacement de signature invalide")
    if body.expires_at is not None and body.expires_at <= clock.now().date():
        raise HTTPException(422, "La date d'expiration doit être postérieure à aujourd'hui")


@router.post("/api/documents/{document_id}/send")
async def send_document(
    document_id: UUID,
    body: SendIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(tenant_db),
    storage: Storage = Depends(get_storage),
    mailer: Mailer = Depends(get_mailer),
) -> dict:
    doc = await _locked_doc(session, document_id)
    if doc.status != "draft":
        raise HTTPException(409, "Ce document a déjà été envoyé")
    latest = (await session.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
                                    .order_by(DocumentVersion.seq.desc()).limit(1))).scalar_one()
    _check_send(body, latest.page_count)
    if body.folder_id is not None:
        if await session.get(Folder, body.folder_id) is None:
            raise HTTPException(404, "Dossier introuvable")
        doc.folder_id = body.folder_id

    now = clock.now()
    doc.status, doc.sent_at = "sent", now
    doc.signature_level, doc.placement, doc.sequential = body.signature_level, body.placement, body.sequential
    doc.initials_each_page, doc.message = body.initials_each_page, body.message
    # Abidjan is GMT: the link stays valid until the end of the chosen day.
    doc.expires_at = body.expires_at and datetime.combine(body.expires_at, time.max, tzinfo=UTC)

    pdf = await run_in_threadpool(storage.get, latest.storage_key)
    seq = latest.seq + 1
    key = version_key(doc.tenant_id, doc.id, seq, "sent")
    sha = await run_in_threadpool(storage.put, key, pdf, "application/pdf")
    session.add(DocumentVersion(tenant_id=doc.tenant_id, document_id=doc.id, seq=seq, kind="sent", storage_key=key,
                                sha256=sha, page_count=latest.page_count, label="Envoyé pour signature"))

    signers, mails, notify_next = [], [], True
    for position, s in enumerate(body.signers, 1):
        signer_id = uuid4()  # chosen here: the link token derives from it
        # cc rows need a hash too (NOT NULL UNIQUE); their link is never sent
        token_hash = hash_token(signer_link_token(signer_id, request.app.state.settings))
        notify = s.role == "signer" and notify_next
        notify_next = notify_next and not (notify and body.sequential)
        f = s.field
        signer = Signer(id=signer_id, tenant_id=doc.tenant_id, document_id=doc.id, position=position, full_name=s.full_name.strip(),
                        email=s.email.strip().lower(), phone=s.phone, role=s.role, token_hash=token_hash,
                        status="notified" if notify else "pending",
                        field_page=f and f.page, field_x=f and f.x, field_y=f and f.y, field_w=f and f.w,
                        field_h=f and f.h)
        signers.append(signer)
        if notify:
            mails.append(_invite(request, tenant, user, doc, signer))
    session.add_all(signers)
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="sent",
                      data={"user_id": str(user.id), "signers": len(signers)}, **_audit(request)))
    await session.flush()
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"id": str(doc.id), "status": doc.status, "signers": [
        {"id": str(s.id), "full_name": s.full_name, "status": s.status,
         "sign_url": _sign_url(request, tenant, s) if s.role == "signer" else None} for s in signers]}


@router.post("/api/documents/{document_id}/remind")
async def remind(
    document_id: UUID,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(tenant_db),
    mailer: Mailer = Depends(get_mailer),
) -> dict:
    doc = await _locked_doc(session, document_id)
    if doc.status != "sent":
        raise HTTPException(409, "Ce document n'est pas en cours de signature")
    waiting = (await session.execute(select(Signer).where(
        Signer.document_id == doc.id, Signer.role == "signer", Signer.status.in_(("notified", "opened")))
        .order_by(Signer.position))).scalars().all()
    mails = []
    for signer in waiting:
        mails.append(_invite(request, tenant, user, doc, signer))  # same link as before: tokens are deterministic
        session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="reminded",
                          data={"user_id": str(user.id)}, **_audit(request)))
    doc.last_reminder_at = clock.now()
    await session.flush()
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"reminded": len(waiting)}


@router.post("/api/documents/{document_id}/cancel")
async def cancel(
    document_id: UUID,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(tenant_db),
) -> dict:
    doc = await _locked_doc(session, document_id)
    if doc.status != "sent":
        raise HTTPException(409, "Ce document ne peut plus être annulé")
    doc.status = "cancelled"
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="cancelled", data={"user_id": str(user.id)},
                      **_audit(request)))
    await session.flush()
    return {"id": str(doc.id), "status": doc.status}
