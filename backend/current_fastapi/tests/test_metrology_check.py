"""Phase 2.3 — modèles de vérification, snapshots et constats."""
from __future__ import annotations

import sqlite3

import openpyxl
import pytest

from app.core.database import ensure_ralab5_schema
from app.models.metrology_check import (
    CheckItemWrite,
    CheckMeanWrite,
    CheckMeasureWrite,
    CheckResultWrite,
    CheckSessionStart,
    CheckSessionWrite,
    CheckTemplateUpdate,
    CheckTemplateWrite,
)
from app.models.qualite import EquipmentCreateSchema, MetrologyCreateSchema, MetrologyPlanCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.metrology_check_calc import FormulaError, parse_formula
from app.services.metrology_check_import import preview_check_workbook
from app.services.metrology_check_service import CheckTemplateInUseError, CheckValidationError, MetrologyCheckService


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "checks.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    monkeypatch.setenv("RALAB5_METROLOGY_STORAGE", str(tmp_path / "storage"))
    ensure_ralab5_schema(path)
    return path


def _template(**kwargs):
    items = kwargs.pop("items")
    return MetrologyCheckService().create_template(CheckTemplateWrite(
        name=kwargs.get("name", "Moule"),
        equipment_type=kwargs.get("equipment_type", "Moule CBR"),
        control_type="Vérification interne",
        normative_reference=kwargs.get("normative_reference", "NF EN 13286-47"),
        items=items,
        review_status="valide",
    ))


def test_template_keeps_several_criteria(db_path):
    template = _template(items=[
        CheckItemWrite(label="Masse", unit="g", nominal_value="4500", tolerance_min=4490, tolerance_max=4510, auto_conform=True),
        CheckItemWrite(label="Hauteur", unit="mm", nominal_value="127", tolerance_min=126.5, tolerance_max=127.5, auto_conform=True),
    ])
    assert len(template["items"]) == 2
    assert template["normative_reference"] == "NF EN 13286-47"
    assert [item["label"] for item in template["items"]] == ["Masse", "Hauteur"]


def test_three_measures_produce_an_average(db_path):
    template = _template(items=[
        CheckItemWrite(
            label="Diamètre intérieur",
            item_key="diametre",
            measurement_count=3,
            formula="moyenne",
            tolerance_min=11,
            tolerance_max=13,
            auto_conform=True,
        ),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    session = MetrologyCheckService().start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(
        performed_on="2026-03-01",
        results=[CheckResultWrite(item_key="diametre", measures=[
            CheckMeasureWrite(position=1, numeric_value=10),
            CheckMeasureWrite(position=2, numeric_value=12),
            CheckMeasureWrite(position=3, numeric_value=14),
        ])],
    ))
    result = saved["results"][0]
    assert len(result["measures"]) == 3
    assert result["numeric_value"] == 12
    assert result["conform_status"] == "conforme"


def test_value_inside_tolerance_is_conforme(db_path):
    template = _template(items=[
        CheckItemWrite(item_key="masse", label="Masse", tolerance_min=10, tolerance_max=12, auto_conform=True),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    session = MetrologyCheckService().start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="masse", measures=[CheckMeasureWrite(position=1, numeric_value=11)]),
    ]))
    assert saved["results"][0]["conform_status"] == "conforme"
    assert saved["conclusion"] == "conforme"


def test_value_outside_tolerance_is_non_conforme(db_path):
    template = _template(items=[
        CheckItemWrite(item_key="masse", label="Masse", tolerance_min=10, tolerance_max=12, auto_conform=True, required=True),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    session = MetrologyCheckService().start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="masse", measures=[CheckMeasureWrite(position=1, numeric_value=20)], conform_status="conforme"),
    ]))
    assert saved["results"][0]["computed_conformity"] == "non_conforme"
    assert saved["results"][0]["declared_conformity"] == "conforme"
    assert saved["results"][0]["conformity_conflict"] is True
    assert saved["results"][0]["final_conformity"] is None
    assert saved["conclusion"] == "a_completer"


