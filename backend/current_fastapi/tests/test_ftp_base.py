"""FTP de base à la validation d'un catalogue. Aucune reprise du catalogue SEG."""
from __future__ import annotations

import psycopg
import pytest

from app.services.ftp_annuaire import reference_etat
from app.services.ftp_catalogue_import import begin_catalogue_import, commit_catalogue_import
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_verification import product_sheet
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_base"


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
        "0035_ftp_catalogue_informations",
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


def _prepare(connection):
    connection.execute(
        """
        INSERT INTO referentiel.famille (code, libelle)
        SELECT 'bitumineux', 'Matériaux bitumineux'
        WHERE NOT EXISTS (SELECT 1 FROM referentiel.famille WHERE code = 'bitumineux')
        """
    )
    connection.execute(
        """
        INSERT INTO referentiel.categorie (famille_id, code, libelle)
        SELECT f.id, 'enrobes', 'Enrobés'
        FROM referentiel.famille f
        WHERE f.code = 'bitumineux'
          AND NOT EXISTS (
              SELECT 1 FROM referentiel.categorie c
              WHERE c.famille_id = f.id AND c.code = 'enrobes'
          )
        """
    )
    organisation_id = connection.execute(
        "SELECT id FROM referentiel.organisation ORDER BY id LIMIT 1"
    ).fetchone()[0]
    site_id = connection.execute("SELECT id FROM referentiel.site ORDER BY id LIMIT 1").fetchone()[0]
    other_site = connection.execute(
        "SELECT id FROM referentiel.site WHERE id <> %s ORDER BY id LIMIT 1",
        (site_id,),
    ).fetchone()
    connection.commit()
    return organisation_id, site_id, None if other_site is None else other_site[0]


def _reference(code, site_id):
    return {
        "code": code,
        "site_id": site_id,
        "appellation_francaise": f"BB {code}",
        "famille": "Matériaux bitumineux",
        "categorie": "Enrobés",
        "type_produit": "BB",
        "taux_recyclage": "30 %",
    }


def test_la_validation_cree_une_ftp_de_base_sans_doublon_ni_publication(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        organisation_id, site_id, _other = _prepare(connection)
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        documents = connection.execute("SELECT count(*) FROM referentiel.document").fetchone()[0]
        saved = begin_catalogue_import(connection, {
            "titre": "Catalogue de base",
            "organisation_id": organisation_id,
            "sites": [site_id],
            "informations": [{"intitule": "Note générale", "valeur": "Hors références"}],
            "references": [_reference("261", site_id)],
        }, "marco@nge.fr")
        reference = saved["references"][0]
        assert reference["produit_id"] is not None
        assert reference["version_id"] is None
        assert reference["identifiant"] == ""
        assert reference["etat"] == "FTP à demander"
        product_id = reference["produit_id"]
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        assert connection.execute("SELECT count(*) FROM referentiel.document").fetchone()[0] == documents
        assert connection.execute(
            "SELECT count(*) FROM referentiel.resultat"
        ).fetchone()[0] == 0
        suivis = connection.execute(
            "SELECT count(*) FROM referentiel.suivi_documentaire WHERE reference_id = %s",
            (reference["id"],),
        ).fetchone()[0]
        assert suivis == 11
        natures = {
            item[0]
            for item in connection.execute(
                "SELECT nature FROM referentiel.suivi_documentaire WHERE reference_id = %s",
                (reference["id"],),
            ).fetchall()
        }
        assert "rapport_essai" not in natures
        assert {"rapport_pcg", "rapport_sensibilite_eau", "rapport_ornierage", "rapport_module", "rapport_fatigue"} <= natures
        sheet = product_sheet(connection, product_id)
        assert sheet["base"] is True
        assert sheet["publiee"] is False
        assert sheet["numero_document"] == ""
        assert sheet["identifiant"] == ""
        assert sheet["resultats"] == []
        assert sheet["documents"] == []
        again = commit_catalogue_import(connection, saved["id"], {
            "references": [_reference("261", site_id)],
        }, "marco@nge.fr")
        kept = again["references"][0]
        assert kept["produit_id"] == product_id
        assert connection.execute(
            "SELECT count(*) FROM referentiel.produit WHERE id = %s",
            (product_id,),
        ).fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        assert connection.execute(
            "SELECT count(*) FROM referentiel.suivi_documentaire WHERE reference_id = %s",
            (reference["id"],),
        ).fetchone()[0] == suivis


def test_un_code_sur_un_autre_site_reste_ambigu(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        organisation_id, site_id, other_site = _prepare(connection)
        if other_site is None:
            pytest.skip("Un seul site est disponible.")
        first = begin_catalogue_import(connection, {
            "titre": "Catalogue premier site",
            "organisation_id": organisation_id,
            "sites": [site_id],
            "references": [_reference("160", site_id)],
        }, "marco@nge.fr")
        products = connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]
        with pytest.raises(FtpDocumentError, match="ambigu"):
            begin_catalogue_import(connection, {
                "titre": "Catalogue autre site",
                "organisation_id": organisation_id,
                "sites": [other_site],
                "references": [_reference("160", other_site)],
            }, "marco@nge.fr")
        connection.rollback()
        assert connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0] == products
        chosen = begin_catalogue_import(connection, {
            "titre": "Catalogue autre site confirmé",
            "organisation_id": organisation_id,
            "sites": [other_site],
            "references": [_reference("160", other_site)],
            "resolutions": [{"code": "160", "site_id": other_site, "action": "creer"}],
        }, "marco@nge.fr")
        assert chosen["references"][0]["produit_id"] != first["references"][0]["produit_id"]
        assert chosen["references"][0]["version_id"] is None


