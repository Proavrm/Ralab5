"""Numéro permanent : continuité, doublons historiques, pas de réécriture."""
from __future__ import annotations

import json

from app.core.database import connect_db
from app.services.point_metier import allocate_permanent_number, assign_pending_business_numbers
from app.services.point_metier_ddl import install_point_metier_schema


def test_le_compteur_continue_sans_renumeroter_ni_reutiliser(db_path):
    with connect_db() as conn:
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-PLD', '2026-02-01')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-PLD'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0900', ?, '2026-02-01')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0900'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO interventions (reference, demande_id, date_intervention)
            VALUES ('2026-SP-INT0900', ?, '2026-02-12')
            """,
            (demande,),
        )
        intervention = conn.execute(
            "SELECT id FROM interventions WHERE reference = '2026-SP-INT0900'"
        ).fetchone()[0]
        first = {
            "points": [
                {"id": 1, "point_no": "P01"},
                {"id": 3, "point_no": "P03"},
                {"id": 9, "point_no": "P09"},
            ]
        }
        duplicate = {"points": [{"id": 3, "point_no": "P03"}, {"id": 4, "point_no": "P03"}]}
        conn.execute(
            """
            INSERT INTO feuilles_terrain (reference, demande_id, intervention_id, code_feuille, resultats_json)
            VALUES ('2026-SP-PLD0001', ?, ?, 'PLD', ?)
            """,
            (demande, intervention, json.dumps(first)),
        )
        conn.execute(
            """
            INSERT INTO feuilles_terrain (reference, demande_id, intervention_id, code_feuille, resultats_json)
            VALUES ('2026-SP-PLD0002', ?, ?, 'PLD', ?)
            """,
            (demande, intervention, json.dumps(duplicate)),
        )
        install_point_metier_schema(conn)
        current = conn.execute(
            """
            SELECT dernier_numero FROM core.numerotation_point_metier
            WHERE affaire_id = ? AND methode = 'PLD'
            """,
            (affaire,),
        ).fetchone()
        assert int(current["dernier_numero"]) == 9
        kept = json.loads(conn.execute(
            "SELECT resultats_json FROM feuilles_terrain WHERE reference = '2026-SP-PLD0002'"
        ).fetchone()[0])
        assert [row["point_no"] for row in kept["points"]] == ["P03", "P03"]

        pending = {"points": [{"id": 10, "point_no": "", "allocation": "pending"}, {"id": 1, "point_no": "P01"}]}
        assigned = assign_pending_business_numbers(conn, affaire, "PLD", pending)
        assert assigned["points"][0]["point_no"] == "P10"
        assert assigned["points"][0]["numero_permanent"] == 10
        assert "allocation" not in assigned["points"][0]
        assert assigned["points"][1]["point_no"] == "P01"
        assert allocate_permanent_number(conn, affaire, "PLD") == 11
        assert allocate_permanent_number(conn, affaire, "PL") == 1
