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


def _fiche_extra_html(alize: dict) -> str:
    """Modules optionnels (sensibilité Eeq, gel). Absents tant que le calcul n'a pas ces données."""
    from app.services.alize_gel import compose_gel_view

    results = alize.get("results") or {}
    sens = results.get("sensibilite") or {}
    gel_raw = compose_gel_view(alize.get("gel") or {}, (results.get("gel") or {}))
    show_eeq = _sensibilite_has_data(sens if isinstance(sens, dict) else {})
    show_gel = _gel_has_data(gel_raw if isinstance(gel_raw, dict) else {}, results)
    if not show_eeq and not show_gel:
        return ""
    gel = gel_raw if isinstance(gel_raw, dict) else {}
    traffic = alize.get("traffic") or {}
    alerts = results.get("alerts") or []
    rows = "".join(
        f"<tr><td>{_esc(r.get('Eeq_mpa'))}</td><td>{_num(r.get('epsZ_udef'))}</td>"
        f"<td>{_num(r.get('taux_pct'))}</td><td>{_num(r.get('marge_pct'))}</td>"
        f"<td>{_esc(r.get('avis'))}</td></tr>"
        for r in (sens.get("rows") or [])
    ) or "<tr><td colspan='5'>—</td></tr>"
    alert_html = "".join(f"<li>{_esc(a.get('message'))}</li>" for a in alerts) or "<li>Aucune alerte</li>"
    npl = traffic.get("npl_calcule") or (results.get("npl") or {}).get("value")
    ne = traffic.get("ne_calcule") or (results.get("ne") or {}).get("value")
    thermal_rows = "".join(
        f"<tr><td>{_esc(t.get('materiau'))}{' (G.9)' if t.get('inferred') else ''}</td>"
        f"<td>{'∞' if t.get('halfspace') else _tv(t.get('epaisseur_m'), 2)}</td>"
        f"<td>{_tv(t.get('rho_d'), 0)}</td>"
        f"<td>{_tv(t.get('w_pct'), 1)}</td>"
        f"<td>{_tv(t.get('lambda_u'), 1)}</td>"
        f"<td>{_tv(t.get('lambda_f'), 1)}</td></tr>"
        for t in (gel.get("thermal_layers") or [])
    ) or "<tr><td colspan='6'>—</td></tr>"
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
    gel_block = f"""
<div class="page-break"></div>
<h1>GEL / DÉGEL</h1>
<div class="subtitle">NF P98-086 §6 — Qng, QPF, IA simplifiée. IA numérique d'étude non recalé.</div>
<div class="meta-line"><b>Formule :</b> Qng = An × hn² / (hn + 0,10)</div>
<div class="meta-line"><b>Qng :</b> {_tv(gel.get('Qng'), 3)} · <b>Qg :</b> {_tv(gel.get('Qg'), 3)} · <b>Qm :</b> {_tv(gel.get('Qm'), 3)}</div>
<div class="meta-line"><b>QPF :</b> {_tv(gel.get('QPF'), 3)} · <b>It = QPF²</b></div>
<div class="meta-line"><b>Niveau QPF :</b> {_esc(gel.get('qpf_level') or '—')}</div>
<div class="meta-line"><b>Protection thermique :</b> {_esc(gel.get('thermal_above_level') or '—')}</div>
<div class="meta-line"><b>Niveau εz :</b> {_esc(gel.get('epsZ_level') or '—')}</div>
<div class="box" style="margin-top:8px"><h3>Résultat externe</h3>
IA = {_tv( (gel.get('verdict_externe') or {}).get('IA') or gel.get('ia_etude') )} · IR = {_tv(gel.get('IR') or gel.get('ir'))} · {(gel.get('verdict_externe') or {}).get('avis') or '—'}
<br/>origine = {_esc((gel.get('verdict_externe') or {}).get('source_type') or ((gel.get('ia_etude') or {}) if isinstance(gel.get('ia_etude'), dict) else {}).get('source_type') or 'external_calculation/document')} · pas un calcul RaLab
</div>
<div class="box" style="margin-top:8px"><h3>Calcul simplifié RaLab</h3>
IA = {_tv( (gel.get('verdict_simplifie_ralab') or {}).get('IA') or gel.get('IA_simplifiee') or gel.get('IA_calculee') )} · IR = {_tv(gel.get('IR') or gel.get('ir'))} · {(gel.get('verdict_simplifie_ralab') or {}).get('avis') or '—'}
<br/>origine = calculated · calculated_by = RaLab · NF P98-086 Éq. 11-13
</div>
<div class="meta-line"><b>{_esc((gel.get('ecart_methode') or {}).get('message') or '—')}</b></div>
<div class="meta-line"><b>Méthode de conformité retenue :</b> {_esc(gel.get('methode_conformite_retenue') or '—')}</div>
<div class="meta-line"><b>Conclusion :</b> {_esc(gel.get('conclusion') or '—')}</div>
<p style="color:#9a3412">{_esc((gel.get('simplifie') or {}).get('limite') or '')}</p>
<div class="section-title" style="margin-top:12px">Couches thermiques</div>
<table>
  <thead><tr><th>Couche</th><th>h</th><th>ρd</th><th>w</th><th>λu</th><th>λf</th></tr></thead>
  <tbody>{thermal_rows}</tbody>
</table>
<div class="section-title" style="margin-top:12px">Alertes / réserves</div>
<ul>{alert_html}</ul>
<div class="meta-line">NPL = {npl} PL · NE = {ne} essieux équivalents</div>
"""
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

    layers_rows = ""
    for layer in layers:
        code = str(layer.get("materiau") or "").upper()
        is_pf = (
            code.startswith("PF")
            or str(layer.get("fonction") or "").lower() in {"plateforme", "arase"}
            or str(layer.get("famille") or "").lower() in {"plateforme", "arase"}
        )
        ep = "semi-infini" if is_pf or layer.get("epaisseur") in (None, "") else f"{layer.get('epaisseur')} cm"
        layers_rows += (
            f"<tr><td>{_esc(layer.get('materiau'))}</td>"
            f"<td>{_esc(ep)}</td>"
            f"<td>{_esc(layer.get('module'))}</td>"
            f"<td>{_esc(layer.get('poisson') if layer.get('poisson') is not None else '—')}</td></tr>"
        )
    if not layers_rows:
        layers_rows = "<tr><td colspan='4'>—</td></tr>"

    charge, pression, rayon, entraxe = _charge_display(params)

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
    <div class="meta-line"><b>Trafic :</b> MJA PL={_esc(traffic.get('mja_pl'))} PL/j/voie · durée={_esc(traffic.get('duree_ans'))} ans · croissance={_esc(traffic.get('croissance_pct'))}% · CAM={_esc(traffic.get('cam'))} · NPL={_esc(traffic.get('npl_calcule'))} PL · NE={_esc(traffic.get('ne_retenu') or traffic.get('ne_calcule') or results.get('ne'))} essieux éq. · risque={_esc(traffic.get('risque'))}%</div>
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
  <b>Conclusion — {avis}</b><br/>
  {_esc(results.get('conclusion') or 'Lancer le calcul pour générer la conclusion mécanique.')}
  <br/>
  <span style="color:#69758a">{_esc(results.get('observations') or '')}</span>
