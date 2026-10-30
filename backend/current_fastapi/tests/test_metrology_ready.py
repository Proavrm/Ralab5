"""Vérifications à réaliser : modèle validé, sans opération, hors contrôle visuel."""
from __future__ import annotations

import pytest

from app.core.database import connect_db, ensure_ralab5_schema, get_db_path
from app.models.metrology_check import CheckItemWrite, CheckTemplateWrite
from app.models.qualite import EquipmentCreateSchema, MetrologyCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyRepository
from app.services.metrology_check_service import MetrologyCheckService
from app.services.metrology_status import list_status


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "ready.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def _template():
    created = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Plateau de gonflement",
        equipment_type="Plateau de gonflement",
        control_type="Vérification interne",
        review_status="valide",
        items=[CheckItemWrite(item_key="masse", label="Masse")],
    ))
    conn = connect_db(get_db_path())
    conn.execute(
        "UPDATE qualite_metrology_check_template SET review_status='valide' WHERE id=?",
        [created["uid"]],
    )
    conn.commit()
    conn.close()
    return created


def test_ready_count_keeps_only_periodic_verification_without_operation(db_path):
    template = _template()
    ready = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA PG 001", label="Plateau", equipment_type="Plateau de gonflement", status="En service",
    ))
    done = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA PG 002", label="Plateau fait", equipment_type="Plateau de gonflement", status="HS",
    ))
    sieve = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 024", label="Tamis", equipment_type="Tamis tôle perforée", status="Déplacé", labo_code="",
    ))
    visual = EquipmentRepository().create(EquipmentCreateSchema(
        code="RA TA 099", label="Tamis visuel", equipment_type="Tamis tôle perforée", status="En service",
    ))
    conn = connect_db(db_path)
    conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, periodicity_months, mode, active, frequency_mode,
            frequency_text, frequency_phase, check_template_id)
           VALUES (?,'Vérification',24,'Interne',1,'staged_calendar','1 / an => 2 ans','nominal',?)""",
        [ready.uid, template["uid"]],
    )
    done_plan = conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, periodicity_months, mode, active, frequency_mode, check_template_id)
           VALUES (?,'Vérification',24,'Interne',1,'staged_calendar',?)""",
        [done.uid, template["uid"]],
    ).lastrowid
    conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, periodicity_months, mode, active, frequency_mode, check_template_id)
           VALUES (?,'Étalonnage',24,'Interne',1,'calendar',?)""",
        [sieve.uid, template["uid"]],
    )
    conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, mode, active, frequency_mode, frequency_text)
           VALUES (?,'Vérification','Interne',1,'before_use','Avant chaque utilisation')""",
        [visual.uid],
    )
    conn.commit()
    conn.close()
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=done.uid,
        metrology_plan_id=done_plan,
        control_type="Vérification",
        status="Valide",
        performed_on="2026-01-15",
    ))

    rows = list_status(connect_db(db_path), include_inactive=True, include_not_applicable=True)
    ready_rows = [row for row in rows if row["verification_to_perform"]]
    assert [row["equipment_code"] for row in ready_rows] == ["RA PG 001"]
    assert ready_rows[0]["template_name"] == "Plateau de gonflement"
    assert ready_rows[0]["frequency_mode"] == "staged_calendar"
    assert ready_rows[0]["frequency_phase"] == "nominal"
    moved = next(row for row in rows if row["equipment_code"] == "RA TA 099")
    assert moved["frequency_mode"] == "before_use"
    assert moved["verification_to_perform"] is False
    assert any(row["equipment_code"] == "RA TA 024" and row["labo_code"] == "" for row in rows)
    calibrated = [row for row in rows if row["equipment_code"] == "RA TA 024" and row["control_type"] == "Étalonnage"]
    assert calibrated and calibrated[0]["verification_to_perform"] is False
    finished = next(row for row in rows if row["equipment_code"] == "RA PG 002" and row["control_type"] == "Vérification")
    assert finished["verification_to_perform"] is False
