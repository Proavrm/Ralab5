"""Échéances documentaires calculées, sans nouvelle table.

Une période de prélèvement, de constitution de stock, d'étude ou de
contrôle de fabrication n'est pas une durée de validité. Aucune échéance
absente n'est inventée.

La reprise de travail sur un autre poste demanderait, après coordination
Alembic, une table referentiel.reprise_travail (auteur, revision_id, scope,
payload jsonb, enregistre_le) avec une clé unique (auteur, revision_id, scope).
Cette révision n'est pas créée ici.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

DEFAULT_ALERT_DAYS = 90
_NOT_VALIDITY = {"emission", "controle", "prelevement", "constitution"}


def parse_documentary_date(value) -> str:
    text = str(value or "").strip()
    french = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if french:
        return f"{french.group(3)}-{int(french.group(2)):02d}-{int(french.group(1)):02d}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    return ""


def documented_interval(text: str) -> dict:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    ranged = re.fullmatch(r"(?:du\s+)?(\d{1,2}/\d{1,2}/\d{4})\s+au\s+(\d{1,2}/\d{1,2}/\d{4})", value, re.IGNORECASE)
    if not ranged:
        return {"debut": "", "fin": ""}
    return {"debut": parse_documentary_date(ranged.group(1)), "fin": parse_documentary_date(ranged.group(2))}


def validity_state(*, fin: str = "", today: str = "", alert_days: int = DEFAULT_ALERT_DAYS, applicable: bool = True) -> str:
    if not applicable:
        return "non_applicable"
    if not fin or not today:
        return "non_renseignee"
    if fin < today:
        return "expiree"
    limit = (date.fromisoformat(today) + timedelta(days=int(alert_days or 0))).isoformat()
    if fin <= limit:
        return "echeance_proche"
    return "valide"


def _kind(label: str) -> str:
    text = str(label or "").lower()
    if "validite" in text or "échéance" in text or "echeance" in text:
        return "validite"
    if "emission" in text:
        return "emission"
    if "engagement" in text:
        return "engagement"
    if "controle" in text or "contrôle" in text:
        return "controle"
    if "prelevement" in text or "prélèvement" in text:
        return "prelevement"
    if "constitution" in text:
        return "constitution"
    return ""


def engagement_status(contenu: dict | None, today: str | None = None, alert_days: int = DEFAULT_ALERT_DAYS) -> dict:
    current = today or date.today().isoformat()
    for item in (contenu or {}).get("resultats") or []:
        original = item.get("original") or item
        kind = _kind(original.get("libelle") or "")
        if kind != "engagement":
            continue
        text = str(original.get("valeur_texte") or original.get("valeur") or "")
        bounds = documented_interval(text)
        state = validity_state(fin=bounds["fin"], today=current, alert_days=alert_days, applicable=kind not in _NOT_VALIDITY)
        return {"etat": state, "texte": text, "debut": bounds["debut"], "fin": bounds["fin"]}
    return {"etat": "non_renseignee", "texte": "", "debut": "", "fin": ""}