</div>

{_fiche_extra_html(alize)}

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
        e15 = _stored_number(layer, "e15")
        e10 = _stored_number(layer, "e10")
        eps6 = _stored_number(layer, "eps6")
        slope = _stored_number(layer, "b")
        sn = _stored_number(layer, "sn")
        kc = _stored_number(layer, "kc")
        kr = fatigue.get("kr") if fatigue else None
        ks = fatigue.get("ks") if fatigue else None
        sh = fatigue.get("sh") if fatigue else None
        if all(value is None for value in (e15, e10, eps6, slope, sn, kc, kr, ks, sh)):
            continue
        eps6_txt = _show_param(eps6, 0) if eps6 is not None and abs(eps6 - round(eps6)) < 1e-6 else _show_param(eps6)
        rows.append({
            "label": label,
            "cells": [
                _show_param(e15, 0),
                _show_param(e10, 0),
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


def build_annexe_pdf_bytes(detail: Any, *, page_index: int = 1, page_count: int = 1) -> bytes:
    """Fiche mécanique A4, une page, sur le modèle visuel NGE. Données du calcul seulement."""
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
    ne = traffic.get("ne_retenu")
    if ne in (None, ""):
        ne = traffic.get("ne_calcule")
    if ne in (None, "") and isinstance(results.get("ne"), dict):
        ne = results["ne"].get("value")
    croissance = traffic.get("croissance_pct")
    trafic_bits = [
        f"{_clean(traffic.get('mja_pl')) or '—'} PL/j/sens",
        f"{_clean(traffic.get('duree_ans')) or '—'} ans",
    ]
    if _clean(croissance) != "":
        trafic_bits.append(f"croissance {_fr(croissance, 0)} %")
    trafic_bits.append(f"CAM {_fr(traffic.get('cam'), 1)}")
    if _as_float(ne) is not None:
        trafic_bits.append(f"NE = {_fr(ne, 0)}")
    signal_lines = [
        ("Chargement", charge_label),
        (
            "Pression / rayon / entraxe",
            f"{_fr(pression, 3)} MPa / {_fr(rayon, 3)} m / {_fr(entraxe, 3)} m",
        ),
        ("Trafic", " — ".join(trafic_bits)),
        ("Risque", f"{_fr(traffic.get('risque'), 0)} %"),
    ]
    prepared = []
    for label, value in signal_lines:
        label_txt = f"{label} "
        label_w = font_b.text_length(label_txt, fontsize=9)
        lines = _wrap(value, font_r, 9, width - 16 - label_w) or ["—"]
        prepared.append((label_txt, label_w, lines))
    box_h = 24 + sum(12 + 12 * len(lines) for _, _, lines in prepared)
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

    text(left, y, "STRUCTURE MODÉLISÉE", size=10, bold=True, color=blue)
    y += 8
    columns = [250, 80, 110, 91]
    headers = ["Couche", "Épaisseur", "Module E", "Poisson"]
    page.draw_rect(fitz.Rect(left, y, right, y + 16), color=blue, fill=blue)
    structure_header_y = y
    x = left
    for header, col in zip(headers, columns):
        text(x + 6, y + 11.5, header, size=8, bold=True, color=white)
        x += col
    y += 16
    structure_body_y = y
    body_layers = list(layers) or []
    for index, layer in enumerate(body_layers):
        platform_layer = _is_platform_layer(layer)
        if platform_layer:
            name = _support_name(layer, platform)
            thickness = "infinie"
        else:
            name = _clean(layer.get("materiau")) or "—"
            thickness = _cm_label(layer.get("epaisseur"))
        module = _as_float(layer.get("module"))
        module_txt = f"{_fr(module, 0)} MPa" if module is not None else "—"
        poisson = _as_float(layer.get("poisson"))
        poisson_txt = _fr(poisson, 2) if poisson is not None else "—"
        name_lines = _wrap(name, font_r, 8, columns[0] - 12) or ["—"]
        row_h = 16 if len(name_lines) == 1 else 6 + 10 * len(name_lines)
        if index % 2 == 1:
            page.draw_rect(fitz.Rect(left, y, right, y + row_h), color=row_alt, fill=row_alt)
        page.draw_rect(fitz.Rect(left, y, right, y + row_h), color=line_gray, width=0.4)
        cursor = y + 11 if len(name_lines) == 1 else y + 11
        for line in name_lines:
            text(left + 6, cursor, line, size=8, color=ink)
            cursor += 10
        baseline = y + 11 if len(name_lines) == 1 else y + row_h / 2 + 2
        values = [thickness, module_txt, poisson_txt]
        x = left + columns[0]
        for value, col in zip(values, columns[1:]):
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
    if char_rows:
        text(left, y, "CARACTÉRISTIQUES MÉCANIQUES", size=10, bold=True, color=blue)
        y += 12
        for line in _wrap(
            "Paramètres matériau enregistrés, puis coefficients calculés (kr, ks, Sh). E15 et E10 en MPa, ε6 en µdéf, Sh en m. Tiret : valeur non enregistrée.",
            font_r,
            7.5,
            width,
        ):
            text(left, y, line, size=7.5, color=muted)
            y += 10
        y += 2
        char_cols = [132, 52, 52, 44, 38, 38, 36, 46, 48, 45]
        group_titles = ((1, 6, "Paramètres matériau"), (7, 9, "Coefficients calculés"))
        sub_headers = ["Couche", "E15", "E10", "ε6", "b", "SN", "kc", "kr", "ks", "Sh"]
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
            if index in {0, 6}:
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
        if char_note:
            y += 12
            for line in _wrap(char_note, font_r, 7.5, width):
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
    support = next((layer for layer in layers if _is_platform_layer(layer)), None)
    if support is not None:
        support_name = _support_name(support, platform)
        support_clause = f"{support_name[:1].lower()}{support_name[1:]}, demi-espace"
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
        detail = f", {compare}" if compare else ""
        conclusion.append(
            f"Couche dimensionnante : {_short_criterion(governing)}, taux {_fr(governing['taux'], 1)} %{detail}."
        )
    conclusion.append(f"État administratif du calcul : {statut}.")
    if gel_done:
        conclusion.append("Vérification gel/dégel : résultat enregistré sur ce calcul.")
    lines = []
    for paragraph in conclusion:
        lines.extend(_wrap(paragraph, font_r, 8.5, width - 16))
    box_h = 22 + 11 * len(lines)
    page.draw_rect(fitz.Rect(left, y, right, y + box_h), color=box_green, fill=box_green)
    text(left + 8, y + 14, "CONCLUSION", size=9, bold=True, color=blue)
    cursor = y + 28
    for line in lines:
        text(left + 8, cursor, line, size=8.5, color=ink)
        cursor += 11

    page.draw_line(fitz.Point(left, 808), fitz.Point(right, 808), color=line_gray, width=0.6)
    text(left, 822, "C2-LIMITÉ : Propriété de NGE", size=7.5, color=muted)
    center = " — ".join(part for part in (affaire, demande) if part)
    center_w = font_r.text_length(center, fontsize=7.5)
    text((595 - center_w) / 2, 822, center, size=7.5, color=muted)
    page_label = f"{page_index} / {page_count}"
    page_w = font_r.text_length(page_label, fontsize=7.5)
    text(right - page_w, 822, page_label, size=7.5, color=muted)

    doc.set_metadata({"title": reference or affaire, "author": "RaLab5"})
    doc.subset_fonts()
    pdf_bytes = doc.tobytes()
    doc.close()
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
