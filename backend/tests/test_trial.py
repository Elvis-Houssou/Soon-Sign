"""« Commencer l'essai » sur la page d'accueil : un vrai espace, activé par email."""
import httpx
import pytest
from sqlalchemy import select

from app.models import Tenant
from app.routers import trial

BODY = {"company": "Koné & Fils", "full_name": "Awa Koné", "email": "Awa@Kone.ci", "phone": "07 01 02 03 04", "plan": "starter"}


@pytest.fixture
async def site(app, database):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://soonsign.com") as c:
        yield c


async def _tenants(console_session):
    async with console_session() as s:
        return list((await s.execute(select(Tenant).order_by(Tenant.created_at))).scalars())


async def test_opens_a_space_and_lets_in(site, app, outbox, console_session):
    r = await site.post("/api/trial", json=BODY)
    assert r.status_code == 202 and r.json() == {"email": "awa@kone.ci"}
    [t] = await _tenants(console_session)
    assert (t.slug, t.app_name, t.plan, t.status, t.contact_phone) == ("kone-fils", "Koné & Fils Sign", "starter", "trial", "07 01 02 03 04")
    assert t.trial_ends_at and outbox[-1].to == "awa@kone.ci" and "kone-fils.soonsign.com/invitation/" in outbox[-1].html
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://kone-fils.soonsign.com") as c:
        assert (await c.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "motdepasse-awa"})).status_code == 204
        assert (await c.post("/api/auth/login", json={"email": "awa@kone.ci", "password": "motdepasse-awa"})).status_code == 204
    # the same person again: no second space, same answer, a link to the one they have
    r = await site.post("/api/trial", json=BODY)
    assert r.status_code == 202 and r.json() == {"email": "awa@kone.ci"} and len(await _tenants(console_session)) == 1
    assert "déjà" in outbox[-1].subject and 'href="https://kone-fils.soonsign.com/connexion"' in outbox[-1].html


async def test_lost_email_gets_a_new_link(site, outbox, console_session):
    await site.post("/api/trial", json=BODY)
    first = outbox[-1].link_token
    await site.post("/api/trial", json=BODY)
    assert outbox[-1].link_token not in (None, first) and len(await _tenants(console_session)) == 1


async def test_addresses_never_collide(site, console_session, make_tenant, monkeypatch):
    monkeypatch.setattr(trial, "PER_IP", 99)
    await make_tenant("kone-fils")
    names = ["Koné & Fils", "Koné  Fils", "Console", "BT", "株式会社", "x" * 60]
    for i, name in enumerate(names):
        assert (await site.post("/api/trial", json=BODY | {"company": name, "email": f"a{i}@x.ci"})).status_code == 202
    slugs = {t.slug for t in await _tenants(console_session)}
    assert slugs == {"kone-fils", "kone-fils-2", "kone-fils-3", "console-sign", "bt-sign", "sign", "x" * 25}


async def test_limited_per_address(site, outbox):
    for i in range(trial.PER_IP):
        assert (await site.post("/api/trial", json=BODY | {"email": f"a{i}@x.ci"})).status_code == 202
    assert (await site.post("/api/trial", json=BODY | {"email": "autre@x.ci"})).status_code == 429


@pytest.mark.parametrize("over", [{"company": " "}, {"company": "Voir https://piege.example"}, {"full_name": "A\nB"}, {"full_name": ""},
                                  {"email": "awa@"}, {"phone": "12"}, {"plan": "gold"}])
async def test_refused(site, outbox, over):
    assert (await site.post("/api/trial", json=BODY | over)).status_code == 422 and not outbox


async def test_only_on_the_site(client, tenant_client):
    assert (await (await tenant_client("lesmetis")).post("/api/trial", json=BODY)).status_code == 404
    assert (await client.post("/api/trial", json=BODY, headers={"Host": "console.soonsign.com"})).status_code == 404
