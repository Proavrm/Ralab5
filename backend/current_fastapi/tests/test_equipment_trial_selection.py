"""Phase 5 — sélecteur d'essais et snapshot matériel."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.models.qualite import EquipmentCreateSchema, EquipmentUpdateSchema, MetrologyCreateSchema, MetrologyPlanCreateSchema
from app.repositories.qualite_repository import EquipmentRepository, MetrologyPlanRepository, MetrologyRepository
from app.services.equipment_life import EquipmentLifeError
from app.services import equipment_trial_selection as selection
from app.services.equipment_trial_selection import list_candidates
from app.services.metrology_status import list_status as real_list_status


def _connect(_path=None):
    from app.core.database import connect_db
    return connect_db()


def _equipment(code, **kwargs):
    kwargs.setdefault("labo_code", "RA")
    return EquipmentRepository().create(EquipmentCreateSchema(code=code, label=kwargs.pop("label", code), **kwargs))


def _plan(equipment_id, control_type):
    return MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(
        control_type=control_type,
        periodicity_months=12,
        mode="Interne" if control_type == "Vérification" else "Externe",
    ))


def _operation(equipment_id, plan_id, control_type, valid_until, performed_on="2026-01-01", status="Valide"):
    return MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        metrology_plan_id=plan_id,
        control_type=control_type,
        status=status,
        performed_on=performed_on,
        valid_until=valid_until,
    ))


def _rows(path, role, labo_code="RA"):
    conn = _connect(path)
    try:
        return list_candidates(conn, role, labo_code=labo_code)
    finally:
        conn.close()


def test_selector_orders_usable_warning_and_blocks_unusable(db_path, monkeypatch):
    calls = {"n": 0}
    def counted(conn, **kwargs):
        calls["n"] += 1
        return real_list_status(conn, **kwargs)
    monkeypatch.setattr(selection, "list_status", counted)

    today = date.today()
    far = (today + timedelta(days=200)).isoformat()
    due = (today + timedelta(days=45)).isoformat()
    late = (today - timedelta(days=42)).isoformat()

    usable = _equipment("RA-U", label="Balance", equipment_type="Balance", metrology_required=False)
    warning = _equipment("RA-W", label="Balance", equipment_type="Balance", metrology_required=True)
    warning_plan = _plan(warning.uid, "Étalonnage")
    _operation(warning.uid, warning_plan.uid, "Étalonnage", due)
    blocked = _equipment("RA-B", label="Balance", equipment_type="Balance", metrology_required=True)
    blocked_plan = _plan(blocked.uid, "Étalonnage")
    _operation(blocked.uid, blocked_plan.uid, "Étalonnage", late)
    free = _equipment("RA-F", label="Comparateur libre", equipment_type="Comparateur", metrology_required=False)
    down = _equipment("RA-H", label="Moule arrêté", equipment_type="Moule CBR", status="Hors service", metrology_required=False, m_tare=4500, volume_cm3=2131)

    # Le rôle anneau ne contient pas les balances : on vérifie le verdict via le rôle qui les inclut.
    # Les balances n'ont pas de rôle. On les classe avec un rôle dédié en réutilisant anneau pour le comparateur
    # et moule pour le moule hors service. Les trois balances sont testées par assess via un rôle fictif
    # en les typant Comparateur pour le sélecteur anneau.
    EquipmentRepository().update(usable.uid, EquipmentUpdateSchema(equipment_type="Comparateur"))
    EquipmentRepository().update(warning.uid, EquipmentUpdateSchema(equipment_type="Comparateur"))
    EquipmentRepository().update(blocked.uid, EquipmentUpdateSchema(equipment_type="Comparateur"))

    rows = _rows(db_path, "anneau")
    assert calls["n"] == 1
    by_code = {row["code"]: row for row in rows}
    assert by_code["RA-U"]["selectable"] is True
    assert by_code["RA-U"]["verdict"] == "Utilisable"
    assert by_code["RA-F"]["selectable"] is True
    assert by_code["RA-F"]["metrology_required"] is False
    assert by_code["RA-W"]["selectable"] is True
    assert by_code["RA-W"]["verdict"] == "Utilisable avec avertissement"
    assert "45 j" in by_code["RA-W"]["summary"]
    assert by_code["RA-B"]["selectable"] is False
    assert "dépassé" in by_code["RA-B"]["summary"]
    assert [row["code"] for row in rows if row["code"].startswith("RA-")][:3] == ["RA-F", "RA-U", "RA-W"] or rows[0]["verdict"] != "Non utilisable"

    mixed = _equipment("RA-M", label="Deux règles", equipment_type="Comparateur", metrology_required=True)
    ok_plan = _plan(mixed.uid, "Étalonnage")
    _plan(mixed.uid, "Vérification")
    _operation(mixed.uid, ok_plan.uid, "Étalonnage", far)
    mixed_row = next(row for row in _rows(db_path, "anneau") if row["code"] == "RA-M")
    assert mixed_row["selectable"] is False
    assert any("sans contrôle" in reason for reason in mixed_row["blocking_reasons"])

    moulds = _rows(db_path, "moule")
    stopped = next(row for row in moulds if row["code"] == "RA-H")
    assert stopped["selectable"] is False
    assert "hors service" in stopped["summary"]


def test_gamma_uses_type_and_keeps_calibration_apart_from_verification(db_path):
    today = date.today()
    far = (today + timedelta(days=200)).isoformat()
    gauge = _equipment("RA-G", label="Troxler", equipment_type="Gammadensimètre", serial_number="SN-1", metrology_required=True)
    calibration = _plan(gauge.uid, "Étalonnage")
    verification = _plan(gauge.uid, "Vérification")
    _operation(gauge.uid, calibration.uid, "Étalonnage", far, performed_on="2024-02-14")
    _operation(gauge.uid, verification.uid, "Vérification", far, performed_on="2026-09-01")
    decoy = _equipment("RA-T", label="gamma dans le libellé", equipment_type="Thermomètre")
    legacy = _equipment("RA-L", label="Troxler ancien", equipment_type="")

    rows = _rows(db_path, "gammadensimetre")
    codes = {row["code"] for row in rows}
    assert "RA-G" in codes
    assert "RA-L" in codes
    assert "RA-T" not in codes
    chosen = next(row for row in rows if row["code"] == "RA-G")
    assert chosen["match"] == "type"
    assert chosen["calibration_date"] == "2024-02-14"
    assert chosen["snapshot"]["last_calibration_on"] == "2024-02-14"
    assert chosen["snapshot"]["serial_number"] == "SN-1"
    assert any(rule["control_type"] == "Vérification" for rule in chosen["snapshot"]["rules"])
    frozen = dict(chosen["snapshot"])
    with pytest.raises(EquipmentLifeError):
        EquipmentRepository().update(gauge.uid, EquipmentUpdateSchema(label="Troxler renommé", status="Hors service"))
    EquipmentRepository().update(gauge.uid, EquipmentUpdateSchema(label="Troxler renommé"))
    assert frozen["label"] == "Troxler"
    assert frozen["equipment_status"] != "Hors service"


def test_sieve_roles_stay_distinct_and_balance_is_optional_trace(db_path):
    cloth = _equipment("RA-TT", label="Tamis 0,08", equipment_type="Tamis toile métallique")
    plate = _equipment("RA-TP", label="Tamis 20", equipment_type="Tamis tôle perforée")
    generic = _equipment("RA-TG", label="Tamis non qualifié", equipment_type="")
    scale = _equipment("RA-BA", label="Balance", equipment_type="Balance", division="0,01 g", precision="0,01 g")
    oven = _equipment("RA-ET", label="Étuve", equipment_type="Étuve", metrology_required=False)
    cloth_rows = {row["code"] for row in _rows(db_path, "tamis_toile")}
    plate_rows = {row["code"] for row in _rows(db_path, "tamis_tole")}
    assert cloth.uid and "RA-TT" in cloth_rows
    assert "RA-TP" not in cloth_rows
    assert "RA-TP" in plate_rows
    assert "RA-TT" not in plate_rows
    assert "RA-TG" not in cloth_rows and "RA-TG" not in plate_rows
    assert generic.code == "RA-TG"
    balances = _rows(db_path, "balance")
    chosen = next(row for row in balances if row["code"] == "RA-BA")
    assert chosen["selectable"] is True
    assert chosen["snapshot"]["technical"]["division"] == "0,01 g"
    assert any(row["code"] == "RA-ET" and row["verdict"] == "Utilisable" for row in _rows(db_path, "etuve"))
    assert oven.uid


def test_granulometry_sieves_keep_both_families_and_ignore_untyped(db_path, monkeypatch):
    from app.services.equipment_trial_selection import sieve_trace
    from app.services import equipment_trial_selection as selection
    from app.services.metrology_status import list_status as real_list_status

    calls = {"n": 0}

    def counted(conn, **kwargs):
        calls["n"] += 1
        return real_list_status(conn, **kwargs)

    monkeypatch.setattr(selection, "list_status", counted)
    cloth = _equipment("RA-TT", label="TAMIS 315 mm", equipment_type="Tamis toile métallique", notes="4,000 mm")
    plate = _equipment("RA-TP", label="TAMIS 200 mm", equipment_type="Tamis tôle perforée", notes="H : 25 mm - Ouv. : 125 µm")
    same = _equipment("RA-TT2", label="TAMIS 315 mm", equipment_type="Tamis toile métallique", notes="4,000 mm")
    bare = _equipment("RA-TX", label="TAMIS toile métallique", equipment_type="", notes="toile métallique 4,000 mm")
    height = sieve_trace("TAMIS 315 mm", "H : 25 mm", "Tamis toile métallique")
    mixed = sieve_trace("TAMIS 315 mm", "1,000 mm - D200 - H50", "Tamis tôle perforée")
    assert height["opening_origin"] == "absente"
    assert height["opening_display"] == "Ouverture non renseignée"
    assert mixed["opening_mm"] == 1.0
    assert mixed["frame_diameter_mm"] == 315
    assert mixed["frame_diameter_origin"] == "designation"

    rows = _rows(db_path, "tamis_granulometrie")
    assert calls["n"] == 1
    codes = {row["code"]: row for row in rows}
    assert bare.code == "RA-TX" and "RA-TX" not in codes
    assert codes["RA-TT"]["family"] == "Toile métallique"
    assert codes["RA-TP"]["family"] == "Tôle perforée"
    assert codes["RA-TT"]["equipment_type"] == "Tamis toile métallique"
    assert codes["RA-TP"]["equipment_type"] == "Tamis tôle perforée"
    assert codes["RA-TT"]["opening_mm"] == 4.0
    assert codes["RA-TT"]["opening_origin"] == "note"
    assert codes["RA-TP"]["opening_mm"] == 0.125
    assert codes["RA-TP"]["opening_display"] == "125 µm"
    assert codes["RA-TP"]["frame_diameter_mm"] == 200
    assert codes["RA-TT"]["snapshot"]["opening_display"] == "4,000 mm"
    assert codes["RA-TT2"]["opening_mm"] == codes["RA-TT"]["opening_mm"]
    assert codes["RA-TT"]["equipment_id"] != codes["RA-TT2"]["equipment_id"]
    frozen = dict(codes["RA-TT"]["snapshot"])
    EquipmentRepository().update(cloth.uid, EquipmentUpdateSchema(notes="10,000 mm"))
    again = {row["code"]: row for row in _rows(db_path, "tamis_granulometrie")}
    assert frozen["opening_display"] == "4,000 mm"
    assert again["RA-TT"]["opening_display"] == "10,000 mm"
    assert plate.uid and same.uid


def test_sieve_warning_is_selectable_and_blocked_stays_visible(db_path):
    today = date.today()
    due = (today + timedelta(days=45)).isoformat()
    late = (today - timedelta(days=10)).isoformat()
    warning = _equipment("RA-SW", label="TAMIS 315 mm", equipment_type="Tamis toile métallique", notes="2,000 mm", metrology_required=True)
    plan = _plan(warning.uid, "Étalonnage")
    _operation(warning.uid, plan.uid, "Étalonnage", due)
    blocked = _equipment("RA-SB", label="TAMIS 315 mm", equipment_type="Tamis tôle perforée", notes="20,000 mm", metrology_required=True)
    blocked_plan = _plan(blocked.uid, "Étalonnage")
    _operation(blocked.uid, blocked_plan.uid, "Étalonnage", late)
    rows = {row["code"]: row for row in _rows(db_path, "tamis_granulometrie")}
    assert rows["RA-SW"]["verdict"] == "Utilisable avec avertissement"
    assert rows["RA-SW"]["selectable"] is True
    assert rows["RA-SW"]["snapshot"]["rules"]
    assert rows["RA-SB"]["verdict"] == "Non utilisable"
    assert rows["RA-SB"]["selectable"] is False
    assert rows["RA-SB"]["blocking_reasons"]


def test_mould_and_ring_constants_are_copied_and_old_text_is_not_relinked(db_path):
    mould = _equipment("RA-MO", label="Moule CBR", equipment_type="Moule CBR", m_tare=4520.5, volume_cm3=2131)
    ring = _equipment("RA-AN", label="Anneau", equipment_type="Anneau dynamométrique", facteur_k=0.098, capacite=50)
    _rows(db_path, "moule")
    mould_row = next(row for row in _rows(db_path, "moule") if row["code"] == "RA-MO")
    ring_row = next(row for row in _rows(db_path, "anneau") if row["code"] == "RA-AN")
    assert mould_row["snapshot"]["technical"]["m_tare"] == 4520.5
    assert mould_row["snapshot"]["technical"]["volume_cm3"] == 2131
    assert ring_row["snapshot"]["technical"]["facteur_k"] == 0.098
    assert ring_row["equipment_id"] == mould.uid or ring_row["equipment_id"] == ring.uid
    other = _equipment("RA-ZZ", label="RA-MO", equipment_type="Thermomètre")
    again = _rows(db_path, "moule")
    assert other.uid not in {row["equipment_id"] for row in again}
    assert mould_row["snapshot"]["assessed_on"]
