"""REX capitalisés, distincts des brouillons individuels.

Un cas relie des identités permanentes. Il ne copie pas les dates Excel
et ne transforme pas un brouillon généré en analyse validée.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any

from app.services.qsse_identity_service import display_expr, effective_view_ready, event_from_clause

CASE_FIELDS = (
    "title",
    "family",
    "subfamily",
    "nature",
    "problem_description",
    "common_cause",
    "recurrence_notes",
    "technical_consequences",
    "financial_consequences",
    "lessons",
    "preventive_action",
)
CONCLUSION_FIELDS = {
    "problem_description",
    "common_cause",
    "recurrence_notes",
    "technical_consequences",
    "financial_consequences",
    "lessons",
    "preventive_action",
}
STATUSES = ("draft", "review", "validated", "diffused")
LIBRARY_STATUSES = ("validated", "diffused")
FNC_KINDS = ("fnc_event", "fnc_2025_event")
FIELD_LABELS = {
    "title": "sujet",
    "family": "famille",
    "subfamily": "sous-famille",
    "nature": "nature",
    "problem_description": "description",
    "common_cause": "analyse des causes",
    "recurrence_notes": "constat de récurrence",
    "technical_consequences": "conséquences techniques",
    "financial_consequences": "conséquences financières",
    "lessons": "enseignement",
    "preventive_action": "action préventive",
}
PROBLEM_KEYS = (
    "type de nc",
    "type de nc (processus service materiaux environ )",
    "type de nc (organisationnel technique degration )",
    "type de nc (organisationnel technique degradation )",
)
STATISTICAL_YEAR_COLUMNS = ("retained_statistical_year", "statistical_year")


def _text(value: Any, limit: int = 4000) -> str:
    return " ".join(str(value or "").split())[:limit]


def _year_quarter(value: Any) -> str:
    raw = str(value or "").strip()
    year = ""
    month = 0
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        year = raw[:4]
        month = int(raw[5:7]) if raw[5:7].isdigit() else 0
    elif len(raw) >= 10 and raw[2] == "/" and raw[5] == "/":
        year = raw[6:10]
        month = int(raw[3:5]) if raw[3:5].isdigit() else 0
    if len(year) != 4 or not year.isdigit() or not 1 <= month <= 12:
        return "Période non datée"
    return f"{year}-T{(month - 1) // 3 + 1}"


def _known_amount(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _cost_band(amount: float | None) -> str:
    if amount is None or amount <= 0:
        return ""
    if amount < 1000:
        return "Moins de 1 000 €"
    if amount <= 10000:
        return "1 000 à 10 000 €"
    return "Plus de 10 000 €"


def _problem_label(raw: Any) -> str:
    try:
        payload = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    normalized = {" ".join(str(key).lower().split()): value for key, value in payload.items()}
    for key in PROBLEM_KEYS:
        label = _text(normalized.get(key), 160)
        if label:
            return label
    return ""


def _event_table_ready(conn) -> bool:
    row = conn.execute("SELECT to_regclass('qsse.qsse_rex_case_event')").fetchone()
    return bool(row and row[0])


def _statistical_year_column(conn) -> str:
    rows = conn.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'qsse'
          AND table_name = 'qsse_fnc_identity'
          AND column_name IN ('retained_statistical_year', 'statistical_year')
        """
    ).fetchall()
    found = {str(row["column_name"]) for row in rows}
    for name in STATISTICAL_YEAR_COLUMNS:
        if name in found:
            return name
    return ""


def _period_label(date_value: Any, statistical_year: Any = "") -> str:
    dated = _year_quarter(date_value)
    year = _text(statistical_year, 4)
    if len(year) == 4 and year.isdigit():
        fact_year = dated[:4] if len(dated) >= 4 and dated[:4].isdigit() else ""
        if fact_year == year:
            return dated
        return f"{year} · trimestre non déterminé"
    if dated == "Période non datée":
        return ""
    return dated


