"""Référentiel normatif phase 1 — migration idempotente et historique des éditions."""
from __future__ import annotations

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.norme_referentiel import AliasCreateSchema, EditionUpdateSchema, EditionWriteSchema, NormeCreateSchema
from app.models.qualite import StandardCreateSchema, StandardUpdateSchema
from app.repositories.norme_referentiel_repository import NormeReferentielError, NormeReferentielRepository
from app.repositories.qualite_repository import StandardRepository, get_stats
from app.services.norme_referentiel_migration import apply_norme_referentiel_schema


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "normes.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def _standards_snapshot(path):
    connection = connect_db(path)
    try:
        return [tuple(row) for row in connection.execute("SELECT * FROM qualite_standards ORDER BY id").fetchall()]
    finally:
        connection.close()


def _insert_standard(path, **fields):
    payload = {
        "code": "NF EN 933-1",
        "title": "Essais pour déterminer les caractéristiques géométriques des granulats",
        "technical_family": "Granulats",
        "issuer": "AFNOR",
        "version": "",
        "status": "En vigueur",
        "issue_date": None,
        "notes": None,
    }
    payload.update(fields)
    columns = list(payload)
    connection = connect_db(path)
    try:
        connection.execute(
            f"INSERT INTO qualite_standards ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
            [payload[column] for column in columns],
        )
        connection.commit()
    finally:
        connection.close()


def test_migration_is_idempotent_and_leaves_legacy_rows_untouched(db_path):
    _insert_standard(db_path, status="En vigueur", version="", issue_date=None)
    _insert_standard(
        db_path,
        code="NF P 94-056",
        title="Analyse granulométrique",
        status="Obsolète",
        version="2012",
        issue_date="2012-03-01",
        notes="Note d'origine",
    )
    _insert_standard(db_path, code="NF P 94-051", title="Limites d'Atterberg", status="Projet", version=None)
    _insert_standard(db_path, code="NF EN 933-8", title="Équivalent de sable", status="En révision", version="  ")
    before = _standards_snapshot(db_path)

    connection = connect_db(db_path)
    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute(
            "INSERT INTO essais (intervention_id, essai_code, type_essai, norme) VALUES (1, 'GR', 'Granulométrie', 'NF P 94-056')"
        )
        connection.commit()
        first = apply_norme_referentiel_schema(connection)
        connection.commit()
        second = apply_norme_referentiel_schema(connection)
        connection.commit()
        essai_norme = connection.execute("SELECT norme FROM essais").fetchone()["norme"]
        edition_count = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
        norme_count = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
        supersedes = connection.execute(
            "SELECT COUNT(*) FROM qualite_norme_editions WHERE supersedes_edition_id IS NOT NULL"
        ).fetchone()[0]
    finally:
        connection.close()

    assert before == _standards_snapshot(db_path)
    assert first["created"] == 4
    assert second["created"] == 0
    assert second["skipped"] == 4
    assert edition_count == 4
    assert norme_count == 4
    assert supersedes == 0
    assert essai_norme == "NF P 94-056"

    normes = NormeReferentielRepository().list()
    by_code = {item["canonical_code"]: item for item in normes}
    vigueur = by_code["NF EN 933-1"]["editions"][0]
    assert vigueur["lifecycle"] == "publiee"
    assert vigueur["version_label"] == ""
    assert vigueur["issue_date"] is None
    assert vigueur["legacy_standard_id"] is not None

    obsolete = by_code["NF P 94-056"]["editions"][0]
    assert obsolete["lifecycle"] == "a_confirmer"
    assert obsolete["legacy_status"] == "Obsolète"
    assert obsolete["version_label"] == "2012"
    assert obsolete["issue_date"] == "2012-03-01"
    assert obsolete["notes"] == "Note d'origine"
    assert obsolete["supersedes_edition_id"] is None

    assert by_code["NF P 94-051"]["editions"][0]["lifecycle"] == "projet"
    assert by_code["NF EN 933-8"]["editions"][0]["lifecycle"] == "a_confirmer"
    assert by_code["NF EN 933-8"]["editions"][0]["version_label"] == ""


