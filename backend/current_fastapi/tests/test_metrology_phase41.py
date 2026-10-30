"""Phase 4.1 — compatibilité, laboratoire d'émission, PDF et utilisabilité."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from app.core.database import ensure_ralab5_schema
from app.models.metrology_check import (
    CheckItemWrite,
    CheckMeasureWrite,
    CheckParameterWrite,
    CheckResultWrite,
    CheckSessionStart,
    CheckSessionWrite,
    CheckTemplateWrite,
)
from app.models.qualite import EquipmentCreateSchema, EquipmentUpdateSchema, MetrologyCreateSchema, MetrologyPlanCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.equipment_usability import VERDICT_BLOCKED, VERDICT_USABLE, VERDICT_WARNING, assess_equipment
from app.services.metrology_check_service import CheckValidationError, MetrologyCheckService
from app.services.metrology_constat_pdf import storage_root
from app.core.database import connect_db, get_db_path
from app.services.metrology_control_compatibility import plan_accepts_template
from app.services.metrology_template_link import record_compatibility


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "phase41.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    monkeypatch.setenv("RALAB5_METROLOGY_STORAGE", str(tmp_path / "storage"))
    ensure_ralab5_schema(path)
    return path


def _connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _equipment(code, **kwargs):
    return EquipmentRepository().create(EquipmentCreateSchema(code=code, label=code, **kwargs))


def _plan(equipment_id, control_type, mode=None):
    return MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(
        control_type=control_type,
        mode=mode,
        periodicity_months=12,
    ))


def _operation(equipment_id, plan_id, control_type, valid_until, status="Valide"):
    return MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        metrology_plan_id=plan_id,
        control_type=control_type,
        status=status,
        performed_on="2026-01-01",
        valid_until=valid_until,
    ))


def _link(template_id, equipment_type):
    conn = connect_db(get_db_path())
    try:
        record_compatibility(conn, template_id=template_id, equipment_type=equipment_type)
        conn.commit()
    finally:
        conn.close()


def _verdict(path, equipment_id):
    conn = _connect(path)
    try:
        return assess_equipment(conn, equipment_id)
    finally:
        conn.close()


def test_usability_covers_the_required_cases(db_path):
    today = date.today()
    far = (today + timedelta(days=200)).isoformat()
    due = (today + timedelta(days=45)).isoformat()
    soon = (today + timedelta(days=18)).isoformat()
    late = (today - timedelta(days=42)).isoformat()

    free = _equipment("LIBRE", metrology_required=False)
    free_row = _verdict(db_path, free.uid)
    assert free_row["verdict"] == VERDICT_USABLE
    assert free_row["metrology_situation"] == "Non applicable"

    ok = _equipment("OK", metrology_required=True)
    ok_plan = _plan(ok.uid, "Étalonnage")
    _operation(ok.uid, ok_plan.uid, "Étalonnage", far)
    assert _verdict(db_path, ok.uid)["verdict"] == VERDICT_USABLE

    warning = _equipment("ECHEANCE", metrology_required=True)
    warning_plan = _plan(warning.uid, "Étalonnage")
    _operation(warning.uid, warning_plan.uid, "Étalonnage", due)
    warning_row = _verdict(db_path, warning.uid)
    assert warning_row["verdict"] == VERDICT_WARNING
    assert warning_row["metrology_situation"] == "À échéance"
    assert "à échéance dans 45 jours" in warning_row["warnings"][0]

    soon_row_equipment = _equipment("BIENTOT", metrology_required=True)
    soon_plan = _plan(soon_row_equipment.uid, "Étalonnage")
    _operation(soon_row_equipment.uid, soon_plan.uid, "Étalonnage", soon)
    soon_row = _verdict(db_path, soon_row_equipment.uid)
    assert soon_row["verdict"] == VERDICT_WARNING
    assert soon_row["metrology_situation"] == "À contrôler"
    assert "dans 18 jours" in soon_row["warnings"][0]

    expired = _equipment("DEPASSE", metrology_required=True)
    expired_plan = _plan(expired.uid, "Étalonnage")
    _operation(expired.uid, expired_plan.uid, "Étalonnage", late)
    expired_row = _verdict(db_path, expired.uid)
    assert expired_row["verdict"] == VERDICT_BLOCKED
    assert "dépassé depuis 42 jours" in expired_row["blocking_reasons"][0]

    bad = _equipment("NC", metrology_required=True)
    bad_plan = _plan(bad.uid, "Étalonnage")
    _operation(bad.uid, bad_plan.uid, "Étalonnage", far, status="Non conforme")
    assert _verdict(db_path, bad.uid)["verdict"] == VERDICT_BLOCKED
    assert any("non conforme" in reason for reason in _verdict(db_path, bad.uid)["blocking_reasons"])

    missing = _equipment("SANS", metrology_required=True)
    _plan(missing.uid, "Vérification", mode="Interne")
    missing_row = _verdict(db_path, missing.uid)
    assert missing_row["verdict"] == VERDICT_BLOCKED
    assert any("sans contrôle" in reason for reason in missing_row["blocking_reasons"])

    down = _equipment("HS", status="Hors service", metrology_required=True)
    down_plan = _plan(down.uid, "Étalonnage")
    _operation(down.uid, down_plan.uid, "Étalonnage", far)
    down_row = _verdict(db_path, down.uid)
    assert down_row["verdict"] == VERDICT_BLOCKED
    assert any("hors service" in reason for reason in down_row["blocking_reasons"])

    mixed = _equipment("MIXTE", metrology_required=True)
    calibration = _plan(mixed.uid, "Étalonnage")
    _plan(mixed.uid, "Vérification", mode="Interne")
    _operation(mixed.uid, calibration.uid, "Étalonnage", far)
    mixed_row = _verdict(db_path, mixed.uid)
    assert mixed_row["verdict"] == VERDICT_BLOCKED
    assert any("sans contrôle" in reason for reason in mixed_row["blocking_reasons"])

    ignored = _equipment("HORS-METRO", metrology_required=False)
    ignored_plan = _plan(ignored.uid, "Étalonnage")
    _operation(ignored.uid, ignored_plan.uid, "Étalonnage", late)
    EquipmentRepository().update(ignored.uid, EquipmentUpdateSchema(metrology_required=False))
    assert _verdict(db_path, ignored.uid)["verdict"] == VERDICT_USABLE


def test_plan_and_template_compatibility_keeps_historical_labels(db_path):
    assert plan_accepts_template("Vérification", "Interne", "Vérification interne")
    assert not plan_accepts_template("Vérification", "Externe", "Vérification interne")
    assert not plan_accepts_template("Étalonnage", "Externe", "Vérification interne")
    service = MetrologyCheckService()
    kept = service.create_template(CheckTemplateWrite(
        name="Disque d'espacement CBR",
        equipment_type="Disque d'espacement CBR",
        control_type="Vérification interne",
        review_status="valide",
        items=[CheckItemWrite(item_key="diametre", label="Diamètre", tolerance_min=1, tolerance_max=2)],
    ))
    waiting = service.create_template(CheckTemplateWrite(
        name="Vase Dewar",
        equipment_type="Vase Dewar",
        control_type="Vérification interne",
        review_status="a_valider",
        items=[CheckItemWrite(item_key="masse", label="Masse")],
    ))
    other = service.create_template(CheckTemplateWrite(
        name="Autre",
        equipment_type="Thermomètre",
        control_type="Vérification interne",
        review_status="valide",
        items=[CheckItemWrite(item_key="temp", label="Température")],
    ))
    equipment = _equipment("DISQUE", equipment_type="Disque d'espacement")
    plan = _plan(equipment.uid, "Vérification", mode="Interne")
    assert service.compatible_templates(equipment.uid, plan.uid) == []
    _link(kept["uid"], "Disque d'espacement")
    matches = service.compatible_templates(equipment.uid, plan.uid)
    assert [item["uid"] for item in matches] == [kept["uid"]]
    assert waiting["uid"] not in {item["uid"] for item in matches}
    assert other["uid"] not in {item["uid"] for item in matches}
    external = _plan(equipment.uid, "Vérification", mode="Externe")
    assert service.compatible_templates(equipment.uid, external.uid) == []
    calibration = _plan(equipment.uid, "Étalonnage", mode="Externe")
    assert service.compatible_templates(equipment.uid, calibration.uid) == []
    dewar = _equipment("DEWAR", equipment_type="Vase Dewar")
    dewar_plan = _plan(dewar.uid, "Vérification", mode="Interne")
    assert service.compatible_templates(dewar.uid, dewar_plan.uid) == []


def test_issuing_lab_number_pdf_and_frozen_snapshot(db_path):
    service = MetrologyCheckService()
    template = service.create_template(CheckTemplateWrite(
        name="Disque d'espacement CBR",
        equipment_type="Disque d'espacement CBR",
        control_type="Vérification interne",
        review_status="valide",
        items=[CheckItemWrite(item_key="diametre", label="Diamètre", tolerance_min=150, tolerance_max=152, auto_conform=True)],
    ))
    equipment = _equipment("RA-DI", equipment_type="Disque d'espacement", labo_code="RA", serial_number="01473")
    _link(template["uid"], "Disque d'espacement")
    plan = _plan(equipment.uid, "Vérification", mode="Interne")
    draft = service.start_session(equipment.uid, CheckSessionStart(template_id=template["uid"], plan_id=plan.uid))
    assert draft["issuing_lab_code"] in {None, ""}
    assert draft["report_number"] in {None, ""}
    with pytest.raises(CheckValidationError, match="laboratoire d'émission"):
        service.finalize(draft["uid"], validate=True)
    assert service.get_session(draft["uid"])["status"] == "draft"
    with pytest.raises(CheckValidationError):
        service.save_session(draft["uid"], CheckSessionWrite(issuing_lab_code="XX"))
    service.save_session(draft["uid"], CheckSessionWrite(
        issuing_lab_code="SP",
        performed_on="2026-10-08",
        results=[CheckResultWrite(item_key="diametre", measures=[CheckMeasureWrite(position=1, numeric_value=151)])],
    ))
    done = service.finalize(draft["uid"], validate=True)
    assert done["report_number"] == "2026-SP-CST0001"
    assert "XX" not in done["report_number"]
    assert done["issuing_lab_code"] == "SP"
    assert done["validated_by"] is None
    assert EquipmentRepository().get(equipment.uid).labo_code == "RA"
    assert done["constat_document_id"]
    assert done["constat_version"] == 1
    snapshot_name = done["constat_snapshot"]["template_snapshot"]["name"]
    assert snapshot_name == "Disque d'espacement CBR"
    stored = storage_root() / str(done["operation_id"])
    first = next(stored.glob("*.pdf"))
    first_bytes = first.read_bytes()
    assert first_bytes.startswith(b"%PDF")
    conn = _connect(db_path)
    conn.execute(
        "UPDATE qualite_metrology_check_template SET name=? WHERE id=?",
        ["Modèle modifié après coup", template["uid"]],
    )
    conn.commit()
    conn.close()
    again = service.get_session(done["uid"])
    assert again["constat_snapshot"]["template_snapshot"]["name"] == snapshot_name
    assert first.read_bytes() == first_bytes
    revised = service.new_constat_version(done["uid"])
    assert revised["constat_version"] == 2
    assert revised["constat_document_id"] != done["constat_document_id"]
    assert first.exists()
    assert len(list(stored.glob("*.pdf"))) == 2
    documents = sqlite3.connect(db_path).execute(
        "SELECT id, document_kind FROM qualite_metrology_documents WHERE metrology_id=?",
        [done["operation_id"]],
    ).fetchall()
    assert len(documents) == 2
    assert {row[1] for row in documents} == {"constat"}


def test_dame_profile_is_required_and_frozen(db_path):
    service = MetrologyCheckService()
    template = service.create_template(CheckTemplateWrite(
        name="Dame Proctor manuelle",
        equipment_type="Dame Proctor",
        control_type="Vérification interne",
        review_status="valide",
        parameter_definitions=[{"key": "type_dame", "label": "Type", "kind": "choice", "options": ["Normal", "Modifié"]}],
        items=[CheckItemWrite(item_key="masse", label="Masse", auto_conform=True)],
    ))
    equipment = _equipment("DAME", equipment_type="Dame Proctor")
    with pytest.raises(CheckValidationError, match="Paramètre nécessaire à la vérification"):
        service.start_session(equipment.uid, CheckSessionStart(
            template_id=template["uid"],
            issuing_lab_code="SP",
        ))
    session = service.start_session(equipment.uid, CheckSessionStart(
        template_id=template["uid"],
        issuing_lab_code="SP",
        parameters=[CheckParameterWrite(parameter_key="type_dame", text_value="Modifié")],
    ))
    assert session["template_snapshot"]["parameters"][0]["text_value"] == "Modifié"
