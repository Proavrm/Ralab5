"""Proposition de catalogue transversal. Elle n'est pas chargée en base.

Les codes ci-dessous sont une préparation. Ils ne deviennent des paramètres
définitifs qu'après validation explicite du catalogue.
"""
from __future__ import annotations

PROPOSITION = (
    {
        "code": "bitumineux",
        "libelle": "Matériaux bitumineux",
        "parametres": (
            {"code": "penetrabilite", "libelle": "Pénétrabilité", "synonymes": ("penetration",), "unite": "1/10 mm"},
            {"code": "temperature_ramollissement", "libelle": "Température de ramollissement", "synonymes": ("bille et anneau",), "unite": "°C"},
            {"code": "teneur_liant", "libelle": "Teneur en liant", "synonymes": ("teneur en bitume",), "unite": "%"},
        ),
    },
    {
        "code": "granulats",
        "libelle": "Granulats",
        "parametres": (
            {"code": "los_angeles", "libelle": "Coefficient Los Angeles", "synonymes": ("LA",), "unite": ""},
            {"code": "micro_deval", "libelle": "Coefficient micro-Deval", "synonymes": ("MDE",), "unite": ""},
        ),
    },
    {
        "code": "liants_hydrauliques",
        "libelle": "Liants hydrauliques",
        "parametres": (
            {"code": "resistance_compression", "libelle": "Résistance en compression", "synonymes": ("Rc",), "unite": "MPa"},
        ),
    },
    {
        "code": "betons",
        "libelle": "Bétons",
        "parametres": (
            {"code": "affaissement", "libelle": "Affaissement", "synonymes": ("slump",), "unite": "mm"},
        ),
    },
    {
        "code": "sols",
        "libelle": "Sols",
        "parametres": (
            {"code": "teneur_eau", "libelle": "Teneur en eau", "synonymes": ("w",), "unite": "%"},
            {"code": "indice_portant", "libelle": "Indice portant immédiat", "synonymes": ("IPI",), "unite": ""},
        ),
    },
    {
        "code": "geosynthetiques",
        "libelle": "Géosynthétiques",
        "parametres": (
            {"code": "resistance_traction", "libelle": "Résistance à la traction", "synonymes": (), "unite": "kN/m"},
        ),
    },
    {
        "code": "materiaux_traites",
        "libelle": "Matériaux traités",
        "parametres": (
            {"code": "dosage_liant", "libelle": "Dosage en liant", "synonymes": (), "unite": "%"},
        ),
    },
    {
        "code": "metaux",
        "libelle": "Métaux",
        "parametres": (
            {"code": "limite_elasticite", "libelle": "Limite d'élasticité", "synonymes": ("Re",), "unite": "MPa"},
        ),
    },
)


def familles() -> tuple[str, ...]:
    return tuple(item["code"] for item in PROPOSITION)
