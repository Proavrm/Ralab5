"""Fondation Vie du matériel. Écrit seulement dans une base jetable, puis efface ses lignes."""
from __future__ import annotations

import uuid
from datetime import date

import pytest

from app.models.qualite import EquipmentCreateSchema, EquipmentUpdateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.equipment_life import EquipmentLifeError, EquipmentLifeService, followup_satisfied
from app.services.equipment_usability import assess_equipment
from tests.postgres_isolation import activate_disposable_postgres

DATABASE = "ralab5_beta_tmp_life"
ACTOR = "test.vie"


@pytest.fixture(scope="module", autouse=True)
def _drop_life_database():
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

    with connect_domain("core") as conn:
        name = conn.execute("SELECT current_database()").fetchone()[0]
        if name != DATABASE:
            raise RuntimeError(name)
        before = conn.execute(
            "SELECT count(*) FROM qualite_equipment WHERE code NOT LIKE 'ZZ-VIE-%'"
        ).fetchone()[0]
    yield
    with connect_domain("core") as conn:
        name = conn.execute("SELECT current_database()").fetchone()[0]
        if name != DATABASE:
            raise RuntimeError(name)
        rows = conn.execute("SELECT id FROM qualite_equipment WHERE code LIKE 'ZZ-VIE-%'").fetchall()
        for row in rows:
            _purge(conn, int(row["id"]))
        after = conn.execute(
            "SELECT count(*) FROM qualite_equipment WHERE code NOT LIKE 'ZZ-VIE-%'"
        ).fetchone()[0]
        left = conn.execute(
            "SELECT count(*) FROM qualite_equipment WHERE code LIKE 'ZZ-VIE-%'"
        ).fetchone()[0]
    assert after == before
    assert left == 0


def _purge(conn, equipment_id: int) -> None:
    conn.execute(
        """
        DELETE FROM qualite_equipment_life_document
        WHERE event_id IN (SELECT id FROM qualite_equipment_life_event WHERE equipment_id=?)
        """,
        [equipment_id],
    )
    conn.execute(
        """
        DELETE FROM qualite_equipment_life_change
        WHERE event_id IN (SELECT id FROM qualite_equipment_life_event WHERE equipment_id=?)
        """,
        [equipment_id],
    )
    conn.execute("DELETE FROM qualite_equipment_life_event WHERE equipment_id=?", [equipment_id])
    conn.execute("DELETE FROM qualite_metrology_check_session WHERE equipment_id=?", [equipment_id])
    conn.execute("DELETE FROM qualite_metrology WHERE equipment_id=?", [equipment_id])
    conn.execute("DELETE FROM qualite_metrology_plan WHERE equipment_id=?", [equipment_id])
    conn.execute(
        "DELETE FROM qualite_equipment WHERE id=? AND code LIKE 'ZZ-VIE-%'",
        [equipment_id],
    )


def _labs():
    from app.repositories.laboratoires_repository import LaboratoiresRepository

    codes = {item.code for item in LaboratoiresRepository().list_all()}
    if "SP" not in codes or "PDC" not in codes:
        raise AssertionError(f"SP et PDC sont requis pour le scénario, trouvés : {sorted(codes)[:12]}")
    return "SP", "PDC"


def _equipment(owner: str, lieu: str = "Site importé") -> int:
    created = EquipmentRepository().create(EquipmentCreateSchema(
        code=f"ZZ-VIE-{uuid.uuid4().hex[:8]}",
        label="Matériel de test vie",
        status="En service",
        labo_code=owner,
        lieu=lieu,
        equipment_type="balance",
        usage_scope="Labo",
        metrology_required=False,
    ))
    return int(created.uid)


def _row(equipment_id: int):
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        return conn.execute("SELECT * FROM qualite_equipment WHERE id=?", [equipment_id]).fetchone()


def _changes(event_id: int):
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        return conn.execute(
            "SELECT phase, field_name, value_before, value_after FROM qualite_equipment_life_change WHERE event_id=? ORDER BY id",
            [event_id],
        ).fetchall()


