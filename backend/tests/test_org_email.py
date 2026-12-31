import httpx
import pytest
from sqlalchemy import select, update

from app import clock
from app.jobs import run_daily
from app.mailer import Mailer, ResendMailer
from app.models import Tenant
from tests.test_send import send_body

URL = "/api/branding/email"


async def _plan(console_session, tenant, plan):
    async with console_session() as s:
        await s.execute(update(Tenant).where(Tenant.id == tenant.id).values(plan=plan))


async def _send(c, draft_doc, outbox):
    d = await draft_doc(c)
    outbox.clear()
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["koffi@x.ci"]))
    assert r.status_code == 200, r.text
    return outbox[-1]


async def test_replies_go_to_sender_then_to_organisation(admin_login, draft_doc, outbox):
    c = await admin_login("lesmetis")
    mail = await _send(c, draft_doc, outbox)
    assert (mail.sender, mail.reply_to) == ("Soon Sign <noreply@soonsign.com>", c.user.email)
    r = await c.put(URL, json={"email": " Contact@Cabinet-Kone.ci "})
    assert r.json() == {"available": True, "email": "contact@cabinet-kone.ci", "sending": "off", "staff": False,
                        "platform_email": "noreply@soonsign.com", "records": []}
    mail = await _send(c, draft_doc, outbox)
    assert (mail.sender, mail.reply_to) == ("Soon Sign <noreply@soonsign.com>", "contact@cabinet-kone.ci")


async def test_sending_from_own_address_once_verified(admin_login, draft_doc, outbox):
    c = await admin_login("lesmetis")
    await c.put(URL, json={"email": "contact@cabinet-kone.ci"})
    first = (await c.post(f"{URL}/domain")).json()
    assert first["sending"] == "pending" and first["records"][0]["type"] == "TXT"
    assert (await _send(c, draft_doc, outbox)).sender == "Soon Sign <noreply@soonsign.com>"  # nothing blocked meanwhile
    assert (await c.post(f"{URL}/domain")).json()["sending"] == "active"
    assert (await _send(c, draft_doc, outbox)).sender == "Soon Sign <contact@cabinet-kone.ci>"
    # same domain, other mailbox: still active; other domain: back to the platform sender
    assert (await c.put(URL, json={"email": "signature@cabinet-kone.ci"})).json()["sending"] == "active"
    assert (await c.put(URL, json={"email": "contact@autre.ci"})).json()["sending"] == "off"
    assert (await _send(c, draft_doc, outbox)).sender == "Soon Sign <noreply@soonsign.com>"
    assert (await c.put(URL, json={"email": ""})).json()["sending"] == "none"


async def test_each_colleague_sends_from_own_address(admin_login, console_session, draft_doc, outbox):
    c = await admin_login("lesmetis")  # logs in as admin@lesmetis.ci
    org = "contact@lesmetis.ci"
    assert (await c.put(URL, json={"email": org, "staff": True})).json()["staff"] is True
    mail = await _send(c, draft_doc, outbox)  # domain not validated yet: only the replies change
    assert (mail.sender, mail.reply_to) == ("Soon Sign <noreply@soonsign.com>", "admin@lesmetis.ci")
    await c.post(f"{URL}/domain")
    await c.post(f"{URL}/domain")
    mail = await _send(c, draft_doc, outbox)
    assert (mail.sender, mail.reply_to) == ("Soon Sign <admin@lesmetis.ci>", "admin@lesmetis.ci")
    outbox.clear()
    await c.post("/api/auth/forgot", json={"email": c.user.email})  # sent for nobody in particular
    assert (outbox[-1].sender, outbox[-1].reply_to) == (f"Soon Sign <{org}>", org)
    assert (await c.put(URL, json={"email": org})).json()["staff"] is False


@pytest.mark.parametrize("author, sender, reply", [
    ("aicha@kone.ci", "aicha@kone.ci", "aicha@kone.ci"),
    ("aicha@gmail.com", "contact@kone.ci", "aicha@gmail.com"),  # cannot send as gmail.com
    ("aicha@faux-kone.ci", "contact@kone.ci", "aicha@faux-kone.ci"),
    ("a@b@kone.ci", "contact@kone.ci", "a@b@kone.ci"),
    ("", "contact@kone.ci", "contact@kone.ci"),  # left the organisation, or automatic email
])
def test_envelope_when_colleagues_send(author, sender, reply):
    t = Tenant(app_name="Kone", plan="business", org_email="contact@kone.ci", mail_domain="kone.ci", mail_verified=True,
               mail_from_staff=True)
    assert Mailer().envelope(t, author) == (f"Kone <{sender}>", reply)


