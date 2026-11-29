"""Préparation PMT : stockage, absence de seuil imposé, gel après mesure."""
import json

from app.services.portance_family import preparation_document
from app.services.terrain_preparation import (
    PMT_NORME,
    build_pmt_sheet_payload,
    count_pmt_realized,
    normalize_preparation_essais,
    pmt_method_has_content,
    pmt_plan_from_payload,
    pmt_preparation_document,
    retain_pmt_preparation,
    sheet_has_pmt_measurements,
)


def _intervention():
    return {
        "id": 12,
        "reference": "2026-SP-INT0012",
        "technicien": "marco@nge.fr",
        "affaire_reference": "2026-SP-A0001",
        "demande_reference": "2026-SP-D0004",
        "chantier": "Voie lente",
        "campagne_reference": "2026-SP-C0002",
        "campagne_criteres_texte": "CCTP section 4",
        "observations": json.dumps({
            "responsable_referent": "Val",
            "prep_contraintes_acces": "Circulation maintenue",
            "portance_preparation": {
                "criteres": {"PL": {"objectif_ev2": "50", "reference": "CCTP"}},
                "zones": [{"id": "z1", "methode": "PL", "identification": "PF"}],
            },
            "preparation_essais": {
                "version": 1,
                "methodes": {
                    "PMT": {
                        "technicien_prevu": "",
                        "surfaces": [
                            {
                                "id": "s1",
                                "identification": "Section A",
                                "partie_ouvrage": "Bande de droite",
                                "couche": "BBSG",
                                "nb_points_prevus": "6",
                                "positions_prevues": ["G", "X", "A"],
                                "criteres": {
                                    "individuel": {"actif": True, "pmt_min_mm": "0,40", "source": "CCTP", "reference": "Art. 4"},
                                    "moyenne": {"actif": False, "pmt_moyenne_min_mm": "", "source": "", "reference": ""},
                                    "statistique": {
                                        "actif": True,
                                        "seuil_pmt_mm": "0,35",
                                        "proportion_min_pct": "90",
                                        "source": "FTP",
                                        "reference": "FTP-12",
                                    },
                                },
                            },
                            {"id": "s2", "identification": "Section B", "couche": "BBM"},
                        ],
                    }
                },
            },
        }),
    }


def test_pmt_preparation_keeps_portance_data_and_invents_no_threshold():
    source = _intervention()
    document = pmt_preparation_document(source)
    assert document["code"] == "PMT"
    assert document["norme"] == PMT_NORME
    assert document["nature_donnees"] == "prevues"
    assert document["evaluation"] == "reportee_pmt05"
    assert document["recommandation_quatre_essais"]["blocage"] is False
    assert document["affaire_reference"] == "2026-SP-A0001"
    assert document["campagne_criteres_texte"] == "CCTP section 4"
    assert document["technicien_saisi"] == ""
    assert document["technicien_prevu"] == "marco@nge.fr"
    assert len(document["surfaces"]) == 2
    first = document["surfaces"][0]
    assert first["positions_prevues"] == ["G", "A"]
    assert first["criteres"]["individuel"]["pmt_min_mm"] == "0,40"
    assert first["criteres"]["moyenne"]["actif"] is False
    assert first["criteres"]["moyenne"]["pmt_moyenne_min_mm"] == ""
    assert first["criteres"]["statistique"]["proportion_min_pct"] == "90"
    assert "0.8" not in json.dumps(document)
    assert "80" not in json.dumps(document["surfaces"])

    portance = preparation_document(source, "PL")
    assert portance["criteres"]["objectif_ev2"] == "50"
    assert portance["zones"][0]["identification"] == "PF"
    assert "surfaces" not in portance
    assert preparation_document(source, "PMT") is None


def test_empty_pmt_preparation_does_not_become_zero():
    stored = normalize_preparation_essais({"methodes": {"PMT": {"surfaces": [{}]}}})
    surface = stored["methodes"]["PMT"]["surfaces"][0]
    assert surface["criteres"]["individuel"]["actif"] is False
    assert surface["criteres"]["individuel"]["pmt_min_mm"] == ""
    assert surface["criteres"]["moyenne"]["pmt_moyenne_min_mm"] == ""
    assert surface["criteres"]["statistique"]["seuil_pmt_mm"] == ""
    assert surface["criteres"]["statistique"]["proportion_min_pct"] == ""
    assert pmt_method_has_content(stored["methodes"]["PMT"]) is False
    assert pmt_preparation_document({"technicien": "Ada"})["surfaces"] == []


