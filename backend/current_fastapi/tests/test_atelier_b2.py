"""Lot B2.0/B2.1 : socle spatial, repères, corrections B2-01 à B2-06."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote_plus

import pytest

from app.services.atelier_ddl import ATELIER_STATEMENTS
from app.services.atelier_spatial import valider_geometrie_mesure
from app.services.atelier_spatial_ddl import STATEMENTS as SPATIAL_STATEMENTS
from app.services.atelier_symbol_catalog import (
    BIBLIOTHEQUE_VERSION,
    PREFIX18,
    PREFIX18_SYMBOLE,
    SYMBOL_CATALOG,
    SYMBOL_IDS,
)
from app.services.atelier_plans import AtelierError

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic" / "versions" / "0038_atelier_spatial_b2.py"
ENV_FILE = ROOT / ".env.postgres"
TMP_NAME = "ralab5_beta_tmp_atelier_b2"
RESTORE_NAME = "ralab5_beta_tmp_atelier_b2_mig"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def test_catalogue_v18_7_complet():
    assert BIBLIOTHEQUE_VERSION == "V18.7"
    assert len(SYMBOL_CATALOG) == 62
    assert len(SYMBOL_IDS) == 62
    groupes = {}
    for item in SYMBOL_CATALOG:
        groupes[item["group"]] = groupes.get(item["group"], 0) + 1
        assert item["id"] and item["name"] and item["shape"] and item["color"]
    assert groupes == {
        "Géotechnique": 9,
        "Perméabilité": 6,
        "Terrassements, chaussées et béton": 9,
        "Repères topographiques": 9,
        "Géométrie": 17,
        "Observations et logs": 12,
    }
    assert "repere" in SYMBOL_IDS
    assert PREFIX18["pmt"] == "PMT"
    assert PREFIX18["ev2"] == "EV2"
    assert len(PREFIX18) == 24
    assert set(PREFIX18) == set(PREFIX18_SYMBOLE)
    attendus = {
        "double_ring": ("anneaux", "DI", "Double anneau"),
        "density": ("densite", "D", "Densité"),
        "roadcore": ("car", "C", "Carottage chaussée"),
        "deflection": ("def", "DEF", "Déflexion"),
        "sampling": ("prl", "PR", "Prélèvement"),
        "concretecore": ("cb", "CB", "Carottage béton"),
        "sclerometer": ("scl", "SCL", "Scléromètre"),
        "thickness": ("ep", "EP", "Épaisseur"),
    }
    par_id = {item["id"]: item for item in SYMBOL_CATALOG}
    for cle, prefixe in PREFIX18.items():
        symbole_id = PREFIX18_SYMBOLE[cle]
        assert symbole_id in SYMBOL_IDS
        assert par_id[symbole_id]["shape"]
        if cle in attendus:
            cible, prefixe_attendu, nom = attendus[cle]
            assert symbole_id == cible
            assert prefixe == prefixe_attendu
            assert par_id[symbole_id]["name"] == nom
        else:
            assert symbole_id == cle
    from app.services.atelier_spatial import catalogue

    methodes = catalogue()["methodologies"]
    assert len(methodes) == 24
    assert {item["id"] for item in methodes} == set(PREFIX18)
    html = Path(
        r"C:\Users\marco\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
        r"\bc-ff5fd105-33cc-4ed6-a678-e00380fba255\files\uploads"
        r"\RaLab5_IMP12_Atelier_Plans_Calage_V18_7.html"
    )
    if html.is_file():
        texte = html.read_text(encoding="utf-8")
        for item in SYMBOL_CATALOG:
            assert f'"id": "{item["id"]}"' in texte
            assert item["shape"].replace('"', '\\"') in texte
        assert "double_ring:'DI'" in texte.replace(" ", "")
        assert '"id": "anneaux"' in texte


def test_migration_0038_figee():
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'revision: str = "0038_atelier_spatial_b2"' in text
    assert 'down_revision: str | Sequence[str] | None = "0028_core_point_metier"' in text
    assert "from app.services.atelier_spatial_ddl" not in text
    assert "schema implantation" not in text.lower()
    assert "from implantation" not in text.lower()
    spec = importlib.util.spec_from_file_location("migration_0038_atelier", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ATELIER_SPATIAL_SQL == SPATIAL_STATEMENTS
    joined = "\n".join(SPATIAL_STATEMENTS).lower()
    assert "create table atelier.repere_terrain" in joined
    assert "snapshot autorisé seulement dans la transaction de publication" in joined
    assert "point libre interdit hors implantation libre" in joined
    parent = (ROOT / "alembic" / "versions" / "0037_atelier_plans_b1.py").read_text(encoding="utf-8")
    assert "0038" not in parent


def test_migration_0043_figee():
    migration = ROOT / "alembic" / "versions" / "0043_atelier_plan_archive.py"
    text = migration.read_text(encoding="utf-8")
    assert 'revision: str = "0043_atelier_plan_archive"' in text
    assert 'down_revision: str | Sequence[str] | None = "0042_arch_temps"' in text
    assert "0041" in text
    assert "0042" in text
    spec = importlib.util.spec_from_file_location("migration_0043_atelier", migration)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    joined = "\n".join(module.ARCHIVE_SQL).lower()
    assert "add column archive boolean" in joined
    assert "plan_archive_general" in joined
    assert "plan_archive_dates" in joined
    with pytest.raises(RuntimeError, match="sauvegarde"):
        module.downgrade()


def test_geometrie_mesures_socle():
    assert valider_geometrie_mesure("distance", [{"x": 0, "y": 0}, {"x": 3, "y": 4}])
    assert valider_geometrie_mesure("polyline", [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}])
    assert valider_geometrie_mesure("angle", [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}])
    assert valider_geometrie_mesure("area", [{"x": 0, "y": 0}, {"x": 2, "y": 0}, {"x": 0, "y": 2}])
    assert valider_geometrie_mesure("coord", [{"x": 1.5, "y": -2}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("distance", [{"x": 0, "y": 0}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("polyline", [{"x": 0, "y": 0}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("angle", [{"x": 0, "y": 0}, {"x": 1, "y": 0}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("area", [{"x": 0, "y": 0}, {"x": 1, "y": 0}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("coord", [{"x": 0, "y": 0}, {"x": 1, "y": 1}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("distance", [{"x": 1, "y": 1}, {"x": 1, "y": 1}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("area", [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 2, "y": 0}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("coord", [{"x": float("nan"), "y": 0}])
    with pytest.raises(AtelierError):
        valider_geometrie_mesure("coord", [{"x": float("inf"), "y": 0}])


def _env_values() -> dict[str, str]:
    values = {}
    if ENV_FILE.is_file():
        source = ENV_FILE
    else:
        source = Path(r"C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta\backend\current_fastapi\.env.postgres")
    if not source.is_file():
        return values
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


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
    if name in {"ralab5_beta", "postgres"} or not name.startswith("ralab5_beta_tmp_"):
        raise RuntimeError(f"Base refusée : {name}")
    admin.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
        (name,),
    )
    admin.execute(f'DROP DATABASE IF EXISTS "{name}"')
    admin.execute(f'CREATE DATABASE "{name}" OWNER ralab5_beta')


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


def _bind(values, dbname: str):
    previous = os.environ.get("RALAB_DATABASE_URL")
    previous_purpose = os.environ.get("RALAB_DB_PURPOSE")
    os.environ["RALAB_DB_PURPOSE"] = "development"
    os.environ["RALAB_DATABASE_URL"] = (
        "postgresql+psycopg://"
        f"{quote_plus(values['POSTGRES_USER'])}:{quote_plus(values['POSTGRES_PASSWORD'])}"
        f"@{values.get('POSTGRES_HOST', '127.0.0.1')}:{values.get('POSTGRES_PORT', '54329')}/{dbname}"
    )
    from app.core.postgres_engine import get_engine

    get_engine.cache_clear()
    return previous, previous_purpose


def _unbind(previous, previous_purpose):
    from app.core.postgres_engine import get_engine

    get_engine.cache_clear()
    if previous is None:
        os.environ.pop("RALAB_DATABASE_URL", None)
    else:
        os.environ["RALAB_DATABASE_URL"] = previous
    if previous_purpose is None:
        os.environ.pop("RALAB_DB_PURPOSE", None)
    else:
        os.environ["RALAB_DB_PURPOSE"] = previous_purpose


def _preparer_espace(atelier_plans, nom: str):
    document = atelier_plans.creer_libre(nom, "test")
    document = atelier_plans.importer_source(document["espace"]["id"], "plan.png", PNG, "png", 20, 20)
    plan = document["plans"][0]
    document = atelier_plans.ajouter_calque(plan["id"], document["sources"][0]["id"], "Origine")
    document = atelier_plans.fixer(plan["id"], "test")
    return document


def test_socle_et_reperes_sur_base_temporaire():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    admin = _admin(psycopg, values)
    _recreate(admin, TMP_NAME)
    admin.close()
    with _connect(psycopg, values, "ralab5_beta") as official:
        heads_before = [row[0] for row in official.execute("SELECT version_num FROM alembic_version ORDER BY 1")]
        atelier_before = official.execute("SELECT to_regclass('atelier.repere_terrain')").fetchone()[0]

    with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
        direct.execute("CREATE SCHEMA core")
        direct.execute(
            "CREATE TABLE core.affaires_rst (id bigint PRIMARY KEY, reference text, chantier text)"
        )
        direct.execute("INSERT INTO core.affaires_rst (id, reference, chantier) VALUES (1, 'A1', 'Chantier')")
        for statement in ATELIER_STATEMENTS:
            direct.execute(statement)
        for statement in SPATIAL_STATEMENTS:
            direct.execute(statement)
        tables = {
            row[0]
            for row in direct.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'atelier'").fetchall()
        }
        assert {
            "calibration_metrique", "cote_calibration", "mesure", "repere_terrain",
            "point_libre", "point_libre_repere", "revision_snapshot_spatial",
        } <= tables
        espace = direct.execute(
            "INSERT INTO atelier.espace (kind, nom, created_by) VALUES ('libre', 'A', 'test') RETURNING id"
        ).fetchone()[0]
        plan = direct.execute(
            "INSERT INTO atelier.plan (espace_id, kind, nom) VALUES (%s, 'general', 'Général') RETURNING id",
            (espace,),
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.RaiseException):
            direct.execute(
                """
                INSERT INTO atelier.mesure (espace_id, plan_id, type, points, created_by)
                VALUES (%s, %s, 'distance', '[{"x":0,"y":0}]'::jsonb, 'test')
                """,
                (espace, plan),
            )
        with pytest.raises(psycopg.errors.RaiseException):
            direct.execute(
                """
                INSERT INTO atelier.mesure (espace_id, plan_id, type, points, created_by)
                VALUES (%s, %s, 'distance', '[{"x":0,"y":0},{"x":0,"y":0}]'::jsonb, 'test')
                """,
                (espace, plan),
            )
        affaire = direct.execute(
            "INSERT INTO atelier.espace (kind, affaire_rst_id, nom, created_by) VALUES ('affaire', 1, 'Affaire', 'test') RETURNING id"
        ).fetchone()[0]
        plan_affaire = direct.execute(
            "INSERT INTO atelier.plan (espace_id, kind, nom) VALUES (%s, 'general', 'Général') RETURNING id",
            (affaire,),
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.RaiseException, match="libre"):
            direct.execute(
                """
                INSERT INTO atelier.point_libre (
                    espace_id, plan_id, identite, nom, symbole_id, bibliotheque_version, x, y, methode_pose, created_by
                ) VALUES (%s, %s, gen_random_uuid(), 'P1', 'circle', 'V18.7', 1, 1, 'direct', 'test')
                """,
                (affaire, plan_affaire),
            )
        draft = direct.execute(
            """
            INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by)
            VALUES (%s, 0, 'brouillon', 'test') RETURNING id
            """,
            (plan_affaire,),
        ).fetchone()[0]
        with direct.transaction():
            published = direct.execute(
                """
                INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe)
                VALUES (%s, 1, 'publiee', 'test', true) RETURNING id
                """,
                (plan_affaire,),
            ).fetchone()[0]
            direct.execute(
                """
                INSERT INTO atelier.revision_snapshot_spatial (
                    plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                """,
                (published,),
            )
        with pytest.raises(psycopg.errors.RaiseException, match="transaction de publication"):
            direct.execute(
                """
                INSERT INTO atelier.revision_snapshot_spatial (
                    plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                """,
                (published,),
            )
        with pytest.raises(psycopg.errors.RaiseException, match="immuable"):
            direct.execute(
                "UPDATE atelier.revision_snapshot_spatial SET schema_version = 2 WHERE plan_revision_id = %s",
                (published,),
            )
        with pytest.raises(psycopg.errors.RaiseException):
            direct.execute(
                """
                INSERT INTO atelier.revision_snapshot_spatial (
                    plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                """,
                (draft,),
            )

    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Repères A")
        plan_id = document["plans"][0]["id"]
        version = document["espace"]["write_version"]
        with pytest.raises(AtelierError, match="Fixer"):
            brouillon = atelier_plans.creer_libre("Pas fixé", "test")
            atelier_spatial.creer_repere(
                brouillon["plans"][0]["id"], "X", 1, 1, None, "test", brouillon["espace"]["write_version"]
            )
        document = atelier_spatial.creer_repere(plan_id, "Regard EP", 4, 5, None, "test", version)
        assert len(document["spatial"]["reperes"]) == 1
        repere = document["spatial"]["reperes"][0]
        identite = repere["identite"]
        version = document["espace"]["write_version"]
        document = atelier_spatial.modifier_repere(
            repere["id"],
            {"plan_id": plan_id, "nom": "Regard EU", "x": 4, "y": 5, "style": repere["style"]},
            "test",
            version,
        )
        renamed = document["spatial"]["reperes"][0]
        assert renamed["identite"] == identite
        assert renamed["nom"] == "Regard EU"
        version = document["espace"]["write_version"]
        with pytest.raises(AtelierError, match="Conflit"):
            atelier_spatial.modifier_repere(
                repere["id"],
                {"plan_id": plan_id, "x": 9, "y": 9},
                "test",
                version - 1,
            )
        conserve = atelier_plans.lire(document["espace"]["id"])
        assert conserve["spatial"]["reperes"][0]["x"] == 4

        autre = _preparer_espace(atelier_plans, "Repères B")
        assert autre["spatial"]["reperes"] == []

        specific = atelier_plans.creer_plan(document["espace"]["id"], "Zone", "test")
        assert len(specific["spatial"]["reperes"]) == 1

        point = atelier_spatial.creer_point_libre_socle(
            plan_id, "P1", 4, 5, "test", specific["espace"]["write_version"]
        )
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            point_id = direct.execute("SELECT id FROM atelier.point_libre WHERE nom = 'P1'").fetchone()[0]
            direct.execute(
                "INSERT INTO atelier.point_libre_repere (point_libre_id, repere_id, ordre) VALUES (%s, %s, 0)",
                (point_id, repere["id"]),
            )
        with pytest.raises(AtelierError, match="Repère utilisé"):
            atelier_spatial.supprimer_repere(repere["id"], point["espace"]["write_version"], plan_id)

        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            direct.execute(
                """
                INSERT INTO atelier.cote_calibration (
                    espace_id, plan_id, role, x1, y1, x2, y2, distance_saisie_m, created_by
                ) VALUES (%s, %s, 'calcul', 0, 0, 10, 0, 2.5, 'test')
                """,
                (document["espace"]["id"], plan_id),
            )
            with pytest.raises(psycopg.errors.ForeignKeyViolation):
                direct.execute("DELETE FROM atelier.plan WHERE id = %s", (plan_id,))
            reste = direct.execute(
                "SELECT COUNT(*) FROM atelier.cote_calibration WHERE plan_id = %s",
                (plan_id,),
            ).fetchone()[0]
            assert reste == 1

        avant_undo = atelier_plans.lire(document["espace"]["id"])
        deplace = atelier_spatial.modifier_repere(
            repere["id"],
            {"plan_id": plan_id, "x": 7, "y": 8},
            "test",
            avant_undo["espace"]["write_version"],
        )
        apres = deplace["spatial"]["reperes"][0]
        independant = atelier_spatial.creer_repere(
            plan_id, "Borne", 1, 1, None, "test", deplace["espace"]["write_version"]
        )
        with pytest.raises(AtelierError, match="Conflit"):
            atelier_spatial.annuler_operation_repere(
                document["espace"]["id"],
                {
                    "type": "update",
                    "plan_id": plan_id,
                    "avant": avant_undo["spatial"]["reperes"][0],
                    "apres": apres,
                },
                deplace["espace"]["write_version"],
            )
        noms = {item["nom"] for item in atelier_plans.lire(document["espace"]["id"])["spatial"]["reperes"]}
        assert "Borne" in noms
        assert any(item["x"] == 7 for item in atelier_plans.lire(document["espace"]["id"])["spatial"]["reperes"])
        from app.core.database import connect_domain

        with connect_domain("core") as connection:
            with pytest.raises(AtelierError, match="cotes de calibration"):
                atelier_spatial.refuser_suppression_plan_si_cotes(connection, plan_id)
    finally:
        _unbind(previous, purpose)

    with _connect(psycopg, values, "ralab5_beta") as official:
        heads_after = [row[0] for row in official.execute("SELECT version_num FROM alembic_version ORDER BY 1")]
        atelier_after = official.execute("SELECT to_regclass('atelier.repere_terrain')").fetchone()[0]
    assert heads_after == heads_before
    assert atelier_after == atelier_before


def test_publication_consultation_suppression_service():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    admin = _admin(psycopg, values)
    _recreate(admin, TMP_NAME)
    admin.close()
    with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
        direct.execute("CREATE SCHEMA core")
        direct.execute(
            "CREATE TABLE core.affaires_rst (id bigint PRIMARY KEY, reference text, chantier text)"
        )
        direct.execute("INSERT INTO core.affaires_rst (id, reference, chantier) VALUES (1, 'A1', 'Chantier')")
        for statement in ATELIER_STATEMENTS:
            direct.execute(statement)
        for statement in SPATIAL_STATEMENTS:
            direct.execute(statement)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Publication")
        plan_id = document["plans"][0]["id"]
        document = atelier_spatial.creer_repere(
            plan_id, "Station", 2, 3, {"symbol": "station"}, "test", document["espace"]["write_version"]
        )
        published = atelier_plans.publier(plan_id, "B2", "test")
        publication = published["plans"][0]["publications"][-1]
        historique = atelier_plans.lire_publication(plan_id, publication["id"])
        assert historique["spatial"]["reperes"][0]["nom"] == "Station"
        moved = atelier_spatial.modifier_repere(
            document["spatial"]["reperes"][0]["id"],
            {"plan_id": plan_id, "x": 11, "y": 12},
            "test",
            published["espace"]["write_version"],
        )
        relu = atelier_plans.lire_publication(plan_id, publication["id"])
        assert relu["spatial"]["reperes"][0]["x"] == 2
        assert moved["spatial"]["reperes"][0]["x"] == 11

        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            revision_id = publication["id"]
            with pytest.raises(psycopg.errors.RaiseException, match="transaction de publication"):
                direct.execute(
                    """
                    INSERT INTO atelier.revision_snapshot_spatial (
                        plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                    ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                    """,
                    (revision_id,),
                )

        libre = _preparer_espace(atelier_plans, "A supprimer")
        libre = atelier_spatial.creer_repere(
            libre["plans"][0]["id"], "Temp", 1, 1, None, "test", libre["espace"]["write_version"]
        )
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            direct.execute(
                """
                INSERT INTO atelier.cote_calibration (
                    espace_id, plan_id, role, x1, y1, x2, y2, distance_saisie_m, created_by
                ) VALUES (%s, %s, 'controle', 0, 0, 4, 0, 1.2, 'test')
                """,
                (libre["espace"]["id"], libre["plans"][0]["id"]),
            )
            point_id = direct.execute(
                """
                INSERT INTO atelier.point_libre (
                    espace_id, plan_id, identite, nom, symbole_id, bibliotheque_version, x, y, methode_pose, created_by
                ) VALUES (%s, %s, gen_random_uuid(), 'PL', 'circle', 'V18.7', 1, 1, 'direct', 'test')
                RETURNING id
                """,
                (libre["espace"]["id"], libre["plans"][0]["id"]),
            ).fetchone()[0]
            direct.execute(
                "INSERT INTO atelier.point_libre_repere (point_libre_id, repere_id, ordre) VALUES (%s, %s, 0)",
                (point_id, libre["spatial"]["reperes"][0]["id"]),
            )
            direct.execute(
                """
                INSERT INTO atelier.mesure (espace_id, plan_id, type, points, created_by)
                VALUES (%s, %s, 'coord', '[{"x":1,"y":1}]'::jsonb, 'test')
                """,
                (libre["espace"]["id"], libre["plans"][0]["id"]),
            )
        autre = atelier_plans.lire(document["espace"]["id"])
        atelier_plans.supprimer_espace_libre(libre["espace"]["id"], True, "test")
        reste = atelier_plans.lire(document["espace"]["id"])
        assert reste["spatial"]["reperes"]
        assert autre["espace"]["id"] == reste["espace"]["id"]
    finally:
        _unbind(previous, purpose)


def test_migration_0038_sur_copie_officielle():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values:
        pytest.skip("Compte d'administration PostgreSQL absent.")
    dump_bin = Path(os.environ["LOCALAPPDATA"]) / "RaLab5-Beta" / "pgsql-16" / "pgsql" / "bin" / "pg_dump.exe"
    restore_bin = dump_bin.with_name("pg_restore.exe")
    if not dump_bin.is_file() or not restore_bin.is_file():
        pytest.fail("pg_dump introuvable.")
    with _connect(psycopg, values, "ralab5_beta") as official:
        heads_before = [row[0] for row in official.execute("SELECT version_num FROM alembic_version ORDER BY 1")]
        if not heads_before:
            pytest.fail("Aucune tête Alembic sur la base officielle.")
        publications = official.execute(
            "SELECT COUNT(*) FROM atelier.plan_revision WHERE etat = 'publiee'"
        ).fetchone()[0]
        officielle_avait_b2 = official.execute("SELECT to_regclass('atelier.repere_terrain')").fetchone()[0] is not None
        officielle_avait_archive = official.execute(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = 'atelier' AND table_name = 'plan' AND column_name = 'archive'
            """
        ).fetchone() is not None

    admin = _admin(psycopg, values)
    dump_path = Path(tempfile.gettempdir()) / "ralab5_beta_tmp_atelier_b2_mig.dump"
    env = os.environ.copy()
    env["PGPASSWORD"] = values["POSTGRES_SUPER_PASSWORD"]
    common = [
        "-h", values.get("POSTGRES_HOST", "127.0.0.1"),
        "-p", str(values.get("POSTGRES_PORT", "54329")),
        "-U", values.get("POSTGRES_SUPERUSER", "postgres"),
        "--no-password",
    ]
    try:
        _recreate(admin, RESTORE_NAME)
        dumped = subprocess.run(
            [str(dump_bin), *common, "-d", "ralab5_beta", "-Fc", "-f", str(dump_path)],
            env=env, capture_output=True, text=True,
        )
        if dumped.returncode != 0:
            pytest.fail((dumped.stderr or "")[-2000:])
        restored = subprocess.run(
            [str(restore_bin), *common, "-d", RESTORE_NAME, str(dump_path)],
            env=env, capture_output=True, text=True,
        )
        if restored.returncode != 0 and "erreur" in (restored.stderr or "").lower():
            pytest.fail((restored.stderr or "")[-2000:])
        env_up = os.environ.copy()
        env_up["RALAB_DATABASE_URL"] = (
            "postgresql+psycopg://"
            f"{quote_plus(values['POSTGRES_USER'])}:{quote_plus(values['POSTGRES_PASSWORD'])}"
            f"@{values.get('POSTGRES_HOST', '127.0.0.1')}:{values.get('POSTGRES_PORT', '54329')}/{RESTORE_NAME}"
        )
        upgraded = subprocess.run(
            [_python(), "-m", "alembic", "upgrade", "head"],
            cwd=ROOT, env=env_up, capture_output=True, text=True,
        )
        if upgraded.returncode != 0:
            pytest.fail((upgraded.stderr or upgraded.stdout or "")[-2000:])
        with _connect(psycopg, values, RESTORE_NAME) as restored_db:
            heads_after = [row[0] for row in restored_db.execute("SELECT version_num FROM alembic_version ORDER BY 1")]
            assert heads_after
            assert restored_db.execute("SELECT to_regclass('atelier.repere_terrain')").fetchone()[0] is not None
            remaining = restored_db.execute(
                "SELECT COUNT(*) FROM atelier.plan_revision WHERE etat = 'publiee'"
            ).fetchone()[0]
            assert remaining == publications
            archive_col = restored_db.execute(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'atelier' AND table_name = 'plan' AND column_name = 'archive'
                """
            ).fetchone()
            assert archive_col is not None
            if publications:
                published = restored_db.execute(
                    "SELECT id FROM atelier.plan_revision WHERE etat = 'publiee' ORDER BY id LIMIT 1"
                ).fetchone()[0]
                deja = restored_db.execute(
                    "SELECT 1 FROM atelier.revision_snapshot_spatial WHERE plan_revision_id = %s",
                    (published,),
                ).fetchone()
                with pytest.raises(psycopg.errors.Error):
                    restored_db.execute(
                        """
                        INSERT INTO atelier.revision_snapshot_spatial (
                            plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                        ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                        """,
                        (published,),
                    )
                    restored_db.commit()
                if deja:
                    restored_db.rollback()
    finally:
        if dump_path.exists():
            dump_path.unlink()
        admin.execute(f'DROP DATABASE IF EXISTS "{RESTORE_NAME}"')
        admin.close()
    with _connect(psycopg, values, "ralab5_beta") as official:
        heads_final = [row[0] for row in official.execute("SELECT version_num FROM alembic_version ORDER BY 1")]
        assert heads_final == heads_before
        assert (official.execute("SELECT to_regclass('atelier.repere_terrain')").fetchone()[0] is not None) == officielle_avait_b2
        assert (
            official.execute(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'atelier' AND table_name = 'plan' AND column_name = 'archive'
                """
            ).fetchone()
            is not None
        ) == officielle_avait_archive
        assert official.execute(
            "SELECT COUNT(*) FROM atelier.plan_revision WHERE etat = 'publiee'"
        ).fetchone()[0] == publications


def _preparer_tmp_b2(psycopg, values):
    admin = _admin(psycopg, values)
    _recreate(admin, TMP_NAME)
    admin.close()
    with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
        direct.execute("CREATE SCHEMA core")
        direct.execute(
            "CREATE TABLE core.affaires_rst (id bigint PRIMARY KEY, reference text, chantier text)"
        )
        direct.execute("INSERT INTO core.affaires_rst (id, reference, chantier) VALUES (1, 'A1', 'Chantier')")
        for statement in ATELIER_STATEMENTS:
            direct.execute(statement)
        for statement in SPATIAL_STATEMENTS:
            direct.execute(statement)
        archive = ROOT / "alembic" / "versions" / "0043_atelier_plan_archive.py"
        spec = importlib.util.spec_from_file_location("migration_0043_atelier", archive)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for statement in module.ARCHIVE_SQL:
            direct.execute(statement)


def test_undo_deux_plans_et_concurrence():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Undo plans")
        general_id = document["plans"][0]["id"]
        document = atelier_plans.creer_plan(document["espace"]["id"], "Zone", "test")
        specific_id = next(item["id"] for item in document["plans"] if item["kind"] == "specifique")
        document = atelier_spatial.creer_repere(
            general_id, "Alpha", 2, 2, None, "test", document["espace"]["write_version"]
        )
        alpha = document["spatial"]["reperes"][0]
        document = atelier_spatial.creer_repere(
            specific_id, "Beta", 8, 8, None, "test", document["espace"]["write_version"]
        )
        beta = next(item for item in document["spatial"]["reperes"] if item["nom"] == "Beta")
        document = atelier_spatial.annuler_operation_repere(
            document["espace"]["id"],
            {"type": "create", "plan_id": specific_id, "apres": beta},
            document["espace"]["write_version"],
        )
        noms = {item["nom"] for item in document["spatial"]["reperes"]}
        assert noms == {"Alpha"}
        document = atelier_spatial.annuler_operation_repere(
            document["espace"]["id"],
            {"type": "create", "plan_id": general_id, "apres": alpha},
            document["espace"]["write_version"],
        )
        assert document["spatial"]["reperes"] == []

        document = atelier_spatial.creer_repere(
            general_id, "Gamma", 1, 1, None, "test", document["espace"]["write_version"]
        )
        version = document["espace"]["write_version"]
        gamma = document["spatial"]["reperes"][0]
        premier = atelier_spatial.modifier_repere(
            gamma["id"], {"plan_id": general_id, "x": 3, "y": 3}, "session-a", version
        )
        with pytest.raises(AtelierError, match="Conflit"):
            atelier_spatial.modifier_repere(
                gamma["id"], {"plan_id": specific_id, "x": 9, "y": 9}, "session-b", version
            )
        relu = atelier_plans.lire(document["espace"]["id"])
        assert relu["spatial"]["reperes"][0]["x"] == 3
        assert premier["espace"]["write_version"] == version + 1
    finally:
        _unbind(previous, purpose)


def test_restauration_refuse_repere_incompatible():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Restore")
        plan_id = document["plans"][0]["id"]
        document = atelier_spatial.creer_repere(
            plan_id, "Station", 2, 3, None, "test", document["espace"]["write_version"]
        )
        document = atelier_spatial.creer_point_libre_socle(
            plan_id, "P1", 2, 3, "test", document["espace"]["write_version"]
        )
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            point_id = direct.execute("SELECT id FROM atelier.point_libre WHERE nom = 'P1'").fetchone()[0]
            direct.execute(
                "INSERT INTO atelier.point_libre_repere (point_libre_id, repere_id, ordre) VALUES (%s, %s, 0)",
                (point_id, document["spatial"]["reperes"][0]["id"]),
            )
        published = atelier_plans.publier(plan_id, "B2", "test")
        publication = published["plans"][0]["publications"][-1]
        moved = atelier_spatial.modifier_repere(
            published["spatial"]["reperes"][0]["id"],
            {"plan_id": plan_id, "x": 11, "y": 12},
            "test",
            published["espace"]["write_version"],
        )
        preview = atelier_plans.previsualiser_restauration(plan_id, publication["id"], moved["espace"]["write_version"])
        restaure = atelier_plans.restaurer_publication(
            plan_id, publication["id"], True, "test", preview["write_version"]
        )
        relu = atelier_plans.lire(moved["espace"]["id"])
        assert relu["spatial"]["reperes"][0]["x"] == 2
        assert relu["spatial"]["reperes"][0]["id"] == published["spatial"]["reperes"][0]["id"]
        assert relu["spatial"]["points_libres"][0]["nom"] == "P1"
        historique = atelier_plans.lire_publication(plan_id, publication["id"])
        assert historique["spatial"]["reperes"][0]["x"] == 2
        assert historique["spatial"]["points_libres"][0]["nom"] == "P1"
        assert restaure["restauration"]["snapshot_spatial"] is True
    finally:
        _unbind(previous, purpose)


def test_point_libre_interdit_en_affaire_service():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = atelier_plans.creer_affaire(1, "Affaire", "test")
        with pytest.raises(AtelierError, match="interdit"):
            atelier_spatial.creer_point_libre_socle(
                document["plans"][0]["id"],
                "P1",
                1,
                1,
                "test",
                document["espace"]["write_version"],
            )
        assert atelier_plans.lire(document["espace"]["id"])["spatial"]["points_libres"] == []
    finally:
        _unbind(previous, purpose)


def test_snapshot_immuable_transactionnel():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
        espace = direct.execute(
            "INSERT INTO atelier.espace (kind, nom, created_by) VALUES ('libre', 'Snap', 'test') RETURNING id"
        ).fetchone()[0]
        plan = direct.execute(
            "INSERT INTO atelier.plan (espace_id, kind, nom) VALUES (%s, 'general', 'Général') RETURNING id",
            (espace,),
        ).fetchone()[0]
        with direct.transaction():
            published = direct.execute(
                """
                INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe)
                VALUES (%s, 1, 'publiee', 'test', true) RETURNING id
                """,
                (plan,),
            ).fetchone()[0]
            direct.execute(
                """
                INSERT INTO atelier.revision_snapshot_spatial (
                    plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                """,
                (published,),
            )
        assert direct.execute(
            "SELECT COUNT(*) FROM atelier.revision_snapshot_spatial WHERE plan_revision_id = %s",
            (published,),
        ).fetchone()[0] == 1
        with pytest.raises(psycopg.errors.RaiseException, match="transaction de publication"):
            direct.execute(
                """
                INSERT INTO atelier.revision_snapshot_spatial (
                    plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                """,
                (published,),
            )
        with pytest.raises(psycopg.errors.RaiseException, match="immuable"):
            direct.execute(
                "UPDATE atelier.revision_snapshot_spatial SET schema_version = 2 WHERE plan_revision_id = %s",
                (published,),
            )
        with pytest.raises(psycopg.errors.RaiseException, match="immuable"):
            direct.execute(
                "DELETE FROM atelier.revision_snapshot_spatial WHERE plan_revision_id = %s",
                (published,),
            )
        ancienne = direct.execute(
            """
            INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe)
            VALUES (%s, 2, 'publiee', 'test', true) RETURNING id
            """,
            (plan,),
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.RaiseException, match="transaction de publication"):
            direct.execute(
                """
                INSERT INTO atelier.revision_snapshot_spatial (
                    plan_revision_id, schema_version, bibliotheque_version, calibration_etat, payload
                ) VALUES (%s, 1, 'V18.7', 'non_calibree', '{}'::jsonb)
                """,
                (ancienne,),
            )

    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    original = atelier_spatial.ecrire_snapshot

    def _echec(*_args, **_kwargs):
        raise RuntimeError("echec snapshot")

    try:
        document = _preparer_espace(atelier_plans, "Rollback publication")
        plan_id = document["plans"][0]["id"]
        atelier_spatial.ecrire_snapshot = _echec
        with pytest.raises(RuntimeError, match="echec snapshot"):
            atelier_plans.publier(plan_id, "B2", "test")
        relu = atelier_plans.lire(document["espace"]["id"])
        assert relu["plans"][0]["publications"] == []
        with _connect(psycopg, values, TMP_NAME) as direct:
            assert direct.execute(
                "SELECT COUNT(*) FROM atelier.plan_revision WHERE plan_id = %s AND etat = 'publiee'",
                (plan_id,),
            ).fetchone()[0] == 0
            assert direct.execute(
                """
                SELECT COUNT(*) FROM atelier.revision_snapshot_spatial AS snapshot
                JOIN atelier.plan_revision AS revision ON revision.id = snapshot.plan_revision_id
                WHERE revision.plan_id = %s
                """,
                (plan_id,),
            ).fetchone()[0] == 0
    finally:
        atelier_spatial.ecrire_snapshot = original
        _unbind(previous, purpose)


def test_retablir_conserve_identite_et_etats():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Redo reperes")
        plan_id = document["plans"][0]["id"]
        document = atelier_spatial.creer_repere(
            plan_id, "Regard EP", 4, 5, {"symbol": "circle", "stroke": "#112233"}, "test", document["espace"]["write_version"]
        )
        cree = document["spatial"]["reperes"][0]
        document = atelier_spatial.annuler_operation_repere(
            document["espace"]["id"],
            {"type": "create", "plan_id": plan_id, "apres": cree},
            document["espace"]["write_version"],
        )
        assert document["spatial"]["reperes"] == []
        document = atelier_spatial.retablir_operation_repere(
            document["espace"]["id"],
            {"type": "create", "plan_id": plan_id, "apres": cree},
            document["espace"]["write_version"],
        )
        retabli = document["spatial"]["reperes"][0]
        assert retabli["id"] == cree["id"]
        assert retabli["identite"] == cree["identite"]
        assert retabli["nom"] == "Regard EP"
        assert retabli["x"] == 4
        assert retabli["y"] == 5
        assert retabli["symbole_id"] == cree["symbole_id"]
        assert retabli["style"] == cree["style"]

        document = atelier_spatial.creer_repere(
            plan_id, "Borne", 1, 1, None, "test", document["espace"]["write_version"]
        )
        autre = next(item for item in document["spatial"]["reperes"] if item["nom"] == "Borne")
        avant = next(item for item in document["spatial"]["reperes"] if item["id"] == cree["id"])
        document = atelier_spatial.modifier_repere(
            cree["id"],
            {"plan_id": plan_id, "nom": "Regard EU", "x": 7, "y": 8, "style": {**cree["style"], "size": 30}},
            "test",
            document["espace"]["write_version"],
        )
        apres = next(item for item in document["spatial"]["reperes"] if item["id"] == cree["id"])
        operation = {"type": "update", "plan_id": plan_id, "avant": avant, "apres": apres}
        document = atelier_spatial.annuler_operation_repere(
            document["espace"]["id"], operation, document["espace"]["write_version"]
        )
        restaure = next(item for item in document["spatial"]["reperes"] if item["id"] == cree["id"])
        assert restaure["nom"] == "Regard EP"
        assert restaure["x"] == 4
        document = atelier_spatial.retablir_operation_repere(
            document["espace"]["id"], operation, document["espace"]["write_version"]
        )
        refait = next(item for item in document["spatial"]["reperes"] if item["id"] == cree["id"])
        assert refait["nom"] == "Regard EU"
        assert refait["x"] == 7
        assert refait["style"]["size"] == 30
        assert next(item for item in document["spatial"]["reperes"] if item["id"] == autre["id"])["nom"] == "Borne"

        document = atelier_spatial.supprimer_repere(cree["id"], document["espace"]["write_version"], plan_id)
        suppression = {"type": "delete", "plan_id": plan_id, "avant": apres, "apres": None}
        document = atelier_spatial.annuler_operation_repere(
            document["espace"]["id"], suppression, document["espace"]["write_version"]
        )
        assert any(item["id"] == cree["id"] for item in document["spatial"]["reperes"])
        document = atelier_spatial.retablir_operation_repere(
            document["espace"]["id"], suppression, document["espace"]["write_version"]
        )
        assert all(item["id"] != cree["id"] for item in document["spatial"]["reperes"])
        assert any(item["id"] == autre["id"] for item in document["spatial"]["reperes"])

        version = document["espace"]["write_version"]
        with pytest.raises(AtelierError, match="Conflit"):
            atelier_spatial.retablir_operation_repere(
                document["espace"]["id"],
                {"type": "create", "plan_id": plan_id, "apres": cree},
                version - 1,
            )
        assert atelier_plans.lire(document["espace"]["id"])["espace"]["write_version"] == version
    finally:
        _unbind(previous, purpose)
        admin = _admin(psycopg, values)
        admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (TMP_NAME,),
        )
        admin.execute(f'DROP DATABASE IF EXISTS "{TMP_NAME}"')
        admin.close()


def test_restauration_integrale_repere_style_et_identite():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Restore full")
        plan_id = document["plans"][0]["id"]
        document = atelier_spatial.creer_repere(
            plan_id, "Regard", 4, 5, {"symbol": "circle", "stroke": "#112233"}, "test", document["espace"]["write_version"]
        )
        cree = document["spatial"]["reperes"][0]
        published = atelier_plans.publier(plan_id, "B2", "test")
        publication = published["plans"][0]["publications"][-1]
        document = atelier_spatial.modifier_repere(
            cree["id"],
            {"plan_id": plan_id, "nom": "Modifie", "x": 9, "y": 8, "style": {**cree["style"], "size": 30}},
            "test",
            published["espace"]["write_version"],
        )
        document = atelier_spatial.creer_repere(
            plan_id, "Apres", 1, 1, None, "test", document["espace"]["write_version"]
        )
        document = atelier_spatial.supprimer_repere(cree["id"], document["espace"]["write_version"], plan_id)
        preview = atelier_plans.previsualiser_restauration(plan_id, publication["id"], document["espace"]["write_version"])
        assert preview["snapshot_spatial"] is True
        assert preview["incompatibilites"] == []
        restaure = atelier_plans.restaurer_publication(
            plan_id, publication["id"], True, "test", preview["write_version"]
        )
        noms = {item["nom"] for item in restaure["spatial"]["reperes"]}
        assert noms == {"Regard"}
        rendu = restaure["spatial"]["reperes"][0]
        assert rendu["id"] == cree["id"]
        assert rendu["identite"] == cree["identite"]
        assert rendu["x"] == 4
        assert rendu["style"]["stroke"] == "#112233"
        historique = atelier_plans.lire_publication(plan_id, publication["id"])
        assert historique["spatial"]["reperes"][0]["nom"] == "Regard"
        assert historique["lecture_seule"] is True
    finally:
        _unbind(previous, purpose)


def test_restauration_refuse_si_donnees_concurrentes():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "Restore concurrent")
        plan_id = document["plans"][0]["id"]
        document = atelier_spatial.creer_repere(
            plan_id, "Regard", 4, 5, None, "test", document["espace"]["write_version"]
        )
        cree = document["spatial"]["reperes"][0]
        published = atelier_plans.publier(plan_id, "B2", "test")
        publication = published["plans"][0]["publications"][-1]
        document = atelier_spatial.modifier_repere(
            cree["id"],
            {"plan_id": plan_id, "x": 9, "y": 8},
            "test",
            published["espace"]["write_version"],
        )
        version_avant = document["espace"]["write_version"]
        preview = atelier_plans.previsualiser_restauration(plan_id, publication["id"], version_avant)
        assert preview["write_version"] == version_avant
        concurrent = atelier_spatial.modifier_repere(
            cree["id"],
            {"plan_id": plan_id, "nom": "Concurrent", "x": 12, "y": 11},
            "test",
            version_avant,
        )
        with pytest.raises(AtelierError) as preview_conflit:
            atelier_plans.previsualiser_restauration(plan_id, publication["id"], version_avant)
        assert preview_conflit.value.status == 409
        with pytest.raises(AtelierError) as restore_conflit:
            atelier_plans.restaurer_publication(
                plan_id, publication["id"], True, "test", preview["write_version"]
            )
        assert restore_conflit.value.status == 409
        relu = atelier_plans.lire(concurrent["espace"]["id"])
        assert relu["spatial"]["reperes"][0]["nom"] == "Concurrent"
        assert relu["spatial"]["reperes"][0]["x"] == 12
        assert relu["espace"]["write_version"] == concurrent["espace"]["write_version"]
        preview_ok = atelier_plans.previsualiser_restauration(
            plan_id, publication["id"], relu["espace"]["write_version"]
        )
        restaure = atelier_plans.restaurer_publication(
            plan_id, publication["id"], True, "test", preview_ok["write_version"]
        )
        assert restaure["spatial"]["reperes"][0]["nom"] == "Regard"
        assert restaure["spatial"]["reperes"][0]["x"] == 4
    finally:
        _unbind(previous, purpose)


def test_restauration_b1_sans_snapshot_conserve_spatial():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "B1 snap")
        plan_id = document["plans"][0]["id"]
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            direct.execute("ALTER TABLE atelier.calque DISABLE TRIGGER calque_publie_immuable")
            publication_id = direct.execute(
                """
                INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe)
                VALUES (%s, 1, 'publiee', 'test', true) RETURNING id
                """,
                (plan_id,),
            ).fetchone()[0]
            draft_id = direct.execute(
                "SELECT id FROM atelier.plan_revision WHERE plan_id = %s AND etat = 'brouillon'",
                (plan_id,),
            ).fetchone()[0]
            direct.execute(
                """
                INSERT INTO atelier.calque (
                    plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                    crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                    origin, composante, ancre, reprise
                )
                SELECT %s, source_id, ordre, nom, x, y, rotation_deg, scale,
                       crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                       origin, composante, ancre, reprise
                FROM atelier.calque WHERE plan_revision_id = %s
                """,
                (publication_id, draft_id),
            )
            direct.execute("ALTER TABLE atelier.calque ENABLE TRIGGER calque_publie_immuable")
        document = atelier_spatial.creer_repere(
            plan_id, "Actuel", 3, 3, None, "test", document["espace"]["write_version"]
        )
        preview = atelier_plans.previsualiser_restauration(plan_id, publication_id, document["espace"]["write_version"])
        assert preview["snapshot_spatial"] is False
        assert preview["historique"] is False
        restaure = atelier_plans.restaurer_publication(
            plan_id, publication_id, True, "test", preview["write_version"]
        )
        assert restaure["restauration"]["snapshot_spatial"] is False
        assert any(item["nom"] == "Actuel" for item in restaure["spatial"]["reperes"])
        historique = atelier_plans.lire_publication(plan_id, publication_id)
        assert historique["spatial"].get("historique") is not True
    finally:
        _unbind(previous, purpose)


