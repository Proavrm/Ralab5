"""
app/repositories/qualite_repository.py
"""
from __future__ import annotations
import sqlite3
from datetime import date, datetime, timedelta
from typing import Optional
from app.core.database import get_db_path
from app.models.qualite import (
    EquipmentRecord, MetrologyRecord, ProcedureRecord, StandardRecord, NcRecord,
    MetrologyPlanRecord, MetrologyDocumentRecord,
    EquipmentCreateSchema, EquipmentUpdateSchema,
    MetrologyCreateSchema, MetrologyUpdateSchema,
    MetrologyPlanCreateSchema, MetrologyPlanUpdateSchema,
    MetrologyDocumentCreateSchema,
    ProcedureCreateSchema, ProcedureUpdateSchema,
    StandardCreateSchema, StandardUpdateSchema,
    NcCreateSchema, NcUpdateSchema,
)
from app.services.metrology_status import (
    LATEST_VALID_METROLOGY_JOIN,
    AmbiguousMetrologyPlanError,
    MetrologyPlanLinkError,
    SITUATION_RESULT_MISSING,
    add_months,
    count_due,
    count_situation,
    current_alerts,
    now_iso,
)


def _get_db():
    from app.core.database import connect_domain

    return connect_domain("core")


class IdenticalPlanExists(Exception):
    """Une règle active identique existe déjà pour ce matériel."""

    def __init__(self, control_type: str):
        self.control_type = control_type
        super().__init__(control_type)


_PLAN_IDENTITY = (
    "control_type",
    "periodicity_months",
    "mode",
    "reference",
    "default_provider",
    "intermediate_check",
    "intermediate_description",
    "frequency_text",
    "frequency_mode",
    "frequency_phase",
)


def _today() -> str:
    return date.today().isoformat()


def _identity_value(key: str, value):
    if key == "intermediate_check":
        return 1 if value in (True, 1, "1") else 0
    if key == "periodicity_months":
        if value is None or value == "":
            return None
        return int(value)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _identity_from_mapping(values) -> tuple:
    return tuple(_identity_value(key, values.get(key)) for key in _PLAN_IDENTITY)


def _identity_from_row(row) -> tuple:
    return tuple(
        _identity_value(key, row[key] if key in row.keys() else None)
        for key in _PLAN_IDENTITY
    )


def _lock_type_plans(con, equipment_id: int, control_type: str):
    """Verrouille le matériel, puis les règles actives de ce type."""
    con.execute("SELECT id FROM qualite_equipment WHERE id=? FOR UPDATE", [equipment_id])
    return con.execute(
        """SELECT * FROM qualite_metrology_plan
           WHERE equipment_id=? AND control_type=? AND active=1
           ORDER BY id
           FOR UPDATE""",
        [equipment_id, control_type],
    ).fetchall()


def _raise_if_identical(rows, signature, *, except_id: int | None = None) -> None:
    for row in rows:
        if except_id is not None and int(row["id"]) == int(except_id):
            continue
        if _identity_from_row(row) == signature:
            raise IdenticalPlanExists(str(row["control_type"] or ""))


