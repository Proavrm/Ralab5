"""Associations communes des feuilles terrain : opérateurs et équipements."""
from __future__ import annotations

from datetime import date
from typing import Any


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def associations_ready(conn) -> bool:
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'core' AND table_name = 'feuille_operateurs'
            """
        ).fetchone()
    except Exception:
        return False
    return row is not None


def _user_by_email(conn, email: str) -> dict[str, str] | None:
    if not email:
        return None
    row = conn.execute(
        "SELECT email, display_name FROM security.users WHERE lower(email) = ?",
        (email.lower(),),
    ).fetchone()
    if row is None:
        return None
    return {"email": _text(row["email"]).lower(), "display_name": _text(row["display_name"])}


def _user_by_name(conn, name: str) -> dict[str, str] | None:
    if not name:
        return None
    rows = conn.execute(
        "SELECT email, display_name FROM security.users WHERE display_name = ?",
        (name,),
    ).fetchall()
    if len(rows) != 1:
        return None
    row = rows[0]
    return {"email": _text(row["email"]).lower(), "display_name": _text(row["display_name"])}


def _candidate_rows(payload_meta: dict, fallback_text: str) -> list[dict[str, str]]:
    identities = payload_meta.get("operateur_identites")
    rows: list[dict[str, str]] = []
    if isinstance(identities, list):
        for item in identities:
            if not isinstance(item, dict):
                continue
            name = _text(item.get("display_name") or item.get("name"))
            email = _text(item.get("email")).lower()
            if not name and not email:
                continue
            rows.append({"email": email, "display_name": name or email})
    names = payload_meta.get("operateurs")
    labels: list[str] = []
    if isinstance(names, list):
        labels = [_text(item) for item in names if _text(item)]
    if not labels and _text(payload_meta.get("operateur")):
        labels = [part.strip() for part in _text(payload_meta.get("operateur")).split(",") if part.strip()]
    if rows:
        identity_names = [item["display_name"] for item in rows]
        if not labels or labels == identity_names:
            return rows
        by_name = {item["display_name"]: item for item in rows}
        by_email = {item["email"]: item for item in rows if item["email"]}
        return [
            by_name.get(label) or by_email.get(label.lower()) or {"email": "", "display_name": label}
            for label in labels
        ]
    if not labels:
        labels = [part.strip() for part in _text(fallback_text).split(",") if part.strip()]
    return [{"email": "", "display_name": label} for label in labels]


def resolve_operateurs(conn, payload_meta: dict, fallback_text: str = "") -> tuple[list[dict[str, str]], list[str], list[str]]:
    identified: list[dict[str, str]] = []
    historical: list[str] = []
    labels: list[str] = []
    seen: set[str] = set()
    for item in _candidate_rows(payload_meta if isinstance(payload_meta, dict) else {}, fallback_text):
        user = _user_by_email(conn, item.get("email") or "") or _user_by_name(conn, item.get("display_name") or "")
        if user is None:
            label = item.get("display_name") or item.get("email") or ""
            if label and label not in historical:
                historical.append(label)
            if label:
                labels.append(label)
            continue
        if user["email"] in seen:
            continue
        seen.add(user["email"])
        identified.append(user)
        labels.append(user["display_name"])
    return identified, historical, labels


def persist_operateurs(conn, feuille_id: int, role: str, payload_meta: dict, fallback_text: str = "") -> tuple[str, list[str]]:
    if not associations_ready(conn):
        return _text(fallback_text), []
    identified, historical, labels = resolve_operateurs(conn, payload_meta, fallback_text)
    conn.execute(
        "DELETE FROM core.feuille_operateurs WHERE feuille_id = ? AND role = ?",
        (int(feuille_id), role),
    )
    for index, item in enumerate(identified, start=1):
        conn.execute(
            """
            INSERT INTO core.feuille_operateurs (feuille_id, operateur_id, role, ordre)
            VALUES (?, ?, ?, ?)
            """,
            (int(feuille_id), item["email"], role, index),
        )
    return ", ".join(label for label in labels if label), historical


def load_operateurs(conn, feuille_id: int, role: str) -> list[dict[str, str]]:
    if not associations_ready(conn):
        return []
    rows = conn.execute(
        """
        SELECT u.email, u.display_name
        FROM core.feuille_operateurs o
        JOIN security.users u ON u.email = o.operateur_id
        WHERE o.feuille_id = ? AND o.role = ?
        ORDER BY o.ordre, o.id
        """,
        (int(feuille_id), role),
    ).fetchall()
    return [
        {
            "email": _text(row["email"]).lower(),
            "display_name": _text(row["display_name"]),
            "source": "officiel",
        }
        for row in rows
    ]


def _equipment_items(stored: object) -> tuple[list[dict[str, Any]], str]:
    if not isinstance(stored, dict):
        return [], ""
    items: list[dict[str, Any]] = []
    snapshots = stored.get("equipment_snapshots")
    if isinstance(snapshots, list):
        items = [item for item in snapshots if isinstance(item, dict)]
    elif isinstance(stored.get("equipment_snapshot"), dict):
        items = [stored["equipment_snapshot"]]
    elif stored.get("equipment_id") or stored.get("equipment_code") or stored.get("materiel"):
        items = [{
            "equipment_id": stored.get("equipment_id"),
            "code": stored.get("equipment_code") or "",
            "label": stored.get("materiel") or "",
        }]
    return items, _text(stored.get("exterieur"))


def _resolve_equipment_id(conn, item: dict[str, Any]) -> int | None:
    raw = item.get("equipment_id")
    try:
        equipment_id = int(raw) if raw not in (None, "") else None
    except (TypeError, ValueError):
        equipment_id = None
    if equipment_id is not None:
        exists = conn.execute("SELECT 1 FROM core.qualite_equipment WHERE id = ?", (equipment_id,)).fetchone()
        return equipment_id if exists is not None else None
    code = _text(item.get("code") or item.get("equipment_code"))
    if not code:
        return None
    row = conn.execute("SELECT id FROM core.qualite_equipment WHERE code = ?", (code,)).fetchone()
    return int(row["id"]) if row is not None else None


def persist_equipements(conn, feuille_id: int, role: str, stored: object) -> None:
    if not associations_ready(conn):
        return
    items, exterieur = _equipment_items(stored)
    conn.execute(
        "DELETE FROM core.feuille_equipements WHERE feuille_id = ? AND role = ?",
        (int(feuille_id), role),
    )
    ordre = 1
    for item in items:
        equipment_id = _resolve_equipment_id(conn, item)
        if equipment_id is None:
            continue
        conn.execute(
            """
            INSERT INTO core.feuille_equipements (feuille_id, equipment_id, role, ordre, exterieur)
            VALUES (?, ?, ?, ?, ?)
            """,
            (int(feuille_id), equipment_id, role, ordre, exterieur if ordre == 1 else ""),
        )
        ordre += 1
    if exterieur and ordre == 1:
        conn.execute(
            """
            INSERT INTO core.feuille_equipements (feuille_id, equipment_id, role, ordre, exterieur)
            VALUES (?, NULL, ?, 1, ?)
            """,
            (int(feuille_id), role, exterieur),
        )


def _snapshot(conn, equipment_id: int, assessed_on: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT id, code, label FROM core.qualite_equipment WHERE id = ?",
        (int(equipment_id),),
    ).fetchone()
    if row is None:
        return {"equipment_id": int(equipment_id), "code": "", "label": ""}
    snapshot = {
        "equipment_id": int(row["id"]),
        "code": _text(row["code"]),
        "label": _text(row["label"]),
    }
    try:
        from app.services.equipment_usability import assess_equipment

        assessed = assess_equipment(conn, int(equipment_id))
        if isinstance(assessed, dict):
            snapshot.update({
                "verdict": assessed.get("verdict") or "",
                "metrology_situation": assessed.get("metrology_situation") or "",
                "assessed_on": assessed_on or date.today().isoformat(),
            })
    except Exception:
        pass
    return snapshot


def load_equipement(conn, feuille_id: int, role: str, assessed_on: str = "") -> dict[str, Any] | None:
    if not associations_ready(conn):
        return None
    rows = conn.execute(
        """
        SELECT equipment_id, exterieur
        FROM core.feuille_equipements
        WHERE feuille_id = ? AND role = ?
        ORDER BY ordre, id
        """,
        (int(feuille_id), role),
    ).fetchall()
    if not rows:
        return None
    snapshots = []
    exterieur = ""
    for row in rows:
        exterieur = exterieur or _text(row["exterieur"])
        if row["equipment_id"] is None:
            continue
        snapshots.append(_snapshot(conn, int(row["equipment_id"]), assessed_on))
    first = snapshots[0] if snapshots else {"equipment_id": None, "code": "", "label": ""}
    return {
        "equipment_id": first.get("equipment_id"),
        "equipment_code": first.get("code") or "",
        "materiel": " ; ".join(
            " — ".join(part for part in (item.get("code"), item.get("label")) if part)
            for item in snapshots
        ),
        "exterieur": exterieur,
        "equipment_snapshot": first if snapshots else None,
        "equipment_snapshots": snapshots,
    }
