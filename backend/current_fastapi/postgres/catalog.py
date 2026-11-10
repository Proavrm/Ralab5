"""Leitura só de leitura do SQLite da Beta e tradução inicial para PostgreSQL.

Não abre os ficheiros em escrita e não funde tabelas com o mesmo nome
quando vêm de bases diferentes.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

SCHEMA_BY_DATABASE = {
    "ralab5.db": "core",
    "qsse.db": "qsse",
    "security.db": "security",
    "affaires.db": "reference",
    "etudes.db": "reference",
    "demandes.db": "reference",
    "dst.db": "reference",
    "reference_sync.db": "reference",
}

# Tabelas criadas por ensure_qsse_schema. Continuam no PostgreSQL mesmo vazias.
QSSE_RUNTIME_TABLES = frozenset(
    {
        "qsse_import_runs",
        "qsse_records",
        "qsse_documents",
        "qsse_rex_drafts",
        "qsse_analysis_documents",
        "qsse_meetings",
    }
)

SQLITE_FUNCTIONS = (
    "datetime(",
    "date(",
    "time(",
    "julianday(",
    "strftime(",
    "group_concat(",
    "ifnull(",
    "typeof(",
    "glob ",
    "random(",
    "zeroblob(",
    "char(",
    "hex(",
    "quote(",
)


def beta_data_dir(backend_dir: Path | None = None) -> Path:
    root = backend_dir or Path(__file__).resolve().parents[1]
    return root / "data"


def sqlite_uri(path: Path) -> str:
    resolved = path.resolve().as_posix()
    return f"file:///{resolved}?mode=ro"


def connect_readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(sqlite_uri(path), uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    return connection


def limit_ident(name: str) -> str:
    if len(name) <= 63:
        return name
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return f"{name[:54]}_{digest}"


def quote_ident(name: str) -> str:
    return '"' + limit_ident(name).replace('"', '""') + '"'


def qualified(schema: str, name: str) -> str:
    return f"{quote_ident(schema)}.{quote_ident(name)}"


def _affinity(declared: str) -> str:
    text = (declared or "").strip()
    upper = text.upper()
    if upper.startswith("BOOL"):
        return "BOOLEAN"
    if upper.startswith(("INT", "BIGINT", "MEDIUMINT", "SMALLINT", "TINYINT")):
        return "BIGINT"
    if upper.startswith(("REAL", "FLOA", "DOUB")):
        return "DOUBLE PRECISION"
    if upper.startswith(("NUMERIC", "DECIMAL")):
        match = re.match(r"(?:NUMERIC|DECIMAL)\s*(\([^)]+\))", upper)
        return f"NUMERIC{match.group(1)}" if match else "NUMERIC"
    if upper.startswith(("VARCHAR", "CHAR", "NCHAR")):
        match = re.match(r"(?:VAR)?(?:N)?CHAR\s*(\([^)]+\))", upper)
        base = "VARCHAR" if upper.startswith("VARCHAR") or upper.startswith("NCHAR") else "CHAR"
        if upper.startswith("NCHAR") or upper.startswith("NVARCHAR"):
            base = "VARCHAR"
        return f"{base}{match.group(1)}" if match else "TEXT"
    if upper.startswith("BLOB"):
        return "BYTEA"
    if upper in {"JSON", "JSONB"}:
        return "JSONB"
    return "TEXT"


def _translate_default(value: str | None, pg_type: str) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    raw = str(value).strip()
    lowered = raw.lower()
    if lowered in {"null", "current_timestamp", "current_date", "current_time"}:
        return raw, None
    if lowered in {"datetime('now')", "(datetime('now'))"}:
        return "(to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'), 'YYYY-MM-DD HH24:MI:SS'))", "datetime('now') traduzido para texto UTC"
    if lowered in {"date('now')", "(date('now'))"}:
        return "(to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'), 'YYYY-MM-DD'))", "date('now') traduzido para texto UTC"
    if pg_type == "BOOLEAN" and raw in {"0", "1"}:
        return ("FALSE" if raw == "0" else "TRUE"), None
    if re.fullmatch(r"-?\d+(?:\.\d+)?", raw):
        return raw, None
    if raw.startswith("'") and raw.endswith("'"):
        return raw, None
    if any(token in lowered for token in SQLITE_FUNCTIONS):
        return None, f"omissão do valor por defeito SQLite não portado: {raw}"
    return raw, None


def _split_sql_identifiers(sql: str) -> list[str]:
    return re.findall(r'"([^"]+)"|\[([^\]]+)\]|([A-Za-z_][A-Za-z0-9_]*)', sql)


def destination_name(database_name: str, table_name: str, collisions: set[tuple[str, str]]) -> str:
    schema = SCHEMA_BY_DATABASE[database_name]
    if (schema, table_name) in collisions:
        return f"{Path(database_name).stem}__{table_name}"
    return table_name


def _table_names(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [str(row["name"]) for row in rows]


def build_catalog(data_dir: Path) -> dict:
    discovered: list[tuple[str, str]] = []
    for database_name in SCHEMA_BY_DATABASE:
        path = data_dir / database_name
        if not path.exists():
            raise FileNotFoundError(path)
        with connect_readonly(path) as connection:
            for table_name in _table_names(connection):
                discovered.append((database_name, table_name))

    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    for database_name, table_name in discovered:
        grouped[(SCHEMA_BY_DATABASE[database_name], table_name)].append(database_name)
    collisions = {key for key, sources in grouped.items() if len(sources) > 1}

    databases = []
    objects = []
    for database_name in SCHEMA_BY_DATABASE:
        path = data_dir / database_name
        with connect_readonly(path) as connection:
            before = path.stat().st_mtime_ns
            database = _read_database(connection, database_name, collisions)
            if path.stat().st_mtime_ns != before:
                raise RuntimeError(f"A leitura alterou a data de {path}")
        databases.append(database)
        objects.extend(database["objects"])
    catalog = {
        "schemas": ["core", "qsse", "security", "reference"],
        "collisions": [
            {"schema": schema, "table": table, "sources": sources}
            for (schema, table), sources in sorted(grouped.items())
            if len(sources) > 1
        ],
        "databases": databases,
        "object_count": len(objects),
        "tables_with_rows": sum(1 for item in objects if item["kind"] == "table" and item["row_count"] > 0),
    }
    _apply_postgres_scope(catalog)
    return catalog


def _read_database(connection: sqlite3.Connection, database_name: str, collisions: set[tuple[str, str]]) -> dict:
    schema = SCHEMA_BY_DATABASE[database_name]
    master_rows = connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
    ).fetchall()
    tables = []
    for table_name in _table_names(connection):
        tables.append(_read_table(connection, database_name, schema, table_name, collisions))
    views = []
    triggers = []
    for row in master_rows:
        if row["type"] == "view":
            views.append({"name": row["name"], "sql": row["sql"], "portable": _view_is_portable(row["sql"] or "")})
        elif row["type"] == "trigger":
            triggers.append({"name": row["name"], "table": row["tbl_name"], "sql": row["sql"]})
    return {
        "database": database_name,
        "schema": schema,
        "tables": tables,
        "views": views,
        "triggers": triggers,
        "objects": tables,
    }


def _view_is_portable(sql: str) -> bool:
    lowered = sql.lower()
    if any(token in lowered for token in SQLITE_FUNCTIONS):
        return False
    # O SQLite aceita colunas fora do GROUP BY. O PostgreSQL não.
    return "group by" not in lowered and "having " not in lowered


def _read_table(connection, database_name: str, schema: str, table_name: str, collisions: set[tuple[str, str]]) -> dict:
    target = destination_name(database_name, table_name, collisions)
    columns = []
    notes = []
    info_rows = connection.execute(f"PRAGMA table_info({quote_ident(table_name)})").fetchall()
    create_sql = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    create_text = (create_sql["sql"] or "") if create_sql else ""
    autoincrement = "autoincrement" in create_text.lower()
    for column in info_rows:
        pg_type = _affinity(str(column["type"] or ""))
        default_sql, note = _translate_default(column["dflt_value"], pg_type)
        if note:
            notes.append(f"{column['name']}: {note}")
        columns.append(
            {
                "name": column["name"],
                "sqlite_type": column["type"] or "",
                "postgres_type": pg_type,
                "not_null": bool(column["notnull"]),
                "default": default_sql,
                "primary_key_position": int(column["pk"] or 0),
            }
        )
    foreign_keys = _read_foreign_keys(connection, table_name)
    violations = connection.execute(f"PRAGMA foreign_key_check({quote_ident(table_name)})").fetchall()
    violated_ids = {int(row[3]) for row in violations}
    for constraint in foreign_keys:
        constraint["not_valid"] = constraint["id"] in violated_ids
        constraint["violation_count"] = sum(1 for row in violations if int(row[3]) == constraint["id"])
        if constraint["violation_count"]:
            constraint["preserved_references"] = _preserved_references(connection, table_name, constraint, violations)
            constraint["defer_until_after_import"] = True
    indexes = _read_indexes(connection, table_name)
    row_count = int(connection.execute(f"SELECT COUNT(*) FROM {quote_ident(table_name)}").fetchone()[0])
    return {
        "kind": "table",
        "source_database": database_name,
        "source_table": table_name,
        "schema": schema,
        "name": target,
        "row_count": row_count,
        "autoincrement": autoincrement,
        "columns": columns,
        "primary_key": [column["name"] for column in columns if column["primary_key_position"]],
        "foreign_keys": foreign_keys,
        "indexes": indexes,
        "notes": notes,
        "violation_count": len(violations),
    }


def _preserved_references(connection: sqlite3.Connection, table_name: str, constraint: dict, violations: list) -> list[dict]:
    rowids = [int(row[1]) for row in violations if int(row[3]) == constraint["id"]]
    if len(constraint["columns"]) != 1 or not rowids:
        return [{"rowid": rowid} for rowid in rowids]
    column = constraint["columns"][0]
    placeholders = ",".join("?" for _ in rowids)
    rows = connection.execute(
        f"SELECT rowid, {quote_ident(column)} FROM {quote_ident(table_name)} WHERE rowid IN ({placeholders})",
        rowids,
    ).fetchall()
    return [{"rowid": int(row[0]), "referenced_id": row[1]} for row in rows]


def _apply_postgres_scope(catalog: dict) -> None:
    """Tira do PostgreSQL as tabelas LIMS vazias herdadas por qsse.db.

    Qualquer tabela com linhas, qualquer tabela do runtime QSSE e qualquer
    tabela exigida por uma chave dessas fica. Os ficheiros SQLite não mudam.
    """
    all_tables = [table for database in catalog["databases"] for table in database["tables"]]
    catalog["sqlite_table_count"] = len(all_tables)
    catalog["tables_with_rows"] = sum(1 for table in all_tables if table["row_count"] > 0)
    for database in catalog["databases"]:
        if database["database"] != "qsse.db":
            for table in database["tables"]:
                table["postgres_include"] = True
                table["role"] = "operational"
            database["excluded_tables"] = []
            continue
        included: list[dict] = []
        excluded: list[dict] = []
        for table in database["tables"]:
            if table["source_table"] in QSSE_RUNTIME_TABLES:
                table["postgres_include"] = True
                table["role"] = "runtime"
                included.append(table)
            elif table["row_count"] > 0:
                table["postgres_include"] = True
                table["role"] = "historical_catalog"
                table["notes"].append(
                    "Cópia histórica em qsse.db, diferente da tabela homónima de core. "
                    "O runtime QSSE não a consulta."
                )
                included.append(table)
            else:
                table["postgres_include"] = False
                table["role"] = "accidental_lims_empty"
                table["exclude_reason"] = (
                    "Tabela LIMS vazia criada pelo inicializador antigo. "
                    "ensure_qsse_schema já não a cria e nenhuma consulta QSSE a utiliza. "
                    "A tabela operacional homónima permanece em core. O SQLite não é alterado."
                )
                excluded.append(table)
        included_names = {table["source_table"] for table in included}
        needed = {fk["target_table"] for table in included for fk in table["foreign_keys"]}
        for table in list(excluded):
            if table["source_table"] not in needed - included_names:
                continue
            table["postgres_include"] = True
            table["role"] = "dependency_of_preserved_data"
            table.pop("exclude_reason", None)
            excluded.remove(table)
            included.append(table)
        database["tables"] = included
        database["excluded_tables"] = excluded
        database["objects"] = included
    catalog["postgres_table_count"] = sum(len(database["tables"]) for database in catalog["databases"])
    catalog["excluded_table_count"] = sum(len(database["excluded_tables"]) for database in catalog["databases"])
    catalog["object_count"] = catalog["postgres_table_count"]


def _read_foreign_keys(connection: sqlite3.Connection, table_name: str) -> list[dict]:
    rows = connection.execute(f"PRAGMA foreign_key_list({quote_ident(table_name)})").fetchall()
    grouped: dict[int, dict] = {}
    for row in rows:
        item = grouped.setdefault(
            int(row["id"]),
            {
                "id": int(row["id"]),
                "target_table": row["table"],
                "columns": [],
                "target_columns": [],
                "on_update": row["on_update"],
                "on_delete": row["on_delete"],
            },
        )
        item["columns"].append(row["from"])
        item["target_columns"].append(row["to"])
    return [grouped[key] for key in sorted(grouped)]


def _read_indexes(connection: sqlite3.Connection, table_name: str) -> list[dict]:
    indexes = []
    for index in connection.execute(f"PRAGMA index_list({quote_ident(table_name)})").fetchall():
        if str(index["origin"]) == "pk":
            continue
        columns = [
            row["name"]
            for row in connection.execute(f"PRAGMA index_info({quote_ident(index['name'])})").fetchall()
            if row["name"]
        ]
        if not columns:
            continue
        indexes.append(
            {
                "name": index["name"],
                "unique": bool(index["unique"]) and not bool(index["partial"]),
                "partial": bool(index["partial"]),
                "columns": columns,
            }
        )
    return indexes


def _target_is_unique(table: dict, columns: list[str]) -> bool:
    if list(table["primary_key"]) == list(columns):
        return True
    return any(index["unique"] and list(index["columns"]) == list(columns) for index in table["indexes"])


def annotate_foreign_keys(catalog: dict) -> None:
    tables = [item for database in catalog["databases"] for item in database["tables"]]
    for table in tables:
        for constraint in table["foreign_keys"]:
            target = next(
                (
                    item
                    for item in tables
                    if item["source_database"] == table["source_database"] and item["source_table"] == constraint["target_table"]
                ),
                None,
            )
            if target is None:
                constraint["postgres_enforced"] = False
                constraint["skip_reason"] = "tabela de destino inexistente nesta base"
                continue
            if not _target_is_unique(target, constraint["target_columns"]):
                constraint["postgres_enforced"] = False
                constraint["skip_reason"] = "o SQLite não exige unicidade nas colunas referenciadas"
                continue
            constraint["postgres_enforced"] = True
            constraint["skip_reason"] = None


def render_structure_sql(catalog: dict) -> str:
    statements = ["CREATE SCHEMA IF NOT EXISTS core", "CREATE SCHEMA IF NOT EXISTS qsse", "CREATE SCHEMA IF NOT EXISTS security", "CREATE SCHEMA IF NOT EXISTS reference"]
    tables = [item for database in catalog["databases"] for item in database["tables"]]
    for table in tables:
        statements.append(_render_table(table))
    for table in tables:
        for index in table["indexes"]:
            if index["unique"]:
                statements.append(_render_index(table, index))
    for table in tables:
        for constraint in table["foreign_keys"]:
            if constraint.get("not_valid"):
                continue
            rendered = _render_foreign_key(table, constraint, tables)
            if rendered:
                statements.append(rendered)
    for table in tables:
        for index in table["indexes"]:
            if not index["unique"]:
                statements.append(_render_index(table, index))
    for schema in ("core", "qsse", "security", "reference"):
        schema_views = [
            (database["schema"], view)
            for database in catalog["databases"]
            if database["schema"] == schema
            for view in database["views"]
            if view["portable"]
        ]
        if not schema_views:
            continue
        statements.append(f"SET search_path TO {quote_ident(schema)}, public")
        for _schema, view in schema_views:
            statements.append(
                f"CREATE OR REPLACE VIEW {qualified(schema, view['name'])} AS {_view_body(view['sql'])}"
            )
    statements.append("SET search_path TO public")
    return ";\n".join(statements) + ";\n"


def _render_index(table: dict, index: dict) -> str:
    unique = "UNIQUE " if index["unique"] else ""
    columns = ", ".join(quote_ident(column) for column in index["columns"])
    index_name = f"{table['source_database'].split('.')[0]}__{index['name']}"
    return (
        f"CREATE {unique}INDEX IF NOT EXISTS {quote_ident(index_name)} "
        f"ON {qualified(table['schema'], table['name'])} ({columns})"
    )


def _render_table(table: dict) -> str:
    column_sql = []
    primary_key = table["primary_key"]
    single_integer_key = len(primary_key) == 1 and _column(table, primary_key[0])["postgres_type"] == "BIGINT"
    for column in table["columns"]:
        pieces = [quote_ident(column["name"]), column["postgres_type"]]
        if single_integer_key and column["name"] == primary_key[0]:
            pieces = [quote_ident(column["name"]), "BIGINT GENERATED BY DEFAULT AS IDENTITY"]
        if column["not_null"] and not (single_integer_key and column["name"] == primary_key[0]):
            pieces.append("NOT NULL")
        if column["default"] is not None and not (single_integer_key and column["name"] == primary_key[0]):
            pieces.append(f"DEFAULT {column['default']}")
        if single_integer_key and column["name"] == primary_key[0]:
            pieces.append("PRIMARY KEY")
        column_sql.append(" ".join(pieces))
    if primary_key and not single_integer_key:
        column_sql.append("PRIMARY KEY (" + ", ".join(quote_ident(name) for name in primary_key) + ")")
    body = ",\n    ".join(column_sql)
    return f"CREATE TABLE IF NOT EXISTS {qualified(table['schema'], table['name'])} (\n    {body}\n)"


def _column(table: dict, name: str) -> dict:
    return next(column for column in table["columns"] if column["name"] == name)


def _render_foreign_key(table: dict, constraint: dict, tables: list[dict]) -> str | None:
    target = next(
        (
            item
            for item in tables
            if item["source_database"] == table["source_database"] and item["source_table"] == constraint["target_table"]
        ),
        None,
    )
    if target is None or not constraint.get("postgres_enforced", True):
        return None
    name = f"fk_{table['name']}_{constraint['id']}"
    columns = ", ".join(quote_ident(column) for column in constraint["columns"])
    targets = ", ".join(quote_ident(column) for column in constraint["target_columns"])
    action = ""
    if constraint["on_delete"] and constraint["on_delete"].upper() != "NO ACTION":
        action += f" ON DELETE {constraint['on_delete'].upper()}"
    if constraint["on_update"] and constraint["on_update"].upper() != "NO ACTION":
        action += f" ON UPDATE {constraint['on_update'].upper()}"
    validity = " NOT VALID" if constraint["not_valid"] else ""
    return (
        f"ALTER TABLE {qualified(table['schema'], table['name'])} "
        f"ADD CONSTRAINT {quote_ident(name)} FOREIGN KEY ({columns}) "
        f"REFERENCES {qualified(target['schema'], target['name'])} ({targets}){action}{validity}"
    )


def _view_body(sql: str) -> str:
    match = re.search(r"\bAS\b", sql, flags=re.IGNORECASE)
    return sql[match.end():].strip() if match else sql


def deferred_constraint_statements(catalog: dict) -> list[str]:
    """Chaves que só podem ser criadas depois de os registos órfãos existirem.

    NOT VALID não inspecciona as linhas já gravadas, mas recusa inserções novas.
    Por isso estas duas restrições ficam fora de structure.sql.
    """
    tables = [item for database in catalog["databases"] for item in database["tables"]]
    statements = []
    for table in tables:
        for constraint in table["foreign_keys"]:
            if not constraint.get("not_valid"):
                continue
            rendered = _render_foreign_key(table, constraint, tables)
            if rendered:
                statements.append(rendered)
    return statements


def render_post_import_sql(catalog: dict) -> str:
    statements = deferred_constraint_statements(catalog)
    header = "\n".join(
        (
            "-- Aplicar uma única vez, depois da importação e antes da utilização operacional.",
            "-- As 79 referências históricas permanecem. Não reconstruir associações.",
            "-- Não executar VALIDATE CONSTRAINT: essa verificação rejeitaria os registos conservados.",
        )
    )
    if not statements:
        return header + "\n"
    return header + "\n" + ";\n".join(statements) + ";\n"


def write_catalog(data_dir: Path, inventory_path: Path, sql_path: Path) -> dict:
    catalog = build_catalog(data_dir)
    annotate_foreign_keys(catalog)
    inventory_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    sql_path.write_text(render_structure_sql(catalog), encoding="utf-8")
    sql_path.with_name("post_import_invalid_fks.sql").write_text(render_post_import_sql(catalog), encoding="utf-8")
    return catalog
