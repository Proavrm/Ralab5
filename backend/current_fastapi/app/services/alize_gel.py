"""
Vérification gel/dégel — NF P98-086 §6.

Qng = An × hn² / (hn + 0,10)     [unité : (°C.j)^0.5]
QPF = Qng + Qg + Qm
It  = QPF²                        [unité : °C.j]

IA simplifiée, équation H.9, annexe H.3 :
  aG, bG = moyennes pondérées des couches de chaussée, tableau H.2
  IS = [(1 + aG·h) · QPF + bG·h]²
  IA = IS / 0,7 + 10

L'expression historique IS = (1 + a·h)·It + b·h reste disponible
sous la version « equations_11_12 ». Elle n'est pas l'équation H.9.
La couche de forme entre dans Qng, pas dans h.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.services.alize_reglementaire import _num
from app.services.alize_material_catalog import NF_P98_086_2019_DOC_DEBT
from app.services.traced_value import traced, traced_num

GEL_INPUT_KEYS = (
    "ir",
    "an",
    "hn_m",
    "qg",
    "qm",
    "ia_etude",
    "thermal_layers",
    "sol_a_assumed",
    "assimilate_sol_a",
    "methode_conformite_retenue",
    "methode_conformite_justification",
    "source_type",
    "source_reference",
    "source_version",
    "support_sensibilite",
    "planche",
)

GEL_RESULT_KEYS = frozenset({
    "Qng",
    "Qg",
    "Qm",
    "QPF",
    "qpf_level",
    "thermal_above_level",
    "epsZ_level",
    "simplifie",
    "IA_simplifiee",
    "IA_calculee",
    "IA_alize",
    "alize_1d",
    "IR",
    "verdict_externe",
    "verdict_simplifie_ralab",
    "ecart_methode",
    "conforme",
    "conformite_methode",
    "conclusion",
    "hn_hint",
    "ok",
    "missing",
    "result_status",
    "input_signature",
    "calculation_input_signature",
    "detail",
    "thermal_layers_used",
    "comparaison_climatique",
})

GEL_FIELD_UNITS = {
    "ir": "°C.j",
    "an": "(°C.j)^0.5 / m",
    "hn_m": "m",
    "qg": "(°C.j)^0.5",
    "qm": "(°C.j)^0.5",
    "ia_etude": "°C.j",
}

GEL_REFERENCE_FIELDS = (
    "ir",
    "an",
    "hn_m",
    "qg",
    "qm",
    "ia_etude",
    "thermal_layers",
    "sol_a_assumed",
    "methode_conformite_retenue",
)

GEL_REFERENCE_SOURCE_TYPES = (
    "document_reference",
    "project_reference",
    "document",
    "external_calculation",
)

THERMAL_MODE_STRUCTURE = "structure_snapshot"
THERMAL_MODE_USER = "user_input"
G10_RULESET_VERSION = "NF_P98-086_Tableau_G.10"
# Règle déjà codée. Coefficients inchangés. Édition 2019 : status = to_verify.
G10_RULESET_STATUS = "to_verify"
H2_RULESET_VERSION = "NF_P98-086_2019_Tableau_H.2"
H9_METHOD_VERSION = "NF_P98-086_2019_equation_H.9"
G10_METHOD_VERSION = "NF_P98-086_equations_11_12"
H2_RULESET_STATUS = "confirme_page_95"
G9_SOURCE_TYPE = "catalog"
G9_STATUS = "to_confirm"


# Ancien tableau G.10. Sert uniquement à rejouer la méthode historique.
COEFF_AB_G10 = {
    "BB": (0.8, 6.0),
    "GB": (0.8, 6.0),
    "EME": (0.8, 6.0),
    "BBME": (0.8, 6.0),
    "BBSG": (0.8, 6.0),
    "BC": (0.8, 10.0),
    "GC": (0.8, 10.0),
    "GL": (0.8, 10.0),
    "GNT": (0.8, 10.0),
    "GCV": (1.2, 13.0),
    "LTCC": (1.2, 14.0),
    "SL": (1.2, 15.0),
    "SC": (1.2, 15.0),
}

# NF P 98-086:2019, tableau H.2. aG en m^-1, bG en (°C.j)^0,5/m.
# BBSG et BBME suivent la ligne BB. LTCC suit les sols fins traités.
COEFF_AB_H2 = {
    "BB": (0.8, 6.0),
    "GB": (0.8, 6.0),
    "EME": (0.8, 6.0),
    "BBME": (0.8, 6.0),
    "BBSG": (0.8, 6.0),
    "BC": (0.8, 10.0),
    "GC": (0.8, 10.0),
    "GL": (0.8, 10.0),
    "GNT": (0.8, 10.0),
    "GCV": (0.8, 10.0),
    "SOL_SABLEUX_GRAVELEUX_TRAITE": (0.8, 10.0),
    "SOL_FIN_TRAITE": (1.2, 14.0),
    "LTCC": (1.2, 14.0),
    "SL": (1.2, 15.0),
    "SC": (1.2, 15.0),
}
_COEFF_KEY_ORDER = (
    "SOL_SABLEUX_GRAVELEUX_TRAITE",
    "SOL_FIN_TRAITE",
    "BBME",
    "BBSG",
    "EME",
    "GNT",
    "GCV",
    "LTCC",
    "GB",
    "GC",
    "GL",
    "BC",
    "BB",
    "SL",
    "SC",
)
# Dictionnaire actif des nouveaux calculs. Le rejeu historique lit COEFF_AB_G10.
COEFF_AB = COEFF_AB_H2

HN_OFFSET_M = 0.10  # m — terme normatif (hn + 0,10), pas une constante « métier » cachée

# NF P98-086 Tableau G.9 — catalogue, pas une qualification 2019.
# source_type = catalog, status = to_confirm. Aucune valeur modifiée.
G9_DOC_DEBT = NF_P98_086_2019_DOC_DEBT
G9_THERMAL = {
    "BB": {"rho_d": 2350.0, "w_pct": 1.0, "lambda_u": 2.0, "lambda_f": 2.1, "coeff_ab": "BB"},
    "GB": {"rho_d": 2350.0, "w_pct": 1.0, "lambda_u": 1.9, "lambda_f": 1.9, "coeff_ab": "GB"},
    "EME": {"rho_d": 2390.0, "w_pct": 1.0, "lambda_u": 2.35, "lambda_f": 2.4, "coeff_ab": "EME"},
    "GNT": {"rho_d": 2200.0, "w_pct": 4.0, "lambda_u": 1.8, "lambda_f": 2.0, "coeff_ab": "GNT"},
    "SOL_A": {"rho_d": 1300.0, "w_pct": 32.0, "lambda_u": 1.1, "lambda_f": 1.8, "coeff_ab": "SOL_A"},
}


def _g9_family(materiau: str) -> str | None:
    code = str(materiau or "").strip().upper().replace(" ", "")
    # Préfixe uniquement : « EME » ⊂ « BBME » ne doit pas gagner.
    for key in ("BBME", "BBSG", "EME", "GNT", "GB", "BB"):
        if code.startswith(key):
            return "BB" if key in {"BBME", "BBSG", "BB"} else key
    return None


def _fold_token(value: Any) -> str:
    return (
        str(value or "")
        .strip()
        .lower()
        .replace("â", "a")
        .replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
        .replace(" ", "_")
        .replace("-", "_")
        .replace("/", "_")
    )


def _layer_field(layer: dict | None, *names: str) -> Any:
    layer = layer or {}
    meta = layer.get("meta") if isinstance(layer.get("meta"), dict) else {}
    for name in names:
        if layer.get(name) not in (None, ""):
            return layer.get(name)
        if meta.get(name) not in (None, ""):
            return meta.get(name)
    return ""


def is_thermal_excluded_layer(layer: dict | None) -> bool:
    """Exclusion thermique : champs structurés d'abord, texte « mâchefer » en fallback."""
    layer = layer or {}
    family = _fold_token(_layer_field(layer, "material_family", "famille"))
    if family in {"machefer"} or family.startswith("machefer"):
        return True
    if "plateforme" in family or "arase" in family or family in {"pf"}:
        return True

    role = _fold_token(_layer_field(layer, "role", "fonction"))
    if role in {"plateforme", "arase"}:
        return True

    niveau = _fold_token(_layer_field(layer, "niveau"))
    if niveau in {
        "qpf",
        "plateforme",
        "tete_plateforme",
        "sous_qpf",
        "below_qpf",
        "sommet_machefer",
    }:
        return True

    code = str(layer.get("materiau") or "").strip().upper()
    if code.startswith("PF"):
        return True

    blob = " ".join(
        str(_layer_field(layer, key) or "")
        for key in ("materiau", "fonction", "famille", "material_family")
    ).lower().replace("â", "a")
    return "machefer" in blob


