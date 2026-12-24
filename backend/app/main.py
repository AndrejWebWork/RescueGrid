"""RESCUE GRID API. Simulation only."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.config import settings
from app.api.http import router

BLOCKED = ("dispatch", "public-alert", "notify-public", "traffic-signal")


def create_app() -> FastAPI:
    app = FastAPI(
        title="RESCUE GRID",
        version=__version__,
        description=(
            "Research and preparedness simulator. It does not dispatch responders, "
            "send public alerts, or declare that any route or building is safe."
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def simulation_guard(request: Request, call_next):
        path = request.url.path.lower()
        if any(token in path for token in BLOCKED):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": "This prototype cannot send alerts, control signals, or dispatch resources.",
                    "simulation_only": True,
                },
            )
        response = await call_next(request)
        response.headers["X-Rescue-Grid-Mode"] = "simulation"
        return response

    app.include_router(router)

    @app.on_event("startup")
    def load_city_extract() -> None:
        from app.ingestion.city import attach_city_osm
        from app.store import get_store

        try:
            app.state.osm_detail = attach_city_osm(get_store())
        except Exception as exc:
            app.state.osm_detail = f"OSM city extract was not attached: {exc}"

    return app


app = create_app()
