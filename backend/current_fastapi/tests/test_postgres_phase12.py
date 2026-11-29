"""Relatórios e notas técnicas em PostgreSQL: a consulta conserva o resultado gravado."""
from __future__ import annotations

import json
import sqlite3

import psycopg

from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _http,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)
from tests.test_postgres_phase7c import _login_headers, _post
from tests.test_postgres_phase8b import _purge_phase8b


TRANSFERRED_ESSAI_IDS = frozenset({974, 1013, 1014, 1015, 1052, 1053, 1054, 1055})
OFFICIAL_FEUILLES = {
    1: "2026-RST-PA0001",
    2: "2026-RST-SO0001",
    3: "2026-RST-PER0001",
    20: "2025-SP-SO0005",
    110: "2026-SP-PLD1013",
    111: "2026-SP-PLD1014",
    112: "2026-SP-PLD1015",
    113: "2021-SP-PLD1052",
    114: "2021-SP-PLD1053",
    115: "2026-SP-PLD1054",
    117: "2026-SP-DF1055",
}


def _pairs(table: str, columns: str) -> tuple[list, list]:
    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        left = sqlite_connection.execute(f"SELECT {columns} FROM {table} ORDER BY 1").fetchall()
    finally:
        sqlite_connection.close()
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        right = connection.execute(f"SELECT {columns} FROM core.{table} ORDER BY 1").fetchall()
    return list(left), [tuple(row) for row in right]


def test_reports_and_notes_keep_stored_results(monkeypatch):
    _postgres(monkeypatch)
    for table, columns in (
        ("avis_templates", "id, code, version, definition_json"),
        ("avis_instances", "id, reference, statut, contents_json"),
        ("essais", "id, resultat_principal, resultats"),
        ("feuilles_terrain", "id, reference, resultats_json"),
    ):
        left, right = _pairs(table, columns)
        if table == "essais":
            assert TRANSFERRED_ESSAI_IDS.isdisjoint(row[0] for row in right)
            left = [row for row in left if row[0] not in TRANSFERRED_ESSAI_IDS]
        elif table == "feuilles_terrain":
            stored = {row[0]: row for row in right}
            for feuille_id, reference in OFFICIAL_FEUILLES.items():
                assert stored[feuille_id][1] == reference
            assert "31.976" in stored[115][2]
            left = [row for row in left if row[0] not in OFFICIAL_FEUILLES]
            right = [row for row in right if row[0] not in OFFICIAL_FEUILLES]
        assert left == right, table

    before = _sequences()
    tables = (
        "avis_templates", "avis_instances", "essais", "feuilles_terrain",
        "echantillons", "affaires_rst", "demandes",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            essai = core.execute(
                "SELECT id, resultats, updated_at FROM essais ORDER BY id LIMIT 1"
            ).fetchone()
            assert essai is not None
            essai_id = int(essai["id"])
            status, listed, raw = _http(
                "GET", "/api/rapports/validation", headers=headers, query={"limit": 5},
            )
            assert status == 200 and isinstance(listed, list), raw[:400]
            after_list = core.execute(
                "SELECT resultats, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert after_list["resultats"] == essai["resultats"]
            assert after_list["updated_at"] == essai["updated_at"]
            status, preview, raw = _http(
                "POST", f"/api/rapports/validation/ESSAI:{essai_id}/preview", headers=headers,
            )
            assert status == 200 and preview["ok"] is True, raw[:200]
            after_preview = core.execute(
                "SELECT resultats, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert after_preview["resultats"] == essai["resultats"]

            payload = json.loads(essai["resultats"] or "{}")
            payload["resultat_principal"] = 7.77
            core.execute(
                "UPDATE essais SET resultats = ?, resultat_principal = ?, updated_at = ? WHERE id = ?",
                (json.dumps(payload), 7.77, "2099-12-12 12:12:12", essai_id),
            )
            status, decision, raw = _http(
                "POST", f"/api/rapports/validation/ESSAI:{essai_id}/status", headers=headers,
                body=json.dumps({"status": "À valider", "comment": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and decision["persisted"] is True, raw[:300]
            decided = core.execute(
                "SELECT resultats, resultat_principal FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            stored = json.loads(decided["resultats"])
            assert float(decided["resultat_principal"]) == 7.77
            assert float(stored["resultat_principal"]) == 7.77
            assert stored["rapport_status"] == "À valider"

            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire["uid"], "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03", "labo_code": "ZZ",
            })
            assert status == 201, raw[:300]
            status, template, raw = _http(
                "PUT", "/api/avis-technique/templates", headers=headers,
                body=json.dumps({
                    "code": "ZZ-BETA", "label": "ZZ-BETA", "definition": {"blocks": []},
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:400]
            status, note, raw = _post("/api/avis-technique/instances", headers, {
                "demande_id": demande["uid"],
                "template_id": template["id"],
                "reference": "2099-ZZ-NT9001",
                "titre": "ZZ-BETA",
                "contents": {"valeur": "7.77"},
                "apply_bindings": False,
            })
            assert status == 201, raw[:400]
            note_id = int(note["id"])
            stored_note = core.execute(
                "SELECT contents_json, updated_at FROM avis_instances WHERE id = ?",
                (note_id,),
            ).fetchone()
            status, opened, raw = _http(
                "GET", f"/api/avis-technique/instances/{note_id}", headers=headers,
            )
            assert status == 200 and opened["contents"]["valeur"] == "7.77", raw[:300]
            reread = core.execute(
                "SELECT contents_json, updated_at FROM avis_instances WHERE id = ?",
                (note_id,),
            ).fetchone()
            assert reread["contents_json"] == stored_note["contents_json"]
            assert reread["updated_at"] == stored_note["updated_at"]
            status, renamed, raw = _http(
                "PATCH", f"/api/avis-technique/instances/{note_id}", headers=headers,
                body=json.dumps({"titre": "ZZ-BETA-EDIT"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and renamed["contents"]["valeur"] == "7.77", raw[:300]
            after_rename = core.execute(
                "SELECT contents_json, updated_at FROM avis_instances WHERE id = ?",
                (note_id,),
            ).fetchone()
            assert "7.77" in after_rename["contents_json"]
            status, bindings, raw = _http(
                "GET", f"/api/avis-technique/instances/{note_id}/bindings", headers=headers,
            )
            assert status == 200, raw[:300]
            status, docx, raw = _http(
                "GET", f"/api/avis-technique/instances/{note_id}/export.docx", headers=headers,
            )
            assert status == 200 and raw[:2] == b"PK", raw[:120]
            after_docx = core.execute(
                "SELECT contents_json, updated_at FROM avis_instances WHERE id = ?",
                (note_id,),
            ).fetchone()
            assert after_docx["contents_json"] == after_rename["contents_json"]
            assert after_docx["updated_at"] == after_rename["updated_at"]
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