def cases_ready(conn) -> bool:
    row = conn.execute("SELECT to_regclass('qsse.qsse_rex_case')").fetchone()
    if not row or not row[0]:
        return False
    column = conn.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'qsse'
          AND table_name = 'qsse_rex_case'
          AND column_name = 'lessons'
        """
    ).fetchone()
    identity = conn.execute("SELECT to_regclass('qsse.qsse_fnc_identity')").fetchone()
    return bool(column and identity and identity[0])


def _require_ready(conn) -> None:
    if not cases_ready(conn):
        raise ValueError("Les REX capitalisés ne sont pas disponibles sur cette base.")


def _case_row(conn, case_id: int):
    row = conn.execute("SELECT * FROM qsse_rex_case WHERE id = ?", (int(case_id),)).fetchone()
    if row is None:
        raise LookupError("REX introuvable.")
    return row


def _serialize_case(row, members: list[dict[str, Any]], history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    known = [float(item["amount_value"]) for item in members if item.get("amount_value") is not None]
    return {
        "id": int(row["id"]),
        "stable_key": "" if row["stable_key"] is None else str(row["stable_key"]),
        "title": _text(row["title"], 300),
        "family": _text(row["family"], 160),
        "subfamily": _text(row["subfamily"], 160),
        "nature": _text(row["nature"], 160),
        "status": _text(row["status"], 40) or "draft",
        "problem_description": _text(row["problem_description"]),
        "common_cause": _text(row["common_cause"]),
        "recurrence_notes": _text(row["recurrence_notes"]),
        "technical_consequences": _text(row["technical_consequences"]),
        "financial_consequences": _text(row["financial_consequences"]),
        "lessons": _text(row["lessons"]),
        "preventive_action": _text(row["preventive_action"]),
        "prepared_by": _text(row["prepared_by"], 200),
        "reviewed_at": "" if row["reviewed_at"] is None else str(row["reviewed_at"]),
        "validated_at": "" if row["validated_at"] is None else str(row["validated_at"]),
        "diffused_at": "" if row["diffused_at"] is None else str(row["diffused_at"]),
        "created_at": "" if row["created_at"] is None else str(row["created_at"]),
        "updated_at": "" if row["updated_at"] is None else str(row["updated_at"]),
        "member_count": len(members),
        "observed_cost": round(sum(known), 2),
        "observed_cost_count": len(known),
        "members": members,
        "history": history or [],
        "reused": False,
        "generated_text_is_analysis": False,
        "diffusion_sends_message": False,
    }


def _member_sources(conn, identity_ids: list[int]) -> list[dict[str, Any]]:
    if not identity_ids:
        return []
    ready = effective_view_ready(conn)
    source = event_from_clause(ready)
    marks = ", ".join("?" for _ in identity_ids)
    rows = conn.execute(
        f"""
        SELECT
            r.id,
            r.identity_id,
            r.sheet_name,
            r.sheet_kind,
            {display_expr(ready, "title")} AS title,
            r.description,
            {display_expr(ready, "cause")} AS cause,
            {display_expr(ready, "agency")} AS agency,
            {display_expr(ready, "site")} AS site,
            {display_expr(ready, "theme")} AS theme,
            {display_expr(ready, "date_event")} AS date_event,
            {display_expr(ready, "amount_value")} AS amount_value,
            {display_expr(ready, "document_reference")} AS document_reference,
            r.metrics_json
        FROM {source}
        WHERE r.identity_id IN ({marks})
          AND r.record_kind = 'event'
        ORDER BY r.id
        """,
        identity_ids,
    ).fetchall()
    by_identity = {int(row["identity_id"]): row for row in rows if row["identity_id"] is not None}
    record_ids = [int(row["id"]) for row in by_identity.values()]
    drafts: dict[int, str] = {}
    documents: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if record_ids:
        record_marks = ", ".join("?" for _ in record_ids)
        for draft in conn.execute(
            f"""
            SELECT qsse_record_id, status
            FROM qsse_rex_drafts
            WHERE qsse_record_id IN ({record_marks})
            """,
            record_ids,
        ).fetchall():
            drafts[int(draft["qsse_record_id"])] = _text(draft["status"], 40)
        for document in conn.execute(
            f"""
            SELECT id, qsse_record_id, original_name, stored_name, content_type, file_size
            FROM qsse_documents
            WHERE qsse_record_id IN ({record_marks})
            ORDER BY id
            """,
            record_ids,
        ).fetchall():
            stored_name = _text(document["stored_name"], 240)
            record_id = int(document["qsse_record_id"])
            documents[record_id].append(
                {
                    "id": int(document["id"]),
                    "name": _text(document["original_name"], 240) or stored_name,
                    "content_type": _text(document["content_type"], 120),
                    "file_size": int(document["file_size"] or 0),
                    "stored_name": stored_name,
                    "url": f"/api/storage/qsse/fnc/{record_id}/{stored_name}" if stored_name else "",
                    "is_pdf": stored_name.lower().endswith(".pdf"),
                }
            )
    members = []
    for identity_id in identity_ids:
        row = by_identity.get(int(identity_id))
        if row is None:
            members.append(
                {
                    "identity_id": int(identity_id),
                    "record_id": None,
                    "missing_record": True,
                }
            )
            continue
        record_id = int(row["id"])
        members.append(
            {
                "identity_id": int(identity_id),
                "record_id": record_id,
                "reference": f"FNC-{record_id}",
                "title": _text(row["title"], 180),
                "description": _text(row["description"], 500),
                "cause": _text(row["cause"], 500),
                "agency": _text(row["agency"], 120),
                "site": _text(row["site"], 180),
                "theme": _text(row["theme"], 120),
                "problem": _problem_label(row["metrics_json"]),
                "date_event": _text(row["date_event"], 40),
                "amount_value": _known_amount(row["amount_value"]),
                "document_reference": _text(row["document_reference"], 240),
                "sheet_name": _text(row["sheet_name"], 120),
                "individual_draft_status": drafts.get(record_id, ""),
                "documents": documents.get(record_id, []),
                "missing_record": False,
            }
        )
    return members


def _members_for_case(conn, case_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT identity_id
        FROM qsse_rex_case_member
        WHERE case_id = ?
        ORDER BY created_at, identity_id
        """,
        (int(case_id),),
    ).fetchall()
    return _member_sources(conn, [int(row["identity_id"]) for row in rows])


