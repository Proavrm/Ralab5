"""Contrôles d'intégrité ARCH00, lecture seule."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import psycopg

ENV_FILE = Path(
    r"C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta"
    r"\backend\current_fastapi\.env.postgres"
)


def env_values() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def connect(dbname: str):
    values = env_values()
    return psycopg.connect(
        host=values.get("POSTGRES_HOST", "127.0.0.1"),
        port=int(values.get("POSTGRES_PORT", "54329")),
        user=values.get("POSTGRES_SUPERUSER", "postgres"),
        password=values["POSTGRES_SUPER_PASSWORD"],
        dbname=dbname,
    )


def scan(conn, pattern: str) -> list[dict]:
    hits = []
    columns = conn.execute(
        """
        SELECT table_schema, table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = 'core'
          AND data_type IN ('text', 'character varying', 'json', 'jsonb')
        ORDER BY 1, 2, 3
        """
    ).fetchall()
    for schema, table, column in columns:
        count = conn.execute(
            f'SELECT count(*) FROM {schema}.{table} WHERE "{column}"::text ~ %s',
            (pattern,),
        ).fetchone()[0]
        if count:
            hits.append({"table": f"{schema}.{table}", "column": column, "rows": int(count)})
    return hits


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    args = parser.parse_args()
    with connect(args.db) as conn:
        report = {
            "demandes": conn.execute(
                "SELECT id, reference, labo_code FROM core.demandes WHERE id IN (229,388,430,434,439,440,441) ORDER BY id"
            ).fetchall(),
            "d0048_interventions": conn.execute(
                "SELECT id, reference, labo_code FROM core.interventions WHERE demande_id = 388 ORDER BY id"
            ).fetchall(),
            "d0048_prelevements": conn.execute(
                "SELECT id, reference FROM core.prelevements WHERE demande_id = 388 ORDER BY id"
            ).fetchall(),
            "orphan_interventions": conn.execute(
                """
                SELECT count(*) FROM core.interventions i
                LEFT JOIN core.demandes d ON d.id = i.demande_id
                WHERE d.id IS NULL
                """
            ).fetchone()[0],
            "orphan_prelevements": conn.execute(
                """
                SELECT count(*) FROM core.prelevements p
                LEFT JOIN core.demandes d ON d.id = p.demande_id
                WHERE p.demande_id IS NOT NULL AND d.id IS NULL
                """
            ).fetchone()[0],
            "duplicate_live_refs": conn.execute(
                """
                SELECT reference, count(*) FROM core.interventions
                GROUP BY reference HAVING count(*) > 1
                """
            ).fetchall(),
            "i_leftovers": scan(conn, r"[0-9]{4}-[A-Z0-9]+-I[0-9]{3,4}"),
            "rst_leftovers": scan(conn, r"[0-9]{4}-RST-"),
            "p_prelevement_leftovers": scan(conn, r"2026-RST-P000[1-4]"),
            "passations": conn.execute(
                "SELECT id, reference FROM core.passations ORDER BY id"
            ).fetchall(),
            "counter_vs_data": conn.execute(
                """
                WITH assigned AS (
                    SELECT
                        CAST(substring(reference from '^([0-9]{4})-') AS integer) AS annee,
                        substring(reference from '^[0-9]{4}-([A-Z0-9]+)-INT') AS labo_code,
                        MAX(CAST(substring(reference from 'INT([0-9]+)$') AS integer)) AS max_numero
                    FROM (
                        SELECT reference FROM core.interventions
                        WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-INT[0-9]+$'
                        UNION ALL
                        SELECT reference FROM core.interventions_legacy
                        WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-INT[0-9]+$'
                    ) refs
                    GROUP BY 1, 2
                )
                SELECT a.annee, a.labo_code, a.max_numero, c.dernier_numero
                FROM assigned a
                LEFT JOIN core.numerotation_intervention c
                  ON c.annee = a.annee AND c.labo_code = a.labo_code
                ORDER BY 1, 2
                """
            ).fetchall(),
            "laboratoires": [row[0] for row in conn.execute("SELECT code FROM core.laboratoires ORDER BY 1")],
        }
    serializable = json.loads(json.dumps(report, default=str, ensure_ascii=False))
    print(json.dumps(serializable, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
