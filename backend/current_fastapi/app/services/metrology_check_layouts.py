"""Lecture des constats réels. Aucune écriture, aucune correction des valeurs sources."""
from __future__ import annotations

import re
from typing import Optional

from openpyxl.utils import get_column_letter

from app.services.metrology_check_calc import judge_conformity, propose_composite_split
from app.services.metrology_frequency import fold_text
from app.services.metrology_tolerance import complete_with_nominal, parse_tolerance

_SKIP = ("cout installation", "devis", "feuil")
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
_AVG = re.compile(r"AVERAGE\(\s*([A-Z]+)(\d+)\s*:\s*([A-Z]+)(\d+)\s*\)", re.IGNORECASE)
_ADD = re.compile(r"^=\s*(-?\d+(?:[.,]\d+)?)\s*\+\s*(-?\d+(?:[.,]\d+)?)\s*$")
_SUB = re.compile(r"^=\s*(-?\d+(?:[.,]\d+)?)\s*-\s*(-?\d+(?:[.,]\d+)?)\s*$")


def sheet_cells(sheet) -> tuple[list[list[dict]], list[list[str]]]:
    found = []
    dense = []
    for row_index, row in enumerate(sheet.iter_rows(), start=1):
        cells = []
        dense_row = []
        for col_index, cell in enumerate(row, start=1):
            raw = getattr(cell, "value", None)
            dense_row.append(_text(raw) if raw is not None else "")
            if raw is None:
                continue
            formula = raw if isinstance(raw, str) and raw.startswith("=") else ""
            cells.append({
                "col": col_index,
                "row": row_index,
                "text": _text(raw),
                "formula": formula,
                "coord": f"{get_column_letter(col_index)}{row_index}",
            })
        dense.append(dense_row)
        if cells:
            found.append(cells)
    return found, dense


def recognize_sheet(name: str, rows: list[list[dict]]) -> Optional[dict]:
    folded_name = fold_text(name)
    if any(token in folded_name for token in _SKIP):
        return _empty(name, "ignoree", ["Feuille hors constat de vérification."])
    flat = [cell for row in rows for cell in row]
    blob = fold_text(" ".join(cell["text"] for cell in flat))
    if not flat:
        return _empty(name, "vide", ["Feuille vide."])
    if "iso 3310-2" in blob or "tamis en tole" in blob:
        return _tamis(name, flat)
    if "poutre de benkelman" in blob or "rapport moyen" in blob:
        return _benkelman(name, rows, flat)
    if "casagrande" in blob:
        return _lines(name, rows, flat, "casagrande")
    if "penetrometre" in blob:
        return _lines(name, rows, flat, "cone")
    if "distributeur de bleu" in blob:
        return _distributor(name, rows, flat)
    if "bac 0,25" in blob or "bac 0.25" in blob or "bac 0,25m2" in blob:
        return _bac(name, rows, flat)
    if "plaque de chargement" in blob:
        return _plaque(name, rows, flat)
    if _grid_header(rows):
        return None
    if _stacked_header(rows):
        return _stacked(name, rows, flat)
    if blob.strip() in {"plateau de gonflement", "regle a araser", "disque d espacement", "moule cbr corps fendu", "tamis"} or len(flat) < 8:
        return _empty(name, "sommaire", ["Feuille sommaire, sans grille de mesures."])
    return None


def _text(value) -> str:
    return re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()


def _empty(name: str, layout: str, unknown: list[str]) -> dict:
    return {
        "sheet": name,
        "layout": layout,
        "equipment_type": "",
        "equipment_code": "",
        "normative_references": [],
        "source_references": [],
        "parameters": [],
        "items": [],
        "means": [],
        "conditions": [],
        "calculations": [],
        "inconsistencies": [],
        "unknown_fields": unknown,
        "split_proposals": [],
    }


def _num(text: str) -> Optional[float]:
    if not text or (isinstance(text, str) and text.startswith("=")):
        return None
    match = _NUM.search(str(text).replace(" ", ""))
    if not match:
        return None
    return float(match.group(0).replace(",", "."))


def _declared(text: str) -> Optional[str]:
    folded = fold_text(text)
    if folded in {"conforme", "c", "ok"} or folded.startswith("tamis conforme"):
        return "conforme"
    if folded in {"non conforme", "non-conforme", "nc"} or "non conforme" in folded or "non-conforme" in folded:
        return "non_conforme"
    return None


