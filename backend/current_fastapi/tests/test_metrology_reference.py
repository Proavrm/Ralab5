"""Phase 2.2 — référentiel métrologique, sans import automatique du parc."""
from __future__ import annotations

import sqlite3

import openpyxl
import pytest

from app.core.database import ensure_ralab5_schema
from app.models.qualite import (
    EquipmentCreateSchema,
    MetrologyPlanCreateSchema,
    MetrologyReferenceUpdateSchema,
    MetrologyReferenceWriteSchema,
)
from app.repositories.metrology_reference_repository import MetrologyReferenceRepository
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.metrology_frequency import parse_frequency
from app.services.metrology_reference_import import finalize_summary, preview_workbook


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "metrology-reference.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def test_calendar_rule_keeps_twelve_months(db_path):
    parsed = parse_frequency("12 mois")
    assert parsed["frequency_mode"] == "calendar"
    assert parsed["periodicity_months"] == 12
    rule = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Balance",
        control_type="Étalonnage",
        mode="Externe",
        frequency_text="12 mois",
    ))
    assert rule.periodicity_months == 12
    assert rule.needs_validation is False


def test_before_use_has_no_artificial_due_date(db_path):
    parsed = parse_frequency("Avant utilisation")
    assert parsed["frequency_mode"] == "before_use"
    assert parsed["periodicity_months"] is None
    rule = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Tamis",
        control_type="Vérification interne",
        frequency_text="Avant utilisation",
    ))
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="TAM", label="Tamis 4 mm"))
    plan = MetrologyPlanRepository().create_from_reference(
        equipment.uid,
        MetrologyReferenceRepository().get_row(rule.uid),
        [],
    )
    assert plan.periodicity_months is None
    assert plan.frequency_mode == "before_use"
    assert plan.frequency_text == "Avant utilisation"


def test_count_per_month_is_not_converted_to_days(db_path):
    parsed = parse_frequency("3 / mois")
    assert parsed["frequency_mode"] == "count_per_period"
    assert parsed["occurrences"] == 3
    assert parsed["occurrence_period_unit"] == "month"
    assert parsed["periodicity_months"] is None
    assert parsed["interval_value"] is None


def test_combined_event_and_minimum_year(db_path):
    parsed = parse_frequency("À chaque nouvelle formule et 1/an minimum")
    assert parsed["frequency_mode"] == "combined"
    assert parsed["trigger_event"] == "À chaque nouvelle formule"
    assert parsed["minimum_interval_value"] == 1
    assert parsed["minimum_interval_unit"] == "year"
    assert parsed["periodicity_months"] is None


def test_applying_a_preset_copies_a_plan_and_keeps_the_link(db_path):
    rule = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Balance",
        control_type="Étalonnage",
        mode="Externe",
        frequency_text="2 ans",
        emt="0,1 %",
        control_equipment_type="Masses classe M1",
        metrology_reference="NF EN 932-5",
        usage_instructions="Respecter la plage",
    ))
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    plan = MetrologyPlanRepository().create_from_reference(
        equipment.uid,
        MetrologyReferenceRepository().get_row(rule.uid),
        MetrologyReferenceRepository().links_for(rule.uid),
    )
    assert plan.reference_rule_id == rule.uid
    assert plan.periodicity_months == 24
    assert plan.frequency_text == "2 ans"
    assert plan.emt == "0,1 %"
    assert plan.control_equipment_type == "Masses classe M1"
    assert plan.metrology_reference == "NF EN 932-5"
    assert plan.equipment_id == equipment.uid


def test_changing_the_preset_does_not_change_the_applied_plan(db_path):
    references = MetrologyReferenceRepository()
    plans = MetrologyPlanRepository()
    rule = references.create(MetrologyReferenceWriteSchema(
        equipment_type="Balance",
        control_type="Étalonnage",
        frequency_text="12 mois",
        emt="0,1 %",
    ))
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    existing = plans.create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification",
        periodicity_months=6,
    ))
    applied = plans.create_from_reference(equipment.uid, references.get_row(rule.uid), [])
    references.update(rule.uid, MetrologyReferenceUpdateSchema(
        frequency_text="4 ans",
        emt="0,5 %",
    ))
    kept = plans.get(applied.uid)
    untouched = plans.get(existing.uid)
    assert kept.frequency_text == "12 mois"
    assert kept.periodicity_months == 12
    assert kept.emt == "0,1 %"
    assert kept.reference_rule_id == rule.uid
    assert untouched.periodicity_months == 6
    assert untouched.frequency_text is None
    assert references.get(rule.uid).frequency_text == "4 ans"
    assert references.get(rule.uid).periodicity_months == 48


def _sheet(book, title, rows):
    sheet = book.create_sheet(title)
    for row in rows:
        sheet.append(row)
    return sheet