def test_control_mean_is_linked_and_snapshotted(db_path):
    template = _template(items=[
        CheckItemWrite(item_key="masse", label="Masse", tolerance_min=1, tolerance_max=3, auto_conform=True),
    ])
    checked = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    mean = EquipmentRepository().create(EquipmentCreateSchema(code="PC-1", label="Pied à coulisse", serial_number="SN-1"))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=mean.uid,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2020-01-01",
        valid_until="2020-06-01",
    ))
    session = MetrologyCheckService().start_session(checked.uid, CheckSessionStart(template_id=template["uid"]))
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(
        performed_on="2026-03-01",
        means=[CheckMeanWrite(equipment_id=mean.uid)],
        results=[CheckResultWrite(item_key="masse", measures=[CheckMeasureWrite(position=1, numeric_value=2)])],
    ))
    assert saved["means"][0]["code"] == "PC-1"
    assert saved["means"][0]["situation"] == "Dépassé"
    assert saved["means"][0]["warning"]
    assert saved["means"][0]["last_calibration_on"].startswith("2020-01-01")
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE qualite_equipment SET label=? WHERE id=?", ["Pied renommé", mean.uid])
    conn.execute(
        """INSERT INTO qualite_metrology
           (equipment_id, control_type, status, performed_on, valid_until)
           VALUES (?, 'Étalonnage', 'Valide', '2026-01-01', '2028-01-01')""",
        [mean.uid],
    )
    conn.commit()
    conn.close()
    again = MetrologyCheckService().get_session(session["uid"])
    assert again["means"][0]["label"] == "Pied à coulisse"
    assert again["means"][0]["last_calibration_on"].startswith("2020-01-01")
    assert again["means"][0]["situation"] == "Dépassé"


def test_template_change_does_not_rewrite_an_existing_check(db_path):
    service = MetrologyCheckService()
    template = _template(items=[
        CheckItemWrite(item_key="masse", label="Masse", nominal_value="10", tolerance_min=9, tolerance_max=11, auto_conform=True),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    session = service.start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    service.save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="masse", measures=[CheckMeasureWrite(position=1, numeric_value=10)]),
    ]))
    with pytest.raises(CheckTemplateInUseError):
        service.update_template(template["uid"], CheckTemplateUpdate(items=[
            CheckItemWrite(item_key="masse", label="Masse modifiée", nominal_value="99"),
        ]))
    kept = service.get_session(session["uid"])
    assert kept["template_snapshot"]["items"][0]["label"] == "Masse"
    assert kept["template_snapshot"]["items"][0]["nominal_value"] == "10"


def test_new_version_leaves_the_previous_check_on_v1(db_path):
    service = MetrologyCheckService()
    template = _template(name="Moule CBR - Vérification interne", items=[
        CheckItemWrite(item_key="masse", label="Masse", nominal_value="10"),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    session = service.start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    evolved = service.new_version(template["uid"])
    service.update_template(evolved["uid"], CheckTemplateUpdate(items=[
        CheckItemWrite(item_key="masse", label="Masse 2027", nominal_value="12"),
    ]))
    old = service.get_template(template["uid"])
    kept = service.get_session(session["uid"])
    assert evolved["version"] == 2
    assert old["active"] is False
    assert kept["template_version"] == 1
    assert kept["template_snapshot"]["items"][0]["nominal_value"] == "10"
    assert service.get_template(evolved["uid"])["items"][0]["label"] == "Masse 2027"


def test_ratio_uses_other_entered_values(db_path):
    template = _template(items=[
        CheckItemWrite(item_key="lecture", label="Lecture", result_kind="numeric"),
        CheckItemWrite(item_key="reference", label="Référence", result_kind="numeric"),
        CheckItemWrite(
            item_key="rapport",
            label="Rapport",
            result_kind="calculated",
            formula="rapport(lecture, reference)",
            tolerance_min=0.9,
            tolerance_max=1.1,
            auto_conform=True,
        ),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="PB", label="Poutre", equipment_type="Moule CBR"))
    session = MetrologyCheckService().start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="lecture", measures=[CheckMeasureWrite(position=1, numeric_value=10)]),
        CheckResultWrite(item_key="reference", measures=[CheckMeasureWrite(position=1, numeric_value=5)]),
        CheckResultWrite(item_key="rapport"),
    ]))
    ratio = next(row for row in saved["results"] if row["item_key"] == "rapport")
    assert ratio["numeric_value"] == 2
    assert ratio["conform_status"] == "non_conforme"
    with pytest.raises(FormulaError):
        parse_formula("__import__('os').system('x')")


