"""Vérification d'identité avant l'ouverture d'un document de niveau avancé (code email ou numéro de téléphone)."""
import pytest

from app.services.verify import cookie_ok, issue_cookie, normalize_phone
from tests.test_signing import last_event, signer_of

SIGN = {"approved": True, "full_name": "Koffi Yao", "place": "Abidjan", "typed_name": "Koffi Yao"}
LINK = {"full_name": "Awa Traoré", "phone": "+225 07 01 02 03 04", "role": "signer", "channel": "link"}


async def verify_by_email(c, token, outbox):
    assert (await c.post(f"/api/sign/{token}/otp")).status_code == 204
    r = await c.post(f"/api/sign/{token}/verify", json={"code": outbox[-1].otp_code})
    assert r.status_code == 204, r.text


async def test_unverified_link_shows_nothing_of_the_document(sent_doc, public_client):
    t, doc = await sent_doc(level="advanced")
    c = await public_client("lesmetis")
    d = (await c.get(f"/api/sign/{t}")).json()
    assert d["verification"] == {"required": True, "checks": [{"method": "email_code", "target": "k***@x.ci"}]}
    assert d["document"]["page_count"] is None and d["document"]["title"]
    for method, path, body in (("get", "pdf", None), ("post", "viewed", {"page": 1}), ("post", "sign", SIGN),
                               ("post", "refuse", {"reason": "pas d'accord"})):
        r = await getattr(c, method)(f"/api/sign/{t}/{path}", **({"json": body} if body else {}))
        assert (r.status_code, r.json()["detail"]) == (403, "Vérifiez d'abord votre identité"), path
    assert (await signer_of(t)).status == "notified"  # not 'opened': nothing was shown yet


async def test_email_code_then_sign_without_second_code(sent_doc, public_client, outbox):
    t, doc = await sent_doc(level="advanced")
    c = await public_client("lesmetis")
    await verify_by_email(c, t, outbox)
    d = (await c.get(f"/api/sign/{t}")).json()
    assert d["verification"]["required"] is False and d["document"]["page_count"] == 4
    assert (await signer_of(t)).status == "opened"
    assert (await c.get(f"/api/sign/{t}/pdf")).status_code == 200
    r = await c.post(f"/api/sign/{t}/sign", json=SIGN)
    assert r.status_code == 200, r.text
    ev = await last_event(doc, "identity_verified")
    assert ev.data == {"method": "email_code", "target": "k***@x.ci"}


async def test_wrong_email_code(sent_doc, public_client, outbox):
    t, _ = await sent_doc(level="advanced")
    c = await public_client("lesmetis")
    await c.post(f"/api/sign/{t}/otp")
    r = await c.post(f"/api/sign/{t}/verify", json={"code": "000000"})
    assert (r.status_code, r.json()["detail"]) == (400, "Code incorrect")


async def test_cookie_belongs_to_one_browser(sent_doc, public_client, outbox):
    t, _ = await sent_doc(level="advanced")
    await verify_by_email(await public_client("lesmetis"), t, outbox)
    other = await public_client("lesmetis")  # the forwarded link, opened elsewhere
    assert (await other.get(f"/api/sign/{t}/pdf")).status_code == 403


@pytest.mark.parametrize("typed", ["+225 07 01 02 03 04", "0022507 01 02 03 04", "07-01-02-03-04"])
async def test_link_signer_confirms_phone(sent_doc, public_client, outbox, typed):
    t, doc = await sent_doc(level="advanced", sequential=False, recipients=[LINK])
    c = await public_client("lesmetis")
    d = (await c.get(f"/api/sign/{t}")).json()
    assert d["verification"] == {"required": True, "checks": [{"method": "phone_match", "target": "•• •• •• 04"}]}
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 400  # no email to send a code to
    assert (await c.post(f"/api/sign/{t}/verify", json={"phone": typed})).status_code == 204
    assert (await c.post(f"/api/sign/{t}/sign", json=SIGN)).status_code == 200
    assert [m.to for m in outbox] == ["member@lesmetis.ci"]  # only the sender: the signer has no address


