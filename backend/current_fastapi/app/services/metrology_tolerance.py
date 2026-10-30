"""Parseur déterministe des tolérances textuelles rencontrées dans les constats.

Une chaîne ambiguë ne produit aucune borne. Le texte source reste intact.
"""
from __future__ import annotations

import re
from typing import Optional

_UNIT = r"(?:mm|cm|m2|m²|kg|g|°|deg)"
_NUM = r"\d+(?:[.,]\d+)?"
_PM = re.compile(
    rf"^(?P<nom>{_NUM})\s*(?P<u1>{_UNIT})?\s*(?:\+/-|±)\s*(?P<delta>{_NUM})\s*(?P<u2>{_UNIT})?\s*$",
    re.IGNORECASE,
)
_UPPER = re.compile(rf"^(?:≤|<=)\s*(?P<high>{_NUM})\s*(?P<unit>{_UNIT})?\s*$", re.IGNORECASE)
_LOWER = re.compile(rf"^(?:≥|>=)\s*(?P<low>{_NUM})\s*(?P<unit>{_UNIT})?\s*$", re.IGNORECASE)
_LT = re.compile(rf"^<\s*(?P<high>{_NUM})\s*(?P<unit>{_UNIT})?\s*$", re.IGNORECASE)
_RANGE = re.compile(
    rf"^(?P<low>{_NUM})\s*(?:à|a)\s*(?P<high>{_NUM})\s*(?P<unit>{_UNIT})?\s*$",
    re.IGNORECASE,
)
_PM_ONLY = re.compile(rf"^(?:\+/-|±)\s*(?P<delta>{_NUM})\s*(?P<unit>{_UNIT})?\s*$", re.IGNORECASE)


def _num(text: str) -> float:
    return float(text.replace(",", "."))


def _unit(primary: Optional[str], secondary: Optional[str] = None) -> Optional[str]:
    raw = primary or secondary
    if not raw:
        return None
    if raw.lower() == "deg":
        return "°"
    return raw


def parse_tolerance(text: Optional[str]) -> dict:
    """Retourne le texte source et, si la forme est reconnue, les bornes."""
    source = str(text or "").strip()
    base = {
        "source": source,
        "status": "a_valider" if source else "absente",
        "nominal": None,
        "tolerance_min": None,
        "tolerance_max": None,
        "unit": None,
        "operator": None,
        "low_inclusive": True,
        "high_inclusive": True,
        "delta": None,
    }
    if not source or source in {"-", "—", "/"}:
        base["status"] = "a_valider" if source else "absente"
        return base
    compact = re.sub(r"\s+", " ", source.replace("\u00a0", " ")).strip()
    matched = _PM.fullmatch(compact)
    if matched:
        nominal = _num(matched.group("nom"))
        delta = _num(matched.group("delta"))
        base.update({
            "status": "parsed",
            "nominal": nominal,
            "delta": delta,
            "tolerance_min": nominal - delta,
            "tolerance_max": nominal + delta,
            "unit": _unit(matched.group("u1"), matched.group("u2")),
            "operator": "+/-",
        })
        return base
    matched = _UPPER.fullmatch(compact)
    if matched:
        base.update({
            "status": "parsed",
            "tolerance_max": _num(matched.group("high")),
            "unit": _unit(matched.group("unit")),
            "operator": "<=",
        })
        return base
    matched = _LOWER.fullmatch(compact)
    if matched:
        base.update({
            "status": "parsed",
            "tolerance_min": _num(matched.group("low")),
            "unit": _unit(matched.group("unit")),
            "operator": ">=",
        })
        return base
    matched = _LT.fullmatch(compact)
    if matched:
        base.update({
            "status": "parsed",
            "tolerance_max": _num(matched.group("high")),
            "unit": _unit(matched.group("unit")),
            "operator": "<",
            "high_inclusive": False,
        })
        return base
    matched = _RANGE.fullmatch(compact)
    if matched:
        low = _num(matched.group("low"))
        high = _num(matched.group("high"))
        if high < low:
            return base
        base.update({
            "status": "parsed",
            "tolerance_min": low,
            "tolerance_max": high,
            "unit": _unit(matched.group("unit")),
            "operator": "a",
        })
        return base
    matched = _PM_ONLY.fullmatch(compact)
    if matched:
        base.update({
            "status": "a_valider",
            "delta": _num(matched.group("delta")),
            "unit": _unit(matched.group("unit")),
            "operator": "+/-",
        })
        return base
    return base


def complete_with_nominal(parsed: dict, nominal: Optional[float]) -> dict:
    """Complète un ± isolé avec la valeur théorique lue dans une autre cellule."""
    if parsed.get("status") == "parsed" or parsed.get("delta") is None or nominal is None:
        return parsed
    if parsed.get("operator") != "+/-":
        return parsed
    delta = float(parsed["delta"])
    found = dict(parsed)
    found.update({
        "status": "parsed",
        "nominal": nominal,
        "tolerance_min": nominal - delta,
        "tolerance_max": nominal + delta,
    })
    return found
