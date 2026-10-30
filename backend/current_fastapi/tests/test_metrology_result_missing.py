"""Phase 5.2.3 — résultat non renseigné, sans import historique."""
from datetime import date

import pytest
from pydantic import ValidationError

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.qualite import EquipmentCreateSchema, MetrologyCreateSchema, MetrologyPlanCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.equipment_usability import VERDICT_BLOCKED, assess_equipment
from app.services.metrology_plan_mode import mode_vote, same_type
from app.services.metrology_status import (
    SITUATION_CONFORME,
    SITUATION_RESULT_MISSING,
    SITUATION_SANS_CONTROLE,
    count_situation,
    current_alerts,
    list_status,
)

TODAY = date(2026, 10, 9)


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "result-missing.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def test_unknown_operation_status_is_rejected():
    with pytest.raises(ValidationError):
        MetrologyCreateSchema(equipment_id=1, status="Conforme")


def test_future_due_does_not_make_a_missing_result_conforme(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 024",
        label="TAMIS 200 mm",
        equipment_type="Tamis tôle perforée",
        metrology_required=True,
    ))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=24,
        mode="Interne",
    ))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        status="Résultat non renseigné",
        performed_on="2025-09-25",
        valid_until="2027-09-25",
        metrology_plan_id=plan.uid,
    ))
    conn = connect_db(db_path)
    try:
        rows = [row for row in list_status(conn, today=TODAY) if row["equipment_id"] == equipment.uid]
        alerts = current_alerts(conn, days=60, today=TODAY)
        missing = count_situation(conn, SITUATION_RESULT_MISSING, today=TODAY)
        use = assess_equipment(conn, equipment.uid)
    finally:
        conn.close()
    assert len(rows) == 1
    assert rows[0]["metrology_situation"] == SITUATION_RESULT_MISSING
    assert rows[0]["metrology_situation"] != SITUATION_CONFORME
    assert rows[0]["last_valid_until"] == "2027-09-25"
    assert rows[0]["days_until_due"] > 90
    assert alerts == []
    assert missing == 1
    assert use["verdict"] == VERDICT_BLOCKED
    assert use["metrology_situation"] == SITUATION_RESULT_MISSING
    assert use["blocking_reasons"] == [
        "Étalonnage réalisé le 25/09/2025 - résultat de conformité non renseigné"
    ]


def test_later_valid_operation_replaces_the_missing_result(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 003",
        label="TAMIS 315 mm",
        equipment_type="Tamis toile métallique",
        metrology_required=True,
    ))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
        mode="Externe",
    ))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        status="Résultat non renseigné",
        performed_on="2025-09-25",
        valid_until="2026-09-25",
        metrology_plan_id=plan.uid,
        notes="Opération historique importée - certificat non disponible",
    ))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        status="Valide",
        performed_on="2026-10-01",
        valid_until="2027-10-01",
        metrology_plan_id=plan.uid,
    ))
    conn = connect_db(db_path)
    try:
        rows = [row for row in list_status(conn, today=TODAY) if row["equipment_id"] == equipment.uid]
        history = MetrologyRepository().for_equipment(equipment.uid)
    finally:
        conn.close()
    assert rows[0]["metrology_situation"] == SITUATION_CONFORME
    assert rows[0]["last_operation_status"] == "Valide"
    assert history[1].status == "Résultat non renseigné"
    assert history[1].notes == "Opération historique importée - certificat non disponible"
    assert history[1].valid_until == "2026-09-25"


def test_source_due_is_kept_and_trace_fields_roundtrip(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TN 004",
        label="TAMIS 200 mm",
        equipment_type="Tamis tôle perforée",
    ))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=24,
    ))
    created = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        status="Résultat non renseigné",
        performed_on="2025-09-25",
        valid_until="2027-09-25",
        metrology_plan_id=plan.uid,
        source_periodicity_months=24,
        source_file="suivi_materiel_laboratoire-1.xlsx",
        source_sheet="Étalonnage",
        import_batch="historique-non-importe",
        notes="Opération historique importée - certificat non disponible",
    ))
    assert created.valid_until == "2027-09-25"
    assert created.due_date_overridden is True
    assert created.source_periodicity_months == 24
    assert created.source_sheet == "Étalonnage"
    assert created.import_batch == "historique-non-importe"
    assert MetrologyRepository().for_equipment(equipment.uid)[0].status == "Résultat non renseigné"


