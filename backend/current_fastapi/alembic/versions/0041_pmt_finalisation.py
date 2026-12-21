"""Finalisation relationnelle de la méthodologie PMT.

Parent : 0040_pmt_relationnel.
Une feuille PMT correspond à une surface. Les opérateurs et les équipements
sont des associations de feuille. Les colonnes JSONB devenues inutiles sont
retirées après transfert vers les colonnes typées.
Les révisions documentaires figées ne sont pas réécrites.
"""
from collections.abc import Sequence

import json

from alembic import op
from sqlalchemy import text

revision: str = "0041_pmt_finalisation"
down_revision: str | Sequence[str] | None = "0040_pmt_relationnel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _column_exists(connection, column: str) -> bool:
    row = connection.execute(
        text(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = 'pmt_fiche' AND column_name = :column
            """
        ),
        {"column": column},
    ).fetchone()
    return row is not None


def _numeric_json(expression: str) -> str:
    return f"NULLIF(replace(btrim({expression}), ',', '.'), '')::numeric"


def _transfer_jsonb(connection) -> None:
    if not _column_exists(connection, "criteres"):
        return
    connection.execute(
        text(
            f"""
            UPDATE core.pmt_fiche SET
                individuel_actif = COALESCE((criteres->'individuel'->>'actif') IN ('true', 't', '1'), individuel_actif),
                individuel_pmt_min_mm = COALESCE({_numeric_json("criteres->'individuel'->>'pmt_min_mm'")}, individuel_pmt_min_mm),
                individuel_source = COALESCE(NULLIF(criteres->'individuel'->>'source', ''), individuel_source),
                individuel_reference = COALESCE(NULLIF(criteres->'individuel'->>'reference', ''), individuel_reference),
                moyenne_actif = COALESCE((criteres->'moyenne'->>'actif') IN ('true', 't', '1'), moyenne_actif),
                moyenne_pmt_moyenne_min_mm = COALESCE({_numeric_json("criteres->'moyenne'->>'pmt_moyenne_min_mm'")}, moyenne_pmt_moyenne_min_mm),
                moyenne_source = COALESCE(NULLIF(criteres->'moyenne'->>'source', ''), moyenne_source),
                moyenne_reference = COALESCE(NULLIF(criteres->'moyenne'->>'reference', ''), moyenne_reference),
                statistique_actif = COALESCE((criteres->'statistique'->>'actif') IN ('true', 't', '1'), statistique_actif),
                statistique_seuil_pmt_mm = COALESCE({_numeric_json("criteres->'statistique'->>'seuil_pmt_mm'")}, statistique_seuil_pmt_mm),
                statistique_proportion_min_pct = COALESCE({_numeric_json("criteres->'statistique'->>'proportion_min_pct'")}, statistique_proportion_min_pct),
                statistique_source = COALESCE(NULLIF(criteres->'statistique'->>'source', ''), statistique_source),
                statistique_reference = COALESCE(NULLIF(criteres->'statistique'->>'reference', ''), statistique_reference)
            WHERE criteres IS NOT NULL AND criteres <> '{{}}'::jsonb
            """
        )
    )
    if _column_exists(connection, "positions_prevues"):
        connection.execute(
            text(
                """
                UPDATE core.pmt_fiche SET
                    position_prevue_g = position_prevue_g OR positions_prevues @> '["G"]'::jsonb,
                    position_prevue_a = position_prevue_a OR positions_prevues @> '["A"]'::jsonb,
                    position_prevue_d = position_prevue_d OR positions_prevues @> '["D"]'::jsonb
                WHERE positions_prevues IS NOT NULL AND positions_prevues <> '[]'::jsonb
                """
            )
        )
    if _column_exists(connection, "ftp_lien"):
        connection.execute(
            text(
                """
                UPDATE core.pmt_fiche SET
                    ftp_produit_id = COALESCE(ftp_produit_id, NULLIF(ftp_lien->>'produit_id', '')::bigint),
                    ftp_version_id = COALESCE(ftp_version_id, NULLIF(ftp_lien->>'version_id', '')::bigint),
                    ftp_identifiant = COALESCE(NULLIF(ftp_identifiant, ''), ftp_lien->>'identifiant', ''),
                    ftp_version = COALESCE(NULLIF(ftp_version, ''), ftp_lien->>'version', ''),
                    ftp_designation = COALESCE(NULLIF(ftp_designation, ''), ftp_lien->>'designation', '')
                WHERE ftp_lien IS NOT NULL
                """
            )
        )


def _merge_visual(description: object, constat_description: object, etat: object, anomalies: object) -> str:
    parts: list[str] = []
    for value in (description, constat_description, etat, anomalies):
        for line in str(value or "").splitlines():
            text_value = line.strip()
            if text_value and text_value not in parts:
                parts.append(text_value)
    return "\n".join(parts)


def _archive_historical_stats(connection) -> None:
    if not _column_exists(connection, "statistiques_historiques"):
        return
    rows = connection.execute(
        text(
            """
            SELECT f.feuille_id, f.statistiques_historiques, ft.resultats_json
            FROM core.pmt_fiche f
            JOIN core.feuilles_terrain ft ON ft.id = f.feuille_id
            WHERE f.statistiques_historiques IS NOT NULL
            """
        )
    ).fetchall()
    for row in rows:
        stats = row[1]
        if isinstance(stats, str):
            try:
                stats = json.loads(stats)
            except json.JSONDecodeError:
                stats = {}
        if not stats:
            continue
        try:
            payload = json.loads(row[2] or "{}")
        except json.JSONDecodeError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        provenance = meta.get("provenance") if isinstance(meta.get("provenance"), dict) else {}
        if not isinstance(provenance.get("statistiques_historiques"), dict):
            provenance["statistiques_historiques"] = stats if isinstance(stats, dict) else {}
        meta["provenance"] = provenance
        if not isinstance(meta.get("synthese_source"), dict):
            meta["synthese_source"] = stats if isinstance(stats, dict) else {}
        payload["meta"] = meta
        connection.execute(
            text("UPDATE core.feuilles_terrain SET resultats_json = :payload WHERE id = :feuille_id"),
            {"payload": json.dumps(payload, ensure_ascii=False), "feuille_id": int(row[0])},
        )


def _close_recipe_columns(connection) -> None:
    if _column_exists(connection, "criteria_pmt_min"):
        connection.execute(
            text(
                f"""
                UPDATE core.pmt_fiche SET
                    individuel_pmt_min_mm = COALESCE(
                        individuel_pmt_min_mm,
                        {_numeric_json("criteria_pmt_min")}
                    )
                WHERE NULLIF(btrim(criteria_pmt_min), '') IS NOT NULL
                """
            )
        )
    if _column_exists(connection, "constat_description") or _column_exists(connection, "constat_etat_apparent"):
        description_col = "constat_description" if _column_exists(connection, "constat_description") else "''"
        etat_col = "constat_etat_apparent" if _column_exists(connection, "constat_etat_apparent") else "''"
        anomalies_col = "constat_anomalies" if _column_exists(connection, "constat_anomalies") else "''"
        rows = connection.execute(
            text(
                f"""
                SELECT feuille_id, description_visuelle,
                       COALESCE({description_col}, ''),
                       COALESCE({etat_col}, ''),
                       COALESCE({anomalies_col}, '')
                FROM core.pmt_fiche
                """
            )
        ).fetchall()
        for row in rows:
            merged = _merge_visual(row[1], row[2], row[3], row[4])
            if merged != str(row[1] or "").strip():
                connection.execute(
                    text("UPDATE core.pmt_fiche SET description_visuelle = :description WHERE feuille_id = :feuille_id"),
                    {"description": merged, "feuille_id": int(row[0])},
                )
    connection.execute(
        text(
            """
            UPDATE core.pmt_fiche f
            SET individuel_pmt_min_mm = 0.4
            FROM core.feuilles_terrain ft
            WHERE ft.id = f.feuille_id
              AND ft.reference = '2026-SP-PMT0003'
              AND f.individuel_pmt_min_mm = 4
            """
        )
    )


def upgrade() -> None:
    from app.services.pmt_relational_ddl import (
        PMT_CLOSURE_DROP_STATEMENTS,
        PMT_FINALISATION_STATEMENTS,
        PMT_JSONB_DROP_STATEMENTS,
    )

    for statement in PMT_FINALISATION_STATEMENTS:
        op.execute(statement)
    connection = op.get_bind()
    _transfer_jsonb(connection)
    _archive_historical_stats(connection)
    from app.services.pmt_relational_ddl import PMT_FK_STATEMENTS

    for statement in PMT_FK_STATEMENTS:
        op.execute(statement)
    _close_recipe_columns(connection)
    for statement in PMT_JSONB_DROP_STATEMENTS:
        op.execute(statement)
    for statement in PMT_CLOSURE_DROP_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait la persistance PMT finalisée. "
        "Restaurer la sauvegarde locale."
    )
