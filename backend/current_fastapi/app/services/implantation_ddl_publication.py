"""Nom et description des révisions publiées.

Les colonnes restent vides pour les publications déjà enregistrées.
Aucun nom n'est inventé. La géométrie, les identifiants et les
associations ne sont pas modifiés.
"""

PUBLICATION_NOM = """
ALTER TABLE implantation.revision
    ADD COLUMN IF NOT EXISTS nom text NOT NULL DEFAULT ''
"""

PUBLICATION_DESCRIPTION = """
ALTER TABLE implantation.revision
    ADD COLUMN IF NOT EXISTS description text NOT NULL DEFAULT ''
"""

PUBLICATION_STATEMENTS = (
    PUBLICATION_NOM,
    PUBLICATION_DESCRIPTION,
)
