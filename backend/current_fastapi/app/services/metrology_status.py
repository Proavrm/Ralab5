"""Situation métrologique actuelle.

Une ligne de pilotage = un équipement + une règle active, ou un équipement
dont le plan reste à configurer. L'échéance et la date du dernier contrôle
sortent toujours de la même opération : la plus récente liée à cette règle.

L'historique complet reste dans qualite_metrology. Ces calculs n'en
conservent que la dernière opération applicable.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime
from typing import Optional

SITUATION_CONFORME = "Conforme"
SITUATION_A_ECHEANCE = "À échéance"
SITUATION_DEPASSE = "Dépassé"
SITUATION_A_CONTROLER = "À contrôler"
SITUATION_NON_CONFORME = "Non conforme"
SITUATION_SANS_CONTROLE = "Sans contrôle"
SITUATION_RESULT_MISSING = "Résultat non renseigné"
SITUATION_PLAN_A_CONFIGURER = "Plan à configurer"
SITUATION_NON_APPLICABLE = "Non applicable"

SITUATIONS = (
    SITUATION_CONFORME,
    SITUATION_A_ECHEANCE,
    SITUATION_DEPASSE,
    SITUATION_A_CONTROLER,
    SITUATION_NON_CONFORME,
    SITUATION_RESULT_MISSING,
    SITUATION_SANS_CONTROLE,
    SITUATION_PLAN_A_CONFIGURER,
    SITUATION_NON_APPLICABLE,
)

# Dernier étalonnage Valide. performed_on et valid_until viennent de la même
# ligne. Une vérification plus récente ne remplace pas cette date de calibrage.
LATEST_VALID_METROLOGY_JOIN = """
LEFT JOIN (
    SELECT equipment_id, performed_on, valid_until
    FROM (
        SELECT equipment_id, performed_on, valid_until,
               ROW_NUMBER() OVER (
                   PARTITION BY equipment_id
                   ORDER BY CASE WHEN performed_on IS NULL OR trim(performed_on) = '' THEN 1 ELSE 0 END,
                            performed_on DESC,
                            id DESC
               ) AS rn
        FROM qualite_metrology
        WHERE status = 'Valide'
          AND control_type = 'Étalonnage'
    )
    WHERE rn = 1
) m ON m.equipment_id = e.id
"""

_LATEST_OPERATION_ORDER = """
CASE WHEN performed_on IS NULL OR trim(performed_on) = '' THEN 1 ELSE 0 END,
performed_on DESC,
id DESC
"""


class AmbiguousMetrologyPlanError(Exception):
    """Plusieurs règles actives du même type : la règle doit être précisée."""


class MetrologyPlanLinkError(Exception):
    """Règle absente, rattachée à un autre équipement, ou type incohérent."""


def add_months(iso_day: str, months: int) -> Optional[str]:
    text = str(iso_day or "").strip()[:10]
    if not text or months is None:
        return None
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        return None
    month_index = parsed.month - 1 + int(months)
    year = parsed.year + month_index // 12
    month = month_index % 12 + 1
    day = min(parsed.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def days_until(valid_until: Optional[str], today: date) -> Optional[int]:
    text = str(valid_until or "").strip()[:10]
    if not text:
        return None
    try:
        due = date.fromisoformat(text)
    except ValueError:
        return None
    return (due - today).days


def classify_operation(status: Optional[str], valid_until: Optional[str], today: date) -> tuple[str, Optional[int]]:
    """Situation d'une règle dont la dernière opération est connue."""
    remaining = days_until(valid_until, today)
    normalized = str(status or "").strip()
    if normalized == "Non conforme":
        return SITUATION_NON_CONFORME, remaining
    if normalized == SITUATION_RESULT_MISSING:
        return SITUATION_RESULT_MISSING, remaining
    if normalized == "En cours" or remaining is None:
        return SITUATION_A_CONTROLER, remaining
    if remaining < 0:
        return SITUATION_DEPASSE, remaining
    if remaining <= 30:
        return SITUATION_A_CONTROLER, remaining
    if remaining <= 90:
        return SITUATION_A_ECHEANCE, remaining
    return SITUATION_CONFORME, remaining


