"""Fiche collective et normalisation des numéros de série. Base jetable seulement."""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from app.models.qualite import (
    EquipmentCreateSchema,
    EquipmentUpdateSchema,
    MetrologyCreateSchema,
    MetrologyDocumentCreateSchema,
    MetrologyPlanCreateSchema,
    MetrologyPlanUpdateSchema,
    MetrologyUpdateSchema,
)
from app.repositories.qualite_repository import (
    EquipmentRepository,
    MetrologyDocumentRepository,
    MetrologyPlanRepository,
    MetrologyRepository,
)
from app.services.equipment_bulk import (
    EquipmentBulkError,
    apply_bulk_update,
    apply_collective_plans,
    common_documents,
    document_share_token,
    remove_shared_copies,
    share_document,
)
from app.services.serial_dot_zero import SerialCorrectionError, apply_plans, classify_serial, observe_cell
from import_liste_ars import excel_text
from tests.postgres_isolation import activate_disposable_postgres

DATABASE = "ralab5_beta_tmp_bulk"


@pytest.fixture(scope="module", autouse=True)
def _drop_database():
    yield
    from tests.postgres_isolation import _admin

    with _admin("postgres") as connection:
        current = connection.execute("SELECT current_database()").fetchone()[0]
        if current != "postgres":
            raise RuntimeError(current)
        connection.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (DATABASE,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{DATABASE}"')


@pytest.fixture
def env(monkeypatch):
    activate_disposable_postgres(monkeypatch, database=DATABASE)
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != DATABASE:
            raise RuntimeError("mauvaise base")
        before = connection.execute(
            "SELECT count(*) FROM qualite_equipment WHERE code NOT LIKE 'ZZ-BULK-%'"
        ).fetchone()[0]
    yield
    with connect_domain("core") as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != DATABASE:
            raise RuntimeError("mauvaise base")
        rows = connection.execute("SELECT id FROM qualite_equipment WHERE code LIKE 'ZZ-BULK-%'").fetchall()
        for row in rows:
            _purge(connection, int(row["id"]))
        after = connection.execute(
            "SELECT count(*) FROM qualite_equipment WHERE code NOT LIKE 'ZZ-BULK-%'"
        ).fetchone()[0]
        left = connection.execute(
            "SELECT count(*) FROM qualite_equipment WHERE code LIKE 'ZZ-BULK-%'"
        ).fetchone()[0]
    assert after == before
    assert left == 0


def _purge(connection, equipment_id: int) -> None:
    connection.execute(
        "DELETE FROM qualite_metrology_check_session WHERE equipment_id=?",
        [equipment_id],
    )
    connection.execute(
        """
        DELETE FROM qualite_metrology_control_link
        WHERE plan_id IN (SELECT id FROM qualite_metrology_plan WHERE equipment_id=?)
        """,
        [equipment_id],
    )
    connection.execute(
        """
        DELETE FROM qualite_metrology_documents
        WHERE metrology_id IN (SELECT id FROM qualite_metrology WHERE equipment_id=?)
        """,
        [equipment_id],
    )
    connection.execute("DELETE FROM qualite_metrology WHERE equipment_id=?", [equipment_id])
    connection.execute("DELETE FROM qualite_metrology_plan WHERE equipment_id=?", [equipment_id])
    connection.execute(
        "DELETE FROM qualite_equipment WHERE id=? AND code LIKE 'ZZ-BULK-%'",
        [equipment_id],
    )


def test_excel_text_keeps_real_text_and_drops_integer_decimal():
    assert excel_text(910534.0) == "910534"
    assert excel_text(436278.0) == "436278"
    assert excel_text("910534.0") == "910534.0"
    assert excel_text("001245") == "001245"
    assert excel_text("AB-0254") == "AB-0254"
    assert excel_text("12/4587") == "12/4587"
    assert excel_text("  série  ") == "série"
    assert excel_text(None) == ""


def _equipment(**extra) -> int:
    manufacturer = extra.pop("manufacturer", "CONTROLS")
    created = EquipmentRepository().create(EquipmentCreateSchema(
        code=f"ZZ-BULK-{uuid.uuid4().hex[:8]}",
        label=extra.pop("label", "TAMIS 200 mm"),
        status="En service",
        equipment_type=extra.pop("equipment_type", "Tamis toile métallique"),
        usage_scope="Tamis",
        supplier=extra.pop("supplier", "CONTROLS"),
        serial_number=extra.pop("serial_number", "111"),
        notes=extra.pop("notes", "note individuelle"),
        lieu=extra.pop("lieu", None),
    ))
    EquipmentRepository().update(int(created.uid), EquipmentUpdateSchema(manufacturer=manufacturer))
    return int(created.uid)


def _values(equipment_id: int):
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        return connection.execute(
            """SELECT code, label, supplier, manufacturer, notes, serial_number, status, lieu,
                      equipment_type, metrology_required
               FROM qualite_equipment WHERE id=?""",
            [equipment_id],
        ).fetchone()


def test_single_update_does_not_touch_another_equipment(env):
    first = _equipment(manufacturer="CONTROLS", supplier="A")
    second = _equipment(manufacturer="CONTROLS", supplier="B")
    EquipmentRepository().update(first, EquipmentUpdateSchema(manufacturer="MATEST"))
    assert _values(first)["manufacturer"] == "MATEST"
    assert _values(first)["supplier"] == "A"
    assert _values(second)["manufacturer"] == "CONTROLS"
    assert _values(second)["supplier"] == "B"


def test_bulk_updates_only_dirty_fields_and_can_clear_one(env):
    first = _equipment(supplier="A", notes="une")
    second = _equipment(supplier="B", notes="deux")
    result = apply_bulk_update([first, second], {"manufacturer": "MATEST"})
    assert result["updated"] == 2
    assert _values(first)["manufacturer"] == "MATEST"
    assert _values(first)["supplier"] == "A"
    assert _values(first)["notes"] == "une"
    assert _values(second)["supplier"] == "B"
    apply_bulk_update([first, second], {"notes": None, "supplier": "COMMUN"})
    assert _values(first)["notes"] is None
    assert _values(second)["notes"] is None
    assert _values(first)["supplier"] == "COMMUN"
    assert _values(first)["manufacturer"] == "MATEST"
    assert _values(second)["serial_number"] == "111"


def test_bulk_rejects_forbidden_fields_without_writing(env):
    equipment_id = _equipment(manufacturer="CONTROLS", supplier="A", lieu="Atelier")
    for fields in (
        {"status": "Réformé", "manufacturer": "MATEST"},
        {"labo_code": "SP"},
        {"user_labo_code": "SP"},
        {"current_location": "Dépot"},
        {"affectation": "Chantier"},
        {"code": "AUTRE"},
        {"serial_number": "999"},
        {"lieu": "Ailleurs"},
    ):
        with pytest.raises(EquipmentBulkError):
            apply_bulk_update([equipment_id], fields)
    row = _values(equipment_id)
    assert row["manufacturer"] == "CONTROLS"
    assert row["supplier"] == "A"
    assert row["status"] == "En service"
    assert row["serial_number"] == "111"
    assert row["lieu"] == "Atelier"
    assert row["code"].startswith("ZZ-BULK-")


def test_bulk_rolls_back_when_one_equipment_is_missing_or_incompatible(env):
    sieve = _equipment()
    gauge = _equipment(label="Comparateur", equipment_type="Comparateur", supplier="SEUL")
    before = _values(sieve)["manufacturer"]
    with pytest.raises(EquipmentBulkError):
        apply_bulk_update([sieve, 9_999_999_999], {"manufacturer": "MATEST"})
    assert _values(sieve)["manufacturer"] == before
    with pytest.raises(EquipmentBulkError) as refused:
        apply_bulk_update([sieve, gauge], {"manufacturer": "MATEST", "m_tare": 12})
    assert gauge and "n'est pas applicable" in refused.value.message
    assert _values(sieve)["manufacturer"] == before
    assert _values(gauge)["supplier"] == "SEUL"
    assert _values(sieve)["m_tare"] if False else _values(sieve)["notes"] == "note individuelle"


def test_shared_document_copies_are_independent_and_due_dates_stay_individual(env, tmp_path):
    first = _equipment()
    second = _equipment()
    _plan(first, 12)
    _plan(second, 24)
    before_operations = _operation_count(first) + _operation_count(second)
    with pytest.raises(EquipmentBulkError) as missing:
        share_document(
            [first, second],
            mode="attach",
            content=b"%PDF-1.4",
            file_name="certificat.pdf",
            content_type="application/pdf",
            document_kind="certificat",
            control_type="Étalonnage",
            storage_root=tmp_path,
        )
    assert "aucune opération" in missing.value.message
    assert _operation_count(first) + _operation_count(second) == before_operations
    assert list(tmp_path.rglob("*.pdf")) == []

    created = share_document(
        [first, second],
        mode="create",
        content=b"%PDF-1.4 certificat",
        file_name="certificat.pdf",
        content_type="application/pdf",
        document_kind="certificat",
        control_type="Étalonnage",
        storage_root=tmp_path,
        status="Résultat non renseigné",
        performed_on="2024-01-15",
        reference="CERT-1",
        provider="Organisme",
    )
    assert created["equipment_count"] == 2
    operations = {item["equipment_id"]: item for item in created["documents"]}
    first_operation = MetrologyRepository().get(operations[first]["operation_id"])
    second_operation = MetrologyRepository().get(operations[second]["operation_id"])
    assert first_operation.status == "Résultat non renseigné"
    assert second_operation.status == "Résultat non renseigné"
    assert first_operation.valid_until == "2025-01-15"
    assert second_operation.valid_until == "2026-01-15"
    assert _values(first)["status"] == "En service"
    assert _values(second)["status"] == "En service"
    first_docs = MetrologyDocumentRepository().for_operation(first_operation.uid)
    second_docs = MetrologyDocumentRepository().for_operation(second_operation.uid)
    assert first_docs[0].file_name == "certificat.pdf"
    assert second_docs[0].file_name == "certificat.pdf"
    assert first_docs[0].stored_path != second_docs[0].stored_path
    share_token = document_share_token(first_docs[0].stored_path)
    assert share_token
    assert document_share_token(second_docs[0].stored_path) == share_token
    shared = common_documents([first, second])
    assert len(shared) == 1
    assert shared[0]["share_token"] == share_token
    assert shared[0]["file_name"] == "certificat.pdf"
    MetrologyDocumentRepository().create(first_operation.uid, MetrologyDocumentCreateSchema(
        document_kind="certificat",
        file_name="certificat.pdf",
        stored_path=f"qualite/metrology/{first_operation.uid}/individuel.pdf",
        content_type="application/pdf",
    ))
    assert [item["share_token"] for item in common_documents([first, second])] == [share_token]
    third = _equipment()
    assert common_documents([first, second, third]) == []
    first_file = tmp_path / str(first_operation.uid) / Path(first_docs[0].stored_path).name
    second_file = tmp_path / str(second_operation.uid) / Path(second_docs[0].stored_path).name
    assert first_file.read_bytes() == second_file.read_bytes()
    MetrologyDocumentRepository().delete(first_docs[0].uid)
    first_file.unlink()
    assert second_file.is_file()
    assert MetrologyDocumentRepository().for_operation(second_operation.uid)
    assert common_documents([first, second]) == []


def test_new_operation_stores_one_document_and_keeps_each_due_date(env, tmp_path, monkeypatch):
    from app.services.metrology_status import list_performed_situation

    single = _equipment()
    short = _rule(single, periodicity_months=12, mode="Interne", reference=None, default_provider=None)
    with pytest.raises(EquipmentBulkError) as missing_file:
        share_document(
            [single],
            mode="create",
            content=b"",
            file_name="vide.pdf",
            content_type="application/pdf",
            document_kind="certificat",
            control_type="Étalonnage",
            storage_root=tmp_path,
            status="Valide",
            performed_on="2026-01-15",
            plan_signature="Étalonnage|Interne|12||",
        )
    assert "obligatoire" in missing_file.value.message
    assert _operation_count(single) == 0
    assert list(tmp_path.rglob("*")) == []

    for kind in ("certificat", "fiche", "constat"):
        created = share_document(
            [single],
            mode="create",
            content=f"%PDF-1.4 {kind}".encode(),
            file_name=f"{kind}.pdf",
            content_type="application/pdf",
            document_kind=kind,
            control_type="Étalonnage",
            storage_root=tmp_path,
            status="Valide",
            performed_on="2026-02-01",
            plan_signature="Étalonnage|Interne|12||",
        )
        operation_id = created["documents"][0]["operation_id"]
        stored = MetrologyDocumentRepository().for_operation(operation_id)
        assert [item.document_kind for item in stored] == [kind]
        assert MetrologyRepository().get(operation_id).metrology_plan_id == short
        assert MetrologyRepository().get(operation_id).valid_until == "2027-02-01"

    first = _equipment()
    second = _equipment()
    kept = []
    for equipment_id in (first, second):
        _rule(equipment_id, periodicity_months=6, mode="Externe")
        kept.append(_rule(
            equipment_id,
            periodicity_months=12,
            mode="Interne",
            reference=None,
            default_provider=None,
        ))
    chosen = share_document(
        [first, second],
        mode="create",
        content=b"%PDF-1.4 choix",
        file_name="fiche.pdf",
        content_type="application/pdf",
        document_kind="fiche",
        control_type="Étalonnage",
        storage_root=tmp_path,
        status="Valide",
        performed_on="2024-01-15",
        plan_signature="Étalonnage|Interne|12||",
    )
    by_equipment = {item["equipment_id"]: item for item in chosen["documents"]}
    first_operation = MetrologyRepository().get(by_equipment[first]["operation_id"])
    second_operation = MetrologyRepository().get(by_equipment[second]["operation_id"])
    assert first_operation.valid_until == "2025-01-15"
    assert second_operation.valid_until == "2025-01-15"
    assert first_operation.metrology_plan_id == kept[0]
    assert second_operation.metrology_plan_id == kept[1]
    assert len(_plan_rows(first)) == 2

    broken = _equipment()
    before_files = list(tmp_path.rglob("*.pdf"))
    with pytest.raises(EquipmentBulkError):
        share_document(
            [first, broken],
            mode="create",
            content=b"%PDF-1.4 echec",
            file_name="echec.pdf",
            content_type="application/pdf",
            document_kind="constat",
            control_type="Étalonnage",
            storage_root=tmp_path,
            status="Valide",
            performed_on="2024-03-01",
            plan_signature="Étalonnage|Interne|12||",
        )
    assert _operation_count(first) == 1
    assert _operation_count(broken) == 0
    assert len(list(tmp_path.rglob("*.pdf"))) == len(before_files)

    original_insert = MetrologyDocumentRepository.insert_document

    def fail_on_second_copy(self, connection, operation_id, data):
        fail_on_second_copy.calls += 1
        if fail_on_second_copy.calls >= 2:
            raise RuntimeError("coupure")
        return original_insert(self, connection, operation_id, data)

    fail_on_second_copy.calls = 0
    monkeypatch.setattr(MetrologyDocumentRepository, "insert_document", fail_on_second_copy)
    with pytest.raises(RuntimeError, match="coupure"):
        share_document(
            [first, second],
            mode="create",
            content=b"%PDF-1.4 coupure",
            file_name="coupure.pdf",
            content_type="application/pdf",
            document_kind="certificat",
            control_type="Étalonnage",
            storage_root=tmp_path,
            status="Valide",
            performed_on="2024-04-01",
            plan_signature="Étalonnage|Interne|12||",
        )
    assert _operation_count(first) == 1
    assert _operation_count(second) == 1
    assert len(list(tmp_path.rglob("*.pdf"))) == len(before_files)
    assert list(tmp_path.rglob("coupure.pdf")) == []

    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        shown = list_performed_situation(connection, equipment_id=single)
    assert any(row["control_type"] == "Étalonnage" and str(row["last_performed_on"])[:10] == "2026-02-01" for row in shown)


def test_collective_operation_batches_of_fifteen_and_one_hundred_fifty_seven(env, tmp_path):
    def record(count, months):
        selected = []
        for _ in range(count):
            equipment_id = _equipment()
            _rule(equipment_id, periodicity_months=months, mode="Interne", reference=None, default_provider=None)
            selected.append(equipment_id)
        created = share_document(
            selected,
            mode="create",
            content=b"%PDF-1.4 lot",
            file_name="lot.pdf",
            content_type="application/pdf",
            document_kind="certificat",
            control_type="Étalonnage",
            storage_root=tmp_path,
            status="Valide",
            performed_on="2025-05-01",
            plan_signature=f"Étalonnage|Interne|{months}||",
        )
        assert created["equipment_count"] == count
        assert created["document_count"] == count
        sample = MetrologyRepository().get(created["documents"][0]["operation_id"])
        last = MetrologyRepository().get(created["documents"][-1]["operation_id"])
        expected = "2026-05-01" if months == 12 else "2027-05-01"
        assert sample.valid_until == expected
        assert last.valid_until == expected
        assert sample.equipment_id != last.equipment_id

    record(15, 12)
    record(157, 24)


def _session(equipment_id: int, plan_id: int, status: str = "draft") -> int:
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        cursor = connection.execute(
            """INSERT INTO qualite_metrology_check_session
               (equipment_id, metrology_plan_id, template_id, template_version, template_snapshot, status)
               VALUES (?,?,?,?,?,?)
               RETURNING id""",
            [equipment_id, plan_id, 1, 1, "{}", status],
        )
        return int(cursor.fetchone()[0])


def test_plan_removal_keeps_history_and_sessions(env):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api import qualite as qualite_api
    from app.core.database import connect_domain
    from app.services.equipment_retention import MetrologyPlanInUseError, remove_metrology_plans
    from app.services.metrology_status import list_performed_situation, list_status

    free_equipment = _equipment()
    free_plan = _rule(free_equipment)
    assert remove_metrology_plans([free_plan], "delete")["count"] == 1
    assert _plan_rows(free_equipment) == []

    kept = _equipment()
    plan_id = _rule(kept, periodicity_months=12, mode="Interne", reference=None, default_provider=None)
    operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=kept,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-01-15",
        metrology_plan_id=plan_id,
    ))
    document = MetrologyDocumentRepository().create(operation.uid, MetrologyDocumentCreateSchema(
        document_kind="certificat",
        file_name="certificat.pdf",
        stored_path=f"qualite/metrology/{operation.uid}/certificat.pdf",
        content_type="application/pdf",
    ))
    with pytest.raises(MetrologyPlanInUseError) as linked:
        remove_metrology_plans([plan_id], "delete")
    assert "opération" in linked.value.message
    assert "Désactivez" in linked.value.message
    assert MetrologyRepository().get(operation.uid).valid_until == "2027-01-15"
    assert MetrologyDocumentRepository().get(document.uid).file_name == "certificat.pdf"

    draft_equipment = _equipment()
    draft_plan = _rule(draft_equipment)
    draft_id = _session(draft_equipment, draft_plan, "draft")
    with pytest.raises(MetrologyPlanInUseError) as draft_error:
        remove_metrology_plans([draft_plan], "delete")
    assert "session" in draft_error.value.message
    assert "en cours" in draft_error.value.message

    validated_equipment = _equipment()
    validated_plan = _rule(validated_equipment)
    validated_id = _session(validated_equipment, validated_plan, "validated")
    with pytest.raises(MetrologyPlanInUseError) as validated_error:
        remove_metrology_plans([validated_plan], "delete")
    assert "session" in validated_error.value.message
    assert "en cours" not in validated_error.value.message

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    response = client.delete(f"/api/qualite/metrology-plans/{draft_plan}")
    assert response.status_code == 409
    body = response.json()
    assert "session" in body["detail"]
    assert response.headers["content-type"].startswith("application/json")

    deactivated = remove_metrology_plans([plan_id, draft_plan, validated_plan], "deactivate")
    assert deactivated["count"] == 3
    assert [int(row["active"]) for row in _plan_rows(kept)] == [0]
    assert MetrologyRepository().get(operation.uid).valid_until == "2027-01-15"
    assert MetrologyDocumentRepository().get(document.uid) is not None
    with connect_domain("core") as connection:
        assert connection.execute(
            "SELECT status FROM qualite_metrology_check_session WHERE id=?",
            [draft_id],
        ).fetchone()[0] == "draft"
        assert connection.execute(
            "SELECT status FROM qualite_metrology_check_session WHERE id=?",
            [validated_id],
        ).fetchone()[0] == "validated"
        shown = list_performed_situation(connection, equipment_id=kept)
        assert any(row["control_type"] == "Étalonnage" and row["last_operation_id"] == operation.uid for row in shown)
        usable = [row["plan_id"] for row in list_status(connection) if row["equipment_id"] == kept]
    assert plan_id not in usable

    first = _equipment()
    second = _equipment()
    first_plan = _rule(first)
    second_plan = _rule(second)
    _session(second, second_plan, "draft")
    with pytest.raises(MetrologyPlanInUseError):
        remove_metrology_plans([first_plan, second_plan], "delete")
    assert len(_plan_rows(first)) == 1
    assert len(_plan_rows(second)) == 1
    collective = client.post(
        "/api/qualite/metrology-plans/removal",
        json={"plan_ids": [first_plan, second_plan], "action": "deactivate"},
    )
    assert collective.status_code == 200
    assert collective.json()["count"] == 2
    assert [int(row["active"]) for row in _plan_rows(first)] == [0]
    assert [int(row["active"]) for row in _plan_rows(second)] == [0]


