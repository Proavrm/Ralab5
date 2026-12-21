"""Vérification et publication FTP. Base isolée, sans publication automatique."""
from __future__ import annotations

import json

import pytest

import psycopg
from psycopg.errors import UniqueViolation

from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_extraction import store
from app.services.ftp_catalogue_store import REFERENCE_CODES, add_parameter, ensure_reference_parameters
from app.services.ftp_catalogue import PROPOSITION
from app.services.ftp_verification import (
    _insert_result,
    open_verification,
    product_sheet,
    publication_problems,
    publish,
    save_draft,
)
from tests.test_ftp_extraction import _deposit, _payload, _value
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_verification"


def _upgrade_ftp(url: str) -> None:
    for revision in ("0022_ftp_organisations_sites", "0027_ftp_numero"):
        completed = _alembic(url, "upgrade", revision)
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
        from app.services.ftp_document_depot import list_documents
        from app.services.ftp_verification import prepare_next_version, product_sheet
        sheet = product_sheet(connection, published["produit_id"])
        assert sheet["version"]["numero"] == 1
        assert sheet["version"]["statut"] == "publiee"
        assert sheet["identifiant"] == f"FTP{int(sheet['numero_ftp']):03d}.01"
        assert sheet["identifiant"] != sheet["reference"]
        assert any(item["libelle"] == "Pénétrabilité" and float(item["valeur"]) == 42 for item in sheet["resultats"])
        with pytest.raises(FtpDocumentError, match="déjà publiée"):
            publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        listed = next(item for item in list_documents(connection) if item["revision"]["id"] == revision_id)
        assert listed["statut"] == "traitee"
        assert listed["statut_extraction"] == "interpretee"
        prepared = prepare_next_version(connection, published["produit_id"], "marco@nge.fr")
        kept = connection.execute(
            "SELECT version.statut, resultat.valeur_numerique FROM referentiel.version_technique version JOIN referentiel.resultat resultat ON resultat.version_id = version.id WHERE version.id = %s",
            (published["version_id"],),
        ).fetchone()
        again = product_sheet(connection, published["produit_id"])
        assert again["numero_ftp"] == sheet["numero_ftp"]
        assert again["identifiant"] == sheet["identifiant"]
        assert again["version"]["statut"] == "publiee"
        assert any(item["numero"] == 2 and item["statut"] == "brouillon" for item in again["versions"])
        from app.services.ftp_verification import list_products, withdraw_published
        fingerprint = connection.execute(
            "SELECT empreinte_sha256 FROM referentiel.revision_documentaire WHERE id = %s",
            (revision_id,),
        ).fetchone()[0]
        withdrawn = withdraw_published(connection, published["produit_id"], "marco@nge.fr", "Reprise documentaire")
        assert withdrawn["retire"] is True
        assert connection.execute(
            "SELECT statut FROM referentiel.version_technique WHERE id = %s",
            (published["version_id"],),
        ).fetchone()[0] == "archivee"
        assert connection.execute(
            "SELECT empreinte_sha256 FROM referentiel.revision_documentaire WHERE id = %s",
            (revision_id,),
        ).fetchone()[0] == fingerprint
        assert all(item["id"] != published["produit_id"] for item in list_products(connection))
    assert published["publie"] is True
    assert prepared["numero"] == 2
    assert prepared["statut"] == "brouillon"
    assert kept[0] == "publiee"
    assert float(kept[1]) == 42
    assert again["version"]["numero"] == 1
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


