import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import Document, Event, Signer
from app.security import hash_token, signer_link_token


def send_body(emails, sequential=True, placement="auto", **overrides):
    signers = [{"full_name": f"Signataire {i}", "email": e, "role": "signer"} for i, e in enumerate(emails, 1)]
    return {"signers": signers, "signature_level": "advanced", "placement": placement, "sequential": sequential,
            "initials_each_page": False, "message": "Merci de signer.",
            "expires_at": (date.today() + timedelta(days=14)).isoformat(), "folder_id": None, **overrides}


async def signers_of(console_session, d):
    async with console_session() as s:
        q = select(Signer).where(Signer.document_id == uuid.UUID(d)).order_by(Signer.position)
        return list((await s.execute(q)).scalars())


async def events_of(console_session, d):
    async with console_session() as s:
        q = select(Event).where(Event.document_id == uuid.UUID(d)).order_by(Event.created_at)
        return [e.type for e in (await s.execute(q)).scalars()]


async def test_send_sequential_notifies_first_only(member_login, draft_doc, outbox):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=True))
    assert r.json()["status"] == "sent"
    assert [m.to for m in outbox] == ["a@x.ci"]
    assert r.json()["signers"][0]["sign_url"].startswith("https://lesmetis.soonsign.com/s/")


async def test_send_parallel_notifies_all(member_login, draft_doc, outbox):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=False))
    assert sorted(m.to for m in outbox) == ["a@x.ci", "b@x.ci"]


async def test_cannot_send_twice(member_login, draft_doc):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))
    assert r.status_code == 409 and r.json()["detail"] == "Ce document a déjà été envoyé"


async def test_manual_placement_requires_field(member_login, draft_doc):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    body = send_body(["a@x.ci"], placement="manual")
    assert (await c.post(f"/api/documents/{d}/send", json=body)).status_code == 422


async def test_send_persists_signers_version_and_event(member_login, draft_doc, outbox, versions_of,
                                                       console_session, storage, settings):
    c = await member_login("lesmetis"); d = await draft_doc(c, "Bail commercial")
    c.app_settings = settings
    body = send_body(["koffi@x.ci", "awa@x.ci"], sequential=True, placement="manual", signature_level="simple")
    body["signers"][0]["field"] = {"page": 4, "x": 0.55, "y": 0.80, "w": 0.36, "h": 0.13}
    body["signers"][1]["field"] = {"page": 4, "x": 0.05, "y": 0.80, "w": 0.36, "h": 0.13}
    r = await c.post(f"/api/documents/{d}/send", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == d
    assert [(s["full_name"], s["status"]) for s in r.json()["signers"]] == [
        ("Signataire 1", "notified"), ("Signataire 2", "pending")]
    s1, s2 = await signers_of(console_session, d)
    assert (s1.position, s1.status, s2.position, s2.status) == (1, "notified", 2, "pending")
    # Deterministic links: signer 2 already has the URL Task 9/10 will email when their turn comes.
    for api, row in zip(r.json()["signers"], (s1, s2)):
        token = signer_link_token(row.id, c.app_settings)
        assert api["sign_url"] == f"https://lesmetis.soonsign.com/s/{token}" and row.token_hash == hash_token(token)
    assert (s1.field_page, s1.field_x, s1.field_w) == (4, 0.55, 0.36)
    # The plain token is only in the response and the email; the database keeps its hash.
    [mail] = outbox
    token = r.json()["signers"][0]["sign_url"].rsplit("/", 1)[1]
    assert mail.link_token == token and hash_token(token) == s1.token_hash
    assert mail.subject == "Soon Sign : Collaborateur Test vous invite à signer « Bail commercial »"
    assert "Ouvrir le document" in mail.html and "avec Soon Sign" in mail.html
    async with console_session() as s:
        doc = await s.get(Document, uuid.UUID(d))
    assert (doc.status, doc.signature_level, doc.placement, doc.sequential) == ("sent", "simple", "manual", True)
    assert doc.sent_at is not None and doc.expires_at.date() == date.today() + timedelta(days=14)
    original, sent = await versions_of(d)
    assert (sent.seq, sent.kind, sent.sha256, sent.page_count) == (2, "sent", original.sha256, 4)
    assert storage.get(sent.storage_key) == storage.get(original.storage_key)
    assert await events_of(console_session, d) == ["created", "sent"]


async def test_email_sent_only_after_commit(app, member_login, draft_doc, outbox, app_session, monkeypatch):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    mailer, seen = app.state.mailer, []
    original_send = mailer.send

    async def checking_send(to, *args, **kwargs):
        async with app_session(c.tenant.id) as s:  # fresh transaction: sees only committed rows
            seen.append(await s.scalar(select(Signer.status).where(Signer.email == to)))
        await original_send(to, *args, **kwargs)

    monkeypatch.setattr(mailer, "send", checking_send)
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=False))
    assert seen == ["notified", "notified"] and len(outbox) == 2


