"""Prévisualisation des classeurs métier. Aucune écriture en base."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Optional

import openpyxl
from openpyxl.reader.workbook import WorkbookParser

from app.services.equipment_type_catalog import suggest_equipment_type
from app.services.metrology_frequency import fold_text, parse_frequency

_ASSIGN_NAMES = WorkbookParser.assign_names


def _safe_assign_names(self):
    try:
        return _ASSIGN_NAMES(self)
    except Exception:
        return None


def load_workbook_readonly(path: Path):
    """Lit un classeur même si des noms définis Excel sont invalides. Ne l'écrit pas."""
    WorkbookParser.assign_names = _safe_assign_names
    try:
        return openpyxl.load_workbook(path, read_only=True, data_only=True)
    finally:
        WorkbookParser.assign_names = _ASSIGN_NAMES


def norm_code(value) -> str:
    text = str(value or "").strip()
    if re.fullmatch(r"\d+\.0", text):
        text = text[:-2]
    return text.upper()


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()


def _rows(sheet) -> list[list[str]]:
    found = []
    for raw in sheet.iter_rows(values_only=True):
        found.append([_cell(item) for item in raw])
    return found


def _header_index(rows: list[list[str]], probes: tuple[str, ...]) -> Optional[int]:
    """Une cellule doit porter le libellé, pas une phrase qui le cite."""
    for index, row in enumerate(rows):
        cells = [fold_text(item).lstrip("* ").strip() for item in row if item]
        if all(any(cell == probe or cell.startswith(f"{probe} ") or cell.startswith(f"{probe}(") for cell in cells) for probe in probes):
            return index
    return None


def _join(parts: Iterable[str]) -> Optional[str]:
    values = []
    for part in parts:
        text = _cell(part)
        if text and text not in {"/", "-", "—"} and text not in values:
            values.append(text)
    return " ; ".join(values) or None


def _mode_from_means(control_type: str, means: Optional[str], section: str = "") -> Optional[str]:
    folded_section = fold_text(section)
    if folded_section == "externe":
        return "Externe"
    if folded_section == "interne":
        return "Interne"
    folded = fold_text(means)
    if "organisme" in folded:
        return "Externe"
    if control_type in {"Vérification interne", "Vérification intermédiaire", "Contrôle interne"}:
        return "Interne"
    return None


def _family(label: str) -> str:
    suggested = suggest_equipment_type({"label": label, "code": "", "category": "", "notes": "", "domain": ""})
    return suggested or _cell(label)


def _rule(equipment_type: str, control_type: str, frequency: str, **extra) -> dict:
    parsed = parse_frequency(frequency)
    payload = {
        "equipment_type": equipment_type,
        "family": _family(equipment_type),
        "control_type": control_type,
        "mode": extra.get("mode"),
        "source_sheet": extra.get("source_sheet"),
        "source_row": extra.get("source_row"),
        "emt": extra.get("emt"),
        "acceptance_criteria": extra.get("acceptance_criteria"),
        "test_reference": extra.get("test_reference"),
        "metrology_reference": extra.get("metrology_reference"),
        "procedure_reference": extra.get("procedure_reference"),
        "control_equipment_type": extra.get("control_equipment_type"),
        "control_method": extra.get("control_method"),
        "usage_instructions": extra.get("usage_instructions"),
    }
    payload.update(parsed)
    return payload


def _section_title(name: str) -> bool:
    """Titres et notes du classeur, pas des familles d'appareils."""
    folded = fold_text(name)
    if folded.startswith("*"):
        return True
    if folded == "materiel":
        return True
    return "valise" in folded and "materiel" in folded


