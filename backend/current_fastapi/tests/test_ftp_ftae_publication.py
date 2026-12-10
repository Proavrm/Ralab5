"""Publication FTAE sur une base isolée. N'écrit jamais dans la base réelle."""
from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
import pytest

from app.services.ftp_extraction import store
from app.services.ftp_verification import (
    open_verification,
    product_sheet,
    publication_problems,
    publish,
    refresh_correspondences,
    save_draft,
)
from tests.test_ftp_extraction import _deposit, _payload
from tests.test_ftp_verification import _upgrade_ftp
from tests.test_referentiel_ftp import _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftae_publication"


@pytest.fixture()
def database_url():
    url = _recreate(DATABASE)
    try:
        _upgrade_ftp(url)
        yield url
    finally:
        _drop(DATABASE)


def _result(label, text="", code="", resolution="inconnu", nature="mesure", value=None):
    return {
        "cle": label,
        "resolution": resolution,
        "parametre_code": code,
        "propositions": [],
        "original": {
            "libelle": label,
            "nature": nature,
            "presence": "connue",
            "valeur_texte": text,
            "valeur": value,
            "type_donnee": "texte" if value is None else "numerique",
        },
    }


def _point(label, **coordinates):
    return {
        "resolution": "inconnu",
        "parametre_code": "",
        "original": {
            "libelle": label,
            "nature": "mesure",
            "presence": "connue",
            "valeur_texte": "Non détecté" if label == "Naphtalène" else "",
            "valeur": 12 if label == "LA" else None,
            "coordonnees": coordinates,
        },
    }


def test_la_publication_isolee_conserve_la_ftae(database_url, tmp_path):
    revision = _deposit(database_url, tmp_path / "storage")
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision_id, _payload(revision), "marco@nge.fr")
        connection.commit()
        organisation_id = connection.execute(
            "INSERT INTO referentiel.organisation (nom) VALUES ('CombeChavanne') RETURNING id"
        ).fetchone()[0]
        site_id = connection.execute(
            "INSERT INTO referentiel.site (nom) VALUES ('Pusignan') RETURNING id"
        ).fetchone()[0]
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = refresh_correspondences(opened["contenu"])
        contenu["famille"] = {
            "extrait": "bitumineux",
            "famille_code": "bitumineux",
            "categorie_code": "agregats_enrobes",
            "statut": "valide",
            "propositions": [],
        }
        contenu["produit"] = {"action": "creer", "nom": "AE Stock 11 P2R isolé", "origine_recyclee": True}
        contenu["acteurs"] = [
            {"nom": "CombeChavanne", "role": "fabricant", "action": "rattacher", "organisation_id": int(organisation_id)},
            {"nom": "Pusignan", "role": "site", "action": "rattacher", "site_id": int(site_id)},
            {"nom": "Wessling", "role": "laboratoire_essais", "action": "attente"},
        ]
        contenu["resultats"] = [
            _result("LA", code="los_angeles", resolution="hors_famille", value=22),
            _result("M DE"),
            _result("LA +MDE"),
            _result("Teneur en Liant (TL) - Catégorie", "TL0", nature="information"),
            _result("TL% - Catégorie", "T1", nature="information"),
            _result("Codification européenne", "12.5 AE 0/10", nature="information"),
            _result("Société", "P2R", nature="information"),
            _result("Matrice", "noire", nature="information"),
        ]
        contenu["resultats"][-1]["original"]["conditions"] = [{"libelle": "Échantillon", "valeur": "P2R240226/2"}]
        contenu["series"] = [{
            "cle": "chimie",
            "resolution": "connu",
            "original": {
                "libelle": "Analyses chimiques",
                "famille_serie": "autre",
                "axes": [{"nom": "echantillon"}, {"nom": "analyte"}],
            },
            "points": [
                _point("LA", echantillon="E1", analyte="LA"),
                _point("Naphtalène", echantillon="E1", analyte="Naphtalène"),
            ],
        }]
        contenu = refresh_correspondences(contenu)
        assert next(item for item in contenu["resultats"] if item["original"]["libelle"] == "LA")["resolution"] == "reconnue"
        assert next(item for item in contenu["resultats"] if item["original"]["libelle"] == "M DE")["parametre_code"] == "micro_deval"
        assert next(item for item in contenu["resultats"] if item["original"]["libelle"] == "Société")["resolution"] == "documentaire"
        assert publication_problems(contenu) == []
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert published["publie"] is True
        conditions = connection.execute(
            """
            SELECT condition.valeur_texte
            FROM referentiel.resultat_condition AS condition
            JOIN referentiel.resultat AS resultat ON resultat.id = condition.resultat_id
            WHERE resultat.version_id = %s AND condition.code_fige = 'correspondance'
            """,
            (published["version_id"],),
        ).fetchall()
        assert conditions
        assert {row[0] for row in conditions} == {"reconnue"}
        sheet = product_sheet(connection, published["produit_id"])
        texts = {str(item.get("valeur") or "") for item in sheet["resultats"]}
        assert "TL0" in texts
        assert "T1" in texts
        assert "12.5 AE 0/10" in texts
        chemical = [
            point for series in sheet["series"] for point in series.get("points") or []
            if (point.get("coordonnees") or {}).get("analyte") == "Naphtalène"
        ]
        assert chemical
        assert chemical[0]["valeur"] == "Non détecté"