def is_current_alert(row: dict, horizon_days: int) -> bool:
    """Même filtre pour le bandeau et /metrology/alerts."""
    situation = row.get("metrology_situation")
    if situation in (
        SITUATION_NON_APPLICABLE,
        SITUATION_PLAN_A_CONFIGURER,
        SITUATION_SANS_CONTROLE,
        SITUATION_RESULT_MISSING,
        SITUATION_CONFORME,
    ):
        return False
    if situation in (SITUATION_NON_CONFORME, SITUATION_DEPASSE):
        return True
    remaining = row.get("days_until_due")
    if remaining is None:
        return situation == SITUATION_A_CONTROLER
    return int(remaining) <= int(horizon_days)


def _as_bool(value) -> bool:
    return bool(int(value or 0))


def _plan_value(plan, key, default=""):
    if plan is None or key not in plan.keys():
        return default
    return plan[key]


def _validated_templates(conn) -> dict[int, dict]:
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "qualite_metrology_check_template" not in names:
        return {}
    rows = conn.execute(
        "SELECT id, name, version, review_status, active FROM qualite_metrology_check_template"
    ).fetchall()
    return {int(row["id"]): row for row in rows}


def _attach_plan_context(row: dict, plan, templates: dict[int, dict], without_operation: bool) -> None:
    """Ajoute la fréquence lisible et le modèle, sans changer la situation."""
    mode = str(_plan_value(plan, "frequency_mode") or "").strip()
    phase = str(_plan_value(plan, "frequency_phase") or "").strip()
    template_id = _plan_value(plan, "check_template_id", None)
    template = templates.get(int(template_id)) if template_id else None
    validated = bool(
        template
        and int(template["active"] or 0)
        and str(template["review_status"] or "") == "valide"
    )
    periodic_verification = (
        str(plan["control_type"] or "") == "Vérification"
        and mode != "before_use"
    )
    row["frequency_mode"] = mode
    row["frequency_text"] = str(_plan_value(plan, "frequency_text") or "")
    row["frequency_phase"] = phase
    row["check_template_id"] = int(template_id) if template_id else None
    row["template_name"] = str(template["name"] or "") if template else ""
    row["template_version"] = int(template["version"]) if template and template["version"] is not None else None
    row["verification_to_perform"] = bool(periodic_verification and without_operation and validated)


def _attach_usability(rows: list[dict]) -> None:
    from app.services.equipment_usability import summarize_status_rows

    grouped: dict[int, list] = {}
    for row in rows:
        grouped.setdefault(int(row["equipment_id"]), []).append(row)
    verdicts = {}
    for equipment_id, items in grouped.items():
        summary = summarize_status_rows(items)
        verdicts[equipment_id] = summary["verdict"] if summary else ""
    for row in rows:
        row["usability_verdict"] = verdicts.get(int(row["equipment_id"]), "")


def is_before_use_plan(plan) -> bool:
    """Une règle avant utilisation ne fixe pas la situation calendaire du matériel."""
    if "frequency_mode" not in plan.keys():
        return False
    return str(plan["frequency_mode"] or "").strip() == "before_use"


def _latest_rows(conn, partition_sql: str, where_sql: str) -> list:
    return conn.execute(
        f"""
        SELECT m.*, e.code AS eq_code, e.label AS eq_label, e.category AS eq_category
        FROM qualite_metrology m
        JOIN (
            SELECT id
            FROM (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY {partition_sql}
                           ORDER BY {_LATEST_OPERATION_ORDER}
                       ) AS rn
                FROM qualite_metrology
                WHERE {where_sql}
            )
            WHERE rn = 1
        ) latest ON latest.id = m.id
        JOIN qualite_equipment e ON e.id = m.equipment_id
        """
    ).fetchall()


def _operation_stamp(value) -> Optional[str]:
    text = str(value or "").strip()
    return text or None


def _load_latest_by_plan(conn) -> dict[int, dict]:
    found: dict[int, dict] = {}
    for row in _latest_rows(conn, "metrology_plan_id", "metrology_plan_id IS NOT NULL"):
        plan_id = row["metrology_plan_id"]
        if plan_id is None:
            continue
        found[int(plan_id)] = dict(row)
    return found


