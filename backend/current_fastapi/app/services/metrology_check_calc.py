"""Calculs de vérification limités à une liste d'opérations connues.

Aucune formule texte n'est évaluée par eval. Une expression inconnue est refusée.
"""
from __future__ import annotations

import json
import re
from typing import Optional

OPS = (
    "average",
    "difference",
    "ratio",
    "absolute_deviation",
    "sum",
    "subtraction",
    "previous",
    "cumulative",
    "min",
    "max",
    "count_conform",
    "count_non_conform",
    "gap_from_previous",
    "dose_series",
    "reading_or_difference",
)
RESULT_KINDS = ("numeric", "yes_no", "conform", "text", "observation", "choice", "calculated")
CONCLUSIONS = ("conforme", "non_conforme", "a_completer")
CONFORMITY_SCOPES = ("value", "each_measure")
COUNT_MODES = ("fixed", "parameter", "session")

_CALL = re.compile(
    r"^(moyenne|difference|rapport|ecart|somme|soustraction)\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)$",
    re.IGNORECASE,
)
_ONE = re.compile(
    r"^(precedent|cumul|compte_nc|compte_c)\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)$",
    re.IGNORECASE,
)
_THREE = re.compile(
    r"^ecart_precedent\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)$",
    re.IGNORECASE,
)
_OP_NAMES = {
    "moyenne": "average",
    "difference": "difference",
    "rapport": "ratio",
    "ecart": "absolute_deviation",
    "somme": "sum",
    "soustraction": "subtraction",
    "precedent": "previous",
    "cumul": "cumulative",
    "compte_nc": "count_non_conform",
    "compte_c": "count_conform",
}
_FORMULA_HELP = (
    "Formule non reconnue. Opérations permises : moyenne, somme, min, max, soustraction, "
    "difference(a, b), rapport(a, b), ecart(a, b), somme(a, b), soustraction(a, b), "
    "precedent(a), cumul(a), compte_nc(a), compte_c(a), ecart_precedent(courant, base, precedent)."
)


class FormulaError(ValueError):
    pass


def parse_formula(text: Optional[str]) -> Optional[dict]:
    raw = str(text or "").strip()
    if not raw:
        return None
    lowered = raw.lower()
    if lowered in {"moyenne", "average"}:
        return {"op": "average"}
    if lowered in {"somme", "sum"}:
        return {"op": "sum"}
    if lowered in {"soustraction", "subtraction", "lecture_ou_difference"}:
        return {"op": "subtraction" if lowered != "lecture_ou_difference" else "reading_or_difference"}
    if lowered in {"ecart_nominal"}:
        return {"op": "absolute_deviation", "against": "nominal"}
    if lowered in {"min", "max"}:
        return {"op": lowered}
    match = _CALL.fullmatch(raw)
    if match:
        return {"op": _OP_NAMES[match.group(1).lower()], "left": match.group(2), "right": match.group(3)}
    match = _ONE.fullmatch(raw)
    if match:
        op = _OP_NAMES[match.group(1).lower()]
        if op in {"count_conform", "count_non_conform"}:
            return {"op": op, "source": match.group(2)}
        return {"op": op, "item": match.group(2)}
    dose = re.fullmatch(
        r"^ecart_dose\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)$",
        raw,
        re.IGNORECASE,
    )
    if dose:
        return {"op": "dose_series", "current": dose.group(1), "baseline": dose.group(2)}
    match = _THREE.fullmatch(raw)
    if match:
        return {
            "op": "gap_from_previous",
            "current": match.group(1),
            "baseline": match.group(2),
            "previous": match.group(3),
        }
    raise FormulaError(_FORMULA_HELP)


def spec_from_method(method: Optional[str], formula: Optional[str] = None) -> Optional[dict]:
    if formula:
        return parse_formula(formula)
    name = str(method or "").strip().lower()
    if name in {"", "none", "aucune"}:
        return None
    if name in {"average", "moyenne"}:
        return {"op": "average"}
    if name in {"sum", "somme"}:
        return {"op": "sum"}
    if name in {"subtraction", "soustraction"}:
        return {"op": "subtraction"}
    if name in {"min", "max"}:
        return {"op": name}
    if name in OPS:
        raise FormulaError(_FORMULA_HELP)
    raise FormulaError("Méthode de calcul inconnue.")


def _numbers(measures: list[Optional[float]]) -> list[float]:
    return [value for value in measures if value is not None]


def _pair(spec: dict, values: dict[str, Optional[float]]) -> tuple[Optional[float], Optional[float]]:
    return values.get(spec.get("left")), values.get(spec.get("right"))


