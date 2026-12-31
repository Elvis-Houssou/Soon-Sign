"""Daily job (06:00 GMT, host scheduler): `python -m app.jobs daily`.

Reminders, expiry, integrity of sealed PDFs, trash purge. The console role only lists tenants; every tenant's work
runs on the RLS-bound app role with app.tenant_id set, so purge_document's tenant guard applies unchanged.
`now` is used for every comparison (tests pass a fixed date); DB clocks are only read by purge_document's retention.
"""
import asyncio
import hashlib
import html
import json
import logging
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select

from app import clock, db
from app.config import Settings
from app.frdates import fr_date
from app.domains import Domains, make_domains
from app.mailer import Mailer, make_mailer, render
from app.models import Document, DocumentVersion, Event, Tenant, User
from app.routers.auth import _send_quietly
from app.routers.custom_domain import refresh_domain
from app.routers.documents import Mail, remind_waiting
from app.routers.org_email import refresh
from app.routers.vault import purge
from app.storage import Storage, make_storage

log = logging.getLogger(__name__)

REMIND_EVERY = timedelta(days=3)
RECENT = timedelta(hours=48)  # covers the previous run even if one day was missed
SAMPLE = 0.02
KINDS = ("final", "certificate")  # the files handed out as evidence

tenant_session = asynccontextmanager(db.get_session)


async def _expire(session, tenant: Tenant, now: datetime, mails: list[Mail]) -> int:
    # Same rule as the signing link's 410: expires_at is the end of the chosen (Abidjan = GMT) day.
    docs = (await session.execute(select(Document).where(Document.status == "sent", Document.expires_at < now)
                                  .with_for_update())).scalars().all()
    for doc in docs:
        doc.status = "expired"
        session.add(Event(tenant_id=doc.tenant_id, document_id=doc.id, type="expired"))
        sender = await session.get(User, doc.created_by)
        mails.append((sender.email, f"« {doc.title} » a expiré",
                      render("expired_notice", tenant=tenant, sender=sender.full_name, title=doc.title, ref=doc.ref,
                             date=fr_date(doc.expires_at))))
    return len(docs)


async def _remind(session, tenant: Tenant, now: datetime, mails: list[Mail], settings: Settings) -> int:
    due = func.coalesce(Document.last_reminder_at, Document.sent_at) <= now - REMIND_EVERY
    docs = (await session.execute(select(Document).where(Document.status == "sent", due)
                                  .with_for_update())).scalars().all()
    sent = 0
    for doc in docs:
        reminders = await remind_waiting(session, settings, tenant, await session.get(User, doc.created_by), doc, now,
                                         {})
        mails += reminders
        sent += len(reminders)
    return sent


async def _hash(storage: Storage, key: str) -> str:
    try:
        if not await run_in_threadpool(storage.exists, key):
            return "missing"
        return hashlib.sha256(await run_in_threadpool(storage.get, key)).hexdigest()
    except Exception:
        log.exception("Intégrité : lecture impossible de %s", key)
        return "unreadable"


async def _integrity(tenant: Tenant, now: datetime, storage: Storage, problems: list[str]) -> int:
    """Own transaction, after expiry/reminders committed: a storage failure never rolls those back."""
    found: list[str] = []
    async with tenant_session(tenant.id) as s:
        q = select(DocumentVersion, Document.ref).join(Document, Document.id == DocumentVersion.document_id).where(
            DocumentVersion.kind.in_(KINDS))
        old = DocumentVersion.created_at < now - RECENT
        recent = (await s.execute(q.where(~old))).all()
        n_old = (await s.execute(select(func.count()).select_from(DocumentVersion).where(
            DocumentVersion.kind.in_(KINDS), old))).scalar_one()
        k = max(1, round(n_old * SAMPLE)) if n_old else 0
        sample = (await s.execute(q.where(old).order_by(func.random()).limit(k))).all() if k else []
        for version, ref in recent + sample:
            actual = await _hash(storage, version.storage_key)
            if actual == version.sha256:
                continue
            s.add(Event(tenant_id=version.tenant_id, document_id=version.document_id, type="integrity_error",
                        data={"version_id": str(version.id), "expected": version.sha256, "actual": actual}))
            found.append(f"{tenant.slug} {ref} version {version.id} : attendu {version.sha256}, obtenu {actual}")
            log.error("Intégrité : %s", found[-1])
    problems += found  # only once the events are committed
    return len(found)


