import asyncio
import base64
import io
import uuid
from contextlib import asynccontextmanager

import httpx
import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import func, select

from app import db
from app.models import Document, DocumentVersion, Event, Signer
from app.services import signing
from app.security import hash_token
from tests.test_send import send_body


def _console():
    return asynccontextmanager(db.console_session)()


async def last_event(doc, type_: str) -> Event:
    async with _console() as s:
        q = select(Event).where(Event.document_id == uuid.UUID(doc), Event.type == type_).order_by(Event.created_at.desc())
        return (await s.execute(q.limit(1))).scalar_one()


async def count_versions(doc, kind: str) -> int:
    async with _console() as s:
        q = select(func.count()).where(DocumentVersion.document_id == uuid.UUID(doc), DocumentVersion.kind == kind)
        return (await s.execute(q)).scalar_one()


async def doc_status(doc) -> str:
    async with _console() as s:
        return (await s.get(Document, uuid.UUID(doc))).status


async def signer_of(token) -> Signer:
    async with _console() as s:
        return (await s.execute(select(Signer).where(Signer.token_hash == hash_token(token)))).scalar_one()


@pytest.fixture
def sent_doc(member_login, draft_doc):
    """sent_doc(level, signers, sequential, **send_overrides) -> (first signer's link token, document id)."""
    async def make(level="advanced", signers=("koffi@x.ci",), sequential=True, **overrides):
        c = await member_login("lesmetis")
        d = await draft_doc(c)
        r = await c.post(f"/api/documents/{d}/send",
                         json=send_body(list(signers), sequential=sequential, signature_level=level, **overrides))
        assert r.status_code == 200, r.text
        make.sign_urls = [s["sign_url"] for s in r.json()["signers"]]
        return make.sign_urls[0].rsplit("/", 1)[1], d

    return make


@pytest.fixture
async def public_client(app):
    """public_client(slug): anonymous client on an existing tenant's host."""
    clients = []

    async def make(slug: str) -> httpx.AsyncClient:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"https://{slug}.soonsign.ci")
        clients.append(c)
        return c

    yield make
    for c in clients:
        await c.aclose()


@pytest.fixture
def put_in_state():
    async def put(doc, token, state):
        async with _console() as s:
            if state == "signed":
                (await s.execute(select(Signer).where(Signer.token_hash == hash_token(token)))).scalar_one().status = state
            else:
                (await s.get(Document, uuid.UUID(doc))).status = state

    return put


def _png(w=200, h=80, fmt="PNG") -> str:
    buf = io.BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", (w, h), "#1B2FB3").save(buf, fmt)
    return base64.b64encode(buf.getvalue()).decode()


SIMPLE = {"approved": True, "full_name": "K", "place": "A", "typed_name": "K"}


# --- brief ---

async def test_full_advanced_signature(sent_doc, public_client, outbox):
    url_token, doc = await sent_doc(level="advanced", signers=["koffi@x.ci"])
    c = await public_client("lesmetis")
    assert (await c.get(f"/api/sign/{url_token}")).json()["document"]["page_count"] == 4
    await c.post(f"/api/sign/{url_token}/viewed", json={"page": 1})
    await c.post(f"/api/sign/{url_token}/otp")
    code = outbox[-1].otp_code
    r = await c.post(f"/api/sign/{url_token}/sign", json={"approved": True, "full_name": "Koffi Yao", "place": "Abidjan", "typed_name": "Koffi Yao", "otp": code})
    assert r.status_code == 200
    ev = await last_event(doc, "signed")
    assert ev.data["skipped_reading"] is True and ev.data["pages_viewed"] == [1]
    assert ev.data == {"pages_viewed": [1], "page_count": 4, "skipped_reading": True, "method": "type",
                       "level": "advanced", "full_name": "Koffi Yao", "place": "Abidjan"}
    assert await doc_status(doc) == "completed"


async def test_approval_required(sent_doc, public_client):
    t, _ = await sent_doc(level="simple"); c = await public_client("lesmetis")
    r = await c.post(f"/api/sign/{t}/sign", json={"approved": False, "full_name": "K", "place": "A", "typed_name": "K"})
    assert r.status_code == 422
    assert r.json()["detail"] == "Cochez « Lu et approuvé » pour signer"


async def test_otp_attempts_limited(sent_doc, public_client):  # Review Focus 4
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    await c.post(f"/api/sign/{t}/otp")
    body = {"approved": True, "full_name": "K", "place": "A", "typed_name": "K", "otp": "000000"}
    rs = [await c.post(f"/api/sign/{t}/sign", json=body) for _ in range(5)]
    codes = [r.status_code for r in rs]
    assert codes == [400, 400, 400, 400, 429]
    assert rs[0].json()["detail"] == "Code incorrect"
    assert rs[4].json()["detail"] == "Trop d'essais. Demandez un nouveau code."
    # the code is gone: even a further try is refused until a new one is requested
    r = await c.post(f"/api/sign/{t}/sign", json=body)
    assert r.status_code == 400 and r.json()["detail"] == "Demandez d'abord un code"