def test_loan_transfer_and_effective_lab(env):
    owner, borrower = _labs()
    service = EquipmentLifeService()
    equipment_id = _equipment(owner, "Site importé")
    opened = service.open_loan(equipment_id, {
        "start_date": "2026-03-01",
        "user_labo_code": borrower,
        "current_location": "Chez l'emprunteur",
        "provided": {"start_date", "user_labo_code", "current_location"},
    }, ACTOR)
    row = _row(equipment_id)
    assert (row["labo_code"] or "").upper() == owner
    assert (row["user_labo_code"] or "").upper() == borrower
    assert row["status"] == "En service"
    with pytest.raises(EquipmentLifeError):
        service.open_loan(equipment_id, {
            "start_date": "2026-03-02",
            "user_labo_code": owner,
            "provided": {"start_date", "user_labo_code"},
        }, ACTOR)
    proposal = service.loan_proposal(equipment_id, opened["event_id"])
    assert proposal["user_labo_code"] == ""
    assert proposal["current_location"] == "Site importé"
    service.close_loan(equipment_id, opened["event_id"], {
        "end_date": "2026-03-20",
        "user_labo_code": "",
        "current_location": "Magasin",
        "provided": {"end_date", "user_labo_code", "current_location"},
    }, ACTOR)
    row = _row(equipment_id)
    assert row["user_labo_code"] in (None, "")
    assert row["current_location"] == "Magasin"
    phases = {(item["phase"], item["field_name"]) for item in _changes(opened["event_id"])}
    assert ("open", "user_labo_code") in phases
    assert ("close", "user_labo_code") in phases
    verdict = _assess(equipment_id)
    assert verdict["verdict"] == "Utilisable"
    assert not any("prêt" in reason.lower() for reason in verdict["blocking_reasons"])

    kept = service.transfer(equipment_id, {
        "on_date": "2026-04-01",
        "labo_code": borrower,
        "user_decision": "keep",
        "provided": {"on_date", "labo_code", "user_decision"},
    }, ACTOR)
    row = _row(equipment_id)
    assert (row["labo_code"] or "").upper() == borrower
    assert (row["user_labo_code"] or "").upper() == owner
    user_change = [item for item in _changes(kept["event_id"]) if item["field_name"] == "user_labo_code"]
    assert user_change and user_change[0]["value_before"] in (None, "")
    assert (user_change[0]["value_after"] or "").upper() == owner

    service.transfer(equipment_id, {
        "on_date": "2026-04-02",
        "user_labo_code": "",
        "provided": {"on_date", "user_labo_code"},
    }, ACTOR)
    with pytest.raises(EquipmentLifeError):
        service.transfer(equipment_id, {
            "on_date": "2026-04-03",
            "labo_code": owner,
            "provided": {"on_date", "labo_code"},
        }, ACTOR)
    followed = service.transfer(equipment_id, {
        "on_date": "2026-04-03",
        "labo_code": owner,
        "user_decision": "follow",
        "provided": {"on_date", "labo_code", "user_decision"},
    }, ACTOR)
    row = _row(equipment_id)
    assert (row["labo_code"] or "").upper() == owner
    assert row["user_labo_code"] in (None, "")
    assert not any(item["field_name"] == "user_labo_code" for item in _changes(followed["event_id"]))

    service.open_loan(equipment_id, {
        "start_date": "2026-05-01",
        "user_labo_code": borrower,
        "provided": {"start_date", "user_labo_code"},
    }, ACTOR)
    from app.core.database import connect_domain
    from app.services.equipment_trial_selection import list_candidates
    from app.services.metrology_status import list_status

    with connect_domain("core") as conn:
        visible = list_candidates(conn, "balance", labo_code=borrower)
        hidden = list_candidates(conn, "balance", labo_code=owner)
        pilot_owner = list_status(conn, labo_code=owner, include_inactive=True, include_not_applicable=True)
        pilot_user = list_status(conn, labo_code=borrower, include_inactive=True, include_not_applicable=True)
    assert any(item["equipment_id"] == equipment_id for item in visible)
    assert not any(item["equipment_id"] == equipment_id for item in hidden)
    assert any(item["equipment_id"] == equipment_id for item in pilot_owner)
    assert not any(item["equipment_id"] == equipment_id for item in pilot_user)


