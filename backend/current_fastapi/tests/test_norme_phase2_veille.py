"""Phase 2 — la veille normative n'écrit que sur une action explicite."""
from __future__ import annotations

from pathlib import Path

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.norme_referentiel import EditionWriteSchema, NormeCreateSchema, VerificationWriteSchema
from app.repositories.norme_referentiel_repository import (
    NormeReferentielError,
    NormeReferentielRepository,
)


def _prepare(tmp_path, monkeypatch) -> Path:
    database = tmp_path / "phase2.db"
    monkeypatch.setenv("RALAB_DB_ENGINE", "sqlite")
    monkeypatch.setenv("RALAB5_DB_PATH", str(database))
    monkeypatch.delenv("RALAB_TEST_DATABASE_URL", raising=False)
    ensure_ralab5_schema(database)
    return database


def _count(database: Path, table: str) -> int:
    connection = connect_db(database)
    try:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        connection.close()


def _edition_states(database: Path) -> list:
    connection = connect_db(database)
    try:
        return connection.execute(
            "SELECT id, lifecycle, declared_lifecycle FROM qualite_norme_editions ORDER BY id"
        ).fetchall()
    finally:
        connection.close()


def test_opening_the_list_and_the_file_does_not_write(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 933-1", title="Granularité"))
    repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2012-01-15", lifecycle="a_confirmer", declared_lifecycle="publiee"),
    )
    before = (
        _count(database, "qualite_norme_verifications"),
        _count(database, "qualite_norme_decisions"),
        norme["reference_edition_id"],
    )
    listed = repository.list()
    opened = repository.get(norme["uid"])
    assert listed[0]["suivi_state"] == "a_verifier"
    assert listed[0]["reference_decision_needed"] is False
    assert listed[0]["newer_edition_pending"] is False
    assert listed[0]["official_status_source"] == "absent"
    assert opened["suivi_journal"] == []
    assert (
        _count(database, "qualite_norme_verifications"),
        _count(database, "qualite_norme_decisions"),
        repository.get(norme["uid"])["reference_edition_id"],
    ) == before


def test_imported_lifecycle_is_not_an_official_gap(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF P 11-300", title="Terrassement"))
    repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2025-01-01", lifecycle="a_confirmer", declared_lifecycle="a_confirmer"),
    )
    row = repository.get(norme["uid"])
    assert row["official_status"] == "non_verifiee"
    assert row["official_status_source"] == "absent"
    assert row["suivi_state"] == "a_verifier"
    assert row["reference_decision_needed"] is False
    assert row["newer_edition_pending"] is False


def test_verification_keeps_source_actor_and_company_reference(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 932-1", title="Échantillonnage"))
    older = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="1996-12-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    newer = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2024-03-01", lifecycle="a_confirmer", declared_lifecycle="publiee"),
    )
    repository.set_reference_edition(norme["uid"], older["uid"])
    editions_before = [tuple(row) for row in _edition_states(database)]
    documents_before = _count(database, "qualite_norme_documents")
    essais_before = _count(database, "essais")

    started = repository.record_verification(norme["uid"], VerificationWriteSchema(
        edition_id=newer["uid"],
        verified_by="Responsable normes",
        follow_up="en_cours",
    ))
    assert started["suivi_state"] == "en_cours"
    assert started["official_status_source"] == "absent"
    assert started["reference_edition_id"] == older["uid"]

    saved = repository.record_verification(norme["uid"], VerificationWriteSchema(
        edition_id=older["uid"],
        official_status="en_vigueur",
        source_name="Boutique AFNOR",
        source_url="https://exemple.afnor.test/932-1",
        verified_at="2026-11-13",
        verified_by="Responsable normes",
        observations="Notice consultée",
        follow_up="confirmee",
    ))
    assert saved["reference_edition_id"] == older["uid"]
    assert saved["reference_basis"] == "manuel"
    assert saved["suivi_state"] == "verifiee"
    assert saved["reference_decision_needed"] is False
    assert saved["newer_edition_pending"] is True
    assert saved["proposed_edition_id"] == older["uid"]
    verification = next(item for item in saved["suivi_journal"] if item["operation"] == "Vérification")
    assert verification["actor"] == "Responsable normes"
    assert verification["source"] == "Boutique AFNOR"
    assert verification["source_link"] == "https://exemple.afnor.test/932-1"
    assert verification["observations"] == "Notice consultée"
    assert verification["official_status"] == "en_vigueur"
    assert [tuple(row) for row in _edition_states(database)] == editions_before
    assert _count(database, "qualite_norme_documents") == documents_before
    assert _count(database, "essais") == essais_before