def test_un_parametre_deja_cree_est_retrouve_sans_doublon(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        first = add_parameter(connection, {"code": "repartition_test", "libelle": "Répartition", "type_donnee": "numerique"})
        again = add_parameter(connection, {"code": "repartition_test", "libelle": "Répartition", "type_donnee": "numerique", "unite": "%"})
        assert again["id"] == first["id"]
        assert connection.execute("SELECT count(*) FROM referentiel.parametre WHERE code = 'repartition_test'").fetchone()[0] == 1
        with pytest.raises(FtpDocumentError) as refused:
            add_parameter(connection, {"code": "repartition_test", "libelle": "Autre répartition", "type_donnee": "numerique"})
        assert "Répartition" in refused.value.message
        assert "Choisissez" in refused.value.message
        connection.rollback()


def test_les_conditions_et_les_coordonnees_suivent_la_contrainte_postgres(database_url, root):
    revision = _deposit(database_url, root, token=b"contexte-its")
    revision_id = revision["revision"]["id"]

    def measure(label, state, value):
        return {
            "cle": label,
            "resolution": "associe",
            "parametre_code": "resistance_traction_indirecte",
            "original": {
                "libelle": label,
                "nature": "mesure",
                "type_donnee": "numerique",
                "presence": "connue",
                "operateur": "egal",
                "valeur": value,
                "unite_originale": "kPa",
                "conditions": [{"libelle": "État", "valeur": state}],
            },
        }

    def point(sieve, label):
        return {
            "cle": f"{label}-{sieve}",
            "resolution": "associe",
            "parametre_code": "granulometrie",
            "original": {
                "libelle": label,
                "nature": "mesure",
                "type_donnee": "numerique",
                "presence": "connue",
                "operateur": "egal",
                "valeur": 40,
                "unite_originale": "%",
                "coordonnees": {"tamis": sieve},
            },
        }

    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision_id, _minimal(revision), "marco@nge.fr")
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
        contenu["produit"] = {"action": "creer", "produit_id": None, "nom": "Contrôle de contexte", "origine_recyclee": False}
        contenu["acteurs"] = []
        contenu["resultats"] = [measure("ITS_D à 15°C", "sèche", 836), measure("ITS_W à 15°C", "humide", 698)]
        contenu["series"] = [{
            "cle": "serie-controle",
            "original": {
                "famille_serie": "granulometrie",
                "libelle": "Mélange",
                "methode": "",
                "norme": "",
                "axes": [{"nom": "tamis", "unite": "mm"}],
            },
            "points": [point(0.063, "Passant"), point(2, "Passant"), point(10, "Passant"), point("A", "E"), point("A", "Vides")],
        }]
        assert publication_problems(contenu) == []
        repeated = json.loads(json.dumps(contenu))
        repeated["resultats"][1]["original"]["conditions"] = [{"libelle": "État", "valeur": "sèche"}]
        assert any("ITS_D à 15°C" in item and "ITS_W à 15°C" in item for item in publication_problems(repeated))
        repeated_point = json.loads(json.dumps(contenu))
        repeated_point["series"][0]["points"][4]["original"]["libelle"] = "E"
        assert publication_problems(repeated_point)
        category_id = connection.execute(
            """
            SELECT c.id
            FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE f.code = 'bitumineux' AND c.code = 'enrobes'
            """
        ).fetchone()[0]
        draft_product_id = connection.execute(
            "INSERT INTO referentiel.produit (categorie_id, nom, origine_recyclee) VALUES (%s, %s, false) RETURNING id",
            (category_id, "Brouillon de contexte"),
        ).fetchone()[0]
        draft_version_id = connection.execute(
            "INSERT INTO referentiel.version_technique (produit_id, numero, statut) VALUES (%s, 1, 'brouillon') RETURNING id",
            (draft_product_id,),
        ).fetchone()[0]
        draft_serie_id = connection.execute(
            """
            INSERT INTO referentiel.serie (version_id, famille_serie, libelle)
            VALUES (%s, 'granulometrie', 'Contrôle')
            RETURNING id
            """,
            (draft_version_id,),
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO referentiel.serie_axe (serie_id, ordre, nom) VALUES (%s, 1, 'tamis')",
            (draft_serie_id,),
        )
        parameter_id = connection.execute(
            "SELECT id FROM referentiel.parametre WHERE code = 'granulometrie'"
        ).fetchone()[0]
        _insert_result(connection, draft_version_id, revision_id, parameter_id, point("A", "E"), "marco@nge.fr", draft_serie_id)
        connection.execute("SAVEPOINT doublon")
        with pytest.raises(UniqueViolation):
            _insert_result(connection, draft_version_id, revision_id, parameter_id, point("A", "E"), "marco@nge.fr", draft_serie_id)
        connection.execute("ROLLBACK TO SAVEPOINT doublon")
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        measures = connection.execute(
            """
            SELECT r.parametre_libelle_fige, r.empreinte_contexte, c.valeur_texte
            FROM referentiel.resultat r
            JOIN referentiel.resultat_condition c ON c.resultat_id = r.id
            WHERE r.version_id = %s AND r.serie_id IS NULL
            ORDER BY c.valeur_texte
            """,
            (published["version_id"],),
        ).fetchall()
        points = connection.execute(
            """
            SELECT r.parametre_libelle_fige, r.empreinte_contexte,
                   coord.valeur_numerique, coord.valeur_texte
            FROM referentiel.resultat r
            JOIN referentiel.resultat_coordonnee coord ON coord.resultat_id = r.id
            WHERE r.version_id = %s AND r.serie_id IS NOT NULL
            """,
            (published["version_id"],),
        ).fetchall()
    assert published["publie"] is True
    assert [row[2] for row in measures] == ["humide", "sèche"]
    assert measures[0][1] != measures[1][1]
    assert len(points) == 5
    assert len({row[1] for row in points}) == 5


