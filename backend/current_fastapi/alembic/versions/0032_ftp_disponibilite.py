"""Disponibilité d'une FTP publiée, distincte de son retrait.

Révision additive. Elle part de 0031_ftp_rattachement et reste une tête
distincte de 0018_signature_pin, 0028_core_point_metier et 0029_impl_spatial.

Le statut de la version n'est pas réécrit. Une FTP suspendue reste publiée
et figée ; elle n'est plus proposée aux modules consommateurs.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0032_ftp_disponibilite"
down_revision: str | Sequence[str] | None = "0031_ftp_rattachement"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE referentiel.version_technique
            ADD COLUMN IF NOT EXISTS disponibilite text NOT NULL DEFAULT 'disponible'
        """
    )
    op.execute(
        """
        ALTER TABLE referentiel.version_technique
            DROP CONSTRAINT IF EXISTS version_technique_disponibilite_chk
        """
    )
    op.execute(
        """
        ALTER TABLE referentiel.version_technique
            ADD CONSTRAINT version_technique_disponibilite_chk
            CHECK (disponibilite IN ('disponible', 'suspendue'))
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION referentiel.controler_version_technique()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = referentiel, pg_catalog
        AS $$
        DECLARE
            produit_formulation bigint;
            ancien jsonb;
            nouveau jsonb;
        BEGIN
            IF NEW.formulation_id IS NOT NULL THEN
                SELECT produit_id INTO produit_formulation
                FROM referentiel.formulation WHERE id = NEW.formulation_id;
                IF produit_formulation IS DISTINCT FROM NEW.produit_id THEN
                    RAISE EXCEPTION 'formulation hors produit';
                END IF;
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.statut IN ('publiee', 'archivee') THEN
                    PERFORM referentiel.verifier_publication(NEW.id, NEW.publiee_par, NEW.date_publication);
                END IF;
                RETURN NEW;
            END IF;
            IF OLD.statut IN ('publiee', 'archivee') THEN
                IF OLD.statut = 'publiee' AND NEW.statut = 'archivee' THEN
                    ancien := to_jsonb(OLD) - 'statut';
                    nouveau := to_jsonb(NEW) - 'statut';
                    IF ancien = nouveau THEN
                        RETURN NEW;
                    END IF;
                END IF;
                IF OLD.statut = NEW.statut THEN
                    ancien := to_jsonb(OLD) - 'disponibilite';
                    nouveau := to_jsonb(NEW) - 'disponibilite';
                    IF ancien = nouveau THEN
                        RETURN NEW;
                    END IF;
                END IF;
                RAISE EXCEPTION 'version figee';
            END IF;
            IF NEW.statut = 'publiee' AND OLD.statut IS DISTINCT FROM 'publiee' THEN
                PERFORM referentiel.verifier_publication(NEW.id, NEW.publiee_par, NEW.date_publication);
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "0032_ftp_disponibilite ne s'annule pas. Restaurer la sauvegarde locale."
    )
