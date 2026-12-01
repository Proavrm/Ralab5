"""A16 — ouvrir une intervention ne crée pas de nivellement."""
from __future__ import annotations

from pathlib import Path

from app.core.database import connect_db
from api.nivellements import ensure_nivellement_for_intervention, list_nivellements


def test_consultation_ne_cree_pas_de_nivellement_et_ensure_reste_idempotent(db_path):
    del db_path
    with connect_db() as conn:
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-A16', '2026-12-01')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-A16'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demandes (reference, affaire_rst_id, date_reception, annee, labo_code)
            VALUES ('2026-SP-DA16', ?, '2026-12-01', 2026, 'SP')
            """,
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-DA16'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO interventions (
                reference, demande_id, type_intervention, sujet, statut, date_intervention
            ) VALUES ('2026-SP-INTA16', ?, 'Contrôle', 'Macrotexture', 'Planifiée', '2026-12-01')
            """,
            (demande,),
        )
        intervention = conn.execute(
            "SELECT id FROM interventions WHERE reference = '2026-SP-INTA16'"
        ).fetchone()[0]

        listed = list_nivellements(intervention_id=int(intervention))
        assert listed == []
        assert conn.execute("SELECT count(*) FROM nivellements").fetchone()[0] == 0

        first = ensure_nivellement_for_intervention(conn, int(intervention))
        second = ensure_nivellement_for_intervention(conn, int(intervention))
        assert first == second
        assert conn.execute("SELECT count(*) FROM nivellements").fetchone()[0] == 1


def test_le_panneau_ne_declenche_plus_ensure_et_le_plan_le_conserve():
    root = Path(__file__).resolve().parents[3]
    panel = (root / "frontend/react/src/components/nivellement/InterventionNivellementPanel.jsx").read_text(encoding="utf-8")
    plans = (root / "backend/current_fastapi/api/plans_implantation.py").read_text(encoding="utf-8")
    assert "ensureForIntervention" not in panel
    assert "Création automatique du nivellement" not in panel
    assert plans.count("ensure_nivellement_for_intervention(") == 2
