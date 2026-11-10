"""
Calculs réglementaires type méthode française / NF P98-086 (Etape 1).

Ce module calcule :
- NPL (trafic cumulé) et NE = CAM × NPL
- valeurs admissibles εt (couches bitumineuses) et εz (plateforme / GNT)

Il ne calcule PAS encore les sollicitations mécaniques (εt_calc, εz_calc) :
cela relève de l'Etape 2 (modèle multicouche).

Références : NF P98-086, documentation Alizé2 (formules VA), guides pédagogiques.
Aucun paramètre matériau n'est inventé ici. E / Eθ / E10 / ε6 / b / kc / SN
viennent uniquement des inputs explicites (couche ou snapshot du calcul).
Le catalogue réutilisable vit en DB (`alize_material_properties`) et n'est
jamais lu par ce service.
"""

from __future__ import annotations

import math
from typing import Any

from app.services.alize_input_policy import (
    FATIGUE_INPUT_FIELDS,
    build_input_snapshot,
    is_orphaned_entry,
    material_snapshot,
    missing_input_labels,
    missing_required,
    non_calculable_message,
    resolve_explicit_field,
    sanitize_materiaux,
    validate_fatigue_inputs,
)
from app.services.alize_material_catalog import NF_P98_086_2019_DOC_DEBT

# Alias d'identité matériau uniquement. Aucun E / ε6 / b / kc / SN n'est inventé.
MATERIAL_IDENTITY_ALIASES = {
    "EMECLASSE2": "EME2",
}

# Tableau C.2 — NF P98-086:2019. Les bandes numériques sont celles déjà programmées.
# La classe PF (tableau C.1) n'est qu'un raccourci : chaque classe tient dans une seule bande de ks.
# PF1 [20, 50) → 1/1,2 ; PF2 [50, 80) → 1/1,1 ; PF2qs [80, 120) → 1/1,065 ;
# PF3 [120, 200) et PF4 ≥ 200 → 1. L'E conventionnel est la borne basse de la classe.
KS_RULESET_NF_P98_086 = {
    "id": "NF_P98_086_2019_C2",
    "source": "NF P98-086:2019 Annexe C.2 Tableau C.2",
    "table": "C.2",
    "status": "verified_against_NF_P98_086_2019_C2",
    "status_2011": "same_bands_as_former_D2_reading",
    "edition_2019": "verified_against_NF_P98_086_2019",
    "doc_debt": NF_P98_086_2019_DOC_DEBT,
    "applies_to": "εt (fatigue) de la couche liée reposant sur la plate-forme",
    "level": "plateforme support de chaussée (tête de couche de forme) — pas l'arase",
    "by_E_bands": (
        {"e_max": 50.0, "inclusive_max": False, "ks": 1.0 / 1.2, "label": "E < 50 MPa"},
        {"e_max": 80.0, "inclusive_max": False, "ks": 1.0 / 1.1, "label": "50 ≤ E < 80 MPa"},
        {"e_max": 120.0, "inclusive_max": False, "ks": 1.0 / 1.065, "label": "80 ≤ E < 120 MPa"},
        {"e_max": None, "inclusive_max": True, "ks": 1.0, "label": "E ≥ 120 MPa"},
    ),
    "by_classe": {
        "PF1": {"E_conventionnel_mpa": 20.0},
        "PF2": {"E_conventionnel_mpa": 50.0},
        "PF2+": {"E_conventionnel_mpa": 80.0},
        "PF2QS": {"E_conventionnel_mpa": 80.0},
        "PF3": {"E_conventionnel_mpa": 120.0},
        "PF4": {"E_conventionnel_mpa": 200.0},
    },
    "note": (
        "C.2 = bandes de module du matériau non lié immédiatement sous la couche liée, "
        "ou de la portance de plateforme si la couche liée repose sur la couche de forme. "
        "Classe PF → E conventionnel (20/50/80/120/200), borne basse du tableau C.1, "
        "puis bande C.2. PF2+ reste l'alias historique de PF2qs = 80 MPa, jamais PF2 = 50 MPa."
    ),
}
KS_RULESET_NF_P98_086_2019 = KS_RULESET_NF_P98_086

# Alias de lecture (dérivé du ruleset — ne pas dupliquer des valeurs ailleurs)
def _ks_value_for_e(e: float, rules: dict | None = None) -> tuple[float, str]:
    rules = rules or KS_RULESET_NF_P98_086
    m = float(e)
    for band in rules.get("by_E_bands") or []:
        e_max = band.get("e_max")
        ks = float(band["ks"])
        label = str(band.get("label") or "")
        if e_max is None:
            return ks, label
        if m < float(e_max) or (band.get("inclusive_max") and m <= float(e_max)):
            return ks, label
    return 1.0, "E ≥ 120 MPa"


KS_BY_PF = {
    k: _ks_value_for_e(v["E_conventionnel_mpa"])[0]
    for k, v in KS_RULESET_NF_P98_086["by_classe"].items()
}
KS_D2_BANDS = tuple(
    (
        float("inf") if b["e_max"] is None else b["e_max"],
        b["ks"],
        b["label"],
    )
    for b in KS_RULESET_NF_P98_086["by_E_bands"]
)

STRUCTURAL_FATIGUE_ROLES = frozenset({"assise", "couche_unique"})
CATALOGUE_ACCEPT_SOURCES = frozenset({"catalogue_accepte", "catalog_accepted", "classe_acceptee"})

# Module d'Young E (MPa) typique par classe PF — entrée du modèle élastique.
# Distinct de EV2 (essai à la plaque / réception chantier).
PF_YOUNG_BY_CLASSE = {
    "PF1": 20.0,
    "PF2": 50.0,
    "PF2+": 80.0,
    "PF2QS": 80.0,
    "PF3": 120.0,
    "PF4": 200.0,
}
PF2_PLUS_FAMILY = frozenset({"PF2+", "PF2QS"})
PF2_PLUS_DEFAULT_MPA = 80.0

# Ordre de grandeur courant EV2 (plaque) → E Young de calcul.
# Surchargeable via platform.ev2_to_e_factor. Ce n'est PAS une constante NF ;
# l'ingénieur doit valider / saisir module_pf explicitement dès que possible.
DEFAULT_EV2_TO_E_FACTOR = 2.0


def _pf_classe_key(raw: Any) -> str:
    """Classe PF canonique. PF2+ n'est PAS PF2 : même défaut que PF2QS, 80 MPa."""
    compact = _norm_code(raw).replace("-", "").replace("_", "")
    plus = compact.replace("+", "PLUS")
    if plus == "PF2PLUS" or compact in {"PF2+", "PF2PLUS"}:
        return "PF2+"
    classe = plus
    if classe in {"PF1", "PF2", "PF2QS", "PF3", "PF4"}:
        return classe
    if classe.startswith("PF"):
        for key in ("PF4", "PF3", "PF2QS", "PF1"):
            if classe.startswith(key):
                return key
        if classe == "PF2":
            return "PF2"
    return classe


def _recognized_pf_classe_key(raw: Any) -> str | None:
    key = _pf_classe_key(raw)
    if key in KS_RULESET_NF_P98_086.get("by_classe") or key in PF_YOUNG_BY_CLASSE:
        return key
    return None


