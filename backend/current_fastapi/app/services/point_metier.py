"""Identification des points métier, commune aux méthodologies RaLab5.

Le numéro permanent et le libellé affiché sont deux choses distinctes.
Le numéro est attribué une fois, à la création du point métier, par le
compteur `core.numerotation_point_metier`. Le libellé, par exemple
PMT-INT0027-P01, est calculé à la lecture. Il ne remplace ni l'identifiant
technique, ni le numéro déjà enregistré.

Les points graphiques libres ne passent pas par ce compteur.
"""
from __future__ import annotations

import re

_COMPLETE = re.compile(r"^([A-Za-z]+)-([A-Za-z]+\d+)-P(\d+)$")
_NUMBER = re.compile(r"^[Pp]?(\d+)$")
_SHORT_INTERVENTION = re.compile(r"^[A-Za-z]+\d+$")


def short_intervention_reference(reference: object) -> str:
    parts = [part for part in str(reference or "").strip().split("-") if part]
    for part in reversed(parts):
        if _SHORT_INTERVENTION.match(part):
            return part.upper()
    return ""


def stored_business_number(point: object, method: object = None) -> int | None:
    """Numéro déjà porté par un libellé, y compris SC12, DE3 ou SP4.

    Le préfixe doit être celui de la méthodologie. Une localisation comme
    PK12 n'est pas un numéro métier.
    """
    number = permanent_point_number(point)
    if number is not None:
        return number
    raw = str(point if point is not None else "").strip().upper()
    code = str(method or "").strip().upper()
    prefixes = []
    if code:
        prefixes.append(code)
        if len(code) >= 2:
            prefixes.append(code[:2])
    if code == "SO":
        prefixes.append("SP")
    for prefix in prefixes:
        if raw.startswith(prefix) and raw[len(prefix):].isdigit():
            value = int(raw[len(prefix):])
            return value if value >= 1 else None
    return None


def permanent_point_number(point: object) -> int | None:
    raw = str(point if point is not None else "").strip()
    complete = _COMPLETE.match(raw)
    if complete:
        number = int(complete.group(3))
        return number if number >= 1 else None
    match = _NUMBER.match(raw)
    if not match:
        return None
    number = int(match.group(1))
    return number if number >= 1 else None


def identity_token(point: object) -> str:
    """Compare deux libellés sans confondre l'affichage et le numéro."""
    number = permanent_point_number(point)
    if number is not None:
        return f"n:{number}"
    return f"t:{str(point or '').strip()}"


def sheet_point_label(point: object) -> str:
    number = permanent_point_number(point)
    if number is None:
        return str(point if point is not None else "").strip()
    return f"P{number}"


def plan_point_label(point: object, method: object = "PMT") -> str:
    sheet = sheet_point_label(point)
    code = str(method or "PMT").strip().upper() or "PMT"
    if not sheet:
        return ""
    return sheet.upper().startswith(f"{code}-") and sheet or f"{code}-{sheet}"


def business_point_label(method: object, intervention_reference: object, point: object) -> str:
    raw = str(point if point is not None else "").strip()
    complete = _COMPLETE.match(raw)
    if complete:
        number = int(complete.group(3))
        return f"{complete.group(1).upper()}-{complete.group(2).upper()}-P{number:02d}"
    number = permanent_point_number(raw)
    intervention = short_intervention_reference(intervention_reference)
    code = str(method or "").strip().upper()
    if code and intervention and number is not None:
        return f"{code}-{intervention}-P{number:02d}"
    return raw


def _method_code(method: object) -> str:
    code = str(method or "").strip().upper()
    if not code:
        raise ValueError("La méthodologie du point métier est requise.")
    return code


def permanent_numbering_ready(conn) -> bool:
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'core'
              AND table_name = 'numerotation_point_metier'
            """
        ).fetchone()
    except Exception:
        return False
    return row is not None


def assign_pending_business_numbers(conn, affaire_id: int | None, method: object, payload: dict) -> dict:
    """Numérote les points nouveaux. Les points déjà enregistrés restent inchangés."""
    if not isinstance(payload, dict) or affaire_id is None:
        return payload
    code = str(method or "").strip().upper()
    if not code or not permanent_numbering_ready(conn):
        return payload
    for key in ("points", "points_rows"):
        rows = payload.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or row.get("allocation") != "pending":
                continue
            number = _stored_permanent(row.get("numero_permanent"))
            if number is None:
                number = allocate_permanent_number(conn, int(affaire_id), code)
            row["numero_permanent"] = number
            row.pop("allocation", None)
            _write_business_label(row, key, number)
    return payload


def _write_business_label(row: dict, key: str, number: int) -> None:
    label = f"P{number:02d}"
    if "essai_no" in row:
        row["essai_no"] = str(number)
    if "point_code" in row:
        row["point_code"] = label
    if key == "points_rows" or "point" in row:
        row["point"] = label
    if key == "points" or "point_no" in row:
        row["point_no"] = label


def _stored_permanent(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 1 else None


def remember_business_number(conn, affaire_id: int, method: object, number: int) -> None:
    """Retient un numéro importé. Le compteur ne recule pas et le libellé n'est pas réécrit."""
    kept = int(number)
    if kept < 1:
        return
    if not permanent_numbering_ready(conn):
        return
    code = _method_code(method)
    conn.execute(
        """
        INSERT INTO core.numerotation_point_metier (affaire_id, methode, dernier_numero)
        VALUES (?, ?, ?)
        ON CONFLICT (affaire_id, methode)
        DO UPDATE SET
            dernier_numero = GREATEST(core.numerotation_point_metier.dernier_numero, EXCLUDED.dernier_numero),
            updated_at = now()
        """,
        (int(affaire_id), code, kept),
    )


def remember_business_labels(conn, affaire_id: int, method: object, labels) -> None:
    for label in labels or []:
        if isinstance(label, dict):
            raw = label.get("point") or label.get("point_no") or label.get("point_code") or label.get("essai_no")
        else:
            raw = label
        number = stored_business_number(raw, method)
        if number is not None:
            remember_business_number(conn, affaire_id, method, number)


def allocate_permanent_number(conn, affaire_id: int, method: object) -> int:
    """Avance le compteur de l'affaire et de la méthodologie.

    L'incrément est atomique. Un numéro rendu n'est pas réattribué :
    aucune fonction ne fait reculer le compteur, même après suppression
    ou annulation du point.
    """
    code = _method_code(method)
    row = conn.execute(
        """
        INSERT INTO core.numerotation_point_metier (affaire_id, methode, dernier_numero)
        VALUES (?, ?, 1)
        ON CONFLICT (affaire_id, methode)
        DO UPDATE SET
            dernier_numero = core.numerotation_point_metier.dernier_numero + 1,
            updated_at = now()
        RETURNING dernier_numero
        """,
        (int(affaire_id), code),
    ).fetchone()
    return int(row["dernier_numero"])
