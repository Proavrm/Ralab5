"""Révision d'implantation, plan général et restitution compatible."""
from __future__ import annotations

import json

import pytest

from app.core.database import connect_db
from app.services.implantation_points import (
    attach_revision,
    create_point,
    designate_plan_general,
    list_affaire_points,
    list_points,
    prepare_restitution,
    read_plan_general,
    read_restitution,
    update_point,
)
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import ImplantationError, create_assemblage, publish_assemblage


def test_revision_plan_general_et_restitution_compatible(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-710', '2026-06-01')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-710'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0710', ?, '2026-06-01')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0710'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-710/PL1.png')
            """,
            (demande,),
        )
        document_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path = 'Plans/2026-RA-710/PL1.png'"
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO campagnes (reference, demande_id, label, type_campagne, code)
            VALUES ('2026-SP-C0710', ?, 'Campagne', 'DIAG', 'DIAG')
            """,
            (demande,),
        )
        campagne = conn.execute("SELECT id FROM campagnes WHERE reference = '2026-SP-C0710'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO interventions (
                reference, demande_id, campagne_id, type_intervention, nature_reelle,
                sujet, statut, date_intervention
            ) VALUES ('2026-RA-I0710', ?, ?, 'Sondage', 'Intervention', 'PMT', 'Planifiée', '2026-06-02')
            """,
            (demande, campagne),
        )
        intervention = conn.execute(
            "SELECT id FROM interventions WHERE reference = '2026-RA-I0710'"
        ).fetchone()[0]
        payload = json.dumps({
            "points_rows": [
                {"id": 1, "point": "P1", "previsionnel": True},
                {"id": 2, "point": "P6", "previsionnel": False},
            ],
        })
        conn.execute(
            """
            INSERT INTO feuilles_terrain (
                reference, demande_id, code_feuille, resultats_json, intervention_id, campagne_id
            ) VALUES ('2026-SP-PMT0710', ?, 'PMT', ?, ?, ?)
            """,
            (demande, payload, intervention, campagne),
        )
        feuille_id = conn.execute(
            "SELECT id FROM feuilles_terrain WHERE reference = '2026-SP-PMT0710'"
        ).fetchone()[0]
        from app.services.pmt_relational import load_pmt_operational_payload

        load_pmt_operational_payload(conn, feuille_id, payload, "PMT")
        pmt_ids = [
            str(row[0])
            for row in conn.execute(
                "SELECT id FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
                (feuille_id,),
            ).fetchall()
        ]

    created = create_assemblage(affaire, _plan(document_id, "Plan principal"), "marco@nge.fr")
    document = created
    for index in range(5):
        document = publish_assemblage(created["id"], "marco@nge.fr", {"nom": f"Publication {index + 2}"})
    revision_4 = next(item for item in document["publications"] if item["numero"] == 4)
    revision_6 = next(item for item in document["publications"] if item["numero"] == 6)

    placed = create_point(created["id"], {
        "x": 42.5, "y": 17.25, "identification": "Sur six", "etat": "realise",
        "revision_id": revision_6["id"], "feuille_id": feuille_id, "objet_cle": pmt_ids[1],
    }, "marco@nge.fr")
    assert placed["revision_numero"] == 6
    assert placed["x"] == 42.5
    assert placed["feuille_id"] == feuille_id
    assert [item["id"] for item in list_points(created["id"], revision_4["id"])] == []
    visible = list_points(created["id"], revision_6["id"])
    assert [item["id"] for item in visible] == [placed["id"]]
    assert visible[0]["y"] == 17.25

    kept = update_point(placed["id"], {"revision_id": revision_4["id"], "x": 42.5}, "marco@nge.fr")
    assert kept["revision_id"] == revision_6["id"]
    assert kept["x"] == 42.5
    assert kept["feuille_id"] == feuille_id

    with connect_db() as conn:
        conn.execute(
            """
            INSERT INTO implantation.point (
                referentiel_id, affaire_rst_id, client_key, identification, x, y,
                objet_kind, feuille_id, objet_cle, created_by, updated_by
            ) VALUES (?, ?, 'point-hist', 'P1', 10, 20, 'pmt_ligne', ?, ?, 'marco@nge.fr', 'marco@nge.fr')
            """,
            (created["referentiel_id"], affaire, feuille_id, pmt_ids[0]),
        )
        historical_id = conn.execute(
            "SELECT id FROM implantation.point WHERE client_key = 'point-hist'"
        ).fetchone()[0]

    unattached = list_affaire_points(affaire, {"sans_revision": True})
    assert [item["id"] for item in unattached] == [historical_id]
    assert unattached[0]["objet_cle"] == pmt_ids[0]
    assert list_points(created["id"], revision_6["id"])[0]["id"] == placed["id"]

    other = create_assemblage(affaire, _plan(document_id, "Plan autre"), "marco@nge.fr")
    other_published = publish_assemblage(other["id"], "marco@nge.fr", {"nom": "Publication autre"})
    outside = create_point(other["id"], {
        "x": 1, "y": 2, "identification": "Hors plan", "revision_id": other_published["publication"]["id"],
    }, "marco@nge.fr")
    plan = designate_plan_general(affaire, {
        "representation_id": created["id"], "revision_id": revision_6["id"],
    }, "marco@nge.fr")
    publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Publication ultérieure"})
    persisted = read_plan_general(affaire)
    assert persisted["revision_id"] == plan["revision_id"] == revision_6["id"]
    assert persisted["representation_id"] == created["id"]
    catalogue = list_affaire_points(affaire)
    by_id = {item["id"]: item for item in catalogue}
    assert by_id[placed["id"]]["referentiel_id"] == persisted["referentiel_id"]
    assert by_id[outside["id"]]["referentiel_id"] != persisted["referentiel_id"]
    assert by_id[historical_id]["revision_id"] is None
    assert [item["id"] for item in list_affaire_points(affaire, {"etat": "realise"})] == [placed["id"]]
    assert historical_id in {item["id"] for item in list_affaire_points(affaire, {"feuille_id": feuille_id, "methodologie": "PMT"})}
    assert placed["id"] in {item["id"] for item in list_affaire_points(affaire, {"campagne_id": campagne, "intervention_id": intervention})}
    assert outside["id"] in {item["id"] for item in list_affaire_points(affaire, {"sans_association": True})}
    assert historical_id not in {item["id"] for item in list_affaire_points(affaire, {"sans_association": True})}

    partial = prepare_restitution(feuille_id, revision_6["id"], "marco@nge.fr")
    assert [item["identification"] for item in partial["restitution"]["points"]] == ["P06"]
    assert partial["restitution"]["points"][0]["x"] == 42.5
    assert partial["exclus"][0]["identification"] in {"P01", "PMT-I0710-P01"}
    assert partial["exclus"][0]["motif"] == "sans_revision"
    with pytest.raises(ImplantationError) as blocked:
        prepare_restitution(feuille_id, revision_4["id"], "marco@nge.fr")
    assert blocked.value.status == 422
    assert "sans révision" in blocked.value.detail
    assert read_restitution(feuille_id)["restitution"]["points"][0]["identification"] == "P06"

    attached = attach_revision(historical_id, revision_4["id"], "marco@nge.fr")
    assert attached["revision_id"] == revision_4["id"]
    assert attached["x"] == 10
    assert attached["y"] == 20
    assert attached["feuille_id"] == feuille_id
    assert attached["objet_cle"] == pmt_ids[0]
    assert attached["objet_kind"] == "pmt_ligne"
    with pytest.raises(ImplantationError) as already:
        attach_revision(historical_id, revision_6["id"], "marco@nge.fr")
    assert already.value.status == 409
    assert list_affaire_points(affaire, {"sans_revision": True}) == []

    moved = prepare_restitution(feuille_id, revision_4["id"], "marco@nge.fr")
    assert [item["identification"] for item in moved["restitution"]["points"]] == ["P01"]
    assert moved["restitution"]["points"][0]["x"] == 10
    assert moved["exclus"][0]["motif"] == "autre_revision"
    update_point(historical_id, {"x": 99}, "marco@nge.fr")
    with connect_db() as conn:
        conn.execute(
            """
            UPDATE feuilles_terrain
            SET resultats_json = ?
            WHERE id = ?
            """,
            (json.dumps({"rapport_status": "Émis"}), feuille_id),
        )
    with pytest.raises(ImplantationError) as frozen:
        prepare_restitution(feuille_id, revision_4["id"], "marco@nge.fr")
    assert frozen.value.status == 409
    assert read_restitution(feuille_id)["restitution"]["figee"] is True
    assert read_restitution(feuille_id)["restitution"]["points"][0]["x"] == 10


def _plan(document_id: int, name: str) -> dict:
    return {
        "nom": name,
        "layers": [{
            "client_key": "l1",
            "nom": "PL1",
            "role": "technique",
            "kind": "image",
            "ordre": 1,
            "visible": True,
            "opacity": 1,
            "locked": False,
            "document_id": document_id,
            "source_path": "Plans/2026-RA-710/PL1.png",
            "source_name": "PL1.png",
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 12, "f": 0},
            "center_x": 0,
            "center_y": 0,
        }],
        "groups": [],
        "calages": [],
        "calibration": None,
    }