async def test_otp_expired(sent_doc, public_client, outbox, frozen_time):
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    await c.post(f"/api/sign/{t}/otp"); frozen_time.tick(minutes=11)
    r = await c.post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "K", "place": "A", "typed_name": "K", "otp": outbox[-1].otp_code})
    assert r.json()["detail"] == "Code expiré"


async def test_double_submit_signs_once(sent_doc, public_client, monkeypatch):  # Review Focus 2
    t, doc = await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=False); c = await public_client("lesmetis")
    # Both requests must be past the link checks before either takes the lock, so the lock is what decides.
    arrived, both = [], asyncio.Event()
    real_lock = signing.lock_document

    async def lock_after_both(session, document_id):
        arrived.append(1)
        if len(arrived) == 2:
            both.set()
        await asyncio.wait_for(both.wait(), 5)
        return await real_lock(session, document_id)

    monkeypatch.setattr(signing, "lock_document", lock_after_both)
    body = {"approved": True, "full_name": "K", "place": "A", "typed_name": "K"}
    r1, r2 = await asyncio.gather(c.post(f"/api/sign/{t}/sign", json=body), c.post(f"/api/sign/{t}/sign", json=body))
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    assert "Signature déjà en cours ou terminée" in (r1.text + r2.text)
    assert await count_versions(doc, kind="signed") == 1


@pytest.mark.parametrize("state,msg", [("signed", "Vous avez déjà signé ce document"), ("cancelled", "Ce document a été annulé"),
                                       ("expired", "Ce document a expiré"), ("refused", "Ce document a été refusé")])
async def test_dead_links_return_410(sent_doc, public_client, put_in_state, state, msg):  # Review Focus 3
    t, doc = await sent_doc(level="simple"); await put_in_state(doc, t, state)
    r = await (await public_client("lesmetis")).get(f"/api/sign/{t}")
    assert r.status_code == 410 and r.json()["detail"] == msg


async def test_sequential_notifies_next(sent_doc, public_client, outbox):
    t1, doc = await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=True)
    await (await public_client("lesmetis")).post(f"/api/sign/{t1}/sign", json={"approved": True, "full_name": "A", "place": "Abidjan", "typed_name": "A"})
    assert outbox[-1].to == "b@x.ci"
    assert outbox[-1].link_token == sent_doc.sign_urls[1].rsplit("/", 1)[1]
    assert outbox[-2].to == "member@lesmetis.ci" and outbox[-2].subject == "A a signé « Contrat de prestation »"
    b = await signer_of(outbox[-1].link_token)
    assert b.status == "notified" and await doc_status(doc) == "sent"


async def test_refuse(sent_doc, public_client, outbox):
    t, doc = await sent_doc(level="simple"); c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/refuse", json={"reason": "Montant faux"})).status_code == 200
    assert (await doc_status(doc)) == "refused" and "refusé" in outbox[-1].subject
    assert outbox[-1].to == "member@lesmetis.ci"
    ev = await last_event(doc, "refused")
    assert ev.data == {"reason": "Montant faux"} and ev.ip is not None


# --- controller additions ---

async def test_refuse_reason_too_short(sent_doc, public_client):
    t, doc = await sent_doc(level="simple"); c = await public_client("lesmetis")
    r = await c.post(f"/api/sign/{t}/refuse", json={"reason": " Non "})
    assert r.status_code == 422 and await doc_status(doc) == "sent"


async def test_get_details_and_opened_once(sent_doc, public_client):
    t, doc = await sent_doc(level="simple", signers=["koffi@x.ci"]); c = await public_client("lesmetis")
    body = (await c.get(f"/api/sign/{t}", headers={"X-Forwarded-For": "41.66.10.5, 10.0.0.1",
                                                     "User-Agent": "Navigateur-Test"})).json()
    assert body["signer"] == {"full_name": "Signataire 1", "email_masked": "k***@x.ci"}
    assert body["sender"] == {"full_name": "Collaborateur Test"}
    assert body["tenant"] == {"app_name": "Soon Sign", "color": "#6E3FA3", "mono": "LE", "logo_url": None}
    assert body["document"]["signature_level"] == "simple" and body["document"]["ref"].startswith("SS-")
    await c.get(f"/api/sign/{t}")
    ev = await last_event(doc, "opened")
    assert str(ev.ip) == "127.0.0.1" and ev.user_agent == "Navigateur-Test"  # forged X-Forwarded-For ignored
    async with _console() as s:
        n = (await s.execute(select(func.count()).where(Event.document_id == uuid.UUID(doc), Event.type == "opened"))).scalar_one()
    assert n == 1 and (await signer_of(t)).status == "opened"


async def test_unknown_and_cross_tenant_tokens_404(sent_doc, public_client, make_tenant):
    t, _ = await sent_doc(level="simple")
    await make_tenant("autre")
    for slug, token in (("lesmetis", "inconnu"), ("autre", t)):
        r = await (await public_client(slug)).get(f"/api/sign/{token}")
        assert r.status_code == 404 and r.json()["detail"] == "Lien invalide"


