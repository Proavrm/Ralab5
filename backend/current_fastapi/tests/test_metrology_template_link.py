"""Phase 5.3.1 — correspondances explicites et plans de vérification des tamis tôle."""
from __future__ import annotations

import sqlite3

import pytest

from app.core.database import connect_db, ensure_ralab5_schema, get_db_path
from app.models.metrology_check import CheckItemWrite, CheckTemplateWrite
from app.models.qualite import EquipmentCreateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.equipment_usability import VERDICT_BLOCKED, VERDICT_USABLE, assess_equipment
from app.services.metrology_check_service import MetrologyCheckService
from app.services.metrology_control_compatibility import types_match
from app.services.metrology_status import SITUATION_SANS_CONTROLE, list_status
from app.services.metrology_template_link import (
    TemplateLinkError,
    apply_demonstrated_links,
    new_batch_code,
    rollback_template_link_batch,
)


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "links.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def _equipment(code, equipment_type, notes=None, required=False):
    return EquipmentRepository().create(EquipmentCreateSchema(
        code=code,
        label=code,
        equipment_type=equipment_type,
        notes=notes,
        metrology_required=required,
    ))


def _template(key, name, equipment_type):
    created = MetrologyCheckService().create_template(CheckTemplateWrite(
        name=name,
        equipment_type=equipment_type,
        control_type="Vérification interne",
        review_status="valide",
        items=[CheckItemWrite(item_key="mesure", label="Mesure")],
    ))
    conn = connect_db(get_db_path())
    conn.execute(
        "UPDATE qualite_metrology_check_template SET catalog_key=? WHERE id=?",
        [key, created["uid"]],
    )
    conn.commit()
    conn.close()
    return created


