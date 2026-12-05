"""Extraction documentaire FTP. Bases isolées, aucun corpus réel."""
from __future__ import annotations

import os
import threading

import psycopg
import pytest
from fastapi import HTTPException

from api.referentiel_ftp import ensure_ftp
from app.services import ftp_document_depot as depot
from app.services.ftp_catalogue import PROPOSITION, familles
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_contract import (
    AXIS_KEYS,
    CONDITION_KEYS,
    NATURES,
    OPERATORS,
    POINT_KEYS,
    PRESENCES,
    SERIES_FAMILIES,
    SERIES_KEYS,
    TYPES,
    VALUE_KEYS,
    contract_document,
    result_examples,
)
from app.services.ftp_document_depot import list_documents
from app.services.ftp_extraction import OPERATORS as VALIDATOR_OPERATORS
from app.services.ftp_extraction import control, list_extractions, store
from app.services.ftp_prompt import PROMPT_VERSION, SCHEMA_VERSION, build_prompt
from tests.test_ftp_documents import _pdf
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_extraction"


def _value(**overrides):
    base = {
        "produit_temp_id": "P1",
        "formulation_temp_id": "F1",
        "parametre_code": "penetrabilite",
        "libelle": "Pénétrabilité",
        "nature": "mesure",
        "type_donnee": "numerique",
        "presence": "connue",
        "operateur": "egal",
        "valeur": 42,
        "valeur_min": None,
        "valeur_max": None,
        "valeur_texte": None,
        "valeur_bool": None,
        "unite_originale": "1/10 mm",
        "conditions": [{"libelle": "température", "valeur": "25", "unite": "°C"}],
        "methode": "EN 1426",
        "norme": "EN 1426",
        "page": 2,
        "emplacement": "tableau 1",
    }
    base.update(overrides)
    return base


def _payload(revision, **overrides):
    data = {
        "schema_version": SCHEMA_VERSION,
        "prompt_version": PROMPT_VERSION,
        "document": {
            "revision_id": revision["revision"]["id"],
            "nom_original": revision["revision"]["nom_original"],
            "empreinte_sha256": revision["revision"]["empreinte_sha256"],
            "famille_code": "bitumineux",
            "indice": None,
            "date_emission": None,
        },
        "produits": [
            {
                "temp_id": "P1",
                "designation": "Bitume 35/50",
                "reference": "FTP-1",
                "famille_code": "bitumineux",
                "categorie": "liant",
                "fabricant": "Raffinerie",
                "fournisseur": None,
                "sites": ["Dépôt"],
                "domaines_emploi": ["couche de roulement"],
                "formulations": [{
                    "temp_id": "F1",
                    "designation": "Formule A",
                    "laboratoire_formulateur": "LC2",
                    "sites": [],
                }],
            },
            {
                "temp_id": "P2",
                "designation": "Bitume 50/70",
                "reference": "FTP-2",
                "famille_code": "bitumineux",
                "categorie": "liant",
                "fabricant": "Raffinerie",
                "fournisseur": None,
                "sites": [],
                "domaines_emploi": [],
                "formulations": [],
            },
        ],
        "resultats": [
            _value(conditions=[
                {"libelle": "température", "valeur": "25", "unite": "°C"},
                {"libelle": "durée", "valeur": "5", "unite": "s"},
            ]),
            _value(produit_temp_id="P2", formulation_temp_id=None, nature="exigence", valeur=35),
            _value(parametre_code="", libelle="Viscosité inconnue", valeur=None, presence="absente", operateur=None, unite_originale="", conditions=[], methode="", norme="", page=None, emplacement=""),
            _value(libelle="Pénétrabilité à zéro", valeur=0, page=3, emplacement="tableau 2"),
            _value(type_donnee="intervalle", operateur="intervalle", valeur=None, valeur_min=20, valeur_max=30, page=4),
            _value(type_donnee="booleen", operateur="egal", valeur=None, valeur_bool=True, unite_originale="", page=5),
        ],
        "series": [{
            "temp_id": "S1",
            "famille_serie": "granulometrie",
            "libelle": "Passants",
            "methode": "",
            "norme": "",
            "axes": [{"nom": "tamis", "unite": "mm"}],
            "points": [_value(parametre_code="", libelle="Passant", valeur=85, unite_originale="%", page=6, emplacement="courbe") | {"coordonnees": {"tamis": 10}}],
        }],
        "laboratoires_essais": [{"nom": "Laboratoire d'essai", "portee": "essai"}],
        "auteurs": ["Auteur"],
        "organisations_emettrices": ["NGE"],
        "avertissements": ["Information absente sur le site."],
        "contradictions": [{"sujet": "pénétrabilité", "detail": "42 et 35 selon les tableaux."}],
    }
    data.update(overrides)
    return data


