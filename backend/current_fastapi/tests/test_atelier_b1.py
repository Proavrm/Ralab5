"""Lot B1 : similitude V18.7, schéma atelier, migration Alembic sur une copie restaurée."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote_plus

import pytest

from app.services.atelier_ddl import ATELIER_STATEMENTS
from app.services.atelier_geometry import compute_calage, transform_group
from app.services.atelier_plans import _can_move

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic" / "versions" / "0037_atelier_plans_b1.py"
ENV_FILE = ROOT / ".env.postgres"
TMP_NAME = "ralab5_beta_tmp_atelier_b1"
RESTORE_NAME = "ralab5_beta_tmp_atelier_b1_mig"
RESULT = Path(
    r"C:\Users\marco\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-3835c4a7-eff0-5c3e-acbe-718b7abe00db\files\internal\atelier-b1-migration-result.json"
)
HISTORICAL = (
    "point", "restitution", "restitution_point", "plan_general", "calque",
    "referentiel", "representation", "revision", "groupe", "calage", "repere",
)


def test_similitude_v18_7():
    pairs = [
        {"a": {"x": 5, "y": 7}, "b": {"x": 0, "y": 0}},
        {"a": {"x": 15, "y": 7}, "b": {"x": 10, "y": 0}},
        {"a": {"x": 5, "y": 17}, "b": {"x": 0, "y": 10}},
    ]
    result = compute_calage(pairs)
    assert result["scale"] == pytest.approx(1)
    assert result["rotation"] == pytest.approx(0)
    assert result["x"] == pytest.approx(5)
    assert result["y"] == pytest.approx(7)
    assert result["rms"] == pytest.approx(0, abs=1e-9)


def test_deplacement_solidaire_et_protection():
    layers = [
        {"id": 1, "x": 0, "y": 0, "rotation": 0, "scale": 1, "composante": "c", "ancre": False, "validated": True, "locked": True},
        {"id": 2, "x": 10, "y": 0, "rotation": 0, "scale": 1, "composante": "c", "ancre": False, "validated": True, "locked": True},
    ]
    moved = transform_group(layers, 1, "x", 4)
    assert moved[0]["x"] == pytest.approx(4)
    assert moved[1]["x"] == pytest.approx(14)
    assert moved[0]["y"] == pytest.approx(0)
    assert _can_move(layers[0], layers, False) is True
    assert _can_move(layers[0], layers, True) is False
    anchored = [dict(layers[0], ancre=True), dict(layers[1])]
    assert _can_move(anchored[1], anchored, False) is False


def test_migration_figee_sans_service():
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'down_revision: str | Sequence[str] | None = "0029_impl_spatial"' in text
    lowered = text.lower()
    assert "from app.services.atelier_ddl" not in text
    assert "create schema atelier" in lowered
    assert "atelier.calque" in lowered
    assert "implantation." not in lowered
    assert "update implantation.point" not in lowered
    assert "delete from implantation" not in lowered
    spec = importlib.util.spec_from_file_location("migration_0037_atelier", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ATELIER_SQL == ATELIER_STATEMENTS
    joined = "\n".join(ATELIER_STATEMENTS).lower()
    assert "vue_travail" in joined
    assert "referentiel_spatial" in joined
    assert "calibration_metrique" not in joined
    assert "create table if not exists" not in joined


def _env_values() -> dict[str, str]:
    values = {}
    source = ENV_FILE
    if not source.is_file():
        source = Path(
            r"C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta"
            r"\backend\current_fastapi\.env.postgres"
        )
    if not source.is_file():
        return values
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def _redact(text: str) -> str:
    return re.sub(r"postgresql(?:\+\w+)?://\S+", "postgresql://…", text or "")


def _connect(psycopg, values, dbname, *, user=None, password=None, autocommit=False):
    return psycopg.connect(
        host=values.get("POSTGRES_HOST", "127.0.0.1"),
        port=int(values.get("POSTGRES_PORT", "54329")),
        user=user or values.get("POSTGRES_USER", "ralab5_beta"),
        password=password or values["POSTGRES_PASSWORD"],
        dbname=dbname,
        autocommit=autocommit,
    )


def _admin(psycopg, values):
    try:
        return psycopg.connect(
            host=values.get("POSTGRES_HOST", "127.0.0.1"),
            port=int(values.get("POSTGRES_PORT", "54329")),
            user=values.get("POSTGRES_SUPERUSER", "postgres"),
            password=values["POSTGRES_SUPER_PASSWORD"],
            dbname="postgres",
            autocommit=True,
        )
    except Exception as exc:
        pytest.skip(f"Connexion PostgreSQL impossible ({type(exc).__name__}).")


def _recreate(admin, name: str) -> None:
    admin.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
        (name,),
    )
    admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
    admin.execute(f'CREATE DATABASE "{name}" OWNER ralab5_beta')


def _historical_counts(connection) -> dict:
    return {
        table: connection.execute(f"SELECT COUNT(*) FROM implantation.{table}").fetchone()[0]
        for table in HISTORICAL
    }


def _official_counts(psycopg, values) -> dict:
    with _connect(psycopg, values, "ralab5_beta") as connection:
        return _historical_counts(connection)


def _catalogue(connection, schema: str) -> dict:
    columns = connection.execute(
        """
        SELECT table_name, column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = %s
        ORDER BY table_name, ordinal_position
        """,
        (schema,),
    ).fetchall()
    constraints = connection.execute(
        """
        SELECT c.relname, con.conname, pg_get_constraintdef(con.oid)
        FROM pg_constraint AS con
        JOIN pg_class AS c ON c.oid = con.conrelid
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname = %s
        ORDER BY 1, 2
        """,
        (schema,),
    ).fetchall()
    indexes = connection.execute(
        """
        SELECT indexname, indexdef
        FROM pg_indexes
        WHERE schemaname = %s
        ORDER BY 1
        """,
        (schema,),
    ).fetchall()
    return {"columns": columns, "constraints": constraints, "indexes": indexes}


def _versions(connection) -> list[str]:
    return [
        row[0]
        for row in connection.execute("SELECT version_num FROM alembic_version ORDER BY 1").fetchall()
    ]


def _controles_integrite(direct, psycopg) -> None:
    tables = {
        row[0]
        for row in direct.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'atelier'").fetchall()
    }
    assert tables == {
        "espace", "source_image", "referentiel_spatial", "plan",
        "plan_revision", "calque", "calage_valide", "vue_travail",
    }
    affaire = direct.execute("SELECT id FROM core.affaires_rst ORDER BY id LIMIT 1").fetchone()
    if affaire is None:
        direct.execute("INSERT INTO core.affaires_rst (id) VALUES (1)")
        affaire_id = 1
    else:
        affaire_id = affaire[0]
    espace_a = direct.execute(
        "INSERT INTO atelier.espace (kind, nom, created_by) VALUES ('libre', 'Intégrité', 'test') RETURNING id"
    ).fetchone()[0]
    espace_b = direct.execute(
        "INSERT INTO atelier.espace (kind, nom, created_by) VALUES ('libre', 'Autre espace', 'test') RETURNING id"
    ).fetchone()[0]
    source_a = direct.execute(
        """
        INSERT INTO atelier.source_image
            (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
        VALUES (%s, 'Image.png', 'png', 10, 10, repeat('a', 64), 'data/atelier/aa/essai')
        RETURNING id
        """,
        (espace_a,),
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.UniqueViolation):
        direct.execute(
            """
            INSERT INTO atelier.source_image
                (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
            VALUES (%s, 'image.png', 'png', 10, 10, repeat('b', 64), 'data/atelier/bb/essai')
            """,
            (espace_a,),
        )
    source_b = direct.execute(
        """
        INSERT INTO atelier.source_image
            (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
        VALUES (%s, 'Image.png', 'png', 10, 10, repeat('c', 64), 'data/atelier/cc/essai')
        RETURNING id
        """,
        (espace_b,),
    ).fetchone()[0]
    plan_a = direct.execute(
        "INSERT INTO atelier.plan (espace_id, kind, nom) VALUES (%s, 'general', 'Général') RETURNING id",
        (espace_a,),
    ).fetchone()[0]
    plan_b = direct.execute(
        "INSERT INTO atelier.plan (espace_id, kind, nom) VALUES (%s, 'general', 'Général') RETURNING id",
        (espace_b,),
    ).fetchone()[0]
    draft_a = direct.execute(
        """
        INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by)
        VALUES (%s, 0, 'brouillon', 'test') RETURNING id
        """,
        (plan_a,),
    ).fetchone()[0]
    draft_b = direct.execute(
        """
        INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by)
        VALUES (%s, 0, 'brouillon', 'test') RETURNING id
        """,
        (plan_b,),
    ).fetchone()[0]
    layer_a = direct.execute(
        """
        INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
        VALUES (%s, %s, 0, 'Origine', 1) RETURNING id
        """,
        (draft_a, source_a),
    ).fetchone()[0]
    layer_b = direct.execute(
        """
        INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
        VALUES (%s, %s, 0, 'Ailleurs', 1) RETURNING id
        """,
        (draft_b, source_b),
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            """
            INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
            VALUES (%s, %s, 1, 'Hors espace', 1)
            """,
            (draft_a, source_b),
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        direct.execute("UPDATE atelier.calque SET scale = 'NaN' WHERE id = %s", (layer_a,))
    with pytest.raises(psycopg.errors.CheckViolation):
        direct.execute("UPDATE atelier.calque SET scale = 'Infinity' WHERE id = %s", (layer_a,))
    with pytest.raises(psycopg.errors.CheckViolation):
        direct.execute("UPDATE atelier.calque SET crop_x = 1 WHERE id = %s", (layer_a,))
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            "UPDATE atelier.calque SET crop_x = 0, crop_y = 0, crop_w = 11, crop_h = 1 WHERE id = %s",
            (layer_a,),
        )
    direct.execute(
        "UPDATE atelier.calque SET crop_x = 0, crop_y = 0, crop_w = 10, crop_h = 10 WHERE id = %s",
        (layer_a,),
    )
    direct.execute("INSERT INTO atelier.referentiel_spatial (espace_id) VALUES (%s)", (espace_a,))
    with pytest.raises(psycopg.errors.CheckViolation):
        direct.execute(
            "UPDATE atelier.referentiel_spatial SET etat = 'fixe', origine_calque_id = NULL WHERE espace_id = %s",
            (espace_a,),
        )
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            "UPDATE atelier.referentiel_spatial SET etat = 'fixe', origine_calque_id = %s WHERE espace_id = %s",
            (layer_b, espace_a),
        )
    direct.execute(
        "UPDATE atelier.referentiel_spatial SET etat = 'fixe', origine_calque_id = %s WHERE espace_id = %s",
        (layer_a, espace_a),
    )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        direct.execute("DELETE FROM atelier.calque WHERE id = %s", (layer_a,))
    direct.execute(
        """
        UPDATE atelier.referentiel_spatial
        SET etat = 'non_fixe', origine_calque_id = NULL
        WHERE espace_id = %s
        """,
        (espace_a,),
    )
    with direct.transaction():
        published_id = direct.execute(
            """
            INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe)
            VALUES (%s, 1, 'publiee', 'test', true) RETURNING id
            """,
            (plan_a,),
        ).fetchone()[0]
        published_origin = direct.execute(
            """
            INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
            VALUES (%s, %s, 0, 'Publié', 1) RETURNING id
            """,
            (published_id, source_a),
        ).fetchone()[0]
        published_mobile = direct.execute(
            """
            INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
            VALUES (%s, %s, 1, 'Publié mobile', 1) RETURNING id
            """,
            (published_id, source_a),
        ).fetchone()[0]
    with pytest.raises(psycopg.errors.RaiseException, match="publiée"):
        direct.execute(
            """
            INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
            VALUES (%s, %s, 2, 'Après publication', 1)
            """,
            (published_id, source_a),
        )
    with pytest.raises(psycopg.errors.RaiseException, match="publiée"):
        direct.execute(
            "UPDATE atelier.calque SET x = 9 WHERE id = %s",
            (published_origin,),
        )
    with pytest.raises(psycopg.errors.RaiseException, match="publiée"):
        direct.execute(
            """
            INSERT INTO atelier.calage_valide (
                plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                paires, x, y, rotation_deg, scale, rms, created_by
            ) VALUES (%s, %s, %s, false, '[]'::jsonb, 0, 0, 0, 1, 0, 'test')
            """,
            (published_id, published_mobile, published_origin),
        )
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute("DELETE FROM atelier.plan_revision WHERE id = %s", (published_id,))
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            "UPDATE atelier.source_image SET empreinte_sha256 = repeat('d', 64) WHERE id = %s",
            (source_a,),
        )
    direct.execute("UPDATE atelier.source_image SET nom = 'Image renommée.png' WHERE id = %s", (source_a,))
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute("DELETE FROM atelier.source_image WHERE id = %s", (source_a,))
    mobile = direct.execute(
        """
        INSERT INTO atelier.calque (plan_revision_id, source_id, ordre, nom, scale)
        VALUES (%s, %s, 1, 'Mobile', 1) RETURNING id
        """,
        (draft_a, source_a),
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            """
            INSERT INTO atelier.calage_valide (
                plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                paires, x, y, rotation_deg, scale, rms, created_by
            ) VALUES (%s, %s, %s, false, '[]'::jsonb, 0, 0, 0, 1, 0, 'test')
            """,
            (draft_a, layer_b, layer_a),
        )
    direct.execute(
        """
        INSERT INTO atelier.calage_valide (
            plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
            paires, x, y, rotation_deg, scale, rms, created_by
        ) VALUES (%s, %s, %s, false, '[]'::jsonb, 1, 2, 3, 1.5, 0, 'test')
        """,
        (draft_a, mobile, layer_a),
    )
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            """
            INSERT INTO atelier.plan_revision
                (plan_id, numero, etat, created_by, plan_general_revision_id)
            VALUES (%s, 2, 'brouillon', 'test', %s)
            """,
            (plan_a, published_id),
        )
    specific = direct.execute(
        "INSERT INTO atelier.plan (espace_id, kind, nom) VALUES (%s, 'specifique', 'Zone') RETURNING id",
        (espace_a,),
    ).fetchone()[0]
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            """
            INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by)
            VALUES (%s, 1, 'publiee', 'test')
            """,
            (specific,),
        )
    with pytest.raises(psycopg.errors.RaiseException):
        direct.execute(
            """
            INSERT INTO atelier.plan_revision
                (plan_id, numero, etat, created_by, plan_general_revision_id)
            VALUES (%s, 1, 'publiee', 'test', %s)
            """,
            (specific, draft_a),
        )
    direct.execute(
        """
        INSERT INTO atelier.plan_revision
            (plan_id, numero, etat, created_by, plan_general_revision_id)
        VALUES (%s, 1, 'publiee', 'test', %s)
        """,
        (specific, published_id),
    )
    direct.execute(
        """
        INSERT INTO atelier.vue_travail (plan_id, utilisateur, zoom, centre_x, centre_y, rotation_deg)
        VALUES (%s, 'alice', 2.5, 12, -4, 15)
        """,
        (plan_a,),
    )
    direct.execute(
        """
        INSERT INTO atelier.vue_travail (plan_id, utilisateur, zoom, centre_x, centre_y, rotation_deg)
        VALUES (%s, 'bruno', 4, 1, 1, 0)
        """,
        (plan_a,),
    )
    views = direct.execute(
        "SELECT utilisateur, zoom FROM atelier.vue_travail WHERE plan_id = %s ORDER BY utilisateur",
        (plan_a,),
    ).fetchall()
    assert views == [("alice", 2.5), ("bruno", 4.0)]
    kept = direct.execute(
        "SELECT x, rotation_deg, scale FROM atelier.calque WHERE id = %s",
        (layer_a,),
    ).fetchone()
    assert kept == (0, 0, 1)
    direct.execute(
        """
        INSERT INTO atelier.espace (kind, affaire_rst_id, nom, created_by)
        VALUES ('affaire', %s, 'Affaire', 'test')
        """,
        (affaire_id,),
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        direct.execute(
            """
            INSERT INTO atelier.espace (kind, affaire_rst_id, nom, created_by)
            VALUES ('affaire', %s, 'Doublon', 'test')
            """,
            (affaire_id,),
        )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        direct.execute(
            """
            INSERT INTO atelier.espace (kind, affaire_rst_id, nom, created_by)
            VALUES ('affaire', 9223372036854775806, 'Inconnue', 'test')
            """
        )


def test_schema_sur_base_temporaire():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values:
        pytest.skip("Compte d'administration PostgreSQL absent.")
    admin = _admin(psycopg, values)
    _recreate(admin, TMP_NAME)
    admin.close()
    before = _official_counts(psycopg, values)

    with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
        direct.execute("CREATE SCHEMA core")
        direct.execute("CREATE TABLE core.affaires_rst (id bigint PRIMARY KEY)")
        direct.execute("CREATE SCHEMA implantation")
        direct.execute(
            """
            CREATE TABLE implantation.calque (
                id bigint PRIMARY KEY,
                revision_id bigint NOT NULL,
                role text NOT NULL
            )
            """
        )
        direct.execute("INSERT INTO implantation.calque (id, revision_id, role) VALUES (7, 3, 'technique')")
        for statement in ATELIER_STATEMENTS:
            direct.execute(statement)
        historical = direct.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'implantation' AND table_name = 'calque'
            ORDER BY ordinal_position
            """
        ).fetchall()
        assert [item[0] for item in historical] == ["id", "revision_id", "role"]
        assert direct.execute("SELECT count(*) FROM implantation.calque").fetchone()[0] == 1
        _controles_integrite(direct, psycopg)

    _exercise_on(psycopg, values, TMP_NAME)
    assert _official_counts(psycopg, values) == before


