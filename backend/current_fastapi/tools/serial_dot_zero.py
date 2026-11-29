"""Prépare et contrôle la correction des numéros de série, sans l'appliquer par défaut.

Exemples :
  python tools/serial_dot_zero.py analyze --csv tools/serial_dot_zero_control.csv
  python tools/serial_dot_zero.py dry-run --csv tools/serial_dot_zero_control.csv
  python tools/serial_dot_zero.py apply --csv tools/serial_dot_zero_control.csv

apply et rollback écrivent. Ils refusent toute ligne divergente et annulent alors
toute la transaction. Le rapprochement se fait par le code matériel, pas par
l'identifiant numérique de la Beta.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_env() -> None:
    for path in (ROOT / ".env", ROOT / ".env.postgres"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text or text.startswith("#") or "=" not in text:
                continue
            key, value = text.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    os.environ.setdefault("RALAB_DB_ENGINE", "postgres")
    os.environ.setdefault("RALAB_DB_PURPOSE", "development")
    os.environ.setdefault("RALAB_ALLOW_DEV_DATABASE", "1")


def _connection():
    _load_env()
    from app.core.database import connect_domain

    connection = connect_domain("core")
    database = connection.execute("SELECT current_database()").fetchone()[0]
    if database != "ralab5_beta":
        connection.close()
        raise SystemExit(f"Base refusée pour ce contrôle : {database}")
    return connection


def analyze(source: Path, csv_path: Path) -> None:
    from app.services.serial_dot_zero import correction_rows, read_source_serials, write_csv

    source_rows = read_source_serials(source)
    connection = _connection()
    try:
        connection.execute("SET default_transaction_read_only = on")
        equipment = connection.execute(
            """
            SELECT id, code, label, labo_code, serial_number
            FROM qualite_equipment
            WHERE serial_number LIKE '%.0'
            ORDER BY code, id
            """
        ).fetchall()
        duplicates = {
            row[0]
            for row in connection.execute(
                "SELECT code FROM qualite_equipment GROUP BY code HAVING count(*) > 1"
            ).fetchall()
        }
    finally:
        connection.close()
    rows = correction_rows(equipment, source_rows, duplicates)
    write_csv(csv_path, rows)
    counts = {}
    for row in rows:
        counts[row["Statut"]] = counts.get(row["Statut"], 0) + 1
    print(f"Lignes analysées : {len(rows)}")
    for status, count in sorted(counts.items()):
        print(f"{status} : {count}")
    print(f"Rapport : {csv_path}")


def dry_run(csv_path: Path, report_path: Path) -> None:
    from app.services.serial_dot_zero import inspect_plans, read_csv

    rows = read_csv(csv_path)
    connection = _connection()
    try:
        connection.execute("SET default_transaction_read_only = on")
        preview = inspect_plans(connection, rows)
    finally:
        connection.close()
    ready = [item for item in preview if item["action"] == "remplacer"]
    done = [item for item in preview if item["action"] == "déjà corrigé"]
    blocked = [item for item in preview if item["action"] == "arrêt"]
    lines = [
        "Contrôle à blanc : aucune écriture.",
        f"Corrections confirmées prêtes : {len(ready)}",
        f"Déjà corrigées, sans nouvelle écriture : {len(done)}",
        f"Lignes qui interrompraient l'application : {len(blocked)}",
    ]
    for item in blocked:
        lines.append(f"{item['code']} : {item['reason']}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def _write(csv_path: Path, *, restore: bool) -> None:
    from app.services.serial_dot_zero import SerialCorrectionError, apply_plans, read_csv

    rows = read_csv(csv_path)
    connection = _connection()
    try:
        result = apply_plans(connection, rows, restore=restore)
        connection.commit()
    except SerialCorrectionError as exc:
        connection.rollback()
        raise SystemExit(exc.message) from exc
    finally:
        connection.close()
    print(
        f"{'Retour arrière' if restore else 'Correction'} : {result['updated']} matériel(s), "
        f"{result.get('unchanged', 0)} déjà conforme(s)."
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("analyze", "dry-run", "apply", "rollback"))
    parser.add_argument("--source", type=Path, default=ROOT.parents[1] / "storage" / "documents" / "Liste ARS.xlsb")
    parser.add_argument("--csv", type=Path, default=ROOT / "tools" / "serial_dot_zero_control.csv")
    parser.add_argument("--report", type=Path, default=ROOT / "tools" / "serial_dot_zero_dry_run.txt")
    args = parser.parse_args()
    if args.command == "analyze":
        analyze(args.source, args.csv)
    elif args.command == "dry-run":
        dry_run(args.csv, args.report)
    elif args.command == "apply":
        _write(args.csv, restore=False)
    else:
        _write(args.csv, restore=True)


if __name__ == "__main__":
    main()
