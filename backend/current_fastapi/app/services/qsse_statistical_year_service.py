"""Rattachement d'une FNC a un exercice statistique.

La date du classeur reste la source. L'exercice retenu est porte par
l'identite permanente et chaque decision est journalisee.
"""
from __future__ import annotations

from typing import Any

from app.services.qsse_identity_service import (
    casse_sheet_sql,
    exercise_year_expr,
    fact_year_expr,
    identity_year_join,
    normalize_reference,
    statistical_year_ready,
)

VALIDATED_EXERCISE_2025_RECORD_IDS = tuple(list(range(6701, 6714)) + list(range(6715, 6763)))
KEPT_IN_SOURCE_YEAR_RECORD_IDS = (6650, 6675, 6676, 6677, 6678, 6679, 6680, 6681, 6763, 6814)
VALIDATED_REFERENCE_MARK = "liste fnc t6"
VALIDATED_JUSTIFICATION = (
    "Rattachement validé à l'exercice 2025. "
    "La date du classeur est conservée. Trimestre non déterminé."
)


def _fact_year(value: Any) -> int | None:
    raw = str(value or "").strip()
    if len(raw) >= 10 and raw[4] == "-" and raw[:4].isdigit():
        return int(raw[:4])
    if len(raw) >= 10 and raw[2] == "/" and raw[5] == "/" and raw[6:10].isdigit():
        return int(raw[6:10])
    return None


def quarter_status_for(date_event: Any, year: int) -> str:
    fact = _fact_year(date_event)
    if fact is not None and fact == int(year):
        return "from_fact_date"
    return "undetermined"


