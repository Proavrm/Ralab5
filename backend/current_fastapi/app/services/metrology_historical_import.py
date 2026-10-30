"""Import réversible des opérations datées de l'onglet Étalonnage.

L'échéance enregistrée est celle du fichier. Elle n'est pas recalculée
depuis le plan, et elle n'est pas une surcharge manuelle.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

import openpyxl

from app.services.equipment_inventory_reprise import inventory_path
from app.services.metrology_frequency import fold_text
from app.services.metrology_reference_import import (
    _header_index,
    _rows,
    load_workbook_readonly,
    norm_code,
)
from app.services.metrology_status import SITUATION_RESULT_MISSING, now_iso

SOURCE_SHEET = "Étalonnage"
CONTROL_TYPE = "Étalonnage"
RESULT_STATUS = SITUATION_RESULT_MISSING
HISTORICAL_NOTE = "Opération historique importée - certificat non disponible"
DUE_ORIGIN_SOURCE = "source"
AUV_LABS = {"AUV", "PDC"}


class HistoricalImportError(Exception):
    def __init__(self, message: str, rejected: list | None = None):
        super().__init__(message)
        self.rejected = list(rejected or [])


def source_fingerprint(
    source_file: str,
    source_sheet: str,
    source_row: int,
    equipment_id: int,
    performed_on: str,
    control_type: str,
) -> str:
    return "|".join([
        str(source_file or "").strip(),
        str(source_sheet or "").strip(),
        str(int(source_row)),
        str(int(equipment_id)),
        str(performed_on or "").strip(),
        str(control_type or "").strip(),
    ])


def _iso_date(value: str) -> str | None:
    """None si vide. Chaîne vide si le texte n'est pas une date."""
    text = str(value or "").strip()
    if not text:
        return None
    head = text[:10]
    try:
        return date.fromisoformat(head).isoformat()
    except ValueError:
        pass
    match = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", text)
    if not match:
        return ""
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def _months(value: str) -> int | None:
    text = str(value or "").strip().replace(",", ".")
    if re.fullmatch(r"\d+", text):
        months = int(text)
    elif re.fullmatch(r"\d+\.0+", text):
        months = int(float(text))
    else:
        return None
    return months if months > 0 else None


def _useful(value: str) -> str:
    text = str(value or "").strip()
    if text in {"", "/", "-", "—", "–"}:
        return ""
    return text


def read_etalonnage_sheet(path: Path, *, data_only: bool = True) -> dict:
    book = load_workbook_readonly(Path(path)) if data_only else openpyxl.load_workbook(Path(path), read_only=True, data_only=False)
    try:
        sheet = next((name for name in book.sheetnames if fold_text(name) == "etalonnage"), None)
        if sheet is None:
            raise HistoricalImportError("Onglet Étalonnage introuvable.")
        rows = _rows(book[sheet])
    finally:
        book.close()
    header = _header_index(rows, ("code", "derniere date", "periodicite"))
    if header is None:
        raise HistoricalImportError("En-tête de l'onglet Étalonnage introuvable.")
    titles = [fold_text(item).lstrip("* ").strip() for item in rows[header]]

    def col(*names):
        for name in names:
            if name in titles:
                return titles.index(name)
        return None

    code_i = col("code")
    type_i = col("type d'operation")
    period_i = col("periodicite (mois)", "periodicite")
    performed_i = col("derniere date")
    due_i = col("prochaine echeance")
    label_i = col("designation")
    provider_i = col("organisme")
    certificate_i = next((index for index, title in enumerate(titles) if "certificat" in title), None)
    conformity_i = col("conformite")
    comment_i = col("commentaire")
    missing = [
        label for label, index in (
            ("Code", code_i),
            ("Type d'opération", type_i),
            ("Périodicité (mois)", period_i),
            ("Dernière date", performed_i),
            ("Prochaine échéance", due_i),
        ) if index is None
    ]
    if missing:
        raise HistoricalImportError("Colonnes manquantes : " + ", ".join(missing))

    def cell(row, index):
        if index is None or index >= len(row):
            return ""
        return row[index]

    parsed = []
    for offset, row in enumerate(rows[header + 1 :], start=header + 2):
        code = norm_code(cell(row, code_i))
        if not code:
            continue
        performed = _iso_date(cell(row, performed_i))
        parsed.append({
            "source_file": Path(path).name,
            "source_sheet": sheet,
            "source_row": offset,
            "code": code,
            "label": cell(row, label_i),
            "control_type": cell(row, type_i).strip(),
            "periodicity_text": cell(row, period_i),
            "performed_raw": cell(row, performed_i),
            "performed_on": performed,
            "valid_until": _iso_date(cell(row, due_i)),
            "provider": _useful(cell(row, provider_i)),
            "certificate": _useful(cell(row, certificate_i)),
            "conformity": _useful(cell(row, conformity_i)),
            "comment": _useful(cell(row, comment_i)),
            "dated": performed is not None,
        })
    return {"sheet": sheet, "rows": parsed}


