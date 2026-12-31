"""What each organisation consumes at the paid providers, counted month by month as it happens."""
import logging
from typing import Literal
from uuid import UUID

from sqlalchemy import text

from app import clock, db
from app.frdates import abidjan

log = logging.getLogger(__name__)

Kind = Literal["email", "sms", "whatsapp"]


async def count(tenant_id: UUID | None, kind: Kind, quantity: int = 1) -> None:
    """After the message left, in its own transaction: a counter never blocks nor undoes a message."""
    if tenant_id is None:  # sent by Soon itself, e.g. integrity alerts
        return
    try:
        async for s in db.get_session(tenant_id):
            await s.execute(text(
                "INSERT INTO usage_counters (tenant_id, month, kind, quantity) VALUES (:t, :m, :k, :q) "
                "ON CONFLICT (tenant_id, month, kind) DO UPDATE SET quantity = usage_counters.quantity + :q"),
                {"t": tenant_id, "m": abidjan(clock.now()).date().replace(day=1), "k": kind, "q": quantity})
    except Exception:
        log.exception("Consommation non comptée (%s) pour %s", kind, tenant_id)