def _context(flat: list[dict]) -> dict:
    by_row: dict[int, list[dict]] = {}
    for cell in flat:
        by_row.setdefault(cell["row"], []).append(cell)
    def after(needles: tuple[str, ...]) -> list[str]:
        found = []
        for row in by_row.values():
            ordered = sorted(row, key=lambda item: item["col"])
            for index, cell in enumerate(ordered):
                folded = fold_text(cell["text"])
                if any(needle in folded for needle in needles):
                    for follower in ordered[index + 1:]:
                        if follower["text"] and follower["text"] not in found:
                            found.append(follower["text"])
                    break
        return found
    code = ""
    for row in by_row.values():
        ordered = sorted(row, key=lambda item: item["col"])
        for index, cell in enumerate(ordered):
            folded = fold_text(cell["text"])
            if "identification" in folded and "serie" not in folded:
                for follower in ordered[index + 1:]:
                    follower_fold = fold_text(follower["text"])
                    if follower["text"] and "serie" not in follower_fold:
                        code = follower["text"]
                        break
                break
        if code:
            break
    if code.startswith("="):
        target = code[1:].upper()
        for cell in flat:
            if cell["coord"].upper() == target and not cell["text"].startswith("="):
                code = cell["text"]
                break
    kind = ""
    for value in after(("appareil verifie",)):
        kind = value
        break
    refs = []
    for value in after(("norme ou texte de reference", "norme ou texte")):
        if value not in {"-", "—"} and value not in refs:
            refs.append(value)
    row_ids = sorted(by_row)
    for index, row_id in enumerate(row_ids):
        if any("norme ou texte" in fold_text(cell["text"]) for cell in by_row[row_id]):
            if index + 1 < len(row_ids):
                for cell in by_row[row_ids[index + 1]]:
                    folded = fold_text(cell["text"])
                    if folded[:2] in {"nf", "en", "is", "xp"} or folded.startswith("fiche"):
                        if cell["text"] not in refs:
                            refs.append(cell["text"])
    means = [value for value in after(("moyens utilises", "moyens de mesures", "instrument de mesure")) if value]
    temps = []
    blob = fold_text(" ".join(cell["text"] for cell in flat[:40]))
    if "temperature" in blob:
        temps.append("température")
    if "intervenant" in blob or "operateur" in blob:
        temps.append("opérateur")
    return {
        "equipment_code": code,
        "equipment_type": kind,
        "source_references": refs,
        "means": means,
        "conditions": temps,
    }


def _item_from_values(label: str, tolerance_text: str, measures: list[dict], declared: Optional[str], nominal_hint: Optional[float] = None) -> dict:
    parsed = parse_tolerance(tolerance_text)
    if nominal_hint is not None:
        parsed = complete_with_nominal(parsed, nominal_hint)
    numbers = [row["value"] for row in measures if row.get("value") is not None]
    calculation = None
    value = None
    raw_measures = measures
    formula = next((row.get("formula") for row in measures if row.get("formula")), "")
    added = _ADD.match(formula or "")
    subtracted = _SUB.match(formula or "")
    if added:
        left = float(added.group(1).replace(",", "."))
        right = float(added.group(2).replace(",", "."))
        raw_measures = [
            {"value": left, "source": added.group(1), "formula": "", "location": measures[0].get("location", "")},
            {"value": right, "source": added.group(2), "formula": "", "location": measures[0].get("location", "")},
        ]
        numbers = [left, right]
        value = left + right
        calculation = "somme"
    elif subtracted:
        left = float(subtracted.group(1).replace(",", "."))
        right = float(subtracted.group(2).replace(",", "."))
        raw_measures = [
            {"value": left, "source": subtracted.group(1), "formula": "", "location": ""},
            {"value": right, "source": subtracted.group(2), "formula": "", "location": ""},
        ]
        numbers = [left, right]
        value = left - right
        calculation = "soustraction"
    elif len(numbers) > 1:
        value = sum(numbers) / len(numbers)
        calculation = "moyenne"
    elif len(numbers) == 1:
        value = numbers[0]
    computed = None
    if parsed["status"] == "parsed":
        computed = judge_conformity(
            value,
            auto=True,
            low=parsed["tolerance_min"],
            high=parsed["tolerance_max"],
            low_inclusive=parsed["low_inclusive"],
            high_inclusive=parsed["high_inclusive"],
        )
    alerts = []
    if parsed["status"] == "parsed" and calculation == "moyenne":
        for number in numbers:
            flag = judge_conformity(
                number, auto=True, low=parsed["tolerance_min"], high=parsed["tolerance_max"],
                low_inclusive=parsed["low_inclusive"], high_inclusive=parsed["high_inclusive"],
            )
            if flag == "non_conforme":
                alerts.append(number)
    conflict = bool(computed and declared and computed != declared)
    return {
        "label": label,
        "source_tolerance": tolerance_text,
        "tolerance_status": parsed["status"],
        "parsed": {
            "nominal": parsed["nominal"],
            "tolerance_min": parsed["tolerance_min"],
            "tolerance_max": parsed["tolerance_max"],
            "unit": parsed["unit"],
            "operator": parsed["operator"],
        } if parsed["status"] == "parsed" else None,
        "nominal_value": parsed["nominal"],
        "tolerance_min": parsed["tolerance_min"] if parsed["status"] == "parsed" else "",
        "tolerance_max": parsed["tolerance_max"] if parsed["status"] == "parsed" else "",
        "unit": parsed["unit"] or "",
        "measures": raw_measures,
        "measurement_count": len(raw_measures) or 1,
        "calculation": calculation,
        "calculation_method": calculation,
        "result_kind": "calculated" if calculation else "numeric",
        "numeric_value": value,
        "computed_conformity": computed,
        "declared_conformity": declared,
        "source_conformity": declared,
        "conflict": conflict,
        "measure_alerts": alerts,
        "source_formula": formula,
        "split_proposal": propose_composite_split(label),
        "parameters": [],
    }


