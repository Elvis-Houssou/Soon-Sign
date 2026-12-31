"""Consommation, factures des fournisseurs et rentabilité par entreprise."""
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import costs, usage
from app.costs import GB, Bill, Client, Data, Income
from app.mailer import ConsoleMailer
from app.routers.auth import _send_quietly

DEC, NOV, TODAY = date(2026, 12, 1), date(2026, 11, 1), date(2026, 12, 20)
A, B = uuid4(), uuid4()


def _data(**kw):
    settings = costs.CostSettings(usd=600)
    settings.rates = {k: costs.Rate(active=False) for k in costs.SERVICES} | {
        "hetzner": costs.Rate(currency="XOF", fixed=6000),
        "resend": costs.Rate(currency="USD", fixed=10, unit_price=1, included=1000),
        "cloudflare": costs.Rate(currency="XOF", unit_price=100, included=10)}
    return Data(settings, [Client(A, "Koné", "starter", False, True, NOV), Client(B, "Emetis", "business", True, True, DEC)], **kw)


def _service(r, key):
    return next(s for s in r["services"] if s["id"] == key)


def test_estimate_shared_by_consumption():
    r = costs.report(_data(counters={(A, DEC, "email"): 1500, (B, DEC, "email"): 1500, (A, DEC, "document"): 51},
                           stored={(A, NOV): 9 * GB, (B, DEC): 3 * GB}), DEC, TODAY)
    assert _service(r, "hetzner")["cost"] == 6000
    assert _service(r, "resend")["cost"] == (10 + 2) * 600  # 2 000 emails past the included ones, 1 $ a thousand
    assert _service(r, "cloudflare")["cost"] == 200  # 12 GB kept since the start, 10 free
    kone, emetis = r["tenants"]
    assert kone["by_service"] == {"hetzner": 3000, "resend": 3600, "cloudflare": 150}
    assert emetis["by_service"]["cloudflare"] == 50
    assert (kone["over"], emetis["over"]) == (True, False)
    assert r["total"]["cost"] == 13400 == kone["cost"] + emetis["cost"] and r["total"]["estimated"]


def test_invoice_replaces_estimate_and_yearly_one_is_spread():
    d = _data(bills=[Bill("hetzner", NOV, 1, 7000), Bill("seal", NOV, 12, 240_000)])
    nov, dec = costs.report(d, NOV, TODAY), costs.report(d, DEC, TODAY)
    assert _service(nov, "hetzner") == {"id": "hetzner", "used": None, "estimate": 6000, "invoiced": 7000, "cost": 7000, "missing": False}
    assert _service(dec, "hetzner")["cost"] == 6000 and _service(dec, "seal")["cost"] == 20_000
    assert _service(nov, "resend")["missing"] and not _service(dec, "resend")["missing"]  # the month is over, no invoice
    assert [t["name"] for t in nov["tenants"]] == ["Koné"]  # Emetis came in December
    assert nov["tenants"][0]["cost"] == nov["total"]["cost"]


def test_payment_belongs_to_the_months_it_covers():
    d = _data(incomes=[Income(A, 60_000, date(2026, 11, 1), date(2026, 11, 1), date(2026, 12, 30))])  # 60 days
    nov, dec = costs.report(d, NOV, TODAY)["total"], costs.report(d, DEC, TODAY)["total"]
    assert (nov["received"], nov["revenue"]) == (60_000, 30_000) and (dec["received"], dec["revenue"]) == (0, 30_000)
    assert dec["margin"] == 30_000 - dec["cost"]
    months = costs.history(d, TODAY)
    assert len(months) == 12 and (months[0]["month"], months[-1]["month"]) == (date(2026, 1, 1), DEC)
    assert months[0]["cost"] == 0  # nothing before the first client


def test_nobody_yet():
    r = costs.report(Data(costs.CostSettings(), []), DEC, TODAY)
    assert r["total"] == {"revenue": 0, "cost": 0, "received": 0, "estimated": False, "margin": 0} and r["tenants"] == []
    assert costs.first_month(Data(costs.CostSettings(), []), TODAY) == DEC


async def _login(c):
    await c.post("/api/console/login", json={"email": "ops@soon.ci", "password": "console-mot-de-passe"})


