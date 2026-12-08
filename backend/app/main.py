from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import Settings
from app.mailer import ConsoleMailer, ResendMailer
from app.routers.auth import router as auth_router
from app.routers.documents import router as documents_router
from app.routers.signing import router as signing_router
from app.services.convert import ConversionError
from app.storage import router as files_router
from app.tenancy import router as tenancy_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Soon Sign")
    settings = settings or Settings()
    weak = {Settings.model_fields["jwt_secret"].default, "CHANGE_ME"}
    if settings.env == "prod" and (settings.jwt_secret in weak or len(settings.jwt_secret.encode()) < 32):
        raise RuntimeError("SS_JWT_SECRET doit être un secret d'au moins 32 octets en production")
    if settings.env == "prod" and not settings.seal_p12_path.is_file():
        raise RuntimeError(f"SS_SEAL_P12_PATH : certificat de scellement introuvable ({settings.seal_p12_path})")
    app.state.settings = settings
    app.state.mailer = (ResendMailer(settings.resend_api_key, settings.platform_domain)
                        if settings.mail_backend == "resend" else ConsoleMailer())

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Données invalides", "errors": jsonable_encoder(exc.errors())}, 422)

    @app.exception_handler(ConversionError)
    async def conversion_failed(request: Request, exc: ConversionError) -> JSONResponse:
        return JSONResponse({"detail": exc.message_fr}, 400)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(tenancy_router)
    app.include_router(auth_router)
    app.include_router(files_router)
    app.include_router(documents_router)
    app.include_router(signing_router)

    return app
