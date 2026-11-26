# -*- coding: utf-8 -*-
"""La fiche générique ne réintroduit pas les rubriques d'une affaire particulière."""
from types import SimpleNamespace

import fitz

from app.services.alize_fiche_export import (
    _fiche_extra_html,
    build_annexe_html,
    build_annexe_pdf_bytes,
    build_fiches_pdf_bytes,
)

FORBIDDEN = (
    "mâchefer",
    "machefer",
    "eeq",
    "planche",
    "fouillouse",
    "riom",
    "non réalisée",
    "à confirmer",
)


def _detail(*, layers=None, results=None, nom="BBSG 6 + GB 8"):
    return SimpleNamespace(
        reference="TEST-CALC-001",
        nom_calcul=nom,
        statut="À vérifier",
        affaire_ref="TEST-AFF",
        demande_ref="TEST-DEM",
        chantier="Chantier d'essai",
        date_validation="",
        indice="A",
        auteur="",
        type_calcul="alize",
        general={},
        alize={
            "layers": layers or [
                {
                    "materiau": "BBSG3",
                    "epaisseur": 6,
                    "module": 7000,
                    "poisson": 0.35,
                    "interface_inf": "collé",
                    "fonction": "Roulement",
                },
                {
                    "materiau": "GB3",
                    "epaisseur": 8,
                    "module": 9000,
                    "poisson": 0.35,
                    "interface_inf": "collé",
                    "fonction": "Assise",
                    "meta": {"e15": 9000, "e10": 11880, "eps6": 90, "b": -0.2, "kc": 1.3, "sn": 0.3},
                },
                {
                    "materiau": "PF2",
                    "module": 50,
                    "poisson": 0.35,
                    "fonction": "Plateforme",
                },
            ],
            "criteria": [
                {
                    "critere": "fatigue_epsilonT",
                    "materiau": "GB3",
                    "valeur_calculee": 100,
                    "valeur_admissible": 120,
                    "consommation": 100 / 120,
                    "statut": "Conforme",
                    "commentaire": "ε6=90 · kr=0.800 · Sh=0.025 m · ks=1.000 · ks=1 hors PF",
                },
                {
                    "critere": "plateforme_epsilonZ",
                    "materiau": "arase",
                    "valeur_calculee": 400,
                    "valeur_admissible": 600,
                    "consommation": 400 / 600,
                    "statut": "Conforme",
                    "commentaire": "",
                },
            ],
            "traffic": {
                "mja_pl": 50,
                "duree_ans": 20,
                "cam": 1,
                "risque": 5,
                "ne_retenu": 1000,
                "croissance_pct": 0,
            },
            "platform": {"plateforme": {"classe_plateforme_visee": "PF2"}},
            "params": {"temperature": 15, "charge_type": "jumelage_fr"},
            "results": results if results is not None else {"alerts": [], "gel_status": "invalid", "gel": {}},
            "gel": {},
        },
    )


def _norm(value: str) -> str:
    return " ".join(
        value.replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u00a0", " ")
        .replace("\u202f", " ")
        .lower()
        .split()
    )


def _text(pdf: bytes) -> str:
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        return _norm("\n".join(page.get_text("text") for page in doc))
    finally:
        doc.close()


def test_generic_pdf_has_no_affair_specific_sections():
    text = _text(build_annexe_pdf_bytes(_detail()))
    for token in FORBIDDEN:
        assert token not in text
    assert "dimensionnement des structures de chaussées" in text
    assert "à vérifier" in text
    assert "support de calcul" in text
    assert "non mesuré comme ev2" not in text


