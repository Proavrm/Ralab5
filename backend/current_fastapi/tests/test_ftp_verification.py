"""Vérification et publication FTP. Base isolée, sans publication automatique."""
from __future__ import annotations

import pytest

import psycopg

from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_extraction import store
from app.services.ftp_verification import open_verification, publish, save_draft
from tests.test_ftp_extraction import _deposit, _payload, _value
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_verification"


def _upgrade_ftp(url: str) -> None:
    completed = _alembic(url, "upgrade", "0020_ftp_catalogue_verification")
    if completed.returncode != 0:
        raise AssertionError((completed.stderr or "") + (completed.stdout or ""))


@pytest.fixture(scope="module")
def database_url():
    url = _recreate(DATABASE)
    try:
        _upgrade_ftp(url)
        yield url
    finally:
        _drop(DATABASE)


@pytest.fixture()
def root(tmp_path):
    return tmp_path / "storage"


def _minimal(revision):
    return _payload(
        revision,
        produits=[{
            "temp_id": "P1",
            "designation": "BB 06 HYDROVIA",
            "reference": "HYDROVIA",
            "famille_code": "enrobes",
            "categorie": None,
            "fabricant": None,
            "fournisseur": None,
            "sites": [],
            "domaines_emploi": ["couche de roulement"],
            "formulations": [],
        }],
        resultats=[_value(
            parametre_code="penetrabilite",
            libelle="Pénétrabilité",
            formulation_temp_id=None,
            valeur=42,
            unite_originale="1/10 mm",
            conditions=[],
        )],
        series=[],
        laboratoires_essais=[],
        auteurs=[],
        organisations_emettrices=[],
        contradictions=[],
        avertissements=[],
    )


def test_resume_keeps_a_proposal_until_explicit_publication(database_url, root):
    revision = _deposit(database_url, root)
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as connection:
        before_lc2 = connection.execute("SELECT count(*) FROM core.laboratoires WHERE lower(code) = 'lc2'").fetchone()[0]
        saved = store(connection, revision_id, _minimal(revision), "marco@nge.fr")
        connection.commit()
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        assert opened["brouillon"] is None
        assert opened["contenu"]["famille"]["statut"] == "attente"
        assert any(item.get("categorie") == "enrobes" and item.get("statut") == "propose" for item in opened["contenu"]["famille"]["propositions"])
        assert opened["contenu"]["resultats"][0]["resolution"] == "attente"
        with pytest.raises(FtpDocumentError):
            publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        contenu = opened["contenu"]
        contenu["famille"] = {
            "extrait": "enrobes",
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": contenu["famille"]["propositions"],
        }
        contenu["produit"] = {"action": "creer", "produit_id": None, "nom": "BB 06 HYDROVIA", "origine_recyclee": True}
        contenu["resultats"][0]["resolution"] = "associe"
        contenu["resultats"][0]["parametre_code"] = "penetrabilite"
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        reloaded = open_verification(connection, revision_id, saved["extraction_id"])
        assert reloaded["brouillon"]["auteur"] == "marco@nge.fr"
        assert reloaded["contenu"]["produit"]["origine_recyclee"] is True
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        product = connection.execute(
            "SELECT nom, origine_recyclee FROM referentiel.produit WHERE id = %s",
            (published["produit_id"],),
        ).fetchone()
        version = connection.execute(
            "SELECT statut FROM referentiel.version_technique WHERE id = %s",
            (published["version_id"],),
        ).fetchone()
        frozen = connection.execute(
            """
            SELECT parametre_libelle_fige, valeur_numerique
            FROM referentiel.resultat
            WHERE version_id = %s
            """,
            (published["version_id"],),
        ).fetchone()
        after_lc2 = connection.execute("SELECT count(*) FROM core.laboratoires WHERE lower(code) = 'lc2'").fetchone()[0]
    assert published["publie"] is True
    assert product[0] == "BB 06 HYDROVIA"
    assert product[1] is True
    assert version[0] == "publiee"
    assert frozen[0] == "Pénétrabilité"
    assert float(frozen[1]) == 42
    assert after_lc2 == before_lc2


def test_une_fiche_manuelle_conserve_le_json_source(database_url):
    from app.services.ftp_verification import create_manual_sheet, save_draft
    with psycopg.connect(_native(database_url)) as connection:
        created = create_manual_sheet(connection, "marco@example.com", "Fiche manuelle")
        extraction_id = created["verification"]["extraction"]["extraction_id"]
        revision_id = created["dossier"]["revision"]["id"]
        before = connection.execute(
            "SELECT interpretation FROM referentiel.extraction WHERE id = %s",
            (extraction_id,),
        ).fetchone()[0]
        contenu = created["verification"]["contenu"]
        contenu["resultats"].append({
            "cle": "manuel-1",
            "origine_saisie": "manuelle",
            "resolution": "attente",
            "original": {"libelle": "Compacité", "valeur": "4"},
            "corrige": {},
        })
        save_draft(connection, revision_id, extraction_id, "marco@example.com", contenu)
        after = connection.execute(
            "SELECT interpretation FROM referentiel.extraction WHERE id = %s",
            (extraction_id,),
        ).fetchone()[0]
    assert created["dossier"]["statut"] == "interpretee"
    assert created["verification"]["contenu"]["origine"] == "manuelle"
    assert before["resultats"] == []
    assert after["resultats"] == []
