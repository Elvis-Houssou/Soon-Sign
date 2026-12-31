import base64
import html as _html
import re
from email.utils import formataddr
from dataclasses import dataclass, field

import httpx
from fastapi import Request

from app.config import Settings
from app.models import Tenant


_LINK = re.compile(r"/(?:invitation|s|reinitialiser)/([A-Za-z0-9_-]+)")
_LOCAL = re.compile(r"[a-z0-9._%+-]+")  # fullmatch: also proves the @domain suffix was the expected one
_OTP = re.compile(r"\b\d{6}\b")

# Body of each template; ctx values are HTML-escaped before formatting.
TEMPLATES = {
    "invitation": (
        "<p>Bonjour {full_name},</p>"
        "<p>Vous êtes invité(e) à rejoindre l'espace {app_name}.</p>"
        '<p><a href="{link}">Créer mon mot de passe</a></p>'
        "<p>Ce lien est valable 7 jours.</p>"
    ),
    "already_client": (
        "<p>Bonjour {full_name},</p>"
        "<p>Vous avez demandé un essai, mais vous avez déjà un espace {app_name}.</p>"
        '<p><a href="{link}">Me connecter</a></p>'
        "<p>Mot de passe oublié ? Vous pouvez en choisir un nouveau depuis cette page.</p>"
    ),
    "reinitialisation": (
        "<p>Bonjour {full_name},</p>"
        "<p>Vous avez demandé à réinitialiser votre mot de passe {app_name}.</p>"
        '<p><a href="{link}">Choisir un nouveau mot de passe</a></p>'
        "<p>Ce lien est valable 1 heure. Si vous n'êtes pas à l'origine de cette demande, ignorez cet email.</p>"
    ),
    "invite": (
        "<p>Bonjour {full_name},</p>"
        "<p>{sender} vous invite à signer le document « {title} ».</p>"
        "<p>{message}</p>"
        '<p><a href="{link}">Ouvrir le document</a></p>'
    ),
    "otp": (
        '<p style="font-size:28px;letter-spacing:6px"><strong>{code}</strong></p>'
        "<p>Bonjour {full_name}, voici votre code pour ouvrir le document « {title} ».</p>"
        "<p>Ce code est valable {minutes} minutes. Ne le communiquez à personne.</p>"
    ),
    "cc_notice": (
        "<p>Bonjour {full_name},</p>"
        "<p>{sender} vous a mis en copie du document « {title} », envoyé à {to}.</p>"
        "<p>Vous recevrez la version signée par email dès que tout le monde aura signé.</p>"
    ),
    "signed_notice": (
        "<p>Bonjour {sender},</p>"
        "<p>{full_name} a signé le document « {title} » ({ref}).</p>"
    ),
    "refused_notice": (
        "<p>Bonjour {sender},</p>"
        "<p>{full_name} a refusé de signer le document « {title} » ({ref}).</p>"
        "<p>Motif : {reason}</p>"
    ),
    "expired_notice": (
        "<p>Bonjour {sender},</p>"
        "<p>Le document « {title} » ({ref}) a expiré le {date} sans avoir été signé par tous les signataires. "
        "Les liens de signature ne fonctionnent plus.</p>"
    ),
    "completed": (
        "<p>Bonjour {full_name},</p>"
        "<p>Le document « {title} » ({ref}) a été signé par tous les signataires.</p>"
        "<p>Vous trouverez en pièces jointes la version finale scellée et son certificat de preuve. "
        "Conservez-les précieusement.</p>"
    ),
}


def render(template: str, *, tenant: Tenant, **ctx) -> str:
    esc = {k: _html.escape(str(v)) for k, v in ctx.items()}
    app_name = _html.escape(tenant.app_name)
    body = TEMPLATES[template].format(app_name=app_name, **esc)
    footer = "" if tenant.plan == "enterprise" else '<p style="color:#888;font-size:12px">avec Soon Sign</p>'
    return (
        '<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto">'
        f'<div style="background:{_html.escape(tenant.color)};color:#fff;padding:16px;font-size:18px">{app_name}</div>'
        f'<div style="padding:16px">{body}</div>{footer}</div>'
    )


@dataclass
class OutboxMessage:
    to: str
    subject: str
    html: str
    attachments: list[tuple[str, bytes]] = field(default_factory=list)
    sender: str = ""
    reply_to: str | None = None

    @property
    def link_token(self) -> str | None:
        m = _LINK.search(self.html)
        return m and m.group(1)

    @property
    def otp_code(self) -> str | None:
        m = _OTP.search(self.html)
        return m and m.group(0)


