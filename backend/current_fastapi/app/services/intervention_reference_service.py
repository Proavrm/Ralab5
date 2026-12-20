"""Numérotation permanente des interventions AAAA-CODELABO-INT####."""
from __future__ import annotations

import re
from datetime import datetime

INT_REF_PATTERN = re.compile(r"^(\d{4})-([A-Z0-9]+)-INT(\d+)$")
LEGACY_I_REF_PATTERN = re.compile(r"^(\d{4})-([A-Z0-9]+)-I(\d+)$")
ANY_INTERVENTION_REF_PATTERN = re.compile(r"^(\d{4})-([A-Z0-9]+)-(?:INT|I)(\d+)$")


def parse_intervention_reference(reference: object) -> tuple[int, str, int] | None:
    text = str(reference or "").strip().upper()
    match = ANY_INTERVENTION_REF_PATTERN.match(text)
    if not match:
        return None
    return int(match.group(1)), match.group(2), int(match.group(3))


def intervention_prefix(year: int, labo_code: str) -> str:
    return f"{int(year)}-{str(labo_code).strip().upper()}-INT"


def _table_exists(conn, table_name: str) -> bool:
    from app.core.domain_connection import relation_exists

    try:
        return relation_exists(conn, table_name)
    except Exception:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        return row is not None


def _max_assigned_int(conn, year: int, labo_code: str) -> int:
    prefix = intervention_prefix(year, labo_code)
    numbers: list[int] = []
    tables = ["interventions"]
    if _table_exists(conn, "interventions_legacy"):
        tables.append("interventions_legacy")
    for table in tables:
        rows = conn.execute(
            f"SELECT reference FROM {table} WHERE reference LIKE ?",
            (f"{prefix}%",),
        ).fetchall()
        for row in rows:
            reference = str(row["reference"] if not isinstance(row, tuple) else row[0] or "")
            match = INT_REF_PATTERN.match(reference.strip().upper())
            if match and int(match.group(1)) == int(year) and match.group(2) == str(labo_code).strip().upper():
                numbers.append(int(match.group(3)))
    if _table_exists(conn, "numerotation_intervention"):
        stored = conn.execute(
            """
            SELECT dernier_numero
            FROM numerotation_intervention
            WHERE annee = ? AND labo_code = ?
            """,
            (int(year), str(labo_code).strip().upper()),
        ).fetchone()
        if stored is not None:
            numbers.append(int(stored["dernier_numero"] if not isinstance(stored, tuple) else stored[0] or 0))
    return max(numbers, default=0)


def _lock_counter(conn, year: int, labo_code: str) -> None:
    key = f"intervention:{int(year)}:{str(labo_code).strip().upper()}"
    try:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (key,))
    except Exception:
        return


def remember_intervention_number(conn, year: int, labo_code: str, number: int) -> None:
    if not _table_exists(conn, "numerotation_intervention"):
        return
    kept = int(number)
    if kept < 1:
        return
    conn.execute(
        """
        INSERT INTO numerotation_intervention (annee, labo_code, dernier_numero)
        VALUES (?, ?, ?)
        ON CONFLICT (annee, labo_code)
        DO UPDATE SET
            dernier_numero = GREATEST(numerotation_intervention.dernier_numero, EXCLUDED.dernier_numero),
            updated_at = now()
        """,
        (int(year), str(labo_code).strip().upper(), kept),
    )


def next_intervention_reference(conn, year: int, labo_code: str) -> tuple[str, int, str, int]:
    resolved_year = int(year or datetime.now().year)
    resolved_labo = str(labo_code or "").strip().upper()
    if not resolved_labo:
        raise ValueError("Laboratoire manquant pour la numérotation d'intervention.")
    _lock_counter(conn, resolved_year, resolved_labo)
    current = _max_assigned_int(conn, resolved_year, resolved_labo)
    number = current + 1
    remember_intervention_number(conn, resolved_year, resolved_labo, number)
    return f"{intervention_prefix(resolved_year, resolved_labo)}{number:04d}", resolved_year, resolved_labo, number


def peek_next_intervention_number(conn, year: int, labo_code: str) -> int:
    return _max_assigned_int(conn, int(year), str(labo_code).strip().upper()) + 1
