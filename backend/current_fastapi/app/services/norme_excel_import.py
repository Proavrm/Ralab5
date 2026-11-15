"""Prévisualisation de l'import du classeur de normes.

Le classement n'est pas un alias. Une emenda n'est pas une édition.
La prévisualisation n'écrit rien. L'application reste réservée aux tests.
"""
from __future__ import annotations

import json
import re
from app.core.domain_connection import DatabaseOperationalError
from collections import defaultdict
from datetime import datetime
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from app.repositories.norme_referentiel_repository import normalize_reference

JUNK_REFERENCES = {"X"}
MONTHS = (
    "janvier|f[eé]vrier|mars|avril|mai|juin|juillet|ao[uû]t|"
    "septembre|octobre|novembre|d[eé]cembre"
)
SUCCESSOR_PATTERN = re.compile(r"par\s+(.+)$", re.IGNORECASE)
SUCCESSOR_DATE_PATTERN = re.compile(
    rf"\s+(?:de|d['’])\s+|\s+(?:{MONTHS})\s+\d{{4}}.*$",
    re.IGNORECASE,
)
CANCELLATION_TEXT_PATTERN = re.compile(
    r"annul\w*\s+(?:en\s+|le\s+)?(.+?)(?=\s+et\s+|\s+remplac|$)",
    re.IGNORECASE,
)
OBSERVATION_SIGNALS = {"amendement", "modification"}


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def _fold(value) -> str:
    return " ".join(_text(value).casefold().split())


def _usable_reference(value) -> str:
    text = _text(value)
    if normalize_reference(text) in JUNK_REFERENCES or len(normalize_reference(text)) < 2:
        return ""
    return text


def _issue_date(value) -> tuple[str | None, str | None]:
    if value is None or value == "":
        return None, None
    if isinstance(value, datetime):
        return value.date().isoformat(), None
    text = _text(value)
    if not text or text == "-":
        return None, None
    try:
        return datetime.fromisoformat(text[:10]).date().isoformat(), None
    except ValueError:
        return None, text


def _review_date(value) -> str | None:
    text = _text(value)
    if not text or text == "-":
        return None
    return text


def _successor(raw: str) -> str | None:
    folded = raw.casefold()
    if "non remplac" in folded or "pas remplac" in folded or "pas encore" in folded:
        return None
    match = SUCCESSOR_PATTERN.search(raw)
    if not match:
        return None
    tail = SUCCESSOR_DATE_PATTERN.split(match.group(1).strip(" ."), maxsplit=1)[0].strip(" .")
    return tail or None


def _cancellation_text(raw: str) -> str | None:
    match = CANCELLATION_TEXT_PATTERN.search(raw)
    if not match:
        return None
    text = match.group(1).strip(" .")
    return text or None


def _replacement_date_text(raw: str) -> str | None:
    match = re.search(rf"(?:de|d['’])\s+((?:{MONTHS}).*)$", raw, re.IGNORECASE)
    if match:
        return match.group(1).strip(" .") or None
    match = re.search(rf"((?:{MONTHS})\s+\d{{4}})\s*$", raw, re.IGNORECASE)
    if match:
        return match.group(1).strip(" .") or None
    return None


def _signals(raw: str) -> list[str]:
    folded = " ".join(raw.casefold().split())
    if not raw:
        return ["a_preciser"]
    if "amend" in folded:
        return ["amendement"]
    if "modifi" in folded:
        return ["modification"]
    signals: list[str] = []
    if "annul" in folded:
        signals.append("annulation")
    if "remplac" in folded and "non remplac" not in folded and "pas remplac" not in folded and "pas encore" not in folded:
        signals.append("remplacement_partiel" if "partiellement" in folded else "remplacement")
    if (folded.startswith("a jour") or folded.startswith("à jour")) and "remplacement_partiel" not in signals:
        signals.append("edition_declaree")
    if "jour" in folded and "edition_declaree" not in signals and "remplacement_partiel" not in signals and "annulation" not in signals:
        signals.append("non_a_jour")
    return signals or ["a_preciser"]


def _declared_lifecycle(signals: list[str]) -> str:
    if signals == ["edition_declaree"]:
        return "publiee"
    if "annulation" in signals:
        return "annulee"
    return "a_confirmer"


