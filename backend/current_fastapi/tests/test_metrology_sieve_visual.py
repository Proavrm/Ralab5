"""Contrôle visuel before_use des tamis, sans échéance et sans toucher à l'étalonnage."""
from datetime import date

import pytest

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.qualite import EquipmentCreateSchema, MetrologyCreateSchema, MetrologyPlanCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.equipment_trial_selection import list_candidates
from app.services.equipment_usability import VERDICT_BLOCKED, assess_equipment
from app.services.metrology_sieve_visual import (
    SieveVisualError,
    apply_sieve_visual_plans,
    rollback_sieve_visual_batch,
)
from app.services.metrology_status import SITUATION_RESULT_MISSING, SITUATION_SANS_CONTROLE, list_status

TODAY = date(2026, 10, 10)


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "sieve-visual.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def test_visual_plans_do_not_replace_calibration_and_roll_back(db_path):
    cloth = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 003", label="TAMIS 200 mm", equipment_type="Tamis toile métallique", metrology_required=True,
    ))
    plate = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 024", label="TAMIS 315 mm", equipment_type="Tamis tôle perforée", metrology_required=True,
    ))
    calibration = MetrologyPlanRepository().create(cloth.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage", periodicity_months=12, mode="Externe",
    ))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=cloth.uid,
        control_type="Étalonnage",
        status="Résultat non renseigné",
        performed_on="2025-09-25",
        valid_until="2026-09-25",
        metrology_plan_id=calibration.uid,
        import_batch="historique-etalonnage-test",
    ))
    conn = connect_db(db_path)
    try:
        before_equipment = conn.execute(
            "SELECT id, code, equipment_type, metrology_required FROM qualite_equipment ORDER BY id"
        ).fetchall()
        before_calibration = conn.execute(
            "SELECT id, control_type, mode, periodicity_months FROM qualite_metrology_plan"
        ).fetchall()
        before_operations = conn.execute(
            "SELECT id, status, valid_until, import_batch FROM qualite_metrology"
        ).fetchall()
        before_trials = conn.execute("SELECT COUNT(*) FROM essais").fetchone()[0]
        first = apply_sieve_visual_plans(conn, batch_code="sieve-visual-test")
        second = apply_sieve_visual_plans(conn, batch_code="sieve-visual-test-2")
        visual = conn.execute(
            """SELECT equipment_id, control_type, mode, periodicity_months, frequency_mode, reference_rule_id
               FROM qualite_metrology_plan WHERE frequency_mode = 'before_use' ORDER BY equipment_id"""
        ).fetchall()
        rules = conn.execute(
            """SELECT equipment_type, control_type, mode, frequency_mode, periodicity_months,
                      metrology_reference, validation_note
               FROM qualite_metrology_reference ORDER BY equipment_type"""
        ).fetchall()
        rows = [row for row in list_status(conn, today=TODAY, include_inactive=True) if row["equipment_id"] == cloth.uid]
        use = assess_equipment(conn, cloth.uid)
        candidates = list_candidates(conn, "tamis_granulometrie", TODAY)
        rolled = rollback_sieve_visual_batch(conn, "sieve-visual-test")
        again = rollback_sieve_visual_batch(conn, "sieve-visual-test")
        after_equipment = conn.execute(
            "SELECT id, code, equipment_type, metrology_required FROM qualite_equipment ORDER BY id"
        ).fetchall()
        after_calibration = conn.execute(
            "SELECT id, control_type, mode, periodicity_months FROM qualite_metrology_plan"
        ).fetchall()
        after_operations = conn.execute(
            "SELECT id, status, valid_until, import_batch FROM qualite_metrology"
        ).fetchall()
        after_trials = conn.execute("SELECT COUNT(*) FROM essais").fetchone()[0]
        remaining_rules = conn.execute("SELECT COUNT(*) FROM qualite_metrology_reference").fetchone()[0]
    finally:
        conn.close()
    assert first["rules_created"] == 2
    assert first["plans_created"] == 2
    assert second["rules_created"] == 0
    assert second["plans_created"] == 0
    assert second["plans_already"] == 2
    assert [row["periodicity_months"] for row in visual] == [None, None]
    assert {row["mode"] for row in visual} == {"Interne"}
    assert {row["control_type"] for row in visual} == {"Vérification"}
    assert all(row["reference_rule_id"] for row in visual)
    assert {row["equipment_type"] for row in rules} == {"Tamis toile métallique", "Tamis tôle perforée"}
    assert all(row["periodicity_months"] is None for row in rules)
    assert all("Intervalles DST" in row["metrology_reference"] for row in rules)
    assert all("tamis < 4 mm" in row["validation_note"] and "tamis à barre" in row["validation_note"] for row in rules)
    assert all(row["metrology_situation"] != SITUATION_SANS_CONTROLE for row in rows)
    assert any(row["metrology_situation"] == SITUATION_RESULT_MISSING for row in rows)
    assert use["verdict"] == VERDICT_BLOCKED
    assert use["required_before_use_checks"][0]["description"] == "Contrôle visuel du tamis requis avant utilisation"
    by_code = {row["code"]: row for row in candidates}
    assert by_code["RA TA 003"]["selectable"] is False
    assert by_code["RA TA 003"]["snapshot"]["required_before_use_checks"][0]["plan_id"]
    assert rolled["deleted_plans"] == 2
    assert rolled["deleted_rules"] == 2
    assert again["already_rolled_back"] is True
    assert [tuple(row) for row in after_equipment] == [tuple(row) for row in before_equipment]
    assert [tuple(row) for row in after_calibration] == [tuple(row) for row in before_calibration]
    assert [tuple(row) for row in after_operations] == [tuple(row) for row in before_operations]
    assert after_trials == before_trials
    assert remaining_rules == 0


def test_auv_sieve_is_not_planned(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="AUV TA 001", label="TAMIS", equipment_type="Tamis toile métallique",
    ))
    conn = connect_db(db_path)
    try:
        conn.execute("UPDATE qualite_equipment SET labo_code='PDC' WHERE id=?", [equipment.uid])
        conn.commit()
        with pytest.raises(SieveVisualError):
            apply_sieve_visual_plans(conn, batch_code="sieve-visual-auv")
        plans = conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()[0]
        rules = conn.execute("SELECT COUNT(*) FROM qualite_metrology_reference").fetchone()[0]
    finally:
        conn.close()
    assert plans == 0
    assert rules == 0
