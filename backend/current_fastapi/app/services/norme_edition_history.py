"""Complète les éditions déjà importées sans créer de norme ni d'édition.

La désignation, la catégorie et l'objet sont relus sur la ligne d'origine.
Le cycle de vie vérifié et les essais ne sont pas touchés.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from app.services.norme_excel_import import _sheet_rows
from app.services.norme_referentiel_migration import apply_norme_referentiel_schema

SOURCE_NAME = "normes-20261020-093719.xlsx"


def _index_workbook(path: Path) -> dict[tuple[str, int], dict]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        index = {}
        for sheet in ("Normes à jour", "Normes annulées"):
            if sheet not in workbook.sheetnames:
                continue
            for record in _sheet_rows(workbook, sheet):
                index[(sheet, int(record["row"]))] = record
        return index
    finally:
        workbook.close()


def restore_edition_history(connection: sqlite3.Connection, workbook: Path) -> dict:
    """Idempotent. N'insère aucune ligne de norme ou d'édition."""
    connection.row_factory = sqlite3.Row
    apply_norme_referentiel_schema(connection)
    before_norms = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
    before_editions = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
    index = _index_workbook(workbook)
    updated = 0
    missing = 0
    now = datetime.now().isoformat(timespec="seconds")
    rows = connection.execute(
        """
        SELECT id, source_file, source_sheet, source_row, designation, category, objet, notes
        FROM qualite_norme_editions
        WHERE source_file = ? AND source_sheet IS NOT NULL AND source_row IS NOT NULL
        """,
        (SOURCE_NAME,),
    ).fetchall()
    for row in rows:
        record = index.get((row["source_sheet"], int(row["source_row"])))
        if record is None:
            missing += 1
            continue
        designation = record["title"] or None
        category = record["category"]
        objet = record["objet"]
        notes = row["notes"]
        if notes and objet and str(notes).strip() == str(objet).strip():
            notes = None
        if (
            (row["designation"] or None) == designation
            and (row["category"] or None) == category
            and (row["objet"] or None) == objet
            and (row["notes"] or None) == notes
        ):
            continue
        connection.execute(
            """
            UPDATE qualite_norme_editions
            SET designation = ?, category = ?, objet = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (designation, category, objet, notes, now, int(row["id"])),
        )
        updated += 1
    after_norms = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
    after_editions = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
    if after_norms != before_norms or after_editions != before_editions:
        raise RuntimeError("La reprise historique ne doit ni créer ni supprimer de norme ou d'édition.")
    connection.commit()
    return {
        "updated": updated,
        "missing_source": missing,
        "examined": len(rows),
        "norms": after_norms,
        "editions": after_editions,
    }
