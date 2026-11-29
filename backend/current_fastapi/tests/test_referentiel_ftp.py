"""Socle PostgreSQL du référentiel FTP. Bases isolées uniquement."""
from __future__ import annotations

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote_plus

import psycopg
import pytest

from tests.postgres_isolation import _admin, _values, preserved_test_url

BACKEND = Path(__file__).resolve().parents[1]
EMPTY_DATABASE = "ralab5_beta_tmp_referentiel_ftp"
COPY_DATABASE = "ralab5_beta_tmp_referentiel_ftp_copie"
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64


@contextmanager
def _session(url: str):
    with psycopg.connect(_native(url)) as connection:
        try:
            yield connection
        finally:
            connection.rollback()


def _native(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _url(name: str) -> str:
    if name in {"ralab5_beta", "ralab5_beta_test", "postgres"} or not name.startswith("ralab5_beta_tmp_"):
        raise RuntimeError(f"Nom de base recuse: {name}")
    return preserved_test_url().replace("/ralab5_beta_test", f"/{name}", 1)


def _recreate(name: str) -> str:
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{name}"')
        connection.execute(f'CREATE DATABASE "{name}" OWNER ralab5_beta')
    return _url(name)


def _drop(name: str) -> None:
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{name}"')


def _alembic(url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _upgrade(url: str) -> None:
    completed = _alembic(url, "upgrade", "head")
    if completed.returncode != 0:
        raise AssertionError((completed.stderr or "") + (completed.stdout or ""))


def _counts(connection) -> dict[str, int]:
    rows = connection.execute(
        """
        SELECT n.nspname, count(*)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind = 'r' AND n.nspname IN ('core', 'qsse', 'security', 'reference', 'referentiel')
        GROUP BY n.nspname
        """
    ).fetchall()
    return {row[0]: int(row[1]) for row in rows}


@pytest.fixture(scope="module")
def empty_url():
    url = _recreate(EMPTY_DATABASE)
    try:
        _upgrade(url)
        yield url
    finally:
        _drop(EMPTY_DATABASE)


def _seed(connection) -> dict[str, int]:
    famille = connection.execute(
        "INSERT INTO referentiel.famille (code, libelle) VALUES ('bitumineux', 'Bitumineux') RETURNING id"
    ).fetchone()[0]
    categorie = connection.execute(
        "INSERT INTO referentiel.categorie (famille_id, code, libelle) VALUES (%s, 'eb', 'Enrobes') RETURNING id",
        (famille,),
    ).fetchone()[0]
    produit = connection.execute(
        "INSERT INTO referentiel.produit (categorie_id, nom) VALUES (%s, 'Produit essai') RETURNING id",
        (categorie,),
    ).fetchone()[0]
    autre = connection.execute(
        "INSERT INTO referentiel.produit (categorie_id, nom) VALUES (%s, 'Autre produit') RETURNING id",
        (categorie,),
    ).fetchone()[0]
    formulation = connection.execute(
        "INSERT INTO referentiel.formulation (produit_id, nom) VALUES (%s, 'Formule A') RETURNING id",
        (produit,),
    ).fetchone()[0]
    parametre = connection.execute(
        "INSERT INTO referentiel.parametre (code, libelle, grandeur) VALUES ('LA', 'Los Angeles', 'usure') RETURNING id"
    ).fetchone()[0]
    document = connection.execute(
        "INSERT INTO referentiel.document (titre, origine) VALUES ('FTP essai', 'externe') RETURNING id"
    ).fetchone()[0]
    revision = connection.execute(
        """
        INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256)
        VALUES (%s, 1, %s) RETURNING id
        """,
        (document, HASH_A),
    ).fetchone()[0]
    revision_b = connection.execute(
        """
        INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256)
        VALUES (%s, 2, %s) RETURNING id
        """,
        (document, HASH_B),
    ).fetchone()[0]
    version = connection.execute(
        """
        INSERT INTO referentiel.version_technique (produit_id, formulation_id, numero)
        VALUES (%s, %s, 1) RETURNING id
        """,
        (produit, formulation),
    ).fetchone()[0]
    return {
        "famille": int(famille),
        "produit": int(produit),
        "autre": int(autre),
        "formulation": int(formulation),
        "parametre": int(parametre),
        "revision": int(revision),
        "revision_b": int(revision_b),
        "version": int(version),
    }


def _mesure(connection, seed, **overrides):
    values = {
        "version_id": seed["version"],
        "parametre_id": seed["parametre"],
        "revision_id": seed["revision"],
        "nature_valeur": "mesure",
        "type_donnee": "numerique",
        "operateur": "egal",
        "presence": "connue",
        "valeur_numerique": 22,
        "parametre_code_fige": "LA",
        "parametre_libelle_fige": "Los Angeles",
    }
    values.update(overrides)
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    return int(connection.execute(
        f"INSERT INTO referentiel.resultat ({columns}) VALUES ({marks}) RETURNING id",
        tuple(values.values()),
    ).fetchone()[0])


def test_empty_upgrade_creates_an_empty_schema_without_touching_laboratories(empty_url):
    with _session(empty_url) as connection:
        version = connection.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
        referentiel = connection.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'referentiel' AND table_type = 'BASE TABLE'"
        ).fetchone()[0]
        rows = connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]
        codes = connection.execute("SELECT count(*) FROM core.laboratoires WHERE code IN ('LC', 'LC2')").fetchone()[0]
        portee = connection.execute(
            """
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = 'laboratoires' AND column_name = 'portee'
            """
        ).fetchone()[0]
        trace = connection.execute(
            """
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema = 'referentiel' AND table_name = 'extraction' AND column_name = 'empreinte_import'
            """
        ).fetchone()[0]
    assert version in {"0017_ftp_extraction_documentaire", "0018_signature_pin"}
    assert trace == 1
    assert referentiel >= 30
    assert rows == 0
    assert codes == 0
    assert portee == 0


