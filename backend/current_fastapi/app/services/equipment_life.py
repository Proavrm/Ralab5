"""Vie du matériel : prêts, transferts, SAV, maintenance, réparation, fin de vie.

Une seule fiche par équipement. Les retours clôturent le même processus.
Aucune reprise du parc existant.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime
from typing import Any

from app.models.qualite import STATUTS_EQ
from app.services.equipment_effective_lab import effective_labo_code
from app.services.lab_geo_catalog import normalize_labo_code

SITUATION_FIELDS = ("labo_code", "user_labo_code", "current_location", "affectation", "status")
SERVICE_TYPES = ("sav", "maintenance", "reparation")
FOLLOWUPS = ("aucun", "verification", "etalonnage", "controle_interne", "a_determiner")
DOCUMENT_KINDS = (
    "bon_de_pret", "devis", "rapport_sav", "facture", "bon_intervention", "photo", "autre",
)
FOLLOWUP_LABELS = {
    "verification": "vérification",
    "etalonnage": "étalonnage",
    "controle_interne": "contrôle interne",
    "a_determiner": "suite à déterminer",
}
SERVICE_OPEN_LABELS = {
    "sav": "SAV",
    "maintenance": "Maintenance",
    "reparation": "Réparation",
}
SERVICE_CLOSE_LABELS = {
    "sav": "Retour SAV",
    "maintenance": "Maintenance",
    "reparation": "Réparation",
}
FIELD_LABELS = {
    "labo_code": "propriétaire",
    "user_labo_code": "utilisateur",
    "current_location": "localisation",
    "affectation": "affectation",
    "status": "état",
}


class EquipmentLifeError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _blank(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _iso_date(value: Any, label: str) -> str:
    text = _blank(value)[:10]
    if len(text) != 10:
        raise EquipmentLifeError(f"{label} requise (AAAA-MM-JJ).", 400)
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise EquipmentLifeError(f"{label} invalide.", 400) from exc
    return text


def _optional_date(value: Any, label: str) -> str | None:
    if not _blank(value):
        return None
    return _iso_date(value, label)


def _actor(value: Any) -> str:
    text = _blank(value)
    if not text:
        raise EquipmentLifeError("Auteur requis.", 400)
    return text[:200]


def _text(value: Any) -> str | None:
    text = _blank(value)
    return text or None


def _known_lab(code: str) -> str:
    from app.repositories.laboratoires_repository import LaboratoiresRepository

    text = normalize_labo_code(code)
    if not text or LaboratoiresRepository().get_by_code(text) is None:
        raise EquipmentLifeError(f"Laboratoire inconnu du référentiel : {text or 'vide'}.", 400)
    return text


def _stored(field: str, value: str) -> str | None:
    if field == "labo_code":
        return value or ""
    return value or None


def strip_unchanged_situation(row, fields: dict) -> dict:
    """Retire un écho inchangé. Refuse une vraie modification hors Vie du matériel."""
    keys = set(row.keys())
    blocked = []
    for key in SITUATION_FIELDS:
        if key not in fields:
            continue
        incoming = _blank(fields[key])
        stored = _blank(row[key]) if key in keys else ""
        if key == "labo_code":
            incoming = normalize_labo_code(incoming)
            stored = normalize_labo_code(stored)
        if incoming != stored:
            blocked.append(key)
        else:
            fields.pop(key)
    if blocked:
        raise EquipmentLifeError(
            "Le laboratoire propriétaire, l'utilisateur, la localisation, l'affectation et l'état se modifient par la Vie du matériel."
        )
    return fields


def refuse_qualify_situation(fields: dict) -> None:
    if any(key in fields for key in SITUATION_FIELDS):
        raise EquipmentLifeError(
            "La qualification ne peut plus modifier le laboratoire, l'utilisateur, la localisation, l'affectation ou l'état."
        )


def _lock(conn, equipment_id: int):
    row = conn.execute(
        """
        SELECT id, code, label, labo_code, user_labo_code, current_location, affectation, status, lieu,
               serial_number, supplier, purchase_date, precision, division, manufacturer, model_name,
               warranty_end_date, usage_scope
        FROM qualite_equipment
        WHERE id = ?
        FOR UPDATE
        """,
        [int(equipment_id)],
    ).fetchone()
    if row is None:
        raise EquipmentLifeError("Équipement non trouvé.", 404)
    return row


_FORM_COLUMNS = {
    "label", "category", "domain", "serial_number", "supplier", "purchase_date", "lieu",
    "etalonnage_interval", "verification_interval", "presence", "notes",
    "m_tare", "volume_cm3", "division", "precision", "capacite", "sensibilite", "facteur_k",
    "equipment_type", "usage_scope", "metrology_required",
    "manufacturer", "model_name", "warranty_end_date",
}


def _apply_equipment(conn, equipment_id: int, values: dict) -> None:
    if not values:
        return
    payload = {key: _stored(key, _blank(value)) for key, value in values.items()}
    payload["updated_at"] = datetime.now().isoformat(timespec="seconds")
    sets = ", ".join(f"{key}=?" for key in payload)
    conn.execute(
        f"UPDATE qualite_equipment SET {sets} WHERE id=?",
        [*payload.values(), int(equipment_id)],
    )


def _insert_event(conn, columns: dict) -> int:
    names = list(columns)
    marks = ", ".join("?" for _ in names)
    row = conn.execute(
        f"INSERT INTO qualite_equipment_life_event ({', '.join(names)}) VALUES ({marks}) RETURNING id",
        [columns[name] for name in names],
    ).fetchone()
    return int(row["id"])


def _insert_change(conn, event_id: int, phase: str, field: str, before: str, after: str, actor: str) -> None:
    conn.execute(
        """
        INSERT INTO qualite_equipment_life_change
            (event_id, phase, field_name, value_before, value_after, applied_by)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [event_id, phase, field, before or None, after or None, actor],
    )


