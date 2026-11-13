"""Ligação por domínio, SQLite ou PostgreSQL.

SQLite continua a ser o caminho predefinido. Com RALAB_DB_ENGINE=postgres
esta camada nunca abre um ficheiro SQLite e fixa o search_path do schema.
"""
from __future__ import annotations

import contextvars
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.db_engine import PostgresAccessError, selected_engine
from app.core.postgres_engine import get_engine, resolve_purpose

SCHEMAS = {
    "core": "core",
    "qsse": "qsse",
    "security": "security",
    "reference": "reference",
}

_BOUND: contextvars.ContextVar[object | None] = contextvars.ContextVar("ralab_bound_connection", default=None)

_DATETIME_SQL = "(to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'), 'YYYY-MM-DD HH24:MI:SS'))"
_TABLE_INFO = re.compile(r'^\s*PRAGMA\s+table_info\(\s*"?([A-Za-z_][A-Za-z0-9_]*)"?\s*\)\s*$', re.IGNORECASE)
_PRAGMA_IGNORED = re.compile(r"^\s*PRAGMA\s+(foreign_keys|journal_mode)\b", re.IGNORECASE)
_SQLITE_MASTER = re.compile(
    r"""SELECT\s+name\s+FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*(?:'table'|"table")""",
    re.IGNORECASE,
)
_SQLITE_MASTER_EXISTS = re.compile(
    r"""SELECT\s+1\s+FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*'table'\s+AND\s+name\s*=\s*(?:'([A-Za-z_][A-Za-z0-9_]*)'|\?)""",
    re.IGNORECASE,
)
_TABLE_EXISTS_SQL = (
    "SELECT 1 FROM information_schema.tables "
    "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE' AND table_name = %s"
)
_TABLE_INFO_SQL = """
SELECT
    columns.ordinal_position - 1 AS cid,
    columns.column_name AS name,
    columns.data_type AS type,
    CASE WHEN columns.is_nullable = 'NO' THEN 1 ELSE 0 END AS notnull,
    columns.column_default AS dflt_value,
    CASE WHEN keys.column_name IS NULL THEN 0 ELSE 1 END AS pk
FROM information_schema.columns AS columns
LEFT JOIN (
    SELECT usage.column_name
    FROM information_schema.table_constraints AS constraints
    JOIN information_schema.key_column_usage AS usage
      ON constraints.constraint_name = usage.constraint_name
     AND constraints.table_schema = usage.table_schema
     AND constraints.table_name = usage.table_name
    WHERE constraints.constraint_type = 'PRIMARY KEY'
      AND constraints.table_schema = current_schema()
      AND constraints.table_name = %s
) AS keys ON keys.column_name = columns.column_name
WHERE columns.table_schema = current_schema()
  AND columns.table_name = %s
ORDER BY columns.ordinal_position
"""


def refuse_original_sqlite(path: Path) -> None:
    parts = set(path.resolve().parts)
    if "RaLab5" in parts and "RaLab5-Beta" not in parts:
        raise PostgresAccessError("A ligação recusa um ficheiro da instalação RaLab5 original.")


def accept_postgres_database(name: str, purpose: str) -> None:
    """A produção só abre a base ralab5. O posto local mantém a regra atual."""
    if purpose == "production":
        if os.environ.get("RALAB_ALLOW_DEV_DATABASE") == "1":
            raise PostgresAccessError("A produção não aceita RALAB_ALLOW_DEV_DATABASE.")
        if name != "ralab5":
            raise PostgresAccessError(f"A produção só aceita a base ralab5; recebeu {name}.")
        return
    allowed = (
        name == "ralab5_beta_test"
        or str(name).startswith("ralab5_beta_tmp_")
        or os.environ.get("RALAB_ALLOW_DEV_DATABASE") == "1"
    )
    if not allowed:
        raise PostgresAccessError(
            f"Esta fase só aceita ralab5_beta_test ou uma base temporária; recebeu {name}."
        )