def test_incomplete_draft_cannot_be_validated(db_path):
    template = _template(items=[
        CheckItemWrite(item_key="masse", label="Masse", tolerance_min=1, tolerance_max=2, auto_conform=True, required=True),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", equipment_type="Moule CBR"))
    session = MetrologyCheckService().start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    with pytest.raises(CheckValidationError):
        MetrologyCheckService().finalize(session["uid"], validate=True)
    assert MetrologyRepository().for_equipment(equipment.uid) == []
    assert MetrologyCheckService().get_session(session["uid"])["status"] == "draft"


def test_finalizing_creates_the_metrology_operation(db_path):
    template = _template(items=[
        CheckItemWrite(item_key="masse", label="Masse", tolerance_min=1, tolerance_max=3, auto_conform=True),
    ])
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="MOU", label="Moule", labo_code="RA", equipment_type="Moule CBR"))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification interne",
        periodicity_months=12,
    ))
    service = MetrologyCheckService()
    session = service.start_session(equipment.uid, CheckSessionStart(
        template_id=template["uid"],
        plan_id=plan.uid,
        issuing_lab_code="SP",
    ))
    service.save_session(session["uid"], CheckSessionWrite(
        performed_on="2026-03-01",
        results=[CheckResultWrite(item_key="masse", measures=[CheckMeasureWrite(position=1, numeric_value=2)])],
    ))
    done = service.finalize(session["uid"], validate=True)
    assert done["status"] == "validated"
    assert done["report_number"] == "2026-SP-CST0001"
    assert done["issuing_lab_code"] == "SP"
    assert EquipmentRepository().get(equipment.uid).labo_code == "RA"
    assert done["operation_id"]
    operation = MetrologyRepository().get(done["operation_id"])
    assert operation.metrology_plan_id == plan.uid
    assert operation.control_type == "Vérification interne"
    assert operation.status == "Valide"
    assert operation.reference == "2026-SP-CST0001"
    assert operation.performed_on.startswith("2026-03-01")


def test_workbook_preview_does_not_write_a_template(db_path):
    path = db_path.parent / "constat.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Dame"
    sheet.append(["Dame Proctor manuelle"])
    sheet.append(["Référence NF EN 13286-2"])
    sheet.append(["Contrôle", "Nominal", "Tolérance min", "Tolérance max", "Unité", "Mesure 1", "Mesure 2", "Mesure 3", "Moyenne", "Commentaire libre"])
    sheet.append(["Masse", "2500", "2490", "2510", "g", "", "", "", "", ""])
    sheet.append(["Moyen", "Pied à coulisse"])
    book.save(path)
    before = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_metrology_check_template").fetchone()[0]
    preview = preview_check_workbook(path)
    after = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_metrology_check_template").fetchone()[0]
    assert before == after == 0
    proposal = preview["proposals"][0]
    assert proposal["items"][0]["label"] == "Masse"
    assert proposal["items"][0]["measurement_count"] == 3
    assert proposal["calculations"] == ["moyenne"]
    assert "NF EN 13286-2" in " ".join(proposal["normative_references"])
    assert "Pied à coulisse" in proposal["means"]
    assert preview["saved"] is False
    assert proposal["unknown_fields"]


def test_open_point_blocks_template_validation(db_path):
    service = MetrologyCheckService()
    template = service.create_template(CheckTemplateWrite(
        name="Vase Dewar",
        equipment_type="Vase Dewar",
        review_status="a_valider",
        pending_points=[{"key": "masse", "label": "Tolérance de masse à valider"}],
        items=[CheckItemWrite(item_key="masse", label="Masse", nominal_value="290", required=True)],
    ))
    with pytest.raises(CheckValidationError):
        service.validate_template(template["uid"], [])
    kept = service.get_template(template["uid"])
    assert kept["review_status"] == "a_valider"
    assert kept["validated_on"] is None


def test_validated_model_is_frozen_and_a_new_version_keeps_it(db_path):
    service = MetrologyCheckService()
    template = service.create_template(CheckTemplateWrite(
        name="Dame Proctor",
        equipment_type="Dame Proctor",
        source_file="dame.xlsx",
        source_warnings=["Avertissement conservé"],
        items=[CheckItemWrite(
            item_key="masse",
            label="Masse",
            nominal_value="2500",
            tolerance_min=2490,
            tolerance_max=2510,
            auto_conform=True,
        )],
    ))
    validated = service.validate_template(template["uid"], [], validated_by=None)
    assert validated["review_status"] == "valide"
    assert validated["version"] == 1
    assert validated["source_file"] == "dame.xlsx"
    assert validated["source_warnings"] == ["Avertissement conservé"]
    assert validated["validated_on"]
    assert validated["validated_by"] is None
    assert validated["items"][0]["nominal_value"] == "2500"
    with pytest.raises(CheckTemplateInUseError):
        service.update_template(validated["uid"], CheckTemplateUpdate(
            normative_reference="NF inventée",
            items=[CheckItemWrite(item_key="masse", label="Masse changée", nominal_value="99")],
        ))
    unchanged = service.get_template(validated["uid"])
    assert unchanged["items"][0]["nominal_value"] == "2500"
    assert unchanged["normative_reference"] in {None, ""}
    evolved = service.new_version(validated["uid"])
    assert evolved["version"] == 2
    assert evolved["review_status"] == "brouillon"
    assert evolved["validated_on"] is None
    kept = service.get_template(validated["uid"])
    assert kept["review_status"] == "valide"
    assert kept["version"] == 1
    assert kept["items"][0]["nominal_value"] == "2500"
    assert kept["validated_on"] == validated["validated_on"]
    assert kept["source_warnings"] == ["Avertissement conservé"]
