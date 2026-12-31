from datetime import UTC, date, datetime, time
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import Select, delete, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.config import Settings
from app.frdates import abidjan
from app.mailer import Mailer, get_mailer, render
from app.models import Document, DocumentVersion, DocumentWatcher, Event, Folder, Signer, Tenant, User
from app.refs import next_ref
from app.routers.auth import Mail, _commit_then_mail, _link, author_of, valid_email
from app.security import current_user, hash_token, signer_link_token
from app.services import convert
from app.services.verify import MAX_PHONE_ATTEMPTS, valid_phone
from app.sms import State, e164, phone_states
from app.storage import Storage, get_storage, version_key
from app.tenancy import current_tenant, TENANT_DB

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
    session: AsyncSession = TENANT_DB,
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
                        sha256=sha, size_bytes=len(pdf), page_count=pages, label=label),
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
    session: AsyncSession = TENANT_DB,
    storage: Storage = Depends(get_storage),
) -> dict:
    doc = await _locked_doc(session, user, document_id)  # FOR UPDATE: two requests never race for the same seq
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
                                storage_key=key, sha256=sha, size_bytes=len(pdf), page_count=len(order), label="Pages réorganisées"))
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
    email: str | None = Field(None, max_length=254)
    phone: str | None = Field(None, max_length=40)
    role: Literal["signer", "cc"] = "signer"
    channel: Literal["email", "link", "both"] = "email"  # link: the sender shares it (WhatsApp...), no invitation email
    field: FieldIn | None = None


class SendIn(BaseModel):
    signers: list[SignerIn] = Field(min_length=1, max_length=50)
    signature_level: Literal["simple", "advanced"] = "advanced"
    mode: Literal["approval", "read_required", "receipt"] = "approval"
    placement: Literal["auto", "manual"] = "auto"
    sequential: bool = False
    phone_code: bool = False  # advanced level only: codes go to the phones instead of the emails
    phone_via: Literal["sms", "whatsapp"] | None = None  # for those codes, and for the signers reached both ways
    initials_each_page: bool = False
    message: str = Field("", max_length=2000)
    expires_at: date | None = None
    folder_id: UUID | None = None
    watchers: list[UUID] = Field([], max_length=50)  # colleagues following the document, optional


async def _locked_doc(session: AsyncSession, user: User, document_id: UUID) -> Document:
    # FOR UPDATE serialises concurrent edits; visible(): a member acts only on their own documents.
    doc = await visible_doc(session, user, document_id, lock=True)
    if doc.deleted_at is not None:
        raise HTTPException(404, "Document introuvable")
    return doc


def _sign_url(settings: Settings, tenant: Tenant, signer: Signer) -> str:
    return _link(settings, tenant, "s", signer_link_token(signer.id, settings))


def _audit(request: Request) -> dict:
    # Never parse X-Forwarded-For here: its first element is client-chosen. Behind the proxy, uvicorn
    # --proxy-headers --forwarded-allow-ips=<proxy ip> puts the real peer into request.client.
    return {"ip": request.client.host if request.client else None, "user_agent": request.headers.get("user-agent")}


def _invite(settings: Settings, tenant: Tenant, sender: User, doc: Document, signer: Signer) -> Mail | None:
    """Invitation email, or None for a signer whose link the sender shares themself."""
    if signer.channel == "link":
        return None
    html = render("invite", tenant=tenant, full_name=signer.full_name, sender=sender.full_name, title=doc.title,
                  message=doc.message, link=_sign_url(settings, tenant, signer))
    return signer.email, f"{tenant.app_name} : {sender.full_name} vous invite à signer « {doc.title} »", html, [], author_of(sender)


