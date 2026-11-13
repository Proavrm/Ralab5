"""Fidélité historique des éditions et prévisualisation documentaire, sans écriture d'association."""
from __future__ import annotations

import sqlite3

from openpyxl import Workbook

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.norme_referentiel import EditionWriteSchema, NormeCreateSchema
from app.repositories.norme_referentiel_repository import (
    NormeReferentielError,
    NormeReferentielRepository,
    is_work_norm,
)
from app.services.norme_document_inventory import preview_inventory, relative_normes_path
from app.services.norme_edition_history import SOURCE_NAME, restore_edition_history


def _workbook(path):
    workbook = Workbook()
    current = workbook.active
    current.title = "Normes à jour"
    cancelled = workbook.create_sheet("Normes annulées")
    header = [
        "Indice européen", "Indice français", "Classement", "Date", "Catégorie",
        "Désignation", "Objet", "Classement documentaire", "Statut", "Révision",
    ]
    current.append(header)
    cancelled.append(header)
    current.append([
        "NF EN 13036-1", "NF EN 13036-1", "P 98", "2010-09-01", "aérodromes",
        "Méthodes d'essai", "macrotexture", "Chaussées", "A jour", "",
    ])
    cancelled.append([
        "NF EN 13036-1", "NF EN 13036-1", "P 98", "2002-01-01", "aéroports",
        "Méthodes d'essai anciennes", "macrotexture", "Chaussées", "Annulée", "",
    ])
    workbook.save(path)
    workbook.close()