def parse_maitrise(rows: list[list[str]], sheet_name: str) -> list[dict]:
    header = _header_index(rows, ("materiel", "periodicite"))
    if header is None:
        return []
    rules = []
    block_name = ""
    block_rows: list[tuple[int, list[str]]] = []

    def flush():
        if not block_name or not block_rows:
            return
        texts = {
            "test_reference": _join(row[1] if len(row) > 1 else "" for _, row in block_rows),
            "metrology_reference": _join(row[2] if len(row) > 2 else "" for _, row in block_rows),
            "emt": _join(row[3] if len(row) > 3 else "" for _, row in block_rows),
            "usage_instructions": _join(row[8] if len(row) > 8 else "" for _, row in block_rows),
        }
        rules.extend(_column_rules(block_name, block_rows, 4, 5, "Étalonnage", texts, sheet_name))
        rules.extend(_column_rules(block_name, block_rows, 6, 7, "Vérification interne", texts, sheet_name))

    for index, row in enumerate(rows[header + 1 :], start=header + 2):
        name = row[0] if row else ""
        if name and not name.startswith("("):
            if block_name and fold_text(name).startswith("a "):
                block_name = f"{block_name} {name}"
                block_rows.append((index, row))
                continue
            flush()
            if _section_title(name):
                block_name = ""
                block_rows = []
            else:
                block_name = name
                block_rows = [(index, row)]
        elif block_name:
            block_rows.append((index, row))
    flush()
    return rules


def _column_rules(name, block_rows, freq_index, means_index, control_type, texts, sheet_name) -> list[dict]:
    found = []
    current = None
    for index, row in block_rows:
        freq = row[freq_index] if len(row) > freq_index else ""
        means = row[means_index] if len(row) > means_index else ""
        broken_quote = freq.startswith('"') or (freq.endswith('"') and not freq.startswith('"'))
        if broken_quote:
            if current:
                current["control_method"] = _join([current.get("control_method") or "", freq.strip('"')])
                if means and means not in {"", "/", "-", "—"}:
                    current["control_equipment_type"] = _join([current.get("control_equipment_type") or "", means])
            continue
        if freq and freq not in {"/", "-", "—"}:
            if current:
                found.append(current)
            current = _rule(
                name,
                control_type,
                freq,
                mode=_mode_from_means(control_type, means),
                control_equipment_type=None if means in {"", "/", "-", "—"} else means,
                source_sheet=sheet_name,
                source_row=index,
                **texts,
            )
        elif current and means and means not in {"/", "-", "—"}:
            current["control_equipment_type"] = _join([current.get("control_equipment_type") or "", means])
    if current:
        found.append(current)
    return found


def parse_dst(rows: list[list[str]], sheet_name: str) -> list[dict]:
    header = _header_index(rows, ("designation", "intervalle maximal"))
    if header is None:
        return []
    rules = []
    section = ""
    for index, row in enumerate(rows[header + 1 :], start=header + 2):
        padded = row + [""] * 4
        marker = fold_text(padded[0])
        if marker in {"interne", "externe"}:
            section = padded[0]
        label = padded[1]
        interval = padded[2]
        intermediate = padded[3]
        if not label or fold_text(label) in {"designation", "a defaut"}:
            continue
        if interval and interval not in {"/", "-", "—"}:
            rules.append(_rule(
                label,
                "Étalonnage",
                interval,
                mode=_mode_from_means("Étalonnage", None, section),
                source_sheet=sheet_name,
                source_row=index,
                procedure_reference="NF EN 932-5",
            ))
        if intermediate and intermediate not in {"/", "-", "—"}:
            rules.append(_rule(
                label,
                "Vérification intermédiaire",
                intermediate,
                mode="Interne",
                control_method=intermediate,
                source_sheet=sheet_name,
                source_row=index,
            ))
    return rules


