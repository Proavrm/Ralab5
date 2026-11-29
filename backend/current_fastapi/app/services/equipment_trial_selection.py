"""Candidats matériel pour les feuilles d'essais.

Un seul passage sur le parc. Le type matériel prime.
Un mot-clé historique ne sert que si le type est encore vide.
"""
from __future__ import annotations

import re
from datetime import date

from app.services.equipment_usability import (
    VERDICT_BLOCKED,
    VERDICT_USABLE,
    VERDICT_WARNING,
    required_before_use_index,
    summarize_status_rows,
)
from app.services.lab_geo_catalog import normalize_labo_code
from app.services.equipment_control_nature import control_nature
from app.services.metrology_control_compatibility import FAMILY_CALIBRATION, control_family
from app.services.metrology_frequency import fold_text
from app.services.metrology_status import list_status

ROLES = {
    "gammadensimetre": {
        "types": ("gammadensimetre",),
        "terms": ("gamma", "gammadens", "densim", "pqi", "troxler", "nucleaire"),
    },
    "moule": {
        "types": ("moule proctor", "moule cbr"),
        "terms": ("moule",),
        "technical": ("m_tare", "volume_cm3"),
    },
    "anneau": {
        "types": ("anneau dynamometrique", "comparateur"),
        "terms": ("anneau", "capteur", "dynamometre", "comparateur"),
        "technical": ("facteur_k",),
    },
    "sondage": {
        "types": ("carotteuse",),
        "terms": ("carotte", "carotier", "carottage", "foreuse", "couronne", "sondage", "sondeuse", "perceuse"),
    },
    "balance": {
        "types": ("balance",),
        "terms": ("balance",),
        "technical": ("division", "precision", "capacite"),
    },
    "etuve": {
        "types": ("etuve",),
        "terms": ("etuve",),
    },
    "thermometre": {
        "types": ("thermometre",),
        "terms": ("thermometre",),
    },
    "comparateur": {
        "types": ("comparateur",),
        "terms": ("comparateur",),
        "technical": ("division", "precision"),
    },
    "pied_coulisse": {
        "types": ("pied a coulisse",),
        "terms": ("pied a coulisse",),
        "technical": ("division", "precision"),
    },
    "presse": {
        "types": ("presse",),
        "terms": ("presse",),
    },
    "penetrometre": {
        "types": ("penetrometre",),
        "terms": ("penetrometre",),
    },
    "plaque_dynamique": {
        "types": ("dynaplaque",),
        "terms": ("dynaplaque",),
    },
    # La plaque dynamique légère (PDL) reste hors de ce rôle.
    "plaque_statique": {
        "types": ("plaque de portance", "plaque de chargement"),
        "terms": ("plaque de portance", "plaque de chargement"),
    },
    "westergaard": {
        "types": ("westergaard",),
        "terms": ("westergaard",),
    },
    "macrotexture": {
        "types": ("macrotexture", "essai a la tache"),
        "terms": ("macrotexture", "tache de sable", "billes de verre"),
    },
    "tamis_toile": {
        "types": ("tamis toile metallique",),
        "terms": ("toile metallique",),
    },
    "tamis_tole": {
        "types": ("tamis tole perforee",),
        "terms": ("tole perforee",),
    },
    "tamis_granulometrie": {
        "types": ("tamis toile metallique", "tamis tole perforee"),
        "terms": (),
        "legacy": False,
    },
}

_OPENING_ABSENT = "Ouverture non renseignée"
_FRAME_ABSENT = "Diamètre non renseigné"
_MEASURE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(µm|μm|um|mm)")
_NAMED_OPENING = re.compile(r"ouv\.?\s*:?\s*(\d+(?:[.,]\d+)?)\s*(µm|μm|um|mm)")
_FRAME_LABEL = re.compile(r"tamis (\d+(?:[.,]\d+)?) mm")
_HEIGHT_PREFIX = re.compile(r"(?:^|[^a-z])h\s*:?\s*$")

_VERDICT_ORDER = {VERDICT_USABLE: 0, VERDICT_WARNING: 1, VERDICT_BLOCKED: 2}


def _blank(value) -> str:
    return str(value or "").strip()


def _matches(role: str, row) -> tuple[bool, str]:
    spec = ROLES[role]
    folded_type = fold_text(row["equipment_type"])
    if folded_type:
        if any(folded_type == token or folded_type.startswith(token + " ") for token in spec["types"]):
            return True, "type"
        return False, ""
    if spec.get("legacy") is False:
        return False, ""
    technical = spec.get("technical") or ()
    if any(row[name] is not None for name in technical):
        return True, "legacy"
    searchable = fold_text(" ".join(_blank(row[name]) for name in ("code", "label", "domain", "serial_number", "notes")))
    if any(fold_text(term) in searchable for term in spec["terms"]):
        return True, "legacy"
    return False, ""