def test_service_followup_end_and_sheet(env):
    owner, borrower = _labs()
    service = EquipmentLifeService()
    equipment_id = _equipment(owner)
    commissioned = service.commissioning(equipment_id, "2024-01-15", ACTOR)
    with pytest.raises(EquipmentLifeError):
        service.commissioning(equipment_id, "2024-02-01", ACTOR)
    loan = service.open_loan(equipment_id, {
        "start_date": "2026-06-01",
        "user_labo_code": borrower,
        "provided": {"start_date", "user_labo_code"},
    }, ACTOR)
    opened = service.open_service(equipment_id, {
        "event_type": "sav",
        "start_date": "2026-06-10",
        "provided": {"event_type", "start_date"},
    }, ACTOR)
    assert _row(equipment_id)["status"] == "En service"
    assert _assess(equipment_id)["verdict"] == "Non utilisable"
    with pytest.raises(EquipmentLifeError):
        service.open_service(equipment_id, {
            "event_type": "maintenance",
            "start_date": "2026-06-11",
            "provided": {"event_type", "start_date"},
        }, ACTOR)
    service.close_loan(equipment_id, loan["event_id"], {
        "end_date": "2026-06-12",
        "user_labo_code": "",
        "current_location": "",
        "provided": {"end_date", "user_labo_code", "current_location"},
    }, ACTOR)
    service.close_service(equipment_id, opened["event_id"], {
        "end_date": "2026-06-20",
        "metrology_followup": "etalonnage",
        "provided": {"end_date", "metrology_followup"},
    }, ACTOR)
    assert _row(equipment_id)["status"] == "En service"
    assert any("étalonnage" in reason for reason in _assess(equipment_id)["blocking_reasons"])
    _operation(equipment_id, "Étalonnage", "Non conforme", "2026-06-21")
    assert any("étalonnage" in reason for reason in _assess(equipment_id)["blocking_reasons"])
    _operation(equipment_id, "Étalonnage", "En cours", "2026-06-22")
    _operation(equipment_id, "Étalonnage", "Valide", None)
    _operation(equipment_id, "Vérification", "Valide", "2026-06-22")
    _operation(equipment_id, "Étalonnage", "Valide", "2026-06-19")
    assert any("étalonnage" in reason for reason in _assess(equipment_id)["blocking_reasons"])
    _operation(equipment_id, "Étalonnage", "Valide", "2026-06-20")
    assert not any("étalonnage" in reason for reason in _assess(equipment_id)["blocking_reasons"])

    _followup_matrix(equipment_id)

    service.open_service(equipment_id, {
        "event_type": "maintenance",
        "start_date": "2026-07-01",
        "provided": {"event_type", "start_date"},
    }, ACTOR)
    maintenance = _open_event(equipment_id, "maintenance")
    with pytest.raises(EquipmentLifeError):
        service.end_of_life(equipment_id, "2026-07-01", ACTOR)
    service.close_service(equipment_id, maintenance, {
        "end_date": "2026-07-02",
        "metrology_followup": "aucun",
        "status": "En maintenance",
        "provided": {"end_date", "metrology_followup", "status"},
    }, ACTOR)
    assert _row(equipment_id)["status"] == "En maintenance"
    ended = service.end_of_life(equipment_id, "2026-08-01", ACTOR, "Réforme")
    row = _row(equipment_id)
    assert row["status"] == "Réformé"
    end_changes = _changes(ended["event_id"])
    assert any(item["field_name"] == "status" and item["value_after"] == "Réformé" for item in end_changes)
    sheet = service.life_sheet(equipment_id)
    assert sheet["du"] == "2024-01-15"
    assert sheet["au"] == "2026-08-01"
    names = [line["intervention"] for line in sheet["history"]]
    assert "Mise en service" not in names
    assert "Fin de vie" not in names
    assert names.index("Prêt") < names.index("Retour de prêt")
    assert "SAV" in names and "Retour SAV" in names
    assert names.count("Maintenance") == 2
    assert "Transfert" not in names
    dates = [line["date"] for line in sheet["history"] if line["date"]]
    assert dates == sorted(dates)
    assert sheet["situation"]["status"] == "Réformé"
    assert commissioned["event_id"]
    with pytest.raises(EquipmentLifeError):
        service.add_document(commissioned["event_id"], {
            "document_kind": "autre",
            "file_name": "hors.dat",
            "stored_path": "qualite/metrology/1/hors.dat",
        }, ACTOR)


def test_put_and_qualify_do_not_rewrite_situation(env):
    owner, borrower = _labs()
    equipment_id = _equipment(owner)
    repository = EquipmentRepository()
    saved = repository.update(equipment_id, EquipmentUpdateSchema(label="Libellé conservé", status="En service", labo_code=owner))
    assert saved.label == "Libellé conservé"
    assert saved.status == "En service"
    with pytest.raises(EquipmentLifeError):
        repository.update(equipment_id, EquipmentUpdateSchema(label="Ne doit pas passer", status="Hors service"))
    assert _row(equipment_id)["label"] == "Libellé conservé"
    assert _row(equipment_id)["status"] == "En service"
    with pytest.raises(EquipmentLifeError):
        repository.qualify([equipment_id], {"labo_code": borrower})
    with pytest.raises(EquipmentLifeError):
        repository.qualify([equipment_id], {"status": "Réformé"})
    updated, skipped = repository.qualify([equipment_id], {"equipment_type": "balance"})
    assert updated == 1 and skipped == 0
    row = _row(equipment_id)
    assert (row["labo_code"] or "").upper() == owner
    assert row["status"] == "En service"
    assert row["lieu"] == "Site importé"
    moved = repository.update(equipment_id, EquipmentUpdateSchema(lieu="Site corrigé"))
    assert moved.lieu == "Site corrigé"
    assert moved.labo_code.upper() == owner


def _assess(equipment_id: int) -> dict:
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        return assess_equipment(conn, equipment_id)


def _operation(equipment_id: int, control: str, status: str, performed) -> None:
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        conn.execute(
            """
            INSERT INTO qualite_metrology (equipment_id, control_type, status, performed_on)
            VALUES (?, ?, ?, ?)
            """,
            [equipment_id, control, status, performed],
        )


def _open_event(equipment_id: int, event_type: str) -> int:
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        row = conn.execute(
            """
            SELECT id FROM qualite_equipment_life_event
            WHERE equipment_id=? AND event_type=? AND status='en_cours'
            """,
            [equipment_id, event_type],
        ).fetchone()
    return int(row["id"])


