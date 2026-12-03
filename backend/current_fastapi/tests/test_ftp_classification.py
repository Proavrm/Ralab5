"""Classification FTP et correction documentaire, sans base."""
from app.services.ftp_classification import prepare_draft, site_match
from app.services.ftp_verification import publication_problems


TYPES = {
    "bb": {"id": 1, "code": "BB", "categorie_code": "enrobes"},
    "bbsg": {"id": 2, "code": "BBSG", "categorie_code": "enrobes"},
}


def _draft():
    return {
        "famille": {"statut": "valide", "famille_code": "bitumineux", "categorie_code": "enrobes"},
        "produit": {"nom": "BB 6 Perrin 50/70 Roulement"},
        "identification_complementaire": {
            "sites": [{"valeur": "SEG CHENE EN SEMINE", "entite_id": None, "provenance": "extraite"}],
        },
        "acteurs": [{"role": "site", "nom": "SEG CHENE EN SEMINE", "entite_id": None}],
        "resultats": [
            {"cle": "niveau", "original": {"libelle": "Etude de formulation de niveau 0", "nature": "information", "valeur": None}},
            {"cle": "liant", "parametre_code": "teneur_liant", "resolution": "connu", "original": {"libelle": "BITUME 50/70", "valeur": 5.8, "nature": "nominale"}},
            {"cle": "vides", "parametre_code": "teneur_vides", "resolution": "connu", "original": {"libelle": "7,5% VIDES", "valeur": 7.5, "nature": "information", "methode": "ESSAI D'ORNIERAGE", "emplacement": "En-tête du tableau"}},
            {"cle": "absent", "original": {"libelle": "MVA", "valeur": None, "presence": "absente"}},
        ],
        "series": [{"original": {"famille_serie": "granulometrie"}, "points": [{"original": {"valeur": 18.4}}]}],
    }


def test_le_site_connu_se_reconnait_sans_fusionner_un_autre():
    sites = [{"id": 18, "nom": "Chêne-en-Semine"}, {"id": 4, "nom": "Ternay"}]
    assert site_match("SEG CHENE EN SEMINE", sites)["id"] == 18
    assert site_match("Ternay", sites)["id"] == 4
    assert site_match("SEG", sites) is None


def test_le_brouillon_conserve_lorigine_et_retire_le_faux_vide():
    original = _draft()
    prepared, changed = prepare_draft(original, [{"id": 18, "nom": "Chêne-en-Semine"}], TYPES)
    assert changed is True
    assert original["resultats"][2]["parametre_code"] == "teneur_vides"
    assert original["resultats"][2]["original"]["valeur"] == 7.5
    voids = prepared["resultats"][2]
    assert voids["original"]["valeur"] == 7.5
    assert voids["section"] == "condition"
    assert voids["parametre_code"] == ""
    assert voids["corrige"]["nature"] == "condition_essai"
    assert prepared["resultats"][1]["original"]["valeur"] == 5.8
    assert prepared["resultats"][3]["original"]["valeur"] is None
    assert prepared["niveau_formulation"]["valeur"] == 0
    assert prepared["niveau_formulation"]["provenance"] == "document"
    assert prepared["famille"]["type_code"] == "BB"
    assert prepared["identification_complementaire"]["sites"][0]["entite_id"] == 18
    assert prepared["identification_complementaire"]["sites"][0]["valeur"] == "SEG CHENE EN SEMINE"
    assert prepared["series"] == original["series"]
    again, second = prepare_draft(prepared, [{"id": 18, "nom": "Chêne-en-Semine"}], TYPES)
    assert second is False
    assert again["resultats"][2]["original"]["valeur"] == 7.5


def test_un_type_absent_nouvre_pas_la_publication():
    problems = publication_problems({
        "famille": {"statut": "valide", "famille_code": "bitumineux", "categorie_code": "enrobes"},
        "resultats": [],
    })
    assert problems == []