def _to_mm(raw_number: str, unit: str) -> float:
    value = float(raw_number.replace(",", "."))
    if unit in {"µm", "μm", "um"}:
        return value / 1000.0
    return value


def _display_unit(unit: str) -> str:
    return "µm" if unit in {"µm", "μm", "um"} else "mm"


def sieve_trace(label: str, notes: str, equipment_type: str) -> dict:
    """Ouverture lue dans la note, diamètre lu dans la désignation.

    Une hauteur H n'est pas une ouverture. Le code matériel n'est pas interprété.
    """
    folded_type = fold_text(equipment_type)
    if folded_type.startswith("tamis toile"):
        family = "Toile métallique"
    elif folded_type.startswith("tamis tole"):
        family = "Tôle perforée"
    else:
        family = _blank(equipment_type)
    folded_notes = fold_text(notes)
    named = list(_NAMED_OPENING.finditer(folded_notes))
    chosen = named[0] if len(named) == 1 else None
    if not named:
        measures = []
        for match in _MEASURE.finditer(folded_notes):
            prefix = folded_notes[max(0, match.start() - 8):match.start()]
            if _HEIGHT_PREFIX.search(prefix):
                continue
            measures.append(match)
        chosen = measures[0] if len(measures) == 1 else None
    if chosen is None:
        opening_mm = None
        opening_display = _OPENING_ABSENT
        opening_origin = "absente"
    else:
        opening_mm = _to_mm(chosen.group(1), chosen.group(2))
        opening_display = f"{chosen.group(1)} {_display_unit(chosen.group(2))}"
        opening_origin = "note"
    frame = _FRAME_LABEL.fullmatch(fold_text(label))
    if frame is None:
        frame_mm = None
        frame_display = _FRAME_ABSENT
        frame_origin = "absente"
    else:
        frame_mm = float(frame.group(1).replace(",", "."))
        frame_display = f"{frame.group(1)} mm"
        frame_origin = "designation"
    return {
        "family": family,
        "opening_mm": opening_mm,
        "opening_display": opening_display,
        "opening_origin": opening_origin,
        "frame_diameter_mm": frame_mm,
        "frame_diameter_display": frame_display,
        "frame_diameter_origin": frame_origin,
    }


def _calibration_date(rules: list[dict]) -> str:
    """Seule une opération d'étalonnage date le calibrage. Une vérification ne le remplace pas."""
    dated = []
    for rule in rules:
        if control_family(rule.get("control_type")) != FAMILY_CALIBRATION:
            continue
        performed = _blank(rule.get("last_performed_on"))
        if performed:
            dated.append(performed[:10])
    return max(dated) if dated else ""


def _short_warning(text: str) -> str:
    raw = text.replace("Utilisable - ", "")
    raw = raw.replace(" jours", " j").replace(" jour", " j")
    if "à échéance dans" in raw:
        return "À échéance dans " + raw.split("à échéance dans", 1)[1].strip()
    if "à contrôler dans" in raw:
        return "À contrôler dans " + raw.split("à contrôler dans", 1)[1].strip()
    if "à contrôler" in raw:
        return "À contrôler"
    return raw[:1].upper() + raw[1:] if raw else "Avertissement"


def _summary(code: str, label: str, verdict: str, warnings: list[str], blocking: list[str]) -> str:
    name = " - ".join(part for part in (code, label) if part)
    if verdict == VERDICT_USABLE:
        return f"{name} - Utilisable"
    if verdict == VERDICT_WARNING:
        return f"{name} - {_short_warning(warnings[0] if warnings else '')}"
    reason = (blocking[0] if blocking else "non utilisable").replace("Non utilisable - ", "")
    return f"{name} - Non utilisable : {reason}"


def _rule_snapshot(rule: dict) -> dict:
    control_type = rule.get("control_type") or ""
    return {
        "control_type": control_type,
        "nature": control_nature(control_type),
        "mode": rule.get("mode") or "",
        "situation": rule.get("metrology_situation") or "",
        "last_performed_on": rule.get("last_performed_on"),
        "valid_until": rule.get("last_valid_until"),
        "days_until_due": rule.get("days_until_due"),
        "operation_status": rule.get("last_operation_status"),
    }


