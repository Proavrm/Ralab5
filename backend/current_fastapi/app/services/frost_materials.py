"""Bibliothèque thermique du moteur gel 1D.

Les conductivités, masses volumiques et teneurs en eau viennent du
catalogue de qualification (cas Alizé disponibles). Elles ne sont pas
écrites dans le solveur.

Les chaleurs massiques sont les constantes physiques usuelles du squelette
minéral, de l'eau et de la glace (0,2 / 1 / 0,5 kcal/kg/°C). Ce ne sont
pas des coefficients ajustés sur un IA de référence.
"""

from __future__ import annotations

from typing import Any

LIBRARY_VERSION = "ralab-frost-materiaux-2026-09-26"

# 1 kcal = 4184 J. Valeurs historiques du calcul de gel, pas un calage.
C_SKELETON_J_PER_KG_K = 0.2 * 4184.0
C_WATER_J_PER_KG_K = 4184.0
C_ICE_J_PER_KG_K = 0.5 * 4184.0
LATENT_HEAT_J_PER_KG = 334_000.0

# Tableau H.1, NF P 98-086:2019. Réservé au chemin normatif.
# Le chemin historique continue d'utiliser les constantes en kcal ci-dessus.
H1_C_SKELETON_J_PER_KG_K = 836.0
H1_C_WATER_J_PER_KG_K = 4180.0
H1_C_ICE_J_PER_KG_K = 2090.0
H1_LATENT_J_PER_KG = 334_000.0
H1_SOURCE = "NF P 98-086:2019 tableau H.1"

_LIBRARY: dict[str, dict[str, float]] = {
    "BB": {"rho": 2350.0, "w_pct": 1.0, "lambda_ng": 2.00, "lambda_g": 2.10},
    "GB": {"rho": 2350.0, "w_pct": 1.0, "lambda_ng": 1.90, "lambda_g": 1.90},
    "GNT": {"rho": 2200.0, "w_pct": 4.0, "lambda_ng": 1.80, "lambda_g": 2.00},
    "GC": {"rho": 2250.0, "w_pct": 3.0, "lambda_ng": 1.80, "lambda_g": 1.90},
    "SOL_A": {"rho": 1300.0, "w_pct": 32.0, "lambda_ng": 1.10, "lambda_g": 1.80},
}

_FAMILY = (
    ("BBSG", "BB"),
    ("BBME", "BB"),
    ("BBTM", "BB"),
    ("GB", "GB"),
    ("GNT", "GNT"),
    ("GC", "GC"),
    ("SOL", "SOL_A"),
    ("BB", "BB"),
)


def material_family(code: str) -> str | None:
    token = str(code or "").strip().upper().replace(" ", "").replace("-", "")
    if token in _LIBRARY:
        return token
    for prefix, family in _FAMILY:
        if token.startswith(prefix):
            return family
    return None


def library_properties(code: str) -> dict[str, float]:
    family = material_family(code)
    if family is None or family not in _LIBRARY:
        raise ValueError(f"Matériau thermique absent de la bibliothèque : {code}")
    return dict(_LIBRARY[family])


def resolve_layer(layer: dict[str, Any]) -> dict[str, Any]:
    """Complète une couche par la bibliothèque. N'invente aucun champ manquant."""
    out = dict(layer)
    code = str(layer.get("materiau") or layer.get("code") or "")
    needed = ("epaisseur_m", "rho", "w_pct", "lambda_ng", "lambda_g")
    if any(out.get(key) in (None, "") for key in needed):
        if not code:
            missing = [key for key in needed if out.get(key) in (None, "")]
            raise ValueError(f"Paramètre thermique obligatoire manquant : {', '.join(missing)}")
        props = library_properties(code)
        for key, value in props.items():
            if out.get(key) in (None, ""):
                out[key] = value
    missing = [key for key in needed if out.get(key) in (None, "")]
    if missing:
        raise ValueError(
            f"Paramètre thermique obligatoire manquant ({code or 'couche'}) : {', '.join(missing)}"
        )
    thickness = float(out["epaisseur_m"])
    if thickness <= 0:
        raise ValueError(f"Épaisseur thermique invalide : {thickness} m")
    out["epaisseur_m"] = thickness
    out["rho"] = float(out["rho"])
    out["w_pct"] = float(out["w_pct"])
    out["lambda_ng"] = float(out["lambda_ng"])
    out["lambda_g"] = float(out["lambda_g"])
    if out["w_pct"] < 0 or out["lambda_ng"] <= 0 or out["lambda_g"] <= 0 or out["rho"] <= 0:
        raise ValueError(f"Propriété thermique non physique pour {code or 'couche'}")
    out["library_version"] = LIBRARY_VERSION
    out["family"] = material_family(code) or "saisie"
    return out


