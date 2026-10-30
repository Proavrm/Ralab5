"""Phase 3 — reprise contrôlée de l'inventaire, sans création de matériel."""
from __future__ import annotations

import sqlite3

import openpyxl
import pytest

from app.core.database import ensure_ralab5_schema, get_db_path
from app.models.metrology_check import CheckSessionStart, CheckTemplateWrite
from app.models.qualite import EquipmentCreateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.equipment_inventory_reprise import (
    apply_reprise,
    apply_safe_phase,
    build_preview,
    compare_code_alias,
    rollback_batch,
    rollback_reprise,
)
from app.services.metrology_check_service import CheckValidationError, MetrologyCheckService


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "reprise.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def _book(path, rows):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Inventaire"
    sheet.append(["Code", "Désignation", "Catégorie", "Marque", "Modèle", "N° de série", "Date d'achat", "Localisation", "Criticité", "Etalonnage", "Fournisseur", "Statut", "Prêt", "Observations"])
    for row in rows:
        sheet.append(row)
    book.save(path)
    return path


def _row(code, label="", serial="", location="", status="En service", calibration="", supplier="", category=""):
    return [code, label, category, "", "", serial, "", location, "", calibration, supplier, status, "", ""]


def test_exact_unknown_and_duplicate_codes_do_not_create_equipment(db_path, tmp_path):
    EquipmentRepository().create(EquipmentCreateSchema(code="BAL-1", label="Balance"))
    EquipmentRepository().create(EquipmentCreateSchema(code="DUP-1", label="Masse"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("BAL-1", "Balance"),
        _row("INCONNU-1", "Dynaplaque", serial="1", status="Hors service", location="RA"),
        _row("DUP-1", "Masse A", serial="111", status="En service"),
        _row("DUP-1", "Masse B", serial="222", status="Hors service"),
    ])
    before = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0]
    preview = build_preview(book)
    after = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0]
    assert before == after == 2
    by_code = {item["code"]: item for item in preview["equipment"]}
    assert by_code["BAL-1"]["match"] == "exact"
    assert preview["summary"]["unknown_codes"] == 1
    assert preview["unknown_lines"][0]["code"] == "INCONNU-1"
    assert by_code["DUP-1"]["blocked"] is True
    assert preview["summary"]["duplicate_contradictory"] == 1
    assert sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0] == 0


def test_empty_source_is_safe_and_different_values_stay(db_path, tmp_path):
    EquipmentRepository().create(EquipmentCreateSchema(code="SER-1", label="Tamis", serial_number=None))
    EquipmentRepository().create(EquipmentCreateSchema(code="LBL-1", label="Scie sur table", serial_number="ABC"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("SER-1", "TAMIS 315 mm", serial="524121", supplier="Fournisseur A"),
        _row("LBL-1", "Support de comparateur", serial="ZZZ"),
    ])
    preview = build_preview(book)
    by_code = {item["code"]: item for item in preview["equipment"]}
    assert by_code["SER-1"]["fields"]["serial_number"]["comparison"] == "RaLab vide / source renseignée"
    assert by_code["SER-1"]["fields"]["serial_number"]["safe"] is True
    assert by_code["SER-1"]["type_confidence"] == "moyenne"
    assert by_code["SER-1"]["fields"]["equipment_type"]["safe"] is False
    assert by_code["LBL-1"]["fields"]["label"]["comparison"] == "Différent"
    assert by_code["LBL-1"]["fields"]["serial_number"]["comparison"] == "Différent"
    applied = apply_reprise([], safe_only=True, confirmed=True, path=book)
    assert applied["types_added"] == 0
    kept = EquipmentRepository().get_by_code("LBL-1") if hasattr(EquipmentRepository(), "get_by_code") else None
    conn = sqlite3.connect(db_path)
    label = conn.execute("SELECT label, serial_number FROM qualite_equipment WHERE code='LBL-1'").fetchone()
    typed = conn.execute("SELECT equipment_type FROM qualite_equipment WHERE code='SER-1'").fetchone()[0]
    serial = conn.execute("SELECT serial_number, supplier FROM qualite_equipment WHERE code='SER-1'").fetchone()
    assert label == ("Scie sur table", "ABC")
    assert typed in (None, "")
    assert serial[0] == "524121"
    assert serial[1] == "Fournisseur A"
    assert kept is None or kept.label == "Scie sur table"