def test_measurement_freezes_the_transmitted_preparation():
    stored = {"preparation": {"code": "PMT", "surfaces": [{"id": "s1"}]}, "points_rows": [{"profondeur_macrotexture_mm": "0.72"}]}
    incoming = {"preparation": {"code": "PMT", "surfaces": [{"id": "s9"}]}, "points_rows": stored["points_rows"], "meta": {"commentaires": "relu"}}
    frozen = retain_pmt_preparation(stored, incoming)
    assert frozen["preparation"]["surfaces"][0]["id"] == "s9"
    assert frozen["meta"]["commentaires"] == "relu"

    historical = {"points_rows": [{"diametre_moyen_tache_mm": 180}], "meta": {"criteria_pmt_min": "0.8"}}
    kept = retain_pmt_preparation(historical, {"meta": historical["meta"], "points_rows": historical["points_rows"]})
    assert "preparation" not in kept
    assert kept["meta"]["criteria_pmt_min"] == "0.8"
    assert sheet_has_pmt_measurements({"points_rows": [{"point": "P1", "profondeur_macrotexture_mm": ""}]}) is False

    refreshed = retain_pmt_preparation(
        {"preparation": {"code": "PMT", "surfaces": [{"id": "s1"}]}, "points_rows": [{"profondeur_macrotexture_mm": ""}]},
        {"preparation": {"code": "PMT", "surfaces": [{"id": "s2"}]}, "points_rows": [{"profondeur_macrotexture_mm": ""}]},
    )
    assert refreshed["preparation"]["surfaces"][0]["id"] == "s2"

    omitted = retain_pmt_preparation(
        {"preparation": {"code": "PMT", "surfaces": [{"id": "s1"}]}, "points_rows": []},
        {"points_rows": [], "meta": {}},
    )
    assert omitted["preparation"]["surfaces"][0]["id"] == "s1"


def test_creation_modal_plans_points_without_results_or_copied_intervention_preparation():
    payload = build_pmt_sheet_payload(_intervention(), {
        "date_prevue": "2026-12-02",
        "nb_points_prevus": "20",
        "technicien_prevu": "",
        "identification": "Section nord",
        "couche": "BBSG",
        "nature_revetement": "",
        "criteres": {
            "individuel": {"actif": False, "pmt_min_mm": "", "source": "", "reference": ""},
        },
    })
    assert payload["meta"].get("date_essai", "") == ""
    assert "valeurs_heritees" not in payload["meta"]
    assert payload["meta"]["section_controlee"] == "Section nord"
    assert payload["meta"]["couche"] == "BBSG"
    assert "criteria_pmt_min" not in payload["meta"]
    assert payload["meta"]["criteres"]["individuel"]["actif"] is False
    assert payload["meta"].get("criteria_conformity_min_pct", "") == ""
    assert payload["preparation"]["date_prevue"] == "2026-12-02"
    assert payload["preparation"]["nb_points_prevus"] == "20"
    assert "technicien_prevu" not in payload["preparation"]
    assert payload["preparation"]["affaire_reference"] == "2026-SP-A0001"
    assert payload["preparation"]["surfaces"][0]["identification"] == ""
    assert payload["preparation"]["surfaces"][0]["criteres"]["individuel"]["pmt_min_mm"] == ""
    assert len(payload["points_rows"]) == 20
    assert count_pmt_realized(payload["points_rows"]) == 0
    assert count_pmt_realized([
        {"diametre_moyen_tache_mm": "200", "profondeur_macrotexture_mm": ""},
        {"profondeur_macrotexture_mm": "0,80"},
    ]) == 1
    assert sheet_has_pmt_measurements(payload) is False
    assert "0,40" not in json.dumps(payload)
    assert "0.8" not in json.dumps(payload)
    assert pmt_plan_from_payload(payload) == (20, "2026-12-02")

    omitted = build_pmt_sheet_payload(_intervention(), {"nb_points_prevus": ""})
    assert omitted["meta"]["operateur"] == "marco@nge.fr"
    assert omitted["points_rows"] == []
    assert omitted["preparation"]["nb_points_prevus"] == ""

    try:
        build_pmt_sheet_payload(_intervention(), {"nb_points_prevus": "201"})
    except ValueError as exc:
        assert "200" in str(exc)
    else:
        raise AssertionError("un nombre trop grand doit être refusé")


