"""Clôture de lecture du parc SP.

Aucune écriture de type, de statut, de laboratoire, de plan ou d'historique.
Le seul ajustement possible est le périmètre SP des lots de reprise déjà écrits.
"""
from __future__ import annotations

import sqlite3

from app.core.database import get_db_path
from app.services.equipment_inventory_reprise import (
    apply_equipment_reprise_schema,
    list_reprise_batches,
)

_TAMIS_WITHOUT_OPENING = (
    "RA TA 026", "RA TA 027", "RA TA 028", "RA TA 029", "RA TA 030", "RA TA 031",
    "RA TA 032", "RA TA 033", "RA TA 034", "RA TA 035", "RA TA 036", "RA TA 037",
    "RA TA 038", "RA TA 039", "RA TA 040", "RA TA 041", "RA TA 042", "RA TA 043",
    "RA TA 044", "RA TA 045", "RA TA 046", "RA TA 047", "RA TA 048", "RA TA 049",
    "RA TA 050", "RA TA 051", "RA TA 052", "RA TA 055", "RA TA 079", "RA TA 080",
    "RA TA 082", "RA TA 084", "RA TA 086", "RA TA 087", "RA TA 088",
)
_TAMIS_LARGE_OPENING = (
    "RA TA 071", "RA TA 072", "RA TA 073", "RA TA 074", "RA TA 075", "RA TA 076", "RA TA 140",
)
_INDIVIDUAL = (
    ("200B300", "Identification individuelle NEBA. Aucune correspondance de type fiable."),
    ("200F084", "Identification individuelle NEBA. Aucune correspondance de type fiable."),
    ("RA EL 001", "Identification individuelle Elios. Aucune correspondance de type fiable."),
    ("RA HE 001", "Identification individuelle Hera. Aucune correspondance de type fiable."),
    ("RA CV/PL 001", "Code source dupliqué et contradictoire. Cales de vérification."),
    ("RA TA 077", "Code source dupliqué et contradictoire entre l'inventaire et l'étalonnage."),
    ("RA SC 001", "RaLab indique « Scie sur table », la source indique « Support de comparateur »."),
)

REVIEW_GROUPS = (
    {
        "id": "tamis_informations",
        "title": "Tamis - informations insuffisantes",
        "reason": "Sans modèle individuel et sans ouverture. Aucune supposition.",
        "codes": _TAMIS_WITHOUT_OPENING,
    },
    {
        "id": "tamis_ouverture",
        "title": "Tamis - ouverture >= 20 mm sans modèle",
        "reason": "Ouverture de 20 mm ou plus, sans modèle individuel. Une information complémentaire est nécessaire.",
        "codes": _TAMIS_LARGE_OPENING,
    },
    {
        "id": "accessoire",
        "title": "Accessoire à qualifier",
        "reason": "Grille protection lavage. Ce matériel n'est pas enregistré comme tamis.",
        "codes": ("RA TA 108",),
    },
    {
        "id": "conflit",
        "title": "Conflit / identification individuelle",
        "reason": "",
        "codes": tuple(code for code, _reason in _INDIVIDUAL),
    },
)

_REASONS = {code: reason for code, reason in _INDIVIDUAL}


def pending_review_codes() -> frozenset[str]:
    return frozenset(code for group in REVIEW_GROUPS for code in group["codes"])


def pending_review_reason(code: str) -> str:
    return _REASONS.get(code) or next(
        (group["reason"] for group in REVIEW_GROUPS if code in group["codes"]),
        "Type à qualifier",
    )


