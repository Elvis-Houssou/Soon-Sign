from fastapi import FastAPI

from app.config import Settings
from app.tenancy import router as tenancy_router


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="Soon Sign")
    app.state.settings = settings or Settings()

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(tenancy_router)

    return app