def _grid_header(rows: list[list[dict]]) -> bool:
    for row in rows:
        folded = [fold_text(cell["text"]) for cell in row]
        measures = [item for item in folded if item.startswith("mesure ")]
        if len(measures) >= 2:
            return True
        if any(item.startswith("tolerance min") for item in folded) and any(item.startswith("tolerance max") for item in folded):
            return True
    return False


def _stacked_header(rows: list[list[dict]]) -> Optional[dict]:
    for row in rows:
        folded = [fold_text(cell["text"]) for cell in row]
        if any(item.startswith("tolerance") for item in folded) and any(
            item.startswith("valeur mesuree") or item.startswith("mesure") or item.startswith("conform")
            for item in folded
        ):
            return _map_header(row)
    return None


def _map_header(row: list[dict]) -> dict:
    headers = {}
    for cell in row:
        folded = fold_text(cell["text"])
        if folded.startswith("tolerance"):
            headers["tolerance"] = cell["col"]
        elif "theorique" in folded or folded == "valeur" or (folded.startswith("valeur ") and "mesuree" not in folded):
            headers["nominal"] = cell["col"]
        elif "mesuree" in folded or folded == "mesures" or folded.startswith("mesures "):
            headers["measure"] = cell["col"]
        elif folded.startswith("moyenne"):
            headers["average"] = cell["col"]
        elif folded.startswith("conform"):
            headers["conform"] = cell["col"]
        elif folded.startswith("surface"):
            headers["surface"] = cell["col"]
        elif any(folded.startswith(word) for word in ("caracteristique", "element", "partie", "designation", "controle")):
            headers.setdefault("label", cell["col"])
    headers["row"] = row[0]["row"]
    return headers


def _at(row: list[dict], col: Optional[int]) -> Optional[dict]:
    if col is None:
        return None
    for cell in row:
        if cell["col"] == col:
            return cell
    return None