def test_regional_location_is_not_a_laboratory(db_path, tmp_path):
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO laboratoires (code, nom) VALUES ('SVV', 'Chambéry')")
    conn.commit()
    conn.close()
    EquipmentRepository().create(EquipmentCreateSchema(code="RA-1", label="Grille", serial_number="1"))
    EquipmentRepository().create(EquipmentCreateSchema(code="SV-1", label="Grille", serial_number="2"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("RA-1", "Grille", serial="1", location="RA"),
        _row("SV-1", "Grille", serial="2", location="BFC"),
        _row("SV-1b", "Grille", serial="3", location="SVV"),
    ])
    EquipmentRepository().create(EquipmentCreateSchema(code="SV-1b", label="Grille", serial_number="3"))
    preview = build_preview(book)
    by_code = {item["code"]: item for item in preview["equipment"]}
    assert by_code["RA-1"]["fields"]["labo_code"]["proposal"] == ""
    assert by_code["RA-1"]["fields"]["labo_code"]["note"] == "Laboratoire à renseigner"
    assert by_code["SV-1"]["fields"]["labo_code"]["comparison"] == "Ambigu"
    assert by_code["SV-1b"]["fields"]["labo_code"]["proposal"] == "SVV"
    assert by_code["SV-1b"]["fields"]["labo_code"]["safe"] is False
    apply_reprise([
        {"equipment_id": by_code["RA-1"]["equipment_id"], "field": "labo_code", "decision": "take_source"},
        {"equipment_id": by_code["SV-1b"]["equipment_id"], "field": "labo_code", "decision": "take_source"},
    ], confirmed=True, path=book)
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT labo_code FROM qualite_equipment WHERE code='RA-1'").fetchone()[0] in (None, "")
    assert conn.execute("SELECT labo_code FROM qualite_equipment WHERE code='SV-1b'").fetchone()[0] == "SVV"


def test_one_field_journal_and_rollback(db_path, tmp_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="SER-2", label="Balance", serial_number=None, supplier=None))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("SER-2", "Balance de précision", serial="9988", supplier="Mettler"),
    ])
    preview = build_preview(book)
    item = preview["equipment"][0]
    dry = apply_reprise([
        {"equipment_id": item["equipment_id"], "field": "serial_number", "decision": "take_source"},
        {"equipment_id": item["equipment_id"], "field": "supplier", "decision": "take_source"},
    ], confirmed=False, path=book)
    assert dry["serials_added"] == 1
    assert dry["confirmed"] is False
    assert sqlite3.connect(db_path).execute("SELECT serial_number FROM qualite_equipment WHERE id=?", [equipment.uid]).fetchone()[0] in (None, "")
    apply_reprise([
        {"equipment_id": item["equipment_id"], "field": "serial_number", "decision": "take_source"},
    ], confirmed=True, path=book, applied_by=None)
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT serial_number, supplier FROM qualite_equipment WHERE id=?", [equipment.uid]).fetchone()
    assert row == ("9988", None) or row[1] in (None, "")
    assert row[0] == "9988"
    journal = conn.execute("SELECT field_name, old_value, new_value, source_file, applied_by FROM qualite_equipment_reprise_log").fetchall()
    assert journal[0][0] == "serial_number"
    assert journal[0][2] == "9988"
    assert journal[0][3] == book.name
    assert journal[0][4] is None
    rollback_reprise()
    restored = sqlite3.connect(db_path).execute("SELECT serial_number FROM qualite_equipment WHERE id=?", [equipment.uid]).fetchone()[0]
    assert restored in (None, "")


def test_validated_model_is_proposed_and_open_model_stays_unusable(db_path, tmp_path):
    service = MetrologyCheckService()
    validated = service.create_template(CheckTemplateWrite(
        name="Moule CBR fendu",
        equipment_type="Moule CBR fendu",
        catalog_key="moule_cbr",
        review_status="valide",
        items=[],
    ))
    service.validate_template(validated["uid"], [])
    waiting = service.create_template(CheckTemplateWrite(
        name="Vase Dewar",
        equipment_type="Vase Dewar",
        catalog_key="vase_dewar",
        review_status="a_valider",
        pending_points=[{"key": "masse", "label": "Tolérance de masse à valider"}],
        items=[],
    ))
    mould = EquipmentRepository().create(EquipmentCreateSchema(code="MOU-1", label="Moule"))
    dewar = EquipmentRepository().create(EquipmentCreateSchema(code="DEW-1", label="Vase"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("MOU-1", "Moule CBR fendu"),
        _row("DEW-1", "Vase Dewar"),
    ])
    preview = build_preview(book)
    by_code = {item["code"]: item for item in preview["equipment"]}
    assert by_code["MOU-1"]["type_confidence"] == "forte"
    assert by_code["MOU-1"]["model"]["operational"] is True
    assert by_code["MOU-1"]["model"]["label"] == "Modèle validé disponible"
    assert by_code["DEW-1"]["model"]["operational"] is False
    assert by_code["DEW-1"]["model"]["label"] == "Modèle existant mais À valider"
    assert by_code["DEW-1"]["model"]["review_status"] == "a_valider"
    with pytest.raises(CheckValidationError):
        service.start_session(dewar.uid, CheckSessionStart(template_id=waiting["uid"]))
    operational = {item["catalog_key"] for item in service.list_templates(operational=True)}
    assert "vase_dewar" not in operational
    assert "moule_cbr" in operational
    assert mould.uid


