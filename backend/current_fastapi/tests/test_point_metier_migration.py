"""Application de 0028 sur une copie PostgreSQL isolée."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest

BACKEND = Path(__file__).resolve().parents[1]
DATABASE = "ralab5_beta_tmp_point_metier"


def _url() -> str:
    from tests.postgres_isolation import disposable_sqlalchemy_url

    raw = disposable_sqlalchemy_url(DATABASE)
    return raw.replace("postgresql+psycopg://", "postgresql://", 1)


def _assert_isolated(connection) -> None:
    name = connection.execute("SELECT current_database()").fetchone()[0]
    if name != DATABASE or name in {"ralab5_beta", "ralab5_beta_test"}:
        raise RuntimeError(f"Migration de test refusée sur {name}.")


def test_0028_sapplique_sans_renumeroter_et_reste_unique(monkeypatch):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de tests PostgreSQL non configurée")
    from tests.postgres_isolation import _admin

    with _admin("postgres") as connection:
        connection.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (DATABASE,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{DATABASE}"')
    url = _url()
    with psycopg.connect(url) as connection:
        _assert_isolated(connection)
        connection.execute(
            """
            INSERT INTO core.affaires_rst (reference, date_ouverture)
            VALUES ('2026-RA-M028', '2026-02-01')
            """
        )
        affaire = connection.execute(
            "SELECT id FROM core.affaires_rst WHERE reference = '2026-RA-M028'"
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO core.demandes (reference, affaire_rst_id, date_reception)
            VALUES ('2026-SP-D0028', %s, '2026-02-01')
            """,
            (affaire,),
        )
        demande = connection.execute(
            "SELECT id FROM core.demandes WHERE reference = '2026-SP-D0028'"
        ).fetchone()[0]
        payload = json.dumps({
            "points": [
                {"id": 1, "point_no": "P01"},
                {"id": 3, "point_no": "P03"},
                {"id": 3, "point_no": "P03"},
            ]
        })
        connection.execute(
            """
            INSERT INTO core.feuilles_terrain (reference, demande_id, code_feuille, resultats_json)
            VALUES ('2026-SP-PLD0028', %s, 'PLD', %s)
            """,
            (demande, payload),
        )
        before = connection.execute(
            "SELECT resultats_json::text FROM core.feuilles_terrain WHERE reference = '2026-SP-PLD0028'"
        ).fetchone()[0]
        connection.commit()

    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = url
    env.pop("RALAB_ALLOW_DEV_DATABASE", None)
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "heads"],
        cwd=BACKEND,
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr[-800:])

    with psycopg.connect(url) as connection:
        _assert_isolated(connection)
        versions = [row[0] for row in connection.execute("SELECT version_num FROM public.alembic_version")]
        assert versions == ["0028_core_point_metier"]
        after = connection.execute(
            "SELECT resultats_json::text FROM core.feuilles_terrain WHERE reference = '2026-SP-PLD0028'"
        ).fetchone()[0]
        assert after == before
        current = connection.execute(
            """
            SELECT dernier_numero FROM core.numerotation_point_metier
            WHERE affaire_id = %s AND methode = 'PLD'
            """,
            (affaire,),
        ).fetchone()[0]
        assert int(current) == 3

    def take_one():
        with psycopg.connect(url) as connection:
            _assert_isolated(connection)
            row = connection.execute(
                """
                INSERT INTO core.numerotation_point_metier (affaire_id, methode, dernier_numero)
                VALUES (%s, 'PLD', 1)
                ON CONFLICT (affaire_id, methode)
                DO UPDATE SET dernier_numero = core.numerotation_point_metier.dernier_numero + 1
                RETURNING dernier_numero
                """,
                (affaire,),
            ).fetchone()
            connection.commit()
            return int(row[0])

    with ThreadPoolExecutor(max_workers=2) as pool:
        issued = list(pool.map(lambda _item: take_one(), (1, 2)))
    assert sorted(issued) == [4, 5]
