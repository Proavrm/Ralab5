"""Ligação PostgreSQL opcional.

O motor predefinido da aplicação continua a ser SQLite. Nada neste módulo
é importado pelo arranque atual.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

ORIGINAL_MARKER = f"{os.sep}RaLab5{os.sep}"
BETA_MARKER = f"{os.sep}RaLab5-Beta{os.sep}"


class PostgresAccessError(RuntimeError):
    """Erro de ligação, transação ou configuração PostgreSQL da Beta."""


def selected_engine() -> str:
    value = os.environ.get("RALAB_DB_ENGINE", "sqlite").strip().lower() or "sqlite"
    if value not in {"sqlite", "postgres"}:
        raise PostgresAccessError("RALAB_DB_ENGINE deve ser sqlite ou postgres.")
    return value


def database_url(purpose: str = "development") -> str:
    if purpose == "development":
        url = os.environ.get("RALAB_DATABASE_URL", "").strip()
    elif purpose == "test":
        url = os.environ.get("RALAB_TEST_DATABASE_URL", "").strip()
    elif purpose == "production":
        url = os.environ.get("RALAB_PRODUCTION_DATABASE_URL", "").strip()
    else:
        raise PostgresAccessError(f"Finalidade desconhecida: {purpose}")
    if not url:
        raise PostgresAccessError(f"Falta a URL PostgreSQL para {purpose}.")
    if url.startswith("sqlite"):
        raise PostgresAccessError("A camada PostgreSQL recusa uma URL SQLite.")
    normalized = url.replace("/", os.sep)
    if ORIGINAL_MARKER in normalized and BETA_MARKER not in normalized:
        raise PostgresAccessError("A URL aponta para a instalação RaLab5 original.")
    return url


@lru_cache(maxsize=8)
def get_engine(purpose: str = "development") -> Engine:
    return create_engine(
        database_url(purpose),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )


@contextmanager
def postgres_transaction(purpose: str = "development") -> Iterator[Connection]:
    engine = get_engine(purpose)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        yield connection
        transaction.commit()
    except SQLAlchemyError as exc:
        transaction.rollback()
        raise PostgresAccessError(str(exc)) from exc
    except Exception:
        transaction.rollback()
        raise
    finally:
        connection.close()