def _stacked(name: str, rows: list[list[dict]], flat: list[dict]) -> dict:
    header = _stacked_header(rows)
    indexed = {row[0]["row"]: row for row in rows}
    items = []
    inconsistencies = []
    row_ids = sorted(indexed)
    start = header["row"]
    for row_id in row_ids:
        if row_id <= start:
            continue
        row = indexed[row_id]
        if any("observation" in fold_text(cell["text"]) for cell in row):
            break
        label_cell = _at(row, header.get("label"))
        tol_cell = _at(row, header.get("tolerance"))
        label = label_cell["text"] if label_cell else ""
        folded = fold_text(label)
        if folded.startswith("(") or folded in {"caracteristiques", "elements a mesurer", "elements du plateau a mesurer"}:
            continue
        tolerance = tol_cell["text"] if tol_cell else ""
        if fold_text(tolerance) in {"(mm)", "(g)", "(kg)", "(°)", "mm", "g", "kg"}:
            continue
        if not label and not tolerance:
            continue
        if label and not tolerance and not _num(label):
            continue
        measures = []
        measure_cell = _at(row, header.get("measure"))
        if measure_cell:
            measures.append(_measure(measure_cell))
        conform = _at(row, header.get("conform"))
        declared = _declared(conform["text"]) if conform else None
        nominal_cell = _at(row, header.get("nominal"))
        nominal_hint = _num(nominal_cell["text"]) if nominal_cell else None
        average = _at(row, header.get("average"))
        source_formula = average["formula"] if average and average["formula"] else ""
        extra_rows = []
        for follower_id in row_ids:
            if follower_id <= row_id:
                continue
            follower = indexed[follower_id]
            follower_label = _at(follower, header.get("label"))
            follower_tol = _at(follower, header.get("tolerance"))
            if (follower_label and follower_label["text"]) or (follower_tol and follower_tol["text"]):
                break
            if any("observation" in fold_text(cell["text"]) for cell in follower):
                break
            follower_measure = _at(follower, header.get("measure"))
            if follower_measure and (_num(follower_measure["text"]) is not None or follower_measure["formula"]):
                measures.append(_measure(follower_measure))
                extra_rows.append(follower_id)
            else:
                break
        item = _item_from_values(label or tolerance, tolerance, measures, declared, nominal_hint)
        if source_formula:
            item["source_formula"] = source_formula
            span = _AVG.search(source_formula)
            covered = [measure.get("row") for measure in measures if measure.get("row")]
            if span and covered and (min(covered) < int(span.group(2)) or max(covered) > int(span.group(4))):
                inconsistencies.append(f"{item['label']} : la formule source ne couvre pas toutes les mesures lues.")
                item["formula_gap"] = True
        if item["conflict"]:
            inconsistencies.append(
                f"{item['label']} : écart entre conformité calculée ({item['computed_conformity']}) "
                f"et conformité déclarée ({item['declared_conformity']})."
            )
        if item["measure_alerts"]:
            inconsistencies.append(f"{item['label']} : au moins une mesure brute est hors de la tolérance écrite.")
        if item["tolerance_status"] == "a_valider" and tolerance:
            inconsistencies.append(f"{item['label']} : tolérance à valider ({tolerance}).")
        if item["split_proposal"]:
            item["split_pending"] = True
        items.append(item)
    context = _context(flat)
    calculations = sorted({item["calculation"] for item in items if item["calculation"]})
    return {
        "sheet": name,
        "layout": "mesures_empilees",
        "equipment_type": context["equipment_type"],
        "equipment_code": context["equipment_code"],
        "normative_references": context["source_references"],
        "source_references": context["source_references"],
        "parameters": [
            {"parameter_key": item["label"], "numeric_value": item["nominal_value"], "source_text": item["source_tolerance"]}
            for item in items if item.get("nominal_value") is not None
        ],
        "items": items,
        "means": context["means"],
        "conditions": context["conditions"],
        "calculations": calculations,
        "inconsistencies": inconsistencies,
        "unknown_fields": [],
        "split_proposals": [item["split_proposal"] for item in items if item.get("split_proposal")],
    }


def _measure(cell: dict) -> dict:
    return {
        "value": _num(cell["text"]) if not cell["formula"] else None,
        "source": cell["text"],
        "formula": cell["formula"],
        "location": cell["coord"],
        "row": cell["row"],
    }