def _followup_matrix(equipment_id: int) -> None:
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        assert followup_satisfied(conn, equipment_id, "a_determiner", "2026-01-01") is False
        assert followup_satisfied(conn, equipment_id, "aucun", "2026-01-01") is True
        internal = conn.execute(
            """
            INSERT INTO qualite_metrology_plan (equipment_id, control_type, mode, active)
            VALUES (?, 'Vérification', 'Interne', 1) RETURNING id
            """,
            [equipment_id],
        ).fetchone()
        external = conn.execute(
            """
            INSERT INTO qualite_metrology_plan (equipment_id, control_type, mode, active)
            VALUES (?, 'Vérification', 'Externe', 1) RETURNING id
            """,
            [equipment_id],
        ).fetchone()
        templated = conn.execute(
            """
            INSERT INTO qualite_metrology_plan
                (equipment_id, control_type, mode, active, check_template_id)
            VALUES (?, 'Vérification', 'Interne', 1, 1) RETURNING id
            """,
            [equipment_id],
        ).fetchone()
        good = conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, metrology_plan_id)
            VALUES (?, 'Vérification', 'Valide', '2026-09-02', ?) RETURNING id
            """,
            [equipment_id, int(internal["id"])],
        ).fetchone()
        outside = conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, metrology_plan_id)
            VALUES (?, 'Vérification', 'Valide', '2026-09-02', ?) RETURNING id
            """,
            [equipment_id, int(external["id"])],
        ).fetchone()
        linked = conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, metrology_plan_id)
            VALUES (?, 'Vérification', 'Valide', '2026-09-03', ?) RETURNING id
            """,
            [equipment_id, int(templated["id"])],
        ).fetchone()
        assert followup_satisfied(conn, equipment_id, "controle_interne", "2026-09-01") is True
        conn.execute("DELETE FROM qualite_metrology WHERE id=?", [int(good["id"])])
        assert followup_satisfied(conn, equipment_id, "controle_interne", "2026-09-01") is False
        conn.execute(
            """
            INSERT INTO qualite_metrology_check_session
                (equipment_id, metrology_plan_id, metrology_operation_id, template_id,
                 template_version, template_snapshot, status, conclusion, performed_on)
            VALUES (?, ?, ?, 1, 1, '{}', 'draft', 'a_completer', '2026-09-03')
            """,
            [equipment_id, int(templated["id"]), int(linked["id"])],
        )
        assert followup_satisfied(conn, equipment_id, "controle_interne", "2026-09-01") is False
        conn.execute(
            """
            UPDATE qualite_metrology_check_session
            SET status='validated', conclusion='conforme'
            WHERE metrology_operation_id=?
            """,
            [int(linked["id"])],
        )
        assert followup_satisfied(conn, equipment_id, "controle_interne", "2026-09-01") is True
        assert outside["id"]


def test_service_folder_keeps_several_documents_off_the_life_sheet(env):
    owner, _borrower = _labs()
    equipment_id = _equipment(owner)
    service = EquipmentLifeService()
    opened = service.open_service(equipment_id, {
        "event_type": "sav",
        "start_date": "2026-11-22",
        "reference": "DOS-SAV-01",
        "provided": {"event_type", "start_date", "reference"},
    }, ACTOR)
    event_id = opened["event_id"]
    for kind, name in (("devis", "devis-a.pdf"), ("devis", "devis-b.pdf"), ("facture", "facture-1.pdf")):
        service.add_document(event_id, {
            "document_kind": kind,
            "file_name": name,
            "stored_path": f"qualite/life/{event_id}/{name}",
            "content_type": "application/pdf",
        }, ACTOR)
    listed = service.list_documents(event_id)
    assert [item["document_kind"] for item in listed] == ["devis", "devis", "facture"]
    assert [item["file_name"] for item in listed] == ["devis-a.pdf", "devis-b.pdf", "facture-1.pdf"]
    assert all(item["created_by"] == ACTOR and item["created_at"] for item in listed)
    sheet = service.life_sheet(equipment_id)
    sav_lines = [line for line in sheet["history"] if line["intervention"] in {"SAV", "Retour SAV"}]
    assert [line["intervention"] for line in sav_lines] == ["SAV"]
    assert sav_lines[0]["document"] == "DOS-SAV-01"
    assert all(line["document"] != "devis-a.pdf" for line in sheet["history"])


def test_life_span_uses_purchase_or_first_calibration(env):
    owner, _borrower = _labs()
    purchased = EquipmentRepository().create(EquipmentCreateSchema(
        code=f"ZZ-VIE-{uuid.uuid4().hex[:8]}",
        label="Matériel de test vie",
        status="En service",
        labo_code=owner,
        lieu="Site importé",
        equipment_type="balance",
        usage_scope="Labo",
        metrology_required=False,
        purchase_date="2021-05-01",
    ))
    sheet = EquipmentLifeService().life_sheet(int(purchased.uid))
    assert sheet["du"] == "2021-05-01"
    assert sheet["au"] == date.today().isoformat()

    bare = _equipment(owner)
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        plan = conn.execute(
            """
            INSERT INTO qualite_metrology_plan
                (equipment_id, control_type, periodicity_months, active)
            VALUES (?, 'Étalonnage', 12, 1)
            RETURNING id
            """,
            [bare],
        ).fetchone()
        conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, metrology_plan_id)
            VALUES (?, 'Étalonnage', 'Valide', '2022-04-07', ?)
            """,
            [bare, int(plan["id"])],
        )
    estimated = EquipmentLifeService().life_sheet(bare)
    assert estimated["du"] == "2021-04-07"
    assert estimated["au"] == date.today().isoformat()

    reformed = _equipment(owner)
    service = EquipmentLifeService()
    service.change_state(reformed, "2024-03-01", "Réformé", ACTOR, "Sans fin de vie")
    with connect_domain("core") as conn:
        plan = conn.execute(
            """
            INSERT INTO qualite_metrology_plan
                (equipment_id, control_type, periodicity_months, active)
            VALUES (?, 'Étalonnage', 12, 1)
            RETURNING id
            """,
            [reformed],
        ).fetchone()
        conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, metrology_plan_id)
            VALUES (?, 'Étalonnage', 'Valide', '2025-01-15', ?)
            """,
            [reformed, int(plan["id"])],
        )
    closed = service.life_sheet(reformed)
    assert closed["situation"]["status"] == "Réformé"
    assert closed["au"] == ""


WRITER = {
    "full_control": False,
    "cells": [{"module_code": "qualite", "action_code": "update", "allowed": True}],
}
VIEWER = {
    "full_control": False,
    "cells": [{"module_code": "qualite", "action_code": "view", "allowed": True}],
}


def _events(equipment_id: int, kind: str | None = None):
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        sql = """
            SELECT id, event_type, start_date::text AS start_date, reason, created_by, details
            FROM qualite_equipment_life_event
            WHERE equipment_id=?
        """
        params = [equipment_id]
        if kind:
            sql += " AND event_type=?"
            params.append(kind)
        sql += " ORDER BY id"
        return conn.execute(sql, params).fetchall()


def test_code_stays_fixed_after_creation(env):
    owner, _borrower = _labs()
    code = f"ZZ-VIE-{uuid.uuid4().hex[:8]}"
    created = EquipmentRepository().create(EquipmentCreateSchema(
        code=code,
        label="Matériel de test vie",
        status="En service",
        labo_code=owner,
        lieu="Site importé",
        equipment_type="balance",
        usage_scope="Labo",
        metrology_required=False,
    ))
    assert created.code == code
    saved = EquipmentLifeService().save_form(
        int(created.uid),
        EquipmentUpdateSchema(code=code, label="Libellé corrigé", manufacturer="MATEST"),
        ACTOR,
        WRITER,
    )
    assert saved.code == code
    assert saved.label == "Libellé corrigé"
    assert saved.manufacturer == "MATEST"
    with pytest.raises(EquipmentLifeError) as refused:
        EquipmentRepository().update(int(created.uid), EquipmentUpdateSchema(code=f"{code}-X", label="Refusé"))
    assert refused.value.status_code == 409
    assert _row(int(created.uid))["label"] == "Libellé corrigé"
    with pytest.raises(EquipmentLifeError):
        EquipmentLifeService().save_form(
            int(created.uid),
            EquipmentUpdateSchema(code="ZZ-AUTRE", manufacturer="NOPE"),
            ACTOR,
            WRITER,
        )
    assert (_row(int(created.uid))["manufacturer"] or "") == "MATEST"


def test_form_status_uses_life_and_can_return_to_service(env):
    owner, borrower = _labs()
    service = EquipmentLifeService()
    bare = _equipment(owner)
    service.save_form(
        bare,
        EquipmentUpdateSchema(status="Hors service", manufacturer="ACME"),
        ACTOR,
        WRITER,
    )
    assert _row(bare)["status"] == "Hors service"
    assert _row(bare)["manufacturer"] == "ACME"
    states = _events(bare, "changement_etat")
    assert len(states) == 1
    assert states[0]["created_by"] == ACTOR
    traced = _changes(int(states[0]["id"]))
    assert any(item["value_before"] == "En service" and item["value_after"] == "Hors service" for item in traced)
    before = len(_events(bare))
    service.save_form(bare, EquipmentUpdateSchema(status="Hors service", notes="sans nouvel état"), ACTOR, WRITER)
    assert len(_events(bare)) == before

    service.save_form(bare, EquipmentUpdateSchema(status="En service"), ACTOR, WRITER)
    assert _row(bare)["status"] == "En service"
    assert len(_events(bare, "changement_etat")) == 2

    measured = _equipment(owner)
    _operation(measured, "Étalonnage", "Valide", "2024-01-15")
    service.save_form(measured, EquipmentUpdateSchema(status="Non utilisé"), ACTOR, WRITER)
    service.save_form(measured, EquipmentUpdateSchema(status="En service"), ACTOR, WRITER)
    assert _row(measured)["status"] == "En service"
    assert len(_events(measured, "changement_etat")) == 2

    loaned = _equipment(owner)
    service.open_loan(loaned, {
        "start_date": "2026-04-01",
        "user_labo_code": borrower,
        "provided": {"start_date", "user_labo_code"},
    }, ACTOR)
    with pytest.raises(EquipmentLifeError, match="encore ouvert"):
        service.save_form(
            loaned,
            EquipmentUpdateSchema(status="Réformé", manufacturer="BLOQUE"),
            ACTOR,
            WRITER,
        )
    assert _row(loaned)["status"] == "En service"
    assert not (_row(loaned)["manufacturer"] or "").strip()

    reformed = _equipment(owner)
    service.save_form(reformed, EquipmentUpdateSchema(status="Réformé"), ACTOR, WRITER)
    assert _events(reformed, "fin_de_vie") == []
    assert _row(reformed)["status"] == "Réformé"
    service.end_of_life(reformed, "2026-08-01", ACTOR, "Fin")
    with pytest.raises(EquipmentLifeError, match="fin de vie"):
        service.save_form(
            reformed,
            EquipmentUpdateSchema(status="En service", label="Ne doit pas passer"),
            ACTOR,
            WRITER,
        )
    assert _row(reformed)["status"] == "Réformé"
    assert _row(reformed)["label"] == "Matériel de test vie"


def test_owner_correction_is_administrative_and_keeps_transfer(env):
    owner, borrower = _labs()
    service = EquipmentLifeService()
    equipment_id = _equipment(owner)
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        conn.execute(
            """
            UPDATE qualite_equipment
            SET user_labo_code=?, current_location=?, affectation=?
            WHERE id=?
            """,
            [borrower, "Atelier", "Chantier A", equipment_id],
        )
        plan = conn.execute(
            """
            INSERT INTO qualite_metrology_plan
                (equipment_id, control_type, periodicity_months, active)
            VALUES (?, 'Étalonnage', 12, 1)
            RETURNING id
            """,
            [equipment_id],
        ).fetchone()
        conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, reference, metrology_plan_id)
            VALUES (?, 'Étalonnage', 'Valide', '2024-05-01', 'CERT-1', ?)
            """,
            [equipment_id, int(plan["id"])],
        )
    with pytest.raises(EquipmentLifeError, match="justification"):
        service.save_form(
            equipment_id,
            EquipmentUpdateSchema(labo_code=borrower, manufacturer="SANS"),
            ACTOR,
            WRITER,
        )
    assert (_row(equipment_id)["labo_code"] or "").upper() == owner
    assert not (_row(equipment_id)["manufacturer"] or "").strip()
    with pytest.raises(EquipmentLifeError) as denied:
        service.save_form(
            equipment_id,
            EquipmentUpdateSchema(labo_code=borrower, owner_lab_reason="Erreur de saisie"),
            ACTOR,
            VIEWER,
        )
    assert denied.value.status_code == 403
    assert (_row(equipment_id)["labo_code"] or "").upper() == owner

    service.save_form(
        equipment_id,
        EquipmentUpdateSchema(
            labo_code=borrower,
            owner_lab_reason="Enregistré dans le mauvais laboratoire",
            manufacturer="CONTROLE",
        ),
        ACTOR,
        WRITER,
    )
    row = _row(equipment_id)
    assert (row["labo_code"] or "").upper() == borrower
    assert (row["user_labo_code"] or "").upper() == borrower
    assert row["current_location"] == "Atelier"
    assert row["affectation"] == "Chantier A"
    assert row["manufacturer"] == "CONTROLE"
    assert row["lieu"] == "Site importé"
    corrections = _events(equipment_id, "correction_laboratoire")
    assert len(corrections) == 1
    assert corrections[0]["reason"] == "Enregistré dans le mauvais laboratoire"
    assert corrections[0]["created_by"] == ACTOR
    traced = _changes(int(corrections[0]["id"]))
    assert any(item["field_name"] == "labo_code" and item["value_after"] == borrower for item in traced)
    assert _events(equipment_id, "transfert") == []
    sheet = service.life_sheet(equipment_id)
    assert any(line["intervention"] == "Correction administrative" for line in sheet["history"])
    assert not any(line["intervention"] == "Transfert" for line in sheet["history"])
    with connect_domain("core") as conn:
        operations = conn.execute(
            "SELECT reference FROM qualite_metrology WHERE equipment_id=?",
            [equipment_id],
        ).fetchall()
        plans = conn.execute(
            "SELECT id FROM qualite_metrology_plan WHERE equipment_id=? AND active=1",
            [equipment_id],
        ).fetchall()
    assert [item["reference"] for item in operations] == ["CERT-1"]
    assert len(plans) == 1

    implicit = _equipment(owner)
    service.save_form(
        implicit,
        EquipmentUpdateSchema(labo_code=borrower, owner_lab_reason="Laboratoire vide à l'origine"),
        ACTOR,
        WRITER,
    )
    kept = _row(implicit)
    assert (kept["labo_code"] or "").upper() == borrower
    assert (kept["user_labo_code"] or "").upper() == owner
    assert _events(implicit, "transfert") == []

    service.transfer(implicit, {
        "on_date": "2026-11-25",
        "current_location": "Dépôt",
        "provided": {"on_date", "current_location"},
    }, ACTOR)
    moved = _row(implicit)
    assert moved["current_location"] == "Dépôt"
    assert len(_events(implicit, "transfert")) == 1
    assert (moved["labo_code"] or "").upper() == borrower


