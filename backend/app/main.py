import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import models  # noqa: F401  (registers tables)
from app.config import get_settings
from app.db import Base, get_engine, open_session, upgrade_schema
from app.exceptions import AppError
from app.routers import documents, signing, verify
from app.services.maintenance import run_maintenance

log = logging.getLogger("signsafe")


def _maintenance_once() -> None:
    session = open_session()
    try:
        run_maintenance(session, get_settings())
    except Exception:
        session.rollback()
        log.exception("Maintenance failed")
    finally:
        session.close()


async def _maintenance_loop() -> None:
    while True:
        await asyncio.to_thread(_maintenance_once)
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(get_engine())
    upgrade_schema(get_engine())
    task = asyncio.create_task(_maintenance_loop())  # expire old signed copies, upgrade old rows
    try:
        yield
    finally:
        task.cancel()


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
