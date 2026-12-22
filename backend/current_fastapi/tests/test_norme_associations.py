"""Associations normatives et références figées, sur une base PostgreSQL jetable."""
from __future__ import annotations

from fastapi import HTTPException

from app.core.database import connect_db
from app.models.norme_referentiel import EditionWriteSchema, NormeCreateSchema, VerificationWriteSchema
from app.repositories.norme_referentiel_repository import NormeReferentielRepository
from app.services.norme_associations import (
    MISSING_PRINCIPAL,
    assert_validation_allowed,
    configuration,
    freeze_subject_references,
    read_subject_references,
    regularize_subject,
    replace_configuration,
    validation_status,
)


def _norme(code: str, title: str, edition_date: str):
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code=code, title=title))
    edition = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date=edition_date, lifecycle="publiee", declared_lifecycle="publiee"),
    )
    repository.set_reference_edition(norme["uid"], edition["uid"])
    return norme, edition


def _feuille(reference: str, code: str) -> int:
    connection = connect_db()
    try:
        connection.execute(
            """
            INSERT INTO feuilles_terrain (reference, code_feuille, norme, statut)
            VALUES (?, ?, ?, 'Brouillon')
            """,
            (reference, code, "texte historique"),
        )
        feuille_id = int(connection.execute("SELECT lastval()").fetchone()[0])
        connection.commit()
        return feuille_id
    finally:
        connection.close()


def _essai(code: str) -> int:
    connection = connect_db()
    try:
        connection.execute(
            "INSERT INTO essais (essai_code, type_essai, norme) VALUES (?, ?, ?)",
            (code, code, "texte historique"),
        )
        essai_id = int(connection.execute("SELECT lastval()").fetchone()[0])
        connection.commit()
        return essai_id
    finally:
        connection.close()


def test_pmt_association_uses_local_norme_id_and_freezes_the_company_edition(db_path):
    norme, edition = _norme("NF EN 13036-1", "Macrotexture", "2010-09-01")
    connection = connect_db()
    try:
        found = connection.execute(
            "SELECT id FROM qualite_normes WHERE canonical_code = ?",
            ("NF EN 13036-1",),
        ).fetchone()
        replace_configuration(
            connection,
            "PMT",
            principal_norme_id=int(found["id"]),
            complementary_norme_ids=[],
            procedure_ids=[],
            actor="responsable",
            justification="Association PMT de recette locale",
        )
        feuille_id = None
        connection.execute(
            """
            INSERT INTO feuilles_terrain (reference, code_feuille, norme, statut)
            VALUES ('PMT-A57-1', 'PMT', '', 'Brouillon')
            """
        )
        feuille_id = int(connection.execute("SELECT lastval()").fetchone()[0])
        frozen = freeze_subject_references(connection, "feuille", feuille_id, "PMT", "operateur")
        connection.commit()
    finally:
        connection.close()

    assert frozen["frozen"] is True
    assert frozen["missing_label"] == ""
    assert frozen["normes"][0]["norme_id"] == norme["uid"]
    assert frozen["normes"][0]["edition_id"] == edition["uid"]
    assert frozen["normes"][0]["canonical_code"] == "NF EN 13036-1"

    later = NormeReferentielRepository().create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2024-01-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    NormeReferentielRepository().set_reference_edition(norme["uid"], later["uid"])
    connection = connect_db()
    try:
        kept = read_subject_references(connection, "feuille", feuille_id)
        applications = connection.execute("SELECT COUNT(*) FROM qualite_norme_applications").fetchone()[0]
        essai_applications = connection.execute("SELECT COUNT(*) FROM qualite_essai_applications").fetchone()[0]
    finally:
        connection.close()
    assert kept["normes"][0]["edition_id"] == edition["uid"]
    assert kept["normes"][0]["edition_id"] != later["uid"]
    assert applications == 0
    assert essai_applications == 0


def test_missing_principal_allows_creation_and_blocks_validation(db_path):
    feuille_id = _feuille("PMT-A57-2", "PMT")
    connection = connect_db()
    try:
        frozen = freeze_subject_references(connection, "feuille", feuille_id, "PMT")
        connection.commit()
        status = validation_status(connection, "feuille", feuille_id)
        try:
            assert_validation_allowed(connection, "feuille", feuille_id)
        except HTTPException as exc:
            blocked = exc
        else:
            blocked = None
    finally:
        connection.close()
    assert frozen["missing_label"] == MISSING_PRINCIPAL
    assert status["allowed"] is False
    assert blocked is not None
    assert blocked.status_code == 409
    assert blocked.detail == MISSING_PRINCIPAL


