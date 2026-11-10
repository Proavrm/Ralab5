# -*- coding: utf-8 -*-
import shutil
import sqlite3
import tempfile
from pathlib import Path
import openpyxl

import api.import_essais_de as de
from app.core.database import get_db_path

BETA_ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_ROOT = (BETA_ROOT.parent / "RaLab5").resolve()

source_db = Path(get_db_path()).resolve()
workbook_path = (
    BETA_ROOT
    / "storage"
    / "documents"
    / "RA L1EC - Enrobés"
    / "Enrobés"
    / "Densités - PPI Réseaux vélo express.xlsx"
).resolve()

def _assert_beta_path(path: Path) -> None:
    inside_beta = path == BETA_ROOT or BETA_ROOT in path.parents
    inside_original = path == ORIGINAL_ROOT or ORIGINAL_ROOT in path.parents
    if inside_original or not inside_beta:
        raise SystemExit(f"RaLab5 Beta recusa um caminho fora da sua árvore: {path}")

_assert_beta_path(source_db)
_assert_beta_path(workbook_path)

with tempfile.TemporaryDirectory() as tmp_dir:
    temp_db = Path(tmp_dir) / "ralab3_test.db"
    shutil.copy2(source_db, temp_db)
    de.DB_PATH = temp_db

    workbook1 = openpyxl.load_workbook(workbook_path, data_only=True, read_only=True)
    result1 = de._materialize_sheet_import(
        workbook=workbook1,
        file_name="Densités - PPI Réseaux vélo express TEST.xlsx",
        file_hash="de-test-same-date",
        sheet_name="120722",
        affaire_reference="",
        affaire_nge="",
        demande_gap_days=120,
        campagne_gap_days=7,
    )
    workbook1.close()

    workbook2 = openpyxl.load_workbook(workbook_path, data_only=True, read_only=True)
    result2 = de._materialize_sheet_import(
        workbook=workbook2,
        file_name="Densités - PPI Réseaux vélo express TEST.xlsx",
        file_hash="de-test-same-date",
        sheet_name="120722 (2)",
        affaire_reference="",
        affaire_nge="",
        demande_gap_days=120,
        campagne_gap_days=7,
    )
    workbook2.close()

    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, reference, date_intervention FROM interventions WHERE id IN (?, ?) ORDER BY id",
        (result1['ids']['intervention_id'], result2['ids']['intervention_id'])
    ).fetchall()
    print({
        'first_intervention_id': result1['ids']['intervention_id'],
        'second_intervention_id': result2['ids']['intervention_id'],
        'same_intervention': result1['ids']['intervention_id'] == result2['ids']['intervention_id'],
        'created_flags': [result1['created']['intervention'], result2['created']['intervention']],
        'rows': [dict(r) for r in rows],
    })
