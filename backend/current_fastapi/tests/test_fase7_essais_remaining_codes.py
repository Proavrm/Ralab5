"""Códigos de ensaio ainda não exercitados na Fase 7, em PostgreSQL descartável.

Usa só as APIs e os campos já existentes. Não inventa fórmulas.
ralab5_beta não é escrita.
"""
from __future__ import annotations

import json

from app.core.domain_connection import open_domain, use_bound_connection
from app.services.essai_codes_catalog import OPERATION_ESSAI_CODES
from tests.test_postgres_operational import MARKER, SQLITE, _http, _postgres, _restore_sequences, _sequences, _signature
from tests.test_postgres_phase7c import _login_headers, _post

REPORTABLE_GENERIC = {
    "HAP", "AMI", "EXT", "PCG", "ORN", "ITSR", "SCB", "ARR", "GPR",
    "DS", "QS", "EAU", "INF", "EE", "EA",
}

# Folhas terreno com relatório na file de validação, ainda sem cobertura Fase 7.
FEUILLE_CODES = (
    (
        "ADH",
        "Adhérence",
        {
            "values": {"method": "ZZ-BETA", "support": "ZZ-BETA", "criteria_mpa": "1.5"},
            "points": [{"point_code": "P1", "pk": "PK 0", "value_mpa": "1.2", "observations": "ZZ-BETA"}],
        },
    ),
    (
        "ACO",
        "Mesure acoustique",
        {
            "values": {"method": "ZZ-BETA", "criteria_db": "70"},
            "points": [{"point_code": "P1", "pk": "PK 0", "value_db": "68", "observations": "ZZ-BETA"}],
        },
    ),
    (
        "VC",
        "Feuille de visite chantier",
        {"observations": "ZZ-BETA", "site": "ZZ-BETA"},
    ),
)