def _history(conn, case_id: int) -> list[dict[str, Any]]:
    if not _event_table_ready(conn):
        return []
    rows = conn.execute(
        """
        SELECT author_name, event_kind, summary, created_at
        FROM qsse_rex_case_event
        WHERE case_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT 30
        """,
        (int(case_id),),
    ).fetchall()
    return [
        {
            "author": _text(row["author_name"], 200),
            "kind": _text(row["event_kind"], 40),
            "summary": _text(row["summary"], 500),
            "at": "" if row["created_at"] is None else str(row["created_at"]),
        }
        for row in rows
    ]


def _record_event(conn, case_id: int, author: str, kind: str, summary: str) -> None:
    if not _event_table_ready(conn):
        return
    conn.execute(
        """
        INSERT INTO qsse_rex_case_event (case_id, author_name, event_kind, summary)
        VALUES (?, ?, ?, ?)
        """,
        (int(case_id), _text(author, 200), _text(kind, 40), _text(summary, 500)),
    )


def get_case(conn, case_id: int) -> dict[str, Any]:
    _require_ready(conn)
    return _serialize_case(_case_row(conn, case_id), _members_for_case(conn, case_id), _history(conn, case_id))


def list_cases(
    conn,
    *,
    library: bool = False,
    status: str = "",
    family: str = "",
    search: str = "",
) -> dict[str, Any]:
    if not cases_ready(conn):
        return {"ready": False, "items": [], "drafts": []}
    clauses = ["1 = 1"]
    params: list[Any] = []
    if library:
        clauses.append("status IN ('validated', 'diffused')")
    elif status:
        if status not in STATUSES:
            raise ValueError("Statut REX inconnu.")
        clauses.append("status = ?")
        params.append(status)
    if _text(family, 160):
        clauses.append("lower(family) = ?")
        params.append(_text(family, 160).lower())
    if _text(search, 160):
        clauses.append(
            "lower(coalesce(title, '') || ' ' || coalesce(family, '') || ' ' || coalesce(subfamily, '') || ' ' || coalesce(nature, '')) LIKE ?"
        )
        params.append(f"%{_text(search, 160).lower()}%")
    rows = conn.execute(
        f"""
        SELECT c.*,
               (SELECT count(*) FROM qsse_rex_case_member m WHERE m.case_id = c.id) AS member_count
        FROM qsse_rex_case c
        WHERE {' AND '.join(clauses)}
        ORDER BY c.updated_at DESC, c.id DESC
        """,
        params,
    ).fetchall()
    drafts = conn.execute(
        "SELECT status, count(*) AS n FROM qsse_rex_drafts GROUP BY status ORDER BY status"
    ).fetchall()
    families = conn.execute(
        """
        SELECT DISTINCT family, subfamily
        FROM qsse_rex_case
        WHERE btrim(family) <> ''
        ORDER BY family, subfamily
        """
    ).fetchall()
    problem_rows = conn.execute(
        """
        SELECT metrics_json
        FROM qsse_records
        WHERE register_code = 'FNC'
          AND record_kind = 'event'
          AND sheet_kind IN ('fnc_event', 'fnc_2025_event')
        """
    ).fetchall()
    problems = sorted({_problem_label(row["metrics_json"]) for row in problem_rows if _problem_label(row["metrics_json"])})
    return {
        "ready": True,
        "classifications": [
            {"family": _text(row["family"], 160), "subfamily": _text(row["subfamily"], 160)}
            for row in families
        ],
        "problems": problems[:40],
        "items": [
            {
                "id": int(row["id"]),
                "stable_key": "" if row["stable_key"] is None else str(row["stable_key"]),
                "title": _text(row["title"], 300) or "REX sans titre",
                "family": _text(row["family"], 160),
                "subfamily": _text(row["subfamily"], 160),
                "nature": _text(row["nature"], 160),
                "status": _text(row["status"], 40),
                "member_count": int(row["member_count"] or 0),
                "updated_at": "" if row["updated_at"] is None else str(row["updated_at"]),
                "prepared_by": _text(row["prepared_by"], 200),
            }
            for row in rows
        ],
        "drafts": [{"status": _text(row["status"], 40), "count": int(row["n"] or 0)} for row in drafts],
    }


