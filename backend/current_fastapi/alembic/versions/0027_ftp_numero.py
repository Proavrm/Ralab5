"""Numéro interne permanent des FTP.

Révision additive. Elle part de 0025_ftp_catalogue_import et reste une tête
distincte de 0018_signature_pin et 0026_impl_rev_nom.

Le numéro principal est attribué une fois au produit. L'indice de révision
reste version_technique.numero : aucune seconde numérotation n'est créée
et aucune version publiée n'est modifiée.

Le retour arrière est refusé : restaurer la sauvegarde locale.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0027_ftp_numero"
down_revision: str | Sequence[str] | None = "0025_ftp_catalogue_import"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE SEQUENCE IF NOT EXISTS referentiel.ftp_numero AS integer
        """
    )
    op.execute(
        """
        ALTER TABLE referentiel.produit
            ADD COLUMN IF NOT EXISTS numero_ftp integer
        """
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id, row_number() OVER (ORDER BY id) AS n
            FROM referentiel.produit
            WHERE numero_ftp IS NULL
        )
        UPDATE referentiel.produit AS produit
        SET numero_ftp = ranked.n + COALESCE((SELECT MAX(numero_ftp) FROM referentiel.produit), 0)
        FROM ranked
        WHERE produit.id = ranked.id
        """
    )
    op.execute(
        """
        ALTER TABLE referentiel.produit
            ALTER COLUMN numero_ftp SET NOT NULL
        """
    )
    op.execute(
        """
        ALTER TABLE referentiel.produit
            ALTER COLUMN numero_ftp SET DEFAULT nextval('referentiel.ftp_numero')
        """
    )
    op.execute(
        """
        ALTER SEQUENCE referentiel.ftp_numero OWNED BY referentiel.produit.numero_ftp
        """
    )
    op.execute(
        """
        SELECT setval(
            'referentiel.ftp_numero',
            GREATEST(COALESCE((SELECT MAX(numero_ftp) FROM referentiel.produit), 1), 1),
            (SELECT EXISTS (SELECT 1 FROM referentiel.produit))
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'produit_numero_ftp_key'
            ) THEN
                ALTER TABLE referentiel.produit
                    ADD CONSTRAINT produit_numero_ftp_key UNIQUE (numero_ftp);
            END IF;
        END $$
        """
    )


def downgrade() -> None:
    raise RuntimeError(
        "Pas de downgrade Alembic : restaurer la sauvegarde locale "
        "si le numéro interne des FTP doit disparaître."
    )
