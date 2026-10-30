"""Phase 3.2 — qualification des types par famille, sans écriture automatique."""
from __future__ import annotations

import sqlite3

import openpyxl

from app.core.database import ensure_ralab5_schema
from app.models.qualite import EquipmentCreateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.equipment_inventory_reprise import build_preview, compare_code_alias, list_reprise_batches
from app.services.equipment_type_groups import (
    apply_type_group,
    apply_validated_types,
    build_type_qualification,
    plan_validated_types,
)


def _db(tmp_path, monkeypatch):
    path = tmp_path / "types.db"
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


def _row(code, label="", serial="", location="", status="En service", category=""):
    return [code, label, category, "", "", serial, "", location, "", "", "", status, "", ""]


def test_families_stay_separate_and_ambiguous_rows_are_not_grouped(tmp_path, monkeypatch):
    db_path = _db(tmp_path, monkeypatch)
    labels = {
        "TAM-1": "TAMIS 315 mm",
        "TAM-2": "TAMIS 200 mm",
        "GRI-1": "GRILLE 300x300",
        "FOND-1": "FOND 315 mm",
        "CO-1": "Comparateur",
        "SUP-1": "Support de comparateur",
        "SCIE-1": "Scie sur table",
        "MOU-1": "Moule CBR fendu",
        "MOU-2": "Moule CBR (EU)",
        "DIS-1": "Disque d'Espacement",
        "DAME-1": "Dame Proctor",
        "PLA-1": "Plaque de Portance",
        "DYN-1": "Plaque Dynamique Légère",
        "PEN-1": "Pénétromètre Dynamique Léger",
        "BAT-1": "Batteuse Pénétromètre",
        "PIE-1": "Pied a coulisse",
        "PIE-2": "Pied coulisse",
        "DUP-1": "TAMIS 315 mm",
        "NEBA-1": "NEBA",
    }
    for code, label in labels.items():
        EquipmentRepository().create(EquipmentCreateSchema(code=code, label=label, status="En service"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("TAM-1", "TAMIS 315 mm", category="Tamis"),
        _row("TAM-2", "TAMIS 200 mm", category="Tamis"),
        _row("GRI-1", "GRILLE 300x300", category="Tamis"),
        _row("FOND-1", "FOND 315 mm"),
        _row("CO-1", "Comparateur"),
        _row("SUP-1", "Support de comparateur"),
        _row("SCIE-1", "Support de comparateur"),
        _row("MOU-1", "Moule CBR fendu"),
        _row("MOU-2", "Moule CBR (EU)"),
        _row("DIS-1", "Disque d'Espacement"),
        _row("DAME-1", "Dame Proctor"),
        _row("PLA-1", "Plaque de Portance"),
        _row("DYN-1", "Plaque Dynamique Légère"),
        _row("PEN-1", "Pénétromètre Dynamique Léger"),
        _row("BAT-1", "Batteuse Pénétromètre"),
        _row("PIE-1", "Pied a coulisse"),
        _row("PIE-2", "Pied coulisse"),
        _row("DUP-1", "TAMIS 315 mm", serial="1"),
        _row("DUP-1", "Balance", serial="2"),
        _row("NEBA-1", "NEBA"),
    ])
    before = sqlite3.connect(db_path).execute("SELECT equipment_type FROM qualite_equipment").fetchall()
    report = build_type_qualification(book)
    after = sqlite3.connect(db_path).execute("SELECT equipment_type FROM qualite_equipment").fetchall()
    assert before == after
    by_id = {item["id"]: item for item in report["groups"]}
    tamis = by_id["tamis"]
    assert tamis["proposed_type"] == "Tamis"
    assert tamis["confidence"] == "moyenne"
    assert set(tamis["codes"]) == {"TAM-1", "TAM-2"}
    assert "toile" in tamis["fusion_risk"] or "tôle" in tamis["fusion_risk"]
    assert set(by_id["grille"]["codes"]) == {"GRI-1"}
    assert set(by_id["fond-tamis"]["codes"]) == {"FOND-1"}
    assert set(by_id["comparateur"]["codes"]) == {"CO-1"}
    assert any(item["code"] == "SUP-1" for item in by_id["comparateur"]["exceptions"])
    assert set(by_id["support-comparateur"]["codes"]) == {"SUP-1"}
    assert by_id["moule-cbr"]["proposed_type"] == "Moule CBR"
    assert set(by_id["moule-cbr"]["codes"]) == {"MOU-1", "MOU-2"}
    assert by_id["moule-cbr"]["new_type"] is False
    assert set(by_id["disque-espacement"]["codes"]) == {"DIS-1"}
    assert by_id["dame-compactage"]["proposed_type"] == "Dame de compactage"
    assert set(by_id["plaque-portance"]["codes"]) == {"PLA-1"}
    assert set(by_id["plaque-dynamique"]["codes"]) == {"DYN-1"}
    assert by_id["plaque-dynamique"]["model"]["catalog_key"] == ""
    assert set(by_id["penetrometre-dynamique"]["codes"]) == {"PEN-1"}
    assert by_id["penetrometre-dynamique"]["model"]["catalog_key"] == ""
    assert set(by_id["batteuse-penetrometre"]["codes"]) == {"BAT-1"}
    assert by_id["pied-coulisse"]["proposed_type"] == "Pied à coulisse"
    assert set(by_id["pied-coulisse"]["codes"]) == {"PIE-1", "PIE-2"}
    grouped = {code for group in report["groups"] for code in group["codes"]}
    assert "SCIE-1" not in grouped
    assert "DUP-1" not in grouped
    assert "NEBA-1" not in grouped
    reasons = {item["code"]: item["reason"] for item in report["individual"]}
    assert reasons["SCIE-1"] == "source différente de RaLab"
    assert "Support de comparateur" in next(item["possible_types"] for item in report["individual"] if item["code"] == "SCIE-1")
    assert reasons["DUP-1"] == "données contradictoires"
    assert reasons["NEBA-1"] == "désignation trop générique"
    assert report["summary"]["analyzed"] == report["summary"]["qualifiable"] + report["summary"]["individual"]
    assert sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0] == len(labels)


