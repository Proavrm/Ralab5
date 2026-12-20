"""Réception opérationnelle du référentiel. Base isolée uniquement."""
from __future__ import annotations

import io

import psycopg
import pytest

from app.services.ftp_catalogue_store import add_parameter, add_synonym, seed_reference
from app.services.ftp_document_depot import complete_deposit
from app.services.ftp_exploitation import product_exploitation, record_utilisation
from app.services.ftp_extraction import store
from app.services.ftp_bibliotheque import library_entries
from app.services.ftp_verification import create_manual_sheet, open_verification, product_sheet, publish, refresh_correspondences, save_draft
from tests.test_ftp_documents import _pdf
from tests.test_ftp_extraction import _payload, _value
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_operationnel"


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


def _publish_manual(connection, name: str, extra: dict | None = None) -> dict:
    created = create_manual_sheet(connection, "marco@example.com", name)
    revision_id = created["dossier"]["revision"]["id"]
    extraction_id = created["verification"]["extraction"]["extraction_id"]
    contenu = created["verification"]["contenu"]
    contenu["famille"] = {
        "extrait": "enrobes",
        "famille_code": "bitumineux",
        "categorie_code": "enrobes",
        "statut": "valide",
        "propositions": [],
    }
    contenu["produit"] = {"action": "creer", "produit_id": None, "nom": name, "origine_recyclee": False}
    contenu["identification"] = {"designation": name, "reference": "MAN-01"}
    contenu["domaines_emploi"] = ["couche de roulement"]
    contenu["resultats"] = [{
        "cle": "pen",
        "resolution": "associe",
        "parametre_code": "penetrabilite",
        "original": {
            "libelle": "Pénétrabilité",
            "nature": "mesure",
            "presence": "connue",
            "type_donnee": "numerique",
            "operateur": "egal",
            "valeur": 42,
            "unite_originale": "1/10 mm",
            "methode": "EN 1426",
            "norme": "EN 1426",
            "conditions": [{"libelle": "température", "valeur": "25", "unite": "°C"}],
        },
        "corrige": {},
    }, {
        "cle": "engagement",
        "resolution": "documentaire",
        "section": "documentaire",
        "original": {
            "libelle": "Engagement du producteur",
            "nature": "information",
            "presence": "connue",
            "valeur_texte": "du 16/10/2024 au 15/04/2025",
            "valeur": "du 16/10/2024 au 15/04/2025",
        },
        "corrige": {},
    }]
    if extra:
        contenu["resultats"].extend(extra.get("resultats") or [])
        contenu.update({key: value for key, value in extra.items() if key != "resultats"})
    save_draft(connection, revision_id, extraction_id, "marco@example.com", contenu)
    return publish(connection, revision_id, extraction_id, "marco@example.com")