# Modelos JSX de base / templates terreno sem calculador de servidor.
ESSAI_CODES = (
    ("HAP", "Analyse HAP sur enrobés", {
        "point": "P1", "localisation": "ZZ-BETA", "materiau": "enrobé",
        "prelevement_ref": "ZZ", "laboratoire": "SP", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("AMI", "Diagnostic amiante sur enrobés", {
        "point": "P1", "localisation": "ZZ-BETA", "materiau": "enrobé",
        "prelevement_ref": "ZZ", "laboratoire": "SP", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("EXT", "Extraction, teneur en liant, granulométrie", {
        "echantillon_ref": "ZZ", "liant_percent": "5.1", "granulometrie": "0/14", "observations": "ZZ-BETA",
    }),
    ("PCG", "Presse à compactage giratoire", {
        "formulation": "ZZ-BETA", "energie": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("ORN", "Orniérage", {
        "point": "P1", "profondeur_mm": "4.2", "observations": "ZZ-BETA",
    }),
    ("ITSR", "Sensibilité à l'eau / tenue à l'eau", {
        "echantillon_ref": "ZZ", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("SCB", "Semi-circular bending / ténacité", {
        "echantillon_ref": "ZZ", "temperature_c": "0", "charge_kn": "3.2", "observations": "ZZ-BETA",
    }),
    ("ARR", "Arrachement", {
        "point": "P1", "valeur": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("GPR", "Radar chaussée / GPR", {
        "trace": "T1", "profondeur_m": "0.42", "observations": "ZZ-BETA",
    }),
    ("DS", "Densité sols in situ", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("QS", "Contrôle compactage GTR", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("EAU", "Essai d'eau / infiltration", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("INF", "Infiltration / perméabilité", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("EE", "Étanchéité à l'eau", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("EA", "Étanchéité à l'air", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
    ("GEN", "Essai générique", {
        "point": "P1", "localisation": "ZZ-BETA", "resultat": "ZZ-BETA", "observations": "ZZ-BETA",
    }),
)


def _context(headers):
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
            {"module_code": "echantillons", "is_enabled": True},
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
    return affaire, demande, campaign, intervention


def _contains(stored: object, expected: dict) -> bool:
    if not isinstance(stored, dict):
        return False
    return all(stored.get(key) == value for key, value in expected.items())


def _inbox_uids(headers) -> set[str]:
    status, inbox, raw = _http(
        "GET", "/api/rapports/validation", headers=headers, query={"limit": 500},
    )
    assert status == 200, raw[:300]
    return {str(item.get("uid") or "").upper() for item in inbox}


def test_remaining_executable_codes_round_trip(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    before = _sequences()
    tables = (
        "affaires_rst", "demandes", "campagnes", "interventions",
        "essais", "feuilles_terrain", "series_essais_terrain",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    failures = []
    try:
        with use_bound_connection(core):
            _affaire, _demande, _campaign, intervention = _context(headers)

            from tests.norme_association_fixture import ensure_principal_association

            for code, label, payload in FEUILLE_CODES:
                ensure_principal_association(code)
                status, feuille, raw = _post("/api/feuilles-terrain", headers, {
                    "intervention_id": intervention["uid"],
                    "code_feuille": code,
                    "label": label,
                    "date_feuille": "2099-01-04",
                    "observations": "ZZ-BETA",
                })
                if status != 201:
                    failures.append((code, "create_feuille", status, raw[:300]))
                    continue
                status, saved, raw = _http(
                    "PUT", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers,
                    body=json.dumps({"payload": payload, "operateur": "ZZ-BETA"}).encode(),
                    content_type="application/json",
                )
                if status != 200:
                    failures.append((code, "save_feuille", status, raw[:300]))
                    continue
                status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
                if status != 200:
                    failures.append((code, "get_feuille", status, raw[:300]))
                    continue
                stored = loaded.get("payload") or {}
                if not _contains(stored, payload):
                    failures.append((code, "retrieve_payload", 200, str(stored)[:300]))
                    continue
                report_id = f"{code}:{feuille['uid']}"
                inbox = _inbox_uids(headers)
                if report_id.upper() not in inbox:
                    failures.append((code, "inbox_feuille", 200, str(sorted(inbox))[:300]))
                    continue
                status, validated, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
                    "action": "validate",
                    "status": "Validé technique",
                    "comment": "ZZ-BETA",
                    "user": "ZZ-BETA",
                })
                if status != 200 or not validated.get("persisted"):
                    failures.append((code, "validate_feuille", status, raw[:300]))
                    continue
                status, after, raw = _http("GET", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
                if status != 200 or (after.get("payload") or {}).get("rapport_status") != "Validé technique":
                    failures.append((code, "rapport_status_feuille", status, raw[:300]))
                    continue
                status, preview, raw = _post(f"/api/rapports/validation/{report_id}/preview", headers, {})
                if status != 200 or not preview.get("ok"):
                    failures.append((code, "preview_feuille", status, raw[:300]))

            for code, type_essai, payload in ESSAI_CODES:
                ensure_principal_association(code)
                status, essai, raw = _post("/api/essais", headers, {
                    "intervention_id": intervention["uid"],
                    "essai_code": code,
                    "type_essai": type_essai,
                    "statut": "Programmé",
                    "date_debut": "2099-01-04",
                    "resultats": json.dumps(payload),
                })
                if status != 201:
                    failures.append((code, "create_essai", status, raw[:300]))
                    continue
                status, loaded, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
                if status != 200:
                    failures.append((code, "get_essai", status, raw[:300]))
                    continue
                stored = loaded.get("resultats")
                if isinstance(stored, str):
                    stored = json.loads(stored)
                if not _contains(stored, payload):
                    failures.append((code, "retrieve_resultats", 200, str(stored)[:300]))
                    continue
                status, updated, raw = _http(
                    "PUT", f"/api/essais/{essai['uid']}", headers=headers,
                    body=json.dumps({"statut": "En cours", "operateur": "ZZ-BETA"}).encode(),
                    content_type="application/json",
                )
                if status != 200 or updated.get("statut") != "En cours":
                    failures.append((code, "update_statut", status, raw[:300]))
                    continue
                report_id = f"ESSAI:{essai['uid']}"
                inbox = _inbox_uids(headers)
                in_inbox = report_id.upper() in inbox
                if code in REPORTABLE_GENERIC and not in_inbox:
                    failures.append((code, "inbox_essai", 200, str(sorted(inbox))[:300]))
                    continue
                if code == "GEN" and in_inbox:
                    failures.append((code, "inbox_gen_unexpected", 200, report_id))
                    continue
                status, validated, raw = _post(f"/api/rapports/validation/{report_id}/status", headers, {
                    "action": "validate",
                    "status": "Validé technique",
                    "comment": "ZZ-BETA",
                    "user": "ZZ-BETA",
                })
                if status != 200 or not validated.get("persisted"):
                    failures.append((code, "validate_essai", status, raw[:300]))
                    continue
                status, after, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
                stored_after = after.get("resultats")
                if isinstance(stored_after, str):
                    stored_after = json.loads(stored_after)
                if status != 200 or not isinstance(stored_after, dict) or stored_after.get("rapport_status") != "Validé technique":
                    failures.append((code, "rapport_status_essai", status, raw[:300]))
                    continue
                status, preview, raw = _post(f"/api/rapports/validation/{report_id}/preview", headers, {})
                if status != 200 or not preview.get("ok"):
                    failures.append((code, "preview_essai", status, raw[:300]))

            for entry in OPERATION_ESSAI_CODES:
                status, essai, raw = _post("/api/essais", headers, {
                    "intervention_id": intervention["uid"],
                    "essai_code": entry["code"],
                    "type_essai": entry["label"],
                    "statut": "Programmé",
                    "resultats": json.dumps({"observations": "ZZ-BETA"}),
                })
                if status != 201:
                    failures.append((entry["code"], "create_operation", status, raw[:300]))
                    continue
                status, loaded, raw = _http("GET", f"/api/essais/{essai['uid']}", headers=headers)
                if status != 200:
                    failures.append((entry["code"], "get_operation", status, raw[:300]))
    finally:
        core.close()
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
    _restore_sequences(before)
    assert failures == [], failures


def test_operations_are_not_lab_essai_types():
    assert {entry["code"] for entry in OPERATION_ESSAI_CODES} == {"PREP", "PREL"}
