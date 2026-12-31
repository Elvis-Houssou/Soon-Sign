import csv
import io
import logging
import tempfile
import zipfile
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.models import Document, DocumentVersion, Event, Folder, Signer, User
from app.routers.documents import _audit, visible, visible_doc
from app.security import current_user, require_admin
from app.services.certificate import EVENTS, gmt
from app.services.signing import safe_name
from app.storage import Storage, get_storage
from app.tenancy import TENANT_DB

log = logging.getLogger(__name__)
router = APIRouter()


# --- trash, restore, purge ---

@router.delete("/api/documents/{document_id}", status_code=204)
async def trash_or_purge(
    document_id: UUID,
    request: Request,
    permanent: bool = False,
    user: User = Depends(current_user),
    session: AsyncSession = TENANT_DB,
    storage: Storage = Depends(get_storage),
) -> Response:
    doc = await visible_doc(session, user, document_id, lock=True)
    if permanent:
        await require_admin(user)
        await purge(session, storage, doc, {"user_id": str(user.id)}, **_audit(request))
        return Response(status_code=204)
    if doc.deleted_at is not None:
        raise HTTPException(409, "Ce document est déjà dans la corbeille.")
    if doc.status == "sent":  # signing links stop working in the trash: cancel first, so signers are not left hanging
        raise HTTPException(409, "Annulez d'abord l'envoi du document.")
    doc.deleted_at = clock.now()
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="trashed", data={"user_id": str(user.id)},
                      **_audit(request)))
    await session.flush()
    return Response(status_code=204)


async def purge(session: AsyncSession, storage: Storage, doc: Document, data: dict, ip: str | None = None,
                user_agent: str | None = None) -> None:
    """Shared by the API and the daily job; commits the session. Refusals are HTTPException 404/409 (French)."""
    if doc.deleted_at is None:
        raise HTTPException(409, "Placez d'abord le document dans la corbeille.")
    # purge_document owns the retention rule (append-only completion data, DB clock) and is the only way to delete
    # versions/events; its SS404/SS409 errors carry the French message to return.
    try:
        keys = (await session.execute(text("SELECT purge_document(:id)"), {"id": doc.id})).scalar_one()
    except DBAPIError as e:
        pg = e.orig.__cause__
        code = getattr(pg, "sqlstate", None)
        if code in ("SS404", "SS409"):
            raise HTTPException(int(code[2:]), pg.message) from None
        raise
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="purged",
                      data={**data, "versions": len(keys)}, ip=ip, user_agent=user_agent))
    await session.flush()
    await session.commit()  # files go only once the rows are gone for good
    for key in keys:
        try:
            await run_in_threadpool(storage.delete, key)
        except Exception:
            # shortcut: a failed delete leaves an orphan blob (unreachable, no row points at it); add a sweeper if needed.
            log.exception("Suppression impossible du fichier %s (document %s purgé)", key, doc.id)


@router.post("/api/documents/{document_id}/restore", status_code=204)
async def restore(
    document_id: UUID,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = TENANT_DB,
) -> Response:
    doc = await visible_doc(session, user, document_id, lock=True)
    if doc.deleted_at is None:
        raise HTTPException(409, "Ce document n'est pas dans la corbeille.")
    doc.deleted_at = None
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="restored", data={"user_id": str(user.id)},
                      **_audit(request)))
    await session.flush()
    return Response(status_code=204)


# --- download ---

def _filename(doc: Document, kind: str) -> str:
    title = safe_name(doc.title, doc.ref)
    if kind in ("signed", "final"):
        return f"{title} - signé.pdf"
    if kind == "certificate":
        return f"Certificat de preuve - {title}.pdf"
    return f"{title}.pdf"