def extract_platform_levels(platform: dict | None = None) -> dict[str, Any]:
    """Cinq notions distinctes : arase.E, couche de forme, plateforme, classe PF, EV2.

    Aliases deprecated (lecture seule, ne plus écrire) :
    - module_pf → arase.E
    - classe_visee → classe_plateforme_visee
    - plateforme.ev2_objectif → EV2_objectif
    """
    platform = platform or {}
    arase = platform.get("arase") if isinstance(platform.get("arase"), dict) else {}
    pf = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    forme = platform.get("couche_de_forme") if isinstance(platform.get("couche_de_forme"), dict) else {}
    arase_e = _num(
        arase.get("E")
        if arase.get("E") not in (None, "")
        else arase.get("module") if arase.get("module") not in (None, "") else platform.get("module_pf")
    )
    canonical = pf.get("classe_plateforme")
    if canonical in (None, ""):
        canonical = platform.get("classe_plateforme")
    canonical = canonical if canonical not in (None, "") else None
    legacy_raw = None
    classe_source = "explicit" if canonical else None
    if canonical is None:
        legacy_raw = pf.get("classe") if pf.get("classe") not in (None, "") else platform.get("classe")
        recognized = _recognized_pf_classe_key(legacy_raw) if legacy_raw not in (None, "") else None
        if recognized:
            canonical = recognized
            classe_source = "legacy_alias"
        elif legacy_raw not in (None, ""):
            classe_source = "unrecognized"
    elif not _recognized_pf_classe_key(canonical):
        classe_source = "unrecognized"
    return {
        "arase": arase,
        "arase_E": arase_e,
        "couche_de_forme": forme,
        "plateforme": pf,
        "classe_plateforme": canonical,
        "classe_plateforme_source": classe_source,
        "legacy_classe_raw": legacy_raw,
        "classe_plateforme_visee": (
            pf.get("classe_plateforme_visee")
            or pf.get("classe_visee")
            or platform.get("classe_visee")
            or None
        ),
        "tete_plateforme": pf.get("tete_plateforme") or pf.get("niveau") or None,
        "EV2_plateforme": _num(pf.get("EV2_plateforme") if pf.get("EV2_plateforme") not in (None, "") else pf.get("EV2_plateforme_mesure")),
        "EV2_plateforme_mesure": _num(pf.get("EV2_plateforme_mesure") if pf.get("EV2_plateforme_mesure") not in (None, "") else pf.get("EV2_plateforme")),
        "EV2_objectif": _num(pf.get("EV2_objectif") if pf.get("EV2_objectif") not in (None, "") else pf.get("ev2_objectif")),
        "module_plateforme_calcul": _num(
            pf.get("module_plateforme_calcul")
            if pf.get("module_plateforme_calcul") not in (None, "")
            else platform.get("module_plateforme_calcul")
        ),
    }


def resolve_platform_young_e(
    platform: dict | None = None,
    halfspace: dict | None = None,
) -> dict[str, Any]:
    """
    Résout le module d'Young E (MPa) du demi-espace (arase / support).

    Distinction :
    - arase.module / module_pf : E Young du demi-espace (calcul Burmister)
    - plateforme.classe_visee : classe PF en tête de forme (objectif chantier)
    - ev2 : plaque / réception — n'est pas E Young

    La classe PF visée ne remplace jamais un E d'arase explicite.
    Le catalogue (PF2→50, PF3→120…) n'est appliqué qu'après acceptation explicite.
    Exception : une classe de calcul PF2+ ou PF2QS sans module explicite prend
    E = 80 MPa. Une valeur d'ingénieur différente remplace ce défaut, sans
    renommer la classe, et ks suit alors la bande de module retenue.
    """
    platform = platform or {}
    halfspace = halfspace or {}
    levels = extract_platform_levels(platform)
    arase = levels["arase"]
    source = str(platform.get("module_source") or arase.get("module_source") or "auto").strip().lower()
    factor = _num(platform.get("ev2_to_e_factor"), DEFAULT_EV2_TO_E_FACTOR) or DEFAULT_EV2_TO_E_FACTOR
    ev2 = _num(platform.get("ev2") if platform.get("ev2") not in (None, "") else platform.get("ev2_mpa"))
    module_plat = levels["arase_E"]
    module_hs = _num(halfspace.get("module"))
    classe_visee = levels["classe_plateforme_visee"]
    classe_raw = platform.get("classe") or levels["classe_plateforme"] or ""
    classe_key = _pf_classe_key(classe_raw)
    calc_family = classe_key if classe_key in PF2_PLUS_FAMILY else ""
    proposed = PF_YOUNG_BY_CLASSE.get(_pf_classe_key(classe_visee or classe_raw))

    warnings: list[str] = []

    def _pack(e: float, origin: str, *, used_catalogue: bool = False) -> dict[str, Any]:
        out = {
            "E": float(e),
            "origin": origin,
            "ev2": ev2,
            "factor": float(factor),
            "classe": classe_raw or None,
            "classe_visee": classe_visee,
            "classe_plateforme": levels["classe_plateforme"],
            "classe_plateforme_visee": classe_visee,
            "module_plateforme_calcul": levels["module_plateforme_calcul"],
            "EV2_plateforme": levels["EV2_plateforme"],
            "EV2_objectif": levels["EV2_objectif"],
            "E_catalogue_propose": proposed,
            "used_catalogue": used_catalogue,
            "warnings": warnings,
        }
        if ev2 is not None and abs(float(e) - float(ev2)) < 0.51:
            warnings.append(
                "E de calcul ≈ EV2 : l'EV2 (plaque) n'est pas un module d'Young. "
                "Vérifier le module d'arase (catalogue PF ou E ≈ 2×EV2)."
            )
            out["warnings"] = list(warnings)
        if classe_visee and proposed is not None and abs(float(e) - float(proposed)) > 0.51:
            warnings.append(
                f"E arase = {e:g} MPa distinct du module conventionnel "
                f"{_pf_classe_key(classe_visee)} = {proposed:g} MPa. L'arase n'est pas écrasée."
            )
            out["warnings"] = list(warnings)
        if calc_family:
            diverges = abs(float(e) - PF2_PLUS_DEFAULT_MPA) > 0.51
            out["pf2_family_key"] = calc_family
            out["platform_E_unit"] = "MPa"
            if diverges:
                warnings.append(
                    f"E retenu {float(e):g} MPa diffère du défaut {calc_family} = "
                    f"{PF2_PLUS_DEFAULT_MPA:g} MPa. La classe n'est pas renommée. "
                    "ks suit la bande du module retenu."
                )
                out["platform_E_status"] = "override_ingenieur"
                out["platform_E_source_type"] = "engineer_override"
                out["platform_E_source_reference"] = "saisie ingénieur"
            elif str(origin).startswith("default"):
                out["platform_E_status"] = "default"
                out["platform_E_source_type"] = "default_classe"
                out["platform_E_source_reference"] = "PF2+/PF2QS"
            else:
                out["platform_E_status"] = "explicit"
                out["platform_E_source_type"] = "explicit"
                out["platform_E_source_reference"] = origin
            out["warnings"] = list(warnings)
        return out

    if source in {"from_ev2", "ev2"}:
        if ev2 is None:
            raise ValueError("module_source=from_ev2 sans EV2 (MPa). Pas de repli automatique.")
        return _pack(float(ev2) * float(factor), f"E={factor:g}×EV2")

    if module_plat is not None:
        origin = "arase.E" if arase.get("E") not in (None, "") else (
            "arase.module" if arase.get("module") not in (None, "") else "module_pf"
        )
        if source in {"explicit", "manuel", "catalog", "catalogue", "classe"} | CATALOGUE_ACCEPT_SOURCES:
            origin = f"{origin} ({source})"
        return _pack(float(module_plat), origin, used_catalogue=source in CATALOGUE_ACCEPT_SOURCES)

    if module_hs is not None:
        return _pack(float(module_hs), "couche arase / plateforme")

    if calc_family:
        engineer_e = levels["module_plateforme_calcul"]
        if engineer_e is not None:
            return _pack(float(engineer_e), "module_plateforme_calcul (saisie ingénieur)")
        return _pack(PF2_PLUS_DEFAULT_MPA, "default classe PF2+/PF2QS")

    if source in CATALOGUE_ACCEPT_SOURCES:
        key = classe_key if classe_key in PF_YOUNG_BY_CLASSE else _pf_classe_key(classe_visee)
        if key in PF_YOUNG_BY_CLASSE:
            return _pack(PF_YOUNG_BY_CLASSE[key], f"catalogue {key} (accepté)", used_catalogue=True)

    if classe_key in PF_YOUNG_BY_CLASSE or (classe_visee and proposed is not None):
        key = classe_key if classe_key in PF_YOUNG_BY_CLASSE else _pf_classe_key(classe_visee)
        e_prop = PF_YOUNG_BY_CLASSE[key]
        raise ValueError(
            f"Classe {key} : E catalogue proposé = {e_prop:g} MPa (NF P98-086 / GTR), "
            "non appliqué. Accepter explicitement la valeur catalogue ou saisir le module d'arase. "
            "Pas d'application automatique."
        )

    if ev2 is not None:
        raise ValueError(
            f"EV2={ev2:g} MPa saisi sans module Young. "
            "Saisir le module d'arase ou choisir explicitement E = k×EV2. Pas d'application automatique de 2×EV2."
        )

    raise ValueError(
        "Module E de l'arase manquant (unité : MPa). "
        "Saisir module_pf / arase.module, ou accepter une classe PF (catalogue). Pas de défaut 50 MPa."
    )

