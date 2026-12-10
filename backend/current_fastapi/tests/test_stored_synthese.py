"""La synthèse affichée ne reprend pas un JSON brut."""
from app.services.fiche_consultation import stored_synthese


def test_le_json_brut_nest_pas_affiche_comme_description():
    payload = {
        "meta": {
            "provenance": {
                "source": "import-terrain",
                "statistiques_historiques": {"profondeur_moyenne_mm": 0.72},
            }
        }
    }
    raw = '{"module_dyn_mpa": 105.1, "provenance": "import-terrain"}'
    shown = stored_synthese(raw, "Résultat", "MPa", payload)
    assert shown == "Profondeur moyenne historique 0,72 mm"
    assert "module_dyn_mpa" not in shown
    assert payload["meta"]["provenance"]["source"] == "import-terrain"
    assert stored_synthese(105.1, "Module", "MPa", {}) == "Module 105,1 MPa"