def _open_loan(conn, equipment_id: int):
    return conn.execute(
        """
        SELECT id FROM qualite_equipment_life_event
        WHERE equipment_id=? AND event_type='pret' AND status='en_cours'
        """,
        [int(equipment_id)],
    ).fetchone()


def _open_service(conn, equipment_id: int):
    return conn.execute(
        """
        SELECT id, event_type FROM qualite_equipment_life_event
        WHERE equipment_id=? AND status='en_cours'
          AND event_type IN ('sav', 'maintenance', 'reparation')
        """,
        [int(equipment_id)],
    ).fetchone()


def _one_of(conn, equipment_id: int, event_type: str):
    return conn.execute(
        "SELECT id FROM qualite_equipment_life_event WHERE equipment_id=? AND event_type=?",
        [int(equipment_id), event_type],
    ).fetchone()


def _event(conn, equipment_id: int, event_id: int):
    row = conn.execute(
        "SELECT * FROM qualite_equipment_life_event WHERE id=? AND equipment_id=?",
        [int(event_id), int(equipment_id)],
    ).fetchone()
    if row is None:
        raise EquipmentLifeError("Événement non trouvé.", 404)
    return row


def _changes(conn, event_id: int, phase: str | None = None) -> list:
    sql = "SELECT * FROM qualite_equipment_life_change WHERE event_id=?"
    params: list = [int(event_id)]
    if phase:
        sql += " AND phase=?"
        params.append(phase)
    sql += " ORDER BY id"
    return conn.execute(sql, params).fetchall()


def _during(changes, field: str, current: str) -> str:
    for change in changes:
        if change["field_name"] == field and change["phase"] == "open":
            return _blank(change["value_after"])
    return current


def _before_open(changes, field: str, current: str) -> str:
    for change in changes:
        if change["field_name"] == field and change["phase"] == "open":
            return _blank(change["value_before"])
    return current


def _assert_status_change(conn, row, new_status: str) -> str:
    if new_status not in STATUTS_EQ:
        raise EquipmentLifeError("État matériel invalide.", 400)
    current = _blank(row["status"])
    if new_status == current:
        raise EquipmentLifeError("L'état est déjà celui-ci.", 400)
    if _one_of(conn, row["id"], "fin_de_vie"):
        raise EquipmentLifeError("La fin de vie est enregistrée. L'état ne peut plus changer.", 409)
    if new_status == "Réformé" and (_open_loan(conn, row["id"]) or _open_service(conn, row["id"])):
        raise EquipmentLifeError("Un prêt ou une intervention est encore ouvert.", 409)
    return current


def _write_status(conn, row, new_status: str, on_date: str, actor: str, reason: str | None) -> int:
    current = _assert_status_change(conn, row, new_status)
    who = _actor(actor)
    day = _iso_date(on_date, "Date")
    event_id = _insert_event(conn, {
        "equipment_id": int(row["id"]),
        "event_type": "changement_etat",
        "status": "cloture",
        "start_date": day,
        "end_date": day,
        "reason": _text(reason),
        "created_by": who,
        "closed_by": who,
        "closed_at": datetime.now().isoformat(),
    })
    _insert_change(conn, event_id, "close", "status", current, new_status, who)
    _apply_equipment(conn, row["id"], {"status": new_status})
    return event_id


def _correct_owner_lab(conn, row, new_lab: str, reason: str, actor: str) -> int:
    chosen = _known_lab(new_lab)
    previous = normalize_labo_code(_blank(row["labo_code"]))
    if chosen == previous:
        return 0
    why = _blank(reason)
    if not why:
        raise EquipmentLifeError(
            "La justification de la correction du laboratoire propriétaire est obligatoire.",
            400,
        )
    who = _actor(actor)
    day = date.today().isoformat()
    event_id = _insert_event(conn, {
        "equipment_id": int(row["id"]),
        "event_type": "correction_laboratoire",
        "status": "cloture",
        "start_date": day,
        "end_date": day,
        "reason": why[:500],
        "created_by": who,
        "closed_by": who,
        "closed_at": datetime.now().isoformat(),
    })
    _insert_change(conn, event_id, "close", "labo_code", previous, chosen, who)
    values = {"labo_code": chosen}
    user = _blank(row["user_labo_code"])
    if not user and previous:
        _insert_change(conn, event_id, "close", "user_labo_code", "", previous, who)
        values["user_labo_code"] = previous
    _apply_equipment(conn, row["id"], values)
    return event_id


def _commissioning_row(conn, equipment_id: int):
    return conn.execute(
        """
        SELECT id, start_date, details
        FROM qualite_equipment_life_event
        WHERE equipment_id=? AND event_type='mise_en_service'
        """,
        [int(equipment_id)],
    ).fetchone()


def _store_commissioning(conn, equipment_id: int, raw_date: str, actor: str) -> bool:
    """Crée ou corrige l'unique mise en service. Une date vide n'enregistre rien."""
    existing = _commissioning_row(conn, equipment_id)
    text = _blank(raw_date)
    if not text:
        if existing:
            raise EquipmentLifeError(
                "La date de mise en service déjà enregistrée ne s'efface pas.",
                400,
            )
        return False
    day = _iso_date(text, "Date de mise en service")
    if existing:
        previous = str(existing["start_date"])[:10]
        if previous == day:
            return False
        note = _blank(existing["details"])
        extra = f"Date précédente : {previous}"
        details = f"{note} | {extra}" if note else extra
        conn.execute(
            "UPDATE qualite_equipment_life_event SET start_date=?, details=? WHERE id=?",
            [day, details, int(existing["id"])],
        )
        return True
    who = _actor(actor)
    _insert_event(conn, {
        "equipment_id": int(equipment_id),
        "event_type": "mise_en_service",
        "status": "cloture",
        "start_date": day,
        "details": None,
        "created_by": who,
        "closed_by": who,
        "closed_at": datetime.now().isoformat(),
    })
    return True


