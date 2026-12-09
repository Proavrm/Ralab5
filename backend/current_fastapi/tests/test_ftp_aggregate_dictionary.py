from app.services.ftp_catalogue import aggregate_symbol, is_documentary_label, unit_known
from app.services.ftp_classification import GRANULAT_TYPES
from app.services.ftp_catalogue_store import proposals_for


def test_les_symboles_de_granulats_restent_des_grandeurs_distinctes():
    assert aggregate_symbol("Masse volumique pré séchée - ρp - Vs") == "masse_volumique_presechee"
    assert aggregate_symbol("Masse volumique réelle") == ""
    assert aggregate_symbol("MVRg") == ""
    assert aggregate_symbol("MVA") == ""
    assert aggregate_symbol("Friabilité - FS - Vs") == "friabilite_sable"
    assert aggregate_symbol("Module de finesse FM") == "module_finesse"
    assert aggregate_symbol("Angularité / Ecoulement des sables - Ecs - Vs") == "angularite"
    presechee = proposals_for("Masse volumique pré séchée - ρp - Vs")
    assert [item["code"] for item in presechee if item.get("code")] == ["masse_volumique_presechee"]
    reelle = proposals_for("Masse volumique réelle")
    assert "masse_volumique_presechee" not in [item.get("code") for item in reelle]


def test_une_information_documentaire_n_est_pas_un_parametre_technique():
    assert is_documentary_label("Classification")
    assert is_documentary_label("Article")
    assert is_documentary_label("Engagement du producteur")
    assert is_documentary_label("Contrôle de fabrication")
    assert is_documentary_label("Version")
    assert not is_documentary_label("Friabilité")


def test_les_types_de_granulats_restent_generiques():
    assert GRANULAT_TYPES["sables"] == (("roule", "Roulé"), ("concasse", "Concassé"), ("mixte", "Mixte"))
    assert ("concasse", "Concassée") in GRANULAT_TYPES["graves"]
    assert ("calcaire", "Calcaire") in GRANULAT_TYPES["fillers"]
    assert "vicat" not in str(GRANULAT_TYPES).lower()


def test_g_cm3_est_la_meme_notation_et_pas_une_equivalence_vers_mg_m3():
    assert unit_known("g/cm³", {"g/cm3"})
    assert unit_known("g/cm3", {"g/cm3"})
    assert not unit_known("g/cm3", {"Mg/m3"})
