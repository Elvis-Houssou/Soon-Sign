from datetime import datetime
from zoneinfo import ZoneInfo

ABIDJAN = ZoneInfo("Africa/Abidjan")
_MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre")


def abidjan(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("datetime sans fuseau horaire")
    return dt.astimezone(ABIDJAN)


def fr_date(dt: datetime) -> str:
    """'8 décembre 2026', in Abidjan time; month names hard-coded so the system locale never matters."""
    d = abidjan(dt)
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"
