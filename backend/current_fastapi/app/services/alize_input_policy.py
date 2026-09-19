"""Politique d'entrée du module dimensionnement.

Le moteur calcule avec des données explicites. Il ne fabrique pas les
données dont il a besoin.

Hiérarchie (la première valeur non vide gagne) :
1. saisie utilisateur (couche / champ)
2. snapshot FTP / fiche sélectionnée (params.materiaux)
3. snapshot catalogue / DB déjà recopié dans le calcul
4. règle normative versionnée (hors de ce module)
5. sinon : None / NON RENSEIGNÉ / NON CALCULABLE

Le solveur ne lit jamais une FTP, un catalogue ou une DB en silence.
"""

from __future__ import annotations

from typing import Any

from app.services.traced_value import SOURCE_TYPES, traced_num


FATIGUE_INPUT_FIELDS = ("eps6", "b", "kc", "sn", "e10", "e_theta")
FIELD_UNITS = {
    "e": "MPa",
    "module": "MPa",
    "e10": "MPa",
    "e_theta": "MPa",
    "eps6": "µdéf",
    "b": "1",
    "kc": "1",
    "sn": "1",
    "nu": "1",
    "poisson": "1",
    "cam": "1",
    "risque": "%",
    "temperature": "°C",
    "ev2": "MPa",
}

NON_CALCULABLE = "NON CALCULABLE"
NON_RENSEIGNE = "NON RENSEIGNÉ"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def explicit_number(payload: Any) -> float | None:
    """Lit un nombre saisi. Ne déduit rien. None si absent."""
    return traced_num(payload)


def field_source(container: dict[str, Any] | None, field: str) -> dict[str, Any]:
    container = container or {}
    meta = _as_dict(container.get("meta"))
    sources = _as_dict(container.get("_sources"))
    raw = sources.get(field) or meta.get(field) or {}
    if isinstance(raw, dict):
        return {
            "source_type": raw.get("source_type") or raw.get("status") or "",
            "source_reference": raw.get("source_reference") or raw.get("source") or "",
            "source_version": raw.get("source_version") or "",
            "status": raw.get("status") or raw.get("source_type") or "",
        }
    return {"source_type": "", "source_reference": "", "source_version": "", "status": ""}


def resolve_explicit_field(
    field: str,
    *,
    layer: dict | None = None,
    snapshot: dict | None = None,
) -> dict[str, Any]:
    """Résout un input selon la hiérarchie 1 puis 2/3 (snapshot déjà recopié)."""
    layer = layer or {}
    snapshot = snapshot or {}
    if layer.get(field) not in (None, ""):
        src = field_source(layer, field)
        return {
            "value": explicit_number(layer.get(field)),
            "unit": FIELD_UNITS.get(field, ""),
            "source_type": src.get("source_type") or "user_input",
            "source_reference": src.get("source_reference") or "",
            "source_version": src.get("source_version") or "",
            "status": src.get("status") or "user_input",
            "chosen_via": "layer",
        }
    if snapshot.get(field) not in (None, ""):
        src = field_source(snapshot, field)
        kind = src.get("source_type") or "catalog"
        if kind not in SOURCE_TYPES:
            kind = kind if kind else "catalog"
        return {
            "value": explicit_number(snapshot.get(field)),
            "unit": FIELD_UNITS.get(field, ""),
            "source_type": src.get("source_type") or "catalog",
            "source_reference": src.get("source_reference") or "",
            "source_version": src.get("source_version") or "",
            "status": src.get("status") or src.get("source_type") or "to_confirm",
            "chosen_via": "snapshot",
        }
    return {
        "value": None,
        "unit": FIELD_UNITS.get(field, ""),
        "source_type": "",
        "source_reference": "",
        "source_version": "",
        "status": "missing",
        "chosen_via": None,
    }


def material_snapshot(params: dict | None, *keys: str) -> dict[str, Any]:
    materiaux = _as_dict((params or {}).get("materiaux"))
    for key in keys:
        if not key:
            continue
        found = materiaux.get(key)
        if isinstance(found, dict):
            return found
    return {}


def missing_required(values: dict[str, Any], fields: tuple[str, ...]) -> list[str]:
    return [name for name in fields if values.get(name) is None]


def non_calculable_message(subject: str, missing: list[str]) -> str:
    joined = ", ".join(missing) if missing else "entrée manquante"
    return (
        f"VERIFICATION {subject} {NON_CALCULABLE} — {joined} "
        f"({NON_RENSEIGNE}). Pas de valeur inventée, pas de repli silencieux."
    )


def build_input_snapshot(
    *,
    layers: list[dict] | None = None,
    params: dict | None = None,
    traffic: dict | None = None,
    platform: dict | None = None,
    gel: dict | None = None,
    gel_snapshot: dict | None = None,
) -> dict[str, Any]:
    """Instantané des inputs effectifs du calcul — reproductibilité si la FTP change plus tard."""
    params = params or {}
    traffic = traffic or {}
    platform = platform or {}
    pf = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    layer_rows = []
    for layer in layers or []:
        snap = material_snapshot(params, layer.get("materiau"), layer.get("material_id"))
        row = {
            "ordre": layer.get("ordre"),
            "materiau": layer.get("materiau"),
            "material_id": layer.get("material_id"),
            "e": explicit_number(layer.get("module")),
            "poisson": explicit_number(layer.get("poisson")),
            "epaisseur": explicit_number(layer.get("epaisseur")),
            "temperature": explicit_number(layer.get("temperature_calcul") if layer.get("temperature_calcul") not in (None, "") else params.get("temperature")),
        }
        for field in FATIGUE_INPUT_FIELDS:
            resolved = resolve_explicit_field(field, layer=layer, snapshot=snap)
            row[field] = resolved["value"]
            row[f"{field}_source"] = {
                "source_type": resolved["source_type"],
                "source_reference": resolved["source_reference"],
                "status": resolved["status"],
            }
        layer_rows.append(row)
    return {
        "layers": layer_rows,
        "traffic": {
            "cam": explicit_number(traffic.get("cam") if traffic.get("cam") not in (None, "") else params.get("cam")),
            "risque": explicit_number(traffic.get("risque") if traffic.get("risque") not in (None, "") else params.get("risque")),
            "mja_pl": explicit_number(traffic.get("mja_pl")),
            "duree_ans": explicit_number(traffic.get("duree_ans")),
        },
        "platform": {
            "classe_plateforme": pf.get("classe_plateforme") or platform.get("classe_plateforme"),
            "module_plateforme_calcul": explicit_number(
                pf.get("module_plateforme_calcul")
                if pf.get("module_plateforme_calcul") not in (None, "")
                else platform.get("module_plateforme_calcul")
            ),
        },
        "gel": gel_snapshot if gel_snapshot is not None else (gel or {}),
        "policy": "explicit_inputs_only",
        "note": "Snapshot figé dans le calcul. Une FTP ultérieure ne le modifie pas.",
    }