def _fnc_candidates(conn, record_ids: list[int]) -> list[dict[str, Any]]:
    if not record_ids:
        raise ValueError("Sélectionnez au moins une FNC.")
    unique_ids = []
    seen = set()
    for record_id in record_ids:
        number = int(record_id)
        if number in seen:
            continue
        seen.add(number)
        unique_ids.append(number)
    marks = ", ".join("?" for _ in unique_ids)
    rows = conn.execute(
        f"""
        SELECT id, identity_id, register_code, record_kind, sheet_kind
        FROM qsse_records
        WHERE id IN ({marks})
        """,
        unique_ids,
    ).fetchall()
    found = {int(row["id"]): row for row in rows}
    missing = [record_id for record_id in unique_ids if record_id not in found]
    if missing:
        raise ValueError("Une FNC de la sélection est introuvable.")
    chosen = []
    seen_identity = set()
    for record_id in unique_ids:
        row = found[record_id]
        if str(row["record_kind"] or "") != "event" or str(row["register_code"] or "") != "FNC":
            raise ValueError("La sélection ne contient pas seulement des FNC.")
        if str(row["sheet_kind"] or "") not in FNC_KINDS:
            raise ValueError("Les Casses réseaux et les indicateurs ne deviennent pas un REX par cette sélection.")
        if row["identity_id"] is None:
            raise ValueError("Une FNC n'a pas encore d'identité permanente.")
        identity_id = int(row["identity_id"])
        if identity_id in seen_identity:
            continue
        seen_identity.add(identity_id)
        chosen.append({"record_id": record_id, "identity_id": identity_id})
    return chosen


def create_case(
    conn,
    record_ids: list[int],
    *,
    title: str = "",
    family: str = "",
    subfamily: str = "",
    nature: str = "",
    author: str,
) -> dict[str, Any]:
    _require_ready(conn)
    author_name = _text(author, 200)
    if not author_name:
        raise ValueError("L'auteur du REX est obligatoire.")
    chosen = _fnc_candidates(conn, record_ids)
    identity_ids = [item["identity_id"] for item in chosen]
    _lock_same_preparation(conn, title, identity_ids)
    existing_id = _matching_draft(conn, title, identity_ids)
    if existing_id is not None:
        _record_event(
            conn,
            existing_id,
            author_name,
            "reused",
            "Préparation déjà ouverte avec le même sujet et les mêmes FNC.",
        )
        case = get_case(conn, existing_id)
        case["reused"] = True
        return case
    row = conn.execute(
        """
        INSERT INTO qsse_rex_case (
            title, family, subfamily, nature, status, prepared_by
        ) VALUES (?, ?, ?, ?, 'draft', ?)
        RETURNING id
        """,
        (
            _text(title, 300),
            _text(family, 160),
            _text(subfamily, 160),
            _text(nature, 160),
            author_name,
        ),
    ).fetchone()
    case_id = int(row["id"])
    for item in chosen:
        conn.execute(
            """
            INSERT INTO qsse_rex_case_member (case_id, identity_id)
            VALUES (?, ?)
            ON CONFLICT (case_id, identity_id) DO NOTHING
            """,
            (case_id, item["identity_id"]),
        )
    _record_event(conn, case_id, author_name, "created", "Préparation créée.")
    return get_case(conn, case_id)


def _lock_same_preparation(conn, title: str, identity_ids: list[int]) -> None:
    """Serialize deux créations du même brouillon jusqu'à la fin de la transaction."""
    title_key = _text(title, 300).lower()
    if not title_key:
        return
    member_key = ",".join(str(item) for item in sorted(identity_ids))
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(?, 0))",
        (f"{title_key}\n{member_key}",),
    )