def test_suppression_archivage_et_revision_generale():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = atelier_plans.creer_affaire(1, "Affaire plans", "test")
        general_id = document["plans"][0]["id"]
        document = atelier_plans.importer_source(document["espace"]["id"], "plan.png", PNG, "png", 20, 20)
        document = atelier_plans.ajouter_calque(general_id, document["sources"][0]["id"], "Origine")
        document = atelier_plans.fixer(general_id, "test")
        document = atelier_plans.creer_plan(document["espace"]["id"], "Zone A", "test")
        spec_a = next(item["id"] for item in document["plans"] if item["nom"] == "Zone A")
        document = atelier_plans.creer_plan(document["espace"]["id"], "Zone B", "test")
        spec_b = next(item["id"] for item in document["plans"] if item["nom"] == "Zone B")
        etat_b = atelier_plans.analyser_plan_specifique(spec_b)
        assert etat_b["suppression_autorisee"] is True
        document = atelier_plans.supprimer_plan_specifique(spec_b, True, "test")
        assert all(item["id"] != spec_b for item in document["plans"])
        with pytest.raises(AtelierError, match="Plan général"):
            atelier_plans.supprimer_plan_specifique(general_id, True, "test")

        document = atelier_plans.publier(general_id, "G1", "test")
        spec = next(item for item in document["plans"] if item["id"] == spec_a)
        document = atelier_plans.ajouter_calque(spec_a, document["sources"][0]["id"], "Propre")
        propre = next(layer for layer in next(item for item in document["plans"] if item["id"] == spec_a)["brouillon"]["calques"] if layer["nom"] == "Propre")
        document = atelier_spatial.creer_repere(
            general_id, "Borne", 2, 2, None, "test", document["espace"]["write_version"]
        )
        origine_draft = next(layer for layer in next(item for item in document["plans"] if item["id"] == general_id)["brouillon"]["calques"] if layer["nom"] == "Origine")
        document = atelier_plans.recadrer(origine_draft["id"], {"x": 0, "y": 0, "w": 10, "h": 10})
        document = atelier_plans.publier(general_id, "G2", "test")
        generale = next(item for item in document["plans"] if item["id"] == general_id)
        rev1 = generale["publications"][0]
        rev2 = generale["publications"][-1]
        fond_g1 = atelier_plans.lire_publication(general_id, rev1["id"])["calques"]
        fond_g2 = atelier_plans.lire_publication(general_id, rev2["id"])["calques"]
        assert fond_g1[0]["crop"] is None
        assert fond_g2[0]["crop"]["w"] == 10
        avant = atelier_plans.lire(document["espace"]["id"])
        propre_avant = next(layer for layer in next(item for item in avant["plans"] if item["id"] == spec_a)["brouillon"]["calques"] if layer["id"] == propre["id"])
        coords = [(item["id"], item["x"], item["y"]) for item in avant["spatial"]["reperes"]]
        document = atelier_plans.changer_revision_generale(spec_a, rev1["id"], True)
        spec_apres = next(item for item in document["plans"] if item["id"] == spec_a)
        assert spec_apres["brouillon"]["plan_general_revision_id"] == rev1["id"]
        assert spec_apres["brouillon"]["reference"][0]["crop"] is None
        assert spec_apres["brouillon"]["reference"][0]["source_id"] == fond_g1[0]["source_id"]
        propre_apres = next(layer for layer in spec_apres["brouillon"]["calques"] if layer["id"] == propre["id"])
        assert (propre_apres["x"], propre_apres["y"], propre_apres["rotation"], propre_apres["scale"]) == (
            propre_avant["x"], propre_avant["y"], propre_avant["rotation"], propre_avant["scale"]
        )
        assert [(item["id"], item["x"], item["y"]) for item in document["spatial"]["reperes"]] == coords
        document = atelier_plans.changer_revision_generale(spec_a, rev2["id"], True)
        spec_g2 = next(item for item in document["plans"] if item["id"] == spec_a)
        assert spec_g2["brouillon"]["plan_general_revision_id"] == rev2["id"]
        assert spec_g2["brouillon"]["reference"][0]["crop"]["w"] == 10
        document = atelier_plans.valider_calage(
            spec_a,
            propre["id"],
            None,
            [
                {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 0}},
                {"a": {"x": 10, "y": 0}, "b": {"x": 10, "y": 0}},
            ],
            "test",
        )
        preview_bloque = atelier_plans.previsualiser_revision_generale(spec_a, rev1["id"])
        assert preview_bloque["compatible"] is False
        assert "recadrage" in preview_bloque["diagnostic"]["calques_generaux"][0]["natures"]
        with pytest.raises(AtelierError, match="Préparer"):
            atelier_plans.changer_revision_generale(spec_a, rev1["id"], True)
        assert next(item for item in atelier_plans.lire(document["espace"]["id"])["plans"] if item["id"] == spec_a)["brouillon"]["plan_general_revision_id"] == rev2["id"]

        # Publication du spécifique exige calage des calques propres.
        brouillon = next(item for item in document["plans"] if item["id"] == spec_a)["brouillon"]
        for layer in brouillon["calques"]:
            if not layer["validated"]:
                document = atelier_plans.valider_calage(
                    spec_a,
                    layer["id"],
                    None,
                    [
                        {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 0}},
                        {"a": {"x": 10, "y": 0}, "b": {"x": 10, "y": 0}},
                    ],
                    "test",
                )
        try:
            document = atelier_plans.publier(spec_a, "S1", "test")
        except AtelierError:
            with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
                direct.execute(
                    """
                    INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe, plan_general_revision_id)
                    VALUES (%s, 1, 'publiee', 'test', true, %s)
                    """,
                    (spec_a, rev2["id"]),
                )
        etat_a = atelier_plans.analyser_plan_specifique(spec_a)
        assert etat_a["suppression_autorisee"] is False
        with pytest.raises(AtelierError, match="publications"):
            atelier_plans.supprimer_plan_specifique(spec_a, True, "test")
        document = atelier_plans.archiver_plan_specifique(spec_a, True, "test")
        archive = next(item for item in document["plans"] if item["id"] == spec_a)
        assert archive["archive"] is True
        assert archive["publications"]
        document = atelier_plans.reactiver_plan_specifique(spec_a, True, "test")
        assert next(item for item in document["plans"] if item["id"] == spec_a)["archive"] is False
        historique = atelier_plans.lire_publication(general_id, rev1["id"])
        assert historique["numero"] == 1
    finally:
        _unbind(previous, purpose)


