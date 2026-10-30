"""Import des opérations historiques datées, sans écrire le parc réel."""
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.core.database import connect_db, ensure_ralab5_schema, get_db_path
from app.models.qualite import EquipmentCreateSchema, MetrologyCreateSchema, MetrologyPlanCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.equipment_inventory_reprise import inventory_path
from app.services.equipment_usability import VERDICT_BLOCKED, VERDICT_USABLE, assess_equipment
from app.services.metrology_historical_import import (
    HISTORICAL_NOTE,
    HistoricalImportError,
    apply_historical_etalonnage,
    classify_historical_rows,
    rollback_historical_import,
)
from app.services.metrology_status import (
    SITUATION_CONFORME,
    SITUATION_RESULT_MISSING,
    SITUATION_SANS_CONTROLE,
    count_situation,
    list_status,
)

TODAY = date(2026, 10, 10)
HEADERS = [
    "Code", "Désignation", "Type d'opération", "Périodicité (mois)", "Dernière date",
    "Prochaine échéance", "Organisme", "N° certificat", "Conformité", "Commentaire",
]


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "historical-import.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def _workbook(path: Path, rows: list[list]) -> Path:
    book = Workbook()
    sheet = book.active
    sheet.title = "Étalonnage"
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    book.save(path)
    book.close()
    return path


def _equipment(code, equipment_type, *, required=True):
    return EquipmentRepository().create(EquipmentCreateSchema(
        code=code,
        label=code,
        equipment_type=equipment_type,
        metrology_required=required,
    ))


def _plan(equipment_id, *, control_type="Étalonnage", months=12, mode="Externe"):
    return MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(
        control_type=control_type,
        periodicity_months=months,
        mode=mode,
    ))


def _row(code, performed, due, *, months=12, control="Étalonnage", conformity="", comment=""):
    return [code, code, control, months, performed, due, None, None, conformity, comment]


def test_import_keeps_source_due_and_is_idempotent(db_path, tmp_path):
    plate = _equipment("RA TA 024", "Tamis tôle perforée")
    cloth = _equipment("RA TA 001", "Tamis toile métallique")
    _plan(plate.uid, months=24, mode="Interne")
    _plan(cloth.uid, months=12, mode="Externe")
    source = _workbook(tmp_path / "etalonnage.xlsx", [
        _row("RA TA 024", date(2025, 9, 25), date(2027, 9, 25), months=24),
        _row("RA TA 001", date(2025, 9, 25), date(2026, 9, 25), months=12),
        ["RA TA 099", "sans date", "Étalonnage", 12, None, None, None, None, None, None],
    ])
    conn = connect_db(db_path)
    try:
        first = apply_historical_etalonnage(conn, source, batch_code="historique-test", data_only=False)
        second = apply_historical_etalonnage(conn, source, batch_code="historique-test-2", data_only=False)
        stored = conn.execute(
            """SELECT status, performed_on, valid_until, source_periodicity_months, due_date_overridden,
                      override_reason, due_origin, provider, reference, notes, import_batch
               FROM qualite_metrology WHERE equipment_id=?""",
            [plate.uid],
        ).fetchone()
        documents = conn.execute("SELECT COUNT(*) FROM qualite_metrology_documents").fetchone()[0]
        statuses = {row[0] for row in conn.execute("SELECT DISTINCT status FROM qualite_metrology")}
        plate_status = [row for row in list_status(conn, today=TODAY) if row["equipment_id"] == plate.uid][0]
        use = assess_equipment(conn, plate.uid)
        conforme = count_situation(conn, SITUATION_CONFORME, today=TODAY)
    finally:
        conn.close()
    assert first["created"] == 2
    assert second["created"] == 0
    assert second["already"] == 2
    assert stored["status"] == "Résultat non renseigné"
    assert stored["performed_on"] == "2025-09-25"
    assert stored["valid_until"] == "2027-09-25"
    assert stored["source_periodicity_months"] == 24
    assert stored["due_date_overridden"] == 0
    assert stored["override_reason"] is None
    assert stored["due_origin"] == "source"
    assert stored["provider"] is None
    assert stored["reference"] is None
    assert stored["notes"] == HISTORICAL_NOTE
    assert documents == 0
    assert statuses == {"Résultat non renseigné"}
    assert plate_status["metrology_situation"] == SITUATION_RESULT_MISSING
    assert plate_status["last_valid_until"] == "2027-09-25"
    assert plate_status["due_origin"] == "source"
    assert use["verdict"] == VERDICT_BLOCKED
    assert use["verdict"] != VERDICT_USABLE
    assert conforme == 0


