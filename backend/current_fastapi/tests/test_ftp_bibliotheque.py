"""Bibliothèque FTP : une fiche en vigueur, parcours réels, base isolée."""
from __future__ import annotations

import psycopg
import pytest

from app.services.ftp_bibliotheque import library_entries, library_facets
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_bibliotheque"


def _upgrade(url: str) -> None:
    for revision in (
        "0022_ftp_organisations_sites",
        "0025_ftp_catalogue_import",
        "0027_ftp_numero",
        "0030_ftp_classification",
        "0031_ftp_rattachement",
        "0032_ftp_disponibilite",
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
        connection.execute(
            "UPDATE referentiel.version_technique SET disponibilite = 'suspendue' WHERE id = %s",
            (published_id,),
        )
        suspended = library_entries(connection, {"q": "PUB-01"})
        assert suspended["entrees"][0]["statut"] == "suspended"
        assert suspended["entrees"][0]["selectable"] is False
        connection.execute(
            "UPDATE referentiel.version_technique SET disponibilite = 'disponible' WHERE id = %s",
            (published_id,),
        )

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
        chene = next(item for item in sites["entrees"] if item["libelle"] == "SEG · Chêne-en-Semine")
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


def test_le_depot_contextualise_publie_une_seule_ligne(database_url):
    from app.services.ftp_document_depot import FtpDocumentError, list_documents
    from app.services.ftp_extraction import store
    from app.services.ftp_verification import (
        bind_document_reference,
        open_verification,
        publish,
        repair_established_associations,
        save_draft,
    )
    from tests.test_ftp_extraction import _payload, _value

    with psycopg.connect(_native(database_url)) as connection:
        site_id = connection.execute("SELECT id FROM referentiel.site WHERE nom = 'Chêne-en-Semine'").fetchone()[0]
        organisation = connection.execute(
            """
            SELECT CASE WHEN btrim(o.sigle) <> '' THEN o.sigle ELSE o.nom END
            FROM referentiel.site_organisation so
            JOIN referentiel.organisation o ON o.id = so.organisation_id
            WHERE so.site_id = %s
            ORDER BY CASE so.role WHEN 'exploitant' THEN 0 ELSE 1 END, so.organisation_id
            LIMIT 1
            """,
            (site_id,),
        ).fetchone()[0]
        catalogue_id = connection.execute(
            """
            INSERT INTO referentiel.catalogue_production (titre, organisation_id, disponible)
            VALUES ('Catalogue dépôt contextualisé', NULL, true)
            RETURNING id
            """
        ).fetchone()[0]
        reference_id = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, famille, categorie
            ) VALUES (%s, %s, 'CTX-060', 'BB 0/6 Perrin 50/70', 'enrobés', 'BB')
            RETURNING id
            """,
            (catalogue_id, site_id),
        ).fetchone()[0]
        other_id = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, famille, categorie
            ) VALUES (%s, %s, 'CTX-SEUL', 'Formule sans document', 'enrobés', 'BB')
            RETURNING id
            """,
            (catalogue_id, site_id),
        ).fetchone()[0]
        document_id = connection.execute(
            """
            INSERT INTO referentiel.document (titre, origine, usage)
            VALUES ('060P BB 0-6 PERRIN 50-70.pdf', 'externe', 'ftp')
            RETURNING id
            """
        ).fetchone()[0]
        fingerprint = "f" * 64
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (
                document_id, numero, empreinte_sha256, stockage_chemin, nom_original, taille_octets
            ) VALUES (%s, 1, %s, 'originaux/ctx-060.pdf', '060P BB 0-6 PERRIN 50-70.pdf', 128)
            RETURNING id
            """,
            (document_id, fingerprint),
        ).fetchone()[0]
        wrapped = {
            "revision": {
                "id": revision_id,
                "nom_original": "060P BB 0-6 PERRIN 50-70.pdf",
                "empreinte_sha256": fingerprint,
            }
        }
        saved = store(connection, revision_id, _payload(
            wrapped,
            produits=[{
                "temp_id": "P1",
                "designation": "BB 6 Perrin 50/70 Roulement",
                "reference": "CTX-060",
                "famille_code": "bitumineux",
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
        ), "marco@nge.fr")
        connection.commit()
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = opened["contenu"]
        contenu["famille"] = {
            "extrait": "enrobes",
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": contenu["famille"]["propositions"],
        }
        contenu["produit"] = {
            "action": "creer",
            "produit_id": None,
            "nom": "BB 6 Perrin 50/70 Roulement",
            "origine_recyclee": False,
        }
        contenu["resultats"][0]["resolution"] = "associe"
        contenu["resultats"][0]["parametre_code"] = "penetrabilite"
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        connection.execute(
            """
            INSERT INTO referentiel.document_lien (revision_id, site_id, catalogue_id, reference_id, nature)
            VALUES (%s, %s, %s, %s, 'technique')
            """,
            (revision_id, site_id, catalogue_id, reference_id),
        )
        connection.commit()
        extractions_before = connection.execute(
            "SELECT id, statut FROM referentiel.extraction WHERE revision_id = %s ORDER BY id",
            (revision_id,),
        ).fetchall()
        original = connection.execute(
            "SELECT stockage_chemin, taille_octets, nom_original FROM referentiel.revision_documentaire WHERE id = %s",
            (revision_id,),
        ).fetchone()
        versions_before = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert published["rattache"] is True
        versions_after = connection.execute(
            "SELECT count(*) FROM referentiel.version_technique WHERE produit_id = %s",
            (published["produit_id"],),
        ).fetchone()[0]
        assert versions_after == 1
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions_before + 1
        linked = connection.execute(
            "SELECT produit_id, version_id FROM referentiel.reference_production WHERE id = %s",
            (reference_id,),
        ).fetchone()
        assert linked[0] == published["produit_id"]
        assert linked[1] == published["version_id"]
        assert connection.execute(
            "SELECT produit_id FROM referentiel.reference_production WHERE id = %s",
            (other_id,),
        ).fetchone()[0] is None
        stored_name = connection.execute(
            "SELECT nom FROM referentiel.produit WHERE id = %s",
            (published["produit_id"],),
        ).fetchone()[0]
        assert stored_name == "BB 6 Perrin 50/70 Roulement"
        assert connection.execute(
            "SELECT id, statut FROM referentiel.extraction WHERE revision_id = %s ORDER BY id",
            (revision_id,),
        ).fetchall() == extractions_before
        assert connection.execute(
            "SELECT stockage_chemin, taille_octets, nom_original FROM referentiel.revision_documentaire WHERE id = %s",
            (revision_id,),
        ).fetchone() == original
        with pytest.raises(FtpDocumentError, match="déjà publiée"):
            publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        found = library_entries(connection, {"q": "CTX-060", "limit": 40})
        assert len(found["entrees"]) == 1
        row = found["entrees"][0]
        assert row["kind"] == "produit"
        assert row["code"] == "CTX-060"
        assert row["nom"] == "BB 0/6 Perrin 50/70"
        assert row["designation_documentaire"] == "BB 6 Perrin 50/70 Roulement"
        assert row["organisation"] == organisation
        assert row["site"] == "Chêne-en-Semine"
        assert row["statut"] == "published"
        assert row["note"] == "FTP en vigueur."
        assert all(item["id"] != f"reference:{reference_id}" for item in found["entrees"])
        alone = library_entries(connection, {"q": "CTX-SEUL", "limit": 40})
        assert [item["id"] for item in alone["entrees"]] == [f"reference:{other_id}"]
        resumed = next(item for item in list_documents(connection) if item["revision"]["id"] == revision_id)
        assert resumed["statut"] == "traitee"
        assert resumed["statut_extraction"] == "interpretee"
        assert resumed["liens"][0]["reference_code"] == "CTX-060"
        assert resumed["liens"][0]["site_nom"] == "Chêne-en-Semine"
        assert resumed["liens"][0]["organisation_nom"] == organisation
        connection.execute(
            "UPDATE referentiel.reference_production SET produit_id = NULL, version_id = NULL WHERE id = %s",
            (reference_id,),
        )
        assert repair_established_associations(connection) == 1
        restored = connection.execute(
            "SELECT produit_id, version_id FROM referentiel.reference_production WHERE id = %s",
            (reference_id,),
        ).fetchone()
        assert restored[0] == published["produit_id"]
        assert restored[1] == published["version_id"]
        assert connection.execute(
            "SELECT count(*) FROM referentiel.version_technique WHERE produit_id = %s",
            (published["produit_id"],),
        ).fetchone()[0] == 1
        assert repair_established_associations(connection) == 0
        foreign_product = connection.execute(
            """
            INSERT INTO referentiel.produit (categorie_id, nom)
            SELECT id, 'Produit déjà lié' FROM referentiel.categorie WHERE code = 'enrobes'
            RETURNING id
            """
        ).fetchone()[0]
        foreign_reference = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise, produit_id
            ) VALUES (%s, %s, 'CTX-AUTRE', 'Autre produit', %s)
            RETURNING id
            """,
            (catalogue_id, site_id, foreign_product),
        ).fetchone()[0]
        foreign_revision = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (
                document_id, numero, empreinte_sha256, nom_original
            ) VALUES (%s, 2, %s, 'autre.pdf')
            RETURNING id
            """,
            (document_id, "9" * 64),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.document_lien (revision_id, catalogue_id, reference_id, nature)
            VALUES (%s, %s, %s, 'technique')
            """,
            (foreign_revision, catalogue_id, foreign_reference),
        )
        assert bind_document_reference(
            connection, foreign_revision, published["produit_id"], published["version_id"],
        ) is False
        assert connection.execute(
            "SELECT produit_id FROM referentiel.reference_production WHERE id = %s",
            (foreign_reference,),
        ).fetchone()[0] == foreign_product
        second = connection.execute(
            """
            INSERT INTO referentiel.reference_production (
                catalogue_id, site_id, code, appellation_francaise
            ) VALUES (%s, %s, 'CTX-DEUX', 'Seconde référence')
            RETURNING id
            """,
            (catalogue_id, site_id),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.document_lien (revision_id, catalogue_id, reference_id, nature)
            VALUES (%s, %s, %s, 'technique')
            """,
            (revision_id, catalogue_id, second),
        )
        assert bind_document_reference(
            connection, revision_id, published["produit_id"], published["version_id"],
        ) is False
        assert connection.execute(
            "SELECT produit_id, version_id FROM referentiel.reference_production WHERE id = %s",
            (reference_id,),
        ).fetchone() == restored
        assert connection.execute(
            "SELECT produit_id FROM referentiel.reference_production WHERE id = %s",
            (second,),
        ).fetchone()[0] is None