def _park(conn) -> tuple[dict, dict, set]:
    equipment = {}
    for row in conn.execute(
        "SELECT id, code, equipment_type, labo_code, metrology_required FROM qualite_equipment"
    ):
        equipment.setdefault(norm_code(row["code"]), []).append(row)
    plans = {}
    for row in conn.execute(
        """SELECT id, equipment_id, control_type, periodicity_months, mode
           FROM qualite_metrology_plan WHERE active = 1"""
    ):
        plans.setdefault(int(row["equipment_id"]), []).append(row)
    known = {
        str(row["source_fingerprint"])
        for row in conn.execute(
            """SELECT source_fingerprint FROM qualite_metrology
               WHERE source_fingerprint IS NOT NULL AND trim(source_fingerprint) != ''"""
        )
    }
    return equipment, plans, known


def classify_historical_rows(conn, path: Path, *, data_only: bool = True) -> dict:
    sheet = read_etalonnage_sheet(path, data_only=data_only)
    equipment, plans, known = _park(conn)
    dated = [row for row in sheet["rows"] if row["dated"]]
    excluded = [row for row in sheet["rows"] if not row["dated"] and row["performed_on"] is None and not str(row["performed_raw"] or "").strip()]
    decisions = []
    for row in sheet["rows"]:
        if row["performed_on"] is None and not str(row["performed_raw"] or "").strip():
            continue
        reasons = _rejection_reasons(row, equipment, plans)
        item = {
            "source_row": row["source_row"],
            "code": row["code"],
            "performed_on": row["performed_on"] or None,
            "valid_until": row["valid_until"] or None,
            "source_periodicity_months": _months(row["periodicity_text"]),
            "control_type": row["control_type"],
        }
        if reasons:
            item["decision"] = "rejected"
            item["reasons"] = reasons
        else:
            matches = equipment[row["code"]]
            chosen = matches[0]
            plan = next(
                plan for plan in plans[int(chosen["id"])]
                if str(plan["control_type"] or "").strip() == CONTROL_TYPE
            )
            fingerprint = source_fingerprint(
                row["source_file"], row["source_sheet"], row["source_row"],
                int(chosen["id"]), row["performed_on"], CONTROL_TYPE,
            )
            item.update({
                "equipment_id": int(chosen["id"]),
                "equipment_type": str(chosen["equipment_type"] or ""),
                "metrology_plan_id": int(plan["id"]),
                "plan_periodicity_months": plan["periodicity_months"],
                "plan_mode": plan["mode"],
                "fingerprint": fingerprint,
                "provider": row["provider"],
                "certificate": row["certificate"],
                "comment": row["comment"],
                "source_file": row["source_file"],
                "source_sheet": row["source_sheet"],
            })
            item["decision"] = "already" if fingerprint in known else "ready"
        decisions.append(item)
    return {
        "sheet": sheet["sheet"],
        "dated": len(dated),
        "excluded_without_date": len(excluded),
        "invalid_date": sum(1 for row in sheet["rows"] if row["performed_on"] == ""),
        "ready": sum(1 for row in decisions if row["decision"] == "ready"),
        "already": sum(1 for row in decisions if row["decision"] == "already"),
        "rejected": [row for row in decisions if row["decision"] == "rejected"],
        "decisions": decisions,
    }


def _rejection_reasons(row: dict, equipment: dict, plans: dict) -> list[str]:
    reasons = []
    if row["performed_on"] == "":
        reasons.append("date d'étalonnage illisible")
    elif not row["performed_on"]:
        reasons.append("date d'étalonnage absente")
    if str(row["control_type"] or "").strip() == "":
        reasons.append("type de contrôle absent")
    elif fold_text(row["control_type"]) != fold_text(CONTROL_TYPE) or str(row["control_type"]).strip() != CONTROL_TYPE:
        if fold_text(row["control_type"]) != fold_text(CONTROL_TYPE):
            reasons.append(f"type de contrôle {row['control_type'] or 'absent'}")
        else:
            reasons.append(f"type de contrôle non strict : {row['control_type']}")
    if row["valid_until"] == "":
        reasons.append("échéance source illisible")
    elif not row["valid_until"]:
        reasons.append("échéance source absente")
    if _months(row["periodicity_text"]) is None:
        reasons.append("périodicité source absente")
    if row["conformity"]:
        reasons.append("la source contient une conformité, elle n'est pas interprétée")
    matches = equipment.get(row["code"], [])
    if len(matches) == 0:
        reasons.append("aucun matériel RaLab pour ce code")
    elif len(matches) > 1:
        reasons.append("plusieurs matériels portent ce code")
    else:
        chosen = matches[0]
        lab = str(chosen["labo_code"] or "").strip().upper()
        if lab in AUV_LABS:
            reasons.append("matériel du périmètre AUV")
        if not str(chosen["equipment_type"] or "").strip():
            reasons.append("matériel sans type")
        active = [
            plan for plan in plans.get(int(chosen["id"]), [])
            if str(plan["control_type"] or "").strip() == CONTROL_TYPE
        ]
        if len(active) == 0:
            reasons.append("aucun plan d'étalonnage actif")
        elif len(active) > 1:
            reasons.append("plusieurs plans d'étalonnage actifs")
    return reasons


