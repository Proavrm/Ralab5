from __future__ import annotations

from app.core.domain_connection import open_domain, use_bound_connection
from app.services.demande_notification_service import notify_demande_created_from_passation


def test_notify_demande_created_writes_assignment_and_email(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            core.execute(
                """
                INSERT INTO affaires_rst (reference, date_ouverture)
                VALUES ('2026-RA-ZZMAIL', '2026-01-01')
                """
            )
            affaire_id = int(core.execute("SELECT lastval()").fetchone()[0])
            core.execute(
                """
                INSERT INTO demandes (reference, annee, labo_code, affaire_rst_id, date_reception)
                VALUES ('TEST-DEM-001', 2026, 'SP', ?, '2026-01-01')
                """,
                (affaire_id,),
            )
            demande_id = int(core.execute("SELECT lastval()").fetchone()[0])
            result = notify_demande_created_from_passation(
                core,
                demande_uid=demande_id,
                demande_reference="TEST-DEM-001",
                passation_uid=999002,
                passation_reference="TEST-P-001",
                affaire_rst_id=affaire_id,
                recipient_email="slhopital@guintoli.fr",
                recipient_display_name="Sylvain LHOPITAL",
                passation_synthese="Synthèse test",
            )
            assert result["notified"] is True
            assert result["email_mock_uid"] > 0

            assignment = core.execute(
                "SELECT module_type, assignee_user_email FROM task_assignments WHERE object_uid = ? ORDER BY id DESC LIMIT 1",
                (demande_id,),
            ).fetchone()
            assert assignment is not None
            assert assignment["module_type"] == "DEMANDE"
            assert assignment["assignee_user_email"] == "slhopital@guintoli.fr"

            email = core.execute(
                "SELECT recipient_email, subject FROM email_outbox WHERE id = ?",
                (result["email_mock_uid"],),
            ).fetchone()
            assert email is not None
            assert "TEST-DEM-001" in email["subject"]
    finally:
        core.close()