def _ftae_source() -> str:
    explicit = os.environ.get("RALAB_FTAE_SOURCE", "")
    if explicit.startswith("postgresql"):
        return explicit
    env_file = Path(__file__).resolve().parents[4] / "RaLab5-Beta" / "backend" / "current_fastapi" / ".env.postgres"
    if not env_file.is_file():
        return ""
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("RALAB_DATABASE_URL="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def test_l_extraction_reelle_se_publie_seulement_dans_une_base_isolee(database_url, tmp_path):
    source = _ftae_source()
    if not source.startswith("postgresql"):
        pytest.skip("Source FTAE non fournie.")
    with psycopg.connect(_native(source)) as origin:
        origin.read_only = True
        before = origin.execute(
            """
            SELECT md5(interpretation::text),
                   (SELECT count(*) FROM referentiel.version_technique),
                   (SELECT count(*) FROM referentiel.resultat)
            FROM referentiel.extraction
            WHERE id = 17
            """
        ).fetchone()
        interpretation = origin.execute(
            "SELECT interpretation FROM referentiel.extraction WHERE id = 17"
        ).fetchone()
        assert interpretation is not None
    revision = _deposit(database_url, tmp_path / "storage")
    revision_id = revision["revision"]["id"]
    with psycopg.connect(_native(database_url)) as connection:
        saved = store(connection, revision_id, _payload(revision, produits=[{
            "temp_id": "P1", "designation": "AE Stock 11 P2R", "reference": "AE Stock 11 P2R",
            "famille_code": "bitumineux", "categorie": None, "fabricant": None, "fournisseur": None,
            "sites": [], "domaines_emploi": [], "formulations": [],
        }], resultats=[], series=[]), "marco@nge.fr")
        connection.execute(
            "UPDATE referentiel.extraction SET interpretation = %s::jsonb WHERE id = %s",
            (json.dumps(interpretation[0]), saved["extraction_id"]),
        )
        connection.commit()
        organisation_id = connection.execute(
            "INSERT INTO referentiel.organisation (nom) VALUES ('CombeChavanne') RETURNING id"
        ).fetchone()[0]
        site_id = connection.execute(
            "INSERT INTO referentiel.site (nom) VALUES ('Pusignan') RETURNING id"
        ).fetchone()[0]
        opened = open_verification(connection, revision_id, saved["extraction_id"])
        contenu = refresh_correspondences(opened["contenu"])
        contenu["famille"] = {
            "extrait": "bitumineux", "famille_code": "bitumineux", "categorie_code": "agregats_enrobes",
            "statut": "valide", "propositions": [],
        }
        contenu["produit"] = {"action": "creer", "nom": "AE Stock 11 P2R isolé", "origine_recyclee": True}
        contenu["acteurs"] = [
            {"nom": "CombeChavanne", "role": "fabricant", "action": "rattacher", "organisation_id": int(organisation_id)},
            {"nom": "Pusignan", "role": "site", "action": "rattacher", "site_id": int(site_id)},
        ]
        problems = publication_problems(contenu)
        assert problems == []
        save_draft(connection, revision_id, saved["extraction_id"], "marco@nge.fr", contenu)
        published = publish(connection, revision_id, saved["extraction_id"], "marco@nge.fr")
        assert published["publie"] is True
        points = sum(len(series.get("points") or []) for series in contenu["series"])
        assert len(contenu["resultats"]) == 136
        assert len(contenu["series"]) == 11
        assert points == 1308
        by_label = {item["original"]["libelle"]: item for item in contenu["resultats"]}
        assert by_label["LA"]["resolution"] == "reconnue"
        assert by_label["M DE"]["parametre_code"] == "micro_deval"
        assert by_label["LA +MDE"]["parametre_code"] == "los_angeles_micro_deval"
        assert by_label["LA +MDE"]["resolution"] == "reconnue"
        assert by_label["Société"]["resolution"] == "documentaire"
        assert by_label["Codification européenne"]["parametre_code"] == ""
        sheet = product_sheet(connection, published["produit_id"])
        published_points = sum(len(series.get("points") or []) for series in sheet["series"])
        assert published_points == 1308
        texts = {str(item.get("valeur") or "") for item in sheet["resultats"]}
        assert {"TL0", "T1", "12.5 AE 0/10"} <= texts
    with psycopg.connect(_native(source)) as origin:
        origin.read_only = True
        after = origin.execute(
            """
            SELECT md5(interpretation::text),
                   (SELECT count(*) FROM referentiel.version_technique),
                   (SELECT count(*) FROM referentiel.resultat)
            FROM referentiel.extraction
            WHERE id = 17
            """
        ).fetchone()
    assert after == before
