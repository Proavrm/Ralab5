"""Seleção do motor de base, sem abrir ligações."""
from __future__ import annotations

import os


class PostgresAccessError(RuntimeError):
    """Erro de ligação, transação ou configuração PostgreSQL da Beta."""


def selected_engine() -> str:
    value = os.environ.get("RALAB_DB_ENGINE", "sqlite").strip().lower() or "sqlite"
    if value not in {"sqlite", "postgres"}:
        raise PostgresAccessError("RALAB_DB_ENGINE deve ser sqlite ou postgres.")
    return value