def _copier_brouillon_vers_publication(direct, plan_id, numero, crop=None):
    direct.execute("ALTER TABLE atelier.calque DISABLE TRIGGER calque_publie_immuable")
    publication_id = direct.execute(
        """
        INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe)
        VALUES (%s, %s, 'publiee', 'test', true) RETURNING id
        """,
        (plan_id, numero),
    ).fetchone()[0]
    draft_id = direct.execute(
        "SELECT id FROM atelier.plan_revision WHERE plan_id = %s AND etat = 'brouillon'",
        (plan_id,),
    ).fetchone()[0]
    if crop is None:
        direct.execute(
            """
            INSERT INTO atelier.calque (
                plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                origin, composante, ancre, reprise
            )
            SELECT %s, source_id, ordre, nom, x, y, rotation_deg, scale,
                   crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                   origin, composante, ancre, reprise
            FROM atelier.calque WHERE plan_revision_id = %s
            """,
            (publication_id, draft_id),
        )
    else:
        direct.execute(
            """
            INSERT INTO atelier.calque (
                plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                origin, composante, ancre, reprise
            )
            SELECT %s, source_id, ordre, nom, x, y, rotation_deg, scale,
                   %s, %s, %s, %s, opacity, visible, locked, validated,
                   origin, composante, ancre, reprise
            FROM atelier.calque WHERE plan_revision_id = %s
            """,
            (publication_id, crop[0], crop[1], crop[2], crop[3], draft_id),
        )
    direct.execute("ALTER TABLE atelier.calque ENABLE TRIGGER calque_publie_immuable")
    return publication_id