def test_before_use_does_not_create_a_global_sans_controle(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 100",
        label="TAMIS 200 mm",
        equipment_type="Tamis tôle perforée",
        metrology_required=True,
    ))
    visual = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification",
    ))
    conn = connect_db(db_path)
    try:
        conn.execute(
            """UPDATE qualite_metrology_plan
               SET frequency_mode=?, frequency_text=?, usage_instructions=?
               WHERE id=?""",
            ["before_use", "Contrôle visuel avant chaque utilisation", "Ne pas appuyer le matériau", visual.uid],
        )
        conn.commit()
        rows = [row for row in list_status(conn, today=TODAY, include_inactive=True) if row["equipment_id"] == equipment.uid]
        use = assess_equipment(conn, equipment.uid)
    finally:
        conn.close()
    assert all(row["metrology_situation"] != SITUATION_SANS_CONTROLE for row in rows)
    assert use["verdict"] == "Utilisable"
    assert use["required_before_use_checks"] == [{
        "plan_id": visual.uid,
        "reference_rule_id": None,
        "rule": "Contrôle visuel avant chaque utilisation",
        "control_type": "Vérification",
        "description": "Contrôle visuel du tamis requis avant utilisation",
        "method": "Ne pas appuyer le matériau",
    }]


def test_plan_batch_rollback_restores_mode_and_periodicity(db_path):
    from app.services.metrology_plan_mode import rollback_plan_batch

    cloth = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 001", label="TAMIS", equipment_type="Tamis toile métallique",
    ))
    plate = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 024", label="TAMIS", equipment_type="Tamis tôle perforée",
    ))
    balance = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA BA 003", label="Balance", equipment_type="Balance",
    ))
    untouched = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA CO 001", label="Comparateur", equipment_type="Comparateur",
    ))
    cloth_plan = MetrologyPlanRepository().create(cloth.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage", periodicity_months=12, mode="Externe",
    ))
    plate_plan = MetrologyPlanRepository().create(plate.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage", periodicity_months=24, mode="Interne",
    ))
    balance_plan = MetrologyPlanRepository().create(balance.uid, MetrologyPlanCreateSchema(
        control_type="Vérification", periodicity_months=1, mode="Interne",
    ))
    kept = MetrologyPlanRepository().create(untouched.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage", periodicity_months=12,
    ))
    conn = connect_db(db_path)
    try:
        conn.executemany(
            """INSERT INTO qualite_equipment_reprise_log
               (equipment_id, field_name, old_value, new_value, decision, batch_id, applied_on)
               VALUES (?,?,?,?,?,?,?)""",
            [
                (cloth.uid, "mode", "", "Externe", "mode_certain", "phase-test", "2026-10-09T19:00:00"),
                (plate.uid, "mode", "", "Interne", "mode_certain", "phase-test", "2026-10-09T19:00:00"),
                (plate.uid, "periodicity_months", "12", "24", "periodicity_source", "phase-test", "2026-10-09T19:00:00"),
                (balance.uid, "mode", "", "Interne", "mode_certain", "phase-test", "2026-10-09T19:00:00"),
            ],
        )
        conn.commit()
        first = rollback_plan_batch(conn, "phase-test", rolled_on="2026-10-09T20:00:00")
        second = rollback_plan_batch(conn, "phase-test")
        cloth_row = conn.execute("SELECT mode, periodicity_months, control_type FROM qualite_metrology_plan WHERE id=?", [cloth_plan.uid]).fetchone()
        plate_row = conn.execute("SELECT mode, periodicity_months, control_type FROM qualite_metrology_plan WHERE id=?", [plate_plan.uid]).fetchone()
        balance_row = conn.execute("SELECT mode, periodicity_months, control_type FROM qualite_metrology_plan WHERE id=?", [balance_plan.uid]).fetchone()
        kept_row = conn.execute("SELECT mode, periodicity_months FROM qualite_metrology_plan WHERE id=?", [kept.uid]).fetchone()
        operations = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
    finally:
        conn.close()
    assert first["restored"] == 4
    assert second["already_rolled_back"] is True
    assert cloth_row["mode"] is None and cloth_row["periodicity_months"] == 12 and cloth_row["control_type"] == "Étalonnage"
    assert plate_row["mode"] is None and plate_row["periodicity_months"] == 12 and plate_row["control_type"] == "Étalonnage"
    assert balance_row["control_type"] == "Vérification" and balance_row["mode"] is None and balance_row["periodicity_months"] == 1
    assert kept_row["mode"] is None and kept_row["periodicity_months"] == 12
    assert operations == 0


