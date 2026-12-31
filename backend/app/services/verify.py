"""Identity check before a signer may open an advanced document.

One check per channel: a code by email, or the phone number typed again for a shared link. The sender may ask for a
code on the phone (SMS or WhatsApp) instead, for the whole document. A signer reached both ways passes both checks.
"""
import hashlib
import hmac
import re
import time
from uuid import UUID

from app.config import Settings
from app.models import Document, Signer
from app.services.certificate import mask_email

MAX_PHONE_ATTEMPTS = 5
COOKIE_HOURS = 12
_DIGITS = re.compile(r"\D")


def normalize_phone(raw: str | None) -> str:
    """Digits of a Côte d'Ivoire style number, without the international prefix: '+225 07 01…', '00225…' and '07…'
    all give the same string. Other countries keep their digits after a leading 00 or +."""
    digits = _DIGITS.sub("", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("225") and len(digits) > 10:
        digits = digits[3:]
    return digits


def valid_phone(raw: str | None) -> bool:
    return 8 <= len(normalize_phone(raw)) <= 15


def mask_phone(raw: str | None) -> str:
    digits = normalize_phone(raw)
    return f"•• •• •• {digits[-2:]}" if len(digits) >= 2 else "••"


def required(doc: Document) -> bool:
    return doc.signature_level == "advanced"


def methods_for(signer: Signer, doc: Document) -> list[str]:
    by_phone = f"{doc.phone_via}_code" if doc.phone_via else "phone_match"
    if signer.channel == "both":
        return ["email_code", by_phone]
    if doc.phone_code:
        return [by_phone]
    return ["phone_match" if signer.channel == "link" else "email_code"]


def checks(signer: Signer, doc: Document) -> list[dict[str, str]]:
    """Each check with where it goes, masked: shown to the signer, then kept in the evidence."""
    return [{"method": m, "target": mask_email(signer.email or "") if m == "email_code" else mask_phone(signer.phone)}
            for m in methods_for(signer, doc)]


def phone_matches(signer: Signer, typed: str | None) -> bool:
    expected = normalize_phone(signer.phone)
    return bool(expected) and hmac.compare_digest(expected, normalize_phone(typed))


# --- the browser keeps the proof of verification: a signed cookie bound to one signer, valid COOKIE_HOURS ---

def cookie_name(signer_id: UUID) -> str:
    return f"ss_sv_{signer_id.hex}"


def _mac(settings: Settings, signer_id: UUID, expires: int) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"verify|{signer_id}|{expires}".encode(), hashlib.sha256).hexdigest()


def issue_cookie(settings: Settings, signer_id: UUID, now: float | None = None) -> str:
    expires = int((now or time.time()) + COOKIE_HOURS * 3600)
    return f"{expires}.{_mac(settings, signer_id, expires)}"


def cookie_ok(settings: Settings, signer_id: UUID, value: str | None, now: float | None = None) -> bool:
    expires, _, mac = (value or "").partition(".")
    if not expires.isdigit() or int(expires) < (now or time.time()):
        return False
    return hmac.compare_digest(mac, _mac(settings, signer_id, int(expires)))
