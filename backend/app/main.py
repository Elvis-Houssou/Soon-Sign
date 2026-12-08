from fastapi import FastAPI

from app.config import Settings
from app.mailer import ConsoleMailer, ResendMailer
from app.routers.auth import router as auth_router
from app.tenancy import router as tenancy_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Soon Sign")
    settings = settings or Settings()
    if settings.env == "prod" and settings.jwt_secret == Settings.model_fields["jwt_secret"].default:
        raise RuntimeError("SS_JWT_SECRET doit être défini en production")
    app.state.settings = settings
    app.state.mailer = (ResendMailer(settings.resend_api_key, settings.platform_domain)
                        if settings.mail_backend == "resend" else ConsoleMailer())

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(tenancy_router)
    app.include_router(auth_router)

    return app