def test_une_condition_n_est_pas_reprise_comme_resultat():
    from app.services.ftp_verification import _measured_series, documentary_condition_labels, documentary_results

    found = documentary_results({
        "resultats": [
            {
                "section": "condition",
                "resolution": "documentaire",
                "original": {"libelle": "7,5 % VIDES", "valeur": 7.5, "presence": "connue", "nature": "information"},
            },
            {
                "section": "melange",
                "resolution": "documentaire",
                "original": {"libelle": "Teneur en liant", "valeur": 5.8, "presence": "connue", "nature": "mesure"},
            },
        ],
    })
    assert [item["libelle"] for item in found] == ["Teneur en liant"]
    labels = documentary_condition_labels({
        "resultats": [
            {"section": "condition", "original": {"libelle": "7,5% VIDES", "nature": "condition_essai"}},
        ],
    })
    stored = [{"libelle": "7,5% VIDES", "valeur": 7.5}, {"libelle": "Teneur en liant", "valeur": 5.8}]
    assert [item["libelle"] for item in stored if item["libelle"] not in labels] == ["Teneur en liant"]
    visible = _measured_series([
        {"famille_serie": "pcg", "points": [{"valeur": None}]},
        {"famille_serie": "granulometrie", "points": [{"valeur": 100}]},
    ])
    assert [item["famille_serie"] for item in visible] == ["granulometrie"]


def test_la_correction_publiee_conserve_le_document_et_une_seule_fiche(database_url, root):
    from app.services.ftp_verification import abandon_correction, begin_correction, open_verification, publish_correction, save_draft

    revision = _deposit(database_url, root)
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision_id, _minimal(revision), "marco@nge.fr")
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
        contenu["produit"] = {"action": "creer", "produit_id": None, "nom": "BB correction isolée", "origine_recyclee": False}
        contenu["resultats"][0]["resolution"] = "associe"
        contenu["resultats"][0]["parametre_code"] = "penetrabilite"
        contenu["series"] = [{
            "cle": "pcg-vide",
            "original": {"famille_serie": "pcg", "libelle": "PCG", "axes": []},
            "points": [{"cle": "vide", "resolution": "documentaire", "section": "condition", "original": {"libelle": "PCG", "presence": "connue", "valeur": None}}],
        }]
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        product_id = published["produit_id"]
        extractions = connection.execute(
            "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s",
            (revision_id,),
        ).fetchone()[0]
        documents = connection.execute("SELECT count(*) FROM referentiel.document").fetchone()[0]
        started = begin_correction(connection, product_id, "marco@nge.fr")
        assert started["revision_id"] == revision_id
        assert connection.execute(
            "SELECT count(*) FROM referentiel.version_technique WHERE produit_id = %s",
            (product_id,),
        ).fetchone()[0] == 1
        current = open_verification(connection, revision_id, saved["extraction_id"])["contenu"]
        current["resultats"][0]["corrige"] = {"valeur": 99}
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", current)
        abandon_correction(connection, product_id, "marco@nge.fr")
        restored = open_verification(connection, revision_id, saved["extraction_id"])["contenu"]
        assert restored["resultats"][0].get("corrige", {}).get("valeur") != 99
        assert connection.execute(
            "SELECT statut FROM referentiel.version_technique WHERE id = %s",
            (published["version_id"],),
        ).fetchone()[0] == "publiee"
        begin_correction(connection, product_id, "marco@nge.fr")
        edited = open_verification(connection, revision_id, saved["extraction_id"])["contenu"]
        edited["resultats"][0]["corrige"] = {"valeur": 40}
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", edited)
        corrected = publish_correction(connection, product_id, "marco@nge.fr", "Valeur de pénétrabilité mal transcrite")
        assert corrected["revision_id"] == revision_id
        assert corrected["precedente_id"] == published["version_id"]
        assert connection.execute(
            "SELECT statut FROM referentiel.version_technique WHERE id = %s",
            (published["version_id"],),
        ).fetchone()[0] == "archivee"
        assert connection.execute(
            "SELECT statut, motif_revision FROM referentiel.version_technique WHERE id = %s",
            (corrected["version_id"],),
        ).fetchone() == ("publiee", "Valeur de pénétrabilité mal transcrite")
        assert connection.execute(
            "SELECT count(*) FROM referentiel.version_technique WHERE produit_id = %s AND statut = 'publiee'",
            (product_id,),
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s",
            (revision_id,),
        ).fetchone()[0] == extractions
        assert connection.execute("SELECT count(*) FROM referentiel.document").fetchone()[0] == documents
        assert connection.execute(
            "SELECT count(*) FROM referentiel.serie WHERE famille_serie = 'pcg' AND version_id = %s",
            (corrected["version_id"],),
        ).fetchone()[0] == 0
        sheet = __import__("app.services.ftp_verification", fromlist=["product_sheet"]).product_sheet(connection, product_id)
        assert sheet["revision_id"] == revision_id
        assert sheet["correction_en_cours"] is False
        labels = [item["libelle"] for item in sheet["resultats"]]
        assert "7,5 % VIDES" not in labels
        assert all(item.get("famille_serie") != "pcg" for item in sheet["series"])