def test_plan_delete_translates_a_postgres_constraint(env, monkeypatch):
    from app.services import equipment_retention
    from app.services.equipment_retention import MetrologyPlanInUseError, remove_metrology_plans

    equipment_id = _equipment()
    plan_id = _rule(equipment_id)
    _session(equipment_id, plan_id, "draft")
    monkeypatch.setattr(
        equipment_retention,
        "plan_dependencies",
        lambda connection, ignored: {"operations": 0, "sessions": 0, "open_sessions": 0},
    )
    with pytest.raises(MetrologyPlanInUseError) as blocked:
        remove_metrology_plans([plan_id], "delete")
    assert "liée" in blocked.value.message
    assert len(_plan_rows(equipment_id)) == 1


def test_periodicity_change_keeps_historical_due_dates(env):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api import qualite as qualite_api
    from app.models.qualite import MetrologyReferenceWriteSchema
    from app.repositories.metrology_reference_repository import MetrologyReferenceRepository

    equipment_id = _equipment()
    plan_id = _rule(equipment_id, periodicity_months=24, mode="Externe", reference="PROC-1", default_provider="Organisme")
    original = MetrologyPlanRepository().get(plan_id)
    calculated = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-10-15",
        metrology_plan_id=plan_id,
        reference="CERT-24",
    ))
    forced = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Non conforme",
        performed_on="2024-03-01",
        valid_until="2031-01-01",
        metrology_plan_id=plan_id,
        reference="CERT-FORCE",
    ))
    certificate = MetrologyDocumentRepository().create(calculated.uid, MetrologyDocumentCreateSchema(
        document_kind="certificat",
        file_name="certificat-24.pdf",
        stored_path=f"qualite/metrology/{calculated.uid}/certificat-24.pdf",
        content_type="application/pdf",
    ))
    assert calculated.valid_until == "2028-10-15"
    assert forced.due_date_overridden is True

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    client = TestClient(app)
    response = client.put(
        f"/api/qualite/metrology-plans/{plan_id}",
        json={"periodicity_months": 12},
    )
    assert response.status_code == 200
    assert response.json()["uid"] == plan_id
    assert response.json()["periodicity_months"] == 12
    shortened = MetrologyPlanRepository().get(plan_id)
    assert shortened.created_at == original.created_at
    assert shortened.updated_at != original.updated_at
    assert MetrologyRepository().get(calculated.uid).valid_until == "2028-10-15"
    assert MetrologyRepository().get(calculated.uid).status == "Valide"
    assert MetrologyRepository().get(forced.uid).valid_until == "2031-01-01"
    assert MetrologyRepository().get(forced.uid).due_date_overridden is True
    assert MetrologyDocumentRepository().get(certificate.uid).file_name == "certificat-24.pdf"
    same = client.put(
        f"/api/qualite/metrology-plans/{plan_id}",
        json={"periodicity_months": 12},
    )
    assert same.status_code == 200
    assert MetrologyPlanRepository().get(plan_id).updated_at == shortened.updated_at
    following = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-11-25",
        metrology_plan_id=plan_id,
    ))
    assert following.valid_until == "2027-11-25"

    first = _equipment()
    second = _equipment()
    collective_plans = []
    collective_operations = []
    for selected in (first, second):
        selected_plan = _rule(selected, periodicity_months=12, mode="Externe", reference="PROC-1", default_provider="Organisme")
        operation = MetrologyRepository().create(MetrologyCreateSchema(
            equipment_id=selected,
            control_type="Étalonnage",
            status="Valide",
            performed_on="2025-02-01",
            metrology_plan_id=selected_plan,
        ))
        collective_plans.append(selected_plan)
        collective_operations.append(operation)
        assert operation.valid_until == "2026-02-01"
    widened = apply_collective_plans(
        [first, second],
        plan={**RULE, "periodicity_months": 24},
        plan_ids=collective_plans,
    )
    assert widened["applied"] is True
    for operation in collective_operations:
        assert MetrologyRepository().get(operation.uid).valid_until == "2026-02-01"
    later = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=second,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-02-01",
        metrology_plan_id=collective_plans[1],
    ))
    assert later.valid_until == "2028-02-01"

    referred = _equipment()
    referred_plan = _rule(referred, periodicity_months=24)
    referred_operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=referred,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2023-06-01",
        metrology_plan_id=referred_plan,
        reference="CERT-REF",
    ))
    reference = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Tamis toile métallique",
        control_type="Étalonnage",
        mode="Externe",
        frequency_text="12 mois",
    ))
    applied = apply_collective_plans([referred], reference_rule_id=reference.uid, confirm=True)
    assert applied["changes"][0]["plan_id"] == referred_plan
    assert MetrologyPlanRepository().get(referred_plan).periodicity_months == 12
    assert MetrologyRepository().get(referred_operation.uid).valid_until == "2025-06-01"
    assert MetrologyRepository().get(referred_operation.uid).reference == "CERT-REF"
    renewed = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=referred,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-06-01",
        metrology_plan_id=referred_plan,
    ))
    assert renewed.valid_until == "2027-06-01"


