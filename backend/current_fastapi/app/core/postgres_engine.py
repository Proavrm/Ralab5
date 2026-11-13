"""Ligação PostgreSQL opcional.

O motor predefinido do RaLab5 original continua a ser SQLite. A Beta e a produção futura usam PostgreSQL quando a finalidade está explícita.
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.db_engine import PostgresAccessError, selected_engine

ORIGINAL_MARKER = f"{os.sep}RaLab5{os.sep}"
BETA_MARKER = f"{os.sep}RaLab5-Beta{os.sep}"

__all__ = ["PostgresAccessError", "database_url", "get_engine", "postgres_transaction", "resolve_purpose", "selected_engine"]


def resolve_purpose(purpose: str | None = None) -> str:
    """Com PostgreSQL, a finalidade tem de ser explícita.

    Nesta fase a base de desenvolvimento não é um destino aceite, salvo
    RALAB_ALLOW_DEV_DATABASE=1. Os testes usam purpose='test'.
    """
    chosen = (purpose or os.environ.get("RALAB_DB_PURPOSE", "")).strip().lower()
    if selected_engine() == "postgres" and not chosen:
        raise PostgresAccessError("RALAB_DB_PURPOSE é obrigatório quando o motor é postgres.")
    return chosen or "development"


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
    if purpose == "test":
        database_name = url.rsplit("/", 1)[-1].split("?")[0]
        if database_name in {"ralab5_beta", "ralab5_beta_test"} or not database_name.startswith("ralab5_beta_tmp_"):
            raise PostgresAccessError(f"A finalidade de teste recusa a base persistente {database_name}.")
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