def attach_statistical_year(
    conn,
    record_ids: list[int],
    year: int,
    *,
    author: str,
    justification: str,
) -> dict[str, Any]:
    """Rattache une fiche ou un lot. N'ecrit aucune date Excel."""
    if not statistical_year_ready(conn):
        raise ValueError("La colonne d'exercice statistique est absente.")
    exercise = int(year)
    if not 2000 <= exercise <= 2100:
        raise ValueError("L'exercice statistique est hors limites.")
    author_name = str(author or "").strip()
    reason = str(justification or "").strip()
    if not author_name or not reason:
        raise ValueError("L'auteur et la justification sont requis.")
    selected: list[int] = []
    for raw in record_ids:
        item = int(raw)
        if item not in selected:
            selected.append(item)
    if not selected:
        raise ValueError("Aucune fiche à rattacher.")

    attached: list[int] = []
    for record_id in selected:
        row = conn.execute(
            """
            SELECT r.id, r.identity_id, r.sheet_name, r.register_code, r.record_kind,
                   r.date_event, i.statistical_year
            FROM qsse_records r
            LEFT JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.id = ?
            """,
            (record_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Fiche {record_id} introuvable.")
        if str(row["register_code"] or "").upper() != "FNC" or str(row["record_kind"] or "") != "event":
            raise ValueError("Seule une FNC événement peut recevoir un exercice statistique.")
        if str(row["sheet_name"] or "").strip() == "Casses réseaux":
            raise ValueError("Les Casses réseaux conservent leur périmètre.")
        if row["identity_id"] is None:
            raise ValueError(f"La fiche {record_id} n'a pas d'identité permanente.")
        previous = row["statistical_year"]
        identity_id = int(row["identity_id"])
        conn.execute(
            """
            UPDATE qsse_fnc_identity
            SET statistical_year = ?, updated_at = now()
            WHERE id = ?
            """,
            (exercise, identity_id),
        )
        conn.execute(
            """
            INSERT INTO qsse_statistical_attachment (
                identity_id, statistical_year, quarter_status,
                justification, author_name, previous_year
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                identity_id,
                exercise,
                quarter_status_for(row["date_event"], exercise),
                reason,
                author_name,
                int(previous) if previous is not None else None,
            ),
        )
        attached.append(record_id)
    return {"attached": attached, "statistical_year": exercise, "count": len(attached)}


def apply_validated_exercise_2025(conn, *, author: str) -> dict[str, Any]:
    """Applique la selection deja validee. Refuse une fiche qui n'en fait pas partie."""
    expected = set(VALIDATED_EXERCISE_2025_RECORD_IDS)
    if len(expected) != 61:
        raise ValueError("La sélection validée ne contient pas 61 fiches.")
    placeholders = ", ".join("?" for _ in VALIDATED_EXERCISE_2025_RECORD_IDS)
    rows = conn.execute(
        f"""
        SELECT r.id, r.identity_id, r.sheet_name, r.register_code, r.record_kind,
               r.date_event, r.document_reference
        FROM qsse_records r
        WHERE r.id IN ({placeholders})
        ORDER BY r.id
        """,
        VALIDATED_EXERCISE_2025_RECORD_IDS,
    ).fetchall()
    found = {int(row["id"]): row for row in rows}
    if set(found) != expected:
        raise ValueError("La sélection validée n'est pas complète dans cette base.")
    for record_id, row in found.items():
        if record_id in KEPT_IN_SOURCE_YEAR_RECORD_IDS:
            raise ValueError(f"La fiche {record_id} reste dans son année source.")
        if str(row["register_code"] or "").upper() != "FNC" or str(row["record_kind"] or "") != "event":
            raise ValueError(f"La fiche {record_id} n'est pas une FNC événement.")
        if str(row["sheet_name"] or "").strip() == "Casses réseaux":
            raise ValueError(f"La fiche {record_id} appartient aux Casses réseaux.")
        reference = normalize_reference(row["document_reference"])
        if VALIDATED_REFERENCE_MARK not in reference:
            raise ValueError(f"La fiche {record_id} n'a pas la référence validée.")
        if _fact_year(row["date_event"]) != 2026:
            raise ValueError(f"La date source de la fiche {record_id} n'est pas en 2026.")
        if row["identity_id"] is None:
            raise ValueError(f"La fiche {record_id} n'a pas d'identité permanente.")
    return attach_statistical_year(
        conn,
        list(VALIDATED_EXERCISE_2025_RECORD_IDS),
        2025,
        author=author,
        justification=VALIDATED_JUSTIFICATION,
    )


def hors_casses_snapshot(conn) -> dict[str, Any]:
    """Comptage FNC hors Casses, par exercice retenu."""
    ready = statistical_year_ready(conn)
    fact = fact_year_expr("r.date_event")
    year_expr = exercise_year_expr("r.date_event") if ready else fact
    join = identity_year_join() if ready else ""
    hors = f"r.register_code = 'FNC' AND r.record_kind = 'event' AND NOT ({casse_sheet_sql()})"
    grouped = conn.execute(
        f"""
        SELECT {year_expr} AS exercise_year, COUNT(*) AS n
        FROM qsse_records r
        {join}
        WHERE {hors}
        GROUP BY 1
        """
    ).fetchall()
    by_year = {str(row["exercise_year"] or ""): int(row["n"]) for row in grouped}
    june = conn.execute(
        f"""
        SELECT COUNT(*) AS n
        FROM qsse_records r
        {join}
        WHERE {hors}
          AND {year_expr} = '2026'
          AND (
            (btrim(coalesce(r.date_event, '')) ~ '^[0-9]{{4}}-'
             AND substring(btrim(r.date_event) from 6 for 5) <= '06-30')
            OR
            (btrim(coalesce(r.date_event, '')) ~ '^[0-9]{{2}}/[0-9]{{2}}/[0-9]{{4}}'
             AND substring(btrim(r.date_event) from 4 for 2) || '-' || substring(btrim(r.date_event) from 1 for 2) <= '06-30')
          )
        """
    ).fetchone()
    undetermined = 0
    if ready:
        undetermined = int(
            conn.execute(
                f"""
                SELECT COUNT(*) AS n
                FROM qsse_records r
                {join}
                WHERE {hors}
                  AND i.statistical_year IS NOT NULL
                  AND i.statistical_year::text <> ({fact})
                """
            ).fetchone()["n"]
        )
    casse_rows = conn.execute(
        f"""
        SELECT {fact} AS fact_year, COUNT(*) AS n
        FROM qsse_records r
        WHERE r.register_code = 'FNC' AND r.record_kind = 'event' AND {casse_sheet_sql()}
        GROUP BY 1
        """
    ).fetchall()
    return {
        "by_year": by_year,
        "june_2026": int(june["n"] or 0),
        "undetermined": undetermined,
        "total": sum(by_year.values()),
        "casses_by_year": {str(row["fact_year"] or ""): int(row["n"]) for row in casse_rows},
    }
