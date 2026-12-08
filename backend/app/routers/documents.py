from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.models import Document, DocumentVersion, Event, Folder, User
from app.refs import next_ref
from app.security import current_user
from app.services import convert
from app.storage import Storage, get_storage, version_key
from app.tenancy import tenant_db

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
              ip=request.client.host if request.client else None, user_agent=request.headers.get("user-agent")),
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