def compute_value(
    spec: Optional[dict],
    measures: list[Optional[float]],
    values: dict[str, Optional[float]],
    measure_flags: Optional[dict] = None,
    nominal: Optional[float] = None,
    measure_lists: Optional[dict] = None,
) -> Optional[float]:
    if not spec:
        numbers = _numbers(measures)
        return numbers[0] if len(numbers) == 1 else None
    op = spec.get("op")
    numbers = _numbers(measures)
    if op == "average":
        if not numbers:
            return None
        return sum(numbers) / len(numbers)
    if op == "sum":
        if spec.get("left") or spec.get("right"):
            left, right = _pair(spec, values)
            if left is None or right is None:
                return None
            return left + right
        if len(numbers) == 1:
            return numbers[0]
        if len(numbers) < 2:
            return None
        return sum(numbers)
    if op in {"subtraction", "reading_or_difference"}:
        if spec.get("left") or spec.get("right"):
            left, right = _pair(spec, values)
            if left is None or right is None:
                return None
            return left - right
        if op == "reading_or_difference" and len(numbers) >= 3:
            return sum(numbers) / len(numbers)
        if len(numbers) == 1:
            return numbers[0]
        if len(measures) < 2 or measures[0] is None or measures[1] is None:
            return None
        return measures[0] - measures[1]
    if op == "dose_series":
        gaps = dose_gaps(measures if spec.get("current") is None else None, spec, measure_lists or {})
        if spec.get("current"):
            own = (measure_lists or {}).get(spec.get("current")) or []
            gaps = dose_gaps(own, spec, measure_lists or {})
        ready = [gap for gap in gaps if gap is not None]
        if not ready or len(ready) != len(gaps):
            return None
        return max(abs(gap) for gap in ready)
    if op == "absolute_deviation" and spec.get("against") == "nominal":
        if not numbers or nominal is None:
            return None
        return abs(sum(numbers) / len(numbers) - nominal)
    if op in {"min", "max"}:
        if not numbers:
            return None
        return min(numbers) if op == "min" else max(numbers)
    if op == "previous":
        return values.get(spec.get("item"))
    if op == "cumulative":
        current = numbers[0] if numbers else values.get(spec.get("item"))
        if current is None:
            return None
        previous_key = spec.get("previous")
        if not previous_key:
            return current
        previous = values.get(previous_key)
        if previous is None:
            return None
        return previous + current
    if op == "gap_from_previous":
        current = values.get(spec.get("current"))
        baseline = values.get(spec.get("baseline"))
        if current is None or baseline is None:
            return None
        gap = current - baseline
        previous_key = spec.get("previous")
        if not previous_key:
            return gap
        previous = values.get(previous_key)
        if previous is None:
            return None
        return gap - previous
    if op in {"count_conform", "count_non_conform"}:
        flags = (measure_flags or {}).get(spec.get("source")) or []
        if not flags or any(flag is None for flag in flags):
            return None
        target = "conforme" if op == "count_conform" else "non_conforme"
        return float(sum(flag == target for flag in flags))
    left, right = _pair(spec, values)
    if left is None or right is None:
        return None
    if op == "difference":
        return left - right
    if op == "absolute_deviation":
        return abs(left - right)
    if op == "ratio":
        if right == 0:
            return None
        return left / right
    raise FormulaError("Opération de calcul inconnue.")


def dose_gaps(own: Optional[list], spec: dict, measure_lists: dict) -> list[Optional[float]]:
    """Écart de dose : première ligne masse − volume, puis (masse − volume) − masse précédente."""
    masses = list(own or [])
    volumes = list(measure_lists.get(spec.get("baseline")) or [])
    gaps: list[Optional[float]] = []
    for index, mass in enumerate(masses):
        volume = volumes[index] if index < len(volumes) else None
        if mass is None or volume is None:
            gaps.append(None)
            continue
        gap = mass - volume
        if index:
            previous = masses[index - 1]
            if previous is None:
                gaps.append(None)
                continue
            gap -= previous
        gaps.append(gap)
    return gaps


def missing_parameter_labels(definitions: list, parameters: list[dict]) -> list[str]:
    """Un paramètre de choix sans valeur empêche de calculer la conformité."""
    given = {str(row.get("parameter_key")): row for row in parameters or []}
    missing = []
    for definition in definitions or []:
        if definition.get("kind") != "choice":
            continue
        key = str(definition.get("key") or "")
        row = given.get(key) or {}
        if not str(row.get("text_value") or "").strip():
            missing.append(definition.get("label") or key or "paramètre")
    return missing


def expand_parameter_definitions(definitions: list, parameters: list[dict]) -> list[dict]:
    """Complète les paramètres d'un type (Normal / Modifié) sans écraser une valeur d'équipement."""
    given = {str(row.get("parameter_key")): row for row in parameters}
    chosen = ""
    for row in parameters:
        if row.get("text_value"):
            chosen = str(row.get("text_value"))
    expanded = [dict(row) for row in parameters]
    for definition in definitions or []:
        key = definition.get("key")
        if not key or key in given:
            continue
        variant = definition.get("variant_of")
        if variant:
            selector = given.get(variant) or {}
            selected = selector.get("text_value") or chosen
            value = (definition.get("values") or {}).get(selected)
            if value is None:
                continue
            expanded.append({
                "parameter_key": key,
                "numeric_value": value,
                "text_value": None,
                "unit": definition.get("unit"),
                "source_text": definition.get("source_text"),
            })
            continue
        if definition.get("default") is not None and definition.get("kind") != "choice":
            expanded.append({
                "parameter_key": key,
                "numeric_value": definition.get("default"),
                "text_value": None,
                "unit": definition.get("unit"),
                "source_text": definition.get("source_text"),
            })
    return expanded


