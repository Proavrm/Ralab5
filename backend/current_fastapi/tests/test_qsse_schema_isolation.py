"""A inicialização QSSE não pode criar tabelas LIMS na base QSSE."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import openpyxl

from app.services.qsse_import_service import QsseImportService, WorkbookSource

LIMS_TABLES = (
    "affaires_rst",
    "demandes",
    "laboratoires",
    "campagnes",
    "interventions",
    "qualite_equipment",
)

QSSE_TABLES = (
    "qsse_import_runs",
    "qsse_records",
    "qsse_documents",
    "qsse_rex_drafts",
    "qsse_analysis_documents",
    "qsse_meetings",
)


def _table_names(path: Path) -> set[str]:
    with sqlite3.connect(path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    return {row[0] for row in rows}


def test_qsse_import_schema_stays_on_target_and_skips_lims(tmp_path: Path) -> None:
    database = tmp_path / "qsse-isolated.db"
    service = QsseImportService(database)

    status = service.status()

    assert status["db_path"] == str(database)
    assert status["run_count"] == 0
    assert status["record_count"] == 0
    names = _table_names(database)
    assert set(QSSE_TABLES) <= names
    assert set(LIMS_TABLES).isdisjoint(names)


def test_qsse_import_writes_records_without_creating_lims(tmp_path: Path) -> None:
    database = tmp_path / "qsse-import.db"
    workbook_path = tmp_path / "registre-fnc.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Registre FNC"
    sheet["A2"] = "Récit de l'événement"
    sheet["A3"] = "Fuite constatée sur le chantier témoin"
    workbook.save(workbook_path)

    summary = QsseImportService(database).import_sources(
        [WorkbookSource(path=workbook_path, source_year=2026, source_mode="live")]
    )

    assert summary["inserted_count"] == 1
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM qsse_records").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM qsse_import_runs").fetchone()[0] == 1
    assert set(LIMS_TABLES).isdisjoint(_table_names(database))
