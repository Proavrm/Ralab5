"""Finalisation relationnelle de la méthodologie PMT.

Parent : 0040_pmt_relationnel.
Une feuille PMT correspond à une surface. Les opérateurs et les équipements
sont des associations de feuille. Les colonnes JSONB devenues inutiles sont
retirées après transfert vers les colonnes typées.
Les révisions documentaires figées ne sont pas réécrites.
"""
from collections.abc import Sequence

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
    if _column_exists(connection, "statistiques_historiques"):
        connection.execute(
            text(
                """
                UPDATE core.pmt_fiche SET
                    hist_nombre_mesures = COALESCE(NULLIF(statistiques_historiques->>'nombre_mesures', ''), NULLIF(statistiques_historiques->>'nombre_essais', ''), hist_nombre_mesures),
                    hist_pourcentage_conformes = COALESCE(NULLIF(statistiques_historiques->>'pourcentage_conformes', ''), NULLIF(statistiques_historiques->>'pourcentage_valeurs_conformes', ''), hist_pourcentage_conformes),
                    hist_profondeur_moyenne_mm = COALESCE(NULLIF(statistiques_historiques->>'profondeur_moyenne_mm', ''), NULLIF(statistiques_historiques->>'pmt_moyenne_mm', ''), hist_profondeur_moyenne_mm),
                    hist_interpretation = COALESCE(NULLIF(statistiques_historiques->>'interpretation', ''), hist_interpretation)
                WHERE statistiques_historiques IS NOT NULL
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


def upgrade() -> None:
    from app.services.pmt_relational_ddl import PMT_FINALISATION_STATEMENTS, PMT_JSONB_DROP_STATEMENTS

    for statement in PMT_FINALISATION_STATEMENTS:
        op.execute(statement)
    _transfer_jsonb(op.get_bind())
    from app.services.pmt_relational_ddl import PMT_FK_STATEMENTS

    for statement in PMT_FK_STATEMENTS:
        op.execute(statement)
    for statement in PMT_JSONB_DROP_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : il retirerait la persistance PMT finalisée. "
        "Restaurer la sauvegarde locale."
    )