# ═══════════════════════════════════════════════════════════════════════════════
# EQUIPMENT
# ═══════════════════════════════════════════════════════════════════════════════
class EquipmentRepository:
    def _row(self, r: sqlite3.Row) -> EquipmentRecord:
        k = r.keys()
        return EquipmentRecord(
            uid=r["id"], code=r["code"], label=r["label"],
            category=r["category"], domain=r["domain"],
            status=r["status"], serial_number=r["serial_number"],
            supplier=r["supplier"],             purchase_date=r["purchase_date"],
            lieu=r["lieu"],
            labo_code=(r["labo_code"] or "") if "labo_code" in k else None,
            etalonnage_interval=r["etalonnage_interval"],
            verification_interval=r["verification_interval"],
            presence=r["presence"], notes=r["notes"],
            m_tare=r["m_tare"] if "m_tare" in k else None,
            volume_cm3=r["volume_cm3"] if "volume_cm3" in k else None,
            division=r["division"] if "division" in k else None,
            precision=r["precision"] if "precision" in k else None,
            capacite=r["capacite"] if "capacite" in k else None,
            sensibilite=r["sensibilite"] if "sensibilite" in k else None,
            facteur_k=r["facteur_k"] if "facteur_k" in k else None,
            equipment_type=r["equipment_type"] if "equipment_type" in k else None,
            usage_scope=r["usage_scope"] if "usage_scope" in k else None,
            metrology_required=bool(r["metrology_required"]) if "metrology_required" in k and r["metrology_required"] is not None else False,
            created_at=r["created_at"] or "", updated_at=r["updated_at"] or "",
            last_metrology=r["last_metrology"] if "last_metrology" in k else None,
            next_metrology=r["next_metrology"] if "next_metrology" in k else None,
            last_calibration=r["last_calibration"] if "last_calibration" in k else (r["last_metrology"] if "last_metrology" in k else None),
            next_calibration=r["next_calibration"] if "next_calibration" in k else (r["next_metrology"] if "next_metrology" in k else None),
            user_labo_code=r["user_labo_code"] if "user_labo_code" in k else None,
            current_location=r["current_location"] if "current_location" in k else None,
            affectation=r["affectation"] if "affectation" in k else None,
            manufacturer=r["manufacturer"] if "manufacturer" in k else None,
            model_name=r["model_name"] if "model_name" in k else None,
            warranty_end_date=(str(r["warranty_end_date"])[:10] if r["warranty_end_date"] else None) if "warranty_end_date" in k else None,
        )

    def all(self, search=None, category=None, status=None, labo_code=None) -> list[EquipmentRecord]:
        sql = """
            SELECT e.*,
                   m.performed_on AS last_metrology,
                   m.valid_until  AS next_metrology,
                   m.performed_on AS last_calibration,
                   m.valid_until  AS next_calibration
            FROM qualite_equipment e
            """ + LATEST_VALID_METROLOGY_JOIN + """
            WHERE 1=1
        """
        params = []
        if search:
            sql += " AND (LOWER(COALESCE(e.code, '')) LIKE LOWER(?) OR LOWER(COALESCE(e.label, '')) LIKE LOWER(?) OR LOWER(COALESCE(e.serial_number, '')) LIKE LOWER(?) OR LOWER(COALESCE(e.equipment_type, '')) LIKE LOWER(?))"
            q = f"%{search}%"; params += [q, q, q, q]
        if category: sql += " AND e.category = ?"; params.append(category)
        if status:   sql += " AND e.status = ?";   params.append(status)
        if labo_code:
            from app.services.lab_geo_catalog import normalize_labo_code
            sql += " AND upper(trim(COALESCE(e.labo_code, ''))) = ?"
            params.append(normalize_labo_code(labo_code))
        sql += " ORDER BY e.code"
        con = _get_db()
        rows = con.execute(sql, params).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def get(self, uid: int) -> Optional[EquipmentRecord]:
        sql = """
            SELECT e.*,
                   m.performed_on AS last_metrology,
                   m.valid_until  AS next_metrology,
                   m.performed_on AS last_calibration,
                   m.valid_until  AS next_calibration
            FROM qualite_equipment e
            """ + LATEST_VALID_METROLOGY_JOIN + """
            WHERE e.id = ?
        """
        con = _get_db()
        row = con.execute(sql, [uid]).fetchone()
        con.close()
        return self._row(row) if row else None

    def create(self, data: EquipmentCreateSchema, actor: str = "") -> EquipmentRecord:
        usage_scope = data.usage_scope
        if not usage_scope and data.category in ("Labo", "Terrain"):
            usage_scope = data.category
        con = _get_db()
        try:
            return self._insert_equipment(con, data, usage_scope, actor)
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _insert_equipment(self, con, data: EquipmentCreateSchema, usage_scope, actor: str) -> EquipmentRecord:
        cur = con.execute(
            """INSERT INTO qualite_equipment
               (code,label,category,domain,status,serial_number,supplier,
                purchase_date,lieu,labo_code,etalonnage_interval,verification_interval,presence,notes,
                m_tare,volume_cm3,division,precision,capacite,sensibilite,facteur_k,
                equipment_type,usage_scope,metrology_required,metrology_plan_backfill_done)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
            [data.code, data.label, data.category, data.domain, data.status,
             data.serial_number, data.supplier, data.purchase_date, data.lieu,
             getattr(data, 'labo_code', None) or '',
             data.etalonnage_interval, data.verification_interval, data.presence, data.notes,
             getattr(data, 'm_tare', None), getattr(data, 'volume_cm3', None),
             getattr(data, 'division', None), getattr(data, 'precision', None),
             getattr(data, 'capacite', None), getattr(data, 'sensibilite', None),
             getattr(data, 'facteur_k', None),
             data.equipment_type, usage_scope, 1 if data.metrology_required else 0]
        )
        uid = cur.lastrowid
        self._sync_legacy_intervals(con, uid, data.etalonnage_interval, data.verification_interval)
        commissioning = getattr(data, "commissioning_date", None)
        if commissioning and str(commissioning).strip():
            from app.services.equipment_life import _store_commissioning
            from app.services.equipment_life_schema import ensure_equipment_life_schema

            ensure_equipment_life_schema(con)
            _store_commissioning(con, uid, commissioning, actor)
        con.commit()
        return self.get(uid)

    def _sync_legacy_intervals(self, con, equipment_id: int, etalonnage, verification) -> None:
        activated = False
        if etalonnage is not None:
            self._upsert_plan_period(con, equipment_id, "Étalonnage", int(etalonnage))
            activated = True
        if verification is not None:
            self._upsert_plan_period(con, equipment_id, "Vérification", int(verification))
            activated = True
        if activated:
            con.execute(
                "UPDATE qualite_equipment SET metrology_required=1 WHERE id=?",
                [equipment_id],
            )

    def _upsert_plan_period(self, con, equipment_id: int, control_type: str, months: int) -> None:
        existing = con.execute(
            """
            SELECT id FROM qualite_metrology_plan
            WHERE equipment_id=? AND control_type=?
            ORDER BY id LIMIT 1
            """,
            [equipment_id, control_type],
        ).fetchone()
        if existing:
            con.execute(
                "UPDATE qualite_metrology_plan SET periodicity_months=?, active=1, updated_at=? WHERE id=?",
                [months, now_iso(), existing["id"]],
            )
            return
        con.execute(
            """
            INSERT INTO qualite_metrology_plan
                (equipment_id, control_type, periodicity_months, active)
            VALUES (?, ?, ?, 1)
            """,
            [equipment_id, control_type, months],
        )

    def update(self, uid: int, data: EquipmentUpdateSchema) -> Optional[EquipmentRecord]:
        from app.services.equipment_life import strip_unchanged_situation
        from app.services.equipment_life_schema import ensure_equipment_life_schema

        fields = data.model_dump(exclude_unset=True)
        con = _get_db()
        try:
            ensure_equipment_life_schema(con)
            current = con.execute(
                """SELECT code, labo_code, status, user_labo_code, current_location, affectation
                   FROM qualite_equipment WHERE id=?""",
                [uid],
            ).fetchone()
            if not current:
                return None
            fields.pop("commissioning_date", None)
            fields.pop("owner_lab_reason", None)
            if "code" in fields:
                incoming = str(fields.get("code") or "").strip()
                stored = str(current["code"] or "").strip()
                if incoming != stored:
                    from app.services.equipment_life import EquipmentLifeError

                    raise EquipmentLifeError("Le code matériel ne se modifie plus.", 409)
                fields.pop("code")
            if fields:
                fields = strip_unchanged_situation(current, fields)
            if not fields:
                return self.get(uid)
            if "metrology_required" in fields:
                fields["metrology_required"] = 1 if fields["metrology_required"] else 0
            fields["updated_at"] = datetime.now().isoformat()
            sets = ", ".join(f"{k}=?" for k in fields)
            con.execute(f"UPDATE qualite_equipment SET {sets} WHERE id=?", list(fields.values()) + [uid])
            self._sync_legacy_intervals(
                con,
                uid,
                fields.get("etalonnage_interval") if "etalonnage_interval" in fields else None,
                fields.get("verification_interval") if "verification_interval" in fields else None,
            )
            con.commit()
            return self.get(uid)
        finally:
            con.close()

    def delete(self, uid: int) -> bool:
        from app.services.equipment_retention import EquipmentRetentionError, retention_reasons

        con = _get_db()
        try:
            exists = con.execute("SELECT 1 FROM qualite_equipment WHERE id=?", [uid]).fetchone()
            if not exists:
                return False
            reasons = retention_reasons(con, uid)
            if reasons:
                raise EquipmentRetentionError(reasons)
            con.execute("DELETE FROM qualite_equipment WHERE id=?", [uid])
            con.commit()
            return True
        finally:
            con.close()

    def qualify(self, ids: list[int], fields: dict) -> tuple[int, int]:
        """Met à jour seulement les clés présentes dans fields."""
        if not fields:
            return 0, len(ids)
        from app.services.equipment_life import refuse_qualify_situation
        from app.services.equipment_life_schema import ensure_equipment_life_schema

        refuse_qualify_situation(fields)
        updated = 0
        skipped = 0
        con = _get_db()
        try:
            ensure_equipment_life_schema(con)
            for uid in ids:
                exists = con.execute("SELECT 1 FROM qualite_equipment WHERE id=?", [uid]).fetchone()
                if not exists:
                    skipped += 1
                    continue
                payload = dict(fields)
                if "metrology_required" in payload:
                    payload["metrology_required"] = 1 if payload["metrology_required"] else 0
                payload["updated_at"] = datetime.now().isoformat()
                sets = ", ".join(f"{key}=?" for key in payload)
                con.execute(
                    f"UPDATE qualite_equipment SET {sets} WHERE id=?",
                    list(payload.values()) + [uid],
                )
                updated += 1
            con.commit()
        finally:
            con.close()
        return updated, skipped

    def apply_type_suggestions(self, ids: list[int]) -> tuple[int, int]:
        """Écrit la suggestion seulement si equipment_type est encore vide."""
        from app.services.equipment_type_catalog import suggest_equipment_type
        from app.services.equipment_park_closure import pending_review_codes

        updated = 0
        skipped = 0
        held = pending_review_codes()
        con = _get_db()
        try:
            for uid in ids:
                row = con.execute("SELECT * FROM qualite_equipment WHERE id=?", [uid]).fetchone()
                if row is None:
                    skipped += 1
                    continue
                if str(row["equipment_type"] or "").strip():
                    skipped += 1
                    continue
                if str(row["code"] or "") in held:
                    skipped += 1
                    continue
                suggested = suggest_equipment_type(row)
                if not suggested:
                    skipped += 1
                    continue
                con.execute(
                    "UPDATE qualite_equipment SET equipment_type=?, updated_at=? WHERE id=?",
                    [suggested, datetime.now().isoformat(), uid],
                )
                updated += 1
            con.commit()
        finally:
            con.close()
        return updated, skipped


# ═══════════════════════════════════════════════════════════════════════════════
# METROLOGY
# ═══════════════════════════════════════════════════════════════════════════════
class MetrologyRepository:
    def _row(self, r: sqlite3.Row) -> MetrologyRecord:
        k = r.keys()
        return MetrologyRecord(
            uid=r["id"], equipment_id=r["equipment_id"],
            control_type=r["control_type"], status=r["status"],
            reference=r["reference"], provider=r["provider"],
            performed_on=r["performed_on"], valid_until=r["valid_until"],
            notes=r["notes"], created_at=r["created_at"] or "",
            eq_code=r["eq_code"] if "eq_code" in k else "",
            eq_label=r["eq_label"] if "eq_label" in k else "",
            eq_category=r["eq_category"] if "eq_category" in k else "",
            due_date_overridden=bool(r["due_date_overridden"]) if "due_date_overridden" in k and r["due_date_overridden"] is not None else False,
            override_reason=r["override_reason"] if "override_reason" in k else None,
            updated_at=(r["updated_at"] or "") if "updated_at" in k else "",
            created_by=r["created_by"] if "created_by" in k else None,
            metrology_plan_id=r["metrology_plan_id"] if "metrology_plan_id" in k else None,
            days_until_due=r["days_until_due"] if "days_until_due" in k else None,
            metrology_situation=r["metrology_situation"] if "metrology_situation" in k else "",
            source_periodicity_months=r["source_periodicity_months"] if "source_periodicity_months" in k else None,
            source_file=r["source_file"] if "source_file" in k else None,
            source_sheet=r["source_sheet"] if "source_sheet" in k else None,
            source_row=r["source_row"] if "source_row" in k else None,
            source_fingerprint=r["source_fingerprint"] if "source_fingerprint" in k else None,
            due_origin=r["due_origin"] if "due_origin" in k else None,
            import_batch=r["import_batch"] if "import_batch" in k else None,
        )

    def for_equipment(self, equipment_id: int) -> list[MetrologyRecord]:
        con = _get_db()
        rows = con.execute(
            """SELECT m.*, e.code as eq_code, e.label as eq_label, e.category as eq_category
               FROM qualite_metrology m JOIN qualite_equipment e ON e.id=m.equipment_id
               WHERE m.equipment_id=?
               ORDER BY CASE WHEN m.performed_on IS NULL OR trim(m.performed_on) = '' THEN 1 ELSE 0 END,
                        m.performed_on DESC,
                        m.id DESC""",
            [equipment_id]
        ).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def alerts(self, days: int = 60) -> list[MetrologyRecord]:
        con = _get_db()
        try:
            rows = current_alerts(con, days=days)
        finally:
            con.close()
        return [self._row_from_mapping(row) for row in rows]

    def _row_from_mapping(self, row: dict) -> MetrologyRecord:
        class _Row(dict):
            def keys(self):
                return super().keys()
        return self._row(_Row(row))

    def get(self, uid: int) -> Optional[MetrologyRecord]:
        con = _get_db()
        row = con.execute(
            """SELECT m.*, e.code as eq_code, e.label as eq_label, e.category as eq_category
               FROM qualite_metrology m JOIN qualite_equipment e ON e.id=m.equipment_id
               WHERE m.id=?""", [uid]
        ).fetchone()
        con.close()
        return self._row(row) if row else None

    def insert_operation(self, con, data: MetrologyCreateSchema) -> int:
        """Insère une opération dans la transaction appelante, sans commit."""
        performed_on = data.performed_on
        valid_until = data.valid_until
        explicit_due = valid_until is not None
        plan = self._resolve_plan(con, data)
        control_type = str(plan["control_type"]) if plan is not None else data.control_type
        plan_id = int(plan["id"]) if plan is not None else None
        overridden = 1 if explicit_due else 0
        reason = data.override_reason if explicit_due else None
        if (
            not explicit_due
            and performed_on
            and plan is not None
            and plan["periodicity_months"] is not None
        ):
            computed = add_months(performed_on, int(plan["periodicity_months"]))
            if computed:
                valid_until = computed
                overridden = 0
                reason = None
        cur = con.execute(
            """INSERT INTO qualite_metrology
               (equipment_id,control_type,status,reference,provider,performed_on,valid_until,notes,
                due_date_overridden,override_reason,created_by,metrology_plan_id,
                source_periodicity_months,source_file,source_sheet,import_batch)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [data.equipment_id, control_type, data.status, data.reference,
             data.provider, performed_on, valid_until, data.notes,
             overridden, reason, data.created_by, plan_id,
             data.source_periodicity_months, data.source_file, data.source_sheet, data.import_batch]
        )
        con.execute(
            "UPDATE qualite_equipment SET metrology_required=1 WHERE id=?",
            [data.equipment_id],
        )
        return int(cur.lastrowid)

    def create(self, data: MetrologyCreateSchema) -> MetrologyRecord:
        con = _get_db()
        try:
            uid = self.insert_operation(con, data)
            con.commit()
        finally:
            con.close()
        return self.get(uid)

    def _resolve_plan(self, con, data: MetrologyCreateSchema):
        if data.metrology_plan_id is not None:
            plan = con.execute(
                "SELECT * FROM qualite_metrology_plan WHERE id=?",
                [data.metrology_plan_id],
            ).fetchone()
            if plan is None:
                raise MetrologyPlanLinkError("Règle métrologique introuvable.")
            if int(plan["equipment_id"]) != int(data.equipment_id):
                raise MetrologyPlanLinkError("Cette règle n'appartient pas à cet équipement.")
            sent_type = ""
            if "control_type" in data.model_fields_set:
                sent_type = str(data.control_type or "").strip()
            if sent_type and sent_type != str(plan["control_type"] or ""):
                raise MetrologyPlanLinkError(
                    "Le type de contrôle de l'opération doit être celui de la règle."
                )
            return plan
        matches = con.execute(
            """
            SELECT * FROM qualite_metrology_plan
            WHERE equipment_id = ? AND control_type = ? AND active = 1
            ORDER BY id
            """,
            [data.equipment_id, data.control_type],
        ).fetchall()
        if len(matches) > 1:
            raise AmbiguousMetrologyPlanError(
                "Plusieurs règles actives correspondent à ce type de contrôle. Précisez metrology_plan_id."
            )
        return matches[0] if matches else None

    def update(self, uid: int, data: MetrologyUpdateSchema) -> Optional[MetrologyRecord]:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get(uid)
        con = _get_db()
        try:
            existing = con.execute(
                "SELECT * FROM qualite_metrology WHERE id=?",
                [uid],
            ).fetchone()
            if existing is None:
                return None
            if "valid_until" in fields and fields["valid_until"]:
                fields["due_date_overridden"] = 1
            elif "valid_until" in fields:
                performed = fields.get("performed_on") or existing["performed_on"]
                plan_id = existing["metrology_plan_id"]
                months = None
                if plan_id is not None:
                    plan = con.execute(
                        "SELECT periodicity_months FROM qualite_metrology_plan WHERE id=?",
                        [plan_id],
                    ).fetchone()
                    if plan is not None:
                        months = plan["periodicity_months"]
                computed = None
                if performed and months is not None:
                    computed = add_months(str(performed)[:10], int(months))
                fields["valid_until"] = computed
                fields["due_date_overridden"] = 0
                fields["override_reason"] = None
            changed = {
                key: value
                for key, value in fields.items()
                if key not in {"created_at", "updated_at"} and not _operation_value_unchanged(existing, key, value)
            }
            if not changed:
                return self.get(uid)
            changed["updated_at"] = now_iso()
            sets = ", ".join(f"{k}=?" for k in changed)
            con.execute(
                f"UPDATE qualite_metrology SET {sets} WHERE id=?",
                list(changed.values()) + [uid],
            )
            con.commit()
        finally:
            con.close()
        return self.get(uid)

    def delete(self, uid: int) -> bool:
        con = _get_db()
        con.execute("DELETE FROM qualite_metrology WHERE id=?", [uid])
        con.commit(); con.close()
        return True