def _check_send(body: SendIn, page_count: int, phones: dict[str, State]) -> None:
    if not any(s.role == "signer" for s in body.signers):
        raise HTTPException(422, "Ajoutez au moins un signataire")
    for s in body.signers:
        if not s.full_name.strip():
            raise HTTPException(422, "Le nom de chaque destinataire est obligatoire")
        by_link = s.role == "signer" and s.channel in ("link", "both")
        if by_link and not (s.phone or "").strip():
            raise HTTPException(422, f"Indiquez le numéro de téléphone de {s.full_name.strip()} pour lui envoyer le lien")
        if by_link and not valid_phone(s.phone):
            raise HTTPException(422, f"Numéro de téléphone invalide : {s.phone}")
        if (s.email or not by_link or s.channel == "both") and not valid_email(s.email or ""):  # optional for a link only
            raise HTTPException(422, f"Adresse email invalide : {s.email or ''}")
    if body.phone_code and body.phone_via is None:
        raise HTTPException(422, "Choisissez comment envoyer les codes : SMS ou WhatsApp")
    texted = [s for s in body.signers if s.role == "signer" and (body.phone_code or s.channel == "both")]
    if texted and body.phone_via and body.signature_level == "advanced":
        name = "SMS" if body.phone_via == "sms" else "WhatsApp"
        if phones[body.phone_via] != "ready":
            raise HTTPException(403, f"Les codes par {name} sont inclus dans les plans Business et Entreprise"
                                if phones[body.phone_via] == "plan" else f"Les codes par {name} ne sont pas encore disponibles")
        for s in texted:
            if e164(s.phone) is None:
                raise HTTPException(422, f"Indiquez le numéro de mobile de {s.full_name.strip()} pour lui envoyer "
                                    f"le code par {name}. Exemple : 07 00 00 00 00, ou +33… pour l'étranger.")
    emails = [s.email.strip().lower() for s in body.signers if s.email]
    if len(set(emails)) != len(emails):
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


async def _check_watchers(session: AsyncSession, sender: User, ids: list[UUID]) -> None:
    for user_id in set(ids):
        u = await session.get(User, user_id)  # RLS: a user of another tenant reads as None
        if u is None or u.disabled_at is not None or u.id == sender.id:
            raise HTTPException(422, "Collègue introuvable ou désactivé")


@router.post("/api/documents/{document_id}/send")
async def send_document(
    document_id: UUID,
    body: SendIn,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = TENANT_DB,
    storage: Storage = Depends(get_storage),
    mailer: Mailer = Depends(get_mailer),
) -> dict:
    doc = await _locked_doc(session, user, document_id)
    if doc.status != "draft":
        raise HTTPException(409, "Ce document a déjà été envoyé")
    latest = (await session.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
                                    .order_by(DocumentVersion.seq.desc()).limit(1))).scalar_one()
    _check_send(body, latest.page_count, phone_states(request, tenant))
    await _check_watchers(session, user, body.watchers)
    if body.folder_id is not None:
        if await session.get(Folder, body.folder_id) is None:
            raise HTTPException(404, "Dossier introuvable")
        doc.folder_id = body.folder_id

    now = clock.now()
    doc.status, doc.sent_at = "sent", now
    doc.signature_level, doc.placement, doc.sequential = body.signature_level, body.placement, body.sequential
    advanced = body.signature_level == "advanced"
    doc.phone_code, doc.phone_via = body.phone_code and advanced, body.phone_via if advanced else None
    doc.initials_each_page, doc.message, doc.mode = body.initials_each_page, body.message, body.mode
    # Abidjan is GMT: the link stays valid until the end of the chosen day.
    doc.expires_at = body.expires_at and datetime.combine(body.expires_at, time.max, tzinfo=UTC)

    pdf = await run_in_threadpool(storage.get, latest.storage_key)
    seq = latest.seq + 1
    key = version_key(doc.tenant_id, doc.id, seq, "sent")
    sha = await run_in_threadpool(storage.put, key, pdf, "application/pdf")
    session.add(DocumentVersion(tenant_id=doc.tenant_id, document_id=doc.id, seq=seq, kind="sent", storage_key=key,
                                sha256=sha, size_bytes=len(pdf), page_count=latest.page_count, label="Envoyé pour signature"))

    signers, mails, notify_next = [], [], True
    for position, s in enumerate(body.signers, 1):
        signer_id = uuid4()  # chosen here: the link token derives from it
        # cc rows need a hash too (NOT NULL UNIQUE); their link is never sent
        token_hash = hash_token(signer_link_token(signer_id, request.app.state.settings))
        notify = s.role == "signer" and notify_next
        notify_next = notify_next and not (notify and body.sequential)
        f = s.field
        signer = Signer(id=signer_id, tenant_id=doc.tenant_id, document_id=doc.id, position=position, full_name=s.full_name.strip(),
                        email=s.email.strip().lower() if s.email else None, phone=s.phone and s.phone.strip(), role=s.role,
                        channel=s.channel if s.role == "signer" else "email", token_hash=token_hash,
                        status="notified" if notify else "pending",
                        field_page=f and f.page, field_x=f and f.x, field_y=f and f.y, field_w=f and f.w,
                        field_h=f and f.h)
        signers.append(signer)
        if notify and (mail := _invite(request.app.state.settings, tenant, user, doc, signer)):
            mails.append(mail)
    session.add_all(signers)
    to = ", ".join(s.full_name for s in signers if s.role == "signer")
    mails += [(s.email, f"{tenant.app_name} : {user.full_name} vous a mis en copie de « {doc.title} »",
               render("cc_notice", tenant=tenant, full_name=s.full_name, sender=user.full_name, title=doc.title, to=to),
               [], user.email)
              for s in signers if s.role == "cc"]
    for watcher_id in dict.fromkeys(body.watchers):
        session.add(DocumentWatcher(tenant_id=doc.tenant_id, document_id=doc.id, user_id=watcher_id))
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="sent",
                      data={"user_id": str(user.id), "signers": len(signers)}, **_audit(request)))
    await session.flush()
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"id": str(doc.id), "status": doc.status, "signers": [
        {"id": str(s.id), "full_name": s.full_name, "status": s.status,
         "sign_url": _sign_url(request.app.state.settings, tenant, s) if s.role == "signer" else None} for s in signers]}