def _upgrade_ftp(url: str) -> None:
    completed = _alembic(url, "upgrade", "0022_ftp_organisations_sites")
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


@pytest.fixture(autouse=True)
def catalogue(database_url):
    _seed(database_url)


def _deposit(url, root, token: bytes | None = None):
    token = token or os.urandom(8)
    with psycopg.connect(_native(url)) as connection:
        return depot.complete_deposit(
            connection, root, __import__("io").BytesIO(_pdf(token)), "fiche.pdf", "marco@nge.fr", {},
        )


def _seed(url):
    with psycopg.connect(_native(url)) as connection:
        if connection.execute("SELECT 1 FROM referentiel.famille WHERE code = 'bitumineux'").fetchone():
            return
        famille = connection.execute(
            "INSERT INTO referentiel.famille (code, libelle) VALUES ('bitumineux', 'Bitumineux') RETURNING id"
        ).fetchone()[0]
        parametre = connection.execute(
            "INSERT INTO referentiel.parametre (code, libelle, grandeur) VALUES ('penetrabilite', 'Pénétrabilité', '') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO referentiel.parametre_synonyme (parametre_id, libelle) VALUES (%s, 'penetration')",
            (parametre,),
        )
        connection.execute(
            "INSERT INTO referentiel.parametre_famille (parametre_id, famille_id) VALUES (%s, %s)",
            (parametre, famille),
        )
        connection.execute("INSERT INTO referentiel.unite (symbole, grandeur) VALUES ('1/10 mm', '')")
        connection.commit()


def test_reference_catalog_is_loaded_once(database_url):
    from app.services.ftp_catalogue_store import seed_reference
    assert {"geosynthetiques", "metaux", "sols", "bitumineux", "materiaux_alternatifs"} <= set(familles())
    assert len(PROPOSITION) >= 11
    with psycopg.connect(_native(database_url)) as connection:
        before = connection.execute("SELECT count(*) FROM referentiel.parametre").fetchone()[0]
        families = connection.execute(
            "SELECT count(*) FROM referentiel.famille WHERE code IN ('geosynthetiques', 'metaux', 'sols')"
        ).fetchone()[0]
        conversions = connection.execute("SELECT count(*) FROM referentiel.parametre_conversion").fetchone()[0]
        shared = connection.execute(
            """
            SELECT count(*) FROM referentiel.parametre_famille lien
            JOIN referentiel.parametre p ON p.id = lien.parametre_id
            WHERE p.code = 'granulometrie'
            """
        ).fetchone()[0]
        distinct = connection.execute(
            "SELECT count(*) FROM referentiel.parametre WHERE code IN ('module_rigidite', 'module_elasticite', 'teneur_vides', 'resistance_traction', 'resistance_traction_lineique')"
        ).fetchone()[0]
        again = seed_reference(connection)
        connection.commit()
        after = connection.execute("SELECT count(*) FROM referentiel.parametre").fetchone()[0]
    assert families == 3
    assert before > 12
    assert conversions == 0
    assert shared >= 3
    assert distinct == 5
    assert again["parametres"] == 0
    assert after == before


def test_prompts_cover_unknown_and_known_family(database_url, root):
    _seed(database_url)
    revision = _deposit(database_url, root)
    with psycopg.connect(_native(database_url)) as connection:
        universal = build_prompt(connection, revision["revision"]["id"])
        specialized = build_prompt(connection, revision["revision"]["id"], "bitumineux")
    assert universal["prompt_version"] == PROMPT_VERSION
    assert "PROMPT UNIVERSEL" in universal["prompt"]
    assert str(revision["revision"]["id"]) in universal["prompt"]
    assert revision["revision"]["empreinte_sha256"] in universal["prompt"]
    assert "Ne calcule pas" in universal["prompt"]
    assert "penetrabilite" not in universal["prompt"]
    assert specialized["famille_etat"] == "connue"
    assert "penetrabilite" in specialized["prompt"]
    assert SCHEMA_VERSION in specialized["prompt"]
    assert contract_document() in universal["prompt"]
    assert VALIDATOR_OPERATORS == OPERATORS
    for token in (*OPERATORS, *NATURES, *TYPES, *PRESENCES, *SERIES_FAMILIES):
        assert token in universal["prompt"]
    for key in VALUE_KEYS | SERIES_KEYS | AXIS_KEYS | POINT_KEYS | CONDITION_KEYS:
        assert key in universal["prompt"]
    for name, example in result_examples().items():
        assert f"EXEMPLE {name}" in universal["prompt"]
        assert set(example) == set(VALUE_KEYS)
    assert "operateur est null" in universal["prompt"]
    assert "coordonnees" in universal["prompt"]
    assert "confiance" not in contract_document()


