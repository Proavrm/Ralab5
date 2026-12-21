"""Ligação por domínio PostgreSQL.

SQLite não é motor operacional. adapt_legacy_sql converte apenas placeholders `?`
e algumas frases SQL ainda escritas no dialeto antigo. Não abre SQLite.
"""
from __future__ import annotations

import contextvars
import os
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.db_engine import PostgresAccessError, refuse_sqlite_reference, selected_engine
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


_TEMPORAL_DATE_SQL = (
    "date_debut_prevue",
    "date_fin_prevue",
    "date_debut_reelle",
    "date_fin_reelle",
)
_TEMPORAL_TIME_SQL = (
    "heure_debut_prevue",
    "heure_fin_prevue",
    "heure_debut_reelle",
    "heure_fin_reelle",
)
_TEMPORAL_BIND = frozenset(_TEMPORAL_DATE_SQL + _TEMPORAL_TIME_SQL)


def _rewrite_temporal_empty_comparisons(sql: str) -> str:
    for column in _TEMPORAL_DATE_SQL + _TEMPORAL_TIME_SQL:
        qualified = rf"((?:[A-Za-z_][\w]*\.)?{column})"
        sql = re.sub(rf"NULLIF\(\s*{qualified}\s*,\s*''\s*\)", r"\1", sql, flags=re.IGNORECASE)
        sql = re.sub(rf"{qualified}\s*=\s*''", r"\1 IS NULL", sql, flags=re.IGNORECASE)
        sql = re.sub(rf"{qualified}\s*<>\s*''", r"\1 IS NOT NULL", sql, flags=re.IGNORECASE)
        fmt = "YYYY-MM-DD" if column in _TEMPORAL_DATE_SQL else "HH24:MI"
        sql = re.sub(
            rf"COALESCE\(\s*{qualified}\s*,\s*''\s*\)",
            rf"COALESCE(to_char(\1, '{fmt}'), '')",
            sql,
            flags=re.IGNORECASE,
        )
        if column in _TEMPORAL_DATE_SQL:
            sql = re.sub(
                rf"COALESCE\(\s*{qualified}\s*,\s*((?:[A-Za-z_][\w]*\.)?created_at)\s*\)",
                rf"COALESCE(to_char(\1, 'YYYY-MM-DD'), \2)",
                sql,
                flags=re.IGNORECASE,
            )
            sql = re.sub(
                rf"substr\(\s*{qualified}\s*,",
                rf"substr(to_char(\1, 'YYYY-MM-DD'),",
                sql,
                flags=re.IGNORECASE,
            )
    sql = re.sub(
        r"COALESCE\(\s*((?:[A-Za-z_][\w]*\.)?date_debut_reelle)\s*,\s*((?:[A-Za-z_][\w]*\.)?date_fin_reelle)\s*,\s*''\s*\)",
        r"COALESCE(to_char(\1, 'YYYY-MM-DD'), to_char(\2, 'YYYY-MM-DD'), '')",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(
        r"COALESCE\(\s*((?:[A-Za-z_][\w]*\.)?date_debut_prevue)\s*,\s*((?:[A-Za-z_][\w]*\.)?date_fin_prevue)\s*,\s*''\s*\)",
        r"COALESCE(to_char(\1, 'YYYY-MM-DD'), to_char(\2, 'YYYY-MM-DD'), '')",
        sql,
        flags=re.IGNORECASE,
    )
    return sql


def rewrite_temporal_sql(sql: str) -> str:
    """Réécrit les anciens noms de colonnes temporelles vers le socle DATE/TIME."""
    lowered = sql.lower()
    if "feuilles_terrain" in lowered:
        sql = re.sub(r"\bdate_feuille\b", "date_debut_reelle", sql)
    interventions = re.search(r"\binterventions\b", lowered) and "interventions_legacy" not in lowered
    essais = re.search(r"\bessais\b", lowered) and "essais_terrain" not in lowered
    if interventions:
        sql = re.sub(r"\bdate_intervention\b", "date_debut_prevue", sql)
        sql = re.sub(r"\bi\.date_fin\b", "i.date_fin_prevue", sql)
        sql = re.sub(r"\bi\.heure_debut\b", "i.heure_debut_prevue", sql)
        sql = re.sub(r"\bi\.heure_fin\b", "i.heure_fin_prevue", sql)
        if not essais:
            sql = re.sub(r"\bdate_fin\b", "date_fin_prevue", sql)
            sql = re.sub(r"\bheure_debut\b", "heure_debut_prevue", sql)
            sql = re.sub(r"\bheure_fin\b", "heure_fin_prevue", sql)
    if essais:
        sql = re.sub(r"\b([A-Za-z_][\w]*)\.date_debut\b", r"\1.date_debut_reelle", sql)
        sql = re.sub(r"\b([A-Za-z_][\w]*)\.date_fin\b", r"\1.date_fin_reelle", sql)
        if not interventions:
            sql = re.sub(r"\bdate_debut\b", "date_debut_reelle", sql)
            sql = re.sub(r"\bdate_fin\b", "date_fin_reelle", sql)
    if interventions or essais or "feuilles_terrain" in lowered:
        sql = _rewrite_temporal_empty_comparisons(sql)
    return sql


def _split_sql_list(fragment: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    quote = ""
    for character in fragment:
        if quote:
            current.append(character)
            if character == quote:
                quote = ""
            continue
        if character in {"'", '"'}:
            quote = character
            current.append(character)
            continue
        if character == "(":
            depth += 1
        elif character == ")":
            depth = max(0, depth - 1)
        if character == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
            continue
        current.append(character)
    tail = "".join(current).strip()
    if tail:
        parts.append(tail)
    return parts


def _column_name(token: str) -> str:
    cleaned = token.strip().strip('"')
    if "." in cleaned:
        cleaned = cleaned.split(".")[-1]
    return cleaned.strip('"').lower()


def _is_placeholder(token: str) -> bool:
    text = token.strip()
    return text in {"?", "%s"} or bool(re.fullmatch(r"%\([A-Za-z_][A-Za-z0-9_]*\)s", text)) or bool(
        re.fullmatch(r":[A-Za-z_][A-Za-z0-9_]*", text)
    )


def _placeholder_name(token: str) -> str | None:
    text = token.strip()
    named = re.fullmatch(r"%\(([A-Za-z_][A-Za-z0-9_]*)\)s", text) or re.fullmatch(
        r":([A-Za-z_][A-Za-z0-9_]*)", text
    )
    return named.group(1) if named else None


def _blank_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, str):
        from app.services.temporal_parse import parse_clock, parse_period

        clock = parse_clock(value)
        if clock is not None and ":" in value:
            return clock
        parsed = parse_period(value)
        if parsed["certain"] and parsed["start"] is not None:
            return parsed["start"]
    return value


def coerce_temporal_bindings(sql: str, params):
    """Les colonnes DATE/TIME n'acceptent pas la chaîne vide : elle devient NULL."""
    if params is None:
        return params
    insert = re.search(
        r"INSERT\s+INTO\s+(?:[A-Za-z_][\w]*\.)?(?:interventions|feuilles_terrain|essais)\b\s*\((.*?)\)\s*VALUES\s*\((.*?)\)",
        sql,
        flags=re.IGNORECASE | re.DOTALL,
    )
    named: list[str] = []
    ordinals: list[int] = []
    placeholder_index = 0

    def _consume(fragment: str, temporal: bool) -> None:
        nonlocal placeholder_index
        for token in re.findall(r"%\([A-Za-z_][A-Za-z0-9_]*\)s|\?|%s|:[A-Za-z_][A-Za-z0-9_]*", fragment):
            if temporal:
                name = _placeholder_name(token)
                if name:
                    named.append(name)
                elif token in {"?", "%s"}:
                    ordinals.append(placeholder_index)
            if token in {"?", "%s"} or _placeholder_name(token):
                placeholder_index += 1

    if insert:
        columns = [_column_name(item) for item in _split_sql_list(insert.group(1))]
        values = _split_sql_list(insert.group(2))
        for column, value in zip(columns, values):
            _consume(value, column in _TEMPORAL_BIND)
    else:
        update = re.search(
            r"UPDATE\s+(?:[A-Za-z_][\w]*\.)?(?:interventions|feuilles_terrain|essais)\b\s+SET\s+(.*?)(?:\s+WHERE\b|$)",
            sql,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not update:
            return params
        for item in _split_sql_list(update.group(1)):
            if "=" not in item:
                _consume(item, False)
                continue
            left, right = item.split("=", 1)
            _consume(right, _column_name(left) in _TEMPORAL_BIND)
    if not named and not ordinals:
        return params
    if isinstance(params, dict):
        coerced = dict(params)
        for name in named:
            if name in coerced:
                coerced[name] = _blank_to_none(coerced[name])
        return coerced
    sequence = list(params)
    for index in ordinals:
        if index < len(sequence):
            sequence[index] = _blank_to_none(sequence[index])
    return tuple(sequence) if isinstance(params, tuple) else sequence


def translate_sql(sql: str) -> tuple[str, tuple | None]:
    """Adapta placeholders `?` e frases SQL antigas ainda presentes.

    LIKE não é convertido. Os novos chamadores devem usar SQL PostgreSQL nativo
    (`%s`, information_schema, lastval, ON CONFLICT). Esta função não abre SQLite.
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
    sql = rewrite_temporal_sql(sql)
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
            if index + 1 < len(sql) and sql[index + 1] == "s":
                output.append("%s")
                index += 2
                continue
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


def _compat_error(exc: Exception) -> Exception:
    from psycopg.errors import (
        ForeignKeyViolation,
        NotNullViolation,
        UndefinedColumn,
        UndefinedTable,
        UniqueViolation,
    )

    if isinstance(exc, (UniqueViolation, ForeignKeyViolation, NotNullViolation)):
        return DatabaseIntegrityError(str(exc))
    if isinstance(exc, (UndefinedTable, UndefinedColumn)):
        return DatabaseOperationalError(str(exc))
    return exc


class DatabaseIntegrityError(Exception):
    """Conflito de unicidade, nulo ou chave estrangeira."""


class DatabaseOperationalError(Exception):
    """Relação ou coluna ausente no PostgreSQL."""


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


def _savepoint_name(name: str) -> str:
    if not name.replace("_", "").isalnum() or name[:1].isdigit():
        raise ValueError(name)
    return name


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
            arguments = coerce_temporal_bindings(translated, params)
        else:
            arguments = replacement if replacement is not None else tuple(params or ())
            arguments = coerce_temporal_bindings(translated, arguments)
        self._raw.execute("SAVEPOINT ralab_stmt")
        try:
            cursor = self._raw.execute(translated, arguments)
            columns = [item.name for item in cursor.description] if cursor.description else []
            rows = []
            if columns:
                from app.services.temporal_socle import alias_row

                for row in cursor.fetchall():
                    aliased_columns, aliased_values = alias_row(columns, tuple(row))
                    rows.append(CompatRow(aliased_columns, aliased_values))
            inserted = self._inserted_id(translated)
            self._raw.execute("RELEASE SAVEPOINT ralab_stmt")
            return CompatCursor(rows, cursor.rowcount, inserted)
        except Exception as exc:
            self._raw.execute("ROLLBACK TO SAVEPOINT ralab_stmt")
            self._raw.execute("RELEASE SAVEPOINT ralab_stmt")
            raise _compat_error(exc) from exc

    def executemany(self, sql: str, seq) -> CompatCursor:
        translated, replacement = translate_sql(sql)
        if replacement is not None:
            raise PostgresAccessError("executemany não se aplica a uma frase PRAGMA.")
        rows = list(seq)
        if rows and isinstance(rows[0], dict):
            translated = named_placeholders(translated)
            payload = [coerce_temporal_bindings(translated, item) for item in rows]
        else:
            payload = [tuple(coerce_temporal_bindings(translated, tuple(params))) for params in rows]
        self._raw.execute("SAVEPOINT ralab_stmt")
        cursor = self._raw.cursor()
        try:
            cursor.executemany(translated, payload)
            rowcount = cursor.rowcount
            self._raw.execute("RELEASE SAVEPOINT ralab_stmt")
            return CompatCursor([], rowcount, None)
        except Exception as exc:
            self._raw.execute("ROLLBACK TO SAVEPOINT ralab_stmt")
            self._raw.execute("RELEASE SAVEPOINT ralab_stmt")
            raise _compat_error(exc) from exc
        finally:
            cursor.close()

    def executescript(self, sql: str) -> None:
        for statement in _split_script(sql):
            self.execute(statement)

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def savepoint(self, name: str) -> None:
        self._raw.execute(f"SAVEPOINT {_savepoint_name(name)}")

    def rollback_savepoint(self, name: str) -> None:
        self._raw.execute(f"ROLLBACK TO SAVEPOINT {_savepoint_name(name)}")

    def release_savepoint(self, name: str) -> None:
        self._raw.execute(f"RELEASE SAVEPOINT {_savepoint_name(name)}")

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

    def savepoint(self, name: str) -> None:
        self._connection.savepoint(name)

    def rollback_savepoint(self, name: str) -> None:
        self._connection.rollback_savepoint(name)

    def release_savepoint(self, name: str) -> None:
        self._connection.release_savepoint(name)

    def close(self) -> None:
        return None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def relation_exists(connection, name: str) -> bool:
    row = connection.execute("SELECT to_regclass(?)", (name,)).fetchone()
    return bool(row and row[0])


def table_columns(connection, name: str) -> set[str]:
    rows = connection.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = ?
        """,
        (name,),
    ).fetchall()
    return {str(row[0]) for row in rows}


def bound_connection() -> ReusedConnection | None:
    return _BOUND.get()


@contextmanager
def use_bound_connection(connection: PostgresDomainConnection) -> Iterator[None]:
    token = _BOUND.set(ReusedConnection(connection))
    try:
        yield
    finally:
        _BOUND.reset(token)


def open_domain(domain: str, db_path: Path | str | None = None, *, purpose: str | None = None, rollback: bool = False):
    if domain not in SCHEMAS:
        raise PostgresAccessError(f"Domínio desconhecido: {domain}")
    if db_path is not None:
        refuse_sqlite_reference(db_path)
        refuse_original_sqlite(Path(db_path))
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
