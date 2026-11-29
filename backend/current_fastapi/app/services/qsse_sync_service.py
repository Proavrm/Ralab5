"""Synchronisation Excel des événements QSSE à partir des identités durables.

Le classeur reste la source des valeurs Excel. Une actualisation ne supprime
ni une identité, ni un document, ni un brouillon REX, ni un exercice statistique.
Une ligne n'est créée que si sa référence documentaire est unique et inconnue,
ou si l'utilisateur confirme explicitement la création. Le numéro de ligne et
une référence répétée ne rattachent jamais une fiche tout seuls. Une empreinte
ou un autre champ discriminant n'associe une fiche qu'après une confirmation,
individuelle ou groupée lorsque la correspondance est réciproque.
Le périmètre fnc_register ne lit et n'écrit que la feuille Registre FNC.
Un texte de traitement ou d'action déjà enregistré n'est jamais effacé parce que
la cellule Excel est vide. S'il a été déplacé ou regroupé dans un autre champ,
la fiche reste en conflit tant que l'utilisateur n'a pas choisi, champ par champ,
la valeur RaLab5, la valeur Excel, ou un texte saisi dans la prévisualisation.
Ce choix ne s'applique qu'à cette fiche. Le classeur Excel n'est jamais modifié.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.core.database import connect_qsse_db
from app.services.qsse_identity_service import (
    QSSE_OVERRIDE_FIELDS,
    legacy_replace_blocked,
    normalize_reference,
)
from app.services.qsse_import_service import QsseImportService, WorkbookSource

_STORE = Path(tempfile.gettempdir()) / "ralab5-qsse-sync"
_FINGERPRINT_FIELDS = (
    "register_code",
    "document_reference",
    "title",
    "description",
    "cause",
    "date_event",
    "agency",
    "site",
    "person",
)
_COMPARE_COLUMNS = (
    "agency",
    "entity",
    "person",
    "site",
    "theme",
    "title",
    "description",
    "cause",
    "treatment",
    "corrective_action",
    "action_label",
    "pilot",
    "status",
    "severity",
    "date_event",
    "date_closed",
    "date_saisie",
    "amount_text",
    "amount_value",
    "document_reference",
)
_EXCEL_COLUMNS = (
    "source_file",
    "source_year",
    "source_mode",
    "sheet_name",
    "sheet_kind",
    "row_index",
    "register_code",
    "record_kind",
    "agency",
    "entity",
    "person",
    "site",
    "theme",
    "title",
    "description",
    "cause",
    "treatment",
    "corrective_action",
    "action_label",
    "pilot",
    "status",
    "severity",
    "date_event",
    "date_closed",
    "date_saisie",
    "amount_text",
    "amount_value",
    "document_reference",
    "metrics_json",
    "raw_json",
    "row_hash",
)


def fact_year(value: Any) -> str:
    raw = str(value or "").strip()
    if len(raw) >= 10 and raw[4] == "-" and raw[:4].isdigit():
        return raw[:4]
    if len(raw) >= 10 and raw[2] == "/" and raw[5] == "/" and raw[6:10].isdigit():
        return raw[6:10]
    return ""


def content_fingerprint(row: dict[str, Any]) -> str:
    parts = [
        normalize_reference(row.get("register_code")).upper(),
        normalize_reference(row.get("document_reference")),
    ]
    for field in _FINGERPRINT_FIELDS[2:]:
        parts.append(normalize_reference(row.get(field)))
    payload = "|".join(parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _text(value: Any) -> str:
    return str(value or "").strip()


FNC_REGISTER_SCOPE = "fnc_register"
WORKBOOK_SCOPE = "workbook"
REGISTER_SCOPE_SHEETS = {
    "casse_register": "casses réseaux",
    "pasd_register": "registre pasd",
    "at_register": "registre at",
    "bp_register": "registre bp",
    "fae_register": "registre fae",
    "suggestion_register": "suggestions - mesures",
    "tests_register": "tests alcool et stup",
}
_SCOPES = {WORKBOOK_SCOPE, FNC_REGISTER_SCOPE, *REGISTER_SCOPE_SHEETS}
_UNCERTAIN_FIELDS = {"title", "description", "date_event"}
_PASD_EVENT_FIELDS = ("title", "description", "person", "site", "agency")
_PASD_DATE_FIELDS = ("date_event", "date_saisie")
_SIGNATURE_FIELDS = (
    "description",
    "cause",
    "treatment",
    "date_event",
    "date_saisie",
    "site",
    "person",
    "agency",
)
_PROOF_FIELDS = (
    "description",
    "cause",
    "treatment",
    "corrective_action",
    "date_event",
    "date_saisie",
    "date_closed",
    "site",
    "person",
    "agency",
    "pilot",
    "status",
    "severity",
    "theme",
    "entity",
)
_DATE_FIELDS = {"date_event", "date_saisie", "date_closed"}
_NARRATIVE_FIELDS = ("treatment", "corrective_action", "action_label")
_NARRATIVE_LABELS = {
    "treatment": "Traitement",
    "corrective_action": "Action corrective",
    "action_label": "Action",
}
_FIELD_CHOICES = {"database", "excel", "manual"}
_SYNC_METADATA_COLUMNS = {
    "source_file",
    "source_year",
    "source_mode",
    "sheet_name",
    "sheet_kind",
    "row_index",
    "register_code",
    "record_kind",
    "row_hash",
    "raw_json",
    "metrics_json",
}


def _sheet_key(name: Any) -> str:
    return " ".join(str(name or "").casefold().split())


def _is_fnc_register_sheet(name: Any) -> bool:
    return _sheet_key(name) == "registre fnc"


def _pasd_event_key(row: dict[str, Any]) -> tuple[str, ...]:
    return tuple(normalize_reference(row.get(field)) for field in _PASD_EVENT_FIELDS)


def _is_pasd_event(row: dict[str, Any]) -> bool:
    return (
        _sheet_key(row.get("sheet_name")) == "registre pasd"
        and str(row.get("register_code") or "").upper() == "PASD"
    )


def _sheet_in_scope(name: Any, scope: str) -> bool:
    if scope == FNC_REGISTER_SCOPE:
        return _is_fnc_register_sheet(name)
    expected = REGISTER_SCOPE_SHEETS.get(scope)
    return expected is not None and _sheet_key(name) == expected


def _calendar_day(value: Any) -> str:
    raw = str(value or "").strip()
    if len(raw) >= 10 and raw[4] == "-" and raw[:4].isdigit() and raw[5:7].isdigit() and raw[8:10].isdigit():
        return raw[:10]
    if len(raw) >= 10 and raw[2] == "/" and raw[5] == "/" and raw[6:10].isdigit():
        return f"{raw[6:10]}-{raw[3:5]}-{raw[:2]}"
    return ""


def _loose(value: Any) -> str:
    day = _calendar_day(value)
    raw = day or str(value or "").strip().casefold()
    raw = unicodedata.normalize("NFKD", raw)
    raw = "".join(character for character in raw if not unicodedata.combining(character))
    raw = "".join(character if character.isalnum() or character.isspace() else " " for character in raw)
    return " ".join(raw.split())


def _title_looks_like_date(value: Any) -> bool:
    raw = str(value or "").strip()
    day = _calendar_day(raw)
    if not day:
        return False
    remainder = raw[10:] if raw.startswith(day) else raw.split("T", 1)[-1]
    return remainder.strip(" T0:-") == ""


def _same_excel(left: Any, right: Any) -> bool:
    if left is None and _text(right) == "":
        return True
    if right is None and _text(left) == "":
        return True
    try:
        if left is not None and right is not None and str(left).strip() and str(right).strip():
            if float(str(left).replace(",", ".")) == float(str(right).replace(",", ".")):
                return True
    except (TypeError, ValueError):
        pass
    return _text(left) == _text(right)


def _business_text(value: Any) -> str:
    raw = str(value or "").replace("\r", " ").replace("\n", " ")
    return " ".join(raw.split()).casefold()


def _same_business(field: str, left: Any, right: Any) -> bool:
    if field in _DATE_FIELDS:
        left_day = _calendar_day(left)
        right_day = _calendar_day(right)
        if left_day and right_day:
            return left_day == right_day
        if _text(left) == "" and _text(right) == "":
            return True
    if field == "amount_value":
        return _same_excel(left, right)
    return _business_text(left) == _business_text(right)


def _narrative_relocation(identity: dict[str, Any], record: dict[str, Any]) -> dict[str, Any] | None:
    """Repère un texte métier déplacé vers un autre champ ou regroupé dans un seul.

    Le texte doit quitter son champ d'origine et se retrouver dans un autre champ
    du même trio : traitement, action corrective, action. Une correction d'accent,
    de ponctuation ou de date n'est pas un déplacement.
    """
    pieces = []
    for field in _NARRATIVE_FIELDS:
        database = _text(identity.get(field))
        excel = _text(record.get(field))
        pieces.append({
            "field": field,
            "database_value": database,
            "excel_value": excel,
            "database_loose": _loose(database),
            "excel_loose": _loose(excel),
            "role": "",
        })
    moves: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for source in pieces:
        needle = source["database_loose"]
        if len(needle) < 12 or needle in source["excel_loose"]:
            continue
        hosts = [
            other
            for other in pieces
            if other["field"] != source["field"] and needle in other["excel_loose"]
        ]
        if hosts:
            moves.append((source, hosts))
    if not moves:
        return None
    involved: dict[str, dict[str, Any]] = {}
    for source, hosts in moves:
        current = involved.setdefault(source["field"], dict(source))
        current["role"] = "source"
        for host in hosts:
            chosen = involved.setdefault(host["field"], dict(host))
            if chosen["role"] != "source":
                chosen["role"] = "receives"
    ordered = []
    for field in _NARRATIVE_FIELDS:
        if field not in involved:
            continue
        entry = dict(involved[field])
        entry.pop("database_loose", None)
        entry.pop("excel_loose", None)
        ordered.append(entry)
    source_labels = [
        _NARRATIVE_LABELS[field]
        for field in _NARRATIVE_FIELDS
        if involved.get(field, {}).get("role") == "source"
    ]
    host_labels = [
        _NARRATIVE_LABELS[field]
        for field in _NARRATIVE_FIELDS
        if involved.get(field, {}).get("role") == "receives"
    ]
    kind = "grouped" if len(source_labels) > 1 else "moved"
    host_text = ", ".join(host_labels) or "un autre champ"
    source_text = ", ".join(source_labels)
    if kind == "grouped":
        summary = f"Le classeur regroupe dans {host_text} le texte enregistré dans {source_text}."
    else:
        summary = f"Le classeur déplace le texte de {source_text} vers {host_text}."
    record_id = identity.get("record_id")
    return {
        "kind": kind,
        "record_id": int(record_id) if record_id else None,
        "summary": summary + " Choisissez, champ par champ, la valeur à conserver.",
        "fields": ordered,
    }


class QsseSyncService:
    def __init__(self) -> None:
        self.reader = QsseImportService()

    def capability(self) -> dict[str, Any]:
        with connect_qsse_db() as conn:
            ready = legacy_replace_blocked(conn)
            name = str(conn.execute("SELECT current_database()").fetchone()[0])
        return {"ready": ready, "database": name}

    def preview(self, path: Path, source_year: int, source_mode: str = "live", scope: str = WORKBOOK_SCOPE) -> dict[str, Any]:
        if scope not in _SCOPES:
            raise ValueError("Périmètre de synchronisation inconnu.")
        parsed = self._parsed(path, source_year, source_mode)
        parsed["scope"] = scope
        with connect_qsse_db() as conn:
            self._require_identity(conn)
            plan = self._classify(conn, parsed)
            conn.execute(
                """
                UPDATE qsse_import_batch
                SET status = 'cancelled'
                WHERE source_file = ? AND source_year = ? AND status = 'preview'
                """,
                (parsed["source_file"], int(source_year)),
            )
            cursor = conn.execute(
                """
                INSERT INTO qsse_import_batch (source_file, source_year, file_hash, status, scope)
                VALUES (?, ?, ?, 'preview', ?)
                """,
                (parsed["source_file"], int(source_year), parsed["file_hash"], scope),
            )
            batch_id = int(cursor.lastrowid)
            self._store_workbook(batch_id, path)
            for item in plan["items"]:
                if not item["requires_confirmation"]:
                    continue
                stored = dict(item)
                stored.pop("record", None)
                review = conn.execute(
                    """
                    INSERT INTO qsse_import_review_item (
                        batch_id, identity_id, sheet_name, source_row_index,
                        reason, resolution, payload_json
                    ) VALUES (?, ?, ?, ?, ?, 'pending', ?)
                    """,
                    (
                        batch_id,
                        None,
                        item["sheet_name"],
                        item["row_index"],
                        item["reason"],
                        json.dumps(stored, ensure_ascii=False, default=str),
                    ),
                )
                item["review_item_id"] = int(review.lastrowid)
            report = self._report(batch_id, "preview", parsed, plan)
        return report

    def decide(self, batch_id: int, decisions: list[dict[str, Any]]) -> dict[str, Any]:
        with connect_qsse_db() as conn:
            self._require_identity(conn)
            batch = self._batch(conn, batch_id)
            if batch["status"] != "preview":
                raise ValueError("Ce lot n'est plus en prévisualisation.")
            for decision in decisions:
                item_id = int(decision["item_id"])
                resolution = str(decision.get("resolution") or "").strip()
                if resolution not in {"linked", "created", "ignored", "postponed"}:
                    raise ValueError("La décision doit lier, créer, ignorer ou reporter la ligne.")
                row = conn.execute(
                    """
                    SELECT id, payload_json
                    FROM qsse_import_review_item
                    WHERE id = ? AND batch_id = ? AND resolution IN ('pending', 'postponed')
                    """,
                    (item_id, batch_id),
                ).fetchone()
                if row is None:
                    raise ValueError("Correspondance introuvable dans ce lot.")
                payload = json.loads(row["payload_json"] or "{}")
                identity_id = decision.get("identity_id")
                choices, manuals = self._validated_field_choices(payload, decision, resolution)
                payload["field_choices"] = choices
                payload["manual_values"] = manuals
                verified_group = str(payload.get("verified_group") or "")
                scoped_register = str(batch["scope"] or "") in {FNC_REGISTER_SCOPE, *REGISTER_SCOPE_SHEETS}
                if resolution == "created" and (
                    verified_group == "discriminating_event"
                    or (verified_group == "unique_content" and scoped_register)
                    or payload.get("content_conflicts")
                ):
                    raise ValueError(
                        "Cette ligne correspond déjà à une fiche. Confirmez l'association ou ignorez-la, sans créer de doublon."
                    )
                if resolution == "linked":
                    allowed = {
                        int(candidate["identity_id"])
                        for candidate in payload.get("candidates") or []
                        if candidate.get("identity_id")
                    }
                    if identity_id is None or int(identity_id) not in allowed:
                        raise ValueError(
                            "Cette identité ne correspond pas à la ligne. La confirmation n'accepte que la fiche vérifiée."
                        )
                    if payload.get("verified_group") and len(allowed) != 1:
                        raise ValueError("La confirmation groupée exige une seule fiche vérifiée.")
                    chosen = self._linkable_identity(conn, identity_id)
                    if chosen is None:
                        raise ValueError("L'identité choisie n'existe pas.")
                    taken = conn.execute(
                        """
                        SELECT count(*)
                        FROM qsse_import_review_item
                        WHERE batch_id = ? AND identity_id = ? AND resolution = 'linked' AND id <> ?
                        """,
                        (batch_id, int(chosen), item_id),
                    ).fetchone()[0]
                    if int(taken or 0):
                        raise ValueError("Cette identité est déjà associée à une autre ligne de ce lot.")
                    payload["chosen_identity_id"] = int(chosen)
                    conn.execute(
                        """
                        UPDATE qsse_import_review_item
                        SET resolution = 'linked', identity_id = ?, payload_json = ?, resolved_at = now()
                        WHERE id = ?
                        """,
                        (int(chosen), json.dumps(payload, ensure_ascii=False, default=str), item_id),
                    )
                else:
                    payload["chosen_identity_id"] = None
                    conn.execute(
                        """
                        UPDATE qsse_import_review_item
                        SET resolution = ?, identity_id = NULL, payload_json = ?, resolved_at = now()
                        WHERE id = ?
                        """,
                        (resolution, json.dumps(payload, ensure_ascii=False, default=str), item_id),
                    )
            pending = self._unresolved_count(conn, batch_id)
        return {"batch_id": batch_id, "pending": pending, "ready_to_apply": pending == 0}

    def apply(self, batch_id: int) -> dict[str, Any]:
        try:
            with connect_qsse_db() as conn:
                report = self._apply(conn, batch_id)
            self._discard_workbook(batch_id)
            return report
        except ValueError:
            raise
        except Exception:
            with connect_qsse_db() as conn:
                conn.execute(
                    """
                    UPDATE qsse_import_batch
                    SET status = 'failed'
                    WHERE id = ? AND status = 'preview'
                    """,
                    (int(batch_id),),
                )
            raise

    def get_batch(self, batch_id: int) -> dict[str, Any]:
        with connect_qsse_db() as conn:
            batch = self._batch(conn, batch_id)
            pending = self._unresolved_count(conn, batch_id)
            items = []
            for row in conn.execute(
                """
                SELECT id, reason, resolution, identity_id, sheet_name, source_row_index, payload_json
                FROM qsse_import_review_item
                WHERE batch_id = ?
                ORDER BY id
                """,
                (int(batch_id),),
            ).fetchall():
                payload = json.loads(row["payload_json"] or "{}")
                payload["review_item_id"] = int(row["id"])
                payload["resolution"] = row["resolution"]
                items.append(payload)
        return {
            "batch_id": int(batch_id),
            "status": batch["status"],
            "source_file": batch["source_file"],
            "source_year": int(batch["source_year"]),
            "pending": int(pending or 0),
            "ready_to_apply": batch["status"] == "preview" and int(pending or 0) == 0,
            "items": items,
        }

    def _apply(self, conn, batch_id: int) -> dict[str, Any]:
        self._require_identity(conn)
        batch = self._batch(conn, batch_id)
        if batch["status"] != "preview":
            raise ValueError("Ce lot ne peut plus être appliqué.")
        unresolved = self._unresolved_rows(conn, batch_id)
        if unresolved:
            raise ValueError(self._block_message(unresolved))
        path = self._workbook_path(batch_id)
        if not path.exists():
            raise ValueError("Le classeur de prévisualisation est introuvable.")
        parsed = self._parsed(path, int(batch["source_year"]), "live", source_name=batch["source_file"])
        parsed["scope"] = str(batch["scope"] or WORKBOOK_SCOPE)
        if parsed["file_hash"] != batch["file_hash"]:
            raise ValueError("Le classeur ne correspond plus à la prévisualisation.")
        plan = self._classify(conn, parsed, batch_id=batch_id)
        if any(item["requires_confirmation"] for item in plan["items"]):
            raise ValueError(self._plan_block_message(plan["items"]))
        self._park_rows(conn, plan, parsed["scope"])
        for item in plan["items"]:
            if item["kind"] == "indicator" and item.get("record_id"):
                self._update_indicator(conn, item)
            elif item["kind"] == "matched" and not (_is_pasd_event(item.get("record") or {}) and not item.get("field_changes")):
                self._update_event(conn, item)
        for item in plan["items"]:
            if item["kind"] == "indicator" and not item.get("record_id"):
                self._insert_indicator(conn, item)
            elif item["kind"] == "new":
                self._insert_event(conn, item, batch_id)
        for item in plan["items"]:
            if item["kind"] == "missing" and parsed["scope"] == WORKBOOK_SCOPE:
                conn.execute(
                    """
                    UPDATE qsse_fnc_identity
                    SET link_status = 'missing_from_workbook', updated_at = now()
                    WHERE id = ?
                    """,
                    (int(item["identity_id"]),),
                )
        conn.execute(
            "UPDATE qsse_import_batch SET status = 'applied', applied_at = now() WHERE id = ?",
            (int(batch_id),),
        )
        report = self._report(batch_id, "applied", parsed, plan)
        report["identities_removed"] = 0
        return report

    def _parsed(self, path: Path, source_year: int, source_mode: str, source_name: str | None = None) -> dict[str, Any]:
        if source_year < 2000 or source_year > 2100:
            raise ValueError("Année de classeur invalide.")
        parsed = self.reader.read_records(
            WorkbookSource(path=Path(path), source_year=int(source_year), source_mode=source_mode),
            source_name=source_name,
        )
        if not parsed["recognized_sheets"]:
            raise ValueError("Aucune feuille QSSE reconnue dans ce classeur.")
        return parsed

    def _classify(self, conn, parsed: dict[str, Any], batch_id: int | None = None) -> dict[str, Any]:
        identities = self._identities(conn)
        resolutions = self._replay_resolutions(conn, parsed)
        resolutions.update(self._batch_resolutions(conn, batch_id))
        overrides = self._overrides(conn)
        attachments = self._attachment_counts(conn)
        by_fingerprint: dict[str, list[dict[str, Any]]] = {}
        by_reference: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for identity in identities:
            by_fingerprint.setdefault(identity["fingerprint"], []).append(identity)
            if identity["reference_norm"]:
                reference_key = (str(identity["register_code"] or "").upper(), identity["reference_norm"])
                by_reference.setdefault(reference_key, []).append(identity)
        excel_reference_counts: dict[tuple[str, str], int] = {}
        scope = str(parsed.get("scope") or WORKBOOK_SCOPE)
        events = [row for row in parsed["records"] if row["record_kind"] == "event"]
        indicators = [row for row in parsed["records"] if row["record_kind"] != "event"]
        if scope != WORKBOOK_SCOPE:
            selected_year = int(parsed["source_year"])

            def in_selected_sheet(row: dict[str, Any]) -> bool:
                if not _sheet_in_scope(row.get("sheet_name"), scope):
                    return False
                if scope == FNC_REGISTER_SCOPE and str(row.get("register_code") or "").upper() not in {"", "FNC"}:
                    return False
                if scope in REGISTER_SCOPE_SHEETS and int(row.get("source_year") or 0) != selected_year:
                    return False
                return True

            events = [row for row in events if in_selected_sheet(row)]
            indicators = []
            by_reference = {
                key: [identity for identity in group if in_selected_sheet(identity)]
                for key, group in by_reference.items()
            }
            by_reference = {key: group for key, group in by_reference.items() if group}
            by_fingerprint = {
                key: [identity for identity in group if in_selected_sheet(identity)]
                for key, group in by_fingerprint.items()
            }
            by_fingerprint = {key: group for key, group in by_fingerprint.items() if group}
        for row in events:
            reference = normalize_reference(row.get("document_reference"))
            if reference:
                key = (str(row["register_code"]).upper(), reference)
                excel_reference_counts[key] = excel_reference_counts.get(key, 0) + 1
        excel_fingerprint_counts = Counter(content_fingerprint(row) for row in events)
        paired = self._verified_repeated_pairs(events, by_reference)
        claimed: set[int] = set()
        items: list[dict[str, Any]] = []
        for row in events:
            fingerprint = content_fingerprint(row)
            reference = normalize_reference(row.get("document_reference"))
            register = str(row["register_code"]).upper()
            decided = resolutions.get((row.get("sheet_name") or "", int(row.get("row_index") or 0)))
            if decided and decided.get("fingerprint") and decided["fingerprint"] != fingerprint:
                decided = None
            if decided and decided["resolution"] == "postponed":
                item = self._base_item(row, fingerprint)
                self._attach_ambiguous(item, decided.get("reason") or "missing_reference", [], claimed)
                item["match"] = "postponed"
                items.append(item)
                continue
            if decided and decided["resolution"] == "ignored":
                item = self._base_item(row, fingerprint)
                item["kind"] = "ignored"
                item["match"] = "ignored"
                item["reason"] = decided.get("reason") or "missing_reference"
                items.append(item)
                continue
            if decided and decided["resolution"] == "created" and not decided.get("identity_id"):
                item = self._base_item(row, fingerprint)
                item["kind"] = "new"
                item["match"] = "confirmed_new"
                items.append(item)
                continue
            if decided and decided.get("identity_id"):
                identity = next(
                    (entry for entry in identities if entry["identity_id"] == int(decided["identity_id"])),
                    None,
                )
                item = self._base_item(row, fingerprint)
                item["field_choices"] = {
                    str(field): str(choice)
                    for field, choice in (decided.get("field_choices") or {}).items()
                    if str(choice) in _FIELD_CHOICES
                }
                item["manual_values"] = {
                    str(field): str(value).strip()
                    for field, value in (decided.get("manual_values") or {}).items()
                    if item["field_choices"].get(str(field)) == "manual" and str(value or "").strip()
                }
                if identity is None or identity["identity_id"] in claimed:
                    self._attach_ambiguous(item, "fingerprint_candidate", [], claimed)
                else:
                    self._attach_match(item, identity, "replayed_file", overrides, attachments)
                    claimed.add(identity["identity_id"])
                items.append(item)
                continue
            exact = [
                identity
                for identity in by_fingerprint.get(fingerprint, [])
                if identity["identity_id"] not in claimed
            ]
            referenced = by_reference.get((register, reference), []) if reference else []
            item = self._base_item(row, fingerprint)
            if reference and len(referenced) == 1 and excel_reference_counts.get((register, reference), 0) == 1 and referenced[0]["identity_id"] not in claimed:
                self._attach_match(item, referenced[0], "unique_reference", overrides, attachments)
                claimed.add(referenced[0]["identity_id"])
            elif reference and (len(referenced) > 1 or excel_reference_counts.get((register, reference), 0) > 1):
                pair = paired.get((row.get("sheet_name") or "", int(row.get("row_index") or 0)))
                if pair is not None and pair[0]["identity_id"] not in claimed:
                    identity, proofs = pair
                    self._attach_match(item, identity, "discriminating_event", overrides, attachments)
                    item["kind"] = "ambiguous"
                    item["reason"] = "ambiguous_reference"
                    item["requires_confirmation"] = True
                    item["verified_group"] = "discriminating_event"
                    item["discriminators"] = [
                        {"field": field, "value": _text(row.get(field))[:180]}
                        for field in proofs
                    ]
                    item["candidates"] = [self._candidate_view(identity)]
                    claimed.add(identity["identity_id"])
                else:
                    shortlist = self._closest_candidates(row, referenced, claimed)
                    self._attach_ambiguous(item, "ambiguous_reference", shortlist, claimed)
                    item["indistinguishable"] = True
            elif exact and len(exact) == 1 and excel_fingerprint_counts[fingerprint] == 1:
                self._attach_ambiguous(item, "fingerprint_candidate", exact, claimed)
                item["verified_group"] = "unique_content"
                self._finalize_narrative(item, exact[0])
                claimed.add(exact[0]["identity_id"])
            elif exact:
                self._attach_ambiguous(item, "fingerprint_candidate", exact, claimed)
            elif reference:
                item["kind"] = "new"
                item["match"] = "new_excel_row"
            else:
                if _is_pasd_event(row):
                    self._match_pasd_by_event(
                        item, identities, claimed, overrides, attachments, excel_fingerprint_counts[fingerprint]
                    )
                    items.append(item)
                    continue
                if scope == FNC_REGISTER_SCOPE:
                    hints = []
                elif scope in REGISTER_SCOPE_SHEETS:
                    hints = self._sheet_position_hints(identities, row, claimed)
                else:
                    hints = self._position_hints(identities, row, parsed, claimed)
                if scope in REGISTER_SCOPE_SHEETS and len(hints) == 1:
                    identity = hints[0]
                    self._attach_match(item, identity, "sheet_position", overrides, attachments)
                    item["kind"] = "ambiguous"
                    item["reason"] = "fingerprint_changed"
                    item["requires_confirmation"] = True
                    item["match"] = "needs_decision"
                    item["candidates"] = [self._candidate_view(identity)]
                    changed_fields = {change["field"] for change in item.get("field_changes") or []}
                    item["uncertain"] = bool(changed_fields & _UNCERTAIN_FIELDS)
                    claimed.add(identity["identity_id"])
                else:
                    reason = "fingerprint_changed" if hints else "missing_reference"
                    self._attach_ambiguous(item, reason, hints, claimed)
                    item["match"] = "needs_decision" if hints else "explicit_new"
            items.append(item)
        source_file = parsed["source_file"]
        source_year = int(parsed["source_year"])
        proposed = {
            int(candidate["identity_id"])
            for item in items
            for candidate in item.get("candidates") or []
        }
        for identity in identities:
            if identity["identity_id"] in claimed or identity["identity_id"] in proposed:
                continue
            if scope == WORKBOOK_SCOPE:
                in_scope = identity["source_file"] == source_file and int(identity["source_year"]) == source_year
            elif scope == FNC_REGISTER_SCOPE:
                in_scope = (
                    _is_fnc_register_sheet(identity.get("sheet_name"))
                    and str(identity.get("register_code") or "").upper() == "FNC"
                    and int(identity.get("source_year") or 0) == source_year
                )
            else:
                in_scope = (
                    _sheet_in_scope(identity.get("sheet_name"), scope)
                    and int(identity.get("source_year") or 0) == source_year
                )
            if in_scope:
                items.append(self._missing_item(identity, attachments))
        existing_indicators = self._indicator_rows(conn, source_file, source_year)
        for row in indicators:
            key = (row["sheet_name"], int(row["row_index"]))
            current = existing_indicators.get(key)
            item = self._base_item(row, "")
            item["kind"] = "indicator"
            item["match"] = "sheet_row"
            if current is not None:
                item["record_id"] = int(current["id"])
                item["changed"] = any(not _same_excel(current[column], row.get(column)) for column in ("title", "agency", "person", "metrics_json"))
            items.append(item)
        return {"items": items}

    def _validated_field_choices(
        self,
        payload: dict[str, Any],
        decision: dict[str, Any],
        resolution: str,
    ) -> tuple[dict[str, str], dict[str, str]]:
        expected: list[str] = []
        for conflict in payload.get("content_conflicts") or []:
            for field in conflict.get("fields") or []:
                name = str(field.get("field") or "")
                if name and name not in expected:
                    expected.append(name)
        raw = decision.get("field_choices") or {}
        manuals_raw = decision.get("manual_values") or {}
        if not isinstance(raw, dict) or not isinstance(manuals_raw, dict):
            raise ValueError("Les choix de champs doivent désigner cette fiche seulement.")
        unknown = [str(name) for name in list(raw) + list(manuals_raw) if str(name) not in expected]
        if unknown:
            raise ValueError("Ce choix cite un champ qui n'est pas en conflit sur cette fiche.")
        if resolution != "linked":
            if raw or manuals_raw:
                raise ValueError("Un champ en conflit ne se tranche que pour la fiche associée.")
            return {}, {}
        if not expected:
            return {}, {}
        choices: dict[str, str] = {}
        manuals: dict[str, str] = {}
        for name in expected:
            choice = str(raw.get(name) or "")
            if choice not in _FIELD_CHOICES:
                raise ValueError("Choisissez la valeur à conserver pour chaque champ en conflit de cette fiche.")
            choices[name] = choice
            if choice != "manual":
                continue
            text = str(manuals_raw.get(name) or "").strip()
            if not text:
                raise ValueError("Saisissez la valeur corrigée pour ce champ.")
            if len(text) > 8000:
                raise ValueError("La valeur corrigée est trop longue pour ce champ.")
            manuals[name] = text
        return choices, manuals

    def _mark_narrative(self, item: dict[str, Any], identity: dict[str, Any]) -> None:
        conflict = _narrative_relocation(identity, item.get("record") or {})
        if not conflict:
            return
        involved = {field["field"] for field in conflict["fields"]}
        item["field_changes"] = [
            change for change in item.get("field_changes") or []
            if change["field"] not in involved
        ]
        item["preserved_fields"] = [
            change for change in item.get("preserved_fields") or []
            if change["field"] not in involved
        ]
        item["content_conflicts"] = [conflict]
        item["requires_field_choice"] = True
        item["changed"] = bool(item.get("conflicts")) or bool(item.get("field_changes"))

    def _apply_field_choices(self, item: dict[str, Any]) -> None:
        fields = [
            field["field"]
            for conflict in item.get("content_conflicts") or []
            for field in conflict.get("fields") or []
        ]
        if not fields:
            return
        choices = item.get("field_choices") or {}
        manuals = item.get("manual_values") or {}
        selected = {}
        for field in fields:
            choice = str(choices.get(field) or "")
            if choice not in _FIELD_CHOICES:
                continue
            if choice == "manual" and not str(manuals.get(field) or "").strip():
                continue
            selected[field] = choice
        if len(selected) != len(fields):
            item["requires_field_choice"] = True
            if item.get("kind") == "matched" and item.get("match") in {"unique_reference", "replayed_file"}:
                item["requires_confirmation"] = True
                item["reason"] = "fingerprint_changed"
                if not item.get("candidates") and item.get("existing"):
                    item["candidates"] = [item["existing"]]
            return
        item["requires_field_choice"] = False
        if item.get("reason") == "fingerprint_changed" and item.get("match") in {"unique_reference", "replayed_file"}:
            item["requires_confirmation"] = False
            item["reason"] = ""
        changes = list(item.get("field_changes") or [])
        preserved = list(item.get("preserved_fields") or [])
        described = {
            field["field"]: field
            for conflict in item["content_conflicts"]
            for field in conflict.get("fields") or []
        }
        for name in fields:
            info = described[name]
            if selected[name] == "database":
                changes = [change for change in changes if change["field"] != name]
                preserved = [change for change in preserved if change["field"] != name]
                preserved.append({
                    "field": name,
                    "current": info.get("database_value") or "",
                    "incoming": info.get("excel_value") or "",
                    "action": "keep_database",
                })
                continue
            preserved = [change for change in preserved if change["field"] != name]
            changes = [change for change in changes if change["field"] != name]
            if selected[name] == "manual":
                text = str(manuals.get(name) or "").strip()
                changes.append({
                    "field": name,
                    "current": info.get("database_value") or "",
                    "incoming": text,
                    "value": text,
                    "action": "manual",
                })
                continue
            if _same_business(name, info.get("database_value"), info.get("excel_value")):
                continue
            changes.append({
                "field": name,
                "current": info.get("database_value") or "",
                "incoming": info.get("excel_value") or "",
            })
        item["field_changes"] = changes
        item["preserved_fields"] = preserved
        item["changed"] = bool(item.get("conflicts")) or bool(changes)

    def _finalize_narrative(self, item: dict[str, Any], identity: dict[str, Any]) -> None:
        self._mark_narrative(item, identity)
        self._apply_field_choices(item)

    def _attach_match(self, item, identity, match, overrides, attachments) -> None:
        item["kind"] = "matched"
        item["match"] = match
        item["identity_id"] = int(identity["identity_id"])
        item["record_id"] = int(identity["record_id"])
        item["stable_key"] = str(identity["stable_key"])
        item["existing"] = self._candidate_view(identity)
        item["documents"] = int(attachments["documents"].get(item["record_id"], 0))
        item["drafts"] = int(attachments["drafts"].get(item["record_id"], 0))
        conflicts = []
        conflict_details = []
        for field in QSSE_OVERRIDE_FIELDS:
            current = overrides.get((item["identity_id"], field))
            if current is None:
                continue
            incoming = _text(item["record"].get("amount_value") if field == "amount_value" else item["record"].get(field))
            if field == "amount_value" and item["record"].get("amount_value") is None:
                incoming = ""
            if not _same_excel(current, incoming):
                conflicts.append(field)
                conflict_details.append({
                    "field": field,
                    "local_value": current,
                    "excel_value": incoming,
                })
        item["conflicts"] = conflicts
        item["conflict_details"] = conflict_details
        changes = []
        preserved = []
        for column in _COMPARE_COLUMNS:
            current = identity.get(column)
            incoming = item["record"].get(column)
            if _text(current) and _text(incoming) == "":
                preserved.append({
                    "field": column,
                    "current": _text(current),
                    "incoming": "",
                    "action": "preserve",
                })
                continue
            if not _same_business(column, current, incoming):
                changes.append({
                    "field": column,
                    "current": _text(current),
                    "incoming": _text(incoming),
                })
        item["field_changes"] = changes
        item["preserved_fields"] = preserved
        item["changed"] = bool(conflicts) or bool(changes)
        self._finalize_narrative(item, identity)
        self._hold_pasd_date_conflict(item)

    def _hold_pasd_date_conflict(self, item: dict[str, Any]) -> None:
        """La date d'un PASD déjà reconnu se tranche fiche par fiche. Elle n'est pas recopiée seule."""
        if not _is_pasd_event(item.get("record") or {}):
            return
        changes = list(item.get("field_changes") or [])
        if not changes or any(change.get("field") not in _PASD_DATE_FIELDS for change in changes):
            return
        item["content_conflicts"] = [{
            "summary": (
                f"PASD-{item.get('record_id')} a une date différente dans le classeur. "
                "Aucune des deux dates n'est appliquée tant que le choix n'est pas fait."
            ),
            "record_id": item.get("record_id"),
            "fields": [
                {
                    "field": change["field"],
                    "database_value": change.get("current") or "",
                    "excel_value": change.get("incoming") or "",
                }
                for change in changes
            ],
        }]
        item["field_changes"] = []
        item["requires_field_choice"] = True
        self._apply_field_choices(item)
        if item.get("requires_field_choice"):
            item["kind"] = "ambiguous"
            item["reason"] = "fingerprint_changed"
            item["match"] = "needs_decision"
            item["requires_confirmation"] = True
            item["date_conflict"] = True
            if not item.get("candidates") and item.get("existing"):
                item["candidates"] = [item["existing"]]
            return
        item["requires_confirmation"] = False
        item["kind"] = "matched"
        item["date_conflict"] = True

    def _match_pasd_by_event(self, item, identities, claimed, overrides, attachments, excel_count: int) -> None:
        """Reconnaît un PASD par son récit, sa personne, son agence et son chantier. Le numéro de ligne n'est pas une preuve."""
        row = item["record"]
        key = _pasd_event_key(row)
        found = [
            identity
            for identity in identities
            if identity["identity_id"] not in claimed
            and int(identity.get("source_year") or 0) == int(row.get("source_year") or 0)
            and _is_pasd_event(identity)
            and _pasd_event_key(identity) == key
        ]
        if len(found) == 1:
            self._attach_match(item, found[0], "business_event", overrides, attachments)
            claimed.add(found[0]["identity_id"])
            if item.get("date_conflict"):
                return
            item["kind"] = "ambiguous"
            item["reason"] = "fingerprint_changed"
            item["match"] = "needs_decision"
            item["requires_confirmation"] = True
            item["candidates"] = [self._candidate_view(found[0])]
            return
        if len(found) > 1 or excel_count > 1:
            self._attach_ambiguous(item, "fingerprint_candidate", found, claimed)
            item["indistinguishable"] = True
            return
        self._attach_ambiguous(item, "missing_reference", [], claimed)
        item["match"] = "explicit_new"

    def _attach_ambiguous(self, item, reason, candidates, claimed) -> None:
        item["kind"] = "ambiguous"
        item["reason"] = reason
        item["requires_confirmation"] = True
        item["candidates"] = [
            self._candidate_view(candidate)
            for candidate in candidates
            if candidate["identity_id"] not in claimed
        ][:80]

    def _base_item(self, row: dict[str, Any], fingerprint: str) -> dict[str, Any]:
        event_date = _text(row.get("date_event"))
        return {
            "kind": "",
            "match": "",
            "reason": "",
            "sheet_name": row.get("sheet_name") or "",
            "row_index": int(row.get("row_index") or 0),
            "register_code": row.get("register_code") or "",
            "title": _text(row.get("title")),
            "document_reference": _text(row.get("document_reference")),
            "date_event": event_date,
            "date_saisie": _text(row.get("date_saisie")),
            "agency": _text(row.get("agency")),
            "site": _text(row.get("site")),
            "cause": _text(row.get("cause")),
            "person": _text(row.get("person")),
            "description": _text(row.get("description"))[:500],
            "excel": {
                "title": _text(row.get("title")),
                "document_reference": _text(row.get("document_reference")),
                "date_event": event_date,
                "date_saisie": _text(row.get("date_saisie")),
                "date_closed": _text(row.get("date_closed")),
                "agency": _text(row.get("agency")),
                "site": _text(row.get("site")),
                "cause": _text(row.get("cause")),
                "treatment": _text(row.get("treatment")),
                "description": _text(row.get("description"))[:500],
                "person": _text(row.get("person")),
                "sheet_name": row.get("sheet_name") or "",
                "row_index": int(row.get("row_index") or 0),
            },
            "existing": None,
            "source_year": int(row.get("source_year") or 0),
            "fact_year": fact_year(event_date),
            "identity_id": None,
            "record_id": None,
            "changed": False,
            "conflicts": [],
            "documents": 0,
            "drafts": 0,
            "requires_confirmation": False,
            "candidates": [],
            "fingerprint": fingerprint,
            "record": row,
        }

    def _missing_item(self, identity, attachments) -> dict[str, Any]:
        record_id = int(identity["record_id"])
        return {
            "kind": "missing",
            "match": "absent_from_workbook",
            "reason": "",
            "sheet_name": identity.get("sheet_name") or "",
            "row_index": int(identity.get("row_index") or 0),
            "register_code": identity.get("register_code") or "",
            "title": identity.get("title") or "",
            "document_reference": identity.get("document_reference") or "",
            "date_event": identity.get("date_event") or "",
            "date_saisie": identity.get("date_saisie") or "",
            "source_year": int(identity.get("source_year") or 0),
            "fact_year": fact_year(identity.get("date_event")),
            "identity_id": int(identity["identity_id"]),
            "record_id": record_id,
            "changed": False,
            "conflicts": [],
            "documents": int(attachments["documents"].get(record_id, 0)),
            "drafts": int(attachments["drafts"].get(record_id, 0)),
            "requires_confirmation": False,
            "candidates": [],
            "fingerprint": identity.get("fingerprint") or "",
            "record": {},
            "needs_review": _title_looks_like_date(identity.get("title")),
            "review_note": (
                "Le titre de cette fiche est une date. Vérifiez ses données. Aucune correction automatique n'est faite."
                if _title_looks_like_date(identity.get("title"))
                else ""
            ),
        }

    def _report(self, batch_id: int, status: str, parsed: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
        items = []
        for item in plan["items"]:
            visible = dict(item)
            visible.pop("record", None)
            items.append(visible)
        def count(kind: str) -> int:
            return sum(1 for item in items if item["kind"] == kind)
        pending = sum(1 for item in items if item["requires_confirmation"])
        return {
            "batch_id": int(batch_id),
            "status": status,
            "source_file": parsed["source_file"],
            "source_year": int(parsed["source_year"]),
            "file_hash": parsed["file_hash"],
            "scope": str(parsed.get("scope") or WORKBOOK_SCOPE),
            "unrecognized_sheets": list(parsed.get("unrecognized_sheets") or []),
            "ready_to_apply": status == "preview" and pending == 0,
            "matched": count("matched"),
            "new": count("new"),
            "unchanged": sum(1 for item in items if item["kind"] == "matched" and not item["changed"]),
            "changed": sum(1 for item in items if item["kind"] == "matched" and item["changed"]),
            "missing": count("missing"),
            "ambiguous": count("ambiguous"),
            "ignored": count("ignored"),
            "conflicts": sum(len(item["conflicts"]) for item in items),
            "block_reasons": [
                (
                    f"{item.get('sheet_name') or ''} ligne {item.get('row_index')} "
                    f"({item.get('title') or 'sans titre'}) : "
                    f"{'décision reportée' if item.get('match') == 'postponed' else (item.get('reason') or 'décision manquante')}"
                )
                for item in items
                if item.get("requires_confirmation")
            ],
            "documents_preserved": sum(int(item["documents"]) for item in items if item["kind"] in {"matched", "missing"}),
            "drafts_preserved": sum(int(item["drafts"]) for item in items if item["kind"] in {"matched", "missing"}),
            "indicators": count("indicator"),
            "identities_created": count("new") if status == "applied" else 0,
            "identities_removed": 0,
            "items": items,
        }

    def _identities(self, conn) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT
                r.id AS record_id, r.identity_id, r.stable_key, r.register_code, r.source_file,
                r.source_year, r.sheet_name, r.row_index, r.document_reference, r.title,
                r.description, r.cause, r.date_event, r.agency, r.site, r.person,
                r.date_saisie, r.date_closed, r.status, r.severity, r.theme, r.treatment,
                r.pilot, r.amount_value, r.amount_text, r.entity, r.corrective_action,
                r.action_label, r.metrics_json, r.raw_json, r.row_hash, r.sheet_kind,
                r.source_mode, i.reference_norm, i.content_fingerprint
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.record_kind = 'event'
            """
        ).fetchall()
        identities = []
        for row in rows:
            payload = {key: row[key] for key in row.keys()}
            payload["fingerprint"] = content_fingerprint(payload)
            identities.append(payload)
        return identities

    def _replay_resolutions(self, conn, parsed: dict[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
        """Rejoue les choix d'un lot déjà appliqué uniquement si les octets du fichier sont les mêmes.

        Le numéro de ligne n'est qu'une coordonnée dans ce fichier inchangé.
        Une empreinte identique, dans un autre fichier ou dans un fichier modifié,
        ne réapplique jamais la décision.
        """
        row = conn.execute(
            """
            SELECT id
            FROM qsse_import_batch
            WHERE source_file = ? AND source_year = ? AND file_hash = ? AND status = 'applied'
              AND scope = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (
                parsed["source_file"],
                int(parsed["source_year"]),
                parsed["file_hash"],
                str(parsed.get("scope") or WORKBOOK_SCOPE),
            ),
        ).fetchone()
        if row is None:
            return {}
        return {
            key: value
            for key, value in self._batch_resolutions(conn, int(row["id"])).items()
            if value.get("identity_id") or value.get("resolution") == "ignored"
        }

    def _batch_resolutions(self, conn, batch_id: int | None) -> dict[tuple[str, int], dict[str, Any]]:
        if not batch_id:
            return {}
        rows = conn.execute(
            """
            SELECT sheet_name, source_row_index, resolution, identity_id, payload_json
            FROM qsse_import_review_item
            WHERE batch_id = ? AND resolution IN ('linked', 'created', 'ignored', 'postponed')
            ORDER BY id
            """,
            (int(batch_id),),
        ).fetchall()
        resolutions = {}
        for row in rows:
            payload = json.loads(row["payload_json"] or "{}")
            resolutions[(row["sheet_name"] or "", int(row["source_row_index"] or 0))] = {
                "resolution": row["resolution"],
                "identity_id": row["identity_id"],
                "fingerprint": str(payload.get("fingerprint") or ""),
                "reason": str(payload.get("reason") or ""),
                "field_choices": {
                    str(field): str(choice)
                    for field, choice in (payload.get("field_choices") or {}).items()
                    if str(choice) in _FIELD_CHOICES
                },
                "manual_values": {
                    str(field): str(value).strip()
                    for field, value in (payload.get("manual_values") or {}).items()
                    if str((payload.get("field_choices") or {}).get(field) or "") == "manual" and str(value or "").strip()
                },
            }
        return resolutions

    def _overrides(self, conn) -> dict[tuple[int, str], str]:
        rows = conn.execute("SELECT identity_id, field_name, value_text FROM qsse_field_override").fetchall()
        return {(int(row["identity_id"]), str(row["field_name"])): _text(row["value_text"]) for row in rows}

    def _attachment_counts(self, conn) -> dict[str, dict[int, int]]:
        documents: dict[int, int] = {}
        drafts: dict[int, int] = {}
        for row in conn.execute("SELECT qsse_record_id, count(*) AS n FROM qsse_documents GROUP BY qsse_record_id").fetchall():
            documents[int(row["qsse_record_id"])] = int(row["n"])
        for row in conn.execute("SELECT qsse_record_id, count(*) AS n FROM qsse_rex_drafts GROUP BY qsse_record_id").fetchall():
            drafts[int(row["qsse_record_id"])] = int(row["n"])
        return {"documents": documents, "drafts": drafts}

    def _indicator_rows(self, conn, source_file: str, source_year: int) -> dict[tuple[str, int], Any]:
        rows = conn.execute(
            """
            SELECT id, sheet_name, row_index, title, agency, person, metrics_json
            FROM qsse_records
            WHERE record_kind <> 'event' AND source_file = ? AND source_year = ?
            """,
            (source_file, int(source_year)),
        ).fetchall()
        return {(row["sheet_name"], int(row["row_index"])): row for row in rows}

    def _park_rows(self, conn, plan: dict[str, Any], scope: str = WORKBOOK_SCOPE) -> None:
        kinds = {"matched", "indicator"}
        if scope == WORKBOOK_SCOPE:
            kinds.add("missing")
        record_ids = [
            int(item["record_id"])
            for item in plan["items"]
            if item.get("record_id") and item["kind"] in kinds and not _is_pasd_event(item.get("record") or item)
        ]
        for record_id in record_ids:
            conn.execute("UPDATE qsse_records SET row_index = ? WHERE id = ?", (-int(record_id), record_id))

    def _update_event(self, conn, item: dict[str, Any]) -> None:
        record = item["record"]
        record_id = int(item["record_id"])
        pasd = _is_pasd_event(record)
        writable = set() if pasd else set(_SYNC_METADATA_COLUMNS)
        chosen_values = {}
        for change in item.get("field_changes") or []:
            writable.add(change["field"])
            if "value" in change:
                chosen_values[change["field"]] = change["value"]
        columns = [column for column in _EXCEL_COLUMNS if column in writable]
        if not columns:
            return
        assignments = ", ".join(f"{column} = ?" for column in columns)
        conn.execute(
            f"UPDATE qsse_records SET {assignments}, updated_at = now() WHERE id = ?",
            (*[chosen_values.get(column, record.get(column)) for column in columns], record_id),
        )
        conn.execute(
            """
            UPDATE qsse_fnc_identity
            SET reference_norm = ?, content_fingerprint = ?, sheet_name = ?,
                last_seen_row_index = ?, link_status = 'linked', updated_at = now()
            WHERE id = ?
            """,
            (
                normalize_reference(record.get("document_reference")),
                item["fingerprint"],
                record.get("sheet_name") or "",
                int(record.get("row_index") or 0),
                int(item["identity_id"]),
            ),
        )
        for field in item.get("conflicts") or []:
            incoming = record.get(field)
            incoming_text = "" if incoming is None else str(incoming)
            conn.execute(
                """
                UPDATE qsse_field_override
                SET pending_excel_value = ?, has_excel_conflict = true, updated_at = now()
                WHERE identity_id = ? AND field_name = ?
                """,
                (incoming_text, int(item["identity_id"]), field),
            )

    def _insert_event(self, conn, item: dict[str, Any], batch_id: int) -> None:
        record = dict(item["record"])
        columns = ", ".join(_EXCEL_COLUMNS)
        markers = ", ".join("?" for _ in _EXCEL_COLUMNS)
        cursor = conn.execute(
            f"INSERT INTO qsse_records ({columns}) VALUES ({markers})",
            [record.get(column) for column in _EXCEL_COLUMNS],
        )
        record_id = int(cursor.lastrowid)
        identity = conn.execute(
            """
            INSERT INTO qsse_fnc_identity (
                register_code, reference_norm, content_fingerprint, sheet_name,
                link_status, last_seen_row_index, current_record_id
            ) VALUES (?, ?, ?, ?, 'linked', ?, ?)
            """,
            (
                record.get("register_code"),
                normalize_reference(record.get("document_reference")),
                item["fingerprint"],
                record.get("sheet_name") or "",
                int(record.get("row_index") or 0),
                record_id,
            ),
        )
        identity_id = int(identity.lastrowid)
        stable = conn.execute(
            "SELECT stable_key FROM qsse_fnc_identity WHERE id = ?",
            (identity_id,),
        ).fetchone()
        conn.execute(
            "UPDATE qsse_records SET identity_id = ?, stable_key = ? WHERE id = ?",
            (identity_id, stable["stable_key"], record_id),
        )
        payload = dict(item)
        payload.pop("record", None)
        payload["identity_id"] = identity_id
        payload["record_id"] = record_id
        conn.execute(
            """
            INSERT INTO qsse_import_review_item (
                batch_id, identity_id, sheet_name, source_row_index,
                reason, resolution, payload_json, resolved_at
            ) VALUES (?, ?, ?, ?, 'missing_reference', 'created', ?, now())
            """,
            (
                int(batch_id),
                identity_id,
                item["sheet_name"],
                item["row_index"],
                json.dumps(payload, ensure_ascii=False, default=str),
            ),
        )
        item["identity_id"] = identity_id
        item["record_id"] = record_id

    def _update_indicator(self, conn, item: dict[str, Any]) -> None:
        record = item["record"]
        assignments = ", ".join(f"{column} = ?" for column in _EXCEL_COLUMNS)
        conn.execute(
            f"UPDATE qsse_records SET {assignments}, updated_at = now() WHERE id = ? AND identity_id IS NULL",
            (*[record.get(column) for column in _EXCEL_COLUMNS], int(item["record_id"])),
        )

    def _insert_indicator(self, conn, item: dict[str, Any]) -> None:
        record = item["record"]
        columns = ", ".join(_EXCEL_COLUMNS)
        markers = ", ".join("?" for _ in _EXCEL_COLUMNS)
        cursor = conn.execute(
            f"INSERT INTO qsse_records ({columns}) VALUES ({markers})",
            [record.get(column) for column in _EXCEL_COLUMNS],
        )
        item["record_id"] = int(cursor.lastrowid)

    def _verified_repeated_pairs(self, events, by_reference) -> dict[tuple[str, int], tuple[dict[str, Any], list[str]]]:
        """Apparie une référence répétée seulement quand un autre champ identifie un seul événement."""
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in events:
            reference = normalize_reference(row.get("document_reference"))
            if reference:
                grouped[(str(row.get("register_code") or "").upper(), reference)].append(row)
        paired: dict[tuple[str, int], tuple[dict[str, Any], list[str]]] = {}
        for key, rows in grouped.items():
            identities = by_reference.get(key, [])
            if len(rows) < 2 and len(identities) < 2:
                continue
            paired.update(self._pair_group(rows, identities))
        return paired

    def _pair_group(self, rows, identities) -> dict[tuple[str, int], tuple[dict[str, Any], list[str]]]:
        excel_counts = {field: Counter() for field in _PROOF_FIELDS}
        excel_values = []
        for row in rows:
            values = {field: _loose(row.get(field)) for field in _PROOF_FIELDS}
            excel_values.append(values)
            for field, value in values.items():
                if value:
                    excel_counts[field][value] += 1
        database_values = []
        for identity in identities:
            database_values.append({field: _loose(identity.get(field)) for field in _PROOF_FIELDS})

        def signature(values: dict[str, str]) -> tuple[str, ...]:
            return tuple(values[field] for field in _SIGNATURE_FIELDS)

        excel_signatures = Counter(signature(values) for values in excel_values)
        database_by_signature: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
        for identity, values in zip(identities, database_values):
            database_by_signature[signature(values)].append(identity)
        chosen = {}
        for row, values in zip(rows, excel_values):
            event_signature = signature(values)
            matches = database_by_signature.get(event_signature, [])
            if excel_signatures[event_signature] != 1 or len(matches) != 1:
                continue
            proofs = [
                field for field in ("description", "cause", "treatment", "date_event", "date_saisie", "date_closed")
                if values[field] and excel_counts[field][values[field]] < len(rows)
            ]
            if not proofs:
                proofs = [field for field in ("description", "cause", "treatment") if values[field]]
            chosen[(row.get("sheet_name") or "", int(row.get("row_index") or 0))] = (matches[0], proofs[:4])
        return chosen

    def _closest_candidates(self, row, identities, claimed, limit: int = 5) -> list[dict[str, Any]]:
        ranked = []
        for identity in identities:
            if identity["identity_id"] in claimed:
                continue
            contradictions = 0
            agreements = 0
            for field in _PROOF_FIELDS:
                left = _loose(row.get(field))
                right = _loose(identity.get(field))
                if not left or not right:
                    continue
                if left == right:
                    agreements += 1
                else:
                    contradictions += 1
            ranked.append((contradictions, -agreements, identity))
        ranked.sort(key=lambda item: (item[0], item[1]))
        if not ranked:
            return []
        best = ranked[0][0]
        return [identity for contradictions, _agreements, identity in ranked if contradictions == best][:limit]

    def _candidate_view(self, candidate: dict[str, Any]) -> dict[str, Any]:
        return {
            "identity_id": int(candidate["identity_id"]),
            "record_id": int(candidate["record_id"]),
            "stable_key": str(candidate.get("stable_key") or ""),
            "title": candidate.get("title") or "",
            "document_reference": candidate.get("document_reference") or "",
            "date_event": _text(candidate.get("date_event")),
            "date_saisie": _text(candidate.get("date_saisie")),
            "agency": candidate.get("agency") or "",
            "site": candidate.get("site") or "",
            "cause": candidate.get("cause") or "",
            "description": _text(candidate.get("description"))[:180],
            "treatment": _text(candidate.get("treatment"))[:180],
            "person": candidate.get("person") or "",
            "sheet_name": candidate.get("sheet_name") or "",
            "row_index": int(candidate.get("row_index") or 0),
        }

    def _sheet_position_hints(self, identities, row, claimed) -> list[dict[str, Any]]:
        """Repère une fiche du même registre et de la même ligne, quel que soit le nom du fichier."""
        sheet = _sheet_key(row.get("sheet_name"))
        index = int(row.get("row_index") or 0)
        year = int(row.get("source_year") or 0)
        if not sheet or not index:
            return []
        return [
            identity
            for identity in identities
            if identity["identity_id"] not in claimed
            and _sheet_key(identity.get("sheet_name")) == sheet
            and int(identity.get("source_year") or 0) == year
            and int(identity.get("row_index") or 0) == index
        ]

    def _position_hints(self, identities, row, parsed, claimed) -> list[dict[str, Any]]:
        sheet = row.get("sheet_name") or ""
        index = int(row.get("row_index") or 0)
        if not sheet or not index:
            return []
        return [
            identity
            for identity in identities
            if identity["identity_id"] not in claimed
            and identity["source_file"] == parsed["source_file"]
            and int(identity["source_year"] or 0) == int(parsed["source_year"])
            and (identity.get("sheet_name") or "") == sheet
            and int(identity.get("row_index") or 0) == index
        ]

    def _linkable_identity(self, conn, identity_id: Any) -> int | None:
        if identity_id is None or str(identity_id).strip() == "":
            return None
        row = conn.execute(
            """
            SELECT i.id
            FROM qsse_fnc_identity i
            JOIN qsse_records r ON r.id = i.current_record_id
            WHERE i.id = ? AND r.record_kind = 'event'
            """,
            (int(identity_id),),
        ).fetchone()
        if row is None:
            return None
        return int(row["id"])

    def _unresolved_count(self, conn, batch_id: int) -> int:
        return len(self._unresolved_rows(conn, batch_id))

    def _unresolved_rows(self, conn, batch_id: int):
        return conn.execute(
            """
            SELECT sheet_name, source_row_index, resolution, payload_json
            FROM qsse_import_review_item
            WHERE batch_id = ? AND resolution IN ('pending', 'postponed')
            ORDER BY id
            """,
            (int(batch_id),),
        ).fetchall()

    def _block_message(self, rows) -> str:
        parts = []
        for row in rows:
            payload = json.loads(row["payload_json"] or "{}")
            title = payload.get("title") or "sans titre"
            if payload.get("content_conflicts") and row["resolution"] != "postponed":
                state = "conflit de colonnes"
            elif row["resolution"] == "postponed":
                state = "décision reportée"
            else:
                state = "décision manquante"
            parts.append(f"{row['sheet_name']} ligne {row['source_row_index']} ({title}) : {state}")
        return self._format_block(parts)

    def _plan_block_message(self, items: list[dict[str, Any]]) -> str:
        parts = []
        for item in items:
            if not item.get("requires_confirmation"):
                continue
            title = item.get("title") or "sans titre"
            if item.get("content_conflicts") and item.get("requires_field_choice") and item.get("match") != "postponed":
                state = "conflit de colonnes"
            elif item.get("match") == "postponed":
                state = "décision reportée"
            else:
                state = item.get("reason") or "décision manquante"
            parts.append(f"{item.get('sheet_name') or ''} ligne {item.get('row_index')} ({title}) : {state}")
        return self._format_block(parts)

    def _format_block(self, parts: list[str]) -> str:
        shown = parts[:8]
        extra = len(parts) - len(shown)
        body = " ; ".join(shown)
        if extra:
            body = f"{body} ; et {extra} autre(s)"
        return f"Application bloquée : des lignes restent à confirmer. {body}."

    def _batch(self, conn, batch_id: int):
        row = conn.execute(
            "SELECT id, source_file, source_year, file_hash, status, scope FROM qsse_import_batch WHERE id = ?",
            (int(batch_id),),
        ).fetchone()
        if row is None:
            raise ValueError("Lot de synchronisation introuvable.")
        return row

    def _require_identity(self, conn) -> None:
        if not legacy_replace_blocked(conn):
            raise ValueError("La synchronisation exige la structure d'identité 0005.")

    def _store_workbook(self, batch_id: int, path: Path) -> None:
        _STORE.mkdir(parents=True, exist_ok=True)
        target = self._workbook_path(batch_id)
        target.write_bytes(Path(path).read_bytes())

    def _workbook_path(self, batch_id: int) -> Path:
        return _STORE / f"{int(batch_id)}.xlsx"

    def _discard_workbook(self, batch_id: int) -> None:
        path = self._workbook_path(batch_id)
        if path.exists():
            path.unlink()