def test_same_code_is_not_merged_and_is_only_reported(db_path):
    _insert_standard(db_path, code="NF P 94-050", title="Teneur en eau", status="En vigueur")
    _insert_standard(db_path, code="NF P94-050", title="Autre libellé non équivalent", status="En vigueur")
    repository = NormeReferentielRepository()
    repository.ensure_ready()
    normes = repository.list()
    assert len(normes) == 2
    groups = repository.duplicates()
    assert len(groups) == 1
    assert {item["title"] for item in groups[0]["normes"]} == {
        "Teneur en eau",
        "Autre libellé non équivalent",
    }
    assert len(repository.list()) == 2


def test_new_edition_does_not_change_the_previous_one(db_path):
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 12697-1", title="Extraction de liant", issuer="AFNOR"))
    first = repository.create_edition(norme["uid"], EditionWriteSchema(version_label="2012", lifecycle="publiee"))
    second = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(version_label="2020", lifecycle="projet", supersedes_edition_id=first["uid"]),
    )
    again = repository.get(norme["uid"])
    stored_first = next(item for item in again["editions"] if item["uid"] == first["uid"])
    assert stored_first["lifecycle"] == "publiee"
    assert stored_first["version_label"] == "2012"
    assert stored_first["supersedes_edition_id"] is None
    assert second["supersedes_edition_id"] == first["uid"]
    assert _standards_snapshot(db_path) == []

    with pytest.raises(NormeReferentielError):
        repository.create_edition(
            norme["uid"],
            EditionWriteSchema(lifecycle="publiee", supersedes_edition_id=9999),
        )


def test_confirmed_edition_survives_a_later_legacy_update(db_path):
    created = StandardRepository().create(StandardCreateSchema(code="NF P 11-300", title="GTR", status="En vigueur"))
    repository = NormeReferentielRepository()
    repository.ensure_ready()
    migrated = repository.list()
    assert len(migrated) == 1
    edition = migrated[0]["editions"][0]
    repository.update_edition(
        migrated[0]["uid"],
        edition["uid"],
        EditionUpdateSchema(lifecycle="annulee"),
    )
    StandardRepository().update(created.uid, StandardUpdateSchema(title="Titre modifié dans l'ancien registre", status="Obsolète"))
    apply_connection = connect_db(db_path)
    try:
        apply_norme_referentiel_schema(apply_connection)
        apply_connection.commit()
    finally:
        apply_connection.close()

    refreshed = repository.get(migrated[0]["uid"])
    assert refreshed["title"] == "GTR"
    assert refreshed["editions"][0]["lifecycle"] == "annulee"
    legacy = StandardRepository().get(created.uid)
    assert legacy.title == "Titre modifié dans l'ancien registre"
    assert legacy.status == "Obsolète"


