"""Importa o SQLite da Beta exclusivamente para ralab5_beta_test.

Recusa a base de desenvolvimento e a instalação original. Não escreve nos ficheiros SQLite.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import psycopg

from postgres.catalog import SCHEMA_BY_DATABASE, annotate_foreign_keys, build_catalog, connect_readonly, quote_ident
from tools.sqlite_to_postgres import assert_test_target, backup_sqlite_readonly, execute_import
from tools.validate_postgres_import import validate_import, write_report

SCHEMAS = ("core", "qsse", "security", "reference")


def _env() -> dict[str, str]:
    values = {}
    for line in (ROOT_DIR / ".env.postgres").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.strip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _raw(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _business_rows(connection: psycopg.Connection) -> int:
    total = 0
    rows = connection.execute(
        """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_schema = ANY(%s) AND table_type = 'BASE TABLE'
        """,
        (list(SCHEMAS),),
    )
    for schema, table in rows:
        total += int(connection.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"').fetchone()[0])
    return total


def _unique_conflicts(data_dir: Path) -> list[dict]:
    catalog = build_catalog(data_dir)
    annotate_foreign_keys(catalog)
    conflicts = []
    for database in catalog["databases"]:
        with connect_readonly(data_dir / database["database"]) as source:
            for table in database["tables"]:
                for index in table["indexes"]:
                    if not index["unique"] or not index["columns"]:
                        continue
                    columns = ", ".join(quote_ident(column) for column in index["columns"])
                    present = " AND ".join(f"{quote_ident(column)} IS NOT NULL" for column in index["columns"])
                    count = source.execute(
                        f"SELECT COUNT(*) FROM (SELECT 1 FROM {quote_ident(table['source_table'])} WHERE {present} GROUP BY {columns} HAVING COUNT(*) > 1)"
                    ).fetchone()[0]
                    if count:
                        conflicts.append({"table": f"{table['schema']}.{table['name']}", "index": index["name"], "groups": int(count)})
    return conflicts


def main() -> int:
    env = _env()
    data_dir = ROOT_DIR / "data"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = Path.home() / "AppData" / "Local" / "RaLab5-Beta" / "sqlite-backups" / stamp
    backup = backup_sqlite_readonly(data_dir, backup_dir)
    conflicts = _unique_conflicts(data_dir)
    if conflicts:
        print(json.dumps({"stopped": "chaves unicas duplicadas", "conflicts": conflicts}, ensure_ascii=False))
        return 2

    dev = psycopg.connect(_raw(env["RALAB_DATABASE_URL"]))
    test = psycopg.connect(_raw(env["RALAB_TEST_DATABASE_URL"]))
    try:
        dev.execute("SET default_transaction_read_only = on")
        dev_name = dev.execute("SELECT current_database()").fetchone()[0]
        dev_version = dev.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
        dev_rows = _business_rows(dev)
        if dev_name != "ralab5_beta" or dev_version != "0001_beta_schemas" or dev_rows != 0:
            raise RuntimeError("A base de desenvolvimento não está vazia ou não está na revisão esperada.")
        assert_test_target(test)
        if _business_rows(test) != 0:
            raise RuntimeError("ralab5_beta_test já contém dados. A importação não os substitui automaticamente.")
        result = execute_import(data_dir, test)
        if result["mismatches"]:
            test.rollback()
            summary = {"committed": False, "backup": backup, "mismatches": result["mismatches"]}
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 1
        test.commit()
    except Exception:
        test.rollback()
        raise
    finally:
        dev.rollback()
        dev.close()
        test.close()

    with psycopg.connect(_raw(env["RALAB_TEST_DATABASE_URL"])) as connection:
        report = validate_import(data_dir, connection)
    report["backup"] = backup
    report["import"] = {
        "copied_rows": sum(item["copied_count"] for item in result["results"]),
        "sequences_reset": result["sequences_reset"],
        "deferred_constraints_applied": result["deferred_constraints_applied"],
        "mismatches": result["mismatches"],
    }
    with psycopg.connect(_raw(env["RALAB_DATABASE_URL"])) as dev_check:
        dev_check.execute("SET default_transaction_read_only = on")
        report["development_database"] = {
            "name": dev_check.execute("SELECT current_database()").fetchone()[0],
            "alembic": dev_check.execute("SELECT version_num FROM public.alembic_version").fetchone()[0],
            "business_rows": _business_rows(dev_check),
        }
    destination = ROOT_DIR / "postgres" / "import_report.json"
    write_report(report, destination)
    print(
        json.dumps(
            {
                "backup": backup["directory"],
                "tables": report["tables_imported"],
                "postgres_rows": report["postgres_rows"],
                "differences": report["tables_with_differences"],
                "orphans": report["relations"]["preserved_orphans"],
                "sequence_mismatches": len(report["sequences"]["mismatches"]),
                "relation_mismatches": len(report["relations"]["mismatches"]),
                "development_rows": report["development_database"]["business_rows"],
                "report": str(destination),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["tables_with_differences"] == 0 and not report["sequences"]["mismatches"] and not report["relations"]["mismatches"] else 1


if __name__ == "__main__":
    sys.exit(main())