async def remind_waiting(session: AsyncSession, settings: Settings, tenant: Tenant, sender: User, doc: Document,
                         now: datetime, data: dict, ip: str | None = None, user_agent: str | None = None) -> list[Mail]:
    """Reminds the signers whose turn it is (manual route and daily job); the caller commits, then sends."""
    waiting = (await session.execute(select(Signer).where(
        Signer.document_id == doc.id, Signer.role == "signer", Signer.status.in_(("notified", "opened")))
        .order_by(Signer.position))).scalars().all()
    for signer in waiting:
        session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="reminded",
                          data=data, ip=ip, user_agent=user_agent))
    doc.last_reminder_at = now
    # same link as before (tokens are deterministic); link signers get it again from the sender
    return [m for s in waiting if (m := _invite(settings, tenant, sender, doc, s))]


class WatcherIn(BaseModel):
    user_id: UUID


@router.post("/api/documents/{document_id}/watchers", status_code=204)
async def add_watcher(document_id: UUID, body: WatcherIn, user: User = Depends(current_user),
                      session: AsyncSession = TENANT_DB) -> None:
    doc = await _locked_doc(session, user, document_id)
    creator = await session.get(User, doc.created_by)
    await _check_watchers(session, creator, [body.user_id])
    if (await session.execute(select(DocumentWatcher).where(DocumentWatcher.document_id == doc.id,
                                                            DocumentWatcher.user_id == body.user_id))).first() is None:
        session.add(DocumentWatcher(tenant_id=doc.tenant_id, document_id=doc.id, user_id=body.user_id))
        await session.flush()


@router.delete("/api/documents/{document_id}/watchers/{user_id}", status_code=204)
async def remove_watcher(document_id: UUID, user_id: UUID, user: User = Depends(current_user),
                         session: AsyncSession = TENANT_DB) -> None:
    doc = await _locked_doc(session, user, document_id)
    await session.execute(delete(DocumentWatcher).where(DocumentWatcher.document_id == doc.id,
                                                        DocumentWatcher.user_id == user_id))


async def watcher_emails(session: AsyncSession, document_id: UUID) -> list[tuple[str, str]]:
    """(email, name) of the active colleagues following the document."""
    q = (select(User.email, User.full_name).join(DocumentWatcher, DocumentWatcher.user_id == User.id)
         .where(DocumentWatcher.document_id == document_id, User.disabled_at.is_(None)))
    return [tuple(r) for r in (await session.execute(q)).all()]


@router.post("/api/documents/{document_id}/signers/{signer_id}/unblock", status_code=204)
async def unblock_signer(document_id: UUID, signer_id: UUID, user: User = Depends(current_user),
                         session: AsyncSession = TENANT_DB) -> None:
    """After too many wrong phone numbers, the sender gives this one link its tries back (nobody is emailed)."""
    doc = await _locked_doc(session, user, document_id)
    r = await session.execute(update(Signer).where(Signer.id == signer_id, Signer.document_id == doc.id)
                              .values(verify_attempts=0).returning(Signer.id))
    if r.first() is None:
        raise HTTPException(404, "Destinataire introuvable")


@router.post("/api/documents/{document_id}/remind")
async def remind(
    document_id: UUID,
    request: Request,
    background: BackgroundTasks,
    user: User = Depends(current_user),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = TENANT_DB,
    mailer: Mailer = Depends(get_mailer),
) -> dict:
    doc = await _locked_doc(session, user, document_id)
    if doc.status != "sent":
        raise HTTPException(409, "Ce document n'est pas en cours de signature")
    mails = await remind_waiting(session, request.app.state.settings, tenant, user, doc, clock.now(),
                                 {"user_id": str(user.id)}, **_audit(request))
    # the sender's own reminder (not the daily job) unblocks a link locked by wrong phone numbers
    await session.execute(update(Signer).where(Signer.document_id == doc.id).values(verify_attempts=0))
    await session.flush()
    await _commit_then_mail(session, background, mailer, tenant, mails)
    return {"reminded": len(mails)}


