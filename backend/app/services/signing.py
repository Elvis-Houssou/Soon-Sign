import base64
import binascii
import hashlib
import hmac
import io
import logging
import re
import secrets
from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from PIL import Image
from pypdf import PdfReader
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock
from app.config import Settings
from app.models import Document, DocumentVersion, Event, Signer, Tenant
from app.services.certificate import certificate_pdf, mask_email
from app.services.seal import seal
from app.services.stamp import Zone, auto_zone, initial_all_pages, stamp
from app.storage import Storage, version_key

log = logging.getLogger(__name__)

SIGNABLE = ("notified", "opened")
MAX_PNG_BYTES = 1024 * 1024
MAX_PNG_SIZE = (2000, 1000)
OTP_RESEND_S = 60
OTP_MAX_PER_DAY = 5  # with 5 tries per code: at most 25 guesses a day on a leaked link


class SignIn(BaseModel):
    approved: bool
    full_name: str
    place: str
    signature_png_b64: str | None = None
    typed_name: str | None = None
    otp: str | None = None


def otp_hash(settings: Settings, code: str) -> str:
    return hashlib.sha256(f"{settings.jwt_secret}|{code}".encode()).hexdigest()


def initials(full_name: str) -> str:
    return "".join(w[0] for w in full_name.split()).upper()


async def latest_version(session: AsyncSession, document_id: UUID) -> DocumentVersion:
    """Latest version a signer works on: the sent one or the last signed one."""
    q = (select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                       DocumentVersion.kind.in_(("sent", "signed")))
         .order_by(DocumentVersion.seq.desc()).limit(1))
    return (await session.execute(q)).scalar_one()


async def lock_document(session: AsyncSession, document_id: UUID) -> Document:
    # FOR UPDATE serialises sign/refuse/otp on one document; populate_existing reloads the row read before the lock.
    q = (select(Document).where(Document.id == document_id).with_for_update()
         .execution_options(populate_existing=True))
    return (await session.execute(q)).scalar_one()


async def _locked(session: AsyncSession, signer: Signer) -> Document:
    doc = await lock_document(session, signer.document_id)
    await session.refresh(signer)  # re-read under the lock: a concurrent request may have signed already
    if doc.status != "sent" or signer.status not in SIGNABLE:
        raise HTTPException(409, "Signature déjà en cours ou terminée")
    return doc


async def _locked_reader(session: AsyncSession, signer: Signer) -> Document:
    """Like _locked, for identity checks: a signer who has signed may prove who they are again to read their copy."""
    doc = await lock_document(session, signer.document_id)
    await session.refresh(signer)
    pending = doc.status == "sent" and signer.status in SIGNABLE
    if not pending and not (signer.status == "signed" and doc.status in ("sent", "completed")):
        raise HTTPException(409, "Signature déjà en cours ou terminée")
    return doc


