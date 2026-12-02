"""Nom des révisions publiées. La géométrie et les associations restent en place."""
from __future__ import annotations

import pytest

from app.core.database import connect_db
from app.services.implantation_points import create_point, list_points
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import (
    ImplantationError,
    create_assemblage,
    describe_publication,
    open_assemblage,
    publish_assemblage,
)


def test_le_nom_de_publication_est_obligatoire_et_reste_descriptif(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-711', '2026-12-01')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-711'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0711', ?, '2026-12-01')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0711'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-711/PL1.png')
            """,
            (demande,),
        )
        document_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path = 'Plans/2026-RA-711/PL1.png'"
        ).fetchone()[0]

    created = create_assemblage(affaire, _plan(document_id), "marco@nge.fr")
    with pytest.raises(ImplantationError) as missing:
        publish_assemblage(created["id"], "marco@nge.fr", {"nom": "  "})
    assert missing.value.status == 422

    published = publish_assemblage(created["id"], "marco@nge.fr", {
        "nom": "Implantation PMT — Giratoire Nord",
        "description": "Accès nord",
    })
    publication = published["publication"]
    assert publication["numero"] == 2
    assert publication["nom"] == "Implantation PMT — Giratoire Nord"
    assert publication["description"] == "Accès nord"
    point = create_point(created["id"], {
        "x": 10, "y": 20, "identification": "P1", "revision_id": publication["id"],
    }, "marco@nge.fr")
    with connect_db() as conn:
        geometry = conn.execute(
            """
            SELECT calque.e FROM implantation.calque AS calque
            WHERE calque.revision_id = ?
            """,
            (publication["id"],),
        ).fetchone()[0]
        revisions_before = conn.execute(
            "SELECT count(*) FROM implantation.revision WHERE representation_id = ?",
            (created["id"],),
        ).fetchone()[0]
        restitutions = conn.execute("SELECT count(*) FROM implantation.restitution").fetchone()[0]
    assert float(geometry) == 12.0
    assert restitutions == 0

    renamed = describe_publication(publication["id"], {
        "nom": "Giratoire Nord",
        "description": "Observation de chantier",
    })
    assert renamed["id"] == publication["id"]
    assert renamed["numero"] == 2
    assert renamed["nom"] == "Giratoire Nord"
    assert renamed["description"] == "Observation de chantier"
    assert renamed["saved_at"] == publication["saved_at"]
    opened = open_assemblage(created["id"])
    assert [item["id"] for item in opened["publications"]] == [publication["id"]]
    assert opened["layers"][0]["matrix"]["e"] == 12
    reloaded = list_points(created["id"])[0]
    assert reloaded["id"] == point["id"]
    assert reloaded["x"] == 10
    assert reloaded["y"] == 20
    assert reloaded["revision_id"] == publication["id"]
    assert reloaded["revision_nom"] == "Giratoire Nord"
    with connect_db() as conn:
        revisions_after = conn.execute(
            "SELECT count(*) FROM implantation.revision WHERE representation_id = ?",
            (created["id"],),
        ).fetchone()[0]
    assert revisions_after == revisions_before

    cleared = describe_publication(publication["id"], {"nom": "", "description": ""})
    assert cleared["nom"] == ""
    assert cleared["description"] == ""
    unnamed = open_assemblage(created["id"])["publications"][0]
    assert unnamed["nom"] == ""
    assert unnamed["id"] == publication["id"]

    following = publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Seconde publication"})
    assert [item["nom"] for item in following["publications"]] == ["", "Seconde publication"]
    assert following["publication"]["numero"] == 3
    with pytest.raises(ImplantationError) as draft:
        describe_publication(created["revision_id"], {"nom": "Brouillon nommé"})
    assert draft.value.status == 409
    with pytest.raises(ImplantationError) as too_long:
        publish_assemblage(created["id"], "marco@nge.fr", {"nom": "N" * 161})
    assert too_long.value.status == 422


def _plan(document_id: int) -> dict:
    return {
        "nom": "Plan graphique",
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
            "source_path": "Plans/2026-RA-711/PL1.png",
            "source_name": "PL1.png",
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 12, "f": 0},
            "center_x": 0,
            "center_y": 0,
        }],
        "groups": [],
        "calages": [],
        "calibration": None,
    }
