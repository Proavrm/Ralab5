# -*- coding: utf-8 -*-
"""Inventaire non destructif des espaces libres atelier (lecture seule)."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend" / "current_fastapi"
OUT = Path(
    r"C:\Users\marco\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-ff5fd105-33cc-4ed6-a678-e00380fba255\files\internal"
    r"\imp12-b1-serie5-inventaire-libres.json"
)


def main() -> None:
    os.chdir(BACKEND)
    import sys

    sys.path.insert(0, str(BACKEND))
    values = {}
    for line in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    os.environ["RALAB_DATABASE_URL"] = values["RALAB_DATABASE_URL"]
    os.environ["RALAB_ALLOW_DEV_DATABASE"] = "1"
    os.environ["RALAB_DB_PURPOSE"] = "development"

    from app.core.postgres_engine import get_engine
    from app.core.database import connect_domain

    get_engine.cache_clear()
    connection = connect_domain("core")
    try:
        rows = connection.execute(
            """
            SELECT
                e.id,
                e.nom,
                e.created_at,
                e.created_by,
                e.write_version,
                (
                    SELECT COUNT(*) FROM atelier.plan p WHERE p.espace_id = e.id
                ) AS plans,
                (
                    SELECT COUNT(*)
                    FROM atelier.plan p
                    JOIN atelier.plan_revision r ON r.plan_id = p.id
                    JOIN atelier.calque c ON c.plan_revision_id = r.id
                    WHERE p.espace_id = e.id AND r.etat = 'brouillon'
                ) AS calques_brouillon,
                (
                    SELECT COUNT(*) FROM atelier.source_image s WHERE s.espace_id = e.id
                ) AS sources,
                (
                    SELECT etat FROM atelier.referentiel_spatial rs WHERE rs.espace_id = e.id
                ) AS referentiel_etat,
                (
                    SELECT origine_calque_id FROM atelier.referentiel_spatial rs WHERE rs.espace_id = e.id
                ) AS origine_calque_id
            FROM atelier.espace e
            WHERE e.kind = 'libre'
            ORDER BY e.created_at NULLS LAST, e.id
            """
        ).fetchall()

        # Sources orphelines : source sans calque dans aucun plan de l'espace
        orphan_sources = connection.execute(
            """
            SELECT s.id, s.espace_id, s.nom, s.empreinte_sha256
            FROM atelier.source_image s
            JOIN atelier.espace e ON e.id = s.espace_id AND e.kind = 'libre'
            WHERE NOT EXISTS (
                SELECT 1
                FROM atelier.calque c
                JOIN atelier.plan_revision r ON r.id = c.plan_revision_id
                JOIN atelier.plan p ON p.id = r.plan_id
                WHERE c.source_id = s.id AND p.espace_id = s.espace_id
            )
            ORDER BY s.espace_id, s.id
            """
        ).fetchall()

        payload = {
            "lecture_seule": True,
            "total_libres": len(rows),
            "espaces": [],
            "limites_diagnostic": [
                "Aucune colonne n'indique l'origine (création manuelle vs import échoué).",
                "Un plan à 0 calque peut être volontaire ou issu d'un import partiel historique.",
                "Les dates proches d'échecs d'import sont un indice, pas une preuve.",
            ],
            "sources_sans_calque": [
                {
                    "source_id": int(row["id"]),
                    "espace_id": int(row["espace_id"]),
                    "nom": row["nom"],
                    "empreinte": row["empreinte_sha256"],
                }
                for row in orphan_sources
            ],
        }
        for row in rows:
            calques = int(row["calques_brouillon"] or 0)
            sources = int(row["sources"] or 0)
            created = row["created_at"]
            classification = "plan_libre_normal"
            indices = []
            if calques == 0 and sources == 0:
                classification = "plan_vide"
                indices.append("Aucun calque ni source — création vide possible ou import avorté après série 4.")
            elif calques == 0 and sources > 0:
                classification = "espace_incomplet"
                indices.append("Sources présentes sans calque brouillon — état incohérent potentiel.")
            elif calques > 0:
                classification = "plan_libre_normal"
            payload["espaces"].append(
                {
                    "espace_id": int(row["id"]),
                    "nom": row["nom"],
                    "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
                    "created_by": row["created_by"],
                    "plans": int(row["plans"] or 0),
                    "calques_brouillon": calques,
                    "sources": sources,
                    "referentiel_etat": row["referentiel_etat"],
                    "origine_calque_id": None
                    if row["origine_calque_id"] is None
                    else int(row["origine_calque_id"]),
                    "classification": classification,
                    "indices": indices,
                }
            )
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"written": str(OUT), "total": payload["total_libres"]}, ensure_ascii=False))
    finally:
        connection.close()


if __name__ == "__main__":
    main()