def _load_latest_unlinked(conn) -> dict[tuple[int, str], dict]:
    """Opérations sans règle, utilisables seulement si le rattachement est unique."""
    found: dict[tuple[int, str], dict] = {}
    for row in _latest_rows(
        conn,
        "equipment_id, control_type",
        "metrology_plan_id IS NULL",
    ):
        found[(int(row["equipment_id"]), str(row["control_type"] or ""))] = dict(row)
    return found


def list_status(
    conn,
    *,
    today: Optional[date] = None,
    equipment_id: Optional[int] = None,
    labo_code: Optional[str] = None,
    situation: Optional[str] = None,
    horizon_days: Optional[int] = None,
    equipment_type: Optional[str] = None,
    control_type: Optional[str] = None,
    include_inactive: bool = False,
    include_not_applicable: bool = False,
) -> list[dict]:
    current_day = today or date.today()
    if equipment_id:
        equipment_rows = conn.execute(
            "SELECT * FROM qualite_equipment WHERE id=?",
            [int(equipment_id)],
        ).fetchall()
        plan_rows = conn.execute(
            "SELECT * FROM qualite_metrology_plan WHERE active = 1 AND equipment_id=?",
            [int(equipment_id)],
        ).fetchall()
    else:
        equipment_rows = conn.execute("SELECT * FROM qualite_equipment").fetchall()
        plan_rows = conn.execute(
            "SELECT * FROM qualite_metrology_plan WHERE active = 1"
        ).fetchall()
    latest_by_plan = _load_latest_by_plan(conn)
    latest_unlinked = _load_latest_unlinked(conn)

    templates = _validated_templates(conn)
    plans_by_equipment: dict[int, list] = {}
    before_use_equipment: set[int] = set()
    active_type_count: dict[tuple[int, str], int] = {}
    for plan in plan_rows:
        equipment_id = int(plan["equipment_id"])
        if is_before_use_plan(plan):
            before_use_equipment.add(equipment_id)
            continue
        plans_by_equipment.setdefault(equipment_id, []).append(plan)
        type_key = (equipment_id, str(plan["control_type"] or ""))
        active_type_count[type_key] = active_type_count.get(type_key, 0) + 1

    wanted_labo = str(labo_code or "").strip().upper()
    wanted_type = str(equipment_type or "").strip()
    wanted_control = str(control_type or "").strip()
    wanted_situation = str(situation or "").strip()

    pilotage: list[dict] = []
    for equipment in equipment_rows:
        if not include_inactive and str(equipment["status"] or "") != "En service":
            continue
        labo = str(equipment["labo_code"] or "").strip().upper()
        if wanted_labo and labo != wanted_labo:
            continue
        eq_type = str(equipment["equipment_type"] or "").strip() if "equipment_type" in equipment.keys() else ""
        if wanted_type and eq_type != wanted_type:
            continue

        equipment_id = int(equipment["id"])
        required = _as_bool(equipment["metrology_required"]) if "metrology_required" in equipment.keys() else False
        active_plans = plans_by_equipment.get(equipment_id, [])
        if wanted_control:
            active_plans = [plan for plan in active_plans if str(plan["control_type"] or "") == wanted_control]

        base = {
            "equipment_id": equipment_id,
            "equipment_code": equipment["code"] or "",
            "equipment_label": equipment["label"] or "",
            "labo_code": equipment["labo_code"] or "",
            "equipment_type": eq_type,
            "usage_scope": (equipment["usage_scope"] or "") if "usage_scope" in equipment.keys() else "",
            "category": equipment["category"] or "",
            "equipment_status": equipment["status"] or "",
            "metrology_required": required,
            "plan_id": None,
            "control_type": "",
            "periodicity_months": None,
            "mode": None,
            "plan_reference": None,
            "last_operation_id": None,
            "last_performed_on": None,
            "last_valid_until": None,
            "last_operation_created_at": None,
            "last_operation_updated_at": None,
            "last_operation_status": None,
            "days_until_due": None,
            "metrology_situation": "",
            "due_date_overridden": False,
            "frequency_mode": "",
            "frequency_text": "",
            "frequency_phase": "",
            "check_template_id": None,
            "template_name": "",
            "template_version": None,
            "verification_to_perform": False,
            "usability_verdict": "",
        }

        if not active_plans:
            if wanted_control:
                continue
            if equipment_id in before_use_equipment:
                base["frequency_mode"] = "before_use"
                base["metrology_situation"] = ""
                pilotage.append(base)
                continue
            if required:
                base["metrology_situation"] = SITUATION_PLAN_A_CONFIGURER
            else:
                if not include_not_applicable and wanted_situation != SITUATION_NON_APPLICABLE:
                    continue
                base["metrology_situation"] = SITUATION_NON_APPLICABLE
            pilotage.append(base)
            continue

        for plan in active_plans:
            plan_id = int(plan["id"])
            control = str(plan["control_type"] or "")
            operation = latest_by_plan.get(plan_id)
            if operation is None and active_type_count.get((equipment_id, control), 0) == 1:
                operation = latest_unlinked.get((equipment_id, control))
            row = dict(base)
            row["plan_id"] = int(plan["id"])
            row["control_type"] = plan["control_type"] or ""
            row["periodicity_months"] = plan["periodicity_months"]
            row["mode"] = plan["mode"]
            row["plan_reference"] = plan["reference"]
            _attach_plan_context(row, plan, templates, operation is None)
            if operation is None:
                row["metrology_situation"] = SITUATION_SANS_CONTROLE
            else:
                situation_label, remaining = classify_operation(
                    operation.get("status"),
                    operation.get("valid_until"),
                    current_day,
                )
                row["last_operation_id"] = int(operation["id"])
                row["last_performed_on"] = operation.get("performed_on")
                row["last_valid_until"] = operation.get("valid_until")
                row["last_operation_created_at"] = _operation_stamp(operation.get("created_at"))
                row["last_operation_updated_at"] = _operation_stamp(operation.get("updated_at"))
                row["last_operation_status"] = operation.get("status")
                row["days_until_due"] = remaining
                row["metrology_situation"] = situation_label
                row["due_date_overridden"] = _as_bool(operation.get("due_date_overridden"))
                row["due_origin"] = operation.get("due_origin") or None
                row["_operation"] = operation
            pilotage.append(row)

    _attach_usability(pilotage)

    if wanted_situation:
        pilotage = [row for row in pilotage if row["metrology_situation"] == wanted_situation]
    if horizon_days is not None:
        kept = []
        for row in pilotage:
            if row["metrology_situation"] in (
                SITUATION_PLAN_A_CONFIGURER,
                SITUATION_SANS_CONTROLE,
                SITUATION_RESULT_MISSING,
            ):
                kept.append(row)
                continue
            if is_current_alert(row, horizon_days):
                kept.append(row)
        pilotage = kept

    pilotage.sort(key=lambda row: (
        row["days_until_due"] is None,
        row["days_until_due"] if row["days_until_due"] is not None else 10**9,
        row["equipment_code"],
        row["control_type"],
    ))
    return pilotage