def test_restauration_b1_deux_revisions_geometrie_et_relecture():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = _preparer_espace(atelier_plans, "B1 deux rev")
        plan_id = document["plans"][0]["id"]
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            rev1 = _copier_brouillon_vers_publication(direct, plan_id, 1)
        document = atelier_plans.recadrer(
            document["plans"][0]["brouillon"]["calques"][0]["id"],
            {"x": 0, "y": 2, "w": 10, "h": 8},
        )
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            rev2 = _copier_brouillon_vers_publication(direct, plan_id, 2, (0, 2, 10, 8))
        document = atelier_spatial.creer_repere(
            plan_id, "Actuel", 3, 4, None, "test", document["espace"]["write_version"]
        )
        avant = atelier_plans.lire_publication(plan_id, rev1)
        apres = atelier_plans.lire_publication(plan_id, rev2)
        assert avant["calques"][0]["crop"] is None
        assert apres["calques"][0]["crop"]["h"] == 8
        preview = atelier_plans.previsualiser_restauration(plan_id, rev1, document["espace"]["write_version"])
        assert preview["snapshot_spatial"] is False
        restaure = atelier_plans.restaurer_publication(
            plan_id, rev1, True, "test", preview["write_version"]
        )
        brouillon = restaure["plans"][0]["brouillon"]["calques"][0]
        assert brouillon["crop"] is None
        assert restaure["restauration"]["numero"] == 1
        assert any(item["nom"] == "Actuel" for item in restaure["spatial"]["reperes"])
        relu = atelier_plans.lire(restaure["espace"]["id"])
        assert relu["plans"][0]["brouillon"]["calques"][0]["crop"] is None
        assert relu["plans"][0]["publications"][-1]["numero"] == 2
        assert atelier_plans.lire_publication(plan_id, rev2)["calques"][0]["crop"]["h"] == 8
        assert atelier_plans.lire_publication(plan_id, rev1)["numero"] == 1
    finally:
        _unbind(previous, purpose)


