"""Identité durable des événements QSSE déjà enregistrés.

L'initialisation rattache chaque événement à son identifiant PostgreSQL.
Elle ne fusionne pas par référence documentaire ni par empreinte.
Une base jetable ralab5_beta_tmp_* est acceptée. La base locale ralab5_beta
ne l'est que si l'appelant transmet la confirmation explicite, et seulement
tant qu'aucune identité n'existe. Aucune route de l'application ne la transmet.
"""
from __future__ import annotations

from typing import Any

QSSE_OVERRIDE_FIELDS = {
    "agency",
    "site",
    "theme",
    "title",
    "cause",
    "treatment",
    "status",
    "severity",
    "date_event",
    "date_closed",
    "date_saisie",
    "person",
    "pilot",
    "document_reference",
    "amount_value",
}

_EFFECTIVE_SQL = {
    "agency": "e.effective_agency",
    "site": "e.effective_site",
    "theme": "e.effective_theme",
    "title": "e.effective_title",
    "cause": "e.effective_cause",
    "treatment": "e.effective_treatment",
    "status": "e.effective_status",
    "severity": "e.effective_severity",
    "date_event": "e.effective_date_event",
    "date_closed": "e.effective_date_closed",
    "date_saisie": "e.effective_date_saisie",
    "person": "e.effective_person",
    "pilot": "e.effective_pilot",
    "document_reference": "e.effective_document_reference",
    "amount_value": "e.effective_amount_value",
}


def _database_name(conn) -> str:
    row = conn.execute("SELECT current_database()").fetchone()
    return "" if row is None else str(row[0])


def _count(conn, sql: str) -> int:
    row = conn.execute(sql).fetchone()
    return 0 if row is None else int(row[0] or 0)


_WORK_DATABASE = "ralab5_beta"
_WORK_DATABASE_CONFIRMATION = "confirm-initialize-ralab5-beta"


def assert_initialization_database(conn, *, confirmation: str = "") -> str:
    name = _database_name(conn)
    if name.startswith("ralab5_beta_tmp_"):
        return name
    if name == _WORK_DATABASE and confirmation == _WORK_DATABASE_CONFIRMATION:
        if _count(conn, "SELECT count(*) FROM qsse_fnc_identity"):
            raise RuntimeError("Initialisation refusée : des identités existent déjà.")
        return name
    raise RuntimeError(f"Initialisation refusée sur {name or 'une base inconnue'}.")


def effective_view_ready(conn) -> bool:
    row = conn.execute("SELECT to_regclass('qsse.qsse_record_effective')").fetchone()
    return bool(row and row[0])


def legacy_replace_blocked(conn) -> bool:
    """Vrai dès que la structure 0005 existe, même avant l'initialisation."""
    row = conn.execute("SELECT to_regclass('qsse.qsse_fnc_identity')").fetchone()
    return bool(row and row[0])


def event_from_clause(ready: bool) -> str:
    if ready:
        return "qsse_records r JOIN qsse_record_effective e ON e.id = r.id"
    return "qsse_records r"


def display_expr(ready: bool, column: str) -> str:
    if ready and column in _EFFECTIVE_SQL:
        return _EFFECTIVE_SQL[column]
    return f"r.{column}"


def fact_year_expr(date_expr: str) -> str:
    """Année du fait. Une date vide ou illisible ne compte dans aucune année."""
    return (
        "CASE "
        f"WHEN btrim(coalesce({date_expr}, '')) ~ '^[0-9]{{4}}-' "
        f"THEN substring(btrim({date_expr}) from 1 for 4) "
        f"WHEN btrim(coalesce({date_expr}, '')) ~ '^[0-9]{{2}}/[0-9]{{2}}/[0-9]{{4}}' "
        f"THEN substring(btrim({date_expr}) from 7 for 4) "
        "ELSE '' END"
    )


