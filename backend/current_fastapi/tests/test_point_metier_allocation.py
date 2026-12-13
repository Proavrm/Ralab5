"""Numéro permanent : continuité, doublons historiques, pas de réécriture."""
from __future__ import annotations

import json

from app.core.database import connect_db
from app.services.point_metier import (
    allocate_permanent_number,
    assign_pending_business_numbers,
    remember_business_labels,
    remember_business_number,
)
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


def _affaire(conn, reference: str) -> int:
    conn.execute(
        "INSERT INTO affaires_rst (reference, date_ouverture) VALUES (?, '2026-03-01')",
        (reference,),
    )
    return int(conn.execute("SELECT id FROM affaires_rst WHERE reference = ?", (reference,)).fetchone()[0])


def test_toute_methode_utilise_le_compteur_et_un_numero_supprime_nest_pas_repris(db_path):
    with connect_db() as conn:
        install_point_metier_schema(conn)
        affaire = _affaire(conn, "2026-RA-PTS")
        for method in ("SC", "SO", "DE", "QA"):
            assert allocate_permanent_number(conn, affaire, method) == 1

        issued = allocate_permanent_number(conn, affaire, "SC")
        assert issued == 2
        cancelled = {"points": [{"point_no": "", "allocation": "pending"}]}
        assigned = assign_pending_business_numbers(conn, affaire, "SC", cancelled)
        assert assigned["points"][0]["point_no"] == "P03"
        assigned["points"] = []
        following = assign_pending_business_numbers(
            conn, affaire, "SC", {"points": [{"point_no": "", "allocation": "pending"}]}
        )
        assert following["points"][0]["numero_permanent"] == 4
        assert allocate_permanent_number(conn, affaire, "SC") == 5

        remember_business_number(conn, affaire, "SO", 4)
        assert allocate_permanent_number(conn, affaire, "SO") == 5
        remember_business_number(conn, affaire, "SO", 2)
        assert allocate_permanent_number(conn, affaire, "SO") == 6

        imported = [{"point": "1"}, {"point": "3"}, {"point": "PK12"}]
        remember_business_labels(conn, affaire, "DE", imported)
        assert imported == [{"point": "1"}, {"point": "3"}, {"point": "PK12"}]
        assert allocate_permanent_number(conn, affaire, "DE") == 4

        columns = {
            row["column_name"]
            for row in conn.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'core' AND table_name = 'points_terrain'
                """
            ).fetchall()
        }
        if {"intervention_id", "point_code"} <= columns:
            conn.execute(
                "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-DPTS', ?, '2026-03-01')",
                (affaire,),
            )
            demande = int(conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-DPTS'").fetchone()[0])
            conn.execute(
                "INSERT INTO interventions (reference, demande_id, date_intervention) VALUES ('2026-SP-INTPTS', ?, '2026-03-02')",
                (demande,),
            )
            intervention = int(conn.execute("SELECT id FROM interventions WHERE reference = '2026-SP-INTPTS'").fetchone()[0])
            conn.execute(
                """
                INSERT INTO series_essais_terrain (reference, demande_id, intervention_id, code_essai)
                VALUES ('SER-SC-PTS', ?, ?, 'SC')
                """,
                (demande, intervention),
            )
            serie = int(conn.execute("SELECT id FROM series_essais_terrain WHERE reference = 'SER-SC-PTS'").fetchone()[0])
            conn.execute(
                """
                INSERT INTO feuilles_terrain (reference, demande_id, intervention_id, serie_id, code_feuille, resultats_json)
                VALUES ('2026-SP-SC0001', ?, ?, ?, 'SC', '{}')
                """,
                (demande, intervention, serie),
            )
            point = {"intervention_id": intervention, "serie_id": serie, "point_code": "SC17", "reference": "PT-SC17"}
            present = {key: value for key, value in point.items() if key in columns}
            conn.execute(
                f"INSERT INTO points_terrain ({', '.join(present)}) VALUES ({', '.join('?' for _ in present)})",
                list(present.values()),
            )
            install_point_metier_schema(conn)
            seeded = conn.execute(
                """
                SELECT dernier_numero FROM core.numerotation_point_metier
                WHERE affaire_id = ? AND methode = 'SC'
                """,
                (affaire,),
            ).fetchone()
            assert int(seeded["dernier_numero"]) == 17
            conn.execute("DELETE FROM points_terrain WHERE point_code = 'SC17'")
            assert allocate_permanent_number(conn, affaire, "SC") == 18


def test_le_compteur_est_commun_aux_feuilles_demandes_et_interventions(db_path):
    with connect_db() as conn:
        install_point_metier_schema(conn)
        affaire = _affaire(conn, "2026-RA-MULTI")
        other = _affaire(conn, "2026-RA-AUTRE")
        demandes = []
        interventions = []
        for index, reference in enumerate(("2026-SP-D100", "2026-SP-D101"), start=1):
            conn.execute(
                "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES (?, ?, '2026-04-01')",
                (reference, affaire),
            )
            demande = int(conn.execute("SELECT id FROM demandes WHERE reference = ?", (reference,)).fetchone()[0])
            demandes.append(demande)
            intervention_reference = f"2026-SP-I010{index}"
            conn.execute(
                "INSERT INTO interventions (reference, demande_id, date_intervention) VALUES (?, ?, '2026-04-02')",
                (intervention_reference, demande),
            )
            interventions.append(int(conn.execute(
                "SELECT id FROM interventions WHERE reference = ?",
                (intervention_reference,),
            ).fetchone()[0]))
        historical = {"points": [{"id": 1, "point_no": "1"}, {"id": 2, "point_no": "2"}]}
        conn.execute(
            """
            INSERT INTO feuilles_terrain (reference, demande_id, intervention_id, code_feuille, resultats_json)
            VALUES ('2026-SP-PLD0100', ?, ?, 'PLD', ?)
            """,
            (demandes[0], interventions[0], json.dumps(historical)),
        )
        remember_business_labels(conn, affaire, "PLD", historical["points"])
        first = assign_pending_business_numbers(
            conn, affaire, "PLD", {"points": [{"point_no": "", "allocation": "pending"}]}
        )
        second = assign_pending_business_numbers(
            conn, affaire, "PLD", {"points": [{"point_no": "", "allocation": "pending"}]}
        )
        kept = json.loads(conn.execute(
            "SELECT resultats_json FROM feuilles_terrain WHERE reference = '2026-SP-PLD0100'"
        ).fetchone()[0])
        assert [row["point_no"] for row in kept["points"]] == ["1", "2"]
        assert first["points"][0]["numero_permanent"] == 3
        assert second["points"][0]["numero_permanent"] == 4
        assert first["points"][0]["point_no"] == "P03"
        other_sheet = assign_pending_business_numbers(
            conn, other, "PLD", {"points": [{"point_no": "", "allocation": "pending"}]}
        )
        assert other_sheet["points"][0]["numero_permanent"] == 1
        other_method = assign_pending_business_numbers(
            conn, affaire, "PL", {"points": [{"point_no": "", "allocation": "pending"}]}
        )
        assert other_method["points"][0]["numero_permanent"] == 1