def parse_inventory(rows: list[list[str]]) -> list[dict]:
    header = _header_index(rows, ("code", "designation", "localisation"))
    if header is None:
        return []
    titles = [fold_text(item) for item in rows[header]]

    def col(*names):
        for name in names:
            if name in titles:
                return titles.index(name)
        return None

    code_i = col("code")
    label_i = col("designation")
    serial_i = col("n° de serie", "n de serie")
    loc_i = col("localisation")
    cat_i = col("categorie")
    status_i = col("statut")
    found = []
    for index, row in enumerate(rows[header + 1 :], start=header + 2):
        code = norm_code(row[code_i] if code_i is not None and code_i < len(row) else "")
        label = row[label_i] if label_i is not None and label_i < len(row) else ""
        if not code and not label:
            continue
        found.append({
            "source_row": index,
            "code": code,
            "label": label,
            "serial_number": row[serial_i] if serial_i is not None and serial_i < len(row) else "",
            "localisation": row[loc_i] if loc_i is not None and loc_i < len(row) else "",
            "category": row[cat_i] if cat_i is not None and cat_i < len(row) else "",
            "status": row[status_i] if status_i is not None and status_i < len(row) else "",
        })
    return found


def parse_etalonnage(rows: list[list[str]]) -> list[dict]:
    header = _header_index(rows, ("code", "derniere date", "periodicite"))
    if header is None:
        return []
    titles = [fold_text(item) for item in rows[header]]

    def col(name):
        return titles.index(name) if name in titles else None

    code_i, type_i, period_i, date_i = col("code"), col("type d'operation"), col("periodicite (mois)"), col("derniere date")
    label_i = col("designation")
    found = []
    for index, row in enumerate(rows[header + 1 :], start=header + 2):
        code = norm_code(row[code_i] if code_i is not None and code_i < len(row) else "")
        if not code:
            continue
        period_text = row[period_i] if period_i is not None and period_i < len(row) else ""
        performed = row[date_i] if date_i is not None and date_i < len(row) else ""
        months = int(period_text) if re.fullmatch(r"\d+", period_text or "") else None
        found.append({
            "source_row": index,
            "code": code,
            "label": row[label_i] if label_i is not None and label_i < len(row) else "",
            "control_type": (row[type_i] if type_i is not None and type_i < len(row) else "") or "Étalonnage",
            "periodicity_months": months,
            "performed_on": performed or None,
            "creates_operation": bool(performed),
        })
    return found


def _equipment_index(equipment: list[dict]) -> dict[str, list[dict]]:
    grouped = defaultdict(list)
    for item in equipment:
        code = norm_code(item.get("code"))
        if code:
            grouped[code].append(item)
    return grouped


def _inventory_report(items: list[dict], equipment: list[dict], lab_codes: set[str]) -> dict:
    by_code = _equipment_index(equipment)
    file_groups = defaultdict(list)
    for item in items:
        if item["code"]:
            file_groups[item["code"]].append(item)
    duplicates = [
        {"code": code, "rows": [row["source_row"] for row in rows], "labels": sorted({row["label"] for row in rows})}
        for code, rows in file_groups.items() if len(rows) > 1
    ]
    known, unknown, proposals, conflicts, park_dups = [], [], [], [], []
    for code, rows in by_code.items():
        if len(rows) > 1:
            park_dups.append({"code": code, "equipment_ids": [row.get("uid") or row.get("id") for row in rows]})
    for item in items:
        matches = by_code.get(item["code"], [])
        suggestion = suggest_equipment_type({
            "label": item["label"],
            "code": item["code"],
            "category": item["category"],
            "notes": "",
            "domain": "",
        })
        lab = item["localisation"].strip().upper()
        lab_proposal = lab if lab in lab_codes else None
        if suggestion or lab_proposal:
            proposals.append({
                "code": item["code"],
                "label": item["label"],
                "suggested_type": suggestion,
                "suggested_labo": lab_proposal,
                "localisation_ignored": item["localisation"] if item["localisation"] and not lab_proposal else None,
            })
        if not item["code"] or not matches:
            unknown.append({"code": item["code"], "label": item["label"], "source_row": item["source_row"]})
            continue
        known.append({"code": item["code"], "label": item["label"], "equipment_ids": [row.get("uid") or row.get("id") for row in matches]})
        labels = {fold_text(row.get("label")) for row in matches}
        if fold_text(item["label"]) not in labels:
            conflicts.append({
                "code": item["code"],
                "file_label": item["label"],
                "park_labels": [row.get("label") for row in matches],
                "kind": "designation",
            })
        file_serial = fold_text(item["serial_number"])
        park_serials = {fold_text(row.get("serial_number")) for row in matches if row.get("serial_number")}
        if file_serial and park_serials and file_serial not in park_serials:
            conflicts.append({
                "code": item["code"],
                "file_serial": item["serial_number"],
                "park_serials": [row.get("serial_number") for row in matches],
                "kind": "serial",
            })
    return {
        "duplicate_codes_in_file": duplicates,
        "duplicate_codes_in_park": park_dups,
        "equipment_known": known,
        "equipment_unknown": unknown,
        "type_proposals": [item for item in proposals if item["suggested_type"] or item["suggested_labo"]],
        "designation_conflicts": conflicts,
    }