async def test_mail_failure_is_logged_not_raised(app, member_login, draft_doc, monkeypatch, console_session):
    c = await member_login("lesmetis"); d = await draft_doc(c)

    async def broken(*args, **kwargs):
        raise RuntimeError("fournisseur indisponible")

    monkeypatch.setattr(app.state.mailer, "send", broken)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))
    assert r.status_code == 200
    assert [s.status for s in await signers_of(console_session, d)] == ["notified"]


async def test_cc_gets_no_link(member_login, draft_doc, outbox, console_session):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    body = send_body(["a@x.ci"], sequential=False)
    body["signers"].insert(0, {"full_name": "Copie", "email": "cc@x.ci", "role": "cc"})
    r = await c.post(f"/api/documents/{d}/send", json=body)
    assert [(s["full_name"], s["status"], s["sign_url"] is None) for s in r.json()["signers"]] == [
        ("Copie", "pending", True), ("Signataire 1", "notified", False)]
    assert [m.to for m in outbox] == ["a@x.ci", "cc@x.ci"]  # the cc is told, without any link
    assert outbox[1].link_token is None
    assert [s.role for s in await signers_of(console_session, d)] == ["cc", "signer"]


def _field(**kw):
    return {"page": 4, "x": 0.5, "y": 0.8, "w": 0.3, "h": 0.1, **kw}


@pytest.mark.parametrize("change, detail", [
    (lambda b: b["signers"][0].update(role="cc"), "Ajoutez au moins un signataire"),
    (lambda b: b["signers"][0].update(full_name="   "), "Le nom de chaque destinataire est obligatoire"),
    (lambda b: b["signers"][0].update(email="pas-un-email"), "Adresse email invalide : pas-un-email"),
    (lambda b: b["signers"].append({"full_name": "Bis", "email": "A@X.ci"}),
     "Chaque destinataire doit avoir une adresse email différente"),
    (lambda b: b.update(placement="manual"), "Placez le champ de signature de chaque signataire"),
    (lambda b: b["signers"][0].update(field=_field(page=5)), "Emplacement de signature invalide"),
    (lambda b: b["signers"][0].update(field=_field(page=0)), "Emplacement de signature invalide"),
    (lambda b: b["signers"][0].update(field=_field(x=0.8)), "Emplacement de signature invalide"),
    (lambda b: b["signers"][0].update(field=_field(y=-0.1)), "Emplacement de signature invalide"),
    (lambda b: b["signers"][0].update(field=_field(h=0.3)), "Emplacement de signature invalide"),
    (lambda b: b.update(expires_at="2026-12-08"), "La date d'expiration doit être postérieure à aujourd'hui"),
    (lambda b: b.update(signature_level="qualifiee"), "Données invalides"),
    (lambda b: b.update(placement="libre"), "Données invalides"),
    (lambda b: b.update(signers=[]), "Données invalides"),
])
async def test_send_validation(member_login, draft_doc, outbox, frozen_time, change, detail):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    body = send_body(["a@x.ci"])
    change(body)
    r = await c.post(f"/api/documents/{d}/send", json=body)
    assert (r.status_code, r.json()["detail"]) == (422, detail)
    assert outbox == []
    assert (await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))).status_code == 200


