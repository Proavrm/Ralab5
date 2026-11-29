"""Phase 1 — plan métrologique, dernière opération et migration idempotente."""
from __future__ import annotations

from datetime import date

import pytest

from app.core.database import connect_db
from app.models.qualite import (
    EquipmentCreateSchema,
    EquipmentUpdateSchema,
    MetrologyCreateSchema,
    MetrologyPlanCreateSchema,
    MetrologyPlanUpdateSchema,
    MetrologyUpdateSchema,
)
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.metrology_migration import apply_metrology_phase1
from app.services.metrology_status import (
    SITUATION_A_ECHEANCE,
    SITUATION_CONFORME,
    SITUATION_PLAN_A_CONFIGURER,
    SITUATION_SANS_CONTROLE,
    AmbiguousMetrologyPlanError,
    current_alerts,
    list_status,
)

TODAY = date(2026, 10, 7)


def test_last_dates_come_from_the_same_operation(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    metro = MetrologyRepository()
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2024-01-01",
        valid_until="2025-01-01",
        reference="OLD",
    ))
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2026-06-01",
        valid_until="2027-06-01",
        reference="NEW",
    ))
    fresh = EquipmentRepository().get(equipment.uid)
    assert fresh.last_metrology == "2026-06-01"
    assert fresh.next_metrology == "2027-06-01"


def test_expired_history_does_not_raise_an_alert(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    metro = MetrologyRepository()
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2024-01-01",
        valid_until="2025-01-01",
    ))
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2026-06-01",
        valid_until="2027-06-01",
    ))
    conn = connect_db()
    try:
        alerts = current_alerts(conn, days=60, today=TODAY)
    finally:
        conn.close()
    assert alerts == []


def test_due_date_is_performed_on_plus_periodicity(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="ETU",
        label="Étuve",
        metrology_required=True,
    ))
    from app.repositories.qualite_repository import MetrologyPlanRepository
    MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
        mode="Externe",
    ))
    created = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        performed_on="2026-10-15",
    ))
    assert created.valid_until == "2027-10-15"
    assert created.due_date_overridden is False


def test_etalonnage_and_verification_are_independent(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="BAL",
        label="Balance",
        etalonnage_interval=24,
        verification_interval=6,
        metrology_required=True,
    ))
    metro = MetrologyRepository()
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        performed_on="2026-01-15",
    ))
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Vérification",
        performed_on="2026-06-01",
    ))
    conn = connect_db()
    try:
        rows = list_status(conn, today=TODAY, equipment_type=None)
    finally:
        conn.close()
    by_type = {row["control_type"]: row for row in rows if row["equipment_id"] == equipment.uid}
    assert by_type["Étalonnage"]["last_valid_until"] == "2028-01-15"
    assert by_type["Étalonnage"]["metrology_situation"] == SITUATION_CONFORME
    assert by_type["Vérification"]["last_valid_until"] == "2026-12-01"
    assert by_type["Vérification"]["metrology_situation"] == SITUATION_A_ECHEANCE
    assert by_type["Vérification"]["days_until_due"] == (date(2026, 12, 1) - TODAY).days


def test_history_without_plan_is_to_configure(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="TAM",
        label="Tamis",
        metrology_required=True,
    ))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2025-01-01",
        valid_until="2026-01-01",
        notes="historique seul",
    ))
    conn = connect_db()
    try:
        rows = [row for row in list_status(conn, today=TODAY) if row["equipment_id"] == equipment.uid]
        kept = conn.execute(
            "SELECT notes FROM qualite_metrology WHERE equipment_id=?",
            (equipment.uid,),
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 1
    assert rows[0]["metrology_situation"] == SITUATION_PLAN_A_CONFIGURER
    assert kept[0]["notes"] == "historique seul"


def test_null_clears_a_metrology_field(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    created = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2026-01-01",
        valid_until="2027-01-01",
        provider="ACME",
    ))
    updated = MetrologyRepository().update(created.uid, MetrologyUpdateSchema(provider=None))
    assert updated.provider is None
    assert updated.valid_until == "2027-01-01"