def apply_historical_etalonnage(conn, path: Path, *, batch_code: str, data_only: bool = True) -> dict:
    """Insère les lignes prêtes. N'écrit rien si une ligne datée est rejetée."""
    preview = classify_historical_rows(conn, path, data_only=data_only)
    if preview["rejected"]:
        raise HistoricalImportError(
            f"{len(preview['rejected'])} ligne(s) datée(s) rejetée(s). Aucune opération écrite.",
            preview["rejected"],
        )
    ready = [row for row in preview["decisions"] if row["decision"] == "ready"]
    moment = now_iso()
    created = []
    try:
        for row in ready:
            notes = HISTORICAL_NOTE
            if row["comment"]:
                notes = f"{HISTORICAL_NOTE}\n{row['comment']}"
            cursor = conn.execute(
                """INSERT INTO qualite_metrology (
                       equipment_id, control_type, status, reference, provider,
                       performed_on, valid_until, notes, due_date_overridden, override_reason,
                       metrology_plan_id, source_periodicity_months, source_file, source_sheet,
                       source_row, source_fingerprint, due_origin, import_batch, created_at, updated_at
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [
                    row["equipment_id"], CONTROL_TYPE, RESULT_STATUS,
                    row["certificate"] or None, row["provider"] or None,
                    row["performed_on"], row["valid_until"], notes,
                    0, None, row["metrology_plan_id"], row["source_periodicity_months"],
                    row["source_file"], row["source_sheet"], row["source_row"],
                    row["fingerprint"], DUE_ORIGIN_SOURCE, batch_code, moment, moment,
                ],
            )
            operation_id = int(cursor.lastrowid)
            conn.execute(
                """INSERT INTO qualite_metrology_import_log (
                       batch_id, operation_id, equipment_id, source_fingerprint,
                       source_file, source_sheet, source_row, applied_on
                   ) VALUES (?,?,?,?,?,?,?,?)""",
                [
                    batch_code, operation_id, row["equipment_id"], row["fingerprint"],
                    row["source_file"], row["source_sheet"], row["source_row"], moment,
                ],
            )
            created.append(operation_id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "created": len(created),
        "already": preview["already"],
        "dated": preview["dated"],
        "operation_ids": created,
    }


def rollback_historical_import(conn, batch_code: str, *, rolled_on: str | None = None) -> dict:
    """Supprime seulement les opérations de ce lot. Plans, matériels et essais restent."""
    moment = rolled_on or now_iso()
    operations = conn.execute(
        "SELECT id, status, due_origin FROM qualite_metrology WHERE import_batch = ?",
        [batch_code],
    ).fetchall()
    logs = conn.execute(
        "SELECT id, rolled_back_on, operation_id FROM qualite_metrology_import_log WHERE batch_id = ?",
        [batch_code],
    ).fetchall()
    if not operations and not logs:
        raise HistoricalImportError(f"Lot d'opérations introuvable : {batch_code}")
    if not operations:
        if logs and all(str(row["rolled_back_on"] or "").strip() for row in logs):
            return {"batch": batch_code, "deleted": 0, "already_rolled_back": True}
        raise HistoricalImportError(f"Lot incohérent : {batch_code}")
    unexpected = [
        int(row["id"]) for row in operations
        if str(row["status"] or "") != RESULT_STATUS or str(row["due_origin"] or "") != DUE_ORIGIN_SOURCE
    ]
    if unexpected:
        raise HistoricalImportError(
            "Des opérations du lot ne sont plus des imports historiques à échéance source."
        )
    try:
        conn.execute("DELETE FROM qualite_metrology WHERE import_batch = ?", [batch_code])
        conn.execute(
            """UPDATE qualite_metrology_import_log
               SET rolled_back_on = ?
               WHERE batch_id = ? AND (rolled_back_on IS NULL OR trim(rolled_back_on) = '')""",
            [moment, batch_code],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"batch": batch_code, "deleted": len(operations), "already_rolled_back": False}


def new_batch_code(moment: datetime | None = None) -> str:
    current = moment or datetime.now()
    return "historique-etalonnage-" + current.strftime("%Y%m%dT%H%M%S")


def live_source_path() -> Path:
    return inventory_path()
