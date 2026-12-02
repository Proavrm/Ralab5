"""Référentiel des organisations, sites et catalogues. Base isolée."""
from __future__ import annotations

import pytest

import psycopg

from app.services.ftp_annuaire import (
    add_reference,
    apply_complement,
    create_catalogue,
    link_document,
    load_initial_plants,
    search_fiches,
    site_sheet,
)
from app.services.ftp_document_depot import FtpDocumentError
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_annuaire"


def _upgrade(url: str) -> None:
    for revision in ("0022_ftp_organisations_sites", "0025_ftp_catalogue_import", "0027_ftp_numero"):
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


def test_le_chargement_des_centrales_est_reproductible_et_documentaire(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        assert connection.execute("SELECT count(*) FROM referentiel.site").fetchone()[0] == 18
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == 0
        assert connection.execute(
            "SELECT count(*) FROM referentiel.organisation WHERE lower(nom) = 'styrelf' OR lower(sigle) = 'styrelf'"
        ).fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM referentiel.site WHERE lower(nom) = 'styrelf'").fetchone()[0] == 0
        besancon = connection.execute(
            "SELECT organisation_id FROM referentiel.site WHERE nom = 'Besançon Enrobés'"
        ).fetchone()
        assert besancon[0] is None
        assert connection.execute(
            """
            SELECT count(*) FROM referentiel.site_organisation lien
            JOIN referentiel.site site ON site.id = lien.site_id
            WHERE site.nom = 'Besançon Enrobés'
            """
        ).fetchone()[0] == 0
        sec = connection.execute(
            "SELECT nom, raison_sociale, sigle, adresse FROM referentiel.organisation WHERE sigle = 'SEC'"
        ).fetchone()
        assert sec[0] == "Société des Enrobés Clermontois"
        assert sec[1] == "Société des Enrobés Clermontois"
        assert sec[3] == ""
        capacity = connection.execute(
            """
            SELECT info.valeur, info.unite, info.portee, info.source_date
            FROM referentiel.site_information info
            JOIN referentiel.site site ON site.id = info.site_id
            WHERE site.nom = 'Varennes-sur-Morge' AND info.code = 'capacite'
            """
        ).fetchone()
        assert capacity[0] == "250"
        assert capacity[1] == "t/h"
        assert capacity[2] == "documentaire"
        assert str(capacity[3]) == "2023-11-30"
        seg = connection.execute(
            """
            SELECT info.portee, info.source_date, org.adresse, site.adresse
            FROM referentiel.site site
            JOIN referentiel.organisation org ON org.id = site.organisation_id
            JOIN referentiel.site_information info ON info.site_id = site.id AND info.code = 'capacite'
            WHERE site.nom = 'Chêne-en-Semine'
            """
        ).fetchone()
        assert seg[0] == "documentaire"
        assert str(seg[1]) == "2015-10-13"
        assert "Tullins" in seg[2]
        assert "Chêne-en-Semine" in seg[3]
        assert connection.execute(
            "SELECT count(*) FROM referentiel.laboratoire_externe WHERE nom ILIKE '%EPSILON%' OR nom ILIKE '%DTD%'"
        ).fetchone()[0] == 0
        again = load_initial_plants(connection)
        connection.rollback()
        assert again == {"organisations_creees": 0, "sites_crees": 0}
        assert connection.execute("SELECT count(*) FROM referentiel.site").fetchone()[0] == 18


def test_une_reference_de_catalogue_ne_cree_pas_de_version_technique(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        dijon = connection.execute("SELECT id FROM referentiel.site WHERE nom = 'Dijon Valmy'").fetchone()[0]
        perouges = connection.execute("SELECT id FROM referentiel.site WHERE nom = 'A432 Pérouges'").fetchone()[0]
        catalogue = create_catalogue(connection, {"titre": "Catalogue d'essai", "sites": [dijon, perouges], "disponible": False}, "marco@nge.fr")
        first = add_reference(connection, catalogue["id"], {"code": "100 P", "site_id": dijon, "appellation_francaise": "BBSG 0/10"}, "marco@nge.fr")
        second = add_reference(connection, catalogue["id"], {"code": "100 P", "site_id": perouges, "appellation_francaise": "Autre formule"}, "marco@nge.fr")
        with pytest.raises(FtpDocumentError):
            add_reference(connection, catalogue["id"], {"code": "100 P", "site_id": dijon}, "marco@nge.fr")
        connection.rollback()
        assert first["version_id"] is None
        assert second["id"] != first["id"]
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == 0
        found = search_fiches(connection, {"code": "100 P"})
        assert found["resultats"]
        assert all(item["kind"] == "reference_catalogue" and item["utilisable"] is False for item in found["resultats"])
        varennes = connection.execute("SELECT id FROM referentiel.site WHERE nom = 'Varennes-sur-Morge'").fetchone()[0]
        category = connection.execute(
            """
            SELECT c.id FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE f.code = 'bitumineux' AND c.code = 'enrobes'
            """
        ).fetchone()[0]
        product_id = connection.execute(
            "INSERT INTO referentiel.produit (categorie_id, nom) VALUES (%s, %s) RETURNING id",
            (category, "Formule d'essai"),
        ).fetchone()[0]
        version_id = connection.execute(
            """
            INSERT INTO referentiel.version_technique (produit_id, numero, statut)
            VALUES (%s, 1, 'brouillon') RETURNING id
            """,
            (product_id,),
        ).fetchone()[0]
        revision_id = connection.execute("SELECT id FROM referentiel.revision_documentaire LIMIT 1").fetchone()
        apply_complement(connection, product_id, version_id, revision_id[0] if revision_id else None, None, {
            "identification_complementaire": {
                "sites": [{"valeur": "Varennes-sur-Morge", "entite_id": varennes, "provenance": "referentiel", "auteur": "marco@nge.fr"}],
                "laboratoires": [],
            }
        }, "marco@nge.fr")
        connection.commit()
        assert connection.execute("SELECT count(*) FROM referentiel.version_laboratoire WHERE version_id = %s", (version_id,)).fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM referentiel.produit_site WHERE produit_id = %s AND site_id = %s", (product_id, varennes)).fetchone()[0] == 1
        sheet = site_sheet(connection, varennes)
        assert any(item["code"] == "laboratoire_formulation" and item["portee"] == "documentaire" for item in sheet["informations"])


def test_un_document_rattache_nest_pas_duplique(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        document_id = connection.execute(
            "INSERT INTO referentiel.document (titre, origine, confidentialite, usage) VALUES ('MPE', 'externe', 'interne', 'justificatif') RETURNING id"
        ).fetchone()[0]
        digest = "ab" * 32
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256, stockage_chemin, nom_original)
            VALUES (%s, 1, %s, 'originals/mpe.pdf', 'mpe.pdf') RETURNING id
            """,
            (document_id, digest),
        ).fetchone()[0]
        organisation_id = connection.execute("SELECT id FROM referentiel.organisation WHERE sigle = 'SEC'").fetchone()[0]
        site_id = connection.execute("SELECT id FROM referentiel.site WHERE nom = 'Varennes-sur-Morge'").fetchone()[0]
        connection.commit()
        first = link_document(connection, {"revision_id": revision_id, "organisation_id": organisation_id, "nature": "manuel_enrobes"}, "marco@nge.fr")
        second = link_document(connection, {"revision_id": revision_id, "site_id": site_id, "nature": "manuel_enrobes"}, "marco@nge.fr")
        assert first["empreinte_sha256"] == second["empreinte_sha256"] == digest
        assert first["stockage_chemin"] == second["stockage_chemin"] == "originals/mpe.pdf"
        assert connection.execute("SELECT count(*) FROM referentiel.revision_documentaire WHERE empreinte_sha256 = %s", (digest,)).fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM referentiel.document_lien WHERE revision_id = %s", (revision_id,)).fetchone()[0] == 2


def test_le_sigle_reste_distinct_et_le_fournisseur_de_site_ne_cree_pas_de_ftp(database_url):
    from app.services.ftp_annuaire import add_site_organisation, list_directory, organisation_label, update_site

    assert organisation_label(
        "Société des Enrobés du Genevois", "SEG", "Société des Enrobés du Genevois",
    ) == "SEG — Société des Enrobés du Genevois"
    with psycopg.connect(_native(database_url)) as connection:
        directory = list_directory(connection)
        chene = next(item for item in directory["sites"] if item["nom"] == "Chêne-en-Semine")
        assert chene["organisation"] == "SEG — Société des Enrobés du Genevois"
        assert chene["sigle"] == "SEG"
        assert chene["raison_sociale"] == "Société des Enrobés du Genevois"
        sec = next(item for item in directory["organisations"] if item["sigle"] == "SEC")
        assert sec["libelle"] == "SEC — Société des Enrobés Clermontois"
        assert sec["raison_sociale"] == "Société des Enrobés Clermontois"
        assert sec["nom"] == "Société des Enrobés Clermontois"
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        product_links = connection.execute("SELECT count(*) FROM referentiel.produit_organisation").fetchone()[0]
        sheet = update_site(connection, chene["id"], {"localisation": "Haute-Savoie"}, "essai")
        assert sheet["localisation"] == "Haute-Savoie"
        assert "Chêne-en-Semine" in sheet["adresse"]
        nge = next(item for item in directory["organisations"] if item["nom"] == "NGE")
        supplied = add_site_organisation(
            connection, chene["id"], {"organisation_id": nge["id"], "role": "fournisseur"}, "essai",
        )
        assert any(item["id"] == nge["id"] and item["role"] == "fournisseur" for item in supplied["organisations"])
        assert connection.execute("SELECT count(*) FROM referentiel.produit_organisation").fetchone()[0] == product_links
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        assert connection.execute(
            "SELECT count(*) FROM referentiel.produit_site WHERE site_id = %s", (chene["id"],),
        ).fetchone()[0] == 0


def test_une_reference_montre_son_document_depose_sans_changer_le_code(database_url):
    from app.services.ftp_annuaire import catalogue_sheet

    with psycopg.connect(_native(database_url)) as connection:
        catalogue = create_catalogue(connection, {"titre": "Catalogue état", "statut": "documentaire"}, "marco@nge.fr")
        created = add_reference(connection, catalogue["id"], {"code": "060 P", "famille": "enrobés", "categorie": "BB"}, "marco@nge.fr")
        document_id = connection.execute(
            "INSERT INTO referentiel.document (titre, origine, confidentialite, usage) VALUES ('060 P', 'externe', 'interne', 'ftp') RETURNING id"
        ).fetchone()[0]
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire
                (document_id, numero, empreinte_sha256, stockage_chemin, nom_original)
            VALUES (%s, 1, %s, 'originals/060p.pdf', '060P.pdf') RETURNING id
            """,
            (document_id, "cd" * 32),
        ).fetchone()[0]
        connection.commit()
        link_document(connection, {
            "revision_id": revision_id,
            "catalogue_id": catalogue["id"],
            "reference_id": created["id"],
            "nature": "technique",
        }, "marco@nge.fr")
        sheet = catalogue_sheet(connection, catalogue["id"])
        reference = next(item for item in sheet["references"] if item["id"] == created["id"])
    assert reference["code"] == "060 P"
    assert reference["famille"] == "enrobés"
    assert reference["documents"] == [{
        "revision_id": revision_id,
        "nom_original": "060P.pdf",
        "titre": "060 P",
        "usage": "ftp",
        "statut": "recue",
    }]