def test_legacy_endpoints_and_dashboard_counts_stay_on_qualite_standards(db_path):
    from api import qualite as qualite_api

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)

    created = client.post("/api/qualite/standards", json={
        "code": "NF P 94-093",
        "title": "Proctor",
        "status": "En révision",
        "version": "",
    })
    assert created.status_code == 201, created.text
    listed = client.get("/api/qualite/standards")
    assert listed.status_code == 200
    assert listed.json()[0]["status"] == "En révision"
    assert listed.json()[0]["code"] == "NF P 94-093"

    stats = client.get("/api/qualite/stats")
    assert stats.status_code == 200
    assert stats.json()["standards_total"] == 1

    before_migration = client.get("/api/qualite/normes")
    assert before_migration.status_code == 200
    assert before_migration.json() == []
    migration = connect_db(db_path)
    try:
        apply_norme_referentiel_schema(migration)
        migration.commit()
    finally:
        migration.close()
    normes = client.get("/api/qualite/normes")
    assert normes.status_code == 200
    body = normes.json()
    assert len(body) == 1
    assert body[0]["editions"][0]["lifecycle"] == "a_confirmer"
    assert body[0]["editions"][0]["legacy_status"] == "En révision"
    assert body[0]["editions"][0]["version_label"] == ""

    added = client.post("/api/qualite/normes", json={
        "canonical_code": "NF EN 933-9",
        "title": "Valeur au bleu",
        "technical_family": "Granulats",
    })
    assert added.status_code == 201, added.text
    norme_id = added.json()["uid"]
    edition = client.post(f"/api/qualite/normes/{norme_id}/editions", json={
        "version_label": "2022",
        "lifecycle": "publiee",
        "issue_date": "2022-01-15",
    })
    assert edition.status_code == 201, edition.text
    history = client.get(f"/api/qualite/normes/{norme_id}/editions")
    assert history.status_code == 200
    assert [item["version_label"] for item in history.json()] == ["2022"]

    alias = client.post(f"/api/qualite/normes/{norme_id}/aliases", json={
        "reference": "NF EN 933 9",
        "origin": "manuel",
    })
    assert alias.status_code == 201, alias.text
    found = client.get("/api/qualite/normes", params={"search": "933 9", "family": "Granulats"})
    assert found.status_code == 200
    assert [item["canonical_code"] for item in found.json()] == ["NF EN 933-9"]

    duplicate_alias = client.post(f"/api/qualite/normes/{norme_id}/aliases", json={
        "reference": "NF EN 933 9",
        "origin": "manuel",
    })
    assert duplicate_alias.status_code == 400

    assert client.get("/api/qualite/stats").json()["standards_total"] == 1
    referential = client.get("/api/qualite/stats").json()
    assert referential["standards_total"] == 1
    assert referential["normes_total"] == 2
    assert referential["editions_total"] == 2
    assert referential["normes_a_suivre"] == 1
    assert referential["editions_a_confirmer"] == 1
    assert get_stats()["standards_total"] == 1
    assert len(StandardRepository().all()) == 1

    removed = client.delete(f"/api/qualite/standards/{created.json()['uid']}")
    assert removed.status_code == 204
    assert client.get("/api/qualite/standards").json() == []
    assert len(client.get("/api/qualite/normes").json()) == 2