def _tamis(name: str, flat: list[dict]) -> dict:
    by_coord = {cell["coord"]: cell for cell in flat}
    def val(coord: str) -> str:
        cell = by_coord.get(coord)
        return cell["text"] if cell else ""
    hole = _num(val("P10"))
    tol = _num(val("P26"))
    pmin = _num(val("S34"))
    pmax = _num(val("Q34"))
    pnom_cell = by_coord.get("U34")
    pnom_formula = pnom_cell["formula"] if pnom_cell else ""
    pnom = None if pnom_formula else _num(val("U34"))
    holes = []
    pitches = []
    for cell in flat:
        if cell["row"] == 29 and cell["col"] >= 16 and _num(cell["text"]) is not None and not cell["formula"]:
            holes.append(_measure(cell))
        if cell["row"] == 37 and cell["col"] >= 16 and _num(cell["text"]) is not None and not cell["formula"]:
            pitches.append(_measure(cell))
    hole_flags = []
    if hole is not None and tol is not None:
        for measure in holes:
            hole_flags.append(judge_conformity(measure["value"], auto=True, low=hole - tol, high=hole + tol))
    pitch_flags = []
    for measure in pitches:
        pitch_flags.append(judge_conformity(measure["value"], auto=True, low=pmin, high=pmax))
    def series_status(flags):
        if not flags:
            return None
        if any(flag == "non_conforme" for flag in flags):
            return "non_conforme"
        if any(flag is None for flag in flags):
            return None
        return "conforme"
    declared = _declared(val("E63"))
    hole_computed = series_status(hole_flags)
    pitch_computed = series_status(pitch_flags)
    nc_holes = sum(flag == "non_conforme" for flag in hole_flags)
    nc_pitch = sum(flag == "non_conforme" for flag in pitch_flags)
    inconsistencies = []
    if hole_computed and declared and hole_computed != declared:
        inconsistencies.append("Trous : écart entre conformité calculée et conformité déclarée.")
    if pitch_computed and declared and pitch_computed != declared:
        inconsistencies.append("Entraxes : écart entre conformité calculée et conformité déclarée.")
    if pnom_formula:
        inconsistencies.append("Entraxe nominal : formule source, nominal non repris comme une valeur saisie.")
    parameters = [
        {"parameter_key": "ouverture_nominale", "numeric_value": hole, "unit": "mm", "source_text": val("P10"), "source_location": "P10"},
        {"parameter_key": "tolerance_trou", "numeric_value": tol, "unit": "mm", "source_text": val("P26"), "source_location": "P26"},
        {"parameter_key": "entraxe_nominal", "numeric_value": pnom, "source_text": val("U34"), "source_formula": pnom_formula, "source_location": "U34"},
        {"parameter_key": "entraxe_min", "numeric_value": pmin, "source_text": val("S34"), "source_location": "S34"},
        {"parameter_key": "entraxe_max", "numeric_value": pmax, "source_text": val("Q34"), "source_location": "Q34"},
        {"parameter_key": "nombre_mesures", "numeric_value": len(holes), "text_value": val("E28"), "source_location": "E28"},
    ]
    items = [
        {
            "label": "Ouverture des trous",
            "source_tolerance": f"{hole} +/- {tol}" if hole is not None and tol is not None else "",
            "tolerance_status": "parsed" if hole is not None and tol is not None else "a_valider",
            "parsed": {"nominal": hole, "tolerance_min": None if hole is None or tol is None else hole - tol, "tolerance_max": None if hole is None or tol is None else hole + tol, "unit": "mm", "operator": "+/-"},
            "nominal_value": hole,
            "tolerance_min": None if hole is None or tol is None else hole - tol,
            "tolerance_max": None if hole is None or tol is None else hole + tol,
            "unit": "mm",
            "measures": holes,
            "measurement_count": len(holes),
            "calculation": "compte_nc",
            "numeric_value": nc_holes,
            "computed_conformity": hole_computed,
            "declared_conformity": declared,
            "conflict": bool(hole_computed and declared and hole_computed != declared),
            "conformity_scope": "each_measure",
            "source_formula": "",
            "split_proposal": None,
        },
        {
            "label": "Entraxe",
            "source_tolerance": f"{pmin} à {pmax}" if pmin is not None and pmax is not None else "",
            "tolerance_status": "parsed" if pmin is not None and pmax is not None else "a_valider",
            "parsed": {"nominal": pnom, "tolerance_min": pmin, "tolerance_max": pmax, "unit": "mm", "operator": "a"},
            "nominal_value": pnom,
            "tolerance_min": pmin if pmin is not None else "",
            "tolerance_max": pmax if pmax is not None else "",
            "unit": "mm",
            "measures": pitches,
            "measurement_count": len(pitches),
            "calculation": "compte_nc",
            "numeric_value": nc_pitch,
            "computed_conformity": pitch_computed,
            "declared_conformity": declared,
            "conflict": bool(pitch_computed and declared and pitch_computed != declared),
            "conformity_scope": "each_measure",
            "source_formula": pnom_formula,
            "split_proposal": None,
        },
    ]
    return {
        "sheet": name,
        "layout": "tamis",
        "equipment_type": "Tamis à trous ≥ 4 mm",
        "equipment_code": val("P11"),
        "normative_references": ["ISO 3310-2"] if any(fold_text(cell["text"]) == "iso 3310-2" for cell in flat) else [],
        "source_references": [cell["text"] for cell in flat if fold_text(cell["text"]) == "iso 3310-2"],
        "parameters": parameters,
        "items": items,
        "means": [val("D17")] if val("D17") else [],
        "conditions": ["date", "opérateur"],
        "calculations": ["compte_nc"],
        "inconsistencies": inconsistencies,
        "unknown_fields": ["formules Excel de cumul partiel, non utilisées"],
        "split_proposals": [],
    }


