"""Alertes techniques — n'empêchent pas le calcul, doivent figurer à l'écran et dans le PDF."""

from __future__ import annotations

from typing import Any

from app.services.alize_granular import detect_legacy_granular_machefer
from app.services.alize_reglementaire import _num
from app.services.traced_value import traced_num


def build_alize_alerts(
    *,
    layers: list[dict] | None = None,
    platform: dict | None = None,
    traffic: dict | None = None,
    results: dict | None = None,
    gel: dict | None = None,
    sensibilite: dict | None = None,
    warnings: list[str] | None = None,
) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []

    def add(code: str, message: str, *, severity: str = "warning"):
        alerts.append({"code": code, "severity": severity, "message": message})

    for layer in layers or []:
        blob = " ".join(str(layer.get(k) or "") for k in ("materiau", "fonction")).lower()
        if "mâchefer" in blob or "machefer" in blob:
            meta = (layer.get("meta") or {}).get("module") or {}
            status = str(meta.get("status") or "assumed")
            if status in {"assumed", "to_confirm", "provisional"}:
                add(
                    "machefer_eeq_unmeasured",
                    "Module du mâchefer non mesuré. Eeq issu d'une étude de sensibilité — à confirmer par planche d'essai. EV2 n'est pas Eeq.",
                )
            e = _num(layer.get("module"))
            if e in (90, 270, 360):
                add(
                    "machefer_old_discretization",
                    f"E = {e:g} MPa ressemble à l'ancienne discrétisation 90/270/360 MPa (modèle legacy conservé, F.1 GNT non appliquée automatiquement).",
                )

    legacy = detect_legacy_granular_machefer(layers)
    if legacy:
        add("machefer_legacy_f1", legacy["message"])

    from app.services.alize_reglementaire import extract_platform_levels

    pf = platform or {}
    levels = extract_platform_levels(pf)
    arase = levels["arase"]
    pf_obj = levels["plateforme"]
    ev2 = levels["EV2_plateforme"]
    if ev2 is None:
        ev2 = _num(pf.get("ev2") if pf.get("ev2") not in (None, "") else pf_obj.get("ev2"))
    e_pf = levels["arase_E"]
    classe_visee = levels["classe_plateforme_visee"]
    if classe_visee and e_pf is not None:
        add(
            "arase_pf_distinct",
            f"E arase = {e_pf:g} MPa ; classe PF visée = {classe_visee} (tête de plateforme). "
            f"EV2_objectif = {levels['EV2_objectif'] if levels['EV2_objectif'] is not None else '—'} MPa. "
            "Le module d'arase n'est pas un EV2 ni un module PF.",
            severity="info",
        )
    if ev2 is not None and e_pf is not None and abs(ev2 - e_pf) < 0.51:
        explicit = str(pf.get("module_source") or "") == "explicit"
        add(
            "e_equals_ev2",
            f"E Young de l'arase ({e_pf:g} MPa) est numériquement égal à EV2. "
            + (
                "Choix explicite retenu — vérifier que ce n'est pas une assimilation EV2 → E."
                if explicit
                else "C'est acceptable seulement s'il s'agit d'un choix explicite (PST2/AR1), pas d'une assimilation EV2 → E."
            ),
            severity="info" if explicit else "warning",
        )
    if str(pf.get("module_source") or "") in {"from_ev2", "ev2"}:
        add("e_from_ev2", "E de calcul dérivé de EV2 via un facteur. Vérifier que ce n'est pas un calage implicite.")

    an = traced_num((gel or {}).get("an"))
    if an is not None:
        add("an_hypothesis", f"An = {an:g} (°C.j)^0.5/m est une hypothèse de modélisation, pas une mesure.")

    if gel:
        if gel.get("ecart_methode"):
            em = gel["ecart_methode"]
            add(
                "ia_method_gap",
                (em.get("message") or "Écart de méthode à justifier")
                + f" (IA externe = {em.get('IA_externe')} °C.j, "
                f"IA simplifiée RaLab = {em.get('IA_simplifiee_ralab')} °C.j). "
                "Pas de GEL CONFORME global.",
            )
        elif gel.get("IA_calculee") and gel.get("ia_etude"):
            add(
                "ia_method_gap",
                "Écart de méthode à justifier : IA simplifiée RaLab et IA externe sont deux verdicts indépendants.",
            )
        if gel.get("sol_a_assumed"):
            mode = str(gel.get("mode_gel") or "")
            solver = str((gel.get("alize_1d") or {}).get("solver_id") or "")
            edition_2019 = mode in {"numerique_2019", "simplifie_h9"} or solver == "propagate_frost_2019"
            add(
                "sol_a_assumed",
                (
                    "Support thermique assimilé à Sol A (tableau D.16) — hypothèse de gélivité du projet, pas une mesure de chantier."
                    if edition_2019
                    else "Support thermique assimilé à Sol A (Tableau G.9) — hypothèse à confirmer. Pas une donnée mesurée."
                ),
            )
        if gel.get("qpf_level"):
            add("qpf_level", f"QPF : {gel.get('qpf_level')}. {gel.get('thermal_above_level') or ''}", severity="info")

    sens = sensibilite or (results or {}).get("sensibilite") or {}
    if sens.get("eeq_retenu_mpa") is not None:
        add(
            "eeq_to_confirm",
            f"Eeq retenu = {sens.get('eeq_retenu_mpa')} MPa — STATUT = À CONFIRMER PAR PLANCHE D'ESSAI.",
        )

    ez = _num((results or {}).get("epsZ_calc"))
    adm = _num((results or {}).get("epsZ_adm"))
    if ez is not None and adm:
        taux = 100.0 * ez / adm
        if 90 <= taux <= 100:
            add("mech_margin_low", f"Vérification mécanique dépendante de la planche d'essai (taux εz = {taux:.1f} %).")

    for raw in warnings or []:
        if raw and raw not in {a["message"] for a in alerts}:
            add("engine", str(raw), severity="info")
    return alerts