def _matching_draft(conn, title: str, identity_ids: list[int]) -> int | None:
    title_key = _text(title, 300).lower()
    if not title_key:
        return None
    rows = conn.execute(
        """
        SELECT id
        FROM qsse_rex_case
        WHERE status = 'draft' AND lower(btrim(title)) = ?
        ORDER BY id
        """,
        (title_key,),
    ).fetchall()
    wanted = set(identity_ids)
    for row in rows:
        members = conn.execute(
            "SELECT identity_id FROM qsse_rex_case_member WHERE case_id = ?",
            (int(row["id"]),),
        ).fetchall()
        found = {int(item["identity_id"]) for item in members}
        if found == wanted:
            return int(row["id"])
    return None


def add_members(conn, case_id: int, record_ids: list[int], *, author: str) -> dict[str, Any]:
    _require_ready(conn)
    if not _text(author, 200):
        raise ValueError("L'auteur du REX est obligatoire.")
    case = _case_row(conn, case_id)
    if str(case["status"]) == "diffused":
        raise ValueError("Retirez la diffusion avant d'ajouter une FNC.")
    chosen = _fnc_candidates(conn, record_ids)
    added = 0
    for item in chosen:
        inserted = conn.execute(
            """
            INSERT INTO qsse_rex_case_member (case_id, identity_id)
            VALUES (?, ?)
            ON CONFLICT (case_id, identity_id) DO NOTHING
            """,
            (int(case_id), item["identity_id"]),
        )
        added += int(inserted.rowcount or 0)
    if added:
        _touch(conn, case_id, author, reopen=_text(case["status"]) in LIBRARY_STATUSES)
        _record_event(conn, case_id, author, "member_added", f"{added} FNC associée(s).")
        if _text(case["status"]) in LIBRARY_STATUSES:
            _record_event(conn, case_id, author, "reopened", "Retour en revue après ajout d'une FNC.")
    return get_case(conn, case_id)


def remove_member(conn, case_id: int, identity_id: int, *, author: str) -> dict[str, Any]:
    _require_ready(conn)
    if not _text(author, 200):
        raise ValueError("L'auteur du REX est obligatoire.")
    case = _case_row(conn, case_id)
    deleted = conn.execute(
        "DELETE FROM qsse_rex_case_member WHERE case_id = ? AND identity_id = ?",
        (int(case_id), int(identity_id)),
    )
    if deleted.rowcount == 0:
        raise LookupError("Cette FNC n'est pas associée à ce REX.")
    _touch(conn, case_id, author, reopen=_text(case["status"]) in LIBRARY_STATUSES)
    _record_event(conn, case_id, author, "member_removed", "FNC retirée.")
    if _text(case["status"]) in LIBRARY_STATUSES:
        _record_event(conn, case_id, author, "reopened", "Retour en revue après retrait d'une FNC.")
    return get_case(conn, case_id)


def delete_case(conn, case_id: int, *, author: str) -> dict[str, Any]:
    """Supprime la préparation. Les FNC sources restent dans le registre."""
    _require_ready(conn)
    if not _text(author, 200):
        raise ValueError("L'auteur du REX est obligatoire.")
    case = _case_row(conn, case_id)
    title = _text(case["title"], 300) or "REX sans titre"
    conn.execute("DELETE FROM qsse_rex_case_event WHERE case_id = ?", (int(case_id),))
    conn.execute("DELETE FROM qsse_rex_case_member WHERE case_id = ?", (int(case_id),))
    deleted = conn.execute("DELETE FROM qsse_rex_case WHERE id = ?", (int(case_id),))
    if not deleted.rowcount:
        raise LookupError("REX introuvable.")
    return {"deleted": True, "id": int(case_id), "title": title}


def _touch(conn, case_id: int, author: str, *, reopen: bool) -> None:
    if reopen:
        conn.execute(
            """
            UPDATE qsse_rex_case
            SET status = 'review',
                validated_at = NULL,
                diffused_at = NULL,
                prepared_by = ?,
                updated_at = now()
            WHERE id = ?
            """,
            (_text(author, 200), int(case_id)),
        )
        return
    conn.execute(
        "UPDATE qsse_rex_case SET prepared_by = ?, updated_at = now() WHERE id = ?",
        (_text(author, 200), int(case_id)),
    )