def test_confirmed_status_differs_from_the_company_decision(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 933-9", title="Bleu"))
    current = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2013-01-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    latest = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2022-06-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    repository.set_reference_edition(norme["uid"], current["uid"])
    saved = repository.record_verification(norme["uid"], VerificationWriteSchema(
        edition_id=latest["uid"],
        official_status="en_vigueur",
        source_name="Boutique AFNOR",
        source_url="https://exemple.afnor.test/933-9",
        verified_at="2026-11-13",
        verified_by="Responsable normes",
        follow_up="confirmee",
    ))
    assert saved["official_status"] == "en_vigueur"
    assert saved["official_status_source"] == "verification"
    assert saved["reference_edition_id"] == current["uid"]
    assert saved["reference_decision_needed"] is True
    assert saved["newer_edition_pending"] is False


def test_reference_decision_keeps_the_previous_history(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 1097-1", title="Micro-Deval"))
    first = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2011-01-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    second = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2023-01-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    third = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2024-01-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    repository.decide_reference_edition(norme["uid"], first["uid"], "Responsable normes", "Référence initiale", "2026-11-01")
    updated = repository.decide_reference_edition(
        norme["uid"], second["uid"], "Responsable normes", "Nouvelle édition retenue", "2026-11-13",
    )
    assert updated["reference_edition_id"] == second["uid"]
    decisions = [item for item in updated["suivi_journal"] if item["operation"] == "Décision de référence entreprise"]
    assert len(decisions) == 2
    assert {item["new_edition"] for item in decisions} == {"2011-01-01", "2023-01-01"}
    assert any(item["previous_edition"] == "Aucune" for item in decisions)
    assert any(item["previous_edition"] == "2011-01-01" and item["observations"] == "Nouvelle édition retenue" for item in decisions)
    assert _count(database, "qualite_norme_decisions") == 2
    repository.decide_reference_edition(norme["uid"], third["uid"], "Responsable normes", "Troisième choix", "2026-11-14")
    assert _count(database, "qualite_norme_decisions") == 3
    kept = repository.get(norme["uid"])
    assert any(item["new_edition"] == "2011-01-01" for item in kept["suivi_journal"])


def test_replacement_requires_a_proven_reference_and_a_second_run_adds_history(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 206+A1", title="Béton"))
    edition = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2016-01-01", lifecycle="annulee", declared_lifecycle="annulee"),
    )
    try:
        repository.record_verification(norme["uid"], VerificationWriteSchema(
            edition_id=edition["uid"],
            official_status="remplacee",
            source_name="Boutique AFNOR",
            verified_at="2026-11-13",
            verified_by="Responsable normes",
            follow_up="confirmee",
        ))
    except NormeReferentielError as exc:
        assert "remplacement" in str(exc)
    else:
        raise AssertionError("une substitution sans référence a été acceptée")
    assert _count(database, "qualite_norme_verifications") == 0
    saved = repository.record_verification(norme["uid"], VerificationWriteSchema(
        edition_id=edition["uid"],
        official_status="remplacee",
        source_name="Boutique AFNOR",
        verified_at="2026-11-13",
        verified_by="Responsable normes",
        replacement_reference="NF EN 206+A2",
        follow_up="confirmee",
    ))
    assert saved["reference_edition_id"] is None
    assert _count(database, "qualite_norme_verifications") == 1
