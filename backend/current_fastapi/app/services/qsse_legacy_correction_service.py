"""Repère les valeurs déjà modifiées dans qsse_records avant qsse_field_override.

La lecture ne change aucune ligne. Une différence de format, un titre déduit
de la référence ou une année complétée par les cellules voisines n'est pas
une correction humaine. Seule une confirmation explicite écrit une correction,
et seulement sur une base temporaire.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.services.qsse_identity_service import (
    QSSE_OVERRIDE_FIELDS,
    assert_initialization_database,
    legacy_replace_blocked,
    record_identity_id,
)
from app.services.qsse_import_service import QsseImportService, WorkbookSource

_DATE_FIELDS = {"date_event", "date_closed", "date_saisie"}
_TRUNCATED_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2,3})$")
_FRENCH_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def inspect_legacy_corrections(conn) -> dict[str, Any]:
    """Compare les colonnes actuelles à ce que l'import retrouverait dans raw_json."""
    reader = QsseImportService()
    rows = conn.execute(
        """
        SELECT
            id, source_file, source_year, source_mode, sheet_name, row_index,
            register_code, record_kind, raw_json,
            agency, site, theme, title, cause, treatment, status, severity,
            date_event, date_closed, date_saisie, person, pilot,
            document_reference, amount_value
        FROM qsse_records
        WHERE record_kind = 'event'
        ORDER BY source_file, sheet_name, row_index, id
        """
    ).fetchall()
    prepared = []
    unmapped = 0
    for row in rows:
        payload = _payload(row["raw_json"])
        aligned = _aligned_maps(payload)
        prepared.append((row, aligned))
        if aligned is None:
            unmapped += 1

    possible: list[dict[str, Any]] = []
    explained = 0
    compared_rows = 0
    for index, (row, aligned) in enumerate(prepared):
        if aligned is None:
            payload = _payload(row["raw_json"])
            raw = payload.get("row") if isinstance(payload.get("row"), dict) else {}
            for field in sorted(QSSE_OVERRIDE_FIELDS):
                stored = row[field]
                if _display(stored) == "":
                    continue
                if _explained_by_any_cell(field, stored, raw, reader):
                    explained += 1
                    continue
                possible.append(_candidate(row, field, stored, "", comparable=False))
            continue
        compared_rows += 1
        previous = _neighbor_raw(prepared, index, -1)
        following = _neighbor_raw(prepared, index, 1)
        rebuilt = _rebuilt(reader, row, aligned, previous, following)
        if rebuilt is None:
            unmapped += 1
            continue
        for field in sorted(QSSE_OVERRIDE_FIELDS):
            stored = row[field]
            imported = rebuilt.get(field)
            if _same_business(field, stored, imported):
                explained += 1
                continue
            kind = _difference_kind(field, stored, aligned[0], reader)
            if kind != "possible_human":
                explained += 1
                continue
            possible.append(_candidate(row, field, stored, imported, comparable=True))
    return {
        "events": len(rows),
        "rows_compared": compared_rows,
        "rows_not_comparable": len(rows) - compared_rows,
        "explained_differences": explained,
        "possible_corrections": len(possible),
        "items": possible,
        "identity_ready": legacy_replace_blocked(conn),
    }


