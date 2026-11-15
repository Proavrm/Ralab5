"""A inicialização QSSE não cria um ficheiro SQLite nem tabelas LIMS no schema core."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from app.core.domain_connection import open_domain, use_bound_connection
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


def _postgres(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch)


def _schema_tables(schema: str) -> set[str]:
    with open_domain(schema) as connection:
        rows = connection.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = current_schema()
              AND table_type = 'BASE TABLE'
            """
        ).fetchall()
    return {str(row[0]) for row in rows}


def test_qsse_import_schema_stays_on_target_and_skips_lims(monkeypatch, tmp_path: Path) -> None:
    _postgres(monkeypatch)
    marker = tmp_path / "qsse-isolated.db"
    QsseImportService(marker).status()
    assert not marker.exists()
    assert set(QSSE_TABLES) <= _schema_tables("qsse")
    assert set(LIMS_TABLES) <= _schema_tables("core")


def test_qsse_import_writes_records_without_creating_lims(monkeypatch, tmp_path: Path) -> None:
    _postgres(monkeypatch)
    marker = tmp_path / "qsse-import.db"
    workbook_path = tmp_path / "registre-fnc.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Registre FNC"
    sheet["A2"] = "Récit de l'événement"
    sheet["A3"] = "Fuite constatée sur le chantier témoin"
    workbook.save(workbook_path)

    qsse = open_domain("qsse", rollback=True)
    try:
        with use_bound_connection(qsse):
            summary = QsseImportService(marker).import_sources(
                [WorkbookSource(path=workbook_path, source_year=2098, source_mode="live")]
            )
            assert summary["inserted_count"] == 1
            count = qsse.execute(
                "SELECT COUNT(*) FROM qsse_records WHERE source_year = ?",
                (2098,),
            ).fetchone()[0]
            assert int(count) == 1
            assert not marker.exists()
            assert set(QSSE_TABLES) <= _schema_tables("qsse")
            assert set(LIMS_TABLES) <= _schema_tables("core")
    finally:
        qsse.close()