def _interval_row(label, code, method, standard, location, low, high):
    return {
        "resolution": "connu",
        "parametre_code": code,
        "original": {
            "libelle": label,
            "nature": "exigence",
            "methode": method,
            "norme": standard,
            "emplacement": location,
            "valeur": None,
            "valeur_min": low,
            "valeur_max": high,
            "unite_originale": "%",
            "conditions": [],
            "presence": "connue",
            "type_donnee": "intervalle",
            "operateur": "intervalle",
        },
    }


def _technical_row(label, code, nature, method, standard, location, value):
    return {
        "resolution": "connu",
        "parametre_code": code,
        "original": {
            "libelle": label,
            "nature": nature,
            "methode": method,
            "norme": standard,
            "emplacement": location,
            "valeur": value,
            "conditions": [],
            "presence": "connue",
            "type_donnee": "numerique",
            "operateur": "egal",
        },
    }


def test_le_contexte_technique_distingue_les_faux_doublons():
    contenu = {
        "famille": {"statut": "valide", "famille_code": "bitumineux", "categorie_code": "enrobes"},
        "produit": {"action": "creer", "nom": "Contrôle de contexte", "origine_recyclee": False},
        "resultats": [
            _technical_row("INDICE VIDES", "teneur_vides", "mesure", "Méthode B", "EN 12697-12", "Sensibilité à l'Eau", 8.6),
            _technical_row("Vides", "teneur_vides", "mesure", "Annexe C IT-CY", "NF EN 12697-26", "Module de rigidité", 6.5),
            _technical_row("% de vides des éprouvettes", "teneur_vides", "mesure", "", "EN 12697-22", "ESSAI D'ORNIERAGE", 6.4),
            _technical_row("Vides", "teneur_vides", "mesure", "Annexe D 4PB-BR", "EN 12697-24", "ESSAI DE FATIGUE", 6.1),
            _technical_row("MVR", "masse_volumique_reelle_enrobe", "mesure", "Par calcul", "NF EN 12697-5", "NF EN 12697-5", 2.471),
            _technical_row("MVR", "masse_volumique_reelle_enrobe", "mesure", "Par volumetrique", "NF EN 12697-5", "NF EN 12697-5", 2.475),
            _technical_row("Vides", "teneur_vides", "exigence", "Annexe C IT-CY", "NF EN 12697-26", "Module de rigidité", None),
            _technical_row("Vides", "teneur_vides", "exigence", "Annexe D 4PB-BR", "EN 12697-24", "ESSAI DE FATIGUE", None),
        ],
    }
    collisions = [item for item in publication_problems(contenu) if "teneur_vides" in item or "masse_volumique_reelle_enrobe" in item]
    assert collisions == []
    contradicted = json.loads(json.dumps(contenu))
    contradicted["resultats"].append(
        _technical_row("INDICE VIDES", "teneur_vides", "mesure", "Méthode B", "EN 12697-12", "Sensibilité à l'Eau", 9.1)
    )
    assert any("se contredisent" in item and "INDICE VIDES" in item for item in publication_problems(contradicted))
    duplicated = json.loads(json.dumps(contenu))
    duplicated["resultats"].append(
        _technical_row("INDICE VIDES", "teneur_vides", "mesure", "Méthode B", "EN 12697-12", "Sensibilité à l'Eau", 8.6)
    )
    assert any("même résultat" in item and "INDICE VIDES" in item for item in publication_problems(duplicated))
    same = json.loads(json.dumps(contenu["resultats"][0]))
    other = json.loads(json.dumps(same))
    same["original"]["page"] = 1
    same["original"]["emplacement"] = "Haut de page"
    other["original"]["page"] = 2
    other["original"]["emplacement"] = "Bas de page"
    other["original"]["libelle"] = "Indice vides"
    paged = json.loads(json.dumps(contenu))
    paged["resultats"] = [same, other]
    assert any("même résultat" in item for item in publication_problems(paged))
    other["original"]["valeur"] = 9.4
    changed = json.loads(json.dumps(paged))
    changed["resultats"] = [same, other]
    assert any("se contredisent" in item for item in publication_problems(changed))



