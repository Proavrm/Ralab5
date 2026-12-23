"""A abertura, a sincronização e a importação SC não substituem um resultado histórico."""
from __future__ import annotations

import json

from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import MARKER, SQLITE, _http, _postgres, _restore_sequences, _sequences, _signature
from tests.test_postgres_phase7c import _login_headers, _post
from tests.test_postgres_phase8b import (
    _assert_guard_unchanged,
    _lifecycle_guard,
    _purge_phase8b,
    _upload,
    _validate_report,
    _xlsx,
)

SC_FILE = "zz-beta-8d-sc.xlsx"


def _sc_sheet(sheet, vide: float) -> None:
    sheet.title = "SC1"
    sheet["L5"] = MARKER
    sheet["H15"] = "2099-01-04"
    sheet["I25"] = "Couche historique"
    sheet["V25"] = 1.8
    sheet["W25"] = vide
    sheet["X25"] = 96


def test_sync_and_sc_keep_historical_results(monkeypatch):
    _postgres(monkeypatch)
    original = _xlsx(lambda sheet: _sc_sheet(sheet, 7.77))
    changed = _xlsx(lambda sheet: _sc_sheet(sheet, 1.11))
    before = _sequences()
    tables = (
        "feuilles_terrain", "series_essais_terrain", "points_terrain", "essais",
        "interventions", "demandes", "campagnes", "affaires_rst", "demande_enabled_modules",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    from tests.norme_association_fixture import ensure_principal_association

    ensure_principal_association("WE")
    ensure_principal_association("SC")
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire["uid"], "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03", "labo_code": "ZZ",
            })
            assert status == 201, raw[:300]
            demande_id = demande["uid"]
            status, _modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [
                    {"module_code": "interventions", "is_enabled": True},
                    {"module_code": "essais_terrain", "is_enabled": True},
                ]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:300]
            status, campaign, raw = _post("/api/intervention-campaigns", headers, {
                "demande_id": demande_id, "label": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
            })
            assert status == 201, raw[:300]
            status, intervention, raw = _post("/api/interventions", headers, {
                "demande_id": demande_id, "campagne_id": campaign["uid"], "sujet": "ZZ-BETA",
                "date_intervention": "2099-01-04", "statut": "Planifiée", "type_intervention": "Visite de contrôle",
                "labo_code": "SP",
            })
            assert status == 201, raw[:400]
            core.execute(
                "UPDATE interventions SET observations = ? WHERE id = ?",
                (json.dumps({
                    "essai_code": "WE",
                    "essai_label": "Teneur en eau",
                    "payload": {"w_moyen": 1.5},
                }), intervention["uid"]),
            )
            status, created, raw = _post("/api/essais", headers, {
                "intervention_id": intervention["uid"],
                "essai_code": "WE",
                "type_essai": "Teneur en eau",
                "statut": "Programmé",
                "date_debut": "2099-01-04",
                "resultats": json.dumps({"w_moyen": 1.5}),
            })
            assert status == 201, raw[:500]
            essai_id = int(created["uid"])
            status, synced, raw = _http(
                "POST", f"/api/essais/interventions/{intervention['uid']}/sync", headers=headers,
            )
            assert status == 200 and len(synced) == 1, raw[:500]
            assert int(synced[0]["uid"]) == essai_id
            core.execute(
                """
                UPDATE essais
                SET resultat_principal = 7.77, resultat_unite = 'HIST', resultat_label = 'historique',
                    updated_at = '2099-08-08 08:08:08'
                WHERE id = ?
                """,
                (essai_id,),
            )
            status, repeated, raw = _http(
                "POST", f"/api/essais/interventions/{intervention['uid']}/sync", headers=headers,
            )
            assert status == 200, raw[:400]
            kept = core.execute(
                "SELECT resultat_principal, resultat_label, resultats, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert float(kept["resultat_principal"]) == 7.77
            assert kept["resultat_label"] == "historique"
            assert kept["updated_at"] == "2099-08-08 08:08:08"
            status, consulted, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
            assert status == 200 and consulted["resultat_label"] == "historique", raw[:300]

            _validate_report(headers, f"ESSAI:{essai_id}", "WE historique")
            essai_guard = _lifecycle_guard(core, "essais", essai_id)
            assert essai_guard["lifecycle_status"] == "Validé technique"
            assert essai_guard["current_immutable_revision_id"]
            core.execute(
                "UPDATE interventions SET observations = ? WHERE id = ?",
                (json.dumps({
                    "essai_code": "WE",
                    "essai_label": "Teneur en eau",
                    "payload": {"w_moyen": 9},
                }), intervention["uid"]),
            )
            status, _blocked_sync, raw = _http(
                "POST", f"/api/essais/interventions/{intervention['uid']}/sync", headers=headers,
            )
            assert status == 200, raw[:400]
            protected = core.execute(
                "SELECT resultat_principal, resultat_label, updated_at FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert float(protected["resultat_principal"]) == 7.77
            assert protected["resultat_label"] == "historique"
            _assert_guard_unchanged(essai_guard, _lifecycle_guard(core, "essais", essai_id))
            status, _refused, raw = _http(
                "PATCH", f"/api/essais/{essai_id}", headers=headers,
                body=json.dumps({"resultats": json.dumps({"w_moyen": 3})}).encode(),
                content_type="application/json",
            )
            assert status == 409, raw[:300]
            _assert_guard_unchanged(essai_guard, _lifecycle_guard(core, "essais", essai_id))

            status, decision, raw = _http(
                "POST", f"/api/rapports/validation/ESSAI:{essai_id}/status", headers=headers,
                body=json.dumps({
                    "status": "Brouillon",
                    "action": "revision_requested",
                    "user": "ZZ-BETA",
                    "comment": "correction autorisée",
                    "correction_reasons": ["error_after_validation"],
                }).encode(),
                content_type="application/json",
            )
            assert status == 200 and decision["persisted"] is True, raw[:400]
            reopened = json.loads(core.execute("SELECT resultats FROM essais WHERE id = ?", (essai_id,)).fetchone()["resultats"])
            assert reopened["rapport_status"] == "Brouillon"
            assert int(core.execute("SELECT working_revision FROM essais WHERE id = ?", (essai_id,)).fetchone()["working_revision"]) == 2
            assert float(core.execute("SELECT resultat_principal FROM essais WHERE id = ?", (essai_id,)).fetchone()["resultat_principal"]) == 7.77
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
            assert status == 200 and edited["resultat_label"] == "w = 13.25 %", raw[:400]

            status, imported, raw = _upload(
                "/api/import-sc/materialize", headers, SC_FILE, original,
                {"affaire_rst_id": affaire["uid"], "affaire_reference": MARKER},
            )
            assert status == 200, raw[:800]
            feuille_id = int(imported["results"][0]["feuille_id"])
            stored_sc = core.execute(
                "SELECT resultats_json, updated_at FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()
            assert "7.77" in stored_sc["resultats_json"]
            status, preview, raw = _upload(
                "/api/import-sc/preview", headers, SC_FILE, original,
                {"affaire_rst_id": affaire["uid"], "affaire_reference": MARKER},
            )
            assert status == 200 and preview["already_imported_count"] >= 1, raw[:500]
            before_count = core.execute("SELECT COUNT(*) FROM feuilles_terrain WHERE code_feuille = 'SC'").fetchone()[0]
            status, repeated_sc, raw = _upload(
                "/api/import-sc/materialize", headers, SC_FILE, original,
                {"affaire_rst_id": affaire["uid"], "affaire_reference": MARKER},
            )
            assert status == 200 and repeated_sc["action"] == "unchanged", raw[:500]
            assert core.execute("SELECT COUNT(*) FROM feuilles_terrain WHERE code_feuille = 'SC'").fetchone()[0] == before_count
            _validate_report(headers, f"SC:{feuille_id}", "SC historique")
            sc_guard = _lifecycle_guard(core, "feuilles_terrain", feuille_id)
            assert sc_guard["lifecycle_status"] == "Validé technique"
            status, _conflict, raw = _upload(
                "/api/import-sc/materialize", headers, SC_FILE, changed,
                {"affaire_rst_id": affaire["uid"], "affaire_reference": MARKER},
            )
            assert status == 409 and b"Conflit SC" in raw, raw[:400]
            kept_sc = core.execute(
                "SELECT resultats_json, updated_at FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()
            assert "7.77" in kept_sc["resultats_json"]
            _assert_guard_unchanged(sc_guard, _lifecycle_guard(core, "feuilles_terrain", feuille_id))
            assert core.execute("SELECT COUNT(*) FROM feuilles_terrain WHERE code_feuille = 'SC'").fetchone()[0] == before_count
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
