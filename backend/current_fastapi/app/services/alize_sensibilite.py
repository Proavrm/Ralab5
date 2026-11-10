"""Étude de sensibilité du module homogène équivalent Eeq (une couche, souvent mâchefer)."""

from __future__ import annotations

from typing import Any

from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_reglementaire import _num
from app.services.traced_value import traced


DEFAULT_EEQ_MPA = (60.0, 120.0, 140.0, 150.0, 180.0, 200.0)


def avis_taux(taux_pct: float) -> str:
    if taux_pct > 100.05:
        return "NON CONFORME"
    if abs(taux_pct - 100.0) <= 0.15:
        return "SEUIL"
    if taux_pct > 95.0:
        return "FAVORABLE, marge faible"
    return "FAVORABLE"


def find_machefer_index(layers: list[dict], layer_match: str | None = None) -> int | None:
    needle = str(layer_match or "machefer").strip().lower()
    for i, layer in enumerate(layers):
        blob = " ".join(
            str(layer.get(k) or "")
            for k in ("materiau", "fonction", "famille", "justification")
        ).lower()
        if needle in blob.replace("â", "a"):
            return i
        if "mâchefer" in blob:
            return i
    return None


def _with_eeq(layers: list[dict], index: int, eeq: float) -> list[dict]:
    out = [dict(l) for l in layers]
    layer = dict(out[index])
    layer["module"] = float(eeq)
    meta = dict(layer.get("meta") or {})
    meta["module"] = traced(
        float(eeq),
        "MPa",
        source_type="assumed",
        source_reference="Étude de sensibilité Eeq",
        status="to_confirm",
    )
    layer["meta"] = meta
    out[index] = layer
    return out


def find_smallest_above_threshold(
    value_of,
    *,
    limit: float,
    lo: float,
    hi: float,
    steps: int = 24,
) -> dict[str, Any]:
    """Plus petite abscisse dont la réponse, décroissante, passe sous le seuil.

    La fonction ne connaît pas le modèle mécanique. Elle ne force pas une cible.
    """
    if hi < lo or steps < 1:
        raise ValueError("Recherche de seuil invalide.")
    low = float(value_of(lo))
    high = float(value_of(hi))
    if low <= limit:
        return {"x": float(lo), "value": low, "atteint": True, "note": "La borne basse est déjà sous le seuil."}
    if high > limit:
        return {"x": None, "value": high, "atteint": False, "note": "La borne haute reste au-dessus du seuil."}
    left, right = float(lo), float(hi)
    for _ in range(steps):
        mid = 0.5 * (left + right)
        if float(value_of(mid)) > limit:
            left = mid
        else:
            right = mid
    found = float(value_of(right))
    return {
        "x": right,
        "value": found,
        "atteint": found <= limit,
        "note": "Dichotomie. L'abscisse retenue est le côté qui satisfait le seuil.",
    }


def find_eeq_min(
    *,
    layers: list[dict],
    index: int,
    platform: dict,
    params: dict,
    ez_adm: float,
    lo: float = 40.0,
    hi: float = 400.0,
    steps: int = 22,
) -> dict[str, Any]:
    """Dichotomie : plus petit Eeq tel que εz ≤ εz,adm. Pas de calage sur un chiffre cible."""
    def ez_of(eeq: float) -> float:
        mech = compute_mecanical_strains(
            layers=_with_eeq(layers, index, eeq),
            platform=platform,
            params=params,
        )
        return float(mech["epsZ_calc"])

    ez_lo = ez_of(lo)
    ez_hi = ez_of(hi)
    if ez_lo <= ez_adm:
        return {"Eeq_min_mpa": lo, "epsZ": ez_lo, "bornes": {"lo": lo, "hi": hi}, "note": "Déjà conforme à la borne basse"}
    if ez_hi > ez_adm:
        return {"Eeq_min_mpa": None, "epsZ": ez_hi, "bornes": {"lo": lo, "hi": hi}, "note": "Non atteint à la borne haute"}
    a, b = lo, hi
    ez_a, ez_b = ez_lo, ez_hi
    for _ in range(steps):
        mid = 0.5 * (a + b)
        ez_m = ez_of(mid)
        if ez_m > ez_adm:
            a, ez_a = mid, ez_m
        else:
            b, ez_b = mid, ez_m
    eeq = 0.5 * (a + b)
    ez = ez_of(eeq)
    return {
        "Eeq_min_mpa": round(eeq, 2),
        "epsZ": ez,
        "bornes": {"lo": a, "hi": b, "ez_lo": ez_a, "ez_hi": ez_b},
        "note": "Dichotomie sur le moteur multicouche RaLab (εz = εz,adm)",
    }


def run_sensibilite_payload(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
    ez_adm: float | None = None,
    eeq_values: list[float] | None = None,
    eeq_retenu: float | None = None,
    layer_match: str | None = None,
) -> dict[str, Any]:
    params = params or {}
    platform = platform or {}
    cfg = dict(params.get("sensibilite") or {})
    idx = find_machefer_index(layers, layer_match or cfg.get("layer_match"))
    if idx is None:
        return {"ok": False, "warnings": ["Aucune couche mâchefer / cible Eeq identifiée."], "sensibilite": {}}

    values = eeq_values or cfg.get("eeq_values_mpa") or list(DEFAULT_EEQ_MPA)
    values = [float(v) for v in values]
    retenu = _num(eeq_retenu if eeq_retenu is not None else cfg.get("eeq_retenu_mpa"))
    if retenu is None:
        retenu = _num(layers[idx].get("module"))
    if retenu is not None and retenu not in values:
        values = sorted(set(values + [float(retenu)]))

    if ez_adm is None or float(ez_adm) <= 0:
        return {"ok": False, "warnings": ["εz admissible manquant pour la sensibilité."], "sensibilite": {}}

    rows = []
    for eeq in values:
        mech = compute_mecanical_strains(
            layers=_with_eeq(layers, idx, eeq),
            platform=platform,
            params=params,
        )
        ez = float(mech["epsZ_calc"])
        taux = 100.0 * ez / float(ez_adm)
        rows.append(
            {
                "Eeq_mpa": eeq,
                "epsZ_udef": ez,
                "taux_pct": round(taux, 2),
                "marge_pct": round(100.0 - taux, 2),
                "marge_udef": round(float(ez_adm) - ez, 2),
                "avis": avis_taux(taux),
            }
        )

    seuil = find_eeq_min(
        layers=layers,
        index=idx,
        platform=platform,
        params=params,
        ez_adm=float(ez_adm),
    )
    return {
        "ok": True,
        "warnings": [
            "Eeq est un module homogène équivalent, pas un EV2. Calage inverse non implémenté.",
        ],
        "sensibilite": {
            "couche": layers[idx].get("materiau"),
            "index": idx,
            "epsZ_adm_udef": float(ez_adm),
            "eeq_retenu_mpa": retenu,
            "eeq_retenu_status": "to_confirm",
            "eeq_min": seuil,
            "rows": rows,
            "axes": {"x": "Eeq mâchefer [MPa]", "y": "εz arase [µdéf]"},
        },
    }