def protect_confirmed_corrections(conn, confirmations: list[dict[str, Any]]) -> dict[str, Any]:
    """Enregistre uniquement les corrections explicitement confirmées."""
    database = assert_initialization_database(conn)
    if not legacy_replace_blocked(conn):
        raise RuntimeError("Protection refusée : la structure 0005 est absente.")
    report = inspect_legacy_corrections(conn)
    allowed = {(int(item["record_id"]), item["field"]): item for item in report["items"]}
    protected = []
    for confirmation in confirmations:
        record_id = int(confirmation["record_id"])
        field = str(confirmation.get("field") or "")
        item = allowed.get((record_id, field))
        if item is None:
            raise ValueError(
                "Cette différence n'est pas une correction à confirmer. "
                "Le rapport doit la classer comme correction possible."
            )
        identity_id = record_identity_id(conn, record_id)
        if identity_id is None:
            raise ValueError("La ligne n'a pas encore d'identité durable.")
        conn.execute(
            """
            INSERT INTO qsse_field_override (
                identity_id, field_name, value_text, excel_value_at_edit,
                has_excel_conflict, updated_at
            ) VALUES (?, ?, ?, ?, false, now())
            ON CONFLICT (identity_id, field_name) DO UPDATE
            SET value_text = EXCLUDED.value_text,
                excel_value_at_edit = EXCLUDED.excel_value_at_edit,
                updated_at = now()
            """,
            (identity_id, field, item["stored_value"], item["imported_value"]),
        )
        protected.append({"record_id": record_id, "field": field, "identity_id": identity_id})
    return {
        "database": database,
        "protected": len(protected),
        "items": protected,
    }


