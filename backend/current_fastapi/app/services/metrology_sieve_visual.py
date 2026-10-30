"""Plans de contrôle visuel avant utilisation des tamis.

Ces plans ne portent pas d'échéance. Ils ne remplacent pas l'étalonnage
et ne modifient ni le matériel, ni les opérations, ni les essais.
"""
from __future__ import annotations

from datetime import datetime

from app.services.metrology_status import now_iso

CLOTH = "Tamis toile métallique"
PLATE = "Tamis tôle perforée"
SIEVE_TYPES = (CLOTH, PLATE)
CONTROL_TYPE = "Vérification"
MODE = "Interne"
FREQUENCY_MODE = "before_use"
FREQUENCY_TEXT = "Avant chaque utilisation"
DESCRIPTION = "Contrôle visuel du tamis avant utilisation"
METHOD = "Contrôle visuel"
SOURCE = "Intervalles DST — contrôle visuel avant chaque utilisation"
MAITRISE_NOTE = (
    "Information documentaire du classeur de maîtrise, sans classification du parc : "
    "tamis < 4 mm, tamis ≥ 4 mm, tamis à barre ; Vérification interne ; Avant utilisation."
)
AUV_LABS = {"AUV", "PDC"}

_LOG_DDL = """
CREATE TABLE IF NOT EXISTS qualite_metrology_sieve_visual_batch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    row_id INTEGER NOT NULL,
    applied_on TEXT NOT NULL,
    rolled_back_on TEXT
);
"""


class SieveVisualError(Exception):
    pass


def new_batch_code(moment: datetime | None = None) -> str:
    current = moment or datetime.now()
    return "sieve-visual-" + current.strftime("%Y%m%dT%H%M%S")


def _ensure_log(conn) -> None:
    conn.executescript(_LOG_DDL)


def _targets(conn) -> list:
    marks = ",".join("?" for _ in SIEVE_TYPES)
    return conn.execute(
        f"""SELECT id, code, equipment_type, COALESCE(labo_code, '') AS labo_code
            FROM qualite_equipment
            WHERE equipment_type IN ({marks})
            ORDER BY equipment_type, code, id""",
        list(SIEVE_TYPES),
    ).fetchall()


def apply_sieve_visual_plans(conn, *, batch_code: str) -> dict:
    """Crée les deux règles et un plan before_use par tamis typé. Idempotent."""
    _ensure_log(conn)
    targets = _targets(conn)
    foreign = [
        f"{row['code']} ({row['labo_code']})"
        for row in targets
        if str(row["labo_code"] or "").strip().upper() in AUV_LABS
    ]
    if foreign:
        raise SieveVisualError("Périmètre AUV exclu : " + ", ".join(foreign))
    moment = now_iso()
    created_rules = []
    created_plans = []
    already_plans = 0
    try:
        rules = {}
        for equipment_type in SIEVE_TYPES:
            existing = conn.execute(
                """SELECT id FROM qualite_metrology_reference
                   WHERE equipment_type = ? AND control_type = ? AND frequency_mode = ? AND active = 1
                   ORDER BY id""",
                [equipment_type, CONTROL_TYPE, FREQUENCY_MODE],
            ).fetchall()
            if existing:
                rules[equipment_type] = int(existing[0]["id"])
                continue
            cursor = conn.execute(
                """INSERT INTO qualite_metrology_reference (
                       equipment_type, control_type, mode, active, frequency_text, frequency_mode,
                       usage_instructions, control_method, metrology_reference, validation_note,
                       needs_validation, created_at, updated_at
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,0,?,?)""",
                [
                    equipment_type, CONTROL_TYPE, MODE, 1, FREQUENCY_TEXT, FREQUENCY_MODE,
                    DESCRIPTION, METHOD, SOURCE, MAITRISE_NOTE, moment, moment,
                ],
            )
            rule_id = int(cursor.lastrowid)
            rules[equipment_type] = rule_id
            conn.execute(
                """INSERT INTO qualite_metrology_sieve_visual_batch
                   (batch_id, kind, row_id, applied_on) VALUES (?,?,?,?)""",
                [batch_code, "reference", rule_id, moment],
            )
            created_rules.append(rule_id)
        for row in targets:
            present = conn.execute(
                """SELECT id FROM qualite_metrology_plan
                   WHERE equipment_id = ? AND active = 1 AND frequency_mode = ? AND control_type = ?""",
                [int(row["id"]), FREQUENCY_MODE, CONTROL_TYPE],
            ).fetchone()
            if present:
                already_plans += 1
                continue
            cursor = conn.execute(
                """INSERT INTO qualite_metrology_plan (
                       equipment_id, control_type, periodicity_months, mode, active,
                       reference_rule_id, frequency_text, frequency_mode,
                       usage_instructions, control_method, created_at, updated_at
                   ) VALUES (?,?,NULL,?,1,?,?,?,?,?,?,?)""",
                [
                    int(row["id"]), CONTROL_TYPE, MODE, rules[row["equipment_type"]],
                    FREQUENCY_TEXT, FREQUENCY_MODE, DESCRIPTION, METHOD, moment, moment,
                ],
            )
            plan_id = int(cursor.lastrowid)
            conn.execute(
                """INSERT INTO qualite_metrology_sieve_visual_batch
                   (batch_id, kind, row_id, applied_on) VALUES (?,?,?,?)""",
                [batch_code, "plan", plan_id, moment],
            )
            created_plans.append(plan_id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "rules_created": len(created_rules),
        "plans_created": len(created_plans),
        "plans_already": already_plans,
        "targets": len(targets),
    }


