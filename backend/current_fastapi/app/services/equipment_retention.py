"""Refuse la suppression physique d'un matériel déjà lié à des données."""
from __future__ import annotations

import re
import sqlite3

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_OWN_TABLES = {
    "qualite_equipment",
    "qualite_metrology",
    "qualite_metrology_plan",
    "qualite_metrology_documents",
}


class EquipmentRetentionError(Exception):
    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__(self.message)

    @property
    def message(self) -> str:
        detail = " ; ".join(self.reasons)
        return (
            "Suppression impossible : ce matériel a des données liées "
            f"({detail}). Passez-le hors service, réformé, non utilisé ou archivé."
        )


class MetrologyPlanInUseError(Exception):
    def __init__(self, operation_count: int):
        self.operation_count = operation_count
        super().__init__(self.message)

    @property
    def message(self) -> str:
        return (
            f"Suppression impossible : cette règle a {self.operation_count} "
            "opération(s) dans l'historique. Désactivez-la. L'historique est conservé."
        )


def _safe_ident(name: str) -> str | None:
    text = str(name or "")
    if _IDENTIFIER.match(text):
        return text
    return None


def retention_reasons(conn: sqlite3.Connection, equipment_id: int) -> list[str]:
    reasons: list[str] = []
    operations = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology WHERE equipment_id = ?",
        (equipment_id,),
    ).fetchone()[0]
    if operations:
        reasons.append(f"{int(operations)} opération(s) métrologique(s)")

    documents = conn.execute(
        """
        SELECT COUNT(*)
        FROM qualite_metrology_documents d
        JOIN qualite_metrology m ON m.id = d.metrology_id
        WHERE m.equipment_id = ?
        """,
        (equipment_id,),
    ).fetchone()
    if documents and int(documents[0]):
        reasons.append(f"{int(documents[0])} document(s) associé(s)")

    used_plans = conn.execute(
        """
        SELECT COUNT(DISTINCT p.id)
        FROM qualite_metrology_plan p
        JOIN qualite_metrology m ON m.metrology_plan_id = p.id
        WHERE p.equipment_id = ?
        """,
        (equipment_id,),
    ).fetchone()[0]
    if used_plans:
        reasons.append(f"{int(used_plans)} règle(s) déjà utilisée(s)")

    life_table = conn.execute("SELECT to_regclass('qualite_equipment_life_event')").fetchone()
    if life_table and life_table[0]:
        life_events = conn.execute(
            "SELECT COUNT(*) FROM qualite_equipment_life_event WHERE equipment_id=?",
            (equipment_id,),
        ).fetchone()[0]
        if life_events:
            reasons.append(f"{int(life_events)} événement(s) de vie du matériel")

    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    for table in tables:
        name = _safe_ident(table[0])
        if not name or name in _OWN_TABLES or name.startswith("sqlite_") or name.startswith("qualite_equipment_life_"):
            continue
        columns = conn.execute(f"PRAGMA table_info({name})").fetchall()
        for column in columns:
            col = _safe_ident(column[1])
            if not col:
                continue
            if col != "equipment_id" and not col.endswith("_equipment_id"):
                continue
            count = conn.execute(
                f"SELECT COUNT(*) FROM {name} WHERE {col} = ?",
                (equipment_id,),
            ).fetchone()[0]
            if count:
                reasons.append(f"{int(count)} lien(s) dans {name}.{col}")
    return reasons


def plan_operation_count(conn: sqlite3.Connection, plan_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology WHERE metrology_plan_id = ?",
        (plan_id,),
    ).fetchone()
    return int(row[0] if row else 0)