async def _purge_trash(tenant: Tenant, now: datetime, settings: Settings, storage: Storage) -> int:
    async with tenant_session(tenant.id) as s:
        ids = (await s.execute(select(Document.id).where(
            Document.status != "purged", Document.deleted_at < now - timedelta(days=settings.trash_days)))).scalars().all()
    purged = 0
    for doc_id in ids:
        try:
            async with tenant_session(tenant.id) as s:  # purge commits: one transaction per document
                doc = (await s.execute(select(Document).where(Document.id == doc_id).with_for_update())).scalar_one()
                await purge(s, storage, doc, {})
            purged += 1
        except HTTPException as e:
            if e.status_code != 409:  # 409: still under retention, stays in the trash
                log.error("Purge impossible du document %s : %s", doc_id, e.detail)
        except Exception:
            log.exception("Purge impossible du document %s", doc_id)
    return purged


async def _mail_domain(tenant: Tenant, mailer: Mailer) -> None:
    """The organisation's DNS records appeared or disappeared since yesterday, without anyone opening the page."""
    try:
        async with tenant_session(tenant.id) as s:
            row = (await s.execute(select(Tenant).where(Tenant.id == tenant.id).with_for_update())).scalar_one()
            if row.mail_domain_id:
                await refresh(row, mailer)
    except Exception:
        log.exception("Vérification du domaine d'envoi impossible pour %s", tenant.slug)


async def _custom_domain(tenant: Tenant, domains: Domains) -> None:
    """Their address started or stopped working: new links follow, without anyone opening the page."""
    try:
        async with tenant_session(tenant.id) as s:
            row = (await s.execute(select(Tenant).where(Tenant.id == tenant.id).with_for_update())).scalar_one()
            if row.custom_domain_id:
                await refresh_domain(row, domains)
    except Exception:
        log.exception("Vérification de l'adresse personnalisée impossible pour %s", tenant.slug)


async def _tenant(tenant: Tenant, now: datetime, settings: Settings, mailer: Mailer, storage: Storage,
                  domains: Domains | None, counts: dict[str, int], problems: list[str]) -> None:
    mails: list[Mail] = []
    active = tenant.status != "suspended"  # a suspended account still expires documents, but sends no email
    async with tenant_session(tenant.id) as s:
        expired = await _expire(s, tenant, now, mails)
        reminded = await _remind(s, tenant, now, mails, settings) if active else 0
    counts["expired"] += expired
    counts["reminded"] += reminded
    # Committed above: no email for a row that could still roll back.
    for to, subject, body, *rest in mails if active else []:
        await _send_quietly(mailer, to, subject, body, tenant, *rest)
    if tenant.mail_domain_id:
        await _mail_domain(tenant, mailer)
    if domains and tenant.custom_domain_id:
        await _custom_domain(tenant, domains)
    counts["integrity_errors"] += await _integrity(tenant, now, storage, problems)
    counts["purged"] += await _purge_trash(tenant, now, settings, storage)


async def run_daily(now: datetime, *, settings: Settings | None = None, mailer: Mailer | None = None,
                    storage: Storage | None = None, domains: Domains | None = None) -> dict[str, int]:
    settings = settings or Settings()
    mailer, storage = mailer or make_mailer(settings), storage or make_storage(settings)
    domains = domains or make_domains(settings)
    async with asynccontextmanager(db.console_session)() as s:
        tenants = (await s.execute(select(Tenant).order_by(Tenant.slug))).scalars().all()
    counts = {"reminded": 0, "expired": 0, "integrity_errors": 0, "purged": 0}
    problems: list[str] = []
    for tenant in tenants:
        try:
            await _tenant(tenant, now, settings, mailer, storage, domains, counts, problems)
        except Exception:
            log.exception("Tâche quotidienne : échec pour l'entreprise %s", tenant.slug)
    if problems and settings.ops_email:
        body = "<p>Écarts d'intégrité détectés :</p><ul>" + "".join(
            f"<li>{html.escape(p)}</li>" for p in problems) + "</ul>"
        # transient Tenant: Mailer.send only reads it for the sender name, never stored
        await _send_quietly(mailer, settings.ops_email, f"Soon Sign : {len(problems)} écart(s) d'intégrité", body,
                            Tenant(app_name="Soon Sign"))
    return counts


async def _daily() -> dict[str, int]:
    settings = Settings()
    db.configure(settings)
    try:
        return await run_daily(clock.now(), settings=settings)
    finally:
        await db.dispose()


def main(argv: list[str]) -> int:
    if argv != ["daily"]:
        print("Usage : python -m app.jobs daily", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(asyncio.run(_daily())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