def _classify_status(status: str) -> dict:
    raw = status.strip()
    signals = _signals(raw)
    return {
        "signals": signals,
        "change_kind": signals[0],
        "declared_lifecycle": _declared_lifecycle(signals),
        "replacement_reference": _successor(raw),
        "replacement_note": raw or None,
        "cancellation_date_text": _cancellation_text(raw),
        "replacement_date_text": _replacement_date_text(raw),
        "role": "observation" if OBSERVATION_SIGNALS.intersection(signals) else "edition",
        "warnings": ["statut_absent"] if not raw else [],
    }


def _sheet_rows(workbook, sheet_name: str) -> list[dict]:
    worksheet = workbook[sheet_name]
    header_row = None
    rows = []
    for index, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
        values = list(row[:10])
        first = _text(values[0] if values else "")
        if header_row is None:
            if first.startswith("Indice"):
                header_row = index
            continue
        if not any(_text(cell) for cell in values):
            continue
        if any(_text(cell).lower().startswith("dans :") for cell in values):
            continue
        status = _classify_status(_text(values[8]))
        issue_date, raw_date = _issue_date(values[3])
        rows.append({
            "sheet": sheet_name,
            "row": index,
            "european": _usable_reference(values[0]),
            "french": _usable_reference(values[1]),
            "classification_code": _usable_reference(values[2]),
            "issue_date": issue_date,
            "issue_date_raw": raw_date,
            "category": _text(values[4]) or None,
            "title": _text(values[5]),
            "objet": _text(values[6]) or None,
            "documentary_class": _text(values[7]) or None,
            "review_project_date": _review_date(values[9]),
            "ralab_verification_date": None,
            "lifecycle_verified": False,
            **status,
        })
    return rows


def _principal(record: dict) -> str:
    return record["european"] or record["french"] or record["classification_code"]


def _cobaz_codes(workbook) -> list[dict]:
    worksheet = workbook["Liste norme COBAZ"]
    found = []
    for index, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
        code = _usable_reference(row[0] if row else "")
        if code:
            found.append({"sheet": worksheet.title, "row": index, "reference": code, "normalized": normalize_reference(code)})
    return found


def _load_existing(connection: sqlite3.Connection | None) -> dict[str, list[int]]:
    if connection is None:
        return {}
    try:
        norms = connection.execute("SELECT id, canonical_code FROM qualite_normes").fetchall()
        aliases = connection.execute("SELECT norme_id, reference FROM qualite_norme_aliases").fetchall()
    except DatabaseOperationalError:
        return {}
    index: dict[str, list[int]] = defaultdict(list)
    for row in norms:
        key = normalize_reference(row[1])
        if key and int(row[0]) not in index[key]:
            index[key].append(int(row[0]))
    for row in aliases:
        key = normalize_reference(row[1])
        if key and int(row[0]) not in index[key]:
            index[key].append(int(row[0]))
    return index


def _source(record: dict) -> dict:
    return {
        "sheet": record["sheet"],
        "row": record["row"],
        "european": record["european"],
        "french": record["french"],
        "classification_code": record["classification_code"],
        "title": record["title"],
        "objet": record["objet"],
        "documentary_class": record["documentary_class"],
        "status": record["replacement_note"],
        "signals": record["signals"],
    }


def _equivalent(left: dict, right: dict) -> bool:
    return all(
        _fold(left[key]) == _fold(right[key])
        for key in ("title", "objet", "replacement_note", "documentary_class", "declared_lifecycle")
    )


def _new_group(record: dict, key: str) -> dict:
    return {
        "normalized": key,
        "canonical_code": _principal(record),
        "title": record["title"],
        "technical_family": record["category"],
        "spellings": [],
        "equivalences": [],
        "classification_codes": [],
        "aliases": [],
        "editions": [],
        "observations": [],
        "contradictions": [],
        "blocked": [],
        "duplicates": [],
        "cobaz": False,
        "warnings": [],
    }


def _remember_identity(group: dict, record: dict) -> None:
    for original, role in (
        (record["european"], "indice_europeen"),
        (record["french"], "indice_francais"),
    ):
        if not original:
            continue
        normalized = normalize_reference(original)
        entry = {"original": original, "normalized": normalized, "role": role}
        if normalized == group["normalized"]:
            if entry not in group["spellings"]:
                group["spellings"].append(entry)
        elif entry not in group["equivalences"]:
            group["equivalences"].append(entry)
    code = record["classification_code"]
    if code and code not in group["classification_codes"]:
        group["classification_codes"].append(code)


