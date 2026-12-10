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


def test_mb_mbf_et_vbs_restent_distincts_et_le_gel_n_est_pas_une_absorption():
    from app.services.ftp_catalogue import aggregate_symbol
    from app.services.ftp_catalogue_store import proposals_for

    assert aggregate_symbol("MB") == "bleu_methylene"
    assert aggregate_symbol("MBf") == "bleu_methylene_fines"
    assert aggregate_symbol("VBS") == "valeur_bleu"
    assert aggregate_symbol("LA+MDE") == "los_angeles_micro_deval"
    assert aggregate_symbol("LA +MDE") == "los_angeles_micro_deval"
    assert aggregate_symbol("M DE") == "micro_deval"
    assert aggregate_symbol("LA") == "los_angeles"
    from app.services.ftp_catalogue import characteristic_symbol, is_series_metadata
    assert characteristic_symbol("TL % - Maximum") == "teneur_liant"
    assert characteristic_symbol("Péné") == "penetrabilite"
    assert characteristic_symbol("TBA - MOYENNE") == "temperature_ramollissement"
    assert characteristic_symbol("MVRe") == "masse_volumique_reelle_enrobe"
    assert characteristic_symbol("MVRg") == "masse_volumique_reelle"
    assert characteristic_symbol("Moyenne") == ""
    assert characteristic_symbol("Passant") == ""
    assert aggregate_symbol("MVRg") == ""
    assert is_series_metadata("Catégorie")
    assert is_series_metadata("Nb de résultats")
    assert not is_series_metadata("Passant")
    assert aggregate_symbol("FI") == "coefficient_aplatissement"
    assert aggregate_symbol("Sensibilité au gel-dégel WA24 ≤ 1 %") == ""
    assert [item["code"] for item in proposals_for("MB") if item.get("code")] == ["bleu_methylene"]
    assert "valeur_bleu" not in [item.get("code") for item in proposals_for("MBf")]


def test_les_statistiques_complementaires_ne_sont_pas_des_contradictions():
    from app.services.ftp_verification import _collision_messages, _org_site_pair

    def item(label, value):
        return {
            "resolution": "associe",
            "parametre_code": "teneur_liant",
            "original": {
                "libelle": label,
                "nature": "mesure",
                "presence": "connue",
                "operateur": "egal",
                "valeur": value,
                "methode": "EN 12697-1",
                "norme": "NF",
            },
        }

    assert _collision_messages([item("TL moyenne", 5.1), item("TL minimum", 4.8), item("TL maximum", 5.4)]) == []
    divergent = _collision_messages([item("TL moyenne", 5.1), item("TL moyenne", 4.2)])
    assert divergent
    categories = _collision_messages([
        {"resolution": "associe", "parametre_code": "teneur_liant", "original": {"libelle": "TL", "nature": "information", "presence": "connue", "type_donnee": "texte", "valeur_texte": "TL0"}},
        {"resolution": "associe", "parametre_code": "teneur_liant", "original": {"libelle": "TL", "nature": "information", "presence": "connue", "type_donnee": "texte", "valeur_texte": "T1"}},
    ])
    assert categories
    org, site = _org_site_pair("P2R Pusignan", [(1, "P2R"), (2, "VICAT")], [(4, "Pusignan"), (5, "Niévroz")])
    assert org == 1
    assert site == 4
    assert _org_site_pair("GRANULATS VICAT - Secteur Lyon", [(2, "VICAT")], [(5, "Niévroz")]) == (None, None)