def assert_disposable_when_testing(name: str) -> None:
    """Um teste não escreve em ralab5_beta nem em ralab5_beta_test."""
    if os.environ.get("RALAB_DB_PURPOSE", "").strip().lower() != "test":
        return
    if os.environ.get("RALAB_ALLOW_PERSISTENT_TEST_DATABASE") == "1":
        return
    if name in {"ralab5_beta", "ralab5_beta_test", "postgres"} or not str(name).startswith("ralab5_beta_tmp_"):
        raise PostgresAccessError(f"Um teste não pode usar a base persistente {name}.")


def assert_connection_is_disposable(connection) -> None:
    if selected_engine() != "postgres":
        return
    if os.environ.get("RALAB_DB_PURPOSE", "").strip().lower() != "test":
        return
    row = connection.execute("SELECT current_database()").fetchone()
    assert_disposable_when_testing(str(row[0]))


def assert_test_input_file(path: Path) -> None:
    """Ficheiros de teste não podem ser os Excel ou as bases operacionais."""
    if os.environ.get("RALAB_DB_PURPOSE", "").strip().lower() != "test":
        return
    resolved = Path(path).resolve()
    project = Path(__file__).resolve().parents[4]
    for root in (project / "storage", project / "backend" / "current_fastapi" / "data"):
        root = root.resolve()
        if resolved == root or root in resolved.parents:
            raise PostgresAccessError("Um teste não pode usar um ficheiro operacional como entrada.")


def resolve_test_sqlite_path(path: Path) -> Path:
    refuse_original_sqlite(path)
    operational = Path(__file__).resolve().parents[2] / "data"
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(operational.resolve())
    except ValueError:
        return path
    override = os.environ.get("RALAB_SQLITE_DATA_DIR", "").strip()
    if os.environ.get("RALAB_DB_PURPOSE", "").strip().lower() == "test" and not override:
        raise PostgresAccessError("A comparação SQLite de um teste precisa de uma cópia descartável.")
    if not override:
        return path
    target = Path(override) / relative
    if not target.exists():
        raise PostgresAccessError("A cópia SQLite descartável não contém o ficheiro pedido.")
    return target


