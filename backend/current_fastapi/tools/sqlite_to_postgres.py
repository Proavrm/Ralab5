"""Importação repetível de SQLite para PostgreSQL.

Por omissão só lê e produz um plano. Não altera os ficheiros SQLite.
A transferência só escreve em ralab5_beta_test ou numa base
ralab5_beta_tmp_*, e só quando execute_import() é chamada explicitamente.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import psycopg

from postgres.catalog import (
    SCHEMA_BY_DATABASE,
    annotate_foreign_keys,
    build_catalog,
    connect_readonly,
    deferred_constraint_statements,
    quote_ident,
    qualified,
)

ALLOWED_TARGET = "ralab5_beta_test"


def assert_beta_source(data_dir: Path) -> None:
    parts = set(data_dir.resolve().parts)
    if "RaLab5" in parts and "RaLab5-Beta" not in parts:
        raise RuntimeError("A importação recusa um caminho da instalação RaLab5 original.")


def assert_test_target(connection: psycopg.Connection) -> None:
    name = connection.execute("SELECT current_database()").fetchone()[0]
    if name != ALLOWED_TARGET and not str(name).startswith("ralab5_beta_tmp_"):
        raise RuntimeError(
            f"A transferência só pode escrever em {ALLOWED_TARGET} ou numa base ralab5_beta_tmp_*; recebeu {name}."
        )


def build_plan(data_dir: Path) -> dict:
    assert_beta_source(data_dir)
    catalog = build_catalog(data_dir)
    tables = [
        {
            "source_database": table["source_database"],
            "source_table": table["source_table"],
            "target": f"{table['schema']}.{table['name']}",
            "row_count": table["row_count"],
            "violation_count": table["violation_count"],
        }
        for database in catalog["databases"]
        for table in database["tables"]
    ]
    return {
        "mode": "plan",
        "writes_sqlite": False,
        "writes_postgres": False,
        "tables": tables,
        "tables_with_rows": sum(1 for table in tables if table["row_count"]),
        "violation_rows": sum(table["violation_count"] for table in tables),
        "excluded_sqlite_tables": [
            {
                "source_database": table["source_database"],
                "source_table": table["source_table"],
                "row_count": table["row_count"],
                "reason": table.get("exclude_reason"),
            }
            for database in catalog["databases"]
            for table in database.get("excluded_tables", [])
        ],
        "deferred_constraints_after_import": len(deferred_constraint_statements(catalog)),
    }


def _constraint_blocks(table: dict, constraint: dict, placed: set[str], known: set[str]) -> bool:
    if constraint["target_table"] == table["source_table"]:
        return False
    if constraint.get("postgres_enforced") is False:
        return False
    return constraint["target_table"] in known and constraint["target_table"] not in placed


def dependency_order(tables: list[dict]) -> list[dict]:
    pending = list(tables)
    done: list[dict] = []
    known = {table["source_table"] for table in pending}
    placed: set[str] = set()
    while pending:
        ready = [
            table
            for table in pending
            if not any(_constraint_blocks(table, constraint, placed, known) for constraint in table["foreign_keys"])
        ]
        if not ready:
            done.extend(pending)
            break
        for table in ready:
            done.append(table)
            placed.add(table["source_table"])
            pending.remove(table)
    return done


def ordered_rows(rows: list, table: dict) -> list:
    """Insere primeiro as linhas referenciadas por uma chave da própria tabela."""
    self_keys = [
        constraint
        for constraint in table.get("foreign_keys", [])
        if constraint["target_table"] == table["source_table"]
        and constraint.get("postgres_enforced", True)
        and not constraint.get("not_valid")
        and len(constraint["columns"]) == 1
        and len(table.get("primary_key") or []) == 1
    ]
    if not self_keys:
        return list(rows)
    columns = [column["name"] for column in table["columns"]]
    pk_index = columns.index(table["primary_key"][0])
    parent_indexes = [columns.index(constraint["columns"][0]) for constraint in self_keys]
    present = {row[pk_index] for row in rows}
    pending = list(rows)
    ordered = []
    placed: set = set()
    while pending:
        ready = []
        blocked = []
        for row in pending:
            parents = [row[index] for index in parent_indexes]
            if all(parent in (None, "") or parent not in present or parent in placed for parent in parents):
                ready.append(row)
            else:
                blocked.append(row)
        if not ready:
            ordered.extend(blocked)
            break
        for row in ready:
            ordered.append(row)
            placed.add(row[pk_index])
        pending = blocked
    return ordered


def _identity_insert(table: dict) -> bool:
    if len(table["primary_key"]) != 1:
        return False
    column = next(item for item in table["columns"] if item["name"] == table["primary_key"][0])
    return column["postgres_type"] == "BIGINT"


def _adapt(value, postgres_type: str):
    if postgres_type == "BOOLEAN" and value in {0, 1}:
        return bool(value)
    return value


def _failing_primary_key(connection: psycopg.Connection, statement: str, payloads: list[list], table: dict):
    if not statement or not payloads:
        return None
    indexes = [index for index, column in enumerate(table["columns"]) if column["name"] in table["primary_key"]]
    failed = None
    connection.execute("SAVEPOINT sqlite_copy_diag")
    try:
        for payload in payloads:
            failed = [payload[index] for index in indexes]
            connection.execute(statement, payload)
    except Exception:
        pass
    else:
        failed = None
    connection.execute("ROLLBACK TO SAVEPOINT sqlite_copy_diag")
    connection.execute("RELEASE SAVEPOINT sqlite_copy_diag")
    return failed


def copy_table(sqlite_connection: sqlite3.Connection, postgres_connection: psycopg.Connection, table: dict) -> dict:
    assert_test_target(postgres_connection)
    columns = [column["name"] for column in table["columns"]]
    select_list = ", ".join(quote_ident(column) for column in columns)
    rows = list(sqlite_connection.execute(f"SELECT {select_list} FROM {quote_ident(table['source_table'])}"))
    target = qualified(table["schema"], table["name"])
    errors = []
    inserted = 0
    ordered = ordered_rows(rows, table)
    payloads = [
        [_adapt(value, column["postgres_type"]) for value, column in zip(row, table["columns"], strict=True)]
        for row in ordered
    ]
    statement = ""
    if payloads:
        placeholders = ", ".join(["%s"] * len(columns))
        column_sql = ", ".join(quote_ident(column) for column in columns)
        overriding = " OVERRIDING SYSTEM VALUE" if _identity_insert(table) else ""
        statement = f"INSERT INTO {target} ({column_sql}){overriding} VALUES ({placeholders})"
    postgres_connection.execute("SAVEPOINT sqlite_copy")
    try:
        if payloads:
            with postgres_connection.cursor() as cursor:
                cursor.executemany(statement, payloads)
            inserted = len(payloads)
        postgres_connection.execute("RELEASE SAVEPOINT sqlite_copy")
    except Exception as exc:  # noqa: BLE001 - a falha fica no relatório e a tabela é revertida
        postgres_connection.execute("ROLLBACK TO SAVEPOINT sqlite_copy")
        postgres_connection.execute("RELEASE SAVEPOINT sqlite_copy")
        errors.append(
            {
                "source": f"{table['source_database']}.{table['source_table']}",
                "error": str(exc).splitlines()[0],
                "primary_key": _failing_primary_key(postgres_connection, statement, payloads, table),
            }
        )
        inserted = 0
    return {
        "source": f"{table['source_database']}.{table['source_table']}",
        "target": f"{table['schema']}.{table['name']}",
        "source_count": len(rows),
        "copied_count": inserted,
        "match": inserted == len(rows) and not errors,
        "errors": errors,
    }


def execute_import(data_dir: Path, postgres_connection: psycopg.Connection) -> dict:
    assert_beta_source(data_dir)
    assert_test_target(postgres_connection)
    catalog = build_catalog(data_dir)
    annotate_foreign_keys(catalog)
    results = []
    for database_name in SCHEMA_BY_DATABASE:
        path = data_dir / database_name
        tables = next(item for item in catalog["databases"] if item["database"] == database_name)["tables"]
        with connect_readonly(path) as source:
            for table in dependency_order(tables):
                results.append(copy_table(source, postgres_connection, table))
    mismatches = [item for item in results if not item["match"]]
    sequences_reset = 0
    deferred_applied = 0
    if not mismatches:
        tables = [table for database in catalog["databases"] for table in database["tables"]]
        sequences_reset = reset_identity_sequences(postgres_connection, tables)
        for statement in deferred_constraint_statements(catalog):
            postgres_connection.execute(statement)
            deferred_applied += 1
    return {
        "mode": "execute",
        "writes_sqlite": False,
        "target_database": ALLOWED_TARGET,
        "results": results,
        "mismatches": mismatches,
        "sequences_reset": sequences_reset,
        "deferred_constraints_applied": deferred_applied,
    }


def reset_identity_sequences(connection: psycopg.Connection, tables: list[dict]) -> int:
    assert_test_target(connection)
    reset = 0
    for table in tables:
        if not _identity_insert(table):
            continue
        pk = table["primary_key"][0]
        sequence = connection.execute(
            "SELECT pg_get_serial_sequence(%s, %s)",
            (f"{table['schema']}.{table['name']}", pk),
        ).fetchone()[0]
        if not sequence:
            continue
        max_id = connection.execute(f"SELECT MAX({quote_ident(pk)}) FROM {qualified(table['schema'], table['name'])}").fetchone()[0]
        if max_id is None or int(max_id) < 1:
            continue
        connection.execute("SELECT setval(%s::regclass, %s, true)", (sequence, int(max_id)))
        reset += 1
    return reset


def backup_sqlite_readonly(data_dir: Path, destination: Path) -> dict:
    """Cria uma cópia consistente sem escrever nas bases de origem."""
    assert_beta_source(data_dir)
    destination.mkdir(parents=True, exist_ok=True)
    copied = []
    for database_name in SCHEMA_BY_DATABASE:
        source_path = data_dir / database_name
        before = _content_stamp(source_path)
        target = destination / database_name
        source = connect_readonly(source_path)
        backup = sqlite3.connect(target)
        try:
            source.backup(backup)
        finally:
            backup.close()
            source.close()
        after = _content_stamp(source_path)
        if after != before:
            raise RuntimeError(f"A cópia de segurança alterou o conteúdo de {source_path.name}")
        with connect_readonly(target) as check:
            integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"Cópia inconsistente de {database_name}: {integrity}")
        copied.append({"database": database_name, "bytes": target.stat().st_size, "source_unchanged": True})
    return {"directory": str(destination), "writes_source": False, "databases": copied}


def _content_stamp(path: Path) -> tuple:
    """Hash do ficheiro e do WAL. O sidecar -shm pode mudar sem alterar dados."""
    stamps = []
    for candidate in (path, Path(str(path) + "-wal")):
        if not candidate.exists():
            stamps.append((candidate.name, None))
            continue
        digest = hashlib.sha256()
        with candidate.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        stamps.append((candidate.name, candidate.stat().st_size, digest.hexdigest()))
    return tuple(stamps)


def write_plan(data_dir: Path, destination: Path) -> dict:
    plan = build_plan(data_dir)
    destination.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan
