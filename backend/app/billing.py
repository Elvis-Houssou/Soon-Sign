"""Who owes what. Payments are recorded by hand in the console (mobile money, transfer...): no online payment yet."""
from datetime import date, timedelta
from typing import Literal

from app.frdates import abidjan
from app.models import Tenant

PRICES = {"starter": 25_000, "business": 75_000}  # FCFA a month, as on the home page; enterprise: agreed with the client
TRIAL_DAYS = 30

Billing = Literal["trial", "trial_over", "paid", "late", "free", "suspended"]


def price(tenant: Tenant) -> int | None:
    return tenant.monthly_price or PRICES.get(tenant.plan)


def state(tenant: Tenant, paid_until: date | None, today: date) -> Billing:
    if tenant.status == "suspended":
        return "suspended"
    if tenant.free:
        return "free"
    if paid_until is not None and paid_until >= today:
        return "paid"
    if tenant.trial_ends_at is not None and abidjan(tenant.trial_ends_at).date() >= today:
        return "trial"
    return "trial_over" if tenant.status == "trial" else "late"


def add_months(day: date, months: int) -> date:
    """31 January + 1 month = 28 or 29 February."""
    index = day.year * 12 + day.month - 1 + months
    first, after = date(index // 12, index % 12 + 1, 1), date((index + 1) // 12, (index + 1) % 12 + 1, 1)
    return first.replace(day=min(day.day, (after - first).days))


def covers(tenant: Tenant, paid_until: date | None, paid_on: date, months: int) -> tuple[date, date]:
    """First and last day paid: follows on from the previous payment, else from the end of the running trial."""
    start = paid_on
    if paid_until is not None:
        start = paid_until + timedelta(days=1)
    elif tenant.trial_ends_at is not None:
        start = max(paid_on, abidjan(tenant.trial_ends_at).date() + timedelta(days=1))
    return start, add_months(start, months) - timedelta(days=1)