def plan_norme_workbook(source, connection: sqlite3.Connection | None = None, source_name: str = "normes.xlsx") -> dict:
    if isinstance(source, (bytes, bytearray)):
        workbook = load_workbook(BytesIO(source), read_only=True, data_only=True)
    else:
        workbook = load_workbook(source, read_only=True, data_only=True)
        source_name = Path(source).name
    try:
        parsed = _sheet_rows(workbook, "Normes à jour") + _sheet_rows(workbook, "Normes annulées")
        cobaz = _cobaz_codes(workbook)
    finally:
        workbook.close()

    existing = _load_existing(connection)
    groups: dict[str, dict] = {}
    order: list[str] = []
    incomplete = []
    for record in parsed:
        code = _principal(record)
        key = normalize_reference(code)
        if not key:
            incomplete.append({
                "sheet": record["sheet"],
                "row": record["row"],
                "reason": "reference_absente",
                "title": record["title"],
            })
            continue
        if key not in groups:
            groups[key] = _new_group(record, key)
            order.append(key)
        group = groups[key]
        if not group["title"] and record["title"]:
            group["title"] = record["title"]
            group["canonical_code"] = code
        if not group["technical_family"] and record["category"]:
            group["technical_family"] = record["category"]
        _remember_identity(group, record)
        if record["role"] == "observation":
            group["observations"].append(record)
            continue
        if not record["title"]:
            group["blocked"].append(record)
            continue
        group["editions"].append(record)

    cobaz_keys = {item["normalized"] for item in cobaz}
    matched_cobaz = set()
    norms = []
    duplicate_rows = []
    contradiction_rows = []
    for key in order:
        group = groups[key]
        related = {key, *(item["normalized"] for item in group["spellings"]), *(item["normalized"] for item in group["equivalences"])}
        if related & cobaz_keys:
            group["cobaz"] = True
            matched_cobaz.update(related & cobaz_keys)
        kept = []
        buckets: dict[str, list[dict]] = defaultdict(list)
        for record in group["editions"]:
            buckets[record["issue_date"] or f"raw:{record['issue_date_raw'] or ''}"].append(record)
        for records in buckets.values():
            if all(_equivalent(records[0], item) for item in records[1:]):
                kept.append(records[0])
                for extra in records[1:]:
                    duplicate_rows.append(_source(extra) | {"canonical_code": group["canonical_code"], "reason": "difference_typographique"})
                    group["duplicates"].append(extra)
            else:
                group["contradictions"].append(records)
                contradiction_rows.extend(_source(item) | {"canonical_code": group["canonical_code"]} for item in records)
        group["editions"] = [
            {
                "sheet": record["sheet"],
                "row": record["row"],
                "sources": [
                    _source(record),
                    *[
                        _source(extra)
                        for extra in group["duplicates"]
                        if _equivalent(record, extra)
                        and (extra["issue_date"] or extra["issue_date_raw"] or "") == (record["issue_date"] or record["issue_date_raw"] or "")
                    ],
                ],
                "issue_date": record["issue_date"],
                "issue_date_raw": record["issue_date_raw"],
                "declared_lifecycle": record["declared_lifecycle"],
                "lifecycle": "a_confirmer",
                "lifecycle_verified": False,
                "change_kind": record["change_kind"],
                "signals": record["signals"],
                "european_index": record["european"],
                "french_index": record["french"],
                "classification_code": record["classification_code"],
                "documentary_class": record["documentary_class"],
                "designation": record["title"] or None,
                "category": record["category"],
                "objet": record["objet"],
                "replacement_reference": record["replacement_reference"],
                "replacement_note": record["replacement_note"],
                "cancellation_date_text": record["cancellation_date_text"],
                "replacement_date_text": record["replacement_date_text"],
                "review_project_date": record["review_project_date"],
                "ralab_verification_date": None,
                "warnings": record["warnings"],
                "supersedes_edition_id": None,
            }
            for record in kept
        ]
        group["aliases"] = [
            {"reference": item["original"], "kind": "graphie", "needs_confirmation": False}
            for item in group["spellings"]
            if item["original"] != group["canonical_code"]
        ]
        matches = existing.get(key, [])
        group["existing_norme_ids"] = matches
        if len(matches) > 1:
            group["action"] = "ambigu"
        elif matches:
            group["action"] = "completer" if group["editions"] else "deja_presente"
        elif group["editions"]:
            group["action"] = "creer"
        elif group["blocked"]:
            group["action"] = "bloque"
        else:
            group["action"] = "revue"
        norms.append(group)

    importable_editions = [edition for group in norms if group["action"] in {"creer", "completer"} for edition in group["editions"]]
    observation_count = sum(len(group["observations"]) for group in norms)
    blocked_count = sum(len(group["blocked"]) for group in norms)
    parts = {
        "rows_without_reference": len(incomplete),
        "typographic_duplicates": len(duplicate_rows),
        "contradiction_rows": len(contradiction_rows),
        "observations": observation_count,
        "blocked_rows": blocked_count,
        "importable_editions": len(importable_editions),
    }
    accounted = sum(parts.values())
    groupings = []
    for group in norms:
        originals = [item for item in group["spellings"] if item["original"] != group["canonical_code"]]
        if originals:
            groupings.append({
                "canonical_code": group["canonical_code"],
                "normalized": group["normalized"],
                "originals": group["spellings"],
            })
    return {
        "source_file": source_name,
        "writes": False,
        "counts": {
            "rows_read": len(parsed),
            "rows_without_reference": len(incomplete),
            "incomplete_rows": len(incomplete) + blocked_count,
            "typographic_duplicates": len(duplicate_rows),
            "contradiction_rows": len(contradiction_rows),
            "contradiction_groups": sum(len(group["contradictions"]) for group in norms),
            "observations": observation_count,
            "blocked_rows": blocked_count,
            "distinct_norms": len(norms),
            "importable_norms": sum(1 for group in norms if group["action"] in {"creer", "completer"}),
            "importable_editions": len(importable_editions),
            "to_create": sum(1 for group in norms if group["action"] == "creer"),
            "to_complete": sum(1 for group in norms if group["action"] == "completer"),
            "declared_published": sum(1 for edition in importable_editions if edition["declared_lifecycle"] == "publiee"),
            "declared_cancelled": sum(1 for edition in importable_editions if edition["declared_lifecycle"] == "annulee"),
            "declared_to_confirm": sum(1 for edition in importable_editions if edition["declared_lifecycle"] == "a_confirmer"),
            "uninterpreted_dates": sum(1 for row in parsed if row["issue_date_raw"]),
            "cobaz": len(cobaz),
            "cobaz_matched": len(matched_cobaz),
            "cobaz_unmatched": len(cobaz_keys - matched_cobaz),
            "verified_lifecycles": 0,
            "normalization_groups": len(groupings),
            "equivalences": sum(len(group["equivalences"]) for group in norms),
        },
        "reconciliation": {"rows_read": len(parsed), "accounted": accounted, "balanced": accounted == len(parsed), "parts": parts},
        "groupings": groupings,
        "cases": _cases(norms),
        "norms": norms,
        "incomplete_rows": incomplete,
        "duplicates": duplicate_rows,
        "contradictions": [
            {"canonical_code": group["canonical_code"], "rows": [_source(item) for bucket in group["contradictions"] for item in bucket]}
            for group in norms if group["contradictions"]
        ],
    }


