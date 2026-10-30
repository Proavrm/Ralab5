"""Contrôles d'entrée du dimensionnement — unités explicites, pas de repli silencieux."""

from __future__ import annotations

from typing import Any

from app.services.alize_reglementaire import _num, is_platform_layer


ALLOWED_THICKNESS_UNITS = {"cm", "m", "mm"}


def thickness_to_cm(epaisseur: float | None, unite: str | None) -> tuple[float | None, list[str]]:
    """Convertit l'épaisseur vers cm. Signale une incohérence d'unité, ne la corrige pas en silence."""
    errors: list[str] = []
    if epaisseur is None:
        return None, errors
    unit = str(unite or "cm").strip().lower()
    if unit not in ALLOWED_THICKNESS_UNITS:
        errors.append(f"Unité d'épaisseur inconnue « {unite} » (attendu : cm, m ou mm).")
        return None, errors
    if unit == "cm":
        return float(epaisseur), errors
    if unit == "m":
        return float(epaisseur) * 100.0, errors
    return float(epaisseur) / 10.0, errors


def validate_alize_inputs(
    *,
    layers: list[dict] | None = None,
    traffic: dict | None = None,
    platform: dict | None = None,
) -> list[str]:
    errors: list[str] = []
    traffic = traffic or {}
    layers = list(layers or [])

    if traffic:
        duree = _num(traffic.get("duree_ans"))
        if duree is not None and duree <= 0:
            errors.append("Durée de dimensionnement nulle ou négative (unité : ans).")
        if duree is None and _num(traffic.get("mja_pl")) is not None and not _num(traffic.get("ne_retenu")):
            errors.append("Durée absente (unité : ans) : NPL non calculable.")

        mja = _num(traffic.get("mja_pl"))
        if mja is not None and mja < 0:
            errors.append("MJA PL négatif (unité : PL/j/voie).")

        cam = _num(traffic.get("cam"))
        if cam is None and not _num(traffic.get("ne_retenu")):
            errors.append("CAM absent : renseigner CAM (sans unité) ou un NE retenu (essieux équivalents).")

    finite = 0
    for layer in layers:
        code = str(layer.get("materiau") or layer.get("fonction") or "couche").strip() or "couche"
        if is_platform_layer(layer):
            continue
        ep = _num(layer.get("epaisseur"))
        if ep is None:
            errors.append(f"Épaisseur manquante pour {code} (unité attendue : cm).")
            continue
        if ep < 0:
            errors.append(f"Épaisseur négative pour {code} : {ep} {layer.get('unite') or 'cm'}.")
            continue
        if ep == 0:
            errors.append(f"Épaisseur nulle pour {code} (unité : {layer.get('unite') or 'cm'}).")
            continue
        _cm, unit_errors = thickness_to_cm(ep, layer.get("unite") or "cm")
        errors.extend(unit_errors)
        finite += 1
        module = _num(layer.get("module"))
        if module is None:
            errors.append(f"Module E manquant pour {code} (unité : MPa). Saisie obligatoire, pas de valeur par défaut.")
        elif module <= 0:
            errors.append(f"Module E nul ou négatif pour {code} : {module} MPa.")
        poisson = _num(layer.get("poisson"))
        if poisson is None:
            errors.append(f"ν manquant pour {code}. Mécanique NON CALCULABLE — pas de repli 0,35.")

    arase = (platform or {}).get("arase") if isinstance((platform or {}).get("arase"), dict) else {}
    pf_obj = (platform or {}).get("plateforme") if isinstance((platform or {}).get("plateforme"), dict) else {}
    pf_e = _num(arase.get("E") if arase.get("E") not in (None, "") else arase.get("module"))
    if pf_e is None:
        pf_e = _num((platform or {}).get("module_pf"))
    if pf_e is not None and pf_e <= 0:
        errors.append(f"Module E de l'arase nul ou négatif : {pf_e} MPa.")
    elif pf_e is None:
        hs_e = None
        for layer in layers:
            if is_platform_layer(layer):
                hs_e = _num(layer.get("module"))
                break
        src = str((platform or {}).get("module_source") or arase.get("module_source") or "")
        classe = str(
            (platform or {}).get("classe")
            or pf_obj.get("classe_plateforme_visee")
            or pf_obj.get("classe_visee")
            or (platform or {}).get("classe_visee")
            or ""
        )
        ev2 = _num((platform or {}).get("ev2"))
        if src in {"from_ev2", "ev2"} and ev2 is None:
            errors.append("E = k×EV2 demandé mais EV2 absent (unité : MPa).")
        elif hs_e is None and not classe and src not in {"from_ev2", "ev2", "catalogue_accepte", "catalog_accepted", "classe_acceptee"}:
            errors.append("Module E de l'arase manquant (unité : MPa). Pas de défaut 50 MPa.")

    if finite == 0:
        errors.append("Structure vide : au moins une couche d'épaisseur > 0 est requise.")
    return errors
