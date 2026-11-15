"""A consulta e a reimportação não substituem um resultado histórico protegido."""
from __future__ import annotations

import json

from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _http,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
)
from tests.test_postgres_phase7c import _login_headers, _post
from tests.test_postgres_phase8b import (
    DE_FILE,
    PMT_FILE,
    _assert_guard_unchanged,
    _de_workbook,
    _lifecycle_guard,
    _purge_phase8b,
    _pmt_workbook,
    _upload,
    _validate_report,
    _xlsx,
)


def _changed_pmt(sheet) -> None:
    _pmt_workbook(sheet)
    sheet["O21"] = 0.50


def _changed_de(sheet) -> None:
    _de_workbook(sheet)
    sheet["L50"] = 1.11


def test_historical_results_stay_unchanged(monkeypatch):
    _postgres(monkeypatch)
    pmt_bytes = _xlsx(_pmt_workbook)
    pmt_changed = _xlsx(_changed_pmt)
    de_bytes = _xlsx(_de_workbook)
    de_changed = _xlsx(_changed_de)
    before = _sequences()
    tables = (
        "pmt_essais", "pmt_essais_points", "pmt_campaigns", "feuilles_terrain",
        "series_essais_terrain", "points_terrain", "essais", "interventions",
        "demandes", "campagnes", "affaires_rst",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]

            status, imported, raw = _upload(
                "/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "PMT1"},
            )
            assert status == 200, raw[:700]
            pmt_id = int(imported["imported"][0]["pmt_id"])
            status, changed, raw = _upload(
                "/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_changed, {"sheet_name": "PMT1"},
            )
            assert status == 200 and changed["imported"][0]["action"] == "updated", raw[:500]
            status, restored, raw = _upload(
                "/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "PMT1"},
            )
            assert status == 200 and restored["imported"][0]["action"] == "updated", raw[:500]

            stored_json = json.loads(core.execute(
                "SELECT resultats_json FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()["resultats_json"])
            consulted = core.execute(
                "SELECT resultats_json, pmt_moyenne_mm, updated_at FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()
            status, _body, raw = _http("GET", f"/api/pmt-essais/{pmt_id}", headers=headers)
            assert status == 200, raw[:300]
            after_get = core.execute(
                "SELECT resultats_json, pmt_moyenne_mm, updated_at FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()
            assert after_get["resultats_json"] == consulted["resultats_json"]
            assert after_get["updated_at"] == consulted["updated_at"]

            _validate_report(headers, f"PMT:{pmt_id}", "PMT historique")
            guard = _lifecycle_guard(core, "pmt_essais", pmt_id)
            assert guard["lifecycle_status"] == "Validé technique"
            assert guard["current_immutable_revision_id"]
            protected_average = core.execute(
                "SELECT pmt_moyenne_mm FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()["pmt_moyenne_mm"]
            status, identical, raw = _upload(
                "/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "PMT1"},
            )
            assert status == 200 and identical["imported"][0]["action"] == "unchanged", raw[:500]
            kept = core.execute(
                "SELECT pmt_moyenne_mm, updated_at, statut, lifecycle_status FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()
            assert float(kept["pmt_moyenne_mm"]) == float(protected_average)
            assert kept["lifecycle_status"] == "Validé technique"
            _assert_guard_unchanged(guard, _lifecycle_guard(core, "pmt_essais", pmt_id))
            status, conflict, raw = _upload(
                "/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_changed, {"sheet_name": "PMT1"},
            )
            assert status == 409 and b"Conflit PMT" in raw, raw[:400]
            kept = core.execute(
                "SELECT pmt_moyenne_mm, updated_at FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()
            assert float(kept["pmt_moyenne_mm"]) == float(protected_average)
            _assert_guard_unchanged(guard, _lifecycle_guard(core, "pmt_essais", pmt_id))
            status, _runtime, raw = _http(
                "PUT", f"/api/pmt-essais/{pmt_id}/runtime-values", headers=headers,
                body=json.dumps({"runtime_values": {"meta": {"observations": "ZZ-BETA"}, "points_rows": [{
                    "point": "P1", "profondeur_macrotexture_mm": 7.77,
                }]}}).encode(),
                content_type="application/json",
            )
            assert status == 409, raw[:300]
            _assert_guard_unchanged(guard, _lifecycle_guard(core, "pmt_essais", pmt_id))

            status, de_imported, raw = _upload(
                "/api/import-essais-de/import-sheet-upload", headers, DE_FILE, de_bytes,
                {"sheet_name": "ZZ-BETA-8B", "affaire_reference": MARKER},
            )
            assert status == 200, raw[:700]
            feuille_id = int(de_imported["ids"]["feuille_terrain_id"])
            intervention_id = int(de_imported["ids"]["intervention_id"])
            feuille_before = core.execute(
                "SELECT resultats_json, updated_at FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()
            status, _loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille_id}", headers=headers)
            assert status == 200, raw[:300]
            feuille_after = core.execute(
                "SELECT resultats_json, updated_at FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()
            assert feuille_after["resultats_json"] == feuille_before["resultats_json"]
            assert feuille_after["updated_at"] == feuille_before["updated_at"]

            payload = json.loads(feuille_after["resultats_json"])
            payload["resume"]["moyenne_compacite_pct"] = 7.77
            core.execute(
                "UPDATE feuilles_terrain SET resultats_json = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), feuille_id),
            )
            _validate_report(headers, f"DE:{feuille_id}", "DE historique")
            feuille_guard = _lifecycle_guard(core, "feuilles_terrain", feuille_id)
            assert feuille_guard["lifecycle_status"] == "Validé technique"
            status, repeated, raw = _upload(
                "/api/import-essais-de/import-sheet-upload", headers, DE_FILE, de_bytes,
                {"sheet_name": "ZZ-BETA-8B", "affaire_reference": MARKER},
            )
            assert status == 200 and repeated["created"]["terrain"] is False, raw[:500]
            _assert_guard_unchanged(feuille_guard, _lifecycle_guard(core, "feuilles_terrain", feuille_id))
            status, _blocked, raw = _http(
                "PUT", f"/api/feuilles-terrain/{feuille_id}", headers=headers,
                body=json.dumps({"payload": {"resume": {"moyenne_compacite_pct": 1}}}).encode(),
                content_type="application/json",
            )
            assert status == 409, raw[:300]
            _assert_guard_unchanged(feuille_guard, _lifecycle_guard(core, "feuilles_terrain", feuille_id))
            status, de_conflict, raw = _upload(
                "/api/import-essais-de/import-sheet-upload", headers, DE_FILE, de_changed,
                {"sheet_name": "ZZ-BETA-8B", "affaire_reference": MARKER},
            )
            assert status == 409 and b"Conflit DE" in raw, raw[:400]
            _assert_guard_unchanged(feuille_guard, _lifecycle_guard(core, "feuilles_terrain", feuille_id))
            kept_feuille = json.loads(core.execute(
                "SELECT resultats_json FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()["resultats_json"])
            assert kept_feuille["resume"]["moyenne_compacite_pct"] == 7.77
            assert int(core.execute(
                "SELECT COUNT(*) FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()[0]) == 1

            core.execute(
                """
                INSERT INTO essais (
                    intervention_id, essai_code, type_essai, resultats,
                    resultat_principal, resultat_unite, resultat_label
                ) VALUES (?, 'ZZ', 'Historique', '{}', 9.99, 'HIST', 'historique')
                """,
                (intervention_id,),
            )
            essai_id = int(core.execute("SELECT last_insert_rowid()").fetchone()[0])
            before_read = core.execute(
                "SELECT resultat_principal, resultat_unite, resultat_label, resultats, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            status, essai, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
            assert status == 200, raw[:400]
            status, listed, raw = _http(
                "GET", "/api/essais", headers=headers, query={"intervention_id": intervention_id},
            )
            assert status == 200, raw[:300]
            listed_row = next(item for item in listed if int(item["uid"]) == essai_id)
            after_read = core.execute(
                "SELECT resultat_principal, resultat_unite, resultat_label, resultats, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert float(after_read["resultat_principal"]) == 9.99
            assert after_read["resultat_unite"] == "HIST"
            assert after_read["resultat_label"] == "historique"
            assert after_read["resultats"] == "{}"
            assert after_read["updated_at"] == before_read["updated_at"]
            assert essai["resultat_label"] == "historique"
            assert listed_row["resultat_label"] == "historique"

            status, edited, raw = _http(
                "PATCH", f"/api/essais/{essai_id}", headers=headers,
                body=json.dumps({
                    "essai_code": "WE",
                    "type_essai": "Teneur en eau",
                    "statut": "En cours",
                    "operateur": "ZZ-BETA",
                    "resultats": json.dumps({"w_moyen": 13.25}),
                }).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:500]
            assert edited["resultat_label"] == "w = 13.25 %"
            saved = core.execute(
                "SELECT resultat_label, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            status, reread, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
            assert status == 200 and reread["resultat_label"] == "w = 13.25 %", raw[:300]
            reread_row = core.execute(
                "SELECT resultat_label, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert reread_row["resultat_label"] == saved["resultat_label"]
            assert reread_row["updated_at"] == saved["updated_at"]
            assert affaire["uid"]
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
