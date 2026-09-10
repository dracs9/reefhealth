"""Database engine + session factory (SQLite)."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from reef_ai.db.models import Base

logger = logging.getLogger("reef_ai.db.session")


def make_engine(db_url: str, echo: bool = False) -> Engine:
    """Create an engine for the given URL and ensure the schema exists.

    For SQLite we pass ``check_same_thread=False`` so the engine is usable from
    FastAPI's threadpool workers.
    """
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    engine = create_engine(db_url, echo=echo, future=True, connect_args=connect_args)
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    return engine


def ensure_schema(engine: Engine) -> list[str]:
    """Add columns the models declare but an existing database is missing.

    ``create_all`` creates missing *tables*, never missing *columns*, so a
    station whose ``reef_ai.db`` predates the capture-provenance fields would
    fail on every insert. This walks the declared metadata and issues
    ``ALTER TABLE ... ADD COLUMN`` for each absent nullable column.

    Deliberately minimal: additive only, no type changes, no drops, no data
    migration. Proper migrations (Alembic) are still required before the first
    long deployment — see docs/HARDWARE_READINESS.md section 7.

    Returns the list of ``table.column`` names added.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    added: list[str] = []

    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            present = {col["name"] for col in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                if not column.nullable or column.primary_key:
                    logger.warning(
                        "ensure_schema: cannot add non-nullable column %s.%s to an "
                        "existing database; a real migration is required",
                        table.name,
                        column.name,
                    )
                    continue
                ddl = column.type.compile(engine.dialect)
                conn.execute(
                    text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl}')
                )
                added.append(f"{table.name}.{column.name}")

    if added:
        logger.info("ensure_schema: added %d column(s): %s", len(added), ", ".join(added))
    return added


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Transactional scope: commit on success, roll back on error."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
