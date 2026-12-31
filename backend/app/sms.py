"""Verification codes sent to phones, by SMS or by WhatsApp message.
SMS: Orange (Côte d'Ivoire only) or Twilio (all countries). WhatsApp: Meta's Cloud API."""
import re
import time
import unicodedata
from typing import Literal

import httpx
from fastapi import Request

from app import usage
from app.config import Settings
from app.models import Tenant

_IVORIAN_MOBILE = re.compile(r"0[157]\d{8}")


def e164(raw: str | None) -> str | None:
    """'07 01 02 03 04' and '+225 07…' -> '+2250701020304'; '+33 6…' -> '+336…'; None if no text can reach it."""
    raw = (raw or "").strip()
    digits = re.sub(r"\D", "", raw)
    international = raw.startswith("+")
    if digits.startswith("00"):
        digits, international = digits[2:], True
    national = digits.removeprefix("225")
    if _IVORIAN_MOBILE.fullmatch(national):
        return f"+225{national}"
    if international and not digits.startswith("225") and re.fullmatch(r"[1-9]\d{7,14}", digits):
        return f"+{digits}"
    return None


def code_text(tenant: Tenant, code: str, minutes: int) -> str:
    # Plain ASCII: a single accent outside the SMS alphabet would double the price of the message.
    name = unicodedata.normalize("NFKD", tenant.app_name).encode("ascii", "ignore").decode()
    return f"{name} : votre code est {code}. Valable {minutes} minutes. Ne le communiquez jamais."


class ConsoleSms:
    def __init__(self) -> None:
        self.outbox: list[tuple[str, str]] = []

    async def send(self, to: str, text: str) -> None:
        self.outbox.append((to, text))
        print(f"--- SMS pour {to}\n{text}\n---", flush=True)


class OrangeSms:
    def __init__(self, client_id: str, secret: str, sender: str) -> None:
        self.auth, self.sender = (client_id, secret), sender
        self._token, self._until = "", 0.0

    async def send(self, to: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=20) as client:
            if time.monotonic() > self._until:
                r = await client.post("https://api.orange.com/oauth/v3/token", auth=self.auth,
                                      data={"grant_type": "client_credentials"})
                r.raise_for_status()
                self._token = r.json()["access_token"]
                self._until = time.monotonic() + int(r.json().get("expires_in", 3600)) - 60
            message = {"address": f"tel:{to}", "senderAddress": "tel:+2250000",
                       "outboundSMSTextMessage": {"message": text}}
            if self.sender:
                message["senderName"] = self.sender
            r = await client.post("https://api.orange.com/smsmessaging/v1/outbound/tel%3A%2B2250000/requests",
                                  json={"outboundSMSMessageRequest": message},
                                  headers={"Authorization": f"Bearer {self._token}"})
            if r.status_code == 401:
                self._until = 0.0  # revoked early: the next message asks for a new one
            r.raise_for_status()


class TwilioSms:
    def __init__(self, account: str, key: str, secret: str, sender: str) -> None:
        self.account, self.auth, self.sender = account, (key, secret), sender

    async def send(self, to: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(f"https://api.twilio.com/2010-04-01/Accounts/{self.account}/Messages.json",
                                  auth=self.auth, data={"To": to, "From": self.sender, "Body": text})
            r.raise_for_status()


Sms = ConsoleSms | OrangeSms | TwilioSms


def make_sms(settings: Settings) -> Sms | None:
    """None: no provider yet in production, the option is not offered."""
    if settings.sms_backend == "orange":
        return OrangeSms(settings.sms_key, settings.sms_secret, settings.sms_sender)
    if settings.sms_backend == "twilio":
        return TwilioSms(settings.sms_account, settings.sms_key, settings.sms_secret, settings.sms_sender)
    return None if settings.env == "prod" else ConsoleSms()


class ConsoleWhatsApp:
    def __init__(self) -> None:
        self.outbox: list[tuple[str, str]] = []

    async def send(self, to: str, code: str) -> None:
        self.outbox.append((to, code))
        print(f"--- WhatsApp pour {to}\nVotre code est {code}\n---", flush=True)


class MetaWhatsApp:
    """Meta fixes the wording of a code message (template of category "authentication"): only the code is ours."""
    def __init__(self, phone_id: str, token: str, template: str) -> None:
        self.phone_id, self.token, self.template = phone_id, token, template

    async def send(self, to: str, code: str) -> None:
        value = [{"type": "text", "text": code}]
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"https://graph.facebook.com/v23.0/{self.phone_id}/messages",
                headers={"Authorization": f"Bearer {self.token}"},
                json={"messaging_product": "whatsapp", "to": to, "type": "template", "template": {
                    "name": self.template, "language": {"code": "fr"}, "components": [
                        {"type": "body", "parameters": value},
                        {"type": "button", "sub_type": "url", "index": "0", "parameters": value}]}})
            r.raise_for_status()


WhatsApp = ConsoleWhatsApp | MetaWhatsApp


def make_whatsapp(settings: Settings) -> WhatsApp | None:
    if settings.whatsapp_backend == "meta":
        return MetaWhatsApp(settings.whatsapp_phone_id, settings.whatsapp_token, settings.whatsapp_template)
    return None if settings.env == "prod" else ConsoleWhatsApp()


State = Literal["ready", "plan", "off"]


def phone_states(request: Request, tenant: Tenant) -> dict[str, State]:
    """Per way to reach a phone. plan: a higher plan is needed; off: the platform has no provider."""
    return {via: "off" if getattr(request.app.state, via) is None else "ready" if tenant.pro else "plan"
            for via in ("sms", "whatsapp")}


async def send_phone_code(request: Request, tenant: Tenant, via: str, to: str, code: str, minutes: int) -> None:
    """httpx.HTTPError if it did not leave."""
    provider = getattr(request.app.state, via)
    if provider is None:
        raise httpx.HTTPError(f"aucun fournisseur ({via})")
    text = code if via == "whatsapp" else code_text(tenant, code, minutes)
    await provider.send(to, text)
    # billed by parts of 153 characters once past 160: a very long organisation name
    await usage.count(tenant.id, via, 1 if len(text) <= 160 else -(-len(text) // 153))