def test_migration_sur_restauration_beta():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values:
        pytest.skip("Compte d'administration PostgreSQL absent.")
    dump_bin = Path(os.environ["LOCALAPPDATA"]) / "RaLab5-Beta" / "pgsql-16" / "pgsql" / "bin" / "pg_dump.exe"
    restore_bin = dump_bin.with_name("pg_restore.exe")
    if not dump_bin.is_file() or not restore_bin.is_file():
        pytest.fail("pg_dump introuvable : la restauration complète ne peut pas être exécutée.")
    with _connect(psycopg, values, "ralab5_beta") as official:
        heads_before = _versions(official)
        if not heads_before:
            pytest.fail("Aucune tête Alembic sur la base officielle.")
        merge = (ROOT / "alembic" / "versions" / "0028_core_point_metier.py").read_text(encoding="utf-8")
        assert "0037_atelier_plans_b1" in merge
        counts_before = _historical_counts(official)
        catalogue_before = _catalogue(official, "implantation")
        assert official.execute("SELECT to_regclass('atelier.calque')").fetchone()[0] is not None
        assert counts_before["calque"] > 0
        assert counts_before["revision"] > 0

    admin = _admin(psycopg, values)
    dump_path = Path(tempfile.gettempdir()) / "ralab5_beta_tmp_atelier_b1_mig.dump"
    try:
        _recreate(admin, RESTORE_NAME)
        _dump_restore(values, dump_bin, restore_bin, dump_path)
        with _connect(psycopg, values, RESTORE_NAME) as restored:
            assert _versions(restored) == heads_before
            assert _historical_counts(restored) == counts_before
            assert _catalogue(restored, "implantation") == catalogue_before
        _alembic_upgrade(values, RESTORE_NAME)
        with _connect(psycopg, values, RESTORE_NAME, autocommit=True) as restored:
            heads_after = _versions(restored)
            counts_after = _historical_counts(restored)
            catalogue_after = _catalogue(restored, "implantation")
            assert heads_after
            assert restored.execute("SELECT to_regclass('atelier.calque')").fetchone()[0] is not None
            assert counts_after == counts_before
            assert catalogue_after == catalogue_before
            atelier = _catalogue(restored, "atelier")
            assert len(atelier["constraints"]) > 0
            assert len(atelier["indexes"]) > 0
            tables = {
                row[0]
                for row in restored.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'atelier'").fetchall()
            }
            assert {"espace", "plan", "plan_revision", "calque", "calage_valide", "vue_travail"} <= tables
            if tables == {
                "espace", "source_image", "referentiel_spatial", "plan",
                "plan_revision", "calque", "calage_valide", "vue_travail",
            }:
                _controles_integrite(restored, psycopg)
        _exercise_on(psycopg, values, RESTORE_NAME)
        with _connect(psycopg, values, RESTORE_NAME) as restored:
            assert _historical_counts(restored) == counts_before
            assert _catalogue(restored, "implantation") == catalogue_before
        RESULT.write_text(
            json.dumps(
                {
                    "heads_before": heads_before,
                    "heads_after": heads_after,
                    "historical_counts": {key: int(value) for key, value in counts_before.items()},
                    "historical_unchanged": True,
                    "implantation_catalogue_unchanged": True,
                    "atelier_constraints": len(atelier["constraints"]),
                    "atelier_indexes": len(atelier["indexes"]),
                    "service_and_vienne": True,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with _connect(psycopg, values, "ralab5_beta") as official:
            assert _versions(official) == heads_before
            assert _historical_counts(official) == counts_before
    finally:
        if dump_path.exists():
            dump_path.unlink()
        _recreate(admin, RESTORE_NAME)
        admin.execute(f'DROP DATABASE IF EXISTS "{RESTORE_NAME}"')
        admin.close()


def _dump_restore(values, dump_bin: Path, restore_bin: Path, dump_path: Path) -> None:
    env = os.environ.copy()
    env["PGPASSWORD"] = values["POSTGRES_SUPER_PASSWORD"]
    common = [
        "-h", values.get("POSTGRES_HOST", "127.0.0.1"),
        "-p", str(values.get("POSTGRES_PORT", "54329")),
        "-U", values.get("POSTGRES_SUPERUSER", "postgres"),
        "--no-password",
    ]
    dumped = subprocess.run(
        [str(dump_bin), *common, "-d", "ralab5_beta", "-Fc", "-f", str(dump_path)],
        env=env,
        capture_output=True,
        text=True,
    )
    if dumped.returncode != 0:
        pytest.fail(_redact(dumped.stderr)[-2000:])
    restored = subprocess.run(
        [str(restore_bin), *common, "-d", RESTORE_NAME, str(dump_path)],
        env=env,
        capture_output=True,
        text=True,
    )
    if restored.returncode != 0 and "erreur" in restored.stderr.lower():
        pytest.fail(_redact(restored.stderr)[-2000:])


def _python() -> str:
    local = ROOT / ".venv" / "Scripts" / "python.exe"
    if local.is_file():
        return str(local)
    official = Path(
        r"C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta"
        r"\backend\current_fastapi\.venv\Scripts\python.exe"
    )
    if official.is_file():
        return str(official)
    raise RuntimeError("Python du backend introuvable.")


def _alembic_upgrade(values, dbname: str) -> None:
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = (
        "postgresql+psycopg://"
        f"{quote_plus(values['POSTGRES_USER'])}:{quote_plus(values['POSTGRES_PASSWORD'])}"
        f"@{values.get('POSTGRES_HOST', '127.0.0.1')}:{values.get('POSTGRES_PORT', '54329')}/{dbname}"
    )
    completed = subprocess.run(
        [_python(), "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        pytest.fail(_redact(completed.stderr or completed.stdout)[-2000:])


def _exercise_on(psycopg, values, dbname: str) -> None:
    previous = os.environ.get("RALAB_DATABASE_URL")
    previous_purpose = os.environ.get("RALAB_DB_PURPOSE")
    os.environ["RALAB_DB_PURPOSE"] = "development"
    os.environ["RALAB_DATABASE_URL"] = (
        "postgresql+psycopg://"
        f"{quote_plus(values['POSTGRES_USER'])}:{quote_plus(values['POSTGRES_PASSWORD'])}"
        f"@{values.get('POSTGRES_HOST', '127.0.0.1')}:{values.get('POSTGRES_PORT', '54329')}/{dbname}"
    )
    from app.core.postgres_engine import get_engine
    from app.services import atelier_plans

    get_engine.cache_clear()
    try:
        _exercise_service(atelier_plans)
    finally:
        get_engine.cache_clear()
        if previous is None:
            os.environ.pop("RALAB_DATABASE_URL", None)
        else:
            os.environ["RALAB_DATABASE_URL"] = previous
        if previous_purpose is None:
            os.environ.pop("RALAB_DB_PURPOSE", None)
        else:
            os.environ["RALAB_DB_PURPOSE"] = previous_purpose


def _exercise_service(atelier_plans) -> None:
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
    )
    document = atelier_plans.creer_libre("Image seule", "test")
    espace_id = document["espace"]["id"]
    document = atelier_plans.importer_source(espace_id, "seule.png", png, "png", 1, 1)
    plan = document["plans"][0]
    document = atelier_plans.ajouter_calque(plan["id"], document["sources"][0]["id"], "Origine")
    layer = document["plans"][0]["brouillon"]["calques"][0]
    document = atelier_plans.fixer(plan["id"], "test")
    assert document["referentiel"]["etat"] == "fixe"
    assert document["referentiel"]["origine_calque_id"] == layer["id"]
    with pytest.raises(atelier_plans.AtelierError):
        atelier_plans.transformer(layer["id"], "x", 12)
    document = atelier_plans.recadrer(layer["id"], {"x": 0, "y": 0, "w": 1, "h": 1})
    kept = document["plans"][0]["brouillon"]["calques"][0]
    assert kept["x"] == 0
    assert kept["rotation"] == 0
    assert kept["scale"] == 1
    assert kept["crop"] == {"x": 0, "y": 0, "w": 1, "h": 1}
    document = atelier_plans.enregistrer_vue(plan["id"], 2, 30, -8, 12)
    reopened = atelier_plans.lire(espace_id)
    assert reopened["plans"][0]["vue"] == {"zoom": 2, "cx": 30, "cy": -8, "rotation": 12}
    assert reopened["plans"][0]["brouillon"]["calques"][0]["x"] == 0
    jeton = atelier_plans.definir_utilisateur("autre-utilisateur")
    try:
        autre = atelier_plans.enregistrer_vue(plan["id"], 4, 7, 7, 0)
        assert autre["plans"][0]["vue"] == {"zoom": 4, "cx": 7, "cy": 7, "rotation": 0}
        assert autre["plans"][0]["brouillon"]["calques"][0]["x"] == 0
    finally:
        atelier_plans.reinitialiser_utilisateur(jeton)
    conservee = atelier_plans.lire(espace_id)
    assert conservee["plans"][0]["vue"] == {"zoom": 2, "cx": 30, "cy": -8, "rotation": 12}

    mobile = atelier_plans.creer_libre("Calage", "test")
    mobile = atelier_plans.importer_source(mobile["espace"]["id"], "a.png", png, "png", 1, 1)
    mobile = atelier_plans.importer_source(mobile["espace"]["id"], "b.png", png, "png", 1, 1)
    general = mobile["plans"][0]
    mobile = atelier_plans.ajouter_calque(general["id"], mobile["sources"][0]["id"], "Référence")
    mobile = atelier_plans.ajouter_calque(general["id"], mobile["sources"][1]["id"], "Mobile")
    layers = mobile["plans"][0]["brouillon"]["calques"]
    pairs = [
        {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 0}},
        {"a": {"x": 10, "y": 0}, "b": {"x": 5, "y": 0}},
    ]
    validated = atelier_plans.valider_calage(general["id"], layers[1]["id"], layers[0]["id"], pairs, "test")
    moved = next(item for item in validated["plans"][0]["brouillon"]["calques"] if item["id"] == layers[1]["id"])
    assert moved["scale"] == pytest.approx(2)
    assert moved["validated"] is True
    shifted = atelier_plans.transformer(layers[0]["id"], "x", 4)
    group = shifted["plans"][0]["brouillon"]["calques"]
    assert group[0]["x"] == pytest.approx(4)
    assert group[1]["x"] == pytest.approx(moved["x"] + 4)
    linked = atelier_plans.creer_plan(shifted["espace"]["id"], "Zone", "test")
    zone = next(item for item in linked["plans"] if item["kind"] == "specifique")
    assert len(zone["brouillon"]["reference"]) == 2

    source = ROOT.parents[1] / "teste enregistrar no json.json"
    if not source.is_file():
        pytest.fail("Le JSON réel de Vienne est introuvable.")
    payload = json.loads(source.read_text(encoding="utf-8"))
    assets = payload["current"]["assets"]
    seen = {}
    renames = {}
    for key, asset in assets.items():
        label = str(asset["name"]).lower()
        if label in seen:
            renames[key] = f"{asset['name']} {key}"
            renames.setdefault(seen[label], f"{assets[seen[label]]['name']} {seen[label]}")
        else:
            seen[label] = key
    imported = atelier_plans.importer_projet(payload, renames, "test")
    stored = imported["plans"][0]["brouillon"]["calques"]
    original = payload["current"]["plans"][0]["layers"]
    assert len(stored) == len(original)
    for expected, actual in zip(original, stored):
        assert actual["x"] == pytest.approx(expected["x"])
        assert actual["y"] == pytest.approx(expected["y"])
        assert actual["rotation"] == pytest.approx(expected["rotation"])
        assert actual["scale"] == pytest.approx(expected["scale"])
        assert actual["crop"]["x"] == pytest.approx(expected["crop"]["x"])
        assert actual["crop"]["y"] == pytest.approx(expected["crop"]["y"])
        assert actual["crop"]["w"] == pytest.approx(expected["crop"]["w"])
        assert actual["crop"]["h"] == pytest.approx(expected["crop"]["h"])
    published = atelier_plans.publier(imported["plans"][0]["id"], "Vienne", "test")
    assert published["plans"][0]["publications"][-1]["numero"] == 1
    frozen = published["plans"][0]["brouillon"]["calques"][0]
    again = atelier_plans.enregistrer_vue(published["plans"][0]["id"], 3, 1, 1, 0)
    assert again["plans"][0]["brouillon"]["calques"][0]["x"] == pytest.approx(frozen["x"])
    assert again["plans"][0]["publications"][-1]["numero"] == 1

    # Série 4 — aller-retour export/import, unicité et suppression transactionnelle.
    roundtrip_src = atelier_plans.creer_libre("__B1_roundtrip_src__", "test")
    roundtrip_src = atelier_plans.importer_source(roundtrip_src["espace"]["id"], "a.png", png, "png", 1, 1)
    roundtrip_src = atelier_plans.importer_source(roundtrip_src["espace"]["id"], "b.png", png, "png", 1, 1)
    plan_rt = roundtrip_src["plans"][0]
    roundtrip_src = atelier_plans.ajouter_calque(plan_rt["id"], roundtrip_src["sources"][0]["id"], "Base")
    roundtrip_src = atelier_plans.ajouter_calque(plan_rt["id"], roundtrip_src["sources"][1]["id"], "Mobile")
    layers_rt = roundtrip_src["plans"][0]["brouillon"]["calques"]
    pairs_rt = [
        {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 0}},
        {"a": {"x": 10, "y": 0}, "b": {"x": 5, "y": 0}},
    ]
    roundtrip_src = atelier_plans.valider_calage(plan_rt["id"], layers_rt[1]["id"], layers_rt[0]["id"], pairs_rt, "test")
    layers_rt = roundtrip_src["plans"][0]["brouillon"]["calques"]
    mobile_rt = next(item for item in layers_rt if item["nom"] == "Mobile")
    roundtrip_src = atelier_plans.recadrer(mobile_rt["id"], {"x": 0, "y": 0, "w": 1, "h": 1})
    roundtrip_src = atelier_plans.affichage(mobile_rt["id"], None, 0.55)
    roundtrip_src = atelier_plans.fixer(plan_rt["id"], "test")
    exported = atelier_plans.exporter_projet(roundtrip_src["espace"]["id"])
    assert exported["schema"] == "ralab5-implantation"
    assert exported["current"]["plans"][0].get("fixed") is True
    assert exported["current"]["plans"][0].get("calages")
    exported["current"]["workspaceName"] = "__B1_roundtrip_dst__"
    imported_rt = atelier_plans.importer_projet(exported, {}, "test")
    assert imported_rt["espace"]["id"] != roundtrip_src["espace"]["id"]
    assert imported_rt["referentiel"]["etat"] == "fixe"
    assert imported_rt["referentiel"]["origine_calque_id"] is not None
    dst_layers = imported_rt["plans"][0]["brouillon"]["calques"]
    assert len(dst_layers) == 2
    mobile_dst = next(item for item in dst_layers if item["nom"] == "Mobile")
    assert mobile_dst["opacity"] == pytest.approx(0.55)
    assert mobile_dst["crop"] == {"x": 0, "y": 0, "w": 1, "h": 1}
    assert mobile_dst["validated"] is True
    assert len(imported_rt["plans"][0]["brouillon"].get("calages") or []) >= 1
    with pytest.raises(atelier_plans.AtelierError) as conflict:
        atelier_plans.creer_libre("  __B1_roundtrip_dst__ ", "test")
    assert conflict.value.status == 409
    deleted = atelier_plans.supprimer_espace_libre(imported_rt["espace"]["id"], True, "test")
    assert deleted["deleted_id"] == imported_rt["espace"]["id"]
    with pytest.raises(atelier_plans.AtelierError):
        atelier_plans.lire(imported_rt["espace"]["id"])
    atelier_plans.supprimer_espace_libre(roundtrip_src["espace"]["id"], True, "test")
