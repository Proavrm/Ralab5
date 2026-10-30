"""Référentiel métrologique : règles génériques, jamais recopiées toutes seules sur un plan."""
from __future__ import annotations

import sqlite3
from typing import Optional

from app.core.database import get_db_path
from app.models.qualite import MetrologyReferenceRecord, MetrologyReferenceUpdateSchema, MetrologyReferenceWriteSchema
from app.services.metrology_frequency import parse_frequency
from app.services.metrology_status import now_iso

_COLUMNS = (
    "equipment_type", "control_type", "mode", "active",
    "test_reference", "metrology_reference", "procedure_reference",
    "acceptance_criteria", "emt", "control_method", "control_equipment_type",
    "usage_instructions", "frequency_text", "frequency_mode",
    "interval_value", "interval_unit", "occurrences", "occurrence_period_unit",
    "trigger_event", "minimum_interval_value", "minimum_interval_unit",
    "periodicity_months", "needs_validation", "validation_note",
    "check_template_id",
    "initial_periodicity_months", "nominal_periodicity_months", "transition_mode",
)


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    return conn


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class MetrologyReferenceRepository:
    def _links(self, con: sqlite3.Connection, reference_id: int) -> list[dict]:
        rows = con.execute(
            """SELECT id, equipment_id, control_equipment_type
               FROM qualite_metrology_control_link
               WHERE reference_rule_id = ?
               ORDER BY id""",
            [reference_id],
        ).fetchall()
        return [
            {
                "uid": row["id"],
                "equipment_id": row["equipment_id"],
                "control_equipment_type": row["control_equipment_type"],
            }
            for row in rows
        ]

    def _record(self, con: sqlite3.Connection, row: sqlite3.Row) -> MetrologyReferenceRecord:
        record = MetrologyReferenceRecord(
            uid=row["id"],
            equipment_type=row["equipment_type"],
            control_type=row["control_type"],
            mode=row["mode"],
            active=bool(row["active"]),
            test_reference=row["test_reference"],
            metrology_reference=row["metrology_reference"],
            procedure_reference=row["procedure_reference"],
            acceptance_criteria=row["acceptance_criteria"],
            emt=row["emt"],
            control_method=row["control_method"],
            control_equipment_type=row["control_equipment_type"],
            usage_instructions=row["usage_instructions"],
            frequency_text=row["frequency_text"],
            frequency_mode=row["frequency_mode"],
            interval_value=row["interval_value"],
            interval_unit=row["interval_unit"],
            occurrences=row["occurrences"],
            occurrence_period_unit=row["occurrence_period_unit"],
            trigger_event=row["trigger_event"],
            minimum_interval_value=row["minimum_interval_value"],
            minimum_interval_unit=row["minimum_interval_unit"],
            periodicity_months=row["periodicity_months"],
            needs_validation=bool(row["needs_validation"]),
            validation_note=row["validation_note"],
            check_template_id=row["check_template_id"] if "check_template_id" in row.keys() else None,
            initial_periodicity_months=row["initial_periodicity_months"] if "initial_periodicity_months" in row.keys() else None,
            nominal_periodicity_months=row["nominal_periodicity_months"] if "nominal_periodicity_months" in row.keys() else None,
            transition_mode=row["transition_mode"] if "transition_mode" in row.keys() else None,
            created_at=row["created_at"] or "",
            updated_at=row["updated_at"] or "",
        )
        record.control_links = self._links(con, row["id"])
        return record

    def list(
        self,
        *,
        equipment_type: Optional[str] = None,
        control_type: Optional[str] = None,
        mode: Optional[str] = None,
        needs_validation: Optional[bool] = None,
        search: Optional[str] = None,
        include_inactive: bool = False,
    ) -> list[MetrologyReferenceRecord]:
        clauses = []
        params: list = []
        if not include_inactive:
            clauses.append("active = 1")
        if equipment_type:
            clauses.append("equipment_type = ?")
            params.append(equipment_type)
        if control_type:
            clauses.append("control_type = ?")
            params.append(control_type)
        if mode:
            clauses.append("mode = ?")
            params.append(mode)
        if needs_validation is True:
            clauses.append("needs_validation = 1")
        elif needs_validation is False:
            clauses.append("needs_validation = 0")
        if search:
            clauses.append(
                """(
                    equipment_type LIKE ? OR control_type LIKE ? OR COALESCE(frequency_text,'') LIKE ?
                    OR COALESCE(emt,'') LIKE ? OR COALESCE(control_equipment_type,'') LIKE ?
                    OR COALESCE(test_reference,'') LIKE ? OR COALESCE(metrology_reference,'') LIKE ?
                    OR COALESCE(procedure_reference,'') LIKE ?
                )"""
            )
            needle = f"%{search.strip()}%"
            params.extend([needle] * 8)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        con = _db()
        try:
            rows = con.execute(
                f"SELECT * FROM qualite_metrology_reference {where} ORDER BY equipment_type, control_type, id",
                params,
            ).fetchall()
            return [self._record(con, row) for row in rows]
        finally:
            con.close()

    def get(self, uid: int) -> Optional[MetrologyReferenceRecord]:
        con = _db()
        try:
            row = con.execute("SELECT * FROM qualite_metrology_reference WHERE id=?", [uid]).fetchone()
            return self._record(con, row) if row else None
        finally:
            con.close()

    def get_row(self, uid: int) -> Optional[sqlite3.Row]:
        con = _db()
        try:
            return con.execute("SELECT * FROM qualite_metrology_reference WHERE id=?", [uid]).fetchone()
        finally:
            con.close()

    def links_for(self, uid: int) -> list[sqlite3.Row]:
        con = _db()
        try:
            return con.execute(
                """SELECT * FROM qualite_metrology_control_link
                   WHERE reference_rule_id = ? ORDER BY id""",
                [uid],
            ).fetchall()
        finally:
            con.close()

    def create(self, data: MetrologyReferenceWriteSchema) -> MetrologyReferenceRecord:
        parsed = parse_frequency(data.frequency_text)
        values = {
            "equipment_type": data.equipment_type.strip(),
            "control_type": data.control_type.strip(),
            "mode": _clean(data.mode),
            "active": 1 if data.active else 0,
            "test_reference": _clean(data.test_reference),
            "metrology_reference": _clean(data.metrology_reference),
            "procedure_reference": _clean(data.procedure_reference),
            "acceptance_criteria": _clean(data.acceptance_criteria),
            "emt": _clean(data.emt),
            "control_method": _clean(data.control_method),
            "control_equipment_type": _clean(data.control_equipment_type),
            "usage_instructions": _clean(data.usage_instructions),
            "check_template_id": data.check_template_id,
            **parsed,
            "needs_validation": 1 if parsed["needs_validation"] else 0,
        }
        columns = ", ".join(_COLUMNS)
        marks = ", ".join("?" for _ in _COLUMNS)
        con = _db()
        try:
            cur = con.execute(
                f"INSERT INTO qualite_metrology_reference ({columns}) VALUES ({marks})",
                [values[name] for name in _COLUMNS],
            )
            uid = cur.lastrowid
            for equipment_id in data.control_equipment_ids:
                con.execute(
                    """INSERT INTO qualite_metrology_control_link
                       (reference_rule_id, equipment_id, control_equipment_type)
                       VALUES (?,?,?)""",
                    [uid, int(equipment_id), values["control_equipment_type"]],
                )
            con.commit()
        finally:
            con.close()
        return self.get(uid)

    def update(self, uid: int, data: MetrologyReferenceUpdateSchema) -> Optional[MetrologyReferenceRecord]:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get(uid)
        if "frequency_text" in fields:
            parsed = parse_frequency(fields["frequency_text"])
            fields.pop("frequency_text")
            fields.update(parsed)
            fields["needs_validation"] = 1 if parsed["needs_validation"] else 0
        if "active" in fields:
            fields["active"] = 1 if fields["active"] else 0
        for key in (
            "equipment_type", "control_type", "mode", "test_reference", "metrology_reference",
            "procedure_reference", "acceptance_criteria", "emt", "control_method",
            "control_equipment_type", "usage_instructions",
        ):
            if key in fields:
                fields[key] = _clean(fields[key])
        fields["updated_at"] = now_iso()
        sets = ", ".join(f"{key}=?" for key in fields)
        con = _db()
        try:
            existing = con.execute("SELECT 1 FROM qualite_metrology_reference WHERE id=?", [uid]).fetchone()
            if existing is None:
                return None
            con.execute(
                f"UPDATE qualite_metrology_reference SET {sets} WHERE id=?",
                list(fields.values()) + [uid],
            )
            con.commit()
        finally:
            con.close()
        return self.get(uid)