async def test_cc_token_404(sent_doc, public_client, settings):
    from app.security import signer_link_token

    _, doc = await sent_doc(level="simple", signers=["a@x.ci", "cc@x.ci"], sequential=False)
    async with _console() as s:
        cc = (await s.execute(select(Signer).where(Signer.email == "cc@x.ci"))).scalar_one()
        cc.role = "cc"
    r = await (await public_client("lesmetis")).get(f"/api/sign/{signer_link_token(cc.id, settings)}")
    assert r.status_code == 404 and r.json()["detail"] == "Lien invalide"


async def test_out_of_turn_409(sent_doc, public_client):
    await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=True)
    t2 = sent_doc.sign_urls[1].rsplit("/", 1)[1]
    c = await public_client("lesmetis")
    msg = "Ce n'est pas encore votre tour de signer. Vous recevrez un email."
    for r in (await c.get(f"/api/sign/{t2}"), await c.post(f"/api/sign/{t2}/sign", json=SIMPLE)):
        assert r.status_code == 409 and r.json()["detail"] == msg


async def test_expired_by_date_410(sent_doc, public_client, frozen_time):
    t, _ = await sent_doc(level="simple")
    frozen_time.tick(days=60)
    r = await (await public_client("lesmetis")).get(f"/api/sign/{t}")
    assert r.status_code == 410 and r.json()["detail"] == "Ce document a expiré"


async def test_otp_resend_rate_limited(sent_doc, public_client, outbox, frozen_time):
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
    first = outbox[-1].otp_code
    assert first and outbox[-1].to == "koffi@x.ci"
    r = await c.post(f"/api/sign/{t}/otp")
    assert r.status_code == 429 and r.json()["detail"] == "Patientez une minute avant de demander un nouveau code."
    frozen_time.tick(seconds=61)
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204


async def test_otp_refused_for_simple_level(sent_doc, public_client):
    t, _ = await sent_doc(level="simple"); c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 400


async def test_advanced_sign_without_code(sent_doc, public_client):
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    r = await c.post(f"/api/sign/{t}/sign", json=SIMPLE)
    assert r.status_code == 400 and r.json()["detail"] == "Demandez d'abord un code"


async def test_viewed_rejects_out_of_range_and_dedups(sent_doc, public_client):
    t, _ = await sent_doc(level="simple"); c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/viewed", json={"page": 5})).status_code == 422
    for p in (2, 2, 1):
        assert (await c.post(f"/api/sign/{t}/viewed", json={"page": p})).is_success
    assert (await signer_of(t)).pages_viewed == [2, 1]
    async with _console() as s:
        pages = (await s.execute(select(Event.data).where(Event.type == "page_viewed").order_by(Event.created_at))).scalars()
        assert [d["page"] for d in pages] == [2, 1]  # the re-post of page 2 adds no event


async def test_png_signature(sent_doc, public_client, versions_of, storage):
    t, doc = await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=False, initials_each_page=True)
    c = await public_client("lesmetis")
    base = {"approved": True, "full_name": "Awa Koné", "place": "Abidjan"}
    for bad in (_png(fmt="JPEG"), _png(w=2001), "pas du base64!", base64.b64encode(b"\x89PNG\r\n\x1a\nxx").decode()):
        r = await c.post(f"/api/sign/{t}/sign", json={**base, "signature_png_b64": bad})
        assert r.status_code == 422 and r.json()["detail"] == "Signature invalide"
    r = await c.post(f"/api/sign/{t}/sign", json={**base, "signature_png_b64": _png(), "typed_name": "Awa"})
    assert r.status_code == 422
    r = await c.post(f"/api/sign/{t}/sign", json={**base, "signature_png_b64": _png()})
    assert r.status_code == 200, r.text
    v = (await versions_of(doc))[-1]
    assert (v.kind, v.label, v.page_count) == ("signed", "Signée par Awa Koné", 4)
    pdf = storage.get(v.storage_key)
    assert "AK" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    assert (await last_event(doc, "signed")).data["method"] == "draw"


async def test_pdf_returns_latest_version(sent_doc, public_client, versions_of, storage):
    t, doc = await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=False)
    c = await public_client("lesmetis")
    await c.post(f"/api/sign/{t}/sign", json=SIMPLE)
    t2 = sent_doc.sign_urls[1].rsplit("/", 1)[1]
    r = await c.get(f"/api/sign/{t2}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content == storage.get((await versions_of(doc))[-1].storage_key)


async def test_otp_daily_cap(sent_doc, public_client, outbox, frozen_time):
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    for _ in range(5):
        assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
        frozen_time.tick(seconds=61)
    r = await c.post(f"/api/sign/{t}/otp")
    assert r.status_code == 429 and r.json()["detail"] == "Trop de codes demandés aujourd'hui. Réessayez demain."
    frozen_time.tick(hours=24)
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