@router.post("/api/documents/{document_id}/cancel")
async def cancel(
    document_id: UUID,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = TENANT_DB,
) -> dict:
    doc = await _locked_doc(session, user, document_id)
    if doc.status != "sent":
        raise HTTPException(409, "Ce document ne peut plus être annulé")
    doc.status = "cancelled"
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="cancelled", data={"user_id": str(user.id)},
                      **_audit(request)))
    await session.flush()
    return {"id": str(doc.id), "status": doc.status}


# --- dashboard: list, stats, detail ---

PAGE_SIZE = 20


def watched_by(user: User):
    return exists().where(DocumentWatcher.document_id == Document.id, DocumentWatcher.user_id == user.id)


def visible(q: Select, user: User, watching: bool = False) -> Select:
    """A member sees the documents they created, and with watching=True (reading only) those they follow;
    purged tombstones are never shown."""
    q = q.where(Document.status != "purged")
    if user.role == "admin":
        return q
    return q.where(or_(Document.created_by == user.id, watched_by(user)) if watching else Document.created_by == user.id)


def can_edit(doc: Document, user: User) -> bool:
    return user.role == "admin" or doc.created_by == user.id


async def visible_doc(session: AsyncSession, user: User, document_id: UUID, lock: bool = False) -> Document:
    """lock=True is for changes: the sender or an admin only. Reading also lets a watcher in."""
    q = visible(select(Document).where(Document.id == document_id), user, watching=not lock)
    doc = (await session.execute(q.with_for_update() if lock else q)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(404, "Document introuvable")
    return doc


def retention_end(doc: Document, years: int) -> datetime | None:
    if doc.status != "completed" or doc.completed_at is None:
        return None
    c = doc.completed_at
    try:
        return c.replace(year=c.year + years)
    except ValueError:  # 29 February, like Postgres' interval arithmetic
        return c.replace(year=c.year + years, day=28)


Status = Literal["draft", "sent", "completed", "refused", "expired", "cancelled", "trash"]


@router.get("/api/documents")
async def list_documents(
    status: Status | None = None,
    folder_id: UUID | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    filter: Literal["watching", "opened_unsigned"] | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = TENANT_DB,
) -> dict:
    query = visible(select(Document), user, watching=True)
    if filter == "watching":
        query = query.where(watched_by(user))
    elif filter == "opened_unsigned":  # someone opened the link and has not signed yet
        query = query.where(Document.status == "sent", exists().where(
            Signer.document_id == Document.id, Signer.role == "signer", Signer.status == "opened"))
    query = query.where(Document.deleted_at.is_not(None) if status == "trash" else Document.deleted_at.is_(None))
    if status not in (None, "trash"):
        query = query.where(Document.status == status)
    if folder_id is not None:
        query = query.where(Document.folder_id == folder_id)
    if q and q.strip():
        q = q.strip()
        query = query.where(or_(
            Document.title.icontains(q, autoescape=True), Document.ref.icontains(q, autoescape=True),
            exists().where(Signer.document_id == Document.id,
                           or_(Signer.full_name.icontains(q, autoescape=True), Signer.email.icontains(q, autoescape=True)))))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    # shortcut: correlated subqueries without an index on events/signers(document_id); index when lists get slow.
    updated = func.coalesce(select(func.max(Event.created_at)).where(
        Event.document_id == Document.id, Event.type != "moved").scalar_subquery(),  # filing is not activity
                            Document.created_at)
    signers = select(func.count()).where(Signer.document_id == Document.id, Signer.role == "signer")
    done = signers.where(Signer.status == "signed")
    rows = (await session.execute(query.add_columns(updated, done.scalar_subquery(), signers.scalar_subquery(),
                                                    watched_by(user))
                                  .order_by(updated.desc(), Document.id).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))).all()
    progress = await _signer_progress(session, [d.id for d, *_ in rows])
    return {"total": total, "items": [
        {"id": str(d.id), "ref": d.ref, "title": d.title, "status": d.status, "signers_done": n_done,
         "signers_total": n_total, "updated_at": at, "signers": progress.get(d.id, []),
         "watching": bool(w) and d.created_by != user.id, "folder_id": d.folder_id and str(d.folder_id)} for d, at, n_done, n_total, w in rows]}


