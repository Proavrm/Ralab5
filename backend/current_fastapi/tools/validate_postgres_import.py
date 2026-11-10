"""Compara o SQLite da Beta, em leitura, com ralab5_beta_test.

Não escreve em SQLite nem na base de desenvolvimento.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import psycopg

from postgres.catalog import annotate_foreign_keys, build_catalog, connect_readonly, quote_ident, qualified
from tools.sqlite_to_postgres import assert_beta_source, assert_test_target

PATH_MARKERS = ("path", "stored_name", "file_name", "filename", "relative_path", "file_path")


def canonical(value, postgres_type: str):
    if value is None:
        return None
    if postgres_type == "DOUBLE PRECISION":
        return ("float", float(value).hex())
    if postgres_type == "BOOLEAN":
        return ("bool", bool(value) if value in {0, 1, True, False} else value)
    if isinstance(value, memoryview):
        value = bytes(value)
    if isinstance(value, bytes):
        return ("bytes", value.hex())
    if postgres_type == "BIGINT":
        return ("int", int(value))
    return ("text", value)


def _beta_root(data_dir: Path) -> Path:
    return data_dir.resolve().parents[2]


def _redact(value: str) -> str:
    text = value.replace("/", "\\")
    for marker in ("\\RaLab5-Beta\\", "\\RaLab5\\"):
        index = text.lower().find(marker.lower())
        if index >= 0:
            return "..." + text[index:]
    return "...\\" + Path(text).name


def validate_import(data_dir: Path, postgres_connection: psycopg.Connection) -> dict:
    assert_beta_source(data_dir)
    assert_test_target(postgres_connection)
    catalog = build_catalog(data_dir)
    annotate_foreign_keys(catalog)
    tables = [table for database in catalog["databases"] for table in database["tables"]]
    comparisons = [_compare_table(data_dir, postgres_connection, table) for table in tables]
    sequences = _sequences(postgres_connection, tables)
    relations = _relations(postgres_connection, tables)
    documents = _documents(data_dir, postgres_connection, tables)
    unexpected = _unexpected_tables(postgres_connection, tables)
    by_schema: dict[str, dict[str, int]] = {}
    for item in comparisons:
        bucket = by_schema.setdefault(item["schema"], {"tables": 0, "sqlite_rows": 0, "postgres_rows": 0})
        bucket["tables"] += 1
        bucket["sqlite_rows"] += item["sqlite_count"]
        bucket["postgres_rows"] += item["postgres_count"]
    differences = [item for item in comparisons if not item["match"]]
    return {
        "target_database": "ralab5_beta_test",
        "writes_sqlite": False,
        "tables_imported": len(comparisons),
        "tables_with_differences": len(differences),
        "sqlite_rows": sum(item["sqlite_count"] for item in comparisons),
        "postgres_rows": sum(item["postgres_count"] for item in comparisons),
        "by_schema": by_schema,
        "comparisons": comparisons,
        "differences": differences,
        "sequences": sequences,
        "relations": relations,
        "documents": documents,
        "unexpected_tables": unexpected,
        "empty_source_tables_still_empty": all(
            item["postgres_count"] == 0 for item in comparisons if item["sqlite_count"] == 0
        ),
        "populated_sources_preserved": all(
            item["postgres_count"] > 0 for item in comparisons if item["sqlite_count"] > 0
        ),
    }


def _compare_table(data_dir: Path, postgres_connection: psycopg.Connection, table: dict) -> dict:
    columns = table["columns"]
    select_list = ", ".join(quote_ident(column["name"]) for column in columns)
    source_sql = f"SELECT {select_list} FROM {quote_ident(table['source_table'])}"
    target_sql = f"SELECT {select_list} FROM {qualified(table['schema'], table['name'])}"
    with connect_readonly(data_dir / table["source_database"]) as source:
        sqlite_rows = list(source.execute(source_sql))
    postgres_rows = list(postgres_connection.execute(target_sql))
    sqlite_canon = sorted((_canon_row(row, columns) for row in sqlite_rows), key=_sort_key)
    postgres_canon = sorted((_canon_row(row, columns) for row in postgres_rows), key=_sort_key)
    examples = []
    if sqlite_canon != postgres_canon:
        for left, right in zip(sqlite_canon, postgres_canon):
            if left == right:
                continue
            if len(examples) < 5:
                examples.append(_difference_example(left, right, columns, table["primary_key"]))
    digest = hashlib.sha256(json.dumps(sqlite_canon, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
    postgres_digest = hashlib.sha256(json.dumps(postgres_canon, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
    return {
        "source": f"{table['source_database']}.{table['source_table']}",
        "target": f"{table['schema']}.{table['name']}",
        "schema": table["schema"],
        "sqlite_count": len(sqlite_rows),
        "postgres_count": len(postgres_rows),
        "sqlite_sha256": digest,
        "postgres_sha256": postgres_digest,
        "nulls": _null_counts(sqlite_canon, postgres_canon, columns),
        "match": sqlite_canon == postgres_canon,
        "examples": examples,
    }


def _sort_key(row: list):
    return [(value is None, value) for value in row]


def _canon_row(row, columns: list[dict]) -> list:
    return [canonical(value, column["postgres_type"]) for value, column in zip(row, columns, strict=True)]


def _difference_example(left: list, right: list, columns: list[dict], primary_key: list[str]) -> dict:
    pk = {column["name"]: left[index] for index, column in enumerate(columns) if column["name"] in primary_key}
    changed = []
    for index, column in enumerate(columns):
        if left[index] == right[index]:
            continue
        kind = "valor"
        if (left[index] is None) != (right[index] is None):
            kind = "nulo"
        elif column["postgres_type"] == "DOUBLE PRECISION":
            kind = "precisao"
        elif _length(left[index]) != _length(right[index]):
            kind = "comprimento"
        changed.append({"column": column["name"], "kind": kind, "sqlite_length": _length(left[index]), "postgres_length": _length(right[index])})
    return {"primary_key": pk, "columns": changed[:8]}


def _length(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, tuple) and len(value) == 2:
        return len(str(value[1]))
    return len(str(value))


def _null_counts(sqlite_rows: list, postgres_rows: list, columns: list[dict]) -> dict:
    if len(sqlite_rows) != len(postgres_rows):
        return {}
    report = {}
    for index, column in enumerate(columns):
        source = sum(1 for row in sqlite_rows if row[index] is None)
        target = sum(1 for row in postgres_rows if row[index] is None)
        if source or target:
            report[column["name"]] = {"sqlite": source, "postgres": target, "match": source == target}
    return report


def _sequences(connection: psycopg.Connection, tables: list[dict]) -> dict:
    checked = []
    for table in tables:
        if len(table["primary_key"]) != 1:
            continue
        pk = table["primary_key"][0]
        column = next(item for item in table["columns"] if item["name"] == pk)
        if column["postgres_type"] != "BIGINT":
            continue
        sequence = connection.execute("SELECT pg_get_serial_sequence(%s, %s)", (f"{table['schema']}.{table['name']}", pk)).fetchone()[0]
        if not sequence:
            checked.append({"table": f"{table['schema']}.{table['name']}", "match": False, "reason": "sequencia ausente"})
            continue
        max_id = connection.execute(f"SELECT MAX({quote_ident(pk)}) FROM {qualified(table['schema'], table['name'])}").fetchone()[0]
        last_value, is_called = connection.execute(f"SELECT last_value, is_called FROM {sequence}").fetchone()
        if max_id is None:
            match = int(last_value) == 1 and is_called is False
        else:
            match = int(last_value) == int(max_id) and is_called is True
        checked.append(
            {
                "table": f"{table['schema']}.{table['name']}",
                "max_id": None if max_id is None else int(max_id),
                "last_value": int(last_value),
                "is_called": bool(is_called),
                "match": match,
            }
        )
    return {"checked": len(checked), "mismatches": [item for item in checked if not item["match"]]}


def _relations(connection: psycopg.Connection, tables: list[dict]) -> dict:
    findings = []
    for table in tables:
        for constraint in table["foreign_keys"]:
            if not constraint.get("postgres_enforced"):
                continue
            if len(constraint["columns"]) != 1 or len(constraint["target_columns"]) != 1:
                continue
            parent = next(item for item in tables if item["source_database"] == table["source_database"] and item["source_table"] == constraint["target_table"])
            child_column = quote_ident(constraint["columns"][0])
            parent_column = quote_ident(constraint["target_columns"][0])
            orphans = connection.execute(
                f"""
                SELECT COUNT(*)
                FROM {qualified(table['schema'], table['name'])} AS child
                LEFT JOIN {qualified(parent['schema'], parent['name'])} AS parent
                  ON parent.{parent_column} = child.{child_column}
                WHERE child.{child_column} IS NOT NULL AND parent.{parent_column} IS NULL
                """
            ).fetchone()[0]
            expected = constraint["violation_count"] if constraint.get("not_valid") else 0
            findings.append(
                {
                    "constraint": f"{table['schema']}.{table['name']}.{constraint['columns'][0]}",
                    "orphans": int(orphans),
                    "expected": expected,
                    "not_valid": bool(constraint.get("not_valid")),
                    "match": int(orphans) == expected,
                }
            )
    not_valid = connection.execute(
        """
        SELECT COUNT(*)
        FROM pg_constraint AS constraint_row
        JOIN pg_namespace AS namespace ON namespace.oid = constraint_row.connamespace
        WHERE constraint_row.contype = 'f'
          AND NOT constraint_row.convalidated
          AND namespace.nspname = ANY(%s)
        """,
        (["core", "qsse", "security", "reference"],),
    ).fetchone()[0]
    return {
        "not_valid_constraints": int(not_valid),
        "preserved_orphans": sum(item["orphans"] for item in findings if item["not_valid"]),
        "mismatches": [item for item in findings if not item["match"]],
    }


def _documents(data_dir: Path, postgres_connection: psycopg.Connection, tables: list[dict]) -> dict:
    beta_root = _beta_root(data_dir)
    application_root = data_dir.resolve().parent
    counts = {
        "values": 0,
        "name_only": 0,
        "present_in_beta": 0,
        "missing": 0,
        "original_installation": 0,
        "outside_beta": 0,
    }
    outside = []
    for table in tables:
        selected = [column for column in table["columns"] if any(marker in column["name"].lower() for marker in PATH_MARKERS)]
        if not selected:
            continue
        select_list = ", ".join(quote_ident(column["name"]) for column in selected)
        rows = postgres_connection.execute(f"SELECT {select_list} FROM {qualified(table['schema'], table['name'])}")
        for row in rows:
            for value in row:
                if not isinstance(value, str) or not value.strip():
                    continue
                counts["values"] += 1
                kind = _classify_path(value, beta_root, application_root)
                counts[kind] += 1
                if kind in {"original_installation", "outside_beta"} and len(outside) < 12:
                    outside.append({"table": f"{table['schema']}.{table['name']}", "kind": kind, "path": _redact(value)})
    counts["examples_outside"] = outside
    return counts


def _classify_path(value: str, beta_root: Path, application_root: Path) -> str:
    text = value.strip().strip('"')
    lowered = text.replace("/", "\\").lower()
    parts = {part.lower() for part in Path(lowered).parts}
    looks_like_path = "\\" in lowered or "/" in text or (len(text) > 2 and text[1] == ":")
    if not looks_like_path:
        return "name_only"
    if "ralab5" in parts and "ralab5-beta" not in parts:
        return "original_installation"
    if Path(text).is_absolute():
        candidates = [Path(text)]
    else:
        candidates = [(application_root / text).resolve(), (beta_root / text).resolve(), (beta_root / "storage" / text).resolve()]
    existing = [candidate for candidate in candidates if candidate.exists()]
    if any("RaLab5" in candidate.parts and "RaLab5-Beta" not in candidate.parts for candidate in existing):
        return "original_installation"
    if any("RaLab5-Beta" in candidate.parts for candidate in existing):
        return "present_in_beta"
    if existing:
        return "outside_beta"
    if Path(text).is_absolute():
        return "outside_beta"
    return "missing"


def _unexpected_tables(connection: psycopg.Connection, tables: list[dict]) -> list[str]:
    expected = {f"{table['schema']}.{table['name']}" for table in tables}
    rows = connection.execute(
        """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_schema = ANY(%s) AND table_type = 'BASE TABLE'
        ORDER BY 1, 2
        """,
        (["core", "qsse", "security", "reference"],),
    )
    return [f"{schema}.{name}" for schema, name in rows if f"{schema}.{name}" not in expected]


def write_report(report: dict, destination: Path) -> None:
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