def update_case(conn, case_id: int, fields: dict[str, Any], *, author: str) -> dict[str, Any]:
    _require_ready(conn)
    author_name = _text(author, 200)
    if not author_name:
        raise ValueError("L'auteur du REX est obligatoire.")
    case = _case_row(conn, case_id)
    assignments = []
    params: list[Any] = []
    changed = []
    reopening = False
    for name in CASE_FIELDS:
        if name not in fields or fields[name] is None:
            continue
        value = _text(fields[name], 300 if name in {"title", "family", "subfamily", "nature"} else 4000)
        if value == _text(case[name], 4000):
            continue
        assignments.append(f"{name} = ?")
        params.append(value)
        changed.append(FIELD_LABELS[name])
        if name in CONCLUSION_FIELDS and _text(case["status"]) in LIBRARY_STATUSES:
            reopening = True
    if not assignments:
        return get_case(conn, case_id)
    if reopening:
        assignments.extend(["status = 'review'", "validated_at = NULL", "diffused_at = NULL"])
    assignments.append("prepared_by = ?")
    params.append(author_name)
    assignments.append("updated_at = now()")
    params.append(int(case_id))
    conn.execute(
        f"UPDATE qsse_rex_case SET {', '.join(assignments)} WHERE id = ?",
        params,
    )
    _record_event(conn, case_id, author_name, "updated", "Modification : " + ", ".join(changed) + ".")
    if reopening:
        _record_event(conn, case_id, author_name, "reopened", "Retour en revue après modification d'une conclusion.")
    return get_case(conn, case_id)


def change_status(conn, case_id: int, action: str, *, author: str) -> dict[str, Any]:
    _require_ready(conn)
    author_name = _text(author, 200)
    if not author_name:
        raise ValueError("L'auteur du REX est obligatoire.")
    case = _case_row(conn, case_id)
    current = _text(case["status"])
    action_name = _text(action, 40).lower()
    if action_name == "review":
        if current != "draft":
            raise ValueError("Seule une fiche en préparation peut être mise en revue.")
        conn.execute(
            """
            UPDATE qsse_rex_case
            SET status = 'review', reviewed_at = now(), prepared_by = ?, updated_at = now()
            WHERE id = ?
            """,
            (author_name, int(case_id)),
        )
        _record_event(conn, case_id, author_name, "review", "Mise en revue.")
    elif action_name == "validate":
        if current != "review":
            raise ValueError("La validation suit la revue.")
        if not _text(case["lessons"]) or not _text(case["title"]):
            raise ValueError("Le sujet et l'enseignement sont nécessaires avant validation.")
        conn.execute(
            """
            UPDATE qsse_rex_case
            SET status = 'validated', validated_at = now(), prepared_by = ?, updated_at = now()
            WHERE id = ?
            """,
            (author_name, int(case_id)),
        )
        _record_event(conn, case_id, author_name, "validated", "Validation.")
    elif action_name == "diffuse":
        if current != "validated":
            raise ValueError("Seule une fiche validée peut être diffusée.")
        conn.execute(
            """
            UPDATE qsse_rex_case
            SET status = 'diffused', diffused_at = now(), prepared_by = ?, updated_at = now()
            WHERE id = ?
            """,
            (author_name, int(case_id)),
        )
        _record_event(
            conn,
            case_id,
            author_name,
            "diffused",
            "Diffusion enregistrée comme changement d'état. Aucun document ni message n'est envoyé.",
        )
    else:
        raise ValueError("Action REX inconnue.")
    return get_case(conn, case_id)


def _search_needles(query: str) -> list[str]:
    """Texte saisi, plus la date équivalente si le texte est une date."""
    needle = _text(query, 160).lower()
    if not needle:
        return []
    needles = [needle]
    french = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", needle)
    if french:
        needles.append(f"{french.group(3)}-{french.group(2)}-{french.group(1)}")
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", needle)
    if iso:
        needles.append(f"{iso.group(3)}/{iso.group(2)}/{iso.group(1)}")
    short = re.fullmatch(r"(\d{2})/(\d{2})", needle)
    if short:
        needles.append(f"-{short.group(2)}-{short.group(1)}")
    return needles


def _source_search_blob(ready: bool) -> str:
    parts = [
        display_expr(ready, "title"),
        "r.description",
        display_expr(ready, "cause"),
        display_expr(ready, "agency"),
        display_expr(ready, "site"),
        display_expr(ready, "document_reference"),
        display_expr(ready, "person"),
        display_expr(ready, "pilot"),
        display_expr(ready, "date_event"),
        display_expr(ready, "date_saisie"),
        display_expr(ready, "date_closed"),
        "('fnc-' || r.id::text)",
    ]
    return " || ' ' || ".join(f"coalesce({part}, '')" for part in parts)


