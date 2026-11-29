"""Dashboards: os indicadores leem PostgreSQL e a consulta não substitui resultados."""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date, datetime

import psycopg

from app.core.domain_connection import open_domain, use_bound_connection
from app.services.metrology_status import current_alerts
from tests.test_postgres_operational import (
    SQLITE,
    _http,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)
from tests.test_postgres_phase7c import _login_headers

ETUDES = SQLITE.parent / "etudes.db"


def _sqlite_rows(path, sql: str, params=()):
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return connection.execute(sql, params).fetchall()
    finally:
        connection.close()


def _pg_rows(sql: str, params=(), schema: str = "core"):
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        connection.execute(f"SET search_path TO {schema}, public")
        return connection.execute(sql.replace("?", "%s"), params).fetchall()


def _same_count(sql: str, *, path=SQLITE, schema: str = "core") -> int:
    left = int(_sqlite_rows(path, sql)[0][0])
    right = int(_pg_rows(sql, schema=schema)[0][0])
    assert left == right, (sql, left, right)
    return left


def _echeance(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    return datetime.strptime(text[:10], "%Y-%m-%d").date()


def _urg(value) -> str:
    target = _echeance(value)
    if not target:
        return "done"
    diff = (target - date.today()).days
    if diff < 0:
        return "late"
    if diff <= 7:
        return "soon"
    return "ok"


def test_dashboard_indicators_match_and_do_not_write(monkeypatch):
    _postgres(monkeypatch)
    indicators = {
        "affaires_en_cours": _same_count("SELECT COUNT(*) FROM affaires_rst WHERE statut = 'En cours'"),
        "demandes_a_qualifier": _same_count("SELECT COUNT(*) FROM demandes WHERE statut = 'À qualifier'"),
        "demandes_actives": _same_count(
            "SELECT COUNT(*) FROM demandes WHERE COALESCE(statut, '') NOT IN ('Fini', 'Envoyé - Perdu', 'Archivée')"
        ),
        "essais_termines": _same_count(
            # 974 et 1053 sont portés par les feuilles 20 et 114.
            "SELECT COUNT(*) FROM essais WHERE COALESCE(date_fin, '') <> '' AND id NOT IN (974, 1053)"
        ),
        "essais_en_cours": _same_count(
            "SELECT COUNT(*) FROM essais WHERE COALESCE(date_fin, '') = '' AND statut = 'En cours'"
        ),
        "echantillons_recus": _same_count("SELECT COUNT(*) FROM echantillons WHERE statut = 'Reçu'"),
        "interventions_actives": _same_count(
            "SELECT COUNT(*) FROM interventions WHERE COALESCE(statut, '') NOT IN ('Réalisée', 'Annulée')"
        ),
        "equipment_total": _same_count("SELECT COUNT(*) FROM qualite_equipment"),
        "equipment_active": _same_count("SELECT COUNT(*) FROM qualite_equipment WHERE status = 'En service'"),
        "nc_open": _same_count("SELECT COUNT(*) FROM qualite_nc WHERE status IN ('Ouverte', 'En cours')"),
        "essais_inexistants": _same_count(
            "SELECT COUNT(*) FROM essais WHERE resultat_principal = 2099.77"
        ),
    }
    fnc_events = int(_pg_rows(
        "SELECT COUNT(*) FROM qsse_records WHERE register_code = 'FNC' AND record_kind = 'event'",
        schema="qsse",
    )[0][0])
    fnc_casses = int(_pg_rows(
        """
        SELECT COUNT(*) FROM qsse_records
        WHERE register_code = 'FNC' AND record_kind = 'event'
          AND btrim(coalesce(sheet_name, '')) = 'Casses réseaux'
        """,
        schema="qsse",
    )[0][0])
    assert indicators["affaires_en_cours"] >= 0
    assert indicators["essais_inexistants"] == 0

    etudes_sql = 'SELECT id, "nAffaire", "statuAffaire" FROM etudes ORDER BY id'
    etudes_left = [(int(row[0]), row[1], row[2]) for row in _sqlite_rows(ETUDES, etudes_sql)]
    etudes_right = [(int(row[0]), row[1], row[2]) for row in _pg_rows(etudes_sql, schema="reference")]
    assert etudes_left == etudes_right
    sqlite_urg = Counter(
        _urg(row[0]) for row in _sqlite_rows(SQLITE, "SELECT date_echeance FROM demandes")
    )
    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    sqlite_connection.row_factory = sqlite3.Row
    try:
        sqlite_alerts = len(current_alerts(sqlite_connection, days=60))
    finally:
        sqlite_connection.close()
    probe = open_domain("core", rollback=True)
    try:
        postgres_alerts = len(current_alerts(probe, days=60))
    finally:
        probe.close()
    assert sqlite_alerts == postgres_alerts

    before = _sequences()
    tables = (
        "essais", "feuilles_terrain", "echantillons", "demandes",
        "affaires_rst", "interventions", "task_assignments", "task_notifications",
        "feuille_mission_journee", "qualite_equipment", "qualite_nc",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            essai = core.execute(
                "SELECT id, resultats, updated_at FROM essais ORDER BY id LIMIT 1"
            ).fetchone()
            demande = core.execute("SELECT id FROM demandes ORDER BY id LIMIT 1").fetchone()
            assert essai is not None and demande is not None
            essai_id = int(essai["id"])
            status, stats, raw = _http("GET", "/api/qualite/stats", headers=headers)
            assert status == 200, raw[:400]
            assert stats["equipment_total"] == indicators["equipment_total"]
            assert stats["equipment_active"] == indicators["equipment_active"]
            assert stats["nc_open"] == indicators["nc_open"]
            status, alerts, raw = _http(
                "GET", "/api/qualite/metrology/alerts", headers=headers, query={"days": 60},
            )
            assert status == 200 and len(alerts) == sqlite_alerts, raw[:300]
            status, analysis, raw = _http("GET", "/api/qualite/qsse/analysis-stats", headers=headers)
            assert status == 200, raw[:400]
            assert analysis["casses"]["total"] == fnc_casses
            assert analysis["fnc"]["total"] == fnc_events - fnc_casses
            assert analysis["fnc"]["total"] + analysis["casses"]["total"] == fnc_events
            status, planning, raw = _http("GET", "/api/planning/demandes", headers=headers)
            assert status == 200, raw[:400]
            assert Counter(item["urg"] for item in planning) == sqlite_urg
            status, items, raw = _http("GET", "/api/planning/items", headers=headers)
            assert status == 200 and isinstance(items, list), raw[:400]
            status, summary, raw = _http("GET", "/api/work/inbox/me/summary", headers=headers)
            assert status == 200 and "assigned_open" in summary, raw[:400]
            status, inbox, raw = _http(
                "GET", "/api/work/inbox/me", headers=headers, query={"limit": 8, "offset": 0},
            )
            assert status == 200 and "items" in inbox, raw[:400]
            status, snapshot, raw = _http(
                "GET", "/api/feuille-mission/journee/snapshot-hash", headers=headers,
                query={"demande_id": int(demande["id"]), "mission_date": "2099-01-03"},
            )
            assert status == 200 and len(snapshot["snapshot_hash"]) == 16, raw[:300]
            status, rows, raw = _http(
                "GET", "/api/reference-etudes/rows", headers=headers, query={"limit": 20},
            )
            assert status == 200, raw[:400]
            assert [row["id"] for row in rows] == [item[0] for item in etudes_left[:20]]
            status, empty, raw = _http(
                "GET", "/api/reference-etudes/rows", headers=headers,
                query={"search": "zz-beta-absent-2099", "limit": 5},
            )
            assert status == 200 and empty == [], raw[:200]
            if etudes_left:
                status, one, raw = _http(
                    "GET", f"/api/reference-etudes/rows/{etudes_left[0][0]}", headers=headers,
                )
                assert status == 200 and one["numero_etude"] == etudes_left[0][1], raw[:300]
            status, labs, raw = _http("GET", "/api/admin/labs", headers=headers)
            assert status == 200 and isinstance(labs.get("laboratoires"), list), raw[:300]
            unchanged = core.execute(
                "SELECT resultats, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert unchanged["resultats"] == essai["resultats"]
            assert unchanged["updated_at"] == essai["updated_at"]
    finally:
        core.close()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