def test_group_apply_writes_only_checked_types_and_rolls_back(tmp_path, monkeypatch):
    db_path = _db(tmp_path, monkeypatch)
    first = EquipmentRepository().create(EquipmentCreateSchema(code="TAM-1", label="TAMIS 315 mm", serial_number="111", status="En service"))
    second = EquipmentRepository().create(EquipmentCreateSchema(code="TAM-2", label="TAMIS 200 mm", serial_number="222", status="Déplacé"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("TAM-1", "TAMIS 315 mm", serial="999"),
        _row("TAM-2", "TAMIS 200 mm"),
    ])
    preview = apply_type_group("tamis", [first.uid, second.uid], confirmed=False, path=book)
    assert preview["written"] is False
    assert preview["equipment_count"] == 2
    assert sqlite3.connect(db_path).execute("SELECT equipment_type FROM qualite_equipment WHERE code='TAM-1'").fetchone()[0] in (None, "")
    applied = apply_type_group("tamis", [first.uid], confirmed=True, path=book)
    assert applied["batch_code"].startswith("phase-3.2-")
    conn = sqlite3.connect(db_path)
    kept = conn.execute("SELECT equipment_type, serial_number, label, status, labo_code, metrology_required FROM qualite_equipment WHERE code='TAM-1'").fetchone()
    other = conn.execute("SELECT equipment_type, serial_number, status FROM qualite_equipment WHERE code='TAM-2'").fetchone()
    assert kept[0] == "Tamis"
    assert kept[1] == "111"
    assert kept[2] == "TAMIS 315 mm"
    assert kept[3] == "En service"
    assert kept[4] in (None, "")
    assert kept[5] in (0, None)
    assert other[0] in (None, "")
    assert other[1] == "222"
    assert other[2] == "Déplacé"
    journal = conn.execute(
        "SELECT equipment_code, old_value, new_value, confidence, suggestion_rule, batch_id FROM qualite_equipment_reprise_log WHERE decision='take_source'"
    ).fetchone()
    assert journal[0] == "TAM-1"
    assert journal[1] in (None, "")
    assert journal[2] == "Tamis"
    assert journal[3] == "moyenne"
    assert "tamis" in journal[4].lower()
    assert journal[5] == applied["batch_code"]
    conn.row_factory = sqlite3.Row
    batches = list_reprise_batches(conn)
    assert batches[0]["equipment_changed"] == 1
    assert batches[0]["values_written"] == 1
    from app.services.equipment_inventory_reprise import rollback_batch
    rollback_batch(applied["batch_code"])
    restored = conn.execute("SELECT equipment_type FROM qualite_equipment WHERE code='TAM-1'").fetchone()[0]
    assert restored in (None, "")
    assert conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()[0] == 0
    preview_after = build_preview(book)
    assert preview_after["batches"][0]["equipment_changed"] == 1


def test_hs_alias_is_probable_without_changing_code_or_status(tmp_path, monkeypatch):
    db_path = _db(tmp_path, monkeypatch)
    EquipmentRepository().create(EquipmentCreateSchema(code="2006244.0", label="Dynaplaque", status="HS", lieu="RA", serial_number=None))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("2006244", "Dynaplaque", serial="", location="RA", status="Hors service"),
    ])
    alias = compare_code_alias("2006244.0", "2006244", path=book)
    assert alias["verdict"] == "Correspondance probable forte"
    assert alias["status"] == "sémantiquement compatible"
    assert alias["designation"] == "identique"
    assert alias["written"] is False
    row = sqlite3.connect(db_path).execute("SELECT code, status, equipment_type FROM qualite_equipment").fetchone()
    assert row[0] == "2006244.0"
    assert row[1] == "HS"
    assert row[2] in (None, "")
    assert sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0] == 1


