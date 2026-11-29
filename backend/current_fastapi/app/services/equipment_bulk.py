"""Modification collective de matériels et dépôt d'un même document.

Les champs de situation restent hors de cette voie. Une erreur annule toute
l'opération. Les fichiers créés pendant une tentative échouée sont supprimés.
"""
from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import date, datetime
from pathlib import Path

from app.models.qualite import (
    CONTROL_STATUTS,
    CONTROL_TYPES,
    USAGE_SCOPE_EXAMPLES,
    MetrologyCreateSchema,
    MetrologyDocumentCreateSchema,
)
from app.repositories.qualite_repository import MetrologyDocumentRepository, MetrologyRepository
from app.services.metrology_status import AmbiguousMetrologyPlanError, MetrologyPlanLinkError

DOCUMENT_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
DOCUMENT_KINDS = {"certificat", "fiche", "constat"}
_OPERATION_TYPES = set(CONTROL_TYPES) | {"Vérification interne", "Vérification intermédiaire"}
DOCUMENT_SIZE_LIMIT = 25 * 1024 * 1024
_SHARE_TOKEN = re.compile(r"^share-([0-9a-f]{32})(?:\.[a-z0-9]+)?$", re.IGNORECASE)

LIFE_FIELDS = {
    "labo_code": "laboratoire propriétaire",
    "user_labo_code": "laboratoire utilisateur",
    "current_location": "localisation actuelle",
    "affectation": "affectation",
    "status": "état",
}
BLOCKED_FIELDS = {
    "code": "code matériel",
    "serial_number": "numéro de série",
    "lieu": "lieu",
}
TEXT_FIELDS = (
    "label",
    "equipment_type",
    "usage_scope",
    "manufacturer",
    "model_name",
    "supplier",
    "domain",
    "notes",
    "precision",
    "division",
)
DATE_FIELDS = ("purchase_date", "warranty_end_date")
NUMBER_FIELDS = ("m_tare", "volume_cm3", "capacite", "sensibilite", "facteur_k")
TECHNICAL_FIELDS = {
    "comparateur": {"division", "precision"},
    "moule": {"m_tare", "volume_cm3"},
    "anneau": {"capacite", "sensibilite", "facteur_k"},
    "gammadensimetre": set(),
    "generic": {
        "m_tare",
        "volume_cm3",
        "division",
        "precision",
        "capacite",
        "sensibilite",
        "facteur_k",
    },
}


class EquipmentBulkError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _fold(value) -> str:
    text = str(value or "").lower()
    text = unicodedata.normalize("NFD", text)
    return "".join(character for character in text if unicodedata.category(character) != "Mn")


def _cell(row, name: str):
    try:
        return row[name]
    except (ValueError, KeyError, IndexError):
        return ""


def equipment_profile(row) -> str:
    """Même ordre que la fiche : le type d'abord, sinon les mots de la désignation."""
    typed = _fold(_cell(row, "equipment_type"))
    if typed:
        if re.search(r"comparateur", typed):
            return "comparateur"
        if re.search(r"anneau|dynamom|capteur", typed):
            return "anneau"
        if re.search(r"moule|proctor|\bcbr\b", typed):
            return "moule"
        if re.search(r"gamma|electrodens|densimetre", typed):
            return "gammadensimetre"
        return "generic"
    text = _fold(" ".join(str(_cell(row, name) or "") for name in ("code", "label", "domain", "category", "notes")))
    if any(token in text for token in ("pqi", "gamma", "gammadens", "electrodens", "densimetre")):
        return "gammadensimetre"
    if "comparateur" in text and "support" not in text:
        return "comparateur"
    if any(token in text for token in ("anneau", "dynamom", "capteur")):
        return "anneau"
    if any(token in text for token in ("moule", "corps de", "cbr", "proctor", " pn")):
        return "moule"
    return "generic"


def _blank(value) -> str:
    return "" if value is None else str(value).strip()