# Coefficient c (m^-1) reliant variation d'épaisseur → variation de déformation
C_THICKNESS = 2.0

# Tableau 1 — u de la loi normale centrée réduite (Éq. 12). Signe négatif pour r < 50 %.
RISK_U = {
    1: -2.326,
    2: -2.054,
    5: -1.645,
    10: -1.282,
    12: -1.175,
    15: -1.036,
    20: -0.842,
    25: -0.674,
    30: -0.524,
    50: 0.0,
}


def _num(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _norm_code(value: Any) -> str:
    return str(value or "").strip().upper().replace(" ", "")


def compute_npl(
    *,
    mja_pl: float | None,
    croissance_pct: float | None,
    duree_ans: float | None,
    progression: str = "geometrique",
) -> float | None:
    if mja_pl is None or duree_ans is None or mja_pl < 0 or duree_ans <= 0:
        return None
    tau = (croissance_pct or 0.0) / 100.0
    mode = (progression or "geometrique").strip().lower()
    if mode.startswith("null") or mode in {"nulle", "aucune", "zero", "zéro"}:
        return mja_pl * 365.0 * duree_ans
    if mode.startswith("arith"):
        return mja_pl * 365.0 * duree_ans * (1.0 + ((duree_ans - 1.0) * tau) / 2.0)
    if abs(tau) < 1e-12:
        return mja_pl * 365.0 * duree_ans
    return mja_pl * 365.0 * ((math.pow(1.0 + tau, duree_ans) - 1.0) / tau)


def compute_ne(*, npl: float | None, cam: float | None) -> float | None:
    if npl is None or cam is None:
        return None
    return npl * cam


def risk_u(risque_pct: float | None) -> float:
    if risque_pct is None:
        raise ValueError("Risque absent (unité : %). Pas de défaut 5 %.")
    r = float(risque_pct)
    # interpolation simple sur les bornes connues
    keys = sorted(RISK_U.keys())
    if r <= keys[0]:
        return RISK_U[keys[0]]
    if r >= keys[-1]:
        return RISK_U[keys[-1]]
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a <= r <= b:
            t = (r - a) / (b - a)
            return RISK_U[a] * (1 - t) + RISK_U[b] * t
    return RISK_U[5]


# Équation D.3 — Sh sur l'épaisseur totale h de l'assise bitumineuse, en mètres.
SH_RULESET = {
    "id": "NF_P98_086_2019_D3",
    "source_reference": "NF P98-086:2019 Annexe D.3.1.1 Équation D.3",
    "version": "NF_P98_086_2019_D3",
    "status": "verified_against_NF_P98_086_2019",
    "h_low_m": 0.10,
    "h_high_m": 0.15,
    "sh_low_m": 0.010,
    "sh_high_m": 0.025,
    "slope": 0.30,
    "reglage_pf2qs_m": 0.015,
}


def resolve_sh_kind(
    *,
    layer: dict | None = None,
    fonction_structurale: str | None = None,
    material_family: str | None = None,
) -> str:
    """Conservé pour les appelants. Sh ne dépend plus du rôle : h est l'assise totale."""
    del material_family
    role = str(fonction_structurale or "").strip().lower().replace(" ", "_")
    if not role and layer:
        role = resolve_fonction_structurale(layer)
    return role or "assise"


def compute_sh_detail(
    *,
    epaisseur_m: float | None,
    layer: dict | None = None,
    fonction_structurale: str | None = None,
    material_family: str | None = None,
    materiau: str = "",
    reglage_pf2qs: bool | None = None,
) -> dict[str, Any]:
    """Sh (m) par l'équation D.3. h est l'épaisseur totale de l'assise, pas une couche isolée.

    L'exception PF2qs réglée à ±0,015 m (Sh = 0,015 m) n'est appliquée que si
    `reglage_pf2qs` est explicitement vrai. La classe de plateforme ne la déclenche pas.
    """
    del materiau
    h = float(epaisseur_m or 0.0)
    low = float(SH_RULESET["h_low_m"])
    high = float(SH_RULESET["h_high_m"])
    if reglage_pf2qs is True:
        value = float(SH_RULESET["reglage_pf2qs_m"])
        formule = "Sh = 0,015 m — PF2qs minimum et réglage ±0,015 m, choix explicite"
        status = "explicit_exception_pf2qs"
        branche = "reglage_pf2qs"
    elif h <= 0:
        value = 0.0
        formule = "h absent"
        status = "missing_h"
        branche = "absent"
    elif h <= low:
        value = float(SH_RULESET["sh_low_m"])
        formule = "Sh = 0,010 m si h ≤ 0,10 m"
        status = SH_RULESET["status"]
        branche = "h_le_0.10"
    elif h < high:
        value = float(SH_RULESET["sh_low_m"]) + float(SH_RULESET["slope"]) * (h - low)
        formule = "Sh = 0,010 + 0,30×(h − 0,10) si 0,10 < h < 0,15 m"
        status = SH_RULESET["status"]
        branche = "h_entre_0.10_et_0.15"
    else:
        value = float(SH_RULESET["sh_high_m"])
        formule = "Sh = 0,025 m si h ≥ 0,15 m"
        status = SH_RULESET["status"]
        branche = "h_ge_0.15"
    return {
        "value": value,
        "formule": formule,
        "source": SH_RULESET["source_reference"],
        "source_reference": SH_RULESET["source_reference"],
        "ruleset_id": SH_RULESET["id"],
        "ruleset_version": SH_RULESET["version"],
        "status": status,
        "kind": branche,
        "fonction_structurale": fonction_structurale or (resolve_fonction_structurale(layer) if layer else ""),
        "material_family": material_family or (layer or {}).get("famille") or (layer or {}).get("material_family") or "",
        "epaisseur_m": h,
        "reglage_pf2qs": reglage_pf2qs is True,
    }


def compute_sh_m(
    *,
    epaisseur_m: float | None,
    materiau: str = "",
    layer: dict | None = None,
    fonction_structurale: str | None = None,
    material_family: str | None = None,
    reglage_pf2qs: bool | None = None,
) -> float:
    """Écart-type d'épaisseur Sh (m), équation D.3. h = épaisseur totale de l'assise."""
    return float(
        compute_sh_detail(
            epaisseur_m=epaisseur_m,
            layer=layer,
            fonction_structurale=fonction_structurale,
            material_family=material_family,
            materiau=materiau,
            reglage_pf2qs=reglage_pf2qs,
        )["value"]
    )


def compute_delta(*, sn: float, b: float, sh_m: float, c: float = C_THICKNESS) -> float:
    """δ = √(SN² + (c·Sh / |b|)²) — NF P98-086 Éq. 4."""
    b_abs = abs(float(b)) or 1e-9
    return math.sqrt(max(sn, 0.0) ** 2 + (c * max(sh_m, 0.0) / b_abs) ** 2)


def compute_kr(
    *,
    risque_pct: float | None,
    b: float,
    sn: float,
    sh_m: float = 0.0,
    c: float = C_THICKNESS,
) -> float:
    """kr = 10^(-u·b·δ), équation 11.

    u est signé (tableau 1 : −1,282 à 10 %). b est négatif.
    Avec ces deux signes, −u·b·δ est négatif et kr ≤ 1, comme l'ancienne
    écriture 10^(-|u|·|b|·δ).
    """
    if b >= 0 or b <= -1:
        raise ValueError("b hors intervalle normatif −1 < b < 0 (Éq. 11).")
    u = risk_u(risque_pct)
    delta = compute_delta(sn=sn, b=b, sh_m=sh_m, c=c)
    return 10.0 ** (-u * b * delta)


def ks_for_platform(
    *,
    classe_plateforme: str | None = None,
    module_plateforme_calcul: float | None = None,
    rule_set: dict | None = None,
) -> dict[str, Any]:
    """
    ks — jamais arase.E, EV2, Eeq, ni classe seulement visée.

    Entrée canonique = bandes E du Tableau C.2 (2019).
    classe_plateforme : raccourci via E conventionnel de la classe (20/50/80/120/200).
    Quand la couche liée ne repose pas directement sur la forme, l'appelant passe
    le module de la couche non liée immédiatement sous-jacente, sans classe PF.
    """
    rules = rule_set or KS_RULESET_NF_P98_086
    key = _pf_classe_key(classe_plateforme)
    by_classe = rules.get("by_classe") or {}
    m = _num(module_plateforme_calcul)
    conflict = None

    def _pack(ks: float, label: str, ks_input: str) -> dict[str, Any]:
        out = {
            "ks": ks,
            "ks_source": rules.get("source"),
            "ks_table": rules.get("table"),
            "ks_status": rules.get("status"),
            "ks_edition_2019": rules.get("edition_2019"),
            "ks_rule": f"Tableau {rules.get('table')} — {label}",
            "ks_input": ks_input,
            "rule_set_id": rules.get("id"),
        }
        if conflict:
            out["ks_conflict"] = conflict
        return out

    if key in by_classe:
        e_conv = _num(by_classe[key].get("E_conventionnel_mpa"))
        if e_conv is None:
            e_conv = PF_YOUNG_BY_CLASSE.get(key)
        if e_conv is not None:
            ks_c, label_c = _ks_value_for_e(e_conv, rules)
            if m is not None:
                ks_m, label_m = _ks_value_for_e(m, rules)
                if abs(ks_c - ks_m) > 1e-9:
                    conflict = (
                        f"classe {key} (E conv. {e_conv:g} MPa → {label_c}) "
                        f"≠ module_plateforme_calcul={m:g} MPa ({label_m}). "
                        "Classe de calcul retenue."
                    )
            return _pack(
                ks_c,
                f"classe {key} via E conv. {e_conv:g} MPa ({label_c})",
                f"classe_plateforme={key}",
            )

    if m is None:
        return {
            "ks": None,
            "ks_source": rules.get("source"),
            "ks_table": rules.get("table"),
            "ks_status": rules.get("status"),
            "ks_edition_2019": rules.get("edition_2019"),
            "ks_rule": None,
            "ks_input": None,
            "rule_set_id": rules.get("id"),
        }

    ks_e, label_e = _ks_value_for_e(m, rules)
    return _pack(
        ks_e,
        f"{label_e} (module_plateforme_calcul, pas une classe PF déduite, pas arase.E)",
        f"module_plateforme_calcul={m:g} MPa",
    )


def _material_identity_alias(materiau: str) -> str | None:
    raw = " ".join(str(materiau or "").upper().split())
    code = _norm_code(materiau)
    if "EME CLASSE 2" in raw or code.startswith("EMECLASSE2"):
        return "EME2"
    for alias, canon in MATERIAL_IDENTITY_ALIASES.items():
        if code == alias or code.startswith(alias):
            return canon
    return None


def material_params(materiau: str, layer: dict | None = None, params: dict | None = None) -> dict[str, Any]:
    """Lit uniquement les inputs explicites. E mécanique ≠ Eθ ≠ E10. Ignore les clés orphaned."""
    layer = layer or {}
    layer_for_keys = dict(layer)
    if not layer_for_keys.get("materiau"):
        layer_for_keys["materiau"] = materiau
    params = sanitize_materiaux(params, [layer_for_keys])
    code = _norm_code(materiau)
    identity = _material_identity_alias(materiau)
    snap = material_snapshot(params, materiau, layer.get("material_id"), code, identity)
    sources: dict[str, Any] = {}
    out: dict[str, Any] = {
        "e_mecanique": _num(layer.get("module")),
        "_sources": sources,
    }
    if identity:
        out["identite"] = identity
        out["_identity_only"] = True
    for field in FATIGUE_INPUT_FIELDS:
        resolved = resolve_explicit_field(field, layer=layer, snapshot=snap)
        out[field] = resolved["value"]
        sources[field] = {
            "source_type": resolved["source_type"],
            "source_reference": resolved["source_reference"],
            "source_version": resolved["source_version"],
            "entry_mode": resolved["entry_mode"],
            "status": resolved["status"],
            "chosen_via": resolved["chosen_via"],
        }
    missing = missing_required(out, FATIGUE_INPUT_FIELDS)
    out["_fatigue_complete"] = not missing
    out["_missing"] = missing
    out["_missing_labels"] = missing_input_labels(missing)
    out["_hors_catalogue"] = not bool(snap) and not identity
    return out


def resolve_fonction_structurale(layer: dict | None) -> str:
    layer = layer or {}
    explicit = str(layer.get("fonction_structurale") or "").strip().lower().replace(" ", "_")
    if explicit:
        return explicit
    fn = str(layer.get("fonction") or "").strip().lower()
    mapping = {
        "roulement": "roulement",
        "liaison": "liaison",
        "assise": "assise",
        "assise granulaire": "autre",
        "fondation": "fondation",
        "forme": "autre",
        "réglage": "autre",
        "reglage": "autre",
        "plateforme": "non_structural",
        "arase": "non_structural",
        "sous-couche mâchefer homogène": "autre",
        "sous-couche machefer homogene": "autre",
        "couche_unique": "couche_unique",
    }
    if fn in mapping:
        return mapping[fn]
    if "roulement" in fn:
        return "roulement"
    if "liaison" in fn:
        return "liaison"
    if "fondation" in fn:
        return "fondation"
    if "assise" in fn:
        return "assise"
    if layer.get("assise"):
        return "assise"
    return "autre"


def fatigue_role_applies(layer: dict | None) -> bool:
    if not layer or not is_bituminous_layer(layer):
        return False
    return resolve_fonction_structurale(layer) in STRUCTURAL_FATIGUE_ROLES


def fatigue_check_status(layer: dict | None) -> dict[str, Any]:
    """Obligatoire, non applicable, ou impossible. N'invente aucun paramètre d'essai."""
    layer = layer or {}
    if not is_bituminous_layer(layer):
        return {
            "statut": "non_applicable",
            "reference": "NF P98-086:2019 §5.1",
            "motif": "La fatigue en déformation εt vise les couches bitumineuses.",
        }
    role = resolve_fonction_structurale(layer)
    if role in {"roulement", "liaison"}:
        return {
            "statut": "non_applicable",
            "reference": "NF P98-086:2019 annexe D.3.4",
            "motif": (
                "La méthode ne vérifie pas en fatigue les couches de roulement et de liaison. "
                "Les caractéristiques d'essai absentes de la fiche produit ne sont pas complétées."
            ),
        }
    if role not in STRUCTURAL_FATIGUE_ROLES:
        return {
            "statut": "non_applicable",
            "reference": "NF P98-086:2019 §8.4.2",
            "motif": "La fatigue εt est exigée à la base des couches bitumineuses d'assise, pas pour ce rôle.",
        }
    return {
        "statut": "obligatoire",
        "reference": "NF P98-086:2019 §8.4.2 et équation 7",
        "motif": "Assise ou couche unique bitumineuse : εt admissible exigée si les paramètres sont justifiés.",
    }


def assise_bitumineuse_h_m(layers: list[dict] | None) -> float | None:
    """Somme des épaisseurs (m) des couches bitumineuses d'assise. Le roulement n'entre pas."""
    total_cm = 0.0
    found = False
    for item in layers or []:
        if not is_bituminous_layer(item):
            continue
        if resolve_fonction_structurale(item) not in STRUCTURAL_FATIGUE_ROLES:
            continue
        ep = _num(item.get("epaisseur"))
        if ep and ep > 0:
            total_cm += ep
            found = True
    if not found:
        return None
    return total_cm / 100.0


def compute_eps_t_adm(
    *,
    ne: float,
    materiau: str,
    layer: dict | None = None,
    params: dict | None = None,
    risque_pct: float | None = None,
    platform_classe: str | None = None,
    platform_module: float | None = None,
    layers: list[dict] | None = None,
    apply_ks: bool | None = None,
) -> dict[str, Any]:
    layer = layer or {}
    from app.services.alize_material_catalog import prepare_characterization

    layer, char_notes = prepare_characterization(layer, params, materiau)
    conf = material_params(materiau, layer, params)
    missing = list(conf.get("_missing") or missing_required(conf, FATIGUE_INPUT_FIELDS))
    if missing:
        extra = ""
        if "e10" in missing or "e_theta" in missing:
            extra = " kθ = NON CALCULABLE (E10 et Eθ doivent être saisis indépendamment)."
        raise ValueError(non_calculable_message("FATIGUE", missing) + extra)
    sources = conf.get("_sources") or {}
    eps6 = conf["eps6"]
    b = conf["b"]
    kc = conf["kc"]
    sn = conf["sn"]
    e10 = conf["e10"]
    e_theta = conf["e_theta"]
    if e10 is None or e_theta is None or e_theta == 0:
        raise ValueError(
            non_calculable_message("FATIGUE", ["e10", "e_theta"])
            + " kθ = NON CALCULABLE. E mécanique n'est pas un repli."
        )
    ktheta = math.sqrt(e10 / e_theta)

    h_assise = assise_bitumineuse_h_m(layers)
    if h_assise is not None:
        ep_m = h_assise
    else:
        ep_cm = _num(layer.get("epaisseur"))
        if ep_cm is not None and ep_cm > 0:
            ep_m = ep_cm / 100.0
        else:
            h_cm = _num((params or {}).get("h_assise_cm"), 0.0) or 0.0
            ep_m = h_cm / 100.0
    sh_info = compute_sh_detail(
        epaisseur_m=ep_m,
        layer=layer,
        fonction_structurale=layer.get("fonction_structurale"),
        material_family=layer.get("famille") or layer.get("material_family"),
        reglage_pf2qs=(params or {}).get("sh_reglage_pf2qs") is True,
    )
    sh_m = float(sh_info["value"])
    overrides = ((params or {}).get("materiaux") or {}).get(materiau) or ((params or {}).get("materiaux") or {}).get(_norm_code(materiau)) or {}
    if is_orphaned_entry(overrides):
        overrides = {}
    if overrides.get("sh") not in (None, ""):
        sh_m = float(overrides["sh"])
        sh_info = {**sh_info, "value": sh_m, "status": "user_override"}
    if overrides.get("sn") not in (None, "") and not is_orphaned_entry(overrides):
        sn = float(overrides["sn"])

    delta = compute_delta(sn=sn, b=b, sh_m=sh_m)
    kr = compute_kr(risque_pct=risque_pct, b=b, sn=sn, sh_m=sh_m)
    rests_on_pf = apply_ks if apply_ks is not None else (
        ks_applies_to_layer(layers, layer) if layers else True
    )
    if rests_on_pf:
        support = unbound_support_below(layers, layer) if layers else None
        if support is not None:
            ks_info = ks_for_platform(module_plateforme_calcul=_num(support.get("module")))
            ks_info["ks_support"] = "couche_non_liee_immediate"
            ks_info["ks_support_materiau"] = support.get("materiau")
            if _num(support.get("module")) is None:
                ks_info["ks"] = None
                ks_info["ks_rule"] = (
                    "ks non calculable : module de la couche non liée immédiatement sous-jacente absent. "
                    "Pas de repli sur la classe de plateforme."
                )
        else:
            ks_info = ks_for_platform(
                classe_plateforme=platform_classe,
                module_plateforme_calcul=platform_module,
            )
        ks = ks_info.get("ks")
        if ks is None:
            raise ValueError(
                "VERIFICATION FATIGUE NON CALCULABLE — ks absent "
                "(module de la couche non liée sous-jacente, ou classe PF / module de la forme, "
                "NF P98-086:2019 Tableau C.2). Pas de ks inventé."
            )
    else:
        ks = 1.0
        ks_info = {
            "ks": 1.0,
            "ks_source": KS_RULESET_NF_P98_086.get("source"),
            "ks_table": "C.2",
            "ks_status": KS_RULESET_NF_P98_086.get("status"),
            "ks_rule": "couche non reposant sur le support non lié — ks = 1",
            "ks_input": "ks=1 (hors C.2 : n'affecte que la couche liée sur le support non lié)",
            "rule_set_id": KS_RULESET_NF_P98_086.get("id"),
        }
    ratio = max(ne, 1.0) / 1_000_000.0
    eps_adm = eps6 * (ratio ** b) * kc * kr * ks * ktheta
    out = {
        "valeur_admissible": eps_adm,
        "unite": "µdéf",
        "details": {
            "eps6": eps6,
            "b": b,
            "kc": kc,
            "kr": kr,
            "ks": ks,
            "ks_source": ks_info.get("ks_source"),
            "ks_table": ks_info.get("ks_table"),
            "ks_status": ks_info.get("ks_status"),
            "ks_rule": ks_info.get("ks_rule"),
            "ks_input": ks_info.get("ks_input"),
            "ks_support": ks_info.get("ks_support"),
            "ks_support_materiau": ks_info.get("ks_support_materiau"),
            "ktheta": ktheta,
            "sn": sn,
            "sh_m": sh_m,
            "sh_formule": sh_info.get("formule"),
            "sh_source": sh_info.get("source_reference"),
            "sh_ruleset_version": sh_info.get("ruleset_version"),
            "sh_status": sh_info.get("status"),
            "delta": delta,
            "epaisseur_m": ep_m,
            "e10": e10,
            "e_theta": e_theta,
            "e_mecanique": conf.get("e_mecanique"),
            "ne": ne,
            "ks_on_platform_layer": rests_on_pf,
            "sources": sources,
            "formule": "εt,adm = ε6·(NE/1e6)^b·kc·kr·ks·√(E10/Eθ) · kr=10^(-u·b·δ)",
            "caracterisation": char_notes,
        },
    }
    if char_notes:
        out["avertissement"] = " ".join(char_notes)
    return out


def compute_eps_z_adm(*, ne: float) -> dict[str, Any]:
    """εz,adm plateforme. Éq. 29 (A=16000) si NE≤250000, éq. 28 (A=12000) sinon."""
    b = -0.222
    low_traffic = ne <= 250_000
    a = 16000.0 if low_traffic else 12000.0
    eps_adm = a * (max(ne, 1.0) ** b)
    return {
        "valeur_admissible": eps_adm,
        "unite": "µdéf",
        "details": {
            "A": a,
            "b": b,
            "ne": ne,
            "equation": "29" if low_traffic else "28",
            "formule": "εz,adm = A·NE^(-0.222)",
        },
    }


def is_bituminous_layer(layer: dict) -> bool:
    code = _norm_code(layer.get("materiau"))
    famille = str(layer.get("famille") or "").lower()
    if "plateforme" in famille or code.startswith("PF"):
        return False
    if "gnt" in famille or code.startswith("GNT"):
        return False
    if any(code.startswith(p) for p in ("BB", "GB", "EME", "BBTM", "BBME")):
        return True
    return "bitum" in famille


def is_platform_layer(layer: dict) -> bool:
    code = _norm_code(layer.get("materiau"))
    famille = str(layer.get("famille") or "").lower()
    fonction = str(layer.get("fonction") or "").lower()
    return (
        code.startswith("PF")
        or "plateforme" in famille
        or "arase" in famille
        or fonction in {"plateforme", "arase"}
    )


def is_unbound_layer(layer: dict) -> bool:
    """GNT / sols non liés (pas de condition de collage type enrobés)."""
    if is_platform_layer(layer):
        return False
    blob = " ".join(str(layer.get(k) or "") for k in ("materiau", "fonction", "famille")).lower()
    if "mâchefer" in blob or "machefer" in blob:
        return True
    code = _norm_code(layer.get("materiau"))
    famille = str(layer.get("famille") or "").lower()
    blob = " ".join(str(layer.get(k) or "") for k in ("materiau", "fonction", "famille", "formulation")).upper()
    if "GTLH" in blob:
        return False
    if "gnt" in famille or famille in {"gnt/sols", "sols"} or "sol" in famille:
        if "stlh" in famille or "mtlh" in famille:
            return False
        return True
    if code.startswith("GNT") or code.startswith("SOL"):
        return True
    return False


def is_bound_layer(layer: dict) -> bool:
    """Couche liée (bitumineux, MTLH, bétons…) — interfaces collé/semi/glissant pertinentes."""
    if is_platform_layer(layer):
        return False
    return not is_unbound_layer(layer)


def index_of_layer_resting_on_platform(layers: list[dict] | None) -> int | None:
    """Indice de la couche structurale qui repose sur la PF (éventuellement via GNT / mâchefer)."""
    layers = list(layers or [])
    i = len(layers) - 1
    while i >= 0 and (is_platform_layer(layers[i]) or is_unbound_layer(layers[i])):
        i -= 1
    return i if i >= 0 else None


def unbound_support_below(layers: list[dict] | None, layer: dict | None) -> dict | None:
    """Couche non liée immédiatement sous la couche liée. None si le support est la plateforme."""
    if not layers or layer is None:
        return None
    try:
        index = list(layers).index(layer)
    except ValueError:
        return None
    for below in list(layers)[index + 1:]:
        if is_platform_layer(below):
            return None
        if is_unbound_layer(below):
            return below
        if is_bound_layer(below):
            return None
    return None


def ks_applies_to_layer(layers: list[dict] | None, layer: dict | None) -> bool:
    """ks n'affecte que la couche reposant sur la plate-forme (NF P98-086)."""
    if not layer:
        return False
    idx = index_of_layer_resting_on_platform(layers)
    if idx is None:
        return False
    layers = list(layers or [])
    if layer is layers[idx]:
        return True
    try:
        return layers.index(layer) == idx
    except ValueError:
        ref = layers[idx]
        return (
            layer.get("ordre") == ref.get("ordre")
            and str(layer.get("materiau") or "") == str(ref.get("materiau") or "")
            and layer.get("epaisseur") == ref.get("epaisseur")
        )


def normalize_interface_type(iface: str | None, upper: dict | None, lower: dict | None) -> str:
    """
    Entre deux couches non liées : aucune | géotextile.
    Sinon : collé | semi-collé | glissant | géotextile | unknown.
    None / chaîne vide / absence → unknown. Jamais collé par défaut.
    """
    raw = str(iface if iface is not None else "").strip().lower().replace("geotextile", "géotextile")
    unbound_pair = bool(upper and lower and is_unbound_layer(upper) and is_unbound_layer(lower))
    if unbound_pair:
        if raw in {"géotextile", "geotextile"}:
            return "géotextile"
        if raw in {"", "none", "unknown", "inconnu", "aucune"}:
            return "aucune"
        return "aucune"
    if raw in {"semi-collé", "semi-colle", "semi"}:
        return "semi-collé"
    if raw in {"glissant", "slip"}:
        return "glissant"
    if raw in {"géotextile", "geotextile"}:
        return "géotextile"
    if raw in {"collé", "colle", "bonded"}:
        return "collé"
    return "unknown"


def resolve_layer_interfaces(layers: list[dict] | None) -> dict[str, Any]:
    layers = list(layers or [])
    items: list[dict[str, Any]] = []
    blocks = False
    for i, layer in enumerate(layers):
        if is_platform_layer(layer):
            continue
        raw = layer.get("interface_inf")
        lower = layers[i + 1] if i + 1 < len(layers) else {"famille": "plateforme", "materiau": "PF"}
        scenario = normalize_interface_type(raw, layer, lower)
        source = "explicit" if raw not in (None, "") else "absent"
        status = "ok" if scenario != "unknown" else "unknown"
        needed = is_bound_layer(layer)
        if status == "unknown" and needed:
            blocks = True
        items.append({
            "ordre": layer.get("ordre"),
            "materiau": layer.get("materiau"),
            "scenario_interface": scenario,
            "source": source,
            "status": status,
        })
    return {
        "interfaces": items,
        "unknown_blocks_calculation": blocks,
        "scenario_interface": items[0]["scenario_interface"] if items else None,
    }


def virtual_interface_layer(iface: str) -> dict | None:
    """
    Approximation continuum : couche virtuelle mince pour interfaces non collées.
    (Le noyau Maina–Matsui RaLab est à contact collé ; ces intercalaires modélisent
     glissement / semi-collage / géotextile.)
    """
    kind = str(iface or "").strip().lower()
    if kind in {"unknown"}:
        raise ValueError(
            "Interface unknown — calcul mécanique refusé jusqu'à choix explicite "
            "(collé / semi-collé / glissant). Pas de conversion silencieuse vers collé."
        )
    if kind in {"collé", "colle", "aucune"}:
        return None
    if kind in {"géotextile", "geotextile"}:
        return {
            "h_mm": 1.0,
            "E": 80.0,
            "nu": 0.35,
            "materiau": "Géotextile (interface)",
            "bitumineux": False,
            "virtual_interface": "géotextile",
        }
    if kind in {"semi-collé", "semi-colle", "semi"}:
        return {
            "h_mm": 1.0,
            "E": 200.0,
            "nu": 0.35,
            "materiau": "Interface semi-collée",
            "bitumineux": False,
            "virtual_interface": "semi-collé",
        }
    if kind in {"glissant", "slip"}:
        return {
            "h_mm": 1.0,
            "E": 5.0,
            "nu": 0.45,
            "materiau": "Interface glissante",
            "bitumineux": False,
            "virtual_interface": "glissant",
        }
    return None



def h_assise_cm(layers: list[dict]) -> float:
    """Hauteur d'assise bitumineuse hors roulement (approx.)."""
    bit = [l for l in layers if is_bituminous_layer(l)]
    if len(bit) <= 1:
        return _num(bit[0].get("epaisseur"), 0.0) or 0.0 if bit else 0.0
    # exclure la première couche (roulement)
    total = 0.0
    for layer in bit[1:]:
        total += _num(layer.get("epaisseur"), 0.0) or 0.0
    return total


def run_reglementaire_payload(
    *,
    traffic: dict,
    platform: dict,
    params: dict,
    layers: list[dict],
    criteria: list[dict] | None = None,
) -> dict[str, Any]:
    """
    Produit un payload Alizé mis à jour (traffic/results/criteria/params)
    à partir des hypothèses saisies.
    """
    traffic = dict(traffic or {})
    platform = dict(platform or {})
    params = sanitize_materiaux(dict(params or {}), layers)
    layers = list(layers or [])
    criteria = list(criteria or [])

    from app.services.alize_athenza import attach_seasonal_mja

    traffic = attach_seasonal_mja(traffic)
    mja = _num(traffic.get("mja_pl"))
    croissance = _num(traffic.get("croissance_pct"), 0.0)
    duree = _num(traffic.get("duree_ans"))
    cam = _num(traffic.get("cam"), _num(params.get("cam")))
    cam_bitumineux = _num(traffic.get("cam_bitumineux"))
    cam_sol = _num(traffic.get("cam_sol"))
    risque = _num(traffic.get("risque"), _num(params.get("risque")))
    progression = traffic.get("progression") or "geometrique"

    npl = compute_npl(
        mja_pl=mja,
        croissance_pct=croissance,
        duree_ans=duree,
        progression=progression,
    )
    ne_from_traffic = compute_ne(npl=npl, cam=cam)
    ne_bitumineux = compute_ne(npl=npl, cam=cam_bitumineux if cam_bitumineux is not None else cam)
    ne_sol = compute_ne(npl=npl, cam=cam_sol if cam_sol is not None else cam)
    ne_retenu = _num(traffic.get("ne_retenu"))
    ne_calcule_manual = _num(traffic.get("ne_calcule"))
    ne = ne_retenu or (ne_bitumineux if cam_bitumineux is not None else None) or ne_from_traffic or ne_calcule_manual
    ne_z = ne_sol if cam_sol is not None else ne

    warnings: list[str] = []
    if ne is None:
        warnings.append("NE manquant : renseigner MJA/CAM/durée ou NE retenu")
        return {
            "ok": False,
            "warnings": warnings,
            "traffic": traffic,
            "params": params,
            "results": {},
            "criteria": criteria,
            "report": {"ne": None, "npl": npl},
        }

    traffic_out = {
        **traffic,
        "cam": cam if cam is not None else traffic.get("cam"),
        "risque": risque,
        "progression": progression,
    }
    if npl is not None:
        traffic_out["npl_calcule"] = round(npl)
        traffic_out["npl_brut"] = npl
        traffic_out["progression"] = progression
    if ne_from_traffic is not None:
        traffic_out["ne_calcule"] = round(ne_from_traffic)
    if ne_bitumineux is not None:
        traffic_out["ne_bitumineux"] = round(ne_bitumineux)
        traffic_out["cam_bitumineux"] = cam_bitumineux if cam_bitumineux is not None else cam
    if ne_sol is not None:
        traffic_out["ne_sol"] = round(ne_sol)
        traffic_out["cam_sol"] = cam_sol if cam_sol is not None else cam
    if not ne_retenu:
        traffic_out["ne_retenu"] = round(ne)

    params_out = {
        **params,
        "cam": cam if cam is not None else params.get("cam"),
        "risque": risque,
        "h_assise_cm": h_assise_cm(layers),
        "engine": "ralab_reglementaire_v1",
        "norme": params.get("norme") or "NF P98-086 (VA réglementaires)",
    }

    levels = extract_platform_levels(platform)
    pf_classe_visee = levels["classe_plateforme_visee"] or ""
    try:
        pf_resolved = resolve_platform_young_e(platform)
    except ValueError as exc:
        return {
            "ok": False,
            "warnings": warnings + [str(exc)],
            "traffic": traffic,
            "params": params,
            "results": {},
            "criteria": criteria,
            "report": {"ne": ne, "npl": npl},
        }
    pf_module = pf_resolved["E"]
    params_out["platform_E"] = pf_module
    params_out["platform_E_origin"] = pf_resolved.get("origin")
    params_out["platform_classe_visee"] = pf_classe_visee or None
    params_out["classe_plateforme"] = levels["classe_plateforme"]
    params_out["classe_plateforme_source"] = levels.get("classe_plateforme_source")
    params_out["module_plateforme_calcul"] = levels["module_plateforme_calcul"]
    params_out["EV2_plateforme"] = levels["EV2_plateforme"]
    params_out["EV2_objectif"] = levels["EV2_objectif"]
    params_out["tete_plateforme"] = levels.get("tete_plateforme")
    params_out["platform_used_catalogue"] = bool(pf_resolved.get("used_catalogue"))
    if pf_resolved.get("ev2") is not None:
        params_out["platform_ev2"] = pf_resolved["ev2"]
    for trace_key in (
        "platform_E_status",
        "platform_E_source_type",
        "platform_E_source_reference",
        "platform_E_unit",
        "pf2_family_key",
    ):
        if pf_resolved.get(trace_key) not in (None, ""):
            params_out[trace_key] = pf_resolved[trace_key]
    if pf_resolved.get("platform_E_status"):
        params_out["platform_E_trace"] = {
            "value": pf_module,
            "unit": "MPa",
            "source_type": pf_resolved.get("platform_E_source_type"),
            "source_reference": pf_resolved.get("platform_E_source_reference"),
            "status": pf_resolved.get("platform_E_status"),
        }
    # ks : uniquement classe_plateforme (calcul) ou module_plateforme_calcul.
    # Jamais arase.E, EV2, Eeq, ni classe seulement visée — même si catalogue arase accepté.
    # Exception tracée : override ingénieur PF2+ / PF2QS, ks = bande du E retenu.
    classe_ks = levels["classe_plateforme"]
    if pf_resolved.get("platform_E_status") == "override_ingenieur":
        ks_info = ks_for_platform(module_plateforme_calcul=pf_module)
        ks_info["platform_E_status"] = "override_ingenieur"
    else:
        ks_info = ks_for_platform(
            classe_plateforme=classe_ks or pf_resolved.get("pf2_family_key"),
            module_plateforme_calcul=levels["module_plateforme_calcul"],
        )
    params_out["ks"] = ks_info
    idx_ks_layer = index_of_layer_resting_on_platform(layers)
    params_out["ks_layer"] = (
        (layers[idx_ks_layer].get("materiau") or layers[idx_ks_layer].get("fonction"))
        if idx_ks_layer is not None else None
    )
    if levels.get("classe_plateforme_source") == "legacy_alias":
        warnings.append(
            f"classe « {levels.get('legacy_classe_raw')} » migrée vers classe_plateforme="
            f"{levels['classe_plateforme']} (source=legacy_alias)."
        )
    if levels.get("classe_plateforme_source") == "unrecognized":
        raw_pf = levels.get("classe_plateforme") or levels.get("legacy_classe_raw")
        warnings.append(
            f"Classe plateforme « {raw_pf} » non reconnue ou non qualifiée "
            "(PF2+ ≠ PF2). ks = None. Choisir une représentation de calcul valide."
        )
    iface_info = resolve_layer_interfaces(layers)
    params_out["interfaces"] = iface_info["interfaces"]
    params_out["scenario_interface"] = iface_info.get("scenario_interface")
    if ks_info.get("ks_conflict"):
        warnings.append(ks_info["ks_conflict"])
    if ks_info.get("ks") is None:
        warnings.append(
            "ks non déterminé : classe_plateforme et module_plateforme_calcul absents. "
            "arase.E, EV2 et classe visée ne sont pas utilisés."
        )

    # εt : fonction structurale (assise / couche_unique), pas le seul nom GB/EME.
    bit_layers = [l for l in layers if is_bituminous_layer(l)]
    eps_t_targets = [l for l in bit_layers if fatigue_role_applies(l)]
    if not eps_t_targets and bit_layers:
        roles = ", ".join(sorted({resolve_fonction_structurale(l) for l in bit_layers}))
        warnings.append(
            f"Aucune couche bitumineuse en fonction assise / couche_unique "
            f"(rôles : {roles}). Critère εt non appliqué (annexe D.3.4 pour un roulement ou une liaison). "
            "Les εz de la GNT et de la plate-forme sont des critères distincts de l'εz d'arase."
        )

    warnings.extend(pf_resolved.get("warnings") or [])
    if not levels["classe_plateforme"] and not pf_classe_visee:
        warnings.append("Classe PF visée absente (tête de plateforme) — distincte du module d'arase.")

    new_criteria: list[dict] = []
    report_criteria: list[dict] = []

    if eps_t_targets and risque is None:
        warnings.append("Risque absent : critère εt non calculé (pas de défaut 5 %).")
        eps_t_targets = []

    if pf_resolved.get("platform_E_status") == "override_ingenieur":
        fatigue_classe = None
        fatigue_module = pf_module
    else:
        fatigue_classe = classe_ks or pf_resolved.get("pf2_family_key")
        fatigue_module = levels["module_plateforme_calcul"]

    for layer in eps_t_targets:
        mat = layer.get("materiau") or ""
        try:
            va = compute_eps_t_adm(
                ne=ne,
                materiau=mat,
                layer=layer,
                params=params_out,
                risque_pct=risque,
                platform_classe=fatigue_classe,
                platform_module=fatigue_module,
                layers=layers,
            )
        except ValueError as exc:
            warnings.append(str(exc))
            continue
        if va.get("avertissement"):
            warnings.append(va["avertissement"])
        new_criteria.append(
            {
                "critere": "fatigue_epsilonT",
                "materiau": mat,
                "couche": mat,
                "profondeur": "base couche",
                "valeur_admissible": round(va["valeur_admissible"], 3),
                "valeur_calculee": None,
                "unite": "µdéf",
                "marge": None,
                "consommation": None,
                "sens_verification": "inferieur_ou_egal",
                "statut": "Non renseigné",
                "commentaire": (
                    f"VA réglementaire RaLab · ε6={va['details']['eps6']} · "
                    f"kr={va['details']['kr']:.3f} · Sh={va['details']['sh_m']:.3f} m · "
                    f"ks={va['details']['ks']:.3f} ({va['details'].get('ks_rule') or '—'})"
                    + (" · couche sur PF" if va["details"].get("ks_on_platform_layer") else " · ks=1 hors PF")
                ),
            }
        )
        report_criteria.append({"type": "epsilonT", "materiau": mat, **va})

    # εz plateforme
    va_z = compute_eps_z_adm(ne=ne_z if ne_z is not None else ne)
    pf_label = "arase"
    new_criteria.append(
        {
            "critere": "plateforme_epsilonZ",
            "materiau": pf_label,
            "couche": pf_label,
            "profondeur": "sommet arase",
            "valeur_admissible": round(va_z["valeur_admissible"], 3),
            "valeur_calculee": None,
            "unite": "µdéf",
            "marge": None,
            "consommation": None,
            "sens_verification": "inferieur_ou_egal",
            "statut": "Non renseigné",
            "commentaire": f"VA réglementaire RaLab · A={va_z['details']['A']} · b={va_z['details']['b']}",
        }
    )
    report_criteria.append({"type": "epsilonZ", "materiau": pf_label, **va_z})

    from app.services.alize_familles import gnt_vertical_check_required, trace_modele_souple

    family = trace_modele_souple(layers, ne=ne)
    params_out["modele_normatif"] = family
    gnt_rule = gnt_vertical_check_required(
        famille=family["famille"]["famille"],
        ne=ne,
        has_gnt=family["famille"]["gnt_cm"] > 0,
    )
    adm_round = round(va_z["valeur_admissible"], 3)
    new_criteria.append(
        {
            "critere": "gnt_epsilonZ",
            "materiau": "GNT",
            "couche": "GNT",
            "profondeur": "sommet GNT",
            "requis": gnt_rule["requis"],
            "reference": gnt_rule["reference"],
            "valeur_admissible": adm_round if gnt_rule["requis"] else None,
            "valeur_calculee": None,
            "unite": "µdéf",
            "sens_verification": "inferieur_ou_egal",
            "statut": "Non requis" if not gnt_rule["requis"] else "Non renseigné",
            "commentaire": gnt_rule["motif"],
        }
    )
    new_criteria.append(
        {
            "critere": "surface_plateforme_epsilonZ",
            "materiau": "plate-forme",
            "couche": "surface de la couche de forme" if family["famille"]["couche_de_forme"] else "plate-forme",
            "profondeur": "surface plate-forme §3.1.6",
            "requis": True,
            "reference": "NF P98-086:2019 §8.1",
            "valeur_admissible": adm_round,
            "valeur_calculee": None,
            "unite": "µdéf",
            "sens_verification": "inferieur_ou_egal",
            "statut": "Non renseigné",
            "commentaire": (
                "Distinct de l'εz d'arase. "
                + family["modele_conventionnel_83"]["motif"]
            ),
        }
    )

    # conserver d'éventuels critères manuels non couverts
    kept = []
    for crit in criteria:
        key = (str(crit.get("critere") or ""), str(crit.get("materiau") or ""))
        if key[0] in {"fatigue_epsilonT", "plateforme_epsilonZ"}:
            continue
        kept.append(crit)

    eps_t_adm = next((c["valeur_admissible"] for c in new_criteria if c["critere"] == "fatigue_epsilonT"), None)
    eps_z_adm = next((c["valeur_admissible"] for c in new_criteria if c["critere"] == "plateforme_epsilonZ"), None)

    fatigue_info = validate_fatigue_inputs(
        layers=layers,
        params=params_out,
        traffic=traffic_out,
        platform=platform,
    )
    results = {
        "epsT_adm": eps_t_adm,
        "epsZ_adm": eps_z_adm,
        "epsT_calc": None,
        "epsZ_calc": None,
        "fatigue_calculable": fatigue_info.get("fatigue_calculable"),
        "fatigue_missing_inputs": fatigue_info.get("missing_inputs") or [],
        "fatigue_status": "current" if fatigue_info.get("fatigue_calculable") and eps_t_adm is not None else "non_calculable",
        "conclusion": "Valeurs admissibles calculées (Etape 1). Sollicitations mécaniques : Etape 2.",
        "observations": (
            "Calcul réglementaire RaLab v1 (NE + VA εt/εz). "
            "Les valeurs calculées εt/εz mécaniques ne sont pas encore produites."
        ),
        "origin": "ralab_reglementaire_v1",
        "ne": round(ne),
        "npl": round(npl) if npl is not None else None,
        "ks": ks_info,
        "platform_E": pf_module,
        "platform_E_origin": pf_resolved.get("origin"),
    }
    params_out["input_snapshot"] = build_input_snapshot(
        layers=layers,
        params=params_out,
        traffic=traffic_out,
        platform=platform,
    )

    return {
        "ok": True,
        "warnings": warnings,
        "traffic": traffic_out,
        "params": params_out,
        "results": results,
        "criteria": new_criteria + kept,
        "report": {
            "ne": round(ne),
            "npl": round(npl) if npl is not None else None,
            "cam": cam,
            "risque": risque,
            "h_assise_cm": params_out.get("h_assise_cm"),
            "criteria": report_criteria,
        },
    }