def search_sources(conn, query: str = "", limit: int = 30, offset: int = 0, ids_only: bool = False) -> dict[str, Any]:
    if not cases_ready(conn):
        return {"ready": False, "items": [], "record_ids": [], "total": 0, "offset": 0, "limit": 0}
    ready = effective_view_ready(conn)
    source = event_from_clause(ready)
    clauses = [
        "r.register_code = 'FNC'",
        "r.record_kind = 'event'",
        "r.sheet_kind IN ('fnc_event', 'fnc_2025_event')",
        "r.identity_id IS NOT NULL",
    ]
    params: list[Any] = []
    needles = _search_needles(query)
    if needles:
        blob = _source_search_blob(ready)
        clauses.append("(" + " OR ".join(["lower(" + blob + ") LIKE ?"] * len(needles)) + ")")
        params.extend(f"%{needle}%" for needle in needles)
    where = " AND ".join(clauses)
    total = int(conn.execute(
        f"SELECT COUNT(*) AS n FROM {source} WHERE {where}",
        params,
    ).fetchone()["n"])
    page = max(1, min(int(limit), 50))
    start = max(0, int(offset))
    if ids_only:
        id_rows = conn.execute(
            f"SELECT r.id FROM {source} WHERE {where} ORDER BY r.id DESC",
            params,
        ).fetchall()
        record_ids = [int(row["id"]) for row in id_rows]
        return {
            "ready": True,
            "total": len(record_ids),
            "offset": 0,
            "limit": len(record_ids),
            "items": [],
            "record_ids": record_ids,
        }
    rows = conn.execute(
        f"""
        SELECT
            r.id,
            r.identity_id,
            {display_expr(ready, 'title')} AS title,
            {display_expr(ready, 'agency')} AS agency,
            {display_expr(ready, 'site')} AS site,
            {display_expr(ready, 'cause')} AS cause,
            {display_expr(ready, 'person')} AS person,
            {display_expr(ready, 'pilot')} AS pilot,
            {display_expr(ready, 'date_event')} AS date_event,
            {display_expr(ready, 'document_reference')} AS document_reference
        FROM {source}
        WHERE {where}
        ORDER BY r.id DESC
        LIMIT ?
        OFFSET ?
        """,
        [*params, page, start],
    ).fetchall()
    return {
        "ready": True,
        "total": total,
        "offset": start,
        "limit": page,
        "items": [
            {
                "record_id": int(row["id"]),
                "identity_id": int(row["identity_id"]),
                "reference": f"FNC-{int(row['id'])}",
                "title": _text(row["title"], 180),
                "agency": _text(row["agency"], 120),
                "site": _text(row["site"], 180),
                "cause": _text(row["cause"], 240),
                "person": _text(row["person"], 120),
                "pilot": _text(row["pilot"], 120),
                "date_event": _text(row["date_event"], 40),
                "document_reference": _text(row["document_reference"], 240),
            }
            for row in rows
        ],
    }


def _distinct(values: list[str], limit: int | None = 8) -> list[str]:
    seen: list[str] = []
    for value in values:
        text = _text(value, 180)
        if text and text not in seen:
            seen.append(text)
        if limit is not None and len(seen) >= limit:
            break
    return seen


def _shown(values: list[str], limit: int = 8) -> tuple[list[str], int]:
    unique = _distinct(values, limit=None)
    return unique[:limit], max(0, len(unique) - limit)


def _proposal(dimension: str, label: str, rows: list[dict[str, Any]], *, family: str = "", subfamily: str = "") -> dict[str, Any]:
    known = [float(row["amount_value"]) for row in rows if row.get("amount_value") is not None]
    families, families_omitted = _shown([row.get("classified_family", "") for row in rows])
    subfamilies, subfamilies_omitted = _shown([row.get("classified_subfamily", "") for row in rows])
    problems, problems_omitted = _shown([row.get("problem", "") for row in rows])
    causes, causes_omitted = _shown([row.get("cause", "") for row in rows])
    agencies, agencies_omitted = _shown([row.get("agency", "") for row in rows])
    sites, sites_omitted = _shown([row.get("site", "") for row in rows])
    periods, periods_omitted = _shown([row.get("period", "") for row in rows])
    if family:
        families, families_omitted = [family], 0
    if subfamily:
        subfamilies, subfamilies_omitted = [subfamily], 0
    return {
        "dimension": dimension,
        "label": label,
        "count": len(rows),
        "family": families[0] if len(families) == 1 else "",
        "subfamily": subfamilies[0] if len(subfamilies) == 1 else "",
        "families": families,
        "subfamilies": subfamilies,
        "families_omitted": families_omitted,
        "subfamilies_omitted": subfamilies_omitted,
        "problems": problems,
        "causes": causes,
        "agencies": agencies,
        "sites": sites,
        "periods": periods,
        "problems_omitted": problems_omitted,
        "causes_omitted": causes_omitted,
        "agencies_omitted": agencies_omitted,
        "sites_omitted": sites_omitted,
        "periods_omitted": periods_omitted,
        "known_cost": round(sum(known), 2),
        "known_cost_count": len(known),
        "record_ids": [int(row["record_id"]) for row in rows],
        "identity_ids": [int(row["identity_id"]) for row in rows],
        "events_total": len(rows),
        "events_truncated": False,
        "events": [
            {
                "record_id": int(row["record_id"]),
                "reference": f"FNC-{int(row['record_id'])}",
                "title": row.get("title") or "",
                "cause": row.get("cause") or "",
                "problem": row.get("problem") or "",
                "agency": row.get("agency") or "",
                "site": row.get("site") or "",
                "period": row.get("period") or "",
                "date_event": row.get("date_event") or "",
                "amount_value": row.get("amount_value"),
            }
            for row in rows
        ],
        "same_text_only": dimension != "family",
        "demonstrated_common_cause": False,
        "automatic_merge": False,
    }


