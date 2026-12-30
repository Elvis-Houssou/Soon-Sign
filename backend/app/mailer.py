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
_OTP = re.compile(r"\b\d{6}\b")

# Body of each template; ctx values are HTML-escaped before formatting.
TEMPLATES = {
    "invitation": (
        "<p>Bonjour {full_name},</p>"
        "<p>Vous êtes invité(e) à rejoindre l'espace {app_name}.</p>"
        '<p><a href="{link}">Créer mon mot de passe</a></p>'
        "<p>Ce lien est valable 7 jours.</p>"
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

    @property
    def link_token(self) -> str | None:
        m = _LINK.search(self.html)
        return m and m.group(1)

    @property
    def otp_code(self) -> str | None:
        m = _OTP.search(self.html)
        return m and m.group(0)


class Mailer:
    async def send(self, to: str, subject: str, html: str, tenant: Tenant,
                   attachments: list[tuple[str, bytes]] = []) -> None:  # noqa: B006 (never mutated)
        raise NotImplementedError


def _text(html: str) -> str:
    """Readable console copy of an email: tags dropped, links kept."""
    html = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", html, flags=re.S)
    return re.sub(r"\n\s*\n+", "\n", _html.unescape(re.sub(r"<[^>]+>", "\n", html))).strip()


class ConsoleMailer(Mailer):
    def __init__(self) -> None:
        self.outbox: list[OutboxMessage] = []

    async def send(self, to, subject, html, tenant, attachments=[]):  # noqa: B006
        self.outbox.append(OutboxMessage(to, subject, html, list(attachments)))
        # print, not logging: no log handler is configured in dev, so codes and links never showed
        print(f"--- Email pour {to} : {subject}\n{_text(html)}\n---", flush=True)


class ResendMailer(Mailer):
    def __init__(self, api_key: str, platform_domain: str) -> None:
        self.api_key, self.platform_domain = api_key, platform_domain

    async def send(self, to, subject, html, tenant, attachments=[]):  # noqa: B006
        payload = {
            "from": formataddr((tenant.app_name, f"noreply@{self.platform_domain}")), "to": [to], "subject": subject,
            "html": html,
            "attachments": [{"filename": n, "content": base64.b64encode(b).decode()} for n, b in attachments],
        }
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post("https://api.resend.com/emails", json=payload,
                                  headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()


def make_mailer(settings: Settings) -> Mailer:
    if settings.mail_backend == "resend":
        return ResendMailer(settings.resend_api_key, settings.platform_domain)
    return ConsoleMailer()


def get_mailer(request: Request) -> Mailer:
    return request.app.state.mailer
