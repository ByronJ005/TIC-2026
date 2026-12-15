"""Sesión para comprobaciones sin escrituras ni consumo de secuencias."""
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.database import SessionLocal, engine


@contextmanager
def read_only_session() -> Iterator[Session]:
    if engine.url.get_backend_name() != "postgresql" or engine.url.host not in {"localhost", "127.0.0.1"}:
        raise ValueError("Se requiere PostgreSQL local")
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        yield db