def test_valid_import_keeps_candidates_unpublished(database_url, root):
    revision = _deposit(database_url, root)
    payload = _payload(revision)
    with psycopg.connect(_native(database_url)) as connection:
        before_versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        before_results = connection.execute("SELECT count(*) FROM referentiel.resultat").fetchone()[0]
        before_products = connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]
        before_organisations = connection.execute("SELECT count(*) FROM referentiel.organisation").fetchone()[0]
        saved = store(connection, revision["revision"]["id"], payload, "marco@nge.fr")
        connection.commit()
        brut = connection.execute(
            "SELECT brut FROM referentiel.extraction WHERE id = %s",
            (saved["extraction_id"],),
        ).fetchone()[0]
        versions = connection.execute("SELECT count(*) FROM referentiel.version_technique").fetchone()[0]
        results = connection.execute("SELECT count(*) FROM referentiel.resultat").fetchone()[0]
        products = connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]
        organisations = connection.execute("SELECT count(*) FROM referentiel.organisation").fetchone()[0]
        lc2 = connection.execute("SELECT count(*) FROM core.laboratoires WHERE code = 'LC2'").fetchone()[0]
    assert saved["publie"] is False
    assert saved["statut"] == "interpretee"
    assert brut == payload
    assert len(saved["interpretation"]["produits"]) == 2
    assert len(saved["interpretation"]["produits"][0]["formulations"]) == 1
    resolutions = [item["resolution"] for item in saved["interpretation"]["resultats"]]
    assert "connu" in resolutions
    assert "inconnu" in resolutions
    zero = next(item for item in saved["interpretation"]["resultats"] if item["valeur"] == 0)
    assert zero["presence"] == "connue"
    absent = next(item for item in saved["interpretation"]["resultats"] if item["presence"] == "absente")
    assert absent["valeur"] is None
    interval = next(item for item in saved["interpretation"]["resultats"] if item["type_donnee"] == "intervalle")
    assert interval["valeur_min"] == 20 and interval["valeur_max"] == 30
    boolean = next(item for item in saved["interpretation"]["resultats"] if item["type_donnee"] == "booleen")
    assert boolean["valeur_bool"] is True
    natures = {item["nature"] for item in saved["interpretation"]["resultats"]}
    assert {"mesure", "exigence"} <= natures
    assert saved["interpretation"]["resultats"][0]["conditions"][1]["valeur"] == "5"
    assert saved["interpretation"]["series"][0]["points"][0]["coordonnees"] == {"tamis": 10}
    assert saved["interpretation"]["contradictions"]
    assert versions == before_versions
    assert results == before_results
    assert products == before_products
    assert organisations == before_organisations
    assert lc2 == 0


def test_invalid_results_are_refused(database_url, root):
    revision = _deposit(database_url, root)
    payload = _payload(revision)
    payload["schema_version"] = "ralab5.ftp.import.v1"
    with psycopg.connect(_native(database_url)) as connection:
        with pytest.raises(FtpDocumentError, match="Schéma incompatible"):
            control(connection, revision["revision"]["id"], payload)
        payload["schema_version"] = SCHEMA_VERSION
        payload["resultats"][0]["confiance"] = 0.2
        with pytest.raises(FtpDocumentError, match="Champ inconnu"):
            control(connection, revision["revision"]["id"], payload)
        other = _payload(revision)
        other["document"]["revision_id"] = revision["revision"]["id"] + 99
        with pytest.raises(FtpDocumentError, match="document actif"):
            control(connection, revision["revision"]["id"], other)
        other = _payload(revision)
        other["document"]["empreinte_sha256"] = "a" * 64
        with pytest.raises(FtpDocumentError, match="empreinte"):
            control(connection, revision["revision"]["id"], other)
        other = _payload(revision)
        other["resultats"][2]["valeur"] = 0
        with pytest.raises(FtpDocumentError, match="zéro"):
            control(connection, revision["revision"]["id"], other)
        with pytest.raises(FtpDocumentError, match="objet JSON"):
            control(connection, revision["revision"]["id"], ["pas un objet"])
        several = _payload(revision)
        several["resultats"][2]["operateur"] = "egal"
        several["resultats"][2]["valeur"] = 0
        several["series"][0]["points"][0]["presence"] = "inconnue"
        several["series"][0]["points"][0]["operateur"] = "superieur"
        with pytest.raises(FtpDocumentError) as caught:
            control(connection, revision["revision"]["id"], several)
        message = str(caught.value)
        assert "resultats[2].operateur" in message
        assert "resultats[2].valeur" in message
        assert "produit P1 Bitume 35/50" in message
        assert "paramètre Viscosité inconnue" in message
        assert "Une valeur absente ou inconnue n'a pas d'opérateur." in message
        assert "zéro" in message
        assert "series[0].points[0].operateur" in message
        assert "paramètre Passant" in message
        assert message.count("n'a pas d'opérateur") == 2
        assert several["resultats"][2]["operateur"] == "egal"
        assert several["resultats"][2]["valeur"] == 0
        kept = connection.execute(
            "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s AND empreinte_import <> ''",
            (revision["revision"]["id"],),
        ).fetchone()[0]
    assert kept == 0