def _real_commissioning_date(events) -> str:
    for event in events:
        if event["event_type"] == "mise_en_service":
            return str(event["start_date"])[:10]
    return ""


class EquipmentLifeService:
    def commissioning(self, equipment_id: int, start_date: str, actor: str, details: str | None = None) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            if _one_of(conn, row["id"], "mise_en_service"):
                raise EquipmentLifeError("Une mise en service existe déjà.")
            event_id = _insert_event(conn, {
                "equipment_id": int(row["id"]),
                "event_type": "mise_en_service",
                "status": "cloture",
                "start_date": _iso_date(start_date, "Date de mise en service"),
                "details": _text(details),
                "created_by": _actor(actor),
                "closed_by": _actor(actor),
                "closed_at": datetime.now().isoformat(),
            })
            return {"event_id": event_id}
        return self._run(run)

    def open_loan(self, equipment_id: int, payload: dict, actor: str) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            if _open_loan(conn, row["id"]):
                raise EquipmentLifeError("Un prêt est déjà en cours.")
            who = _actor(actor)
            start = _iso_date(payload.get("start_date"), "Date de départ")
            user = _known_lab(payload.get("user_labo_code") or "")
            current_user = _blank(row["user_labo_code"])
            current_location = _blank(row["current_location"])
            provided = set(payload.get("provided") or [])
            location = current_location
            if "current_location" in provided:
                location = _blank(payload.get("current_location"))
            if user == current_user and location == current_location:
                raise EquipmentLifeError("Le prêt ne change ni l'utilisateur ni la localisation.", 400)
            event_id = _insert_event(conn, {
                "equipment_id": int(row["id"]),
                "event_type": "pret",
                "status": "en_cours",
                "start_date": start,
                "expected_end_date": _optional_date(payload.get("expected_end_date"), "Date de retour prévue"),
                "intervener": _text(payload.get("intervener")),
                "reference": _text(payload.get("reference")),
                "reason": _text(payload.get("reason")),
                "created_by": who,
            })
            values = {}
            if user != current_user:
                _insert_change(conn, event_id, "open", "user_labo_code", current_user, user, who)
                values["user_labo_code"] = user
            if location != current_location:
                _insert_change(conn, event_id, "open", "current_location", current_location, location, who)
                values["current_location"] = location
            _apply_equipment(conn, row["id"], values)
            return {"event_id": event_id}
        return self._run(run)

    def loan_proposal(self, equipment_id: int, event_id: int) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            event = _event(conn, row["id"], event_id)
            if event["event_type"] != "pret" or event["status"] != "en_cours":
                raise EquipmentLifeError("Ce prêt n'est pas ouvert.", 404)
            changes = _changes(conn, event["id"])
            user = _before_open(changes, "user_labo_code", _blank(row["user_labo_code"]))
            location = _before_open(changes, "current_location", _blank(row["current_location"]))
            if not location:
                location = _blank(row["lieu"])
            return {
                "event_id": int(event["id"]),
                "user_labo_code": user,
                "current_location": location,
            }
        return self._run(run)

    def close_loan(self, equipment_id: int, event_id: int, payload: dict, actor: str) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            event = _event(conn, row["id"], event_id)
            if event["event_type"] != "pret" or event["status"] != "en_cours":
                raise EquipmentLifeError("Ce prêt n'est pas ouvert.")
            who = _actor(actor)
            end = _iso_date(payload.get("end_date"), "Date de retour")
            if end < str(event["start_date"])[:10]:
                raise EquipmentLifeError("La date de retour précède le départ.", 400)
            provided = set(payload.get("provided") or [])
            if "user_labo_code" not in provided or "current_location" not in provided:
                raise EquipmentLifeError("Le retour doit confirmer l'utilisateur et la localisation.", 400)
            raw_user = _blank(payload.get("user_labo_code"))
            user = _known_lab(raw_user) if raw_user else ""
            location = _blank(payload.get("current_location"))
            changes = _changes(conn, event["id"])
            during_user = _during(changes, "user_labo_code", _blank(row["user_labo_code"]))
            during_location = _during(changes, "current_location", _blank(row["current_location"]))
            values = {}
            if user != during_user:
                _insert_change(conn, event["id"], "close", "user_labo_code", during_user, user, who)
                values["user_labo_code"] = user
            if location != during_location:
                _insert_change(conn, event["id"], "close", "current_location", during_location, location, who)
                values["current_location"] = location
            _apply_equipment(conn, row["id"], values)
            conn.execute(
                """
                UPDATE qualite_equipment_life_event
                SET status='cloture', end_date=?, closed_by=?, closed_at=now(),
                    intervener=COALESCE(?, intervener), details=COALESCE(?, details)
                WHERE id=?
                """,
                [end, who, _text(payload.get("intervener")), _text(payload.get("details")), int(event["id"])],
            )
            return {"event_id": int(event["id"])}
        return self._run(run)

    def transfer(self, equipment_id: int, payload: dict, actor: str) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            who = _actor(actor)
            on_date = _iso_date(payload.get("on_date"), "Date du transfert")
            provided = set(payload.get("provided") or [])
            owner = _blank(row["labo_code"])
            user = _blank(row["user_labo_code"])
            location = _blank(row["current_location"])
            affectation = _blank(row["affectation"])
            new_owner = owner
            if "labo_code" in provided and _blank(payload.get("labo_code")):
                new_owner = _known_lab(payload.get("labo_code") or "")
            new_user = user
            decision = _blank(payload.get("user_decision"))
            explicit_user = "user_labo_code" in provided
            if new_owner != owner and not user:
                if explicit_user:
                    raw = _blank(payload.get("user_labo_code"))
                    new_user = _known_lab(raw) if raw else ""
                elif decision == "follow":
                    new_user = ""
                elif decision == "keep":
                    new_user = _known_lab(owner) if owner else ""
                else:
                    raise EquipmentLifeError(
                        "Le propriétaire change et aucun utilisateur distinct n'est enregistré. "
                        "Choisissez de suivre le nouveau propriétaire, de conserver l'ancien laboratoire "
                        "ou d'indiquer un autre utilisateur.",
                        400,
                    )
            elif explicit_user:
                raw = _blank(payload.get("user_labo_code"))
                new_user = _known_lab(raw) if raw else ""
            new_location = _blank(payload.get("current_location")) if "current_location" in provided else location
            new_affectation = _blank(payload.get("affectation")) if "affectation" in provided else affectation
            pairs = [
                ("labo_code", owner, new_owner),
                ("user_labo_code", user, new_user),
                ("current_location", location, new_location),
                ("affectation", affectation, new_affectation),
            ]
            actual = [(name, before, after) for name, before, after in pairs if before != after]
            if not actual:
                raise EquipmentLifeError("Le transfert ne modifie aucune situation.", 400)
            event_id = _insert_event(conn, {
                "equipment_id": int(row["id"]),
                "event_type": "transfert",
                "status": "cloture",
                "start_date": on_date,
                "end_date": on_date,
                "reason": _text(payload.get("reason")),
                "reference": _text(payload.get("reference")),
                "intervener": _text(payload.get("intervener")),
                "created_by": who,
                "closed_by": who,
                "closed_at": datetime.now().isoformat(),
            })
            values = {}
            for name, before, after in actual:
                _insert_change(conn, event_id, "close", name, before, after, who)
                values[name] = after
            _apply_equipment(conn, row["id"], values)
            return {"event_id": event_id}
        return self._run(run)

    def change_state(self, equipment_id: int, on_date: str, status: str, actor: str, reason: str | None = None) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            event_id = _write_status(conn, row, _blank(status), on_date, actor, reason)
            return {"event_id": event_id}
        return self._run(run)

    def save_form(self, equipment_id: int, data, actor: str, authorizations=None):
        """Enregistre la fiche dans une seule transaction.

        L'état, la correction de laboratoire et la mise en service passent par
        la Vie du matériel. Un champ inchangé n'écrit aucun événement.
        """
        fields = data.model_dump(exclude_unset=True)
        reason = fields.pop("owner_lab_reason", None)
        commissioning_sent = "commissioning_date" in fields
        commissioning = fields.pop("commissioning_date", None)

        def run(conn):
            row = _lock(conn, equipment_id)
            if "code" in fields:
                incoming = _blank(fields.pop("code"))
                if incoming != _blank(row["code"]):
                    raise EquipmentLifeError("Le code matériel ne se modifie plus.", 409)
            new_status = None
            if "status" in fields:
                candidate = _blank(fields.pop("status"))
                if candidate != _blank(row["status"]):
                    _assert_status_change(conn, row, candidate)
                    new_status = candidate
            new_lab = None
            if "labo_code" in fields:
                candidate = normalize_labo_code(fields.pop("labo_code"))
                current_lab = normalize_labo_code(_blank(row["labo_code"]))
                if candidate != current_lab:
                    if authorizations is not None:
                        from app.services.post_authorizations import module_http_allowed

                        if not module_http_allowed(authorizations, "qualite", "PUT"):
                            raise EquipmentLifeError(
                                "Cette action n'est pas ouverte pour votre poste.",
                                403,
                            )
                    if not _blank(reason):
                        raise EquipmentLifeError(
                            "La justification de la correction du laboratoire propriétaire est obligatoire.",
                            400,
                        )
                    _known_lab(candidate)
                    new_lab = candidate
            if commissioning_sent and not _blank(commissioning) and _commissioning_row(conn, row["id"]):
                raise EquipmentLifeError(
                    "La date de mise en service déjà enregistrée ne s'efface pas.",
                    400,
                )
            ordinary = {}
            for key, value in fields.items():
                if key not in _FORM_COLUMNS:
                    raise EquipmentLifeError(f"Champ non enregistrable sur la fiche : {key}.", 400)
                ordinary[key] = value
            if "metrology_required" in ordinary:
                ordinary["metrology_required"] = 1 if ordinary["metrology_required"] else 0
            if ordinary:
                ordinary["updated_at"] = datetime.now().isoformat(timespec="seconds")
                sets = ", ".join(f"{key}=?" for key in ordinary)
                conn.execute(
                    f"UPDATE qualite_equipment SET {sets} WHERE id=?",
                    [*ordinary.values(), int(row["id"])],
                )
                from app.repositories.qualite_repository import EquipmentRepository

                EquipmentRepository()._sync_legacy_intervals(
                    conn,
                    int(row["id"]),
                    ordinary.get("etalonnage_interval") if "etalonnage_interval" in ordinary else None,
                    ordinary.get("verification_interval") if "verification_interval" in ordinary else None,
                )
            if new_status is not None:
                _write_status(conn, row, new_status, date.today().isoformat(), actor, None)
            if new_lab is not None:
                _correct_owner_lab(conn, row, new_lab, reason, actor)
            if commissioning_sent:
                _store_commissioning(conn, int(row["id"]), commissioning or "", actor)
            return int(row["id"])

        saved = self._run(run)
        from app.repositories.qualite_repository import EquipmentRepository

        return EquipmentRepository().get(saved)

    def open_service(self, equipment_id: int, payload: dict, actor: str) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            kind = _blank(payload.get("event_type"))
            if kind not in SERVICE_TYPES:
                raise EquipmentLifeError("Type d'intervention inconnu.", 400)
            if _open_service(conn, row["id"]):
                raise EquipmentLifeError("Un SAV, une maintenance ou une réparation est déjà en cours.")
            event_id = _insert_event(conn, {
                "equipment_id": int(row["id"]),
                "event_type": kind,
                "status": "en_cours",
                "start_date": _iso_date(payload.get("start_date"), "Date de départ"),
                "expected_end_date": _optional_date(payload.get("expected_end_date"), "Date de retour prévue"),
                "intervener": _text(payload.get("intervener")),
                "reference": _text(payload.get("reference")),
                "reason": _text(payload.get("reason")),
                "created_by": _actor(actor),
            })
            return {"event_id": event_id, "status": _blank(row["status"])}
        return self._run(run)

    def close_service(self, equipment_id: int, event_id: int, payload: dict, actor: str) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            event = _event(conn, row["id"], event_id)
            if event["event_type"] not in SERVICE_TYPES or event["status"] != "en_cours":
                raise EquipmentLifeError("Cette intervention n'est pas ouverte.")
            who = _actor(actor)
            end = _iso_date(payload.get("end_date"), "Date de retour")
            if end < str(event["start_date"])[:10]:
                raise EquipmentLifeError("La date de retour précède le départ.", 400)
            followup = _blank(payload.get("metrology_followup"))
            if followup not in FOLLOWUPS:
                raise EquipmentLifeError("Suite métrologique inconnue.", 400)
            provided = set(payload.get("provided") or [])
            if "status" in provided and _blank(payload.get("status")):
                new_status = _blank(payload.get("status"))
                if new_status not in STATUTS_EQ:
                    raise EquipmentLifeError("État matériel invalide.", 400)
                current = _blank(row["status"])
                if new_status != current:
                    _insert_change(conn, event["id"], "close", "status", current, new_status, who)
                    _apply_equipment(conn, row["id"], {"status": new_status})
            conn.execute(
                """
                UPDATE qualite_equipment_life_event
                SET status='cloture', end_date=?, metrology_followup=?, closed_by=?, closed_at=now(),
                    intervener=COALESCE(?, intervener), reference=COALESCE(?, reference),
                    details=COALESCE(?, details)
                WHERE id=?
                """,
                [
                    end, followup, who,
                    _text(payload.get("intervener")),
                    _text(payload.get("reference")),
                    _text(payload.get("details")),
                    int(event["id"]),
                ],
            )
            return {"event_id": int(event["id"])}
        return self._run(run)

    def qualify_followup(self, equipment_id: int, event_id: int, followup: str, actor: str) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            event = _event(conn, row["id"], event_id)
            if event["event_type"] not in SERVICE_TYPES or event["status"] != "cloture":
                raise EquipmentLifeError("Seule une intervention clôturée se qualifie.")
            if _blank(event["metrology_followup"]) != "a_determiner":
                raise EquipmentLifeError("La suite métrologique est déjà qualifiée.")
            chosen = _blank(followup)
            if chosen not in FOLLOWUPS or chosen == "a_determiner":
                raise EquipmentLifeError("Suite métrologique inconnue.", 400)
            _actor(actor)
            conn.execute(
                "UPDATE qualite_equipment_life_event SET metrology_followup=? WHERE id=?",
                [chosen, int(event["id"])],
            )
            return {"event_id": int(event["id"]), "metrology_followup": chosen}
        return self._run(run)

    def end_of_life(self, equipment_id: int, on_date: str, actor: str, reason: str | None = None) -> dict:
        def run(conn):
            row = _lock(conn, equipment_id)
            if _one_of(conn, row["id"], "fin_de_vie"):
                raise EquipmentLifeError("La fin de vie est déjà enregistrée.")
            if _open_loan(conn, row["id"]) or _open_service(conn, row["id"]):
                raise EquipmentLifeError("Un prêt ou une intervention est encore ouvert.")
            who = _actor(actor)
            current = _blank(row["status"])
            event_id = _insert_event(conn, {
                "equipment_id": int(row["id"]),
                "event_type": "fin_de_vie",
                "status": "cloture",
                "start_date": _iso_date(on_date, "Date de fin de vie"),
                "end_date": _iso_date(on_date, "Date de fin de vie"),
                "reason": _text(reason),
                "created_by": who,
                "closed_by": who,
                "closed_at": datetime.now().isoformat(),
            })
            if current != "Réformé":
                _insert_change(conn, event_id, "close", "status", current, "Réformé", who)
            _apply_equipment(conn, row["id"], {"status": "Réformé"})
            return {"event_id": event_id, "status": "Réformé"}
        return self._run(run)

    def add_document(self, event_id: int, payload: dict, actor: str) -> dict:
        def run(conn):
            event = conn.execute(
                "SELECT id FROM qualite_equipment_life_event WHERE id=?",
                [int(event_id)],
            ).fetchone()
            if event is None:
                raise EquipmentLifeError("Événement non trouvé.", 404)
            kind = _blank(payload.get("document_kind"))
            if kind not in DOCUMENT_KINDS:
                raise EquipmentLifeError("Type de document inconnu.", 400)
            stored = str(payload.get("stored_path") or "").replace("\\", "/").lstrip("/")
            if not stored.startswith(f"qualite/life/{int(event_id)}/"):
                raise EquipmentLifeError("Chemin de document invalide.", 400)
            row = conn.execute(
                """
                INSERT INTO qualite_equipment_life_document
                    (event_id, document_kind, file_name, stored_path, content_type, created_by)
                VALUES (?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                [
                    int(event_id), kind,
                    _blank(payload.get("file_name")) or "document",
                    stored,
                    _blank(payload.get("content_type")) or "application/octet-stream",
                    _actor(actor),
                ],
            ).fetchone()
            return {"id": int(row["id"])}
        return self._run(run)

    def list_documents(self, event_id: int) -> list[dict]:
        def run(conn):
            rows = conn.execute(
                "SELECT * FROM qualite_equipment_life_document WHERE event_id=? ORDER BY id",
                [int(event_id)],
            ).fetchall()
            return [_public_document(row) for row in rows]
        return self._run(run)

    def get_document(self, document_id: int) -> dict:
        def run(conn):
            row = conn.execute(
                "SELECT * FROM qualite_equipment_life_document WHERE id=?",
                [int(document_id)],
            ).fetchone()
            if row is None:
                raise EquipmentLifeError("Document non trouvé.", 404)
            return _public_document(row)
        return self._run(run)

    def delete_document(self, document_id: int) -> dict:
        def run(conn):
            row = conn.execute(
                "SELECT * FROM qualite_equipment_life_document WHERE id=?",
                [int(document_id)],
            ).fetchone()
            if row is None:
                raise EquipmentLifeError("Document non trouvé.", 404)
            conn.execute("DELETE FROM qualite_equipment_life_document WHERE id=?", [int(document_id)])
            return _public_document(row)
        return self._run(run)

    def life_sheet(self, equipment_id: int) -> dict | None:
        def run(conn):
            row = conn.execute(
                "SELECT * FROM qualite_equipment WHERE id=?",
                [int(equipment_id)],
            ).fetchone()
            if row is None:
                return None
            events = conn.execute(
                "SELECT * FROM qualite_equipment_life_event WHERE equipment_id=? ORDER BY start_date, id",
                [int(equipment_id)],
            ).fetchall()
            event_ids = [int(item["id"]) for item in events]
            changes = []
            if event_ids:
                marks = ", ".join("?" for _ in event_ids)
                changes = conn.execute(
                    f"SELECT * FROM qualite_equipment_life_change WHERE event_id IN ({marks}) ORDER BY id",
                    event_ids,
                ).fetchall()
            operations = conn.execute(
                """
                SELECT id, control_type, status, performed_on, provider, reference
                FROM qualite_metrology
                WHERE equipment_id=?
                ORDER BY performed_on NULLS LAST, id
                """,
                [int(equipment_id)],
            ).fetchall()
            return assemble_life_sheet(conn, row, events, changes, [], operations)
        return self._run(run)

    def _run(self, fn):
        from app.core.database import connect_domain
        from app.services.equipment_life_schema import ensure_equipment_life_schema

        with connect_domain("core") as conn:
            ensure_equipment_life_schema(conn)
            return fn(conn)


def _public_document(row) -> dict:
    created = row["created_at"]
    if created is not None and not isinstance(created, str):
        created = created.isoformat()
    return {
        "id": int(row["id"]),
        "event_id": int(row["event_id"]),
        "document_kind": row["document_kind"],
        "file_name": row["file_name"],
        "stored_path": row["stored_path"],
        "content_type": row["content_type"] or "",
        "created_by": row["created_by"] or "",
        "created_at": created or "",
    }


def followup_satisfied(conn, equipment_id: int, followup: str | None, end_date) -> bool:
    kind = _blank(followup)
    if kind in {"", "aucun"}:
        return True
    if kind == "a_determiner":
        return False
    end = str(end_date or "")[:10]
    if not end:
        return False
    if kind == "verification":
        row = conn.execute(
            """
            SELECT 1
            FROM qualite_metrology m
            WHERE m.equipment_id=?
              AND m.control_type='Vérification'
              AND m.status='Valide'
              AND m.performed_on IS NOT NULL
              AND left(m.performed_on, 10) >= ?
              AND NOT EXISTS (
                    SELECT 1 FROM qualite_metrology_check_session s
                    WHERE s.metrology_operation_id = m.id
                      AND NOT (s.status='validated' AND s.conclusion='conforme')
              )
            LIMIT 1
            """,
            [int(equipment_id), end],
        ).fetchone()
        return row is not None
    if kind == "etalonnage":
        row = conn.execute(
            """
            SELECT 1 FROM qualite_metrology
            WHERE equipment_id=? AND control_type='Étalonnage' AND status='Valide'
              AND performed_on IS NOT NULL AND left(performed_on, 10) >= ?
            LIMIT 1
            """,
            [int(equipment_id), end],
        ).fetchone()
        return row is not None
    if kind == "controle_interne":
        row = conn.execute(
            """
            SELECT 1
            FROM qualite_metrology m
            JOIN qualite_metrology_plan p ON p.id = m.metrology_plan_id
            WHERE m.equipment_id=?
              AND m.control_type='Vérification'
              AND p.mode='Interne'
              AND m.status='Valide'
              AND m.performed_on IS NOT NULL
              AND left(m.performed_on, 10) >= ?
              AND (
                    (
                        p.check_template_id IS NULL
                        AND NOT EXISTS (
                            SELECT 1 FROM qualite_metrology_check_session s
                            WHERE s.metrology_operation_id = m.id
                              AND NOT (s.status='validated' AND s.conclusion='conforme')
                        )
                    )
                    OR (
                        p.check_template_id IS NOT NULL
                        AND EXISTS (
                            SELECT 1 FROM qualite_metrology_check_session s
                            WHERE s.metrology_operation_id = m.id
                              AND s.status='validated' AND s.conclusion='conforme'
                        )
                    )
              )
            LIMIT 1
            """,
            [int(equipment_id), end],
        ).fetchone()
        return row is not None
    return False


def life_blocking_index(conn) -> dict[int, list[str]]:
    table = conn.execute("SELECT to_regclass('qualite_equipment_life_event')").fetchone()
    if not table or not table[0]:
        return {}
    found: dict[int, list[str]] = {}
    opened = conn.execute(
        """
        SELECT equipment_id, event_type
        FROM qualite_equipment_life_event
        WHERE status='en_cours' AND event_type IN ('sav', 'maintenance', 'reparation')
        """
    ).fetchall()
    open_text = {
        "sav": "SAV en cours",
        "maintenance": "maintenance en cours",
        "reparation": "réparation en cours",
    }
    for row in opened:
        found.setdefault(int(row["equipment_id"]), []).append(
            f"Non utilisable - {open_text[row['event_type']]}"
        )
    closed = conn.execute(
        """
        SELECT equipment_id, metrology_followup, end_date
        FROM qualite_equipment_life_event
        WHERE status='cloture'
          AND event_type IN ('sav', 'maintenance', 'reparation')
          AND coalesce(metrology_followup, '') NOT IN ('', 'aucun')
        """
    ).fetchall()
    for row in closed:
        if followup_satisfied(conn, int(row["equipment_id"]), row["metrology_followup"], row["end_date"]):
            continue
        label = FOLLOWUP_LABELS.get(_blank(row["metrology_followup"]), _blank(row["metrology_followup"]))
        found.setdefault(int(row["equipment_id"]), []).append(
            f"Non utilisable - suite métrologique non satisfaite ({label})"
        )
    return found


def apply_life_blocks(summary: dict, reasons: list[str]) -> dict:
    if not reasons:
        return summary
    blocking = list(summary.get("blocking_reasons") or [])
    blocking.extend(reasons)
    summary["blocking_reasons"] = blocking
    summary["verdict"] = "Non utilisable"
    return summary


def _arrow(before: str, after: str) -> str:
    return f"{before or '—'} → {after or '—'}"


def _transfer_text(changes) -> str:
    if len(changes) == 1:
        return _arrow(_blank(changes[0]["value_before"]), _blank(changes[0]["value_after"]))
    parts = []
    for change in changes:
        label = FIELD_LABELS.get(change["field_name"], change["field_name"])
        parts.append(f"{label} {_arrow(_blank(change['value_before']), _blank(change['value_after']))}")
    return " ; ".join(parts)


def _purchase_day(equipment) -> str:
    if "purchase_date" not in equipment.keys():
        return ""
    text = _blank(equipment["purchase_date"])[:10]
    try:
        date.fromisoformat(text)
    except ValueError:
        return ""
    return text


def _shift_months(day: str, months: int) -> str:
    year, month, day_num = (int(part) for part in day.split("-"))
    index = year * 12 + (month - 1) - int(months)
    year, month_index = divmod(index, 12)
    month = month_index + 1
    day_num = min(day_num, monthrange(year, month)[1])
    return date(year, month, day_num).isoformat()


def _calibration_rows(conn, equipment_id: int):
    return conn.execute(
        """
        SELECT m.performed_on, m.source_periodicity_months, p.periodicity_months AS plan_months
        FROM qualite_metrology m
        LEFT JOIN qualite_metrology_plan p ON p.id = m.metrology_plan_id
        WHERE m.equipment_id = ? AND m.control_type = 'Étalonnage'
        ORDER BY m.performed_on NULLS LAST, m.id
        """,
        [int(equipment_id)],
    ).fetchall()


def _dated_calibrations(rows) -> list[tuple[str, object]]:
    dated = []
    for row in rows:
        text = _blank(row["performed_on"])[:10]
        try:
            date.fromisoformat(text)
        except ValueError:
            continue
        dated.append((text, row))
    return dated


def _periodicity_months(conn, equipment_id: int, row) -> int:
    months = row["source_periodicity_months"] or row["plan_months"]
    if not months:
        plan = conn.execute(
            """
            SELECT periodicity_months
            FROM qualite_metrology_plan
            WHERE equipment_id = ? AND control_type = 'Étalonnage' AND active = 1
              AND periodicity_months IS NOT NULL AND periodicity_months > 0
            ORDER BY id
            LIMIT 1
            """,
            [int(equipment_id)],
        ).fetchone()
        months = plan["periodicity_months"] if plan else None
    try:
        months = int(months)
    except (TypeError, ValueError):
        return 0
    return months if months > 0 else 0


def _estimated_commissioning(conn, equipment_id: int) -> str:
    """Début approché : premier étalonnage moins sa périodicité, sans rien enregistrer."""
    dated = _dated_calibrations(_calibration_rows(conn, equipment_id))
    if not dated:
        return ""
    text, row = dated[0]
    months = _periodicity_months(conn, equipment_id, row)
    if not months:
        return ""
    return _shift_months(text, months)


def _party(event, changes, phase: str) -> str:
    if _blank(event["intervener"]):
        return _blank(event["intervener"])
    for change in changes:
        if change["phase"] == phase and change["field_name"] == "user_labo_code":
            return _blank(change["value_after"])
    return _blank(event["created_by"])


def assemble_life_sheet(conn, equipment, events, changes, _documents, operations) -> dict:
    by_event: dict[int, list] = {}
    for change in changes:
        by_event.setdefault(int(change["event_id"]), []).append(change)

    event_by_id = {int(event["id"]): event for event in events}
    points = []
    for change in changes:
        if change["field_name"] != "status":
            continue
        event = event_by_id[int(change["event_id"])]
        when = str(event["start_date"])[:10]
        order = 0
        if change["phase"] == "close":
            when = str(event["end_date"] or event["start_date"])[:10]
            order = 1
        points.append((
            when, int(event["id"]), order,
            _blank(change["value_before"]), _blank(change["value_after"]),
        ))
    points.sort()
    initial_status = points[0][3] if points and points[0][3] else _blank(equipment["status"])

    def status_at(sort_key: tuple) -> str:
        current = initial_status
        for point_when, point_event, point_order, _before, after in points:
            if (point_when, point_event, point_order) <= sort_key and after:
                current = after
        return current

    du = ""
    au = ""
    commissioned = _real_commissioning_date(events)
    for event in events:
        if event["event_type"] == "fin_de_vie":
            au = str(event["start_date"])[:10]
    purchased = _purchase_day(equipment)
    if commissioned:
        du = commissioned
    elif purchased:
        du = purchased
    else:
        du = _estimated_commissioning(conn, int(equipment["id"]))
    if not au and _blank(equipment["status"]) != "Réformé":
        au = date.today().isoformat()

    items = []
    for event in events:
        if event["event_type"] in {"mise_en_service", "fin_de_vie"}:
            continue
        event_changes = by_event.get(int(event["id"]), [])
        document = _blank(event["reference"])
        if event["event_type"] == "pret" or event["event_type"] in SERVICE_TYPES:
            for phase, when, statut in (
                ("open", str(event["start_date"])[:10], "En cours"),
                ("close", str(event["end_date"] or "")[:10], "Clôturé"),
            ):
                if phase == "close" and event["status"] != "cloture":
                    continue
                sort_key = (when or "9999-99-99", int(event["id"]), 0 if phase == "open" else 1)
                items.append({
                    "date": when,
                    "intervention": _history_label(event["event_type"], phase),
                    "etat": status_at(sort_key),
                    "statut": statut,
                    "intervenant": _party(event, event_changes, phase),
                    "document": document,
                    "event_id": int(event["id"]),
                    "_sort": sort_key,
                })
            continue
        when = str(event["start_date"])[:10]
        sort_key = (when, int(event["id"]), 1)
        if event["event_type"] == "correction_laboratoire":
            intervenant = _transfer_text(event_changes)
            reason = _blank(event["reason"])
            if reason:
                intervenant = f"{intervenant} · {reason}" if intervenant else reason
            intervention = "Correction administrative"
        elif event["event_type"] == "transfert":
            intervenant = _transfer_text(event_changes)
            intervention = "Transfert"
        else:
            intervenant = _blank(event["reason"]) or _blank(event["created_by"])
            intervention = "Changement d'état"
        items.append({
            "date": when,
            "intervention": intervention,
            "etat": status_at(sort_key),
            "statut": "Clôturé",
            "intervenant": intervenant,
            "document": document,
            "event_id": int(event["id"]),
            "_sort": sort_key,
        })

    for operation in operations:
        performed = str(operation["performed_on"] or "")[:10]
        sort_key = (performed or "9999-99-99", int(operation["id"]), 2)
        items.append({
            "date": performed,
            "intervention": _blank(operation["control_type"]) or "Contrôle",
            "etat": status_at(sort_key),
            "statut": _blank(operation["status"]),
            "intervenant": _blank(operation["provider"]),
            "document": _blank(operation["reference"]),
            "_sort": sort_key,
        })

    history = sorted(items, key=lambda item: item["_sort"])
    for item in history:
        item.pop("_sort", None)

    latest = None
    dated_ops = [operation for operation in operations if _blank(operation["performed_on"])]
    if dated_ops:
        chosen = max(dated_ops, key=lambda item: (str(item["performed_on"])[:10], int(item["id"])))
        latest = {
            "id": int(chosen["id"]),
            "control_type": chosen["control_type"],
            "status": chosen["status"],
            "performed_on": str(chosen["performed_on"])[:10],
            "provider": chosen["provider"] or "",
            "reference": chosen["reference"] or "",
        }
    future = _future_plans(conn, int(equipment["id"]))
    owner = _blank(equipment["labo_code"])
    user = _blank(equipment["user_labo_code"]) if "user_labo_code" in equipment.keys() else ""
    location = _blank(equipment["current_location"]) if "current_location" in equipment.keys() else ""
    warranty = equipment["warranty_end_date"] if "warranty_end_date" in equipment.keys() else None
    loan_event = next((event for event in events if event["event_type"] == "pret" and event["status"] == "en_cours"), None)
    service_event = next((event for event in events if event["event_type"] in SERVICE_TYPES and event["status"] == "en_cours"), None)
    open_loan = int(loan_event["id"]) if loan_event else None
    open_service = _open_process(service_event)
    return {
        "equipment_id": int(equipment["id"]),
        "du": du,
        "au": au,
        "commissioning_date": commissioned,
        "identification": {
            "code": equipment["code"] or "",
            "label": equipment["label"] or "",
            "serial_number": equipment["serial_number"] or "",
            "manufacturer": _blank(equipment["manufacturer"]) if "manufacturer" in equipment.keys() else "",
            "model_name": _blank(equipment["model_name"]) if "model_name" in equipment.keys() else "",
            "supplier": equipment["supplier"] or "",
            "purchase_date": _blank(equipment["purchase_date"])[:10],
            "precision": equipment["precision"] or "",
            "division": equipment["division"] or "",
            "warranty_end_date": str(warranty)[:10] if warranty else "",
            "usage_scope": _blank(equipment["usage_scope"]) if "usage_scope" in equipment.keys() else "",
        },
        "situation": {
            "labo_code": owner,
            "user_labo_code": user,
            "effective_labo_code": effective_labo_code(owner, user),
            "current_location": location,
            "lieu": _blank(equipment["lieu"]),
            "display_location": location or _blank(equipment["lieu"]),
            "affectation": _blank(equipment["affectation"]) if "affectation" in equipment.keys() else "",
            "status": _blank(equipment["status"]),
            "open_loan_id": open_loan,
            "open_loan": _open_process(loan_event),
            "open_service": open_service,
        },
        "metrology": {"latest": latest, "future": future},
        "history": history,
    }


def _open_process(event) -> dict | None:
    if event is None:
        return None
    expected = event["expected_end_date"]
    return {
        "id": int(event["id"]),
        "event_type": event["event_type"],
        "start_date": str(event["start_date"])[:10],
        "expected_end_date": str(expected)[:10] if expected else "",
        "intervener": _blank(event["intervener"]),
        "reference": _blank(event["reference"]),
        "reason": _blank(event["reason"]),
    }


def _history_label(event_type: str, phase: str) -> str:
    if event_type == "pret":
        return "Prêt" if phase == "open" else "Retour de prêt"
    if phase == "open":
        return SERVICE_OPEN_LABELS[event_type]
    return SERVICE_CLOSE_LABELS[event_type]


def _future_plans(conn, equipment_id: int) -> list[dict]:
    from app.services.metrology_status import list_status

    rows = list_status(
        conn,
        equipment_id=equipment_id,
        include_inactive=True,
        include_not_applicable=True,
    )
    future = []
    for row in rows:
        if row.get("frequency_mode") == "before_use" or not row.get("plan_id"):
            continue
        future.append({
            "plan_id": row.get("plan_id"),
            "control_type": row.get("control_type") or "",
            "valid_until": row.get("last_valid_until"),
            "situation": row.get("metrology_situation") or "",
            "frequency_mode": row.get("frequency_mode") or "",
            "frequency_text": row.get("frequency_text") or "",
            "periodicity_months": row.get("periodicity_months"),
            "mode": row.get("mode") or "",
        })
    return future