def test_missing_procedure_does_not_block_validation(db_path):
    norme, edition = _norme("NF EN 933-1", "Granularité", "2012-01-01")
    connection = connect_db()
    try:
        replace_configuration(
            connection,
            "GR",
            principal_norme_id=norme["uid"],
            complementary_norme_ids=[],
            procedure_ids=[],
            actor="responsable",
            justification="Norme principale sans procédure",
        )
        essai_id = _essai("GR")
        frozen = freeze_subject_references(connection, "essai", essai_id, "GR")
        connection.commit()
        assert_validation_allowed(connection, "essai", essai_id)
    finally:
        connection.close()
    assert frozen["procedures"] == []
    assert frozen["normes"][0]["edition_id"] == edition["uid"]
    assert validation_status  # imported for the module contract


def test_historical_sheet_is_not_backfilled(db_path):
    norme, _edition = _norme("NF EN 13036-1", "Macrotexture", "2010-09-01")
    feuille_id = _feuille("PMT-HIST-1", "PMT")
    connection = connect_db()
    try:
        replace_configuration(
            connection,
            "PMT",
            principal_norme_id=norme["uid"],
            complementary_norme_ids=[],
            procedure_ids=[],
            actor="responsable",
            justification="Association après feuille historique",
        )
        historical = read_subject_references(connection, "feuille", feuille_id)
        status = validation_status(connection, "feuille", feuille_id)
        stored = connection.execute(
            "SELECT norme FROM feuilles_terrain WHERE id = ?",
            (feuille_id,),
        ).fetchone()
        connection.commit()
    finally:
        connection.close()
    assert historical["historical"] is True
    assert historical["frozen"] is False
    assert status["allowed"] is True
    assert stored["norme"] == "texte historique"


def test_pdf_availability_is_read_after_freeze(db_path):
    norme, edition = _norme("NF EN 13036-1", "Macrotexture", "2010-09-01")
    connection = connect_db()
    try:
        replace_configuration(
            connection,
            "PMT",
            principal_norme_id=norme["uid"],
            complementary_norme_ids=[],
            procedure_ids=[],
            actor="responsable",
            justification="Association avant dépôt",
        )
        feuille_id = _feuille("PMT-A57-PDF", "PMT")
        freeze_subject_references(connection, "feuille", feuille_id, "PMT")
        before = read_subject_references(connection, "feuille", feuille_id)
        connection.execute(
            """
            INSERT INTO qualite_norme_documents (
                norme_id, edition_id, label, file_name, origin, verification_status
            ) VALUES (?, ?, 'PDF', '13036.pdf', 'depot', 'reference_non_verifie')
            """,
            (norme["uid"], edition["uid"]),
        )
        after = read_subject_references(connection, "feuille", feuille_id)
        connection.commit()
    finally:
        connection.close()
    assert before["normes"][0]["documents"] == []
    assert after["normes"][0]["documents"][0]["file_name"] == "13036.pdf"
    assert after["normes"][0]["documents"][0]["consult_path"].endswith("/fichier")
    assert "C:\\" not in after["normes"][0]["documents"][0]["consult_path"]


def test_regularisation_requires_justification_and_keeps_history(db_path):
    norme, edition = _norme("NF EN 13036-1", "Macrotexture", "2010-09-01")
    feuille_id = _feuille("PMT-A57-REG", "PMT")
    connection = connect_db()
    try:
        freeze_subject_references(connection, "feuille", feuille_id, "PMT")
        regularize_subject(
            connection,
            "feuille",
            feuille_id,
            norme_id=norme["uid"],
            edition_id=edition["uid"],
            actor="responsable",
            justification="Régularisation de la norme principale",
        )
        payload = read_subject_references(connection, "feuille", feuille_id)
        connection.commit()
    finally:
        connection.close()
    assert payload["missing_principal"] is False
    assert payload["normes"][0]["edition_id"] == edition["uid"]
    assert payload["history"][-1]["action"] == "regularisation"
    assert payload["history"][-1]["justification"] == "Régularisation de la norme principale"


def test_verification_start_is_refused_and_historical_event_stays(db_path):
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 932-1", title="Échantillonnage"))
    edition = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="1996-12-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    repository.set_reference_edition(norme["uid"], edition["uid"])
    connection = connect_db()
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_verifications (
                norme_id, edition_id, reference_texte, edition_label, official_status,
                source_url, verified_by, follow_up, result
            ) VALUES (?, ?, ?, ?, 'non_verifiee', 'suivi:historique', 'Responsable', 'en_cours', 'Vérification commencée')
            """,
            (norme["uid"], edition["uid"], "NF EN 932-1", "1996-12-01"),
        )
        connection.commit()
    finally:
        connection.close()
    saved = repository.get(norme["uid"])
    assert saved["suivi_state"] == "a_verifier"
    assert any(item["operation"] == "Vérification en cours" for item in saved["suivi_journal"])
    confirmed = repository.record_verification(
        norme["uid"],
        VerificationWriteSchema(
            edition_id=edition["uid"],
            official_status="en_vigueur",
            source_name="Boutique AFNOR",
            verified_by="Responsable normes",
            follow_up="confirmee",
        ),
    )
    assert confirmed["reference_edition_id"] == edition["uid"]
    assert confirmed["suivi_state"] == "verifiee"
    assert configuration  # catalog helper remains available
