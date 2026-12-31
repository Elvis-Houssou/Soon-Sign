"""Costs and profit in the Soon console: consumption of each client, invoices of the providers, balance of a month."""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import clock, costs
from app.billing import add_months
from app.frdates import abidjan
from app.models import CostSettingsRow, Document, DocumentVersion, Expense, Payment, PlatformAdmin, Tenant, UsageCounter
from app.routers.console import CONSOLE_DB, _console_host, current_admin

router = APIRouter(prefix="/api/console", dependencies=[Depends(_console_host)])


def _month(at):
    return func.date_trunc("month", at, "UTC").label("month")  # Abidjan is UTC all year


async def _settings(session: AsyncSession) -> costs.CostSettings:
    saved = await session.scalar(select(CostSettingsRow.data))
    settings = costs.CostSettings()
    if saved:  # over the defaults: a service added later keeps its starting price
        read = costs.CostSettings.model_validate(saved)
        settings.usd = read.usd
        settings.rates |= {k: v for k, v in read.rates.items() if k in costs.SERVICES}
    return settings


async def _load(session: AsyncSession) -> tuple[costs.Data, list[Expense]]:
    # shortcut: reads every month at once; keep monthly totals in a table past a few hundred clients
    tenants = (await session.execute(select(Tenant).order_by(Tenant.name))).scalars()
    expenses = list((await session.execute(select(Expense).order_by(Expense.month.desc(), Expense.created_at.desc()))).scalars())
    data = costs.Data(await _settings(session), [
        costs.Client(t.id, t.name, t.plan, t.free, t.status != "suspended", abidjan(t.created_at).date().replace(day=1))
        for t in tenants])
    data.bills = [costs.Bill(e.service, e.month, e.months, e.amount_xof) for e in expenses]
    data.incomes = [costs.Income(*r) for r in await session.execute(select(
        Payment.tenant_id, Payment.amount, Payment.paid_on, Payment.covers_from, Payment.covers_until))]
    data.counters = {(r.tenant_id, r.month, r.kind): r.quantity for r in (await session.execute(select(UsageCounter))).scalars()}
    month = _month(Document.sent_at)
    for t, m, n in await session.execute(select(Document.tenant_id, month, func.count()).where(Document.sent_at.is_not(None))
                                         .group_by(Document.tenant_id, month)):
        data.counters[t, m.date(), "document"] = n
    month = _month(DocumentVersion.created_at)
    for t, m, n in await session.execute(select(DocumentVersion.tenant_id, month, func.sum(DocumentVersion.size_bytes))
                                         .group_by(DocumentVersion.tenant_id, month)):
        data.stored[t, m.date()] = int(n)
    return data, expenses


@router.get("/finance")
async def finance(month: date | None = None, _: PlatformAdmin = Depends(current_admin),
                  session: AsyncSession = CONSOLE_DB) -> dict:
    today = abidjan(clock.now()).date()
    month = (month or today).replace(day=1)
    if month > today:
        raise HTTPException(422, "Ce mois n'a pas encore commencé")
    data, expenses = await _load(session)
    last = costs.report(data, add_months(today.replace(day=1), -1), today)
    return {**costs.report(data, month, today), "missing": [s["id"] for s in last["services"] if s["missing"]], "first_month": costs.first_month(data, today),
            "history": costs.history(data, today), "usd": data.settings.usd, "prices": costs.catalogue(data.settings),
            "expenses": [{"id": str(e.id), "service": e.service, "month": e.month, "months": e.months, "amount": float(e.amount),
                          "currency": e.currency, "amount_xof": e.amount_xof, "note": e.note} for e in expenses]}


@router.put("/costs", status_code=204)
async def save_costs(body: costs.CostSettings, admin: PlatformAdmin = Depends(current_admin),
                     session: AsyncSession = CONSOLE_DB) -> None:
    if set(body.rates) != set(costs.SERVICES):
        raise HTTPException(422, "Liste des services incomplète")
    if body.rates["orange"].active and body.rates["twilio"].active:
        raise HTTPException(422, "Choisissez un seul service pour les SMS : Orange ou Twilio")
    values = {"data": body.model_dump(), "updated_by": admin.id}
    await session.execute(insert(CostSettingsRow).values(id=True, **values).on_conflict_do_update(
        index_elements=["id"], set_=values))


class ExpenseIn(BaseModel):
    service: str
    month: date
    months: int = Field(1, ge=1, le=36)
    amount: float = Field(gt=0, le=1e9)
    currency: costs.Currency
    note: str = Field("", max_length=200)


@router.post("/expenses", status_code=201)
async def add_expense(body: ExpenseIn, admin: PlatformAdmin = Depends(current_admin),
                      session: AsyncSession = CONSOLE_DB) -> dict:
    if body.service not in costs.SERVICES:
        raise HTTPException(422, "Service inconnu")
    month = body.month.replace(day=1)
    if month > abidjan(clock.now()).date():
        raise HTTPException(422, "Ce mois n'a pas encore commencé")
    # converted once, at today's rate: changing the dollar later does not rewrite the past
    xof = round((await _settings(session)).xof(body.amount, body.currency))
    if not 1 <= xof <= 2_000_000_000:
        raise HTTPException(422, "Montant invalide")
    row = Expense(**body.model_dump() | {"month": month, "note": body.note.strip()}, amount_xof=xof, recorded_by=admin.id)
    session.add(row)
    await session.flush()
    return {"id": str(row.id), "amount_xof": xof}


@router.delete("/expenses/{expense_id}", status_code=204)
async def delete_expense(expense_id: UUID, _: PlatformAdmin = Depends(current_admin),
                         session: AsyncSession = CONSOLE_DB) -> None:
    row = await session.get(Expense, expense_id)
    if row is None:
        raise HTTPException(404, "Facture introuvable")
    await session.delete(row)
    await session.flush()
