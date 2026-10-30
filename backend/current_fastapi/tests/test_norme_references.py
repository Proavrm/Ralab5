"""Références complémentaires, chemins documentaires et édition de référence."""
from __future__ import annotations

import pytest

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.norme_referentiel import EditionWriteSchema, NormeCreateSchema
from app.repositories.norme_referentiel_repository import NormeReferentielError, NormeReferentielRepository
from app.services.norme_document_path import full_windows_path, interpret_pasted_path
from app.services.norme_reference_links import classify_reference


def test_registered_codes_are_typed_without_creating_a_parent():
    assert classify_reference("NF EN 1997 - 1") == {"role": "norme", "parent_reference": None}
    assert classify_reference("NF EN 1997 - 2") == {"role": "norme", "parent_reference": None}
    assert classify_reference("NF EN 1997 - 1 / A1") == {
        "role": "amendement",
        "parent_reference": "NF EN 1997 - 1",
    }
    assert classify_reference("NF EN 1997 - 1 - NA") == {
        "role": "annexe_nationale",
        "parent_reference": "NF EN 1997 - 1",
    }
    assert classify_reference("NF EN 12697 - 22+A1")["role"] == "amendement"
    assert classify_reference("NF EN 12697 - 22 / IN1")["role"] == "consolidee"
    assert classify_reference("NF EN ISO 22476-2 COMPIL1") == {
        "role": "consolidee",
        "parent_reference": "NF EN ISO 22476-2",
    }
    assert classify_reference("NF EN 206 +A2/ CN")["role"] == "annexe_nationale"
    assert classify_reference("NF EN 1097 - 10")["role"] == "norme"
    assert classify_reference("NF EN 1936")["role"] == "norme"


def test_pasted_windows_path_keeps_the_relative_folder_and_the_file_name():
    pasted = (
        r"C:\Users\utilisateur\NGE\Labo ARS - Documents\20 - Rhône-Saône"
        r"\Technique\Normes\Granulats - GNT\NF EN 933-1.pdf"
    )
    parsed = interpret_pasted_path(pasted, None)
    assert parsed["ok"] is True
    assert parsed["relative_path"] == r"Granulats - GNT\NF EN 933-1.pdf"
    assert parsed["file_name"] == "NF EN 933-1.pdf"
    bitume = interpret_pasted_path(
        r"D:\Labo\Normes\Bitume - Enrobés\NF EN 12697-1 - Mélanges Bitumineux - Teneur en liant soluble.pdf",
        None,
    )
    assert bitume["relative_path"].startswith("Bitume - Enrobés\\")
    root = r"C:\Users\utilisateur\NGE\Labo ARS - Documents\20 - Rhône-Saône\Technique\Normes"
    joined = full_windows_path(root, parsed["relative_path"])
    assert joined["ok"] is True
    assert joined["path"] == pasted
    assert joined["path"].count("\\Normes\\") == 1
    assert '"' not in joined["path"]
    assert full_windows_path(None, parsed["relative_path"])["reason"] == "root_missing"
    refused = interpret_pasted_path(r"C:\temp\hors-norme.pdf", root)
    assert refused["ok"] is False


def test_links_keep_each_reference_and_do_not_invent_one_from_a_file_name(tmp_path, monkeypatch):
    path = tmp_path / "references.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    repository = NormeReferentielRepository()
    base = repository.create(NormeCreateSchema(canonical_code="NF EN 12697 - 22", title="Orniérage"))
    amended = repository.create(NormeCreateSchema(canonical_code="NF EN 12697 - 22+A1", title="Orniérage amendé"))
    consolidated = repository.create(NormeCreateSchema(canonical_code="NF EN 12697 - 22 / IN1", title="Présentation"))
    amendment = repository.create(NormeCreateSchema(canonical_code="NF EN 1997 - 1 / A1", title="Amendement"))
    annex = repository.create(NormeCreateSchema(canonical_code="NF EN 1997 - 1 - NA", title="Annexe"))
    other = repository.create(NormeCreateSchema(canonical_code="NF EN 1997 - 2", title="Eurocode 7-2"))
    repository.create_edition(amended["uid"], EditionWriteSchema(issue_date="2007-09-01", lifecycle="a_confirmer"))
    repository.create_edition(amended["uid"], EditionWriteSchema(issue_date="2023-12-01", lifecycle="a_confirmer"))
    repository.create_edition(base["uid"], EditionWriteSchema(issue_date="2020-02-02", lifecycle="a_confirmer"))

    loaded_amendment = repository.get(amendment["uid"])
    loaded_annex = repository.get(annex["uid"])
    loaded_other = repository.get(other["uid"])
    loaded_amended = repository.get(amended["uid"])
    loaded_consolidated = repository.get(consolidated["uid"])
    assert loaded_amendment["reference_role"] == "amendement"
    assert loaded_amendment["parent_reference"] == "NF EN 1997 - 1"
    assert loaded_amendment["parent_norme_id"] is None
    assert loaded_annex["reference_role"] == "annexe_nationale"
    assert loaded_annex["parent_reference"] == "NF EN 1997 - 1"
    assert loaded_other["reference_role"] == "norme"
    assert loaded_other["parent_reference"] is None
    assert loaded_amended["parent_norme_id"] == base["uid"]
    assert len(loaded_amended["editions"]) == 2
    assert loaded_consolidated["reference_role"] == "consolidee"
    assert loaded_consolidated["parent_norme_id"] == base["uid"]

    before = len(repository.list())
    repository.register_document_path(
        base["uid"],
        r"C:\Labo\Normes\Bitume - Enrobés\NF EN 12697-22+A1.pdf",
    )
    assert len(repository.list()) == before
    document = repository.get(base["uid"])["documents"][0]
    assert document["file_name"] == "NF EN 12697-22+A1.pdf"
    assert document["document_kind"] == "amendement"
    assert document["verification_status"] == "reference_non_verifie"
    assert document["edition_id"] is None
    assert document["reference_texte"] == "NF EN 12697 - 22"

    edition = loaded_amended["editions"][0]
    second = repository.register_document_path(
        amended["uid"],
        r"C:\Labo\Normes\Bitume - Enrobés\NF EN 12697-22 texte.pdf",
        edition["uid"],
    )
    assert second["edition_id"] == edition["uid"]
    again = repository.register_document_path(
        amended["uid"],
        r"C:\Labo\Normes\Bitume - Enrobés\NF EN 12697-22 texte.pdf",
    )
    assert again["uid"] == second["uid"]
    assert len(repository.get(amended["uid"])["documents"]) == 1
    with pytest.raises(NormeReferentielError):
        repository.register_document_path(base["uid"], r"C:\temp\note.pdf")
    assert repository.get(other["uid"])["documents"] == []
    connection = connect_db(path)
    try:
        assert connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0] == before
        assert connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0] == 3
    finally:
        connection.close()