def test_la_publication_complete_la_ftp_existante(database_url, tmp_path):
    from app.services.ftp_extraction import store
    from app.services.ftp_verification import publish, save_draft
    from tests.test_ftp_extraction import _deposit, _payload

    with psycopg.connect(_native(database_url)) as connection:
        organisation_id, site_id, _other = _prepare(connection)
        saved = begin_catalogue_import(connection, {
            "titre": "Catalogue à compléter",
            "organisation_id": organisation_id,
            "sites": [site_id],
            "references": [_reference("100", site_id)],
        }, "marco@nge.fr")
        reference = saved["references"][0]
        product_id = reference["produit_id"]
        products = connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]
    revision = _deposit(database_url, tmp_path)
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as connection:
        connection.execute(
            """
            INSERT INTO referentiel.document_lien
                (revision_id, catalogue_id, reference_id, site_id, organisation_id, nature)
            VALUES (%s, %s, %s, %s, %s, 'technique')
            """,
            (revision_id, saved["id"], reference["id"], site_id, organisation_id),
        )
        connection.commit()
        stored = store(connection, revision_id, _payload(
            revision,
            produits=[{
                "temp_id": "P1",
                "designation": "BB 0/10 Maigre Reprofilage - 10% AE",
                "reference": "100",
                "famille_code": "bitumineux",
                "categorie": "enrobes",
                "fabricant": None,
                "fournisseur": None,
                "sites": [],
                "domaines_emploi": [],
                "formulations": [],
            }],
            resultats=[],
            series=[],
            laboratoires_essais=[],
            auteurs=[],
            organisations_emettrices=[],
            contradictions=[],
            avertissements=[],
        ), "marco@nge.fr")
        extraction_id = stored["extraction_id"] if isinstance(stored, dict) and stored.get("extraction_id") else connection.execute(
            "SELECT id FROM referentiel.extraction WHERE revision_id = %s ORDER BY id DESC LIMIT 1",
            (revision_id,),
        ).fetchone()[0]
        save_draft(connection, revision_id, int(extraction_id), "marco@nge.fr", {
            "famille": {"famille_code": "bitumineux", "categorie_code": "enrobes", "statut": "valide"},
            "produit": {"nom": "BB 0/10 Maigre Reprofilage - 10% AE", "action": "creer"},
            "identification": {"designation": "BB 0/10 Maigre Reprofilage - 10% AE", "reference": "100"},
            "resultats": [],
            "series": [],
            "acteurs": [],
            "formulations": [],
        })
        published = publish(connection, revision_id, int(extraction_id), "marco@nge.fr")
        assert published["produit_id"] == product_id
        assert connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0] == products
        linked = connection.execute(
            "SELECT produit_id, version_id FROM referentiel.reference_production WHERE id = %s",
            (reference["id"],),
        ).fetchone()
        assert linked[0] == product_id
        assert linked[1] == published["version_id"]


def test_un_produit_de_base_n_est_pas_une_ftp_publiee():
    assert reference_etat({"produit_id": 3, "version_id": None, "identifiant": "FTP001.01", "documents": []}) == "FTP à demander"
    assert reference_etat({"version_id": 4, "documents": [{"usage": "ftp", "statut": "traitee"}]}) == "FTP publiée"
    assert reference_etat({"documents": [{"usage": "ftp", "statut": "recue"}]}) == "FTP reçue"
    assert reference_etat({"documents": [{"usage": "ftp", "statut": "interpretee"}]}) == "En vérification"
    assert reference_etat({
        "version_id": 4,
        "documents": [{"usage": "ftp", "statut": "traitee"}, {"usage": "ftp", "statut": "recue"}],
    }) == "En cours de traitement"
