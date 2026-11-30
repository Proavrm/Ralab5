"""Une métadonnée documentaire ne devient pas un paramètre technique."""
from app.services.ftp_catalogue import unit_known
from app.services.ftp_catalogue_store import proposals_for
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_verification import _require_ready, needs_confirmation, refresh_correspondences

import pytest


def test_une_metadonnee_documentaire_n_exige_pas_de_parametre():
    _require_ready({"resolution": "documentaire"}, "Date étude")


def test_une_ligne_en_attente_bloque_la_publication():
    with pytest.raises(FtpDocumentError):
        _require_ready({"resolution": "attente", "original": {"presence": "connue", "nature": "mesure"}}, "ITSR")


def test_une_mesure_absente_ne_bloque_pas_et_une_exigence_reste_a_confirmer():
    assert needs_confirmation({"resolution": "attente", "original": {"presence": "absente", "nature": "mesure"}}) is False
    assert needs_confirmation({"resolution": "attente", "original": {"presence": "connue", "nature": "exigence"}}) is True


def test_les_unites_hydrovia_sont_reconnues_sans_conversion():
    known = {"%", "Mg/m3", "m²/kg", "kPa", "MPa", "°C", "cm", "µdef"}
    for symbol in ("%", "Mg/m³", "m²/kg", "kPa", "MPa", "°C", "cm", "µdef", "-", ""):
        assert unit_known(symbol, known) is True
    assert unit_known("xyz", known) is False


def test_les_symboles_hydrovia_restent_des_grandeurs_distinctes():
    assert proposals_for("MVRg")[0]["code"] == "masse_volumique_reelle"
    assert proposals_for("MVRe volumétrique")[0]["code"] == "masse_volumique_reelle_enrobe"
    assert proposals_for("MVRe calculée")[0]["code"] == "masse_volumique_reelle_enrobe"
    assert proposals_for("MVA")[0]["code"] == "masse_volumique_apparente"
    assert proposals_for("ITS_D à 15°C")[0]["code"] == "resistance_traction_indirecte"
    assert proposals_for("ITSR")[0]["code"] == "sensibilite_eau_itsr"
    assert proposals_for("i/C")[0]["code"] == "rapport_immersion_compression"
    assert proposals_for("ε6")[0]["code"] == "deformation_fatigue_e6"
    assert proposals_for("TBA")[0]["code"] == "temperature_ramollissement"
    assert proposals_for("Liant total")[0]["code"] == "teneur_liant"
    assert proposals_for("Date étude") == []


def test_la_reinterpretation_conserve_le_json_et_les_corrections():
    contenu = {
        "avertissements": ["Paramètre non catalogué : Liant total."],
        "resultats": [
            {"cle": "resultats[0]", "resolution": "associe", "parametre_code": "penetrabilite", "corrige": {}, "original": {"libelle": "Pénétrabilité"}, "propositions": []},
            {"cle": "resultats[1]", "resolution": "attente", "corrige": {"valeur": "5,4"}, "original": {"libelle": "Liant total"}, "propositions": []},
            {"cle": "resultats[2]", "resolution": "attente", "corrige": {}, "original": {"libelle": "MVA"}, "propositions": []},
        ],
    }
    fresh = refresh_correspondences(contenu)
    assert contenu["resultats"][2]["propositions"] == []
    assert contenu["avertissements"] == ["Paramètre non catalogué : Liant total."]
    assert fresh["avertissements"] == ["Paramètre non catalogué : Liant total."]
    assert fresh["resultats"][0]["resolution"] == "associe"
    assert fresh["resultats"][1]["corrige"]["valeur"] == "5,4"
    assert fresh["resultats"][1]["propositions"] == []
    assert fresh["resultats"][2]["propositions"][0]["code"] == "masse_volumique_apparente"
    assert fresh["resultats"][2]["resolution"] == "attente"
