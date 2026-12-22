from functools import lru_cache
from typing import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def open_session() -> Session:
    return _session_factory()()


def get_db() -> Iterator[Session]:
    session = _session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


_UPGRADES = (
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS kind VARCHAR(8) NOT NULL DEFAULT 'pdf'",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS snapshot BYTEA",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS signed_data_expires_at TIMESTAMPTZ",
    "ALTER TABLE documents ALTER COLUMN file_data DROP NOT NULL",
)


def upgrade_schema(engine: Engine) -> None:
    """create_all only makes missing tables, so add the new columns to an existing database."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for statement in _UPGRADES:
            conn.execute(text(statement))
