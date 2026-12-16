import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import models  # noqa: F401  (registers tables)
from app.config import get_settings
from app.db import Base, get_engine
from app.exceptions import AppError
from app.routers import documents, signing, verify

log = logging.getLogger("signsafe")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(get_engine())
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="SignSafe API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Session-Token"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "message": exc.message, **exc.extra},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception):
        log.exception("Unhandled error", exc_info=exc)
        return JSONResponse(status_code=500, content={"error": "internal_error", "message": "Something went wrong."})

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    app.include_router(documents.router)
    app.include_router(signing.router)
    app.include_router(verify.router)
    return app


app = create_app()
