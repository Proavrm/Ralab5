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
