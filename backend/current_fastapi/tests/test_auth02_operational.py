"""AUTH02 : droits opérationnels et périmètres sur base isolée."""
from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
RST_EMAIL = "auth02.rst@nge.fr"
CHEF_EMAIL = "auth02.chef@nge.fr"


def _url() -> str:
    return os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)


def _pg(sql: str, params=()):
    with psycopg.connect(_url()) as connection:
        cursor = connection.execute(sql, params)
        rows = cursor.fetchall() if cursor.description else []
        connection.commit()
        return rows


@pytest.fixture
def client(monkeypatch):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch, auth=True)
    from api_main import app

    return TestClient(app)


def _login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"identifier": email})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _ensure_labs() -> None:
    for code, nom, region in (
        ("SP", "Saint-Priest", "ARS"),
        ("PDC", "Pont-du-Chateau", "ARS"),
        ("LC", "LC", "SVV"),
        ("SEG", "SEG", "SVV"),
    ):
        _pg(
            """
            INSERT INTO core.laboratoires (code, nom, region, actif)
            VALUES (%s, %s, %s, 1)
            ON CONFLICT (code) DO NOTHING
            """,
            (code, nom, region),
        )


def _ensure_user(email: str, post: str, service: str, role: str = "labo") -> None:
    _pg(
        """
        INSERT INTO security.users (
            email, display_name, role_code, service_code, is_active, employment_level_code
        )
        VALUES (%s, %s, %s, %s, 1, %s)
        ON CONFLICT (email) DO UPDATE SET
            employment_level_code = EXCLUDED.employment_level_code,
            service_code = EXCLUDED.service_code,
            is_active = 1
        """,
        (email, email, role, service, post),
    )


def _grantor_email() -> str:
    email = "auth02.admin@nge.fr"
    _ensure_user(email, "referent_scientifique_technique", "ARS", "admin")
    _pg(
        """
        INSERT INTO security.superadministrators (user_email, granted_by)
        VALUES (%s, 'test_auth02')
        ON CONFLICT (user_email) DO NOTHING
        """,
        (email,),
    )
    return email


def _seed_sp_case() -> tuple[int, int]:
    _ensure_labs()
    existing = _pg("SELECT id FROM core.affaires_rst WHERE reference = '2099-RA-AUTH02'")
    if existing:
        affaire = existing[0][0]
    else:
        affaire = _pg(
            """
            INSERT INTO core.affaires_rst (reference, annee, region, numero, client, chantier, date_ouverture, responsable)
            VALUES ('2099-RA-AUTH02', 2099, 'RA', 9002, 'AUTH02', 'AUTH02', '2099-01-01', 'AUTH02')
            RETURNING id
            """
        )[0][0]
    existing_demande = _pg("SELECT id FROM core.demandes WHERE reference = '2099-SP-D0068'")
    if existing_demande:
        demande = existing_demande[0][0]
    else:
        demande = _pg(
            """
            INSERT INTO core.demandes (
                reference, annee, labo_code, numero, affaire_rst_id, date_reception, statut
            )
            VALUES ('2099-SP-D0068', 2099, 'SP', 68, %s, '2099-01-02', 'À qualifier')
            RETURNING id
            """,
            (affaire,),
        )[0][0]
    _pg(
        """
        INSERT INTO core.demande_enabled_modules (demande_id, module_code, is_enabled)
        VALUES (%s, 'essais_terrain', 1), (%s, 'interventions', 1)
        ON CONFLICT (demande_id, module_code) DO NOTHING
        """,
        (demande, demande),
    )
    existing_intervention = _pg("SELECT id FROM core.interventions WHERE reference = '2099-SP-INT0027'")
    if existing_intervention:
        intervention = existing_intervention[0][0]
    else:
        intervention = _pg(
            """
            INSERT INTO core.interventions (
                reference, annee, labo_code, numero, demande_id, type_intervention,
                sujet, date_debut_prevue, statut
            )
            VALUES ('2099-SP-INT0027', 2099, 'SP', 27, %s, 'Visite de contrôle', 'AUTH02', '2099-01-03', 'Planifiée')
            RETURNING id
            """,
            (demande,),
        )[0][0]
    return int(demande), int(intervention)


def test_rst_cannot_create_sheet_without_configured_right(client):
    _ensure_user(RST_EMAIL, "referent_scientifique_technique", "ARS", "admin")
    _demande_id, intervention_id = _seed_sp_case()
    headers = _login(client, RST_EMAIL)
    response = client.post(
        "/api/feuilles-terrain",
        headers=headers,
        json={"intervention_id": intervention_id, "code_feuille": "PMT", "label": "AUTH02"},
    )
    assert response.status_code == 403, response.text