def _benkelman(name: str, rows: list[list[dict]], flat: list[dict]) -> dict:
    context = _context(flat)
    items = []
    inconsistencies = []
    for row in rows:
        texts = [cell["text"] for cell in row]
        folded = fold_text(" ".join(texts))
        if folded.startswith("longueur "):
            label = row[0]["text"]
            numbers = [_num(cell["text"]) for cell in row[1:] if _num(cell["text"]) is not None]
            nominal = numbers[0] if numbers else None
            measure = numbers[1] if len(numbers) > 1 else None
            declared = None
            for cell in row:
                declared = _declared(cell["text"]) or declared
            items.append({
                "label": label,
                "source_tolerance": str(nominal) if nominal is not None else "",
                "tolerance_status": "a_valider",
                "parsed": None,
                "nominal_value": nominal,
                "tolerance_min": "",
                "tolerance_max": "",
                "unit": "mm",
                "measures": [{"value": measure, "source": str(measure), "formula": "", "location": ""}] if measure is not None else [],
                "measurement_count": 1,
                "calculation": None,
                "numeric_value": measure,
                "computed_conformity": None,
                "declared_conformity": declared,
                "conflict": False,
                "source_formula": "",
                "split_proposal": None,
                "group_key": "longueurs",
            })
            inconsistencies.append(f"{label} : la colonne tolérance contient un nominal sans bande. Tolérance à valider.")
    ratio_rows = [row for row in rows if row and row[0]["text"].strip() in {str(i) for i in range(1, 11)} and len(row) <= 3]
    filled = 0
    for row in rows:
        if fold_text(row[0]["text"]) in {str(i) for i in range(1, 11)}:
            if any(_num(cell["text"]) is not None for cell in row[1:]):
                filled += 1
    items.append({
        "label": "Rapport comparateur / cale",
        "source_tolerance": "0.02",
        "tolerance_status": "parsed",
        "parsed": {"nominal": 2, "tolerance_min": None, "tolerance_max": 0.02, "unit": None, "operator": "<="},
        "nominal_value": 2,
        "tolerance_min": "",
        "tolerance_max": 0.02,
        "unit": "",
        "measures": [],
        "measurement_count": 0,
        "calculation": "rapport",
        "numeric_value": None,
        "computed_conformity": None,
        "declared_conformity": None,
        "conflict": False,
        "source_formula": "",
        "split_proposal": None,
        "group_key": "rapport",
        "series_filled": filled,
    })
    if filled == 0:
        inconsistencies.append("Bloc rapport : séries vides, à compléter. Non déclaré conforme.")
    return {
        "sheet": name,
        "layout": "benkelman",
        "equipment_type": context["equipment_type"] or "Poutre de Benkelman",
        "equipment_code": context["equipment_code"],
        "normative_references": context["source_references"],
        "source_references": context["source_references"],
        "parameters": [{"parameter_key": "rapport_nominal", "numeric_value": 2}, {"parameter_key": "tolerance_rapport", "numeric_value": 0.02}],
        "items": items,
        "means": context["means"],
        "conditions": context["conditions"],
        "calculations": ["rapport"],
        "inconsistencies": inconsistencies,
        "unknown_fields": ["lectures du comparateur non saisies"],
        "split_proposals": [],
    }


def _lines(name: str, rows: list[list[dict]], flat: list[dict], layout: str) -> dict:
    context = _context(flat)
    header = None
    for row in rows:
        folded = [fold_text(cell["text"]) for cell in row]
        if any(item.startswith("tolerance") for item in folded) and any(item.startswith("mesure") or item == "mesures" for item in folded):
            header = _map_header(row)
            if "label" not in header:
                header["label"] = min(cell["col"] for cell in row)
            break
    items = []
    inconsistencies = []
    if header:
        indexed = {row[0]["row"]: row for row in rows}
        for row_id, row in indexed.items():
            if row_id <= header["row"]:
                continue
            tol = _at(row, header.get("tolerance"))
            if not tol or not tol["text"]:
                continue
            label_cell = _at(row, header.get("label"))
            label = label_cell["text"] if label_cell else ""
            if not label:
                left = [cell["text"] for cell in row if cell["col"] < tol["col"] and cell["text"]]
                label = " ".join(left[:2]) or tol["text"]
            measure = _at(row, header.get("measure"))
            measures = [_measure(measure)] if measure else []
            conform = _at(row, header.get("conform"))
            declared = _declared(conform["text"]) if conform else None
            nominal_cell = _at(row, header.get("nominal"))
            nominal_hint = _num(nominal_cell["text"]) if nominal_cell else None
            item = _item_from_values(label, tol["text"], measures, declared, nominal_hint)
            if str(measure["text"]).lower() == "absente" if measure else False:
                item["result_kind"] = "text"
                item["numeric_value"] = None
                item["computed_conformity"] = None
                item["text_value"] = "absente"
                inconsistencies.append(f"{label} : présence / absence, pas une tolérance numérique appliquée à une mesure.")
            if item["tolerance_status"] == "a_valider":
                inconsistencies.append(f"{label} : tolérance à valider ({tol['text']}).")
            if item["conflict"]:
                inconsistencies.append(f"{label} : écart entre conformité calculée et conformité déclarée.")
            if item["computed_conformity"] is None and not measures:
                inconsistencies.append(f"{label} : mesure absente, à compléter.")
            items.append(item)
    return {
        "sheet": name,
        "layout": layout,
        "equipment_type": context["equipment_type"],
        "equipment_code": context["equipment_code"],
        "normative_references": context["source_references"],
        "source_references": context["source_references"],
        "parameters": [],
        "items": items,
        "means": context["means"],
        "conditions": context["conditions"],
        "calculations": sorted({item["calculation"] for item in items if item.get("calculation")}),
        "inconsistencies": inconsistencies,
        "unknown_fields": [],
        "split_proposals": [],
    }