def test_preparation_edit_keeps_realization_and_other_surfaces():
    from app.services.terrain_preparation import apply_pmt_preparation_edit, retain_pmt_preparation

    stored = {
        "meta": {"date_essai": "2026-12-09", "operateur": "Réel"},
        "preparation": {
            "code": "PMT",
            "date_prevue": "2026-12-01",
            "technicien_prevu": "Prévu",
            "nb_points_prevus": "2",
            "surfaces": [
                {"id": "s1", "identification": "Zone A", "lien": "garder"},
                {"id": "s2", "identification": "Zone B", "plan_uid": "44"},
            ],
        },
        "points_rows": [
            {"point": "P1", "profondeur_macrotexture_mm": "0.80", "volume_utilise_mm3": 25000},
            {"point": "P2", "observation": "à conserver"},
            {"point": "P3"},
        ],
    }
    edited, changes = apply_pmt_preparation_edit(stored, {
        "date_prevue": "2026-12-22",
        "plusieurs_jours": True,
        "date_fin_prevue": "2026-12-24",
        "heure_debut": "22:00",
        "heure_fin": "6:00",
        "nb_points_prevus": "1",
        "technicien_prevu": "Autre",
        "identification": "Zone A bis",
        "instructions": "Nouvelle consigne",
    })
    assert edited["meta"]["date_essai"] == "2026-12-09"
    assert edited["meta"]["operateur"] == "Autre"
    assert edited["meta"]["section_controlee"] == "Zone A bis"
    assert edited["points_rows"][0]["volume_utilise_mm3"] == 25000
    assert edited["points_rows"][1]["observation"] == "à conserver"
    assert len(edited["points_rows"]) == 2
    assert edited["preparation"]["surfaces"][0]["lien"] == "garder"
    assert edited["preparation"]["surfaces"][0]["identification"] == "Zone A"
    assert edited["preparation"]["surfaces"][1]["plan_uid"] == "44"
    assert edited["preparation"]["date_fin_prevue"] == "2026-12-24"
    assert edited["preparation"]["heure_debut"] == "22:00"
    assert edited["preparation"]["heure_fin"] == "06:00"
    assert any(change["champ"] == "date_prevue" for change in changes)
    kept = retain_pmt_preparation(stored, {"preparation": {"date_prevue": "effacée"}, "points_rows": stored["points_rows"], "meta": stored["meta"]})
    assert kept["preparation"]["date_prevue"] == "effacée"
    allowed = retain_pmt_preparation(stored, edited, explicit_edit=True)
    assert allowed["preparation"]["date_prevue"] == "2026-12-22"
    same, unchanged = apply_pmt_preparation_edit(edited, {
        "date_prevue": "2026-12-22",
        "plusieurs_jours": True,
        "date_fin_prevue": "2026-12-24",
        "heure_debut": "22:00",
        "heure_fin": "06:00",
        "nb_points_prevus": "1",
        "technicien_prevu": "Autre",
        "identification": "Zone A bis",
        "instructions": "Nouvelle consigne",
    })
    assert unchanged == []
    assert same["points_rows"][0]["profondeur_macrotexture_mm"] == "0.80"


def test_common_preparation_reuses_portance_without_a_second_quantity():
    from app.services.terrain_preparation import apply_common_preparation_edit

    stored = {
        "points": [{"ev2_mpa": "80", "observation": "conservée"}],
        "preparation": {
            "code": "PL",
            "technicien_prevu": "Ada",
            "criteres": {"objectif_ev2": "50", "reference": "CCTP"},
            "zones": [
                {"id": "z1", "methode": "PL", "identification": "PF", "nb_points_prevus": "2", "points": [{"code": "1"}]},
            ],
        },
    }
    edited, changes = apply_common_preparation_edit(stored, {
        "date_prevue": "2099-03-01",
        "heure_debut": "22:00",
        "heure_fin": "06:00",
        "technicien_prevu": "Nuit",
        "nb_points_prevus": "4",
        "instructions": "Circulation basculée",
    })
    assert edited["points"] == stored["points"]
    assert edited["preparation"]["criteres"]["objectif_ev2"] == "50"
    assert edited["preparation"]["zones"][0]["points"][0]["code"] == "1"
    assert edited["preparation"]["zones"][0]["nb_points_prevus"] == "4"
    assert edited["preparation"].get("nb_points_prevus", "") == ""
    assert any(change["champ"] == "date_prevue" for change in changes)

    several = {
        "preparation": {
            "zones": [
                {"id": "z1", "nb_points_prevus": "2", "identification": "PF"},
                {"id": "z2", "nb_points_prevus": "1", "identification": "Accotement"},
            ],
        },
    }
    kept, unchanged = apply_common_preparation_edit(several, {"nb_points_prevus": "9", "technicien_prevu": ""})
    assert kept["preparation"]["zones"][0]["nb_points_prevus"] == "2"
    assert kept["preparation"]["zones"][1]["identification"] == "Accotement"
    assert unchanged == []

    plain, quantity_change = apply_common_preparation_edit({"valeur": "12"}, {
        "date_prevue": "2099-04-02",
        "nb_points_prevus": "6",
        "technicien_prevu": "Labo",
    })
    assert plain["valeur"] == "12"
    assert plain["preparation"]["nb_points_prevus"] == "6"
    assert "zones" not in plain["preparation"]
    assert any(change["champ"] == "nb_points_prevus" for change in quantity_change)