def test_safe_phase_writes_only_empty_unique_values_and_rolls_back(db_path, tmp_path):
    EquipmentRepository().create(EquipmentCreateSchema(code="DAME-1", label="Dame", serial_number=None, status="En service"))
    EquipmentRepository().create(EquipmentCreateSchema(code="TAM-1", label="Tamis", serial_number="111", status="En service"))
    EquipmentRepository().create(EquipmentCreateSchema(code="SER-9", label="Scie sur table", serial_number="ABC", status="Déplacé"))
    EquipmentRepository().create(EquipmentCreateSchema(code="DUP-9", label="Masse", serial_number=None, status="En service"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("DAME-1", "Dame Proctor", serial="900", supplier="ACME", status="En service", location="RA", calibration="Oui"),
        _row("TAM-1", "TAMIS 315 mm", serial="222", status="En service"),
        _row("SER-9", "Support de comparateur", serial="ABC", status="Déplacé", location="BFC"),
        _row("DUP-9", "Masse A", serial="1", status="En service"),
        _row("DUP-9", "Masse B", serial="2", status="Hors service"),
        _row("INCONNU-9", "Balance", serial="5"),
    ])
    before = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0]
    result = apply_safe_phase(path=book)
    assert result["by_field"]["equipment_type"] == 1
    assert result["by_field"]["serial_number"] == 1
    assert result["by_field"]["supplier"] == 1
    assert result["by_field"]["status"] == 0
    assert result["by_field"]["labo_code"] == 0
    assert result["by_field"]["metrology_required"] == 0
    assert result["by_field"]["label"] == 0
    assert result["by_field"]["usage_scope"] == 0
    assert {item["code"] for item in result["reviews"]} == {"DAME-1", "TAM-1", "SER-9"}
    assert all(item["field"] == "label" for item in result["reviews"])
    conn = sqlite3.connect(db_path)
    dame = conn.execute("SELECT equipment_type, serial_number, supplier, labo_code, status, metrology_required FROM qualite_equipment WHERE code='DAME-1'").fetchone()
    assert dame[0] == "Dame de compactage"
    assert dame[1] == "900"
    assert dame[2] == "ACME"
    assert dame[3] in (None, "")
    assert dame[4] == "En service"
    assert dame[5] in (0, None)
    tam = conn.execute("SELECT equipment_type, serial_number FROM qualite_equipment WHERE code='TAM-1'").fetchone()
    assert tam[0] in (None, "")
    assert tam[1] == "111"
    label = conn.execute("SELECT label, status, labo_code FROM qualite_equipment WHERE code='SER-9'").fetchone()
    assert label[0] == "Scie sur table"
    assert label[1] == "Déplacé"
    assert label[2] in (None, "")
    dup = conn.execute("SELECT serial_number FROM qualite_equipment WHERE code='DUP-9'").fetchone()[0]
    assert dup in (None, "")
    assert conn.execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0] == before
    journal = conn.execute(
        "SELECT field_name, confidence, suggestion_rule, match_method, batch_id, decision FROM qualite_equipment_reprise_log WHERE decision='take_source'"
    ).fetchall()
    assert {row[0] for row in journal} == {"equipment_type", "serial_number", "supplier"}
    typed = next(row for row in journal if row[0] == "equipment_type")
    assert typed[1] == "forte"
    assert "Dame de compactage" in typed[2]
    assert typed[3] == "code exact unique"
    assert typed[4] == result["batch_code"]
    rollback_batch(result["batch_code"])
    restored = conn.execute("SELECT equipment_type, serial_number, supplier FROM qualite_equipment WHERE code='DAME-1'").fetchone()
    assert restored[0] in (None, "")
    assert restored[1] in (None, "")
    assert restored[2] in (None, "")
    alias_before = conn.execute("SELECT code FROM qualite_equipment").fetchall()
    alias = compare_code_alias("ABSENT", "ABSENT", path=book)
    alias_after = conn.execute("SELECT code FROM qualite_equipment").fetchall()
    assert alias["written"] is False
    assert alias["verdict"] == "Correspondance non établie"
    assert alias_before == alias_after