def test_la_publication_isolee_accepte_les_contextes_techniques(database_url, root):
    """Le parcours réel de publication, sur une base temporaire, pas sur F160."""
    revision = _deposit(database_url, root)
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision_id, _minimal(revision), "marco@nge.fr")
        connection.commit()
        for code, libelle in (
            ("teneur_vides", "Teneur en vides"),
            ("masse_volumique_reelle_enrobe", "Masse volumique réelle de l'enrobé"),
        ):
            found = connection.execute(
                "SELECT 1 FROM referentiel.parametre WHERE code = %s",
                (code,),
            ).fetchone()
            if found is None:
                add_parameter(connection, {
                    "code": code,
                    "libelle": libelle,
                    "type_donnee": "numerique",
                    "familles": ["bitumineux"],
                })
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = opened["contenu"]
        contenu["famille"] = {
            "extrait": "enrobes",
            "famille_code": "bitumineux",
            "categorie_code": "enrobes",
            "statut": "valide",
            "propositions": [],
        }
        contenu["produit"] = {
            "action": "creer",
            "produit_id": None,
            "nom": "Contrôle publication de contextes distincts",
            "origine_recyclee": False,
        }
        contenu["acteurs"] = []
        contenu["resultats"] = [
            _technical_row("INDICE VIDES", "teneur_vides", "mesure", "Méthode B", "EN 12697-12", "Sensibilité à l'Eau", 8.6),
            _technical_row("Vides", "teneur_vides", "mesure", "Annexe C IT-CY", "NF EN 12697-26", "Module de rigidité", 6.5),
            _technical_row("% de vides des éprouvettes", "teneur_vides", "mesure", "", "EN 12697-22", "ESSAI D'ORNIERAGE", 6.4),
            _technical_row("Vides", "teneur_vides", "mesure", "Annexe D 4PB-BR", "EN 12697-24", "ESSAI DE FATIGUE", 6.1),
            _technical_row("MVR", "masse_volumique_reelle_enrobe", "mesure", "Par calcul", "NF EN 12697-5", "NF EN 12697-5", 2.471),
            _technical_row("MVR", "masse_volumique_reelle_enrobe", "mesure", "Par volumetrique", "NF EN 12697-5", "NF EN 12697-5", 2.475),
            _interval_row("Vides", "teneur_vides", "Annexe C IT-CY", "NF EN 12697-26", "Module de rigidité", 5, 8),
            _interval_row("Vides", "teneur_vides", "Annexe D 4PB-BR", "EN 12697-24", "ESSAI DE FATIGUE", 5, 8),
        ]
        assert publication_problems(contenu) == []
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert published["publie"] is True
        stored = connection.execute(
            """
            SELECT nature_valeur, type_donnee, presence, operateur,
                   valeur_numerique, valeur_min, valeur_max, unite_symbole_fige
            FROM referentiel.resultat
            WHERE version_id = %s AND nature_valeur = 'exigence'
            ORDER BY methode_figee
            """,
            (published["version_id"],),
        ).fetchall()
        assert len(stored) == 2
        for row in stored:
            assert row[0] == "exigence"
            assert row[1] == "intervalle"
            assert row[2] == "connue"
            assert row[3] == "intervalle"
            assert row[4] is None
            assert float(row[5]) == 5
            assert float(row[6]) == 8
            assert row[7] == "%"
        sheet = product_sheet(connection, published["produit_id"])
        restituted = [item for item in sheet["resultats"] if item.get("type_donnee") == "intervalle"]
        assert len(restituted) == 2
        for item in restituted:
            assert item["nature"] == "exigence"
            assert item["presence"] == "connue"
            assert item["operateur"] == "intervalle"
            assert item["valeur"] is None
            assert item["valeur_min"] == 5
            assert item["valeur_max"] == 8