def test_serial_classification_does_not_treat_every_dot_zero_as_correctable():
    number = observe_cell(910534.0)
    text = observe_cell("910534.0")
    padded = observe_cell("001245")
    assert classify_serial("910534.0", [number])["status"] == "Confirmé"
    assert classify_serial("910534.0", [number])["proposed"] == "910534"
    assert classify_serial("910534.0", [text])["status"] == "Valeur réellement terminée par .0"
    assert classify_serial("910534.0", [text])["proposed"] == ""
    assert classify_serial("001245.0", [padded])["proposed"] == "001245"
    assert classify_serial("910534.0", [])["status"] == "Source introuvable"
    assert classify_serial("910534.0", [number, observe_cell(1.0)])["status"] == "Ambigu"


def test_serial_apply_uses_the_code_and_rolls_back(env):
    equipment_id = _equipment(serial_number="910534.0", manufacturer="CONTROLS")
    code = _values(equipment_id)["code"]
    confirmed = {
        "Statut": "Confirmé",
        "Code matériel": code,
        "Equipment ID Beta": "1",
        "N° série actuel": "910534.0",
        "N° série proposé": "910534",
    }
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        apply_plans(connection, [confirmed, {
            "Statut": "Ambigu",
            "Code matériel": "ZZ-IGNORE",
            "N° série actuel": "1.0",
            "N° série proposé": "1",
        }])
    assert _values(equipment_id)["serial_number"] == "910534"
    assert _values(equipment_id)["manufacturer"] == "CONTROLS"
    with connect_domain("core") as connection:
        again = apply_plans(connection, [confirmed])
    assert again["updated"] == 0
    assert again["unchanged"] == 1
    assert _values(equipment_id)["serial_number"] == "910534"
    with pytest.raises(SerialCorrectionError):
        with connect_domain("core") as connection:
            apply_plans(connection, [{**confirmed, "N° série actuel": "910534.0", "N° série proposé": "000"}])
    assert _values(equipment_id)["serial_number"] == "910534"


