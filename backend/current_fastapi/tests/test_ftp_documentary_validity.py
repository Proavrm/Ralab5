from app.services.ftp_documentary_validity import engagement_status, validity_state


def test_une_validite_saisie_prime_sur_l_engagement_extrait():
    contenu = {
        "resultats": [{
            "original": {"libelle": "Engagement du producteur", "valeur_texte": "du 16/10/2024 au 15/04/2025"},
        }],
        "validite": {"debut": "2026-01-01", "fin": "2027-12-31"},
    }
    status = engagement_status(contenu, today="2026-12-13")
    assert status["debut"] == "2026-01-01"
    assert status["fin"] == "2027-12-31"
    assert status["etat"] == "valide"


def test_une_correction_de_texte_remplace_l_engagement_extrait():
    contenu = {
        "resultats": [{
            "original": {"libelle": "Engagement du producteur", "valeur_texte": "du 16/10/2024 au 15/04/2025"},
            "corrige": {"valeur": ""},
        }],
    }
    status = engagement_status(contenu, today="2026-12-13")
    assert status["texte"] == ""
    assert status["fin"] == ""
from app.services.ftp_verification import _collision_messages, refresh_correspondences


def test_engagement_vicat_expire_sans_devenir_une_periode_de_prelevement():
    contenu = {
        "resultats": [
            {"original": {"libelle": "Engagement du producteur", "valeur_texte": "16/10/2024 au 15/04/2025"}},
            {"original": {"libelle": "Période de prélèvements", "valeur_texte": "21/02/2024 au 04/04/2024"}},
        ]
    }
    status = engagement_status(contenu, today="2026-12-13")
    assert status["etat"] == "expiree"
    assert status["debut"] == "2024-10-16"
    assert status["fin"] == "2025-04-15"
    assert validity_state(fin="2026-12-20", today="2026-12-13", alert_days=30) == "echeance_proche"
    assert validity_state(fin="", today="2026-12-13") == "non_renseignee"
    named = engagement_status(
        {"resultats": [{"original": {"libelle": "Engagement du producteur", "valeur_texte": "du 16 Octobre 2024 au 15 Avril 2025"}}]},
        today="2026-12-14",
    )
    assert named["etat"] == "expiree"
    assert named["debut"] == "2024-10-16"
    assert named["fin"] == "2025-04-15"
    assert named["texte"] == "du 16 Octobre 2024 au 15 Avril 2025"


def test_le_recalcul_conserve_les_decisions_humaines():
    contenu = {
        "famille": {"famille_code": "bitumineux"},
        "resultats": [],
        "series": [],
        "contradictions": [{"sujet": "TL0", "detail": "T1"}],
        "decisions_divergences": [{"cle": "TL0 | T1", "etat": "acceptee"}],
    }
    fresh = refresh_correspondences(contenu)
    assert fresh["decisions_divergences"][0]["etat"] == "acceptee"
    assert fresh["contradictions"] == contenu["contradictions"]
    assert contenu["decisions_divergences"][0]["etat"] == "acceptee"


def test_une_categorie_documentaire_ne_recoit_pas_penetrabilite():
    contenu = {
        "famille": {"famille_code": "bitumineux"},
        "resultats": [],
        "series": [{
            "original": {"famille_serie": "autre", "libelle": "Usage dans la chaussée selon Guide IDRRIM juillet 2021"},
            "points": [{
                "resolution": "reconnue",
                "parametre_code": "penetrabilite",
                "original": {
                    "libelle": "B0",
                    "valeur": None,
                    "valeur_texte": "B0",
                    "coordonnees": {"caracteristique": "Pénétrabilité ou TBA"},
                },
            }],
        }],
    }
    fresh = refresh_correspondences(contenu)
    point = fresh["series"][0]["points"][0]
    assert point["parametre_code"] == ""
    assert point["resolution"] == "documentaire"
    assert contenu["series"][0]["points"][0]["parametre_code"] == "penetrabilite"


def test_une_cellule_vide_ne_cree_pas_de_conflit():
    empty = {
        "resolution": "connu",
        "parametre_code": "resistance_traction_indirecte",
        "original": {"libelle": "ITSD", "nature": "mesure", "valeur": None, "valeur_texte": "", "conditions": []},
    }
    other = {
        "resolution": "connu",
        "parametre_code": "resistance_traction_indirecte",
        "original": {"libelle": "ITSW", "nature": "mesure", "valeur": None, "valeur_texte": "", "conditions": []},
    }
    assert _collision_messages([empty, other]) == []
    valued = [
        {**empty, "original": {**empty["original"], "valeur": 836}},
        {**other, "original": {**other["original"], "valeur": 698}},
    ]
    assert _collision_messages(valued)
