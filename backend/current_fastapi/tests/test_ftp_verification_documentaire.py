"""Une métadonnée documentaire ne devient pas un paramètre technique."""
from app.services.ftp_catalogue import unit_known
from app.services.ftp_catalogue_store import proposals_for
from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_verification import _context, _require_ready, needs_confirmation, publication_problems, refresh_correspondences

import pytest


def test_une_metadonnee_documentaire_n_exige_pas_de_parametre():
    _require_ready({"resolution": "documentaire"}, "Date étude")


def test_une_ligne_en_attente_bloque_la_publication():
    with pytest.raises(FtpDocumentError) as refused:
        _require_ready({"resolution": "attente", "original": {"libelle": "Spécif. Norme", "presence": "connue", "nature": "information"}}, "Spécif. Norme")
    assert "Spécif. Norme" in refused.value.message
    assert "écartez" in refused.value.message


def _ready_sheet(results, series=()):
    return {
        "famille": {"statut": "valide", "famille_code": "bitumineux", "categorie_code": "enrobes"},
        "produit": {"action": "creer", "nom": "Hydrovia"},
        "resultats": results,
        "series": list(series),
    }


def test_une_composition_documentaire_reste_lisible_sans_devenir_parametre():
    from app.services.ftp_verification import documentary_series
    series = documentary_series({
        "series": [{
            "original": {"famille_serie": "composition", "libelle": "Constituants"},
            "points": [
                {"resolution": "documentaire", "original": {"libelle": "0/2c Rhyolite", "valeur": 17.1, "unite_originale": "% int", "presence": "connue"}},
                {"resolution": "attente", "original": {"libelle": "Absent", "presence": "absente"}},
            ],
        }]
    })
    assert series == [{
        "famille_serie": "composition",
        "libelle": "Constituants",
        "points": [{
            "id": "documentaire-composition-0",
            "libelle": "0/2c Rhyolite",
            "presence": "connue",
            "valeur": 17.1,
            "unite": "% int",
            "coordonnees": {},
        }, {
            "id": "documentaire-composition-1",
            "libelle": "Absent",
            "presence": "absente",
            "valeur": None,
            "unite": "",
            "coordonnees": {},
        }],
    }]


def test_le_complement_reprend_lextrait_sans_inventer_le_laboratoire_de_la_centrale():
    from app.services.ftp_annuaire import ensure_complement
    from app.services.ftp_verification import publication_problems
    contenu = ensure_complement({
        "acteurs": [{"role": "fabricant", "nom": "NGE", "action": "creer"}],
        "formulations": [{"designation": "BB 0/10"}],
        "famille": {"famille_code": "bitumineux", "statut": "attente"},
        "produit": {"action": "attente"},
        "resultats": [],
        "series": [],
    })
    assert contenu["identification_complementaire"]["fabricants"][0]["provenance"] == "extraite"
    assert contenu["identification_complementaire"]["formulation"]["valeur"] == "BB 0/10"
    assert contenu["identification_complementaire"]["laboratoires"] == []
    assert contenu["identification_complementaire"]["code_production"] is None
    contenu["identification_complementaire"]["code_production"] = {
        "valeur": "", "provenance": "inconnue", "auteur": "marco@nge.fr", "source": "",
    }
    kept = ensure_complement(contenu)
    assert kept["identification_complementaire"]["code_production"]["provenance"] == "inconnue"
    assert all("obligatoire" not in message.lower() for message in publication_problems(kept))


def test_un_document_a_plusieurs_produits_reste_ouvert_tant_qu_une_decision_manque():
    from app.services.ftp_verification import treatment_complete
    assert treatment_complete([{"designation": "Hydrovia"}], 1) is True
    assert treatment_complete([{"designation": "Hydrovia"}, {"designation": "Autre"}], 1) is False
    assert treatment_complete([
        {"designation": "Hydrovia"},
        {"designation": "Autre", "action": "ecarter"},
    ], 1) is False
    assert treatment_complete([
        {"designation": "Hydrovia", "action": "creer"},
        {"designation": "Autre", "action": "ecarter"},
    ], 1) is True
    assert treatment_complete([{"designation": "Hydrovia"}], 0) is False


def test_un_reclassement_documentaire_ne_bloque_plus_la_publication():
    item = {
        "cle": "resultats[36]",
        "resolution": "attente",
        "section": "documentaire",
        "original": {"libelle": "Spécif. Norme", "presence": "connue", "nature": "information", "valeur_texte": "Sans objet"},
    }
    assert needs_confirmation(item) is False
    assert publication_problems(_ready_sheet([item])) == []


def test_une_correspondance_non_resolue_ne_bloque_pas_la_publication():
    problems = publication_problems(_ready_sheet([{
        "cle": "resultats[36]",
        "resolution": "attente",
        "original": {"libelle": "Spécif. Norme", "presence": "connue", "nature": "information"},
    }]))
    assert problems == []
    assert "Spécif. Norme" not in "\n".join(problems)


def test_une_information_d_applicabilite_reste_hors_catalogue():
    item = {
        "cle": "resultats[36]",
        "resolution": "documentaire",
        "section": "applicabilite",
        "groupe": "ornierage",
        "original": {"libelle": "Spécif. Norme", "presence": "connue", "nature": "information", "valeur_texte": "Sans objet"},
    }
    assert needs_confirmation(item) is False
    assert publication_problems(_ready_sheet([item])) == []