def test_commissioning_date_is_single_and_orders_the_life_sheet(env):
    owner, _borrower = _labs()
    service = EquipmentLifeService()
    dated = EquipmentRepository().create(EquipmentCreateSchema(
        code=f"ZZ-VIE-{uuid.uuid4().hex[:8]}",
        label="Matériel de test vie",
        status="En service",
        labo_code=owner,
        purchase_date="2020-01-01",
        commissioning_date="2020-02-02",
        equipment_type="balance",
        usage_scope="Labo",
        metrology_required=False,
    ), actor=ACTOR)
    sheet = service.life_sheet(int(dated.uid))
    assert sheet["commissioning_date"] == "2020-02-02"
    assert sheet["du"] == "2020-02-02"
    assert len(_events(int(dated.uid), "mise_en_service")) == 1

    purchased = EquipmentRepository().create(EquipmentCreateSchema(
        code=f"ZZ-VIE-{uuid.uuid4().hex[:8]}",
        label="Matériel de test vie",
        status="En service",
        labo_code=owner,
        purchase_date="2019-06-01",
        equipment_type="balance",
        usage_scope="Labo",
        metrology_required=False,
    ))
    purchased_sheet = service.life_sheet(int(purchased.uid))
    assert purchased_sheet["du"] == "2019-06-01"
    assert purchased_sheet["commissioning_date"] == ""
    assert _events(int(purchased.uid), "mise_en_service") == []

    empty = _equipment(owner)
    empty_sheet = service.life_sheet(empty)
    assert empty_sheet["du"] == ""
    assert empty_sheet["commissioning_date"] == ""
    assert _events(empty) == []

    service.save_form(
        int(dated.uid),
        EquipmentUpdateSchema(commissioning_date="2020-03-03", manufacturer="DATE"),
        ACTOR,
        WRITER,
    )
    corrected = service.life_sheet(int(dated.uid))
    assert corrected["du"] == "2020-03-03"
    assert corrected["commissioning_date"] == "2020-03-03"
    assert len(_events(int(dated.uid), "mise_en_service")) == 1
    service.save_form(
        int(dated.uid),
        EquipmentUpdateSchema(commissioning_date="2020-03-03", notes="même date"),
        ACTOR,
        WRITER,
    )
    assert len(_events(int(dated.uid), "mise_en_service")) == 1

    estimated_id = _equipment(owner)
    from app.core.database import connect_domain

    with connect_domain("core") as conn:
        plan = conn.execute(
            """
            INSERT INTO qualite_metrology_plan
                (equipment_id, control_type, periodicity_months, active)
            VALUES (?, 'Étalonnage', 12, 1)
            RETURNING id
            """,
            [estimated_id],
        ).fetchone()
        conn.execute(
            """
            INSERT INTO qualite_metrology
                (equipment_id, control_type, status, performed_on, metrology_plan_id)
            VALUES (?, 'Étalonnage', 'Valide', '2022-04-07', ?)
            """,
            [estimated_id, int(plan["id"])],
        )
    estimated = service.life_sheet(estimated_id)
    assert estimated["du"] == "2021-04-07"
    assert estimated["commissioning_date"] == ""
    assert _events(estimated_id, "mise_en_service") == []
    assert estimated["au"] == date.today().isoformat()