def _png_ok(data: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.format != "PNG" or img.width > MAX_PNG_SIZE[0] or img.height > MAX_PNG_SIZE[1]:
                return False
            img.load()  # a truncated PNG fails here, not later inside the stamp
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    return True


APPROVAL = {"receipt": "Cochez « J'ai bien reçu ce document » pour signer"}


async def _validate(p: SignIn) -> tuple[str, str, bytes | None, str | None]:
    full_name, place = p.full_name.strip(), p.place.strip()
    if not 1 <= len(full_name) <= 100:
        raise HTTPException(422, "Indiquez votre nom complet (100 caractères maximum)")
    if not 1 <= len(place) <= 100:
        raise HTTPException(422, "Indiquez le lieu de signature (100 caractères maximum)")
    if (p.signature_png_b64 is None) == (p.typed_name is None):
        raise HTTPException(422, "Signez soit en dessinant, soit en saisissant votre nom")
    if p.typed_name is not None:
        typed = p.typed_name.strip()
        if not 1 <= len(typed) <= 100:
            raise HTTPException(422, "Le nom saisi doit contenir entre 1 et 100 caractères")
        return full_name, place, None, typed
    invalid = HTTPException(422, "Signature invalide")
    if len(p.signature_png_b64) > (MAX_PNG_BYTES + 2) // 3 * 4:
        raise invalid
    try:
        png = base64.b64decode(p.signature_png_b64, validate=True)
    except (binascii.Error, ValueError):
        raise invalid
    if len(png) > MAX_PNG_BYTES or not await run_in_threadpool(_png_ok, png):
        raise invalid
    return full_name, place, png, None


async def check_code(session: AsyncSession, signer: Signer, code: str | None, settings: Settings) -> None:
    """Code typed at opening (both codes one after the other when there are two); once right, it is spent (the
    browser keeps the proof)."""
    await _locked_reader(session, signer)
    await _check_otp(session, signer, code, settings)
    signer.otp_hash = None


async def check_phone(session: AsyncSession, signer: Signer, doc: Document, typed: str | None) -> None:
    """Link signer: the number typed must be the one the sender entered. MAX_PHONE_ATTEMPTS, then blocked until
    the sender sends a reminder."""
    from app.models import User
    from app.services.verify import MAX_PHONE_ATTEMPTS, phone_matches

    await _locked_reader(session, signer)
    if signer.verify_attempts >= MAX_PHONE_ATTEMPTS:
        sender = await session.get(User, doc.created_by)
        raise HTTPException(429, f"Trop d'essais. Demandez à {sender.full_name} de débloquer votre lien.")
    if phone_matches(signer, typed):
        return
    signer.verify_attempts += 1
    left = MAX_PHONE_ATTEMPTS - signer.verify_attempts
    await session.commit()  # the failed attempt must outlive the rollback of this error response
    raise HTTPException(400, "Ce numéro ne correspond pas à celui indiqué par l'expéditeur. "
                        + (f"Il vous reste {left} essai{'s' if left > 1 else ''}." if left else "Plus aucun essai possible."))


async def _check_otp(session: AsyncSession, signer: Signer, code: str | None, settings: Settings) -> None:
    if signer.otp_hash is None:
        raise HTTPException(400, "Demandez d'abord un code")
    if signer.otp_expires_at <= clock.now():
        raise HTTPException(400, "Code expiré")
    if hmac.compare_digest(signer.otp_hash, otp_hash(settings, code or "")):
        return
    signer.otp_attempts += 1
    if signer.otp_attempts >= settings.otp_max_attempts:
        signer.otp_hash = None  # otp_expires_at stays: it still drives the resend rate limit
        error = HTTPException(429, "Trop d'essais. Demandez un nouveau code.")
    else:
        error = HTTPException(400, "Un des deux codes est incorrect" if len(code or "") > 6 else "Code incorrect")
    await session.commit()  # the failed attempt must outlive the rollback of this error response
    raise error


async def request_otp(session: AsyncSession, signer: Signer, settings: Settings, ip: str | None,
                      ua: str | None) -> str:
    """Six digits for each code to send, in the order of verify.checks."""
    from app.services.verify import checks

    doc = await _locked_reader(session, signer)
    if doc.signature_level != "advanced":
        raise HTTPException(400, "Ce document ne nécessite pas de code")
    now, ttl = clock.now(), timedelta(minutes=settings.otp_ttl_minutes)
    if signer.otp_expires_at is not None and signer.otp_expires_at - ttl + timedelta(seconds=OTP_RESEND_S) > now:
        raise HTTPException(429, "Patientez une minute avant de demander un nouveau code.")
    sent_today = (await session.execute(select(func.count()).where(
        Event.signer_id == signer.id, Event.type == "otp_sent", Event.created_at > now - timedelta(hours=24)))).scalar_one()
    if sent_today >= OTP_MAX_PER_DAY:
        raise HTTPException(429, "Trop de codes demandés aujourd'hui. Réessayez demain.")
    sent = [c for c in checks(signer, doc) if c["method"] != "phone_match"]
    code = "".join(f"{secrets.randbelow(10**6):06d}" for _ in sent)
    signer.otp_hash, signer.otp_expires_at, signer.otp_attempts = otp_hash(settings, code), now + ttl, 0
    sent_to = {c["method"].removesuffix("_code"): c["target"] for c in sent}  # email, sms, whatsapp
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="otp_sent", ip=ip,
                      user_agent=ua, created_at=now, data=sent_to))  # clock time, so the 24 h cap follows clock.now()
    await session.flush()
    return code