def test_la_publication_conserve_l_intervalle_pour_chaque_famille(database_url, root):
    """Un intervalle connu reste un intervalle, quelle que soit la famille."""
    for family in PROPOSITION:
        category = family["categories"][0]["code"]
        revision = _deposit(database_url, root)
        revision_id = revision["revision"]["id"]
        with psycopg.connect(_native(database_url)) as connection:
            saved = store(connection, revision_id, _minimal(revision), "marco@nge.fr")
            connection.commit()
            if connection.execute(
                "SELECT 1 FROM referentiel.parametre WHERE code = %s",
                ("teneur_vides",),
            ).fetchone() is None:
                add_parameter(connection, {
                    "code": "teneur_vides",
                    "libelle": "Teneur en vides",
                    "type_donnee": "numerique",
                    "familles": ["bitumineux"],
                })
            opened = open_verification(connection, revision_id, saved["extraction_id"])
            contenu = opened["contenu"]
            contenu["famille"] = {
                "extrait": category,
                "famille_code": family["code"],
                "categorie_code": category,
                "statut": "valide",
                "propositions": [],
            }
            contenu["produit"] = {
                "action": "creer",
                "produit_id": None,
                "nom": f"Intervalle {family['code']}",
                "origine_recyclee": False,
            }
            contenu["acteurs"] = []
            contenu["resultats"] = [
                _interval_row("Vides", "teneur_vides", "Méthode documentée", "Norme documentée", family["code"], 5, 8),
            ]
            assert publication_problems(contenu) == []
            save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
            published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
            row = connection.execute(
                """
                SELECT type_donnee, presence, operateur, valeur_numerique, valeur_min, valeur_max
                FROM referentiel.resultat
                WHERE version_id = %s AND nature_valeur = 'exigence'
                """,
                (published["version_id"],),
            ).fetchone()
            assert row[0] == "intervalle", family["code"]
            assert row[1] == "connue", family["code"]
            assert row[2] == "intervalle", family["code"]
            assert row[3] is None
            assert float(row[4]) == 5
            assert float(row[5]) == 8
            sheet = product_sheet(connection, published["produit_id"])
            found = [item for item in sheet["resultats"] if item.get("type_donnee") == "intervalle"]
            assert len(found) == 1, family["code"]
            assert found[0]["presence"] == "connue"
            assert found[0]["valeur"] is None
            assert found[0]["valeur_min"] == 5
            assert found[0]["valeur_max"] == 8


def test_le_taux_catalogue_reste_un_texte():
    from app.services.ftp_verification import _documented_rate

    assert _documented_rate(None) is None
    assert _documented_rate("") is None
    assert _documented_rate("   ") is None
    assert _documented_rate("30%") == "30%"
    assert _documented_rate("R10") == "R10"
    assert _documented_rate(0) == "0"


