"""Reprise ponctuelle des feuilles PMT JSON vers core.pmt_fiche et core.pmt.

Recette :
  python tools/arch01_recover_pmt.py --db ralab5_beta_tmp_arch01_reprise

Publication commune, uniquement après sauvegarde et migrations :
  python tools/arch01_recover_pmt.py --db ralab5_beta --official
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env.postgres"


def _database_name_from_url() -> str:
    url = os.environ.get("RALAB_DATABASE_URL") or os.environ.get("RALAB_TEST_DATABASE_URL") or ""
    return url.rsplit("/", 1)[-1].split("?")[0]


def _accept(name: str, official: bool) -> None:
    if name == "ralab5_beta" and official:
        return
    if name.startswith("ralab5_beta_tmp_"):
        return
    raise SystemExit(f"Base refusée : {name or '(vide)'}")


def _bind_database(name: str) -> None:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    user = values["POSTGRES_USER"]
    password = values["POSTGRES_PASSWORD"]
    host = values.get("POSTGRES_HOST", "127.0.0.1")
    port = values.get("POSTGRES_PORT", "54329")
    os.environ["RALAB_DB_ENGINE"] = "postgres"
    os.environ["RALAB_DATABASE_URL"] = f"postgresql+psycopg://{user}:{password}@{host}:{port}/{name}"
    if name == "ralab5_beta":
        os.environ["RALAB_ALLOW_DEV_DATABASE"] = "1"
        os.environ["RALAB_DB_PURPOSE"] = "development"
    else:
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = os.environ["RALAB_DATABASE_URL"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="")
    parser.add_argument("--official", action="store_true")
    args = parser.parse_args()
    name = args.db or _database_name_from_url()
    if name == "ralab5_beta" and not args.official:
        print("La base officielle exige --official.", file=sys.stderr)
        return 2
    try:
        _accept(name, args.official)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2
    _bind_database(name)
    from app.core.database import connect_domain
    from app.services.pmt_relational import recover_existing_pmt_sheets

    with connect_domain("core") as conn:
        current = conn.execute("SELECT current_database()").fetchone()[0]
        if str(current) != name:
            print(f"Base refusée : {current}", file=sys.stderr)
            return 2
        _accept(str(current), args.official)
        result = recover_existing_pmt_sheets(conn)
        conn.commit()
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