def _distributor(name: str, rows: list[list[dict]], flat: list[dict]) -> dict:
    context = _context(flat)
    items = []
    inconsistencies = []
    previous_mass = None
    previous_key = None
    for row in rows:
        numbers = [(cell, _num(cell["text"])) for cell in row if _num(cell["text"]) is not None and not cell["formula"]]
        formulas = [cell for cell in row if cell["formula"]]
        if len(numbers) < 2 or not formulas:
            continue
        volume = numbers[0][1]
        mass = numbers[1][1]
        formula = formulas[0]["formula"]
        declared = None
        for cell in row:
            declared = _declared(cell["text"]) or declared
        if previous_mass is None:
            gap = mass - volume
            calculation = "difference"
        else:
            gap = (mass - volume) - previous_mass
            calculation = "ecart_precedent"
        computed = judge_conformity(abs(gap), auto=True, low=None, high=1)
        conflict = bool(computed and declared and computed != declared)
        items.append({
            "label": f"Dose {volume:g} cm3",
            "source_tolerance": "≤ 1 g",
            "tolerance_status": "parsed",
            "parsed": {"nominal": None, "tolerance_min": None, "tolerance_max": 1, "unit": "g", "operator": "<="},
            "nominal_value": volume,
            "tolerance_min": "",
            "tolerance_max": 1,
            "unit": "g",
            "measures": [
                {"value": volume, "source": str(volume), "formula": "", "location": numbers[0][0]["coord"], "role": "volume"},
                {"value": mass, "source": str(mass), "formula": "", "location": numbers[1][0]["coord"], "role": "masse"},
            ],
            "measurement_count": 2,
            "calculation": calculation,
            "numeric_value": gap,
            "computed_conformity": computed,
            "declared_conformity": declared,
            "conflict": conflict,
            "source_formula": formula,
            "split_proposal": None,
            "previous_item": previous_key,
        })
        if conflict:
            inconsistencies.append(f"Dose {volume:g} : écart entre conformité calculée et conformité déclarée.")
        previous_mass = mass
        previous_key = f"dose_{volume:g}"
    if not items:
        inconsistencies.append("Série de doses non lue.")
    return {
        "sheet": name,
        "layout": "distributeur",
        "equipment_type": context["equipment_type"] or "Distributeur de bleu",
        "equipment_code": context["equipment_code"],
        "normative_references": context["source_references"],
        "source_references": context["source_references"],
        "parameters": [{"parameter_key": "seuil_ecart", "numeric_value": 1, "unit": "g", "source_text": "≤ 1 g"}],
        "items": items,
        "means": context["means"],
        "conditions": context["conditions"],
        "calculations": ["difference", "ecart_precedent"],
        "inconsistencies": inconsistencies,
        "unknown_fields": [],
        "split_proposals": [],
    }