async def _signer_progress(session: AsyncSession, doc_ids: list[UUID]) -> dict[UUID, list[dict]]:
    """Per document, each signer's state for the dashboard: opened_at is the first opening of their link."""
    if not doc_ids:
        return {}
    opened = (select(func.min(Event.created_at)).where(Event.signer_id == Signer.id, Event.type == "opened")
              .scalar_subquery())
    q = (select(Signer.document_id, Signer.full_name, Signer.status, Signer.signed_at, opened)
         .where(Signer.document_id.in_(doc_ids), Signer.role == "signer").order_by(Signer.document_id, Signer.position))
    out: dict[UUID, list[dict]] = {}
    for doc_id, name, status, signed_at, opened_at in await session.execute(q):
        out.setdefault(doc_id, []).append({"full_name": name, "status": status, "opened_at": opened_at,
                                           "signed_at": signed_at})
    return out


@router.get("/api/documents/stats")  # before /api/documents/{document_id}: "stats" is not a UUID
async def stats(user: User = Depends(current_user), session: AsyncSession = TENANT_DB) -> dict:
    base = visible(select(func.count()).select_from(Document), user, watching=True).where(Document.deleted_at.is_(None))
    pending = await session.scalar(base.where(Document.status == "sent"))
    month_start = abidjan(clock.now()).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    # sent_at is written with the 'sent' event, from the same clock as completed_at.
    count, avg_s = (await session.execute(
        base.add_columns(func.avg(func.extract("epoch", Document.completed_at - Document.sent_at)))
        .where(Document.status == "completed", Document.completed_at >= month_start))).one()
    return {"pending": pending, "completed_this_month": count,
            "avg_sign_minutes": None if avg_s is None else round(float(avg_s) / 60)}


@router.get("/api/documents/{document_id}")
async def document_detail(
    document_id: UUID,
    request: Request,
    user: User = Depends(current_user),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = TENANT_DB,
) -> dict:
    d = await visible_doc(session, user, document_id)
    signers = (await session.execute(select(Signer).where(Signer.document_id == d.id).order_by(Signer.position))).scalars()
    versions = (await session.execute(select(DocumentVersion).where(DocumentVersion.document_id == d.id)
                                      .order_by(DocumentVersion.seq))).scalars()
    events = (await session.execute(select(Event).where(Event.document_id == d.id)
                                    .order_by(Event.created_at, Event.id))).scalars()
    until = retention_end(d, tenant.retention_years)
    editable = can_edit(d, user)
    settings = request.app.state.settings
    opened = dict((await session.execute(select(Event.signer_id, func.min(Event.created_at)).where(
        Event.document_id == d.id, Event.type == "opened").group_by(Event.signer_id))).tuples().all())
    watchers = (await session.execute(select(User.id, User.full_name).join(
        DocumentWatcher, DocumentWatcher.user_id == User.id).where(DocumentWatcher.document_id == d.id)
        .order_by(User.full_name))).all()

    def link(s: Signer) -> str | None:  # the sender shares it themself: shown while it still works
        live = editable and s.role == "signer" and s.channel in ("link", "both") and s.status in ("notified", "opened")
        return _sign_url(settings, tenant, s) if live and d.status == "sent" else None

    return {
        "id": str(d.id), "ref": d.ref, "title": d.title, "status": d.status, "folder_id": d.folder_id,
        "signature_level": d.signature_level, "mode": d.mode, "placement": d.placement, "sequential": d.sequential,
        "initials_each_page": d.initials_each_page, "message": d.message, "expires_at": d.expires_at,
        "created_by": d.created_by, "created_at": d.created_at, "sent_at": d.sent_at, "completed_at": d.completed_at,
        "deleted_at": d.deleted_at, "retention_until": until and abidjan(until).date(),
        "signers": [{"id": s.id, "position": s.position, "full_name": s.full_name, "email": s.email, "phone": s.phone,
                     "role": s.role, "status": s.status, "signed_at": s.signed_at, "refuse_reason": s.refuse_reason,
                     "pages_viewed": s.pages_viewed, "channel": s.channel, "opened_at": opened.get(s.id),
                     "sign_url": link(s), "verify_blocked": s.verify_attempts >= MAX_PHONE_ATTEMPTS} for s in signers],
        "watchers": [{"id": str(uid), "full_name": name} for uid, name in watchers],
        "can_edit": editable,
        "versions": [{"id": v.id, "seq": v.seq, "kind": v.kind, "label": v.label, "sha256": v.sha256,
                      "created_at": v.created_at} for v in versions],
        "events": [{"id": e.id, "type": e.type, "signer_id": e.signer_id, "ip": e.ip and str(e.ip),
                    "user_agent": e.user_agent, "data": e.data, "created_at": e.created_at} for e in events],
    }