def test_optional_formulation_and_product_consistency(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        sans = connection.execute(
            """
            INSERT INTO referentiel.version_technique (produit_id, numero)
            VALUES (%s, 2) RETURNING id
            """,
            (seed["produit"],),
        ).fetchone()[0]
        with pytest.raises(psycopg.Error, match="formulation hors produit"):
            connection.execute(
                """
                INSERT INTO referentiel.version_technique (produit_id, formulation_id, numero)
                VALUES (%s, %s, 1)
                """,
                (seed["autre"], seed["formulation"]),
            )
        connection.rollback()
        assert sans


def test_null_formulation_numbers_stay_unique(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        connection.execute(
            "INSERT INTO referentiel.version_technique (produit_id, numero) VALUES (%s, 7)",
            (seed["produit"],),
        )
        with pytest.raises(psycopg.Error):
            connection.execute(
                "INSERT INTO referentiel.version_technique (produit_id, numero) VALUES (%s, 7)",
                (seed["produit"],),
            )


def test_internal_and_external_laboratories_are_mutually_exclusive(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        interne = connection.execute(
            "INSERT INTO core.laboratoires (code, nom) VALUES ('ZZFTP', 'Laboratoire interne essai') RETURNING id"
        ).fetchone()[0]
        externe = connection.execute(
            "INSERT INTO referentiel.laboratoire_externe (nom, code) VALUES ('Laboratoire externe', 'EXT1') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.version_formulateur (version_id, laboratoire_id)
            VALUES (%s, %s)
            """,
            (seed["version"], interne),
        )
        connection.execute(
            """
            INSERT INTO referentiel.revision_emetteur (revision_id, laboratoire_externe_id)
            VALUES (%s, %s)
            """,
            (seed["revision"], externe),
        )
        with pytest.raises(psycopg.Error):
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO referentiel.version_formulateur (version_id, laboratoire_id, laboratoire_externe_id)
                    VALUES (%s, %s, %s)
                    """,
                    (seed["version"], interne, externe),
                )
        with pytest.raises(psycopg.Error):
            with connection.transaction():
                connection.execute(
                    "INSERT INTO referentiel.laboratoire_externe (nom, code) VALUES ('Doublon', 'EXT1')"
                )


def test_measure_requirement_interval_boolean_zero_and_absence(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        mesure = _mesure(connection, seed, valeur_numerique=22)
        exigence = _mesure(
            connection, seed, revision_id=seed["revision_b"], nature_valeur="exigence",
            operateur="inferieur_egal", valeur_numerique=25,
        )
        zero = _mesure(
            connection, seed, revision_id=seed["revision_b"], nature_valeur="nominale", valeur_numerique=0,
        )
        intervalle = _mesure(
            connection, seed, nature_valeur="exigence", type_donnee="intervalle", operateur="intervalle",
            valeur_numerique=None, valeur_min=35, valeur_max=50, revision_id=seed["revision_b"],
            empreinte_contexte="penetrabilite",
            parametre_code_fige="PEN", parametre_libelle_fige="Penetrabilite",
        )
        booleen = _mesure(
            connection, seed, nature_valeur="information", type_donnee="booleen", operateur="egal",
            valeur_numerique=None, valeur_bool=True, revision_id=seed["revision_b"],
            parametre_code_fige="AGR", parametre_libelle_fige="Agregats recycles",
        )
        absent = _mesure(
            connection, seed, presence="absente", operateur=None, valeur_numerique=None,
            revision_id=seed["revision_b"], parametre_code_fige="ABS", parametre_libelle_fige="Absent",
        )
        stored = {
            int(row[0]): row[1]
            for row in connection.execute(
                "SELECT id, valeur_numerique FROM referentiel.resultat WHERE id = ANY(%s)",
                ([mesure, exigence, zero, intervalle, booleen, absent],),
            ).fetchall()
        }
        assert stored[mesure] == 22
        assert stored[exigence] == 25
        assert stored[zero] == 0
        assert stored[absent] is None
        kinds = connection.execute(
            "SELECT nature_valeur, operateur FROM referentiel.resultat WHERE id = %s",
            (exigence,),
        ).fetchone()
        assert kinds == ("exigence", "inferieur_egal")
        with pytest.raises(psycopg.Error):
            with connection.transaction():
                _mesure(connection, seed, presence="inconnue", valeur_numerique=0)


def test_series_keep_points_inside_the_same_version(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        serie = connection.execute(
            """
            INSERT INTO referentiel.serie (version_id, famille_serie, libelle)
            VALUES (%s, 'granulometrie', 'Passants') RETURNING id
            """,
            (seed["version"],),
        ).fetchone()[0]
        axe = connection.execute(
            """
            INSERT INTO referentiel.serie_axe (serie_id, ordre, nom, unite_symbole_fige)
            VALUES (%s, 1, 'tamis', 'mm') RETURNING id
            """,
            (serie,),
        ).fetchone()[0]
        autre_version = connection.execute(
            "INSERT INTO referentiel.version_technique (produit_id, numero) VALUES (%s, 3) RETURNING id",
            (seed["produit"],),
        ).fetchone()[0]
        point = _mesure(connection, seed, serie_id=serie, valeur_numerique=8, empreinte_contexte="tamis=0.063")
        connection.execute(
            """
            INSERT INTO referentiel.resultat_coordonnee (resultat_id, axe_id, valeur_numerique)
            VALUES (%s, %s, 0.063)
            """,
            (point, axe),
        )
        with pytest.raises(psycopg.Error, match="versions differentes"):
            with connection.transaction():
                _mesure(connection, seed, version_id=autre_version, serie_id=serie, valeur_numerique=9)
        with pytest.raises(psycopg.Error, match="coordonnee hors"):
            with connection.transaction():
                scalar = _mesure(
                    connection, seed, valeur_numerique=1, revision_id=seed["revision_b"],
                    parametre_code_fige="X", parametre_libelle_fige="X",
                )
                connection.execute(
                    """
                    INSERT INTO referentiel.resultat_coordonnee (resultat_id, axe_id, valeur_texte)
                    VALUES (%s, %s, 'hors serie')
                    """,
                    (scalar, axe),
                )


def test_concordant_sources_remain_usable_and_contradictions_need_a_decision(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        first = _mesure(connection, seed, statut="verifiee", validee_par="marco@nge.fr", date_validation="2026-11-29T20:00:00Z")
        second = _mesure(
            connection, seed, revision_id=seed["revision_b"], statut="verifiee",
            validee_par="marco@nge.fr", date_validation="2026-11-29T20:00:00Z",
        )
        assert connection.execute("SELECT referentiel.resultat_utilisable(%s)", (first,)).fetchone()[0] is True
        assert connection.execute("SELECT referentiel.resultat_utilisable(%s)", (second,)).fetchone()[0] is True
        connection.execute(
            "UPDATE referentiel.parametre SET libelle = 'Los Angeles modifie' WHERE id = %s",
            (seed["parametre"],),
        )
        frozen = connection.execute(
            "SELECT parametre_libelle_fige FROM referentiel.resultat WHERE id = %s",
            (first,),
        ).fetchone()[0]
        assert frozen == "Los Angeles"
        groupe = connection.execute(
            """
            INSERT INTO referentiel.groupe_contradiction (version_id, parametre_id, nature_valeur)
            VALUES (%s, %s, 'mesure') RETURNING id
            """,
            (seed["version"], seed["parametre"]),
        ).fetchone()[0]
        connection.execute("UPDATE referentiel.resultat SET groupe_id = %s WHERE id IN (%s, %s)", (groupe, first, second))
        revision_c = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256)
            SELECT document_id, 3, %s FROM referentiel.revision_documentaire WHERE id = %s
            RETURNING id
            """,
            (HASH_C, seed["revision"]),
        ).fetchone()[0]
        contradicted = _mesure(
            connection, seed, revision_id=revision_c, valeur_numerique=30, groupe_id=groupe,
            statut="verifiee", validee_par="marco@nge.fr", date_validation="2026-11-29T20:00:00Z",
        )
        assert connection.execute("SELECT referentiel.resultat_utilisable(%s)", (first,)).fetchone()[0] is False
        assert connection.execute("SELECT referentiel.resultat_utilisable(%s)", (contradicted,)).fetchone()[0] is False
        with pytest.raises(psycopg.Error, match="contradiction sans decision"):
            connection.execute(
                """
                UPDATE referentiel.version_technique
                SET statut = 'publiee', publiee_par = 'marco@nge.fr',
                    date_publication = '2026-11-29T21:00:00Z', date_validation = '2026-11-29T21:00:00Z'
                WHERE id = %s
                """,
                (seed["version"],),
            )
        connection.rollback()


def test_human_decision_and_published_version_reject_insert_update_and_delete(empty_url):
    with _session(empty_url) as connection:
        seed = _seed(connection)
        groupe = connection.execute(
            """
            INSERT INTO referentiel.groupe_contradiction (version_id, parametre_id, nature_valeur)
            VALUES (%s, %s, 'mesure') RETURNING id
            """,
            (seed["version"], seed["parametre"]),
        ).fetchone()[0]
        retained = _mesure(
            connection, seed, groupe_id=groupe, statut="verifiee",
            validee_par="marco@nge.fr", date_validation="2026-11-29T20:00:00Z",
        )
        other = _mesure(
            connection, seed, revision_id=seed["revision_b"], valeur_numerique=30, groupe_id=groupe,
            statut="verifiee", validee_par="marco@nge.fr", date_validation="2026-11-29T20:00:00Z",
        )
        connection.execute(
            """
            INSERT INTO referentiel.decision_retenue (groupe_id, version_id, resultat_id, auteur, decide_le, motif)
            VALUES (%s, %s, %s, 'marco@nge.fr', '2026-11-29T20:30:00Z', 'Source retenue')
            """,
            (groupe, seed["version"], retained),
        )
        assert connection.execute("SELECT referentiel.resultat_utilisable(%s)", (retained,)).fetchone()[0] is True
        assert connection.execute("SELECT referentiel.resultat_utilisable(%s)", (other,)).fetchone()[0] is False
        connection.execute(
            """
            INSERT INTO referentiel.revision_version (revision_id, version_id) VALUES (%s, %s)
            """,
            (seed["revision"], seed["version"]),
        )
        connection.execute(
            """
            UPDATE referentiel.version_technique
            SET statut = 'publiee', publiee_par = 'marco@nge.fr',
                date_publication = '2026-11-29T21:00:00Z', date_validation = '2026-11-29T21:00:00Z'
            WHERE id = %s
            """,
            (seed["version"],),
        )
        with pytest.raises(psycopg.Error, match="version figee"):
            with connection.transaction():
                revision_c = connection.execute(
                    """
                    INSERT INTO referentiel.revision_documentaire (document_id, numero, empreinte_sha256)
                    SELECT document_id, 3, %s FROM referentiel.revision_documentaire WHERE id = %s
                    RETURNING id
                    """,
                    (HASH_C, seed["revision"]),
                ).fetchone()[0]
                _mesure(
                    connection, seed, revision_id=revision_c, valeur_numerique=1,
                    parametre_code_fige="N", parametre_libelle_fige="Nouveau",
                )
        with pytest.raises(psycopg.Error, match="version figee"):
            with connection.transaction():
                connection.execute("UPDATE referentiel.resultat SET valeur_numerique = 99 WHERE id = %s", (retained,))
        with pytest.raises(psycopg.Error, match="version figee"):
            with connection.transaction():
                connection.execute("DELETE FROM referentiel.resultat WHERE id = %s", (other,))
        connection.execute(
            """
            INSERT INTO referentiel.reference_utilisation (
                version_id, resultat_id, consommateur_texte, valeur_figee, unite_figee, libelle_fige
            ) VALUES (%s, %s, 'usage-essai', '22', '', 'Los Angeles')
            """,
            (seed["version"], retained),
        )
        with pytest.raises(psycopg.Error, match="valeur utilisee figee"):
            with connection.transaction():
                connection.execute("UPDATE referentiel.reference_utilisation SET valeur_figee = '99'")
        connection.execute(
            "UPDATE referentiel.version_technique SET statut = 'archivee' WHERE id = %s",
            (seed["version"],),
        )
        with pytest.raises(psycopg.Error, match="version figee"):
            with connection.transaction():
                connection.execute(
                    "UPDATE referentiel.version_technique SET motif_revision = 'change' WHERE id = %s",
                    (seed["version"],),
                )


def test_downgrade_drops_an_empty_schema_and_refuses_data():
    url = _recreate(EMPTY_DATABASE + "_retour")
    try:
        _upgrade(url)
        completed = _alembic(url, "downgrade", "0014_drop_legacy_essais_terrain")
        assert completed.returncode == 0, completed.stderr
        with psycopg.connect(_native(url)) as connection:
            present = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'referentiel')"
            ).fetchone()[0]
            version = connection.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
        assert present is False
        assert version == "0014_drop_legacy_essais_terrain"
        _upgrade(url)
        with psycopg.connect(_native(url)) as connection:
            connection.execute("INSERT INTO referentiel.famille (code, libelle) VALUES ('granulat', 'Granulats')")
            connection.commit()
        refused = _alembic(url, "downgrade", "0014_drop_legacy_essais_terrain")
        assert refused.returncode != 0
        assert "contient des donnees" in (refused.stderr + refused.stdout)
        with psycopg.connect(_native(url)) as connection:
            kept = connection.execute("SELECT count(*) FROM referentiel.famille").fetchone()[0]
            version = connection.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
        assert kept == 1
        assert version in {"0017_ftp_extraction_documentaire", "0018_signature_pin"}
    finally:
        _drop(EMPTY_DATABASE + "_retour")


def test_upgrade_from_a_restored_0014_keeps_existing_data():
    dump = Path(os.environ["LOCALAPPDATA"]) / "RaLab5-securisation-2026-11-29" / "ralab5_beta.dump"
    if not dump.exists():
        pytest.skip("Sauvegarde 0014 indisponible")
    values = _values()
    _recreate(COPY_DATABASE)
    env = os.environ.copy()
    env["PGPASSWORD"] = values["POSTGRES_SUPER_PASSWORD"]
    url = (
        "postgresql+psycopg://"
        f"{quote_plus(values['POSTGRES_SUPERUSER'])}:{quote_plus(values['POSTGRES_SUPER_PASSWORD'])}"
        f"@{values['POSTGRES_HOST']}:{values['POSTGRES_PORT']}/{COPY_DATABASE}"
    )
    restore = subprocess.run(
        [
            str(Path(values["POSTGRES_BIN"]) / "pg_restore.exe"),
            "-h", values["POSTGRES_HOST"], "-p", values["POSTGRES_PORT"],
            "-U", values["POSTGRES_SUPERUSER"], "-d", COPY_DATABASE,
            "--no-owner", "--no-privileges", str(dump),
        ],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        if restore.returncode != 0 and "FATAL" in (restore.stderr or ""):
            raise AssertionError(restore.stderr[-2000:])
        with _admin(COPY_DATABASE) as connection:
            before_version = connection.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
            before = _counts(connection)
            before_labs = connection.execute("SELECT code, nom FROM core.laboratoires ORDER BY id").fetchall()
            before_rows = connection.execute("SELECT count(*) FROM core.essais").fetchone()[0]
        assert before_version == "0014_drop_legacy_essais_terrain"
        _upgrade(url)
        with _admin(COPY_DATABASE) as connection:
            after_version = connection.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
            after = _counts(connection)
            after_labs = connection.execute("SELECT code, nom FROM core.laboratoires ORDER BY id").fetchall()
            after_rows = connection.execute("SELECT count(*) FROM core.essais").fetchone()[0]
            referentiel_rows = connection.execute("SELECT count(*) FROM referentiel.produit").fetchone()[0]
            lc2 = connection.execute("SELECT count(*) FROM core.laboratoires WHERE code = 'LC2'").fetchone()[0]
        assert after_version in {"0017_ftp_extraction_documentaire", "0018_signature_pin"}
        assert after_labs == before_labs
        assert after_rows == before_rows
        assert referentiel_rows == 0
        assert lc2 == 0
        for schema in ("core", "qsse", "security", "reference"):
            assert after.get(schema) == before.get(schema)
        assert after.get("referentiel", 0) > 0
    finally:
        _drop(COPY_DATABASE)