def rollback_sieve_visual_batch(conn, batch_code: str, *, rolled_on: str | None = None) -> dict:
    """Supprime seulement les règles et plans créés par ce lot."""
    _ensure_log(conn)
    moment = rolled_on or now_iso()
    rows = conn.execute(
        """SELECT id, kind, row_id, rolled_back_on
           FROM qualite_metrology_sieve_visual_batch
           WHERE batch_id = ?
           ORDER BY CASE kind WHEN 'plan' THEN 0 ELSE 1 END, id""",
        [batch_code],
    ).fetchall()
    if not rows:
        raise SieveVisualError(f"Lot de contrôle visuel introuvable : {batch_code}")
    pending = [row for row in rows if not str(row["rolled_back_on"] or "").strip()]
    if not pending:
        return {"batch": batch_code, "deleted_plans": 0, "deleted_rules": 0, "already_rolled_back": True}
    deleted_plans = 0
    deleted_rules = 0
    try:
        for row in pending:
            if row["kind"] == "plan":
                plan = conn.execute(
                    """SELECT id, control_type, frequency_mode, periodicity_months
                       FROM qualite_metrology_plan WHERE id = ?""",
                    [int(row["row_id"])],
                ).fetchone()
                if plan is None:
                    continue
                if (
                    str(plan["control_type"] or "") != CONTROL_TYPE
                    or str(plan["frequency_mode"] or "") != FREQUENCY_MODE
                    or plan["periodicity_months"] is not None
                ):
                    raise SieveVisualError(f"Le plan {plan['id']} n'est plus un contrôle visuel before_use.")
                conn.execute("DELETE FROM qualite_metrology_plan WHERE id = ?", [int(plan["id"])])
                deleted_plans += 1
            elif row["kind"] == "reference":
                used = conn.execute(
                    "SELECT 1 FROM qualite_metrology_plan WHERE reference_rule_id = ? LIMIT 1",
                    [int(row["row_id"])],
                ).fetchone()
                if used:
                    raise SieveVisualError(f"La règle {row['row_id']} est encore utilisée par un plan.")
                conn.execute("DELETE FROM qualite_metrology_reference WHERE id = ?", [int(row["row_id"])])
                deleted_rules += 1
            else:
                raise SieveVisualError(f"Type de lot inconnu : {row['kind']}")
            conn.execute(
                "UPDATE qualite_metrology_sieve_visual_batch SET rolled_back_on = ? WHERE id = ?",
                [moment, int(row["id"])],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {
        "batch": batch_code,
        "deleted_plans": deleted_plans,
        "deleted_rules": deleted_rules,
        "already_rolled_back": False,
    }