async def test_wrong_phone_blocks_after_five_tries_until_reminder(sent_doc, public_client, member_login):
    t, doc = await sent_doc(level="advanced", sequential=False, recipients=[LINK])
    c = await public_client("lesmetis")
    for left in (4, 3, 2, 1, 0):
        r = await c.post(f"/api/sign/{t}/verify", json={"phone": "0102030405"})
        assert r.status_code == 400 and r.json()["detail"].startswith("Ce numéro ne correspond pas")
    r = await c.post(f"/api/sign/{t}/verify", json={"phone": "+2250701020304"})
    assert (r.status_code, r.json()["detail"]) == (429, "Trop d'essais. Demandez à Collaborateur Test de débloquer votre lien.")
    sender = sent_doc.client
    assert (await sender.post(f"/api/documents/{doc}/remind")).status_code == 200
    assert (await c.post(f"/api/sign/{t}/verify", json={"phone": "+2250701020304"})).status_code == 204


async def test_simple_level_needs_no_verification(sent_doc, public_client):
    t, _ = await sent_doc(level="simple")
    c = await public_client("lesmetis")
    d = (await c.get(f"/api/sign/{t}")).json()
    assert d["verification"]["required"] is False and d["document"]["page_count"] == 4
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": "123456"})).status_code == 400


async def test_signed_signer_can_still_read_and_download(sent_doc, public_client):
    t, doc = await sent_doc(level="simple")
    c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/sign", json=SIGN)).status_code == 200
    d = (await c.get(f"/api/sign/{t}")).json()
    assert d["signer"]["status"] == "signed" and d["document"]["status"] == "completed"
    r = await c.get(f"/api/sign/{t}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert (await c.post(f"/api/sign/{t}/sign", json=SIGN)).status_code == 410
    assert (await c.post(f"/api/sign/{t}/viewed", json={"page": 1})).status_code == 410


def test_phone_normalization():
    assert {normalize_phone(p) for p in ("+225 07 01 02 03 04", "00225 0701020304", "07.01.02.03.04")} == {"0701020304"}
    assert normalize_phone("+33 6 12 34 56 78") == "33612345678"


def test_cookie_signature(settings):
    import uuid
    a, b = uuid.uuid4(), uuid.uuid4()
    value = issue_cookie(settings, a, now=1000)
    assert cookie_ok(settings, a, value, now=2000)
    assert not cookie_ok(settings, b, value, now=2000)
    assert not cookie_ok(settings, a, value, now=1000 + 13 * 3600)
    assert not cookie_ok(settings, a, "abc", now=2000)


async def test_link_signer_comes_back_later_for_the_sealed_copy(sent_doc, public_client):
    other = {"full_name": "Koffi", "email": "koffi@x.ci", "role": "signer"}
    t, doc = await sent_doc(level="advanced", sequential=False, recipients=[LINK, other])
    c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/verify", json={"phone": "0701020304"})).status_code == 204
    assert (await c.post(f"/api/sign/{t}/sign", json=SIGN)).status_code == 200
    later = await public_client("lesmetis")  # another phone, or the 12 h proof has expired
    d = (await later.get(f"/api/sign/{t}")).json()
    assert d["verification"]["required"] is True and d["signer"]["status"] == "signed"
    assert (await later.post(f"/api/sign/{t}/verify", json={"phone": "+225 07 01 02 03 04"})).status_code == 204
    assert (await later.get(f"/api/sign/{t}/pdf")).status_code == 200


async def test_sender_sees_blocked_link_and_unblocks_only_it(sent_doc, public_client, outbox):
    t, doc = await sent_doc(level="advanced", sequential=False, recipients=[LINK])
    c = await public_client("lesmetis")
    for _ in range(5):
        await c.post(f"/api/sign/{t}/verify", json={"phone": "0102030405"})
    r = await c.post(f"/api/sign/{t}/verify", json={"phone": "0701020304"})
    assert (r.status_code, r.json()["detail"]) == (429, "Trop d'essais. Demandez à Collaborateur Test de débloquer votre lien.")
    sender = sent_doc.client
    [s] = (await sender.get(f"/api/documents/{doc}")).json()["signers"]
    assert s["verify_blocked"] is True
    sent_before = len(outbox)
    assert (await sender.post(f"/api/documents/{doc}/signers/{s['id']}/unblock")).status_code == 204
    assert len(outbox) == sent_before  # nobody is emailed
    [s] = (await sender.get(f"/api/documents/{doc}")).json()["signers"]
    assert s["verify_blocked"] is False
    assert (await c.post(f"/api/sign/{t}/verify", json={"phone": "0701020304"})).status_code == 204
