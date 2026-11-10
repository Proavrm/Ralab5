import sqlite3

from app.repositories.org_repository import OrgRepository


def _prepare(tmp_path):
    db_path = tmp_path / "ralab.db"
    security_path = tmp_path / "security.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE org_regions (
                code TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                actif INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE agences (
                code TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                region_code TEXT NOT NULL,
                actif INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE laboratoires (
                code TEXT PRIMARY KEY,
                nom TEXT NOT NULL,
                agence_code TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE affaire_contacts (
                id INTEGER PRIMARY KEY,
                agence_code TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute("INSERT INTO org_regions (code, label) VALUES ('ARS', 'Auvergne-Rhône-Saône')")
        conn.execute("INSERT INTO agences (code, label, region_code) VALUES ('AUV', 'Auvergne', 'ARS')")
        conn.execute("INSERT INTO laboratoires (code, nom, agence_code) VALUES ('PDC', 'Pont-du-Château', 'AUV')")
        conn.execute("INSERT INTO affaire_contacts (agence_code) VALUES ('AUV')")
        conn.commit()
    with sqlite3.connect(security_path) as conn:
        conn.execute("CREATE TABLE users (email TEXT PRIMARY KEY, service_code TEXT NOT NULL)")
        conn.execute("INSERT INTO users (email, service_code) VALUES ('labo@example.fr', 'AUV')")
        conn.commit()
    return db_path, security_path


def test_rename_agence_moves_labs_contacts_and_people(tmp_path):
    db_path, security_path = _prepare(tmp_path)
    repo = OrgRepository(db_path)

    result = repo.rename_agence("auv", "AUV2", security_db_path=security_path)

    assert result["new_code"] == "AUV2"
    assert repo.get_agence("AUV") is None
    assert repo.get_agence("AUV2").label == "Auvergne"
    with sqlite3.connect(db_path) as conn:
        lab = conn.execute("SELECT agence_code FROM laboratoires WHERE code = 'PDC'").fetchone()[0]
        contact = conn.execute("SELECT agence_code FROM affaire_contacts").fetchone()[0]
    with sqlite3.connect(security_path) as conn:
        service = conn.execute("SELECT service_code FROM users").fetchone()[0]
    assert lab == "AUV2"
    assert contact == "AUV2"
    assert service == "AUV2"


def test_rename_agence_rejects_a_code_already_used(tmp_path):
    db_path, security_path = _prepare(tmp_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO agences (code, label, region_code) VALUES ('RA', 'Rhône-Ain', 'ARS')")
        conn.commit()
    repo = OrgRepository(db_path)

    try:
        repo.rename_agence("AUV", "RA", security_db_path=security_path)
    except ValueError as exc:
        assert "déjà utilisé" in str(exc)
    else:
        raise AssertionError("expected ValueError")