D16_CONVENTIONAL = "NF P 98-086:2019 tableau D.16 — valeur conventionnelle"


def infer_thermal_layers(
    layers: list[dict] | None,
    *,
    include_sol_a: bool = False,
    catalogue: str = "g9",
) -> list[dict]:
    """
    Couches thermiques au-dessus de la plateforme (Qng).
    Le rejeu historique cite le tableau G.9. Le chemin 2019 cite le tableau D.16.
    Ces valeurs sont conventionnelles : ce ne sont pas des mesures de chantier.
    Sol A n'est ajouté que sur assimilation explicite.
    """
    out: list[dict] = []
    for layer in layers or []:
        if is_thermal_excluded_layer(layer):
            continue
        code = str(layer.get("materiau") or "")
        fam = str(_layer_field(layer, "material_family", "famille") or "").lower()
        ep_cm = _num(layer.get("epaisseur"))
        if not ep_cm or ep_cm <= 0:
            continue
        edition_2019 = catalogue == "d16"
        property_source = D16_CONVENTIONAL if edition_2019 else "NF P98-086 Tableau G.9"
        property_type = "normatif" if edition_2019 else G9_SOURCE_TYPE
        property_status = "conventionnel" if edition_2019 else G9_STATUS
        g9_key = _g9_family(code)
        link = {
            "layer_id": layer.get("id") if layer.get("id") not in (None, "") else layer.get("ordre"),
            "material": code or layer.get("fonction") or "Couche",
            "material_family": _layer_field(layer, "material_family", "famille") or fam,
            "source_type": THERMAL_MODE_STRUCTURE,
            "source_reference": "alize_layers",
            "inferred_from_structure": True,
        }
        if not g9_key:
            out.append(
                {
                    **link,
                    "materiau": link["material"],
                    "epaisseur_m": traced(
                        ep_cm / 100.0,
                        "m",
                        source_type=THERMAL_MODE_STRUCTURE,
                        source_reference="alize_layers",
                    ),
                    "inferred": True,
                    "g9_unknown": True,
                }
            )
            continue
        props = G9_THERMAL[g9_key]
        out.append(
            {
                **link,
                "materiau": link["material"],
                "epaisseur_m": traced(
                    ep_cm / 100.0,
                    "m",
                    source_type=THERMAL_MODE_STRUCTURE,
                    source_reference="alize_layers",
                ),
                "rho_d": traced(props["rho_d"], "kg/m³", source_type=property_type, status=property_status, source_reference=property_source),
                "w_pct": traced(props["w_pct"], "%", source_type=property_type, status=property_status, source_reference=property_source),
                "lambda_u": traced(props["lambda_u"], "W/(m·K)", source_type=property_type, status=property_status, source_reference=property_source),
                "lambda_f": traced(props["lambda_f"], "W/(m·K)", source_type=property_type, status=property_status, source_reference=property_source),
                "coeff_ab": props["coeff_ab"],
                "inferred": True,
            }
        )
    if include_sol_a:
        out.append(_sol_a_halfspace(assumed=True, catalogue=catalogue))
    return out


def _sol_a_halfspace(*, assumed: bool = True, catalogue: str = "g9") -> dict:
    edition_2019 = catalogue == "d16"
    source = D16_CONVENTIONAL if edition_2019 else "NF P98-086 Tableau G.9 — Sol A"
    status = "conventionnel" if edition_2019 else "to_confirm"
    source_type = "assumed" if assumed else ("normatif" if edition_2019 else G9_SOURCE_TYPE)
    return {
        "materiau": "Support thermique (demi-espace Sol A)",
        "epaisseur_m": None,
        "rho_d": traced(G9_THERMAL["SOL_A"]["rho_d"], "kg/m³", source_type=source_type, status=status, source_reference=source),
        "w_pct": traced(G9_THERMAL["SOL_A"]["w_pct"], "%", source_type=source_type, status=status, source_reference=source),
        "lambda_u": traced(G9_THERMAL["SOL_A"]["lambda_u"], "W/(m·K)", source_type=source_type, status=status, source_reference=source),
        "lambda_f": traced(G9_THERMAL["SOL_A"]["lambda_f"], "W/(m·K)", source_type=source_type, status=status, source_reference=source),
        "halfspace": True,
        "inferred": True,
        "assumed_sol_a": True,
    }


def _is_provided(payload: Any) -> bool:
    if payload is None or payload == "":
        return False
    if isinstance(payload, dict) and payload.get("value") in (None, ""):
        return False
    return True


def suggest_hn_m_from_layers(layers: list[dict] | None) -> dict[str, Any] | None:
    """Hint GUI uniquement — jamais un input, jamais utilisé pour Qng."""
    for layer in layers or []:
        blob = f"{layer.get('materiau') or ''} {layer.get('fonction') or ''}".lower()
        if "mâchefer" not in blob and "machefer" not in blob:
            continue
        ep_cm = _num(layer.get("epaisseur"))
        if not ep_cm or ep_cm <= 0:
            continue
        return {
            "value": ep_cm / 100.0,
            "unit": "m",
            "kind": "placeholder_hint",
            "label": f"suggestion : {ep_cm / 100.0:g} m",
            "source_reference": f"Épaisseur {layer.get('materiau') or 'mâchefer'} = {ep_cm:g} cm — non saisie",
        }
    return None


def thermal_layers_mode(gel: dict | None) -> str:
    mode = str((gel or {}).get("thermal_layers_mode") or "").strip().lower()
    if mode in {THERMAL_MODE_USER, "user", "manuel", "manual"}:
        return THERMAL_MODE_USER
    return THERMAL_MODE_STRUCTURE


def persistable_gel_inputs(gel: dict | None) -> dict[str, Any]:
    """gel_json = inputs + hypothèses + métadonnées. Aucun résultat calculé."""
    gel = gel or {}
    mode = thermal_layers_mode(gel)
    out: dict[str, Any] = {}
    for key, value in gel.items():
        if key in GEL_RESULT_KEYS:
            continue
        if key == "thermal_layers":
            if mode != THERMAL_MODE_USER:
                continue
            user = [layer for layer in (value or []) if layer and not layer.get("inferred")]
            if user:
                out[key] = user
            continue
        out[key] = value
    out["thermal_layers_mode"] = mode
    if mode != THERMAL_MODE_USER:
        out.pop("thermal_layers", None)
    return out


