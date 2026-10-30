"""Prévisualisation de l'import Excel. N'écrit pas dans la base de travail."""
from __future__ import annotations

import sqlite3
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

from app.core.database import connect_db, ensure_ralab5_schema
from app.services.norme_excel_import import apply_norme_plan, plan_norme_workbook

WORKBOOK = Path(__file__).resolve().parents[3] / "storage" / "qualite" / "normes-import" / "normes-20261020-093719.xlsx"


def _workbook_bytes() -> bytes:
    book = Workbook()
    cobaz = book.active
    cobaz.title = "Liste norme COBAZ"
    cobaz.append(["NF EN 12697-11"])
    current = book.create_sheet("Normes à jour")
    current.append(["LISTES DES NORMES INFORMATISEES"])
    current.append(["Nouvelles normes"])
    current.append([
        "Indice Norme Européenne", "Indice Norme Française", "Classement", "Date",
        "Catégorie", "Norme", "Objet", "Classement",
        "Norme à jour. Si, non, nom de la nouvelle norme", "Date projet de révision de norme",
    ])
    current.append(["", "", "", "", "", "", "", "dans : S:\\Labo\\Bureau\\Normes\\Normes"])
    current.append([
        "NF EN 12697 - 11", "NF EN 12697-11", "P 98 - 818 - 11", "2020-02-01",
        "Enrobés", "Affinité", "Partie 11", "Bitume - Enrobés", "A jour", "-",
    ])
    current.append([
        "NF EN 12697 - 11", "NF EN 12697-11", "P 98 - 818 - 11", "2020-02-01",
        "Enrobés", "Affinité", "Partie 11", "Bitume - Enrobés", "A jour", "-",
    ])
    current.append([
        "", "FD P 18 - 542", "P 18 - 542", "2023-05-01",
        "Granulats", "Alcali-réaction", "", "Granulats - GNT", "A jour", "-",
    ])
    cancelled = book.create_sheet("Normes annulées")
    cancelled.append([""])
    cancelled.append([""])
    cancelled.append([
        "Indice Norme Européenne", "Indice Norme Française", "Classement", "Date ",
        "Catégorie", "Norme", "Objet", "Classement",
        "Norme à jour. Si, non, nom de la nouvelle norme", "Date projet de révision de norme",
    ])
    cancelled.append(["", "", "", "", "", "", "", "dans : S:\\Labo\\Bureau\\Normes\\Normes"])
    cancelled.append([
        "", "FD P 18 - 542", "P 18 - 542", "2015-06-01",
        "Granulats", "Alcali-réaction", "", "Granulats - GNT",
        "ANNULEE EN Novembre 2017 et remplacée par FD P 18 - 542 de Novembre 2017", "-",
    ])
    cancelled.append([
        "NF EN 12697 - 13", "x", "P 98 - 818 - 13", "2017-11-01",
        "Enrobés", "Température", "", "Bitume - Enrobés",
        "A jour mais REMPLACE partiellement par NF EN ISO 22475 - 1", "-",
    ])
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_plan_groups_editions_without_writing(tmp_path, monkeypatch):
    path = tmp_path / "normes.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    connection = connect_db(path)
    try:
        before = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
        plan = plan_norme_workbook(_workbook_bytes(), connection, source_name="exemple.xlsx")
        after = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
    finally:
        connection.close()

    assert before == after == 0
    assert plan["writes"] is False
    assert plan["reconciliation"]["balanced"] is True
    assert plan["counts"]["importable_norms"] == 3
    assert plan["counts"]["importable_editions"] == 4
    assert plan["counts"]["typographic_duplicates"] == 1
    assert plan["counts"]["cobaz_matched"] == 1
    assert plan["counts"]["to_create"] == 3
    assert plan["counts"]["verified_lifecycles"] == 0
    grouped = {item["normalized"]: item for item in plan["norms"]}
    alkali = grouped["FDP18542"]
    assert len(alkali["editions"]) == 2
    assert {edition["declared_lifecycle"] for edition in alkali["editions"]} == {"publiee", "annulee"}
    assert {edition["lifecycle"] for edition in alkali["editions"]} == {"a_confirmer"}
    assert all(edition["lifecycle_verified"] is False for edition in alkali["editions"])
    assert all(edition["supersedes_edition_id"] is None for edition in alkali["editions"])
    assert alkali["editions"][1]["replacement_reference"] == "FD P 18 - 542"
    assert alkali["editions"][1]["cancellation_date_text"] == "Novembre 2017"
    assert "2017-11-01" not in (alkali["editions"][1]["cancellation_date_text"] or "")
    assert "P 18 - 542" in alkali["classification_codes"]
    assert all(alias["reference"] != "P 18 - 542" for alias in alkali["aliases"])
    partial = grouped["NFEN1269713"]
    assert partial["editions"][0]["signals"] == ["remplacement_partiel"]
    assert partial["aliases"] == []
    assert partial["editions"][0]["classification_code"] == "P 98 - 818 - 13"
    affinity = grouped["NFEN1269711"]
    assert affinity["cobaz"] is True
    assert any(alias["reference"] == "NF EN 12697-11" and alias["needs_confirmation"] is False for alias in affinity["aliases"])
    assert all(alias["reference"] != "P 98 - 818 - 11" for alias in affinity["aliases"])