def test_plan_archive_refuse_ecritures_et_conserve_reperes():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = atelier_plans.creer_affaire(1, "Archive", "test")
        general_id = document["plans"][0]["id"]
        document = atelier_plans.importer_source(document["espace"]["id"], "plan.png", PNG, "png", 20, 20)
        document = atelier_plans.ajouter_calque(general_id, document["sources"][0]["id"], "Origine")
        document = atelier_plans.fixer(general_id, "test")
        document = atelier_plans.publier(general_id, "G1", "test")
        document = atelier_plans.creer_plan(document["espace"]["id"], "Zone", "test")
        spec_id = next(item["id"] for item in document["plans"] if item["nom"] == "Zone")
        document = atelier_spatial.creer_repere(
            general_id, "Borne", 2, 2, None, "test", document["espace"]["write_version"]
        )
        try:
            document = atelier_plans.publier(spec_id, "S1", "test")
        except AtelierError:
            with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
                linked = next(item for item in document["plans"] if item["id"] == general_id)["publications"][-1]["id"]
                direct.execute(
                    """
                    INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by, referentiel_fixe, plan_general_revision_id)
                    VALUES (%s, 1, 'publiee', 'test', true, %s)
                    """,
                    (spec_id, linked),
                )
            document = atelier_plans.lire(document["espace"]["id"])
        document = atelier_plans.archiver_plan_specifique(spec_id, True, "test")
        assert next(item for item in document["plans"] if item["id"] == spec_id)["archive"] is True
        with pytest.raises(AtelierError, match="archivé"):
            atelier_plans.ajouter_calque(spec_id, document["sources"][0]["id"], "Interdit")
        with pytest.raises(AtelierError, match="archivé"):
            atelier_plans.publier(spec_id, "S2", "test")
        publication = next(item for item in document["plans"] if item["id"] == spec_id)["publications"][-1]
        with pytest.raises(AtelierError, match="archivé"):
            atelier_plans.restaurer_publication(
                spec_id, publication["id"], True, "test", document["espace"]["write_version"]
            )
        with pytest.raises(AtelierError, match="archivé"):
            atelier_spatial.creer_repere(
                spec_id, "Interdit", 1, 1, None, "test", document["espace"]["write_version"]
            )
        document = atelier_spatial.creer_repere(
            general_id, "Actif", 5, 5, None, "test", document["espace"]["write_version"]
        )
        noms = {item["nom"] for item in document["spatial"]["reperes"]}
        assert noms == {"Borne", "Actif"}
        document = atelier_plans.reactiver_plan_specifique(spec_id, True, "test")
        document = atelier_plans.ajouter_calque(spec_id, document["sources"][0]["id"], "Apres")
        assert any(layer["nom"] == "Apres" for layer in next(item for item in document["plans"] if item["id"] == spec_id)["brouillon"]["calques"])
        relu = atelier_plans.lire(document["espace"]["id"])
        assert {item["nom"] for item in relu["spatial"]["reperes"]} == {"Borne", "Actif"}
    finally:
        _unbind(previous, purpose)


