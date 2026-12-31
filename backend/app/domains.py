"""Own address of an organisation (signe.client.com): the provider that serves it with an HTTPS certificate."""
import httpx
from fastapi import Request

from app.config import Settings

_TIMED_OUT = "_timed_out"


class ConsoleDomains:
    """No DNS locally: accepted at the first check."""
    def __init__(self) -> None:
        self._checked: set[str] = set()

    async def create(self, host: str) -> str:
        return f"local-{host}"

    async def active(self, domain_id: str, *, verify: bool = False) -> bool:
        if verify:
            self._checked.add(domain_id)
        return domain_id in self._checked

    async def delete(self, domain_id: str) -> None:
        self._checked.discard(domain_id)


class CloudflareDomains:
    """Cloudflare for SaaS, custom hostnames of the platform's zone."""
    SSL = {"ssl": {"method": "http", "type": "dv"}}

    def __init__(self, token: str, zone: str) -> None:
        self.token, self.zone = token, zone

    async def _call(self, method: str, path: str = "", json: dict | None = None) -> dict:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.request(method, f"https://api.cloudflare.com/client/v4/zones/{self.zone}/custom_hostnames{path}",
                                     json=json, headers={"Authorization": f"Bearer {self.token}"})
            r.raise_for_status()
            return r.json()

    async def create(self, host: str) -> str:
        return (await self._call("POST", json={"hostname": host, **self.SSL}))["result"]["id"]

    async def active(self, domain_id: str, *, verify: bool = False) -> bool:
        d = (await self._call("GET", f"/{domain_id}"))["result"]
        ssl = (d.get("ssl") or {}).get("status", "")
        if verify and ssl.endswith(_TIMED_OUT):  # Cloudflare stopped trying: ask it to start again
            await self._call("PATCH", f"/{domain_id}", self.SSL)
        return d["status"] in ("active", "active_redeploying") and ssl == "active"

    async def delete(self, domain_id: str) -> None:
        await self._call("DELETE", f"/{domain_id}")


Domains = ConsoleDomains | CloudflareDomains


def make_domains(settings: Settings) -> Domains | None:
    """None: not configured yet in production, the option is shown as not available."""
    if settings.domains_backend == "cloudflare":
        return CloudflareDomains(settings.cloudflare_token, settings.cloudflare_zone)
    return None if settings.env == "prod" else ConsoleDomains()


def get_domains(request: Request) -> Domains | None:
    return request.app.state.domains
