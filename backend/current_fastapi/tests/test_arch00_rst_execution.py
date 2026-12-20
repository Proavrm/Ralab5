"""Le RST crée la demande ; le laboratoire crée l'exécution."""
from __future__ import annotations

import json

from tests.test_postgres_operational import _http, _pg, _postgres
from tests.test_postgres_phase7c import _login_headers, _post


def _rst_headers():
    email = _pg(
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'referent_scientifique_technique'
        ORDER BY email LIMIT 1
        """
    )[0]
    status, login, raw = _http(
        "POST",
        "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw
    return {"authorization": f"Bearer {login['token']}"}


def test_rst_creates_demande_and_lab_creates_execution(monkeypatch):
    _postgres(monkeypatch)
    rst = _rst_headers()
    lab = _login_headers()
    affaire_id = _pg("SELECT id FROM core.affaires_rst ORDER BY id LIMIT 1")[0]

    status, demande, raw = _post("/api/demandes_rst", rst, {
        "affaire_rst_id": affaire_id,
        "labo_code": "SP",
        "demandeur": "ZZ-ARCH00-RST",
        "nature": "ARCH00 règle RST",
    })
    assert status == 201, raw[:400]
    assert str(demande.get("labo_code") or "").startswith("RST"), demande
    assert "-RST" in str(demande.get("reference") or ""), demande

    status, refused, raw = _post("/api/interventions", rst, {
        "demande_id": demande["uid"],
        "type_intervention": "Visite de contrôle",
        "sujet": "ZZ-ARCH00-RST",
        "labo_code": "SP",
        "date_intervention": "2026-12-20",
    })
    assert status == 422, raw[:400]
    assert "laboratoire crée lui-même" in str(refused)

    status, campaign_refused, raw = _post("/api/intervention-campaigns", rst, {
        "demande_id": demande["uid"],
        "label": "ZZ-ARCH00-RST",
        "code": "ZZA0",
        "labo_code": "SP",
    })
    assert status == 422, raw[:400]

    status, intervention, raw = _post("/api/interventions", lab, {
        "demande_id": demande["uid"],
        "type_intervention": "Visite de contrôle",
        "sujet": "ZZ-ARCH00-LAB",
        "labo_code": "PDC",
        "date_intervention": "2026-12-20",
    })
    assert status == 201, raw[:400]
    lab_code = str(intervention.get("labo_code") or "")
    expected_lab = _pg(
        """
        SELECT upper(u.service_code) FROM security.users u
        JOIN core.laboratoires l ON upper(u.service_code) = upper(l.code)
        WHERE u.is_active = 1
          AND u.employment_level_code IN ('chef_section_laboratoire', 'chef_section_laboratoire_principal')
        ORDER BY CASE WHEN upper(u.service_code) = 'SP' THEN 0 ELSE 1 END, u.email
        LIMIT 1
        """
    )[0]
    assert lab_code == expected_lab, intervention
    assert f"-{lab_code}-INT" in str(intervention.get("reference") or ""), intervention

    status, _deleted, raw = _http(
        "DELETE", f"/api/interventions/{intervention['uid']}", headers=lab,
    )
    assert status in {200, 204}, raw[:300]
    status, _deleted, raw = _http(
        "DELETE", f"/api/demandes_rst/{demande['uid']}", headers=rst,
    )
    assert status in {200, 204}, raw[:300]