def test_suppression_plan_conserve_reperes_partages():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = atelier_plans.creer_affaire(1, "Suppr", "test")
        general_id = document["plans"][0]["id"]
        document = atelier_plans.importer_source(document["espace"]["id"], "plan.png", PNG, "png", 20, 20)
        document = atelier_plans.ajouter_calque(general_id, document["sources"][0]["id"], "Origine")
        document = atelier_plans.fixer(general_id, "test")
        document = atelier_plans.creer_plan(document["espace"]["id"], "Temp", "test")
        spec_id = next(item["id"] for item in document["plans"] if item["nom"] == "Temp")
        document = atelier_spatial.creer_repere(
            spec_id, "Partage", 2, 3, None, "test", document["espace"]["write_version"]
        )
        document = atelier_plans.supprimer_plan_specifique(spec_id, True, "test")
        assert all(item["id"] != spec_id for item in document["plans"])
        assert document["spatial"]["reperes"][0]["nom"] == "Partage"
        relu = atelier_plans.lire(document["espace"]["id"])
        assert relu["spatial"]["reperes"][0]["nom"] == "Partage"
    finally:
        _unbind(previous, purpose)


def test_publication_immuable_pendant_consultation():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans

    try:
        document = _preparer_espace(atelier_plans, "Consult")
        plan_id = document["plans"][0]["id"]
        published = atelier_plans.publier(plan_id, "P1", "test")
        publication = published["plans"][0]["publications"][-1]
        historique = atelier_plans.lire_publication(plan_id, publication["id"])
        crop_avant = historique["calques"][0]["crop"]
        document = atelier_plans.recadrer(
            published["plans"][0]["brouillon"]["calques"][0]["id"],
            {"x": 1, "y": 1, "w": 8, "h": 8},
        )
        relu = atelier_plans.lire_publication(plan_id, publication["id"])
        assert relu["calques"][0]["crop"] == crop_avant
        assert document["plans"][0]["brouillon"]["calques"][0]["crop"]["w"] == 8
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            with pytest.raises(Exception):
                direct.execute(
                    "UPDATE atelier.calque SET x = 99 WHERE plan_revision_id = %s",
                    (publication["id"],),
                )
    finally:
        _unbind(previous, purpose)