def _iso_date(value, label: str):
    text = _blank(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError as exc:
        raise EquipmentBulkError(f"{label} invalide.", 400) from exc


def normalize_bulk_fields(fields: dict) -> dict:
    if not isinstance(fields, dict) or not fields:
        raise EquipmentBulkError("Aucun champ à modifier.", 400)
    cleaned = {}
    for key, value in fields.items():
        if key in LIFE_FIELDS:
            raise EquipmentBulkError(
                f"Le champ {LIFE_FIELDS[key]} se modifie par la Vie du matériel.",
                409,
            )
        if key in BLOCKED_FIELDS:
            raise EquipmentBulkError(
                f"Le {BLOCKED_FIELDS[key]} ne se modifie pas collectivement.",
                400,
            )
        if key == "metrology_required":
            if not isinstance(value, bool):
                raise EquipmentBulkError("Suivi métrologique invalide.", 400)
            cleaned[key] = 1 if value else 0
            continue
        if key in DATE_FIELDS:
            label = "Date d'achat" if key == "purchase_date" else "Date de fin de garantie"
            cleaned[key] = _iso_date(value, label)
            continue
        if key in NUMBER_FIELDS:
            if value is None or _blank(value) == "":
                cleaned[key] = None
                continue
            if isinstance(value, bool):
                raise EquipmentBulkError(f"Valeur numérique invalide : {key}.", 400)
            try:
                cleaned[key] = float(str(value).replace(",", "."))
            except (TypeError, ValueError) as exc:
                raise EquipmentBulkError(f"Valeur numérique invalide : {key}.", 400) from exc
            continue
        if key not in TEXT_FIELDS:
            raise EquipmentBulkError(f"Champ non autorisé en modification collective : {key}.", 400)
        text = _blank(value)
        if key == "label" and not text:
            raise EquipmentBulkError("La désignation ne peut pas être vide.", 400)
        if key == "usage_scope" and text and text not in USAGE_SCOPE_EXAMPLES:
            raise EquipmentBulkError("Usage inconnu.", 400)
        cleaned[key] = text or None
    return cleaned


def _unique_ids(ids) -> list[int]:
    found = []
    seen = set()
    for raw in ids or []:
        try:
            uid = int(raw)
        except (TypeError, ValueError) as exc:
            raise EquipmentBulkError("Identifiant matériel invalide.", 400) from exc
        if uid in seen:
            continue
        seen.add(uid)
        found.append(uid)
    if not found:
        raise EquipmentBulkError("Aucun matériel.", 400)
    return found


def _load_locked(con, ids: list[int]):
    rows = []
    for uid in sorted(ids):
        row = con.execute(
            """SELECT id, code, label, equipment_type, domain, category, notes, supplier, manufacturer
               FROM qualite_equipment WHERE id=? FOR UPDATE""",
            [uid],
        ).fetchone()
        if row is None:
            raise EquipmentBulkError(f"Matériel introuvable : {uid}.", 404)
        rows.append(row)
    return rows


def _check_technical(rows, fields: dict) -> None:
    requested = [key for key in fields if key in TECHNICAL_FIELDS["generic"]]
    if not requested:
        return
    for row in rows:
        allowed = TECHNICAL_FIELDS[equipment_profile(row)]
        refused = [key for key in requested if key not in allowed]
        if refused:
            names = ", ".join(refused)
            raise EquipmentBulkError(
                f"{row['code']} : {names} n'est pas applicable à ce matériel.",
                400,
            )


def apply_bulk_update(ids, fields: dict) -> dict:
    cleaned = normalize_bulk_fields(fields)
    unique = _unique_ids(ids)
    from app.core.database import connect_domain

    connection = connect_domain("core")
    try:
        rows = _load_locked(connection, unique)
        _check_technical(rows, cleaned)
        names = list(cleaned)
        sets = ", ".join(f"{name}=?" for name in names)
        stamp = datetime.now().isoformat()
        values = [cleaned[name] for name in names]
        for row in rows:
            connection.execute(
                f"UPDATE qualite_equipment SET {sets}, updated_at=? WHERE id=?",
                values + [stamp, row["id"]],
            )
        connection.commit()
        return {"updated": len(rows), "ids": [int(row["id"]) for row in rows]}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _latest_operation(con, equipment_id: int, control_type: str):
    return con.execute(
        """
        SELECT id FROM qualite_metrology
        WHERE equipment_id=? AND control_type=?
        ORDER BY CASE WHEN performed_on IS NULL OR trim(performed_on) = '' THEN 1 ELSE 0 END,
                 performed_on DESC, id DESC
        LIMIT 1
        """,
        [equipment_id, control_type],
    ).fetchone()


def document_share_token(stored_path: str) -> str:
    """Jeton d'un dépôt collectif. Le nom affiché du fichier n'en fait pas partie."""
    match = _SHARE_TOKEN.match(Path(str(stored_path or "")).name)
    return match.group(1).lower() if match else ""


def common_documents(ids) -> list[dict]:
    """Documents dont le même dépôt collectif couvre exactement tous les matériels."""
    raw = list(ids or [])
    if len(raw) < 2:
        return []
    unique = _unique_ids(raw)
    if len(unique) < 2:
        return []
    from app.core.database import connect_domain

    marks = ", ".join("?" for _ in unique)
    connection = connect_domain("core")
    try:
        rows = connection.execute(
            f"""
            SELECT d.file_name, d.document_kind, d.stored_path, d.content_type,
                   m.equipment_id, m.id AS operation_id, m.control_type, m.status,
                   m.performed_on, m.valid_until, m.reference, m.provider, m.notes
            FROM qualite_metrology_documents d
            JOIN qualite_metrology m ON m.id = d.metrology_id
            WHERE m.equipment_id IN ({marks})
            ORDER BY d.id
            """,
            unique,
        ).fetchall()
    finally:
        connection.close()
    grouped: dict[str, list] = {}
    for row in rows:
        token = document_share_token(row["stored_path"])
        if token:
            grouped.setdefault(token, []).append(row)
    wanted = set(unique)
    found = []
    for token, items in grouped.items():
        owners = {int(item["equipment_id"]) for item in items}
        if owners != wanted:
            continue
        sample = items[0]

        def same(name):
            values = [str(item[name] or "").strip() for item in items]
            return values[0] if values and all(value == values[0] for value in values) else ""

        found.append({
            "share_token": token,
            "file_name": sample["file_name"] or "",
            "document_kind": sample["document_kind"] or "",
            "stored_path": sample["stored_path"] or "",
            "content_type": sample["content_type"] or "",
            "operation_ids": [int(item["operation_id"]) for item in items],
            "control_type": same("control_type"),
            "status": same("status"),
            "performed_on": same("performed_on"),
            "valid_until": same("valid_until"),
            "reference": same("reference"),
            "provider": same("provider"),
            "notes": same("notes"),
        })
    return found


def _unlink(paths: list[Path]) -> None:
    for path in paths:
        path.unlink(missing_ok=True)


def _operation_signature(row) -> str:
    periodicity = row["periodicity_months"] if "periodicity_months" in row.keys() else None
    period = "" if periodicity is None else str(int(periodicity))
    frequency_mode = row["frequency_mode"] if "frequency_mode" in row.keys() else ""
    frequency_text = row["frequency_text"] if "frequency_text" in row.keys() else ""
    return "|".join([
        str(row["control_type"] or ""),
        str(row["mode"] or ""),
        period,
        str(frequency_mode or ""),
        str(frequency_text or ""),
    ])


def _plan_for_new_operation(connection, equipment_id: int, control_type: str, signature: str):
    """Choisit la règle désignée. Plusieurs règles ne sont jamais départagées seules."""
    matches = connection.execute(
        """SELECT * FROM qualite_metrology_plan
           WHERE equipment_id=? AND control_type=? AND active=1
           ORDER BY id
           FOR UPDATE""",
        [equipment_id, control_type],
    ).fetchall()
    if signature:
        matches = [row for row in matches if _operation_signature(row) == signature]
    return matches


def share_document(
    ids,
    *,
    mode: str,
    content: bytes,
    file_name: str,
    content_type: str,
    document_kind: str,
    control_type: str,
    storage_root: Path,
    status: str = "",
    performed_on: str = "",
    reference: str = "",
    provider: str = "",
    notes: str = "",
    operation_ids=None,
    plan_signature: str = "",
    valid_until: str = "",
    override_reason: str = "",
) -> dict:
    unique = _unique_ids(ids)
    action = _blank(mode)
    if action not in {"attach", "create"}:
        raise EquipmentBulkError("Choisissez de rattacher le document ou d'enregistrer une opération.", 400)
    chosen_type = _blank(control_type)
    if chosen_type not in _OPERATION_TYPES:
        raise EquipmentBulkError("Type de contrôle inconnu.", 400)
    original_name = Path(file_name or "document").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in DOCUMENT_EXTENSIONS:
        raise EquipmentBulkError("Format non supporté. Utilisez un PDF ou une image.", 400)
    if not content:
        message = "Le document justificatif est obligatoire." if action == "create" else "Fichier vide."
        raise EquipmentBulkError(message, 400)
    if len(content) > DOCUMENT_SIZE_LIMIT:
        raise EquipmentBulkError("Fichier trop volumineux (max 25 Mo).", 400)
    kind = _blank(document_kind) or "certificat"
    if kind not in DOCUMENT_KINDS:
        raise EquipmentBulkError("Type de document inconnu.", 400)
    operation_status = _blank(status)
    performed = _blank(performed_on)
    explicit_due = _iso_date(valid_until, "Échéance")
    signature = _blank(plan_signature)
    if action == "create":
        if operation_status not in CONTROL_STATUTS:
            raise EquipmentBulkError("Choisissez le résultat de l'opération.", 400)
        performed = _iso_date(performed_on, "Date de réalisation")
        if not performed:
            raise EquipmentBulkError("Date de réalisation requise.", 400)

    from app.core.database import connect_domain

    connection = connect_domain("core")
    written: list[Path] = []
    try:
        rows = _load_locked(connection, unique)
        targets = []
        repository = MetrologyRepository()
        pinned = _unique_ids(operation_ids) if operation_ids else []
        if pinned and action != "attach":
            raise EquipmentBulkError("Le dépôt sur des opérations existantes ne crée pas une nouvelle opération.", 400)
        pinned_by_equipment = {}
        if pinned:
            marks = ", ".join("?" for _ in pinned)
            found_operations = connection.execute(
                f"SELECT id, equipment_id, control_type FROM qualite_metrology WHERE id IN ({marks})",
                pinned,
            ).fetchall()
            if len(found_operations) != len(pinned):
                raise EquipmentBulkError("Opération introuvable.", 404)
            selected_ids = {int(row["id"]) for row in rows}
            for operation in found_operations:
                equipment_id = int(operation["equipment_id"])
                if equipment_id not in selected_ids or equipment_id in pinned_by_equipment:
                    raise EquipmentBulkError("Le document doit viser une opération de chaque matériel.", 400)
                if _blank(operation["control_type"]) != chosen_type:
                    raise EquipmentBulkError("Le type de contrôle ne correspond pas à l'opération.", 400)
                pinned_by_equipment[equipment_id] = int(operation["id"])
            if set(pinned_by_equipment) != selected_ids:
                raise EquipmentBulkError("Le document doit viser une opération de chaque matériel.", 400)
        pending = []
        for row in rows:
            if action == "attach":
                if pinned:
                    targets.append((row, pinned_by_equipment[int(row["id"])]))
                    continue
                operation = _latest_operation(connection, int(row["id"]), chosen_type)
                if operation is None:
                    raise EquipmentBulkError(
                        f"{row['code']} : aucune opération « {chosen_type} » à laquelle rattacher le document.",
                        409,
                    )
                targets.append((row, int(operation["id"])))
                continue
            plans = _plan_for_new_operation(connection, int(row["id"]), chosen_type, signature)
            if len(plans) != 1:
                raise EquipmentBulkError(
                    f"{row['code']} : aucune règle unique « {chosen_type} » pour cette opération.",
                    409,
                )
            pending.append((row, plans[0]))
        for row, plan in pending:
            try:
                operation_id = repository.insert_operation(connection, MetrologyCreateSchema(
                    equipment_id=int(row["id"]),
                    control_type=chosen_type,
                    status=operation_status,
                    reference=_blank(reference) or None,
                    provider=_blank(provider) or None,
                    performed_on=performed,
                    valid_until=explicit_due,
                    notes=_blank(notes) or None,
                    override_reason=_blank(override_reason) or None,
                    metrology_plan_id=int(plan["id"]),
                ))
            except AmbiguousMetrologyPlanError as exc:
                raise EquipmentBulkError(f"{row['code']} : {exc}", 409) from exc
            except MetrologyPlanLinkError as exc:
                raise EquipmentBulkError(f"{row['code']} : {exc}", 400) from exc
            targets.append((row, operation_id))

        documents = MetrologyDocumentRepository()
        created = []
        share_token = secrets.token_hex(16)
        stored_name = f"share-{share_token}{suffix}"
        for row, operation_id in targets:
            folder = storage_root / str(operation_id)
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / stored_name
            path.write_bytes(content)
            written.append(path)
            stored_path = f"qualite/metrology/{operation_id}/{stored_name}"
            document_id = documents.insert_document(connection, operation_id, MetrologyDocumentCreateSchema(
                document_kind=kind,
                file_name=original_name,
                stored_path=stored_path,
                content_type=content_type or "application/octet-stream",
            ))
            created.append({
                "equipment_id": int(row["id"]),
                "code": row["code"],
                "operation_id": operation_id,
                "document_id": document_id,
                "stored_path": stored_path,
            })
        connection.commit()
        return {
            "equipment_count": len(created),
            "document_count": len(created),
            "documents": created,
        }
    except Exception:
        connection.rollback()
        _unlink(written)
        raise
    finally:
        connection.close()


_MANUAL_FIELDS = (
    "control_type",
    "periodicity_months",
    "mode",
    "reference",
    "default_provider",
    "intermediate_check",
    "intermediate_description",
)
_FIELD_LABELS = {
    "periodicity_months": "périodicité",
    "mode": "mode",
    "reference": "référence",
    "default_provider": "prestataire",
    "intermediate_check": "vérification intermédiaire",
    "intermediate_description": "description",
    "frequency_text": "fréquence",
    "control_type": "type de contrôle",
}
_MODES = {"Interne", "Externe", "Mixte"}


def _apparatus_fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(character for character in text if unicodedata.category(character) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def _same_apparatus_family(rule_type, equipment_type) -> bool:
    """Même rapprochement que le sélecteur de référentiel de la fiche."""
    rule_name = _apparatus_fold(rule_type)
    type_name = _apparatus_fold(equipment_type)
    if not rule_name or not type_name:
        return False
    if rule_name == type_name:
        return True
    rule_head = rule_name.split(" ")[0]
    type_head = type_name.split(" ")[0]
    if not rule_head or not type_head or len(rule_head) < 4 or len(type_head) < 4:
        return False
    return rule_head == type_head or rule_head.startswith(type_head) or type_head.startswith(rule_head)


def _text(value):
    text = _blank(value)
    return text or None


def _flag(value) -> int:
    return 1 if value in (True, 1, "1") else 0


def _months(value):
    if value is None or value == "":
        return None
    return int(value)


def _manual_plan_values(plan: dict) -> dict:
    if not isinstance(plan, dict):
        raise EquipmentBulkError("Règle incomplète.", 400)
    control_type = _blank(plan.get("control_type"))
    if not control_type:
        raise EquipmentBulkError("Type de contrôle requis.", 400)
    months = plan.get("periodicity_months")
    if months in (None, ""):
        months = None
    else:
        try:
            months = int(months)
        except (TypeError, ValueError) as exc:
            raise EquipmentBulkError("Périodicité invalide.", 400) from exc
        if months < 1:
            raise EquipmentBulkError("La périodicité doit être d'au moins 1 mois.", 400)
    mode = _text(plan.get("mode"))
    if mode and mode not in _MODES:
        raise EquipmentBulkError("Mode invalide. Valeurs attendues : Interne, Externe, Mixte.", 400)
    checked = _flag(plan.get("intermediate_check"))
    return {
        "control_type": control_type,
        "periodicity_months": months,
        "mode": mode,
        "reference": _text(plan.get("reference")),
        "default_provider": _text(plan.get("default_provider")),
        "intermediate_check": checked,
        "intermediate_description": _text(plan.get("intermediate_description")) if checked else None,
    }


def _reference_plan_values(source) -> dict:
    keys = set(source.keys())

    def opt(name):
        return source[name] if name in keys else None

    frequency_mode = source["frequency_mode"]
    if frequency_mode == "staged_calendar":
        months = opt("initial_periodicity_months") if opt("initial_periodicity_months") is not None else 12
        phase = "initial"
    elif frequency_mode == "calendar":
        months = source["periodicity_months"]
        phase = None
    else:
        months = None
        phase = None
    legacy_reference = source["procedure_reference"] or source["metrology_reference"] or source["test_reference"]
    return {
        "control_type": source["control_type"],
        "periodicity_months": _months(months) if months is not None else None,
        "mode": source["mode"],
        "reference": legacy_reference,
        "intermediate_check": 1 if source["control_type"] == "Vérification intermédiaire" else 0,
        "intermediate_description": None,
        "default_provider": None,
        "reference_rule_id": source["id"],
        "frequency_text": source["frequency_text"],
        "frequency_mode": frequency_mode,
        "interval_value": source["interval_value"],
        "interval_unit": source["interval_unit"],
        "occurrences": source["occurrences"],
        "occurrence_period_unit": source["occurrence_period_unit"],
        "trigger_event": source["trigger_event"],
        "minimum_interval_value": source["minimum_interval_value"],
        "minimum_interval_unit": source["minimum_interval_unit"],
        "test_reference": source["test_reference"],
        "metrology_reference": source["metrology_reference"],
        "procedure_reference": source["procedure_reference"],
        "acceptance_criteria": source["acceptance_criteria"],
        "emt": source["emt"],
        "control_method": source["control_method"],
        "control_equipment_type": source["control_equipment_type"],
        "usage_instructions": source["usage_instructions"],
        "needs_validation": source["needs_validation"] or 0,
        "validation_note": source["validation_note"],
        "check_template_id": opt("check_template_id"),
        "initial_periodicity_months": opt("initial_periodicity_months"),
        "nominal_periodicity_months": opt("nominal_periodicity_months"),
        "transition_mode": opt("transition_mode"),
        "frequency_phase": phase,
    }


def _norm_field(key: str, value):
    if key == "intermediate_check" or key == "needs_validation":
        return _flag(value)
    if key in {
        "periodicity_months",
        "interval_value",
        "occurrences",
        "minimum_interval_value",
        "reference_rule_id",
        "check_template_id",
        "initial_periodicity_months",
        "nominal_periodicity_months",
    }:
        return None if value is None or value == "" else int(value)
    return _text(value)


def _show_field(key: str, value) -> str:
    if value is None or value == "":
        return "—"
    if key == "periodicity_months":
        return f"{value} mois"
    if key == "intermediate_check":
        return "oui" if value else "non"
    return str(value)


def _difference(current, proposed, keys) -> str:
    parts = []
    for key in keys:
        left = _norm_field(key, current[key] if key in current.keys() else None)
        right = _norm_field(key, proposed.get(key))
        if key == "intermediate_description" and left is None and right is None:
            continue
        if left != right:
            label = _FIELD_LABELS.get(key, key.replace("_", " "))
            parts.append(f"{label} {_show_field(key, left)} → {_show_field(key, right)}")
    return " ; ".join(parts[:6]) or "contenu différent"


def _same_values(current, proposed, keys) -> bool:
    for key in keys:
        if key == "intermediate_description":
            left_flag = _flag(current["intermediate_check"] if "intermediate_check" in current.keys() else 0)
            right_flag = _flag(proposed.get("intermediate_check"))
            if left_flag == 0 and right_flag == 0:
                continue
        left = _norm_field(key, current[key] if key in current.keys() else None)
        right = _norm_field(key, proposed.get(key))
        if left != right:
            return False
    return True


def _plan_brief(row, plan_id=None) -> dict:
    item = {"equipment_id": int(row["id"]), "code": row["code"]}
    if plan_id is not None:
        item["plan_id"] = int(plan_id)
    return item


_IDENTITY_EXTRA = ("frequency_text", "frequency_mode", "frequency_phase")


def _choice(action, confirm: bool) -> str | None:
    if action not in (None, "", "update", "add"):
        raise EquipmentBulkError("Choix invalide.", 400)
    if action:
        return action
    return "update" if confirm else None


def _active_plans(connection, equipment_id: int, control_type: str):
    return connection.execute(
        """SELECT * FROM qualite_metrology_plan
           WHERE equipment_id=? AND control_type=? AND active=1
           ORDER BY id
           FOR UPDATE""",
        [equipment_id, control_type],
    ).fetchall()


def _mark_required(connection, equipment_id: int) -> None:
    connection.execute(
        "UPDATE qualite_equipment SET metrology_required=1 WHERE id=?",
        [equipment_id],
    )


def apply_collective_plans(
    equipment_ids,
    *,
    plan=None,
    reference_rule_id=None,
    confirm=False,
    action=None,
    plan_ids=None,
) -> dict:
    """Ajoute ou met à jour des règles, dans une transaction.

    Une règle identique n'est pas réécrite. Une règle du même type aux
    caractéristiques différentes n'est modifiée que si l'utilisateur choisit
    cette règle. Sinon, une nouvelle règle est ajoutée. Les opérations, les
    certificats et les échéances déjà enregistrées ne sont pas touchés.
    """
    ids = _unique_ids(equipment_ids)
    if reference_rule_id is not None and plan is not None:
        raise EquipmentBulkError("Choisir une règle du formulaire ou une règle du référentiel.", 400)
    if reference_rule_id is None and plan is None:
        raise EquipmentBulkError("Règle incomplète.", 400)
    choice = _choice(action, confirm)
    from app.core.database import connect_domain

    connection = connect_domain("core")
    try:
        rows = _load_locked(connection, ids)
        links = []
        if reference_rule_id is not None:
            source = connection.execute(
                "SELECT * FROM qualite_metrology_reference WHERE id=?",
                [int(reference_rule_id)],
            ).fetchone()
            if source is None:
                raise EquipmentBulkError("Règle de référentiel non trouvée.", 404)
            if not source["active"]:
                raise EquipmentBulkError("Cette règle de référentiel est inactive.", 409)
            proposed = _reference_plan_values(source)
            links = connection.execute(
                """SELECT equipment_id, control_equipment_type
                   FROM qualite_metrology_control_link
                   WHERE reference_rule_id=? ORDER BY id""",
                [int(reference_rule_id)],
            ).fetchall()
            compared = tuple(proposed.keys())
            written = compared
        else:
            source = None
            proposed = {
                **_manual_plan_values(plan),
                "frequency_text": None,
                "frequency_mode": None,
                "frequency_phase": None,
            }
            compared = _MANUAL_FIELDS + _IDENTITY_EXTRA
            written = _MANUAL_FIELDS
        if plan_ids:
            return _apply_named_plans(
                connection,
                rows,
                proposed,
                compared,
                written,
                links,
                reference=source is not None,
                plan_ids=plan_ids,
            )
        control_type = proposed["control_type"]
        created = []
        unchanged = []
        changes = []
        alternatives = []
        inapplicable = []
        for row in rows:
            if source is not None and not _same_apparatus_family(source["equipment_type"], row["equipment_type"]):
                inapplicable.append({
                    "equipment_id": int(row["id"]),
                    "code": row["code"],
                    "equipment_type": row["equipment_type"] or "",
                })
                continue
            matches = _active_plans(connection, row["id"], control_type)
            identical = [item for item in matches if _same_values(item, proposed, compared)]
            if identical:
                unchanged.append(_plan_brief(row, identical[0]["id"]))
                continue
            if not matches:
                created.append(_plan_brief(row))
                continue
            if len(matches) == 1:
                current = matches[0]
                changes.append({
                    **_plan_brief(row, current["id"]),
                    "summary": _difference(current, proposed, compared),
                })
                continue
            alternatives.append({
                **_plan_brief(row),
                "plans": [
                    {
                        "plan_id": int(item["id"]),
                        "summary": _difference(item, proposed, compared),
                    }
                    for item in matches
                ],
            })
        if not created and not unchanged and not changes and not alternatives:
            raise EquipmentBulkError(
                "Cette règle du référentiel ne s'applique à aucun matériel sélectionné.",
                409,
            )
        preview = {
            "applied": False,
            "needs_confirmation": True,
            "created": created,
            "unchanged": unchanged,
            "changes": changes,
            "alternatives": alternatives,
            "inapplicable": inapplicable,
        }
        if (changes or alternatives or inapplicable) and choice is None:
            connection.rollback()
            return preview
        if choice == "update" and alternatives:
            codes = ", ".join(item["code"] for item in alternatives[:12])
            extra = f" et {len(alternatives) - 12} autre(s)" if len(alternatives) > 12 else ""
            raise EquipmentBulkError(
                f"Plusieurs règles différentes existent pour {codes}{extra}. "
                "Aucune n'a été choisie et aucune règle n'a été modifiée.",
                409,
            )
        stamp = datetime.now().replace(microsecond=0).isoformat()
        for item in created:
            item["plan_id"] = _insert_plan(
                connection,
                item["equipment_id"],
                proposed,
                links,
                reference=source is not None,
            )
            _mark_required(connection, item["equipment_id"])
        if choice == "add":
            for item in [*changes, *alternatives]:
                created.append({
                    "equipment_id": item["equipment_id"],
                    "code": item["code"],
                    "plan_id": _insert_plan(
                        connection,
                        item["equipment_id"],
                        proposed,
                        links,
                        reference=source is not None,
                    ),
                })
                _mark_required(connection, item["equipment_id"])
            changes = []
        else:
            for item in changes:
                _update_plan(
                    connection,
                    item["plan_id"],
                    proposed,
                    links,
                    reference=source is not None,
                    stamp=stamp,
                )
                _mark_required(connection, item["equipment_id"])
        connection.commit()
        preview["created"] = created
        preview["changes"] = changes
        preview["applied"] = True
        preview["needs_confirmation"] = False
        return preview
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _apply_named_plans(connection, rows, proposed, compared, written, links, *, reference: bool, plan_ids) -> dict:
    """Met à jour uniquement les règles désignées."""
    selected = {int(row["id"]): row for row in rows}
    requested = []
    seen = set()
    for raw in plan_ids:
        try:
            plan_id = int(raw)
        except (TypeError, ValueError) as exc:
            raise EquipmentBulkError("Identifiant de règle invalide.", 400) from exc
        if plan_id in seen:
            continue
        seen.add(plan_id)
        requested.append(plan_id)
    if not requested:
        raise EquipmentBulkError("Aucune règle à modifier.", 400)
    current_rows = []
    for plan_id in sorted(requested):
        current = connection.execute(
            "SELECT * FROM qualite_metrology_plan WHERE id=? FOR UPDATE",
            [plan_id],
        ).fetchone()
        if current is None or int(current["equipment_id"]) not in selected:
            raise EquipmentBulkError("Règle introuvable pour cette sélection.", 404)
        current_rows.append(current)
    signatures = set()
    for current in current_rows:
        signature = (
            int(current["equipment_id"]),
            tuple(
                _norm_field(
                    key,
                    proposed.get(key) if key in written else (current[key] if key in current.keys() else None),
                )
                for key in compared
            ),
        )
        if signature in signatures:
            raise EquipmentBulkError(
                "Cette modification rendrait deux règles identiques. Aucune règle n'a été modifiée.",
                409,
            )
        signatures.add(signature)
        others = connection.execute(
            """SELECT * FROM qualite_metrology_plan
               WHERE equipment_id=? AND control_type=? AND active=1 AND id<>?
               ORDER BY id
               FOR UPDATE""",
            [current["equipment_id"], proposed["control_type"], current["id"]],
        ).fetchall()
        resulting = {
            key: proposed.get(key) if key in written else (current[key] if key in current.keys() else None)
            for key in compared
        }
        if any(_same_values(other, resulting, compared) for other in others):
            raise EquipmentBulkError(
                "Une règle identique existe déjà. Aucune règle n'a été modifiée.",
                409,
            )
    unchanged = []
    changes = []
    for current in current_rows:
        equipment = selected[int(current["equipment_id"])]
        if _same_values(current, proposed, written):
            unchanged.append(_plan_brief(equipment, current["id"]))
            continue
        changes.append({
            **_plan_brief(equipment, current["id"]),
            "summary": _difference(current, proposed, written),
        })
    stamp = datetime.now().replace(microsecond=0).isoformat()
    for item in changes:
        _update_plan(
            connection,
            item["plan_id"],
            proposed,
            links,
            reference=reference,
            stamp=stamp,
        )
        _mark_required(connection, item["equipment_id"])
    connection.commit()
    return {
        "applied": True,
        "needs_confirmation": False,
        "created": [],
        "unchanged": unchanged,
        "changes": changes,
        "alternatives": [],
        "inapplicable": [],
    }


def _insert_plan(connection, equipment_id: int, proposed: dict, links, *, reference: bool) -> int:
    if not reference:
        cursor = connection.execute(
            """INSERT INTO qualite_metrology_plan
               (equipment_id, control_type, periodicity_months, mode, reference,
                intermediate_check, intermediate_description, default_provider, active)
               VALUES (?,?,?,?,?,?,?,?,1)
               RETURNING id""",
            [
                equipment_id,
                proposed["control_type"],
                proposed["periodicity_months"],
                proposed["mode"],
                proposed["reference"],
                proposed["intermediate_check"],
                proposed["intermediate_description"],
                proposed["default_provider"],
            ],
        )
        return int(cursor.fetchone()[0])
    columns = ["equipment_id", *proposed.keys(), "active"]
    values = [equipment_id, *proposed.values(), 1]
    marks = ", ".join("?" for _ in columns)
    cursor = connection.execute(
        f"INSERT INTO qualite_metrology_plan ({', '.join(columns)}) VALUES ({marks}) RETURNING id",
        values,
    )
    plan_id = int(cursor.fetchone()[0])
    for link in links:
        connection.execute(
            """INSERT INTO qualite_metrology_control_link
               (plan_id, equipment_id, control_equipment_type)
               VALUES (?,?,?)""",
            [plan_id, link["equipment_id"], link["control_equipment_type"]],
        )
    return plan_id


def _update_plan(connection, plan_id: int, proposed: dict, links, *, reference: bool, stamp: str) -> None:
    if reference:
        assignments = ", ".join(f"{key}=?" for key in proposed)
        connection.execute(
            f"UPDATE qualite_metrology_plan SET {assignments}, active=1, updated_at=? WHERE id=?",
            [*proposed.values(), stamp, plan_id],
        )
        connection.execute("DELETE FROM qualite_metrology_control_link WHERE plan_id=?", [plan_id])
        for link in links:
            connection.execute(
                """INSERT INTO qualite_metrology_control_link
                   (plan_id, equipment_id, control_equipment_type)
                   VALUES (?,?,?)""",
                [plan_id, link["equipment_id"], link["control_equipment_type"]],
            )
        return
    current = connection.execute(
        "SELECT periodicity_months, frequency_mode FROM qualite_metrology_plan WHERE id=?",
        [plan_id],
    ).fetchone()
    clear_frequency = _months(current["periodicity_months"]) != proposed["periodicity_months"]
    connection.execute(
        """UPDATE qualite_metrology_plan
           SET control_type=?, periodicity_months=?, mode=?, reference=?,
               default_provider=?, intermediate_check=?, intermediate_description=?,
               frequency_text=CASE WHEN ? = 1 THEN NULL ELSE frequency_text END,
               frequency_mode=CASE WHEN ? = 1 AND frequency_mode='staged_calendar' THEN NULL ELSE frequency_mode END,
               frequency_phase=CASE WHEN ? = 1 AND frequency_mode='staged_calendar' THEN NULL ELSE frequency_phase END,
               active=1, updated_at=?
           WHERE id=?""",
        [
            proposed["control_type"],
            proposed["periodicity_months"],
            proposed["mode"],
            proposed["reference"],
            proposed["default_provider"],
            proposed["intermediate_check"],
            proposed["intermediate_description"],
            1 if clear_frequency else 0,
            1 if clear_frequency else 0,
            1 if clear_frequency else 0,
            stamp,
            plan_id,
        ],
    )


def remove_shared_copies(equipment_ids, share_token: str, *, storage_root: Path) -> dict:
    """Retire le certificat commun des seuls matériels indiqués.

    Le jeton ne sert pas à effacer les autres copies. L'opération métrologique,
    son résultat et son échéance restent en place.
    """
    token = _blank(share_token).lower()
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise EquipmentBulkError("Jeton de document invalide.", 400)
    ids = _unique_ids(equipment_ids)
    from app.core.database import connect_domain

    connection = connect_domain("core")
    removed = []
    try:
        selected = {int(row["id"]) for row in _load_locked(connection, ids)}
        for equipment_id in ids:
            documents = connection.execute(
                """SELECT d.id, d.stored_path, d.metrology_id, m.equipment_id
                   FROM qualite_metrology_documents d
                   JOIN qualite_metrology m ON m.id = d.metrology_id
                   WHERE m.equipment_id=?
                   FOR UPDATE""",
                [equipment_id],
            ).fetchall()
            for document in documents:
                if int(document["equipment_id"]) not in selected:
                    continue
                if document_share_token(document["stored_path"]) != token:
                    continue
                removed.append(document)
        if not removed:
            raise EquipmentBulkError("Aucun certificat de cette sélection.", 404)
        for document in removed:
            connection.execute(
                "DELETE FROM qualite_metrology_documents WHERE id=?",
                [document["id"]],
            )
        files = []
        for document in removed:
            still = connection.execute(
                "SELECT 1 FROM qualite_metrology_documents WHERE stored_path=? LIMIT 1",
                [document["stored_path"]],
            ).fetchone()
            if still:
                continue
            files.append(storage_root / str(document["metrology_id"]) / Path(document["stored_path"]).name)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    file_errors = []
    for path in files:
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            file_errors.append(path.name)
    result = {
        "removed": len(removed),
        "equipment_ids": sorted({int(document["equipment_id"]) for document in removed}),
    }
    if file_errors:
        result["file_errors"] = "Le certificat a été retiré des fiches, mais un fichier n'a pas pu être effacé."
    return result
