import pytest

from app.core.database import connect_db
from app.repositories.laboratoires_repository import LaboratoiresRepository
from app.services import laboratoire_code_service as svc


def _seed():
    conn = connect_db()
    try:
        conn.execute(
            "INSERT INTO laboratoires (code, nom, region, agence_code) VALUES ('CHB', 'Chambéry', 'ARS', 'RA')"
        )
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-SEED', '2026-01-01')"
        )
        affaire_id = conn.execute(
            "SELECT id FROM affaires_rst WHERE reference = '2026-RA-SEED'"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, labo_code, affaire_rst_id, date_reception) VALUES ('2026-CHB-D0001', 'CHB', ?, '2026-01-01')",
            (affaire_id,),
        )
        conn.commit()
    finally:
        conn.close()


def test_rename_laboratoire_code_updates_laboratoires_and_demandes(db_path):
    _seed()
    result = svc.rename_laboratoire_code("CHB", "SVV")
    assert result["new_code"] == "SVV"

    with connect_db() as conn:
        code = conn.execute("SELECT code FROM laboratoires WHERE code = 'SVV'").fetchone()[0]
        row = conn.execute("SELECT labo_code, reference FROM demandes").fetchone()

    assert code == "SVV"
    assert row[0] == "SVV"
    assert row[1] == "2026-SVV-D0001"


def test_delete_laboratoire_code_without_references(db_path):
    _seed()
    with connect_db() as conn:
        conn.execute(
            "INSERT INTO laboratoires (code, nom, region, agence_code) VALUES ('ZZZ', 'Test', 'ARS', 'RA')"
        )
        conn.commit()

    result = svc.delete_laboratoire_code("ZZZ")
    assert result["deleted_code"] == "ZZZ"

    with connect_db() as conn:
        row = conn.execute("SELECT code FROM laboratoires WHERE code = 'ZZZ'").fetchone()
    assert row is None


def test_update_geo_clears_responsable_without_null(db_path):
    _seed()
    record = LaboratoiresRepository().update_geo(
        "CHB",
        {"responsable_email": None, "notes": None},
    )

    assert record.responsable_email == ""
    assert record.notes == ""


def test_delete_laboratoire_code_blocks_when_referenced(db_path):
    _seed()
    with pytest.raises(ValueError, match="références actives"):
        svc.delete_laboratoire_code("CHB")
