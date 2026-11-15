"""Sélection matériel par laboratoire d'essai — resolver, candidats, API, politique A."""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.database import connect_db
from app.models.qualite import EquipmentCreateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.equipment_trial_selection import list_candidates
from app.services.essai_labo_context import (
    EquipmentLabMismatch,
    assert_trial_equipment_lab,
    collect_equipment_ids,
    resolve_essai_labo_code,
)


def _equipment(**kwargs):
    kwargs.setdefault("label", kwargs.get("code", "EQ"))
    return EquipmentRepository().create(EquipmentCreateSchema(**kwargs))


def _seed_context(conn, *, demande_labo="SP", ech_labo=None, int_labo=None, suffix="A"):
    conn.execute(
        """
        INSERT INTO affaires_rst (reference, client, chantier, date_ouverture)
        VALUES (?, 'Client', 'Chantier', '2026-01-01')
        """,
        (f"2026-RA-LABO-{suffix}",),
    )
    affaire_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.execute(
        """
        INSERT INTO demandes (reference, annee, labo_code, numero, affaire_rst_id, date_reception)
        VALUES (?, 2026, ?, 1, ?, '2026-01-01')
        """,
        (f"2026-{demande_labo}-D{suffix}", demande_labo, affaire_id),
    )
    demande_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.execute(
        """
        INSERT INTO echantillons (reference, annee, labo_code, numero, demande_id, designation)
        VALUES (?, 2026, ?, 1, ?, 'échantillon')
        """,
        (f"2026-{demande_labo}-E{suffix}", ech_labo if ech_labo is not None else demande_labo, demande_id),
    )
    echantillon_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.execute(
        """
        INSERT INTO interventions (
            reference, annee, labo_code, numero, demande_id, type_intervention, date_intervention
        ) VALUES (?, 2026, ?, 1, ?, 'Sondage', '2026-01-02')
        """,
        (f"2026-{demande_labo}-I{suffix}", int_labo if int_labo is not None else demande_labo, demande_id),
    )
    intervention_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.execute(
        "INSERT INTO demande_enabled_modules (demande_id, module_code, is_enabled) VALUES (?, 'essais_laboratoire', 1)",
        (demande_id,),
    )
    conn.execute(
        "INSERT INTO demande_enabled_modules (demande_id, module_code, is_enabled) VALUES (?, 'interventions', 1)",
        (demande_id,),
    )
    conn.execute(
        """
        INSERT INTO essais (echantillon_id, essai_code, type_essai, statut, resultats)
        VALUES (?, 'GR', 'Granulométrie', 'Programmé', '{}')
        """,
        (echantillon_id,),
    )
    lab_essai_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.execute(
        """
        INSERT INTO essais (intervention_id, essai_code, type_essai, statut, resultats)
        VALUES (?, 'DE', 'Densité', 'Programmé', '{}')
        """,
        (intervention_id,),
    )
    terrain_essai_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.commit()
    return {
        "demande_id": demande_id,
        "echantillon_id": echantillon_id,
        "intervention_id": intervention_id,
        "lab_essai_id": lab_essai_id,
        "terrain_essai_id": terrain_essai_id,
    }


def _client():
    from api.essais import router as essais_router
    from api.qualite import router as qualite_router

    app = FastAPI()
    app.include_router(qualite_router, prefix="/api/qualite")
    app.include_router(essais_router, prefix="/api/essais")
    return TestClient(app)


def test_candidates_keep_same_lab_and_drop_others(db_path):
    same = _equipment(code="RA-BAL", equipment_type="Balance", labo_code="RA", metrology_required=False)
    other = _equipment(code="SP-BAL", equipment_type="Balance", labo_code="SP", metrology_required=False)
    empty = _equipment(code="XX-BAL", equipment_type="Balance", labo_code="", metrology_required=False)
    oven = _equipment(code="RA-ET", equipment_type="Étuve", labo_code="RA", metrology_required=False)
    conn = connect_db()
    try:
        rows = list_candidates(conn, "balance", labo_code="RA")
    finally:
        conn.close()
    codes = {row["code"] for row in rows}
    assert same.code in codes
    assert other.code not in codes
    assert empty.code not in codes
    assert oven.code not in codes
    assert all(row["labo_code"] == "RA" for row in rows)
    assert all(row["snapshot"]["labo_code"] == "RA" for row in rows)


def test_empty_labo_on_equipment_is_excluded(db_path):
    _equipment(code="NO-LAB", equipment_type="Balance", labo_code="", metrology_required=False)
    conn = connect_db()
    try:
        rows = list_candidates(conn, "balance", labo_code="SP")
    finally:
        conn.close()
    assert rows == []


def test_list_candidates_requires_labo(db_path):
    conn = connect_db()
    try:
        with pytest.raises(ValueError, match="Laboratoire"):
            list_candidates(conn, "balance")
    finally:
        conn.close()


def test_resolver_lab_essai_uses_echantillon_then_demande(db_path):
    conn = connect_db()
    try:
        ctx = _seed_context(conn, demande_labo="SP", ech_labo="RA", suffix="ECH")
        assert resolve_essai_labo_code(conn, echantillon_id=ctx["echantillon_id"]) == "RA"
        conn.execute("UPDATE echantillons SET labo_code='' WHERE id=?", (ctx["echantillon_id"],))
        conn.commit()
        assert resolve_essai_labo_code(conn, echantillon_id=ctx["echantillon_id"]) == "SP"
        assert resolve_essai_labo_code(conn, essai_uid=ctx["lab_essai_id"]) == "SP"
    finally:
        conn.close()