def current_alerts(conn, *, days: int = 60, today: Optional[date] = None) -> list[dict]:
    rows = list_status(conn, today=today, include_inactive=False, include_not_applicable=False)
    alerts = []
    for row in rows:
        operation = row.get("_operation")
        if not operation:
            continue
        if not is_current_alert(row, days):
            continue
        payload = dict(operation)
        payload["days_until_due"] = row["days_until_due"]
        payload["metrology_situation"] = row["metrology_situation"]
        alerts.append(payload)
    alerts.sort(key=lambda item: (
        str(item.get("valid_until") or "9999-99-99"),
        str(item.get("eq_code") or ""),
        int(item.get("id") or 0),
    ))
    return alerts


def fetch_status(**kwargs) -> list[dict]:
    from app.core.database import connect_domain, get_db_path

    conn = connect_domain("core")
    try:
        rows = list_status(conn, **kwargs)
    finally:
        conn.close()
    for row in rows:
        row.pop("_operation", None)
    return rows


def count_due(conn, *, days: int = 60, today: Optional[date] = None) -> int:
    return len(current_alerts(conn, days=days, today=today))


def list_performed_situation(conn, *, equipment_id: int, today: Optional[date] = None) -> list[dict]:
    """Dernière opération réalisée par type de contrôle.

    La date de réalisation départage les opérations, puis l'identifiant,
    comme l'historique. Une règle sans opération ne produit pas de ligne.
    Une vérification avant utilisation réalisée reste visible.
    """
    current_day = today or date.today()
    equipment = conn.execute(
        "SELECT * FROM qualite_equipment WHERE id=?",
        [int(equipment_id)],
    ).fetchone()
    if equipment is None:
        return []
    operations = conn.execute(
        f"""
        SELECT m.*
        FROM qualite_metrology m
        JOIN (
            SELECT id
            FROM (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY control_type
                           ORDER BY {_LATEST_OPERATION_ORDER}
                       ) AS rn
                FROM qualite_metrology
                WHERE equipment_id=?
            ) ranked
            WHERE rn = 1
        ) latest ON latest.id = m.id
        ORDER BY m.control_type, m.id
        """,
        [int(equipment_id)],
    ).fetchall()
    plans = {
        int(row["id"]): row
        for row in conn.execute(
            "SELECT * FROM qualite_metrology_plan WHERE equipment_id=?",
            [int(equipment_id)],
        ).fetchall()
    }
    templates = _validated_templates(conn)
    equipment_type = str(equipment["equipment_type"] or "") if "equipment_type" in equipment.keys() else ""
    rows = []
    for operation in operations:
        def cell(key, default=None):
            return operation[key] if key in operation.keys() else default

        plan_key = cell("metrology_plan_id")
        plan = plans.get(int(plan_key)) if plan_key else None
        situation_label, remaining = classify_operation(
            cell("status"),
            cell("valid_until"),
            current_day,
        )
        row = {
            "equipment_id": int(equipment["id"]),
            "equipment_code": equipment["code"] or "",
            "equipment_label": equipment["label"] or "",
            "labo_code": equipment["labo_code"] or "",
            "equipment_type": equipment_type,
            "usage_scope": (equipment["usage_scope"] or "") if "usage_scope" in equipment.keys() else "",
            "category": equipment["category"] or "",
            "equipment_status": equipment["status"] or "",
            "metrology_required": _as_bool(equipment["metrology_required"]) if "metrology_required" in equipment.keys() else False,
            "plan_id": int(plan["id"]) if plan is not None else None,
            "control_type": cell("control_type") or "",
            "periodicity_months": plan["periodicity_months"] if plan is not None else None,
            "mode": plan["mode"] if plan is not None else None,
            "plan_reference": plan["reference"] if plan is not None else None,
            "last_operation_id": int(operation["id"]),
            "last_performed_on": cell("performed_on"),
            "last_valid_until": cell("valid_until"),
            "last_operation_created_at": _operation_stamp(cell("created_at")),
            "last_operation_updated_at": _operation_stamp(cell("updated_at")),
            "last_operation_status": cell("status"),
            "operation_provider": _operation_stamp(cell("provider")),
            "operation_reference": _operation_stamp(cell("reference")),
            "days_until_due": remaining,
            "metrology_situation": situation_label,
            "due_date_overridden": _as_bool(cell("due_date_overridden")),
            "due_origin": cell("due_origin") or None,
            "frequency_mode": "",
            "frequency_text": "",
            "frequency_phase": "",
            "check_template_id": None,
            "template_name": "",
            "template_version": None,
            "verification_to_perform": False,
            "usability_verdict": "",
        }
        if plan is not None:
            _attach_plan_context(row, plan, templates, False)
        rows.append(row)
    return rows


def fetch_performed_situation(equipment_id: int, *, today: Optional[date] = None) -> list[dict]:
    from app.core.database import connect_domain

    conn = connect_domain("core")
    try:
        return list_performed_situation(conn, equipment_id=equipment_id, today=today)
    finally:
        conn.close()


def count_situation(conn, situation: str, *, today: Optional[date] = None) -> int:
    """Même moteur que le pilotage, la fiche et l'utilisabilité."""
    rows = list_status(conn, today=today, include_inactive=True, include_not_applicable=False)
    return sum(1 for row in rows if row.get("metrology_situation") == situation)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
