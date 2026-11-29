"""Traçabilité temporaire de la consolidation PMT du 27 novembre 2026.

À retirer avec PMT02, en même temps que les sources historiques.
Ce module ne relit pas les résultats des anciennes tables.
"""
from __future__ import annotations

import json

OPERATION = "pmt-consolidation-2026-11-27"


def transferred_feuille(conn, source_support: str, source_id: int):
    rows = conn.execute(
        """
        SELECT id, reference, resultats_json
        FROM feuilles_terrain
        WHERE UPPER(COALESCE(code_feuille, '')) = 'PMT'
        """
    ).fetchall()
    for row in rows:
        item = dict(row)
        try:
            payload = json.loads(item.get("resultats_json") or "{}")
        except json.JSONDecodeError:
            continue
        transfer = (payload.get("meta") or {}).get("transfert") or {}
        if not isinstance(transfer, dict):
            continue
        if transfer.get("operation") != OPERATION:
            continue
        if transfer.get("source_support") != source_support:
            continue
        try:
            origin = int(transfer.get("source_id") or 0)
        except (TypeError, ValueError):
            continue
        if origin != int(source_id):
            continue
        return {
            "id": int(item["id"]),
            "reference": item.get("reference") or "",
        }
    return None