def test_excel_preview_stores_workbook_without_creating_norms(db_path, tmp_path, monkeypatch):
    from io import BytesIO

    from openpyxl import Workbook

    from api import qualite as qualite_api

    monkeypatch.setattr(qualite_api, "PROJECT_ROOT", tmp_path)
    book = Workbook()
    sheet = book.active
    sheet.title = "Normes"
    sheet.append(["Code", "Titre", "Organisme"])
    sheet.append(["NF EN 933-1", "Granulats", "AFNOR"])
    buffer = BytesIO()
    book.save(buffer)

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    before = len(client.get("/api/qualite/normes").json())

    response = client.post(
        "/api/qualite/normes/import-excel/preview",
        files={"file": (
            "normes labo.xlsx",
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["original_name"] == "normes labo.xlsx"
    assert body["sheets"][0]["headers"][:3] == ["Code", "Titre", "Organisme"]
    assert body["sheets"][0]["sample_rows"][0][0] == "NF EN 933-1"
    assert len(client.get("/api/qualite/normes").json()) == before
    assert (tmp_path / "storage" / "qualite" / "normes-import" / "latest-preview.json").is_file()

    rejected = client.post(
        "/api/qualite/normes/import-excel/preview",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert rejected.status_code == 400


def test_address_file_is_stored_without_creating_norms(db_path, tmp_path, monkeypatch):
    from api import qualite as qualite_api

    monkeypatch.setattr(qualite_api, "PROJECT_ROOT", tmp_path)
    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    before = len(client.get("/api/qualite/normes").json())

    response = client.post(
        "/api/qualite/normes/import-adresse",
        files={"file": ("adresse.txt", "S:\\Labo\\Bureau\\Normes\\Normes\n".encode("utf-8"), "text/plain")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["original_name"] == "adresse.txt"
    assert "S:\\Labo\\Bureau\\Normes\\Normes" in body["text"]
    assert len(client.get("/api/qualite/normes").json()) == before
    assert (tmp_path / "storage" / "qualite" / "normes-import" / "adresse-latest.json").is_file()


def test_edition_update_keeps_the_other_edition_and_exposes_import_trace(db_path):
    from api import qualite as qualite_api

    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(
        canonical_code="NF EN 1097-1",
        title="Résistance à l'usure",
        technical_family="Granulats",
    ))
    first = repository.create_edition(norme["uid"], EditionWriteSchema(
        issue_date="2011-03-01",
        lifecycle="a_confirmer",
        notes="Partie 1",
        european_index="NF EN 1097-1",
        classification_code="P 18-650-1",
        documentary_class="Granulats",
        declared_lifecycle="publiee",
        replacement_note="A jour",
    ))
    second = repository.create_edition(norme["uid"], EditionWriteSchema(
        issue_date="2020-06-01",
        lifecycle="a_confirmer",
        notes="Partie 1, édition suivante",
        declared_lifecycle="annulee",
        cancellation_date_text="Juin 2021",
    ))
    updated = repository.update_edition(
        norme["uid"],
        first["uid"],
        EditionUpdateSchema(notes="Partie 1 corrigée", lifecycle="a_confirmer"),
    )
    assert updated["notes"] == "Partie 1 corrigée"
    assert updated["lifecycle"] == "a_confirmer"
    assert updated["lifecycle_verified"] == 0
    assert updated["declared_lifecycle"] == "publiee"
    stored = repository.get(norme["uid"])
    untouched = next(item for item in stored["editions"] if item["uid"] == second["uid"])
    assert untouched["notes"] == "Partie 1, édition suivante"
    assert untouched["declared_lifecycle"] == "annulee"
    assert untouched["cancellation_date_text"] == "Juin 2021"
    assert untouched["updated_at"] == second["updated_at"]

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    body = client.get(f"/api/qualite/normes/{norme['uid']}").json()
    edition = next(item for item in body["editions"] if item["uid"] == first["uid"])
    assert edition["european_index"] == "NF EN 1097-1"
    assert edition["classification_code"] == "P 18-650-1"
    assert edition["documentary_class"] == "Granulats"
    assert edition["replacement_note"] == "A jour"
    assert "source_sheet" in edition
    assert "source_row" in edition
    assert edition["issue_date"] == "2011-03-01"


def test_technician_confirms_status_and_document_address(db_path):
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 933-1", title="Granulats"))
    edition = repository.create_edition(norme["uid"], EditionWriteSchema(
        issue_date="2012-01-01",
        lifecycle="a_confirmer",
        declared_lifecycle="publiee",
    ))
    connection = connect_db(db_path)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_documents (
                norme_id, label, location, relative_path, file_name,
                verification_status, document_kind, origin, reference_texte
            ) VALUES (?, ?, ?, ?, ?, 'reference_non_verifie', 'principale', 'inventaire', ?)
            """,
            (
                norme["uid"],
                "NF EN 933-1.pdf",
                r"Granulats - GNT\NF EN 933-1.pdf",
                r"Granulats - GNT\NF EN 933-1.pdf",
                "NF EN 933-1.pdf",
                "NF EN 933-1",
            ),
        )
        connection.commit()
        document_id = connection.execute("SELECT id FROM qualite_norme_documents").fetchone()[0]
    finally:
        connection.close()

    row = next(item for item in repository.list() if item["uid"] == norme["uid"])
    assert row["document_paths"] == [r"Granulats - GNT\NF EN 933-1.pdf"]
    assert row["document_state"] == "reference_non_verifie"
    assert row["official_status"] == "non_verifiee"

    confirmed = repository.set_manual_status(norme["uid"], "en_vigueur")
    assert confirmed["official_status"] == "en_vigueur"
    stored_edition = next(item for item in confirmed["editions"] if item["uid"] == edition["uid"])
    assert stored_edition["lifecycle"] == "a_confirmer"
    assert stored_edition["lifecycle_verified"] == 0
    assert stored_edition["declared_lifecycle"] == "publiee"

    checked = repository.set_document_status(norme["uid"], document_id, "verifie")
    assert checked["verification_status"] == "verifie"
    assert checked["relative_path"] == r"Granulats - GNT\NF EN 933-1.pdf"
    after = next(item for item in repository.list() if item["uid"] == norme["uid"])
    assert after["document_state"] == "verifie"

    repository.set_document_status(norme["uid"], document_id, "adresse_incorrecte")
    refused = next(item for item in repository.list() if item["uid"] == norme["uid"])
    assert refused["document_state"] == "adresse_incorrecte"
    assert refused["document_paths"] == [r"Granulats - GNT\NF EN 933-1.pdf"]