def test_resolver_terrain_uses_intervention_then_demande(db_path):
    conn = connect_db()
    try:
        ctx = _seed_context(conn, demande_labo="SP", int_labo="RA", suffix="INT")
        assert resolve_essai_labo_code(conn, intervention_id=ctx["intervention_id"]) == "RA"
        conn.execute("UPDATE interventions SET labo_code='' WHERE id=?", (ctx["intervention_id"],))
        conn.commit()
        assert resolve_essai_labo_code(conn, intervention_id=ctx["intervention_id"]) == "SP"
        assert resolve_essai_labo_code(conn, essai_uid=ctx["terrain_essai_id"]) == "SP"
        assert resolve_essai_labo_code(conn, demande_id=ctx["demande_id"]) == "SP"
    finally:
        conn.close()


def test_candidates_endpoint_resolves_context_not_client_labo(db_path):
    _equipment(code="RA-BAL", equipment_type="Balance", labo_code="RA", metrology_required=False)
    _equipment(code="SP-BAL", equipment_type="Balance", labo_code="SP", metrology_required=False)
    conn = connect_db()
    try:
        ctx = _seed_context(conn, demande_labo="RA", suffix="API")
    finally:
        conn.close()
    client = _client()
    missing = client.get("/api/qualite/equipment-candidates", params={"role": "balance"})
    assert missing.status_code == 400
    assert "Contexte" in missing.json()["detail"]
    ignored = client.get(
        "/api/qualite/equipment-candidates",
        params={"role": "balance", "echantillon_id": ctx["echantillon_id"], "labo_code": "SP"},
    )
    assert ignored.status_code == 200
    codes = {row["code"] for row in ignored.json()}
    assert "RA-BAL" in codes
    assert "SP-BAL" not in codes


def test_new_foreign_equipment_is_refused_historical_kept(db_path):
    local = _equipment(code="RA-BAL", equipment_type="Balance", labo_code="RA", metrology_required=False)
    foreign = _equipment(code="SP-BAL", equipment_type="Balance", labo_code="SP", metrology_required=False)
    conn = connect_db()
    try:
        ctx = _seed_context(conn, demande_labo="RA", suffix="POL")
        previous = {"equipment_snapshot": {"equipment_id": foreign.uid, "code": "SP-BAL"}}
        assert_trial_equipment_lab(
            conn,
            previous,
            previous_payload=previous,
            echantillon_id=ctx["echantillon_id"],
        )
        with pytest.raises(EquipmentLabMismatch):
            assert_trial_equipment_lab(
                conn,
                {"equipment_id": foreign.uid},
                echantillon_id=ctx["echantillon_id"],
            )
        with pytest.raises(EquipmentLabMismatch):
            assert_trial_equipment_lab(
                conn,
                {
                    "equipment_snapshot": {"equipment_id": local.uid},
                    "equipment_snapshots": {"tamis": [{"equipment_id": foreign.uid}]},
                },
                previous_payload={"equipment_snapshot": {"equipment_id": local.uid}},
                echantillon_id=ctx["echantillon_id"],
            )
        assert_trial_equipment_lab(
            conn,
            {
                "comment": "mise à jour texte",
                "equipment_snapshot": {"equipment_id": foreign.uid, "code": "SP-BAL"},
                "balance": {"equipment_id": local.uid},
            },
            previous_payload=previous,
            echantillon_id=ctx["echantillon_id"],
        )
    finally:
        conn.close()
    assert collect_equipment_ids(previous) == {foreign.uid}


def test_create_and_update_essai_api_enforces_lab(db_path):
    local = _equipment(code="RA-BAL", equipment_type="Balance", labo_code="RA", metrology_required=False)
    foreign = _equipment(code="SP-BAL", equipment_type="Balance", labo_code="SP", metrology_required=False)
    conn = connect_db()
    try:
        ctx = _seed_context(conn, demande_labo="RA", suffix="PUT")
    finally:
        conn.close()
    client = _client()
    refused = client.post(
        "/api/essais",
        json={
            "echantillon_id": ctx["echantillon_id"],
            "essai_code": "WE",
            "type_essai": "Teneur en eau",
            "resultats": json.dumps({"equipment_id": foreign.uid}),
        },
    )
    assert refused.status_code == 400, refused.text
    created = client.post(
        "/api/essais",
        json={
            "echantillon_id": ctx["echantillon_id"],
            "essai_code": "WE",
            "type_essai": "Teneur en eau",
            "resultats": json.dumps({"equipment_id": local.uid, "note": "ok"}),
        },
    )
    assert created.status_code == 201, created.text
    uid = created.json()["uid"]
    kept = client.put(
        f"/api/essais/{uid}",
        json={"resultats": json.dumps({"equipment_id": local.uid, "note": "commentaire"}), "operateur": "Marco"},
    )
    assert kept.status_code == 200, kept.text
    blocked = client.put(
        f"/api/essais/{uid}",
        json={"resultats": json.dumps({"equipment_id": foreign.uid})},
    )
    assert blocked.status_code == 400, blocked.text