def test_saisie_manuelle_et_ftp_partagent_le_modele(database_url, root):
    with psycopg.connect(_native(database_url)) as connection:
        manual = _publish_manual(connection, "BB manuel opérationnel")
        deposited = complete_deposit(
            connection, root, io.BytesIO(_pdf(b"ftp-operationnel")), "ftp-operationnel.pdf", "marco@example.com", {},
        )
        revision_id = deposited["revision"]["id"]
        saved = store(connection, revision_id, _payload(
            deposited,
            produits=[{
                "temp_id": "P1",
                "designation": "BB documentaire opérationnel",
                "reference": "DOC-01",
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
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = opened["contenu"]
        contenu["famille"] = {
            "extrait": "enrobes",
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": [],
        }
        contenu["produit"] = {"action": "creer", "nom": "BB documentaire opérationnel", "origine_recyclee": False}
        contenu["resultats"][0]["resolution"] = "associe"
        contenu["resultats"][0]["parametre_code"] = "penetrabilite"
        save_draft(connection, revision_id, saved["extraction_id"], "marco@example.com", contenu)
        documentary = publish(connection, revision_id, saved["extraction_id"], "marco@example.com")

        manual_sheet = product_sheet(connection, manual["produit_id"])
        documentary_sheet = product_sheet(connection, documentary["produit_id"])
        assert manual_sheet["famille_code"] == documentary_sheet["famille_code"] == "bitumineux"
        assert manual_sheet["categorie_code"] == documentary_sheet["categorie_code"] == "enrobes"
        assert any(item["parametre_code"] == "penetrabilite" and float(item["valeur"]) == 42 for item in manual_sheet["resultats"])
        assert any(item["parametre_code"] == "penetrabilite" and float(item["valeur"]) == 42 for item in documentary_sheet["resultats"])
        stored = connection.execute(
            "SELECT count(*) FROM referentiel.resultat WHERE version_id = %s AND parametre_code_fige = 'penetrabilite'",
            (manual["version_id"],),
        ).fetchone()[0]
        assert stored == 1


def test_consultation_publiee_sans_brouillon(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        published = _publish_manual(connection, "BB sans brouillon")
        connection.execute(
            """
            DELETE FROM referentiel.verification_brouillon
            WHERE revision_id IN (
                SELECT revision_id FROM referentiel.revision_version WHERE version_id = %s
            )
            """,
            (published["version_id"],),
        )
        connection.commit()
        sheet = product_sheet(connection, published["produit_id"])
        assert sheet["domaine"] == "couche de roulement"
        assert sheet["reference"] == "MAN-01"
        assert sheet["engagement"]["fin"] == "2025-04-15"
        assert any(item["parametre_code"] == "penetrabilite" for item in sheet["resultats"])
        assert sheet["representation"]["resultats"]
        exploitation = product_exploitation(connection, published["produit_id"])
        assert exploitation["version_id"] == published["version_id"]
        assert any(item["parametre_code"] == "penetrabilite" and item["conditions"] for item in exploitation["resultats"])


def test_parametre_inconnu_puis_correspondance_reutilisee(database_url, root):
    with psycopg.connect(_native(database_url)) as connection:
        published = _publish_manual(connection, "BB paramètre inconnu", {
            "resultats": [{
                "cle": "inconnu",
                "resolution": "attente",
                "parametre_code": "",
                "original": {
                    "libelle": "Indice maison",
                    "nature": "mesure",
                    "presence": "connue",
                    "valeur": 7,
                    "unite_originale": "",
                },
                "corrige": {},
            }],
        })
        sheet = product_sheet(connection, published["produit_id"])
        assert any(item["libelle"] == "Indice maison" for item in sheet["resultats"])
        created = add_parameter(connection, {
            "code": "indice_maison",
            "libelle": "Indice maison",
            "type_donnee": "numerique",
            "unite": "",
            "familles": ["bitumineux"],
            "categories": ["enrobes"],
        })
        add_synonym(connection, created["code"], "Indice maison")
        connection.commit()
        found = connection.execute(
            """
            SELECT p.code
            FROM referentiel.parametre_synonyme s
            JOIN referentiel.parametre p ON p.id = s.parametre_id
            WHERE s.libelle = 'Indice maison'
            """
        ).fetchone()
        assert found[0] == "indice_maison"
        linked = connection.execute(
            """
            SELECT 1
            FROM referentiel.parametre_categorie pc
            JOIN referentiel.parametre p ON p.id = pc.parametre_id
            JOIN referentiel.categorie c ON c.id = pc.categorie_id
            WHERE p.code = 'indice_maison' AND c.code = 'enrobes'
            """
        ).fetchone()
        assert linked is not None
        deposited = complete_deposit(
            connection, root, io.BytesIO(_pdf(b"indice-maison-reemploi")), "indice-maison.pdf", "marco@example.com", {},
        )
        revision_id = deposited["revision"]["id"]
        saved = store(connection, revision_id, _payload(
            deposited,
            produits=[{
                "temp_id": "P1",
                "designation": "BB réemploi synonyme",
                "reference": "SYN-01",
                "famille_code": "enrobes",
                "categorie": None,
                "fabricant": None,
                "fournisseur": None,
                "sites": [],
                "domaines_emploi": [],
                "formulations": [],
            }],
            resultats=[_value(
                parametre_code="",
                libelle="Indice maison",
                formulation_temp_id=None,
                valeur=7,
                unite_originale="",
                conditions=[],
                methode="",
                norme="",
            )],
            series=[],
            laboratoires_essais=[],
            auteurs=[],
            organisations_emettrices=[],
            contradictions=[],
            avertissements=[],
        ), "marco@example.com")
        connection.commit()
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        refreshed = refresh_correspondences(opened["contenu"], connection)
        reused = refreshed["resultats"][0]
        assert reused["parametre_code"] == "indice_maison"
        assert reused["resolution"] in {"connu", "reconnue", "associe"}


def test_second_document_complete_sans_doublon(database_url, root):
    with psycopg.connect(_native(database_url)) as connection:
        first = _publish_manual(connection, "BB complément")
        deposited = complete_deposit(
            connection, root, io.BytesIO(_pdf(b"second-document")), "second.pdf", "marco@example.com", {},
        )
        revision_id = deposited["revision"]["id"]
        saved = store(connection, revision_id, _payload(
            deposited,
            produits=[{
                "temp_id": "P1",
                "designation": "BB complément",
                "reference": "MAN-01",
                "famille_code": "enrobes",
                "categorie": None,
                "fabricant": None,
                "fournisseur": None,
                "sites": [],
                "domaines_emploi": [],
                "formulations": [],
            }],
            resultats=[_value(parametre_code="penetrabilite", libelle="Pénétrabilité", formulation_temp_id=None, valeur=40)],
            series=[],
            laboratoires_essais=[],
            auteurs=[],
            organisations_emettrices=[],
            contradictions=[],
            avertissements=[],
        ), "marco@example.com")
        connection.commit()
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = opened["contenu"]
        contenu["famille"] = {
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": [],
        }
        contenu["produit"] = {
            "action": "rattacher",
            "produit_id": first["produit_id"],
            "nom": "BB complément",
            "confirmation": "revision",
        }
        contenu["resultats"][0]["resolution"] = "associe"
        contenu["resultats"][0]["parametre_code"] = "penetrabilite"
        save_draft(connection, revision_id, saved["extraction_id"], "marco@example.com", contenu)
        second = publish(connection, revision_id, saved["extraction_id"], "marco@example.com")
        assert second["produit_id"] == first["produit_id"]
        products = connection.execute(
            "SELECT count(*) FROM referentiel.produit WHERE nom = 'BB complément'"
        ).fetchone()[0]
        versions = connection.execute(
            "SELECT statut FROM referentiel.version_technique WHERE produit_id = %s ORDER BY numero",
            (first["produit_id"],),
        ).fetchall()
        assert products == 1
        assert [row[0] for row in versions] == ["archivee", "publiee"]
        sheet = product_sheet(connection, first["produit_id"])
        assert any(float(item["valeur"]) == 40 for item in sheet["resultats"] if item.get("parametre_code") == "penetrabilite")


def test_selection_et_utilisation_consommateur(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        published = _publish_manual(connection, "BB consommateur")
        exploitation = product_exploitation(connection, published["produit_id"])
        saved = record_utilisation(
            connection,
            published["version_id"],
            "pmt",
            exploitation["resultats"],
        )
        connection.commit()
        assert saved["enregistrees"] >= 1
        frozen = connection.execute(
            """
            SELECT consommateur_texte, libelle_fige, valeur_figee
            FROM referentiel.reference_utilisation
            WHERE version_id = %s
            """,
            (published["version_id"],),
        ).fetchone()
        assert frozen[0] == "pmt"
        assert frozen[1] == "Pénétrabilité"
        listed = library_entries(connection, {"q": "BB consommateur"})
        entry = next(item for item in listed["entrees"] if item.get("produit_id") == published["produit_id"])
        assert entry["validite"] == "expiree"
        assert entry["selectable"] is False
        assert entry["traitement"] == "publiee"
        assert entry["disponibilite"] == "disponible"
