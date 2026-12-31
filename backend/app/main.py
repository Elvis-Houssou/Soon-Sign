from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import Settings
from app.domains import make_domains
from app.mailer import make_mailer
from app.routers.auth import router as auth_router
from app.routers.branding import router as branding_router
from app.routers.console import router as console_router
from app.routers.custom_domain import router as custom_domain_router
from app.routers.documents import router as documents_router
from app.routers.finance import router as finance_router
from app.routers.org_email import router as org_email_router
from app.routers.signing import router as signing_router
from app.routers.trial import router as trial_router
from app.routers.vault import router as vault_router
from app.services.convert import ConversionError
from app.sms import make_sms, make_whatsapp
from app.storage import router as files_router
from app.tenancy import router as tenancy_router


def _check_seal(settings: Settings) -> None:
    """Prod fails fast on a seal that would only break (or carry no weight) at the first completed document."""
    path = settings.seal_p12_path
    if not path.is_file():
        raise RuntimeError(f"SS_SEAL_P12_PATH : certificat de scellement introuvable ({path})")
    if settings.seal_p12_password in {Settings.model_fields["seal_p12_password"].default, "CHANGE_ME"}:
        raise RuntimeError("SS_SEAL_P12_PASSWORD : le mot de passe de développement est refusé en production")
    try:
        key, cert, _ = pkcs12.load_key_and_certificates(path.read_bytes(), settings.seal_p12_password.encode())
    except Exception:
        key = cert = None
    if key is None or cert is None:
        raise RuntimeError(f"SS_SEAL_P12_PATH : certificat de scellement illisible ({path}), vérifiez le mot de passe")
    cn = [a.value for a in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    if cert.issuer == cert.subject or "Soon Sign Dev Seal" in cn:
        raise RuntimeError("SS_SEAL_P12_PATH : certificat de développement (auto-signé) refusé en production")


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Soon Sign")
    settings = settings or Settings()
    weak = {Settings.model_fields["jwt_secret"].default, "CHANGE_ME"}
    if settings.env == "prod" and (settings.jwt_secret in weak or len(settings.jwt_secret.encode()) < 32):
        raise RuntimeError("SS_JWT_SECRET doit être un secret d'au moins 32 octets en production")
    if settings.env == "prod":
        _check_seal(settings)
    app.state.settings = settings
    app.state.mailer = make_mailer(settings)
    app.state.domains = make_domains(settings)
    app.state.sms = make_sms(settings)
    app.state.whatsapp = make_whatsapp(settings)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Données invalides", "errors": jsonable_encoder(exc.errors())}, 422)

    @app.exception_handler(ConversionError)
    async def conversion_failed(request: Request, exc: ConversionError) -> JSONResponse:
        return JSONResponse({"detail": exc.message_fr}, exc.status)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(tenancy_router)
    app.include_router(auth_router)
    app.include_router(files_router)
    app.include_router(branding_router)
    app.include_router(org_email_router)
    app.include_router(custom_domain_router)
    app.include_router(documents_router)
    app.include_router(signing_router)
    app.include_router(vault_router)
    app.include_router(console_router)
    app.include_router(finance_router)
    app.include_router(trial_router)

    return app