def _cases(norms: list[dict]) -> list[dict]:
    wanted = {"NFEN1269710", "NFP982323", "NFEN13358"}
    found = []
    for group in norms:
        if group["normalized"] not in wanted:
            continue
        found.append({
            "canonical_code": group["canonical_code"],
            "normalized": group["normalized"],
            "classification_codes": group["classification_codes"],
            "aliases": group["aliases"],
            "equivalences": group["equivalences"],
            "importable_editions": [
                {"sheet": edition["sheet"], "row": edition["row"], "issue_date": edition["issue_date"], "declared_lifecycle": edition["declared_lifecycle"], "sources": edition["sources"]}
                for edition in group["editions"]
            ],
            "duplicate_rows": [_source(item) for item in group["duplicates"]],
            "contradiction_rows": [_source(item) for bucket in group["contradictions"] for item in bucket],
            "action": group["action"],
        })
    return found


def _store_revue(connection: sqlite3.Connection, source_file: str, norme_id: int | None, canonical: str, kind: str, record: dict) -> None:
    detail = _source(record) if "signals" in record else {
        "sheet": record.get("sheet"),
        "row": record.get("row"),
        "reason": record.get("reason"),
        "title": record.get("title"),
    }
    connection.execute(
        """
        INSERT OR IGNORE INTO qualite_norme_revues
            (norme_id, canonical_code, kind, source_file, source_sheet, source_row, detail)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            norme_id,
            canonical,
            kind,
            source_file,
            record.get("sheet"),
            record.get("row"),
            json.dumps(detail, ensure_ascii=False),
        ),
    )


def _store_group_revues(connection: sqlite3.Connection, source_file: str, norme_id: int | None, group: dict) -> None:
    for record in group["observations"]:
        _store_revue(connection, source_file, norme_id, group["canonical_code"], "observation", record)
    for record in group["blocked"]:
        _store_revue(connection, source_file, norme_id, group["canonical_code"], "bloque", record)
    for bucket in group["contradictions"]:
        for record in bucket:
            _store_revue(connection, source_file, norme_id, group["canonical_code"], "contradiction", record)


def apply_norme_plan(connection: sqlite3.Connection, plan: dict) -> dict:
    """Écrit un plan. Les lignes sont validées dans une seule transaction."""
    from app.services.norme_referentiel_migration import apply_norme_referentiel_schema

    apply_norme_referentiel_schema(connection)
    created_norms = 0
    created_editions = 0
    skipped = 0
    connection.execute("BEGIN")
    try:
        for group in plan["norms"]:
            if group["action"] not in {"creer", "completer"}:
                _store_group_revues(connection, plan["source_file"], None, group)
                skipped += 1
                continue
            key = group["normalized"]
            matches = []
            for row in connection.execute("SELECT id, canonical_code FROM qualite_normes"):
                if normalize_reference(row[1]) == key and int(row[0]) not in matches:
                    matches.append(int(row[0]))
            if len(matches) > 1:
                skipped += 1
                continue
            if len(matches) == 1:
                norme_id = matches[0]
            else:
                cursor = connection.execute(
                    """
                    INSERT INTO qualite_normes (canonical_code, title, issuer, technical_family, cobaz_listed)
                    VALUES (?, ?, NULL, ?, ?)
                    """,
                    (group["canonical_code"], group["title"], group["technical_family"], 1 if group["cobaz"] else 0),
                )
                norme_id = int(cursor.lastrowid)
                created_norms += 1
            if group["cobaz"]:
                connection.execute("UPDATE qualite_normes SET cobaz_listed = 1 WHERE id = ?", (norme_id,))
            for alias in group["aliases"]:
                if alias["needs_confirmation"]:
                    continue
                connection.execute(
                    "INSERT OR IGNORE INTO qualite_norme_aliases (norme_id, reference, origin) VALUES (?, ?, 'import')",
                    (norme_id, alias["reference"]),
                )
            for edition in group["editions"]:
                exists = connection.execute(
                    """
                    SELECT id FROM qualite_norme_editions
                    WHERE source_file = ? AND source_sheet = ? AND source_row = ?
                    """,
                    (plan["source_file"], edition["sheet"], edition["row"]),
                ).fetchone()
                if exists is not None:
                    skipped += 1
                    continue
                connection.execute(
                    """
                    INSERT INTO qualite_norme_editions (
                        norme_id, version_label, issue_date, lifecycle, supersedes_edition_id, notes,
                        source_file, source_sheet, source_row, source_rows, european_index, french_index,
                        classification_code, documentary_class, declared_lifecycle, change_kind, issue_date_raw,
                        cancellation_date_text, replacement_date_text, replacement_reference, replacement_note,
                        review_project_date, lifecycle_verified, designation, category, objet
                    ) VALUES (?, '', ?, 'a_confirmer', NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        norme_id,
                        edition["issue_date"],
                        plan["source_file"],
                        edition["sheet"],
                        edition["row"],
                        json.dumps(edition["sources"], ensure_ascii=False),
                        edition["european_index"],
                        edition["french_index"],
                        edition["classification_code"],
                        edition["documentary_class"],
                        edition["declared_lifecycle"],
                        edition["change_kind"],
                        edition["issue_date_raw"],
                        edition["cancellation_date_text"],
                        edition["replacement_date_text"],
                        edition["replacement_reference"],
                        edition["replacement_note"],
                        edition["review_project_date"],
                        edition.get("designation"),
                        edition.get("category"),
                        edition.get("objet"),
                    ),
                )
                created_editions += 1
            _store_group_revues(connection, plan["source_file"], norme_id, group)
        for record in plan.get("incomplete_rows") or []:
            _store_revue(connection, plan["source_file"], None, "", "reference_absente", record)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return {"norms": created_norms, "editions": created_editions, "skipped": skipped}
