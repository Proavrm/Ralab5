"""Socle temporel commun des interventions, feuilles terrain et essais.

Les colonnes définitives sont DATE/TIME. Les anciens noms restent des alias
de transport API. Aucune heure fictive n'est inventée.
"""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from fastapi import HTTPException

from app.services.temporal_parse import as_date, coherent_end, iso_date, iso_time, parse_clock, parse_period

TEMPORAL_COLUMNS = (
    "date_debut_prevue",
    "heure_debut_prevue",
    "date_fin_prevue",
    "heure_fin_prevue",
    "date_debut_reelle",
    "heure_debut_reelle",
    "date_fin_reelle",
    "heure_fin_reelle",
)

DATE_COLUMNS = frozenset({
    "date_debut_prevue",
    "date_fin_prevue",
    "date_debut_reelle",
    "date_fin_reelle",
})
TIME_COLUMNS = frozenset({
    "heure_debut_prevue",
    "heure_fin_prevue",
    "heure_debut_reelle",
    "heure_fin_reelle",
})

READ_ALIASES = {
    "date_debut_prevue": ("date_intervention", "date_prevue"),
    "date_fin_prevue": ("date_fin", "date_fin_prevue"),
    "heure_debut_prevue": ("heure_debut",),
    "heure_fin_prevue": ("heure_fin",),
    "date_debut_reelle": ("date_feuille", "date_debut", "date_essai"),
    "date_fin_reelle": ("date_fin",),
    "heure_debut_reelle": ("heure_debut_reelle",),
    "heure_fin_reelle": ("heure_fin_reelle",),
}

TEMPORAL_READ_NAMES = DATE_COLUMNS | TIME_COLUMNS | frozenset(
    alias for aliases in READ_ALIASES.values() for alias in aliases
)

PROGRAM_OPEN = frozenset({"", "brouillon", "planifiee", "planifiée", "prevu", "prévu", "programme", "programmé", "a cadrer", "à cadrer"})
PROGRAM_IN_PROGRESS = frozenset({"en cours"})
PROGRAM_LOCKED = frozenset({
    "realisee", "réalisée", "realise", "réalisé", "terminee", "terminée", "termine", "terminé",
    "soumis", "a valider", "à valider", "valide technique", "validé technique", "emis", "émis",
    "refuse", "refusé", "annulee", "annulée",
})

REPROGRAM_FORBIDDEN = "La reprogrammation est interdite pour ce statut."
REAL_DATE_FORBIDDEN = "Les dates réelles ne se modifient que par le circuit de réalisation ou de correction contrôlée."
END_INCOHERENT = "La date de fin doit être cohérente avec la date de début."


def _norm_status(value: object) -> str:
    return str(value or "").strip().lower()


def stringify_temporal(value: object) -> object:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return value


def alias_row(columns: list[str], values: tuple) -> tuple[list[str], tuple]:
    mapped = [
        stringify_temporal(item) if name in TEMPORAL_READ_NAMES else item
        for name, item in zip(columns, values)
    ]
    names = list(columns)
    data = list(mapped)
    present = set(names)
    extras: list[tuple[str, object]] = []
    lookup = dict(zip(names, data))
    if "date_debut_prevue" in present:
        extras.append(("date_intervention", lookup.get("date_debut_prevue") or ""))
        extras.append(("date_prevue", lookup.get("date_debut_prevue") or ""))
    if "heure_debut_prevue" in present:
        extras.append(("heure_debut", lookup.get("heure_debut_prevue") or ""))
    if "heure_fin_prevue" in present:
        extras.append(("heure_fin", lookup.get("heure_fin_prevue") or ""))
    if "date_debut_reelle" in present:
        extras.append(("date_feuille", lookup.get("date_debut_reelle") or ""))
        extras.append(("date_debut", lookup.get("date_debut_reelle") or ""))
        extras.append(("date_essai", lookup.get("date_debut_reelle") or ""))
    if "date_fin_prevue" in present and "date_debut" not in present:
        extras.append(("date_fin", lookup.get("date_fin_prevue") or ""))
    elif "date_fin_reelle" in present:
        extras.append(("date_fin", lookup.get("date_fin_reelle") or ""))
    elif "date_fin_prevue" in present:
        extras.append(("date_fin", lookup.get("date_fin_prevue") or ""))
    for name, value in extras:
        if name not in present:
            names.append(name)
            data.append(value)
            present.add(name)
    return names, tuple(data)