def test_deux_mesures_du_meme_parametre_sans_contexte_sont_nommees():
    def row(label):
        return {
            "resolution": "associe",
            "parametre_code": "resistance_traction_indirecte",
            "original": {"libelle": label, "nature": "mesure", "presence": "connue", "valeur": 836 if "ITS_D" in label else 698, "conditions": []},
        }
    text = "\n".join(publication_problems(_ready_sheet([row("ITS_D à 15°C"), row("ITS_W à 15°C")])))
    assert "ITS_D à 15°C" in text
    assert "ITS_W à 15°C" in text
    assert "condition" in text


def test_la_meme_temperature_ne_distingue_pas_its_d_et_its_w():
    def row(label):
        return {
            "resolution": "associe",
            "parametre_code": "resistance_traction_indirecte",
            "original": {
                "libelle": label,
                "nature": "mesure",
                "presence": "connue",
                "valeur": 836 if "ITS_D" in label else 698,
                "conditions": [{"libelle": "Température", "valeur": "15", "unite": "°C"}],
            },
        }
    problems = publication_problems(_ready_sheet([row("ITS_D à 15°C"), row("ITS_W à 15°C")]))
    assert len(problems) == 1
    assert "ITS_D à 15°C" in problems[0]
    assert "ITS_W à 15°C" in problems[0]
    assert "resistance_traction_indirecte" in problems[0]
    assert "paramètres différents" not in problems[0]
    distinguished = _ready_sheet([
        {**row("ITS_D à 15°C"), "corrige": {"conditions": [
            {"libelle": "Conditionnement", "valeur": "sec", "unite": ""},
            {"libelle": "Température", "valeur": "15", "unite": "°C"},
        ]}},
        {**row("ITS_W à 15°C"), "corrige": {"conditions": [
            {"libelle": "Conditionnement", "valeur": "humide", "unite": ""},
            {"libelle": "Température", "valeur": "15", "unite": "°C"},
        ]}},
    ])
    assert publication_problems(distinguished) == []
    assert row("ITS_D à 15°C")["parametre_code"] == row("ITS_W à 15°C")["parametre_code"]


def test_une_condition_seche_ou_humide_separe_deux_mesures_du_meme_parametre():
    def row(label, state):
        return {
            "resolution": "associe",
            "parametre_code": "resistance_traction_indirecte",
            "original": {
                "libelle": label,
                "nature": "mesure",
                "presence": "connue",
                "valeur": 836 if "ITS_D" in label else 698,
                "conditions": [{"libelle": "État", "valeur": state}],
            },
        }
    distinct = publication_problems(_ready_sheet([row("ITS_D à 15°C", "sèche"), row("ITS_W à 15°C", "humide")]))
    assert distinct == []
    identical = "\n".join(publication_problems(_ready_sheet([row("ITS_D à 15°C", "sèche"), row("ITS_W à 15°C", "sèche")])))
    assert "ITS_D à 15°C" in identical and "ITS_W à 15°C" in identical
    assert _context({"conditions": [{"libelle": "État", "valeur": "sèche"}]}) != _context({"conditions": [{"libelle": "État", "valeur": "humide"}]})


def test_le_libelle_distingue_deux_points_de_meme_coordonnee():
    def point(label):
        return {
            "resolution": "associe",
            "parametre_code": "module_rigidite",
            "original": {"libelle": label, "nature": "mesure", "presence": "connue", "valeur": 12000 if label == "E" else 4.2, "coordonnees": {"annexe": "A"}},
        }
    assert publication_problems(_ready_sheet([], [{
        "original": {"famille_serie": "module", "libelle": "Module de rigidité"},
        "points": [point("E"), point("Vides")],
    }])) == []
    identical = publication_problems(_ready_sheet([], [{
        "original": {"famille_serie": "module", "libelle": "Module de rigidité"},
        "points": [point("E"), point("E")],
    }]))
    assert any("E" in item for item in identical)


def test_les_coordonnees_distinguent_les_points_d_une_serie():
    def point(sieve):
        return {
            "resolution": "associe",
            "parametre_code": "granulometrie",
            "original": {"libelle": "Passant", "nature": "mesure", "presence": "connue", "coordonnees": {"tamis": sieve}},
        }
    problems = publication_problems(_ready_sheet([], [{
        "original": {"famille_serie": "granulometrie", "libelle": "Mélange"},
        "points": [point(10), point(2)],
    }]))
    assert problems == []
    assert _context({"coordonnees": {"tamis": 10}}) != _context({"coordonnees": {"tamis": 2}})


def test_une_mesure_absente_ne_bloque_pas_et_une_exigence_reste_a_confirmer():
    assert needs_confirmation({"resolution": "attente", "original": {"presence": "absente", "nature": "mesure"}}) is False
    assert needs_confirmation({"resolution": "attente", "original": {"presence": "connue", "nature": "exigence"}}) is True


def test_les_unites_hydrovia_sont_reconnues_sans_conversion():
    known = {"%", "Mg/m3", "m²/kg", "kPa", "MPa", "°C", "cm", "µdef"}
    for symbol in ("%", "Mg/m³", "m²/kg", "kPa", "MPa", "°C", "cm", "µdef", "-", ""):
        assert unit_known(symbol, known) is True
    assert unit_known("t/m³", known) is True
    assert unit_known("xyz", known) is False
    assert all(item.get("code") != "vides_pcg" for item in proposals_for("compacité PCG"))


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
    assert fresh["resultats"][2]["resolution"] == "reconnue"
    assert fresh["resultats"][2]["parametre_code"] == "masse_volumique_apparente"
