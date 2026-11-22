"""Verdict unique : ce matériel est-il utilisable ?

Les feuilles d'essais ne portent pas cette règle. Elles pourront appeler ce service.
"""
from __future__ import annotations

from app.services.metrology_frequency import MODE_BEFORE_USE, fold_text
from app.services.metrology_status import (
    SITUATION_A_CONTROLER,
    SITUATION_A_ECHEANCE,
    SITUATION_CONFORME,
    SITUATION_DEPASSE,
    SITUATION_NON_APPLICABLE,
    SITUATION_NON_CONFORME,
    SITUATION_PLAN_A_CONFIGURER,
    SITUATION_RESULT_MISSING,
    SITUATION_SANS_CONTROLE,
    list_status,
)

VERDICT_USABLE = "Utilisable"
VERDICT_WARNING = "Utilisable avec avertissement"
VERDICT_BLOCKED = "Non utilisable"

_BLOCKING_SITUATIONS = {
    SITUATION_NON_CONFORME,
    SITUATION_DEPASSE,
    SITUATION_RESULT_MISSING,
    SITUATION_SANS_CONTROLE,
    SITUATION_PLAN_A_CONFIGURER,
}
_WARNING_SITUATIONS = {SITUATION_A_CONTROLER, SITUATION_A_ECHEANCE}
_SITUATION_RANK = {
    SITUATION_NON_CONFORME: 1,
    SITUATION_DEPASSE: 2,
    SITUATION_RESULT_MISSING: 3,
    SITUATION_SANS_CONTROLE: 4,
    SITUATION_PLAN_A_CONFIGURER: 5,
    SITUATION_A_CONTROLER: 6,
    SITUATION_A_ECHEANCE: 7,
    SITUATION_CONFORME: 8,
    SITUATION_NON_APPLICABLE: 9,
}


def normalize_equipment_status(value: str | None) -> str:
    raw = fold_text(value or "")
    if not raw:
        return "En service"
    if raw in {"hs", "hors service", "hors-service"}:
        return "Hors service"
    if raw in {"reforme", "reformé"}:
        return "Réformé"
    if raw in {"archive", "archivé"}:
        return "Archivé"
    if raw in {"en maintenance", "maintenance"}:
        return "En maintenance"
    if raw in {"en service", "active", "actif"}:
        return "En service"
    return str(value or "").strip()


def _unavailable(status: str) -> bool:
    return status in {"Hors service", "Réformé", "Archivé", "En maintenance"}


def _french_day(value) -> str:
    text = str(value or "").strip()[:10]
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return f"{text[8:10]}/{text[5:7]}/{text[0:4]}"
    return ""


def _result_missing_reason(row: dict) -> str:
    control = str(row.get("control_type") or "Contrôle").strip() or "Contrôle"
    performed = _french_day(row.get("last_performed_on"))
    if performed:
        return f"{control} réalisé le {performed} - résultat de conformité non renseigné"
    return f"{control} réalisé - résultat de conformité non renseigné"


def _control_name(control_type: str | None) -> str:
    text = str(control_type or "").strip()
    return text[:1].lower() + text[1:] if text else "contrôle"


def _blocking_text(row: dict) -> str:
    control = _control_name(row.get("control_type"))
    situation = row.get("metrology_situation")
    days = row.get("days_until_due")
    if situation == SITUATION_DEPASSE and days is not None:
        return f"Non utilisable - {control} dépassé depuis {abs(int(days))} jours"
    if situation == SITUATION_NON_CONFORME:
        return f"Non utilisable - {control} non conforme"
    if situation == SITUATION_RESULT_MISSING:
        return _result_missing_reason(row)
    if situation == SITUATION_SANS_CONTROLE:
        return f"Non utilisable - {control} sans contrôle"
    if situation == SITUATION_PLAN_A_CONFIGURER:
        return "Non utilisable - plan métrologique à configurer"
    return f"Non utilisable - {control} {str(situation or '').lower()}"


def _warning_text(row: dict) -> str:
    control = _control_name(row.get("control_type"))
    days = row.get("days_until_due")
    if row.get("metrology_situation") == SITUATION_A_ECHEANCE and days is not None:
        return f"Utilisable - {control} à échéance dans {int(days)} jours"
    if row.get("metrology_situation") == SITUATION_A_CONTROLER and days is not None:
        return f"Utilisable - {control} à contrôler dans {int(days)} jours"
    if row.get("metrology_situation") == SITUATION_A_CONTROLER:
        return f"Utilisable - {control} à contrôler"
    return f"Utilisable - {control} à échéance"