@router.get("/api/versions/{version_id}/download")
async def download_version(
    version_id: UUID,
    user: User = Depends(current_user),
    session: AsyncSession = TENANT_DB,
    storage: Storage = Depends(get_storage),
) -> Response:
    """Sent by the application, never by a link to the storage: the browser refuses to preview a PDF from another site."""
    version = await session.get(DocumentVersion, version_id)
    if version is None:
        raise HTTPException(404, "Version introuvable")
    doc = await visible_doc(session, user, version.document_id)
    data = await run_in_threadpool(storage.get, version.storage_key)
    name = quote(_filename(doc, version.kind), safe="")
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


# --- folders (shared within the tenant) ---

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class FolderIn(BaseModel):
    name: Name
    parent_id: UUID | None = None


class FolderPatch(BaseModel):
    name: Name | None = None
    parent_id: UUID | None = None  # explicit null moves the folder to the root


def _folder(f: Folder) -> dict:
    return {"id": str(f.id), "name": f.name, "parent_id": f.parent_id and str(f.parent_id)}


async def _parents(session: AsyncSession) -> dict[UUID, UUID | None]:
    return dict((await session.execute(select(Folder.id, Folder.parent_id))).tuples().all())


async def _get_folder(session: AsyncSession, folder_id: UUID) -> Folder:
    folder = await session.get(Folder, folder_id)
    if folder is None:
        raise HTTPException(404, "Dossier introuvable")
    return folder


@router.get("/api/folders")
async def list_folders(user: User = Depends(current_user), session: AsyncSession = TENANT_DB) -> list[dict]:
    # count = what this user would see in the folder (same rule as the document list), trash excluded
    counted = visible(select(Document.folder_id, func.count()), user, watching=True).where(
        Document.deleted_at.is_(None), Document.folder_id.is_not(None)).group_by(Document.folder_id)
    counts = dict((await session.execute(counted)).all())
    return [{**_folder(f), "count": counts.get(f.id, 0)}
            for f in (await session.execute(select(Folder).order_by(Folder.name, Folder.id))).scalars()]


class DocumentPatch(BaseModel):
    folder_id: UUID | None


@router.patch("/api/documents/{document_id}")
async def move_document(document_id: UUID, body: DocumentPatch, request: Request, user: User = Depends(current_user),
                        session: AsyncSession = TENANT_DB) -> dict:
    doc = await visible_doc(session, user, document_id, lock=True)
    if doc.deleted_at is not None:
        raise HTTPException(409, "Restaurez d'abord le document.")
    folder = body.folder_id and await _get_folder(session, body.folder_id)
    doc.folder_id = body.folder_id
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="moved",
                      data={"user_id": str(user.id), "folder": folder.name if folder else None}, **_audit(request)))
    await session.flush()
    return {"folder_id": doc.folder_id and str(doc.folder_id)}


@router.post("/api/folders", status_code=201)
async def create_folder(body: FolderIn, user: User = Depends(current_user),
                        session: AsyncSession = TENANT_DB) -> dict:
    if body.parent_id is not None:
        await _get_folder(session, body.parent_id)
    folder = Folder(tenant_id=user.tenant_id, name=body.name, parent_id=body.parent_id)
    session.add(folder)
    await session.flush()
    return _folder(folder)


@router.patch("/api/folders/{folder_id}")
async def update_folder(folder_id: UUID, body: FolderPatch, user: User = Depends(current_user),
                        session: AsyncSession = TENANT_DB) -> dict:
    folder = await _get_folder(session, folder_id)
    if body.name is not None:
        folder.name = body.name
    if "parent_id" in body.model_fields_set:
        parents = await _parents(session)
        p = body.parent_id
        if p is not None and p not in parents:
            raise HTTPException(404, "Dossier introuvable")
        while p is not None:
            if p == folder.id:
                raise HTTPException(422, "Un dossier ne peut pas être placé dans lui-même.")
            p = parents.get(p)
        folder.parent_id = body.parent_id
    await session.flush()
    return _folder(folder)


