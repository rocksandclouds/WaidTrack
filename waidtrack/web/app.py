from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import get_settings
from . import routes_admin, routes_auth, routes_harvest, routes_tasks, routes_territory
from .middleware import SecurityMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="WaidTrack", version=__version__, redoc_url=None,
        docs_url="/api/docs" if settings.api_docs else None,
        openapi_url="/api/openapi.json" if settings.api_docs else None,
    )
    app.add_middleware(SecurityMiddleware, settings=settings)

    for module in (routes_auth, routes_admin, routes_territory, routes_tasks, routes_harvest):
        app.include_router(module.router)

    @app.get("/api/health")
    def health():
        # ohne Version: die Adresse ist öffentlich
        return {"status": "ok"}

    dist: Path = settings.dist_dir
    index = dist / "index.html"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        # Unbekannte API-Pfade nicht mit der SPA beantworten
        if path.startswith("api/"):
            raise HTTPException(404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        if index.is_file():
            # index.html nie cachen, damit Updates sofort ankommen (Assets sind gehasht)
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return JSONResponse(
            {"detail": "Frontend nicht gebaut (frontend/: npm ci && npm run build)"}, status_code=503
        )

    return app
