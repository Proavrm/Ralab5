"""Indépendance des rôles, sites et désignation commerciale. Base isolée."""
from __future__ import annotations

import io

import psycopg
import pytest

from app.services.ftp_annuaire import add_site_organisation, list_directory
from app.services.ftp_catalogue_store import seed_reference
from app.services.ftp_document_depot import complete_deposit
from app.services.ftp_extraction import store
from app.services.ftp_verification import list_organisations, open_verification, product_sheet, publish, refresh_correspondences, save_draft
from tests.test_ftp_documents import _pdf
from tests.test_ftp_extraction import _payload, _value
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_acteurs"


@pytest.fixture(scope="module")
def database_url():
    url = _recreate(DATABASE)
    try:
        completed = _alembic(url, "upgrade", "heads")
        if completed.returncode != 0:
            raise AssertionError((completed.stderr or "") + (completed.stdout or ""))
        with psycopg.connect(_native(url)) as connection:
            seed_reference(connection)
            connection.commit()
        yield url
    finally:
        _drop(DATABASE)


@pytest.fixture()
def root(tmp_path):
    return tmp_path / "storage"


def test_roles_sites_et_designation_restent_independants(database_url, root):
    with psycopg.connect(_native(database_url)) as connection:
        fabricant_id = connection.execute(
            "INSERT INTO referentiel.organisation (nom, sigle) VALUES ('Producteur Essai', 'PEX') RETURNING id"
        ).fetchone()[0]
        fournisseur_id = connection.execute(
            "INSERT INTO referentiel.organisation (nom, sigle) VALUES ('Fournisseur Essai', 'FEX') RETURNING id"
        ).fetchone()[0]
        site_id = connection.execute(
            "INSERT INTO referentiel.site (nom, type_site, organisation_id) VALUES ('Varennes-sur-Morge', 'centrale_enrobage', %s) RETURNING id",
            (fabricant_id,),
        ).fetchone()[0]
        isole_id = connection.execute(
            "INSERT INTO referentiel.site (nom, type_site) VALUES ('Site isolé', 'autre') RETURNING id"
        ).fetchone()[0]
        lab_id = connection.execute(
            "INSERT INTO core.laboratoires (code, nom) VALUES ('LYO', 'Lyon') RETURNING id"
        ).fetchone()[0]
        add_site_organisation(connection, int(site_id), {"organisation_id": int(fournisseur_id), "role": "fournisseur"}, "essai")
        connection.commit()

        directory = list_directory(connection)
        listed = list_organisations(connection)
        varennes = next(item for item in directory["sites"] if item["id"] == int(site_id))
        listed_site = next(item for item in listed["sites"] if item["id"] == int(site_id))
        isole = next(item for item in listed["sites"] if item["id"] == int(isole_id))
        roles = {(item["sigle"] or item["nom"], item["role"]) for item in varennes["organisations"]}
        assert ("PEX", "exploitant") in roles or any(item["id"] == int(fabricant_id) for item in varennes["organisations"])
        assert ("FEX", "fournisseur") in roles
        assert listed_site["organisations"]
        assert isole["organisations"] == []
        assert isole["organisation"] == ""

        deposited = complete_deposit(
            connection, root, io.BytesIO(_pdf(b"ftp-acteurs")), "ftp-acteurs.pdf", "marco@example.com", {},
        )
        revision_id = deposited["revision"]["id"]
        saved = store(connection, revision_id, _payload(
            deposited,
            produits=[{
                "temp_id": "P1",
                "designation": "BB acteurs",
                "reference": "ACT-01",
                "famille_code": "enrobes",
                "categorie": None,
                "fabricant": "Producteur Essai",
                "fournisseur": "Fournisseur Essai",
                "sites": ["Varennes-sur-Morge"],
                "domaines_emploi": ["couche de roulement"],
                "formulations": [],
            }],
            resultats=[
                _value(parametre_code="penetrabilite", libelle="Pénétrabilité", formulation_temp_id=None, valeur=42),
                _value(
                    parametre_code="",
                    libelle="Désignation commerciale",
                    formulation_temp_id=None,
                    nature="information",
                    type_donnee="texte",
                    valeur=None,
                    valeur_texte="Poste client",
                    unite_originale="",
                    conditions=[],
                    methode="",
                    norme="",
                ),
            ],
            series=[],
            laboratoires_essais=[],
            auteurs=[],
            organisations_emettrices=[],
            contradictions=[{"sujet": "Teneur", "detail": "Deux valeurs 5,1 et 5,2"}],
            avertissements=[],
        ), "marco@example.com")
        connection.commit()
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = opened["contenu"]
        contenu["famille"] = {
            "extrait": "enrobes",
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": [],
        }
        contenu["produit"] = {"action": "creer", "nom": "BB acteurs", "origine_recyclee": False}
        contenu["acteurs"] = [
            {"role": "laboratoire_emetteur", "nom": "Lyon", "action": "rattacher", "laboratoire_id": int(lab_id), "laboratoire_interne": True},
            {"role": "fabricant", "nom": "Producteur Essai", "action": "rattacher", "organisation_id": int(fabricant_id)},
            {"role": "fournisseur", "nom": "Fournisseur Essai", "action": "rattacher", "organisation_id": int(fournisseur_id)},
            {"role": "site", "nom": "Varennes-sur-Morge", "action": "rattacher", "site_id": int(site_id)},
        ]
        contenu["identification"] = {
            **(contenu.get("identification") or {}),
            "designation_commerciale": "Poste client",
        }
        contenu["identification_complementaire"] = {
            **(contenu.get("identification_complementaire") or {}),
            "designation_commerciale": {
                "valeur": "Poste client",
                "provenance": "manuelle",
                "auteur": "marco@example.com",
                "date": "",
                "source": "saisie",
            },
        }
        for item in contenu["resultats"]:
            if item.get("parametre_code") == "penetrabilite":
                item["resolution"] = "associe"
        save_draft(connection, revision_id, saved["extraction_id"], "marco@example.com", contenu)
        connection.commit()

        restored = open_verification(connection, revision_id, saved["extraction_id"])["contenu"]
        roles_restored = [(item["role"], item["nom"], item.get("site_id"), item.get("organisation_id"), item.get("laboratoire_id")) for item in restored["acteurs"]]
        assert ("laboratoire_emetteur", "Lyon", None, None, int(lab_id)) in [
            (role, nom, site, org, lab) for role, nom, site, org, lab in roles_restored
        ]
        site_actor = next(item for item in restored["acteurs"] if item["role"] == "site")
        lab_actor = next(item for item in restored["acteurs"] if item["role"] == "laboratoire_emetteur")
        assert site_actor["site_id"] == int(site_id)
        assert lab_actor.get("site_id") in (None, "")
        assert restored["identification"]["designation_commerciale"] == "Poste client"

        restored["identification"]["designation_commerciale"] = ""
        restored["identification_complementaire"]["designation_commerciale"] = {
            "valeur": "",
            "provenance": "manuelle",
            "auteur": "marco@example.com",
            "date": "",
            "source": "saisie",
        }
        save_draft(connection, revision_id, saved["extraction_id"], "marco@example.com", restored)
        connection.commit()
        cleared = open_verification(connection, revision_id, saved["extraction_id"])["contenu"]
        assert cleared["identification"]["designation_commerciale"] == ""
        assert next(item for item in cleared["acteurs"] if item["role"] == "site")["nom"] == "Varennes-sur-Morge"
        assert next(item for item in cleared["acteurs"] if item["role"] == "laboratoire_emetteur")["nom"] == "Lyon"

        published = publish(connection, revision_id, saved["extraction_id"], "marco@example.com")
        sheet = product_sheet(connection, published["produit_id"])
        assert sheet["designation_commerciale"] == ""
        sites = [item["nom"] for item in sheet["sites"]]
        assert sites == ["Varennes-sur-Morge"]
        assert "Lyon" not in sites
        fabricants = [item["nom"] for item in sheet["fabricants"]]
        assert "Producteur Essai" in fabricants
        linked_sites = connection.execute(
            "SELECT site.nom FROM referentiel.produit_site lien JOIN referentiel.site site ON site.id = lien.site_id WHERE lien.produit_id = %s",
            (published["produit_id"],),
        ).fetchall()
        assert [row[0] for row in linked_sites] == ["Varennes-sur-Morge"]
        lab_links = connection.execute(
            """
            SELECT laboratoire_id, laboratoire_externe_id
            FROM referentiel.version_laboratoire
            WHERE version_id = %s
            """,
            (published["version_id"],),
        ).fetchall()
        assert any(row[0] == int(lab_id) for row in lab_links)