def _plan_divergences(rules: list[dict], equipment: list[dict], plans: list[dict]) -> list[dict]:
    by_equipment = defaultdict(list)
    for plan in plans:
        if plan.get("active", True):
            by_equipment[int(plan["equipment_id"])].append(plan)
    found = []
    for rule in rules:
        if rule.get("frequency_mode") != "calendar" or not rule.get("periodicity_months"):
            continue
        for item in equipment:
            family = item.get("equipment_type") or suggest_equipment_type(item) or ""
            if fold_text(family) != fold_text(rule.get("family") or rule.get("equipment_type")):
                continue
            for plan in by_equipment.get(int(item.get("uid") or item.get("id") or 0), []):
                if fold_text(plan.get("control_type")) != fold_text(rule.get("control_type")):
                    continue
                current = plan.get("periodicity_months")
                if current == rule["periodicity_months"]:
                    continue
                found.append({
                    "equipment_id": item.get("uid") or item.get("id"),
                    "equipment_code": item.get("code"),
                    "control_type": rule["control_type"],
                    "plan_months": current,
                    "reference_months": rule["periodicity_months"],
                    "reference_text": rule.get("frequency_text"),
                    "message": (
                        f"Plan actuel : {current} mois"
                        if current else "Plan actuel : sans périodicité en mois"
                    ) + f" — Référentiel : {rule.get('frequency_text')} — Écart à valider",
                })
    return found


