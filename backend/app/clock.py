from datetime import UTC, datetime


def now() -> datetime:
    """Seule source de l'heure : les tests la figent via monkeypatch."""
    return datetime.now(UTC)
