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


_MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}


def _iso_date(year: int, month: int, day: int) -> str:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def parse_documentary_date(value) -> str:
    text = str(value or "").strip()
    slash = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if slash:
        return _iso_date(int(slash.group(3)), int(slash.group(2)), int(slash.group(1)))
    folded = re.sub(r"\s+", " ", text.lower())
    folded = folded.translate(str.maketrans("éèêëàâîïôùûüç", "eeeeaaiiouuuc"))
    named = re.fullmatch(r"(\d{1,2}) ([a-z]+) (\d{4})", folded)
    if named and named.group(2) in _MONTHS:
        return _iso_date(int(named.group(3)), _MONTHS[named.group(2)], int(named.group(1)))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    return ""


def documented_interval(text: str) -> dict:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    ranged = re.fullmatch(r"(?:du\s+)?(.+?)\s+au\s+(.+)", value, re.IGNORECASE)
    if not ranged:
        return {"debut": "", "fin": ""}
    debut = parse_documentary_date(ranged.group(1))
    fin = parse_documentary_date(ranged.group(2))
    if not debut and not fin:
        return {"debut": "", "fin": ""}
    return {"debut": debut, "fin": fin}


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
    manual = (contenu or {}).get("validite") or {}
    if isinstance(manual, dict) and (manual.get("debut") or manual.get("fin") or "debut" in manual or "fin" in manual):
        debut = str(manual.get("debut") or "")
        fin = str(manual.get("fin") or "")
        texte = str(manual.get("texte") or " · ".join(part for part in (debut, fin) if part))
        state = validity_state(fin=fin, today=current, alert_days=alert_days, applicable=True) if fin else "non_renseignee"
        return {"etat": state, "texte": texte, "debut": debut, "fin": fin}
    for item in (contenu or {}).get("resultats") or []:
        original = item.get("original") or item
        kind = _kind(original.get("libelle") or "")
        if kind != "engagement":
            continue
        corrected = item.get("corrige") or {}
        if "valeur" in corrected:
            text = str(corrected.get("valeur") or "")
        else:
            text = str(original.get("valeur_texte") or original.get("valeur") or "")
        bounds = documented_interval(text)
        state = validity_state(fin=bounds["fin"], today=current, alert_days=alert_days, applicable=kind not in _NOT_VALIDITY)
        return {"etat": state, "texte": text, "debut": bounds["debut"], "fin": bounds["fin"]}
    return {"etat": "non_renseignee", "texte": "", "debut": "", "fin": ""}