async def test_send_unknown_folder(member_login, draft_doc):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"], folder_id=str(uuid.uuid4())))
    assert (r.status_code, r.json()["detail"]) == (404, "Dossier introuvable")


async def test_send_other_tenant_document_is_404(member_login, draft_doc, outbox):
    owner = await member_login("lesmetis"); d = await draft_doc(owner)
    intruder = await member_login("autre")
    for action, body in (("send", send_body(["a@x.ci"])), ("remind", None), ("cancel", None)):
        r = await intruder.post(f"/api/documents/{d}/{action}", json=body)
        assert (r.status_code, r.json()["detail"]) == (404, "Document introuvable")
    assert (await intruder.post(f"/api/documents/{uuid.uuid4()}/send", json=send_body(["a@x.ci"]))).status_code == 404
    assert outbox == []


async def test_remind_resends_same_link_to_waiting_signers(member_login, draft_doc, outbox, console_session):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=True))
    s1_before, _ = await signers_of(console_session, d)
    r = await c.post(f"/api/documents/{d}/remind")
    assert r.status_code == 200 and r.json() == {"reminded": 1}
    assert [m.to for m in outbox] == ["a@x.ci", "a@x.ci"]
    assert outbox[1].link_token == outbox[0].link_token  # the first link keeps working
    s1, _ = await signers_of(console_session, d)
    assert s1.token_hash == s1_before.token_hash == hash_token(outbox[1].link_token)
    assert await events_of(console_session, d) == ["created", "sent", "reminded"]
    async with console_session() as s:
        assert (await s.get(Document, uuid.UUID(d))).last_reminder_at is not None
        ev = (await s.execute(select(Event).where(Event.document_id == uuid.UUID(d), Event.type == "reminded"))
              ).scalar_one()
    assert ev.signer_id == s1.id and ev.user_agent is not None


def test_signer_link_token_is_deterministic(settings):
    sid = uuid.uuid4()
    token = signer_link_token(sid, settings)
    assert token == signer_link_token(sid, settings) != signer_link_token(uuid.uuid4(), settings)
    assert "=" not in token and len(token) == 43


async def test_remind_requires_sent_document(member_login, draft_doc, outbox):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/remind")
    assert (r.status_code, r.json()["detail"]) == (409, "Ce document n'est pas en cours de signature")
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))
    await c.post(f"/api/documents/{d}/cancel")
    assert (await c.post(f"/api/documents/{d}/remind")).status_code == 409
    assert len(outbox) == 1


async def test_cancel(member_login, draft_doc, outbox, console_session):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/cancel")
    assert (r.status_code, r.json()["detail"]) == (409, "Ce document ne peut plus être annulé")
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))
    r = await c.post(f"/api/documents/{d}/cancel")
    assert r.status_code == 200 and r.json() == {"id": d, "status": "cancelled"}
    assert (await c.post(f"/api/documents/{d}/cancel")).status_code == 409
    assert len(outbox) == 1
    assert await events_of(console_session, d) == ["created", "sent", "cancelled"]
    async with console_session() as s:
        ev = (await s.execute(select(Event).where(Event.document_id == uuid.UUID(d), Event.type == "cancelled"))
              ).scalar_one()
    assert ev.user_agent is not None


# --- canal, mode, copies, collègues en suivi ---

def _link_signer(**kw):
    return {"full_name": "Awa Traoré", "phone": "+225 07 01 02 03 04", "role": "signer", "channel": "link", **kw}


async def test_link_signer_without_email_gets_no_mail(member_login, draft_doc, outbox, console_session):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body([], signers=[_link_signer()], sequential=False))
    assert r.status_code == 200, r.text
    assert r.json()["signers"][0]["sign_url"].startswith("https://lesmetis.soonsign.com/s/")
    assert outbox == []
    [s] = await signers_of(console_session, d)
    assert (s.channel, s.email, s.phone, s.status) == ("link", None, "+225 07 01 02 03 04", "notified")