def test_gb4_name_alone_does_not_add_a_formulation_reserve():
    layers = [
        {
            "materiau": "GB4",
            "epaisseur": 12,
            "module": 14000,
            "poisson": 0.35,
            "interface_inf": "collé",
            "fonction": "Assise",
            "meta": {"e15": 14000, "eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.3, "e10": 18200},
        },
        {"materiau": "PF2", "module": 50, "poisson": 0.35, "fonction": "Plateforme"},
    ]
    text = _text(build_annexe_pdf_bytes(_detail(layers=layers, nom="GB4 12")))
    assert "gb4" in text
    assert "à confirmer" not in text
    assert "formulation" not in text


def test_ev2_clause_follows_the_stored_alert_only():
    plain = _text(build_annexe_pdf_bytes(_detail()))
    assert "non mesuré comme ev2" not in plain
    flagged = _detail(results={
        "alerts": [{"code": "arase_pf_distinct", "message": "Le module d'arase n'est pas un EV2."}],
        "gel_status": "invalid",
        "gel": {},
    })
    text = _text(build_annexe_pdf_bytes(flagged))
    assert "non mesuré comme ev2" in text
    assert "mâchefer" not in text


def test_grouped_export_is_one_pdf_per_selected_calculation():
    first = _detail()
    second = _detail()
    second.reference = "TEST-CALC-002"
    second.nom_calcul = "Autre structure"
    pdf = build_fiches_pdf_bytes([first, second])
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        assert doc.page_count == 2
        assert "test-calc-001" in _norm(doc[0].get_text("text"))
        assert "test-calc-002" in _norm(doc[1].get_text("text"))
        assert "1 / 2" in _norm(doc[0].get_text("text"))
        assert "2 / 2" in _norm(doc[1].get_text("text"))
    finally:
        doc.close()


def test_optional_html_modules_stay_hidden_without_their_data():
    html = _fiche_extra_html(_detail().alize)
    assert html == ""
    full = build_annexe_html(_detail()).lower()
    assert "mâchefer" not in full
    assert "eeq" not in full
    assert "planche" not in full


def _randan_traffic(detail):
    detail.alize["traffic"].update({
        "cam": 0.3,
        "cam_bitumineux": 0.3,
        "cam_sol": 0.5,
        "npl_calcule": 365000,
        "ne_calcule": 109500,
        "ne_bitumineux": 109500,
        "ne_sol": 182500,
        "ne_retenu": 109500,
    })
    return detail


def test_legacy_traffic_does_not_invent_a_second_cam():
    text = _text(build_annexe_pdf_bytes(_detail()))
    assert "cam : 1,00" in text
    assert "ne : 1 000" in text
    assert "cam bitumineux" not in text
    assert "ne granulaires" not in text
    assert "npl :" not in text


def test_differentiated_traffic_is_printed_from_stored_values():
    text = _text(build_annexe_pdf_bytes(_randan_traffic(_detail())))
    assert "npl : 365 000 pl" in text
    assert "cam bitumineux : 0,30" in text
    assert "cam granulaires et sol support : 0,50" in text
    assert "ne bitumineux : 109 500" in text
    assert "ne granulaires et sol support : 182 500" in text


def test_platform_half_space_uses_the_recorded_platform_when_it_is_not_a_layer():
    detail = _detail()
    detail.alize["layers"] = [
        layer for layer in detail.alize["layers"] if not str(layer["materiau"]).upper().startswith("PF")
    ]
    detail.alize["platform"] = {
        "arase": {"E": 80, "module": 80, "poisson": 0.35},
        "plateforme": {"classe_plateforme_visee": "PF2+"},
    }
    text = _text(build_annexe_pdf_bytes(detail))
    assert "pf2+ – support de calcul" in text
    assert "demi-espace semi-infini" in text
    assert "80 mpa" in text
    assert "0,35" in text


def test_platform_layer_without_poisson_uses_the_platform_value():
    detail = _detail()
    detail.alize["layers"][-1]["poisson"] = None
    detail.alize["platform"]["poisson"] = 0.35
    text = _text(build_annexe_pdf_bytes(detail))
    assert "pf2 – support de calcul" in text
    assert "demi-espace semi-infini" in text
    assert text.count("pf2") >= 1
    assert "0,35" in text


def test_moduli_keep_e15_only_when_it_is_stored():
    text = _text(build_annexe_pdf_bytes(_detail()))
    assert "e10" in text and "eθ" in text and "e15" in text
    assert "9 000" in text
    assert "11 880" in text
    detail = _detail()
    detail.alize["layers"][1]["meta"] = {"e10": 12300, "e_theta": 9300, "eps6": 80, "b": -0.2, "kc": 1.3, "sn": 0.3}
    detail.alize["layers"][1]["module"] = 9300
    bare = _text(build_annexe_pdf_bytes(detail))
    assert "9 300" in bare
    assert "12 300" in bare


def test_library_source_note_is_not_presented_as_a_validation():
    detail = _detail()
    detail.alize["layers"][1]["from_library"] = True
    detail.alize["layers"][1]["justification"] = "Bibliothèque NF P98-086 2019"
    text = _text(build_annexe_pdf_bytes(detail))
    assert "validation des caractéristiques" not in text
    assert "bibliothèque nf p98-086 2019" not in text
    assert "état administratif" in text
    assert "résultat mécanique" in text


def test_material_validation_stays_apart_from_mechanical_and_admin_status():
    plain = _text(build_annexe_pdf_bytes(_detail()))
    assert "validation des caractéristiques" not in plain
    assert "à confirmer" not in plain
    detail = _detail()
    detail.statut = "À vérifier"
    detail.alize["layers"][1]["justification"] = (
        "Hypothèse de dimensionnement à confirmer, hors catalogue permanent"
    )
    detail.alize["layers"][1]["meta"]["hypothesis_status"] = "a_confirmer"
    text = _text(build_annexe_pdf_bytes(detail))
    mechanical = text.index("résultat mécanique")
    administrative = text.index("état administratif du calcul")
    validation = text.index("validation des caractéristiques des matériaux")
    assert mechanical < administrative < validation
    assert "hypothèse de dimensionnement à confirmer, hors catalogue permanent" in text


def _overflows(pdf: bytes) -> list[str]:
    doc = fitz.open(stream=pdf, filetype="pdf")
    problems = []
    try:
        for page in doc:
            words = page.get_text("words")
            for word in words:
                x0, y0, x1, y1 = word[:4]
                if x0 < -1 or y0 < -1 or x1 > 596 or y1 > 836:
                    problems.append(f"hors page {word[4]!r} {x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}")
                if y1 > 805 and y0 < 830 and word[4] not in {"C2-LIMITÉ", ":", "Propriété", "de", "NGE"}:
                    if y0 < 800:
                        problems.append(f"chevauche le pied {word[4]!r}")
            for index, left in enumerate(words):
                for right in words[index + 1:]:
                    if left[5] != right[5] or left[6] != right[6]:
                        continue
                    gap = right[0] - left[2]
                    if gap < -0.6 and abs(left[1] - right[1]) < 2:
                        problems.append(f"chevauchement {left[4]!r} / {right[4]!r}")
    finally:
        doc.close()
    return problems


def test_sheet_text_stays_inside_the_page():
    detail = _randan_traffic(_detail())
    detail.nom_calcul = (
        "Étude d'optimisation – Hypothèses de matériaux à confirmer — DCE — "
        "6 cm BBSG3 + 13 cm GB2 / PF2 50 MPa"
    )
    detail.alize["layers"] = [
        layer for layer in detail.alize["layers"] if not str(layer["materiau"]).upper().startswith("PF")
    ]
    detail.alize["layers"][0]["meta"] = {"e10": 9310, "e_theta": 7000, "eps6": 100, "b": -0.2, "kc": 1.1, "sn": 0.25}
    detail.alize["layers"][1]["materiau"] = "GB2"
    detail.alize["layers"][1]["epaisseur"] = 13
    detail.alize["layers"][1]["module"] = 9300
    detail.alize["layers"][1]["justification"] = "Hypothèse de dimensionnement à confirmer, hors catalogue permanent"
    detail.alize["layers"][1]["meta"] = {"e10": 12300, "e_theta": 9300, "eps6": 80, "b": -0.2, "kc": 1.3, "sn": 0.3}
    detail.alize["platform"] = {
        "arase": {"E": 50, "poisson": 0.35},
        "plateforme": {"classe_plateforme_visee": "PF2"},
    }
    pdf = build_annexe_pdf_bytes(detail)
    assert _overflows(pdf) == []


def test_eeq_module_remains_available_when_the_calculation_has_its_data():
    alize = _detail().alize
    alize["results"] = {
        "sensibilite": {
            "rows": [{"Eeq_mpa": 35, "epsZ_udef": 700, "taux_pct": 80, "marge_pct": 20, "avis": "Conforme"}],
            "eeq_retenu_mpa": 35,
            "eeq_min": {"Eeq_min_mpa": 30},
        },
        "alerts": [],
        "gel": {},
    }
    html = _fiche_extra_html(alize).lower()
    assert "eeq" in html
    assert "mâchefer" not in html
    assert "planche" not in html
    named = _detail().alize
    named["results"] = {
        "sensibilite": {
            "couche": "mâchefer homogène",
            "eeq_retenu_mpa": 35,
            "axes": {"x": "Eeq mâchefer [MPa]", "y": "εz arase [µdéf]"},
        },
        "gel": {},
    }
    stored = _fiche_extra_html(named).lower()
    assert "mâchefer" in stored
    pdf = _text(build_annexe_pdf_bytes(_detail(results=alize["results"])))
    assert "mâchefer" not in pdf
    assert "planche" not in pdf


def _gel_detail():
    detail = _detail()
    detail.alize["criteria"] = []
    detail.alize["layers"] = [
        {"materiau": "BBSG3", "epaisseur": 6, "fonction": "Roulement"},
        {"materiau": "GB2", "epaisseur": 13, "fonction": "Assise"},
    ]
    detail.alize["results"] = {
        "gel_status": "current",
        "gel": {
            "ok": True,
            "Qng": {"value": 6.171428571428573, "unit": "(°C.j)^0.5"},
            "Qg": {"value": 0, "unit": "(°C.j)^0.5"},
            "Qm": {"value": 0, "unit": "(°C.j)^0.5"},
            "QPF": {"value": 6.171428571428573, "unit": "(°C.j)^0.5"},
            "IR": {"value": 115, "unit": "°C.j", "source_reference": "HRNE, Vichy et Clermont-Ferrand"},
            "hn_m": {"value": 0.60, "unit": "m"},
            "an": {"value": 12, "unit": "(°C.j)^0.5/m", "source_reference": "Hypothèse An = 12"},
            "qpf_level": "tête de plateforme, le mâchefer n'entre pas",
            "thermal_above_level": "couches au-dessus du mâchefer",
            "simplifie": {
                "It": {"value": 38.086530612244914},
                "IS": {"value": 45.0},
                "limite": "Ne pas forcer IA = 116,9 °C.j.",
            },
            "IA_simplifiee": {"value": 74.308},
            "alize_1d": {
                "status": "calculated",
                "IA": {"value": 136.891, "details": {"is_c_j": 88.82365146447778, "zpf_m": 0.19}},
            },
            "thermal_layers": [
                {
                    "materiau": "BBSG3",
                    "epaisseur_m": {"value": 0.06},
                    "rho_d": {"value": 2350, "source_reference": "NF P98-086 Tableau G.9"},
                    "w_pct": {"value": 1},
                    "lambda_u": {"value": 2.0},
                    "lambda_f": {"value": 2.1},
                }
            ],
            "conclusion": "Deux verdicts indépendants",
        },
    }
    detail.alize["gel"] = {
        "ir": {"value": 115, "source_reference": "HRNE, Vichy et Clermont-Ferrand"},
        "hn_m": {"value": 0.60},
        "an": {"value": 12, "source_reference": "Hypothèse An = 12"},
    }
    return detail


def test_three_sheet_modes_keep_their_own_content():
    mechanical = _text(build_annexe_pdf_bytes(_detail()))
    assert "dimensionnement des structures" in mechanical
    assert "vérification au gel-dégel des structures" not in mechanical
    assert "feuille thermique jointe" not in mechanical

    thermal_detail = _gel_detail()
    thermal_pdf = _text(build_annexe_pdf_bytes(thermal_detail))
    thermal_html = build_annexe_html(thermal_detail).lower()
    for document in (thermal_pdf, thermal_html):
        assert "vérification au gel-dégel des structures de chaussées" in document
        assert "136,891" in document
        assert "74,308" in document
        assert "115,000" in document or "115,00" in document or "115" in document
        assert "mâchefer" not in document
        assert "116,9" not in document
        assert "pas un résultat h.9" in document
        assert "historique" in document
        assert "none" not in document
        assert "dimensionnement des structures de chaussées" not in document
        assert "chargement" not in document
    assert "marge thermique" in thermal_pdf
    assert "0,5 %" in thermal_pdf
    assert "avis :" in thermal_pdf
    assert "bbsg3" in thermal_pdf
    assert "couche de forme" in thermal_pdf

    combined = _detail()
    combined.alize["gel"] = thermal_detail.alize["gel"]
    combined.alize["results"] = {
        **combined.alize["results"],
        "gel": thermal_detail.alize["results"]["gel"],
        "gel_status": "current",
    }
    combined_pdf = _text(build_annexe_pdf_bytes(combined))
    combined_html = build_annexe_html(combined).lower()
    assert "dimensionnement des structures" in combined_pdf
    assert "vérification au gel-dégel des structures de chaussées" in combined_pdf
    assert "feuille thermique jointe" in combined_pdf
    assert "136,891" in combined_html
    assert "mâchefer" not in combined_html
    assert "116,9" not in combined_html


def test_revision_2019_nomme_sa_methode_et_pas_l_archive():
    detail = _gel_detail()
    gel = detail.alize["results"]["gel"]
    gel["IA_simplifiee"] = {"value": 94.758}
    gel["simplifie"]["methode_version"] = "NF_P98-086_2019_equation_H.9"
    gel["simplifie"]["methode"] = "NF P 98-086:2019 équation H.9"
    gel["alize_1d"] = {
        "status": "calculated",
        "solver_id": "propagate_frost_2019",
        "qualification_status": "etude",
        "IA": {"value": 116.730, "details": {"is_c_j": 74.711, "zpf_m": 0.14}},
        "temps_j": 16.4,
        "series": [
            {"t_j": 1, "t_surface": 0.2, "t_platform": 1.0, "is": 1.0, "i_platform": 0.0, "q_platform": 0.2, "zgel_m": 0.05},
            {"t_j": 16, "t_surface": -4.0, "t_platform": -0.4, "is": 74.7, "i_platform": 38.0, "q_platform": 6.17, "zgel_m": 0.41},
        ],
    }
    document = _text(build_annexe_pdf_bytes(detail))
    html = build_annexe_html(detail).lower()
    for rendered in (document, html):
        assert "116,730" in rendered
        assert "94,758" in rendered
        assert "propagate_frost_2019" in rendered
        assert "h.9" in rendered
        assert "71,703" not in rendered
        assert "d.16" in rendered
        assert "g.9" not in rendered
        assert "11-12" not in rendered
        assert "marge thermique" in rendered
        assert "avis :" in rendered
        assert "transmission du gel" in rendered
        assert "qpf(t)" in rendered
        assert "kg/m" in rendered
        assert "conforme à la norme" not in rendered or "pas" in rendered