@router.delete("/api/folders/{folder_id}", status_code=204)
async def delete_folder(folder_id: UUID, user: User = Depends(current_user),
                        session: AsyncSession = TENANT_DB) -> Response:
    folder = await _get_folder(session, folder_id)
    # Trashed documents count: the whole tenant's documents, whoever created them.
    if await session.scalar(select(or_(exists().where(Folder.parent_id == folder.id),
                                       exists().where(Document.folder_id == folder.id)))):
        raise HTTPException(409, "Ce dossier n'est pas vide.")
    await session.delete(folder)
    await session.flush()
    return Response(status_code=204)


# --- export ---

ExportItem = tuple[str, str, str, list[list[str]]]  # zip folder, final key, certificate key, journal rows


def _build_zip(items: list[ExportItem], storage: Storage) -> tempfile.SpooledTemporaryFile:
    f = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, final_key, cert_key, rows in items:
            z.writestr(f"{folder}/signé.pdf", storage.get(final_key))
            z.writestr(f"{folder}/certificat.pdf", storage.get(cert_key))
            out = io.StringIO()
            csv.writer(out, delimiter=";").writerows([["date", "événement", "personne", "ip", "appareil"], *rows])
            z.writestr(f"{folder}/journal.csv", out.getvalue().encode("utf-8-sig"))
    f.seek(0)
    return f


def _chunks(f: tempfile.SpooledTemporaryFile):
    try:
        while chunk := f.read(64 * 1024):
            yield chunk
    finally:
        f.close()


@router.get("/api/folders/{folder_id}/export")
async def export_folder(
    folder_id: UUID,
    user: User = Depends(current_user),
    session: AsyncSession = TENANT_DB,
    storage: Storage = Depends(get_storage),
) -> StreamingResponse:
    folder = await _get_folder(session, folder_id)
    parents = await _parents(session)
    subtree, grew = {folder.id}, True
    while grew:
        children = {f for f, p in parents.items() if p in subtree}
        grew = not children <= subtree
        subtree |= children
    docs = (await session.execute(visible(select(Document), user, watching=True).where(
        Document.folder_id.in_(subtree), Document.status == "completed", Document.deleted_at.is_(None))
        .order_by(Document.ref))).scalars().all()
    users = dict((await session.execute(select(User.id, User.full_name))).tuples().all())
    items = []
    for doc in docs:
        keys = dict((await session.execute(select(DocumentVersion.kind, DocumentVersion.storage_key).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.kind.in_(("final", "certificate"))))).tuples().all())
        signers = dict((await session.execute(select(Signer.id, Signer.full_name)
                                              .where(Signer.document_id == doc.id))).tuples().all())
        events = (await session.execute(select(Event).where(Event.document_id == doc.id)
                                        .order_by(Event.created_at, Event.id))).scalars()
        if not {"final", "certificate"} <= keys.keys():
            log.error("Export : document %s terminé sans version finale ou certificat, ignoré", doc.id)
            continue
        rows = [[_cell(v) for v in (gmt(e.created_at), EVENTS.get(e.type, e.type),
                                    signers.get(e.signer_id) or users.get(_uuid(e.data.get("user_id"))) or "",
                                    str(e.ip) if e.ip else "", e.user_agent or "")] for e in events]
        # ref is SS-AAAA-NNNNN and safe_name strips separators: no '/' nor a bare '..' segment can appear.
        items.append((f"{doc.ref} - {safe_name(doc.title, doc.ref)}", keys["final"], keys["certificate"], rows))
    f = await run_in_threadpool(_build_zip, items, storage)
    name = quote(f"{safe_name(folder.name, "export")}.zip", safe="")
    return StreamingResponse(_chunks(f), media_type="application/zip",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


def _cell(value: str) -> str:
    """Spreadsheets run cells starting with = + - @ (or tab/CR) as formulas: names and user agents come from outsiders."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def _uuid(value) -> UUID | None:
    try:
        return UUID(value)
    except (TypeError, ValueError):
        return None
