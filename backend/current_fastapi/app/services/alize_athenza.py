"""Chaîne analytique ATHENZA et comparaison croisée.

Les cibles Alizé ne sont pas des constantes du solveur. Ce module calcule
les grandeurs vérifiables et classe les écarts. Il ne recale pas PyMastic.
"""
from __future__ import annotations

import math
from typing import Any

from app.services.alize_reglementaire import compute_ne, compute_npl


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def seasonal_mja(periods: list[dict] | None) -> dict[str, Any]:
    """MJA = somme(PL/j × jours) / 365. Un mois compte 30 jours, comme le dossier ATHENZA."""
    rows = []
    total_pl = 0.0
    for raw in periods or []:
        item = dict(raw or {})
        pl = _num(item.get("pl_par_jour"))
        jours = _num(item.get("jours"))
        mois = _num(item.get("mois"))
        if pl is None:
            continue
        if jours is None and mois is not None:
            jours = mois * 30.0
        if jours is None or jours < 0:
            continue
        contribution = pl * jours
        total_pl += contribution
        rows.append({
            "pl_par_jour": pl,
            "jours": jours,
            "mois": mois,
            "commentaire": item.get("commentaire") or item.get("periode") or "",
            "contribution_pl": contribution,
        })
    if not rows:
        return {
            "mja_exact": None,
            "mja_arrondi": None,
            "periodes": [],
            "formule": "MJA = Σ(PL/j × jours) / 365",
        }
    exact = total_pl / 365.0
    return {
        "value": exact,
        "unit": "PL/j/sens/voie",
        "mja_exact": exact,
        "mja_arrondi": int(round(exact)),
        "periodes": rows,
        "source_type": "calculated",
        "source_reference": "périodes dossier / 365 jours",
        "status": "calculated",
        "formule": "MJA = Σ(PL/j × jours) / 365 ; mois = 30 jours",
    }


def attach_seasonal_mja(traffic: dict | None) -> dict:
    out = dict(traffic or {})
    periods = out.get("periodes") or out.get("periodes_saison")
    if not periods:
        return out
    trace = seasonal_mja(periods)
    out["mja_exact"] = trace.get("mja_exact")
    out["mja_arrondi"] = trace.get("mja_arrondi")
    out["mja_trace"] = trace
    if out.get("mja_pl") in (None, ""):
        out["mja_pl"] = trace.get("mja_arrondi")
        out["mja_pl_status"] = "arrondi_travail"
    else:
        out["mja_pl_status"] = "saisi"
    return out


def inverse_ne_admissible(
    *,
    eps_calc: float,
    eps6: float,
    b: float,
    kc: float,
    kr: float,
    ks: float,
    ktheta: float,
) -> dict[str, Any]:
    """Inverse ε = ε6·(NE/1e6)^b·Kc·Kr·Ks·kθ. Aucun facteur ajouté."""
    denom = float(eps6) * float(kc) * float(kr) * float(ks) * float(ktheta)
    if denom == 0 or b == 0:
        raise ValueError("Inversion fatigue impossible : dénominateur ou pente nulle.")
    ratio = float(eps_calc) / denom
    if ratio <= 0:
        raise ValueError("Inversion fatigue impossible : déformation non positive.")
    ne = 1_000_000.0 * (ratio ** (1.0 / float(b)))
    return {
        "value": ne,
        "unit": "essieux standard",
        "source_type": "calculated",
        "source_reference": "inversion ε6·(NE/1e6)^b·Kc·Kr·Ks·kθ",
        "status": "calculated",
        "facteurs": {
            "eps_calc": eps_calc,
            "eps6": eps6,
            "b": b,
            "kc": kc,
            "kr": kr,
            "ks": ks,
            "ktheta": ktheta,
            "facteur_trafic_unitaire": ratio,
        },
    }


def npl_admissible(*, ne_admissible: float, cam: float) -> float | None:
    if cam is None or cam == 0:
        return None
    return float(ne_admissible) / float(cam)


