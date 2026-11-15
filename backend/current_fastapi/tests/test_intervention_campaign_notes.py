"""Notes techniques: scope demande vs campagne."""
from __future__ import annotations

from app.core.domain_connection import open_domain, use_bound_connection
from app.services.intervention_campaign_service import (
    list_campaigns_for_demande,
    list_demande_scope_notes_techniques,
)


def test_demande_scope_note_not_duplicated_in_campaigns(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            core.execute(
                """
                INSERT INTO affaires_rst (reference, date_ouverture)
                VALUES ('2026-RA-ZZNT', '2026-01-01')
                """
            )
            affaire_id = int(core.execute("SELECT lastval()").fetchone()[0])
            core.execute(
                """
                INSERT INTO demandes (reference, annee, labo_code, affaire_rst_id, date_reception)
                VALUES ('2026-SP-ZZNTD', 2026, 'SP', ?, '2026-01-01')
                """,
                (affaire_id,),
            )
            demande_id = int(core.execute("SELECT lastval()").fetchone()[0])
            core.execute(
                """
                INSERT INTO campagnes (reference, demande_id, label, type_campagne, code)
                VALUES ('2026-SP-ZZNTC', ?, 'Diagnostic', 'DIAG', 'DIAG')
                """,
                (demande_id,),
            )
            campagne_id = int(core.execute("SELECT lastval()").fetchone()[0])
            core.execute(
                """
                INSERT INTO interventions (
                    reference, demande_id, campagne_id, type_intervention, nature_reelle,
                    sujet, statut, date_intervention
                ) VALUES
                    ('2026-RA-ZZNT1', ?, NULL, 'Note technique', 'Note technique', 'NT demande', 'Planifiée', '2026-06-15'),
                    ('2026-SP-ZZINT1', ?, ?, 'Visite chantier', 'Intervention', 'Visite', 'Planifiée', '2026-06-16')
                """,
                (demande_id, demande_id, campagne_id),
            )

            notes = list_demande_scope_notes_techniques(demande_id)
            campaigns = list_campaigns_for_demande(demande_id)

            assert len(notes) == 1
            assert notes[0]["reference"] == "2026-RA-ZZNT1"
            assert notes[0]["is_demande_scope"] is True

            assert len(campaigns) == 1
            campaign_intervention_refs = [item["reference"] for item in campaigns[0]["interventions"]]
            assert campaign_intervention_refs == ["2026-SP-ZZINT1"]
    finally:
        core.close()