def _plan(equipment_id: int, months: int) -> None:
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        connection.execute(
            """INSERT INTO qualite_metrology_plan
               (equipment_id, control_type, periodicity_months, active)
               VALUES (?, 'Étalonnage', ?, 1)""",
            [equipment_id, months],
        )


def _operation_count(equipment_id: int) -> int:
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        return int(connection.execute(
            "SELECT count(*) FROM qualite_metrology WHERE equipment_id=?",
            [equipment_id],
        ).fetchone()[0])


RULE = {
    "control_type": "Étalonnage",
    "periodicity_months": 12,
    "mode": "Externe",
    "reference": "PROC-1",
    "default_provider": "Organisme",
    "intermediate_check": False,
}


def _rule(equipment_id: int, **overrides) -> int:
    from app.core.database import connect_domain

    values = {**RULE, **overrides}
    with connect_domain("core") as connection:
        cursor = connection.execute(
            """INSERT INTO qualite_metrology_plan
               (equipment_id, control_type, periodicity_months, mode, reference,
                default_provider, intermediate_check, active)
               VALUES (?,?,?,?,?,?,?,1)
               RETURNING id""",
            [
                equipment_id,
                values["control_type"],
                values["periodicity_months"],
                values["mode"],
                values["reference"],
                values["default_provider"],
                1 if values["intermediate_check"] else 0,
            ],
        )
        return int(cursor.fetchone()[0])


