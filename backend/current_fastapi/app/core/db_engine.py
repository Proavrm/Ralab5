"""Seleção do motor de base, sem abrir ligações."""
from __future__ import annotations

import os
from pathlib import Path

SQLITE_SUFFIXES = (".db", ".sqlite", ".sqlite3")
SQLITE_REFUSAL = (
    "SQLite n'est pas supporté. RaLab5-Beta exige PostgreSQL. "
    "Une référence SQLite explicite a été refusée."
)


class PostgresAccessError(RuntimeError):
    """Erro de ligação, transação ou configuração PostgreSQL da Beta."""


def selected_engine() -> str:
    """PostgreSQL é o único motor operacional do RaLab5-Beta."""
    value = os.environ.get("RALAB_DB_ENGINE", "postgres").strip().lower() or "postgres"
    if value != "postgres":
        raise PostgresAccessError(
            "RALAB_DB_ENGINE deve ser postgres. SQLite não é um motor operacional do RaLab5-Beta."
        )
    return "postgres"


def is_sqlite_reference(value: object) -> bool:
    """True se o valor aponta para um ficheiro ou URL SQLite."""
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    lowered = text.lower().replace("\\", "/")
    if (
        lowered.startswith("sqlite:")
        or lowered.startswith("file:")
        or "sqlite:///" in lowered
        or "sqlite+pysqlite://" in lowered
    ):
        return True
    try:
        name = Path(text.split("?", 1)[0]).name.lower()
    except Exception:
        name = lowered.rsplit("/", 1)[-1]
    return name.endswith(SQLITE_SUFFIXES)


def refuse_sqlite_reference(value: object) -> None:
    """Uma referência SQLite nunca é interpretada como PostgreSQL."""
    if is_sqlite_reference(value):
        raise PostgresAccessError(SQLITE_REFUSAL)
