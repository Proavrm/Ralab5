"""
Export fiche calcul mécanique style annexe NGE / Alizé
(HTML imprimable + PDF via PyMuPDF).
"""

from __future__ import annotations

from typing import Any


NGE_BLUE = (0 / 255, 49 / 255, 112 / 255)  # #003170 for fitz 0-1
NGE_YELLOW = (1.0, 204 / 255, 0.0)


def _esc(v: Any) -> str:
    return (
        str(v if v is not None else "—")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def sanitize_export_basename(value: str, *, fallback: str = "calcul") -> str:
    """Nom de fichier sûr (sans extension), pour PDF / HTML."""
    text = str(value or "").strip()
    if not text:
        text = fallback
    for char in '<>:"/\\|?*\n\r\t':
        text = text.replace(char, "-")
    text = " ".join(text.split()).strip(" .")
    return (text or fallback)[:180]


def build_fiche_export_basename(detail: Any) -> str:
    """
    Nom de sortie du PDF/HTML : priorise general.nom_sortie,
    sinon affaire + demande + nom_calcul (pas un libellé générique).
    """
    general = getattr(detail, "general", None) or {}
    if isinstance(general, dict):
        custom = str(general.get("nom_sortie") or "").strip()
        if custom:
            return sanitize_export_basename(custom, fallback=f"calcul_{getattr(detail, 'id', '')}")

    parts = [
        str(getattr(detail, "affaire_ref", "") or "").strip(),
        str(getattr(detail, "demande_ref", "") or "").strip(),
        str(getattr(detail, "nom_calcul", "") or getattr(detail, "reference", "") or "").strip(),
    ]
    label = " — ".join(part for part in parts if part)
    return sanitize_export_basename(
        label,
        fallback=f"calcul_{getattr(detail, 'id', 'alize')}",
    )


def _num(v: Any, digits: int = 1) -> str:
    if v is None or v == "":
        return "—"
    try:
        return f"{float(v):.{digits}f}"
    except (TypeError, ValueError):
        return str(v)


def _structure_label(layers: list[dict], platform: dict) -> str:
    parts = []
    for layer in layers:
        code = str(layer.get("materiau") or "").upper()
        fn = str(layer.get("fonction") or "").lower()
        fam = str(layer.get("famille") or "").lower()
        if code.startswith("PF") or fn in {"plateforme", "arase"} or fam in {"plateforme", "arase"}:
            continue
        ep = layer.get("epaisseur")
        mat = layer.get("materiau") or "?"
        if ep is not None and ep != "":
            parts.append(f"{ep} cm {mat}")
    arase = platform.get("arase") if isinstance(platform.get("arase"), dict) else {}
    pf_obj = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    pf = pf_obj.get("classe_plateforme_visee") or pf_obj.get("classe_visee") or platform.get("classe_visee") or ""
    e_pf = arase.get("E") if arase.get("E") not in (None, "") else (
        platform.get("module_pf") if platform.get("module_pf") not in (None, "") else arase.get("module")
    )
    label = " + ".join(parts) if parts else "Structure"
    if e_pf not in (None, ""):
        label += f" sur arase E = {e_pf} MPa"
    if pf:
        label += f" (PF visée {pf})"
    return label


def _avis(results: dict, criteria: list[dict]) -> tuple[str, str]:
    consos = []
    for c in criteria or []:
        if c.get("consommation") is not None:
            try:
                consos.append(float(c["consommation"]))
            except (TypeError, ValueError):
                pass
    if not consos:
        try:
            if results.get("epsT_calc") is not None and results.get("epsT_adm"):
                consos.append(float(results["epsT_calc"]) / float(results["epsT_adm"]))
            if results.get("epsZ_calc") is not None and results.get("epsZ_adm"):
                consos.append(float(results["epsZ_calc"]) / float(results["epsZ_adm"]))
        except (TypeError, ValueError, ZeroDivisionError):
            pass
    if not consos:
        return "INDICATIF", "#0ea5e9"
    m = max(consos)
    if m <= 0.9:
        return "CONFORME", "#15803d"
    if m <= 1.0:
        return "LIMITE", "#b45309"
    return "NON CONFORME", "#b91c1c"


def _tv(payload, digits=1) -> str:
    if isinstance(payload, dict) and "value" in payload:
        return f"{_num(payload.get('value'), digits)} {payload.get('unit') or ''}".strip()
    return _num(payload, digits)


def _charge_display(params: dict) -> tuple[str, Any, Any, Any]:
    from app.services.alize_mecanique import FR_CHARGE, fr_load_radius_m

    ctype = str((params or {}).get("charge_type") or "jumelage_fr")
    if ctype == "jumelage_fr":
        return (
            "Jumelage FR NF P98-086",
            FR_CHARGE["pression_mpa"],
            round(fr_load_radius_m(), 3),
            FR_CHARGE["entraxe_m"],
        )
    label = "Roue isolée" if ctype == "roue_isolee" else "Autre jumelage"
    p = (params or {}).get("charge_pression")
    a = (params or {}).get("charge_rayon")
    d = (params or {}).get("charge_entraxe")
    return label, p if p not in (None, "") else "—", a if a not in (None, "") else "—", d if d not in (None, "") else "—"


def _sensibilite_has_data(sens: dict) -> bool:
    if not isinstance(sens, dict) or not sens:
        return False
    if sens.get("rows"):
        return True
    if sens.get("eeq_retenu_mpa") not in (None, ""):
        return True
    eeq_min = (sens.get("eeq_min") or {}) if isinstance(sens.get("eeq_min"), dict) else {}
    return eeq_min.get("Eeq_min_mpa") not in (None, "")


def _gel_has_data(gel: dict, results: dict) -> bool:
    if not isinstance(gel, dict):
        gel = {}
    if gel.get("ok") is True or _clean(results.get("gel_status")) == "current":
        return True
    for key in ("Qng", "Qg", "QPF", "IA_simplifiee", "IA_calculee"):
        if gel.get(key) not in (None, "", {}):
            return True
    return False


def _has_mechanical_results(criteria: list[dict] | None, results: dict | None) -> bool:
    for criterion in criteria or []:
        if criterion.get("valeur_calculee") not in (None, ""):
            return True
    for key in ("epsT_calc", "epsZ_calc"):
        if (results or {}).get(key) not in (None, ""):
            return True
    return False


def _edition_mode(detail: Any) -> str:
    alize = getattr(detail, "alize", None) or {}
    results = alize.get("results") or {}
    gel = _composed_gel(alize)
    mechanical = _has_mechanical_results(alize.get("criteria") or [], results)
    thermal = _gel_has_data(gel, results)
    if thermal and mechanical:
        return "combined"
    if thermal:
        return "thermal"
    return "mechanical"


def _composed_gel(alize: dict) -> dict:
    from app.services.alize_gel import compose_gel_view

    results = alize.get("results") or {}
    return compose_gel_view(alize.get("gel") or {}, results.get("gel") or {})


def _traced_float(payload: Any) -> float | None:
    if isinstance(payload, dict) and "value" in payload:
        return _as_float(payload.get("value"))
    return _as_float(payload)


def _traced_source(payload: Any) -> str:
    if isinstance(payload, dict):
        return _clean(payload.get("source_reference"))
    return ""


def _gel_avis(ia: float | None, ir: float | None) -> str:
    if ia is None or ir is None:
        return ""
    if ia >= ir:
        return "Favorable"
    return "Défavorable"


def _thermal_facts(detail: Any) -> dict[str, Any]:
    """Valeurs affichées. Aucun recalcul : les nombres viennent du calcul enregistré."""
    alize = getattr(detail, "alize", None) or {}
    gel = _composed_gel(alize)
    results = alize.get("results") or {}
    alize_1d = gel.get("alize_1d") if isinstance(gel.get("alize_1d"), dict) else {}
    ia_1d_payload = alize_1d.get("IA") if isinstance(alize_1d.get("IA"), dict) else {}
    details = ia_1d_payload.get("details") if isinstance(ia_1d_payload.get("details"), dict) else {}
    simpl = gel.get("simplifie") if isinstance(gel.get("simplifie"), dict) else {}
    ir = _traced_float(gel.get("IR") if gel.get("IR") not in (None, "") else gel.get("ir"))
    ia_1d = _traced_float(ia_1d_payload)
    ia_s = _traced_float(gel.get("IA_simplifiee") or gel.get("IA_calculee"))
    is_1d = _traced_float(details.get("is_c_j"))
    is_s = _traced_float(simpl.get("IS"))
    it = _traced_float(simpl.get("It"))
    hn = _traced_float(gel.get("hn_m"))
    zpf = _traced_float(details.get("zpf_m"))
    platform = alize.get("platform") if isinstance(alize.get("platform"), dict) else {}
    pf_obj = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    pf_class = _clean(pf_obj.get("classe_plateforme_visee") or pf_obj.get("classe_visee"))

    def ratio(ia: float | None) -> str:
        if ia is None or ir in (None, 0):
            return ""
        return _fr(ia / ir, 3)

    def margin(ia: float | None) -> str:
        if ia is None or ir is None:
            return ""
        return _fr_signed(ia - ir, 3)

    structure = []
    for layer in alize.get("layers") or []:
        name = _clean(layer.get("materiau"))
        if not name:
            continue
        thickness = _as_float(layer.get("epaisseur"))
        structure.append({
            "name": name,
            "thickness": f"{_fr(thickness, 1)} cm" if thickness is not None else "",
            "thickness_m": thickness / 100.0 if thickness is not None else None,
            "role": _clean(layer.get("fonction")),
        })
    if hn is not None:
        structure.append({
            "name": "Couche de forme granulaire",
            "thickness": f"{_fr(hn * 100.0, 1)} cm",
            "thickness_m": hn,
            "role": "hn, entrée de Qng",
        })

    thermal = []
    for layer in gel.get("thermal_layers") or []:
        if not isinstance(layer, dict):
            continue
        name = _clean(layer.get("materiau") or layer.get("material"))
        if not name:
            continue
        thickness = _traced_float(layer.get("epaisseur_m"))
        thermal.append({
            "name": name,
            "thickness": "demi-espace" if layer.get("halfspace") or thickness is None else f"{_fr(thickness, 2)} m",
            "rho": _fr(_traced_float(layer.get("rho_d")), 0),
            "water": _fr(_traced_float(layer.get("w_pct")), 1),
            "lambda_u": _fr(_traced_float(layer.get("lambda_u")), 1),
            "lambda_f": _fr(_traced_float(layer.get("lambda_f")), 1),
            "origin": _thermal_origin(layer, edition_2019=_edition_2019(alize_1d, simpl)),
        })

    sweep_note = ""
    for row in results.get("gel_balayage") or []:
        if not isinstance(row, dict):
            continue
        if not str(row.get("cas") or "").upper().startswith("VL"):
            continue
        if _as_float(row.get("hn_cm")) != 50:
            continue
        sweep_note = (
            "Configuration VL également calculée et conservée : "
            f"couche de forme 50 cm, IA numérique {_fr(row.get('IA_1d'), 3)} °C.j."
        )
        break

    positions = []
    if zpf is not None:
        positions.append(f"Plateforme de calcul : {_fr(zpf * 100.0, 1)} cm sous la surface, à la base des couches de chaussée.")
    if hn is not None:
        positions.append(f"Épaisseur hn de la couche de forme : {_fr(hn * 100.0, 1)} cm.")
    if zpf is not None and hn is not None:
        positions.append(
            f"Arase : {_fr((zpf + hn) * 100.0, 1)} cm sous la surface, à la base de la couche de forme."
        )
    if pf_class:
        positions.append(f"Plateforme visée du dossier : {pf_class}. Cette fiche ne détermine pas l'épaisseur nécessaire à cette classe.")
    positions.append(
        "La colonne numérique place le support thermique à la plateforme de calcul. "
        "hn entre dans Qng et n'est pas une couche de cette colonne."
    )
    return {
        "affaire": _clean(getattr(detail, "affaire_ref", "")),
        "demande": _clean(getattr(detail, "demande_ref", "")),
        "chantier": _clean(getattr(detail, "chantier", "")),
        "reference": _clean(getattr(detail, "reference", "")),
        "nom": _clean(getattr(detail, "nom_calcul", "")),
        "statut": _clean(getattr(detail, "statut", "")),
        "structure": structure,
        "thermal": thermal,
        "positions": positions,
        "ir_source": _traced_source(gel.get("IR") if isinstance(gel.get("IR"), dict) else gel.get("ir")),
        "an_source": _traced_source(gel.get("an")),
        "lines": [
            ("IR", f"{_fr(ir, 3)} °C.j" if ir is not None else ""),
            ("An", f"{_fr(_traced_float(gel.get('an')), 3)} (°C.j)^0,5/m" if _traced_float(gel.get("an")) is not None else ""),
            ("Qg", f"{_fr(_traced_float(gel.get('Qg')), 3)} (°C.j)^0,5" if _traced_float(gel.get("Qg")) is not None else ""),
            ("Qng", f"{_fr(_traced_float(gel.get('Qng')), 3)} (°C.j)^0,5" if _traced_float(gel.get("Qng")) is not None else ""),
            ("Qm", f"{_fr(_traced_float(gel.get('Qm')), 3)} (°C.j)^0,5" if _traced_float(gel.get("Qm")) is not None else ""),
            ("QPF", f"{_fr(_traced_float(gel.get('QPF')), 3)} (°C.j)^0,5" if _traced_float(gel.get("QPF")) is not None else ""),
            ("It", f"{_fr(it, 3)} °C.j" if it is not None else ""),
        ],
        "numerical": {
            "is": f"{_fr(is_1d, 3)} °C.j" if is_1d is not None else "",
            "ia": f"{_fr(ia_1d, 3)} °C.j" if ia_1d is not None else "",
            "ratio": ratio(ia_1d),
            "margin": f"{margin(ia_1d)} °C.j" if margin(ia_1d) else "",
            "avis": _gel_avis(ia_1d, ir),
        },
        "simplified": {
            "is": f"{_fr(is_s, 3)} °C.j" if is_s is not None else "",
            "ia": f"{_fr(ia_s, 3)} °C.j" if ia_s is not None else "",
            "ratio": ratio(ia_s),
            "margin": f"{margin(ia_s)} °C.j" if margin(ia_s) else "",
            "avis": _gel_avis(ia_s, ir),
        },
        "sweep_note": sweep_note,
        "numerical_role": _numerical_role(alize_1d),
        "simplified_role": _simplified_role(simpl),
        "validation": _thermal_validation(alize_1d),
        "hypotheses": _thermal_hypotheses(alize_1d, simpl),
        "equations": _thermal_equations(alize_1d, simpl),
        "charts": _thermal_charts(alize, gel, alize_1d, qpf=_traced_float(gel.get("QPF")), is_1d=is_1d, ia_1d=ia_1d, hn=hn, ir=ir),
        "series": alize_1d.get("series") if isinstance(alize_1d.get("series"), list) else [],
    }


def _thermal_equations(alize_1d: dict, simpl: dict) -> str:
    common = "Qng = An × hn² / (hn + 0,10). QPF = Qng + Qg + Qm. IA = IS / 0,7 + 10."
    if not _edition_2019(alize_1d, simpl):
        return common
    return (
        common + " IS est l'intégrale des températures de surface négatives jusqu'au temps t*, "
        "où la quantité de gel à la plateforme atteint QPF. "
        "H.9, prédimensionnement : IS = [(1 + ā·h)·QPF + b̄·h]². "
        "La vérification retient IA ≥ IR."
    )


def _thermal_charts(alize: dict, gel: dict, alize_1d: dict, *, qpf, is_1d, ia_1d, hn, ir) -> dict[str, str]:
    from app.services.frost_sheet_charts import frost_sheet_svgs

    layers = []
    for layer in alize.get("layers") or []:
        if layer.get("materiau"):
            layers.append({"name": layer.get("materiau"), "epaisseur": layer.get("epaisseur")})
    if hn is not None:
        layers.append({"name": "Couche de forme", "thickness_m": hn})
    series = alize_1d.get("series") if isinstance(alize_1d.get("series"), list) else []
    profil = alize_1d.get("profil_t_star") if isinstance(alize_1d.get("profil_t_star"), list) else []
    from app.services.frost_sheet_charts import thermal_interfaces

    return frost_sheet_svgs(
        series,
        layers,
        qpf=qpf,
        temps_j=_traced_float(alize_1d.get("temps_j")),
        is_c_j=is_1d,
        ia_c_j=ia_1d,
        ir=ir,
        profil=profil or None,
        interfaces=thermal_interfaces(gel.get("thermal_layers") if isinstance(gel.get("thermal_layers"), list) else []),
    )


def _edition_2019(alize_1d: dict, simpl: dict) -> bool:
    solver = str((alize_1d or {}).get("solver_id") or "")
    version = str((simpl or {}).get("methode_version") or (simpl or {}).get("methode") or "")
    return solver == "propagate_frost_2019" or "H.9" in version


def _thermal_origin(layer: dict, *, edition_2019: bool) -> str:
    source = _traced_source(layer.get("rho_d"))
    if not edition_2019:
        return source or "Tableau G.9 du moteur"
    if source and "saisie" in source.lower():
        return "Saisie"
    return "D.16"


def _thermal_hypotheses(alize_1d: dict, simpl: dict) -> str:
    if _edition_2019(alize_1d, simpl):
        return (
            "Hypothèses de projet : gélivité du sol support, caractère non gélif des matériaux, "
            "coefficient An, quantité de gel admissible Qg et protection mécanique Qm. "
            "Les caractéristiques thermiques non saisies sont les valeurs conventionnelles du tableau D.16 "
            "de la NF P 98-086:2019."
        )
    return _THERMAL_HYPOTHESES


def _simplified_role(simpl: dict) -> str:
    version = str(simpl.get("methode_version") or simpl.get("methode") or "")
    if "H.9" in version:
        return "Méthode simplifiée H.9 : prédimensionnement informatif. Ce n'est pas le résultat numérique."
    return "Méthode simplifiée historique, équations 11-12. Ce résultat n'est pas un résultat H.9."


def _numerical_role(alize_1d: dict) -> str:
    solver = str(alize_1d.get("solver_id") or "")
    if alize_1d.get("status") == "non_demande":
        return "Solveur numérique non exécuté pour cette révision."
    if solver == "propagate_frost_2019":
        return "Solveur propagate_frost_2019 exécuté, scénario du paragraphe 6.2.2."
    return (
        "Solveur historique propagate_frost exécuté. "
        "Qualification normative non démontrée. Utilisable en étude."
    )


def _thermal_validation(alize_1d: dict) -> str:
    solver = str(alize_1d.get("solver_id") or "")
    if alize_1d.get("status") == "non_demande":
        return "Aucun solveur numérique n'a été exécuté. Le résultat de cette révision est la méthode simplifiée indiquée."
    if solver == "propagate_frost_2019":
        return (
            "Solveur propagate_frost_2019, scénario du paragraphe 6.2.2, tableau D.16. "
            "La vérification compare IA à IR."
        )
    return (
        "Validation du moteur : non démontrée. Le solveur exécuté est le modèle historique propagate_frost, "
        "avec un palier initial de 1 °C jusqu'à la plateforme. "
        "Le profil du paragraphe 6.2.2 n'est pas le chemin de ce résultat. "
        "La précision absolue de 0,5 % sur QPF(t) n'est pas démontrée. "
        "Le moteur est utilisable en étude. Il n'est pas qualifié conforme à la norme."
    )


_THERMAL_VALIDATION = (
    "Validation du moteur : non démontrée pour le chemin qui a produit ce résultat. "
    "Le solveur exécuté est le modèle historique, avec un palier initial de 1 °C jusqu'à la plateforme. "
    "Le profil du paragraphe 6.2.2 et l'annexe H ne sont pas appelés par cette fiche. "
    "Les jeux de l'annexe I ne sont pas disponibles dans le dépôt. "
    "La convergence du pas de temps ne valide pas le calcul à elle seule."
)
_THERMAL_HYPOTHESES = (
    "Hypothèses à confirmer : gélivité du sol support, caractère non gélif des matériaux d'apport, "
    "An, Qg, Qm et assimilation thermique du support au Sol A du tableau G.9. "
    "La classe GTR ne fournit pas ces valeurs."
)
def _thermal_conclusion_text(facts: dict) -> str:
    """IA, IR, marge et avis du calcul enregistré. Le numérique absent ne masque pas le contrôle H.9."""
    numerical = facts.get("numerical") or {}
    simplified = facts.get("simplified") or {}
    ir = next((value for label, value in facts.get("lines") or [] if label == "IR" and value), "")
    if numerical.get("ia"):
        return (
            f"IA = {numerical['ia']}. IR = {ir or '—'}. "
            f"Marge thermique IA − IR = {numerical.get('margin') or '—'}. "
            f"Avis : {numerical.get('avis') or '—'}. "
            "La précision de 0,5 % sur QPF(t) à chaque instant n'est pas démontrée. "
            "Résultat utilisable en étude. "
            "Le contrôle simplifié reste séparé et ne modifie pas l'épaisseur retenue."
        )
    if simplified.get("ia"):
        return (
            "Contrôle simplifié H.9, sous les hypothèses thermiques retenues : "
            f"IA = {simplified['ia']}. IR = {ir or '—'}. "
            f"Marge IA − IR = {simplified.get('margin') or '—'}. "
            f"Avis : {simplified.get('avis') or '—'}. "
            "Le solveur numérique n'a pas été exécuté. Ce contrôle ne le remplace pas."
        )
    return (
        f"IA = —. IR = {ir or '—'}. Marge thermique IA − IR = —. Avis : —. "
        "Aucun indice admissible n'est enregistré."
    )


def _thermal_html_section(alize_or_detail: Any) -> str:
    if hasattr(alize_or_detail, "alize"):
        detail = alize_or_detail
    else:
        detail = type("_GelDetail", (), {"alize": alize_or_detail})()
    facts = _thermal_facts(detail)
    structure = "".join(
        "<tr>"
        f"<td>{_esc(row['name'])}</td><td>{_esc(row['thickness'])}</td><td>{_esc(row['role'])}</td>"
        "</tr>"
        for row in facts["structure"]
    )
    thermal = "".join(
        "<tr>"
        f"<td>{_esc(row['name'])}</td><td>{_esc(row['thickness'])}</td>"
        f"<td>{_esc(row['rho'])}</td><td>{_esc(row['water'])}</td>"
        f"<td>{_esc(row['lambda_u'])}</td><td>{_esc(row['lambda_f'])}</td>"
        f"<td>{_esc(row['origin'])}</td></tr>"
        for row in facts["thermal"]
    )
    quantities = "".join(
        f"<div class='meta-line'><b>{_esc(label)} :</b> {_esc(value)}</div>"
        for label, value in facts["lines"]
        if value
    )
    positions = "".join(f"<div class='meta-line'>{_esc(line)}</div>" for line in facts["positions"])

    def method_box(title, role, values):
        rows = "".join(
            f"<div class='meta-line'><b>{_esc(label)} :</b> {_esc(values[key])}</div>"
            for label, key in (
                ("IS", "is"),
                ("IA", "ia"),
                ("IA / IR", "ratio"),
                ("IA − IR", "margin"),
                ("Avis", "avis"),
            )
            if values.get(key)
        )
        return (
            f"<div class='box'><h3>{_esc(title)}</h3>"
            f"<div class='meta-line'>{_esc(role)}</div>{rows}</div>"
        )

    climate = ""
    if facts["ir_source"]:
        climate += f"<div class='meta-line'><b>Origine de IR :</b> {_esc(facts['ir_source'])}</div>"
    if facts["an_source"]:
        climate += f"<div class='meta-line'><b>Origine de An :</b> {_esc(facts['an_source'])}</div>"
    sweep = f"<div class='meta-line'>{_esc(facts['sweep_note'])}</div>" if facts["sweep_note"] else ""
    return f"""
<div class="page-break"></div>
<h1>VÉRIFICATION AU GEL-DÉGEL DES STRUCTURES DE CHAUSSÉES</h1>
<div class="case">{_esc(facts['nom'])}</div>
<div class="section"><div class="section-title">Identification</div><div class="section-body">
  <div class="meta-line"><b>Affaire :</b> {_esc(facts['affaire'])}</div>
  <div class="meta-line"><b>Demande :</b> {_esc(facts['demande'])}</div>
  <div class="meta-line"><b>Chantier :</b> {_esc(facts['chantier'])}</div>
  <div class="meta-line"><b>Calcul :</b> {_esc(facts['reference'])}</div>
  <div class="meta-line"><b>État administratif :</b> {_esc(facts['statut'])}</div>
</div></div>
<div class="section"><div class="section-title">Structure étudiée</div><div class="section-body" style="padding:0">
  <table><thead><tr><th>Couche</th><th>Épaisseur</th><th>Rôle</th></tr></thead>
  <tbody>{structure}</tbody></table>
</div><div class="section-body">{facts["charts"].get("structure", "")}{positions}</div></div>
<div class="section"><div class="section-title">Hypothèses climatiques et thermiques</div><div class="section-body">
  {climate}
  <div class="meta-line">{_esc(facts["hypotheses"])}</div>
</div><div class="section-body" style="padding:0">
  <table><thead><tr><th>Couche</th><th>h</th><th>ρd [kg/m³]</th><th>w [%]</th><th>λng [W/(m·K)]</th><th>λg [W/(m·K)]</th><th>Origine</th></tr></thead>
  <tbody>{thermal}</tbody></table>
</div></div>
<div class="section"><div class="section-title">Calcul de QPF</div><div class="section-body">
  <div class="meta-line">{_esc(facts['equations'])}</div>
  {quantities}
</div></div>
<div class="section"><div class="section-title">Transmission du gel</div><div class="section-body">{facts["charts"].get("transmission", "")}</div></div>
<div class="grid2">
  {method_box("Résultat numérique 1D", facts["numerical_role"], facts["numerical"])}
  {method_box("Contrôle simplifié", facts["simplified_role"], facts["simplified"])}
</div>
<div class="section"><div class="section-title">Conclusion technique</div><div class="section-body">
  <div class="meta-line">{_esc(facts["validation"])}</div>
  {sweep}
</div></div>
<div class="conclusion"><b>Conclusion.</b> {_esc(_thermal_conclusion_text(facts))}</div>
<div class="section"><div class="section-title">Graphiques complémentaires</div><div class="section-body">{facts["charts"].get("temperatures", "")}{facts["charts"].get("indices", "")}{facts["charts"].get("front", "")}</div></div>
"""


def _thermal_html_document(detail: Any) -> str:
    facts = _thermal_facts(detail)
    section = _thermal_html_section(detail).replace('<div class="page-break"></div>\n', "", 1)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"/>
<title>{_esc(facts['reference'])} — VÉRIFICATION AU GEL-DÉGEL</title>
<style>
@page {{ size: A4; margin: 14mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "Segoe UI", Arial, sans-serif; color: #172033; margin: 0; font-size: 11.5px; line-height: 1.35; }}
.header {{ background: #003170; color: #fff; padding: 10px 14px; display: flex; justify-content: space-between; font-weight: 700; }}
.yellow {{ height: 4px; background: #ffcc00; }}
h1 {{ color: #003170; font-size: 15px; margin: 14px 0 4px; }}
.case {{ font-weight: 800; font-size: 13px; margin-bottom: 12px; }}
.section {{ border: 1px solid #d0d7e2; margin: 10px 0; }}
.section-title {{ background: #eef2f7; color: #003170; font-weight: 800; font-size: 11px; letter-spacing: 0.04em; text-transform: uppercase; padding: 6px 10px; border-bottom: 1px solid #d0d7e2; }}
.section-body {{ padding: 10px; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ border: 1px solid #d0d7e2; padding: 6px 8px; text-align: left; }}
th {{ background: #f8fafc; color: #003170; font-size: 10px; text-transform: uppercase; }}
.grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.box {{ border: 1px solid #d0d7e2; padding: 10px; }}
.box h3 {{ margin: 0 0 8px; color: #003170; font-size: 11px; text-transform: uppercase; }}
.conclusion {{ background: #ecfdf5; border: 1px solid #a7f3d0; padding: 10px 12px; margin-top: 10px; }}
.footer {{ margin-top: 18px; padding-top: 8px; border-top: 1px solid #d0d7e2; display: flex; justify-content: space-between; color: #69758a; font-size: 10px; }}
.meta-line {{ margin: 3px 0; }}
</style></head><body>
<div class="header"><div>{_esc(facts['affaire'] or facts['reference'])} — VÉRIFICATION AU GEL-DÉGEL</div><div>{_esc(facts['reference'])}</div></div>
<div class="yellow"></div>
{section}
<div class="footer"><div>C2-LIMITÉ : Propriété de NGE · RaLab5</div><div>{_esc(facts['reference'])}</div></div>
</body></html>"""


def _pdf_quantity(facts, label: str):
    for name, value in facts.get("lines") or []:
        if name == label and value:
            try:
                return float(str(value).split()[0].replace(",", ".").replace("\u202f", ""))
            except ValueError:
                return None
    return None


def _front_interfaces(facts) -> list[tuple[float, str]]:
    from app.services.frost_sheet_charts import thermal_interfaces

    return thermal_interfaces(facts.get("thermal") or [])


def _series_pairs(series, key):
    return [
        (float(item["t_j"]), float(item[key]))
        for item in series or []
        if isinstance(item, dict) and item.get("t_j") is not None and item.get(key) is not None
    ]


def _pdf_structure_chart(state, left, right, facts, ensure) -> None:
    import fitz

    from app.services.frost_sheet_charts import draw_structure

    if not facts.get("structure"):
        return
    ensure(210)
    draw_structure(state["page"], fitz.Rect(left, state["y"], right, state["y"] + 200), facts.get("structure") or [])
    state["y"] += 208


def _pdf_transmission_chart(state, left, right, facts, ensure) -> None:
    import fitz

    from app.services.frost_sheet_charts import draw_h3

    series = facts.get("series") or []
    if len(series) < 2:
        return
    ensure(250)
    is_value = None
    ia_value = None
    numerical = facts.get("numerical") or {}
    for raw, target in ((numerical.get("is"), "is"), (numerical.get("ia"), "ia")):
        if not raw:
            continue
        try:
            number = float(str(raw).split()[0].replace(",", "."))
        except ValueError:
            number = None
        if target == "is":
            is_value = number
        else:
            ia_value = number
    draw_h3(
        state["page"],
        fitz.Rect(left, state["y"], right, state["y"] + 240),
        series,
        qpf=_pdf_quantity(facts, "QPF"),
        is_value=is_value,
        ia=ia_value,
        ir=_pdf_quantity(facts, "IR"),
    )
    state["y"] += 248


def _pdf_complementary_charts(state, left, right, facts, ensure, new_page) -> None:
    import fitz

    from app.services.frost_sheet_charts import draw_time_chart

    series = facts.get("series") or []
    if len(series) < 2:
        return
    new_page()
    charts = [
        ("Températures", [
            {"label": "Surface", "points": _series_pairs(series, "t_surface")},
            {"label": "Plateforme", "points": _series_pairs(series, "t_platform")},
        ], "Temps (j)", "T (°C)", [(0.0, "0 °C")], False, ""),
        ("Indices de gel cumulés", [
            {"label": "IS(t) surface", "points": _series_pairs(series, "is")},
            {"label": "It(t) plateforme", "points": _series_pairs(series, "i_platform")},
        ], "Temps (j)", "°C.j", [], False, ""),
        ("Front de gel", [
            {"label": "Front de gel", "points": _series_pairs(series, "zgel_m")},
        ], "Temps (j)", "Profondeur (m)", _front_interfaces(facts), True, "La couche de forme n'est pas calculée dans ce front."),
    ]
    for title, traces, xlabel, ylabel, hlines, y_down, note in charts:
        ensure(190)
        draw_time_chart(
            state["page"],
            fitz.Rect(left, state["y"], right, state["y"] + 180),
            title, traces, xlabel=xlabel, ylabel=ylabel, hlines=hlines, y_down=y_down, note=note,
        )
        state["y"] += 190


def _thermal_pdf_bytes(detail: Any) -> bytes:
    import fitz

    facts = _thermal_facts(detail)
    font_r, font_b, file_r, file_b = _pdf_fonts()
    blue = (0 / 255, 49 / 255, 112 / 255)
    yellow = (1.0, 204 / 255, 0.0)
    ink = (0.10, 0.13, 0.18)
    muted = (0.38, 0.43, 0.50)
    white = (1, 1, 1)
    line_gray = (0.82, 0.85, 0.89)
    row_alt = (0.96, 0.97, 0.98)
    box_gray = (0.965, 0.97, 0.975)
    box_green = (0.925, 0.955, 0.925)
    left, right = 32.0, 563.0
    width = right - left
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="FR", fontfile=file_r)
    page.insert_font(fontname="FB", fontfile=file_b)
    state = {"page": page, "y": 50.0}

    def text(x, y, value, size=9, bold=False, color=ink):
        shown = _clean(value)
        if not shown:
            return
        state["page"].insert_text((x, y), shown, fontsize=size, fontname="FB" if bold else "FR", color=color)

    def new_page():
        fresh = doc.new_page(width=595, height=842)
        fresh.insert_font(fontname="FR", fontfile=file_r)
        fresh.insert_font(fontname="FB", fontfile=file_b)
        fresh.draw_rect(fitz.Rect(0, 0, 595, 26), color=blue, fill=blue)
        fresh.draw_rect(fitz.Rect(0, 26, 595, 30), color=yellow, fill=yellow)
        state["page"] = fresh
        banner = f"{facts['affaire'] or facts['reference']}  |  VÉRIFICATION AU GEL-DÉGEL"
        text(14, 17, banner, size=8, bold=True, color=white)
        ref = facts["reference"]
        ref_w = font_b.text_length(ref, fontsize=8)
        text(581 - ref_w, 17, ref, size=8, bold=True, color=white)
        state["y"] = 50.0

    def ensure(needed):
        if state["y"] + needed > 790:
            new_page()

    page.draw_rect(fitz.Rect(0, 0, 595, 26), color=blue, fill=blue)
    page.draw_rect(fitz.Rect(0, 26, 595, 30), color=yellow, fill=yellow)
    text(14, 17, f"{facts['affaire'] or facts['reference']}  |  VÉRIFICATION AU GEL-DÉGEL", size=8, bold=True, color=white)
    ref_w = font_b.text_length(facts["reference"], fontsize=8)
    text(581 - ref_w, 17, facts["reference"], size=8, bold=True, color=white)
    text(left, state["y"], "VÉRIFICATION AU GEL-DÉGEL DES STRUCTURES DE CHAUSSÉES", size=12, bold=True, color=blue)
    state["y"] += 18
    for line in _wrap(facts["nom"], font_b, 11, width):
        text(left, state["y"], line, size=11, bold=True, color=blue)
        state["y"] += 14
    identity = " — ".join(part for part in (facts["demande"], facts["chantier"], facts["statut"]) if part)
    for line in _wrap(identity, font_r, 8.5, width):
        text(left, state["y"], line, size=8.5, color=muted)
        state["y"] += 11
    state["y"] += 6

    def paragraph(title, lines):
        prepared = []
        for line in lines:
            prepared.extend(_wrap(line, font_r, 8.5, width - 16))
        if not prepared:
            return
        ensure(28 + 11 * len(prepared))
        state["page"].draw_rect(
            fitz.Rect(left, state["y"], right, state["y"] + 22 + 11 * len(prepared)),
            color=box_gray, fill=box_gray,
        )
        text(left + 8, state["y"] + 14, title, size=9, bold=True, color=blue)
        cursor = state["y"] + 28
        for line in prepared:
            text(left + 8, cursor, line, size=8.5)
            cursor += 11
        state["y"] = cursor + 8

    paragraph("Identification", [
        f"Affaire : {facts['affaire']}" if facts["affaire"] else "",
        f"Demande : {facts['demande']}" if facts["demande"] else "",
        f"Calcul : {facts['reference']}" if facts["reference"] else "",
        f"État administratif : {facts['statut']}" if facts["statut"] else "",
    ])
    headers = ["Couche", "Épaisseur", "Rôle"]
    cols = [250, 120, 161]
    rows = [[row["name"], row["thickness"], row["role"]] for row in facts["structure"]]
    _pdf_table(state, text, font_r, left, right, cols, "Structure étudiée", headers, rows, blue, white, ink, line_gray, row_alt, ensure)
    _pdf_structure_chart(state, left, right, facts, ensure)
    paragraph("Position de la plateforme et de l'arase", facts["positions"])
    paragraph("Hypothèses", [facts["ir_source"], facts["an_source"], facts["hypotheses"]])
    _pdf_table(
        state, text, font_r, left, right,
        [108, 48, 62, 40, 78, 78, 117],
        "Caractéristiques thermiques",
        ["Couche", "h", "ρd kg/m³", "w %", "λng W/(m·K)", "λg W/(m·K)", "Origine"],
        [[row["name"], row["thickness"], row["rho"], row["water"], row["lambda_u"], row["lambda_f"], row["origin"]] for row in facts["thermal"]],
        blue, white, ink, line_gray, row_alt, ensure,
    )
    paragraph("Calcul de QPF", [
        facts["equations"],
        *[f"{label} : {value}" for label, value in facts["lines"] if value],
    ])
    _pdf_transmission_chart(state, left, right, facts, ensure)

    def method_lines(title, role, values):
        lines = [role]
        for label, key in (("IS", "is"), ("IA", "ia"), ("IA / IR", "ratio"), ("IA − IR", "margin"), ("Avis", "avis")):
            if values.get(key):
                lines.append(f"{label} : {values[key]}")
        paragraph(title, lines)

    method_lines("Résultat numérique 1D", facts["numerical_role"], facts["numerical"])
    method_lines("Contrôle simplifié", facts["simplified_role"], facts["simplified"])
    conclusion_lines = _wrap(
        _thermal_conclusion_text(facts),
        font_r, 8.5, width - 16,
    )
    ensure(24 + 11 * len(conclusion_lines))
    state["page"].draw_rect(
        fitz.Rect(left, state["y"], right, state["y"] + 22 + 11 * len(conclusion_lines)),
        color=box_green, fill=box_green,
    )
    text(left + 8, state["y"] + 14, "CONCLUSION", size=9, bold=True, color=blue)
    cursor = state["y"] + 28
    for line in conclusion_lines:
        text(left + 8, cursor, line, size=8.5)
        cursor += 11
    state["y"] = cursor + 8
    _pdf_complementary_charts(state, left, right, facts, ensure, new_page)

    pages = list(doc)
    total = len(pages)
    center = " — ".join(part for part in (facts["affaire"], facts["demande"]) if part)
    center_w = font_r.text_length(center, fontsize=7.5)
    for index, sheet in enumerate(pages, start=1):
        sheet.draw_line(fitz.Point(left, 808), fitz.Point(right, 808), color=line_gray, width=0.6)
        sheet.insert_text((left, 822), "C2-LIMITÉ : Propriété de NGE", fontsize=7.5, fontname="FR", color=muted)
        sheet.insert_text(((595 - center_w) / 2, 822), center, fontsize=7.5, fontname="FR", color=muted)
        label = f"{index} / {total}"
        label_w = font_r.text_length(label, fontsize=7.5)
        sheet.insert_text((right - label_w, 822), label, fontsize=7.5, fontname="FR", color=muted)
    doc.set_metadata({"title": facts["reference"], "author": "RaLab5"})
    doc.subset_fonts()
    payload = doc.tobytes()
    doc.close()
    return payload


def _pdf_table(state, text, font, left, right, cols, title, headers, rows, blue, white, ink, line, alt, ensure):
    wrapped = []
    for row in rows:
        cells = []
        height = 16
        for value, col in zip(row, cols):
            lines = _wrap(value, font, 7.5, col - 8) or [""]
            cells.append(lines)
            height = max(height, 6 + 9 * len(lines))
        wrapped.append((cells, height))
    ensure(20 + 16 + sum(item[1] for item in wrapped))
    text(left, state["y"], title, size=10, bold=True, color=blue)
    state["y"] += 8
    state["page"].draw_rect(fitz_rect(left, state["y"], right, state["y"] + 16), color=blue, fill=blue)
    x = left
    for header, col in zip(headers, cols):
        text(x + 4, state["y"] + 11, header, size=7, bold=True, color=white)
        x += col
    state["y"] += 16
    for index, (cells, height) in enumerate(wrapped):
        if index % 2 == 1:
            state["page"].draw_rect(fitz_rect(left, state["y"], right, state["y"] + height), color=alt, fill=alt)
        state["page"].draw_rect(fitz_rect(left, state["y"], right, state["y"] + height), color=line, width=0.4)
        x = left
        for lines, col in zip(cells, cols):
            cursor = state["y"] + 11
            for line_text in lines:
                text(x + 4, cursor, line_text, size=7.5, color=ink)
                cursor += 9
            x += col
        state["y"] += height
    state["y"] += 10


def fitz_rect(x0, y0, x1, y1):
    import fitz
    return fitz.Rect(x0, y0, x1, y1)


def _fiche_extra_html(alize: dict, detail: Any = None) -> str:
    """Modules optionnels (sensibilité Eeq, gel). Absents tant que le calcul n'a pas ces données."""
    from app.services.alize_gel import compose_gel_view

    results = alize.get("results") or {}
    sens = results.get("sensibilite") or {}
    gel_raw = compose_gel_view(alize.get("gel") or {}, (results.get("gel") or {}))
    show_eeq = _sensibilite_has_data(sens if isinstance(sens, dict) else {})
    show_gel = _gel_has_data(gel_raw if isinstance(gel_raw, dict) else {}, results)
    if not show_eeq and not show_gel:
        return ""
    rows = "".join(
        f"<tr><td>{_esc(r.get('Eeq_mpa'))}</td><td>{_num(r.get('epsZ_udef'))}</td>"
        f"<td>{_num(r.get('taux_pct'))}</td><td>{_num(r.get('marge_pct'))}</td>"
        f"<td>{_esc(r.get('avis'))}</td></tr>"
        for r in (sens.get("rows") or [])
    ) or "<tr><td colspan='5'>—</td></tr>"
    eeq_min = (sens.get("eeq_min") or {}).get("Eeq_min_mpa") if isinstance(sens, dict) else None
    couche = _clean(sens.get("couche")) if isinstance(sens, dict) else ""
    subtitle = "Module homogène équivalent — pas un EV2"
    if couche:
        subtitle = f"Module homogène équivalent — {couche} — pas un EV2"
    status = _clean(sens.get("eeq_retenu_status")) if isinstance(sens, dict) else ""
    status_html = f" · statut = {_esc(status)}" if status else ""
    axes = sens.get("axes") if isinstance(sens, dict) and isinstance(sens.get("axes"), dict) else {}
    axes_html = ""
    if _clean(axes.get("x")) or _clean(axes.get("y")):
        axes_html = (
            f'<div class="meta-line" style="margin-top:8px">Axe X = {_esc(axes.get("x") or "—")}'
            f' · Axe Y = {_esc(axes.get("y") or "—")}.</div>'
        )
    eeq_block = f"""
<div class="page-break"></div>
<h1>FICHE 2 — ÉTUDE DE SENSIBILITÉ Eeq</h1>
<div class="subtitle">{_esc(subtitle)}</div>
<div class="meta-line"><b>Eeq,min :</b> {_esc(eeq_min)} MPa (intersection εz = εz,adm)</div>
<div class="meta-line"><b>Eeq retenu :</b> {_esc(sens.get('eeq_retenu_mpa'))} MPa{status_html}</div>
<table>
  <thead><tr><th>Eeq [MPa]</th><th>εz [µdéf]</th><th>Taux %</th><th>Marge %</th><th>Avis</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
{axes_html}
"""
    gel_block = _thermal_html_section(detail if detail is not None else type("_GelDetail", (), {"alize": alize})()) if show_gel else ""
    parts = []
    if show_eeq:
        parts.append(eeq_block)
    if show_gel:
        parts.append(gel_block)
    return "".join(parts)


def _crit(criteria: list[dict], key: str) -> dict:
    for c in criteria or []:
        if key in str(c.get("critere") or ""):
            return c
    return {}


def build_annexe_html(detail: Any) -> str:
    if _edition_mode(detail) == "thermal":
        return _thermal_html_document(detail)
    alize = detail.alize or {}
    layers = alize.get("layers") or []
    criteria = alize.get("criteria") or []
    traffic = alize.get("traffic") or {}
    platform = alize.get("platform") or {}
    params = alize.get("params") or {}
    results = alize.get("results") or {}

    label = _structure_label(layers, platform)
    avis, avis_color = _avis(results, criteria)
    crit_t = _crit(criteria, "epsilonT") or _crit(criteria, "fatigue")
    crit_z = _crit(criteria, "epsilonZ") or _crit(criteria, "plateforme")

    charge, pression, rayon, entraxe = _charge_display(params)
    structure_rows = _structure_rows(layers, platform)
    layers_rows = ""
    for row in structure_rows:
        module = _fr(row["module"], 0) if row["module"] is not None else "—"
        poisson = _fr(row["poisson"], 2) if row["poisson"] is not None else "—"
        layers_rows += (
            f"<tr><td>{_esc(row['name'])}</td>"
            f"<td>{_esc(row['thickness'])}</td>"
            f"<td>{_esc(module)}</td>"
            f"<td>{_esc(poisson)}</td></tr>"
        )
    if not layers_rows:
        layers_rows = "<tr><td colspan='4'>—</td></tr>"
    material_note = _material_validation_note(layers)

    conso_t = crit_t.get("consommation")
    conso_z = crit_z.get("consommation")
    taux_t = f"{float(conso_t) * 100:.1f} %" if conso_t is not None else "—"
    taux_z = f"{float(conso_z) * 100:.1f} %" if conso_z is not None else "—"

    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"/>
<title>{_esc(detail.reference)} — CALCUL MÉCANIQUE</title>
<style>
@page {{ size: A4; margin: 14mm; }}
* {{ box-sizing: border-box; }}
body {{
  font-family: "Segoe UI", Arial, sans-serif;
  color: #172033;
  margin: 0;
  font-size: 11.5px;
  line-height: 1.35;
}}
.header {{
  background: #003170;
  color: #fff;
  padding: 10px 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 700;
}}
.yellow {{ height: 4px; background: #ffcc00; }}
h1 {{
  color: #003170;
  font-size: 15px;
  margin: 14px 0 4px;
  letter-spacing: 0.02em;
}}
.subtitle {{ color: #69758a; font-size: 11px; margin-bottom: 6px; }}
.case {{ font-weight: 800; font-size: 13px; margin-bottom: 12px; }}
.section {{
  border: 1px solid #d0d7e2;
  margin: 10px 0;
}}
.section-title {{
  background: #eef2f7;
  color: #003170;
  font-weight: 800;
  font-size: 11px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  padding: 6px 10px;
  border-bottom: 1px solid #d0d7e2;
}}
.section-body {{ padding: 10px; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ border: 1px solid #d0d7e2; padding: 6px 8px; text-align: left; }}
th {{ background: #f8fafc; color: #003170; font-size: 10px; text-transform: uppercase; }}
.grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.box {{ border: 1px solid #d0d7e2; padding: 10px; }}
.box h3 {{ margin: 0 0 8px; color: #003170; font-size: 11px; text-transform: uppercase; }}
.avis {{
  display: inline-block;
  padding: 4px 10px;
  font-weight: 900;
  letter-spacing: 0.04em;
  color: #fff;
  background: {avis_color};
}}
.conclusion {{
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  padding: 10px 12px;
  margin-top: 10px;
}}
.footer {{
  margin-top: 18px;
  padding-top: 8px;
  border-top: 1px solid #d0d7e2;
  display: flex;
  justify-content: space-between;
  color: #69758a;
  font-size: 10px;
}}
.meta-line {{ margin: 3px 0; }}
@media print {{
  .no-print {{ display: none !important; }}
  body {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .page-break {{ page-break-before: always; }}
}}
</style></head><body>
<div class="header">
  <div>{_esc(detail.affaire_ref or detail.reference)} — CALCUL MÉCANIQUE</div>
  <div>Fiche {_esc(detail.indice or 'R0')} · {_esc(detail.reference)}</div>
</div>
<div class="yellow"></div>

<h1>DIMENSIONNEMENT DES STRUCTURES DE CHAUSSÉES</h1>
<div class="subtitle">Méthode rationnelle LCPC-Sétra — modèle élastique multicouche</div>
<div class="case">{_esc(label)}</div>

<div class="section">
  <div class="section-title">Signalement du calcul</div>
  <div class="section-body">
    <div class="meta-line"><b>Étude / calcul :</b> {_esc(detail.nom_calcul)} · {_esc(detail.reference)}</div>
    <div class="meta-line"><b>Affaire :</b> {_esc(detail.affaire_ref)} — {_esc(detail.chantier)}</div>
    <div class="meta-line"><b>Chargement :</b> {_esc(charge)} · p={_esc(pression)} MPa · a={_esc(rayon)} m · entraxe={_esc(entraxe)} m</div>
    <div class="meta-line"><b>Trafic :</b> {_esc(_traffic_phrase(traffic, results))} · risque={_esc(traffic.get('risque'))}%</div>
    <div class="meta-line"><b>Formules :</b> NPL = MJA × 365 × durée · NE = NPL × CAM · εz,adm = A × NE^(-0,222)</div>
  </div>
</div>

<div class="section">
  <div class="section-title">Structure modélisée</div>
  <div class="section-body" style="padding:0">
    <table>
      <thead><tr><th>Couche</th><th>Épaisseur</th><th>Module E (MPa)</th><th>Poisson</th></tr></thead>
      <tbody>{layers_rows}</tbody>
    </table>
  </div>
</div>

<div class="section">
  <div class="section-title">Tableau de synthèse mécanique</div>
  <div class="section-body" style="padding:0">
    <table>
      <thead>
        <tr>
          <th>Niveau</th><th>εt (µdéf)</th><th>εz (µdéf)</th><th>Avis</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>Base assise / sommet PF</td>
          <td>{_num(results.get('epsT_calc'))}</td>
          <td>{_num(results.get('epsZ_calc'))}</td>
          <td><span class="avis">{avis}</span></td>
        </tr>
      </tbody>
    </table>
  </div>
</div>

<div class="grid2">
  <div class="box">
    <h3>Valeur admissible — couche critique</h3>
    <div class="meta-line"><b>Matériau :</b> {_esc(crit_t.get('materiau') or '—')}</div>
    <div class="meta-line"><b>εt admissible :</b> {_num(results.get('epsT_adm') or crit_t.get('valeur_admissible'))} µdéf</div>
    <div class="meta-line"><b>εt calculé :</b> {_num(results.get('epsT_calc') or crit_t.get('valeur_calculee'))} µdéf</div>
    <div class="meta-line"><b>Taux fatigue :</b> {_esc(taux_t)}</div>
    <div class="meta-line"><b>Statut :</b> {_esc(crit_t.get('statut') or '—')}</div>
  </div>
  <div class="box">
    <h3>Valeur admissible — plateforme</h3>
    <div class="meta-line"><b>Classe :</b> {_esc(platform.get('classe') or crit_z.get('materiau') or 'PF')}</div>
    <div class="meta-line"><b>εz admissible :</b> {_num(results.get('epsZ_adm') or crit_z.get('valeur_admissible'))} µdéf</div>
    <div class="meta-line"><b>εz calculé :</b> {_num(results.get('epsZ_calc') or crit_z.get('valeur_calculee'))} µdéf</div>
    <div class="meta-line"><b>Taux plateforme :</b> {_esc(taux_z)}</div>
    <div class="meta-line"><b>Statut :</b> {_esc(crit_z.get('statut') or '—')}</div>
  </div>
</div>

<div class="conclusion">
  <b>Avis mécanique — {avis}</b><br/>
  {_esc(results.get('conclusion') or 'Lancer le calcul pour générer la conclusion mécanique.')}
  <br/>
  <span style="color:#69758a">{_esc(results.get('observations') or '')}</span>
  <div class="meta-line"><b>État administratif du calcul :</b> {_esc(getattr(detail, 'statut', '') or '—')}</div>
  {f'<div class="meta-line"><b>{_esc(material_note)}</b></div>' if material_note else ''}
</div>

{_fiche_extra_html(alize, detail)}

<div class="footer">
  <div>C2-LIMITÉ : Propriété de NGE · RaLab5</div>
  <div>Calcul multicouche · {_esc(detail.auteur or '')}</div>
</div>

<div class="no-print" style="margin-top:16px">
  <button onclick="window.print()" style="background:#003170;color:#fff;border:0;padding:8px 14px;border-radius:6px;font-weight:700;cursor:pointer">
    Imprimer / PDF
  </button>
</div>
</body></html>"""



import json
import re
from pathlib import Path


def _clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"none", "null"}:
        return ""
    return text


def _as_float(value: Any) -> float | None:
    text = _clean(value).replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _fr(value: Any, digits: int = 2) -> str:
    number = _as_float(value)
    if number is None:
        return "—"
    sign = "-" if number < 0 else ""
    number = abs(number)
    raw = f"{number:.{digits}f}"
    if "." in raw:
        whole, frac = raw.split(".")
    else:
        whole, frac = raw, ""
    groups = []
    while whole:
        groups.append(whole[-3:])
        whole = whole[:-3]
    whole = " ".join(reversed(groups))
    if digits <= 0:
        return f"{sign}{whole}"
    return f"{sign}{whole},{frac}"


def _fr_signed(value: Any, digits: int = 2) -> str:
    number = _as_float(value)
    if number is None:
        return "—"
    if number < 0:
        return "−" + _fr(abs(number), digits)
    return "+" + _fr(number, digits)


def _cm_label(value: Any) -> str:
    number = _as_float(value)
    if number is None:
        return "—"
    if abs(number - round(number)) < 1e-6:
        return f"{int(round(number))} cm"
    return f"{_fr(number, 1)} cm"


def _comment_field(comment: str, name: str) -> float | None:
    match = re.search(rf"{name}\s*=\s*([0-9]+(?:[.,][0-9]+)?)", comment or "", re.IGNORECASE)
    if not match:
        return None
    return _as_float(match.group(1))


def _is_platform_layer(layer: dict) -> bool:
    code = str(layer.get("materiau") or "").upper()
    fonction = str(layer.get("fonction") or "").lower()
    famille = str(layer.get("famille") or "").lower()
    return code.startswith("PF") or fonction in {"plateforme", "arase"} or famille in {"plateforme", "arase"}


def _avis_label(statut: str) -> str:
    text = _clean(statut).lower()
    if "non conforme" in text:
        return "NON CONFORME"
    if "limite" in text:
        return "LIMITE"
    if "conforme" in text:
        return "CONFORME"
    return _clean(statut).upper() or "—"


def _pdf_fonts():
    import fitz

    pairs = (
        (Path(r"C:\Windows\Fonts\calibri.ttf"), Path(r"C:\Windows\Fonts\calibrib.ttf")),
        (Path(r"C:\Windows\Fonts\segoeui.ttf"), Path(r"C:\Windows\Fonts\segoeuib.ttf")),
        (Path(r"C:\Windows\Fonts\arial.ttf"), Path(r"C:\Windows\Fonts\arialbd.ttf")),
    )
    for regular, bold in pairs:
        if regular.is_file() and bold.is_file():
            return fitz.Font(fontfile=str(regular)), fitz.Font(fontfile=str(bold)), str(regular), str(bold)
    raise FileNotFoundError("Aucune police Windows lisant le symbole ε n'a été trouvée.")


def _wrap(text: str, font, size: float, width: float) -> list[str]:
    words = _clean(text).split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if font.text_length(trial, fontsize=size) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _wrap_keeping_segments(value: str, font, size: float, width: float) -> list[str]:
    """Coupe le trafic aux séparateurs « — », sans couper un libellé de son nombre."""
    parts = [part.strip() for part in value.split("—") if part.strip()]
    if len(parts) <= 1:
        return _wrap(value, font, size, width)
    lines: list[str] = []
    current = ""
    for part in parts:
        trial = part if not current else f"{current} — {part}"
        if font.text_length(trial, fontsize=size) <= width:
            current = trial
            continue
        if current:
            lines.append(current)
        if font.text_length(part, fontsize=size) <= width:
            current = part
        else:
            lines.extend(_wrap(part, font, size, width))
            current = ""
    if current:
        lines.append(current)
    return lines or ["—"]


def _fatigue_rows(criteria: list[dict]) -> list[dict]:
    rows = []
    for criterion in criteria or []:
        key = str(criterion.get("critere") or "")
        if "epsilonT" not in key and "fatigue" not in key:
            continue
        comment = _clean(criterion.get("commentaire"))
        calc = _as_float(criterion.get("valeur_calculee"))
        adm = _as_float(criterion.get("valeur_admissible"))
        ratio = _as_float(criterion.get("consommation"))
        if ratio is None and calc is not None and adm not in (None, 0):
            ratio = calc / adm
        taux = None if ratio is None else ratio * 100.0
        marge = None if calc is None or adm is None else adm - calc
        rows.append({
            "materiau": _clean(criterion.get("materiau")) or "couche",
            "comment": comment,
            "calc": calc,
            "adm": adm,
            "taux": taux,
            "marge": marge,
            "avis": _avis_label(criterion.get("statut") or ""),
            "ks": _comment_field(comment, "ks"),
            "eps6": _comment_field(comment, "ε6") or _comment_field(comment, "eps6"),
            "kr": _comment_field(comment, "kr"),
            "sh": _comment_field(comment, "Sh"),
            "on_platform": "sur pf" in comment.lower(),
        })
    several = len(rows) > 1
    for row in rows:
        ks = row["ks"]
        ks_txt = f"ks = {_fr(ks, 3).replace(',000', '')}" if ks is not None else ""
        if several and row["on_platform"]:
            place = "inférieure, sur la plateforme"
        elif several and ks is not None and abs(ks - 1.0) < 1e-6:
            place = "hors appui sur la plateforme"
        else:
            place = ""
        bits = [bit for bit in (place, ks_txt) if bit]
        detail = f" ({', '.join(bits)})" if bits else ""
        row["label"] = f"Fatigue εt — {row['materiau']}{detail}"
    return rows


def _platform_row(criteria: list[dict]) -> dict | None:
    for criterion in criteria or []:
        key = str(criterion.get("critere") or "")
        if "epsilonZ" not in key and "plateforme" not in key:
            continue
        calc = _as_float(criterion.get("valeur_calculee"))
        adm = _as_float(criterion.get("valeur_admissible"))
        ratio = _as_float(criterion.get("consommation"))
        if ratio is None and calc is not None and adm not in (None, 0):
            ratio = calc / adm
        return {
            "label": "Déformation verticale εz au sommet du support",
            "calc": calc,
            "adm": adm,
            "taux": None if ratio is None else ratio * 100.0,
            "marge": None if calc is None or adm is None else adm - calc,
            "avis": _avis_label(criterion.get("statut") or ""),
            "materiau": "support",
            "ks": None,
            "eps6": None,
            "kr": None,
            "sh": None,
            "on_platform": False,
            "comment": _clean(criterion.get("commentaire")),
        }
    return None


def _mark_governing(rows: list[dict]) -> None:
    scored = [row for row in rows if row.get("taux") is not None]
    if not scored:
        return
    winner = max(scored, key=lambda row: float(row["taux"]))
    winner["governing"] = True


def _meta_map(layer: dict) -> dict:
    meta = layer.get("meta")
    if isinstance(meta, str) and meta.strip():
        try:
            meta = json.loads(meta)
        except json.JSONDecodeError:
            meta = None
    if not isinstance(meta, dict):
        raw = layer.get("meta_json")
        if isinstance(raw, str) and raw.strip():
            try:
                meta = json.loads(raw)
            except json.JSONDecodeError:
                meta = None
        elif isinstance(raw, dict):
            meta = raw
    return meta if isinstance(meta, dict) else {}


def _stored_number(layer: dict, field: str) -> float | None:
    direct = layer.get(field)
    if isinstance(direct, dict):
        direct = direct.get("value")
    number = _as_float(direct)
    if number is not None:
        return number
    raw = _meta_map(layer).get(field)
    if isinstance(raw, dict):
        raw = raw.get("value")
    return _as_float(raw)


def _fr_plain(value: Any, digits: int) -> str | None:
    if _as_float(value) is None:
        return None
    text = _fr(value, digits)
    if text.startswith("-"):
        return "−" + text[1:]
    return text


def _fr_auto(value: Any, max_digits: int = 3) -> str | None:
    number = _as_float(value)
    if number is None:
        return None
    for digits in range(max_digits + 1):
        if abs(number - round(number, digits)) <= max(1e-9, 10 ** (-(digits + 4))):
            return _fr_plain(number, digits)
    return _fr_plain(number, max_digits)


def _adm_digits(calc: float | None, adm: float | None) -> int:
    """Trois décimales quand l'écart est faible, pour ne pas masquer un dépassement."""
    if calc is None or adm is None:
        return 2
    if abs(float(calc) - float(adm)) < 1.0:
        return 3
    if float(calc) > float(adm) and round(float(calc), 2) <= round(float(adm), 2):
        return 3
    return 2


def _platform_class(layer: dict, platform: dict) -> str:
    pf = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    candidates = []
    if isinstance(pf, dict):
        candidates.extend((pf.get("classe_plateforme_visee"), pf.get("classe_plateforme")))
    candidates.extend((platform.get("classe_plateforme_visee"), platform.get("classe_plateforme"), layer.get("materiau")))
    for source in candidates:
        text = _clean(source)
        if text:
            return text
    return ""


def _support_name(layer: dict, platform: dict) -> str:
    module = _as_float(layer.get("module"))
    classe = _platform_class(layer, platform)
    label = "Support de calcul"
    if module is not None:
        label += f" – E = {_fr(module, 0)} MPa"
    if classe:
        suffix = classe if "visé" in classe.lower() else f"{classe} visée"
        label += f" ({suffix})"
    return label


def _show_param(value: Any, digits: int | None = None, *, trim_unit: bool = False) -> str:
    if _as_float(value) is None:
        return "—"
    if digits is None:
        return _fr_auto(value) or "—"
    text = _fr_plain(value, digits) or "—"
    if trim_unit:
        text = text.replace(",000", "")
    return text


def _characteristic_table(layers: list[dict], fatigue_rows: list[dict]) -> tuple[list[dict], str]:
    bituminous = [layer for layer in layers or [] if not _is_platform_layer(layer)]
    pending = list(fatigue_rows or [])
    paired: list[tuple[dict, dict | None]] = []
    for layer in bituminous:
        name = _clean(layer.get("materiau")).upper()
        match = None
        for index, row in enumerate(pending):
            if _clean(row.get("materiau")).upper() == name:
                match = pending.pop(index)
                break
        paired.append((layer, match))
    names = [_clean(layer.get("materiau")).upper() for layer, _ in paired]
    rows = []
    for index, (layer, fatigue) in enumerate(paired):
        name = _clean(layer.get("materiau")) or "Couche"
        total = names.count(name.upper())
        label = name
        if total > 1:
            if fatigue and fatigue.get("on_platform"):
                label = f"{name} inférieure"
            elif total == 2:
                label = f"{name} supérieure"
            else:
                label = f"{name} {names[:index].count(name.upper()) + 1}"
        e10 = _stored_number(layer, "e10")
        e_theta = _stored_number(layer, "e_theta")
        if e_theta is None:
            e_theta = _as_float(layer.get("module"))
        e15 = _stored_number(layer, "e15")
        poisson = _as_float(layer.get("poisson"))
        if poisson is None:
            poisson = _stored_number(layer, "poisson")
        eps6 = _stored_number(layer, "eps6")
        slope = _stored_number(layer, "b")
        sn = _stored_number(layer, "sn")
        kc = _stored_number(layer, "kc")
        kr = fatigue.get("kr") if fatigue else None
        ks = fatigue.get("ks") if fatigue else None
        sh = fatigue.get("sh") if fatigue else None
        if all(value is None for value in (e10, e_theta, e15, poisson, eps6, slope, sn, kc, kr, ks, sh)):
            continue
        eps6_txt = _show_param(eps6, 0) if eps6 is not None and abs(eps6 - round(eps6)) < 1e-6 else _show_param(eps6)
        rows.append({
            "label": label,
            "cells": [
                _show_param(e10),
                _show_param(e_theta),
                _show_param(e15),
                _show_param(poisson, 2),
                eps6_txt,
                _show_param(slope),
                _show_param(sn),
                _show_param(kc),
                _show_param(kr, 3),
                _show_param(ks, 3, trim_unit=True),
                _show_param(sh, 3),
            ],
            "checked": fatigue is not None,
            "has_fatigue_params": any(value is not None for value in (eps6, slope, sn, kc)),
        })
    unchecked = [row["label"] for row in rows if row["has_fatigue_params"] and not row["checked"]]
    note = ""
    if unchecked:
        note = (
            "ε6, b, SN et kc de "
            + " et ".join(unchecked)
            + " sont enregistrés sur la couche. La fatigue εt de cette couche n'est pas vérifiée dans ce calcul."
        )
    return rows, note


def _short_criterion(row: dict) -> str:
    if "εz" in str(row.get("label") or ""):
        return "εz du support"
    name = _clean(row.get("materiau")) or "couche"
    label = str(row.get("label") or "")
    if "inférieure" in label:
        return f"fatigue εt {name} inférieure"
    if "hors appui" in label:
        return f"fatigue εt {name} supérieure"
    return f"fatigue εt {name}"


def _alert_codes(results: dict) -> set[str]:
    codes: set[str] = set()
    for alert in (results or {}).get("alerts") or []:
        if isinstance(alert, dict):
            code = _clean(alert.get("code"))
            if code:
                codes.add(code)
    return codes


def _support_is_not_measured_ev2(results: dict) -> bool:
    """Vrai seulement si le calcul enregistré signale que le module de support n'est pas un EV2."""
    return bool(_alert_codes(results) & {"arase_pf_distinct", "e_from_ev2"})


def _first_number(*values: Any) -> float | None:
    for value in values:
        number = _as_float(value)
        if number is not None:
            return number
    return None


def _traffic_phrase(traffic: dict, results: dict) -> str:
    """Trafic enregistré. Le CAM et le NE du sol n'apparaissent que s'ils sont stockés."""
    traffic = traffic or {}
    results = results or {}
    bits = [
        f"{_clean(traffic.get('mja_pl')) or '—'} PL/j/sens",
        f"{_clean(traffic.get('duree_ans')) or '—'} ans",
    ]
    croissance = traffic.get("croissance_pct")
    if _clean(croissance) != "":
        bits.append(f"croissance {_fr(croissance, 0)} %")
    npl = traffic.get("npl_calcule")
    if npl in (None, ""):
        npl = traffic.get("npl_brut")
    if npl in (None, "") and isinstance(results.get("npl"), dict):
        npl = results["npl"].get("value")
    if _as_float(npl) is not None:
        bits.append(f"NPL : {_fr(npl, 0)} PL")
    cam_b = traffic.get("cam_bitumineux")
    cam_s = traffic.get("cam_sol")
    cam = traffic.get("cam")
    if _as_float(cam_b) is not None or _as_float(cam_s) is not None:
        bitume = cam_b if _as_float(cam_b) is not None else cam
        bits.append(f"CAM bitumineux : {_fr(bitume, 2)}")
        if _as_float(cam_s) is not None:
            bits.append(f"CAM granulaires et sol support : {_fr(cam_s, 2)}")
    else:
        bits.append(f"CAM : {_fr(cam, 2)}")
    ne_s = traffic.get("ne_sol")
    ne_b = traffic.get("ne_bitumineux")
    if ne_b in (None, ""):
        ne_b = traffic.get("ne_retenu")
    if ne_b in (None, ""):
        ne_b = traffic.get("ne_calcule")
    if ne_b in (None, "") and isinstance(results.get("ne"), dict):
        ne_b = results["ne"].get("value")
    if _as_float(ne_s) is not None:
        bits.append(f"NE bitumineux : {_fr(ne_b, 0)}")
        bits.append(f"NE granulaires et sol support : {_fr(ne_s, 0)}")
    elif _as_float(ne_b) is not None:
        bits.append(f"NE : {_fr(ne_b, 0)}")
    return " — ".join(bits)


def _platform_parts(platform: dict) -> tuple[dict, dict]:
    platform = platform or {}
    arase = platform.get("arase") if isinstance(platform.get("arase"), dict) else {}
    pf = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    return arase, pf


def _platform_module(layer: dict | None, platform: dict) -> float | None:
    if layer is not None and _as_float(layer.get("module")) is not None:
        return _as_float(layer.get("module"))
    arase, pf = _platform_parts(platform)
    return _first_number(
        arase.get("E"),
        arase.get("module"),
        pf.get("module_plateforme_calcul"),
        platform.get("module_pf"),
    )


def _platform_poisson(layer: dict | None, platform: dict) -> float | None:
    if layer is not None and _as_float(layer.get("poisson")) is not None:
        return _as_float(layer.get("poisson"))
    arase, _pf = _platform_parts(platform)
    return _first_number(arase.get("poisson"), platform.get("poisson"))


def _platform_designation(layer: dict | None, platform: dict) -> str:
    classe = _platform_class(layer or {}, platform)
    if classe.upper().startswith("PF"):
        return classe
    materiau = _clean((layer or {}).get("materiau"))
    if materiau.upper().startswith("PF"):
        return materiau
    return ""


def _platform_structure_row(layer: dict | None, platform: dict) -> dict | None:
    designation = _platform_designation(layer, platform)
    module = _platform_module(layer, platform)
    poisson = _platform_poisson(layer, platform)
    if layer is None and not designation and module is None:
        return None
    if designation:
        name = f"{designation} – support de calcul"
    elif layer is not None:
        name = _support_name(layer, platform)
    else:
        name = "Support de calcul"
    return {
        "platform": True,
        "name": name,
        "thickness": "demi-espace semi-infini",
        "module": module,
        "poisson": poisson,
    }


def _structure_rows(layers: list[dict], platform: dict) -> list[dict]:
    rows = []
    saw_platform = False
    for layer in layers or []:
        if _is_platform_layer(layer):
            saw_platform = True
            row = _platform_structure_row(layer, platform)
            if row:
                rows.append(row)
            continue
        rows.append({
            "platform": False,
            "name": _clean(layer.get("materiau")) or "—",
            "thickness": _cm_label(layer.get("epaisseur")),
            "module": _as_float(layer.get("module")),
            "poisson": _as_float(layer.get("poisson")),
        })
    if not saw_platform:
        extra = _platform_structure_row(None, platform)
        if extra:
            rows.append(extra)
    return rows


def _material_validation_note(layers: list[dict]) -> str:
    """Statut des caractéristiques stockées, distinct de l'avis mécanique et du statut administratif."""
    statements: list[tuple[str, str]] = []
    for layer in layers or []:
        if _is_platform_layer(layer):
            continue
        meta = _meta_map(layer)
        status = _clean(meta.get("hypothesis_status")).lower()
        justification = _clean(layer.get("justification")).rstrip(".")
        lowered = justification.lower()
        pending = status in {"a_confirmer", "to_confirm", "hypothese"} or any(
            token in lowered for token in ("à confirmer", "a confirmer", "hypothèse", "hypothese")
        )
        if not pending:
            continue
        name = _clean(layer.get("materiau")) or "couche"
        statements.append((name, justification or "hypothèse de dimensionnement à confirmer"))
    if not statements:
        return ""
    unique = {text for _, text in statements}
    if len(unique) == 1:
        return "Validation des caractéristiques des matériaux : " + next(iter(unique)) + "."
    bits = [f"{name} — {text}" for name, text in statements]
    return "Validation des caractéristiques des matériaux : " + " ; ".join(bits) + "."


def _concat_pdf(first: bytes, second: bytes) -> bytes:
    import fitz

    merged = fitz.open()
    try:
        for payload in (first, second):
            source = fitz.open(stream=payload, filetype="pdf")
            try:
                merged.insert_pdf(source)
            finally:
                source.close()
        return merged.tobytes()
    finally:
        merged.close()


def build_annexe_pdf_bytes(detail: Any, *, page_index: int = 1, page_count: int = 1) -> bytes:
    """Fiche mécanique A4, une page, sur le modèle visuel NGE. Données du calcul seulement."""
    if _edition_mode(detail) == "thermal":
        return _thermal_pdf_bytes(detail)
    import fitz

    alize = detail.alize or {}
    layers = alize.get("layers") or []
    criteria = alize.get("criteria") or []
    traffic = alize.get("traffic") or {}
    platform = alize.get("platform") or {}
    params = alize.get("params") or {}
    results = alize.get("results") or {}

    font_r, font_b, file_r, file_b = _pdf_fonts()
    blue = (0 / 255, 49 / 255, 112 / 255)
    yellow = (1.0, 204 / 255, 0.0)
    ink = (0.10, 0.13, 0.18)
    muted = (0.38, 0.43, 0.50)
    white = (1, 1, 1)
    line_gray = (0.82, 0.85, 0.89)
    row_alt = (0.96, 0.97, 0.98)
    box_gray = (0.965, 0.97, 0.975)
    box_green = (0.925, 0.955, 0.925)

    left = 32.0
    right = 563.0
    width = right - left

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="FR", fontfile=file_r)
    page.insert_font(fontname="FB", fontfile=file_b)

    def text(x, y, value, size=9, bold=False, color=ink):
        shown = _clean(value)
        if not shown:
            return
        page.insert_text(
            (x, y),
            shown,
            fontsize=size,
            fontname="FB" if bold else "FR",
            color=color,
        )

    def dividers(y0, y1, cols, color):
        x = left
        for col in cols[:-1]:
            x += col
            page.draw_line(fitz.Point(x, y0), fitz.Point(x, y1), color=color, width=0.4)

    page.draw_rect(fitz.Rect(0, 0, 595, 26), color=blue, fill=blue)
    page.draw_rect(fitz.Rect(0, 26, 595, 30), color=yellow, fill=yellow)
    affaire = _clean(getattr(detail, "affaire_ref", "")) or _clean(getattr(detail, "reference", ""))
    reference = _clean(getattr(detail, "reference", ""))
    text(14, 17, f"{affaire}  |  FICHE DE CALCUL", size=8.5, bold=True, color=white)
    right_banner = f"{reference}  |  {page_index}/{page_count}"
    banner_w = font_b.text_length(right_banner, fontsize=8.5)
    text(581 - banner_w, 17, right_banner, size=8.5, bold=True, color=white)

    y = 50

    def continue_page():
        nonlocal page, y
        page = doc.new_page(width=595, height=842)
        page.insert_font(fontname="FR", fontfile=file_r)
        page.insert_font(fontname="FB", fontfile=file_b)
        page.draw_rect(fitz.Rect(0, 0, 595, 26), color=blue, fill=blue)
        page.draw_rect(fitz.Rect(0, 26, 595, 30), color=yellow, fill=yellow)
        text(14, 17, f"{affaire}  |  FICHE DE CALCUL", size=8.5, bold=True, color=white)
        text(581 - banner_w, 17, right_banner, size=8.5, bold=True, color=white)
        y = 50

    def ensure(needed: float):
        if y + needed > 790:
            continue_page()

    text(left, y, "DIMENSIONNEMENT DES STRUCTURES DE CHAUSSÉES", size=13, bold=True, color=blue)
    y += 18
    structure = _clean(getattr(detail, "nom_calcul", "")) or _structure_label(layers, platform)
    for line in _wrap(structure, font_b, 11, width):
        text(left, y, line, size=11, bold=True, color=blue)
        y += 14
    demande = _clean(getattr(detail, "demande_ref", ""))
    chantier = _clean(getattr(detail, "chantier", ""))
    subtitle = " — ".join(part for part in (demande, chantier) if part)
    for line in _wrap(subtitle, font_r, 8.5, width):
        text(left, y, line, size=8.5, color=muted)
        y += 11
    y += 6

    charge_label, pression, rayon, entraxe = _charge_display(params)
    signal_lines = [
        ("Chargement", charge_label),
        (
            "Pression / rayon / entraxe",
            f"{_fr(pression, 3)} MPa / {_fr(rayon, 3)} m / {_fr(entraxe, 3)} m",
        ),
        ("Trafic", _traffic_phrase(traffic, results)),
        ("Risque", f"{_fr(traffic.get('risque'), 0)} %"),
    ]
    prepared = []
    for label, value in signal_lines:
        label_txt = f"{label} "
        label_w = font_b.text_length(label_txt, fontsize=9)
        available = width - 16 - label_w
        if label == "Trafic":
            lines = _wrap_keeping_segments(value, font_r, 9, available) or ["—"]
        else:
            lines = _wrap(value, font_r, 9, available) or ["—"]
        prepared.append((label_txt, label_w, lines))
    box_h = 24 + sum(12 + 12 * len(lines) for _, _, lines in prepared)
    ensure(box_h + 8)
    page.draw_rect(fitz.Rect(left, y, right, y + box_h), color=box_gray, fill=box_gray)
    text(left + 8, y + 14, "SIGNALEMENT DU CALCUL", size=9, bold=True, color=blue)
    y += 28
    for label_txt, label_w, lines in prepared:
        text(left + 8, y, label_txt, size=9, bold=True, color=ink)
        text(left + 8 + label_w, y, lines[0], size=9, color=ink)
        for extra in lines[1:]:
            y += 12
            text(left + 8 + label_w, y, extra, size=9, color=ink)
        y += 13
    y += 10

    structure_rows = _structure_rows(layers, platform)
    columns = [220, 120, 105, 86]
    prepared_structure = []
    for row in structure_rows:
        name_lines = _wrap(row["name"], font_r, 8, columns[0] - 12) or ["—"]
        thick_lines = _wrap(row["thickness"], font_r, 8, columns[1] - 12) or ["—"]
        line_count = max(len(name_lines), len(thick_lines), 1)
        row_h = 16 if line_count == 1 else 6 + 10 * line_count
        module_txt = f"{_fr(row['module'], 0)} MPa" if row["module"] is not None else "—"
        poisson_txt = _fr(row["poisson"], 2) if row["poisson"] is not None else "—"
        prepared_structure.append((name_lines, thick_lines, module_txt, poisson_txt, row_h))
    ensure(18 + 16 + sum(item[-1] for item in prepared_structure))
    text(left, y, "STRUCTURE MODÉLISÉE", size=10, bold=True, color=blue)
    y += 8
    headers = ["Couche", "Épaisseur", "Module E", "Poisson"]
    page.draw_rect(fitz.Rect(left, y, right, y + 16), color=blue, fill=blue)
    structure_header_y = y
    x = left
    for header, col in zip(headers, columns):
        text(x + 6, y + 11.5, header, size=8, bold=True, color=white)
        x += col
    y += 16
    structure_body_y = y
    for index, (name_lines, thick_lines, module_txt, poisson_txt, row_h) in enumerate(prepared_structure):
        if index % 2 == 1:
            page.draw_rect(fitz.Rect(left, y, right, y + row_h), color=row_alt, fill=row_alt)
        page.draw_rect(fitz.Rect(left, y, right, y + row_h), color=line_gray, width=0.4)
        cursor = y + 11
        for line in name_lines:
            text(left + 6, cursor, line, size=8, color=ink)
            cursor += 10
        cursor = y + 11
        for line in thick_lines:
            text(left + columns[0] + 6, cursor, line, size=8, color=ink)
            cursor += 10
        baseline = y + 11 if max(len(name_lines), len(thick_lines)) == 1 else y + row_h / 2 + 2
        values = [module_txt, poisson_txt]
        x = left + columns[0] + columns[1]
        for value, col in zip(values, columns[2:]):
            text(x + 6, baseline, value, size=8.5, color=ink)
            x += col
        y += row_h
    dividers(structure_header_y, structure_header_y + 16, columns, white)
    if y > structure_body_y:
        dividers(structure_body_y, y, columns, line_gray)
    y += 12

    fatigue = _fatigue_rows(criteria)
    vertical = _platform_row(criteria)
    result_rows = list(fatigue)
    if vertical:
        result_rows.append(vertical)
    _mark_governing(result_rows)
    for row in result_rows:
        row["adm_digits"] = _adm_digits(row.get("calc"), row.get("adm"))

    char_rows, char_note = _characteristic_table(layers, fatigue)
    char_caption = (
        "E10 : module à 10 °C et 10 Hz. Eθ : module à la température équivalente de calcul. "
        "E15 : module à 15 °C, affiché lorsque la valeur est enregistrée. "
        "ν : coefficient de Poisson. ε6 en µdéf, Sh en m. Tiret : valeur non enregistrée."
    )
    if char_rows:
        caption_lines = _wrap(char_caption, font_r, 7.5, width)
        note_lines = _wrap(char_note, font_r, 7.5, width) if char_note else []
        ensure(12 + 10 * len(caption_lines) + 28 + 14 * len(char_rows) + (12 + 9 * len(note_lines) if note_lines else 0) + 10)
        text(left, y, "CARACTÉRISTIQUES MÉCANIQUES", size=10, bold=True, color=blue)
        y += 12
        for line in caption_lines:
            text(left, y, line, size=7.5, color=muted)
            y += 10
        y += 2
        char_cols = [96, 42, 42, 42, 30, 38, 32, 32, 30, 44, 52, 51]
        group_titles = ((1, 8, "Paramètres matériau"), (9, 11, "Coefficients calculés"))
        sub_headers = ["Couche", "E10", "Eθ", "E15", "ν", "ε6", "b", "SN", "kc", "kr", "ks", "Sh"]
        page.draw_rect(fitz.Rect(left, y, right, y + 26), color=blue, fill=blue)
        char_header_y = y
        x = left
        for title_index, col in enumerate(char_cols):
            if title_index == 0:
                text(x + 4, y + 16, sub_headers[0], size=7, bold=True, color=white)
            x += col
        page.draw_line(
            fitz.Point(left + char_cols[0], y + 13),
            fitz.Point(right, y + 13),
            color=white,
            width=0.4,
        )
        for start, end, title in group_titles:
            span_x = left + sum(char_cols[:start])
            span_w = sum(char_cols[start:end + 1])
            title_w = font_b.text_length(title, fontsize=7)
            text(span_x + max(2, (span_w - title_w) / 2), y + 10, title, size=7, bold=True, color=white)
        x = left + char_cols[0]
        for header, col in zip(sub_headers[1:], char_cols[1:]):
            text(x + 3, y + 21, header, size=7, bold=True, color=white)
            x += col
        y += 26
        char_body_y = y
        for index, row in enumerate(char_rows):
            if index % 2 == 1:
                page.draw_rect(fitz.Rect(left, y, right, y + 14), color=row_alt, fill=row_alt)
            page.draw_rect(fitz.Rect(left, y, right, y + 14), color=line_gray, width=0.4)
            text(left + 4, y + 10, row["label"], size=7, color=ink)
            x = left + char_cols[0]
            for value, col in zip(row["cells"], char_cols[1:]):
                text(x + 3, y + 10, value, size=7, color=ink)
                x += col
            y += 14
        x_rule = left
        for index, col in enumerate(char_cols[:-1]):
            x_rule += col
            if index in {0, 8}:
                page.draw_line(
                    fitz.Point(x_rule, char_header_y),
                    fitz.Point(x_rule, char_header_y + 13),
                    color=white,
                    width=0.4,
                )
            page.draw_line(
                fitz.Point(x_rule, char_header_y + 13),
                fitz.Point(x_rule, char_header_y + 26),
                color=white,
                width=0.4,
            )
        if y > char_body_y:
            dividers(char_body_y, y, char_cols, line_gray)
        if note_lines:
            y += 12
            for line in note_lines:
                text(left, y, line, size=7.5, color=muted)
                y += 9
        y += 10

    text(left, y, "RÉSULTAT MÉCANIQUE", size=10, bold=True, color=blue)
    y += 8
    result_cols = [210, 84, 92, 58, 87]
    result_headers = ["Critère", "Calculée", "Admissible", "Taux", "Avis"]
    page.draw_rect(fitz.Rect(left, y, right, y + 16), color=blue, fill=blue)
    result_header_y = y
    x = left
    for header, col in zip(result_headers, result_cols):
        text(x + 5, y + 11.5, header, size=8, bold=True, color=white)
        x += col
    y += 16
    result_body_y = y
    if not result_rows:
        text(left + 6, y + 12, "Aucun critère mécanique enregistré sur cette fiche.", size=8.5, color=ink)
        y += 18
    for index, row in enumerate(result_rows):
        label_lines = _wrap(row["label"], font_b if row.get("governing") else font_r, 8, result_cols[0] - 12)
        row_h = max(18, 6 + 11 * len(label_lines))
        if index % 2 == 1:
            page.draw_rect(fitz.Rect(left, y, right, y + row_h), color=row_alt, fill=row_alt)
        page.draw_rect(fitz.Rect(left, y, right, y + row_h), color=line_gray, width=0.4)
        cursor = y + 12
        for line in label_lines:
            text(left + 5, cursor, line, size=8, bold=bool(row.get("governing")), color=ink)
            cursor += 11
        adm_digits = row.get("adm_digits") or 2
        numbers = [
            f"{_fr(row['calc'], 2)} µdéf" if row["calc"] is not None else "—",
            f"{_fr(row['adm'], adm_digits)} µdéf" if row["adm"] is not None else "—",
            f"{_fr(row['taux'], 1)} %" if row["taux"] is not None else "—",
            row["avis"],
        ]
        x = left + result_cols[0]
        for value, col in zip(numbers, result_cols[1:]):
            text(x + 4, y + 12, value, size=8, bold=(value == row["avis"]), color=ink)
            x += col
        y += row_h
    dividers(result_header_y, result_header_y + 16, result_cols, white)
    if y > result_body_y:
        dividers(result_body_y, y, result_cols, line_gray)
    governing = next((row for row in result_rows if row.get("governing")), None)
    if governing:
        y += 8
        text(left, y, f"Couche dimensionnante : {governing['label']}", size=8, color=muted)
        y += 12
    y += 8

    text(left, y, "LECTURE / SENSIBILITÉ", size=10, bold=True, color=blue)
    y += 13
    lecture = []
    if governing and governing.get("taux") is not None and governing.get("marge") is not None:
        digits = governing.get("adm_digits") or 2
        lecture.append(
            "Critère dimensionnant, "
            f"{_short_criterion(governing)} : {_fr(governing['calc'], 2)} µdéf pour "
            f"{_fr(governing['adm'], digits)} µdéf admissibles, marge {_fr_signed(governing['marge'], digits)} µdéf, "
            f"taux {_fr(governing['taux'], 1)} %, avis {governing['avis']}."
        )
    others = [row for row in result_rows if not row.get("governing") and row.get("taux") is not None]
    if others:
        bits = []
        for row in others:
            digits = row.get("adm_digits") or 2
            bits.append(
                f"{_short_criterion(row)} {_fr(row['taux'], 1)} % "
                f"(marge {_fr_signed(row['marge'], digits)} µdéf, {row['avis'].lower()})"
            )
        lecture.append("Autres critères calculés : " + " ; ".join(bits) + ".")
    theta = _clean(params.get("temperature") or params.get("temperature_equivalente_c"))
    hypo = []
    if theta:
        hypo.append(f"température équivalente {_fr(theta, 0)} °C")
    bound = [
        layer for layer in layers
        if not _is_platform_layer(layer) and _clean(layer.get("interface_inf")).lower() in {"collé", "colle"}
    ]
    if bound and len(bound) == len([layer for layer in layers if not _is_platform_layer(layer)]):
        hypo.append("interfaces bitumineuses collées")
    support_row = next((row for row in structure_rows if row.get("platform")), None)
    if support_row is not None:
        support_clause = f"{support_row['name']}, demi-espace semi-infini"
        if _support_is_not_measured_ev2(results):
            support_clause += ", non mesuré comme EV2"
        hypo.append(support_clause)
    if hypo:
        lecture.append("Hypothèses de ce calcul : " + ", ".join(hypo) + ".")
    for paragraph in lecture:
        for line in _wrap(paragraph, font_r, 8.5, width):
            text(left, y, line, size=8.5, color=ink)
            y += 11
        y += 2
    y += 6

    gel = results.get("gel") if isinstance(results.get("gel"), dict) else {}
    gel_done = _gel_has_data(gel, results) and (
        _clean(results.get("gel_status")) == "current" or gel.get("ok") is True
    )
    statut = _clean(getattr(detail, "statut", "")) or "non renseigné"
    if not result_rows:
        lead = "Résultat mécanique : aucun critère n'est enregistré."
    elif any(row["avis"] == "NON CONFORME" for row in result_rows):
        lead = "Résultat mécanique : non conforme."
    elif any(row["avis"] == "LIMITE" for row in result_rows):
        lead = "Résultat mécanique : en limite."
    else:
        lead = "Résultat mécanique : conforme sur les critères calculés."
    conclusion = [lead]
    if governing and governing.get("taux") is not None:
        digits = governing.get("adm_digits") or 2
        if (
            governing.get("calc") is not None
            and governing.get("adm") is not None
            and float(governing["calc"]) > float(governing["adm"])
        ):
            compare = f"{_fr(governing['calc'], 2)} µdéf > {_fr(governing['adm'], digits)} µdéf"
        elif governing.get("calc") is not None and governing.get("adm") is not None:
            compare = (
                f"{_fr(governing['calc'], 2)} µdéf pour {_fr(governing['adm'], digits)} µdéf admissibles"
            )
        else:
            compare = ""
        governing_clause = f", {compare}" if compare else ""
        conclusion.append(
            f"Couche dimensionnante : {_short_criterion(governing)}, taux {_fr(governing['taux'], 1)} %{governing_clause}."
        )
    conclusion.append(f"État administratif du calcul : {statut}.")
    material_note = _material_validation_note(layers)
    if material_note:
        conclusion.append(material_note)
    if gel_done:
        conclusion.append("Vérification au gel-dégel : feuille thermique jointe.")
    lines = []
    for paragraph in conclusion:
        lines.extend(_wrap(paragraph, font_r, 8.5, width - 16))
    box_h = 22 + 11 * len(lines)
    ensure(box_h + 8)
    page.draw_rect(fitz.Rect(left, y, right, y + box_h), color=box_green, fill=box_green)
    text(left + 8, y + 14, "CONCLUSION", size=9, bold=True, color=blue)
    cursor = y + 28
    for line in lines:
        text(left + 8, cursor, line, size=8.5, color=ink)
        cursor += 11

    center = " — ".join(part for part in (affaire, demande) if part)
    center_w = font_r.text_length(center, fontsize=7.5)
    sheet_pages = list(doc)
    sheet_total = len(sheet_pages)
    for sheet_index, sheet in enumerate(sheet_pages, start=1):
        page = sheet
        page.draw_line(fitz.Point(left, 808), fitz.Point(right, 808), color=line_gray, width=0.6)
        text(left, 822, "C2-LIMITÉ : Propriété de NGE", size=7.5, color=muted)
        text((595 - center_w) / 2, 822, center, size=7.5, color=muted)
        if sheet_total == 1:
            page_label = f"{page_index} / {page_count}"
        else:
            page_label = f"{sheet_index} / {sheet_total}"
        page_w = font_r.text_length(page_label, fontsize=7.5)
        text(right - page_w, 822, page_label, size=7.5, color=muted)

    doc.set_metadata({"title": reference or affaire, "author": "RaLab5"})
    doc.subset_fonts()
    pdf_bytes = doc.tobytes()
    doc.close()
    if _edition_mode(detail) == "combined":
        return _concat_pdf(pdf_bytes, _thermal_pdf_bytes(detail))
    return pdf_bytes


def build_fiches_pdf_bytes(details: list[Any]) -> bytes:
    """Plusieurs fiches NGE, une page par calcul, dans l'ordre demandé."""
    import fitz

    if not details:
        raise ValueError("Aucun calcul à exporter")
    total = len(details)
    merged = fitz.open()
    try:
        for index, detail in enumerate(details, start=1):
            raw = build_annexe_pdf_bytes(detail, page_index=index, page_count=total)
            source = fitz.open(stream=raw, filetype="pdf")
            try:
                merged.insert_pdf(source)
            finally:
                source.close()
        merged.set_metadata({"title": "Fiches de calcul", "author": "RaLab5"})
        return merged.tobytes()
    finally:
        merged.close()