def _scalar(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return next(iter(row.values()))
    try:
        return row[0]
    except Exception:
        return next(iter(row))


def test_migration_keeps_history_and_is_idempotent(db_path):
    conn = connect_db()
    conn.execute(
        """
        INSERT INTO qualite_equipment
            (code, label, category, status, etalonnage_interval, verification_interval, labo_code)
        VALUES ('BAL', 'Balance', 'Labo', 'En service', 24, 6, '')
        """
    )
    equipment_id = int(conn.execute("SELECT id FROM qualite_equipment WHERE code='BAL'").fetchone()["id"])
    conn.execute(
        """
        INSERT INTO qualite_metrology (equipment_id, control_type, status, performed_on, valid_until, notes)
        VALUES (?, 'Étalonnage', 'Valide', '2024-01-01', '2025-01-01', 'ligne-1')
        """,
        (equipment_id,),
    )
    conn.execute(
        """
        INSERT INTO qualite_metrology (equipment_id, control_type, status, performed_on, valid_until, notes)
        VALUES (?, 'Étalonnage', 'Valide', '2025-01-01', '2026-01-01', 'ligne-2')
        """,
        (equipment_id,),
    )
    conn.execute(
        """
        INSERT INTO qualite_equipment (code, label, category, status, labo_code)
        VALUES ('SON', 'Sonde', 'Labo', 'En service', '')
        """
    )
    sonde_id = int(conn.execute("SELECT id FROM qualite_equipment WHERE code='SON'").fetchone()["id"])
    conn.execute(
        """
        INSERT INTO qualite_metrology (equipment_id, notes)
        VALUES (?, 'sans periodicite')
        """,
        (sonde_id,),
    )
    conn.commit()

    apply_metrology_phase1(conn)
    conn.commit()
    notes = [row["notes"] for row in conn.execute("SELECT notes FROM qualite_metrology ORDER BY id")]
    plans = conn.execute("SELECT control_type, periodicity_months FROM qualite_metrology_plan ORDER BY control_type").fetchall()
    required = {
        row["code"]: row["metrology_required"]
        for row in conn.execute("SELECT code, metrology_required FROM qualite_equipment")
    }
    assert notes == ["ligne-1", "ligne-2", "sans periodicite"]
    assert [(row["control_type"], row["periodicity_months"]) for row in plans] == [
        ("Vérification", 6),
        ("Étalonnage", 24),
    ]
    assert required["BAL"] == 1
    assert required["SON"] == 1
    sonde_plans = _scalar(conn.execute(
        "SELECT COUNT(*) FROM qualite_metrology_plan WHERE equipment_id=?",
        (sonde_id,),
    ).fetchone())
    assert sonde_plans == 0

    apply_metrology_phase1(conn)
    conn.commit()
    assert _scalar(conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()) == 3
    assert _scalar(conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()) == 2
    conn.close()


def test_later_verification_does_not_replace_last_calibration(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="GAM", label="Gammadensimètre"))
    plans = MetrologyPlanRepository()
    plans.create(equipment.uid, MetrologyPlanCreateSchema(control_type="Étalonnage", periodicity_months=12))
    plans.create(equipment.uid, MetrologyPlanCreateSchema(control_type="Vérification", periodicity_months=3))
    metro = MetrologyRepository()
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        performed_on="2026-01-15",
        reference="CERT-ETA",
    ))
    metro.create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Vérification",
        performed_on="2026-09-01",
        status="Non conforme",
        reference="VER-1",
    ))
    fresh = EquipmentRepository().get(equipment.uid)
    assert fresh.last_metrology == "2026-01-15"
    assert fresh.next_metrology == "2027-01-15"
    assert fresh.last_calibration == "2026-01-15"
    assert fresh.next_calibration == "2027-01-15"
    history = metro.for_equipment(equipment.uid)
    assert [(row.control_type, row.performed_on, row.status) for row in history] == [
        ("Vérification", "2026-09-01", "Non conforme"),
        ("Étalonnage", "2026-01-15", "Valide"),
    ]


def test_two_plans_of_the_same_type_require_an_explicit_rule(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    plans = MetrologyPlanRepository()
    plans.create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification", periodicity_months=3, reference="interne",
    ))
    plans.create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification", periodicity_months=12, reference="externe",
    ))
    with pytest.raises(AmbiguousMetrologyPlanError):
        MetrologyRepository().create(MetrologyCreateSchema(
            equipment_id=equipment.uid,
            control_type="Vérification",
            performed_on="2026-03-01",
        ))
    conn = connect_db()
    try:
        count = conn.execute("SELECT COUNT(*) FROM qualite_metrology").fetchone()[0]
    finally:
        conn.close()
    assert count == 0