def test_publication_independante_rattache_ou_annule(database_url, root):
    revision = _deposit(database_url, root)
    revision_id = revision["revision"]["id"]
    payload = _minimal(revision)
    payload["produits"][0]["fournisseur"] = "Granulats Exemple"
    payload["produits"][0]["sites"] = ["Carriere Exemple"]
    payload["resultats"] = [
        _value(
            parametre_code="masse_volumique_reelle",
            libelle="Masse volumique pre sechee - ρp - Vs",
            nature="exigence",
            operateur="egal",
            valeur=2.67,
            formulation_temp_id=None,
            unite_originale="g/cm3",
            conditions=[],
        ),
        _value(
            parametre_code="",
            libelle="Friabilite - FS - Vs",
            nature="exigence",
            operateur="inferieur_egal",
            valeur=40,
            formulation_temp_id=None,
            unite_originale="",
            conditions=[],
        ),
    ]
    payload["series"] = [{
        "temp_id": "S1",
        "famille_serie": "autre",
        "libelle": "Autres caracteristiques",
        "methode": "",
        "norme": "",
        "axes": [{"nom": "essai", "unite": ""}, {"nom": "statistique", "unite": ""}],
        "points": [
            _value(
                parametre_code="",
                libelle="FS",
                nature="mesure",
                operateur="egal",
                valeur=29,
                formulation_temp_id=None,
                unite_originale="",
                conditions=[],
            ) | {"coordonnees": {"essai": "FS", "statistique": "Moyenne Xf"}},
        ],
    }]
    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision_id, payload, "marco@nge.fr")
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
        contenu["produit"] = {"action": "creer", "produit_id": None, "nom": "Sable 0/4", "origine_recyclee": None}

        def persist():
            save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
            connection.commit()

        def product_count():
            return connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]

        persist()
        before = product_count()
        with pytest.raises(FtpDocumentError, match="Granulats Exemple"):
            publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert product_count() == before

        connection.execute(
            "INSERT INTO referentiel.organisation (nom) VALUES (%s), (%s)",
            ("Fournisseur Double", "fournisseur double"),
        )
        connection.commit()
        for actor in contenu["acteurs"]:
            if actor.get("role") == "fournisseur":
                actor["nom"] = "Fournisseur Double"
        persist()
        with pytest.raises(FtpDocumentError, match="plusieurs"):
            publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert product_count() == before

        for actor in contenu["acteurs"]:
            if actor.get("role") == "fournisseur":
                actor["nom"] = "Granulats Exemple"
        connection.execute("INSERT INTO referentiel.organisation (nom) VALUES (%s)", ("Granulats Exemple",))
        connection.commit()
        organisations = connection.execute(
            "SELECT count(*) FROM referentiel.organisation WHERE lower(nom) = lower(%s)",
            ("Granulats Exemple",),
        ).fetchone()[0]
        persist()
        with pytest.raises(FtpDocumentError, match="Carriere Exemple"):
            publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert product_count() == before

        connection.execute(
            "INSERT INTO referentiel.site (nom, type_site) VALUES (%s, 'carriere')",
            ("Carriere Exemple",),
        )
        for code, libelle in (
            ("friabilite_sable", "Friabilite des sables"),
            ("masse_volumique_presechee", "Masse volumique presechee"),
            ("angularite", "Angularite"),
            ("module_finesse", "Module de finesse"),
        ):
            add_parameter(connection, {"code": code, "libelle": libelle, "type_donnee": "numerique"})
        connection.commit()
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert product_count() == before + 1
        assert connection.execute(
            "SELECT count(*) FROM referentiel.organisation WHERE lower(nom) = lower(%s)",
            ("Granulats Exemple",),
        ).fetchone()[0] == organisations
        supplier = connection.execute(
            """
            SELECT organisation.nom
            FROM referentiel.produit_organisation lien
            JOIN referentiel.organisation organisation ON organisation.id = lien.organisation_id
            WHERE lien.produit_id = %s AND lien.role = 'fournisseur'
            """,
            (published["produit_id"],),
        ).fetchone()
        assert supplier[0] == "Granulats Exemple"
        site = connection.execute(
            """
            SELECT site.nom
            FROM referentiel.produit_site lien
            JOIN referentiel.site site ON site.id = lien.site_id
            WHERE lien.produit_id = %s
            """,
            (published["produit_id"],),
        ).fetchone()
        assert site[0] == "Carriere Exemple"
        rows = connection.execute(
            """
            SELECT parametre.code, resultat.serie_id IS NULL, resultat.nature_valeur, resultat.operateur
            FROM referentiel.resultat resultat
            JOIN referentiel.parametre parametre ON parametre.id = resultat.parametre_id
            WHERE resultat.version_id = %s
            """,
            (published["version_id"],),
        ).fetchall()
        assert ("friabilite_sable", True, "exigence", "inferieur_egal") in rows
        assert ("friabilite_sable", False, "mesure", "egal") in rows
        assert ("masse_volumique_presechee", True, "exigence", "egal") in rows
        coordinate = connection.execute(
            """
            SELECT coordonnee.valeur_texte
            FROM referentiel.resultat resultat
            JOIN referentiel.resultat_coordonnee coordonnee ON coordonnee.resultat_id = resultat.id
            JOIN referentiel.parametre parametre ON parametre.id = resultat.parametre_id
            WHERE resultat.version_id = %s AND parametre.code = 'friabilite_sable' AND resultat.serie_id IS NOT NULL
            """,
            (published["version_id"],),
        ).fetchall()
        assert "FS" in {row[0] for row in coordinate}
        stored = connection.execute(
            "SELECT interpretation FROM referentiel.extraction WHERE id = %s",
            (saved["extraction_id"],),
        ).fetchone()[0]
        if isinstance(stored, str):
            stored = json.loads(stored)
        assert any(item.get("parametre_code") == "" and "FS" in (item.get("libelle") or "") for item in stored["resultats"])
        assert any(item.get("parametre_code") == "masse_volumique_reelle" for item in stored["resultats"])

        other = _deposit(database_url, root)
        other_id = other["revision"]["id"]
        other_saved = store(connection, other_id, _minimal(other), "marco@nge.fr")
        connection.commit()
        other_open = open_verification(connection, other_id, other_saved["extraction_id"])
        other_contenu = other_open["contenu"]
        other_contenu["famille"] = contenu["famille"]
        other_contenu["produit"] = {"action": "creer", "produit_id": None, "nom": "Produit incomplet", "origine_recyclee": None}
        other_contenu["acteurs"] = []
        other_contenu["resultats"][0]["resolution"] = "connu"
        other_contenu["resultats"][0]["parametre_code"] = "parametre_absent"
        save_draft(connection, other_id, other_saved["extraction_id"], "marco@nge.fr", other_contenu)
        connection.commit()
        after = product_count()
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        with pytest.raises(FtpDocumentError, match="parametre_absent"):
            publish(connection, other_id, other_saved["extraction_id"], "marco@nge.fr")
        assert product_count() == after
        assert connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0] == versions


