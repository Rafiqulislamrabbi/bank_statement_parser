import logging

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.controllers import analysis_controller, health_controller
from app.core.config import settings
from app.core.exceptions import AppError

logging.basicConfig(level=logging.INFO)


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_title, version=settings.app_version)

    # Local development: any localhost/127.0.0.1 port (Live Server, PyCharm's :63342, etc.)
    # and `null` (page opened from file://). Extra origins via CORS_ORIGINS (comma-separated).
    extra = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["null", *extra],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    app.include_router(health_controller.router)
    app.include_router(analysis_controller.router)
    return app


app = create_app()
