"""Dossier documentaire. La complétude ne publie pas et ne bloque pas."""
from __future__ import annotations

import uuid

import psycopg
import pytest

from app.services.ftp_annuaire import create_catalogue
from app.services.ftp_catalogue_import import commit_catalogue_import
from app.services.ftp_dossier import record_suivi, reference_dossier
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_dossier"


def _upgrade(url: str) -> None:
    for revision in (
        "0022_ftp_organisations_sites",
        "0025_ftp_catalogue_import",
        "0027_ftp_numero",
        "0030_ftp_classification",
        "0031_ftp_rattachement",
        "0032_ftp_disponibilite",
        "0033_ftp_libelle_documentaire",
        "0034_ftp_dossier_documentaire",
    ):
        completed = _alembic(url, "upgrade", revision)
        if completed.returncode != 0:
            raise AssertionError((completed.stderr or "") + (completed.stdout or ""))


@pytest.fixture(scope="module")
def database_url():
    url = _recreate(DATABASE)
    try:
        _upgrade(url)
        yield url
    finally:
        _drop(DATABASE)


def test_le_suivi_conserve_le_detail_sans_publier_ni_bloquer(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        site_id = connection.execute("SELECT id FROM referentiel.site ORDER BY id LIMIT 1").fetchone()[0]
        catalogue = create_catalogue(
            connection,
            {"titre": "Catalogue de suivi", "sites": [site_id], "disponible": False},
            "marco@nge.fr",
        )
        saved = commit_catalogue_import(
            connection,
            catalogue["id"],
            {"references": [{
                "code": "160",
                "appellation_francaise": "GB 0/14",
                "informations": [
                    {"intitule": "Filler", "valeur": "", "unite": "%", "groupe": "constituant", "etat": "vide"},
                    {"intitule": "Compactage", "valeur": "x", "unite": "", "groupe": "essai", "etat": "renseigne"},
                ],
            }]},
            "marco@nge.fr",
        )
        reference = saved["references"][0]
        assert reference["informations"][0]["etat"] == "vide"
        assert reference["informations"][1]["valeur"] == "x"
        reference_id = reference["id"]
        before = reference_dossier(connection, reference_id)
        assert connection.execute(
            "SELECT count(*) FROM referentiel.suivi_documentaire WHERE reference_id = %s",
            (reference_id,),
        ).fetchone()[0] == 0
        assert any(line["etat"] == "a_verifier" for line in before["lignes"])
        assert before["completude_bloquante"] is False
        followed = record_suivi(
            connection,
            {
                "reference_id": reference_id,
                "nature": "rapport_essai",
                "libelle": "Rapport d'essai",
                "etat": "a_demander",
                "detail": "Demande au producteur",
                "type_evenement": "demande",
            },
            "marco@nge.fr",
        )
        line = next(item for item in followed["lignes"] if item["nature"] == "rapport_essai")
        assert line["etat"] == "a_demander"
        assert followed["historique"][0]["type"] == "demande"
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        document_id = connection.execute(
            "INSERT INTO referentiel.document (titre, origine) VALUES ('Rapport reçu', 'externe') RETURNING id"
        ).fetchone()[0]
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (
                document_id, numero, empreinte_sha256, stockage_chemin, nom_original,
                type_mime, taille_octets, depose_par
            ) VALUES (%s, 1, %s, 'rapports/recu.pdf', 'recu.pdf', 'application/pdf', 12, 'marco@nge.fr')
            RETURNING id
            """,
            (document_id, uuid.uuid4().hex + uuid.uuid4().hex),
        ).fetchone()[0]
        connection.commit()
        received = record_suivi(
            connection,
            {
                "reference_id": reference_id,
                "nature": "rapport_essai",
                "etat": "recu",
                "revision_id": revision_id,
                "detail": "Rapport déposé",
            },
            "marco@nge.fr",
        )
        received_line = next(item for item in received["lignes"] if item["nature"] == "rapport_essai")
        assert received_line["etat"] == "recu"
        assert received_line["revision_id"] == revision_id
        assert connection.execute(
            "SELECT count(*) FROM referentiel.document_lien WHERE revision_id = %s AND reference_id = %s",
            (revision_id, reference_id),
        ).fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