def _operation_value_unchanged(row, key: str, value) -> bool:
    current = row[key] if key in row.keys() else None
    if key in {"performed_on", "valid_until"}:
        return str(current or "")[:10] == str(value or "")[:10]
    if key == "due_date_overridden":
        return bool(current) == bool(value)
    left = "" if current is None else str(current).strip()
    right = "" if value is None else str(value).strip()
    return left == right


def _plan_value_unchanged(row, key: str, value) -> bool:
    current = row[key] if key in row.keys() else None
    if key in {"intermediate_check", "active", "needs_validation"}:
        return bool(current) == bool(value)
    if key in {
        "periodicity_months",
        "check_template_id",
        "interval_value",
        "occurrences",
        "minimum_interval_value",
        "initial_periodicity_months",
        "nominal_periodicity_months",
        "reference_rule_id",
    }:
        if current in (None, "") and value in (None, ""):
            return True
        try:
            return int(current) == int(value)
        except (TypeError, ValueError):
            return False
    left = "" if current is None else str(current).strip()
    right = "" if value is None else str(value).strip()
    return left == right


class MetrologyPlanRepository:
    def _row(self, r: sqlite3.Row) -> MetrologyPlanRecord:
        keys = set(r.keys())

        def opt(name, default=None):
            if name not in keys or r[name] is None:
                return default
            return r[name]

        return MetrologyPlanRecord(
            uid=r["id"],
            equipment_id=r["equipment_id"],
            control_type=r["control_type"],
            periodicity_months=r["periodicity_months"],
            mode=r["mode"],
            reference=r["reference"],
            intermediate_check=bool(r["intermediate_check"]),
            intermediate_description=r["intermediate_description"],
            default_provider=r["default_provider"],
            active=bool(r["active"]),
            created_at=r["created_at"] or "",
            updated_at=r["updated_at"] or "",
            reference_rule_id=opt("reference_rule_id"),
            frequency_text=opt("frequency_text"),
            frequency_mode=opt("frequency_mode"),
            interval_value=opt("interval_value"),
            interval_unit=opt("interval_unit"),
            occurrences=opt("occurrences"),
            occurrence_period_unit=opt("occurrence_period_unit"),
            trigger_event=opt("trigger_event"),
            minimum_interval_value=opt("minimum_interval_value"),
            minimum_interval_unit=opt("minimum_interval_unit"),
            test_reference=opt("test_reference"),
            metrology_reference=opt("metrology_reference"),
            procedure_reference=opt("procedure_reference"),
            acceptance_criteria=opt("acceptance_criteria"),
            emt=opt("emt"),
            control_method=opt("control_method"),
            control_equipment_type=opt("control_equipment_type"),
            usage_instructions=opt("usage_instructions"),
            needs_validation=bool(opt("needs_validation", 0)),
            validation_note=opt("validation_note"),
            check_template_id=opt("check_template_id"),
            initial_periodicity_months=opt("initial_periodicity_months"),
            nominal_periodicity_months=opt("nominal_periodicity_months"),
            transition_mode=opt("transition_mode"),
            frequency_phase=opt("frequency_phase"),
        )

    def all(self) -> list[MetrologyPlanRecord]:
        con = _get_db()
        try:
            rows = con.execute("SELECT * FROM qualite_metrology_plan ORDER BY id").fetchall()
            return [self._row(r) for r in rows]
        finally:
            con.close()

    def for_equipment(self, equipment_id: int) -> list[MetrologyPlanRecord]:
        con = _get_db()
        rows = con.execute(
            "SELECT * FROM qualite_metrology_plan WHERE equipment_id=? ORDER BY control_type, id",
            [equipment_id],
        ).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def get(self, uid: int) -> Optional[MetrologyPlanRecord]:
        con = _get_db()
        row = con.execute("SELECT * FROM qualite_metrology_plan WHERE id=?", [uid]).fetchone()
        con.close()
        return self._row(row) if row else None

    def create(self, equipment_id: int, data: MetrologyPlanCreateSchema) -> MetrologyPlanRecord:
        con = _get_db()
        try:
            if data.active:
                signature = _identity_from_mapping({
                    "control_type": data.control_type,
                    "periodicity_months": data.periodicity_months,
                    "mode": data.mode,
                    "reference": data.reference,
                    "default_provider": data.default_provider,
                    "intermediate_check": data.intermediate_check,
                    "intermediate_description": data.intermediate_description,
                })
                _raise_if_identical(
                    _lock_type_plans(con, equipment_id, data.control_type),
                    signature,
                )
            cur = con.execute(
                """INSERT INTO qualite_metrology_plan
                   (equipment_id,control_type,periodicity_months,mode,reference,
                    intermediate_check,intermediate_description,default_provider,active)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                [equipment_id, data.control_type, data.periodicity_months, data.mode, data.reference,
                 1 if data.intermediate_check else 0, data.intermediate_description, data.default_provider,
                 1 if data.active else 0],
            )
            if data.active:
                con.execute(
                    "UPDATE qualite_equipment SET metrology_required=1 WHERE id=?",
                    [equipment_id],
                )
            con.commit()
            uid = cur.lastrowid
        finally:
            con.close()
        return self.get(uid)

    def create_from_reference(self, equipment_id: int, source: sqlite3.Row, links: list[sqlite3.Row]) -> MetrologyPlanRecord:
        """Copie figée d'une règle de référentiel.

        Une copie identique déjà active est refusée. Une règle différente du
        même type reste possible. La mise à jour d'une règle précise passe
        par l'enregistrement collectif.

        Une fréquence évolutive démarre en phase initiale. Le passage à la
        phase nominale n'est jamais déduit de la date de création du matériel.
        """
        keys = set(source.keys())
        frequency_mode = source["frequency_mode"]
        if frequency_mode == "staged_calendar":
            months = source["initial_periodicity_months"] if "initial_periodicity_months" in keys else 12
            phase = "initial"
        elif frequency_mode == "calendar":
            months = source["periodicity_months"]
            phase = None
        else:
            months = None
            phase = None
        legacy_reference = source["procedure_reference"] or source["metrology_reference"] or source["test_reference"]

        def opt(name):
            return source[name] if name in keys else None

        con = _get_db()
        try:
            signature = _identity_from_mapping({
                "control_type": source["control_type"],
                "periodicity_months": months,
                "mode": source["mode"],
                "reference": legacy_reference,
                "default_provider": None,
                "intermediate_check": 1 if source["control_type"] == "Vérification intermédiaire" else 0,
                "intermediate_description": None,
                "frequency_text": source["frequency_text"],
                "frequency_mode": frequency_mode,
                "frequency_phase": phase,
            })
            _raise_if_identical(
                _lock_type_plans(con, equipment_id, source["control_type"]),
                signature,
            )
            cur = con.execute(
                """INSERT INTO qualite_metrology_plan
                   (equipment_id, control_type, periodicity_months, mode, reference,
                    intermediate_check, intermediate_description, default_provider, active,
                    reference_rule_id, frequency_text, frequency_mode, interval_value, interval_unit,
                    occurrences, occurrence_period_unit, trigger_event,
                    minimum_interval_value, minimum_interval_unit,
                    test_reference, metrology_reference, procedure_reference,
                    acceptance_criteria, emt, control_method, control_equipment_type,
                    usage_instructions, needs_validation, validation_note, check_template_id,
                    initial_periodicity_months, nominal_periodicity_months, transition_mode,
                    frequency_phase)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [
                    equipment_id, source["control_type"], months, source["mode"], legacy_reference,
                    1 if source["control_type"] == "Vérification intermédiaire" else 0,
                    None, None, 1,
                    source["id"], source["frequency_text"], frequency_mode,
                    source["interval_value"], source["interval_unit"],
                    source["occurrences"], source["occurrence_period_unit"], source["trigger_event"],
                    source["minimum_interval_value"], source["minimum_interval_unit"],
                    source["test_reference"], source["metrology_reference"], source["procedure_reference"],
                    source["acceptance_criteria"], source["emt"], source["control_method"],
                    source["control_equipment_type"], source["usage_instructions"],
                    source["needs_validation"] or 0, source["validation_note"],
                    opt("check_template_id"),
                    opt("initial_periodicity_months"), opt("nominal_periodicity_months"),
                    opt("transition_mode"), phase,
                ],
            )
            plan_id = cur.lastrowid
            for link in links:
                con.execute(
                    """INSERT INTO qualite_metrology_control_link
                       (plan_id, equipment_id, control_equipment_type)
                       VALUES (?,?,?)""",
                    [plan_id, link["equipment_id"], link["control_equipment_type"]],
                )
            con.execute(
                "UPDATE qualite_equipment SET metrology_required=1 WHERE id=?",
                [equipment_id],
            )
            con.commit()
        finally:
            con.close()
        return self.get(plan_id)

    def update(self, uid: int, data: MetrologyPlanUpdateSchema) -> Optional[MetrologyPlanRecord]:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get(uid)
        if "intermediate_check" in fields:
            fields["intermediate_check"] = 1 if fields["intermediate_check"] else 0
        if "active" in fields:
            fields["active"] = 1 if fields["active"] else 0
        con = _get_db()
        existing = con.execute(
            "SELECT * FROM qualite_metrology_plan WHERE id=?",
            [uid],
        ).fetchone()
        if existing is None:
            con.close()
            return None
        changed = {
            key: value
            for key, value in fields.items()
            if key not in {"created_at", "updated_at"} and not _plan_value_unchanged(existing, key, value)
        }
        if not changed:
            con.close()
            return self.get(uid)
        target_type = changed.get("control_type", existing["control_type"])
        target_active = changed["active"] if "active" in changed else existing["active"]
        if target_active:
            resulting = {
                key: existing[key] if key in existing.keys() else None
                for key in _PLAN_IDENTITY
            }
            resulting.update({key: value for key, value in changed.items() if key in _PLAN_IDENTITY})
            try:
                _raise_if_identical(
                    _lock_type_plans(con, int(existing["equipment_id"]), str(target_type)),
                    _identity_from_mapping(resulting),
                    except_id=uid,
                )
            except IdenticalPlanExists:
                con.close()
                raise
        changed["updated_at"] = now_iso()
        sets = ", ".join(f"{k}=?" for k in changed)
        con.execute(f"UPDATE qualite_metrology_plan SET {sets} WHERE id=?", list(changed.values()) + [uid])
        stays_active = fields["active"] if "active" in fields else existing["active"]
        if stays_active:
            con.execute(
                "UPDATE qualite_equipment SET metrology_required=1 WHERE id=?",
                [existing["equipment_id"]],
            )
        con.commit(); con.close()
        return self.get(uid)

    def delete(self, uid: int) -> bool:
        from app.services.equipment_retention import MetrologyPlanRemovalError, remove_metrology_plans

        try:
            remove_metrology_plans([uid], "delete")
        except MetrologyPlanRemovalError as exc:
            if exc.status_code == 404:
                return False
            raise
        return True


