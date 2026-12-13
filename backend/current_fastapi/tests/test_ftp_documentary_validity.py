from app.services.ftp_documentary_validity import engagement_status, validity_state
from app.services.ftp_verification import refresh_correspondences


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
