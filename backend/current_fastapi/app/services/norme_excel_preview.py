"""Atalho provisório: recebe um Excel e descreve a sua organização.

Não cria normas, edições nem aliases.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

PREVIEW_ROW_LIMIT = 8
PREVIEW_COLUMN_LIMIT = 40
COUNT_ROW_LIMIT = 5000
CELL_TEXT_LIMIT = 180


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    text = str(value).replace("\r", " ").replace("\n", " ").strip()
    if len(text) > CELL_TEXT_LIMIT:
        return text[:CELL_TEXT_LIMIT] + "…"
    return text


def describe_workbook(path: Path) -> dict:
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheets = []
    try:
        for worksheet in workbook.worksheets:
            headers: list[str] = []
            samples: list[list[str]] = []
            occupied = 0
            header_found = False
            for row in worksheet.iter_rows(values_only=True):
                values = [_cell_text(cell) for cell in row[:PREVIEW_COLUMN_LIMIT]]
                if not any(values):
                    continue
                occupied += 1
                if not header_found:
                    headers = values
                    header_found = True
                    continue
                if len(samples) < PREVIEW_ROW_LIMIT:
                    samples.append(values)
                if occupied >= COUNT_ROW_LIMIT:
                    break
            sheets.append({
                "name": worksheet.title,
                "headers": headers,
                "sample_rows": samples,
                "rows_seen": max(occupied - (1 if header_found else 0), 0),
                "rows_truncated": occupied >= COUNT_ROW_LIMIT,
            })
    finally:
        workbook.close()
    return {"sheets": sheets}


def store_norme_workbook(content: bytes, original_name: str, storage_root: Path) -> dict:
    folder = storage_root / "qualite" / "normes-import"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = Path(original_name).suffix.lower() or ".xlsx"
    stamped = folder / f"normes-{stamp}{suffix}"
    latest = folder / f"latest{suffix}"
    stamped.write_bytes(content)
    latest.write_bytes(content)
    description = describe_workbook(latest)
    payload = {
        "original_name": original_name,
        "stored_name": stamped.name,
        "latest_name": latest.name,
        **description,
    }
    (folder / "latest-preview.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def store_norme_address_file(content: bytes, original_name: str, storage_root: Path) -> dict:
    folder = storage_root / "qualite" / "normes-import"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = Path(original_name).suffix.lower() or ".txt"
    stamped = folder / f"adresse-{stamp}{suffix}"
    latest = folder / f"adresse-latest{suffix}"
    stamped.write_bytes(content)
    latest.write_bytes(content)
    text = _decode_text(content).strip()
    payload = {
        "original_name": original_name,
        "stored_name": stamped.name,
        "latest_name": latest.name,
        "text": text[:4000],
    }
    (folder / "adresse-latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload
