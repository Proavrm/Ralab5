"""Fréquence évolutive 1 / an => 2 ans."""
from __future__ import annotations

import pytest

from app.core.database import connect_db, ensure_ralab5_schema, get_db_path
from app.models.metrology_check import CheckItemWrite, CheckTemplateWrite
from app.models.qualite import EquipmentCreateSchema, MetrologyCreateSchema
from app.repositories.metrology_reference_repository import MetrologyReferenceRepository
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.equipment_usability import VERDICT_BLOCKED, VERDICT_USABLE, assess_equipment
from app.services.metrology_check_service import MetrologyCheckService
from app.services.metrology_staged_frequency import (
    StagedFrequencyError,
    apply_staged_plans,
    change_plan_phase,
    new_batch_code,
    rollback_staged_batch,
)
from app.services.metrology_template_link import record_compatibility


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "staged.db"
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
        status="En service",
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


def test_historical_park_starts_biennial_and_future_equipment_starts_annual(db_path):
    dame = _template("dame_proctor", "Dame Proctor", "Dame Proctor")
    plateau = _template("plateau_gonflement", "Plateau de gonflement", "Plateau de gonflement")
    regle = _template("regle_araser", "Règle à araser", "Règle à araser")
    disque = _template("disque_cbr", "Disque d'espacement CBR", "Disque d'espacement CBR")
    anneau = _template("anneau_surcharge", "Anneau de surcharge 2,3 kg", "Anneau de surcharge 2,3 kg")
    moule = _template("moule_cbr", "Moule CBR fendu", "Moule CBR fendu")
    _template("casagrande", "Appareil de Casagrande", "Appareil de Casagrande")

    swelling = _equipment("RA PG 001", "Plateau de gonflement")
    ruler = _equipment("RA RA 001", "Règle à araser")
    spacer = _equipment("RA DI 001", "Disque d'espacement")
    ring = _equipment("RA SU 001", "Anneau de surcharge", notes="Demi lune 2,3kg")
    unknown = _equipment("RA SU 099", "Anneau de surcharge", notes="masse non confirmée")
    manual = _equipment("RA DN 001", "Dame de compactage", notes="Normale Manuelle")
    automatic = _equipment("RA DN 003", "Dame de compactage", notes="Normale Auto NF")
    mould = _equipment("RA MO 001", "Moule CBR")
    sieve = _equipment("RA TA 024", "Tamis tôle perforée", required=True)
    balance = _equipment("RA BA 001", "Balance", required=True)

    conn = connect_db(db_path)
    sieve_plan = conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, periodicity_months, mode, active, frequency_mode, check_template_id)
           VALUES (?,'Vérification',24,'Interne',1,'calendar',NULL)""",
        [sieve.uid],
    ).lastrowid
    balance_plan = conn.execute(
        """INSERT INTO qualite_metrology_plan
           (equipment_id, control_type, periodicity_months, mode, active)
           VALUES (?,'Vérification',1,'Interne',1)""",
        [balance.uid],
    ).lastrowid
    record_compatibility(conn, template_id=disque["uid"], equipment_type="Disque d'espacement")
    record_compatibility(conn, template_id=dame["uid"], equipment_type="Dame de compactage", equipment_id=manual.uid)
    record_compatibility(conn, template_id=anneau["uid"], equipment_type="Anneau de surcharge", equipment_id=ring.uid)
    conn.execute(
        "UPDATE qualite_equipment SET created_at='2020-01-01' WHERE id=?",
        [swelling.uid],
    )
    conn.commit()
    sieve_before = conn.execute(
        "SELECT periodicity_months, frequency_mode, frequency_phase FROM qualite_metrology_plan WHERE id=?",
        [sieve_plan],
    ).fetchone()
    balance_before = conn.execute(
        "SELECT periodicity_months, mode, frequency_mode FROM qualite_metrology_plan WHERE id=?",
        [balance_plan],
    ).fetchone()
    assert assess_equipment(conn, swelling.uid)["verdict"] == VERDICT_USABLE

    first = apply_staged_plans(conn, batch_code=new_batch_code(), live_gate=False)
    assert first["plans_created"] == 5
    assert first["newly_blocked"] == 5
    assert first["usable_before"] == 5
    assert assess_equipment(conn, swelling.uid)["verdict"] == VERDICT_BLOCKED
    second = apply_staged_plans(conn, batch_code=new_batch_code(), live_gate=False)
    assert second["plans_created"] == 0
    assert second["plans_already"] == 5

    service = MetrologyCheckService()
    expected = {
        swelling.uid: plateau,
        ruler.uid: regle,
        spacer.uid: disque,
        ring.uid: anneau,
        manual.uid: dame,
    }
    for equipment_id, template in expected.items():
        plan = conn.execute(
            """SELECT id, frequency_text, frequency_mode, frequency_phase, periodicity_months,
                      initial_periodicity_months, nominal_periodicity_months, transition_mode, mode
               FROM qualite_metrology_plan
               WHERE equipment_id=? AND frequency_mode='staged_calendar'""",
            [equipment_id],
        ).fetchone()
        assert plan["frequency_text"] == "1 / an => 2 ans"
        assert plan["frequency_phase"] == "nominal"
        assert plan["periodicity_months"] == 24
        assert plan["initial_periodicity_months"] == 12
        assert plan["nominal_periodicity_months"] == 24
        assert plan["transition_mode"] == "manual"
        assert plan["mode"] == "Interne"
        offered = service.compatible_templates(equipment_id, int(plan["id"]))
        assert [item["uid"] for item in offered] == [template["uid"]]
        situation = conn.execute(
            "SELECT COUNT(*) FROM qualite_metrology WHERE metrology_plan_id=?",
            [int(plan["id"])],
        ).fetchone()[0]
        assert situation == 0

    assert conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_plan WHERE equipment_id=?",
        [mould.uid],
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_plan WHERE equipment_id=?",
        [automatic.uid],
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_plan WHERE equipment_id=?",
        [unknown.uid],
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_plan p JOIN qualite_equipment e ON e.id=p.equipment_id WHERE e.equipment_type='Appareil de Casagrande'"
    ).fetchone()[0] == 0
    assert tuple(conn.execute(
        "SELECT periodicity_months, frequency_mode, frequency_phase FROM qualite_metrology_plan WHERE id=?",
        [sieve_plan],
    ).fetchone()) == tuple(sieve_before)
    assert tuple(conn.execute(
        "SELECT periodicity_months, mode, frequency_mode FROM qualite_metrology_plan WHERE id=?",
        [balance_plan],
    ).fetchone()) == tuple(balance_before)

    future = _equipment("RA PG 900", "Plateau de gonflement")
    conn.execute("UPDATE qualite_equipment SET created_at='2018-05-01' WHERE id=?", [future.uid])
    conn.commit()
    rule = MetrologyReferenceRepository().get_row(conn.execute(
        """SELECT id FROM qualite_metrology_reference
           WHERE equipment_type='Plateau de gonflement' AND frequency_mode='staged_calendar'"""
    ).fetchone()[0])
    copied = MetrologyPlanRepository().create_from_reference(future.uid, rule, [])
    assert copied.frequency_phase == "initial"
    assert copied.periodicity_months == 12
    assert copied.frequency_text == "1 / an => 2 ans"
    assert copied.nominal_periodicity_months == 24

    operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=future.uid,
        metrology_plan_id=copied.uid,
        control_type="Vérification",
        status="Valide",
        performed_on="2026-01-15",
    ))
    assert operation.valid_until == "2027-01-15"
    older = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=future.uid,
        metrology_plan_id=copied.uid,
        control_type="Vérification",
        status="Valide",
        performed_on="2024-01-15",
    ))
    with pytest.raises(StagedFrequencyError):
        change_plan_phase(conn, copied.uid, "nominal", "", "Marco")
    changed = change_plan_phase(conn, copied.uid, "nominal", "Validation du responsable métrologie", "Marco")
    assert changed["previous_phase"] == "initial"
    assert changed["phase"] == "nominal"
    assert changed["due_recalculated"] is True
    latest = conn.execute(
        "SELECT valid_until FROM qualite_metrology WHERE id=?",
        [operation.uid],
    ).fetchone()[0]
    assert latest == "2028-01-15"
    assert conn.execute(
        "SELECT valid_until FROM qualite_metrology WHERE id=?",
        [older.uid],
    ).fetchone()[0] == "2025-01-15"
    trace = conn.execute(
        """SELECT previous_phase, new_phase, changed_by, reason
           FROM qualite_metrology_plan_phase WHERE id=?""",
        [changed["phase_log_id"]],
    ).fetchone()
    assert tuple(trace) == ("initial", "nominal", "Marco", "Validation du responsable métrologie")
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=future.uid,
        metrology_plan_id=copied.uid,
        control_type="Vérification",
        status="Non conforme",
        performed_on="2026-06-01",
    ))
    assert conn.execute(
        "SELECT frequency_phase FROM qualite_metrology_plan WHERE id=?",
        [copied.uid],
    ).fetchone()[0] == "nominal"

    links_before = conn.execute("SELECT COUNT(*) FROM qualite_metrology_template_compatibility").fetchone()[0]
    undone = rollback_staged_batch(conn, first["batch"])
    assert undone["deleted_plans"] == 5
    assert undone["restored_requirements"] == 5
    assert conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_plan WHERE frequency_mode='staged_calendar' AND equipment_id<>?",
        [future.uid],
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT metrology_required FROM qualite_equipment WHERE id=?",
        [swelling.uid],
    ).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM qualite_metrology_template_compatibility").fetchone()[0] == links_before
    assert conn.execute("SELECT id FROM qualite_metrology_plan WHERE id=?", [sieve_plan]).fetchone() is not None
    again = rollback_staged_batch(conn, first["batch"])
    assert again["already_rolled_back"] is True
    assert again["deleted_plans"] == 0
    conn.close()