def recurrence_proposals(conn, limit_groups: int | None = None) -> dict[str, Any]:
    if not cases_ready(conn):
        return {"ready": False, "proposals": [], "examined": 0}
    ready = effective_view_ready(conn)
    source = event_from_clause(ready)
    year_column = _statistical_year_column(conn)
    year_join = "LEFT JOIN qsse_fnc_identity i ON i.id = r.identity_id" if year_column else ""
    year_select = f"i.{year_column}" if year_column else "''"
    rows = conn.execute(
        f"""
        SELECT
            r.id AS record_id,
            r.identity_id,
            {display_expr(ready, 'title')} AS title,
            {display_expr(ready, 'cause')} AS cause,
            {display_expr(ready, 'agency')} AS agency,
            {display_expr(ready, 'site')} AS site,
            {display_expr(ready, 'date_event')} AS date_event,
            {display_expr(ready, 'amount_value')} AS amount_value,
            r.metrics_json,
            {year_select} AS statistical_year
        FROM {source}
        {year_join}
        WHERE r.register_code = 'FNC'
          AND r.record_kind = 'event'
          AND r.sheet_kind IN ('fnc_event', 'fnc_2025_event')
          AND r.identity_id IS NOT NULL
        """
    ).fetchall()
    classified: dict[int, tuple[str, str]] = {}
    for row in conn.execute(
        """
        SELECT c.family, c.subfamily, m.identity_id
        FROM qsse_rex_case c
        JOIN qsse_rex_case_member m ON m.case_id = c.id
        WHERE btrim(c.family) <> ''
        """
    ).fetchall():
        classified.setdefault(int(row["identity_id"]), (_text(row["family"], 160), _text(row["subfamily"], 160)))
    facts = []
    for row in rows:
        amount = _known_amount(row["amount_value"])
        family, subfamily = classified.get(int(row["identity_id"]), ("", ""))
        facts.append(
            {
                "record_id": int(row["record_id"]),
                "identity_id": int(row["identity_id"]),
                "title": _text(row["title"], 180),
                "cause": _text(row["cause"], 180),
                "agency": _text(row["agency"], 120),
                "site": _text(row["site"], 180),
                "problem": _problem_label(row["metrics_json"]),
                "period": _period_label(row["date_event"], row["statistical_year"]),
                "date_event": _text(row["date_event"], 40),
                "cost_band": _cost_band(amount),
                "amount_value": amount,
                "classified_family": family,
                "classified_subfamily": subfamily,
            }
        )
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for fact in facts:
        for dimension in ("cause", "problem", "agency", "site", "period", "cost_band"):
            label = fact["problem"] if dimension == "problem" else fact[dimension]
            if label:
                grouped[(dimension, label)].append(fact)
    proposals = []
    dimension_names = {
        "cause": "cause",
        "problem": "problem",
        "agency": "agency",
        "site": "site",
        "period": "period",
        "cost_band": "cost",
    }
    cap = None if limit_groups is None else max(1, int(limit_groups))
    for dimension, public_name in dimension_names.items():
        ranked = sorted(
            ((label, items) for (kind, label), items in grouped.items() if kind == dimension and len(items) >= 2),
            key=lambda item: (-len(item[1]), item[0]),
        )
        if cap is not None:
            ranked = ranked[:cap]
        for label, items in ranked:
            proposals.append(_proposal(public_name, label, items))
    family_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for fact in facts:
        if fact["classified_family"]:
            family_groups[(fact["classified_family"], fact["classified_subfamily"])].append(fact)
    for (family, subfamily), items in sorted(family_groups.items(), key=lambda item: (-len(item[1]), item[0])):
        if len({row["identity_id"] for row in items}) < 2:
            continue
        label = f"{family} / {subfamily}" if subfamily else family
        proposals.append(_proposal("family", label, items, family=family, subfamily=subfamily))
    return {
        "ready": True,
        "proposals": proposals,
        "examined": len(facts),
        "statistical_year_applied": bool(year_column),
    }