class MetrologyDocumentRepository:
    def _row(self, r: sqlite3.Row) -> MetrologyDocumentRecord:
        return MetrologyDocumentRecord(
            uid=r["id"],
            metrology_id=r["metrology_id"],
            document_kind=r["document_kind"] or "",
            file_name=r["file_name"] or "",
            stored_path=r["stored_path"] or "",
            content_type=r["content_type"] or "",
            created_at=r["created_at"] or "",
            created_by=r["created_by"],
        )

    def for_operation(self, metrology_id: int) -> list[MetrologyDocumentRecord]:
        con = _get_db()
        rows = con.execute(
            "SELECT * FROM qualite_metrology_documents WHERE metrology_id=? ORDER BY id",
            [metrology_id],
        ).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def get(self, uid: int) -> Optional[MetrologyDocumentRecord]:
        con = _get_db()
        row = con.execute("SELECT * FROM qualite_metrology_documents WHERE id=?", [uid]).fetchone()
        con.close()
        return self._row(row) if row else None

    def insert_document(self, con, metrology_id: int, data: MetrologyDocumentCreateSchema) -> int:
        cur = con.execute(
            """INSERT INTO qualite_metrology_documents
               (metrology_id,document_kind,file_name,stored_path,content_type,created_by)
               VALUES (?,?,?,?,?,?)""",
            [metrology_id, data.document_kind or "", data.file_name, data.stored_path,
             data.content_type or "", data.created_by],
        )
        return int(cur.lastrowid)

    def create(self, metrology_id: int, data: MetrologyDocumentCreateSchema) -> MetrologyDocumentRecord:
        con = _get_db()
        try:
            uid = self.insert_document(con, metrology_id, data)
            con.commit()
        finally:
            con.close()
        return self.get(uid)

    def delete(self, uid: int) -> bool:
        con = _get_db()
        con.execute("DELETE FROM qualite_metrology_documents WHERE id=?", [uid])
        con.commit(); con.close()
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# PROCEDURES
# ═══════════════════════════════════════════════════════════════════════════════
class ProcedureRepository:
    def _row(self, r: sqlite3.Row) -> ProcedureRecord:
        review_due = False
        if r["review_date"]:
            try:
                rd = date.fromisoformat(r["review_date"])
                review_due = rd <= date.today() + timedelta(days=60)
            except: pass
        return ProcedureRecord(
            uid=r["id"], code=r["code"], title=r["title"],
            technical_family=r["technical_family"], version=r["version"] or "1.0",
            status=r["status"], owner=r["owner"],
            issue_date=r["issue_date"], review_date=r["review_date"],
            file_path=r["file_path"], notes=r["notes"],
            created_at=r["created_at"] or "", updated_at=r["updated_at"] or "",
            review_due=review_due,
        )

    def all(self, search=None, family=None, status=None) -> list[ProcedureRecord]:
        sql = "SELECT * FROM qualite_procedures WHERE 1=1"
        params = []
        if search:
            sql += " AND (LOWER(COALESCE(code, '')) LIKE LOWER(?) OR LOWER(COALESCE(title, '')) LIKE LOWER(?) OR LOWER(COALESCE(owner, '')) LIKE LOWER(?))"
            q = f"%{search}%"; params += [q, q, q]
        if family: sql += " AND technical_family=?"; params.append(family)
        if status: sql += " AND status=?"; params.append(status)
        sql += " ORDER BY code"
        con = _get_db()
        rows = con.execute(sql, params).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def get(self, uid: int) -> Optional[ProcedureRecord]:
        con = _get_db()
        row = con.execute("SELECT * FROM qualite_procedures WHERE id=?", [uid]).fetchone()
        con.close()
        return self._row(row) if row else None

    def create(self, data: ProcedureCreateSchema) -> ProcedureRecord:
        con = _get_db()
        cur = con.execute(
            """INSERT INTO qualite_procedures
               (code,title,technical_family,version,status,owner,issue_date,review_date,file_path,notes)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            [data.code, data.title, data.technical_family, data.version, data.status,
             data.owner, data.issue_date, data.review_date, data.file_path, data.notes]
        )
        con.commit(); uid = cur.lastrowid; con.close()
        return self.get(uid)

    def update(self, uid: int, data: ProcedureUpdateSchema) -> Optional[ProcedureRecord]:
        fields = data.model_dump(exclude_unset=True)
        if not fields: return self.get(uid)
        fields["updated_at"] = datetime.now().isoformat()
        sets = ", ".join(f"{k}=?" for k in fields)
        con = _get_db()
        con.execute(f"UPDATE qualite_procedures SET {sets} WHERE id=?", list(fields.values()) + [uid])
        con.commit(); con.close()
        return self.get(uid)

    def delete(self, uid: int) -> bool:
        con = _get_db()
        con.execute("DELETE FROM qualite_procedures WHERE id=?", [uid])
        con.commit(); con.close()
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# STANDARDS
# ═══════════════════════════════════════════════════════════════════════════════
class StandardRepository:
    def _row(self, r: sqlite3.Row) -> StandardRecord:
        return StandardRecord(
            uid=r["id"], code=r["code"], title=r["title"],
            technical_family=r["technical_family"], issuer=r["issuer"],
            version=r["version"], status=r["status"], issue_date=r["issue_date"],
            notes=r["notes"], created_at=r["created_at"] or "", updated_at=r["updated_at"] or "",
        )

    def all(self, search=None, family=None, status=None) -> list[StandardRecord]:
        sql = "SELECT * FROM qualite_standards WHERE 1=1"
        params = []
        if search:
            sql += " AND (LOWER(COALESCE(code, '')) LIKE LOWER(?) OR LOWER(COALESCE(title, '')) LIKE LOWER(?) OR LOWER(COALESCE(issuer, '')) LIKE LOWER(?))"
            q = f"%{search}%"; params += [q, q, q]
        if family: sql += " AND technical_family=?"; params.append(family)
        if status: sql += " AND status=?"; params.append(status)
        sql += " ORDER BY code"
        con = _get_db()
        rows = con.execute(sql, params).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def get(self, uid: int) -> Optional[StandardRecord]:
        con = _get_db()
        row = con.execute("SELECT * FROM qualite_standards WHERE id=?", [uid]).fetchone()
        con.close()
        return self._row(row) if row else None

    def create(self, data: StandardCreateSchema) -> StandardRecord:
        con = _get_db()
        cur = con.execute(
            """INSERT INTO qualite_standards
               (code,title,technical_family,issuer,version,status,issue_date,notes)
               VALUES (?,?,?,?,?,?,?,?)""",
            [data.code, data.title, data.technical_family, data.issuer,
             data.version, data.status, data.issue_date, data.notes]
        )
        con.commit(); uid = cur.lastrowid; con.close()
        return self.get(uid)

    def update(self, uid: int, data: StandardUpdateSchema) -> Optional[StandardRecord]:
        fields = data.model_dump(exclude_unset=True)
        if not fields: return self.get(uid)
        fields["updated_at"] = datetime.now().isoformat()
        sets = ", ".join(f"{k}=?" for k in fields)
        con = _get_db()
        con.execute(f"UPDATE qualite_standards SET {sets} WHERE id=?", list(fields.values()) + [uid])
        con.commit(); con.close()
        return self.get(uid)

    def delete(self, uid: int) -> bool:
        con = _get_db()
        con.execute("DELETE FROM qualite_standards WHERE id=?", [uid])
        con.commit(); con.close()
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# NON-CONFORMITÉS
# ═══════════════════════════════════════════════════════════════════════════════
class NcRepository:
    def _next_ref(self, con) -> str:
        year = date.today().year
        row = con.execute(
            "SELECT COUNT(*) as n FROM qualite_nc WHERE LOWER(COALESCE(reference, '')) LIKE LOWER(?)",
            [f"NC-{year}-%"]
        ).fetchone()
        return f"NC-{year}-{(row['n'] or 0) + 1:04d}"

    def _row(self, r: sqlite3.Row) -> NcRecord:
        is_late = False
        if r["due_date"] and r["status"] not in ("Clôturée", "Vérifiée"):
            try: is_late = date.fromisoformat(r["due_date"]) < date.today()
            except: pass
        return NcRecord(
            uid=r["id"], reference=r["reference"], source_type=r["source_type"],
            severity=r["severity"], status=r["status"], source_ref=r["source_ref"],
            title=r["title"], description=r["description"],
            detected_on=r["detected_on"], detected_by=r["detected_by"],
            action_immediate=r["action_immediate"], corrective_action=r["corrective_action"],
            owner=r["owner"], due_date=r["due_date"], closure_date=r["closure_date"],
            created_at=r["created_at"] or "", updated_at=r["updated_at"] or "",
            is_late=is_late,
        )

    def all(self, search=None, status=None, severity=None, source_type=None) -> list[NcRecord]:
        sql = "SELECT * FROM qualite_nc WHERE 1=1"
        params = []
        if search:
            sql += " AND (LOWER(COALESCE(reference, '')) LIKE LOWER(?) OR LOWER(COALESCE(title, '')) LIKE LOWER(?) OR LOWER(COALESCE(owner, '')) LIKE LOWER(?))"
            q = f"%{search}%"; params += [q, q, q]
        if status:      sql += " AND status=?";      params.append(status)
        if severity:    sql += " AND severity=?";    params.append(severity)
        if source_type: sql += " AND source_type=?"; params.append(source_type)
        sql += " ORDER BY detected_on DESC, id DESC"
        con = _get_db()
        rows = con.execute(sql, params).fetchall()
        con.close()
        return [self._row(r) for r in rows]

    def get(self, uid: int) -> Optional[NcRecord]:
        con = _get_db()
        row = con.execute("SELECT * FROM qualite_nc WHERE id=?", [uid]).fetchone()
        con.close()
        return self._row(row) if row else None

    def create(self, data: NcCreateSchema) -> NcRecord:
        con = _get_db()
        ref = self._next_ref(con)
        cur = con.execute(
            """INSERT INTO qualite_nc
               (reference,source_type,severity,status,source_ref,title,description,
                detected_on,detected_by,action_immediate,corrective_action,owner,due_date)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [ref, data.source_type, data.severity, data.status, data.source_ref,
             data.title, data.description, data.detected_on or _today(),
             data.detected_by, data.action_immediate, data.corrective_action,
             data.owner, data.due_date]
        )
        con.commit(); uid = cur.lastrowid; con.close()
        return self.get(uid)

    def update(self, uid: int, data: NcUpdateSchema) -> Optional[NcRecord]:
        fields = data.model_dump(exclude_unset=True)
        if not fields: return self.get(uid)
        if fields.get("status") in ("Clôturée", "Vérifiée") and "closure_date" not in fields:
            fields["closure_date"] = _today()
        fields["updated_at"] = datetime.now().isoformat()
        sets = ", ".join(f"{k}=?" for k in fields)
        con = _get_db()
        con.execute(f"UPDATE qualite_nc SET {sets} WHERE id=?", list(fields.values()) + [uid])
        con.commit(); con.close()
        return self.get(uid)

    def delete(self, uid: int) -> bool:
        con = _get_db()
        con.execute("DELETE FROM qualite_nc WHERE id=?", [uid])
        con.commit(); con.close()
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# STATS
# ═══════════════════════════════════════════════════════════════════════════════
def get_stats() -> dict:
    con = _get_db()
    try:
        eq_total  = con.execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0]
        eq_active = con.execute("SELECT COUNT(*) FROM qualite_equipment WHERE status='En service'").fetchone()[0]
        eq_hs     = con.execute("SELECT COUNT(*) FROM qualite_equipment WHERE status='Hors service'").fetchone()[0]
        metro_due = count_due(con, days=60)
        metro_result_missing = count_situation(con, SITUATION_RESULT_MISSING)
        proc_total = con.execute("SELECT COUNT(*) FROM qualite_procedures").fetchone()[0]
        proc_rev   = con.execute("SELECT COUNT(*) FROM qualite_procedures WHERE status='En révision'").fetchone()[0]
        std_total  = con.execute("SELECT COUNT(*) FROM qualite_standards").fetchone()[0]
        normes_total = 0
        editions_total = 0
        normes_a_suivre = 0
        editions_a_confirmer = 0
        has_normes = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'qualite_normes'"
        ).fetchone()
        if has_normes:
            normes_total = con.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
            editions_total = con.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
            normes_a_suivre = con.execute(
                """
                SELECT COUNT(*) FROM qualite_normes n
                WHERE EXISTS (
                    SELECT 1 FROM qualite_norme_editions e
                    WHERE e.norme_id = n.id AND e.lifecycle = 'a_confirmer'
                )
                OR NOT EXISTS (
                    SELECT 1 FROM qualite_norme_editions e WHERE e.norme_id = n.id
                )
                """
            ).fetchone()[0]
            editions_a_confirmer = con.execute(
                "SELECT COUNT(*) FROM qualite_norme_editions WHERE lifecycle = 'a_confirmer'"
            ).fetchone()[0]
        nc_open    = con.execute("SELECT COUNT(*) FROM qualite_nc WHERE status IN ('Ouverte','En cours')").fetchone()[0]
        nc_late    = con.execute(
            "SELECT COUNT(*) FROM qualite_nc WHERE status IN ('Ouverte','En cours') AND due_date IS NOT NULL AND due_date<?",
            [date.today().isoformat()]
        ).fetchone()[0]
    finally:
        con.close()
    return {
        "equipment_total": eq_total, "equipment_active": eq_active,
        "equipment_hs": eq_hs, "metrology_due": metro_due,
        "metrology_result_missing": metro_result_missing,
        "procedures_total": proc_total, "procedures_revision": proc_rev,
        "standards_total": std_total,
        "normes_total": normes_total,
        "editions_total": editions_total,
        "normes_a_suivre": normes_a_suivre,
        "editions_a_confirmer": editions_a_confirmer,
        "nc_open": nc_open, "nc_late": nc_late,
    }