def test_operation_updates_only_its_plan(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="BAL",
        label="Balance",
        equipment_type="Balance",
        metrology_required=True,
    ))
    plans = MetrologyPlanRepository()
    quarterly = plans.create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification", periodicity_months=3, reference="trimestrielle",
    ))
    yearly = plans.create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Vérification", periodicity_months=12, reference="annuelle",
    ))
    created = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Vérification",
        metrology_plan_id=quarterly.uid,
        performed_on="2026-03-01",
    ))
    assert created.metrology_plan_id == quarterly.uid
    assert created.valid_until == "2026-06-01"
    assert created.due_date_overridden is False
    conn = connect_db()
    try:
        rows = list_status(conn, today=TODAY)
    finally:
        conn.close()
    by_plan = {row["plan_id"]: row for row in rows if row["equipment_id"] == equipment.uid}
    assert by_plan[quarterly.uid]["last_operation_id"] == created.uid
    assert by_plan[quarterly.uid]["last_performed_on"] == "2026-03-01"
    assert by_plan[quarterly.uid]["last_valid_until"] == "2026-06-01"
    assert by_plan[yearly.uid]["last_operation_id"] is None
    assert by_plan[yearly.uid]["metrology_situation"] == SITUATION_SANS_CONTROLE
    assert by_plan[yearly.uid]["equipment_type"] == "Balance"


def test_blank_due_date_is_computed(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="ETU", label="Étuve"))
    MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
    ))
    blank = MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        performed_on="2026-10-15",
        valid_until="",
    )
    spaces = MetrologyCreateSchema(valid_until="   ")
    assert blank.valid_until is None
    assert spaces.valid_until is None
    created = MetrologyRepository().create(blank)
    assert created.valid_until == "2027-10-15"
    assert created.due_date_overridden is False
    recomputed = MetrologyRepository().update(created.uid, MetrologyUpdateSchema(valid_until=""))
    assert recomputed.valid_until == "2027-10-15"
    assert recomputed.due_date_overridden is False
    assert recomputed.performed_on == "2026-10-15"


def test_saving_rule_months_keeps_recorded_due_dates(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="CMP", label="Comparateur"))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
    ))
    open_operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        metrology_plan_id=plan.uid,
        performed_on="2025-07-08",
    ))
    forced = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        metrology_plan_id=plan.uid,
        performed_on="2024-07-11",
        valid_until="2030-01-01",
    ))
    assert open_operation.valid_until is None
    assert forced.due_date_overridden is True

    MetrologyPlanRepository().update(plan.uid, MetrologyPlanUpdateSchema(periodicity_months=12))

    refreshed = MetrologyRepository().get(open_operation.uid)
    kept = MetrologyRepository().get(forced.uid)
    assert refreshed.valid_until is None
    assert refreshed.due_date_overridden is False
    assert kept.valid_until == "2030-01-01"
    assert kept.due_date_overridden is True

    MetrologyPlanRepository().update(plan.uid, MetrologyPlanUpdateSchema(periodicity_months=24))
    still_open = MetrologyRepository().get(open_operation.uid)
    still_forced = MetrologyRepository().get(forced.uid)
    assert still_open.valid_until is None
    assert still_forced.valid_until == "2030-01-01"
    following = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        metrology_plan_id=plan.uid,
        performed_on="2026-10-15",
    ))
    assert following.valid_until == "2028-10-15"