async def sign(session: AsyncSession, signer: Signer, payload: SignIn, ip: str | None, ua: str | None, *,
               storage: Storage, settings: Settings) -> Document:
    full_name, place, png, typed = await _validate(payload)
    doc = await _locked(session, signer)  # identity (advanced level) is checked by the route, at opening
    if payload.approved is not True:  # the box reads « Lu et approuvé », or « J'ai bien reçu » for a receipt
        raise HTTPException(422, APPROVAL.get(doc.mode, "Cochez « Lu et approuvé » pour signer"))

    signers = list((await session.execute(select(Signer).where(
        Signer.document_id == doc.id, Signer.role == "signer").order_by(Signer.position))).scalars())
    index = next(i for i, s in enumerate(signers) if s.id == signer.id)
    if doc.placement == "manual" and signer.field_page is not None:
        zone = Zone(signer.field_page, signer.field_x, signer.field_y, signer.field_w, signer.field_h)
    else:
        zone = auto_zone(index, len(signers))
    base = await latest_version(session, doc.id)
    read = len(set(signer.pages_viewed))
    if doc.mode == "read_required" and read < base.page_count:
        raise HTTPException(422, f"Lisez toutes les pages avant de signer ({read} sur {base.page_count})")
    seq = (await session.execute(select(func.max(DocumentVersion.seq))
                                 .where(DocumentVersion.document_id == doc.id))).scalar_one() + 1
    now = clock.now()

    def render() -> bytes:
        pdf = storage.get(base.storage_key)
        if doc.initials_each_page:
            pdf = initial_all_pages(pdf, initials(full_name), slot=index)
        return stamp(pdf, zone, signature_png=png, typed_name=typed, full_name=full_name, place=place,
                     signed_at=now, ref=doc.ref, receipt=doc.mode == "receipt")

    pdf = await run_in_threadpool(render)
    key = version_key(doc.tenant_id, doc.id, seq, "signed")
    sha = await run_in_threadpool(storage.put, key, pdf, "application/pdf")
    session.add(DocumentVersion(tenant_id=doc.tenant_id, document_id=doc.id, seq=seq, kind="signed", storage_key=key,
                                sha256=sha, size_bytes=len(pdf), page_count=base.page_count, label=f"Signée par {full_name}"))
    signer.status, signer.signed_at, signer.otp_hash = "signed", now, None
    viewed = sorted(signer.pages_viewed)
    # app clock, same value as signed_at: the certificate reads every time from the events
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="signed", ip=ip,
                      user_agent=ua, created_at=now,
                      data={"pages_viewed": viewed, "page_count": base.page_count,
                            "skipped_reading": len(viewed) < base.page_count,
                            "method": "draw" if png is not None else "type",
                            "level": doc.signature_level, "mode": doc.mode, "full_name": full_name, "place": place}))
    if all(s.status == "signed" for s in signers):
        await finalize(session, doc, storage=storage, settings=settings)
    await session.flush()
    return doc


async def notify_next(session: AsyncSession, document: Document) -> Signer | None:
    """Sequential mode: marks the next pending signer as notified and returns it (the caller emails it)."""
    if not document.sequential or document.status != "sent":
        return None
    q = (select(Signer).where(Signer.document_id == document.id, Signer.role == "signer", Signer.status == "pending")
         .order_by(Signer.position).limit(1))
    nxt = (await session.execute(q)).scalar_one_or_none()
    if nxt is not None:
        nxt.status = "notified"
        await session.flush()
    return nxt


