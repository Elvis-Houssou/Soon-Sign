"""What the platform costs, month by month, and what each client and each plan brings in.

An invoice typed in the console is the truth for its months. Without one, the month is estimated: the provider's price
times what was really consumed. Everything here is computed in FCFA, without touching the database."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.billing import add_months

Currency = Literal["XOF", "EUR", "USD"]
EUR = 655.957  # fixed parity of the CFA franc
GB = 1_000_000_000
QUOTAS = {"starter": (50, 5), "business": (500, 50)}  # documents a month, GB: as sold on the home page


@dataclass(frozen=True)
class Service:
    name: str
    group: str
    role: str
    source: str = ""  # where the starting price comes from; shown next to it
    checked: bool = False  # read on the provider's page on 31/12/2026
    drives: str | None = None  # consumption that makes its bill grow, and that shares it between clients
    unit: str = ""
    per: int = 1  # the unit price is for this many


HOST, DOCS, MSG, TRUST = "Hébergement", "Documents", "Messages", "Confiance et divers"
SERVICES = {
    "hetzner": Service("Hetzner", HOST, "Le serveur où tourne l'application",
                       "CX33 à 8,99 € et sa sauvegarde, estimée à 1,80 €, hors taxes", True),
    "neon": Service("Neon", HOST, "La base de données", "0,106 $ de l'heure, base toujours active au plus petit réglage", True),
    "domain": Service("Nom de domaine", HOST, "L'adresse soonsign.com", "Ordre de grandeur, à vérifier chez le registraire"),
    "cloudflare": Service("Cloudflare", DOCS, "Protection du site et stockage des documents",
                          "0,0185 $ par Go, 10 Go gratuits", True, "storage", "Go"),
    "amazon": Service("Amazon", DOCS, "La copie de sauvegarde des documents", "Prix de Paris à vérifier", False, "storage", "Go"),
    "resend": Service("Resend", MSG, "L'envoi des emails", "Offre Pro : 50 000 emails, puis 0,90 $ les 1 000", True,
                      "email", "1 000 emails", 1000),
    "orange": Service("Orange", MSG, "Les codes par SMS", "72 600 FCFA les 10 000 SMS", True, "sms", "SMS"),
    "twilio": Service("Twilio", MSG, "Les codes par SMS, si tu ne prends pas Orange", "0,4925 $ par SMS vers la Côte d'Ivoire",
                      True, "sms", "SMS"),
    "whatsapp": Service("WhatsApp", MSG, "Les codes par message WhatsApp", "Prix de Meta à vérifier", False, "whatsapp", "message"),
    "seal": Service("Certificat du sceau", TRUST, "Le cachet qui protège les PDF signés",
                    "Environ 400 € par an, à vérifier selon le fournisseur"),
    "other": Service("Autres dépenses", TRUST, "Publicité, comptable, téléphone… : seulement tes factures"),
}


class Rate(BaseModel):
    active: bool = True  # False: not used, never estimated
    currency: Currency = "USD"
    fixed: float = Field(0, ge=0, le=1e9)  # a month
    unit_price: float = Field(0, ge=0, le=1e9)
    included: float = Field(0, ge=0, le=1e12)  # consumption covered by the fixed part


def _default_rates() -> dict[str, Rate]:
    return {
        "hetzner": Rate(currency="EUR", fixed=10.79), "neon": Rate(fixed=19.35), "domain": Rate(currency="XOF", fixed=2000),
        "cloudflare": Rate(unit_price=0.0185, included=10), "amazon": Rate(unit_price=0.005),
        "resend": Rate(fixed=20, unit_price=0.9, included=50_000), "orange": Rate(currency="XOF", unit_price=7.26),
        "twilio": Rate(active=False, unit_price=0.4925), "whatsapp": Rate(unit_price=0.004),
        "seal": Rate(currency="EUR", fixed=33.33), "other": Rate(currency="XOF"),
    }


class CostSettings(BaseModel):
    usd: float = Field(600, ge=100, le=5000)  # FCFA for one dollar
    rates: dict[str, Rate] = Field(default_factory=_default_rates)

    def xof(self, amount: float, currency: Currency) -> float:
        return amount * {"XOF": 1, "EUR": EUR, "USD": self.usd}[currency]

    def estimate(self, service: str, quantity: float) -> float:
        r = self.rates[service]
        extra = max(0.0, quantity - r.included) / SERVICES[service].per
        return self.xof(r.fixed + extra * r.unit_price, r.currency) if r.active else 0.0


@dataclass
class Client:
    id: UUID
    name: str
    plan: str
    free: bool
    open: bool  # not suspended today
    since: date  # first day of the month it was created


@dataclass
class Bill:
    service: str
    month: date
    months: int
    amount_xof: int


@dataclass
class Income:
    tenant_id: UUID
    amount: int
    paid_on: date
    covers_from: date
    covers_until: date


@dataclass
class Data:
    settings: CostSettings
    clients: list[Client]
    bills: list[Bill] = field(default_factory=list)
    incomes: list[Income] = field(default_factory=list)
    counters: dict[tuple[UUID, date, str], int] = field(default_factory=dict)  # email, sms, whatsapp, document
    stored: dict[tuple[UUID, date], int] = field(default_factory=dict)  # bytes added that month

    def used(self, client: Client, month: date) -> dict[str, float]:
        size = sum(n for (t, m), n in self.stored.items() if t == client.id and m <= month)
        return {k: self.counters.get((client.id, month, k), 0) for k in ("document", "email", "sms", "whatsapp")} | {
            "storage": size / GB}


def _earned(p: Income, month: date) -> float:
    """A payment of several months belongs to each of them, day by day."""
    last = add_months(month, 1)
    days = (min(p.covers_until.toordinal() + 1, last.toordinal()) - max(p.covers_from.toordinal(), month.toordinal()))
    return p.amount * max(0, days) / (p.covers_until.toordinal() + 1 - p.covers_from.toordinal())


def _shares(clients: list[Client], used: dict[UUID, dict[str, float]], drives: str | None) -> dict[UUID, float]:
    """By consumption when the service has one, else equal parts between the clients that are open."""
    weights = {c.id: used[c.id][drives] for c in clients} if drives else {}
    if not sum(weights.values()):
        weights = {c.id: 1.0 for c in clients if c.open}
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()} if total else {}


def first_month(data: Data, today: date) -> date:
    return min([c.since for c in data.clients] + [b.month for b in data.bills], default=today.replace(day=1))


def report(data: Data, month: date, today: date) -> dict:
    clients = [c for c in data.clients if c.since <= month]
    used = {c.id: data.used(c, month) for c in clients}
    total_used = {k: sum(u[k] for u in used.values()) for k in ("document", "email", "sms", "whatsapp", "storage")}
    running = bool(clients)  # nothing is estimated before the first client
    services, parts = [], defaultdict(dict)
    for key, service in SERVICES.items():
        bills = [b.amount_xof / b.months for b in data.bills
                 if b.service == key and b.month <= month < add_months(b.month, b.months)]
        estimate = data.settings.estimate(key, total_used[service.drives] if service.drives else 0) if running else 0.0
        cost = sum(bills) if bills else estimate
        services.append({"id": key, "used": total_used[service.drives] if service.drives else None, "estimate": round(estimate),
                         "invoiced": round(sum(bills)) if bills else None, "cost": round(cost),
                         "missing": not bills and estimate >= 1 and month < today.replace(day=1)})
        for client_id, share in _shares(clients, used, service.drives).items():
            parts[client_id][key] = cost * share
    revenue = {c.id: sum(_earned(p, month) for p in data.incomes if p.tenant_id == c.id) for c in clients}
    rows = []
    for c in clients:
        cost, quota = sum(parts[c.id].values()), QUOTAS.get(c.plan)
        rows.append({"id": str(c.id), "name": c.name, "plan": c.plan, "free": c.free, "open": c.open, **used[c.id],
                     "over": bool(quota) and (used[c.id]["document"] > quota[0] or used[c.id]["storage"] > quota[1]),
                     "quota": quota, "revenue": round(revenue[c.id]), "cost": round(cost),
                     "margin": round(revenue[c.id]) - round(cost),
                     "by_service": {k: round(v) for k, v in parts[c.id].items() if round(v)}})
    total = {"revenue": round(sum(revenue.values())), "cost": sum(s["cost"] for s in services),
             "received": sum(p.amount for p in data.incomes if p.paid_on.replace(day=1) == month),
             "estimated": any(s["cost"] and s["invoiced"] is None for s in services)}
    return {"month": month, "services": services, "tenants": rows,
            "total": total | {"margin": total["revenue"] - total["cost"]}}


def history(data: Data, today: date, count: int = 12) -> list[dict]:
    this = today.replace(day=1)
    return [{"month": m, **report(data, m, today)["total"]} for m in (add_months(this, i - count + 1) for i in range(count))]


def catalogue(settings: CostSettings) -> list[dict]:
    """Prices for the console; `fixed_xof` and `unit_xof` (for one, not for a thousand) feed its simulator."""
    out = []
    for key, s in SERVICES.items():
        r = settings.rates[key]
        out.append({"id": key, "name": s.name, "group": s.group, "role": s.role, "source": s.source, "checked": s.checked,
                    "drives": s.drives, "unit": s.unit, **r.model_dump(),
                    "fixed_xof": settings.xof(r.fixed, r.currency) if r.active else 0,
                    "unit_xof": settings.xof(r.unit_price, r.currency) / s.per if r.active else 0})
    return out