def _payload(raw_json: Any) -> dict[str, Any]:
    if not raw_json:
        return {}
    if isinstance(raw_json, dict):
        return raw_json
    try:
        payload = json.loads(raw_json)
    except (TypeError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _aligned_maps(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    headers = payload.get("headers")
    raw = payload.get("row")
    if not isinstance(headers, list) or not isinstance(raw, dict) or not headers:
        return None
    try:
        keys = sorted(int(key) for key in raw)
    except (TypeError, ValueError):
        return None
    if keys != list(range(1, len(keys) + 1)) or len(headers) != len(keys):
        return None
    row_map = {str(headers[index - 1]): raw.get(str(index)) for index in keys}
    raw_row = {str(index): raw.get(str(index)) for index in keys}
    return row_map, raw_row


def _neighbor_raw(prepared, index: int, step: int):
    current = prepared[index][0]
    cursor = index + step
    while 0 <= cursor < len(prepared):
        other, aligned = prepared[cursor]
        same_sheet = (
            other["source_file"] == current["source_file"]
            and other["sheet_name"] == current["sheet_name"]
        )
        if not same_sheet:
            return None
        if aligned is not None:
            return aligned[1]
        cursor += step
    return None


def _rebuilt(reader: QsseImportService, row, aligned, previous, following) -> dict[str, Any] | None:
    row_map, raw_row = aligned
    sheet_name = row["sheet_name"] or ""
    sheet_key = reader._normalize_key(sheet_name)
    spec = reader._match_sheet_spec(sheet_key)
    try:
        source_year = int(row["source_year"] or 0)
    except (TypeError, ValueError):
        source_year = 0
    if source_year < 2000 or source_year > 2100:
        source_year = 2000
    return reader._build_record(
        source=WorkbookSource(path=Path("raw-json"), source_year=source_year, source_mode=row["source_mode"] or "live"),
        source_name=row["source_file"] or "",
        sheet_name=sheet_name,
        sheet_key=sheet_key,
        row_index=int(row["row_index"] or 0),
        row_map=row_map,
        raw_row=raw_row,
        previous_raw=previous,
        next_raw=following,
        spec=spec,
        file_hash="",
    )


def _difference_kind(field: str, stored: Any, row_map: dict[str, Any], reader: QsseImportService) -> str:
    if field in _DATE_FIELDS and _completes_truncated_cell(stored, row_map):
        return "import_year_completion"
    normalized = {reader._normalize_key(key): value for key, value in row_map.items()}
    raw_value = _raw_field(reader, field, normalized)
    if _same_business(field, stored, raw_value):
        return "still_excel_cell"
    return "possible_human"


def _raw_field(reader: QsseImportService, field: str, normalized: dict[str, Any]) -> Any:
    if field == "date_event":
        return reader._pick(normalized, "date de l'évènement", "date de l evenement", "date de l action", "date")
    if field == "date_closed":
        return reader._pick(normalized, "date de cloture", "date de clôture", "echeance de l'action", "échéance de l'action")
    if field == "date_saisie":
        return reader._pick(normalized, "date de saisie", "date saisie", "date d'enregistrement", "date d enregistrement")
    if field == "title":
        return reader._pick(normalized, "recit de l'evenement", "recit de l evenement", "sujet", "objet", "intitule", "intitulé")
    if field == "cause":
        return reader._pick(normalized, "cause", "causes identifiees", "causes identifiées")
    if field == "treatment":
        return reader._pick(normalized, "traitement", "traitement de la nc")
    if field == "status":
        return reader._pick(normalized, "statut", "enregistrement")
    if field == "severity":
        return reader._pick(normalized, "severite", "sévérité")
    if field == "person":
        return reader._pick(normalized, "nom / prenom", "nom / prénom", "nom et prenom", "nom et prénom")
    if field == "pilot":
        return reader._pick(normalized, "pilote", "responsable")
    if field == "document_reference":
        return reader._pick(normalized, "document de reference", "document de référence", "enregistrement")
    if field == "agency":
        return reader._pick(normalized, "agence")
    if field == "site":
        return reader._pick(normalized, "chantier ou site concerne", "chantier", "site")
    if field == "theme":
        return reader._pick(normalized, "theme", "thème")
    if field == "amount_value":
        return reader._parse_amount(reader._pick(normalized, "coût", "cout", "chiffrage du traitement"))
    return ""


def _completes_truncated_cell(stored: Any, row_map: dict[str, Any]) -> bool:
    day = _calendar_day(stored)
    if day is None:
        return False
    for value in row_map.values():
        match = _TRUNCATED_DATE.fullmatch(str(value or "").strip())
        if match is None:
            continue
        raw_day, raw_month, _year = match.groups()
        if f"{int(raw_day):02d}" == day[8:10] and f"{int(raw_month):02d}" == day[5:7]:
            return True
    return False


def _calendar_day(value: Any) -> str | None:
    text = str(value or "").strip()
    iso = _ISO_DATE.match(text)
    if iso:
        return f"{iso.group(1)}-{iso.group(2)}-{iso.group(3)}"
    french = _FRENCH_DATE.fullmatch(text)
    if french:
        day, month, year = french.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"
    return None


def _candidate(row, field: str, stored: Any, imported: Any, *, comparable: bool) -> dict[str, Any]:
    return {
        "record_id": int(row["id"]),
        "field": field,
        "stored_value": _display(stored),
        "imported_value": _display(imported),
        "comparable": comparable,
        "sheet_name": row["sheet_name"] or "",
        "row_index": int(row["row_index"] or 0),
        "register_code": row["register_code"] or "",
        "document_reference": _display(row["document_reference"]),
        "title": _display(row["title"]),
        "source_file": row["source_file"] or "",
        "source_year": int(row["source_year"] or 0),
    }


def _explained_by_any_cell(field: str, stored: Any, raw: dict[str, Any], reader: QsseImportService) -> bool:
    values = list(raw.values())
    if any(_same_business(field, stored, value) for value in values):
        return True
    if field in _DATE_FIELDS and _completes_truncated_cell(stored, {str(index): value for index, value in enumerate(values)}):
        return True
    for value in values:
        subject = reader._derive_subject_from_document_reference(value)
        if subject and _same_business(field, stored, subject):
            return True
    return False


def _same_business(field: str, left: Any, right: Any) -> bool:
    left_day = _calendar_day(left)
    right_day = _calendar_day(right)
    if left_day and right_day:
        return left_day == right_day
    if field in _DATE_FIELDS and not left_day and not right_day:
        return str(left or "").strip() == str(right or "").strip()
    if field in _DATE_FIELDS:
        return False
    if field == "amount_value":
        try:
            if left is not None and right is not None and str(left).strip() and str(right).strip():
                return float(left) == float(right)
        except (TypeError, ValueError):
            pass
    return str(left or "").strip() == str(right or "").strip()


def _display(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()