def test_official_criteria_do_not_replace_the_historical_threshold():
    from app.services.terrain_preparation import apply_pmt_preparation_edit

    stored = {
        "meta": {
            "criteria_pmt_min": "0.4",
            "criteria_source": "CCTP",
            "date_essai": "2026-03-04",
        },
        "preparation": {
            "surfaces": [
                {"id": "s1", "criteres": {"individuel": {"actif": True, "pmt_min_mm": "0.55", "source": "FTP", "reference": "ancien"}}},
            ],
        },
        "points_rows": [],
    }
    edited, changes = apply_pmt_preparation_edit(stored, {
        "criteres": {
            "individuel": {"actif": False, "pmt_min_mm": "0.8", "source": "FTP", "reference": "art. 4"},
            "moyenne": {"actif": True, "pmt_moyenne_min_mm": "0.7", "source": "FTP", "reference": "FTP-1"},
            "statistique": {"actif": False, "seuil_pmt_mm": "0.6", "proportion_min_pct": "90", "source": "", "reference": ""},
        },
    })
    assert edited["meta"]["criteria_pmt_min"] == "0.4"
    assert edited["meta"]["criteria_source"] == "CCTP"
    assert edited["meta"]["date_essai"] == "2026-03-04"
    assert edited["meta"]["criteres"]["individuel"]["actif"] is False
    assert edited["meta"]["criteres"]["individuel"]["pmt_min_mm"] == "0.8"
    assert edited["meta"]["criteres"]["moyenne"]["reference"] == "FTP-1"
    assert edited["preparation"]["surfaces"][0]["criteres"]["individuel"]["pmt_min_mm"] == "0.55"
    assert edited["preparation"]["surfaces"][0]["criteres"]["individuel"]["actif"] is True
    assert any(change["champ"] == "criteres" for change in changes)
    assert not any(change["champ"] == "criteria_pmt_min" for change in changes)


def test_visual_record_remains_on_the_sheet_and_is_not_copied():
    from app.services.terrain_preparation import apply_pmt_preparation_edit, normalize_pmt_method

    stored = {
        "meta": {
            "constat_visuel": {"description": "Surface fermée"},
            "commentaires": "Conclusion",
            "conditions_meteo": "Sec",
            "criteria_pmt_min": "0.4",
        },
        "preparation": {
            "surfaces": [
                {
                    "id": "s1",
                    "identification": "A",
                    "observations": "Note de zone",
                    "constat_visuel": {"etat_apparent": "Fermé"},
                },
                {"id": "s2", "identification": "B", "constat_visuel": {"anomalies": "Nids"}},
            ],
        },
        "points_rows": [{"point": "1", "observations": "Note de mesure"}],
    }
    edited, _changes = apply_pmt_preparation_edit(stored, {"couche": "Roulement"})
    assert edited["meta"]["constat_visuel"] == {"description": "Surface fermée"}
    assert edited["meta"]["commentaires"] == "Conclusion"
    assert edited["meta"]["conditions_meteo"] == "Sec"
    assert edited["meta"]["criteria_pmt_min"] == "0.4"
    assert edited["preparation"]["surfaces"][0]["constat_visuel"] == {"etat_apparent": "Fermé"}
    assert edited["preparation"]["surfaces"][0]["observations"] == "Note de zone"
    assert edited["preparation"]["surfaces"][1]["constat_visuel"] == {"anomalies": "Nids"}
    assert edited["points_rows"][0]["observations"] == "Note de mesure"
    normalized = normalize_pmt_method({"surfaces": stored["preparation"]["surfaces"]})
    assert normalized["surfaces"][0]["constat_visuel"]["etat_apparent"] == "Fermé"
    assert "constat_visuel" not in normalize_pmt_method({
        "surfaces": [{"identification": "C", "constat_visuel": {"description": "   "}}],
    })["surfaces"][0]