def _bac(name: str, rows: list[list[dict]], flat: list[dict]) -> dict:
    context = _context(flat)
    sides = []
    surface = None
    for row in rows:
        texts = [cell["text"] for cell in row]
        folded = [fold_text(text) for text in texts]
        if any(item in {"a", "b", "c", "d"} for item in folded):
            letter = next(text for text in texts if fold_text(text) in {"a", "b", "c", "d"})
            number = next((_num(cell["text"]) for cell in row if _num(cell["text"]) is not None), None)
            sides.append({"label": letter, "value": number, "source": letter})
        if any(fold_text(text).startswith("surface") for text in texts) or any(cell["text"] == "0.25" or cell["text"] == "0,25" for cell in row):
            for cell in row:
                if _num(cell["text"]) is not None and cell["col"] > 3:
                    surface = cell
    items = [{
        "label": "Côté " + side["label"],
        "source_tolerance": side["label"],
        "tolerance_status": "a_valider",
        "parsed": None,
        "nominal_value": None,
        "tolerance_min": "",
        "tolerance_max": "",
        "unit": "mm",
        "measures": [{"value": side["value"], "source": str(side["value"]), "formula": "", "location": ""}],
        "measurement_count": 1,
        "calculation": None,
        "numeric_value": side["value"],
        "computed_conformity": None,
        "declared_conformity": None,
        "conflict": False,
        "source_formula": "",
        "split_proposal": None,
    } for side in sides]
    items.append({
        "label": "Surface",
        "source_tolerance": "",
        "tolerance_status": "absente",
        "parsed": None,
        "nominal_value": 0.25,
        "tolerance_min": "",
        "tolerance_max": "",
        "unit": "m2",
        "measures": [{"value": _num(surface["text"]) if surface else 0.25, "source": surface["text"] if surface else "0.25", "formula": "", "location": surface["coord"] if surface else ""}],
        "measurement_count": 1,
        "calculation": None,
        "numeric_value": _num(surface["text"]) if surface else None,
        "computed_conformity": None,
        "declared_conformity": "conforme",
        "conflict": False,
        "source_formula": "",
        "split_proposal": None,
    })
    return {
        "sheet": name,
        "layout": "bac",
        "equipment_type": context["equipment_type"] or "Bac 0,25 m²",
        "equipment_code": context["equipment_code"],
        "normative_references": context["source_references"],
        "source_references": context["source_references"],
        "parameters": [],
        "items": items,
        "means": context["means"],
        "conditions": context["conditions"],
        "calculations": [],
        "inconsistencies": ["Les lettres a, b, c, d sont dans la colonne tolérance. Aucune bande numérique n'est écrite. La surface est saisie, sans formule source."],
        "unknown_fields": ["calcul de surface absent du classeur"],
        "split_proposals": [],
    }


def _plaque(name: str, rows: list[list[dict]], flat: list[dict]) -> dict:
    context = _context(flat)
    measures = []
    nominal = ecart = tolerance = None
    declared = None
    for row in rows:
        folded = fold_text(" ".join(cell["text"] for cell in row))
        numbers = [cell for cell in row if _num(cell["text"]) is not None and fold_text(cell["text"]) not in {"1", "2", "3", "4"}]
        if folded.startswith("diametre") and "moyen" not in folded:
            measures = [_measure(cell) for cell in numbers]
        if "diametre moyen" in folded or ("ecart" in folded and "tolerance" in folded):
            continue
        if folded.startswith("600") or (measures and "conforme" in folded):
            values = [_num(cell["text"]) for cell in row if _num(cell["text"]) is not None]
            if len(values) >= 4:
                nominal, ecart, tolerance = values[1], values[2], values[3]
            for cell in row:
                declared = _declared(cell["text"]) or declared
    value = sum(item["value"] for item in measures) / len(measures) if measures else None
    computed_gap = abs(value - nominal) if value is not None and nominal is not None else None
    computed = judge_conformity(computed_gap, auto=True, low=None, high=tolerance)
    conflict = bool(computed and declared and computed != declared)
    item = {
        "label": "Diamètre",
        "source_tolerance": str(tolerance) if tolerance is not None else "",
        "tolerance_status": "parsed" if tolerance is not None else "a_valider",
        "parsed": {"nominal": nominal, "tolerance_min": None, "tolerance_max": tolerance, "unit": "mm", "operator": "ecart"},
        "nominal_value": nominal,
        "tolerance_min": "",
        "tolerance_max": tolerance if tolerance is not None else "",
        "unit": "mm",
        "measures": measures,
        "measurement_count": len(measures),
        "calculation": "ecart",
        "numeric_value": computed_gap,
        "computed_conformity": computed,
        "declared_conformity": declared,
        "conflict": conflict,
        "source_formula": "",
        "split_proposal": None,
    }
    return {
        "sheet": name,
        "layout": "plaque",
        "equipment_type": context["equipment_type"] or "Plaque de chargement",
        "equipment_code": context["equipment_code"],
        "normative_references": context["source_references"],
        "source_references": context["source_references"],
        "parameters": [],
        "items": [item],
        "means": context["means"],
        "conditions": context["conditions"],
        "calculations": ["ecart"],
        "inconsistencies": ["Écart entre conformité calculée et conformité déclarée."] if conflict else [],
        "unknown_fields": [],
        "split_proposals": [],
    }
