"""Corrections justifiées des dates réelles, uniquement sur une base temporaire.

N'invente aucune date. Ne copie jamais une date prévisionnelle.
Refuse ralab5_beta.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
ENV_FILE = BACKEND / ".env.postgres"

FORBIDDEN = {"ralab5_beta", "ralab5_beta_test"}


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
    os.environ["RALAB_TEST_DATABASE_URL"] = os.environ["RALAB_DATABASE_URL"]
    os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
    os.environ["RALAB_DB_PURPOSE"] = "test"


def _payload(raw):
    if isinstance(raw, dict):
        return dict(raw)
    if not raw:
        return {}
    return json.loads(raw)


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def apply_corrections(conn) -> dict:
    from app.services.realisation_date import PAYLOAD_DATE_CODES, planned_date

    changed = {"pmt_cleared_planned_feuille": [], "portance_restored_payload": []}
    rows = conn.execute(
        """
        SELECT id, reference, code_feuille, date_feuille, resultats_json, serie_id
        FROM feuilles_terrain
        ORDER BY id
        """
    ).fetchall()
    for row in rows:
        item = dict(row)
        code = _text(item.get("code_feuille")).upper()
        payload = _payload(item.get("resultats_json"))
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        feuille_date = _text(item.get("date_feuille"))
        planned = planned_date(payload)
        if code == "PMT":
            fiche = conn.execute(
                "SELECT date_prevue FROM pmt_fiche WHERE feuille_id = ?",
                (int(item["id"]),),
            ).fetchone()
            if fiche and _text(fiche["date_prevue"]):
                planned = _text(fiche["date_prevue"])
            real = _text(meta.get("date_essai"))
            if not real and feuille_date and planned and feuille_date == planned:
                conn.execute(
                    "UPDATE feuilles_terrain SET date_feuille = '' WHERE id = ?",
                    (int(item["id"]),),
                )
                if item.get("serie_id") is not None:
                    conn.execute(
                        "UPDATE series_essais_terrain SET date_essai = '' WHERE id = ?",
                        (int(item["serie_id"]),),
                    )
                changed["pmt_cleared_planned_feuille"].append(item["reference"])
            continue
        if code in PAYLOAD_DATE_CODES:
            real = _text(payload.get("date_essai") or meta.get("date_essai"))
            if real or not feuille_date:
                continue
            if planned and feuille_date == planned:
                continue
            payload["date_essai"] = feuille_date
            conn.execute(
                "UPDATE feuilles_terrain SET resultats_json = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), int(item["id"])),
            )
            changed["portance_restored_payload"].append(item["reference"])
    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    args = parser.parse_args()
    name = str(args.db).strip()
    if name in FORBIDDEN or not name.startswith("ralab5_beta_tmp_"):
        raise SystemExit("Cette correction ne s'exécute que sur une base temporaire.")
    _bind_database(name)
    from app.core.database import connect_db

    conn = connect_db()
    try:
        report = apply_corrections(conn)
        conn.commit()
    finally:
        conn.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