def test_association_compatible_preparation_annulation_validation_et_conflit():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial

    try:
        document = atelier_plans.creer_affaire(1, "Assoc", "test")
        general_id = document["plans"][0]["id"]
        document = atelier_plans.importer_source(document["espace"]["id"], "plan.png", PNG, "png", 20, 20)
        document = atelier_plans.ajouter_calque(general_id, document["sources"][0]["id"], "Origine")
        document = atelier_plans.fixer(general_id, "test")
        document = atelier_plans.publier(general_id, "G1", "test")
        document = atelier_plans.creer_plan(document["espace"]["id"], "Zone", "test")
        spec_id = next(item["id"] for item in document["plans"] if item["nom"] == "Zone")
        document = atelier_plans.ajouter_calque(spec_id, document["sources"][0]["id"], "Propre")
        propre = next(
            layer
            for layer in next(item for item in document["plans"] if item["id"] == spec_id)["brouillon"]["calques"]
            if layer["nom"] == "Propre"
        )
        document = atelier_spatial.creer_repere(
            general_id, "Borne", 2, 2, None, "test", document["espace"]["write_version"]
        )
        origine = next(
            layer
            for layer in next(item for item in document["plans"] if item["id"] == general_id)["brouillon"]["calques"]
            if layer["nom"] == "Origine"
        )
        document = atelier_plans.recadrer(origine["id"], {"x": 0, "y": 0, "w": 10, "h": 10})
        document = atelier_plans.publier(general_id, "G2", "test")
        generale = next(item for item in document["plans"] if item["id"] == general_id)
        rev1 = generale["publications"][0]
        rev2 = generale["publications"][-1]
        coords = [(item["id"], item["x"], item["y"]) for item in document["spatial"]["reperes"]]
        pubs_avant = [item["id"] for item in generale["publications"]]
        document = atelier_plans.changer_revision_generale(spec_id, rev1["id"], True, document["espace"]["write_version"])
        spec = next(item for item in document["plans"] if item["id"] == spec_id)
        assert spec["brouillon"]["plan_general_revision_id"] == rev1["id"]
        assert spec["brouillon"]["reference"][0]["crop"] is None
        document = atelier_plans.changer_revision_generale(spec_id, rev2["id"], True, document["espace"]["write_version"])
        spec = next(item for item in document["plans"] if item["id"] == spec_id)
        assert spec["brouillon"]["reference"][0]["crop"]["w"] == 10
        document = atelier_plans.valider_calage(
            spec_id,
            propre["id"],
            None,
            [
                {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 0}},
                {"a": {"x": 10, "y": 0}, "b": {"x": 10, "y": 0}},
            ],
            "test",
        )
        preview = atelier_plans.previsualiser_revision_generale(spec_id, rev1["id"])
        assert preview["compatible"] is False
        assert preview["preparation_requise"] is True
        with pytest.raises(AtelierError, match="Préparer"):
            atelier_plans.changer_revision_generale(spec_id, rev1["id"], True)
        prepared = atelier_plans.preparer_association_revision_generale(spec_id, rev1["id"])
        assert prepared["reference"][0]["crop"] is None
        avant = atelier_plans.lire(document["espace"]["id"])
        spec_avant = next(item for item in avant["plans"] if item["id"] == spec_id)
        assert spec_avant["brouillon"]["plan_general_revision_id"] == rev2["id"]
        version = avant["espace"]["write_version"]
        propre_prep = next(layer for layer in prepared["calques_propres"] if layer["id"] == propre["id"])
        concurrent = atelier_spatial.modifier_repere(
            document["spatial"]["reperes"][0]["id"],
            {"plan_id": general_id, "nom": "Concurrent", "x": 2, "y": 2},
            "test",
            version,
        )
        with pytest.raises(AtelierError) as conflit:
            atelier_plans.valider_association_preparee(
                spec_id,
                rev1["id"],
                True,
                version,
                [{**propre_prep, "x": propre_prep["x"] + 1}],
                prepared["calages"],
                "test",
            )
        assert conflit.value.status == 409
        relu = atelier_plans.lire(concurrent["espace"]["id"])
        spec_relu = next(item for item in relu["plans"] if item["id"] == spec_id)
        assert spec_relu["brouillon"]["plan_general_revision_id"] == rev2["id"]
        prepared = atelier_plans.preparer_association_revision_generale(spec_id, rev1["id"])
        propre_prep = next(layer for layer in prepared["calques_propres"] if layer["id"] == propre["id"])
        document = atelier_plans.valider_association_preparee(
            spec_id,
            rev1["id"],
            True,
            prepared["write_version"],
            [{**propre_prep, "x": 3, "y": 4}],
            [
                {
                    **item,
                    "x": 3,
                    "y": 4,
                }
                for item in prepared["calages"]
            ],
            "test",
        )
        spec = next(item for item in document["plans"] if item["id"] == spec_id)
        assert spec["brouillon"]["plan_general_revision_id"] == rev1["id"]
        propre_apres = next(layer for layer in spec["brouillon"]["calques"] if layer["id"] == propre["id"])
        assert propre_apres["x"] == 3
        assert propre_apres["y"] == 4
        assert [(item["id"], item["x"], item["y"]) for item in document["spatial"]["reperes"]] == [
            (concurrent["spatial"]["reperes"][0]["id"], 2, 2)
        ]
        generale = next(item for item in document["plans"] if item["id"] == general_id)
        assert [item["id"] for item in generale["publications"]] == pubs_avant
        with _connect(psycopg, values, TMP_NAME, autocommit=True) as direct:
            direct.execute("ALTER TABLE atelier.plan_revision DISABLE TRIGGER plan_revision_publiee_immuable")
            direct.execute(
                "UPDATE atelier.plan_revision SET referentiel_fixe = false WHERE id = %s",
                (rev2["id"],),
            )
            direct.execute("ALTER TABLE atelier.plan_revision ENABLE TRIGGER plan_revision_publiee_immuable")
        bloque = atelier_plans.previsualiser_revision_generale(spec_id, rev2["id"])
        assert bloque["incompatibilites_referentiel"]
        with pytest.raises(AtelierError, match="référentiel"):
            atelier_plans.preparer_association_revision_generale(spec_id, rev2["id"])
        with pytest.raises(AtelierError, match="référentiel"):
            atelier_plans.changer_revision_generale(spec_id, rev2["id"], True)
    finally:
        _unbind(previous, purpose)