def empty_to_none(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def bind_date(value: object) -> date | None:
    value = empty_to_none(value)
    if value is None:
        return None
    parsed = as_date(value)
    if parsed is None and str(value).strip():
        raise HTTPException(status_code=400, detail=f"Date invalide : {value}")
    return parsed


def bind_time(value: object) -> time | None:
    value = empty_to_none(value)
    if value is None:
        return None
    parsed = parse_clock(value)
    if parsed is None:
        raise HTTPException(status_code=400, detail=f"Heure invalide : {value}")
    return parsed


def assert_period(start: object, end: object, heure_debut: object = "", heure_fin: object = "") -> None:
    if empty_to_none(end) is None:
        return
    if not coherent_end(start, end, heure_debut, heure_fin):
        raise HTTPException(status_code=400, detail=END_INCOHERENT)


def program_edit_mode(status: object) -> str:
    normalized = _norm_status(status)
    if normalized in PROGRAM_IN_PROGRESS:
        return "end_only"
    if normalized in PROGRAM_LOCKED:
        return "forbidden"
    return "full"


def assert_program_change(status: object, changes: dict[str, Any], current: dict[str, Any] | None = None) -> None:
    mode = program_edit_mode(status)
    planned_keys = {
        "date_debut_prevue", "heure_debut_prevue", "date_fin_prevue", "heure_fin_prevue",
        "date_intervention", "date_prevue", "date_fin", "date_fin_prevue", "heure_debut", "heure_fin",
    }
    touched = [key for key in changes if key in planned_keys]
    if not touched:
        return
    if mode == "forbidden":
        raise HTTPException(status_code=409, detail=REPROGRAM_FORBIDDEN)
    if mode == "end_only":
        allowed = {"date_fin_prevue", "heure_fin_prevue", "date_fin", "heure_fin"}
        if any(key not in allowed for key in touched):
            raise HTTPException(status_code=409, detail="En cours : seule la fin prévisionnelle peut être modifiée.")


REALIZED_STATUSES = frozenset({
    "termine", "terminé", "terminee", "terminée",
    "realise", "réalisé", "realisee", "réalisée",
})


def assert_real_write_allowed(
    *,
    status: object = "",
    lifecycle: object = "",
    correction: bool = False,
    working_revision: object = 1,
) -> None:
    labels = {_norm_status(status), _norm_status(lifecycle)}
    if correction or "correction demandée" in labels or "correction demandee" in labels:
        return
    try:
        revision = int(working_revision or 1)
    except (TypeError, ValueError):
        revision = 1
    if revision > 1 and ("brouillon" in labels or "" in labels):
        return
    if labels & REALIZED_STATUSES:
        raise HTTPException(status_code=409, detail=REAL_DATE_FORBIDDEN)


def _real_date_text(value: object) -> str:
    return iso_date(value) if value not in (None, "") else ""


def _real_time_text(value: object) -> str:
    return iso_time(value) if value not in (None, "") else ""


def feuille_real_changed(row: Any, incoming: dict[str, Any] | None) -> bool:
    """True only when a real date or hour actually differs from the stored values.

    Empty strings and NULL are the same unknown value. The mere presence of
    hydrated keys is not a modification.
    """
    source = dict(row) if row is not None and not isinstance(row, dict) else (row or {})
    values = incoming if isinstance(incoming, dict) else {}
    current_start = _real_date_text(
        source.get("date_debut_reelle") or source.get("date_feuille") or source.get("date_essai")
    )
    if "date_feuille" in values or "date_essai" in values or "date_debut_reelle" in values:
        incoming_start = values.get("date_debut_reelle", values.get("date_feuille", values.get("date_essai")))
        if _real_date_text(incoming_start) != current_start:
            return True
    comparisons = (
        ("heure_debut_reelle", _real_time_text, source.get("heure_debut_reelle")),
        ("date_fin_reelle", _real_date_text, source.get("date_fin_reelle") or source.get("date_fin")),
        ("heure_fin_reelle", _real_time_text, source.get("heure_fin_reelle")),
    )
    for key, normalize, current in comparisons:
        if key in values and normalize(values.get(key)) != normalize(current):
            return True
    return False


def essai_real_changed(row: Any, fields: dict[str, Any] | None) -> bool:
    source = fields if isinstance(fields, dict) else {}
    incoming: dict[str, Any] = {}
    if "date_debut" in source or "date_debut_reelle" in source:
        incoming["date_feuille"] = source.get("date_debut_reelle", source.get("date_debut"))
    if "date_fin" in source or "date_fin_reelle" in source:
        incoming["date_fin_reelle"] = source.get("date_fin_reelle", source.get("date_fin"))
    if "heure_debut_reelle" in source:
        incoming["heure_debut_reelle"] = source.get("heure_debut_reelle")
    if "heure_fin_reelle" in source:
        incoming["heure_fin_reelle"] = source.get("heure_fin_reelle")
    return feuille_real_changed(row, incoming)


def hydrate_program(row: dict[str, Any] | None) -> dict[str, str]:
    source = row if isinstance(row, dict) else {}
    return {
        "date_prevue": iso_date(source.get("date_debut_prevue") or source.get("date_prevue") or source.get("date_intervention")),
        "date_fin_prevue": iso_date(source.get("date_fin_prevue") or source.get("date_fin")),
        "heure_debut": iso_time(source.get("heure_debut_prevue") or source.get("heure_debut")),
        "heure_fin": iso_time(source.get("heure_fin_prevue") or source.get("heure_fin")),
    }


def hydrate_real(row: dict[str, Any] | None) -> dict[str, str]:
    source = row if isinstance(row, dict) else {}
    return {
        "date_debut_reelle": iso_date(source.get("date_debut_reelle") or source.get("date_feuille") or source.get("date_debut") or source.get("date_essai")),
        "heure_debut_reelle": iso_time(source.get("heure_debut_reelle")),
        "date_fin_reelle": iso_date(source.get("date_fin_reelle") or source.get("date_fin")),
        "heure_fin_reelle": iso_time(source.get("heure_fin_reelle")),
    }


def persist_feuille_temporal(conn, feuille_id: int, values: dict[str, Any]) -> None:
    columns = []
    params: list[object] = []
    mapping = {
        "date_prevue": ("date_debut_prevue", bind_date),
        "date_debut_prevue": ("date_debut_prevue", bind_date),
        "date_fin_prevue": ("date_fin_prevue", bind_date),
        "heure_debut": ("heure_debut_prevue", bind_time),
        "heure_debut_prevue": ("heure_debut_prevue", bind_time),
        "heure_fin": ("heure_fin_prevue", bind_time),
        "heure_fin_prevue": ("heure_fin_prevue", bind_time),
        "date_feuille": ("date_debut_reelle", bind_date),
        "date_essai": ("date_debut_reelle", bind_date),
        "date_debut_reelle": ("date_debut_reelle", bind_date),
        "heure_debut_reelle": ("heure_debut_reelle", bind_time),
        "date_fin_reelle": ("date_fin_reelle", bind_date),
        "heure_fin_reelle": ("heure_fin_reelle", bind_time),
    }
    used = set()
    real_raw = values.get("date_debut_reelle", values.get("date_feuille", values.get("date_essai")))
    real_period = parse_period(real_raw) if real_raw not in (None, "") else None
    for key, (column, binder) in mapping.items():
        if key not in values or column in used:
            continue
        columns.append(f"{column} = ?")
        params.append(binder(values.get(key)))
        used.add(column)
    if real_period and real_period.get("end") and not values.get("date_fin_reelle"):
        if "date_fin_reelle = ?" in columns:
            params[columns.index("date_fin_reelle = ?")] = real_period["end"]
        else:
            columns.append("date_fin_reelle = ?")
            params.append(real_period["end"])
        used.add("date_fin_reelle")
        values = dict(values)
        values["date_fin_reelle"] = real_period["end"]
    if not columns:
        return
    start = values.get("date_debut_reelle", values.get("date_feuille", values.get("date_essai")))
    end = values.get("date_fin_reelle")
    if "date_fin_reelle" in values or "date_debut_reelle" in values or "date_feuille" in values or "date_essai" in values:
        current = conn.execute(
            "SELECT date_debut_reelle, date_fin_reelle, heure_debut_reelle, heure_fin_reelle FROM feuilles_terrain WHERE id = ?",
            (int(feuille_id),),
        ).fetchone()
        next_start = start if start is not None else (current["date_debut_reelle"] if current else None)
        next_end = end if "date_fin_reelle" in values else (current["date_fin_reelle"] if current else None)
        if next_end and next_start and as_date(next_end) and as_date(next_start) and as_date(next_end) < as_date(next_start):
            next_end = None
            if "date_fin_reelle = ?" in columns:
                params[columns.index("date_fin_reelle = ?")] = None
            else:
                columns.append("date_fin_reelle = ?")
                params.append(None)
        assert_period(
            next_start,
            next_end,
            values.get("heure_debut_reelle", current["heure_debut_reelle"] if current else None),
            values.get("heure_fin_reelle", current["heure_fin_reelle"] if current else None),
        )
    conn.execute(
        f"UPDATE feuilles_terrain SET {', '.join(columns)} WHERE id = ?",
        params + [int(feuille_id)],
    )


def persist_intervention_real(conn, intervention_id: int, values: dict[str, Any]) -> None:
    mapping = {
        "date_debut_reelle": bind_date,
        "heure_debut_reelle": bind_time,
        "date_fin_reelle": bind_date,
        "heure_fin_reelle": bind_time,
    }
    columns = []
    params: list[object] = []
    for key, binder in mapping.items():
        if key not in values:
            continue
        columns.append(f"{key} = ?")
        params.append(binder(values.get(key)))
    if not columns:
        return
    current = conn.execute(
        """
        SELECT date_debut_reelle, date_fin_reelle, heure_debut_reelle, heure_fin_reelle
        FROM interventions WHERE id = ?
        """,
        (int(intervention_id),),
    ).fetchone()
    next_start = values.get("date_debut_reelle", current["date_debut_reelle"] if current else None)
    next_end = values.get("date_fin_reelle", current["date_fin_reelle"] if current else None)
    if "date_fin_reelle" not in values and next_end and next_start and as_date(next_end) and as_date(next_start) and as_date(next_end) < as_date(next_start):
        next_end = None
        columns.append("date_fin_reelle = ?")
        params.append(None)
    assert_period(
        next_start,
        next_end,
        values.get("heure_debut_reelle", current["heure_debut_reelle"] if current else None),
        values.get("heure_fin_reelle", current["heure_fin_reelle"] if current else None),
    )
    conn.execute(
        f"UPDATE interventions SET {', '.join(columns)} WHERE id = ?",
        params + [int(intervention_id)],
    )


def persist_essai_temporal(conn, essai_id: int, values: dict[str, Any]) -> None:
    mapping = {
        "date_prevue": ("date_debut_prevue", bind_date),
        "date_debut_prevue": ("date_debut_prevue", bind_date),
        "date_fin_prevue": ("date_fin_prevue", bind_date),
        "heure_debut": ("heure_debut_prevue", bind_time),
        "heure_fin": ("heure_fin_prevue", bind_time),
        "date_debut": ("date_debut_reelle", bind_date),
        "date_debut_reelle": ("date_debut_reelle", bind_date),
        "date_fin": ("date_fin_reelle", bind_date),
        "date_fin_reelle": ("date_fin_reelle", bind_date),
        "heure_debut_reelle": ("heure_debut_reelle", bind_time),
        "heure_fin_reelle": ("heure_fin_reelle", bind_time),
    }
    columns = []
    params: list[object] = []
    used = set()
    for key, (column, binder) in mapping.items():
        if key not in values or column in used:
            continue
        columns.append(f"{column} = ?")
        params.append(binder(values.get(key)))
        used.add(column)
    if not columns:
        return
    current = conn.execute(
        """
        SELECT date_debut_reelle, date_fin_reelle, heure_debut_reelle, heure_fin_reelle,
               date_debut_prevue, date_fin_prevue, heure_debut_prevue, heure_fin_prevue
        FROM essais WHERE id = ?
        """,
        (int(essai_id),),
    ).fetchone()
    if any(key in values for key in ("date_debut", "date_debut_reelle", "date_fin", "date_fin_reelle", "heure_debut_reelle", "heure_fin_reelle")):
        next_start = values.get("date_debut_reelle", values.get("date_debut", current["date_debut_reelle"] if current else None))
        next_end = values.get("date_fin_reelle", values.get("date_fin", current["date_fin_reelle"] if current else None))
        if "date_fin" not in values and "date_fin_reelle" not in values and next_end and next_start and as_date(next_end) and as_date(next_start) and as_date(next_end) < as_date(next_start):
            next_end = None
            columns.append("date_fin_reelle = ?")
            params.append(None)
        assert_period(
            next_start,
            next_end,
            values.get("heure_debut_reelle", current["heure_debut_reelle"] if current else None),
            values.get("heure_fin_reelle", current["heure_fin_reelle"] if current else None),
        )
    if any(key in values for key in ("date_prevue", "date_debut_prevue", "date_fin_prevue", "heure_debut", "heure_fin")):
        assert_period(
            values.get("date_debut_prevue", values.get("date_prevue", current["date_debut_prevue"] if current else None)),
            values.get("date_fin_prevue", current["date_fin_prevue"] if current else None),
            values.get("heure_debut", current["heure_debut_prevue"] if current else None),
            values.get("heure_fin", current["heure_fin_prevue"] if current else None),
        )
    conn.execute(
        f"UPDATE essais SET {', '.join(columns)} WHERE id = ?",
        params + [int(essai_id)],
    )


def period_from_raw(value: object) -> tuple[date | None, date | None, bool]:
    parsed = parse_period(value)
    return parsed["start"], parsed["end"], bool(parsed["ambiguous"])