def test_later_valid_operation_stays_current_and_other_rule_remains(db_path, tmp_path):
    equipment = _equipment("RA BA 003", "Balance")
    calibration = _plan(equipment.uid, months=12, mode="Externe")
    _plan(equipment.uid, control_type="Vérification", months=1, mode="Interne")
    source = _workbook(tmp_path / "etalonnage.xlsx", [
        _row("RA BA 003", date(2022, 3, 1), date(2023, 3, 1), months=12),
    ])
    conn = connect_db(db_path)
    try:
        apply_historical_etalonnage(conn, source, batch_code="historique-test", data_only=False)
    finally:
        conn.close()
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-10-01",
        valid_until="2027-10-01",
        metrology_plan_id=calibration.uid,
    ))
    conn = connect_db(db_path)
    try:
        rows = [row for row in list_status(conn, today=TODAY) if row["equipment_id"] == equipment.uid]
        use = assess_equipment(conn, equipment.uid)
        history = MetrologyRepository().for_equipment(equipment.uid)
    finally:
        conn.close()
    by_type = {row["control_type"]: row for row in rows}
    assert by_type["Étalonnage"]["metrology_situation"] == SITUATION_CONFORME
    assert by_type["Étalonnage"]["last_operation_status"] == "Valide"
    assert by_type["Vérification"]["metrology_situation"] == SITUATION_SANS_CONTROLE
    assert any(item.status == "Résultat non renseigné" for item in history)
    assert "sans contrôle" in " ".join(use["blocking_reasons"])


def test_rejected_row_writes_nothing_and_blank_type_is_not_assumed(db_path, tmp_path):
    equipment = _equipment("RA ET 002", "Étuve")
    _plan(equipment.uid, months=12, mode="Externe")
    source = _workbook(tmp_path / "etalonnage.xlsx", [
        _row("RA ET 002", date(2022, 3, 1), date(2023, 3, 1)),
        _row("RA ET 002", date(2022, 9, 19), date(2023, 9, 19), control=""),
    ])
    conn = connect_db(db_path)
    try:
        with pytest.raises(HistoricalImportError) as caught:
            apply_historical_etalonnage(conn, source, batch_code="historique-test", data_only=False)
        count = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
    finally:
        conn.close()
    assert count == 0
    assert any("type de contrôle absent" in reason for item in caught.value.rejected for reason in item["reasons"])


