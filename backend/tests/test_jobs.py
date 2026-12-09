import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app import jobs
from app.models import Document, DocumentVersion, Event, Tenant
from tests.test_send import send_body

ZERO = {"reminded": 0, "expired": 0, "integrity_errors": 0, "purged": 0}


@pytest.fixture
def daily(app, settings, storage):
    """daily(now, **overrides): run_daily with this test's mailer (outbox) and storage."""
    def run(now, **settings_overrides):
        return jobs.run_daily(now, settings=settings.model_copy(update=settings_overrides),
                              mailer=app.state.mailer, storage=storage)

    return run


async def doc_row(console_session, d) -> Document:
    async with console_session() as s:
        return await s.get(Document, uuid.UUID(d))


async def events_of(console_session, d) -> list[Event]:
    async with console_session() as s:
        q = select(Event).where(Event.document_id == uuid.UUID(d)).order_by(Event.created_at)
        return list((await s.execute(q)).scalars())


async def final_version(versions_of, d):
    return next(v for v in await versions_of(d) if v.kind == "final")


# --- brief ---

async def test_reminder_every_three_days(sent_doc, outbox, frozen_time, daily, console_session):
    token, d = await sent_doc()
    outbox.clear()
    t0 = frozen_time.current
    assert await daily(t0 + timedelta(days=2)) == ZERO
    assert outbox == []
    assert (await daily(t0 + timedelta(days=3)))["reminded"] == 1
    assert [m.to for m in outbox] == ["koffi@x.ci"] and outbox[0].link_token == token
    assert (await doc_row(console_session, d)).last_reminder_at == t0 + timedelta(days=3)
    reminded = [e for e in await events_of(console_session, d) if e.type == "reminded"]
    assert len(reminded) == 1 and reminded[0].ip is None and reminded[0].data == {}
    assert await daily(t0 + timedelta(days=4)) == ZERO
    assert (await daily(t0 + timedelta(days=6)))["reminded"] == 1


async def test_expiry(sent_doc, outbox, frozen_time, daily, console_session, public_client):
    token, d = await sent_doc(expires_at="2026-12-09")
    outbox.clear()
    assert await daily(datetime(2026, 12, 9, 6, tzinfo=UTC)) == ZERO  # still valid all day long
    assert (await daily(datetime(2026, 12, 10, 6, tzinfo=UTC)))["expired"] == 1
    assert (await doc_row(console_session, d)).status == "expired"
    assert [e.type for e in await events_of(console_session, d)][-1] == "expired"
    assert [m.to for m in outbox] == ["member@lesmetis.ci"] and "expiré" in outbox[0].subject
    assert "9 décembre 2026" in outbox[0].html
    r = await (await public_client("lesmetis")).get(f"/api/sign/{token}")
    assert r.status_code == 410
    assert (await daily(datetime(2026, 12, 11, 6, tzinfo=UTC)))["expired"] == 0


async def test_integrity_error_detected(admin_login, completed_doc, storage, versions_of, daily, console_session):
    a = await admin_login("lesmetis")
    d = await completed_doc(a)
    final = await final_version(versions_of, d)
    now = datetime.now(UTC)
    assert (await daily(now))["integrity_errors"] == 0
    (storage.root / final.storage_key).write_bytes(b"%PDF altered")
    assert (await daily(now))["integrity_errors"] == 1
    errors = [e for e in await events_of(console_session, d) if e.type == "integrity_error"]
    assert len(errors) == 1 and errors[0].data["version_id"] == str(final.id)
    assert errors[0].data["expected"] == final.sha256 and errors[0].data["actual"] not in (final.sha256, "missing")


async def test_trash_purge_respects_retention(admin_login, draft_doc, completed_doc, frozen_time, daily, storage,
                                              versions_of, console_session):
    a = await admin_login("lesmetis")
    draft, done = await draft_doc(a), await completed_doc(a)
    keys = [v.storage_key for v in await versions_of(draft)]
    for d in (draft, done):
        assert (await a.delete(f"/api/documents/{d}")).status_code == 204
    t0 = frozen_time.current
    assert (await daily(t0 + timedelta(days=30)))["purged"] == 0
    assert (await daily(t0 + timedelta(days=31)))["purged"] == 1
    assert (await doc_row(console_session, draft)).status == "purged"
    assert not any(storage.exists(k) for k in keys)
    purged = await events_of(console_session, draft)
    assert [e.type for e in purged] == ["purged"] and "user_id" not in purged[0].data
    kept = await doc_row(console_session, done)
    assert kept.status == "completed" and kept.deleted_at is not None  # under retention: stays in the trash
    assert (await daily(t0 + timedelta(days=32)))["purged"] == 0


# --- controller additions ---

async def test_second_run_same_day_does_nothing(sent_doc, outbox, frozen_time, daily):
    await sent_doc()
    outbox.clear()
    day3 = frozen_time.current + timedelta(days=3)
    assert (await daily(day3))["reminded"] == 1
    assert await daily(day3 + timedelta(hours=1)) == ZERO
    assert len(outbox) == 1


async def test_sequential_reminds_only_current_signer(sent_doc, outbox, frozen_time, daily):
    await sent_doc(signers=("koffi@x.ci", "awa@x.ci"), sequential=True)
    outbox.clear()
    assert (await daily(frozen_time.current + timedelta(days=3)))["reminded"] == 1
    assert [m.to for m in outbox] == ["koffi@x.ci"]


