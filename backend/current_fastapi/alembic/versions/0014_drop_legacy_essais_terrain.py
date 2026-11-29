"""Suppression définitive de core.essais_terrain.

Revision ID: 0014_drop_legacy_essais_terrain
Revises: 0013_drop_legacy_pmt_tables
Create Date: 2026-11-28

Le support opérationnel des essais de terrain est core.feuilles_terrain.
Le retour arrière est la sauvegarde vérifiée, pas une reconstruction vide.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0014_drop_legacy_essais_terrain"
down_revision: str | Sequence[str] | None = "0013_drop_legacy_pmt_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE
            extra text;
            table_exists boolean;
        BEGIN
            table_exists := to_regclass('core.essais_terrain') IS NOT NULL;

            SELECT string_agg(
                n.nspname || '.' || c.relname || ' (' || con.conname || ')',
                ', ' ORDER BY n.nspname, c.relname, con.conname
            )
            INTO extra
            FROM pg_constraint con
            JOIN pg_class c ON c.oid = con.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_class ref ON ref.oid = con.confrelid
            JOIN pg_namespace rn ON rn.oid = ref.relnamespace
            WHERE con.contype = 'f'
              AND rn.nspname = 'core'
              AND ref.relname = 'essais_terrain'
              AND NOT (n.nspname = 'core' AND c.relname = 'rapports' AND con.conname = 'fk_rapports_0');
            IF extra IS NOT NULL THEN
                RAISE EXCEPTION 'Dépendance inattendue vers core.essais_terrain: %', extra;
            END IF;

            IF table_exists THEN
                SELECT string_agg(n.nspname || '.' || c.relname, ', ' ORDER BY n.nspname, c.relname)
                INTO extra
                FROM pg_depend d
                JOIN pg_rewrite r ON r.oid = d.objid
                JOIN pg_class c ON c.oid = r.ev_class
                JOIN pg_namespace n ON n.oid = c.relnamespace
                JOIN pg_class t ON t.oid = d.refobjid
                JOIN pg_namespace tn ON tn.oid = t.relnamespace
                WHERE tn.nspname = 'core'
                  AND t.relname = 'essais_terrain'
                  AND c.oid <> t.oid
                  AND c.relkind IN ('v', 'm');
                IF extra IS NOT NULL THEN
                    RAISE EXCEPTION 'Vue inattendue sur core.essais_terrain: %', extra;
                END IF;
            END IF;

            IF EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'core'
                  AND table_name = 'rapports'
                  AND column_name = 'essai_terrain_id'
            ) THEN
                IF EXISTS (SELECT 1 FROM core.rapports WHERE essai_terrain_id IS NOT NULL) THEN
                    RAISE EXCEPTION 'core.rapports.essai_terrain_id contient encore un rattachement';
                END IF;
                ALTER TABLE core.rapports DROP CONSTRAINT IF EXISTS fk_rapports_0;
                ALTER TABLE core.rapports DROP COLUMN essai_terrain_id;
            END IF;

            IF table_exists THEN
                DROP TABLE core.essais_terrain;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "0014_drop_legacy_essais_terrain est irréversible. "
        "Restaurer la sauvegarde vérifiée backups/mc01-suppression-2026-11-28/"
        "ralab5_beta-avant-suppression-structures.dump, sans reconstruire la table historique."
    )