def cumul_endommagement(
    *,
    npl_service: float | None,
    npl_adm_service: float | None,
    npl_chantier: float | None,
    npl_adm_provisoire: float | None,
) -> dict[str, Any]:
    """Somme indicative des taux de consommation. Ce n'est pas une loi de Miner générale."""
    note = (
        "Cumul indicatif D_service + D_chantier, rapport de chaque trafic à sa capacité. "
        "Ce n'est pas une loi de Miner générale."
    )
    if npl_chantier is None:
        return {
            "dommage_chantier": None,
            "cumul_indicatif": None,
            "status": "trafic_chantier_absent",
            "hypothese": note,
            "warning": "Le trafic chantier n'est pas inventé.",
        }
    if not npl_adm_provisoire:
        return {
            "dommage_chantier": None,
            "cumul_indicatif": None,
            "status": "capacite_absente",
            "hypothese": note,
        }
    d_chantier = float(npl_chantier) / float(npl_adm_provisoire)
    d_service = None
    if npl_service and npl_adm_service:
        d_service = float(npl_service) / float(npl_adm_service)
    total = None if d_service is None else d_service + d_chantier
    return {
        "dommage_service": d_service,
        "dommage_chantier": d_chantier,
        "cumul_indicatif": total,
        "marge_restante": None if total is None else 1.0 - total,
        "trafic_chantier_residuel_pl": None if d_service is None else max(0.0, (1.0 - d_service) * float(npl_adm_provisoire)),
        "status": "indicatif",
        "source_type": "calculated",
        "hypothese": note,
    }


def qualify_relative(calculated: float | None, reference: float | None) -> dict[str, Any]:
    if calculated is None or reference in (None, 0):
        return {"status": "NON_CALCULE", "delta_rel": None}
    delta = (float(calculated) - float(reference)) / float(reference)
    absolute = abs(delta)
    if absolute <= 0.02:
        status = "QUALIFIE"
    elif absolute <= 0.05:
        status = "QUALIFICATION_PARTIELLE"
    else:
        status = "ECART_A_ANALYSER"
    return {"status": status, "delta_rel": delta, "calculated": calculated, "reference": reference}


def qualify_exact(calculated: float | None, reference: float, tol_abs: float) -> str:
    if calculated is None or abs(float(calculated) - float(reference)) > tol_abs:
        return "ECART_ANALYTIQUE"
    return "EXACT"


def compare_gel_methods(*, alize_ia: float | None, ralab_ia: float | None) -> dict[str, Any]:
    return {
        "alize_ia": alize_ia,
        "ralab_ia": ralab_ia,
        "meme_methode": False,
        "status": "METHODE_DIFFERENTE",
        "alize_source_type": "external_calculation",
        "ralab_source_type": "calculated",
        "note": (
            "IA Alizé = modèle thermique numérique documentaire. "
            "IA RaLab = méthode simplifiée NF P98-086. Les deux ne sont pas équivalentes."
        ),
    }


def athenza_npl(mja: float = 74.0, croissance_pct: float = 2.0, duree_ans: float = 20.0) -> dict[str, Any]:
    brut = compute_npl(
        mja_pl=mja,
        croissance_pct=croissance_pct,
        duree_ans=duree_ans,
        progression="arithmetique",
    )
    geometrique = compute_npl(
        mja_pl=mja,
        croissance_pct=croissance_pct,
        duree_ans=duree_ans,
        progression="geometrique",
    )
    return {
        "value": brut,
        "npl_brut": brut,
        "npl_arrondi": None if brut is None else round(brut),
        "unit": "PL",
        "progression": "arithmetique",
        "source_type": "calculated",
        "source_reference": "NPL = MJA × 365 × n × [1 + τ(n-1)/2]",
        "status": "calculated",
        "scenario_geometrique_distinct": geometrique,
    }


def fatigue_factor_trace(details: dict[str, Any]) -> dict[str, Any]:
    """Décompose εt,adm tel que calculé, sans ajuster les facteurs vers une cible."""
    eps6 = float(details["eps6"])
    ne = float(details["ne"])
    b = float(details["b"])
    kc = float(details["kc"])
    kr = float(details["kr"])
    ks = float(details["ks"])
    ktheta = float(details["ktheta"])
    trafic = (ne / 1_000_000.0) ** b
    after_trafic = eps6 * trafic
    after_kc = after_trafic * kc
    after_kr = after_kc * kr
    after_ks = after_kr * ks
    final = after_ks * ktheta
    return {
        "facteur_trafic": trafic,
        "apres_trafic": after_trafic,
        "kc": kc,
        "apres_kc": after_kc,
        "kr": kr,
        "apres_kr": after_kr,
        "ks": ks,
        "apres_ks": after_ks,
        "ktheta": ktheta,
        "resultat": final,
        "status": "ECART_FORMULE_ADMISSIBLE_A_ANALYSER",
        "source_type": "calculated",
    }


def ktheta(e10: float, e_theta: float) -> float:
    return math.sqrt(float(e10) / float(e_theta))
