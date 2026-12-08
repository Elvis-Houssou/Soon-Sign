import io
import re
import uuid
import xml.etree.ElementTree as ET

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Tenant, User
from app.security import require_admin
from app.storage import Storage, get_storage
from app.tenancy import current_tenant, logo_url, tenant_db

router = APIRouter()

MAX_LOGO = 1_000_000
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
MONO = re.compile(r"^[A-ZÀ-ÖØ-Þ]{1,3}$")  # A-Z plus accented capitals (É, Ç, ...)
BAD_ELEMENTS = {"script", "foreignobject", "iframe", "embed", "object", "set", "animate", "animatemotion", "animatetransform"}
BAD_CSS = re.compile(r"javascript:|@import|url\(\s*['\"]?\s*(?!#)", re.I)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def _luminance(hex_color: str) -> float:  # same formula as maquettes/marque.html
    c = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def check_color(color: str) -> str:
    """Upper-cased #RRGGBB, or 422 unless white text on it reaches a 4.5 contrast ratio."""
    if not HEX.fullmatch(color):
        raise HTTPException(422, "Couleur invalide : format attendu #RRGGBB")
    color = color.upper()
    if 1.05 / (_luminance(color) + 0.05) < 4.5:
        raise HTTPException(422, "Couleur trop claire pour du texte blanc")
    return color


class BrandIn(BaseModel):
    app_name: str | None = None
    color: str | None = None
    mono: str | None = None


def _brand(tenant: Tenant) -> dict:
    return {"app_name": tenant.app_name, "color": tenant.color, "mono": tenant.mono, "logo_url": logo_url(tenant)}


@router.patch("/api/branding")
async def update_brand(body: BrandIn, tenant: Tenant = Depends(current_tenant), _: User = Depends(require_admin),
                       session: AsyncSession = Depends(tenant_db)) -> dict:
    values = body.model_dump(exclude_none=True)
    if not values:
        raise HTTPException(422, "Aucune modification fournie")
    if "app_name" in values:
        values["app_name"] = values["app_name"].strip()
        if not 2 <= len(values["app_name"]) <= 60:
            raise HTTPException(422, "Le nom doit comporter de 2 à 60 caractères")
    if "color" in values:
        values["color"] = check_color(values["color"])
    if "mono" in values and not MONO.fullmatch(values["mono"]):
        raise HTTPException(422, "Le monogramme doit comporter 1 à 3 lettres majuscules")
    await session.execute(update(Tenant).where(Tenant.id == tenant.id).values(**values))
    await session.flush()
    for k, v in values.items():
        setattr(tenant, k, v)
    return _brand(tenant)


def _check_png(data: bytes) -> None:
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            im.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(422, "Logo refusé : image PNG illisible.")
    if w < 512 or h < 512:
        raise HTTPException(422, "Logo refusé : le PNG doit faire au moins 512 × 512 pixels.")
    if w > 4096 or h > 4096:
        raise HTTPException(422, "Logo refusé : le PNG ne doit pas dépasser 4096 × 4096 pixels.")


def _check_svg(data: bytes) -> None:
    unsafe = HTTPException(422, "Logo refusé : fichier SVG non sûr.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise unsafe
    if re.search(r"<!\s*(doctype|entity)", text, re.I):
        raise unsafe
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise HTTPException(422, "Logo refusé : fichier SVG illisible.")
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise HTTPException(422, "Logo refusé : fichier SVG illisible.")
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if el.tag.rsplit("}", 1)[-1].lower() in BAD_ELEMENTS or (el.text and BAD_CSS.search(el.text)):
            raise unsafe
        for name, value in el.attrib.items():
            local = name.rsplit("}", 1)[-1].lower()
            if (local.startswith("on") or (local == "href" and not value.strip().startswith("#"))
                    or BAD_CSS.search(value)):
                raise unsafe


@router.post("/api/branding/logo")
async def upload_logo(file: UploadFile, tenant: Tenant = Depends(current_tenant), _: User = Depends(require_admin),
                      session: AsyncSession = Depends(tenant_db), storage: Storage = Depends(get_storage)) -> dict:
    data = await file.read(MAX_LOGO + 1)
    if len(data) > MAX_LOGO:
        raise HTTPException(413, "Logo trop volumineux : 1 Mo maximum")
    # Type from content, never from the client's Content-Type.
    if data.startswith(PNG_MAGIC):
        ext, check = "png", _check_png
    elif b"<svg" in data[:4096].lower():
        ext, check = "svg", _check_svg
    else:
        raise HTTPException(422, "Logo refusé : seuls les formats PNG et SVG sont acceptés.")
    check(data)
    key = f"{tenant.id}/branding/logo-{uuid.uuid4().hex[:8]}.{ext}"
    storage.put(key, data, "image/png" if ext == "png" else "image/svg+xml")
    await session.execute(update(Tenant).where(Tenant.id == tenant.id).values(logo_key=key))
    await session.flush()
    tenant.logo_key = key
    return {"logo_key": key, **_brand(tenant)}


@router.get("/api/branding/logo")
async def get_logo(tenant: Tenant = Depends(current_tenant), storage: Storage = Depends(get_storage)) -> Response:
    if not tenant.logo_key:
        raise HTTPException(404, "Aucun logo")
    media = "image/png" if tenant.logo_key.endswith(".png") else "image/svg+xml"
    return Response(storage.get(tenant.logo_key), media_type=media, headers={
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": CSP, "Cache-Control": "max-age=300"})