def test_ctc_cc_et_ctr_restent_interrogeables_sur_le_parametre_commun():
    from app.services.ftp_catalogue import surface_symbol
    from app.services.ftp_catalogue_store import proposals_for
    from app.services.ftp_verification import _collision_messages, _context

    assert surface_symbol("Ctc") == "Ctc"
    assert surface_symbol("Cc") == "Cc"
    assert surface_symbol("Ctr") == "Ctr"
    assert surface_symbol("LA") == ""
    ctc = proposals_for("Ctc")
    cc = proposals_for("Cc")
    assert ctc[0]["code"] == cc[0]["code"] == "categorie_surfaces_cassees"
    assert ctc[0]["symbole"] == "Ctc"
    assert cc[0]["symbole"] == "Cc"
    assert "surfaces_cassees" not in [item.get("code") for item in ctc]

    def category(symbol, text):
        return {
            "resolution": "associe",
            "parametre_code": "categorie_surfaces_cassees",
            "original": {
                "libelle": symbol,
                "nature": "information",
                "presence": "connue",
                "type_donnee": "classification",
                "valeur_texte": text,
                "methode": "NF EN 933-5",
                "norme": "NF EN 933-5",
            },
        }

    left = category("Ctc", "Ctc 20")
    right = category("Cc", "Cc 50")
    assert _context(left["original"]) != _context(right["original"])
    assert _collision_messages([left, right]) == []


def test_le_recalcul_lit_le_contexte_de_la_serie_sans_effacer_les_divergences():
    from app.services.ftp_verification import refresh_correspondences

    contenu = refresh_correspondences({
        "famille": {"famille_code": "bitumineux"},
        "resultats": [
            {"resolution": "hors_famille", "parametre_code": "psv", "original": {"libelle": "PSV", "nature": "information", "valeur": 0}},
            {"resolution": "inconnu", "parametre_code": "", "original": {"libelle": "Protection de stock", "nature": "information", "valeur_texte": "non protégé"}},
            {"resolution": "connu", "parametre_code": "teneur_liant", "original": {"libelle": "TL moy", "nature": "mesure", "valeur": 4.69}},
            {"resolution": "connu", "parametre_code": "teneur_liant", "original": {"libelle": "TL min", "nature": "mesure", "valeur": 4.26}},
        ],
        "series": [
            {"original": {"famille_serie": "granulometrie", "libelle": "Détails des mesures - granulométrie"}, "points": [
                {"resolution": "attente", "original": {"libelle": "Passant", "nature": "mesure", "coordonnees": {"tamis": "10", "tonnage": "1000"}}},
                {"resolution": "attente", "original": {"libelle": "Catégorie", "nature": "information", "valeur_texte": "G1"}},
                {"resolution": "attente", "original": {"libelle": "Nb de résultats", "nature": "information", "valeur": 12}},
            ]},
            {"original": {"famille_serie": "autre", "libelle": "Détails des mesures - autres caractéristiques"}, "points": [
                {"resolution": "attente", "original": {"libelle": "% Liant", "nature": "mesure", "coordonnees": {"caracteristique": "% Liant"}}},
                {"resolution": "attente", "original": {"libelle": "Moyenne", "nature": "mesure", "coordonnees": {"caracteristique": "Péné", "statistique": "Moyenne"}}},
                {"resolution": "attente", "original": {"libelle": "TBA", "nature": "mesure"}},
                {"resolution": "attente", "original": {"libelle": "MVRe", "nature": "mesure"}},
            ]},
        ],
        "avertissements": ["Paramètre non catalogué : Protection de stock."],
        "contradictions": [{"sujet": f"divergence {index}"} for index in range(7)],
    })
    granulometry = contenu["series"][0]["points"]
    assert granulometry[0]["parametre_code"] == "granulometrie"
    assert granulometry[0]["resolution"] == "reconnue"
    assert granulometry[1]["resolution"] == "documentaire"
    assert granulometry[1]["parametre_code"] == ""
    assert granulometry[2]["parametre_code"] == ""
    others = contenu["series"][1]["points"]
    assert [point["parametre_code"] for point in others] == [
        "teneur_liant", "penetrabilite", "temperature_ramollissement", "masse_volumique_reelle_enrobe",
    ]
    assert contenu["resultats"][0]["resolution"] == "documentaire"
    assert contenu["resultats"][0]["parametre_code"] == ""
    assert contenu["resultats"][1]["resolution"] == "documentaire"
    assert contenu["resultats"][2]["resolution"] == "connu"
    assert len(contenu["contradictions"]) == 7