def test_historical_attachment_stays_unambiguous(db_path):
    conn = connect_db()
    conn.execute(
        """
        INSERT INTO qualite_equipment (code, label, category, status, labo_code)
        VALUES ('BAL', 'Balance', 'Labo', 'En service', '')
        """
    )
    equipment_id = int(conn.execute("SELECT id FROM qualite_equipment WHERE code='BAL'").fetchone()["id"])
    conn.execute(
        """
        INSERT INTO qualite_metrology
            (equipment_id, control_type, status, performed_on, valid_until, notes)
        VALUES (?, 'Étalonnage', 'Valide', '2024-05-01', '2025-05-01', 'eta-ancien')
        """,
        (equipment_id,),
    )
    conn.execute(
        """
        INSERT INTO qualite_metrology
            (equipment_id, control_type, status, performed_on, valid_until, notes)
        VALUES (?, 'Vérification', 'Valide', '2024-06-01', '2024-09-01', 'ver-ancien')
        """,
        (equipment_id,),
    )
    conn.execute(
        """
        INSERT INTO qualite_equipment (code, label, category, status, labo_code)
        VALUES ('SON', 'Sonde', 'Métrologie', 'En service', '')
        """
    )
    orphan_id = int(conn.execute("SELECT id FROM qualite_equipment WHERE code='SON'").fetchone()["id"])
    conn.execute(
        """
        INSERT INTO qualite_metrology (equipment_id, control_type, notes, performed_on)
        VALUES (?, 'Étalonnage', 'sans regle', '2023-01-01')
        """,
        (orphan_id,),
    )
    conn.commit()

    apply_metrology_phase1(conn)
    conn.commit()
    conn.execute(
        """
        INSERT INTO qualite_metrology_plan (equipment_id, control_type, periodicity_months, active)
        VALUES (?, 'Étalonnage', 12, 1)
        """,
        (equipment_id,),
    )
    conn.execute(
        """
        INSERT INTO qualite_metrology_plan (equipment_id, control_type, periodicity_months, active, reference)
        VALUES (?, 'Vérification', 3, 1, 'interne')
        """,
        (equipment_id,),
    )
    conn.execute(
        """
        INSERT INTO qualite_metrology_plan (equipment_id, control_type, periodicity_months, active, reference)
        VALUES (?, 'Vérification', 12, 1, 'externe')
        """,
        (equipment_id,),
    )
    conn.commit()

    apply_metrology_phase1(conn)
    conn.commit()
    rows = conn.execute(
        "SELECT notes, control_type, performed_on, valid_until, metrology_plan_id FROM qualite_metrology ORDER BY id"
    ).fetchall()
    assert [(row["notes"], row["performed_on"], row["valid_until"]) for row in rows] == [
        ("eta-ancien", "2024-05-01", "2025-05-01"),
        ("ver-ancien", "2024-06-01", "2024-09-01"),
        ("sans regle", "2023-01-01", None),
    ]
    etalonnage_plan = conn.execute(
        "SELECT id FROM qualite_metrology_plan WHERE equipment_id=? AND control_type='Étalonnage'",
        (equipment_id,),
    ).fetchone()["id"]
    assert rows[0]["metrology_plan_id"] == etalonnage_plan
    assert rows[1]["metrology_plan_id"] is None
    assert rows[2]["metrology_plan_id"] is None

    apply_metrology_phase1(conn)
    conn.commit()
    again = conn.execute(
        "SELECT notes, metrology_plan_id FROM qualite_metrology ORDER BY id"
    ).fetchall()
    assert [row["notes"] for row in again] == ["eta-ancien", "ver-ancien", "sans regle"]
    assert again[0]["metrology_plan_id"] == etalonnage_plan
    assert again[1]["metrology_plan_id"] is None
    assert _scalar(conn.execute("SELECT COUNT(*) FROM qualite_metrology_plan").fetchone()) == 3
    conn.close()


def test_removing_the_last_plan_keeps_follow_up_and_history(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="CMP",
        label="Comparateur",
        metrology_required=False,
    ))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
    ))
    assert EquipmentRepository().get(equipment.uid).metrology_required is True
    created = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        control_type="Étalonnage",
        performed_on="2026-01-01",
        reference="CERT",
    ))
    with pytest.raises(Exception) as refused:
        MetrologyPlanRepository().delete(plan.uid)
    assert "Désactivez" in str(refused.value)
    MetrologyPlanRepository().update(plan.uid, MetrologyPlanUpdateSchema(active=False))
    fresh = EquipmentRepository().get(equipment.uid)
    history = MetrologyRepository().for_equipment(equipment.uid)
    assert fresh.metrology_required is True
    assert len(history) == 1
    assert history[0].uid == created.uid
    assert history[0].reference == "CERT"
    assert history[0].metrology_plan_id == plan.uid
    conn = connect_db()
    try:
        rows = [row for row in list_status(conn, today=TODAY) if row["equipment_id"] == equipment.uid]
    finally:
        conn.close()
    assert rows[0]["metrology_situation"] == SITUATION_PLAN_A_CONFIGURER


def test_equipment_search_includes_equipment_type(db_path):
    EquipmentRepository().create(EquipmentCreateSchema(
        code="X1",
        label="Appareil",
        equipment_type="Balance",
    ))
    found = EquipmentRepository().all(search="Balance")
    assert [row.code for row in found] == ["X1"]