def _insert_plan(conn, equipment_id, control_type, mode, months, frequency_mode):
    cursor = conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, periodicity_months, mode, active, frequency_mode)
           VALUES (?,?,?,?,1,?)""",
        [equipment_id, control_type, months, mode, frequency_mode],
    )
    return int(cursor.lastrowid)


def test_inclusion_is_not_a_correspondence():
    assert types_match("Plateau de gonflement", "Plateau de gonflement")
    assert not types_match("Moule CBR", "Moule CBR fendu")
    assert not types_match("Disque d'espacement", "Disque d'espacement CBR")
    assert not types_match("Anneau de surcharge", "Anneau de surcharge 2,3 kg")
    assert not types_match("Dame de compactage", "Dame Proctor")
    assert not types_match("Tamis tôle perforée", "Tamis à trous ≥ 4 mm")
    assert not types_match("Tamis toile métallique", "Tamis à trous ≥ 4 mm")
    assert not types_match("Plaque de portance", "Plaque de chargement de diamètre 600 mm")
    assert not types_match("Pénétromètre semi-automatique", "Pénétromètre à cône")


def test_demonstrated_links_plans_and_rollback(db_path):
    tamis = _template("tamis_trous", "Tamis à trous ≥ 4 mm", "Tamis à trous ≥ 4 mm")
    dame = _template("dame_proctor", "Dame Proctor", "Dame Proctor")
    anneau = _template("anneau_surcharge", "Anneau de surcharge 2,3 kg", "Anneau de surcharge 2,3 kg")
    disque = _template("disque_cbr", "Disque d'espacement CBR", "Disque d'espacement CBR")
    plateau = _template("plateau_gonflement", "Plateau de gonflement", "Plateau de gonflement")
    regle = _template("regle_araser", "Règle à araser", "Règle à araser")
    moule = _template("moule_cbr", "Moule CBR fendu", "Moule CBR fendu")
    plaque = _template("plaque_600", "Plaque de chargement Ø600", "Plaque de chargement de diamètre 600 mm")
    cone = _template("penetrometre_cone", "Pénétromètre à cône", "Pénétromètre à cône")

    plate = _equipment("RA TA 200", "Tamis tôle perforée", required=True)
    cloth = _equipment("RA TA 009", "Tamis toile métallique", notes="ouverture 5.0 mm")
    manual = _equipment("RA DN 001", "Dame de compactage", notes="Normale Manuelle")
    automatic = _equipment("RA DN 003", "Dame de compactage", notes="Normale Auto NF")
    confirmed = _equipment("RA SU 001", "Anneau de surcharge", notes="Demi lune 2,3kg")
    unknown = _equipment("RA SU 099", "Anneau de surcharge", notes="masse non confirmée")
    swelling = _equipment("RA PG 001", "Plateau de gonflement")
    ruler = _equipment("RA RA 001", "Règle à araser")
    spacer = _equipment("RA DI 001", "Disque d'espacement")
    mould = _equipment("RA MO 001", "Moule CBR")
    bearing = _equipment("RA PL 001", "Plaque de portance", notes="Légère")
    psa = _equipment("RA PSA 001", "Pénétromètre Semi Automatique", notes="Cône")

    conn = connect_db(db_path)
    calibration_id = _insert_plan(conn, plate.uid, "Étalonnage", "Interne", 24, "calendar")
    visual_id = _insert_plan(conn, plate.uid, "Vérification", "Interne", None, "before_use")
    mould_plan_id = _insert_plan(conn, mould.uid, "Vérification", "", 6, "calendar")
    conn.commit()
    before_calibration = conn.execute(
        "SELECT control_type, mode, periodicity_months, frequency_mode, check_template_id FROM qualite_metrology_plan WHERE id=?",
        [calibration_id],
    ).fetchone()
    before_visual = conn.execute(
        "SELECT control_type, mode, periodicity_months, frequency_mode, check_template_id FROM qualite_metrology_plan WHERE id=?",
        [visual_id],
    ).fetchone()
    before_mould = conn.execute(
        "SELECT control_type, mode, periodicity_months FROM qualite_metrology_plan WHERE id=?",
        [mould_plan_id],
    ).fetchone()
    operations_before = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
    assert assess_equipment(conn, swelling.uid)["verdict"] == VERDICT_USABLE
    assert assess_equipment(conn, plate.uid)["verdict"] == VERDICT_BLOCKED

    first = apply_demonstrated_links(conn, batch_code=new_batch_code(), live_gate=False)
    assert first["plans_created"] == 1
    assert first["plans_already"] == 0
    assert first["type_links_created"] == 4
    assert first["equipment_links_created"] == 2
    assert first["newly_blocked"] == []
    assert first["usable_before"] == first["usable_after"]
    second = apply_demonstrated_links(conn, batch_code=new_batch_code(), live_gate=False)
    assert second["plans_created"] == 0
    assert second["type_links_created"] == 0
    assert second["equipment_links_created"] == 0

    service = MetrologyCheckService()
    created = conn.execute(
        """SELECT id, mode, periodicity_months, frequency_mode, control_type, check_template_id, active
           FROM qualite_metrology_plan
           WHERE equipment_id=? AND frequency_mode='calendar' AND control_type='Vérification'""",
        [plate.uid],
    ).fetchone()
    assert created["mode"] == "Interne"
    assert created["periodicity_months"] == 24
    assert created["frequency_mode"] == "calendar"
    assert int(created["check_template_id"]) == tamis["uid"]
    assert int(created["active"]) == 1
    offered = service.compatible_templates(plate.uid, int(created["id"]))
    assert [(item["name"], item["version"]) for item in offered] == [("Tamis à trous ≥ 4 mm", 1)]
    assert service.compatible_templates(plate.uid, calibration_id) == []
    assert service.compatible_templates(plate.uid, visual_id) == []
    plate_status = [
        row for row in list_status(conn, equipment_id=plate.uid, include_inactive=True)
        if row["plan_id"] == int(created["id"])
    ]
    assert plate_status[0]["metrology_situation"] == SITUATION_SANS_CONTROLE
    assert assess_equipment(conn, swelling.uid)["verdict"] == VERDICT_USABLE
    assert assess_equipment(conn, plate.uid)["verdict"] == VERDICT_BLOCKED

    def names(equipment_id, plan_id=None):
        return {item["name"] for item in service.compatible_templates(equipment_id, plan_id)}

    assert names(swelling.uid) == {plateau["name"]}
    assert names(ruler.uid) == {regle["name"]}
    assert names(spacer.uid) == {disque["name"]}
    assert names(manual.uid) == {dame["name"]}
    assert names(confirmed.uid) == {anneau["name"]}
    assert names(plate.uid, int(created["id"])) == {tamis["name"]}
    assert moule["name"] not in names(mould.uid, mould_plan_id)
    assert names(mould.uid, mould_plan_id) == set()
    assert tamis["name"] not in names(cloth.uid)
    assert dame["name"] not in names(automatic.uid)
    assert plaque["name"] not in names(bearing.uid)
    assert cone["name"] not in names(psa.uid)
    assert anneau["name"] not in names(unknown.uid)

    other_plans = conn.execute(
        """SELECT COUNT(*) FROM qualite_metrology_plan
           WHERE equipment_id<>? AND control_type='Vérification' AND frequency_mode='calendar'
             AND periodicity_months=24""",
        [plate.uid],
    ).fetchone()[0]
    assert other_plans == 0
    assert conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0] == operations_before
    assert tuple(conn.execute(
        "SELECT control_type, mode, periodicity_months, frequency_mode, check_template_id FROM qualite_metrology_plan WHERE id=?",
        [calibration_id],
    ).fetchone()) == tuple(before_calibration)
    assert tuple(conn.execute(
        "SELECT control_type, mode, periodicity_months, frequency_mode, check_template_id FROM qualite_metrology_plan WHERE id=?",
        [visual_id],
    ).fetchone()) == tuple(before_visual)
    assert tuple(conn.execute(
        "SELECT control_type, mode, periodicity_months FROM qualite_metrology_plan WHERE id=?",
        [mould_plan_id],
    ).fetchone()) == tuple(before_mould)

    batch = first["batch"]
    undone = rollback_template_link_batch(conn, batch)
    assert undone["deleted_plans"] == 1
    assert undone["deleted_links"] == 6
    assert conn.execute("SELECT id FROM qualite_metrology_plan WHERE id=?", [int(created["id"])]).fetchone() is None
    assert conn.execute("SELECT COUNT(*) FROM qualite_metrology_template_compatibility").fetchone()[0] == 0
    assert conn.execute("SELECT id FROM qualite_metrology_plan WHERE id=?", [calibration_id]).fetchone() is not None
    assert conn.execute("SELECT id FROM qualite_metrology_plan WHERE id=?", [visual_id]).fetchone() is not None
    assert conn.execute("SELECT id FROM qualite_metrology_plan WHERE id=?", [mould_plan_id]).fetchone() is not None
    assert conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0] == operations_before
    again = rollback_template_link_batch(conn, batch)
    assert again["already_rolled_back"] is True
    assert again["deleted_plans"] == 0
    assert again["deleted_links"] == 0
    with pytest.raises(TemplateLinkError):
        rollback_template_link_batch(conn, "template-link-531-inexistant")
    conn.close()