def test_rst_creates_pmt_sheet_when_admin_grants_right_and_sp_perimeter(client):
    _ensure_user(RST_EMAIL, "referent_scientifique_technique", "ARS", "admin")
    _demande_id, intervention_id = _seed_sp_case()
    grantor = _grantor_email()
    _ensure_user(grantor, "referent_scientifique_technique", "ARS", "admin")
    admin_headers = _login(client, grantor)
    update = client.put(
        f"/api/admin/users/{RST_EMAIL}/authorizations",
        headers=admin_headers,
        json={
            "grants": [
                {"module_code": "laboratoire", "action_code": "view", "allowed": True},
                {"module_code": "laboratoire", "action_code": "sheet_create", "allowed": True},
            ],
            "lab_scope_code": "selected_labs",
            "lab_codes": ["SP"],
        },
    )
    assert update.status_code == 200, update.text
    headers = _login(client, RST_EMAIL)
    response = client.post(
        "/api/feuilles-terrain",
        headers=headers,
        json={"intervention_id": intervention_id, "code_feuille": "PMT", "label": "AUTH02"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    reference = payload.get("reference") or ""
    assert "-SP-" in reference
    stored = _pg(
        "SELECT labo_code FROM core.feuilles_terrain f JOIN core.interventions i ON i.id = f.intervention_id WHERE f.id = %s",
        (payload.get("uid") or payload.get("id"),),
    )
    assert stored
    assert stored[0][0] == "SP"


def test_rst_sheet_create_refused_when_lab_outside_perimeter(client):
    _ensure_user(RST_EMAIL, "referent_scientifique_technique", "ARS", "admin")
    _demande_id, intervention_id = _seed_sp_case()
    grantor = _grantor_email()
    admin_headers = _login(client, grantor)
    update = client.put(
        f"/api/admin/users/{RST_EMAIL}/authorizations",
        headers=admin_headers,
        json={
            "grants": [
                {"module_code": "laboratoire", "action_code": "view", "allowed": True},
                {"module_code": "laboratoire", "action_code": "sheet_create", "allowed": True},
            ],
            "lab_scope_code": "selected_labs",
            "lab_codes": ["PDC"],
        },
    )
    assert update.status_code == 200, update.text
    headers = _login(client, RST_EMAIL)
    response = client.post(
        "/api/feuilles-terrain",
        headers=headers,
        json={"intervention_id": intervention_id, "code_feuille": "PMT", "label": "AUTH02"},
    )
    assert response.status_code == 403, response.text


def test_rstars_intervention_uses_authorized_lab_not_rstars(client):
    _ensure_labs()
    _ensure_user(RST_EMAIL, "referent_scientifique_technique", "ARS", "admin")
    affaire = _pg(
        """
        INSERT INTO core.affaires_rst (reference, annee, region, numero, client, chantier, date_ouverture, responsable)
        VALUES ('2099-RA-RSTARS', 2099, 'RA', 9003, 'AUTH02', 'AUTH02', '2099-01-01', 'AUTH02')
        RETURNING id
        """
    )[0][0]
    demande = _pg(
        """
        INSERT INTO core.demandes (
            reference, annee, labo_code, numero, affaire_rst_id, date_reception, statut
        )
        VALUES ('2099-RSTARS-D0001', 2099, 'RSTARS', 1, %s, '2099-01-02', 'À qualifier')
        RETURNING id
        """,
        (affaire,),
    )[0][0]
    grantor = _grantor_email()
    admin_headers = _login(client, grantor)
    update = client.put(
        f"/api/admin/users/{RST_EMAIL}/authorizations",
        headers=admin_headers,
        json={
            "grants": [
                {"module_code": "laboratoire", "action_code": "view", "allowed": True},
                {"module_code": "laboratoire", "action_code": "intervention_create", "allowed": True},
            ],
            "lab_scope_code": "selected_labs",
            "lab_codes": ["SP"],
        },
    )
    assert update.status_code == 200, update.text
    headers = _login(client, RST_EMAIL)
    refused = client.post(
        "/api/interventions",
        headers=headers,
        json={
            "demande_id": demande,
            "sujet": "AUTH02",
            "date_intervention": "2099-01-04",
            "statut": "Planifiée",
            "type_intervention": "Visite de contrôle",
            "labo_code": "RSTARS",
        },
    )
    assert refused.status_code in {403, 422}, refused.text
    created = client.post(
        "/api/interventions",
        headers=headers,
        json={
            "demande_id": demande,
            "sujet": "AUTH02",
            "date_intervention": "2099-01-04",
            "statut": "Planifiée",
            "type_intervention": "Visite de contrôle",
            "labo_code": "SP",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json().get("labo_code") == "SP"
    assert "RSTARS" not in str(created.json().get("reference") or "")


def test_validate_alone_does_not_open_sheet_create(client):
    _ensure_user(RST_EMAIL, "referent_scientifique_technique", "ARS", "admin")
    _demande_id, intervention_id = _seed_sp_case()
    headers = _login(client, RST_EMAIL)
    response = client.post(
        "/api/feuilles-terrain",
        headers=headers,
        json={"intervention_id": intervention_id, "code_feuille": "PMT"},
    )
    assert response.status_code == 403