def list_candidates(
    conn,
    role: str,
    on_date: date | None = None,
    labo_code: str | None = None,
    evaluation_scope: str | None = None,
) -> list[dict]:
    if role not in ROLES:
        raise ValueError("Rôle matériel inconnu.")
    scope = _blank(evaluation_scope).lower()
    if scope and scope not in {"reelle", "previsionnelle", "non_datee"}:
        raise ValueError("Portée d'évaluation inconnue.")
    required_labo = normalize_labo_code(labo_code)
    if not required_labo:
        raise ValueError("Laboratoire d'essai requis.")
    from app.services.equipment_effective_lab import effective_labo_code
    from app.services.equipment_life import apply_life_blocks, life_blocking_index
    from app.services.equipment_life_schema import ensure_equipment_life_schema

    ensure_equipment_life_schema(conn)
    life_blocks = life_blocking_index(conn)
    assessed = on_date or date.today()
    status_rows = list_status(
        conn,
        today=assessed,
        include_inactive=True,
        include_not_applicable=True,
    )
    grouped: dict[int, list] = {}
    for row in status_rows:
        grouped.setdefault(int(row["equipment_id"]), []).append(row)
    before_use = required_before_use_index(conn)
    equipment_rows = conn.execute(
        """SELECT id, code, label, equipment_type, serial_number, status, domain, notes, category,
                  labo_code, user_labo_code, m_tare, volume_cm3, facteur_k, capacite, sensibilite,
                  division, precision
           FROM qualite_equipment"""
    ).fetchall()
    candidates = []
    for equipment in equipment_rows:
        equipment_labo = effective_labo_code(
            equipment["labo_code"],
            equipment["user_labo_code"] if "user_labo_code" in equipment.keys() else None,
        )
        if not equipment_labo or equipment_labo != required_labo:
            continue
        matched, match = _matches(role, equipment)
        if not matched:
            continue
        rules = grouped.get(int(equipment["id"]), [])
        usability = summarize_status_rows(rules) if rules else None
        if usability is None:
            continue
        apply_life_blocks(usability, life_blocks.get(int(equipment["id"]), []))
        ordered_rules = usability.pop("rules")
        technical = {
            "m_tare": equipment["m_tare"],
            "volume_cm3": equipment["volume_cm3"],
            "facteur_k": equipment["facteur_k"],
            "capacite": equipment["capacite"],
            "sensibilite": equipment["sensibilite"],
            "division": equipment["division"],
            "precision": equipment["precision"],
        }
        calibration = _calibration_date(ordered_rules)
        trace = sieve_trace(equipment["label"], equipment["notes"], equipment["equipment_type"]) if role.startswith("tamis") else {}
        snapshot = {
            "equipment_id": int(equipment["id"]),
            "code": equipment["code"] or "",
            "label": equipment["label"] or "",
            "equipment_type": equipment["equipment_type"] or "",
            "serial_number": equipment["serial_number"] or "",
            "labo_code": equipment_labo,
            "equipment_status": usability["equipment_status"],
            "metrology_required": usability["metrology_required"],
            "verdict": usability["verdict"],
            "metrology_situation": usability["metrology_situation"],
            "last_calibration_on": calibration or None,
            "valid_until": usability["valid_until"],
            "days_until_due": usability["days_until_due"],
            "assessed_on": assessed.isoformat(),
            **({"evaluation_scope": scope} if scope else {}),
            "blocking_reasons": list(usability["blocking_reasons"]),
            "warnings": list(usability["warnings"]),
            "required_before_use_checks": list(before_use.get(int(equipment["id"]), [])),
            "rules": [_rule_snapshot(rule) for rule in ordered_rules],
            "technical": technical,
            **trace,
        }
        summary = _summary(
            equipment["code"] or "",
            equipment["label"] or "",
            usability["verdict"],
            usability["warnings"],
            usability["blocking_reasons"],
        )
        if trace:
            identity = " — ".join(part for part in (
                equipment["code"] or "",
                trace.get("family") or "",
                trace.get("opening_display") or "",
                f"cadre {trace.get('frame_diameter_display')}" if trace.get("frame_diameter_mm") is not None else "",
            ) if part)
            tail = summary.split(" - ", 2)[-1] if " - " in summary else summary
            summary = f"{identity} — {tail}"
        candidates.append({
            "equipment_id": int(equipment["id"]),
            "code": equipment["code"] or "",
            "label": equipment["label"] or "",
            "equipment_type": equipment["equipment_type"] or "",
            "serial_number": equipment["serial_number"] or "",
            "labo_code": equipment_labo,
            "domain": equipment["domain"] or "",
            "equipment_status": usability["equipment_status"],
            "metrology_required": usability["metrology_required"],
            "verdict": usability["verdict"],
            "metrology_situation": usability["metrology_situation"],
            "valid_until": usability["valid_until"],
            "days_until_due": usability["days_until_due"],
            "blocking_reasons": usability["blocking_reasons"],
            "warnings": usability["warnings"],
            "selectable": usability["verdict"] != VERDICT_BLOCKED,
            "match": match,
            "calibration_date": calibration,
            "summary": summary,
            "technical": technical,
            "snapshot": snapshot,
            **trace,
        })
    candidates.sort(key=lambda item: (_VERDICT_ORDER.get(item["verdict"], 9), item["code"]))
    return candidates