def translate_sql(sql: str) -> tuple[str, tuple | None]:
    """Traduz só as frases SQLite sem equivalente de sintaxe.

    LIKE não é convertido: no SQLite é insensível à caixa ASCII e no
    PostgreSQL é sensível. INSERT OR IGNORE passa a ON CONFLICT DO NOTHING,
    que ignora conflitos únicos, mas não erros de nulo ou de chave estrangeira.
    """
    if _PRAGMA_IGNORED.match(sql):
        return "SELECT 1", ()
    table_info = _TABLE_INFO.match(sql)
    if table_info:
        name = table_info.group(1)
        return _TABLE_INFO_SQL, (name, name)
    exists = _SQLITE_MASTER_EXISTS.search(sql)
    if exists:
        if exists.group(1):
            return _TABLE_EXISTS_SQL, (exists.group(1),)
        return _TABLE_EXISTS_SQL, None
    if _SQLITE_MASTER.search(sql):
        sql = _SQLITE_MASTER.sub(
            "SELECT table_name AS name FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'",
            sql,
        )
    lines = []
    for line in sql.splitlines():
        if re.search(r"\bORDER\s+BY\b", line, flags=re.IGNORECASE) and re.search(
            r"COLLATE\s+NOCASE", line, flags=re.IGNORECASE
        ):
            line = re.sub(
                r'(?P<expr>"[^"]+"|[A-Za-z_][\w.]*)\s+COLLATE\s+NOCASE',
                r"LOWER(\g<expr>)",
                line,
                flags=re.IGNORECASE,
            )
        else:
            line = re.sub(r"\s+COLLATE\s+NOCASE", "", line, flags=re.IGNORECASE)
        lines.append(line)
    sql = "\n".join(lines)
    sql = re.sub(r"\s+AUTOINCREMENT\b", "", sql, flags=re.IGNORECASE)
    sql = re.sub(
        r"datetime\(\s*'now'\s*,\s*'localtime'\s*\)",
        "to_char(LOCALTIMESTAMP, 'YYYY-MM-DD HH24:MI:SS')",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(r"\(datetime\('now'\)\)|datetime\('now'\)", _DATETIME_SQL, sql, flags=re.IGNORECASE)
    sql = re.sub(r"\blast_insert_rowid\s*\(\s*\)", "lastval()", sql, flags=re.IGNORECASE)
    if re.search(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", sql, flags=re.IGNORECASE):
        sql = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", sql, count=1, flags=re.IGNORECASE)
        if not re.search(r"\bON\s+CONFLICT\b", sql, flags=re.IGNORECASE):
            sql = sql.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return _placeholders(sql), None


def named_placeholders(sql: str) -> str:
    """Converte os marcadores `:nome` do SQLite para `%(nome)s`.

    Aplica-se depois de `_placeholders`, para o `%` introduzido não ser duplicado.
    `::` e o texto dentro de aspas ficam intactos.
    """
    output: list[str] = []
    index = 0
    quote = ""
    while index < len(sql):
        character = sql[index]
        if quote:
            output.append(character)
            if character == quote:
                if index + 1 < len(sql) and sql[index + 1] == quote:
                    output.append(sql[index + 1])
                    index += 2
                    continue
                quote = ""
            index += 1
            continue
        if character in {"'", '"'}:
            quote = character
            output.append(character)
            index += 1
            continue
        if character == ":" and index + 1 < len(sql) and (sql[index + 1].isalpha() or sql[index + 1] == "_"):
            end = index + 1
            while end < len(sql) and (sql[end].isalnum() or sql[end] == "_"):
                end += 1
            output.append(f"%({sql[index + 1:end]})s")
            index = end
            continue
        output.append(character)
        index += 1
    return "".join(output)


def _placeholders(sql: str) -> str:
    output: list[str] = []
    index = 0
    quote = ""
    while index < len(sql):
        character = sql[index]
        if quote:
            output.append("%%" if character == "%" else character)
            if character == quote:
                if index + 1 < len(sql) and sql[index + 1] == quote:
                    output.append(sql[index + 1])
                    index += 2
                    continue
                quote = ""
            index += 1
            continue
        if character in {"'", '"'}:
            quote = character
            output.append(character)
        elif character == "%":
            output.append("%%")
        elif character == "?":
            output.append("%s")
        else:
            output.append(character)
        index += 1
    return "".join(output)


def _split_script(sql: str) -> list[str]:
    parts: list[str] = []
    buffer: list[str] = []
    quote = ""
    index = 0
    while index < len(sql):
        character = sql[index]
        if quote:
            buffer.append(character)
            if character == quote:
                if index + 1 < len(sql) and sql[index + 1] == quote:
                    buffer.append(sql[index + 1])
                    index += 2
                    continue
                quote = ""
            index += 1
            continue
        if character in {"'", '"'}:
            quote = character
            buffer.append(character)
        elif character == ";":
            statement = "".join(buffer).strip()
            if statement:
                parts.append(statement)
            buffer = []
        else:
            buffer.append(character)
        index += 1
    tail = "".join(buffer).strip()
    if tail:
        parts.append(tail)
    return parts


class CompatRow:
    def __init__(self, columns: list[str], values: tuple):
        self._columns = columns
        self._values = values

    def keys(self) -> list[str]:
        return list(self._columns)

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._values[self._columns.index(key)]


class CompatCursor:
    def __init__(self, rows: list[CompatRow], rowcount: int, lastrowid: int | None):
        self._rows = rows
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchall(self) -> list[CompatRow]:
        return list(self._rows)

    def fetchone(self) -> CompatRow | None:
        return self._rows.pop(0) if self._rows else None

    def __iter__(self):
        return iter(self._rows)


class PostgresDomainConnection:
    def __init__(self, raw, *, rollback_on_success: bool, domain: str):
        self._raw = raw
        self._rollback_on_success = rollback_on_success
        self.domain = domain
        self.row_factory = None
        self._context_depth = 0

    def execute(self, sql: str, params=None) -> CompatCursor:
        translated, replacement = translate_sql(sql)
        if isinstance(params, dict):
            translated = named_placeholders(translated)
            arguments = params
        else:
            arguments = replacement if replacement is not None else tuple(params or ())
        cursor = self._raw.execute(translated, arguments)
        columns = [item.name for item in cursor.description] if cursor.description else []
        rows = [CompatRow(columns, tuple(row)) for row in cursor.fetchall()] if columns else []
        return CompatCursor(rows, cursor.rowcount, self._inserted_id(translated))

    def executemany(self, sql: str, seq) -> CompatCursor:
        translated, replacement = translate_sql(sql)
        if replacement is not None:
            raise PostgresAccessError("executemany não se aplica a uma frase PRAGMA.")
        rows = list(seq)
        if rows and isinstance(rows[0], dict):
            translated = named_placeholders(translated)
            payload = rows
        else:
            payload = [tuple(params) for params in rows]
        cursor = self._raw.cursor()
        try:
            cursor.executemany(translated, payload)
            rowcount = cursor.rowcount
        finally:
            cursor.close()
        return CompatCursor([], rowcount, None)

    def executescript(self, sql: str) -> None:
        for statement in _split_script(sql):
            self.execute(statement)

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        try:
            self._raw.rollback()
            self._raw.execute("SET search_path TO public")
            self._raw.commit()
        finally:
            self._raw.close()

    def __enter__(self):
        self._context_depth += 1
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self._context_depth = max(0, self._context_depth - 1)
        outermost = self._context_depth == 0
        try:
            if exc_type is not None or (outermost and self._rollback_on_success):
                self.rollback()
            elif outermost:
                self.commit()
        finally:
            if outermost:
                self.close()
        return False

    def _inserted_id(self, sql: str) -> int | None:
        if not sql.lstrip().upper().startswith("INSERT"):
            return None
        self._raw.execute("SAVEPOINT ralab_last_id")
        try:
            row = self._raw.execute("SELECT lastval()").fetchone()
        except Exception:
            self._raw.execute("ROLLBACK TO SAVEPOINT ralab_last_id")
            self._raw.execute("RELEASE SAVEPOINT ralab_last_id")
            return None
        self._raw.execute("RELEASE SAVEPOINT ralab_last_id")
        return int(row[0]) if row and row[0] is not None else None


class ReusedConnection:
    """Encaminha chamadas para uma transação exterior, sem a concluir."""

    def __init__(self, connection: PostgresDomainConnection):
        self._connection = connection
        self.domain = connection.domain
        self.row_factory = None

    def execute(self, sql: str, params=None) -> CompatCursor:
        return self._connection.execute(sql, params)

    def executemany(self, sql: str, seq) -> CompatCursor:
        return self._connection.executemany(sql, seq)

    def executescript(self, sql: str) -> None:
        self._connection.executescript(sql)

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def relation_exists(connection, name: str) -> bool:
    if isinstance(connection, (PostgresDomainConnection, ReusedConnection)):
        row = connection.execute("SELECT to_regclass(?)", (name,)).fetchone()
        return bool(row and row[0])
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (name,),
    ).fetchone()
    return row is not None


def bound_connection() -> ReusedConnection | None:
    return _BOUND.get()


@contextmanager
def use_bound_connection(connection: PostgresDomainConnection) -> Iterator[None]:
    token = _BOUND.set(ReusedConnection(connection))
    try:
        yield
    finally:
        _BOUND.reset(token)


def open_domain(domain: str, sqlite_path: Path | str | None = None, *, purpose: str | None = None, rollback: bool = False):
    if domain not in SCHEMAS:
        raise PostgresAccessError(f"Domínio desconhecido: {domain}")
    if selected_engine() == "sqlite":
        if rollback:
            raise PostgresAccessError("A reversão controlada aplica-se apenas ao PostgreSQL de testes.")
        if sqlite_path is None:
            raise PostgresAccessError(f"Falta o caminho SQLite do domínio {domain}.")
        path = resolve_test_sqlite_path(Path(sqlite_path))
        connection = sqlite3.connect(str(path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    chosen = resolve_purpose(purpose)
    raw = get_engine(chosen).raw_connection()
    try:
        name = raw.execute("SELECT current_database()").fetchone()[0]
        accept_postgres_database(name, chosen)
        assert_disposable_when_testing(name)
        raw.execute(f"SET search_path TO {SCHEMAS[domain]}, public")
    except Exception:
        raw.close()
        raise
    return PostgresDomainConnection(raw, rollback_on_success=rollback, domain=domain)