async def refuse(session: AsyncSession, signer: Signer, reason: str, ip: str | None, ua: str | None) -> Document:
    reason = reason.strip()
    if not 5 <= len(reason) <= 1000:
        raise HTTPException(422, "Le motif du refus doit contenir entre 5 et 1000 caractères")
    doc = await _locked(session, signer)
    if doc.mode == "receipt":
        raise HTTPException(409, "Un accusé de réception ne peut pas être refusé")
    signer.status, signer.refuse_reason = "refused", reason
    doc.status = "refused"
    session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, signer_id=signer.id, type="refused", ip=ip,
                      user_agent=ua, data={"reason": reason}))
    await session.flush()
    return doc


async def _add_version(session: AsyncSession, storage: Storage, doc: Document, seq: int, kind: str, pdf: bytes,
                       page_count: int, label: str) -> str:
    key = version_key(doc.tenant_id, doc.id, seq, kind)
    sha = await run_in_threadpool(storage.put, key, pdf, "application/pdf")
    session.add(DocumentVersion(tenant_id=doc.tenant_id, document_id=doc.id, seq=seq, kind=kind, storage_key=key,
                                sha256=sha, size_bytes=len(pdf), page_count=page_count, label=label))
    return sha


async def finalize(session: AsyncSession, document: Document, *, storage: Storage, settings: Settings) -> None:
    """Inside the last signature's locked transaction: seals the last signed version, adds the proof certificate.
    Any failure becomes a 503, which rolls back the whole transaction: the last signer can simply retry."""
    try:
        await _finalize(session, document, storage, settings)
    except Exception:
        log.exception("Finalisation impossible du document %s (certificat %s)", document.id, settings.seal_p12_path)
        raise HTTPException(503, "La finalisation a échoué. Réessayez dans quelques instants.") from None


async def _finalize(session: AsyncSession, document: Document, storage: Storage, settings: Settings) -> None:
    base = await latest_version(session, document.id)
    p12 = await run_in_threadpool(settings.seal_p12_path.read_bytes)
    sealed = await run_in_threadpool(lambda: seal(storage.get(base.storage_key), p12=p12,
                                                  password=settings.seal_p12_password))
    sha = await _add_version(session, storage, document, base.seq + 1, "final", sealed, base.page_count,
                             "Version finale scellée")
    document.status, document.completed_at = "completed", clock.now()
    session.add(Event(tenant_id=document.tenant_id, document_id=document.id, type="completed",
                      created_at=document.completed_at, data={"sha256": sha}))
    await session.flush()
    signers = list((await session.execute(select(Signer).where(
        Signer.document_id == document.id, Signer.role == "signer").order_by(Signer.position))).scalars())
    events = list((await session.execute(select(Event).where(Event.document_id == document.id)
                                         .order_by(Event.created_at))).scalars())
    tenant = await session.get(Tenant, document.tenant_id)
    sent_sha = (await session.execute(select(DocumentVersion.sha256).where(
        DocumentVersion.document_id == document.id, DocumentVersion.kind == "sent")
        .order_by(DocumentVersion.seq.desc()).limit(1))).scalar_one()
    cert = await run_in_threadpool(certificate_pdf, document, signers, events, sha, tenant, sent_sha)
    page_count = await run_in_threadpool(lambda: len(PdfReader(io.BytesIO(cert)).pages))
    await _add_version(session, storage, document, base.seq + 2, "certificate", cert, page_count,
                       "Certificat de preuve")


_BAD_FILENAME = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f]')


def safe_name(name: str, fallback: str) -> str:
    """Usable as a file or folder name: no separators, quotes or control characters."""
    return _BAD_FILENAME.sub("", name).strip() or fallback


async def final_copies(session: AsyncSession, document: Document, storage: Storage) -> list[tuple[str, bytes]]:
    """Attachments of the completion email: sealed PDF and proof certificate."""
    q = select(DocumentVersion).where(DocumentVersion.document_id == document.id,
                                      DocumentVersion.kind.in_(("final", "certificate")))
    keys = {v.kind: v.storage_key for v in (await session.execute(q)).scalars()}
    title = safe_name(document.title, document.ref)
    return [(f"{title} - signé.pdf", await run_in_threadpool(storage.get, keys["final"])),
            ("Certificat de preuve.pdf", await run_in_threadpool(storage.get, keys["certificate"]))]
