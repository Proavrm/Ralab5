"""Sessions de vérification interne.

Le modèle vivant peut évoluer. Une session conserve le snapshot utilisé
le jour du contrôle. Une version déjà utilisée n'est pas réécrite.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date
from typing import Optional

from app.core.database import get_db_path
from app.models.metrology_check import (
    CONTEXT_FIELDS,
    TEMPLATE_REVIEW_STATUSES,
    CheckParameterWrite,
    CheckSessionStart,
    CheckSessionWrite,
    CheckTemplateUpdate,
    CheckTemplateWrite,
)
from app.models.qualite import MetrologyCreateSchema, MetrologyUpdateSchema
from app.repositories.laboratoires_repository import LaboratoiresRepository
from app.repositories.qualite_repository import MetrologyDocumentRepository, MetrologyRepository
from app.services.metrology_constat_pdf import build_constat_pdf, storage_root
from app.services.metrology_control_compatibility import plan_accepts_template
from app.services.metrology_template_link import equipment_accepts_template, plan_offers_template
from app.services.metrology_check_calc import (
    CONFORMITY_SCOPES,
    COUNT_MODES,
    RESULT_KINDS,
    FormulaError,
    apply_equipment_parameters,
    compute_value,
    dose_gaps,
    dumps_spec,
    expand_parameter_definitions,
    judge_conformity,
    missing_parameter_labels,
    loads_spec,
    overall_conclusion,
    resolve_conformity,
    spec_from_method,
)
from app.services.metrology_tolerance import parse_tolerance
from app.services.metrology_frequency import fold_text
from app.services.metrology_status import now_iso

WARNING_SITUATIONS = {"Dépassé", "Non conforme", "Sans contrôle"}


class CheckTemplateInUseError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class CheckValidationError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    return conn


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _slug(label: str, used: set[str]) -> str:
    folded = fold_text(label)
    base = re.sub(r"[^a-z0-9]+", "_", folded).strip("_") or "critere"
    key = base
    index = 2
    while key in used:
        key = f"{base}_{index}"
        index += 1
    used.add(key)
    return key


def _item_row(item, template_id: int, used: set[str]) -> dict:
    if item.result_kind not in RESULT_KINDS:
        raise CheckValidationError("Type de résultat inconnu.")
    if item.measurement_count < 1:
        raise CheckValidationError("Le nombre de mesures doit être au moins 1.")
    if item.measurement_count_mode not in COUNT_MODES:
        raise CheckValidationError("Origine du nombre de mesures inconnue.")
    if item.conformity_scope not in CONFORMITY_SCOPES:
        raise CheckValidationError("Portée de conformité inconnue.")
    spec = spec_from_method(item.calculation_method, item.formula)
    parsed = parse_tolerance(item.tolerance_text) if item.tolerance_text else None
    low = item.tolerance_min
    high = item.tolerance_max
    operator = None
    low_inclusive = 1
    high_inclusive = 1
    source_tolerance = None
    tolerance_status = None
    nominal = _clean(item.nominal_value)
    if parsed and parsed["status"] == "parsed":
        source_tolerance = parsed["source"]
        tolerance_status = "parsed"
        operator = parsed["operator"]
        low_inclusive = 1 if parsed["low_inclusive"] else 0
        high_inclusive = 1 if parsed["high_inclusive"] else 0
        if low is None:
            low = parsed["tolerance_min"]
        if high is None:
            high = parsed["tolerance_max"]
        if nominal is None and parsed["nominal"] is not None:
            nominal = str(parsed["nominal"])
    elif parsed and parsed["status"] == "a_valider":
        source_tolerance = parsed["source"]
        tolerance_status = "a_valider" if low is None and high is None else "parsed"
    return {
        "template_id": template_id,
        "item_key": _slug(item.item_key or item.label, used),
        "position": int(item.position or 0),
        "label": item.label.strip(),
        "description": _clean(item.description),
        "result_kind": item.result_kind,
        "unit": _clean(item.unit) or (parsed or {}).get("unit"),
        "nominal_value": nominal,
        "tolerance_min": low,
        "tolerance_max": high,
        "emt": _clean(item.emt),
        "measurement_count": int(item.measurement_count),
        "calculation_method": spec["op"] if spec else None,
        "calculation_spec": dumps_spec(spec),
        "auto_conform": 1 if item.auto_conform else 0,
        "required": 1 if item.required else 0,
        "allow_observation": 1 if item.allow_observation else 0,
        "choice_options": json.dumps(item.choice_options, ensure_ascii=False) if item.choice_options else None,
        "group_key": _clean(item.group_key),
        "measurement_count_mode": item.measurement_count_mode,
        "measurement_count_parameter": _clean(item.measurement_count_parameter),
        "parameter_bindings": json.dumps(item.parameter_bindings, ensure_ascii=False) if item.parameter_bindings else None,
        "conformity_scope": item.conformity_scope,
        "tolerance_operator": operator,
        "low_inclusive": low_inclusive,
        "high_inclusive": high_inclusive,
        "source_tolerance": source_tolerance,
        "tolerance_status": tolerance_status,
    }


def _template_dict(row: sqlite3.Row, items: list[dict]) -> dict:
    raw_context = row["context_fields"]
    context = json.loads(raw_context) if raw_context else list(CONTEXT_FIELDS)
    return {
        "uid": row["id"],
        "root_id": row["root_id"] or row["id"],
        "name": row["name"],
        "equipment_type": row["equipment_type"],
        "control_type": row["control_type"],
        "normative_reference": row["normative_reference"],
        "procedure_reference": row["procedure_reference"],
        "version": row["version"],
        "active": bool(row["active"]),
        "context_fields": context,
        "created_at": row["created_at"] or "",
        "updated_at": row["updated_at"] or "",
        "items": items,
        "used": False,
        "review_status": _opt(row, "review_status", "brouillon"),
        "catalog_key": _opt(row, "catalog_key"),
        "source_file": _opt(row, "source_file"),
        "source_sheets": _json_list(_opt(row, "source_sheets")),
        "analyzed_on": _opt(row, "analyzed_on"),
        "source_warnings": _json_list(_opt(row, "source_warnings")),
        "required_means": _json_list(_opt(row, "required_means")),
        "parameter_definitions": _json_list(_opt(row, "parameter_definitions")),
        "pending_points": _json_list(_opt(row, "pending_points")),
        "validated_on": _opt(row, "validated_on"),
        "validated_by": _opt(row, "validated_by"),
        "simulation_snapshot": _json_object(_opt(row, "simulation_snapshot")),
        "groups": _groups(items),
    }


def _json_list(raw):
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def _json_object(raw):
    if not raw:
        return None
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _open_review_points(template: dict) -> list[str]:
    missing = []
    for point in template.get("pending_points") or []:
        missing.append(point.get("label") or point.get("key") or "point ouvert")
    for item in template.get("items") or []:
        if item.get("required") and item.get("tolerance_status") == "a_valider":
            missing.append(item.get("label") or item.get("item_key"))
    unique = []
    for label in missing:
        if label and label not in unique:
            unique.append(label)
    return unique


def _store_template_meta(conn: sqlite3.Connection, uid: int, data: CheckTemplateWrite) -> None:
    status = data.review_status if data.review_status in TEMPLATE_REVIEW_STATUSES else "brouillon"
    conn.execute(
        """UPDATE qualite_metrology_check_template
           SET review_status=?, catalog_key=?, source_file=?, source_sheets=?, analyzed_on=?,
               source_warnings=?, required_means=?, parameter_definitions=?, pending_points=?
           WHERE id=?""",
        [
            status, _clean(data.catalog_key), _clean(data.source_file),
            json.dumps(data.source_sheets, ensure_ascii=False),
            _clean(data.analyzed_on),
            json.dumps(data.source_warnings, ensure_ascii=False),
            json.dumps(data.required_means, ensure_ascii=False),
            json.dumps(data.parameter_definitions, ensure_ascii=False),
            json.dumps(data.pending_points, ensure_ascii=False),
            uid,
        ],
    )


def _groups(items: list[dict]) -> list[str]:
    found = []
    for item in items:
        key = item.get("group_key")
        if key and key not in found:
            found.append(key)
    return found


def _opt(row, key, default=None):
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return default if value is None else value


def _items_for(conn: sqlite3.Connection, template_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM qualite_metrology_check_item WHERE template_id=? ORDER BY position, id",
        [template_id],
    ).fetchall()
    found = []
    for row in rows:
        bindings = _opt(row, "parameter_bindings")
        found.append({
            "uid": row["id"],
            "item_key": row["item_key"],
            "position": row["position"],
            "label": row["label"],
            "description": row["description"],
            "result_kind": row["result_kind"],
            "unit": row["unit"],
            "nominal_value": row["nominal_value"],
            "tolerance_min": row["tolerance_min"],
            "tolerance_max": row["tolerance_max"],
            "emt": row["emt"],
            "measurement_count": row["measurement_count"],
            "measurement_count_mode": _opt(row, "measurement_count_mode", "fixed"),
            "measurement_count_parameter": _opt(row, "measurement_count_parameter"),
            "parameter_bindings": json.loads(bindings) if bindings else {},
            "calculation_method": row["calculation_method"],
            "calculation_spec": row["calculation_spec"],
            "auto_conform": bool(row["auto_conform"]),
            "required": bool(row["required"]),
            "allow_observation": bool(row["allow_observation"]),
            "choice_options": json.loads(row["choice_options"]) if row["choice_options"] else [],
            "group_key": _opt(row, "group_key"),
            "conformity_scope": _opt(row, "conformity_scope", "value"),
            "tolerance_operator": _opt(row, "tolerance_operator"),
            "low_inclusive": bool(_opt(row, "low_inclusive", 1)),
            "high_inclusive": bool(_opt(row, "high_inclusive", 1)),
            "source_tolerance": _opt(row, "source_tolerance"),
            "tolerance_status": _opt(row, "tolerance_status"),
        })
    return found


def _insert_items(conn: sqlite3.Connection, template_id: int, items) -> None:
    used: set[str] = set()
    for index, item in enumerate(items):
        payload = _item_row(item, template_id, used)
        if not payload["position"]:
            payload["position"] = index + 1
        columns = ", ".join(payload)
        marks = ", ".join("?" for _ in payload)
        conn.execute(
            f"INSERT INTO qualite_metrology_check_item ({columns}) VALUES ({marks})",
            list(payload.values()),
        )


class MetrologyCheckService:
    def list_templates(self, *, equipment_type: str = "", include_inactive: bool = False, operational: bool = False) -> list[dict]:
        clauses = []
        params: list = []
        if operational:
            clauses.append("active = 1")
            clauses.append("COALESCE(review_status, 'brouillon') = 'valide'")
        elif not include_inactive:
            clauses.append("active = 1")
        if equipment_type:
            clauses.append("equipment_type = ?")
            params.append(equipment_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = _db()
        try:
            rows = conn.execute(
                f"SELECT * FROM qualite_metrology_check_template {where} ORDER BY equipment_type, name, version DESC",
                params,
            ).fetchall()
            found = []
            for row in rows:
                payload = _template_dict(row, _items_for(conn, row["id"]))
                payload["used"] = self._used(conn, row["id"])
                found.append(payload)
            return found
        finally:
            conn.close()

    def get_template(self, uid: int) -> Optional[dict]:
        conn = _db()
        try:
            row = conn.execute("SELECT * FROM qualite_metrology_check_template WHERE id=?", [uid]).fetchone()
            if row is None:
                return None
            payload = _template_dict(row, _items_for(conn, uid))
            payload["used"] = self._used(conn, uid)
            return payload
        finally:
            conn.close()

    def create_template(self, data: CheckTemplateWrite) -> dict:
        context = [field for field in data.context_fields if field in CONTEXT_FIELDS] or list(CONTEXT_FIELDS)
        conn = _db()
        try:
            cur = conn.execute(
                """INSERT INTO qualite_metrology_check_template
                   (name, equipment_type, control_type, normative_reference, procedure_reference,
                    version, active, context_fields)
                   VALUES (?,?,?,?,?,1,?,?)""",
                [
                    data.name.strip(),
                    data.equipment_type.strip(),
                    data.control_type.strip(),
                    _clean(data.normative_reference),
                    _clean(data.procedure_reference),
                    1 if data.active else 0,
                    json.dumps(context, ensure_ascii=False),
                ],
            )
            uid = cur.lastrowid
            conn.execute("UPDATE qualite_metrology_check_template SET root_id=? WHERE id=?", [uid, uid])
            _store_template_meta(conn, uid, data)
            _insert_items(conn, uid, data.items)
            conn.commit()
        finally:
            conn.close()
        return self.get_template(uid)

    def validate_template(self, uid: int, acknowledgements: list, validated_by: str | None = None) -> dict:
        """Validation volontaire. Un point obligatoire À valider bloque la validation."""
        del acknowledgements
        template = self.get_template(uid)
        if template is None:
            return None
        if template["review_status"] == "archive":
            raise CheckValidationError("Un modèle archivé ne se valide pas.")
        if template["review_status"] == "valide":
            return template
        missing = _open_review_points(template)
        if missing:
            raise CheckValidationError(
                "Un champ obligatoire est encore marqué À valider : "
                + ", ".join(missing)
                + ". Ce modèle ne peut pas être validé."
            )
        conn = _db()
        try:
            conn.execute(
                """UPDATE qualite_metrology_check_template
                   SET review_status='valide', validated_on=?, validated_by=?, updated_at=?
                   WHERE id=?""",
                [now_iso(), _clean(validated_by), now_iso(), uid],
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(uid)

    def record_simulation(self, uid: int, snapshot: dict) -> dict:
        """Fige le résultat de simulation déjà calculé. Ne le remplace pas ensuite."""
        template = self.get_template(uid)
        if template is None:
            return None
        if template.get("simulation_snapshot"):
            return template
        conn = _db()
        try:
            conn.execute(
                "UPDATE qualite_metrology_check_template SET simulation_snapshot=? WHERE id=?",
                [json.dumps(snapshot, ensure_ascii=False), uid],
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(uid)

    def update_template(self, uid: int, data: CheckTemplateUpdate) -> dict:
        fields = data.model_dump(exclude_unset=True)
        conn = _db()
        try:
            row = conn.execute("SELECT * FROM qualite_metrology_check_template WHERE id=?", [uid]).fetchone()
            if row is None:
                return None
            content_keys = {
                "name", "equipment_type", "control_type", "normative_reference",
                "procedure_reference", "context_fields", "items",
            }
            if _opt(row, "review_status", "brouillon") == "valide" and content_keys.intersection(fields):
                raise CheckTemplateInUseError(
                    "Ce modèle est validé. Une modification des critères, des tolérances, des calculs ou des références crée une nouvelle version."
                )
            if self._used(conn, uid) and content_keys.intersection(fields):
                raise CheckTemplateInUseError(
                    "Ce modèle a déjà servi à une vérification. Créez une nouvelle version pour le faire évoluer."
                )
            if "items" in fields:
                conn.execute("DELETE FROM qualite_metrology_check_item WHERE template_id=?", [uid])
                _insert_items(conn, uid, data.items or [])
                fields.pop("items")
            if "context_fields" in fields:
                context = [field for field in (fields["context_fields"] or []) if field in CONTEXT_FIELDS]
                fields["context_fields"] = json.dumps(context or list(CONTEXT_FIELDS), ensure_ascii=False)
            if "active" in fields:
                fields["active"] = 1 if fields["active"] else 0
            for key in ("name", "equipment_type", "control_type", "normative_reference", "procedure_reference"):
                if key in fields and isinstance(fields[key], str):
                    fields[key] = fields[key].strip()
            if fields:
                fields["updated_at"] = now_iso()
                sets = ", ".join(f"{key}=?" for key in fields)
                conn.execute(
                    f"UPDATE qualite_metrology_check_template SET {sets} WHERE id=?",
                    list(fields.values()) + [uid],
                )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(uid)

    def new_version(self, uid: int, *, deactivate_previous: bool = True) -> dict:
        conn = _db()
        try:
            row = conn.execute("SELECT * FROM qualite_metrology_check_template WHERE id=?", [uid]).fetchone()
            if row is None:
                return None
            root_id = row["root_id"] or row["id"]
            version = int(conn.execute(
                "SELECT COALESCE(MAX(version), 0) FROM qualite_metrology_check_template WHERE root_id=?",
                [root_id],
            ).fetchone()[0]) + 1
            cur = conn.execute(
                """INSERT INTO qualite_metrology_check_template
                   (root_id, name, equipment_type, control_type, normative_reference, procedure_reference,
                    version, active, context_fields)
                   VALUES (?,?,?,?,?,?,?,1,?)""",
                [
                    root_id, row["name"], row["equipment_type"], row["control_type"],
                    row["normative_reference"], row["procedure_reference"], version, row["context_fields"],
                ],
            )
            new_id = cur.lastrowid
            for item in _items_for(conn, uid):
                conn.execute(
                    """INSERT INTO qualite_metrology_check_item
                       (template_id, item_key, position, label, description, result_kind, unit, nominal_value,
                        tolerance_min, tolerance_max, emt, measurement_count, calculation_method, calculation_spec,
                        auto_conform, required, allow_observation, choice_options, group_key,
                        measurement_count_mode, measurement_count_parameter, parameter_bindings, conformity_scope,
                        tolerance_operator, low_inclusive, high_inclusive, source_tolerance, tolerance_status)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    [
                        new_id, item["item_key"], item["position"], item["label"], item["description"],
                        item["result_kind"], item["unit"], item["nominal_value"], item["tolerance_min"],
                        item["tolerance_max"], item["emt"], item["measurement_count"], item["calculation_method"],
                        item["calculation_spec"], 1 if item["auto_conform"] else 0, 1 if item["required"] else 0,
                        1 if item["allow_observation"] else 0,
                        json.dumps(item["choice_options"], ensure_ascii=False) if item["choice_options"] else None,
                        item["group_key"], item["measurement_count_mode"], item["measurement_count_parameter"],
                        json.dumps(item["parameter_bindings"], ensure_ascii=False) if item["parameter_bindings"] else None,
                        item["conformity_scope"], item["tolerance_operator"],
                        1 if item["low_inclusive"] else 0, 1 if item["high_inclusive"] else 0,
                        item["source_tolerance"], item["tolerance_status"],
                    ],
                )
            if deactivate_previous:
                conn.execute(
                    "UPDATE qualite_metrology_check_template SET active=0, updated_at=? WHERE id=?",
                    [now_iso(), uid],
                )
            previous = _template_dict(row, [])
            inherited = "a_valider" if previous["pending_points"] else "brouillon"
            snapshot = previous.get("simulation_snapshot")
            conn.execute(
                """UPDATE qualite_metrology_check_template
                   SET review_status=?, source_file=?, source_sheets=?, analyzed_on=?, source_warnings=?,
                       required_means=?, parameter_definitions=?, pending_points=?, simulation_snapshot=?, updated_at=?
                   WHERE id=?""",
                [
                    inherited, previous["source_file"],
                    json.dumps(previous["source_sheets"], ensure_ascii=False),
                    previous["analyzed_on"],
                    json.dumps(previous["source_warnings"], ensure_ascii=False),
                    json.dumps(previous["required_means"], ensure_ascii=False),
                    json.dumps(previous["parameter_definitions"], ensure_ascii=False),
                    json.dumps(previous["pending_points"], ensure_ascii=False),
                    json.dumps(snapshot, ensure_ascii=False) if snapshot else None,
                    now_iso(), new_id,
                ],
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(new_id)

    def set_equipment_parameters(self, template_id: int, equipment_id: int, parameters: list[CheckParameterWrite]) -> list[dict]:
        conn = _db()
        try:
            template = conn.execute(
                "SELECT id FROM qualite_metrology_check_template WHERE id=?",
                [template_id],
            ).fetchone()
            if template is None:
                return None
            equipment = conn.execute("SELECT id FROM qualite_equipment WHERE id=?", [equipment_id]).fetchone()
            if equipment is None:
                raise CheckValidationError("Équipement introuvable.")
            conn.execute(
                """DELETE FROM qualite_metrology_check_parameter
                   WHERE template_id=? AND equipment_id=? AND metrology_plan_id IS NULL""",
                [template_id, equipment_id],
            )
            for parameter in parameters:
                conn.execute(
                    """INSERT INTO qualite_metrology_check_parameter
                       (template_id, equipment_id, parameter_key, numeric_value, text_value, unit,
                        source_text, source_file, source_location)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    [
                        template_id, equipment_id, parameter.parameter_key.strip(),
                        parameter.numeric_value, _clean(parameter.text_value), _clean(parameter.unit),
                        _clean(parameter.source_text), _clean(parameter.source_file), _clean(parameter.source_location),
                    ],
                )
            conn.commit()
            return self._parameters_for(conn, template_id, equipment_id, None)
        finally:
            conn.close()

    def _parameters_for(self, conn, template_id: int, equipment_id: int, plan_id: Optional[int]) -> list[dict]:
        rows = conn.execute(
            """SELECT * FROM qualite_metrology_check_parameter
               WHERE template_id=? AND (equipment_id=? OR equipment_id IS NULL)
                 AND (metrology_plan_id IS NULL OR metrology_plan_id=?)
               ORDER BY id""",
            [template_id, equipment_id, plan_id],
        ).fetchall()
        ranked = {}
        for row in rows:
            key = row["parameter_key"]
            specific = 2 if row["equipment_id"] else 0
            specific += 1 if row["metrology_plan_id"] else 0
            previous = ranked.get(key)
            if previous and previous[0] > specific:
                continue
            ranked[key] = (specific, {
                "parameter_key": key,
                "numeric_value": row["numeric_value"],
                "text_value": row["text_value"],
                "unit": row["unit"],
                "source_text": row["source_text"],
                "source_file": row["source_file"],
                "source_location": row["source_location"],
            })
        return [item[1] for item in ranked.values()]

    def start_session(self, equipment_id: int, data: CheckSessionStart) -> dict:
        conn = _db()
        try:
            equipment = conn.execute("SELECT id, labo_code FROM qualite_equipment WHERE id=?", [equipment_id]).fetchone()
            if equipment is None:
                raise CheckValidationError("Équipement introuvable.")
            template = conn.execute("SELECT * FROM qualite_metrology_check_template WHERE id=?", [data.template_id]).fetchone()
            if template is None or not template["active"]:
                raise CheckValidationError("Modèle de vérification introuvable ou inactif.")
            if _opt(template, "review_status", "brouillon") != "valide":
                raise CheckValidationError(
                    "Ce modèle n'est pas validé. Il ne peut pas servir à une vérification opérationnelle."
                )
            plan = None
            if data.plan_id:
                plan = conn.execute(
                    """SELECT id, equipment_id, control_type, mode, check_template_id
                       FROM qualite_metrology_plan WHERE id=?""",
                    [data.plan_id],
                ).fetchone()
                if plan is None or int(plan["equipment_id"]) != int(equipment_id):
                    raise CheckValidationError("La règle ne correspond pas à cet équipement.")
                if not plan_accepts_template(plan["control_type"], plan["mode"], template["control_type"]):
                    raise CheckValidationError("Ce modèle n'est pas compatible avec la règle de cet équipement.")
                if not plan_offers_template(conn, equipment_id, plan, int(template["id"])):
                    raise CheckValidationError("Ce modèle n'est pas le modèle de cette règle.")
            equipment_row = conn.execute(
                "SELECT equipment_type, labo_code FROM qualite_equipment WHERE id=?",
                [equipment_id],
            ).fetchone()
            equipment_type = equipment_row["equipment_type"] if equipment_row else ""
            if not equipment_accepts_template(conn, equipment_id, equipment_type, template):
                raise CheckValidationError("Ce modèle n'est pas compatible avec ce matériel.")
            definitions = _json_list(_opt(template, "parameter_definitions"))
            supplied = [
                {
                    "parameter_key": item.parameter_key,
                    "numeric_value": item.numeric_value,
                    "text_value": item.text_value,
                    "unit": item.unit,
                    "source_text": item.source_text,
                }
                for item in data.parameters
            ]
            stored = self._parameters_for(conn, int(template["id"]), int(equipment_id), data.plan_id)
            by_key = {row["parameter_key"]: row for row in stored}
            for item in supplied:
                by_key[item["parameter_key"]] = item
            parameters = expand_parameter_definitions(definitions, list(by_key.values()))
            missing = missing_parameter_labels(definitions, parameters)
            if missing:
                raise CheckValidationError("Paramètre nécessaire à la vérification : " + ", ".join(missing))
            items = apply_equipment_parameters(_items_for(conn, template["id"]), parameters)
            issuing = self._catalog_lab(data.issuing_lab_code) or self._catalog_lab(equipment["labo_code"])
            snapshot = _template_dict(template, items)
            snapshot["parameters"] = parameters
            snapshot["parameter_definitions"] = definitions
            snapshot["issuing_lab_code"] = issuing
            cur = conn.execute(
                """INSERT INTO qualite_metrology_check_session
                   (equipment_id, metrology_plan_id, template_id, template_version, template_snapshot,
                    parameter_snapshot, status, issuing_lab_code)
                   VALUES (?,?,?,?,?,?,'draft',?)""",
                [
                    equipment_id,
                    data.plan_id,
                    template["id"],
                    template["version"],
                    json.dumps(snapshot, ensure_ascii=False),
                    json.dumps(parameters, ensure_ascii=False),
                    issuing,
                ],
            )
            conn.commit()
            session_id = cur.lastrowid
        finally:
            conn.close()
        return self.get_session(session_id)

    def get_session(self, uid: int) -> Optional[dict]:
        conn = _db()
        try:
            return self._session(conn, uid)
        finally:
            conn.close()

    def list_open_sessions(self) -> list[dict]:
        conn = _db()
        try:
            rows = conn.execute(
                """SELECT s.id, s.equipment_id, s.status, s.updated_at, s.performed_on,
                          e.code AS equipment_code, e.label AS equipment_label,
                          t.name AS template_name
                   FROM qualite_metrology_check_session s
                   JOIN qualite_equipment e ON e.id = s.equipment_id
                   LEFT JOIN qualite_metrology_check_template t ON t.id = s.template_id
                   WHERE s.status IN ('draft', 'in_progress')
                   ORDER BY s.updated_at DESC, s.id DESC"""
            ).fetchall()
            return [
                {
                    "uid": row["id"],
                    "equipment_id": row["equipment_id"],
                    "equipment_code": row["equipment_code"] or "",
                    "equipment_label": row["equipment_label"] or "",
                    "template_name": row["template_name"] or "",
                    "status": row["status"],
                    "performed_on": row["performed_on"],
                    "updated_at": row["updated_at"] or "",
                }
                for row in rows
            ]
        finally:
            conn.close()

    def list_sessions(self, equipment_id: int) -> list[dict]:
        conn = _db()
        try:
            rows = conn.execute(
                "SELECT id FROM qualite_metrology_check_session WHERE equipment_id=? ORDER BY id DESC",
                [equipment_id],
            ).fetchall()
            return [self._session(conn, row["id"]) for row in rows]
        finally:
            conn.close()

    def save_session(self, uid: int, data: CheckSessionWrite) -> dict:
        conn = _db()
        try:
            session = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [uid]).fetchone()
            if session is None:
                return None
            if session["status"] in {"completed", "validated"}:
                raise CheckValidationError("Cette vérification est figée. L'historique n'est pas réécrit.")
            fields = {}
            for key in ("performed_on", "operator_name", "temperature_start", "temperature_end", "place", "observations"):
                if key in data.model_fields_set:
                    fields[key] = getattr(data, key)
            if "issuing_lab_code" in data.model_fields_set:
                lab = self._catalog_lab(data.issuing_lab_code)
                if data.issuing_lab_code and not lab:
                    raise CheckValidationError("Le laboratoire d'émission doit appartenir au référentiel RaLab.")
                fields["issuing_lab_code"] = lab
            if data.results is not None:
                self._replace_results(conn, session, data.results)
            if data.means is not None:
                self._replace_means(conn, session, data.means)
            summary = self._conclusion(conn, session["id"])
            if data.declared_conclusion in {"conforme", "non_conforme", "a_completer"}:
                summary["declared_conclusion"] = data.declared_conclusion
                if data.declared_conclusion != summary["computed_conclusion"]:
                    summary["conclusion_conflict"] = True
            if data.conclusion_override:
                if data.conclusion_override not in {"conforme", "non_conforme"}:
                    raise CheckValidationError("La conclusion retenue doit être Conforme ou Non conforme.")
                if not _clean(data.conclusion_override_reason):
                    raise CheckValidationError(
                        "Écart entre conformité calculée et conformité déclarée. Une justification est requise."
                    )
                summary["final_conclusion"] = data.conclusion_override
                summary["conclusion_override"] = data.conclusion_override
                summary["conclusion_override_reason"] = _clean(data.conclusion_override_reason)
            fields["conclusion"] = summary["final_conclusion"]
            fields["computed_conclusion"] = summary["computed_conclusion"]
            fields["declared_conclusion"] = summary["declared_conclusion"]
            fields["final_conclusion"] = summary["final_conclusion"]
            fields["conclusion_conflict"] = 1 if summary["conclusion_conflict"] else 0
            fields["conclusion_override"] = summary.get("conclusion_override")
            fields["conclusion_override_reason"] = summary.get("conclusion_override_reason")
            if data.source_file:
                fields["source_file"] = _clean(data.source_file)
            if data.source_conclusion:
                fields["source_conclusion"] = _clean(data.source_conclusion)
            if data.status:
                if data.status not in {"draft", "in_progress"}:
                    raise CheckValidationError("Utilisez la finalisation pour terminer ou valider.")
                fields["status"] = data.status
            fields["updated_at"] = now_iso()
            sets = ", ".join(f"{key}=?" for key in fields)
            conn.execute(
                f"UPDATE qualite_metrology_check_session SET {sets} WHERE id=?",
                list(fields.values()) + [uid],
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_session(uid)

    def finalize(self, uid: int, *, validate: bool = False) -> dict:
        conn = _db()
        try:
            session = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [uid]).fetchone()
            if session is None:
                return None
            if session["status"] == "validated":
                raise CheckValidationError("Cette vérification est déjà validée.")
            lab = self._catalog_lab(session["issuing_lab_code"])
            if not lab:
                raise CheckValidationError("Le laboratoire d'émission est obligatoire.")
            snapshot = json.loads(session["template_snapshot"])
            missing = missing_parameter_labels(
                snapshot.get("parameter_definitions") or [],
                json.loads(session["parameter_snapshot"] or "[]"),
            )
            if missing:
                raise CheckValidationError("Paramètre nécessaire à la vérification : " + ", ".join(missing))
            conflict = conn.execute(
                """SELECT 1 FROM qualite_metrology_check_result
                   WHERE session_id=? AND conformity_conflict=1
                     AND (conformity_override IS NULL OR trim(conformity_override)='')
                   LIMIT 1""",
                [uid],
            ).fetchone()
            if conflict or session["conclusion_conflict"] and not _clean(session["conclusion_override_reason"]):
                raise CheckValidationError(
                    "Écart entre conformité calculée et conformité déclarée. Une justification est requise."
                )
            conclusion = self._conclusion(conn, uid)["final_conclusion"]
            if conclusion == "a_completer":
                raise CheckValidationError("La vérification est incomplète ou encore à compléter. Elle ne peut pas être validée.")
            if conclusion == "conforme":
                failed = conn.execute(
                    """SELECT 1 FROM qualite_metrology_check_result
                       WHERE session_id=? AND conform_status='non_conforme' LIMIT 1""",
                    [uid],
                ).fetchone()
                if failed:
                    raise CheckValidationError("Un critère obligatoire est non conforme. La conclusion ne peut pas être Conforme.")
            current_number = str(session["report_number"] or "")
            report_number = current_number if current_number and "XX" not in current_number else self._next_report_number(conn, session, lab)
            status = "validated" if validate else "completed"
            validator = self._validator_name() if validate else None
            validated_on = now_iso() if validate else None
            conn.execute(
                """UPDATE qualite_metrology_check_session
                   SET conclusion=?, report_number=?, status=?, issuing_lab_code=?,
                       validated_by=?, validated_on=?, updated_at=?
                   WHERE id=?""",
                [conclusion, report_number, status, lab, validator, validated_on, now_iso(), uid],
            )
            conn.commit()
            operation_id = self._ensure_operation(conn, uid)
            conn.execute(
                "UPDATE qualite_metrology_check_session SET metrology_operation_id=?, updated_at=? WHERE id=?",
                [operation_id, now_iso(), uid],
            )
            conn.commit()
            if validate:
                self._store_constat(conn, uid, replace=False)
                conn.commit()
        finally:
            conn.close()
        return self.get_session(uid)

    def _used(self, conn: sqlite3.Connection, template_id: int) -> bool:
        row = conn.execute(
            "SELECT 1 FROM qualite_metrology_check_session WHERE template_id=? LIMIT 1",
            [template_id],
        ).fetchone()
        return row is not None

    def _session(self, conn: sqlite3.Connection, uid: int) -> Optional[dict]:
        row = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [uid]).fetchone()
        if row is None:
            return None
        results = []
        for result in conn.execute(
            "SELECT * FROM qualite_metrology_check_result WHERE session_id=? ORDER BY id",
            [uid],
        ):
            measures = [
                {
                    "position": measure["position"],
                    "numeric_value": measure["numeric_value"],
                    "text_value": measure["text_value"],
                    "source_text": _opt(measure, "source_text"),
                    "source_formula": _opt(measure, "source_formula"),
                    "source_location": _opt(measure, "source_location"),
                    "computed_conformity": _opt(measure, "computed_conformity"),
                }
                for measure in conn.execute(
                    "SELECT * FROM qualite_metrology_check_measure WHERE result_id=? ORDER BY position",
                    [result["id"]],
                )
            ]
            results.append({
                "uid": result["id"],
                "item_key": result["item_key"],
                "numeric_value": result["numeric_value"],
                "text_value": result["text_value"],
                "choice_value": result["choice_value"],
                "conform_status": result["conform_status"],
                "computed_conformity": _opt(result, "computed_conformity"),
                "declared_conformity": _opt(result, "declared_conformity"),
                "final_conformity": _opt(result, "final_conformity"),
                "conformity_override": _opt(result, "conformity_override"),
                "override_reason": _opt(result, "override_reason"),
                "conformity_conflict": bool(_opt(result, "conformity_conflict", 0)),
                "source_value": _opt(result, "source_value"),
                "source_tolerance": _opt(result, "source_tolerance"),
                "source_conformity": _opt(result, "source_conformity"),
                "source_formula": _opt(result, "source_formula"),
                "source_location": _opt(result, "source_location"),
                "source_file": _opt(result, "source_file"),
                "observation": result["observation"],
                "measures": measures,
            })
        means = []
        for mean in conn.execute(
            """SELECT m.*, e.equipment_type, e.status AS equipment_status
               FROM qualite_metrology_check_mean m
               LEFT JOIN qualite_equipment e ON e.id = m.equipment_id
               WHERE m.session_id=? ORDER BY m.id""",
            [uid],
        ):
            means.append({
                "uid": mean["id"],
                "equipment_id": mean["equipment_id"],
                "code": mean["code_snapshot"],
                "label": mean["label_snapshot"],
                "serial_number": mean["serial_snapshot"],
                "equipment_type": mean["equipment_type"],
                "equipment_status": mean["equipment_status"],
                "situation": mean["situation_snapshot"],
                "last_calibration_on": mean["last_calibration_on"],
                "valid_until": mean["valid_until"],
                "warning": mean["warning"],
            })
        snapshot = json.loads(row["template_snapshot"])
        return {
            "uid": row["id"],
            "equipment_id": row["equipment_id"],
            "plan_id": row["metrology_plan_id"],
            "operation_id": row["metrology_operation_id"],
            "template_id": row["template_id"],
            "template_version": row["template_version"],
            "template_snapshot": snapshot,
            "status": row["status"],
            "performed_on": row["performed_on"],
            "operator_name": row["operator_name"],
            "temperature_start": row["temperature_start"],
            "temperature_end": row["temperature_end"],
            "place": row["place"],
            "observations": row["observations"],
            "report_number": row["report_number"],
            "conclusion": row["conclusion"],
            "computed_conclusion": _opt(row, "computed_conclusion"),
            "declared_conclusion": _opt(row, "declared_conclusion"),
            "final_conclusion": _opt(row, "final_conclusion"),
            "conclusion_conflict": bool(_opt(row, "conclusion_conflict", 0)),
            "conclusion_override": _opt(row, "conclusion_override"),
            "conclusion_override_reason": _opt(row, "conclusion_override_reason"),
            "issuing_lab_code": _opt(row, "issuing_lab_code"),
            "validated_by": _opt(row, "validated_by"),
            "validated_on": _opt(row, "validated_on"),
            "constat_document_id": _opt(row, "constat_document_id"),
            "constat_version": _opt(row, "constat_version"),
            "constat_snapshot": json.loads(row["constat_snapshot"]) if _opt(row, "constat_snapshot") else None,
            "source_file": _opt(row, "source_file"),
            "source_conclusion": _opt(row, "source_conclusion"),
            "results": results,
            "means": means,
            "created_at": row["created_at"] or "",
            "updated_at": row["updated_at"] or "",
        }

    def _replace_results(self, conn, session, results) -> None:
        snapshot = json.loads(session["template_snapshot"])
        items = snapshot.get("items") or []
        conn.execute("DELETE FROM qualite_metrology_check_result WHERE session_id=?", [session["id"]])
        incoming = {result.item_key: result for result in results}
        values: dict[str, Optional[float]] = {}
        measure_flags: dict[str, list] = {}
        measure_lists: dict[str, list] = {}
        prepared = []
        for _pass in range(2):
            prepared = []
            for item in items:
                incoming_row = incoming.get(item["item_key"])
                measures = list(incoming_row.measures) if incoming_row else []
                numbers = [measure.numeric_value for measure in measures]
                measure_lists[item["item_key"]] = numbers
                spec = loads_spec(item.get("calculation_spec")) if item.get("calculation_spec") else None
                nominal = None
                if item.get("nominal_value") not in {None, ""}:
                    try:
                        nominal = float(str(item.get("nominal_value")).replace(",", "."))
                    except ValueError:
                        nominal = None
                if item["result_kind"] in {"numeric", "calculated"} or spec:
                    value = compute_value(spec, numbers, values, measure_flags, nominal, measure_lists)
                else:
                    value = None
                values[item["item_key"]] = value
                gaps = dose_gaps(measure_lists.get(spec.get("current")) or [], spec, measure_lists) if spec and spec.get("op") == "dose_series" else None
                low = item.get("tolerance_min")
                high = item.get("tolerance_max")
                low_inclusive = bool(item.get("low_inclusive", True))
                high_inclusive = bool(item.get("high_inclusive", True))
                flags = [
                    judge_conformity(
                        number,
                        auto=bool(item.get("auto_conform")),
                        low=low,
                        high=high,
                        low_inclusive=low_inclusive,
                        high_inclusive=high_inclusive,
                    )
                    for number in numbers
                ] if item.get("conformity_scope") == "each_measure" else []
                if gaps is not None:
                    flags = [
                        judge_conformity(
                            gap,
                            auto=bool(item.get("auto_conform")),
                            low=low,
                            high=high,
                            low_inclusive=low_inclusive,
                            high_inclusive=high_inclusive,
                        )
                        for gap in gaps
                    ]
                measure_flags[item["item_key"]] = flags
                if item.get("conformity_scope") == "each_measure" and item.get("auto_conform"):
                    if not flags:
                        judged = None
                    elif any(flag == "non_conforme" for flag in flags):
                        judged = "non_conforme"
                    elif any(flag is None for flag in flags):
                        judged = None
                    else:
                        judged = "conforme"
                else:
                    judged = judge_conformity(
                        value,
                        auto=bool(item.get("auto_conform")),
                        low=low,
                        high=high,
                        low_inclusive=low_inclusive,
                        high_inclusive=high_inclusive,
                    )
                declared = None
                if incoming_row:
                    declared = incoming_row.declared_conformity or incoming_row.conform_status
                if declared not in {"conforme", "non_conforme"}:
                    declared = None
                if item["result_kind"] == "conform" and incoming_row and incoming_row.choice_value in {"conforme", "non_conforme"}:
                    declared = incoming_row.choice_value
                if item["result_kind"] == "choice" and incoming_row and incoming_row.choice_value:
                    folded = fold_text(incoming_row.choice_value)
                    if folded in {"bon", "conforme", "presente", "absente", "oui"}:
                        judged = "conforme"
                    elif "non conforme" in folded or folded in {"non_conforme", "nc"}:
                        judged = "non_conforme"
                    elif folded == "observation":
                        judged = "conforme" if _clean(incoming_row.observation) or _clean(incoming_row.text_value) else None
                if item["result_kind"] == "yes_no" and incoming_row and incoming_row.choice_value and item.get("auto_conform"):
                    expected = fold_text(item.get("nominal_value"))
                    given = fold_text(incoming_row.choice_value)
                    if expected in {"oui", "non"}:
                        judged = "conforme" if given == expected else "non_conforme"
                if item["result_kind"] in {"text", "observation"}:
                    judged = None
                    filled = bool(incoming_row and (_clean(incoming_row.text_value) or _clean(incoming_row.observation)))
                    if declared is None:
                        declared = "conforme" if filled else None
                try:
                    resolved = resolve_conformity(
                        judged,
                        declared,
                        incoming_row.conformity_override if incoming_row else None,
                        incoming_row.override_reason if incoming_row else None,
                    )
                except FormulaError as exc:
                    raise CheckValidationError(str(exc)) from exc
                if gaps is not None:
                    measures = [
                        type("Gap", (), {
                            "position": index + 1,
                            "numeric_value": gap,
                            "text_value": None,
                            "source_text": None,
                            "source_formula": None,
                            "source_location": None,
                        })()
                        for index, gap in enumerate(gaps)
                    ]
                prepared.append((item, incoming_row, value, resolved, measures, flags))
        for item, incoming_row, value, resolved, measures, flags in prepared:
            cur = conn.execute(
                """INSERT INTO qualite_metrology_check_result
                   (session_id, item_key, numeric_value, text_value, choice_value, conform_status, observation,
                    computed_conformity, declared_conformity, final_conformity, conformity_override, override_reason,
                    conformity_conflict, source_value, source_tolerance, source_conformity, source_formula,
                    source_location, source_file)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [
                    session["id"],
                    item["item_key"],
                    value,
                    _clean(incoming_row.text_value) if incoming_row else None,
                    _clean(incoming_row.choice_value) if incoming_row else None,
                    resolved["final_conformity"],
                    _clean(incoming_row.observation) if incoming_row and item.get("allow_observation", True) else None,
                    resolved["computed_conformity"],
                    resolved["declared_conformity"],
                    resolved["final_conformity"],
                    resolved["conformity_override"],
                    _clean(incoming_row.override_reason) if incoming_row else None,
                    1 if resolved["conformity_conflict"] else 0,
                    _clean(incoming_row.source_value) if incoming_row else None,
                    _clean(incoming_row.source_tolerance) if incoming_row else item.get("source_tolerance"),
                    _clean(incoming_row.source_conformity) if incoming_row else None,
                    _clean(incoming_row.source_formula) if incoming_row else None,
                    _clean(incoming_row.source_location) if incoming_row else None,
                    _clean(incoming_row.source_file) if incoming_row else None,
                ],
            )
            for index, measure in enumerate(measures):
                conn.execute(
                    """INSERT INTO qualite_metrology_check_measure
                       (result_id, position, numeric_value, text_value, source_text, source_formula,
                        source_location, computed_conformity)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    [
                        cur.lastrowid, measure.position, measure.numeric_value, _clean(measure.text_value),
                        _clean(measure.source_text), _clean(measure.source_formula), _clean(measure.source_location),
                        flags[index] if index < len(flags) else None,
                    ],
                )

    def _replace_means(self, conn, session, means) -> None:
        conn.execute("DELETE FROM qualite_metrology_check_mean WHERE session_id=?", [session["id"]])
        for mean in means:
            snap = self._mean_snapshot(conn, mean.equipment_id, session["performed_on"])
            conn.execute(
                """INSERT INTO qualite_metrology_check_mean
                   (session_id, equipment_id, code_snapshot, label_snapshot, serial_snapshot,
                    situation_snapshot, last_calibration_on, valid_until, warning)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                [
                    session["id"], mean.equipment_id, snap["code"], snap["label"], snap["serial_number"],
                    snap["situation"], snap["last_calibration_on"], snap["valid_until"], snap["warning"],
                ],
            )

    def _mean_snapshot(self, conn, equipment_id: int, performed_on: Optional[str]) -> dict:
        equipment = conn.execute(
            "SELECT code, label, serial_number FROM qualite_equipment WHERE id=?",
            [equipment_id],
        ).fetchone()
        if equipment is None:
            raise CheckValidationError("Moyen de contrôle introuvable.")
        calibration = conn.execute(
            """SELECT performed_on, valid_until, status FROM qualite_metrology
               WHERE equipment_id=? AND control_type='Étalonnage' AND status='Valide'
                 AND performed_on IS NOT NULL AND trim(performed_on) <> ''
               ORDER BY performed_on DESC, id DESC LIMIT 1""",
            [equipment_id],
        ).fetchone()
        situation = "Sans contrôle"
        warning = "Aucun étalonnage valide enregistré pour ce moyen."
        last_on = None
        valid_until = None
        if calibration:
            last_on = calibration["performed_on"]
            valid_until = calibration["valid_until"]
            reference_day = (performed_on or date.today().isoformat())[:10]
            if valid_until and str(valid_until)[:10] < reference_day:
                situation = "Dépassé"
                warning = "Le moyen est dépassé à la date de la vérification."
            elif calibration["status"] == "Non conforme":
                situation = "Non conforme"
                warning = "Le dernier étalonnage du moyen est non conforme."
            else:
                situation = "Conforme"
                warning = None
        if situation in WARNING_SITUATIONS and warning is None:
            warning = f"Situation du moyen : {situation}."
        return {
            "code": equipment["code"],
            "label": equipment["label"],
            "serial_number": equipment["serial_number"],
            "situation": situation,
            "last_calibration_on": last_on,
            "valid_until": valid_until,
            "warning": warning,
        }

    def _conclusion(self, conn, session_id: int) -> dict:
        session = conn.execute(
            "SELECT template_snapshot FROM qualite_metrology_check_session WHERE id=?",
            [session_id],
        ).fetchone()
        snapshot = json.loads(session["template_snapshot"])
        items = snapshot.get("items") or []
        rows = {
            row["item_key"]: row
            for row in conn.execute(
                """SELECT item_key, computed_conformity, declared_conformity, final_conformity,
                          conformity_conflict, conformity_override
                   FROM qualite_metrology_check_result WHERE session_id=?""",
                [session_id],
            )
        }
        computed_statuses = {}
        final_statuses = {}
        declared_statuses = {}
        any_declared = False
        any_conflict = False
        for item in items:
            row = rows.get(item.get("item_key"))
            computed = row["computed_conformity"] if row else None
            declared = row["declared_conformity"] if row else None
            final = row["final_conformity"] if row else None
            overridden = bool(row and _clean(row["conformity_override"]))
            conflict = bool(row and row["conformity_conflict"] and not overridden)
            if conflict:
                any_conflict = True
            computed_statuses[item.get("item_key")] = computed if computed is not None else final
            final_statuses[item.get("item_key")] = None if conflict else final
            declared_statuses[item.get("item_key")] = declared
            if declared:
                any_declared = True
        return {
            "computed_conclusion": overall_conclusion(items, computed_statuses),
            "declared_conclusion": overall_conclusion(items, declared_statuses) if any_declared else None,
            "final_conclusion": overall_conclusion(items, final_statuses),
            "conclusion_conflict": any_conflict,
        }

    def compatible_templates(self, equipment_id: int, plan_id: int | None = None) -> list[dict]:
        conn = _db()
        try:
            equipment = conn.execute(
                "SELECT equipment_type FROM qualite_equipment WHERE id=?",
                [equipment_id],
            ).fetchone()
            if equipment is None:
                raise CheckValidationError("Équipement introuvable.")
            plan = None
            if plan_id:
                plan = conn.execute(
                    """SELECT id, control_type, mode, equipment_id, check_template_id
                       FROM qualite_metrology_plan WHERE id=?""",
                    [plan_id],
                ).fetchone()
                if plan is None or int(plan["equipment_id"]) != int(equipment_id):
                    raise CheckValidationError("La règle ne correspond pas à cet équipement.")
            rows = conn.execute(
                """SELECT * FROM qualite_metrology_check_template
                   WHERE active=1 AND review_status='valide'
                   ORDER BY equipment_type, name, version DESC"""
            ).fetchall()
            matches = []
            for row in rows:
                if not equipment_accepts_template(conn, equipment_id, equipment["equipment_type"], row):
                    continue
                if plan and not plan_accepts_template(plan["control_type"], plan["mode"], row["control_type"]):
                    continue
                if plan and not plan_offers_template(conn, equipment_id, plan, int(row["id"])):
                    continue
                matches.append(_template_dict(row, []))
            return matches
        finally:
            conn.close()

    def new_constat_version(self, uid: int) -> dict:
        conn = _db()
        try:
            session = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [uid]).fetchone()
            if session is None:
                raise CheckValidationError("Vérification introuvable.")
            if session["status"] != "validated":
                raise CheckValidationError("Seule une vérification validée possède un constat de référence.")
            self._store_constat(conn, uid, replace=True)
            conn.commit()
        finally:
            conn.close()
        return self.get_session(uid)

    def _catalog_lab(self, code) -> str | None:
        raw = re.sub(r"[^A-Za-z0-9]", "", str(code or "")).upper()
        if not raw or raw == "XX":
            return None
        row = LaboratoiresRepository(get_db_path()).get_by_code(raw)
        return row.code if row else None

    def _validator_name(self) -> str | None:
        from app.core.api_security import current_request_user_label

        label = str(current_request_user_label() or "").strip()
        if not label or label == "Utilisateur":
            return None
        try:
            from app.repositories.security_repository import SecurityRepository

            user = SecurityRepository().get_user_by_email(label)
            if user is not None and user["display_name"]:
                return str(user["display_name"])
        except Exception:
            return label
        return label

    def _constat_snapshot(self, conn, uid: int) -> dict:
        session = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [uid]).fetchone()
        equipment = conn.execute("SELECT * FROM qualite_equipment WHERE id=?", [session["equipment_id"]]).fetchone()
        payload = self._session(conn, uid)
        payload["equipment"] = {
            "code": equipment["code"] if equipment else "",
            "label": equipment["label"] if equipment else "",
            "equipment_type": equipment["equipment_type"] if equipment else "",
            "serial_number": equipment["serial_number"] if equipment else "",
        }
        return payload

    def _store_constat(self, conn, uid: int, replace: bool) -> None:
        session = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [uid]).fetchone()
        if session["constat_document_id"] and not replace:
            return
        if not session["metrology_operation_id"]:
            raise CheckValidationError("Le constat PDF nécessite l'opération métrologique.")
        snapshot = self._constat_snapshot(conn, uid)
        version = int(session["constat_version"] or 0) + 1
        snapshot["constat_version"] = version
        content = build_constat_pdf(snapshot)
        name = f"Constat_{session['report_number'] or uid}_v{version}.pdf"
        folder = storage_root() / str(session["metrology_operation_id"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)
        stored = f"qualite/metrology/{session['metrology_operation_id']}/{name}"
        document = MetrologyDocumentRepository().create(
            int(session["metrology_operation_id"]),
            type("Doc", (), {
                "document_kind": "constat",
                "file_name": name,
                "stored_path": stored,
                "content_type": "application/pdf",
                "created_by": session["validated_by"],
            })(),
        )
        conn.execute(
            """UPDATE qualite_metrology_check_session
               SET constat_document_id=?, constat_version=?, constat_snapshot=?, updated_at=?
               WHERE id=?""",
            [document.uid, version, json.dumps(snapshot, ensure_ascii=False), now_iso(), uid],
        )

    def _next_report_number(self, conn, session, labo: str) -> str:
        labo = re.sub(r"[^A-Z0-9]", "", str(labo or "").upper())
        if not labo or labo == "XX":
            raise CheckValidationError("Le laboratoire d'émission est obligatoire.")
        year = date.today().year
        if session["performed_on"]:
            try:
                year = date.fromisoformat(str(session["performed_on"])[:10]).year
            except ValueError:
                year = date.today().year
        prefix = f"{year}-{labo}-CST"
        rows = conn.execute(
            """SELECT report_number FROM qualite_metrology_check_session
               WHERE report_number LIKE ?""",
            [prefix + "%"],
        ).fetchall()
        seq = 0
        for row in rows:
            match = re.fullmatch(rf"{re.escape(prefix)}(\d+)", str(row["report_number"] or ""))
            if match:
                seq = max(seq, int(match.group(1)))
        return f"{prefix}{seq + 1:04d}"

    def _ensure_operation(self, conn, session_id: int) -> int:
        session = conn.execute("SELECT * FROM qualite_metrology_check_session WHERE id=?", [session_id]).fetchone()
        snapshot = json.loads(session["template_snapshot"])
        status = "Valide" if session["conclusion"] == "conforme" else "Non conforme"
        notes = session["observations"] or ""
        control_type = snapshot.get("control_type") or "Vérification interne"
        if session["metrology_plan_id"]:
            plan = conn.execute(
                "SELECT control_type FROM qualite_metrology_plan WHERE id=?",
                [session["metrology_plan_id"]],
            ).fetchone()
            if plan and plan["control_type"]:
                control_type = plan["control_type"]
        if session["metrology_operation_id"]:
            MetrologyRepository().update(int(session["metrology_operation_id"]), MetrologyUpdateSchema(
                status=status,
                reference=session["report_number"],
                performed_on=session["performed_on"],
                notes=notes or None,
            ))
            return int(session["metrology_operation_id"])
        created = MetrologyRepository().create(MetrologyCreateSchema(
            equipment_id=int(session["equipment_id"]),
            control_type=control_type,
            status=status,
            reference=session["report_number"],
            performed_on=session["performed_on"],
            notes=notes or None,
            metrology_plan_id=session["metrology_plan_id"],
        ))
        return created.uid