def volumetric_capacities(layer: dict[str, Any]) -> dict[str, float]:
    rho = float(layer["rho"])
    water = float(layer["w_pct"]) / 100.0
    c_ng = rho * C_SKELETON_J_PER_KG_K + rho * water * C_WATER_J_PER_KG_K
    c_g = rho * C_SKELETON_J_PER_KG_K + rho * water * C_ICE_J_PER_KG_K
    latent = rho * water * LATENT_HEAT_J_PER_KG
    return {"c_ng": c_ng, "c_g": c_g, "latent": latent}


# Tableau D.16. Le catalogue historique n'est pas élargi : EME n'entre que ici.
D16_SOURCE = "NF P 98-086:2019 tableau D.16"
NORMATIVE_D16: dict[str, dict[str, float]] = {
    "BB": {"rho": 2350.0, "w_pct": 1.0, "lambda_ng": 2.0, "lambda_g": 2.1},
    "GB": {"rho": 2350.0, "w_pct": 1.0, "lambda_ng": 1.9, "lambda_g": 1.9},
    "EME": {"rho": 2390.0, "w_pct": 1.0, "lambda_ng": 2.35, "lambda_g": 2.4},
    "GNT": {"rho": 2200.0, "w_pct": 4.0, "lambda_ng": 1.8, "lambda_g": 2.0},
    "GC": {"rho": 2250.0, "w_pct": 3.0, "lambda_ng": 1.8, "lambda_g": 1.9},
    "SOL_A": {"rho": 1300.0, "w_pct": 32.0, "lambda_ng": 1.1, "lambda_g": 1.8},
}
_NORMATIVE_FAMILY = (
    ("BBME", "BB"),
    ("BBTM", "BB"),
    ("BBSG", "BB"),
    ("EME", "EME"),
    ("GB", "GB"),
    ("GNT", "GNT"),
    ("GC", "GC"),
    ("SOL", "SOL_A"),
    ("BB", "BB"),
)


def normative_family(code: str) -> str | None:
    token = str(code or "").strip().upper().replace(" ", "").replace("-", "")
    if token in NORMATIVE_D16:
        return token
    for prefix, family in _NORMATIVE_FAMILY:
        if token.startswith(prefix):
            return family
    return None


def normative_properties(code: str) -> dict[str, float]:
    """Propriétés du tableau D.16. Refuse un matériau absent, dont la grave 0/80."""
    family = normative_family(code)
    if family is None or family not in NORMATIVE_D16:
        raise ValueError(f"Matériau absent du tableau D.16 : {code or 'couche'}")
    return dict(NORMATIVE_D16[family])


def volumetric_capacities_h1(layer: dict[str, Any]) -> dict[str, float]:
    """Capacités du tableau H.1. Le chemin historique ne passe pas par ici."""
    rho = float(layer["rho"])
    water = float(layer["w_pct"]) / 100.0
    c_ng = rho * H1_C_SKELETON_J_PER_KG_K + rho * water * H1_C_WATER_J_PER_KG_K
    c_g = rho * H1_C_SKELETON_J_PER_KG_K + rho * water * H1_C_ICE_J_PER_KG_K
    latent = rho * water * H1_LATENT_J_PER_KG
    return {"c_ng": c_ng, "c_g": c_g, "latent": latent, "capacity_source": H1_SOURCE}