def test_apply_is_idempotent_on_a_temporary_database(tmp_path, monkeypatch):
    path = tmp_path / "normes.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    connection = connect_db(path)
    try:
        plan = plan_norme_workbook(_workbook_bytes(), connection, source_name="exemple.xlsx")
        first = apply_norme_plan(connection, plan)
        second = apply_norme_plan(connection, plan)
        norms = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
        editions = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
        supersedes = connection.execute(
            "SELECT COUNT(*) FROM qualite_norme_editions WHERE supersedes_edition_id IS NOT NULL"
        ).fetchone()[0]
        spelling = connection.execute(
            "SELECT COUNT(*) FROM qualite_norme_aliases WHERE reference = 'NF EN 12697-11'"
        ).fetchone()[0]
        classement = connection.execute(
            "SELECT COUNT(*) FROM qualite_norme_aliases WHERE reference = 'P 98 - 818 - 11'"
        ).fetchone()[0]
        verified = connection.execute(
            "SELECT COUNT(*) FROM qualite_norme_editions WHERE lifecycle <> 'a_confirmer' OR lifecycle_verified <> 0"
        ).fetchone()[0]
        cobaz = connection.execute("SELECT COUNT(*) FROM qualite_normes WHERE cobaz_listed = 1").fetchone()[0]
        standards = connection.execute("SELECT COUNT(*) FROM qualite_standards").fetchone()[0]
    finally:
        connection.close()

    assert first == {"norms": 3, "editions": 4, "skipped": 0}
    assert second["norms"] == 0
    assert second["editions"] == 0
    assert norms == 3
    assert editions == 4
    assert supersedes == 0
    assert spelling == 1
    assert classement == 0
    assert verified == 0
    assert cobaz == 1
    assert standards == 0


def test_document_location_can_change_without_losing_the_link(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api import qualite as qualite_api

    path = tmp_path / "normes.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    created = client.post("/api/qualite/normes", json={"canonical_code": "NF EN 933-1", "title": "Granulats"})
    norme_id = created.json()["uid"]
    document = client.post(f"/api/qualite/normes/{norme_id}/documents", json={
        "label": "PDF",
        "location": "S:\\Labo\\Bureau\\Normes\\Normes",
    })
    assert document.status_code == 201, document.text
    document_id = document.json()["uid"]
    moved = client.put(f"/api/qualite/normes/{norme_id}/documents/{document_id}", json={
        "location": "D:\\Qualite\\Normes",
    })
    assert moved.status_code == 200, moved.text
    assert moved.json()["uid"] == document_id
    assert moved.json()["norme_id"] == norme_id
    assert moved.json()["location"] == "D:\\Qualite\\Normes"
    fetched = client.get(f"/api/qualite/normes/{norme_id}")
    assert fetched.json()["documents"][0]["location"] == "D:\\Qualite\\Normes"


def test_real_workbook_plan_does_not_touch_the_working_database():
    if not WORKBOOK.is_file():
        return
    working = Path(__file__).resolve().parents[1] / "data" / "ralab5.db"
    before = working.stat().st_mtime_ns
    connection = sqlite3.connect(str(working))
    connection.execute("PRAGMA query_only = ON")
    try:
        plan = plan_norme_workbook(WORKBOOK, connection)
        assert connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0] == 538
        assert connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0] == 747
        assert connection.execute("SELECT COUNT(*) FROM essais").fetchone()[0] == 60
    finally:
        connection.close()
    assert working.stat().st_mtime_ns == before
    assert plan["writes"] is False
    assert plan["reconciliation"]["balanced"] is True
    assert plan["counts"]["cobaz"] == 24
    assert plan["counts"]["cobaz_unmatched"] == 0
    assert plan["counts"]["importable_norms"] == 538
    assert plan["counts"]["importable_editions"] == 747
    assert plan["counts"]["to_create"] == 0
    assert plan["counts"]["to_complete"] == 538
    assert plan["counts"]["verified_lifecycles"] == 0
    assert plan["counts"]["importable_editions"] > 0
    assert plan["counts"]["importable_editions"] == plan["reconciliation"]["parts"]["importable_editions"]
    cases = {item["normalized"]: item for item in plan["cases"]}
    compact = next(item for item in cases["NFEN1269710"]["importable_editions"] if item["issue_date"] == "2017-12-01")
    assert {source["row"] for source in compact["sources"]} == {58, 103}
    diametral = next(item for item in cases["NFP982323"]["importable_editions"] if item["issue_date"] == "2001-09-01")
    assert {(source["sheet"], source["row"]) for source in diametral["sources"]} == {("Normes à jour", 381), ("Normes annulées", 288)}
    distillation = cases["NFEN13358"]
    assert all(item["issue_date"] != "2019-07-01" for item in distillation["importable_editions"])
    assert {row["row"] for row in distillation["contradiction_rows"]} == {167, 139}
    assert all(alias["reference"] != code for item in plan["norms"] for code in item["classification_codes"] for alias in item["aliases"])