class Mailer:
    platform_domain = "soonsign.com"

    async def send(self, to: str, subject: str, html: str, tenant: Tenant,
                   attachments: list[tuple[str, bytes]] = [], author: str = "") -> None:  # noqa: B006 (never mutated)
        """author: login email of the colleague this email is sent for, if any."""
        raise NotImplementedError

    def _platform_sender(self, tenant: Tenant) -> str:
        return formataddr((tenant.app_name, f"noreply@{self.platform_domain}"))

    def envelope(self, tenant: Tenant, author: str) -> tuple[str, str | None]:
        """(From, Reply-To). A downgraded plan falls back to the platform sender by itself."""
        org = tenant.org_email if tenant.pro else None
        reply = author if author and (tenant.mail_from_staff or not org) else org
        for address in (reply, org):  # a colleague outside the validated domain sends from the organisation's address
            if org and tenant.mail_verified and address and _LOCAL.fullmatch(address.removesuffix(f"@{tenant.mail_domain}")):
                return formataddr((tenant.app_name, address)), reply
        return self._platform_sender(tenant), reply or None

    # Sending domain of an organisation: status is "verified" once its DNS records are found.
    async def domain_create(self, name: str) -> tuple[str, list[dict]]:
        raise NotImplementedError

    async def domain_status(self, domain_id: str, *, verify: bool = False) -> tuple[str, list[dict]]:
        raise NotImplementedError

    async def domain_delete(self, domain_id: str) -> None:
        raise NotImplementedError


def _text(html: str) -> str:
    """Readable console copy of an email: tags dropped, links kept."""
    html = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", html, flags=re.S)
    return re.sub(r"\n\s*\n+", "\n", _html.unescape(re.sub(r"<[^>]+>", "\n", html))).strip()


class ConsoleMailer(Mailer):
    def __init__(self) -> None:
        self.outbox: list[OutboxMessage] = []

    async def send(self, to, subject, html, tenant, attachments=[], author=""):  # noqa: B006
        sender, reply = self.envelope(tenant, author)
        self.outbox.append(OutboxMessage(to, subject, html, list(attachments), sender, reply))
        # print, not logging: no log handler is configured in dev, so codes and links never showed
        print(f"--- Email pour {to} : {subject}\nDe : {sender}\nRépondre à : {reply or '-'}\n{_text(html)}\n---", flush=True)

    # No DNS locally: sample records, accepted at the first check.
    async def domain_create(self, name):
        return f"local-{name}", self._records("not_started")

    async def domain_status(self, domain_id, *, verify=False):
        self._checked = getattr(self, "_checked", set()) | ({domain_id} if verify else set())
        status = "verified" if domain_id in self._checked else "pending"
        return status, self._records(status)

    async def domain_delete(self, domain_id):
        self._checked = getattr(self, "_checked", set()) - {domain_id}

    @staticmethod
    def _records(status: str) -> list[dict]:
        return [{"type": "TXT", "name": "resend._domainkey", "value": "p=EXEMPLE-LOCAL", "priority": None, "status": status},
                {"type": "MX", "name": "send", "value": "feedback-smtp.exemple.local", "priority": 10, "status": status},
                {"type": "TXT", "name": "send", "value": "v=spf1 include:exemple.local ~all", "priority": None, "status": status}]


class ResendMailer(Mailer):
    def __init__(self, api_key: str, platform_domain: str) -> None:
        self.api_key, self.platform_domain = api_key, platform_domain

    async def send(self, to, subject, html, tenant, attachments=[], author=""):  # noqa: B006
        sender, reply = self.envelope(tenant, author)
        payload = {
            "from": sender, "to": [to], "subject": subject, "html": html, **({"reply_to": reply} if reply else {}),
            "attachments": [{"filename": n, "content": base64.b64encode(b).decode()} for n, b in attachments],
        }
        async with httpx.AsyncClient(timeout=20) as client:
            headers = {"Authorization": f"Bearer {self.api_key}"}
            r = await client.post("https://api.resend.com/emails", json=payload, headers=headers)
            platform = self._platform_sender(tenant)
            if r.status_code == 403 and sender != platform:  # the client removed its DNS records: never lose the email
                r = await client.post("https://api.resend.com/emails", json=payload | {"from": platform}, headers=headers)
            r.raise_for_status()

    async def _domains(self, method: str, path: str = "", json: dict | None = None) -> dict:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.request(method, f"https://api.resend.com/domains{path}", json=json,
                                     headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()
            return r.json()

    @staticmethod
    def _records(domain: dict) -> list[dict]:  # shown as given: the set varies from one domain to another
        return [{k: rec.get(k) for k in ("type", "name", "value", "priority", "status")} for rec in domain.get("records", [])]

    async def domain_create(self, name):
        d = await self._domains("POST", json={"name": name, "region": "eu-west-1"})
        return d["id"], self._records(d)

    async def domain_status(self, domain_id, *, verify=False):
        if verify:
            await self._domains("POST", f"/{domain_id}/verify")
        d = await self._domains("GET", f"/{domain_id}")
        return d["status"], self._records(d)

    async def domain_delete(self, domain_id):
        await self._domains("DELETE", f"/{domain_id}")


def make_mailer(settings: Settings) -> Mailer:
    if settings.mail_backend == "resend":
        return ResendMailer(settings.resend_api_key, settings.platform_domain)
    return ConsoleMailer()


def get_mailer(request: Request) -> Mailer:
    return request.app.state.mailer
