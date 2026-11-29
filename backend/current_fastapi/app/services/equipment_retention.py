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
    def __init__(
        self,
        operation_count: int = 0,
        session_count: int = 0,
        open_session_count: int = 0,
        message: str | None = None,
    ):
        self.operation_count = operation_count
        self.session_count = session_count
        self.open_session_count = open_session_count
        self._message = message or plan_delete_message("", "", {
            "operations": operation_count,
            "sessions": session_count,
            "open_sessions": open_session_count,
        })
        super().__init__(self._message)

    @property
    def message(self) -> str:
        return self._message


class MetrologyPlanRemovalError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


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


def plan_dependencies(conn: sqlite3.Connection, plan_id: int) -> dict:
    """Compte les opérations et les sessions qui retiennent une règle."""
    sessions = conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_check_session WHERE metrology_plan_id = ?",
        (plan_id,),
    ).fetchone()
    open_sessions = conn.execute(
        """SELECT COUNT(*) FROM qualite_metrology_check_session
           WHERE metrology_plan_id = ? AND status IN ('draft', 'in_progress')""",
        (plan_id,),
    ).fetchone()
    return {
        "operations": plan_operation_count(conn, plan_id),
        "sessions": int(sessions[0] if sessions else 0),
        "open_sessions": int(open_sessions[0] if open_sessions else 0),
    }


def plan_delete_message(code: str, control_type: str, links: dict) -> str:
    parts = []
    if links.get("operations"):
        parts.append(f"{int(links['operations'])} opération(s) dans l'historique")
    if links.get("sessions"):
        parts.append(f"{int(links['sessions'])} session(s) de vérification")
    if not parts:
        parts.append("une donnée liée")
    label = " — ".join(part for part in (code, control_type) if part)
    prefix = f"{label} : " if label else ""
    if links.get("operations") and links.get("sessions"):
        kept = "L'historique et les sessions sont conservés."
    elif links.get("sessions"):
        kept = "La session est conservée."
    else:
        kept = "L'historique est conservé."
    ongoing = " Une vérification est encore en cours." if links.get("open_sessions") else ""
    return (
        f"Suppression impossible : {prefix}{' et '.join(parts)}. "
        f"Désactivez la règle. {kept}{ongoing}"
    )


def _constraint_message(code: str, control_type: str) -> str:
    label = " — ".join(part for part in (code, control_type) if part)
    subject = f"la règle {label}" if label else "cette règle"
    return (
        f"Suppression impossible : {subject} est encore liée à une donnée. "
        "Désactivez la règle. Aucune session n'est supprimée."
    )


def _plan_ids(plan_ids) -> list[int]:
    found = []
    seen = set()
    for raw in plan_ids or []:
        try:
            uid = int(raw)
        except (TypeError, ValueError) as exc:
            raise MetrologyPlanRemovalError("Identifiant de règle invalide.", 400) from exc
        if uid in seen:
            continue
        seen.add(uid)
        found.append(uid)
    if not found:
        raise MetrologyPlanRemovalError("Aucune règle.", 400)
    return found


def remove_metrology_plans(plan_ids, action: str) -> dict:
    """Supprime ou désactive des règles dans une seule transaction."""
    from app.core.database import connect_domain
    from app.core.domain_connection import DatabaseIntegrityError
    from app.services.metrology_status import now_iso

    chosen = _blank_action(action)
    unique = sorted(_plan_ids(plan_ids))
    connection = connect_domain("core")
    try:
        rows = []
        for plan_id in unique:
            row = connection.execute(
                """SELECT p.id, p.active, p.control_type, e.code
                   FROM qualite_metrology_plan p
                   JOIN qualite_equipment e ON e.id = p.equipment_id
                   WHERE p.id=?
                   FOR UPDATE""",
                [plan_id],
            ).fetchone()
            if row is None:
                raise MetrologyPlanRemovalError("Règle métrologique non trouvée.", 404)
            rows.append(row)
        if chosen == "delete":
            blocked = []
            for row in rows:
                links = plan_dependencies(connection, int(row["id"]))
                if links["operations"] or links["sessions"]:
                    blocked.append(plan_delete_message(row["code"], row["control_type"], links))
            if blocked:
                raise MetrologyPlanInUseError(message=" ".join(blocked))
            for row in rows:
                try:
                    connection.execute("DELETE FROM qualite_metrology_plan WHERE id=?", [int(row["id"])])
                except DatabaseIntegrityError as exc:
                    raise MetrologyPlanInUseError(
                        message=_constraint_message(row["code"], row["control_type"]),
                    ) from exc
            connection.commit()
            return {"action": "delete", "count": len(rows)}
        changed = 0
        moment = now_iso()
        for row in rows:
            if int(row["active"] or 0):
                connection.execute(
                    "UPDATE qualite_metrology_plan SET active=0, updated_at=? WHERE id=?",
                    [moment, int(row["id"])],
                )
                changed += 1
        connection.commit()
        return {"action": "deactivate", "count": changed}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _blank_action(action: str) -> str:
    chosen = str(action or "").strip().lower()
    if chosen not in {"delete", "deactivate"}:
        raise MetrologyPlanRemovalError("Choisissez de supprimer ou de désactiver la règle.", 400)
    return chosen


def dependency_map(plan_ids) -> list[dict]:
    """Expose les dépendances avant que l'utilisateur ne choisisse l'action."""
    from app.core.database import connect_domain

    unique = _plan_ids(plan_ids)
    connection = connect_domain("core")
    try:
        found = []
        for plan_id in unique:
            exists = connection.execute(
                "SELECT 1 FROM qualite_metrology_plan WHERE id=?",
                [plan_id],
            ).fetchone()
            if exists is None:
                continue
            links = plan_dependencies(connection, plan_id)
            found.append({"plan_id": plan_id, **links})
        return found
    finally:
        connection.close()