def test_repeated_import_does_not_duplicate_and_keeps_the_original(database_url, root):
    revision = _deposit(database_url, root)
    payload = _payload(revision)
    with psycopg.connect(_native(database_url)) as connection:
        first = store(connection, revision["revision"]["id"], payload, "marco@nge.fr")
        connection.commit()
    with psycopg.connect(_native(database_url)) as connection:
        second = store(connection, revision["revision"]["id"], payload, "marco@nge.fr")
        connection.commit()
        changed = _payload(revision)
        changed["resultats"][0]["valeur"] = 41
        third = store(connection, revision["revision"]["id"], changed, "marco@nge.fr")
        connection.commit()
        rows = connection.execute(
            "SELECT id, brut FROM referentiel.extraction WHERE revision_id = %s AND empreinte_import <> '' ORDER BY id",
            (revision["revision"]["id"],),
        ).fetchall()
    assert second["reprise"] is True
    assert second["extraction_id"] == first["extraction_id"]
    assert third["reprise"] is False
    assert rows[0][1]["resultats"][0]["valeur"] == 42
    assert rows[1][1]["resultats"][0]["valeur"] == 41
    assert len(rows) == 2


def test_saved_extraction_is_listed_without_a_new_deposit(database_url, root):
    revision = _deposit(database_url, root)
    payload = _payload(revision)
    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision["revision"]["id"], payload, "marco@nge.fr")
        connection.commit()
        listed = list_extractions(connection, revision["revision"]["id"])
        documents = list_documents(connection)
    assert listed[0]["extraction_id"] == saved["extraction_id"]
    assert listed[0]["statut"] == "interpretee"
    current = next(item for item in documents if item["revision"]["id"] == revision["revision"]["id"])
    assert current["revision"]["nom_original"] == "fiche.pdf"
    assert current["document"]["origine"]
    assert current["statut"] == "interpretee"
    assert current["liens"] == []
    assert "famille_code" in current["document"]


def test_cancelled_transaction_keeps_no_extraction(database_url, root):
    revision = _deposit(database_url, root)
    with psycopg.connect(_native(database_url)) as connection:
        store(connection, revision["revision"]["id"], _payload(revision), "marco@nge.fr")
        connection.rollback()
        count = connection.execute(
            "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s AND statut = 'interpretee'",
            (revision["revision"]["id"],),
        ).fetchone()[0]
    assert count == 0


def test_concurrent_same_result_stays_unique(database_url, root):
    revision = _deposit(database_url, root)
    payload = _payload(revision)
    barrier = threading.Barrier(2)
    saved = []

    def worker():
        barrier.wait()
        with psycopg.connect(_native(database_url)) as connection:
            saved.append(store(connection, revision["revision"]["id"], payload, "marco@nge.fr"))
            connection.commit()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with psycopg.connect(_native(database_url)) as connection:
        count = connection.execute(
            "SELECT count(*) FROM referentiel.extraction WHERE revision_id = %s AND statut = 'interpretee'",
            (revision["revision"]["id"],),
        ).fetchone()[0]
    assert count == 1
    assert sorted(item["reprise"] for item in saved) == [False, True]


def test_import_requires_backend_rights():
    viewer = {"cells": [{"module_code": "referentiel_ftp", "action_code": "view", "allowed": True}]}
    editor = {"cells": [
        {"module_code": "referentiel_ftp", "action_code": "view", "allowed": True},
        {"module_code": "referentiel_ftp", "action_code": "update", "allowed": True},
    ]}
    with pytest.raises(HTTPException) as denied:
        ensure_ftp(viewer, "update", "interne")
    assert denied.value.status_code == 403
    with pytest.raises(HTTPException) as secret:
        ensure_ftp(editor, "update", "confidentiel")
    assert secret.value.status_code == 403
    ensure_ftp(editor, "update", "interne")