def test_validated_batch_skips_sieves_and_keeps_other_fields(tmp_path, monkeypatch):
    db_path = _db(tmp_path, monkeypatch)
    EquipmentRepository().create(EquipmentCreateSchema(code="TAM-1", label="TAMIS 315 mm", status="En service", serial_number="111"))
    EquipmentRepository().create(EquipmentCreateSchema(code="BAL-1", label="Balance", status="Déplacé", serial_number="222"))
    EquipmentRepository().create(EquipmentCreateSchema(code="ECH-1", label="Echelles", status="En service"))
    EquipmentRepository().create(EquipmentCreateSchema(code="BAT-1", label="Bâti Pesée Hyfrostatique", status="HS"))
    EquipmentRepository().create(EquipmentCreateSchema(code="NEBA-1", label="NEBA", status="En service"))
    book = _book(tmp_path / "inventaire.xlsx", [
        _row("TAM-1", "TAMIS 315 mm"),
        _row("BAL-1", "Balance"),
        _row("ECH-1", "Echelles"),
        _row("BAT-1", "Bâti Pesée Hyfrostatique"),
        _row("NEBA-1", "NEBA"),
    ])
    plan = plan_validated_types(book)
    assert plan["written"] is False
    assert plan["excluded_tamis"] == 1
    assert plan["equipment"] == 3
    assert "Tamis" not in plan["canonical_types"]
    assert "Échelles" in plan["canonical_types"]
    assert "Bâti de pesée hydrostatique" in plan["canonical_types"]
    assert sqlite3.connect(db_path).execute("SELECT equipment_type FROM qualite_equipment WHERE code='BAL-1'").fetchone()[0] in (None, "")
    applied = apply_validated_types(confirmed=True, path=book)
    assert applied["batch_code"].startswith("phase-3.2-")
    assert applied["equipment"] == 3
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT equipment_type FROM qualite_equipment WHERE code='TAM-1'").fetchone()[0] in (None, "")
    assert conn.execute("SELECT equipment_type, serial_number, status FROM qualite_equipment WHERE code='BAL-1'").fetchone() == ("Balance", "222", "Déplacé")
    assert conn.execute("SELECT equipment_type FROM qualite_equipment WHERE code='ECH-1'").fetchone()[0] == "Échelles"
    assert conn.execute("SELECT equipment_type, status FROM qualite_equipment WHERE code='BAT-1'").fetchone() == ("Bâti de pesée hydrostatique", "HS")
    assert conn.execute("SELECT equipment_type FROM qualite_equipment WHERE code='NEBA-1'").fetchone()[0] in (None, "")
    rule = conn.execute(
        "SELECT suggestion_rule FROM qualite_equipment_reprise_log WHERE equipment_code='BAT-1' AND decision='take_source'"
    ).fetchone()[0]
    assert "Bâti Pesée Hyfrostatique" in rule
    assert conn.execute(
        "SELECT COUNT(DISTINCT batch_id) FROM qualite_equipment_reprise_log WHERE decision='take_source'"
    ).fetchone()[0] == 1
    from app.services.equipment_inventory_reprise import rollback_batch
    rollback_batch(applied["batch_code"])
    assert conn.execute("SELECT equipment_type FROM qualite_equipment WHERE code='BAL-1'").fetchone()[0] in (None, "")


def test_pending_review_is_not_proposed_and_auv_needs_its_own_workbook(tmp_path, monkeypatch):
    db_path = _db(tmp_path, monkeypatch)
    EquipmentRepository().create(EquipmentCreateSchema(code="RA TA 108", label="TAMIS 315 mm", status="En service"))
    book = _book(tmp_path / "inventaire.xlsx", [_row("RA TA 108", "TAMIS 315 mm")])
    report = build_type_qualification(book)
    assert report["summary"]["pending_review"] == 1
    assert report["groups"] == []
    assert report["summary"]["qualifiable"] == 0
    from app.services.equipment_inventory_reprise import resolve_reprise_source, InventoryRepriseError
    from app.services.equipment_park_closure import pending_review_codes
    assert len(pending_review_codes()) == 50
    try:
        resolve_reprise_source("AUV")
        raised = False
    except InventoryRepriseError:
        raised = True
    assert raised is True
    scope, path = resolve_reprise_source("SP", book)
    assert scope == "SP"
    assert path == book
    row = sqlite3.connect(db_path).execute(
        "SELECT equipment_type, status, labo_code FROM qualite_equipment WHERE code='RA TA 108'"
    ).fetchone()
    assert row[0] in (None, "")
    assert row[1] == "En service"
