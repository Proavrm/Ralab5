"""Bibliothèque FTP : une fiche en vigueur, parcours réels, base isolée."""
from __future__ import annotations

import psycopg
import pytest

from app.services.ftp_bibliotheque import library_entries, library_facets
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_bibliotheque"


def _upgrade(url: str) -> None:
    for revision in ("0022_ftp_organisations_sites", "0025_ftp_catalogue_import", "0027_ftp_numero", "0030_ftp_classification"):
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


def _ids(result):
    return [item["id"] for item in result["entrees"]]


def test_une_seule_ligne_par_produit_et_les_etats_documentaires(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        site_id = connection.execute("SELECT id FROM referentiel.site WHERE nom = 'Chêne-en-Semine'").fetchone()[0]
        organisation_id = connection.execute(
            """
            SELECT organisation_id FROM referentiel.site_organisation
            WHERE site_id = %s
            ORDER BY organisation_id
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()[0]
        family_id = connection.execute("SELECT id FROM referentiel.famille WHERE code = 'bitumineux'").fetchone()[0]
        category_id = connection.execute(
            "SELECT id FROM referentiel.categorie WHERE famille_id = %s AND code = 'enrobes'",
            (family_id,),
        ).fetchone()[0]
        catalogue_id = connection.execute(
            """
            INSERT INTO referentiel.catalogue_production (titre, organisation_id, disponible)
            VALUES ('Catalogue SEG essai', %s, true)
            RETURNING id
            """,
            (organisation_id,),
        ).fetchone()[0]
        bare_id = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, famille, categorie
            ) VALUES (%s, %s, '100 P', 'BBSG 0/10 classe 3 Perrin', 'enrobés', 'BBSG')
            RETURNING id
            """,
            (catalogue_id, site_id),
        ).fetchone()[0]
        pending_reference_id = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, famille, categorie
            ) VALUES (%s, %s, '060 P', 'BB 6 Perrin 50/70 Roulement', 'enrobés', 'BB')
            RETURNING id
            """,
            (catalogue_id, site_id),
        ).fetchone()[0]
        document_id = connection.execute(
            """
            INSERT INTO referentiel.document (titre, origine, usage)
            VALUES ('060 P', 'externe', 'ftp')
            RETURNING id
            """
        ).fetchone()[0]
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (
                document_id, numero, empreinte_sha256, nom_original
            ) VALUES (%s, 1, %s, '060P BB 0-6 PERRIN 50-70.pdf')
            RETURNING id
            """,
            (document_id, "c" * 64),
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO referentiel.extraction (revision_id, statut) VALUES (%s, 'interpretee')",
            (revision_id,),
        )
        connection.execute(
            """
            INSERT INTO referentiel.document_lien (revision_id, site_id, catalogue_id, reference_id, nature)
            VALUES (%s, %s, %s, %s, 'technique')
            """,
            (revision_id, site_id, catalogue_id, pending_reference_id),
        )
        catalogue_document_id = connection.execute(
            """
            INSERT INTO referentiel.document (titre, origine, usage)
            VALUES ('Catalogue', 'externe', 'ftp')
            RETURNING id
            """
        ).fetchone()[0]
        catalogue_revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256, nom_original)
            VALUES (%s, 1, %s, 'catalogue.pdf')
            RETURNING id
            """,
            (catalogue_document_id, "d" * 64),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.document_lien (revision_id, catalogue_id, nature)
            VALUES (%s, %s, 'catalogue_production')
            """,
            (catalogue_revision_id, catalogue_id),
        )
        product_id = connection.execute(
            """
            INSERT INTO referentiel.produit (categorie_id, nom)
            VALUES (%s, 'BBSG publié')
            RETURNING id
            """,
            (category_id,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.version_technique (
                produit_id, numero, statut, motif_revision, date_validation, date_publication, publiee_par
            ) VALUES (%s, 1, 'archivee', 'Ancienne révision', now(), now(), 'marco@nge.fr')
            """,
            (product_id,),
        )
        published_id = connection.execute(
            """
            INSERT INTO referentiel.version_technique (
                produit_id, numero, statut, motif_revision, date_validation, date_publication, publiee_par
            ) VALUES (%s, 2, 'publiee', 'Publication documentaire', now(), now(), 'marco@nge.fr')
            RETURNING id
            """,
            (product_id,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, famille, categorie, produit_id, version_id
            ) VALUES (%s, %s, 'PUB-01', 'Formule publiée', 'enrobés', 'BBSG', %s, %s)
            """,
            (catalogue_id, site_id, product_id, published_id),
        )
        archived_product_id = connection.execute(
            """
            INSERT INTO referentiel.produit (categorie_id, nom)
            VALUES (%s, 'Hydrovia essai')
            RETURNING id
            """,
            (category_id,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.version_technique (
                produit_id, numero, statut, date_validation, date_publication, publiee_par
            ) VALUES (%s, 1, 'archivee', now(), now(), 'marco@nge.fr')
            """,
            (archived_product_id,),
        )

        listed = library_entries(connection, {"limit": 40})
        identities = _ids(listed)
        assert identities.count(f"produit:{product_id}") == 1
        assert f"reference:{bare_id}" in identities
        assert f"reference:{pending_reference_id}" in identities
        assert f"produit:{archived_product_id}" not in identities
        assert f"revision:{catalogue_revision_id}" not in identities
        assert listed["total"] == 3

        by_id = {item["id"]: item for item in listed["entrees"]}
        assert by_id[f"produit:{product_id}"]["statut"] == "published"
        assert by_id[f"produit:{product_id}"]["selectable"] is True
        assert by_id[f"produit:{product_id}"]["version_id"] == published_id
        assert by_id[f"produit:{product_id}"]["code"] == "PUB-01"
        assert by_id[f"reference:{bare_id}"]["statut"] == "catalogue"
        assert by_id[f"reference:{bare_id}"]["selectable"] is False
        assert by_id[f"reference:{bare_id}"]["famille_code"] == "bitumineux"
        assert by_id[f"reference:{bare_id}"]["categorie_code"] == "enrobes"
        assert by_id[f"reference:{bare_id}"]["type_code"] == "BBSG"
        assert by_id[f"reference:{bare_id}"]["libelle_source"] == "BBSG"
        pending = by_id[f"reference:{pending_reference_id}"]
        assert pending["statut"] == "pending"
        assert pending["revision_id"] == revision_id
        assert pending["fichier"] == "060P BB 0-6 PERRIN 50-70.pdf"

        found = library_entries(connection, {"q": "060 P"})
        assert [item["id"] for item in found["entrees"]] == [f"reference:{pending_reference_id}"]

        connection.execute(
            """
            INSERT INTO referentiel.version_technique (
                produit_id, numero, statut, precedente_id, motif_revision
            ) VALUES (%s, 3, 'brouillon', %s, 'Révision en cours')
            """,
            (product_id, published_id),
        )
        revised = library_entries(connection, {"q": "PUB-01"})
        assert len(revised["entrees"]) == 1
        assert revised["entrees"][0]["statut"] == "revision"
        assert revised["entrees"][0]["selectable"] is True
        assert revised["entrees"][0]["version_id"] == published_id

        withdrawn = library_entries(connection, {"statut": "archived"})
        assert [item["id"] for item in withdrawn["entrees"]] == [f"produit:{archived_product_id}"]
        assert withdrawn["entrees"][0]["selectable"] is False

        families = library_facets(connection, "family", {})
        assert any(item["code"] == "bitumineux" and item["nombre"] >= 2 for item in families["entrees"])
        categories = library_facets(connection, "category", {"famille": "bitumineux"})
        assert {item["code"] for item in categories["entrees"]} >= {"enrobes"}
        types = library_facets(connection, "type", {"famille": "bitumineux", "categorie": "enrobes"})
        assert {item["code"] for item in types["entrees"]} >= {"BB", "BBSG"}
        sites = library_facets(connection, "site", {"avec_vides": "1"})
        chene = next(item for item in sites["entrees"] if item["libelle"] == "Chêne-en-Semine")
        assert chene["nombre"] == 3
        assert len(sites["entrees"]) == 18
        for label in ("BBDR", "BBDr"):
            connection.execute(
                """
                INSERT INTO referentiel.reference_production (
                    catalogue_id, site_id, code, appellation_francaise, famille, categorie
                ) VALUES (%s, %s, %s, %s, 'enrobés', %s)
                """,
                (catalogue_id, site_id, f"CASSE-{label}", label, label),
            )
        merged = library_facets(connection, "type", {"famille": "bitumineux"})
        folded = [item for item in merged["entrees"] if str(item["code"]).casefold() == "bbdr"]
        assert len(folded) == 1
        assert folded[0]["nombre"] == 2
        both = library_entries(connection, {"type": "BBDR"})
        assert {item["libelle_source"] for item in both["entrees"]} == {"BBDR", "BBDr"}
        assert {item["categorie_code"] for item in both["entrees"]} == {"enrobes"}
        from app.services.ftp_classification import link_references

        unknown_id = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, famille, categorie
            ) VALUES (%s, %s, 'ZZZ', 'Désignation non classée', 'enrobés', 'INCONNU')
            RETURNING id
            """,
            (catalogue_id, site_id),
        ).fetchone()[0]
        link_references(connection)
        kept = connection.execute(
            "SELECT famille, categorie, type_produit_id FROM referentiel.reference_production WHERE id = %s",
            (bare_id,),
        ).fetchone()
        assert kept[0] == "enrobés"
        assert kept[1] == "BBSG"
        assert kept[2] is not None
        unknown = connection.execute(
            "SELECT type_produit_id FROM referentiel.reference_production WHERE id = %s",
            (unknown_id,),
        ).fetchone()
        assert unknown[0] is None
        connection.rollback()


def test_un_brouillon_sans_original_se_retire_et_un_pdf_reste(database_url):
    from app.services.ftp_document_depot import FtpDocumentError
    from app.services.ftp_verification import create_manual_sheet, delete_unpublished_draft
    with psycopg.connect(_native(database_url)) as connection:
        created = create_manual_sheet(connection, "marco@example.com", "zdfqdqdzq")
        revision_id = created["dossier"]["revision"]["id"]
        removed = delete_unpublished_draft(connection, revision_id, "marco@example.com")
        assert removed["supprime"] is True
        assert connection.execute(
            "SELECT id FROM referentiel.revision_documentaire WHERE id = %s",
            (revision_id,),
        ).fetchone() is None
        document_id = connection.execute(
            "INSERT INTO referentiel.document (titre, origine, usage) VALUES ('Original', 'externe', 'ftp') RETURNING id"
        ).fetchone()[0]
        kept_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (
                document_id, numero, empreinte_sha256, stockage_chemin, nom_original, taille_octets
            ) VALUES (%s, 1, %s, 'originaux/essai.pdf', 'essai.pdf', 12)
            RETURNING id
            """,
            (document_id, "a" * 64),
        ).fetchone()[0]
        with pytest.raises(FtpDocumentError):
            delete_unpublished_draft(connection, kept_id, "marco@example.com")
        assert connection.execute(
            "SELECT id FROM referentiel.revision_documentaire WHERE id = %s",
            (kept_id,),
        ).fetchone() is not None
        connection.rollback()