def _plan_rows(equipment_id: int):
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        return connection.execute(
            """SELECT id, periodicity_months, active
               FROM qualite_metrology_plan WHERE equipment_id=? ORDER BY id""",
            [equipment_id],
        ).fetchall()


def _life_count(equipment_id: int) -> int:
    from app.core.database import connect_domain

    with connect_domain("core") as connection:
        return int(connection.execute(
            "SELECT count(*) FROM qualite_equipment_life_event WHERE equipment_id=?",
            [equipment_id],
        ).fetchone()[0])


def test_operation_registration_date_is_not_a_modification(env):
    from app.services.metrology_status import fetch_status

    equipment_id = _equipment()
    plan_id = _rule(equipment_id)
    operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-10-16",
        metrology_plan_id=plan_id,
    ))
    assert operation.created_at
    assert not operation.updated_at
    rows = fetch_status(equipment_id=equipment_id, include_inactive=True, include_not_applicable=True)
    shown = next(row for row in rows if row["plan_id"] == plan_id)
    assert shown["last_performed_on"][:10] == "2026-10-16"
    assert shown["last_operation_created_at"] == operation.created_at
    assert shown["last_operation_updated_at"] is None
    untouched = MetrologyRepository().update(operation.uid, MetrologyUpdateSchema(
        status="Valide",
        performed_on="2026-10-16",
        reference=None,
        provider=None,
    ))
    assert untouched.created_at == operation.created_at
    assert not untouched.updated_at
    assert untouched.valid_until == operation.valid_until
    changed = MetrologyRepository().update(operation.uid, MetrologyUpdateSchema(notes="Complément"))
    assert changed.created_at == operation.created_at
    assert changed.updated_at
    assert changed.updated_at != operation.created_at
    assert changed.valid_until == operation.valid_until
    after = fetch_status(equipment_id=equipment_id, include_inactive=True, include_not_applicable=True)
    shown_after = next(row for row in after if row["plan_id"] == plan_id)
    assert shown_after["last_operation_created_at"] == operation.created_at
    assert shown_after["last_operation_updated_at"] == changed.updated_at


def test_plan_dates_change_only_when_the_rule_changes(env):
    equipment_id = _equipment()
    created = MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(**RULE))
    assert created.created_at
    assert created.updated_at == created.created_at
    same = MetrologyPlanRepository().update(created.uid, MetrologyPlanUpdateSchema(
        control_type=RULE["control_type"],
        periodicity_months=RULE["periodicity_months"],
        mode=RULE["mode"],
        reference=RULE["reference"],
        default_provider=RULE["default_provider"],
        intermediate_check=False,
    ))
    assert same.created_at == created.created_at
    assert same.updated_at == created.updated_at
    kept = apply_collective_plans([equipment_id], plan=RULE, confirm=False)
    assert kept["applied"] is True
    assert kept["changes"] == []
    after_same = MetrologyPlanRepository().get(created.uid)
    assert after_same.created_at == created.created_at
    assert after_same.updated_at == created.updated_at
    changed = apply_collective_plans(
        [equipment_id],
        plan={**RULE, "periodicity_months": 24},
        confirm=True,
    )
    assert changed["applied"] is True
    after_change = MetrologyPlanRepository().get(created.uid)
    assert after_change.uid == created.uid
    assert after_change.created_at == created.created_at
    assert after_change.updated_at != created.updated_at
    assert after_change.periodicity_months == 24


def test_collective_plan_creates_keeps_or_confirms_without_touching_history(env):
    missing = _equipment()
    same = _equipment()
    changed = _equipment()
    same_id = _rule(same)
    changed_id = _rule(changed, periodicity_months=24)
    operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=changed,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2024-01-15",
        metrology_plan_id=changed_id,
        provider="Labo",
        reference="CERT-24",
    ))
    MetrologyDocumentRepository().create(operation.uid, MetrologyDocumentCreateSchema(
        document_kind="certificat",
        file_name="historique.pdf",
        stored_path=f"qualite/metrology/{operation.uid}/historique.pdf",
        content_type="application/pdf",
    ))
    due = operation.valid_until
    preview = apply_collective_plans([missing, same, changed], plan=RULE, confirm=False)
    assert preview["applied"] is False
    assert preview["needs_confirmation"] is True
    assert [item["equipment_id"] for item in preview["created"]] == [missing]
    assert [item["plan_id"] for item in preview["unchanged"]] == [same_id]
    assert preview["changes"][0]["plan_id"] == changed_id
    assert "24 mois" in preview["changes"][0]["summary"]
    assert _plan_rows(missing) == []
    assert _plan_rows(changed)[0]["periodicity_months"] == 24

    applied = apply_collective_plans([missing, same, changed], plan=RULE, confirm=True)
    assert applied["applied"] is True
    assert len(_plan_rows(missing)) == 1
    assert _plan_rows(same)[0]["id"] == same_id
    assert len(_plan_rows(same)) == 1
    updated = _plan_rows(changed)
    assert len(updated) == 1
    assert updated[0]["id"] == changed_id
    assert updated[0]["periodicity_months"] == 12
    kept = MetrologyRepository().get(operation.uid)
    assert kept.valid_until == due
    assert kept.status == "Valide"
    assert kept.reference == "CERT-24"
    assert len(MetrologyDocumentRepository().for_operation(operation.uid)) == 1
    assert _life_count(changed) == 0
    again = apply_collective_plans([missing, same, changed], plan=RULE, confirm=False)
    assert again["applied"] is True
    assert again["changes"] == []
    assert len(again["unchanged"]) == 3
    assert len(_plan_rows(changed)) == 1


