"""Cohérence dimensionnement : domaine, signature d'entrées, statut de résultat.

Ne contient aucune loi mécanique. Ne fusionne jamais les couches.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

ENGINE_VERSION = "ralab_complet_v1"

DIMENSIONING_DOMAINS = (
    "road_flexible",
    "road_semirigid",
    "airport_flexible",
    "airport_rigid",
    "rigid",
    "unsupported",
)

LAUNCHABLE_DOMAINS = frozenset({"road_flexible"})

DOMAIN_UNAVAILABLE_MESSAGE = "MOTEUR NON DISPONIBLE POUR CE DOMAINE"

RESULT_STATUSES = ("current", "stale", "legacy", "invalid")

# Calculs exclus des benchmarks de qualification (payload incohérent avec le nom).
QUALIFICATION_EXCLUDED_CALCULATION_IDS = frozenset({23})

_RIGID_MARKERS = ("BC6", "BC3", "BC5", "DALLES", "BETONDECHAUSSEE", "BÉTONDECHAUSSÉE", "BETON MAIGRE")
_AERO_KEYS = (
    "aeronefs",
    "aéronefs",
    "aircraft",
    "mouvements_journaliers",
    "taxilane",
)
_AERO_TYPES = {
    "aeronautique",
    "aéronautique",
    "airport",
    "airport_flexible",
    "airport_rigid",
    "aero",
}


def _norm(value: Any) -> str:
    return str(value or "").strip().upper().replace(" ", "").replace("É", "E").replace("È", "E")


def _num(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def guard_no_layer_fusion(layers: list[dict] | None) -> list[dict]:
    """Identité : les couches restent telles que définies. Aucune fusion 9+10 / 12+12 / 10+28."""
    return [dict(layer) for layer in (layers or [])]


def _layer_blob(layer: dict) -> str:
    return " ".join(
        str(layer.get(k) or "")
        for k in ("materiau", "fonction", "famille", "formulation")
    ).upper()


def _has_gtlh(layers: list[dict]) -> bool:
    return any("GTLH" in _layer_blob(layer) for layer in layers)


def _has_rigid_layer(layers: list[dict]) -> bool:
    for layer in layers:
        blob = _norm(_layer_blob(layer))
        if any(_norm(marker) in blob for marker in _RIGID_MARKERS):
            return True
        code = _norm(layer.get("materiau"))
        if code.startswith("BC") and len(code) <= 4:
            return True
    return False


def _traffic_looks_aero(traffic: dict, params: dict) -> bool:
    for src in (traffic, params):
        type_raw = str(
            src.get("dimensioning_domain")
            or src.get("traffic_type")
            or src.get("type_trafic")
            or src.get("trafic_type")
            or ""
        ).strip().lower()
        if type_raw in _AERO_TYPES:
            return True
        if any(src.get(k) not in (None, "", [], {}) for k in _AERO_KEYS):
            return True
    return False


def resolve_dimensioning_domain(
    *,
    traffic: dict | None = None,
    params: dict | None = None,
    layers: list[dict] | None = None,
) -> dict[str, Any]:
    traffic = dict(traffic or {})
    params = dict(params or {})
    layers = list(layers or [])
    warnings: list[str] = []

    explicit = str(
        traffic.get("dimensioning_domain")
        or params.get("dimensioning_domain")
        or ""
    ).strip().lower() or None
    if explicit and explicit not in DIMENSIONING_DOMAINS:
        warnings.append(
            f"dimensioning_domain « {explicit} » non reconnu. "
            "Valeurs : " + ", ".join(DIMENSIONING_DOMAINS) + "."
        )
        explicit = None

    inferred = "road_flexible"
    if _traffic_looks_aero(traffic, params):
        inferred = "airport_rigid" if _has_rigid_layer(layers) else "airport_flexible"
    elif _has_rigid_layer(layers):
        inferred = "rigid"
    elif _has_gtlh(layers):
        inferred = "road_semirigid"

    domain = explicit or inferred
    if _has_gtlh(layers) and domain == "road_flexible" and not explicit:
        domain = "road_semirigid"
        inferred = "road_semirigid"

    return {
        "dimensioning_domain": domain,
        "dimensioning_domain_source": "explicit" if explicit else "inferred",
        "dimensioning_domain_inferred": inferred,
        "warnings": warnings,
        "launchable": domain in LAUNCHABLE_DOMAINS,
    }


def domain_blocks_mechanical(info: dict[str, Any]) -> str | None:
    domain = info.get("dimensioning_domain")
    if domain in LAUNCHABLE_DOMAINS:
        return None
    return (
        f"{DOMAIN_UNAVAILABLE_MESSAGE} : {domain}. "
        "Le moteur routier souple (PyMastic / jumelage FR) n'est pas lancé. "
        "Le blocage vient du domaine de dimensionnement, pas d'une saisie CAM/module."
    )


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def calculation_input_signature(
    *,
    traffic: dict | None = None,
    platform: dict | None = None,
    params: dict | None = None,
    layers: list[dict] | None = None,
) -> str:
    """Empreinte des entrées significatives. Indépendante du solveur."""
    traffic = traffic or {}
    platform = platform or {}
    params = params or {}
    pf = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    arase = platform.get("arase") if isinstance(platform.get("arase"), dict) else {}
    materiaux = params.get("materiaux") if isinstance(params.get("materiaux"), dict) else {}
    payload = {
        "layers": [
            {
                "ordre": layer.get("ordre"),
                "epaisseur": _num(layer.get("epaisseur")),
                "unite": layer.get("unite") or "cm",
                "module": _num(layer.get("module")),
                "e10": _num(layer.get("e10")),
                "e_theta": _num(layer.get("e_theta")),
                "eps6": _num(layer.get("eps6")),
                "poisson": _num(layer.get("poisson")),
                "materiau": layer.get("materiau"),
                "fonction": layer.get("fonction"),
                "fonction_structurale": layer.get("fonction_structurale"),
                "interface_inf": layer.get("interface_inf"),
                "famille": layer.get("famille"),
            }
            for layer in sorted(
                (layers or []),
                key=lambda item: int(item.get("ordre") or 0) or 0,
            )
        ],
        "platform": {
            "classe_plateforme": pf.get("classe_plateforme") or platform.get("classe_plateforme"),
            "module_plateforme_calcul": _num(
                pf.get("module_plateforme_calcul")
                if pf.get("module_plateforme_calcul") not in (None, "")
                else platform.get("module_plateforme_calcul")
            ),
            "arase_E": _num(arase.get("E") if arase.get("E") not in (None, "") else arase.get("module")),
            "poisson": _num(platform.get("poisson")),
        },
        "traffic": {
            "mja_pl": _num(traffic.get("mja_pl")),
            "cam": _num(traffic.get("cam")),
            "duree_ans": _num(traffic.get("duree_ans")),
            "risque": _num(traffic.get("risque")),
            "ne_retenu": _num(traffic.get("ne_retenu")),
            "croissance_pct": _num(traffic.get("croissance_pct")),
            "dimensioning_domain": traffic.get("dimensioning_domain"),
        },
        "params": {
            "charge_type": params.get("charge_type"),
            "charge_pression": _num(params.get("charge_pression")),
            "charge_poids_roue": _num(params.get("charge_poids_roue")),
            "charge_entraxe": _num(params.get("charge_entraxe")),
            "materiaux": materiaux,
            "dimensioning_domain": params.get("dimensioning_domain"),
            "scenario_interface": params.get("scenario_interface"),
        },
    }
    digest = hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()
    return digest


def stamp_current_results(
    results: dict | None,
    *,
    signature: str,
    engine_version: str = ENGINE_VERSION,
) -> dict[str, Any]:
    out = dict(results or {})
    out["calculation_input_signature"] = signature
    out["calculated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out["engine_version"] = engine_version
    out["result_status"] = "current"
    return out


def _has_stored_mechanical_results(results: dict | None) -> bool:
    results = results or {}
    return any(
        results.get(key) not in (None, "")
        for key in ("epsT_calc", "epsZ_calc", "epsT_adm", "epsZ_adm")
    )


def reconcile_result_status(
    results: dict | None,
    *,
    current_signature: str,
) -> dict[str, Any]:
    out = dict(results or {})
    if not _has_stored_mechanical_results(out):
        if out.get("result_status") not in RESULT_STATUSES:
            out["result_status"] = out.get("result_status") or None
        return out
    stored = out.get("calculation_input_signature")
    if not stored:
        out["result_status"] = "legacy"
        return out
    if stored != current_signature:
        out["result_status"] = "stale"
        return out
    out["result_status"] = "current"
    return out


def is_qualification_excluded(calculation_id: int | None) -> bool:
    try:
        return int(calculation_id) in QUALIFICATION_EXCLUDED_CALCULATION_IDS
    except (TypeError, ValueError):
        return False