def test_live_certain_plans_stay_applied_without_historical_import():
    from app.core.database import get_db_path

    conn = connect_db(get_db_path())
    try:
        total = conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()[0]
        if total != 541:
            pytest.skip("parc de plans différent de la fréquence évolutive")
        modes = dict(conn.execute(
            "SELECT COALESCE(mode, ''), COUNT(*) FROM qualite_metrology_plan GROUP BY 1"
        ))
        toile = conn.execute(
            """SELECT COUNT(*) FROM qualite_metrology_plan p
               JOIN qualite_equipment e ON e.id = p.equipment_id
               WHERE e.equipment_type = 'Tamis toile métallique'
                 AND p.control_type = 'Étalonnage' AND p.mode = 'Externe' AND p.periodicity_months = 12"""
        ).fetchone()[0]
        tole = conn.execute(
            """SELECT COUNT(*) FROM qualite_metrology_plan p
               JOIN qualite_equipment e ON e.id = p.equipment_id
               WHERE e.equipment_type = 'Tamis tôle perforée'
                 AND p.control_type = 'Étalonnage' AND p.mode = 'Interne' AND p.periodicity_months = 24"""
        ).fetchone()[0]
        balances = conn.execute(
            """SELECT COUNT(*) FROM qualite_metrology_plan p
               JOIN qualite_equipment e ON e.id = p.equipment_id
               WHERE e.equipment_type = 'Balance' AND p.control_type = 'Vérification' AND p.mode = 'Interne'"""
        ).fetchone()[0]
        comparators = conn.execute(
            """SELECT COUNT(*) FROM qualite_metrology_plan p
               JOIN qualite_equipment e ON e.id = p.equipment_id
               WHERE e.equipment_type = 'Comparateur' AND COALESCE(p.mode, '') = ''"""
        ).fetchone()[0]
        operations = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
        visual = conn.execute(
            "SELECT COUNT(*) FROM qualite_metrology_plan WHERE frequency_mode = 'before_use' AND periodicity_months IS NULL"
        ).fetchone()[0]
        staged = conn.execute(
            """SELECT COUNT(*) FROM qualite_metrology_plan
               WHERE frequency_mode = 'staged_calendar' AND frequency_phase = 'nominal'
                 AND periodicity_months = 24 AND frequency_text = '1 / an => 2 ans'
                 AND initial_periodicity_months = 12 AND nominal_periodicity_months = 24
                 AND transition_mode = 'manual' AND control_type = 'Vérification' AND mode = 'Interne'"""
        ).fetchone()[0]
        dimensional = conn.execute(
            """SELECT COUNT(*) FROM qualite_metrology_plan p
               JOIN qualite_equipment e ON e.id = p.equipment_id
               WHERE e.equipment_type = 'Tamis tôle perforée'
                 AND p.control_type = 'Vérification' AND p.mode = 'Interne'
                 AND p.frequency_mode = 'calendar' AND p.periodicity_months = 24"""
        ).fetchone()[0]
    finally:
        conn.close()
    assert modes == {"": 132, "Externe": 145, "Interne": 264}
    assert visual == 140
    assert staged == 62
    assert dimensional == 24
    assert toile == 116
    assert tole == 24
    assert balances == 14
    assert comparators == 32
    assert operations == 93


def test_sieve_alias_is_exact_and_comparateur_is_not():
    assert same_type("Tamis toile métallique", "Tamis en toile métallique (maille tissée)")
    assert same_type("Tamis tôle perforée", "Tamis en tôle perforée")
    assert not same_type("Comparateur", "Comparateur à cadran")
    assert not same_type("Moule CBR", "Moule CBR - annexe B fendu")
    assert mode_vote("Vérification", {"control_type": "Vérification interne", "mode": "Interne"}) == "Interne"
    assert mode_vote("Étalonnage", {"control_type": "Vérification interne", "mode": "Interne"}) == ""
    assert mode_vote("Étalonnage", {"control_type": "Étalonnage", "mode": "Externe"}) == "Externe"
