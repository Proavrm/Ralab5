"""Conversion des dates et heures historiques vers DATE/TIME.

Seules les formes certaines sont converties. Les heures manquantes restent
NULL. Une date programmée n'est jamais recopiée comme date réelle.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any

ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
DMY_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
RANGE_DATE = re.compile(
    r"^(?:nuit\s+)?(\d{1,2})\s*[-–]\s*(\d{1,2})/(\d{1,2})/(\d{4})$",
    re.IGNORECASE,
)
CLOCK = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return str(value).strip()


def parse_clock(value: object) -> time | None:
    if isinstance(value, time):
        return value.replace(second=0, microsecond=0)
    text = _text(value)
    if not text:
        return None
    match = CLOCK.match(text)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def _valid_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_period(value: object) -> dict[str, Any]:
    """Retourne start, end, certain, ambiguous, raw.

    end reste None pour une journée unique. Une nuit ou une période
    certaine renseigne les deux dates.
    """
    raw = _text(value)
    result = {"raw": raw, "start": None, "end": None, "certain": False, "ambiguous": False}
    if not raw:
        result["certain"] = True
        return result
    iso = ISO_DATE.match(raw)
    if iso:
        parsed = _valid_date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        if parsed:
            result.update(start=parsed, certain=True)
            return result
    dmy = DMY_DATE.match(raw)
    if dmy:
        parsed = _valid_date(int(dmy.group(3)), int(dmy.group(2)), int(dmy.group(1)))
        if parsed:
            result.update(start=parsed, certain=True)
            return result
    ranged = RANGE_DATE.match(raw)
    if ranged:
        start_day = int(ranged.group(1))
        end_day = int(ranged.group(2))
        month = int(ranged.group(3))
        year = int(ranged.group(4))
        start = _valid_date(year, month, start_day)
        end = _valid_date(year, month, end_day)
        if start and end and end >= start:
            result.update(start=start, end=end if end != start else None, certain=True)
            return result
        if start and end_day < start_day:
            next_month = date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1)
            wrapped = _valid_date(next_month.year, next_month.month, end_day)
            if start and wrapped:
                result.update(start=start, end=wrapped, certain=True)
                return result
    result["ambiguous"] = True
    return result


def iso_date(value: object) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    parsed = parse_period(value)
    return parsed["start"].isoformat() if parsed["start"] else ""


def iso_time(value: object) -> str:
    parsed = parse_clock(value)
    return parsed.strftime("%H:%M") if parsed else ""


def as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    parsed = parse_period(value)
    return parsed["start"] if parsed["certain"] else None


def coherent_end(start: object, end: object, heure_debut: object = "", heure_fin: object = "") -> bool:
    begin = as_date(start)
    finish = as_date(end)
    if finish is None:
        return True
    if begin is None:
        return False
    if finish > begin:
        return True
    if finish < begin:
        return False
    start_clock = parse_clock(heure_debut)
    end_clock = parse_clock(heure_fin)
    if start_clock and end_clock and end_clock < start_clock:
        return True
    return finish == begin


def next_day(value: date) -> date:
    return value + timedelta(days=1)