def test_preview_shows_plan_versus_reference_divergence_without_writing(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL-1", label="Balance de laboratoire"))
    MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
    ))
    path = db_path.parent / "dst.xlsx"
    book = openpyxl.Workbook()
    book.remove(book.active)
    _sheet(book, "Intervalles DST", [
        ["", "Désignation", "Intervalle maximal", "Vérifications intermédiaires"],
        ["EXTERNE", "", "", ""],
        ["", "Balance et peson", "2 ans", "-"],
    ])
    book.save(path)
    before = _counts(db_path)
    preview = finalize_summary(preview_workbook(
        path,
        [{"uid": equipment.uid, "code": equipment.code, "label": equipment.label, "equipment_type": "", "category": "", "notes": "", "domain": "", "serial_number": ""}],
        [{"equipment_id": equipment.uid, "control_type": "Étalonnage", "periodicity_months": 12, "active": True}],
        {"PDC"},
    ))
    assert _counts(db_path) == before
    assert preview["summary"]["plan_divergences"] == 1
    message = preview["divergences"][0]["message"]
    assert "12 mois" in message
    assert "2 ans" in message
    assert "Écart à valider" in message
    assert MetrologyRepository().for_equipment(equipment.uid) == []


def test_ambiguous_frequency_is_kept_and_marked_for_validation(db_path):
    parsed = parse_frequency("selon usage => 2 ans")
    assert parsed["frequency_text"] == "selon usage => 2 ans"
    assert parsed["frequency_mode"] == "manual"
    assert parsed["periodicity_months"] is None
    assert parsed["needs_validation"] is True
    rule = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Balance",
        control_type="Étalonnage",
        frequency_text="selon usage => 2 ans",
    ))
    assert rule.needs_validation is True
    assert "ambigu" in (rule.validation_note or "").lower()
    assert rule.periodicity_months is None


def test_biennial_source_frequency_stays_staged(db_path):
    parsed = parse_frequency("1 / an => 2 ans")
    assert parsed["frequency_text"] == "1 / an => 2 ans"
    assert parsed["frequency_mode"] == "staged_calendar"
    assert parsed["periodicity_months"] is None
    assert parsed["initial_periodicity_months"] == 12
    assert parsed["nominal_periodicity_months"] == 24
    assert parsed["transition_mode"] == "manual"
    assert parsed["needs_validation"] is False
    rule = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Plateau de gonflement",
        control_type="Vérification",
        frequency_text="1 / an => 2 ans",
    ))
    assert rule.frequency_mode == "staged_calendar"
    assert rule.periodicity_months is None
    assert rule.initial_periodicity_months == 12
    assert rule.nominal_periodicity_months == 24


def test_etalonnage_row_without_date_does_not_become_an_operation(db_path):
    path = db_path.parent / "suivi.xlsx"
    book = openpyxl.Workbook()
    book.remove(book.active)
    _sheet(book, "Étalonnage", [
        ["Code", "Désignation", "Type d'opération", "Périodicité (mois)", "Dernière date"],
        ["BAL-1", "Balance", "Étalonnage", 12, None],
        ["BAL-2", "Balance 2", "Étalonnage", 24, "2024-05-18"],
    ])
    book.save(path)
    preview = finalize_summary(preview_workbook(path, [], [], set()))
    assert len(preview["rows_without_date"]) == 1
    assert preview["rows_without_date"][0]["code"] == "BAL-1"
    assert preview["rows_without_date"][0]["creates_operation"] is False
    assert len(preview["operation_proposals"]) == 1
    assert preview["operation_proposals"][0]["performed_on"] == "2024-05-18"
    assert _counts(db_path)["operations"] == 0


def test_duplicate_codes_are_reported_and_not_merged(db_path):
    EquipmentRepository().create(EquipmentCreateSchema(
        code="BAL-1",
        label="Balance du parc",
        serial_number="SN-PARC",
    ))
    path = db_path.parent / "inventaire.xlsx"
    book = openpyxl.Workbook()
    book.remove(book.active)
    _sheet(book, "Inventaire", [
        ["Code", "Désignation", "Catégorie", "N° de série", "Localisation", "Statut"],
        ["BAL-1", "Balance A", "Labo", "SN-A", "RA", "En service"],
        ["BAL-1", "Balance B", "Labo", "SN-B", "BFC", "En service"],
        ["INCONNU-9", "Peson", "Labo", "", "RA", "En service"],
    ])
    book.save(path)
    before = _counts(db_path)
    preview = finalize_summary(preview_workbook(
        path,
        [{
            "uid": 1,
            "code": "BAL-1",
            "label": "Balance du parc",
            "serial_number": "SN-PARC",
            "equipment_type": "",
            "category": "Labo",
            "notes": "",
            "domain": "",
        }],
        [],
        {"PDC", "SP"},
    ))
    assert _counts(db_path) == before
    assert len(preview["duplicate_codes_in_file"]) == 1
    assert preview["duplicate_codes_in_file"][0]["code"] == "BAL-1"
    assert len(preview["duplicate_codes_in_file"][0]["labels"]) == 2
    assert preview["summary"]["equipment_unknown"] == 1
    assert any(item["kind"] == "designation" for item in preview["designation_conflicts"])
    assert all(item["suggested_labo"] is None for item in preview["type_proposals"])
    assert EquipmentRepository().all()[0].label == "Balance du parc"


def _counts(path):
    conn = sqlite3.connect(path)
    try:
        return {
            "equipment": conn.execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0],
            "plans": conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()[0],
            "operations": conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0],
            "references": conn.execute("SELECT COUNT(*) FROM qualite_metrology_reference").fetchone()[0],
        }
    finally:
        conn.close()
