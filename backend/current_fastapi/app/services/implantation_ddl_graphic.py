"""Propriétés graphiques additives des points et des restitutions.

Les colonnes nouvelles ont des défauts qui reproduisent le rendu historique.
Les coordonnées, identifiants, états et associations ne sont pas modifiés.
"""

SYMBOLS = (
    "cercle",
    "cercle_vide",
    "carre",
    "triangle",
    "losange",
    "croix_droite",
    "croix",
    "cible",
    "etoile",
    "hexagone",
    "sondage",
    "carottage",
    "portance",
    "penetrometre",
    "prelevement",
    "nivellement",
    "deflexion",
    "repere",
    "observation",
    "localisation",
)

POSITIONS = (
    "nord",
    "nord-est",
    "est",
    "sud-est",
    "sud",
    "sud-ouest",
    "ouest",
    "nord-ouest",
)

_SYMBOL_SQL = ", ".join(f"'{item}'" for item in SYMBOLS)
_POSITION_SQL = ", ".join(f"'{item}'" for item in POSITIONS)


def _statements(table: str, prefix: str) -> tuple[str, ...]:
    columns = (
        ("remplissage", "boolean"),
        ("couleur_contour", "text"),
        ("couleur_remplissage", "text"),
        ("couleur_texte", "text"),
        ("taille", "numeric NOT NULL DEFAULT 16"),
        ("epaisseur", "numeric NOT NULL DEFAULT 2"),
        ("rotation", "numeric NOT NULL DEFAULT 0"),
        ("libelle_visible", "boolean NOT NULL DEFAULT true"),
        ("taille_texte", "numeric NOT NULL DEFAULT 11"),
        ("position_libelle", "text NOT NULL DEFAULT 'est'"),
        ("decalage_libelle", "numeric NOT NULL DEFAULT 4"),
        ("rotation_texte", "numeric NOT NULL DEFAULT 0"),
        ("taille_rapport", "numeric"),
        ("epaisseur_rapport", "numeric"),
        ("taille_texte_rapport", "numeric"),
        ("decalage_libelle_rapport", "numeric"),
    )
    statements = [
        f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {typedef}"
        for name, typedef in columns
    ]
    checks = (
        (f"{prefix}_symbole", f"symbole IN ({_SYMBOL_SQL})"),
        (f"{prefix}_couleur_contour", "couleur_contour IS NULL OR couleur_contour ~ '^#[0-9A-Fa-f]{6}$'"),
        (f"{prefix}_couleur_remplissage", "couleur_remplissage IS NULL OR couleur_remplissage ~ '^#[0-9A-Fa-f]{6}$'"),
        (f"{prefix}_couleur_texte", "couleur_texte IS NULL OR couleur_texte ~ '^#[0-9A-Fa-f]{6}$'"),
        (f"{prefix}_taille", "taille BETWEEN 8 AND 48"),
        (f"{prefix}_epaisseur", "epaisseur BETWEEN 1 AND 4"),
        (f"{prefix}_rotation", "rotation BETWEEN -180 AND 180"),
        (f"{prefix}_taille_texte", "taille_texte BETWEEN 8 AND 24"),
        (f"{prefix}_position_libelle", f"position_libelle IN ({_POSITION_SQL})"),
        (f"{prefix}_decalage_libelle", "decalage_libelle BETWEEN 0 AND 24"),
        (f"{prefix}_rotation_texte", "rotation_texte BETWEEN -180 AND 180"),
        (f"{prefix}_taille_rapport", "taille_rapport IS NULL OR (taille_rapport > 0 AND taille_rapport <= 40)"),
        (f"{prefix}_epaisseur_rapport", "epaisseur_rapport IS NULL OR (epaisseur_rapport > 0 AND epaisseur_rapport <= 2)"),
        (f"{prefix}_taille_texte_rapport", "taille_texte_rapport IS NULL OR (taille_texte_rapport >= 4 AND taille_texte_rapport <= 24)"),
        (f"{prefix}_decalage_libelle_rapport", "decalage_libelle_rapport IS NULL OR (decalage_libelle_rapport >= 0 AND decalage_libelle_rapport <= 20)"),
    )
    for name, expression in checks:
        statements.append(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
        statements.append(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({expression})")
    return tuple(statements)


GRAPHIC_STATEMENTS = (
    *_statements("implantation.point", "point"),
    *_statements("implantation.restitution_point", "restitution_point"),
)