def test_collective_plan_keeps_distinct_rules_until_a_rule_is_named(env):
    clear = _equipment()
    several = _equipment()
    before_use = _rule(several, periodicity_months=None, mode="Interne", reference=None, default_provider=None)
    periodic = _rule(several, periodicity_months=24)
    before = len(_plan_rows(clear))
    preview = apply_collective_plans([clear, several], plan=RULE, confirm=False)
    assert preview["applied"] is False
    assert [item["equipment_id"] for item in preview["created"]] == [clear]
    assert preview["alternatives"][0]["equipment_id"] == several
    assert len(preview["alternatives"][0]["plans"]) == 2
    assert _plan_rows(clear) == []
    with pytest.raises(EquipmentBulkError) as refused:
        apply_collective_plans([clear, several], plan=RULE, confirm=True)
    assert "Aucune n'a été choisie" in refused.value.message
    assert len(_plan_rows(clear)) == before
    assert MetrologyPlanRepository().get(before_use).periodicity_months is None
    assert MetrologyPlanRepository().get(periodic).periodicity_months == 24
    added = apply_collective_plans([clear, several], plan=RULE, action="add")
    assert added["applied"] is True
    assert len(_plan_rows(clear)) == 1
    assert len(_plan_rows(several)) == 3
    assert MetrologyPlanRepository().get(periodic).periodicity_months == 24
    edited = apply_collective_plans(
        [several],
        plan={**RULE, "periodicity_months": 36},
        plan_ids=[periodic],
    )
    assert edited["changes"][0]["plan_id"] == periodic
    assert MetrologyPlanRepository().get(periodic).periodicity_months == 36
    assert MetrologyPlanRepository().get(before_use).periodicity_months is None
    assert len(_plan_rows(several)) == 3
    with pytest.raises(EquipmentBulkError):
        apply_collective_plans([clear, 9_999_999_999], plan=RULE, confirm=True)
    assert len(_plan_rows(clear)) == 1


def test_collective_plan_fifteen_and_one_hundred_fifty_seven(env):
    missing = [_equipment() for _ in range(8)]
    identical = [_equipment() for _ in range(4)]
    different = [_equipment() for _ in range(3)]
    for equipment_id in identical:
        _rule(equipment_id)
    different_ids = [_rule(equipment_id, periodicity_months=24) for equipment_id in different]
    selected = missing + identical + different
    assert len(selected) == 15
    preview = apply_collective_plans(selected, plan=RULE, confirm=False)
    assert preview["needs_confirmation"] is True
    assert len(preview["created"]) == 8
    assert len(preview["unchanged"]) == 4
    assert len(preview["changes"]) == 3
    assert _plan_rows(missing[0]) == []
    applied = apply_collective_plans(selected, plan=RULE, confirm=True)
    assert applied["applied"] is True
    assert len(_plan_rows(missing[0])) == 1
    assert _plan_rows(different[0])[0]["id"] == different_ids[0]
    assert _plan_rows(different[0])[0]["periodicity_months"] == 12
    assert len(_plan_rows(identical[0])) == 1

    batch = [_equipment() for _ in range(157)]
    first = apply_collective_plans(batch, plan=RULE, confirm=False)
    assert first["applied"] is True
    assert len(first["created"]) == 157
    second = apply_collective_plans(batch, plan=RULE, confirm=False)
    assert second["applied"] is True
    assert second["created"] == []
    assert len(second["unchanged"]) == 157
    assert len(_plan_rows(batch[0])) == 1
    assert len(_plan_rows(batch[-1])) == 1


def test_collective_reference_applies_only_to_the_matching_type(env):
    from app.models.qualite import MetrologyReferenceWriteSchema
    from app.repositories.metrology_reference_repository import MetrologyReferenceRepository

    reference = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Tamis toile métallique",
        control_type="Étalonnage",
        mode="Externe",
        frequency_text="12 mois",
    ))
    sieve = _equipment()
    existing = _rule(sieve, periodicity_months=24, mode=None, reference=None, default_provider=None)
    before = MetrologyPlanRepository().get(existing)
    gauge = _equipment(equipment_type="Comparateur", label="Comparateur")
    preview = apply_collective_plans([sieve, gauge], reference_rule_id=reference.uid, confirm=False)
    cancelled = MetrologyPlanRepository().get(existing)
    assert cancelled.created_at == before.created_at
    assert cancelled.updated_at == before.updated_at
    assert preview["needs_confirmation"] is True
    assert preview["applied"] is False
    assert [item["equipment_id"] for item in preview["inapplicable"]] == [gauge]
    assert preview["changes"][0]["plan_id"] == existing
    assert _plan_rows(sieve)[0]["periodicity_months"] == 24
    assert _plan_rows(gauge) == []
    applied = apply_collective_plans([sieve, gauge], reference_rule_id=reference.uid, confirm=True)
    assert applied["applied"] is True
    rows = _plan_rows(sieve)
    assert len(rows) == 1
    assert rows[0]["id"] == existing
    assert rows[0]["periodicity_months"] == 12
    assert _plan_rows(gauge) == []
    stamped = MetrologyPlanRepository().get(existing)
    assert stamped.created_at == before.created_at
    assert stamped.updated_at != before.updated_at
    again = apply_collective_plans([sieve], reference_rule_id=reference.uid, confirm=False)
    assert again["applied"] is True
    assert len(again["unchanged"]) == 1
    assert len(_plan_rows(sieve)) == 1
    identical = MetrologyPlanRepository().get(existing)
    assert identical.created_at == stamped.created_at
    assert identical.updated_at == stamped.updated_at


def test_shared_certificate_removal_keeps_the_other_copies_and_the_operation(env, tmp_path):
    first = _equipment()
    second = _equipment()
    third = _equipment()
    _plan(first, 12)
    _plan(second, 24)
    _plan(third, 12)
    created = share_document(
        [first, second, third],
        mode="create",
        content=b"%PDF-1.4 commun",
        file_name="certificat.pdf",
        content_type="application/pdf",
        document_kind="certificat",
        control_type="Étalonnage",
        storage_root=tmp_path,
        status="Valide",
        performed_on="2024-06-01",
        reference="CERT-COMMUN",
        provider="Organisme",
    )
    by_equipment = {item["equipment_id"]: item for item in created["documents"]}
    token = document_share_token(by_equipment[first]["stored_path"])
    before = {
        equipment_id: MetrologyRepository().get(by_equipment[equipment_id]["operation_id"])
        for equipment_id in (first, second, third)
    }
    MetrologyDocumentRepository().create(before[first].uid, MetrologyDocumentCreateSchema(
        document_kind="fiche",
        file_name="autre.pdf",
        stored_path=f"qualite/metrology/{before[first].uid}/autre.pdf",
        content_type="application/pdf",
    ))
    removed = remove_shared_copies([first, second], token, storage_root=tmp_path)
    assert removed["removed"] == 2
    assert set(removed["equipment_ids"]) == {first, second}
    assert MetrologyDocumentRepository().for_operation(before[first].uid)
    assert all(item.file_name != "certificat.pdf" for item in MetrologyDocumentRepository().for_operation(before[first].uid))
    assert any(item.file_name == "autre.pdf" for item in MetrologyDocumentRepository().for_operation(before[first].uid))
    third_docs = MetrologyDocumentRepository().for_operation(before[third].uid)
    assert [item.file_name for item in third_docs] == ["certificat.pdf"]
    third_file = tmp_path / str(before[third].uid) / Path(third_docs[0].stored_path).name
    assert third_file.is_file()
    assert not (tmp_path / str(before[first].uid) / Path(by_equipment[first]["stored_path"]).name).exists()
    for equipment_id in (first, second, third):
        current = MetrologyRepository().get(before[equipment_id].uid)
        assert current is not None
        assert current.valid_until == before[equipment_id].valid_until
        assert current.status == before[equipment_id].status
        assert current.reference == "CERT-COMMUN"
        assert len(_plan_rows(equipment_id)) == 1
    assert common_documents([first, second, third]) == []
    assert len(common_documents([second, third])) == 0
    still = common_documents([third, _equipment()])
    assert still == []
    kept = common_documents([third, third])
    assert kept == []