def build_park_closure(site_scope: str = "SP") -> dict:
    """Résumé de clôture. Ne modifie aucun matériel."""
    scope = str(site_scope or "SP").strip().upper()
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    try:
        apply_equipment_reprise_schema(conn)
        before = [
            tuple(row)
            for row in conn.execute(
                """SELECT id, code, equipment_type, status, labo_code, metrology_required
                   FROM qualite_equipment ORDER BY id"""
            )
        ]
        equipment = [dict(row) for row in conn.execute("SELECT * FROM qualite_equipment ORDER BY code, id")]
        by_type = [
            {"equipment_type": row["equipment_type"] or "Type à qualifier", "count": row["n"]}
            for row in conn.execute(
                """SELECT COALESCE(NULLIF(trim(equipment_type), ''), 'Type à qualifier') AS equipment_type,
                          COUNT(*) AS n
                   FROM qualite_equipment
                   GROUP BY 1
                   ORDER BY n DESC, equipment_type"""
            )
        ]
        by_status = [
            {"status": row["status"] or "—", "count": row["n"]}
            for row in conn.execute(
                """SELECT status, COUNT(*) AS n FROM qualite_equipment
                   GROUP BY status ORDER BY n DESC, status"""
            )
        ]
        metro = {
            str(row["metrology_required"]): row["n"]
            for row in conn.execute(
                "SELECT metrology_required, COUNT(*) AS n FROM qualite_equipment GROUP BY metrology_required"
            )
        }
        plans = conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()[0]
        operations = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
        sessions = conn.execute("SELECT COUNT(*) FROM qualite_metrology_check_session").fetchone()[0]
        templates = [
            {"review_status": row["review_status"], "count": row["n"]}
            for row in conn.execute(
                """SELECT review_status, COUNT(*) AS n
                   FROM qualite_metrology_check_template
                   GROUP BY review_status ORDER BY review_status"""
            )
        ]
        batches = [batch for batch in list_reprise_batches(conn) if (batch.get("site_scope") or "SP") == scope]
        conn.commit()
        after = [
            tuple(row)
            for row in conn.execute(
                """SELECT id, code, equipment_type, status, labo_code, metrology_required
                   FROM qualite_equipment ORDER BY id"""
            )
        ]
    finally:
        conn.close()

    by_code = {str(row.get("code") or ""): row for row in equipment}
    groups = []
    listed = []
    for group in REVIEW_GROUPS:
        members = []
        for code in group["codes"]:
            row = by_code.get(code)
            members.append({
                "code": code,
                "present": row is not None,
                "equipment_id": row["id"] if row else None,
                "label": (row or {}).get("label") or "",
                "notes": (row or {}).get("notes") or "",
                "status": (row or {}).get("status") or "",
                "equipment_type": (row or {}).get("equipment_type") or "",
                "review_status": "Type à qualifier",
                "reason": pending_review_reason(code),
                "blocking": False,
            })
            listed.append(code)
        groups.append({
            "id": group["id"],
            "title": group["title"],
            "count": len(members),
            "reason": group["reason"] or "Chaque matériel garde sa raison individuelle.",
            "members": members,
        })
    untyped = [
        str(row.get("code") or "")
        for row in equipment
        if not str(row.get("equipment_type") or "").strip()
    ]
    total = len(equipment)
    typed = total - len(untyped)
    percent = round((1000 * typed / total) / 10, 1) if total else 0
    return {
        "site_scope": scope,
        "exploitable": True,
        "park_unchanged": before == after,
        "summary": {
            "total": total,
            "with_type": typed,
            "without_type": len(untyped),
            "qualified_percent": percent,
            "qualified_label": f"{str(percent).replace('.', ',')} %",
            "metrology_required": int(metro.get("1", 0)),
            "metrology_not_required": int(metro.get("0", 0)),
            "plans": int(plans or 0),
            "operations": int(operations or 0),
            "sessions": int(sessions or 0),
            "templates": templates,
        },
        "by_type": by_type,
        "by_status": by_status,
        "review": {
            "label": "Type à qualifier",
            "blocking": False,
            "count": len(listed),
            "groups": groups,
            "matches_untyped": sorted(untyped) == sorted(listed),
        },
        "batches": batches,
        "auv": {
            "ready": True,
            "separate_engine": False,
            "note": (
                "AUV réutilise l'analyse d'inventaire, le rapprochement par code, "
                "la détection de doublons, les propositions de type, la qualification par groupes, "
                "le journal, les lots, le rollback et la prévisualisation. "
                "Le classeur et le site_scope AUV restent distincts de SP."
            ),
        },
    }