async def test_starter_has_no_organisation_email(admin_login, console_session, draft_doc, outbox):
    c = await admin_login("lesmetis")
    await c.put(URL, json={"email": "contact@cabinet-kone.ci"})
    await c.post(f"{URL}/domain")
    await c.post(f"{URL}/domain")
    await _plan(console_session, c.tenant, "starter")
    assert (await c.get(URL)).json()["available"] is False
    assert (await c.put(URL, json={"email": "a@b.ci"})).status_code == 403
    assert (await c.post(f"{URL}/domain")).status_code == 403
    mail = await _send(c, draft_doc, outbox)  # downgraded: ignored without anyone cleaning up
    assert (mail.sender, mail.reply_to) == ("Soon Sign <noreply@soonsign.com>", c.user.email)


async def test_public_mailbox_only_receives(admin_login):
    c = await admin_login("lesmetis")
    assert (await c.put(URL, json={"email": "cabinet.kone@gmail.com"})).json()["sending"] == "public"
    assert (await c.post(f"{URL}/domain")).status_code == 422


@pytest.mark.parametrize("email", ["pas-un-email", "a@b", "a,b@x.ci", "a@x.ci\nBcc: b@y.ci", "<a@x.ci>",
                                   "noreply@soonsign.com", "a@lesmetis.soonsign.com"])
async def test_invalid_address(admin_login, email):
    assert (await (await admin_login("lesmetis")).put(URL, json={"email": email})).status_code == 422


async def test_member_forbidden(member_login):
    c = await member_login("lesmetis")
    assert (await c.get(URL)).status_code == 403
    assert (await c.put(URL, json={"email": "a@b.ci"})).status_code == 403
    assert (await c.post(f"{URL}/domain")).status_code == 403


async def test_domain_belongs_to_one_organisation(admin_login):
    a, b = await admin_login("lesmetis"), await admin_login("palmiers")
    for c in (a, b):
        await c.put(URL, json={"email": "contact@cabinet-kone.ci"})  # receiving replies claims nothing
    assert (await a.post(f"{URL}/domain")).status_code == 200
    r = await b.post(f"{URL}/domain")
    assert r.status_code == 409 and "autre organisation" in r.json()["detail"]
    assert (await b.get(URL)).json()["sending"] == "off"


async def test_provider_down_changes_nothing(admin_login, app, monkeypatch):
    c = await admin_login("lesmetis")
    await c.put(URL, json={"email": "contact@cabinet-kone.ci"})

    async def down(*a, **k):
        raise httpx.ConnectError("hors ligne")

    monkeypatch.setattr(app.state.mailer, "domain_create", down)
    assert (await c.post(f"{URL}/domain")).status_code == 502
    assert (await c.get(URL)).json()["sending"] == "off"


async def test_daily_job_follows_the_dns(admin_login, app, settings, storage, console_session, monkeypatch):
    c = await admin_login("lesmetis")
    await c.put(URL, json={"email": "contact@cabinet-kone.ci"})
    await c.post(f"{URL}/domain")
    for status, expected in (("verified", True), ("failed", False)):
        async def answer(domain_id, *, verify=False, status=status):
            return status, []
        monkeypatch.setattr(app.state.mailer, "domain_status", answer)
        await run_daily(clock.now(), settings=settings, mailer=app.state.mailer, storage=storage)
        async with console_session() as s:
            assert (await s.execute(select(Tenant.mail_verified).where(Tenant.id == c.tenant.id))).scalar_one() is expected


async def test_resend_payload_and_fallback(monkeypatch):
    sent = []

    async def post(self, url, json, headers):
        sent.append(json)
        return httpx.Response(403 if "kone" in json["from"] else 200, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    t = Tenant(app_name="Koné Sign", plan="business", org_email="contact@kone.ci", mail_domain="kone.ci", mail_verified=True)
    await ResendMailer("cle", "soonsign.com").send("a@x.ci", "s", "<p>h</p>", t)
    assert ["contact@kone.ci" in sent[0]["from"], "noreply@soonsign.com" in sent[1]["from"]] == [True, True]
    assert [m["reply_to"] for m in sent] == ["contact@kone.ci"] * 2


async def test_resend_domain_calls(monkeypatch):
    calls = []
    rec = {"record": "DKIM", "type": "TXT", "name": "resend._domainkey", "value": "p=x", "ttl": "Auto", "status": "pending"}

    async def request(self, method, url, json=None, headers=None):
        calls.append((method, url.removeprefix("https://api.resend.com")))
        return httpx.Response(200, json={"id": "d1", "status": "verified", "records": [rec]}, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    m = ResendMailer("cle", "soonsign.com")
    shown = [{"type": "TXT", "name": "resend._domainkey", "value": "p=x", "priority": None, "status": "pending"}]
    assert await m.domain_create("kone.ci") == ("d1", shown)
    assert await m.domain_status("d1", verify=True) == ("verified", shown)
    await m.domain_delete("d1")
    assert calls == [("POST", "/domains"), ("POST", "/domains/d1/verify"), ("GET", "/domains/d1"), ("DELETE", "/domains/d1")]
