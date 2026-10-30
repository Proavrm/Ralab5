"""Lecture d'une fréquence métier.

`frequency_text` conserve toujours la formulation source.
Une périodicité n'est remplie que lorsqu'elle se lit sans ambiguïté.
`periodicity_months` n'est renseigné que pour un calendrier strictement
convertible en mois (mois, années). Une règle « 3 / mois », « avant
utilisation » ou combinée ne produit pas d'échéance.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

MODE_CALENDAR = "calendar"
MODE_COUNT = "count_per_period"
MODE_BEFORE_USE = "before_use"
MODE_EVENT = "event"
MODE_COMBINED = "combined"
MODE_MANUAL = "manual"
MODE_STAGED = "staged_calendar"
PHASE_INITIAL = "initial"
PHASE_NOMINAL = "nominal"
TRANSITION_MANUAL = "manual"

_UNIT_ALIASES = {
    "jour": "day",
    "jours": "day",
    "semaine": "week",
    "semaines": "week",
    "mois": "month",
    "an": "year",
    "ans": "year",
    "annee": "year",
    "annees": "year",
}


def fold_text(value) -> str:
    text = str(value or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u00a0", " ")
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text).strip()


def _blank(value) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\n", " ")).strip()


def _unit(token: str) -> Optional[str]:
    return _UNIT_ALIASES.get(fold_text(token))


def _months(value: int, unit: str) -> Optional[int]:
    if unit == "month":
        return value
    if unit == "year":
        return value * 12
    return None


def _base(text: Optional[str]) -> dict:
    return {
        "frequency_text": text or None,
        "frequency_mode": None,
        "interval_value": None,
        "interval_unit": None,
        "occurrences": None,
        "occurrence_period_unit": None,
        "trigger_event": None,
        "minimum_interval_value": None,
        "minimum_interval_unit": None,
        "periodicity_months": None,
        "initial_periodicity_months": None,
        "nominal_periodicity_months": None,
        "transition_mode": None,
        "needs_validation": False,
        "validation_note": None,
    }


def _manual(text: str, note: str) -> dict:
    payload = _base(text)
    payload["frequency_mode"] = MODE_MANUAL
    payload["needs_validation"] = True
    payload["validation_note"] = note
    return payload


def _calendar(text: str, value: int, unit: str) -> dict:
    payload = _base(text)
    payload["frequency_mode"] = MODE_CALENDAR
    payload["interval_value"] = value
    payload["interval_unit"] = unit
    payload["periodicity_months"] = _months(value, unit)
    return payload


def _staged(text: str) -> dict:
    """1 / an => 2 ans : 12 mois, puis 24 mois après validation manuelle.

    Le référentiel ne retient pas une seule périodicité. Le passage
    n'est pas déduit du temps, du nombre de contrôles, ni d'un résultat.
    """
    payload = _base(text)
    payload["frequency_mode"] = MODE_STAGED
    payload["initial_periodicity_months"] = 12
    payload["nominal_periodicity_months"] = 24
    payload["transition_mode"] = TRANSITION_MANUAL
    payload["validation_note"] = (
        "Phase initiale 12 mois, phase nominale 24 mois. Le passage est manuel."
    )
    return payload


def _is_staged_biennial(folded: str) -> bool:
    normalized = folded.replace("→", "=>").replace("->", "=>")
    return re.fullmatch(r"1\s*(?:/\s*)?an\s*=>\s*2\s*ans", normalized) is not None


def parse_frequency(value) -> dict:
    original = _blank(value)
    if not original or original in {"/", "-", "—", "–", "neant", "néant"}:
        return _base(None if not original or original in {"/", "-", "—", "–"} else original)

    folded = fold_text(original)
    if _is_staged_biennial(folded):
        return _staged(original)
    if "=>" in original or "->" in original or "→" in original or "?" in original:
        return _manual(original, "Formulation ambiguë : la valeur source est conservée, sans périodicité retenue.")

    combined = re.search(
        r"\s+et\s+(\d+)\s*/\s*([A-Za-zÀ-ÿ]+)\s+minimum\s*$",
        original,
        flags=re.IGNORECASE,
    )
    if combined:
        unit = _unit(combined.group(2))
        if unit and fold_text(original[: combined.start()]):
            payload = _base(original)
            payload["frequency_mode"] = MODE_COMBINED
            payload["trigger_event"] = _blank(original[: combined.start()])
            payload["minimum_interval_value"] = int(combined.group(1))
            payload["minimum_interval_unit"] = unit
            return payload

    plus = re.fullmatch(
        r"(\d+)\s*([A-Za-zÀ-ÿ]+)\s+en plus du\s+(.+)",
        original,
        flags=re.IGNORECASE,
    )
    if plus and _unit(plus.group(2)):
        unit = _unit(plus.group(2))
        payload = _base(original)
        payload["frequency_mode"] = MODE_COMBINED
        payload["interval_value"] = int(plus.group(1))
        payload["interval_unit"] = unit
        payload["trigger_event"] = _blank(plus.group(3))
        return payload

    if re.fullmatch(r"avant(?: chaque| tout| toute)? utilisation", folded):
        payload = _base(original)
        payload["frequency_mode"] = MODE_BEFORE_USE
        payload["trigger_event"] = original
        return payload

    if folded.startswith("a chaque ") or folded.startswith("par nature"):
        payload = _base(original)
        payload["frequency_mode"] = MODE_EVENT
        payload["trigger_event"] = original
        return payload

    count = re.fullmatch(
        r"(\d+)\s*/\s*([a-z]+)(?:\s+(.+))?",
        folded,
    )
    if count and _unit(count.group(2)):
        payload = _base(original)
        payload["frequency_mode"] = MODE_COUNT
        payload["occurrences"] = int(count.group(1))
        payload["occurrence_period_unit"] = _unit(count.group(2))
        if count.group(3):
            payload["trigger_event"] = _blank(count.group(3))
        return payload

    calendar = re.fullmatch(
        r"(\d+)\s*([a-z]+)(?:\s*\([^)]*\))?(?:\s+selon\b.*)?",
        folded,
    )
    if calendar and _unit(calendar.group(2)):
        return _calendar(original, int(calendar.group(1)), _unit(calendar.group(2)))

    return _manual(original, "Formulation non structurée : aucune périodicité n'a été déduite.")
