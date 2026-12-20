"""Relations communes d'opérateurs et d'équipements pour les sujets d'essai."""
from __future__ import annotations

from typing import Any


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def sujet_commun_ready(conn) -> bool:
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'core' AND table_name = 'sujet_operateurs'
            """
        ).fetchone()
    except Exception:
        return False
    return row is not None


def _identity_rows(payload_meta: dict, fallback_text: str) -> list[dict[str, str]]:
    identities = payload_meta.get("operateur_identites")
    identity_rows: list[dict[str, str]] = []
    if isinstance(identities, list):
        for item in identities:
            if not isinstance(item, dict):
                continue
            name = _text(item.get("display_name") or item.get("name"))
            email = _text(item.get("email")).lower()
            if not name and not email:
                continue
            identity_rows.append({
                "email": email,
                "display_name": name or email,
                "source": _text(item.get("source")) or ("officiel" if email else "historique"),
            })
    names = payload_meta.get("operateurs")
    labels: list[str] = []
    if isinstance(names, list):
        labels = [_text(item) for item in names if _text(item)]
    if not labels and _text(payload_meta.get("operateur")):
        labels = [part.strip() for part in _text(payload_meta.get("operateur")).split(",") if part.strip()]
    if identity_rows:
        identity_names = [item["display_name"] for item in identity_rows]
        if not labels or labels == identity_names:
            return identity_rows
        by_name = {item["display_name"]: item for item in identity_rows}
        return [
            by_name.get(label) or {"email": "", "display_name": label, "source": "historique"}
            for label in labels
        ]
    if not labels:
        labels = [part.strip() for part in _text(fallback_text).split(",") if part.strip()]
    return [{"email": "", "display_name": label, "source": "historique"} for label in labels]


def persist_operateurs(conn, subject_kind: str, subject_id: int, role: str, payload_meta: dict, fallback_text: str = "") -> str:
    if not sujet_commun_ready(conn):
        return _text(fallback_text)
    rows = _identity_rows(payload_meta if isinstance(payload_meta, dict) else {}, fallback_text)
    conn.execute(
        "DELETE FROM core.sujet_operateurs WHERE subject_kind = ? AND subject_id = ? AND role = ?",
        (subject_kind, int(subject_id), role),
    )
    for index, item in enumerate(rows, start=1):
        conn.execute(
            """
            INSERT INTO core.sujet_operateurs (
                subject_kind, subject_id, role, ordre, email, display_name, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (subject_kind, int(subject_id), role, index, item["email"], item["display_name"], item["source"]),
        )
    return ", ".join(item["display_name"] for item in rows if item["display_name"])


def load_operateurs(conn, subject_kind: str, subject_id: int, role: str) -> list[dict[str, str]]:
    if not sujet_commun_ready(conn):
        return []
    rows = conn.execute(
        """
        SELECT email, display_name, source
        FROM core.sujet_operateurs
        WHERE subject_kind = ? AND subject_id = ? AND role = ?
        ORDER BY ordre, id
        """,
        (subject_kind, int(subject_id), role),
    ).fetchall()
    return [
        {
            "email": _text(row["email"]).lower(),
            "display_name": _text(row["display_name"]),
            "source": _text(row["source"]),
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


def persist_equipements(conn, subject_kind: str, subject_id: int, role: str, stored: object) -> None:
    if not sujet_commun_ready(conn):
        return
    items, exterieur = _equipment_items(stored)
    conn.execute(
        "DELETE FROM core.sujet_equipements WHERE subject_kind = ? AND subject_id = ? AND role = ?",
        (subject_kind, int(subject_id), role),
    )
    if not items and exterieur:
        items = [{}]
    for index, item in enumerate(items, start=1):
        equipment_id = item.get("equipment_id")
        try:
            equipment_id = int(equipment_id) if equipment_id not in (None, "") else None
        except (TypeError, ValueError):
            equipment_id = None
        if equipment_id is not None:
            exists = conn.execute("SELECT 1 FROM core.qualite_equipment WHERE id = ?", (equipment_id,)).fetchone()
            if exists is None:
                equipment_id = None
        conn.execute(
            """
            INSERT INTO core.sujet_equipements (
                subject_kind, subject_id, role, ordre, equipment_id, code, label, exterieur
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                subject_kind,
                int(subject_id),
                role,
                index,
                equipment_id,
                _text(item.get("code") or item.get("equipment_code")),
                _text(item.get("label") or item.get("materiel")),
                exterieur if index == 1 else "",
            ),
        )


def load_equipement(conn, subject_kind: str, subject_id: int, role: str) -> dict[str, Any] | None:
    if not sujet_commun_ready(conn):
        return None
    rows = conn.execute(
        """
        SELECT equipment_id, code, label, exterieur
        FROM core.sujet_equipements
        WHERE subject_kind = ? AND subject_id = ? AND role = ?
        ORDER BY ordre, id
        """,
        (subject_kind, int(subject_id), role),
    ).fetchall()
    if not rows:
        return None
    snapshots = []
    exterieur = ""
    for row in rows:
        exterieur = exterieur or _text(row["exterieur"])
        snapshots.append({
            "equipment_id": int(row["equipment_id"]) if row["equipment_id"] is not None else None,
            "code": _text(row["code"]),
            "label": _text(row["label"]),
        })
    first = snapshots[0]
    return {
        "equipment_id": first.get("equipment_id"),
        "equipment_code": first.get("code") or "",
        "materiel": " ; ".join(
            " — ".join(part for part in (item.get("code"), item.get("label")) if part)
            for item in snapshots
        ),
        "exterieur": exterieur,
        "equipment_snapshot": first,
        "equipment_snapshots": snapshots,
    }