async def test_consumption_reaches_the_console(console_client, make_tenant, make_document, app_session):
    t = await make_tenant("tbl")
    await _send_quietly(ConsoleMailer(), "a@b.ci", "Sujet", "<p>x</p>", t)

    class Broken(ConsoleMailer):
        async def send(self, *a, **k):
            raise RuntimeError

    await _send_quietly(Broken(), "a@b.ci", "Sujet", "<p>x</p>", t)  # not sent: not counted
    await usage.count(t.id, "sms", 2)
    await usage.count(t.id, "sms")
    await usage.count(None, "email")  # Soon's own alerts
    r = await console_client.get("/api/console/finance")
    assert r.status_code == 200, r.text
    [row] = r.json()["tenants"]
    assert (row["email"], row["sms"], row["whatsapp"]) == (1, 3, 0)
    other = await make_tenant("autre")
    async with app_session(other.id) as s:
        assert (await s.execute(text("SELECT count(*) FROM usage_counters"))).scalar() == 0


async def test_invoices_and_prices(console_client, make_tenant, frozen_time):
    frozen_time.current = datetime(2026, 12, 20, 12, tzinfo=UTC)
    await _login(console_client)
    await make_tenant("tbl")
    bill = {"service": "resend", "month": "2026-12-15", "amount": 20, "currency": "USD", "note": " INV-1 "}
    r = await console_client.post("/api/console/expenses", json=bill)
    assert r.status_code == 201 and r.json()["amount_xof"] == 12_000, r.text
    body = (await console_client.get("/api/console/finance")).json()
    assert (body["expenses"][0]["month"], body["expenses"][0]["note"]) == ("2026-12-01", "INV-1")
    assert _service(body, "resend")["invoiced"] == 12_000 and body["missing"] == []  # no client in November

    rates = {p["id"]: {k: p[k] for k in ("active", "currency", "fixed", "unit_price", "included")} for p in body["prices"]}
    rates["hetzner"] |= {"currency": "XOF", "fixed": 9000}
    assert (await console_client.put("/api/console/costs", json={"usd": 650, "rates": rates})).status_code == 204
    assert (await console_client.put("/api/console/costs", json={"usd": 650, "rates": rates})).status_code == 204  # again
    body = (await console_client.get("/api/console/finance")).json()
    assert body["usd"] == 650 and _service(body, "hetzner")["estimate"] == 9000
    assert body["expenses"][0]["amount_xof"] == 12_000  # frozen at the rate of the day it was typed
    rates["twilio"]["active"] = True
    assert (await console_client.put("/api/console/costs", json={"usd": 650, "rates": rates})).status_code == 422
    assert (await console_client.put("/api/console/costs", json={"usd": 650, "rates": {}})).status_code == 422

    assert (await console_client.delete(f"/api/console/expenses/{r.json()['id']}")).status_code == 204
    assert (await console_client.delete(f"/api/console/expenses/{r.json()['id']}")).status_code == 404
    for over in ({"service": "x"}, {"amount": 0}, {"month": "2027-01-01"}, {"currency": "GBP"}):
        assert (await console_client.post("/api/console/expenses", json=bill | over)).status_code == 422
    assert (await console_client.get("/api/console/finance?month=2027-01-01")).status_code == 422


async def test_console_only(console_host_client, app_session, make_tenant):
    t = await make_tenant("tbl")
    assert (await console_host_client.get("/api/console/finance")).status_code == 401
    assert (await console_host_client.put("/api/console/costs", json={})).status_code == 401
    for table in ("expenses", "cost_settings"):
        with pytest.raises(DBAPIError):
            async with app_session(t.id) as s:
                await s.execute(text(f"SELECT * FROM {table}"))


async def test_every_kept_file_is_measured(admin_login, completed_doc, console_session):
    """Original, sent, signed, sealed and certificate: all of them take paid room."""
    await completed_doc(await admin_login("tbl"))
    async with console_session() as s:
        rows = (await s.execute(text("SELECT kind, size_bytes FROM document_versions"))).all()
    assert {k for k, _ in rows} == {"original", "sent", "signed", "final", "certificate"} and all(n > 500 for _, n in rows)