def test_preparation_calage_homologue_diagnostic_et_validation_atomique():
    psycopg = pytest.importorskip("psycopg")
    values = _env_values()
    if "POSTGRES_SUPER_PASSWORD" not in values or "POSTGRES_PASSWORD" not in values:
        pytest.skip("Compte PostgreSQL absent.")
    _preparer_tmp_b2(psycopg, values)
    previous, purpose = _bind(values, TMP_NAME)
    from app.services import atelier_plans, atelier_spatial
    from app.services.atelier_geometry import compute_calage, local_to_world

    try:
        document = atelier_plans.creer_affaire(1, "Prep calage", "test")
        general_id = document["plans"][0]["id"]
        document = atelier_plans.importer_source(document["espace"]["id"], "plan.png", PNG, "png", 20, 20)
        document = atelier_plans.ajouter_calque(general_id, document["sources"][0]["id"], "Origine")
        document = atelier_plans.fixer(general_id, "test")
        document = atelier_plans.publier(general_id, "G1", "test")
        document = atelier_plans.creer_plan(document["espace"]["id"], "Zone", "test")
        spec_id = next(item["id"] for item in document["plans"] if item["nom"] == "Zone")
        document = atelier_plans.ajouter_calque(spec_id, document["sources"][0]["id"], "Propre")
        document = atelier_plans.ajouter_calque(spec_id, document["sources"][0]["id"], "Teste 02")
        spec = next(item for item in document["plans"] if item["id"] == spec_id)
        propre = next(layer for layer in spec["brouillon"]["calques"] if layer["nom"] == "Propre")
        deja = next(layer for layer in spec["brouillon"]["calques"] if layer["nom"] == "Teste 02")
        document = atelier_spatial.creer_repere(
            general_id, "Borne", 2, 2, None, "test", document["espace"]["write_version"]
        )
        generale = next(item for item in document["plans"] if item["id"] == general_id)
        rev1 = generale["publications"][-1]
        document = atelier_plans.changer_revision_generale(spec_id, rev1["id"], True, document["espace"]["write_version"])
        document = atelier_plans.valider_calage(
            spec_id,
            propre["id"],
            None,
            [
                {"a": {"x": 0, "y": 0}, "b": {"x": 0, "y": 0}},
                {"a": {"x": 10, "y": 0}, "b": {"x": 10, "y": 0}},
            ],
            "test",
        )
        origine = next(
            layer
            for layer in next(item for item in document["plans"] if item["id"] == general_id)["brouillon"]["calques"]
            if layer["nom"] == "Origine"
        )
        document = atelier_plans.recadrer(origine["id"], {"x": 0, "y": 0, "w": 10, "h": 10})
        document = atelier_plans.publier(general_id, "G2", "test")
        generale = next(item for item in document["plans"] if item["id"] == general_id)
        rev2 = generale["publications"][-1]
        pubs_avant = [item["id"] for item in generale["publications"]]
        spec_pubs_avant = [item["id"] for item in next(item for item in document["plans"] if item["id"] == spec_id)["publications"]]
        coords = [(item["id"], item["x"], item["y"]) for item in document["spatial"]["reperes"]]
        preview = atelier_plans.previsualiser_revision_generale(spec_id, rev2["id"])
        assert preview["preparation_requise"] is True
        natures = preview["diagnostic"]["calques_generaux"][0]["natures"]
        assert "recadrage" in natures
        etats = {item["nom"]: item["etat"] for item in preview["calques_propres_etat"]}
        assert etats["Propre"] == "a_verifier"
        assert etats["Teste 02"] == "deja_non_cale"
        prepared = atelier_plans.preparer_association_revision_generale(spec_id, rev2["id"])
        cible = prepared["reference"][0]
        actuelle = next(item for item in document["plans"] if item["id"] == spec_id)["brouillon"]["reference"][0]
        assert cible["crop"] != actuelle.get("crop")
        assert cible["crop"]["w"] == 10
        avant = atelier_plans.lire(document["espace"]["id"])
        spec_avant = next(item for item in avant["plans"] if item["id"] == spec_id)
        assert spec_avant["brouillon"]["plan_general_revision_id"] == rev1["id"]
        propre_prep = next(layer for layer in prepared["calques_propres"] if layer["id"] == propre["id"])
        with pytest.raises(AtelierError, match="recalé"):
            atelier_plans.valider_association_preparee(
                spec_id,
                rev2["id"],
                True,
                prepared["write_version"],
                prepared["calques_propres"],
                prepared["calages"],
                "test",
            )
        pairs = []
        for local in ({"x": 1.0, "y": 1.0}, {"x": 8.0, "y": 3.0}):
            pairs.append({"a": local_to_world(local, cible), "b": local})
        result = compute_calage(pairs)
        document = atelier_plans.valider_association_preparee(
            spec_id,
            rev2["id"],
            True,
            prepared["write_version"],
            [{**propre_prep, "x": result["x"], "y": result["y"], "rotation": result["rotation"], "scale": result["scale"]}],
            [
                item
                for item in prepared["calages"]
                if int(item["mobile_id"]) != int(propre["id"])
            ]
            + [
                {
                    "mobile_id": propre["id"],
                    "reference_id": cible["id"],
                    "reference_plan_general": False,
                    "pairs": pairs,
                    "x": result["x"],
                    "y": result["y"],
                    "rotation": result["rotation"],
                    "scale": result["scale"],
                    "rms": result["rms"],
                }
            ],
            "test",
        )
        spec = next(item for item in document["plans"] if item["id"] == spec_id)
        assert spec["brouillon"]["plan_general_revision_id"] == rev2["id"]
        propre_apres = next(layer for layer in spec["brouillon"]["calques"] if layer["id"] == propre["id"])
        deja_apres = next(layer for layer in spec["brouillon"]["calques"] if layer["id"] == deja["id"])
        assert abs(propre_apres["x"] - result["x"]) < 1e-6
        assert deja_apres["validated"] is False
        calage_apres = next(item for item in spec["brouillon"]["calages"] if int(item["mobile_id"]) == int(propre["id"]))
        assert calage_apres["reference_plan_general"] is True
        assert calage_apres["reference_id"] is None
        assert [(item["id"], item["x"], item["y"]) for item in document["spatial"]["reperes"]] == coords
        generale = next(item for item in document["plans"] if item["id"] == general_id)
        assert [item["id"] for item in generale["publications"]] == pubs_avant
        assert [item["id"] for item in spec["publications"]] == spec_pubs_avant
        relu = atelier_plans.lire(document["espace"]["id"])
        with pytest.raises(AtelierError) as conflit:
            atelier_plans.valider_association_preparee(
                spec_id,
                rev1["id"],
                True,
                0,
                prepared["calques_propres"],
                prepared["calages"],
                "test",
            )
        assert conflit.value.status in {409, 422}
        del relu
    finally:
        _unbind(previous, purpose)