def _cross_divergences(left: list[dict], right: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for rule in right:
        grouped[(fold_text(rule.get("family")), fold_text(rule.get("control_type")))].append(rule)
    found = []
    for rule in left:
        key = (fold_text(rule.get("family")), fold_text(rule.get("control_type")))
        for other in grouped.get(key, []):
            same_text = fold_text(rule.get("frequency_text")) == fold_text(other.get("frequency_text"))
            same_calendar = (
                rule.get("frequency_mode") == "calendar"
                and other.get("frequency_mode") == "calendar"
                and rule.get("periodicity_months")
                and rule.get("periodicity_months") == other.get("periodicity_months")
                and not rule.get("needs_validation")
                and not other.get("needs_validation")
            )
            if same_text or same_calendar:
                continue
            found.append({
                "family": rule.get("family"),
                "control_type": rule.get("control_type"),
                "left_sheet": rule.get("source_sheet"),
                "left_text": rule.get("frequency_text"),
                "right_sheet": other.get("source_sheet"),
                "right_text": other.get("frequency_text"),
                "message": "Écart à valider",
            })
    return found


def _identical(rules: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for rule in rules:
        grouped[(fold_text(rule.get("family")), fold_text(rule.get("control_type")), fold_text(rule.get("frequency_text")))].append(rule)
    return [
        {"family": rows[0].get("family"), "control_type": rows[0].get("control_type"), "frequency_text": rows[0].get("frequency_text"), "count": len(rows)}
        for rows in grouped.values() if len(rows) > 1
    ]


def preview_workbook(path: Path, equipment: list[dict], plans: list[dict], lab_codes: Optional[set[str]] = None) -> dict:
    labs = {str(code or "").strip().upper() for code in (lab_codes or set()) if str(code or "").strip()}
    book = load_workbook_readonly(Path(path))
    try:
        rules, inventory, etalonnage = [], [], []
        for name in book.sheetnames:
            rows = _rows(book[name])
            folded = fold_text(name)
            if "inventaire" in folded:
                inventory.extend(parse_inventory(rows))
            elif "etalonnage" in folded:
                etalonnage.extend(parse_etalonnage(rows))
            elif "intervalle" in folded:
                rules.extend(parse_dst(rows, name))
            elif _header_index(rows, ("materiel", "periodicite")) is not None:
                rules.extend(parse_maitrise(rows, name))
    finally:
        book.close()

    stock = _inventory_report(inventory, equipment, labs) if inventory else {
        "duplicate_codes_in_file": [],
        "duplicate_codes_in_park": [],
        "equipment_known": [],
        "equipment_unknown": [],
        "type_proposals": [],
        "designation_conflicts": [],
    }
    operations = [row for row in etalonnage if row["creates_operation"]]
    without_date = [row for row in etalonnage if not row["creates_operation"]]
    return {
        "filename": Path(path).name,
        "rules": rules,
        "ambiguous": [rule for rule in rules if rule.get("needs_validation")],
        "identical_rules": _identical(rules),
        "plan_proposals": without_date,
        "operation_proposals": operations,
        "rows_without_date": without_date,
        "divergences": _plan_divergences(rules, equipment, plans),
        **stock,
        "summary": {
            "rules": len(rules),
            "ambiguous": sum(1 for rule in rules if rule.get("needs_validation")),
            "inventory_rows": len(inventory),
            "duplicate_codes_in_file": len(stock["duplicate_codes_in_file"]),
            "equipment_known": len(stock["equipment_known"]),
            "equipment_unknown": len(stock["equipment_unknown"]),
            "type_proposals": len(stock["type_proposals"]),
            "plan_proposals_without_date": len(without_date),
            "operation_proposals_with_date": len(operations),
            "plan_divergences": 0,
        },
    }


def finalize_summary(preview: dict) -> dict:
    preview["summary"]["plan_divergences"] = len(preview["divergences"])
    preview["summary"]["designation_conflicts"] = len(preview["designation_conflicts"])
    return preview


def preview_sources(paths: list[Path], equipment: list[dict], plans: list[dict], lab_codes: Optional[set[str]] = None) -> dict:
    files = [finalize_summary(preview_workbook(path, equipment, plans, lab_codes)) for path in paths]
    cross = []
    if len(files) >= 2:
        cross = _cross_divergences(files[0]["rules"], files[1]["rules"])
        cross.extend(_cross_divergences(files[1]["rules"], files[0]["rules"]))
        # Chaque paire est vue dans les deux sens : n'en garder qu'une.
        seen = set()
        unique = []
        for item in cross:
            key = tuple(sorted((
                fold_text(item["family"]),
                fold_text(item["control_type"]),
                fold_text(item["left_text"]),
                fold_text(item["right_text"]),
            )))
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)
        cross = unique
    return {"files": files, "cross_source": cross}


def compact_preview(preview: dict, limit: int = 40) -> dict:
    def sample(key: str):
        items = preview.get(key) or []
        return items[:limit]

    return {
        "filename": preview.get("filename"),
        "summary": preview.get("summary") or {},
        "rules": sample("rules"),
        "ambiguous": sample("ambiguous"),
        "identical_rules": sample("identical_rules"),
        "divergences": sample("divergences"),
        "duplicate_codes_in_file": sample("duplicate_codes_in_file"),
        "duplicate_codes_in_park": sample("duplicate_codes_in_park"),
        "equipment_known_count": len(preview.get("equipment_known") or []),
        "equipment_unknown": sample("equipment_unknown"),
        "type_proposals": sample("type_proposals"),
        "plan_proposals": sample("plan_proposals"),
        "operation_proposals": sample("operation_proposals"),
        "designation_conflicts": sample("designation_conflicts"),
        "truncated": any(len(preview.get(key) or []) > limit for key in (
            "rules", "ambiguous", "equipment_unknown", "type_proposals",
            "plan_proposals", "operation_proposals", "divergences",
        )),
    }