def _periodic_rows(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row.get("frequency_mode") != MODE_BEFORE_USE]


def _before_use_payload(row) -> dict:
    control = str(row["control_type"] or "").strip() or "Contrôle"
    frequency = str(row["frequency_text"] or "").strip()
    method = str(row["usage_instructions"] or row["control_method"] or "").strip()
    equipment_type = fold_text(row["equipment_type"])
    folded = fold_text(f"{control} {frequency} {method}")
    if "tamis" in equipment_type and "visuel" in folded:
        description = "Contrôle visuel du tamis requis avant utilisation"
    elif frequency:
        description = frequency
    else:
        description = f"{control} requis avant utilisation"
    rule_id = row["reference_rule_id"] if "reference_rule_id" in row.keys() else None
    return {
        "plan_id": int(row["id"]),
        "reference_rule_id": int(rule_id) if rule_id is not None else None,
        "rule": frequency or control,
        "control_type": control,
        "description": description,
        "method": method or frequency,
    }


def required_before_use_index(conn) -> dict[int, list[dict]]:
    """Une seule lecture pour tout le parc. Les sélecteurs d'essais ne refont pas la requête."""
    rows = conn.execute(
        """SELECT p.id, p.equipment_id, p.reference_rule_id, p.control_type, p.frequency_text,
                  p.frequency_mode, p.control_method, p.usage_instructions, e.equipment_type
           FROM qualite_metrology_plan p
           JOIN qualite_equipment e ON e.id = p.equipment_id
           WHERE p.active = 1 AND p.frequency_mode = ?""",
        [MODE_BEFORE_USE],
    ).fetchall()
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        grouped.setdefault(int(row["equipment_id"]), []).append(_before_use_payload(row))
    return grouped


def required_before_use_checks(conn, equipment_id: int) -> list[dict]:
    """Exigences à satisfaire pour une utilisation, sans situation calendaire."""
    return required_before_use_index(conn).get(int(equipment_id), [])


def summarize_status_rows(rows: list[dict]) -> dict | None:
    """Même verdict pour une fiche et pour un lot de sélecteurs."""
    if not rows:
        return None
    periodic = _periodic_rows(rows)
    source = periodic or rows
    status = normalize_equipment_status(source[0].get("equipment_status"))
    required = bool(source[0].get("metrology_required"))
    ordered = sorted(source, key=lambda row: _SITUATION_RANK.get(row.get("metrology_situation"), 99))
    situation = ordered[0].get("metrology_situation") or ""
    blocking = []
    warnings = []
    if _unavailable(status):
        blocking.append(f"Non utilisable - matériel {status.lower()}")
    if required:
        for row in ordered:
            current = row.get("metrology_situation")
            if current in _BLOCKING_SITUATIONS:
                blocking.append(_blocking_text(row))
            elif current in _WARNING_SITUATIONS:
                warnings.append(_warning_text(row))
    if blocking:
        verdict = VERDICT_BLOCKED
    elif warnings:
        verdict = VERDICT_WARNING
    else:
        verdict = VERDICT_USABLE
    focus = next((row for row in ordered if row.get("days_until_due") is not None), ordered[0])
    return {
        "equipment_id": int(rows[0]["equipment_id"]),
        "verdict": verdict,
        "equipment_status": status,
        "metrology_required": required,
        "metrology_situation": situation,
        "blocking_reasons": blocking,
        "warnings": warnings,
        "valid_until": focus.get("last_valid_until"),
        "days_until_due": focus.get("days_until_due"),
        "rules": ordered,
    }


def assess_equipment(conn, equipment_id: int) -> dict | None:
    rows = list_status(
        conn,
        equipment_id=int(equipment_id),
        include_inactive=True,
        include_not_applicable=True,
    )
    summary = summarize_status_rows(rows)
    if summary is None:
        return None
    summary.pop("rules", None)
    from app.services.equipment_life import apply_life_blocks, life_blocking_index

    apply_life_blocks(summary, life_blocking_index(conn).get(int(equipment_id), []))
    summary["required_before_use_checks"] = required_before_use_checks(conn, equipment_id)
    return summary