def test_restore_keeps_each_edition_and_is_idempotent(tmp_path, monkeypatch):
    db_path = tmp_path / "history.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(db_path))
    ensure_ralab5_schema(db_path)
    workbook = tmp_path / "normes.xlsx"
    _workbook(workbook)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 13036-1", title="Titre de référence"))
    connection = connect_db(db_path)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_editions (
                norme_id, version_label, issue_date, lifecycle, notes,
                source_file, source_sheet, source_row, declared_lifecycle, lifecycle_verified
            ) VALUES (?, '', '2010-09-01', 'a_confirmer', 'observation conservée', ?, 'Normes à jour', 2, 'publiee', 0)
            """,
            (norme["uid"], SOURCE_NAME),
        )
        connection.execute(
            """
            INSERT INTO qualite_norme_editions (
                norme_id, version_label, issue_date, lifecycle, notes,
                source_file, source_sheet, source_row, declared_lifecycle, lifecycle_verified
            ) VALUES (?, '', '2002-01-01', 'a_confirmer', 'macrotexture', ?, 'Normes annulées', 2, 'annulee', 0)
            """,
            (norme["uid"], SOURCE_NAME),
        )
        connection.commit()
        before_norms = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
        before_editions = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
        first = restore_edition_history(connection, workbook)
        second = restore_edition_history(connection, workbook)
        rows = connection.execute(
            """
            SELECT source_sheet, designation, category, objet, notes, lifecycle, lifecycle_verified
            FROM qualite_norme_editions ORDER BY issue_date
            """
        ).fetchall()
    finally:
        connection.close()

    assert first["updated"] == 2
    assert first["norms"] == before_norms
    assert first["editions"] == before_editions
    assert second["updated"] == 0
    old, recent = rows
    assert old["designation"] == "Méthodes d'essai anciennes"
    assert old["category"] == "aéroports"
    assert old["objet"] == "macrotexture"
    assert old["notes"] is None
    assert recent["designation"] == "Méthodes d'essai"
    assert recent["category"] == "aérodromes"
    assert recent["objet"] == "macrotexture"
    assert recent["notes"] == "observation conservée"
    assert old["lifecycle"] == "a_confirmer" and recent["lifecycle_verified"] == 0
    reloaded = repository.get(norme["uid"])
    assert reloaded["title"] == "Titre de référence"


def test_reference_edition_and_families_do_not_duplicate_the_norm(tmp_path, monkeypatch):
    db_path = tmp_path / "families.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(db_path))
    ensure_ralab5_schema(db_path)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF P 98-241-1", title="Une seule norme"))
    old = repository.create_edition(norme["uid"], EditionWriteSchema(
        issue_date="2001-01-01", lifecycle="a_confirmer", declared_lifecycle="annulee",
        french_index="NF P 98-241-1", european_index=None,
    ))
    current = repository.create_edition(norme["uid"], EditionWriteSchema(
        issue_date="2010-01-01", lifecycle="a_confirmer", declared_lifecycle="publiee",
        european_index="EN 98-241-1", french_index=None,
    ))
    only_cancelled = repository.create(NormeCreateSchema(canonical_code="NF X 00-000", title="Historique seul"))
    repository.create_edition(only_cancelled["uid"], EditionWriteSchema(
        issue_date="1990-01-01", lifecycle="a_confirmer", declared_lifecycle="annulee",
    ))

    loaded = repository.get(norme["uid"])
    assert loaded["work_list"] is True
    assert loaded["reference_confirmed"] is False
    assert is_work_norm(loaded["editions"]) is True
    assert loaded["editions"][0]["european_index"] != loaded["editions"][0]["french_index"]
    confirmed = repository.set_reference_edition(norme["uid"], old["uid"])
    assert confirmed["reference_confirmed"] is True
    assert confirmed["reference_edition_id"] == old["uid"]
    assert all(item["lifecycle"] == "a_confirmer" for item in confirmed["editions"])
    classified = repository.set_familles(norme["uid"], ["bitume-enrobes", "chaussees"])
    assert [item["code"] for item in classified["familles"]] == ["bitume-enrobes", "chaussees"]
    try:
        repository.set_familles(norme["uid"], ["essais-sur-chantier"])
        raised = False
    except NormeReferentielError:
        raised = True
    assert raised
    assert repository.list() and len({item["canonical_code"] for item in repository.list()}) == 2
    historical = repository.get(only_cancelled["uid"])
    assert historical["work_list"] is False
    inventoried = {item["canonical_code"] for item in repository.inventory_norms()}
    assert "NF X 00-000" not in inventoried
    assert "NF P 98-241-1" in inventoried
    assert current["french_index"] is None
    assert current["european_index"] == "EN 98-241-1"


def test_inventory_preview_does_not_write_or_confirm_files():
    norms = [
        {"uid": 10, "canonical_code": "NF P 98-241-1", "aliases": []},
        {"uid": 20, "canonical_code": "NF EN 13249", "aliases": []},
        {"uid": 21, "canonical_code": "NF EN 13249 - A1", "aliases": []},
        {"uid": 30, "canonical_code": "NF EN 206", "aliases": ["NF EN 206/CN"]},
        {"uid": 40, "canonical_code": "XP CEN/TS 12697-52", "aliases": []},
    ]
    prefix = r"C:\Users\poste\NGE\Labo ARS - Documents\20 - Rhône-Saône\Technique\Normes"
    text = "\n".join([
        rf"{prefix}\Essais labo\Essais sur chantier\NF P 98-241-1 - compactage.pdf",
        rf"{prefix}\Bitume - Enrobés\NF P 98-241-1 - enrobe.pdf",
        rf"{prefix}\Bitume - Enrobés\NFEN12~1.PDF",
        rf"{prefix}\Géotextiles\NF EN 13249 - A1.pdf",
        rf"{prefix}\Béton\NF EN 206 A1.pdf",
        rf"{prefix}\Bitume - Enrobés\XP CEN-TS 12697-52 - vieillissement.pdf",
        rf"{prefix}\Matériel\notice de pose.pdf",
    ])
    result = preview_inventory(text, norms)
    assert result["writes"] is False
    assert result["counts"]["certaine"] == 4
    assert result["counts"]["a_confirmer"] == 1
    assert result["counts"]["non_identifie"] == 2
    certain = {item["relative_path"]: item for item in result["groups"]["certaine"]}
    chantier = certain["Essais labo\\Essais sur chantier\\NF P 98-241-1 - compactage.pdf"]
    bitume = certain["Bitume - Enrobés\\NF P 98-241-1 - enrobe.pdf"]
    assert chantier["norme_id"] == bitume["norme_id"] == 10
    assert chantier["sous_famille_code"] == "essais-sur-chantier"
    assert bitume["famille_code"] == "bitume-enrobes"
    assert chantier["edition_id"] is None
    assert chantier["verification_status"] == "reference_non_verifie"
    amendment = certain["Géotextiles\\NF EN 13249 - A1.pdf"]
    assert amendment["norme_id"] == 21
    cen = certain["Bitume - Enrobés\\XP CEN-TS 12697-52 - vieillissement.pdf"]
    assert cen["norme_id"] == 40
    assert cen["edition_id"] is None
    pending = result["groups"]["a_confirmer"][0]
    assert pending["reason"] == "amendement_non_separe"
    assert pending["norme_id"] == 30
    reasons = {item["reason"] for item in result["groups"]["non_identifie"]}
    assert reasons == {"chemin_abrege", "reference_absente"}
    assert relative_normes_path(rf"{prefix}\Béton\NF EN 206.pdf") == r"Béton\NF EN 206.pdf"
    proposed = {item["norme_id"]: item["codes"] for item in result["familles_proposees"]}
    assert "bitume-enrobes" in proposed[10]
    assert "essais-sur-chantier" not in proposed[10]
    assert "essais-labo" not in proposed[10]
    assert result["familles_enregistrees"] is False
    assert certain["Bitume - Enrobés\\NF P 98-241-1 - enrobe.pdf"]["document_kind"] == "principale"


def test_inventory_reads_iso_xp_and_keeps_abbreviated_paths_unidentified():
    prefix = r"C:\Users\poste\NGE\Labo ARS - Documents\20 - Rhône-Saône\Technique\Normes"
    norms = [
        {"uid": 1, "canonical_code": "ISO 362-3", "aliases": []},
        {"uid": 2, "canonical_code": "NF EN 1610", "aliases": []},
    ]
    text = "\n".join([
        rf"{prefix}\Chaussées\ISO 362-3 2022 - bruit.pdf",
        rf"{prefix}\Assainissement et Canalisations\XP S 70-003-5 - reseaux.pdf",
        rf"{prefix}\Assainissement et Canalisations\Extrait NF EN 1610 - largeur.pdf",
        rf"{prefix}\BITUME~1\NFEN12~1.PDF",
    ])
    result = preview_inventory(text, norms)
    certain = {item["file_name"]: item for item in result["groups"]["certaine"]}
    assert certain["ISO 362-3 2022 - bruit.pdf"]["norme_id"] == 1
    assert certain["ISO 362-3 2022 - bruit.pdf"]["document_kind"] == "principale"
    pending = result["groups"]["a_confirmer"]
    assert pending[0]["reason"] == "extrait"
    assert pending[0]["document_kind"] == "extrait"
    missing = {item["reference_lue"]: item["reason"] for item in result["groups"]["non_identifie"] if item["reference_lue"]}
    assert missing["XP S 70-003-5"] == "norme_introuvable"
    abbreviated = [item for item in result["groups"]["non_identifie"] if item["reason"] == "chemin_abrege"]
    assert abbreviated[0]["document_kind"] == "autre"
    assert abbreviated[0]["edition_id"] is None


def test_application_links_do_not_change_existing_essais(tmp_path, monkeypatch):
    db_path = tmp_path / "applications.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(db_path))
    ensure_ralab5_schema(db_path)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF P 11-300", title="GTR"))
    connection = connect_db(db_path)
    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute(
            "INSERT INTO essais (intervention_id, essai_code, type_essai, norme) VALUES (1, 'ID', 'Identification GTR', 'NF P 11-300')"
        )
        connection.commit()
        before = connection.execute("SELECT norme FROM essais").fetchone()["norme"]
        from app.services.norme_application_catalog import sync_norme_applications
        sync_norme_applications(connection)
        connection.commit()
        links = connection.execute(
            "SELECT reference_texte, norme_id, conformity FROM qualite_norme_applications WHERE essai_code = 'ID' ORDER BY reference_texte"
        ).fetchall()
        after = connection.execute("SELECT norme FROM essais").fetchone()["norme"]
        count = connection.execute("SELECT COUNT(*) FROM essais").fetchone()[0]
    finally:
        connection.close()
    assert before == after == "NF P 11-300"
    assert count == 1
    by_ref = {row["reference_texte"]: row for row in links}
    assert by_ref["NF P 11-300"]["norme_id"] == norme["uid"]
    assert by_ref["NF P 11-300"]["conformity"] == "a_verifier"
    assert by_ref["NF EN 16907-2"]["norme_id"] is None
    assert by_ref["ISO 14688-2"]["conformity"] == "a_verifier"