def test_individual_and_reference_saves_keep_one_active_rule(env):
    from app.models.qualite import MetrologyReferenceWriteSchema
    from app.repositories.metrology_reference_repository import MetrologyReferenceRepository
    from app.repositories.qualite_repository import IdenticalPlanExists

    equipment_id = _equipment()
    created = apply_collective_plans([equipment_id], plan=RULE, confirm=False)
    assert created["applied"] is True
    plan_id = created["created"][0]["plan_id"]
    original = MetrologyPlanRepository().get(plan_id)
    repeated = apply_collective_plans([equipment_id], plan=RULE, confirm=False)
    assert repeated["applied"] is True
    assert repeated["created"] == []
    assert len(_plan_rows(equipment_id)) == 1
    untouched = MetrologyPlanRepository().get(plan_id)
    assert untouched.created_at == original.created_at
    assert untouched.updated_at == original.updated_at
    preview = apply_collective_plans(
        [equipment_id],
        plan={**RULE, "periodicity_months": 24, "default_provider": "Organisme"},
        confirm=False,
    )
    assert preview["applied"] is False
    assert preview["needs_confirmation"] is True
    assert "24 mois" in preview["changes"][0]["summary"]
    assert MetrologyPlanRepository().get(plan_id).periodicity_months == 12
    operation = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2024-05-01",
        metrology_plan_id=plan_id,
        reference="CERT-HIST",
    ))
    due = operation.valid_until
    confirmed = apply_collective_plans(
        [equipment_id],
        plan={**RULE, "periodicity_months": 24, "default_provider": "Organisme"},
        confirm=True,
    )
    assert confirmed["applied"] is True
    assert confirmed["changes"][0]["plan_id"] == plan_id
    updated = MetrologyPlanRepository().get(plan_id)
    assert updated.uid == plan_id
    assert updated.created_at == original.created_at
    assert updated.periodicity_months == 24
    assert updated.default_provider == "Organisme"
    assert updated.updated_at != original.updated_at
    kept = MetrologyRepository().get(operation.uid)
    assert kept.valid_until == due
    assert kept.reference == "CERT-HIST"
    with pytest.raises(IdenticalPlanExists):
        MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(
            **{**RULE, "periodicity_months": 24},
        ))
    other = MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(
        control_type="Étalonnage",
        periodicity_months=24,
        mode="Interne",
    ))
    verification = MetrologyPlanRepository().create(equipment_id, MetrologyPlanCreateSchema(
        control_type="Vérification",
        periodicity_months=6,
        mode="Interne",
    ))
    with pytest.raises(IdenticalPlanExists):
        MetrologyPlanRepository().update(other.uid, MetrologyPlanUpdateSchema(
            mode="Externe",
            reference="PROC-1",
            default_provider="Organisme",
        ))
    assert MetrologyPlanRepository().get(other.uid).periodicity_months == 24
    renamed = MetrologyPlanRepository().update(verification.uid, MetrologyPlanUpdateSchema(
        periodicity_months=18,
    ))
    assert renamed.uid == verification.uid
    assert renamed.created_at == verification.created_at
    assert renamed.periodicity_months == 18
    assert len(_plan_rows(equipment_id)) == 3
    alongside = apply_collective_plans(
        [equipment_id],
        plan={**RULE, "periodicity_months": 36},
        action="add",
    )
    assert alongside["applied"] is True
    assert len(_plan_rows(equipment_id)) == 4
    assert MetrologyPlanRepository().get(plan_id).periodicity_months == 24

    fresh = _equipment()
    reference = MetrologyReferenceRepository().create(MetrologyReferenceWriteSchema(
        equipment_type="Tamis toile métallique",
        control_type="Étalonnage",
        mode="Externe",
        frequency_text="12 mois",
    ))
    seeded = _rule(fresh, periodicity_months=24)
    before = MetrologyPlanRepository().get(seeded)
    held = apply_collective_plans([fresh], reference_rule_id=reference.uid, confirm=False)
    assert held["applied"] is False
    assert MetrologyPlanRepository().get(seeded).updated_at == before.updated_at
    applied = apply_collective_plans([fresh], reference_rule_id=reference.uid, confirm=True)
    assert applied["changes"][0]["plan_id"] == seeded
    assert len(_plan_rows(fresh)) == 1
    copied = MetrologyPlanRepository().get(seeded)
    assert copied.created_at == before.created_at
    assert copied.periodicity_months == 12
    assert copied.reference_rule_id == reference.uid


