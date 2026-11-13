"""Estrutura Alembic numa base vazia, comparada em leitura com a Beta."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

from app.services.install_reference_seed import seed_install_reference
from tests.postgres_isolation import _admin, preserved_test_url

NAME = "ralab5_beta_tmp_install_empty"
SCHEMAS = ("core", "qsse", "security", "reference")
QUERIES = {
    "tables": """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_schema = ANY(%s) AND table_type = 'BASE TABLE'
    """,
    "columns": """
        SELECT c.table_schema, c.table_name, c.column_name, c.udt_name, c.is_nullable
        FROM information_schema.columns c
        JOIN information_schema.tables t
          ON t.table_schema = c.table_schema AND t.table_name = c.table_name
        WHERE t.table_type = 'BASE TABLE' AND c.table_schema = ANY(%s)
    """,
    "indexes": """
        SELECT schemaname, indexname FROM pg_indexes WHERE schemaname = ANY(%s)
    """,
    "sequences": """
        SELECT n.nspname, c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind = 'S' AND n.nspname = ANY(%s)
    """,
    "constraints": """
        SELECT n.nspname, cl.relname, con.conname, con.contype
        FROM pg_constraint con
        JOIN pg_class cl ON cl.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = cl.relnamespace
        WHERE n.nspname = ANY(%s)
    """,
    "views": """
        SELECT table_schema, table_name
        FROM information_schema.views
        WHERE table_schema = ANY(%s)
    """,
}


def _native(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _recreate() -> str:
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (NAME,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{NAME}"')
        connection.execute(f'CREATE DATABASE "{NAME}" OWNER ralab5_beta')
    return preserved_test_url().replace("/ralab5_beta_test", f"/{NAME}", 1)


def _drop() -> None:
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (NAME,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{NAME}"')


def _alembic(url: str) -> None:
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = url
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stderr or completed.stdout)


def _rows(connection, sql: str) -> set[tuple]:
    return {tuple(row) for row in connection.execute(sql, (list(SCHEMAS),)).fetchall()}


def test_empty_database_matches_beta_structure_and_seed_keeps_existing_labels():
    url = _recreate()
    try:
        _alembic(url)
        with psycopg.connect(_native(url)) as empty, _admin("ralab5_beta") as beta:
            differences = []
            for label, sql in QUERIES.items():
                created = _rows(empty, sql)
                current = _rows(beta, sql)
                missing = sorted(current - created)
                extra = sorted(created - current)
                if missing or extra:
                    differences.append(f"{label} missing={missing[:8]} extra={extra[:8]}")
            assert not differences, differences
            counts = seed_install_reference(empty)
        assert counts["users"] == 0
        assert counts["affaires"] == 0
        assert counts["employment_levels"] >= 1
        assert counts["familles"] >= 1
        with psycopg.connect(_native(url)) as connection:
            connection.execute(
                "UPDATE core.qualite_norme_familles SET label = %s WHERE code = %s",
                ("Libellé conservé", "beton"),
            )
            connection.commit()
            again = seed_install_reference(connection)
            label = connection.execute(
                "SELECT label FROM core.qualite_norme_familles WHERE code = %s",
                ("beton",),
            ).fetchone()[0]
        assert label == "Libellé conservé"
        assert again["users"] == 0
        assert again["affaires"] == 0
    finally:
        _drop()


def test_seed_refuses_the_operational_beta():
    from app.services.install_reference_seed import accept_seed_database

    accept_seed_database("ralab5")
    accept_seed_database("ralab5_beta_tmp_install_empty")
    with pytest.raises(RuntimeError):
        accept_seed_database("ralab5_beta")
    with pytest.raises(RuntimeError):
        accept_seed_database("ralab5_beta_test")


def test_production_document_roots_do_not_use_windows_paths(tmp_path, monkeypatch):
    from app.services.affaire_dossier_service import AffaireDossierService
    from app.services.demande_folder_service import DemandeFolderService

    monkeypatch.setenv("RALAB_DB_PURPOSE", "production")
    monkeypatch.setenv("RALAB_AFFAIRES_ROOT", str(tmp_path / "affaires"))
    monkeypatch.setenv("RALAB_DEMANDES_ROOT", str(tmp_path / "demandes"))
    affaires = AffaireDossierService().get_root()
    demandes = DemandeFolderService().get_root()
    assert affaires == tmp_path / "affaires"
    assert demandes == tmp_path / "demandes"
    assert affaires.is_dir() and demandes.is_dir()


def windows_path_census() -> list[tuple[str, int]]:
    """Conta caminhos Windows na Beta. Não altera linhas nem imprime os caminhos."""
    found = []
    with _admin("ralab5_beta") as connection:
        columns = connection.execute(
            """
            SELECT table_schema, table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = ANY(%s)
              AND data_type IN ('text', 'character varying')
              AND (
                    column_name ILIKE '%%path%%'
                    OR column_name ILIKE '%%location%%'
                    OR column_name ILIKE '%%fichier%%'
                    OR column_name ILIKE '%%file%%'
                    OR column_name = 'url'
              )
            ORDER BY 1, 2, 3
            """,
            (list(SCHEMAS),),
        ).fetchall()
        for schema, table, column in columns:
            count = connection.execute(
                f'SELECT COUNT(*) FROM "{schema}"."{table}" '
                f'WHERE "{column}" ~ %s OR LEFT("{column}", 2) = %s',
                (r"^[A-Za-z]:", "\\\\"),
            ).fetchone()[0]
            if count:
                found.append((f"{schema}.{table}.{column}", count))
    return found


if __name__ == "__main__":
    found = windows_path_census()
    print(f"columns={len(found)} rows={sum(count for _, count in found)}")
    for name, count in found:
        print(f"{count} {name}")