def statistical_year_ready(conn) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'qsse'
          AND table_name = 'qsse_fnc_identity'
          AND column_name = 'statistical_year'
        """
    ).fetchone()
    return row is not None


def casse_sheet_sql() -> str:
    return "btrim(coalesce(r.sheet_name, '')) = 'Casses réseaux'"


def identity_year_join() -> str:
    return "LEFT JOIN qsse_fnc_identity i ON i.id = r.identity_id"


def exercise_year_expr(date_expr: str) -> str:
    """Exercice retenu, sinon l'année lue dans la date Excel."""
    return (
        "CASE WHEN i.statistical_year IS NOT NULL "
        f"THEN i.statistical_year::text ELSE {fact_year_expr(date_expr)} END"
    )


def normalize_reference(value: Any) -> str:
    return " ".join(str(value or "").strip().split()).lower()


def record_identity_id(conn, record_id: int) -> int | None:
    column = conn.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'qsse_records'
          AND column_name = 'identity_id'
        """
    ).fetchone()
    if column is None:
        return None
    row = conn.execute(
        "SELECT identity_id FROM qsse_records WHERE id = ?",
        (int(record_id),),
    ).fetchone()
    if row is None or row["identity_id"] is None:
        return None
    return int(row["identity_id"])


def write_field_override(conn, record_id: int, field: str, value_text: str) -> bool:
    """Écrit la correction locale. La colonne Excel de qsse_records reste intacte."""
    if field not in QSSE_OVERRIDE_FIELDS:
        raise ValueError(field)
    identity_id = record_identity_id(conn, record_id)
    if identity_id is None:
        return False
    current = conn.execute(
        f"SELECT {field} FROM qsse_records WHERE id = ?",
        (int(record_id),),
    ).fetchone()
    excel_value = "" if current is None or current[0] is None else str(current[0])
    conn.execute(
        """
        INSERT INTO qsse_field_override (
            identity_id, field_name, value_text, excel_value_at_edit,
            has_excel_conflict, updated_at
        ) VALUES (?, ?, ?, ?, false, now())
        ON CONFLICT (identity_id, field_name) DO UPDATE
        SET value_text = EXCLUDED.value_text,
            updated_at = now()
        """,
        (identity_id, field, value_text, excel_value),
    )
    return True


def propose_import_match(
    conn,
    *,
    register_code: str,
    document_reference: str = "",
    content_fingerprint: str = "",
) -> dict[str, Any]:
    """Propose un rattachement futur. N'écrit aucune ligne et n'est pas appelé par l'import.

    Une référence unique est seulement une proposition. Une référence répétée,
    une référence absente ou une empreinte exigent une confirmation humaine.
    L'empreinte n'est jamais une preuve, même lorsqu'un seul candidat existe.
    """
    register = str(register_code or "").strip().upper()
    reference = normalize_reference(document_reference)
    fingerprint = str(content_fingerprint or "").strip()
    if reference:
        rows = conn.execute(
            """
            SELECT id
            FROM qsse_fnc_identity
            WHERE register_code = ? AND reference_norm = ?
            ORDER BY id
            """,
            (register, reference),
        ).fetchall()
        identity_ids = [int(row["id"]) for row in rows]
        if len(identity_ids) == 1:
            return {
                "decision": "unique_reference",
                "identity_ids": identity_ids,
                "requires_confirmation": False,
            }
        if len(identity_ids) > 1:
            return {
                "decision": "ambiguous_reference",
                "identity_ids": identity_ids,
                "requires_confirmation": True,
            }
    if fingerprint:
        rows = conn.execute(
            """
            SELECT id
            FROM qsse_fnc_identity
            WHERE register_code = ?
              AND content_fingerprint = ?
              AND content_fingerprint <> ''
            ORDER BY id
            """,
            (register, fingerprint),
        ).fetchall()
        identity_ids = [int(row["id"]) for row in rows]
        if identity_ids:
            return {
                "decision": "fingerprint_candidate",
                "identity_ids": identity_ids,
                "requires_confirmation": True,
            }
    return {"decision": "unmatched", "identity_ids": [], "requires_confirmation": True}


def initialize_existing_identities(conn, *, confirmation: str = "") -> dict[str, Any]:
    """Une identité par événement déjà présent. Le point de rattachement est qsse_records.id.

    Une seconde exécution ne crée rien. Les feuilles d'indicateurs restent sans identité.
    Les références documentaires dupliquées restent des identités distinctes.
    """
    database = assert_initialization_database(conn, confirmation=confirmation)
    if not legacy_replace_blocked(conn) or not effective_view_ready(conn):
        raise RuntimeError("Initialisation refusée : la structure 0005 est absente.")

    events_before = _count(
        conn, "SELECT count(*) FROM qsse_records WHERE record_kind = 'event'"
    )
    identities_before = _count(conn, "SELECT count(*) FROM qsse_fnc_identity")
    linked_before = _count(
        conn, "SELECT count(*) FROM qsse_records WHERE identity_id IS NOT NULL"
    )
    documents_before = _count(
        conn, "SELECT count(*) FROM qsse_documents WHERE identity_id IS NOT NULL"
    )
    drafts_before = _count(
        conn, "SELECT count(*) FROM qsse_rex_drafts WHERE identity_id IS NOT NULL"
    )

    conn.execute(
        """
        INSERT INTO qsse_fnc_identity (
            register_code, reference_norm, content_fingerprint, sheet_name,
            link_status, last_seen_row_index, current_record_id
        )
        SELECT
            r.register_code,
            lower(regexp_replace(btrim(coalesce(r.document_reference, '')), '\\s+', ' ', 'g')),
            '',
            coalesce(r.sheet_name, ''),
            'linked',
            r.row_index,
            r.id
        FROM qsse_records r
        WHERE r.record_kind = 'event'
          AND r.identity_id IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM qsse_fnc_identity i WHERE i.current_record_id = r.id
          )
        """
    )
    conn.execute(
        """
        UPDATE qsse_records AS r
        SET identity_id = i.id,
            stable_key = i.stable_key
        FROM qsse_fnc_identity AS i
        WHERE i.current_record_id = r.id
          AND r.identity_id IS NULL
        """
    )
    conn.execute(
        """
        UPDATE qsse_documents AS d
        SET identity_id = r.identity_id
        FROM qsse_records AS r
        WHERE d.qsse_record_id = r.id
          AND d.identity_id IS NULL
          AND r.identity_id IS NOT NULL
        """
    )
    conn.execute(
        """
        UPDATE qsse_rex_drafts AS d
        SET identity_id = r.identity_id
        FROM qsse_records AS r
        WHERE d.qsse_record_id = r.id
          AND d.identity_id IS NULL
          AND r.identity_id IS NOT NULL
        """
    )

    identities_after = _count(conn, "SELECT count(*) FROM qsse_fnc_identity")
    linked_after = _count(
        conn, "SELECT count(*) FROM qsse_records WHERE identity_id IS NOT NULL"
    )
    indicator_identities = _count(
        conn,
        """
        SELECT count(*)
        FROM qsse_fnc_identity i
        JOIN qsse_records r ON r.id = i.current_record_id
        WHERE r.record_kind <> 'event'
        """,
    )
    duplicated_records = _count(
        conn,
        """
        SELECT count(*) FROM (
            SELECT current_record_id
            FROM qsse_fnc_identity
            WHERE current_record_id IS NOT NULL
            GROUP BY current_record_id
            HAVING count(*) > 1
        ) duplicated
        """,
    )
    if indicator_identities:
        raise RuntimeError("Une feuille d'indicateur a reçu une identité.")
    if duplicated_records:
        raise RuntimeError("Plusieurs identités portent le même enregistrement.")

    return {
        "database": database,
        "events": events_before,
        "identities_before": identities_before,
        "identities_created": identities_after - identities_before,
        "identities_after": identities_after,
        "records_linked": linked_after - linked_before,
        "records_linked_total": linked_after,
        "documents_linked": _count(
            conn, "SELECT count(*) FROM qsse_documents WHERE identity_id IS NOT NULL"
        ) - documents_before,
        "drafts_linked": _count(
            conn, "SELECT count(*) FROM qsse_rex_drafts WHERE identity_id IS NOT NULL"
        ) - drafts_before,
        "indicator_identities": indicator_identities,
    }