def test_les_quatre_parametres_s_integrent_sans_modifier_l_existant(database_url):
    with psycopg.connect(_native(database_url)) as connection:
        first = ensure_reference_parameters(connection)
        second = ensure_reference_parameters(connection)
        assert first["refus"] == []
        assert set(first["crees"]) | {item["code"] for item in first["deja_presents"]} == set(REFERENCE_CODES)
        assert second["crees"] == []
        assert second["refus"] == []
        rows = connection.execute(
            "SELECT code, libelle, unite_reference FROM referentiel.parametre WHERE code = ANY(%s) ORDER BY code",
            (list(REFERENCE_CODES),),
        ).fetchall()
        assert [row[0] for row in rows] == sorted(REFERENCE_CODES)
        labels = {row[0]: row[1] for row in rows}
        assert labels["bleu_methylene"] == "Bleu de méthylène MB"
        assert labels["categorie_surfaces_cassees"] == "Catégorie de surfaces cassées"
        owners = connection.execute(
            """
            SELECT lower(synonyme.libelle), count(DISTINCT parametre.code)
            FROM referentiel.parametre_synonyme AS synonyme
            JOIN referentiel.parametre AS parametre ON parametre.id = synonyme.parametre_id
            WHERE lower(synonyme.libelle) IN ('mb', 'mbf', 'ctc', 'cc', 'ctr')
            GROUP BY lower(synonyme.libelle)
            """
        ).fetchall()
        assert {row[0]: row[1] for row in owners} == {"mb": 1, "mbf": 1, "ctc": 1, "cc": 1, "ctr": 1}
        connection.rollback()


def test_domain_connection_opens_draft_and_published_sheet(database_url, root):
    from app.core.domain_connection import PostgresDomainConnection
    from app.services.ftp_document_depot import list_documents

    revision = _deposit(database_url, root)
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as raw:
        connection = PostgresDomainConnection(raw, rollback_on_success=False, domain="core")
        saved = store(connection, revision_id, _minimal(revision), "marco@nge.fr")
        opened = open_verification(connection, revision_id, saved["extraction_id"])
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
        contenu["produit"]["nom"] = "BB 06 DOMAINE"
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        draft = open_verification(connection, revision_id, saved["extraction_id"])
        listed = list_documents(connection)
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        sheet = product_sheet(connection, published["produit_id"])
        raw.commit()
    current = next(item for item in listed if item["revision"]["id"] == revision_id)
    assert "T" in current["revision"]["date_depot"]
    assert draft["brouillon"]["enregistre_le"]
    assert "T" in draft["brouillon"]["enregistre_le"]
    assert sheet["version"]["statut"] == "publiee"
    assert sheet["versions"][0]["date_publication"]

