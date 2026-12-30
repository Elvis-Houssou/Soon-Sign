"""Collègues en suivi (lecture seule, notifications) et suivi sur la liste des documents."""
import uuid

from tests.test_send import send_body

SIGN = {"approved": True, "full_name": "Koffi Yao", "place": "Abidjan", "typed_name": "Koffi Yao"}


async def _colleague(public_client, make_user, c, email="marie@lesmetis.ci"):
    """Logged-in colleague of c's tenant."""
    other = await public_client("lesmetis")
    other.user = await make_user(c.tenant, email, "motdepasse-test", full_name="Marie Konan")
    assert (await other.post("/api/auth/login", json={"email": email, "password": "motdepasse-test"})).status_code == 204
    return other


async def _sent(c, draft_doc, watchers=(), emails=("koffi@x.ci",), sequential=True, **kw):
    d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(list(emails), sequential=sequential,
                                                                signature_level="simple", watchers=[str(w) for w in watchers], **kw))
    assert r.status_code == 200, r.text
    return d, [s["sign_url"].rsplit("/", 1)[1] for s in r.json()["signers"] if s["sign_url"]]


async def test_watcher_reads_but_cannot_act(member_login, tenant_client, make_user, draft_doc, public_client):
    owner = await member_login("lesmetis")
    marie = await _colleague(public_client, make_user, owner)
    d, _ = await _sent(owner, draft_doc, watchers=[marie.user.id])
    detail = (await marie.get(f"/api/documents/{d}")).json()
    assert detail["can_edit"] is False and detail["watchers"] == [{"id": str(marie.user.id), "full_name": "Marie Konan"}]
    items = (await marie.get("/api/documents")).json()["items"]
    assert [(i["id"], i["watching"]) for i in items] == [(d, True)]
    for method, path in (("post", "remind"), ("post", "cancel"), ("delete", ""), ("post", "watchers")):
        url = f"/api/documents/{d}/{path}".rstrip("/")
        r = await getattr(marie, method)(url, **({"json": {"user_id": str(marie.user.id)}} if path == "watchers" else {}))
        assert (r.status_code, r.json()["detail"]) == (404, "Document introuvable"), path
    assert (await owner.get(f"/api/documents/{d}")).json()["can_edit"] is True


async def test_non_watcher_sees_nothing(member_login, tenant_client, make_user, draft_doc, public_client):
    owner = await member_login("lesmetis")
    marie = await _colleague(public_client, make_user, owner)
    d, _ = await _sent(owner, draft_doc)
    assert (await marie.get(f"/api/documents/{d}")).status_code == 404
    assert (await marie.get("/api/documents")).json()["items"] == []


async def test_add_and_remove_watcher_after_sending(member_login, tenant_client, make_user, draft_doc, public_client):
    owner = await member_login("lesmetis")
    marie = await _colleague(public_client, make_user, owner)
    d, _ = await _sent(owner, draft_doc)
    r = await owner.post(f"/api/documents/{d}/watchers", json={"user_id": str(marie.user.id)})
    assert r.status_code == 204
    assert (await owner.post(f"/api/documents/{d}/watchers", json={"user_id": str(marie.user.id)})).status_code == 204
    assert (await marie.get(f"/api/documents/{d}")).status_code == 200
    assert (await owner.delete(f"/api/documents/{d}/watchers/{marie.user.id}")).status_code == 204
    assert (await marie.get(f"/api/documents/{d}")).status_code == 404
    r = await owner.post(f"/api/documents/{d}/watchers", json={"user_id": str(uuid.uuid4())})
    assert (r.status_code, r.json()["detail"]) == (422, "Collègue introuvable ou désactivé")


async def test_watchers_are_emailed_on_signature_and_completion(member_login, tenant_client, make_user, draft_doc,
                                                                public_client, outbox):
    owner = await member_login("lesmetis")
    marie = await _colleague(public_client, make_user, owner)
    d, tokens = await _sent(owner, draft_doc, watchers=[marie.user.id], emails=("a@x.ci", "b@x.ci"), sequential=False)
    c = await public_client("lesmetis")
    await c.post(f"/api/sign/{tokens[0]}/sign", json=SIGN)
    assert {m.to for m in outbox if "a signé" in m.subject} == {"member@lesmetis.ci", "marie@lesmetis.ci"}
    await c.post(f"/api/sign/{tokens[1]}/sign", json=SIGN)
    done = [m for m in outbox if "signé par tous" in m.subject]
    assert "marie@lesmetis.ci" in {m.to for m in done} and all(m.attachments for m in done)


async def test_list_shows_each_signer_and_filters(member_login, draft_doc, public_client):
    owner = await member_login("lesmetis")
    d1, tokens = await _sent(owner, draft_doc, emails=("a@x.ci", "b@x.ci"), sequential=False)
    d2, _ = await _sent(owner, draft_doc)
    await (await public_client("lesmetis")).get(f"/api/sign/{tokens[0]}")  # opened, not signed
    items = {i["id"]: i for i in (await owner.get("/api/documents")).json()["items"]}
    a, b = items[d1]["signers"]
    assert (a["full_name"], a["status"], a["opened_at"] is not None, a["signed_at"]) == ("Signataire 1", "opened", True, None)
    assert (b["status"], b["opened_at"]) == ("notified", None)
    assert items[d1]["watching"] is False
    opened = (await owner.get("/api/documents", params={"filter": "opened_unsigned"})).json()["items"]
    assert [i["id"] for i in opened] == [d1]
    assert (await owner.get("/api/documents", params={"filter": "watching"})).json()["items"] == []


async def test_detail_gives_link_of_link_signers_to_the_sender(member_login, draft_doc):
    owner = await member_login("lesmetis")
    link = {"full_name": "Awa", "phone": "0701020304", "role": "signer", "channel": "link"}
    d = await draft_doc(owner)
    r = await owner.post(f"/api/documents/{d}/send", json=send_body([], signers=[link], mode="receipt"))
    sent_url = r.json()["signers"][0]["sign_url"]
    detail = (await owner.get(f"/api/documents/{d}")).json()
    [s] = detail["signers"]
    assert (s["channel"], s["sign_url"], detail["mode"]) == ("link", sent_url, "receipt")


async def test_colleagues_list_for_any_member(member_login, tenant_client, make_user, public_client):
    owner = await member_login("lesmetis")
    marie = await _colleague(public_client, make_user, owner)
    await make_user(owner.tenant, "invitee@lesmetis.ci", None)  # invited, no password yet: not proposed
    assert (await owner.get("/api/colleagues")).json() == [{"id": str(marie.user.id), "full_name": "Marie Konan"}]
