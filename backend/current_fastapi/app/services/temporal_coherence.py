"""Cohérence entre une programmation, la période d'intervention et les dates réelles.

Les dates réelles et les résultats ne sont jamais déplacés ici. Une période
incohérente est signalée ; elle n'est enregistrée que si l'utilisateur confirme
avec un motif.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any


def _text(value: object) -> str:
    return str(value or "").strip()


def date_only(value: object) -> str:
    match = re.match(r"(\d{4}-\d{2}-\d{2})", _text(value))
    return match.group(1) if match else ""


def clock(value: object) -> str:
    match = re.match(r"(\d{1,2}):(\d{2})", _text(value))
    if not match:
        return ""
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def add_day(iso: str) -> str:
    year, month, day = (int(part) for part in iso.split("-"))
    return (date(year, month, day) + timedelta(days=1)).isoformat()


def programme_window(start: object, end: object = "", heure_debut: object = "", heure_fin: object = "") -> tuple[str, str] | None:
    begin = date_only(start)
    if not begin:
        return None
    finish = date_only(end)
    if finish and finish != begin:
        return (finish, begin) if finish < begin else (begin, finish)
    start_clock = clock(heure_debut)
    end_clock = clock(heure_fin)
    if start_clock and end_clock and end_clock < start_clock:
        return begin, add_day(begin)
    return begin, begin


def window_outside(inner: tuple[str, str] | None, outer: tuple[str, str] | None) -> bool:
    if not inner or not outer:
        return False
    return inner[0] < outer[0] or inner[1] > outer[1]


def format_window(window: tuple[str, str] | None) -> str:
    if not window:
        return ""
    start, end = window
    if start == end:
        return start
    return f"{start} → {end}"


def intervention_window(record: dict | None) -> tuple[str, str] | None:
    source = record if isinstance(record, dict) else {}
    return programme_window(
        source.get("date_intervention"),
        source.get("date_fin"),
        source.get("heure_debut"),
        source.get("heure_fin"),
    )


def preparation_document(payload: Any) -> dict:
    if isinstance(payload, dict) and isinstance(payload.get("preparation"), dict):
        return payload["preparation"]
    return {}


def explicit_program(payload: Any) -> bool:
    preparation = preparation_document(payload)
    return bool(
        date_only(preparation.get("date_prevue"))
        or date_only(preparation.get("date_fin_prevue"))
        or clock(preparation.get("heure_debut"))
        or clock(preparation.get("heure_fin"))
    )


def planned_window(payload: Any) -> tuple[str, str] | None:
    preparation = preparation_document(payload)
    if not explicit_program(payload):
        return None
    return programme_window(
        preparation.get("date_prevue"),
        preparation.get("date_fin_prevue"),
        preparation.get("heure_debut"),
        preparation.get("heure_fin"),
    )


def confirmed_real_window(payload: Any, sheet_date: object = "", date_debut: object = "", date_fin: object = "") -> tuple[str, str] | None:
    record = payload if isinstance(payload, dict) else {}
    meta = record.get("meta") if isinstance(record.get("meta"), dict) else {}
    heritage = meta.get("valeurs_heritees") if isinstance(meta.get("valeurs_heritees"), list) else []
    own = date_only(meta.get("date_essai"))
    if own and "date_essai" not in heritage:
        return own, own
    lab_start = date_only(date_debut)
    lab_end = date_only(date_fin)
    if lab_start or lab_end:
        start = lab_start or lab_end
        end = lab_end or lab_start
        return (end, start) if end < start else (start, end)
    if not explicit_program(record):
        historical = date_only(sheet_date)
        if historical:
            return historical, historical
    return None


def coherence_ecarts(
    *,
    chrono: str,
    intervention: dict | None,
    payload: Any,
    sheet_date: object = "",
    date_debut: object = "",
    date_fin: object = "",
    planned: tuple[str, str] | None = None,
) -> list[dict[str, str]]:
    """Écarts introduits par une programmation ou par une nouvelle période d'intervention."""
    mission = intervention_window(intervention)
    forecast = planned if planned is not None else planned_window(payload)
    real = confirmed_real_window(payload, sheet_date, date_debut, date_fin)
    found: list[dict[str, str]] = []
    label = _text(chrono) or "Fiche"
    if window_outside(forecast, mission):
        found.append({
            "chrono": label,
            "prevue": format_window(forecast),
            "realisee": format_window(real),
            "message": f"{label} : programmation {format_window(forecast)} hors de l'intervention {format_window(mission)}.",
        })
    if window_outside(real, forecast or mission):
        limit = forecast or mission
        found.append({
            "chrono": label,
            "prevue": format_window(forecast),
            "realisee": format_window(real),
            "message": f"{label} : date réelle {format_window(real)} hors de la période {format_window(limit)}.",
        })
    return found
