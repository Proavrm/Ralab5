"""Suppression définitive des tables PMT historiques.

Revision ID: 0013_drop_legacy_pmt_tables
Revises: 0012_qsse_sync_registers
Create Date: 2026-11-28

Le support opérationnel du PMT est core.feuilles_terrain.
Le retour arrière est la sauvegarde vérifiée, pas une reconstruction vide.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0013_drop_legacy_pmt_tables"
down_revision: str | Sequence[str] | None = "0012_qsse_sync_registers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LEGACY_TABLES = (
    "pmt_reports",
    "pmt_essais_points",
    "pmt_essais",
    "pmt_campaign_interventions",
    "pmt_campaigns",
)


def upgrade() -> None:
    names = ", ".join(f"'{name}'" for name in _LEGACY_TABLES)
    op.execute(
        f"""
        DO $$
        DECLARE
            extra text;
        BEGIN
            SELECT string_agg(
                n.nspname || '.' || c.relname || ' (' || con.conname || ')',
                ', ' ORDER BY n.nspname, c.relname
            )
            INTO extra
            FROM pg_constraint con
            JOIN pg_class c ON c.oid = con.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_class ref ON ref.oid = con.confrelid
            JOIN pg_namespace rn ON rn.oid = ref.relnamespace
            WHERE con.contype = 'f'
              AND rn.nspname = 'core'
              AND ref.relname IN ({names})
              AND c.relname NOT IN ({names});
            IF extra IS NOT NULL THEN
                RAISE EXCEPTION 'Dépendance inattendue vers les tables PMT historiques: %', extra;
            END IF;

            SELECT string_agg(n.nspname || '.' || c.relname, ', ' ORDER BY n.nspname, c.relname)
            INTO extra
            FROM pg_depend d
            JOIN pg_rewrite r ON r.oid = d.objid
            JOIN pg_class c ON c.oid = r.ev_class
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_class t ON t.oid = d.refobjid
            JOIN pg_namespace tn ON tn.oid = t.relnamespace
            WHERE tn.nspname = 'core'
              AND t.relname IN ({names})
              AND c.oid <> t.oid
              AND c.relkind IN ('v', 'm');
            IF extra IS NOT NULL THEN
                RAISE EXCEPTION 'Vue inattendue sur les tables PMT historiques: %', extra;
            END IF;
        END $$;
        """
    )
    for name in _LEGACY_TABLES:
        op.execute(f'DROP TABLE IF EXISTS core.{name}')


def downgrade() -> None:
    raise RuntimeError(
        "0013_drop_legacy_pmt_tables est irréversible. "
        "Restaurer la sauvegarde vérifiée, sans reconstruire des tables historiques vides."
    )
