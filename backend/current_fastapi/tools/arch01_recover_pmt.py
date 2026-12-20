"""Reprise ponctuelle des feuilles PMT JSON vers core.pmt_fiche et core.pmt.

À n'exécuter que sur une base temporaire ralab5_beta_tmp_*.
"""
from __future__ import annotations

import os
import sys

from app.core.database import connect_domain
from app.services.pmt_relational import recover_existing_pmt_sheets


def _database_name() -> str:
    url = os.environ.get("RALAB_DATABASE_URL") or os.environ.get("RALAB_TEST_DATABASE_URL") or ""
    return url.rsplit("/", 1)[-1].split("?")[0]


def main() -> int:
    name = _database_name()
    if not name.startswith("ralab5_beta_tmp_"):
        print(f"Base refusée : {name or '(vide)'}", file=sys.stderr)
        return 2
    with connect_domain("core") as conn:
        current = conn.execute("SELECT current_database()").fetchone()[0]
        if not str(current).startswith("ralab5_beta_tmp_"):
            print(f"Base refusée : {current}", file=sys.stderr)
            return 2
        result = recover_existing_pmt_sheets(conn)
        conn.commit()
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