async def test_suspended_tenant_gets_no_email(sent_doc, outbox, frozen_time, daily, console_session):
    _, d = await sent_doc()
    outbox.clear()
    t0 = frozen_time.current
    async with console_session() as s:
        await s.execute(update(Tenant).where(Tenant.slug == "lesmetis").values(status="suspended"))
    assert (await daily(t0 + timedelta(days=3)))["reminded"] == 0
    async with console_session() as s:
        await s.execute(update(Document).where(Document.id == uuid.UUID(d)).values(expires_at=t0 + timedelta(days=1)))
    assert (await daily(t0 + timedelta(days=4)))["expired"] == 1  # status still changes, silently
    assert outbox == []


async def test_failing_tenant_does_not_stop_others(sent_doc, make_tenant, outbox, frozen_time, daily, monkeypatch):
    await make_tenant("aaa")  # listed before lesmetis
    await sent_doc()
    outbox.clear()
    real = jobs._expire

    async def boom(session, tenant, now, mails):
        if tenant.slug == "aaa":
            raise RuntimeError("panne")
        return await real(session, tenant, now, mails)

    monkeypatch.setattr(jobs, "_expire", boom)
    assert (await daily(frozen_time.current + timedelta(days=3)))["reminded"] == 1


async def test_certificate_integrity_checked(admin_login, completed_doc, storage, versions_of, daily, console_session):
    a = await admin_login("lesmetis")
    d = await completed_doc(a)
    cert = (await versions_of(d))[-1]
    assert cert.kind == "certificate"
    (storage.root / cert.storage_key).write_bytes(b"%PDF altered")
    assert (await daily(datetime.now(UTC)))["integrity_errors"] == 1
    errors = [e for e in await events_of(console_session, d) if e.type == "integrity_error"]
    assert [e.data["version_id"] for e in errors] == [str(cert.id)]


async def test_missing_and_altered_finals_one_ops_email(admin_login, completed_doc, storage, versions_of, daily,
                                                         outbox, console_session):
    a = await admin_login("lesmetis")
    altered, missing = await completed_doc(a), await completed_doc(a)
    (storage.root / (await final_version(versions_of, altered)).storage_key).write_bytes(b"%PDF altered")
    storage.delete((await final_version(versions_of, missing)).storage_key)
    outbox.clear()
    assert (await daily(datetime.now(UTC), ops_email="ops@soon.ci"))["integrity_errors"] == 2
    ops = [m for m in outbox if m.to == "ops@soon.ci"]
    assert len(ops) == 1 and len(outbox) == 1
    refs = [(await doc_row(console_session, d)).ref for d in (altered, missing)]
    assert all(r in ops[0].html for r in refs) and "missing" in ops[0].html
    assert [e.data["actual"] for e in await events_of(console_session, missing) if e.type == "integrity_error"] \
        == ["missing"]


async def test_older_finals_are_sampled(admin_login, completed_doc, storage, versions_of, daily, outbox):
    a = await admin_login("lesmetis")
    d = await completed_doc(a)
    for v in (await versions_of(d))[-2:]:  # final and certificate: the 1-version sample hits one of them
        (storage.root / v.storage_key).write_bytes(b"%PDF altered")
    outbox.clear()
    later = datetime.now(UTC) + timedelta(days=10)  # the final version is no longer recent: only the sample sees it
    assert (await daily(later))["integrity_errors"] == 1
    assert outbox == []  # ops_email empty: logged, never emailed


def test_cli_prints_counters(monkeypatch, capsys):
    async def fake(now, **_):
        return {**ZERO, "reminded": 2}

    monkeypatch.setattr(jobs, "run_daily", fake)
    assert jobs.main(["daily"]) == 0
    assert '"reminded": 2' in capsys.readouterr().out


async def test_unreadable_file_keeps_expiry_and_reminders(admin_login, draft_doc, completed_doc, storage, versions_of,
                                                         frozen_time, daily, outbox, console_session, monkeypatch):
    a = await admin_login("lesmetis")
    done = await completed_doc(a)
    d = await draft_doc(a)
    r = await a.post(f"/api/documents/{d}/send", json=send_body(["koffi@x.ci"], expires_at="2026-12-09"))
    assert r.status_code == 200, r.text
    key = (await final_version(versions_of, done)).storage_key
    real_get = storage.get
    monkeypatch.setattr(storage, "get", lambda k: (_ for _ in ()).throw(OSError("disque")) if k == key else real_get(k))
    outbox.clear()
    counts = await daily(datetime(2026, 12, 10, 6, tzinfo=UTC), ops_email="ops@soon.ci")
    assert (counts["expired"], counts["integrity_errors"]) == (1, 1)
    assert (await doc_row(console_session, d)).status == "expired"
    assert sorted(m.to for m in outbox) == ["admin@lesmetis.ci", "ops@soon.ci"]
    assert [e.data["actual"] for e in await events_of(console_session, done) if e.type == "integrity_error"]         == ["unreadable"]


async def test_two_percent_of_older_finals_checked(make_tenant, make_document, console_session, daily):
    t = await make_tenant("lesmetis")
    d = await make_document(t)
    old = datetime.now(UTC) - timedelta(days=10)
    async with console_session() as s:  # 100 old finals whose files are all missing: each one checked is an error
        s.add_all(DocumentVersion(tenant_id=t.id, document_id=d.id, seq=i, kind="final", storage_key=f"x/{i}.pdf",
                                  sha256=hashlib.sha256(b"").hexdigest(), page_count=1, created_at=old)
                  for i in range(1, 101))
    assert (await daily(datetime.now(UTC)))["integrity_errors"] == 2