def judge_conformity(
    value: Optional[float],
    *,
    auto: bool,
    low: Optional[float],
    high: Optional[float],
    low_inclusive: bool = True,
    high_inclusive: bool = True,
) -> Optional[str]:
    """Ne déduit une conformité que si le critère est automatique et borné."""
    if not auto or value is None:
        return None
    if low is None and high is None:
        return None
    if low is not None and (value < low or (not low_inclusive and value == low)):
        return "non_conforme"
    if high is not None and (value > high or (not high_inclusive and value == high)):
        return "non_conforme"
    return "conforme"


def resolve_conformity(
    computed: Optional[str],
    declared: Optional[str],
    override: Optional[str] = None,
    reason: Optional[str] = None,
) -> dict:
    """Ne remplace jamais silencieusement un calcul Non conforme par Conforme."""
    conflict = bool(computed and declared and computed != declared)
    if override:
        if override not in {"conforme", "non_conforme"}:
            raise FormulaError("La conformité retenue doit être Conforme ou Non conforme.")
        if not str(reason or "").strip():
            raise FormulaError("Une justification est requise pour retenir une conformité différente du calcul.")
        return {
            "computed_conformity": computed,
            "declared_conformity": declared,
            "final_conformity": override,
            "conformity_conflict": conflict,
            "conformity_override": override,
        }
    final = None if conflict else (computed or declared)
    return {
        "computed_conformity": computed,
        "declared_conformity": declared,
        "final_conformity": final,
        "conformity_conflict": conflict,
        "conformity_override": None,
    }


def overall_conclusion(items: list[dict], statuses: dict[str, Optional[str]]) -> str:
    missing = False
    failed = False
    for item in items:
        if not item.get("required", True):
            continue
        status = statuses.get(item.get("item_key"))
        if status == "non_conforme":
            failed = True
        elif status != "conforme":
            missing = True
    if failed:
        return "non_conforme"
    if missing:
        return "a_completer"
    return "conforme"


def propose_composite_split(label: str) -> Optional[list[str]]:
    """Propose deux critères. N'enregistre rien."""
    from app.services.metrology_frequency import fold_text
    folded = fold_text(label)
    if "nombre" in folded and "diametre" in folded:
        return ["Nombre de trous", "Diamètre des trous"]
    return None


def apply_equipment_parameters(items: list[dict], parameters: list[dict]) -> list[dict]:
    """Fige les nominaux d'un équipement dans une copie des critères."""
    by_key = {str(row.get("parameter_key")): row for row in parameters}
    resolved = []
    for item in items:
        copy = dict(item)
        bindings = item.get("parameter_bindings") or {}
        if isinstance(bindings, str):
            bindings = json.loads(bindings) if bindings else {}
        applied = []
        nominal = _as_float(copy.get("nominal_value"))
        if "nominal_value" in bindings:
            nominal, applied = _take_number(by_key, bindings["nominal_value"], applied)
            if nominal is not None:
                copy["nominal_value"] = str(nominal)
        if "tolerance_half" in bindings and nominal is not None:
            delta, applied = _take_number(by_key, bindings["tolerance_half"], applied)
            if delta is not None:
                copy["tolerance_min"] = nominal - delta
                copy["tolerance_max"] = nominal + delta
                copy["tolerance_operator"] = "+/-"
        if "tolerance_min" in bindings:
            low, applied = _take_number(by_key, bindings["tolerance_min"], applied)
            if low is not None:
                copy["tolerance_min"] = low
        if "tolerance_max" in bindings:
            high, applied = _take_number(by_key, bindings["tolerance_max"], applied)
            if high is not None:
                copy["tolerance_max"] = high
        mode = copy.get("measurement_count_mode") or "fixed"
        if mode == "parameter" and copy.get("measurement_count_parameter"):
            count, applied = _take_number(by_key, copy["measurement_count_parameter"], applied)
            if count is not None and count >= 1:
                copy["measurement_count"] = int(count)
        copy["applied_parameters"] = applied
        resolved.append(copy)
    return resolved


def _as_float(value) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _take_number(by_key: dict, key: str, applied: list) -> tuple[Optional[float], list]:
    row = by_key.get(key)
    if row is None:
        return None, applied
    number = row.get("numeric_value")
    if number is None:
        number = _as_float(row.get("text_value"))
    applied.append({
        "parameter_key": key,
        "numeric_value": number,
        "text_value": row.get("text_value"),
        "unit": row.get("unit"),
        "source_text": row.get("source_text"),
        "source_file": row.get("source_file"),
        "source_location": row.get("source_location"),
    })
    return (float(number) if number is not None else None), applied


def dumps_spec(spec: Optional[dict]) -> Optional[str]:
    if not spec:
        return None
    return json.dumps(spec, ensure_ascii=False)


def loads_spec(raw: Optional[str]) -> Optional[dict]:
    if not raw:
        return None
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("op") not in OPS:
        raise FormulaError("Spécification de calcul invalide.")
    return data
