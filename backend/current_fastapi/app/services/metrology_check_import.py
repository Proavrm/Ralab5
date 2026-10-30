"""Prévisualisation d'un constat Excel. Aucune écriture."""
from __future__ import annotations

import re
from pathlib import Path

from openpyxl.reader.workbook import WorkbookParser

from app.services.metrology_check_layouts import recognize_sheet, sheet_cells
from app.services.metrology_frequency import fold_text

_ASSIGN_NAMES = WorkbookParser.assign_names

_REF = re.compile(
    r"\b(?:NF(?:\s+EN)?|ISO|XP|ASTM)(?:\s+[A-Z]{1,5})?\s*\d[\w./-]*",
    re.IGNORECASE,
)
_HEADER_WORDS = ("controle", "critere", "nominal", "tolerance", "mesure", "unite", "conforme", "designation")


def _cell(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()


def _load_formulas(path: Path):
    def safe_assign(self):
        try:
            return _ASSIGN_NAMES(self)
        except Exception:
            return None

    WorkbookParser.assign_names = safe_assign
    try:
        return __import__("openpyxl").load_workbook(path, read_only=True, data_only=False)
    finally:
        WorkbookParser.assign_names = _ASSIGN_NAMES


def preview_check_workbook(path: Path) -> dict:
    book = _load_formulas(Path(path))
    proposals = []
    warnings = []
    try:
        for name in book.sheetnames:
            rich, dense = sheet_cells(book[name])
            recognized = recognize_sheet(name, rich)
            if recognized is not None:
                proposals.append(recognized)
                for note in recognized.get("inconsistencies") or []:
                    warnings.append(f"{name} : {note}")
                continue
            proposals.append(_sheet(name, dense, warnings))
    finally:
        book.close()
    return {
        "filename": Path(path).name,
        "saved": False,
        "proposals": proposals,
        "warnings": warnings,
    }


def _sheet(name: str, rows: list[list[str]], warnings: list[str]) -> dict:
    references = []
    for row in rows:
        for value in row:
            for match in _REF.findall(value):
                text = re.sub(r"\s+", " ", match).strip(" -;:")
                if text and text not in references:
                    references.append(text)
    header_index = None
    for index, row in enumerate(rows):
        cells = [fold_text(value).lstrip("* ").strip() for value in row if value]
        hits = sum(any(cell == word or cell.startswith(word + " ") or cell.startswith(word) for cell in cells) for word in _HEADER_WORDS)
        if hits >= 2:
            header_index = index
            break
    title = next((row[0] for row in rows if row and row[0]), name)
    means = []
    conditions = []
    items = []
    unknown = []
    if header_index is None:
        warnings.append(f"{name} : en-tête de critères non reconnu.")
        return {
            "sheet": name,
            "equipment_type": title,
            "normative_references": references,
            "items": [],
            "means": [],
            "conditions": [],
            "unknown_fields": [name],
            "calculations": [],
        }
    headers = [fold_text(value) for value in rows[header_index]]
    measure_columns = [index for index, header in enumerate(headers) if header.startswith("mesure")]
    has_average = any(header.startswith("moyenne") for header in headers)
    label_col = _first(headers, ("controle", "critere", "designation", "libelle"))
    unit_col = _first(headers, ("unite",))
    nominal_col = _first(headers, ("nominal", "valeur nominale"))
    min_col = _first(headers, ("tolerance min", "mini", "min"))
    max_col = _first(headers, ("tolerance max", "maxi", "max"))
    known = {label_col, unit_col, nominal_col, min_col, max_col, *measure_columns}
    known.update(index for index, header in enumerate(headers) if header.startswith("moyenne") or header.startswith("conforme"))
    for index, header in enumerate(headers):
        if header and index not in known:
            unknown.append(header)
    for row in rows[header_index + 1:]:
        label = row[label_col] if label_col is not None and label_col < len(row) else ""
        if not label:
            continue
        folded = fold_text(label)
        if folded in {"moyen", "moyens", "moyen de controle"}:
            continue
        items.append({
            "label": label,
            "unit": row[unit_col] if unit_col is not None and unit_col < len(row) else "",
            "nominal_value": row[nominal_col] if nominal_col is not None and nominal_col < len(row) else "",
            "tolerance_min": row[min_col] if min_col is not None and min_col < len(row) else "",
            "tolerance_max": row[max_col] if max_col is not None and max_col < len(row) else "",
            "measurement_count": max(len(measure_columns), 1),
            "calculation_method": "average" if has_average and len(measure_columns) > 1 else None,
            "result_kind": "calculated" if has_average and len(measure_columns) > 1 else "numeric",
        })
    for row in rows:
        for index, value in enumerate(row):
            if fold_text(value) in {"moyen", "moyens", "moyen de controle"}:
                follower = row[index + 1] if index + 1 < len(row) else ""
                if follower:
                    means.append(follower)
    for word, label in (("temperature", "température"), ("operateur", "opérateur"), ("date", "date")):
        if any(word in fold_text(" ".join(row)) for row in rows[:8]):
            conditions.append(label)
    if unknown:
        warnings.append(f"{name} : colonnes non utilisées pour les critères : {', '.join(unknown[:8])}.")
    return {
        "sheet": name,
        "equipment_type": title,
        "normative_references": references,
        "items": items,
        "means": means,
        "conditions": conditions,
        "unknown_fields": unknown,
        "calculations": ["moyenne"] if has_average else [],
    }


def _first(headers: list[str], names: tuple[str, ...]):
    for index, header in enumerate(headers):
        if any(header == name or header.startswith(name + " ") or header.startswith(name) for name in names):
            return index
    return None