def test_certificate_upload_uses_existing_document_table(db_path, tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api import qualite as qualite_api

    storage = tmp_path / "storage" / "qualite" / "metrology"
    monkeypatch.setattr(qualite_api, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(qualite_api, "METROLOGY_STORAGE_ROOT", storage)
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2026-10-15",
        valid_until="2027-10-15",
    ))
    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    created = client.post(
        f"/api/qualite/metrology/{operation.uid}/documents/upload",
        files={"file": ("certificat.pdf", b"%PDF-1.4 certificat", "application/pdf")},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["file_name"] == "certificat.pdf"
    assert body["stored_path"].startswith(f"qualite/metrology/{operation.uid}/")
    listed = client.get(f"/api/qualite/metrology/{operation.uid}/documents")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    removed = client.delete(f"/api/qualite/metrology/documents/{body['uid']}")
    assert removed.status_code == 204
    assert client.get(f"/api/qualite/metrology/{operation.uid}/documents").json() == []


def test_equipment_with_history_cannot_be_deleted(db_path):
    from app.services.equipment_retention import EquipmentRetentionError

    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="BAL", label="Balance"))
    MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment.uid,
        performed_on="2026-01-01",
    ))
    with pytest.raises(EquipmentRetentionError):
        EquipmentRepository().delete(equipment.uid)
    assert EquipmentRepository().get(equipment.uid) is not None
    assert len(MetrologyRepository().for_equipment(equipment.uid)) == 1


def test_unused_equipment_and_unused_plan_can_be_deleted(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="TMP", label="Saisie erronée"))
    plan = MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
    ))
    assert MetrologyPlanRepository().delete(plan.uid) is True
    assert EquipmentRepository().delete(equipment.uid) is True
    assert EquipmentRepository().get(equipment.uid) is None


def test_type_suggestion_stays_unwritten_until_applied(db_path):
    from app.services.equipment_type_catalog import suggest_equipment_type

    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="T315",
        label="TAMIS 315",
        category="Tamis",
    ))
    assert suggest_equipment_type(equipment) == "Tamis"
    assert not EquipmentRepository().get(equipment.uid).equipment_type
    updated, skipped = EquipmentRepository().apply_type_suggestions([equipment.uid])
    assert (updated, skipped) == (1, 0)
    assert EquipmentRepository().get(equipment.uid).equipment_type == "Tamis"
    updated, skipped = EquipmentRepository().apply_type_suggestions([equipment.uid])
    assert (updated, skipped) == (0, 1)


def test_qualify_changes_only_the_chosen_fields(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="S1",
        label="Série",
        usage_scope="Terrain",
        notes="garder",
        status="En service",
    ))
    EquipmentRepository().qualify([equipment.uid], {
        "equipment_type": "Tamis",
        "usage_scope": "Labo",
    })
    fresh = EquipmentRepository().get(equipment.uid)
    assert fresh.equipment_type == "Tamis"
    assert fresh.usage_scope == "Labo"
    assert fresh.notes == "garder"
    assert fresh.status == "En service"
    assert fresh.label == "Série"


def test_equipment_update_stores_metrology_required_as_integer(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="EQ-BOOL",
        label="Équipement",
        metrology_required=False,
    ))
    enabled = EquipmentRepository().update(
        equipment.uid,
        EquipmentUpdateSchema(metrology_required=True, label="Équipement suivi"),
    )
    assert enabled is not None
    assert enabled.metrology_required is True
    assert enabled.label == "Équipement suivi"
    disabled = EquipmentRepository().update(
        equipment.uid,
        EquipmentUpdateSchema(metrology_required=False),
    )
    assert disabled is not None
    assert disabled.metrology_required is False
    conn = connect_db()
    try:
        stored = conn.execute(
            "SELECT metrology_required FROM qualite_equipment WHERE id=?",
            [equipment.uid],
        ).fetchone()["metrology_required"]
    finally:
        conn.close()
    assert stored in (0, False)
    assert int(stored) == 0


def test_out_of_service_plan_without_operation_is_sans_controle_on_the_full_park(db_path):
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="HS1",
        label="Balance stockée",
        status="HS",
        metrology_required=True,
    ))
    MetrologyPlanRepository().create(equipment.uid, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=12,
    ))
    conn = connect_db()
    try:
        parked = [
            row for row in list_status(conn, today=TODAY, include_inactive=True, include_not_applicable=True)
            if row["equipment_id"] == equipment.uid
        ]
        pilot = [
            row for row in list_status(conn, today=TODAY, include_inactive=False)
            if row["equipment_id"] == equipment.uid
        ]
    finally:
        conn.close()
    assert parked[0]["metrology_situation"] == SITUATION_SANS_CONTROLE
    assert pilot == []