def test_simultaneous_rule_saves_leave_one_active_rule(env):
    import threading

    equipment_id = _equipment()
    errors = []

    def save():
        try:
            apply_collective_plans([equipment_id], plan=RULE, confirm=True)
        except Exception as exc:
            errors.append(exc)

    workers = [threading.Thread(target=save) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert errors == []
    assert len(_plan_rows(equipment_id)) == 1


def test_simultaneous_different_rules_both_remain(env):
    import threading

    equipment_id = _equipment()
    errors = []

    def save(months):
        try:
            apply_collective_plans(
                [equipment_id],
                plan={**RULE, "periodicity_months": months},
                action="add",
            )
        except Exception as exc:
            errors.append(exc)

    workers = [threading.Thread(target=save, args=(months,)) for months in (12, 24)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert errors == []
    assert sorted(row["periodicity_months"] for row in _plan_rows(equipment_id)) == [12, 24]


def test_collective_add_on_twelve_different_plans_does_not_rewrite_them(env):
    selected = [_equipment() for _ in range(12)]
    stored = []
    for index, equipment_id in enumerate(selected):
        if index < 4:
            stored.append(_rule(equipment_id))
        elif index < 8:
            stored.append(_rule(equipment_id, periodicity_months=24))
        elif index < 10:
            stored.append(_rule(
                equipment_id,
                control_type="Vérification",
                periodicity_months=6,
                mode="Interne",
                reference=None,
                default_provider=None,
            ))
        else:
            stored.append(None)
    preview = apply_collective_plans(selected, plan=RULE, confirm=False)
    assert preview["applied"] is False
    assert len(preview["unchanged"]) == 4
    assert len(preview["changes"]) == 4
    assert len(preview["created"]) == 4
    assert _plan_rows(selected[4])[0]["periodicity_months"] == 24
    assert _plan_rows(selected[-1]) == []
    added = apply_collective_plans(selected, plan=RULE, action="add")
    assert added["applied"] is True
    assert len(_plan_rows(selected[0])) == 1
    assert _plan_rows(selected[0])[0]["id"] == stored[0]
    different = _plan_rows(selected[4])
    assert [row["id"] for row in different][0] == stored[4]
    assert different[0]["periodicity_months"] == 24
    assert len(different) == 2
    assert len(_plan_rows(selected[-1])) == 1
    again = apply_collective_plans(selected, plan=RULE, confirm=False)
    assert again["applied"] is True
    assert len(again["unchanged"]) == 12
    assert len(_plan_rows(selected[4])) == 2


def test_situation_follows_the_latest_performed_operation(env):
    from app.core.database import connect_domain
    from app.services.metrology_status import list_performed_situation, list_status

    equipment_id = _equipment()
    plan_id = _rule(equipment_id)
    with connect_domain("core") as connection:
        assert list_performed_situation(connection, equipment_id=equipment_id) == []
        pilotage = list_status(
            connection,
            equipment_id=equipment_id,
            include_inactive=True,
            include_not_applicable=True,
        )
    assert any(row["plan_id"] == plan_id and row["metrology_situation"] == "Sans contrôle" for row in pilotage)

    recent = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-10-20",
        metrology_plan_id=plan_id,
    ))
    older = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2025-10-15",
        metrology_plan_id=plan_id,
    ))
    with connect_domain("core") as connection:
        connection.execute(
            """INSERT INTO qualite_metrology_plan
               (equipment_id, control_type, mode, active, frequency_mode)
               VALUES (?, 'Vérification', 'Interne', 1, 'before_use')""",
            [equipment_id],
        )
        before_use = int(connection.execute(
            """SELECT id FROM qualite_metrology_plan
               WHERE equipment_id=? AND frequency_mode='before_use'""",
            [equipment_id],
        ).fetchone()[0])
    checked = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Vérification",
        status="Valide",
        performed_on="2026-11-22",
        metrology_plan_id=before_use,
    ))
    with connect_domain("core") as connection:
        shown = list_performed_situation(connection, equipment_id=equipment_id)
        pilotage_after = list_status(
            connection,
            equipment_id=equipment_id,
            include_inactive=True,
            include_not_applicable=True,
        )
    by_type = {row["control_type"]: row for row in shown}
    assert set(by_type) == {"Étalonnage", "Vérification"}
    assert by_type["Étalonnage"]["last_operation_id"] == recent.uid
    assert by_type["Étalonnage"]["last_performed_on"][:10] == "2026-10-20"
    assert by_type["Vérification"]["last_operation_id"] == checked.uid
    assert by_type["Vérification"]["last_performed_on"][:10] == "2026-11-22"
    assert all(row["control_type"] != "Vérification" for row in pilotage_after)
    assert any(row["plan_id"] == plan_id for row in pilotage_after)

    MetrologyRepository().delete(older.uid)
    with connect_domain("core") as connection:
        after_old = {row["control_type"]: row for row in list_performed_situation(connection, equipment_id=equipment_id)}
    assert after_old["Étalonnage"]["last_operation_id"] == recent.uid
    restored = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2025-10-15",
        metrology_plan_id=plan_id,
    ))
    same_day = MetrologyRepository().create(MetrologyCreateSchema(
        equipment_id=equipment_id,
        control_type="Étalonnage",
        status="Valide",
        performed_on="2026-10-20",
        metrology_plan_id=plan_id,
    ))
    with connect_domain("core") as connection:
        tied = {row["control_type"]: row for row in list_performed_situation(connection, equipment_id=equipment_id)}
    assert tied["Étalonnage"]["last_operation_id"] == max(recent.uid, same_day.uid)
    MetrologyRepository().delete(recent.uid)
    MetrologyRepository().delete(same_day.uid)
    with connect_domain("core") as connection:
        after_latest = {row["control_type"]: row for row in list_performed_situation(connection, equipment_id=equipment_id)}
    assert after_latest["Étalonnage"]["last_operation_id"] == restored.uid
    assert after_latest["Étalonnage"]["last_performed_on"][:10] == "2025-10-15"
    MetrologyRepository().delete(restored.uid)
    with connect_domain("core") as connection:
        after_none = {row["control_type"]: row for row in list_performed_situation(connection, equipment_id=equipment_id)}
    assert "Étalonnage" not in after_none
    assert after_none["Vérification"]["last_operation_id"] == checked.uid
    assert len(_plan_rows(equipment_id)) == 2
    MetrologyRepository().delete(checked.uid)
    with connect_domain("core") as connection:
        assert list_performed_situation(connection, equipment_id=equipment_id) == []
        assert any(row["plan_id"] == plan_id for row in list_status(
            connection,
            equipment_id=equipment_id,
            include_inactive=True,
            include_not_applicable=True,
        ))


def test_real_sieve_situation_keeps_recorded_operations(env):
    from urllib.parse import urlparse

    import psycopg

    from app.core.domain_connection import PostgresDomainConnection
    from app.services.metrology_status import list_performed_situation
    from tests.postgres_isolation import _values

    url = _values()["RALAB_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    parsed = urlparse(url)
    if parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path.strip("/") != "ralab5_beta":
        pytest.skip("La vérification en lecture exige la Beta locale.")
    raw = psycopg.connect(url)
    raw.execute("SET search_path TO core, public")
    connection = PostgresDomainConnection(raw, rollback_on_success=True, domain="core")
    try:
        assert connection.execute("SELECT count(*) AS n FROM qualite_equipment").fetchone()["n"] == 1084
        assert connection.execute("SELECT count(*) AS n FROM qualite_metrology_plan").fetchone()["n"] == 555
        for code in ("RA TA 004", "RA TA 005"):
            equipment_id = int(connection.execute(
                "SELECT id FROM qualite_equipment WHERE code=?",
                [code],
            ).fetchone()["id"])
            expected = {
                row["control_type"]: row
                for row in connection.execute(
                    """
                    SELECT m.control_type, m.performed_on, m.id
                    FROM qualite_metrology m
                    JOIN (
                        SELECT id
                        FROM (
                            SELECT id,
                                   ROW_NUMBER() OVER (
                                       PARTITION BY control_type
                                       ORDER BY CASE WHEN performed_on IS NULL OR trim(performed_on) = '' THEN 1 ELSE 0 END,
                                                performed_on DESC,
                                                id DESC
                                   ) AS rn
                            FROM qualite_metrology
                            WHERE equipment_id=?
                        ) ranked
                        WHERE rn = 1
                    ) latest ON latest.id = m.id
                    """,
                    [equipment_id],
                ).fetchall()
            }
            shown = {row["control_type"]: row for row in list_performed_situation(connection, equipment_id=equipment_id)}
            assert set(shown) == set(expected)
            for control_type, operation in expected.items():
                assert shown[control_type]["last_operation_id"] == int(operation["id"])
                assert str(shown[control_type]["last_performed_on"] or "")[:10] == str(operation["performed_on"] or "")[:10]
        sieve = int(connection.execute(
            "SELECT id FROM qualite_equipment WHERE code=?",
            ["RA TA 004"],
        ).fetchone()["id"])
        shown = {
            row["control_type"]: row
            for row in list_performed_situation(connection, equipment_id=sieve)
        }
        # La vérification 251 a été saisie le 25/11/2026, avec une date au 22/11.
        # Elle a été retirée le soir même, avec les autres essais de cette journée.
        # La copie du 22/11 ne contient aucune opération pour ce tamis.
        assert sieve == 399
        assert connection.execute(
            "SELECT count(*) AS n FROM qualite_metrology WHERE equipment_id=?",
            [sieve],
        ).fetchone()["n"] == 0
        assert shown == {}
        assert connection.execute(
            """SELECT count(*) AS n FROM qualite_metrology_plan
               WHERE equipment_id=? AND control_type='Étalonnage' AND active=1""",
            [sieve],
        ).fetchone()["n"] == 1
        connection.rollback()
    finally:
        connection.close()