def test_correction_humaine_conserve_original_et_survit_au_recalcul(database_url, root):
    with psycopg.connect(_native(database_url)) as connection:
        deposited = complete_deposit(
            connection, root, io.BytesIO(_pdf(b"ftp-edition")), "ftp-edition.pdf", "marco@example.com", {},
        )
        revision_id = deposited["revision"]["id"]
        saved = store(connection, revision_id, _payload(
            deposited,
            produits=[{
                "temp_id": "P1",
                "designation": "BB edition",
                "reference": "ED-01",
                "famille_code": "enrobes",
                "categorie": None,
                "fabricant": None,
                "fournisseur": None,
                "sites": [],
                "domaines_emploi": ["couche de roulement"],
                "formulations": [],
            }],
            resultats=[_value(parametre_code="penetrabilite", libelle="Pénétrabilité", formulation_temp_id=None, valeur=42)],
            series=[],
            laboratoires_essais=[],
            auteurs=[],
            organisations_emettrices=[],
            contradictions=[],
            avertissements=[],
        ), "marco@example.com")
        connection.commit()
        original = connection.execute(
            "SELECT interpretation FROM referentiel.extraction WHERE id = %s",
            (saved["extraction_id"],),
        ).fetchone()[0]
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = opened["contenu"]
        contenu["famille"] = {
            "extrait": "enrobes",
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": [],
        }
        contenu["produit"] = {"action": "creer", "nom": "BB edition", "origine_recyclee": False}
        contenu["identification"] = {
            **(contenu.get("identification") or {}),
            "reference": "ED-02",
            "designation_commerciale": "",
        }
        row = contenu["resultats"][0]
        row["corrige"] = {"valeur": "", "unite_originale": "1/10 mm", "methode": "EN 1426 corrigée"}
        row["resolution"] = "associe"
        row["parametre_code"] = "penetrabilite"
        contenu["acteurs"] = [
            {"role": "fabricant", "nom": "Fabricant A", "action": "attente"},
            {"role": "site", "nom": "Site A", "action": "attente"},
        ]
        contenu["acteurs"][0]["nom"] = "Fabricant B"
        contenu["resultats"].append({
            "cle": "ajout-manuel",
            "resolution": "documentaire",
            "section": "documentaire",
            "original": {"libelle": "Mention ajoutée", "nature": "information", "presence": "connue", "valeur_texte": "saisie"},
            "corrige": {},
        })
        save_draft(connection, revision_id, saved["extraction_id"], "marco@example.com", contenu)
        connection.commit()
        restored = open_verification(connection, revision_id, saved["extraction_id"])["contenu"]
        assert restored["identification"]["reference"] == "ED-02"
        assert restored["identification"]["designation_commerciale"] == ""
        assert restored["resultats"][0]["original"]["valeur"] == 42
        assert restored["resultats"][0]["corrige"]["valeur"] == ""
        assert restored["resultats"][0]["corrige"]["methode"] == "EN 1426 corrigée"
        assert restored["acteurs"][0]["nom"] == "Fabricant B"
        assert restored["acteurs"][1]["nom"] == "Site A"
        assert any(item["cle"] == "ajout-manuel" for item in restored["resultats"])
        refreshed = refresh_correspondences(restored, connection)
        assert refreshed["resultats"][0]["corrige"]["valeur"] == ""
        assert refreshed["resultats"][0]["corrige"]["methode"] == "EN 1426 corrigée"
        stored = connection.execute(
            "SELECT interpretation FROM referentiel.extraction WHERE id = %s",
            (saved["extraction_id"],),
        ).fetchone()[0]
        assert stored == original
        refreshed["acteurs"] = [{**item, "action": "ecarter"} for item in refreshed.get("acteurs") or []]
        save_draft(connection, revision_id, saved["extraction_id"], "marco@example.com", refreshed)
        connection.commit()
        published = publish(connection, revision_id, saved["extraction_id"], "marco@example.com")
        sheet = product_sheet(connection, published["produit_id"])
        assert sheet["reference"] == "ED-02"
        published_value = connection.execute(
            """
            SELECT presence, valeur_numerique, methode_figee
            FROM referentiel.resultat
            WHERE version_id = %s AND parametre_code_fige = 'penetrabilite'
            """,
            (published["version_id"],),
        ).fetchone()
        assert published_value[0] == "absente"
        assert published_value[1] is None
        assert published_value[2] == "EN 1426 corrigée"
        assert sheet["reference"] == "ED-02"
