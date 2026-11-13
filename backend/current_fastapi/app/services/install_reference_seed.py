"""Referenciais de instalação. Insere só o que falta e não copia a Beta.

Aceita a base de produção ralab5 ou uma base descartável ralab5_beta_tmp_*.
Recusa ralab5_beta e ralab5_beta_test. Não cria utilizadores.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import psycopg

from app.core.database import DEFAULT_LAB_GEO_SEED, DEFAULT_LABS
from app.repositories.campaign_type_catalog_repository import DEFAULT_CAMPAIGN_TYPE_CATALOG
from app.repositories.competency_repository import COMPETENCY_LEVELS
from app.repositories.intervention_type_catalog_repository import DEFAULT_INTERVENTION_TYPE_CATALOG
from app.repositories.org_repository import DEFAULT_AGENCES, DEFAULT_ORG_REGIONS
from app.repositories.security_repository import EMPLOYMENT_LEVELS
from app.services.norme_referentiel_migration import DOCUMENT_FAMILIES, NON_NORMATIVE_FAMILY_CODES

ROLES = (
    ("admin", "Administrateur"),
    ("labo", "Laboratoire"),
    ("etudes", "Études"),
    ("exploitation", "Exploitation"),
    ("consult", "Consultation"),
)
PERMISSIONS = (
    ("view_dashboard", "Voir le dashboard"),
    ("view_demandes", "Voir les demandes"),
    ("view_labo", "Voir le laboratoire"),
    ("view_planning", "Voir le planning"),
    ("view_etudes", "Voir les études"),
    ("view_tools", "Voir la zone outils"),
    ("view_settings", "Voir les paramètres"),
    ("manage_users", "Gérer les utilisateurs"),
    ("sharepoint_ro", "SharePoint lecture"),
    ("sharepoint_rw", "SharePoint lecture / écriture"),
)
ROLE_PERMISSIONS = (
    ("admin", "view_dashboard"),
    ("admin", "view_demandes"),
    ("admin", "view_labo"),
    ("admin", "view_planning"),
    ("admin", "view_etudes"),
    ("admin", "view_tools"),
    ("admin", "view_settings"),
    ("admin", "manage_users"),
    ("admin", "sharepoint_rw"),
    ("labo", "view_dashboard"),
    ("labo", "view_demandes"),
    ("labo", "view_labo"),
    ("labo", "view_planning"),
    ("labo", "sharepoint_rw"),
    ("etudes", "view_dashboard"),
    ("etudes", "view_demandes"),
    ("etudes", "view_planning"),
    ("etudes", "view_etudes"),
    ("etudes", "sharepoint_ro"),
    ("exploitation", "view_dashboard"),
    ("exploitation", "view_demandes"),
    ("exploitation", "view_planning"),
    ("exploitation", "view_etudes"),
    ("exploitation", "sharepoint_ro"),
    ("consult", "view_dashboard"),
    ("consult", "view_demandes"),
)
SHAREPOINT_CONTEXTS = (
    ("rst", "NGE-RaLab-RST", "RaLab", "/Documents/RST", 1),
    ("labo", "NGE-RaLab-Laboratoire", "RaLab", "/Documents/Laboratoire", 1),
    ("etudes", "NGE-RaLab-Etudes", "RaLab", "/Documents/Etudes", 1),
    ("consultation", "NGE-RaLab-Consultation", "RaLab", "/Documents/Consultation", 1),
)


def accept_seed_database(name: str) -> None:
    if name == "ralab5" or str(name).startswith("ralab5_beta_tmp_"):
        return
    raise RuntimeError(f"Semente recusada para a base {name}.")


def seed_install_reference(connection: psycopg.Connection) -> dict[str, int]:
    name = connection.execute("SELECT current_database()").fetchone()[0]
    accept_seed_database(name)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    non_normative = set(NON_NORMATIVE_FAMILY_CODES)
    cursor = connection.cursor()

    cursor.executemany(
        """
        INSERT INTO security.employment_levels (employment_level_code, label, sort_order)
        VALUES (%s, %s, %s)
        ON CONFLICT (employment_level_code) DO NOTHING
        """,
        list(EMPLOYMENT_LEVELS),
    )
    cursor.executemany(
        """
        INSERT INTO security.competency_levels (level_code, sort_order, label, description)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (level_code) DO NOTHING
        """,
        list(COMPETENCY_LEVELS),
    )
    cursor.executemany(
        """
        INSERT INTO security.roles (role_code, label)
        VALUES (%s, %s)
        ON CONFLICT (role_code) DO NOTHING
        """,
        list(ROLES),
    )
    cursor.executemany(
        """
        INSERT INTO security.permissions (permission_code, label)
        VALUES (%s, %s)
        ON CONFLICT (permission_code) DO NOTHING
        """,
        list(PERMISSIONS),
    )
    cursor.executemany(
        """
        INSERT INTO security.role_permissions (role_code, permission_code)
        VALUES (%s, %s)
        ON CONFLICT (role_code, permission_code) DO NOTHING
        """,
        list(ROLE_PERMISSIONS),
    )
    cursor.executemany(
        """
        INSERT INTO security.sharepoint_contexts
            (service_code, site_name, library_name, base_path, is_active)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (service_code) DO NOTHING
        """,
        list(SHAREPOINT_CONTEXTS),
    )
    cursor.executemany(
        """
        INSERT INTO core.org_regions (code, label, actif)
        VALUES (%s, %s, 1)
        ON CONFLICT (code) DO NOTHING
        """,
        list(DEFAULT_ORG_REGIONS),
    )
    cursor.executemany(
        """
        INSERT INTO core.agences (code, label, region_code, actif)
        VALUES (%s, %s, %s, 1)
        ON CONFLICT (code) DO NOTHING
        """,
        list(DEFAULT_AGENCES),
    )
    labs = []
    for code, nom, region, agence in DEFAULT_LABS:
        geo = DEFAULT_LAB_GEO_SEED.get(code, {})
        labs.append(
            (
                code,
                nom,
                region,
                agence,
                geo.get("address", ""),
                geo.get("report_header", ""),
                geo.get("lat"),
                geo.get("lon"),
            )
        )
    cursor.executemany(
        """
        INSERT INTO core.laboratoires
            (code, nom, region, agence_code, address, report_header, lat, lon, actif)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)
        ON CONFLICT (code) DO NOTHING
        """,
        labs,
    )
    cursor.executemany(
        """
        INSERT INTO core.qualite_norme_familles
            (code, label, parent_code, sort_order, normative)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        [
            (code, label, parent, order, 0 if code in non_normative else 1)
            for code, label, parent, order in DOCUMENT_FAMILIES
        ],
    )
    cursor.executemany(
        """
        INSERT INTO core.campaign_type_catalog
            (code, label, description, category, sort_order, is_active, is_system, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, 1, 1, %s, %s)
        ON CONFLICT (code) DO NOTHING
        """,
        [
            (
                item["code"],
                item["label"],
                item["description"],
                item["category"],
                item["sort_order"],
                now,
                now,
            )
            for item in DEFAULT_CAMPAIGN_TYPE_CATALOG
        ],
    )
    cursor.executemany(
        """
        INSERT INTO core.intervention_type_catalog
            (code, label, description, category, sort_order, is_active, is_system, created_at, updated_at)
        VALUES (%s, %s, %s, %s, %s, 1, 1, %s, %s)
        ON CONFLICT (label) DO NOTHING
        """,
        [
            (
                item["code"],
                item["label"],
                item["description"],
                item["category"],
                item["sort_order"],
                now,
                now,
            )
            for item in DEFAULT_INTERVENTION_TYPE_CATALOG
        ],
    )
    connection.commit()
    return {
        "employment_levels": connection.execute("SELECT COUNT(*) FROM security.employment_levels").fetchone()[0],
        "familles": connection.execute("SELECT COUNT(*) FROM core.qualite_norme_familles").fetchone()[0],
        "users": connection.execute("SELECT COUNT(*) FROM security.users").fetchone()[0],
        "affaires": connection.execute("SELECT COUNT(*) FROM core.affaires_rst").fetchone()[0],
    }


def main() -> None:
    url = os.environ.get("RALAB_DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("RALAB_DATABASE_URL é obrigatório para a semente.")
    if url.startswith("sqlite"):
        raise SystemExit("A semente de instalação recusa SQLite.")
    native = url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(native) as connection:
        counts = seed_install_reference(connection)
    print(
        "employment_levels={employment_levels} familles={familles} users={users} affaires={affaires}".format(
            **counts
        )
    )
    if counts["users"] != 0 or counts["affaires"] != 0:
        raise SystemExit("A semente escreveu dados operacionais.")
    if counts["employment_levels"] < 1 or counts["familles"] < 1:
        raise SystemExit("A semente não criou os referenciais mínimos.")


if __name__ == "__main__":
    main()
