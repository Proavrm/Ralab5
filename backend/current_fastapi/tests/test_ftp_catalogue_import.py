"""Importation des catalogues de production. Base isolée, sans catalogue SEG."""
from __future__ import annotations

from io import BytesIO

import pytest
from openpyxl import Workbook

from app.services.ftp_annuaire import create_catalogue, delete_empty_catalogue
from app.services.ftp_catalogue_import import (
    begin_catalogue_import,
    commit_catalogue_import,
    control_catalogue_json,
    preview_excel,
)
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_prompt import build_catalogue_prompt
from tests.test_ftp_annuaire import _upgrade
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

import psycopg

DATABASE = "ralab5_beta_tmp_ftp_catimp"


@pytest.fixture(scope="module")
def database_url():
    url = _recreate(DATABASE)
    try:
        _upgrade(url)
        yield url
    finally:
        _drop(DATABASE)


def _catalogue(connection):
    site_id = connection.execute("SELECT id FROM referentiel.site ORDER BY id LIMIT 1").fetchone()[0]
    return create_catalogue(connection, {"titre": "Catalogue à importer", "sites": [site_id], "disponible": False}, "marco@nge.fr"), site_id


def _workbook(headers, rows) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_excel_ignore_une_colonne_inconnue_et_n_invente_pas_le_liant(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        catalogue, _site_id = _catalogue(connection)
        before_sites = connection.execute("SELECT count(*) FROM referentiel.site").fetchone()[0]
        preview = preview_excel(connection, _workbook(
            ["Code de production", "Désignation", "Famille", "Commentaire interne"],
            [["GNT 0/20", "Grave non traitée", "granulats", "hors modèle"]],
        ))
        assert preview["colonnes_ignorees"] == ["Commentaire interne"]
        assert preview["references"][0]["informations"][0]["intitule"] == "Commentaire interne"
        assert preview["references"][0]["informations"][0]["valeur"] == "hors modèle"
        assert preview["references"][0]["informations"][0]["etat"] == "renseigne"
        assert preview["references"][0]["liant"] == ""
        assert preview["references"][0]["taux_recyclage"] == ""
        assert preview["references"][0]["appellation_francaise"] == "Grave non traitée"
        saved = commit_catalogue_import(
            connection, catalogue["id"], {"references": preview["references"]}, "marco@nge.fr",
        )
        assert saved["disponible"] is False
        assert saved["references"][0]["version_id"] is None
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM referentiel.site").fetchone()[0] == before_sites
        with pytest.raises(FtpDocumentError):
            preview_excel(connection, _workbook(["Désignation"], [["Sans code"]]))


def test_le_json_laisse_vides_les_informations_absentes_et_une_reedition_conserve_la_ftp(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        catalogue, site_id = _catalogue(connection)
        controlled = control_catalogue_json(connection, {
            "titre": "Catalogue relu",
            "indice": "B",
            "date_edition": "2024-03-01",
            "emetteur": "Organisation absente",
            "sites": ["Site imaginaire"],
            "references": [{"code": "100 P", "designation": "BBSG", "famille": "bitumineux"}],
        })
        assert controlled["references"][0]["taux_recyclage"] == ""
        assert controlled["references"][0]["liant"] == ""
        assert any("émetteur" in item for item in controlled["avertissements"])
        assert any("Site imaginaire" in item for item in controlled["avertissements"])
        saved = commit_catalogue_import(connection, catalogue["id"], {
            "indice": "B",
            "date_edition": "2024-03-01",
            "references": [{**controlled["references"][0], "site_id": site_id}],
        }, "marco@nge.fr")
        reference = next(item for item in saved["references"] if item["code"] == "100 P")
        category = connection.execute(
            """
            SELECT c.id FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE f.code = 'bitumineux' AND c.code = 'enrobes'
            """
        ).fetchone()[0]
        product_id = connection.execute(
            "INSERT INTO referentiel.produit (categorie_id, nom) VALUES (%s, %s) RETURNING id",
            (category, "FTP déjà publiée"),
        ).fetchone()[0]
        version_id = connection.execute(
            """
            INSERT INTO referentiel.version_technique
                (produit_id, numero, statut, publiee_par, date_publication, date_validation)
            VALUES (%s, 1, 'publiee', 'marco@nge.fr', now(), now())
            RETURNING id
            """,
            (product_id,),
        ).fetchone()[0]
        connection.execute(
            "UPDATE referentiel.reference_production SET produit_id = %s, version_id = %s WHERE id = %s",
            (product_id, version_id, reference["id"]),
        )
        connection.commit()
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        again = commit_catalogue_import(connection, catalogue["id"], {
            "indice": "C",
            "date_edition": "2025-01-15",
            "references": [{"code": "100 P", "site_id": site_id, "appellation_francaise": "BBSG révisée", "liant": ""}],
        }, "marco@nge.fr")
        kept = next(item for item in again["references"] if item["code"] == "100 P" and item["site_id"] == site_id)
        assert kept["version_id"] == version_id
        assert kept["appellation_francaise"] == "BBSG révisée"
        assert kept["disponible"] is False
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        assert any(item["indice"] == "C" for item in again["editions"])
        from app.services.ftp_annuaire import add_reference, attach_existing_ftp
        fresh = add_reference(connection, catalogue["id"], {"code": "200 P", "site_id": site_id}, "marco@nge.fr")
        linked = attach_existing_ftp(connection, catalogue["id"], fresh["id"], product_id, "marco@nge.fr")
        attached = next(item for item in linked["references"] if item["code"] == "200 P")
        assert attached["version_id"] == version_id
        assert attached["produit_id"] == product_id
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        with pytest.raises(FtpDocumentError):
            attach_existing_ftp(connection, catalogue["id"], kept["id"], product_id, "marco@nge.fr")


def test_l_import_cree_le_catalogue_sans_date_ni_emetteur_inventes(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        site_id = connection.execute("SELECT id FROM referentiel.site ORDER BY id LIMIT 1").fetchone()[0]
        organisations = connection.execute("SELECT count(*) FROM referentiel.organisation").fetchone()[0]
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        sites = connection.execute("SELECT count(*) FROM referentiel.site").fetchone()[0]
        saved = begin_catalogue_import(connection, {
            "titre": "Catalogue lu sur site",
            "sites": [site_id],
            "references": [{"code": "GNT 0/31", "appellation_francaise": "Grave", "famille": "granulats", "site_id": site_id}],
        }, "marco@nge.fr")
        assert saved["titre"] == "Catalogue lu sur site"
        assert saved["date_edition"] == ""
        assert saved["indice"] == ""
        assert saved["organisation_id"] is None
        assert saved["disponible"] is False
        assert saved["references"][0]["site_id"] == site_id
        assert saved["references"][0]["liant"] == ""
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        assert connection.execute("SELECT count(*) FROM referentiel.organisation").fetchone()[0] == organisations
        assert connection.execute("SELECT count(*) FROM referentiel.site").fetchone()[0] == sites
        with pytest.raises(FtpDocumentError):
            begin_catalogue_import(connection, {"references": [{"code": "SANS"}]}, "marco@nge.fr")
        dated = begin_catalogue_import(connection, {
            "titre": "Catalogue daté",
            "indice": "A",
            "date_edition": "2018-05-14",
            "emetteur": "Emetteur inconnu",
            "references": [{"code": "100", "appellation_francaise": "BBSG"}],
        }, "marco@nge.fr")
        assert dated["date_edition"] == "2018-05-14"
        assert dated["indice"] == "A"
        assert dated["organisation_id"] is None
        assert any("émetteur" in item for item in dated["avertissements"])
        assert connection.execute("SELECT count(*) FROM referentiel.organisation").fetchone()[0] == organisations


def test_un_catalogue_vide_se_supprime_apres_confirmation_et_le_prompt_ne_contacte_personne(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        empty = create_catalogue(connection, {"titre": "Teste", "disponible": False}, "marco@nge.fr")
        removed = delete_empty_catalogue(connection, empty["id"], "marco@nge.fr")
        assert removed["supprime"] is True
        assert connection.execute("SELECT id FROM referentiel.catalogue_production WHERE id = %s", (empty["id"],)).fetchone() is None
        filled, _site_id = _catalogue(connection)
        from app.services.ftp_annuaire import add_reference
        add_reference(connection, filled["id"], {"code": "A1"}, "marco@nge.fr")
        with pytest.raises(FtpDocumentError):
            delete_empty_catalogue(connection, filled["id"], "marco@nge.fr")
        document_id = connection.execute(
            "INSERT INTO referentiel.document (titre, origine) VALUES ('catalogue.pdf', 'externe') RETURNING id"
        ).fetchone()[0]
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256, nom_original)
            VALUES (%s, 1, %s, 'catalogue.pdf')
            RETURNING id
            """,
            (document_id, "ab" * 32),
        ).fetchone()[0]
        connection.commit()
        prompt = build_catalogue_prompt(connection, revision_id)
        assert "ne le transmet pas" in prompt["prompt"]
        assert "N'invente aucune valeur" in prompt["prompt"]
        assert str(revision_id) in prompt["prompt"]
        assert prompt["nom_original"] == "catalogue.pdf"
        assert "espaces" in prompt["prompt"]
        assert "Matériaux bitumineux" in prompt["prompt"]
        assert "carrière" in prompt["prompt"]
        assert '"type": ""' in prompt["prompt"]
        assert "designation_europeenne" in prompt["prompt"]
        assert "Ne déduis pas une désignation européenne" in prompt["prompt"]
        assert "Un tiret « - » est une valeur écrite" in prompt["prompt"]
        assert "informations à la racine" in prompt["prompt"]
        assert "colonne Fraisat alimente taux_recyclage" in prompt["prompt"]
        assert "désignation commerciale" in prompt["prompt"]


def test_date_indice_emetteur_et_type_denrobe_sont_renseignes(database_url):
    from app.services.ftp_annuaire import ensure_organisation
    with psycopg.connect(_native(database_url)) as connection:
        ensure_organisation(connection, "Autoroutes et Aménagements du Velay", "emetteur", sigle="AAV")
        connection.commit()
        controlled = control_catalogue_json(connection, {
            "titre": "Liste des formules d'enrobés",
            "indice": "mars 2024",
            "date": "19 mars 2024",
            "organisation": "AAV",
            "references": [
                {"code": "100 P", "designation": "BBSG 0/10", "famille": "BBSG"},
                {"code": "GB 0/14", "designation": "Grave bitume", "famille": "GB"},
                {"code": "GNT", "designation": "Grave", "famille": "granulats", "categorie": "gravillons"},
            ],
        })
        assert controlled["identite"]["date_edition"] == "2024-03-19"
        assert controlled["identite"]["indice"] == "mars 2024"
        assert controlled["identite"]["organisation_id"] is not None
        by_code = {item["code"]: item for item in controlled["references"]}
        assert by_code["100 P"]["famille"] == "Matériaux bitumineux"
        assert by_code["100 P"]["categorie"] == "Enrobés"
        assert by_code["100 P"]["type_produit"] == "BBSG"
        assert by_code["100 P"]["libelle_documentaire"] == "BBSG"
        assert by_code["GB 0/14"]["type_produit"] == "GB"
        assert by_code["GNT"]["famille"] == "granulats"
        assert by_code["GNT"]["categorie"] == "gravillons"


def test_les_codes_json_restent_entiers_et_un_emetteur_inconnu_est_seulement_propose(database_url):
    from app.services.ftp_annuaire import add_reference, ensure_organisation
    codes = ["BB 0/10", "BB 0/10 P", "BBSG  0/14", "100 P", "EME2 0/20 10/20"]
    with psycopg.connect(_native(database_url)) as connection:
        catalogue, _site_id = _catalogue(connection)
        original = add_reference(
            connection, catalogue["id"], {"code": "CODE ORIGINAL", "appellation_francaise": "Inchangée"}, "marco@nge.fr",
        )
        ensure_organisation(connection, "Société d'enrobage du Genevois", "emetteur", sigle="SEG")
        before = connection.execute(
            "SELECT code, appellation_francaise FROM referentiel.reference_production WHERE id = %s",
            (original["id"],),
        ).fetchone()
        controlled = control_catalogue_json(connection, {
            "emetteur": "SEG – catalogue 2024",
            "references": [{"code": code, "designation": "Formule"} for code in codes],
        })
        assert [item["code"] for item in controlled["references"]] == codes
        assert controlled["identite"]["organisation_id"] is None
        assert any(item["sigle"] == "SEG" for item in controlled["identite"]["propositions_organisation"])
        kept = connection.execute(
            "SELECT code, appellation_francaise FROM referentiel.reference_production WHERE id = %s",
            (original["id"],),
        ).fetchone()
        assert tuple(kept) == tuple(before)
        saved = commit_catalogue_import(
            connection, catalogue["id"], {
                "references": controlled["references"],
                "resolutions": [{"code": "100 P", "site_id": None, "action": "creer"}],
            }, "marco@nge.fr",
        )
        stored = [item["code"] for item in saved["references"]]
        assert stored.count("CODE ORIGINAL") == 1
        for code in codes:
            assert stored.count(code) == 1
        recognized = control_catalogue_json(connection, {"emetteur": "SEG", "references": [{"code": "100 P"}]})
        assert recognized["identite"]["organisation_id"] is not None
        assert recognized["identite"]["propositions_organisation"] == []
        assert recognized["references"][0]["code"] == "100 P"


def test_retirer_une_association_conserve_le_code_et_ne_cree_pas_de_ftp(database_url):
    from app.services.ftp_annuaire import add_reference, attach_existing_ftp, detach_reference_ftp
    with psycopg.connect(_native(database_url)) as connection:
        catalogue, site_id = _catalogue(connection)
        reference = add_reference(connection, catalogue["id"], {"code": "143 PA 30", "site_id": site_id}, "marco@nge.fr")
        category = connection.execute(
            """
            SELECT c.id FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE f.code = 'bitumineux' AND c.code = 'enrobes'
            """
        ).fetchone()[0]
        product_id = connection.execute(
            "INSERT INTO referentiel.produit (categorie_id, nom) VALUES (%s, %s) RETURNING id",
            (category, "FTP déjà publiée pour retrait"),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.version_technique
                (produit_id, numero, statut, publiee_par, date_publication, date_validation)
            VALUES (%s, 1, 'publiee', 'marco@nge.fr', now(), now())
            """,
            (product_id,),
        )
        connection.commit()
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        linked = attach_existing_ftp(connection, catalogue["id"], reference["id"], product_id, "marco@nge.fr")
        attached = next(item for item in linked["references"] if item["code"] == "143 PA 30")
        assert attached["produit_id"] == product_id
        removed = detach_reference_ftp(connection, catalogue["id"], reference["id"], "marco@nge.fr")
        kept = next(item for item in removed["references"] if item["id"] == reference["id"])
        assert kept["code"] == "143 PA 30"
        assert kept["produit_id"] is None
        assert kept["version_id"] is None
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions
        assert connection.execute("SELECT numero_ftp FROM referentiel.produit WHERE id = %s", (product_id,)).fetchone()[0] is not None


def test_les_codifications_francaise_et_europeenne_restent_separees(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        controlled = control_catalogue_json(connection, {
            "references": [
                {
                    "code": "160",
                    "designation_francaise": "GB 0/14 CL 4 - 30% AE",
                    "designation_europeenne": "EB 14 ASSISE 50/70 30% AE",
                    "designation_commerciale": "EB 14 ASSISE 50/70 30% AE",
                    "complement": "EB 14 ASSISE 50/70 30% AE",
                    "famille": "Matériaux bitumineux",
                    "categorie": "Enrobés",
                    "type": "GB",
                    "libelle_documentaire": "GB",
                },
                {"code": "GNT", "designation": "Grave non traitée", "famille": "granulats"},
                {"code": "161", "designation_francaise": "BBSG 0/10"},
            ],
        })
        by_code = {item["code"]: item for item in controlled["references"]}
        enrobe = by_code["160"]
        assert enrobe["appellation_francaise"] == "GB 0/14 CL 4 - 30% AE"
        assert enrobe["appellation_europeenne"] == "EB 14 ASSISE 50/70 30% AE"
        assert enrobe["designation_commerciale"] == ""
        assert enrobe["complement"] == ""
        assert enrobe["designation_produit"] == ""
        assert enrobe["designation_francaise_identifiee"] is True
        assert enrobe["type_produit"] == "GB"
        assert enrobe["famille"] == "Matériaux bitumineux"
        assert enrobe["categorie"] == "Enrobés"
        assert enrobe["libelle_documentaire"] == "GB"
        assert by_code["GNT"]["appellation_francaise"] == "Grave non traitée"
        assert by_code["GNT"]["appellation_europeenne"] == ""
        assert by_code["GNT"]["designation_francaise_identifiee"] is False
        assert by_code["161"]["appellation_europeenne"] == ""
        assert by_code["161"]["appellation_francaise"] == "BBSG 0/10"
        catalogue, site_id = _catalogue(connection)
        connection.execute(
            """
            ALTER TABLE referentiel.reference_production
                ADD COLUMN IF NOT EXISTS libelle_documentaire text NOT NULL DEFAULT ''
            """
        )
        saved = commit_catalogue_import(connection, catalogue["id"], {
            "references": [
                {**enrobe, "site_id": site_id},
                {**by_code["GNT"], "site_id": site_id, "libelle_documentaire": "Grave bitume"},
            ],
        }, "marco@nge.fr")
        stored = {
            item["code"]: item for item in saved["references"]
        }
        assert stored["160"]["appellation_europeenne"] == "EB 14 ASSISE 50/70 30% AE"
        assert stored["160"]["designation_commerciale"] == ""
        assert stored["160"]["libelle_documentaire"] == ""
        assert stored["GNT"]["appellation_francaise"] == "Grave non traitée"
        assert stored["GNT"]["appellation_europeenne"] == ""
        assert stored["GNT"]["libelle_documentaire"] == "Grave bitume"


def test_le_tiret_et_la_colonne_dediee_restent_sans_copie_des_notes_generales(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        controlled = control_catalogue_json(connection, {
            "informations": [{"intitule": "Légende des provenances", "valeur": "A = alluvionnaire"}],
            "references": [{
                "code": "261",
                "designation_francaise": "BB 0/10",
                "designation_europeenne": "EB 10 ROUL 35/50",
                "taux_recyclage": "0",
                "fraisat": "30 %",
                "classe": "-",
                "informations": [
                    {"intitule": "Légende des provenances", "valeur": "A = alluvionnaire"},
                    {"intitule": "Observation de la référence", "valeur": "-"},
                ],
            }],
        })
        reference = controlled["references"][0]
        assert reference["taux_recyclage"] == "30 %"
        assert reference["classe"] == "-"
        assert reference["appellation_francaise"] == "BB 0/10"
        assert reference["appellation_europeenne"] == "EB 10 ROUL 35/50"
        titles = [item["intitule"] for item in reference["informations"]]
        assert "Légende des provenances" not in titles
        assert "Taux de recyclage" in titles
        assert any(item["valeur"] == "-" and item["etat"] == "renseigne" for item in reference["informations"])
        assert controlled["informations"][0]["intitule"] == "Légende des provenances"
