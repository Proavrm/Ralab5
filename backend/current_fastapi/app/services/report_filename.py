"""Nom commun des rapports d'essai. Réutilisable par DOC02."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
WINDOWS_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
SPACE = re.compile(r"\s+")


def _clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"undefined", "null", "none"}:
        return ""
    return text


def sanitize_filename_part(value: Any) -> str:
    text = WINDOWS_FORBIDDEN.sub(" ", _clean(value))
    text = SPACE.sub(" ", text).strip(" .")
    return text


def paris_date_yyyymmdd(value: Any = None) -> str:
    """Date AAAAMMJJ en Europe/Paris. Une date métier sans heure reste telle quelle."""
    raw = _clean(value)
    if not raw:
        return datetime.now(PARIS).strftime("%Y%m%d")
    iso = raw.replace("Z", "+00:00")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return raw.replace("-", "")
    if re.fullmatch(r"\d{8}", raw):
        return raw
    try:
        if "T" in iso or " " in iso:
            parsed = datetime.fromisoformat(iso.replace(" ", "T"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(PARIS).strftime("%Y%m%d")
    except ValueError:
        pass
    digits = re.sub(r"\D", "", raw)
    return digits[:8] if len(digits) >= 8 else datetime.now(PARIS).strftime("%Y%m%d")


def short_chrono(reference: Any) -> str:
    text = _clean(reference)
    if not text:
        return ""
    tail = text.rsplit("-", 1)[-1]
    return sanitize_filename_part(tail or text)


def format_indice(value: Any) -> str:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = 1
    if number < 1:
        number = 1
    return f"Ind{number:02d}"


def build_report_filename(
    *,
    report_date: Any = "",
    affaire_ralab: Any = "",
    affaire_nge: Any = "",
    chrono: Any = "",
    chantier: Any = "",
    indice: Any = 1,
    draft: bool = False,
) -> str:
    parts = [
        paris_date_yyyymmdd(report_date),
        sanitize_filename_part(affaire_ralab),
        sanitize_filename_part(affaire_nge),
        short_chrono(chrono) if "-" in _clean(chrono) else sanitize_filename_part(chrono),
        sanitize_filename_part(chantier),
        format_indice(indice),
    ]
    if draft:
        parts.append("BROUILLON")
    name = " - ".join(part for part in parts if part)
    if not name:
        name = "Rapport"
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf"
    return name


def naming_context_from_mapping(source: dict[str, Any] | None) -> dict[str, str]:
    data = source if isinstance(source, dict) else {}
    return {
        "affaire_ralab": _clean(data.get("affaire_reference") or data.get("affaire_ralab") or data.get("affaire")),
        "affaire_nge": _clean(data.get("affaire_nge")),
        "chrono": _clean(data.get("reference") or data.get("chrono") or data.get("feuille_reference")),
        "chantier": _clean(data.get("chantier") or data.get("affaire_chantier")),
    }