async def test_mode_is_saved(member_login, draft_doc, console_session):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    assert (await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"], mode="receipt"))).status_code == 200
    async with console_session() as s:
        assert (await s.get(Document, uuid.UUID(d))).mode == "receipt"


@pytest.mark.parametrize("signers, detail", [
    ([_link_signer(phone=None)], "Indiquez le numéro de téléphone de Awa Traoré pour lui envoyer le lien"),
    ([_link_signer(phone="12")], "Numéro de téléphone invalide : 12"),
    ([_link_signer(), {"full_name": "Copie", "role": "cc"}], "Adresse email invalide : "),
    ([_link_signer(email="pas-un-email")], "Adresse email invalide : pas-un-email"),
    ([{"full_name": "Koffi", "role": "signer"}], "Adresse email invalide : "),
])
async def test_channel_validation(member_login, draft_doc, outbox, signers, detail):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body([], signers=signers))
    assert (r.status_code, r.json()["detail"]) == (422, detail)


async def test_link_signers_without_email_are_not_duplicates(member_login, draft_doc):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    body = send_body([], signers=[_link_signer(), _link_signer(full_name="Koffi", phone="0708091011")])
    assert (await c.post(f"/api/documents/{d}/send", json=body)).status_code == 200


async def test_cc_is_told_at_send_without_link(member_login, draft_doc, outbox):
    c = await member_login("lesmetis"); d = await draft_doc(c, "Contrat de travail")
    body = send_body(["a@x.ci"], sequential=False)
    body["signers"].append({"full_name": "Responsable RH", "email": "rh@x.ci", "role": "cc"})
    assert (await c.post(f"/api/documents/{d}/send", json=body)).status_code == 200
    cc = [m for m in outbox if m.to == "rh@x.ci"]
    assert len(cc) == 1 and cc[0].link_token is None
    assert cc[0].subject == "Soon Sign : Collaborateur Test vous a mis en copie de « Contrat de travail »"
    assert "Signataire 1" in cc[0].html


async def test_watchers_are_saved(member_login, draft_doc, make_user, console_session):
    from app.models import DocumentWatcher
    c = await member_login("lesmetis"); d = await draft_doc(c)
    colleague = await make_user(c.tenant, "collegue@lesmetis.ci", None, full_name="Marie Konan")
    body = send_body(["a@x.ci"], watchers=[str(colleague.id), str(colleague.id)])
    assert (await c.post(f"/api/documents/{d}/send", json=body)).status_code == 200
    async with console_session() as s:
        rows = (await s.execute(select(DocumentWatcher).where(DocumentWatcher.document_id == uuid.UUID(d)))).scalars().all()
    assert [w.user_id for w in rows] == [colleague.id]


async def test_watchers_must_be_active_colleagues(member_login, draft_doc, make_user, console_session):
    from datetime import UTC, datetime
    from app.models import User
    c = await member_login("lesmetis"); d = await draft_doc(c)
    other = await member_login("autre")
    gone = await make_user(c.tenant, "parti@lesmetis.ci", None)
    async with console_session() as s:
        (await s.get(User, gone.id)).disabled_at = datetime.now(UTC)
    for bad in (other.user.id, gone.id, c.user.id, uuid.uuid4()):
        r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"], watchers=[str(bad)]))
        assert (r.status_code, r.json()["detail"]) == (422, "Collègue introuvable ou désactivé")


def test_link_origin_for_local_testing():
    from app.config import Settings
    from app.models import Tenant
    from app.routers.auth import _link
    t = Tenant(slug="emetis")
    assert _link(Settings(), t, "s", "tok") == "https://emetis.soonsign.com/s/tok"
    assert _link(Settings(link_origin="http://{slug}.localhost:3000"), t, "s", "tok") == "http://emetis.localhost:3000/s/tok"