def test_rollback_removes_only_the_batch(db_path, tmp_path):
    cloth = _equipment("RA TA 010", "Tamis toile métallique")
    plate = _equipment("RA TA 053", "Tamis tôle perforée")
    kept = _equipment("RA ED 009", "Gammadensimètre")
    cloth_plan = _plan(cloth.uid, months=12, mode="Externe")
    plate_plan = _plan(plate.uid, months=24, mode="Interne")
    kept_plan = _plan(kept.uid, months=12, mode="Externe")
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=kept.uid,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2024-02-14",
        valid_until="2025-02-14",
        metrology_plan_id=kept_plan.uid,
        notes="opération déjà présente",
    ))
    source = _workbook(tmp_path / "etalonnage.xlsx", [
        _row("RA TA 010", date(2025, 9, 25), date(2026, 9, 25), months=12),
        _row("RA TA 053", date(2025, 9, 25), date(2027, 9, 25), months=24),
    ])
    conn = connect_db(db_path)
    try:
        before_plans = conn.execute(
            "SELECT id, control_type, mode, periodicity_months FROM qualite_metrology_plan ORDER BY id"
        ).fetchall()
        before_equipment = conn.execute(
            "SELECT id, code, equipment_type, metrology_required FROM qualite_equipment ORDER BY id"
        ).fetchall()
        before_trials = conn.execute("SELECT COUNT(*) FROM essais").fetchone()[0]
        apply_historical_etalonnage(conn, source, batch_code="historique-test", data_only=False)
        conn.execute(
            "UPDATE qualite_metrology_plan SET mode=?, periodicity_months=? WHERE id=?",
            ["Interne", 24, plate_plan.uid],
        )
        conn.commit()
        first = rollback_historical_import(conn, "historique-test", rolled_on="2026-10-10T21:00:00")
        second = rollback_historical_import(conn, "historique-test")
        after_plans = conn.execute(
            "SELECT id, control_type, mode, periodicity_months FROM qualite_metrology_plan ORDER BY id"
        ).fetchall()
        after_equipment = conn.execute(
            "SELECT id, code, equipment_type, metrology_required FROM qualite_equipment ORDER BY id"
        ).fetchall()
        remaining = conn.execute(
            "SELECT equipment_id, status, notes, import_batch FROM qualite_metrology"
        ).fetchall()
        trials = conn.execute("SELECT COUNT(*) FROM essais").fetchone()[0]
    finally:
        conn.close()
    assert first["deleted"] == 2
    assert second["already_rolled_back"] is True
    assert len(remaining) == 1
    assert remaining[0]["equipment_id"] == kept.uid
    assert remaining[0]["status"] == "Valide"
    assert remaining[0]["import_batch"] is None
    assert [tuple(row) for row in after_equipment] == [tuple(row) for row in before_equipment]
    assert trials == before_trials
    plate_after = next(row for row in after_plans if row["id"] == plate_plan.uid)
    cloth_after = next(row for row in after_plans if row["id"] == cloth_plan.uid)
    assert plate_after["control_type"] == "Étalonnage"
    assert plate_after["mode"] == "Interne"
    assert plate_after["periodicity_months"] == 24
    assert cloth_after["mode"] == "Externe"
    assert cloth_after["periodicity_months"] == 12
    assert [row["id"] for row in after_plans] == [row["id"] for row in before_plans]


def test_live_dated_rows_match_the_validated_preview():
    path = inventory_path()
    if not path.exists():
        pytest.skip("classeur source absent")
    database = get_db_path()
    ensure_ralab5_schema(database)
    conn = connect_db(database)
    try:
        operations = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
        if operations not in {1, 93}:
            pytest.skip(f"parc hors état attendu : {operations} opérations")
        preview = classify_historical_rows(conn, path)
        toile = conn.execute(
            """SELECT COUNT(*) FROM qualite_equipment
               WHERE equipment_type = 'Tamis toile métallique'"""
        ).fetchone()[0]
        tole = conn.execute(
            """SELECT COUNT(*) FROM qualite_equipment
               WHERE equipment_type = 'Tamis tôle perforée'"""
        ).fetchone()[0]
    finally:
        conn.close()
    assert preview["rejected"] == []
    assert preview["dated"] == 92
    assert preview["ready"] + preview["already"] == 92
    imported = [row for row in preview["decisions"] if row["decision"] in {"ready", "already"}]
    assert {row["control_type"] for row in imported} == {"Étalonnage"}
    families = {}
    for row in imported:
        families[row["equipment_type"]] = families.get(row["equipment_type"], 0) + 1
    assert families["Tamis toile métallique"] == 35
    assert families["Tamis tôle perforée"] == 11
    assert toile - 35 == 81
    assert tole - 11 == 13
    plates = [row for row in imported if row["equipment_type"] == "Tamis tôle perforée"]
    assert len(plates) == 11
    assert {row["performed_on"] for row in plates} == {"2025-09-25"}
    assert {row["valid_until"] for row in plates} == {"2027-09-25"}
    assert {row["source_periodicity_months"] for row in plates} == {24}
    assert families["Balance"] == 9
    assert families["Étuve"] == 3
    assert families["Gammadensimètre"] == 1
    assert families["Comparateur"] == 6
    assert families["Anneau dynamométrique"] == 4
