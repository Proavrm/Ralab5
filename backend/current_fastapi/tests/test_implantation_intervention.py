"""A18 — association intervention–représentation, sans écriture dans ralab5_beta."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.core.database import connect_db
from app.services.implantation_ddl_raccord import RACCORD_STATEMENTS
from app.services.implantation_intervention import (
    associate_representation,
    dissociate_representation,
    list_intervention_representations,
)
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import ImplantationError


def _affaire(conn, reference):
    conn.execute(
        "INSERT INTO affaires_rst (reference, date_ouverture) VALUES (?, '2026-12-01')",
        (reference,),
    )
    return conn.execute("SELECT id FROM affaires_rst WHERE reference = ?", (reference,)).fetchone()[0]


def _intervention(conn, affaire_id, reference):
    conn.execute(
        """
        INSERT INTO demandes (reference, affaire_rst_id, date_reception, annee, labo_code)
        VALUES (?, ?, '2026-12-01', 2026, 'SP')
        """,
        (f"D-{reference}", affaire_id),
    )
    demande = conn.execute("SELECT id FROM demandes WHERE reference = ?", (f"D-{reference}",)).fetchone()[0]
    conn.execute(
        """
        INSERT INTO interventions (reference, demande_id, type_intervention, sujet, statut, date_intervention)
        VALUES (?, ?, 'Contrôle', 'Macrotexture', 'Planifiée', '2026-12-01')
        """,
        (reference, demande),
    )
    return conn.execute("SELECT id FROM interventions WHERE reference = ?", (reference,)).fetchone()[0]


def _representation(conn, affaire_id, nom):
    referentiel = conn.execute(
        """
        INSERT INTO implantation.referentiel (affaire_rst_id, libelle, nature, created_by)
        VALUES (?, 'Local', 'graphique', 'test')
        RETURNING id
        """,
        (affaire_id,),
    ).fetchone()[0]
    representation = conn.execute(
        """
        INSERT INTO implantation.representation (
            referentiel_id, affaire_rst_id, nom, created_by, updated_by
        ) VALUES (?, ?, ?, 'test', 'test')
        RETURNING id
        """,
        (referentiel, affaire_id, nom),
    ).fetchone()[0]
    conn.execute(
        """
        INSERT INTO implantation.revision (representation_id, numero, etat)
        VALUES (?, 1, 'publiee')
        """,
        (representation,),
    )
    return representation


def test_consultation_n_ecrit_rien_sans_la_relation(db_path):
    del db_path
    with connect_db() as conn:
        install_implantation_schema(conn)
        affaire = _affaire(conn, "2026-RA-A18A")
        intervention = _intervention(conn, affaire, "2026-SP-INTA18A")
        listed = list_intervention_representations(intervention)
        assert listed["ready"] is False
        assert listed["representations"] == []
        assert conn.execute("SELECT count(*) FROM nivellements").fetchone()[0] == 0


def test_associations_plusieurs_representations_et_interventions(db_path):
    del db_path
    with connect_db() as conn:
        install_implantation_schema(conn)
        for statement in RACCORD_STATEMENTS:
            conn.execute(statement)
        affaire = _affaire(conn, "2026-RA-A18B")
        other = _affaire(conn, "2026-RA-A18C")
        first = _intervention(conn, affaire, "2026-SP-INTA18B")
        second = _intervention(conn, affaire, "2026-SP-INTA18C")
        foreign = _intervention(conn, other, "2026-SP-INTA18D")
        left = _representation(conn, affaire, "Plan gauche")
        right = _representation(conn, affaire, "Plan droit")
        outside = _representation(conn, other, "Plan autre")

        assert list_intervention_representations(first)["representations"] == []
        assert conn.execute("SELECT count(*) FROM nivellements").fetchone()[0] == 0

        associate_representation(first, left, "labo@nge.fr")
        associate_representation(first, right, "labo@nge.fr")
        associate_representation(second, left, "labo@nge.fr")
        assert conn.execute("SELECT count(*) FROM nivellements").fetchone()[0] == 2
        assert conn.execute(
            "SELECT count(*) FROM nivellements WHERE intervention_id = ?",
            (first,),
        ).fetchone()[0] == 1

        listed = list_intervention_representations(first)
        assert {item["representation_id"] for item in listed["representations"]} == {left, right}
        assert all(item["liee"] and item["revision_numero"] == 1 for item in listed["representations"])

        with pytest.raises(ImplantationError) as rejected:
            associate_representation(foreign, left, "labo@nge.fr")
        assert rejected.value.status == 422
        with pytest.raises(Exception):
            conn.execute(
                """
                INSERT INTO implantation.intervention_representation (
                    intervention_id, representation_id, created_by
                ) VALUES (?, ?, 'test')
                """,
                (foreign, left),
            )

        dissociate_representation(first, left)
        remaining = list_intervention_representations(second)["representations"]
        assert [item["representation_id"] for item in remaining] == [left]
        still = conn.execute(
            """
            SELECT count(*) FROM implantation.intervention_representation
            WHERE intervention_id = ? AND representation_id = ?
            """,
            (second, left),
        ).fetchone()[0]
        assert still == 1
        assert conn.execute("SELECT id FROM implantation.representation WHERE id = ?", (left,)).fetchone() is not None
        assert outside


def test_la_protection_voit_une_feuille_et_une_revision(db_path):
    del db_path
    with connect_db() as conn:
        install_implantation_schema(conn)
        for statement in RACCORD_STATEMENTS:
            conn.execute(statement)
        affaire = _affaire(conn, "2026-RA-A18E")
        intervention = _intervention(conn, affaire, "2026-SP-INTA18E")
        representation = _representation(conn, affaire, "Plan protégé")
        demande = conn.execute(
            "SELECT demande_id FROM interventions WHERE id = ?",
            (intervention,),
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO feuilles_terrain (
                reference, code_feuille, demande_id, intervention_id, resultats_json
            ) VALUES (
                '2026-SP-PMT0099', 'PMT', ?, ?, ?
            )
            """,
            (demande, intervention, '{"preparation":{"surfaces":[{"id":"s1","representation_id":%d}]}}' % representation),
        )
        listed = list_intervention_representations(intervention)
        assert listed["representations"][0]["liee"] is False
        assert listed["representations"][0]["feuilles"][0]["reference"] == "2026-SP-PMT0099"
        assert listed["representations"][0]["protegee"] is True

        official = _representation(conn, affaire, "Plan officiel")
        associate_representation(intervention, official, "labo@nge.fr")
        conn.execute("CREATE TABLE IF NOT EXISTS core.essai_revisions (payload jsonb)")
        conn.execute(
            "INSERT INTO core.essai_revisions (payload) VALUES (?::jsonb)",
            ('{"representation_id": %d}' % official,),
        )
        protected = list_intervention_representations(intervention)["representations"]
        official_row = next(item for item in protected if item["representation_id"] == official)
        assert official_row["protegee"] is True
        assert official_row["liee"] is True


def test_les_parcours_historiques_et_le_perimetre_laboratoire_restent():
    root = Path(__file__).resolve().parents[3]
    panel = (root / "frontend/react/src/components/plans/InterventionPlansPanel.jsx").read_text(encoding="utf-8")
    wiring = (root / "backend/current_fastapi/api_main.py").read_text(encoding="utf-8")
    assert "/plans-implantation/" in panel
    assert "Canevas" in panel
    assert "implantation_raccord_router" in wiring
    assert 'dependencies=_LABO' in wiring
