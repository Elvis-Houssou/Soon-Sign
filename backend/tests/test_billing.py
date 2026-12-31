"""Paiements enregistrés dans la console, et état de chaque entreprise."""
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.billing import add_months, covers, state
from app.models import Tenant

TODAY = date(2026, 12, 8)
PAY = {"amount": 75000, "method": "mobile_money", "reference": " OM-123 ", "paid_on": "2026-12-08", "months": 1}


def _t(status="active", ends=None, free=False):
    return Tenant(plan="business", status=status, free=free,
                  trial_ends_at=ends and datetime.combine(ends, datetime.min.time(), tzinfo=UTC))


@pytest.mark.parametrize("tenant, until, expected", [
    (_t("trial", TODAY), None, "trial"), (_t("trial", TODAY - timedelta(1)), None, "trial_over"),
    (_t("active", TODAY), None, "trial"), (_t(), None, "late"), (_t(), TODAY, "paid"), (_t(), TODAY - timedelta(1), "late"),
    (_t(free=True), None, "free"), (_t("suspended", free=True), TODAY, "suspended")])
def test_state(tenant, until, expected):
    assert state(tenant, until, TODAY) == expected


def test_months():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2026, 12, 8), 1) == date(2027, 1, 8) and add_months(date(2026, 12, 8), 12) == date(2027, 12, 8)
    assert covers(_t(), None, TODAY, 1) == (TODAY, date(2027, 1, 7))
    assert covers(_t(), date(2026, 11, 7), TODAY, 1) == (date(2026, 11, 8), TODAY - timedelta(1))  # pays the late month
    assert covers(_t("trial", date(2026, 12, 20)), None, TODAY, 1)[0] == date(2026, 12, 21)  # the trial stays free


async def _row(c):
    return (await c.get("/api/console/tenants")).json()[0]


async def test_payments_follow_each_other(console_client, make_tenant, frozen_time):
    frozen_time.current = datetime(2026, 12, 8, 12, tzinfo=UTC)
    await console_client.post("/api/console/login", json={"email": "ops@soon.ci", "password": "console-mot-de-passe"})
    t = await make_tenant("tbl")
    assert (await _row(console_client))["billing"] == "late"
    url = f"/api/console/tenants/{t.id}/payments"
    first = (await console_client.post(url, json=PAY)).json()
    second = (await console_client.post(url, json=PAY | {"months": 2, "amount": 150000})).json()
    assert (first["covers_from"], first["covers_until"], first["reference"]) == ("2026-12-08", "2027-01-07", "OM-123")
    assert (second["covers_from"], second["covers_until"]) == ("2027-01-08", "2027-03-07")
    row = await _row(console_client)
    assert (row["billing"], row["paid_until"]) == ("paid", "2027-03-07")
    listed = (await console_client.get("/api/console/payments")).json()
    assert {p["amount"] for p in listed} == {75000, 150000} and listed[0]["tenant_name"] == "Tbl"
    assert (await console_client.delete(f"/api/console/payments/{first['id']}")).status_code == 409
    assert (await console_client.delete(f"/api/console/payments/{second['id']}")).status_code == 204
    assert (await _row(console_client))["paid_until"] == "2027-01-07"


async def test_trial_becomes_client_and_prices(console_client, make_tenant):
    t = await make_tenant("tbl", status="trial", plan="enterprise")
    assert (await _row(console_client))["price"] is None
    await console_client.patch(f"/api/console/tenants/{t.id}", json={"monthly_price": 200000})
    r = await console_client.post(f"/api/console/tenants/{t.id}/payments", json=PAY | {"paid_on": "2026-12-01"})
    assert r.status_code == 201, r.text
    row = await _row(console_client)
    assert (row["status"], row["price"]) == ("active", 200000)
    r = await console_client.patch(f"/api/console/tenants/{t.id}", json={"monthly_price": 0, "free": True})
    assert (r.json()["monthly_price"], r.json()["free"]) == (None, True)
    assert (await _row(console_client))["billing"] == "free"


@pytest.mark.parametrize("over", [{"amount": 0}, {"months": 0}, {"method": "troc"}, {"paid_on": "2999-01-01"}])
async def test_bad_payment(console_client, make_tenant, over):
    t = await make_tenant("tbl")
    assert (await console_client.post(f"/api/console/tenants/{t.id}/payments", json=PAY | over)).status_code == 422


async def test_payments_are_console_only(console_host_client, app_session, make_tenant):
    t = await make_tenant("tbl")
    assert (await console_host_client.get("/api/console/payments")).status_code == 401
    assert (await console_host_client.post(f"/api/console/tenants/{t.id}/payments", json=PAY)).status_code == 401
    with pytest.raises(ProgrammingError, match="permission denied"):
        async with app_session(t.id) as s:
            await s.execute(text("SELECT * FROM payments"))