def merge_gel_json(existing: dict | None, incoming: dict | None) -> dict[str, Any]:
    """Autosave / update partiel : les clés absentes du patch sont conservées."""
    merged = persistable_gel_inputs(existing or {})
    for key, value in (incoming or {}).items():
        if key in GEL_RESULT_KEYS:
            continue
        if key == "thermal_layers":
            if thermal_layers_mode({**merged, **(incoming or {})}) != THERMAL_MODE_USER:
                continue
            merged[key] = [layer for layer in (value or []) if layer and not layer.get("inferred")]
            continue
        merged[key] = value
    return persistable_gel_inputs(merged)


def compose_gel_view(gel_inputs: dict | None, gel_results: dict | None) -> dict[str, Any]:
    """Vue lecture (fiche / alertes) : inputs + résultats, sans écrire les résultats dans gel_json."""
    view = dict(gel_inputs or {})
    view.update(gel_results or {})
    return view


def split_legacy_gel(gel: dict | None, results: dict | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Sépare un ancien gel_json mixte. N'invente aucun input."""
    gel = gel or {}
    results_out = dict(results or {})
    computed = {key: gel[key] for key in GEL_RESULT_KEYS if key in gel}
    inputs = persistable_gel_inputs(gel)
    if computed and not results_out.get("gel"):
        results_out["gel"] = computed
    return inputs, results_out


def _thermal_thickness_m(layer: dict | None) -> float | None:
    layer = layer or {}
    h = traced_num(layer.get("epaisseur_m") if isinstance(layer.get("epaisseur_m"), dict) else {"value": layer.get("epaisseur_m")})
    if h is None:
        h = _num(layer.get("h_m") or layer.get("thickness_m") or layer.get("epaisseur_m"))
    return h


def stamp_resolved_ab(thermal: list[dict] | None) -> list[dict]:
    """Fige aG/bG du tableau H.2 au moment du calcul. Ne change pas les coefficients du tableau."""
    out = []
    for layer in thermal or []:
        row = dict(layer)
        if row.get("halfspace"):
            out.append(row)
            continue
        explicit = None
        if row.get("a") not in (None, "") and row.get("b") not in (None, ""):
            explicit = (float(row["a"]), float(row["b"]))
        a, b, origin = coeff_ab_for(str(row.get("coeff_ab") or row.get("materiau") or row.get("material") or ""), explicit)
        row["a"] = a
        row["b"] = b
        row["ab_source_reference"] = origin
        row["ruleset_version"] = H2_RULESET_VERSION
        out.append(row)
    return out


def thermal_snapshot_rows(thermal: list[dict] | None) -> list[dict[str, Any]]:
    rows = []
    for index, layer in enumerate(thermal or []):
        if layer.get("halfspace"):
            continue
        rows.append({
            "layer_id": layer.get("layer_id"),
            "material": layer.get("material") or layer.get("materiau"),
            "material_family": layer.get("material_family") or layer.get("famille") or "",
            "thickness_m": _thermal_thickness_m(layer),
            "a": layer.get("a"),
            "b": layer.get("b"),
            "source_type": layer.get("source_type") or THERMAL_MODE_STRUCTURE,
            "source_reference": layer.get("source_reference") or "",
            "inferred_from_structure": bool(layer.get("inferred_from_structure") or layer.get("inferred")),
            "ab_source_reference": layer.get("ab_source_reference") or "NF P 98-086:2019 tableau H.2",
            "ruleset_version": layer.get("ruleset_version") or H2_RULESET_VERSION,
            "ordre": index,
        })
    return rows


def structure_thermal_signature(layers: list[dict] | None) -> list[dict[str, Any]]:
    inferred = stamp_resolved_ab(infer_thermal_layers(layers, include_sol_a=False))
    return [
        {
            "layer_id": row.get("layer_id"),
            "material": row.get("material") or row.get("materiau"),
            "thickness_m": _thermal_thickness_m(row),
            "a": row.get("a"),
            "b": row.get("b"),
            "ordre": index,
        }
        for index, row in enumerate(inferred)
        if not row.get("halfspace")
    ]


def _climat_signature(climat: Any) -> dict[str, Any] | None:
    if not isinstance(climat, dict) or not climat:
        return None
    importees = climat.get("valeurs_importees") or []
    return {
        "departement": str(climat.get("departement") or ""),
        "periode": str(climat.get("periode") or ""),
        "hiver": str(climat.get("hiver") or ""),
        "choix_moa": str(climat.get("choix_moa") or ""),
        "justification_moa": str(climat.get("justification_moa") or "").strip(),
        "saisie_valeur": traced_num(climat.get("saisie_valeur")),
        "saisie_source": str(climat.get("saisie_source") or "").strip(),
        "saisie_verifiee": bool(climat.get("saisie_verifiee")),
        "import_n": len(importees) if isinstance(importees, list) else 0,
    }


def _comparaison_climatique(gel: dict, ir: float | None, ia_etude, ia_calc, ia_1d) -> dict[str, Any]:
    from app.services.frost_index_fd_p98_087 import comparaison_climatique

    return comparaison_climatique(
        ir_contractuel=ir,
        indices_ia={
            "ia_etude": ia_etude,
            "ia_simplifiee": ia_calc,
            "ia_1d": ia_1d,
        },
        climat=gel.get("climat_fd") if isinstance(gel.get("climat_fd"), dict) else None,
    )


def gel_input_canonical(gel: dict | None, layers: list[dict] | None = None) -> dict[str, Any]:
    gel = gel or {}
    mode = thermal_layers_mode(gel)
    if mode == THERMAL_MODE_USER:
        thermal = []
        for index, layer in enumerate(gel.get("thermal_layers") or []):
            if not layer or layer.get("inferred"):
                continue
            stamped = stamp_resolved_ab([layer])[0]
            thermal.append({
                "layer_id": layer.get("layer_id"),
                "material": layer.get("material") or layer.get("materiau"),
                "thickness_m": _thermal_thickness_m(layer),
                "a": stamped.get("a"),
                "b": stamped.get("b"),
                "ordre": index,
            })
    else:
        thermal = structure_thermal_signature(layers)
    return {
        "ir": traced_num(gel.get("ir")),
        "an": traced_num(gel.get("an")),
        "hn_m": traced_num(gel.get("hn_m")),
        "qg": traced_num(gel.get("qg")),
        "qm": traced_num(gel.get("qm")),
        "ia_etude": traced_num(gel.get("ia_etude")),
        "thermal_layers_mode": mode,
        "thermal_layers": thermal,
        "sol_a_assumed": bool(gel.get("sol_a_assumed") or gel.get("assimilate_sol_a")),
        "methode_conformite_retenue": gel.get("methode_conformite_retenue") or None,
        "methode_conformite_justification": str(gel.get("methode_conformite_justification") or "").strip(),
        "climat_fd": _climat_signature(gel.get("climat_fd")),
    }


def gel_input_signature(gel: dict | None, layers: list[dict] | None = None) -> str:
    payload = json.dumps(gel_input_canonical(gel, layers), ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


MODE_2019 = "numerique_2019"
MODE_H9 = "simplifie_h9"
MODE_HISTORIQUE = "rejeu_historique"
SOLVER_HISTORIQUE = "propagate_frost"
SOLVER_2019 = "propagate_frost_2019"


def resolve_gel_mode(gel: dict | None) -> str:
    """Sans mode explicite, le chemin reste le rejeu historique."""
    raw = str((gel or {}).get("mode_gel") or (gel or {}).get("solver_id") or "").strip().lower()
    if raw in {MODE_2019, SOLVER_2019, "nf_p98_086_2019", "2019"}:
        return MODE_2019
    if raw in {MODE_H9, "h9", "h.9"}:
        return MODE_H9
    return MODE_HISTORIQUE


def resolve_simplified_method(gel: dict | None, mode: str) -> str:
    explicit = str((gel or {}).get("methode_simplifiee") or "").strip()
    if explicit in {H9_METHOD_VERSION, "h9", "h.9"}:
        return H9_METHOD_VERSION
    if explicit in {G10_METHOD_VERSION, "g10", "eq_11", "historique"}:
        return G10_METHOD_VERSION
    if mode in {MODE_2019, MODE_H9}:
        return H9_METHOD_VERSION
    return G10_METHOD_VERSION


def build_gel_input_snapshot(
    gel: dict | None,
    *,
    thermal_used: list[dict] | None = None,
    hn_hint: dict | None = None,
    layers: list[dict] | None = None,
    methode_simplifiee: str | None = None,
) -> dict[str, Any]:
    """Copie exacte des inputs utilisés — hn_hint n'est jamais recopié dans hn_m."""
    gel = persistable_gel_inputs(gel)
    mode = thermal_layers_mode(gel)
    snap = {
        "ir": traced_num(gel.get("ir")),
        "an": traced_num(gel.get("an")),
        "hn_m": traced_num(gel.get("hn_m")),
        "qg": traced_num(gel.get("qg")),
        "qm": traced_num(gel.get("qm")),
        "ia_etude": traced_num(gel.get("ia_etude")),
        "thermal_layers_mode": mode,
        "thermal_layers": thermal_used if thermal_used is not None else gel.get("thermal_layers"),
        "sol_a_assumed": bool(gel.get("sol_a_assumed") or gel.get("assimilate_sol_a")),
        "methode_conformite_retenue": gel.get("methode_conformite_retenue"),
        "climat_fd": gel.get("climat_fd") if isinstance(gel.get("climat_fd"), dict) else None,
        "source_type": gel.get("source_type") or "",
        "source_reference": gel.get("source_reference") or "",
        "entry_mode": gel.get("entry_mode") or "",
        "input_signature": gel_input_signature(gel, layers),
        "methode_simplifiee": methode_simplifiee or resolve_simplified_method(gel, resolve_gel_mode(gel)),
        "mode_gel": (gel or {}).get("mode_gel") or "",
    }
    if hn_hint is not None:
        snap["hn_hint"] = {**hn_hint, "used_as_input": False}
    return snap


def apply_gel_document_reference(
    existing: dict | None,
    reference: dict | None,
    *,
    source_type: str = "document_reference",
    source_reference: str = "",
) -> dict[str, Any]:
    """Copie explicite d'une référence documentaire/projet dans gel_json. Ne calcule pas."""
    kind = str(source_type or "document_reference").strip().lower()
    if kind not in GEL_REFERENCE_SOURCE_TYPES:
        kind = "document_reference"
    out = persistable_gel_inputs(existing)
    ref = reference or {}
    for field in GEL_REFERENCE_FIELDS:
        if field not in ref or ref[field] in (None, ""):
            continue
        raw = ref[field]
        if field in {"thermal_layers", "sol_a_assumed", "methode_conformite_retenue"}:
            out[field] = raw
            continue
        if isinstance(raw, dict):
            stamped = dict(raw)
            stamped["source_type"] = stamped.get("source_type") or kind
            if source_reference and not stamped.get("source_reference"):
                stamped["source_reference"] = source_reference
            out[field] = stamped
        else:
            out[field] = traced(
                raw,
                GEL_FIELD_UNITS.get(field, ""),
                source_type=kind,
                source_reference=source_reference,
            )
    out["source_type"] = kind
    if source_reference:
        out["source_reference"] = source_reference
    return persistable_gel_inputs(out)


def mark_gel_results_stale(
    results: dict | None,
    gel_inputs: dict | None,
    layers: list[dict] | None = None,
) -> dict[str, Any]:
    results_out = dict(results or {})
    gel_res = dict(results_out.get("gel") or {})
    if not gel_res:
        return results_out
    stored = gel_res.get("input_signature")
    current = gel_input_signature(gel_inputs, layers)
    if stored and stored != current:
        gel_res["result_status"] = "stale"
        results_out["gel"] = gel_res
    return results_out


def compute_qng(*, an: float, hn_m: float) -> dict[str, Any]:
    if an is None or hn_m is None:
        raise ValueError("An et hn sont requis pour Qng (unités : (°C.j)^0.5/m et m).")
    if hn_m < 0:
        raise ValueError(f"hn négatif : {hn_m} m")
    if an < 0:
        raise ValueError(f"An négatif : {an} (°C.j)^0.5/m")
    denom = hn_m + HN_OFFSET_M
    qng = an * (hn_m ** 2) / denom if denom else 0.0
    return traced(
        qng,
        "(°C.j)^0.5",
        source_type="calculated",
        source_reference="NF P 98-086:2019 équation 15 — Qng = An × hn² / (hn + 0,10)",
        status="calculated",
        formule="Qng = An × hn² / (hn + 0,10)",
        details={"An": an, "hn_m": hn_m, "hn_offset_m": HN_OFFSET_M, "denominateur_m": denom},
    )


def coeff_ab_for(
    materiau: str,
    explicit: tuple[float, float] | None = None,
    *,
    table: dict[str, tuple[float, float]] | None = None,
    source_label: str = "NF P 98-086:2019 tableau H.2",
) -> tuple[float | None, float | None, str]:
    if explicit:
        return float(explicit[0]), float(explicit[1]), "saisie"
    catalog = COEFF_AB_H2 if table is None else table
    code = str(materiau or "").strip().upper().replace(" ", "")
    for key in _COEFF_KEY_ORDER:
        if code.startswith(key) and key in catalog:
            pair = catalog[key]
            return pair[0], pair[1], f"{source_label} — {key}"
    return None, None, "inconnu"


def _simplified_layers(thermal_layers: list[dict] | None, table: dict[str, tuple[float, float]], source_label: str):
    """Couches de chaussée seulement. Le demi-espace et la couche de forme n'y entrent pas."""
    sum_h = 0.0
    sum_ah = 0.0
    sum_bh = 0.0
    used = []
    for layer in thermal_layers or []:
        if layer.get("halfspace"):
            continue
        h = traced_num(layer.get("epaisseur_m") if isinstance(layer.get("epaisseur_m"), dict) else {"value": layer.get("epaisseur_m")})
        if h is None:
            h = _num(layer.get("h_m") or layer.get("epaisseur_m"))
        if h is None or h <= 0:
            continue
        a_exp = layer.get("a")
        b_exp = layer.get("b")
        explicit = (float(a_exp), float(b_exp)) if a_exp not in (None, "") and b_exp not in (None, "") else None
        a, b, origin = coeff_ab_for(
            str(layer.get("coeff_ab") or layer.get("materiau") or ""),
            explicit,
            table=table,
            source_label=source_label,
        )
        if a is None or b is None:
            used.append({"materiau": layer.get("materiau"), "h_m": h, "a": None, "b": None, "origin": origin, "ignored": True})
            continue
        sum_h += h
        sum_ah += a * h
        sum_bh += b * h
        used.append({"materiau": layer.get("materiau"), "h_m": h, "a": a, "b": b, "origin": origin})
    if sum_h > 0:
        return sum_h, sum_ah / sum_h, sum_bh / sum_h, used
    return 0.0, 0.0, 0.0, used


def compute_ia_simplifiee(
    *,
    qpf: float,
    thermal_layers: list[dict] | None = None,
    methode: str = H9_METHOD_VERSION,
) -> dict[str, Any]:
    """Méthode simplifiée. H.9 par défaut. L'ancienne expression reste nommée."""
    version = str(methode or H9_METHOD_VERSION)
    if version in {G10_METHOD_VERSION, "g10", "eq_11", "historique"}:
        return _ia_simplifiee_g10(qpf=qpf, thermal_layers=thermal_layers)
    if version not in {H9_METHOD_VERSION, "h9"}:
        raise ValueError(f"Version de méthode simplifiée inconnue : {version}")
    return _ia_simplifiee_h9(qpf=qpf, thermal_layers=thermal_layers)


def _ia_simplifiee_h9(*, qpf: float, thermal_layers: list[dict] | None) -> dict[str, Any]:
    quantity = float(qpf)
    it = quantity ** 2
    h_sum, a_bar, b_bar, used = _simplified_layers(
        thermal_layers, COEFF_AB_H2, "NF P 98-086:2019 tableau H.2",
    )
    if h_sum > 0:
        bracket = (1.0 + a_bar * h_sum) * quantity + b_bar * h_sum
        is_val = bracket ** 2
        methode = "NF P 98-086:2019 équation H.9"
    else:
        bracket = quantity
        is_val = it
        methode = "Pas de couche de chaussée — IS = QPF²"
    ia = is_val / 0.7 + 10.0
    return _simplified_payload(
        qpf=quantity,
        it=it,
        h_sum=h_sum,
        a_bar=a_bar,
        b_bar=b_bar,
        is_val=is_val,
        ia=ia,
        methode=methode,
        version=H9_METHOD_VERSION,
        formule="IS = [(1 + aG·h)·QPF + bG·h]²",
        source="NF P 98-086:2019 équation H.9 — tableau H.2",
        status=H2_RULESET_STATUS,
        used=used,
        bracket=bracket,
    )


def _ia_simplifiee_g10(*, qpf: float, thermal_layers: list[dict] | None) -> dict[str, Any]:
    """Expression historique. Conservée pour rejouer les calculs déjà enregistrés."""
    quantity = float(qpf)
    it = quantity ** 2
    h_sum, a_bar, b_bar, used = _simplified_layers(
        thermal_layers, COEFF_AB_G10, "NF P98-086 tableau G.10",
    )
    if h_sum > 0:
        is_val = (1.0 + a_bar * h_sum) * it + b_bar * h_sum
        methode = "NF P98-086 équations 11-12, version historique"
    else:
        is_val = it
        methode = "Pas de couche de chaussée — IS = It = QPF², version historique"
    ia = is_val / 0.7 + 10.0
    return _simplified_payload(
        qpf=quantity,
        it=it,
        h_sum=h_sum,
        a_bar=a_bar,
        b_bar=b_bar,
        is_val=is_val,
        ia=ia,
        methode=methode,
        version=G10_METHOD_VERSION,
        formule="IS = (1 + a·h)·It + b·h",
        source="NF P98-086 équations 11-12 — tableau G.10, version historique",
        status=G10_RULESET_STATUS,
        used=used,
        bracket=None,
    )


def _simplified_payload(
    *,
    qpf: float,
    it: float,
    h_sum: float,
    a_bar: float,
    b_bar: float,
    is_val: float,
    ia: float,
    methode: str,
    version: str,
    formule: str,
    source: str,
    status: str,
    used: list,
    bracket: float | None,
) -> dict[str, Any]:
    return {
        "It": traced(it, "°C.j", source_type="calculated", formule="It = QPF²", details={"QPF": qpf}),
        "h_m": traced(h_sum, "m", source_type="calculated", source_reference="Somme des couches de chaussée, hors couche de forme et hors demi-espace"),
        "a": traced(a_bar, "1/m" if version == H9_METHOD_VERSION else "(°C.j)^0.5 / m", source_type="calculated", status=status, source_reference=source),
        "b": traced(b_bar, "(°C.j)^0.5 / m", source_type="calculated", status=status, source_reference=source),
        "IS": traced(is_val, "°C.j", source_type="calculated", formule=formule, details={"methode": methode, "bracket": bracket}),
        "IA": traced(
            ia,
            "°C.j",
            source_type="calculated",
            calculated_by="RaLab",
            source_reference="IA = IS / 0,7 + 10, France métropolitaine hors milieu urbain",
            formule="IA = IS / 0,7 + 10",
            details={"methode": methode, "methode_version": version, "couches": used},
        ),
        "methode": methode,
        "methode_version": version,
        "limite": (
            f"{methode}. Contrôle informatif, distinct du modèle numérique Fourier/Stefan. "
            f"Version : {version}."
        ),
    }


_SUPPORT_DEPTH_M = 40.0


def _frost_column(thermal: list[dict] | None, *, include_sol_a: bool) -> tuple[list[dict] | None, float | None, str | None]:
    """Colonnes finies pour le moteur 1D. N'ajoute Sol A que si l'hypothèse est cochée."""
    rows: list[dict] = []
    for layer in thermal or []:
        if layer.get("halfspace") or layer.get("assumed_sol_a"):
            continue
        if layer.get("g9_unknown"):
            return None, None, "couche hors bibliothèque thermique sans caractéristiques complètes"
        thickness = _thermal_thickness_m(layer)
        if thickness is None or thickness <= 0:
            continue
        code = str(layer.get("materiau") or layer.get("material") or "").strip()
        item: dict[str, Any] = {"materiau": code, "epaisseur_m": thickness}
        for source_key, dest_key in (
            ("rho_d", "rho"),
            ("w_pct", "w_pct"),
            ("lambda_u", "lambda_ng"),
            ("lambda_f", "lambda_g"),
        ):
            raw = layer.get(source_key)
            value = traced_num(raw) if isinstance(raw, dict) else _num(raw)
            if value is not None:
                item[dest_key] = float(value)
        rows.append(item)
    if not rows:
        return None, None, "aucune couche thermique finie"
    has_support = any("SOL" in str(row["materiau"]).upper() for row in rows)
    if not has_support and not include_sol_a:
        return None, None, "support thermique absent — Sol A non appliqué automatiquement"
    if include_sol_a and not has_support:
        zpf = sum(row["epaisseur_m"] for row in rows)
        rows.append({"materiau": "SOL_A", "epaisseur_m": _SUPPORT_DEPTH_M})
        return rows, zpf, None
    zpf = 0.0
    for row in rows:
        if "SOL" in str(row["materiau"]).upper():
            break
        zpf += row["epaisseur_m"]
    if zpf <= 0:
        return None, None, "niveau de plateforme nul"
    return rows, zpf, None


def _alize_1d_result(
    *,
    thermal: list[dict],
    include_sol_a: bool,
    qpf: float,
    qpf_incomplete: bool,
    mode: str = MODE_HISTORIQUE,
) -> dict[str, Any]:
    """Moteur principal. Sans mode 2019, le chemin exécuté reste propagate_frost."""
    from app.services.frost_postprocess import QUALIFICATION_LIMITE, QUALIFICATION_STATUS, qpf_control

    if mode == MODE_H9:
        return {
            "status": "non_demande",
            "role": "non_execute",
            "solver_id": None,
            "qualification_status": QUALIFICATION_STATUS,
            "qualification_limite": QUALIFICATION_LIMITE,
            "reason": "Révision en méthode simplifiée H.9. Le solveur numérique n'a pas été exécuté.",
        }
    if qpf_incomplete:
        return {
            "status": "qpf_incomplet",
            "role": "methode_principale",
            "reason": "Qg ou Qm absent — le moteur 1D ne les remplace pas par zéro.",
        }
    if qpf <= 0:
        return {
            "status": "qpf_incomplet",
            "role": "methode_principale",
            "reason": "Qpf nul ou négatif.",
            "qpf_control": qpf_control(0.0, qpf),
        }
    column, zpf, reason = _frost_column(thermal, include_sol_a=include_sol_a)
    if column is None or zpf is None:
        return {
            "status": "donnees_insuffisantes",
            "role": "methode_principale",
            "reason": reason,
        }
    if mode == MODE_2019:
        from app.services.frost_normative_2019 import propagate_frost_2019

        solver = propagate_frost_2019
        solver_label = "Moteur gel 1D propagate_frost_2019 — scénario 6.2.2, IA = Is/0,7 + 10"
    else:
        from app.services.frost_thermal_solver import propagate_frost

        solver = propagate_frost
        solver_label = "Moteur gel 1D propagate_frost — palier initial 1 °C, IA = Is/0,7 + 10"
    try:
        solved = solver(column, zpf_m=zpf, qpf=qpf)
    except ValueError as exc:
        return {
            "status": "donnees_insuffisantes",
            "role": "methode_principale",
            "reason": str(exc),
        }
    if solved.get("status") != "calculated":
        return {
            "status": solved.get("status") or "qpf_non_atteint",
            "role": "methode_principale",
            "engine_version": solved.get("engine_version"),
            "solver_id": solved.get("solver_id"),
            "qualification_status": solved.get("qualification_status") or QUALIFICATION_STATUS,
            "qualification_limite": QUALIFICATION_LIMITE,
            "reason": "Qpf non atteint sur la durée d'observation.",
            "zpf_m": zpf,
        }
    ia = traced(
        float(solved["ia_c_j"]),
        "°C.j",
        source_type="calculated",
        calculated_by="RaLab",
        source_reference=solver_label,
        status="calculated",
        formule="IA = Is / 0,7 + 10",
        details={
            "temps_j": solved["temps_j"],
            "zgel_m": solved["zgel_m"],
            "is_c_j": solved["is_c_j"],
            "qpf": qpf,
            "zpf_m": zpf,
        },
    )
    return {
        "status": "calculated",
        "role": "methode_principale",
        "engine_version": solved.get("engine_version"),
        "solver_id": solved.get("solver_id"),
        "implementation_version": solved.get("implementation_version") or solved.get("engine_version"),
        "scenario": solved.get("scenario"),
        "phase_change_model": solved.get("phase_change_model") or "enthalpie",
        "fine_depth_m": solved.get("fine_depth_m"),
        "dt_days": solved.get("dt_days"),
        "dz_fine_m": solved.get("dz_fine_m"),
        "n_nodes": solved.get("n_nodes"),
        "qualification_status": solved.get("qualification_status") or QUALIFICATION_STATUS,
        "qualification_limite": QUALIFICATION_LIMITE,
        "precision_qpf": solved.get("precision_qpf"),
        "IA": ia,
        "temps_j": solved["temps_j"],
        "zgel_m": solved["zgel_m"],
        "is_c_j": solved["is_c_j"],
        "qpf": qpf,
        "zpf_m": zpf,
        "series": list(solved.get("curves") or []),
        "profil_t_star": list(solved.get("profil_t_star") or []),
        "source_type": "calculated",
        "calculated_by": "RaLab",
    }


def run_gel_payload(gel: dict | None, layers: list[dict] | None = None) -> dict[str, Any]:
    """Calcule à partir des inputs persistés. N'invente jamais IR/An/hn/Qg/Qm/IA."""
    gel_inputs = persistable_gel_inputs(gel)
    warnings: list[str] = []
    hn_hint = suggest_hn_m_from_layers(layers)
    an = traced_num(gel_inputs.get("an"))
    hn = traced_num(gel_inputs.get("hn_m"))

    if an is None or hn is None:
        missing = [name for name, val in (("an", an), ("hn_m", hn)) if val is None]
        results = {
            "ok": False,
            "missing": missing,
            "hn_hint": hn_hint,
            "result_status": "invalid",
            "input_signature": gel_input_signature(gel_inputs, layers),
        }
        return {
            "ok": False,
            "warnings": warnings + ["Gel : An ou hn manquant — Qng non calculé. Aucune valeur inventée."],
            "gel": gel_inputs,
            "results": results,
            "input_snapshot": build_gel_input_snapshot(gel_inputs, hn_hint=hn_hint, layers=layers),
        }

    qng = compute_qng(an=an, hn_m=hn)

    def _q_term(key: str, label: str) -> tuple[float | None, dict[str, Any] | None]:
        payload = gel_inputs.get(key)
        if _is_provided(payload):
            val = traced_num(payload)
            if val is None:
                warnings.append(f"{label} saisi mais illisible — traité comme inconnu (None), pas 0.")
                return None, None
            out = payload if isinstance(payload, dict) else traced(val, "(°C.j)^0.5", source_type="document")
            return float(val), out
        warnings.append(f"{label} inconnu (None) — distinct de 0. Non retenu comme hypothèse nulle.")
        return None, None

    qg, qg_out = _q_term("qg", "Qg")
    qm, qm_out = _q_term("qm", "Qm")
    qg_add = 0.0 if qg is None else qg
    qm_add = 0.0 if qm is None else qm
    qpf_incomplete = qg is None or qm is None
    qpf_val = float(qng["value"]) + qg_add + qm_add
    qpf = traced(
        qpf_val,
        "(°C.j)^0.5",
        source_type="calculated",
        status="provisional" if qpf_incomplete else "calculated",
        formule="QPF = Qng + Qg + Qm",
        details={
            "Qng": qng["value"],
            "Qg": qg,
            "Qm": qm,
            "Qg_absent": qg is None,
            "Qm_absent": qm is None,
        },
    )
    if qpf_incomplete:
        warnings.append("QPF indicatif : terme(s) Qg/Qm absents (None) additionnés à 0 pour le total, sans en faire une hypothèse métier.")
    mode = thermal_layers_mode(gel_inputs)
    gel_inputs["thermal_layers_mode"] = mode
    existing_thermal = [layer for layer in (gel_inputs.get("thermal_layers") or []) if layer]
    user_thermal = [layer for layer in existing_thermal if not layer.get("inferred")]
    include_sol_a = bool(gel_inputs.get("sol_a_assumed") or gel_inputs.get("assimilate_sol_a"))
    gel_mode = resolve_gel_mode(gel_inputs)
    catalogue = "d16" if gel_mode in {MODE_2019, MODE_H9} else "g9"
    if mode == THERMAL_MODE_USER and user_thermal:
        thermal = []
        for layer in user_thermal:
            row = dict(layer)
            row["source_type"] = THERMAL_MODE_USER
            row.setdefault("source_reference", "saisie manuelle")
            row["inferred_from_structure"] = False
            row.setdefault("material", row.get("materiau"))
            thermal.append(row)
    else:
        thermal = infer_thermal_layers(layers, include_sol_a=include_sol_a, catalogue=catalogue)
        if thermal and catalogue == "d16":
            warnings.append(
                "Couches thermiques issues de la structure + NF P 98-086:2019 tableau D.16, "
                "valeurs conventionnelles, pas des mesures de chantier."
            )
        elif thermal:
            warnings.append(
                "Couches thermiques issues de la structure (thermal_layers_mode=structure_snapshot) + NF P98-086 Tableau G.9."
            )
        gel_inputs.pop("thermal_layers", None)
    thermal = stamp_resolved_ab(thermal)
    has_sol_a = any(
        layer.get("halfspace") or layer.get("assumed_sol_a") or "sol a" in str(layer.get("materiau") or "").lower()
        for layer in thermal
    )
    if include_sol_a:
        if not has_sol_a:
            thermal = list(thermal) + [_sol_a_halfspace(assumed=True, catalogue=catalogue)]
            has_sol_a = True
        if catalogue == "d16":
            warnings.append(
                "Support thermique assimilé à Sol A, tableau D.16. "
                "La gélivité du sol support reste une hypothèse de projet."
            )
        else:
            warnings.append("Support thermique assimilé à Sol A (NF P98-086 Tableau G.9) — hypothèse à confirmer.")
    elif not has_sol_a:
        warnings.append("DONNÉES THERMIQUES SUPPORT ABSENTES — Sol A non appliqué automatiquement.")
    if has_sol_a and not include_sol_a:
        if catalogue == "d16":
            warnings.append(
                "Support thermique Sol A présent dans les couches saisies — "
                "valeurs conventionnelles du tableau D.16, pas une mesure de chantier."
            )
        else:
            warnings.append("Support thermique Sol A présent dans les couches saisies — hypothèse G.9 à confirmer.")
    if any(layer.get("g9_unknown") for layer in thermal):
        if catalogue == "d16":
            warnings.append(
                "Couche(s) hors tableau D.16 : ρd/λ et a,b non inventés. Confirmer les caractéristiques thermiques."
            )
        else:
            warnings.append(
                "Couche(s) hors Tableau G.9 : ρd/λ et a,b non inventés (pas de défaut BB). Confirmer les caractéristiques thermiques."
            )
    mode = gel_mode
    methode = resolve_simplified_method(gel_inputs, mode)
    simpl = compute_ia_simplifiee(qpf=qpf_val, thermal_layers=thermal, methode=methode)
    ir = traced_num(gel_inputs.get("ir"))
    ia_calc = float(simpl["IA"]["value"])
    ia_etude = traced_num(gel_inputs.get("ia_etude"))
    ia_etude_payload = gel_inputs.get("ia_etude")
    if isinstance(ia_etude_payload, dict):
        ia_etude_out = dict(ia_etude_payload)
        src = str(ia_etude_out.get("source_type") or "").strip()
        if src in {"calculated", "calculated_by_ralab", "normative", ""}:
            ia_etude_out["source_type"] = "user_input"
        if ia_etude_out.get("source_type") not in {
            "user_input",
            "document",
            "document_reference",
            "project_reference",
            "external_calculation",
        }:
            ia_etude_out["source_type"] = "user_input"
        ia_etude_out.pop("calculated_by", None)
        ia_etude_out.setdefault("source_reference", "IA étude / calcul externe (non produit par RaLab)")
        if gel_inputs.get("entry_mode") and not ia_etude_out.get("entry_mode"):
            ia_etude_out["entry_mode"] = gel_inputs.get("entry_mode")
    elif ia_etude is not None:
        ia_etude_out = traced(
            ia_etude,
            "°C.j",
            source_type="external_calculation",
            source_reference="IA étude / calcul externe (non produit par RaLab)",
            status="document",
        )
    else:
        ia_etude_out = None

    ir_out = gel_inputs.get("ir") if isinstance(gel_inputs.get("ir"), dict) else (
        traced(ir, "°C.j", source_type="document") if ir is not None else None
    )

    def _avis(ia_val: float | None) -> str | None:
        if ia_val is None or ir is None:
            return None
        return "FAVORABLE" if ia_val >= ir else "DEFAVORABLE"

    ia_simpl_payload = dict(simpl["IA"])
    ia_simpl_payload["source_type"] = "calculated"
    ia_simpl_payload["calculated_by"] = "RaLab"

    verdict_externe = None
    if ia_etude is not None:
        verdict_externe = {
            "label": "Résultat externe",
            "IA": ia_etude_out,
            "IR": ir_out,
            "avis": _avis(ia_etude),
            "source_type": (ia_etude_out or {}).get("source_type") or "external_calculation",
        }

    verdict_simplifie = {
        "label": "Calcul simplifié RaLab",
        "IA": ia_simpl_payload,
        "IR": ir_out,
        "avis": _avis(ia_calc),
        "source_type": "calculated",
        "calculated_by": "RaLab",
        "methode": methode,
    }

    ecart_methode = None
    if ia_etude is not None:
        delta_m = ia_etude - ia_calc
        if abs(delta_m) > 1.0:
            ecart_methode = {
                "message": "Écart de méthode à justifier",
                "IA_externe": ia_etude,
                "IA_simplifiee_ralab": ia_calc,
                "delta": delta_m,
            }
            warnings.append(
                f"Écart de méthode à justifier : IA externe = {ia_etude:g} °C.j "
                f"≠ IA simplifiée RaLab = {ia_calc:.2f} °C.j. Pas de verdict gel unique."
            )

    for verdict in (verdict_externe, verdict_simplifie):
        if not verdict or ir is None:
            continue
        ia_v = traced_num(verdict.get("IA"))
        if ia_v is None:
            continue
        marge = ia_v - ir
        if abs(marge) < 5:
            warnings.append(
                f"Marge gel faible ({verdict['label']}) : IA − IR = {marge:.2f} °C.j"
            )

    alize_1d = _alize_1d_result(
        thermal=thermal,
        include_sol_a=include_sol_a,
        qpf=qpf_val,
        qpf_incomplete=qpf_incomplete,
        mode=mode,
    )
    ia_1d = traced_num((alize_1d or {}).get("IA"))

    methode_retenue = gel_inputs.get("methode_conformite_retenue")
    if methode_retenue in (None, "", "none", "None"):
        methode_retenue = None
    justification_retenue = str(gel_inputs.get("methode_conformite_justification") or "").strip()
    conforme = None
    if methode_retenue and justification_retenue:
        if str(methode_retenue).lower() in {"externe", "external", "ia_etude", "document"}:
            conforme = _avis(ia_etude) == "FAVORABLE" if ia_etude is not None else None
        elif str(methode_retenue).lower() in {"simplifiee", "simplifie", "ralab", "ia_simplifiee"}:
            conforme = _avis(ia_calc) == "FAVORABLE"
        elif str(methode_retenue).lower() in {"alize_1d", "alize", "frost_1d"}:
            conforme = _avis(ia_1d) == "FAVORABLE" if ia_1d is not None else None
        else:
            warnings.append(
                f"methode_conformite_retenue = {methode_retenue!r} inconnue — aucun verdict global."
            )
            methode_retenue = None
            conforme = None
    elif methode_retenue and not justification_retenue:
        warnings.append(
            "methode_conformite_retenue saisie sans justification — aucun verdict gel global."
        )
        conforme = None

    if ia_etude_out is not None:
        gel_inputs["ia_etude"] = ia_etude_out

    signature = gel_input_signature(gel_inputs, layers)
    snapshot = build_gel_input_snapshot(
        gel_inputs,
        thermal_used=thermal_snapshot_rows(thermal),
        hn_hint=hn_hint,
        layers=layers,
    )
    results = {
        "ok": True,
        "result_status": "current",
        "input_signature": signature,
        "mode_gel": mode,
        "Qng": qng,
        "Qg": qg_out,
        "Qm": qm_out,
        "QPF": qpf,
        "qpf_level": "tête de plateforme / sommet couche de forme (hn saisi explicitement)",
        "thermal_above_level": (
            "Les couches de chaussée forment la colonne au-dessus de la plateforme. "
            "hn est l'épaisseur de couche de forme et n'est pas une couche de cette colonne."
        ),
        "epsZ_level": "sommet arase (demi-espace mécanique) — distinct du niveau QPF",
        "thermal_layers": thermal,
        "simplifie": simpl,
        "IA_simplifiee": ia_simpl_payload,
        "IA_calculee": ia_simpl_payload,
        "IA_alize": alize_1d.get("IA"),
        "alize_1d": alize_1d,
        "moteur": {
            "solver_id": alize_1d.get("solver_id"),
            "implementation_version": alize_1d.get("implementation_version") or alize_1d.get("engine_version"),
            "scenario": alize_1d.get("scenario"),
            "discretisation": {
                "dt_days": alize_1d.get("dt_days"),
                "dz_fine_m": alize_1d.get("dz_fine_m"),
                "fine_depth_m": alize_1d.get("fine_depth_m"),
                "n_nodes": alize_1d.get("n_nodes"),
            },
            "modele_changement_phase": alize_1d.get("phase_change_model") or "enthalpie",
            "methode_simplifiee": methode,
            "qualification_status": alize_1d.get("qualification_status") or "etude",
            "qualification_limite": alize_1d.get("qualification_limite"),
            "precision_qpf": alize_1d.get("precision_qpf"),
            "mode_gel": mode,
        },
        "IR": ir_out,
        "verdict_externe": verdict_externe,
        "verdict_simplifie_ralab": verdict_simplifie,
        "ecart_methode": ecart_methode,
        "conforme": conforme,
        "conformite_methode": "deux verdicts indépendants — pas de GEL CONFORME global",
        "conclusion": "Deux verdicts indépendants — pas de GEL CONFORME global",
        "hn_hint": hn_hint,
        "detail": {
            "Qng": qng,
            "QPF": qpf,
            "It": simpl["It"],
            "a_bar": simpl["a"],
            "b_bar": simpl["b"],
            "h_m": simpl["h_m"],
            "IS": simpl["IS"],
            "IA": ia_simpl_payload,
        },
        "comparaison_climatique": _comparaison_climatique(gel_inputs, ir, ia_etude, ia_calc, ia_1d),
    }
    return {
        "ok": True,
        "warnings": warnings,
        "gel": gel_inputs,
        "results": results,
        "input_snapshot": snapshot,
    }


def structure_matches_note_thermal(layers: list[dict] | None) -> bool:
    """BBME 5 cm + GNT 15 cm au-dessus de QPF ; mâchefer et arase exclus."""
    rows = [row for row in infer_thermal_layers(layers, include_sol_a=False) if not row.get("halfspace")]
    if len(rows) != 2:
        return False
    m0 = str(rows[0].get("material") or rows[0].get("materiau") or "").upper().replace(" ", "")
    m1 = str(rows[1].get("material") or rows[1].get("materiau") or "").upper().replace(" ", "")
    h0 = _thermal_thickness_m(rows[0])
    h1 = _thermal_thickness_m(rows[1])
    return (
        m0.startswith("BBME")
        and abs((h0 or 0.0) - 0.05) < 1e-9
        and m1.startswith("GNT")
        and abs((h1 or 0.0) - 0.15) < 1e-9
    )


def _is_placeholder_source_reference(ref: Any) -> bool:
    folded = _fold_token(ref).replace("_", " ")
    return folded in {
        "",
        "saisie manuelle",
        "note technique saisie manuelle",
    }


def restamp_manual_document_entry(
    gel: dict | None,
    document_reference: str | None = None,
) -> dict[str, Any]:
    """Conserve les valeurs. entry_mode = saisie ; source_reference = document réel."""
    out = persistable_gel_inputs(gel)
    override = str(document_reference or "").strip()
    if _is_placeholder_source_reference(override):
        override = ""
    for key, unit in GEL_FIELD_UNITS.items():
        value = traced_num(out.get(key))
        if value is None:
            continue
        kind = "external_calculation" if key == "ia_etude" else "document_reference"
        prev = out.get(key)
        prev_ref = prev.get("source_reference") if isinstance(prev, dict) else ""
        ref = override or ("" if _is_placeholder_source_reference(prev_ref) else str(prev_ref or "").strip())
        stamped = traced(value, unit, source_type=kind, source_reference=ref)
        stamped["entry_mode"] = "manual_user_entry"
        out[key] = stamped
    out["entry_mode"] = "manual_user_entry"
    if override:
        out["source_reference"] = override
    elif _is_placeholder_source_reference(out.get("source_reference")):
        out["source_reference"] = ""
    return out


def migrate_structure_thermal_if_matches(gel: dict | None, layers: list[dict] | None) -> dict[str, Any]:
    out = persistable_gel_inputs(gel)
    if structure_matches_note_thermal(layers):
        out["thermal_layers_mode"] = THERMAL_MODE_STRUCTURE
        out.pop("thermal_layers", None)
    return persistable_gel_inputs(out)


def reproduce_ia_from_gel_snapshot(snapshot: dict | None) -> dict[str, Any]:
    """Rejoue QPF / It / IS / IA depuis le snapshot figé.

    Sans version enregistrée, la formule historique est rejouée.
    Une version H.9 rejoue l'équation H.9 avec les aG et bG figés.
    """
    snap = snapshot or {}
    an = traced_num(snap.get("an"))
    hn = traced_num(snap.get("hn_m"))
    if an is None or hn is None:
        raise ValueError("Snapshot gel incomplet : An ou hn manquant.")
    qng = compute_qng(an=an, hn_m=hn)
    qg = traced_num(snap.get("qg")) or 0.0
    qm = traced_num(snap.get("qm")) or 0.0
    qpf = float(qng["value"]) + qg + qm
    version = str(snap.get("methode_simplifiee") or G10_METHOD_VERSION)
    layers = []
    for layer in snap.get("thermal_layers") or []:
        row = dict(layer)
        row["epaisseur_m"] = _thermal_thickness_m(layer)
        layers.append(row)
    played = compute_ia_simplifiee(qpf=qpf, thermal_layers=layers, methode=version)
    return {
        "Qng": qng["value"],
        "QPF": qpf,
        "It": played["It"]["value"],
        "IS": played["IS"]["value"],
        "IA": played["IA"]["value"],
        "methode_version": played["methode_version"],
    }
