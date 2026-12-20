"""Points d'implantation : identité stable, association PMT et restitution figée."""
from __future__ import annotations

import json

import pytest

from app.core.database import connect_db
from app.services.implantation_points import (
    associate_point,
    create_point,
    delete_point,
    list_points,
    prepare_restitution,
    read_restitution,
    update_point,
)
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import ImplantationError, create_assemblage, publish_assemblage, save_assemblage


def test_un_point_survit_a_une_nouvelle_revision_et_ne_duplique_pas_le_pmt(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-701', '2026-06-01')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-701'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0701', ?, '2026-06-01')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0701'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-701/PL1.png')
            """,
            (demande,),
        )
        document_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path = 'Plans/2026-RA-701/PL1.png'"
        ).fetchone()[0]
        payload = json.dumps({
            "points_rows": [
                {"id": 1, "point": "S1", "previsionnel": True},
                {"id": 2, "point": "S2", "previsionnel": False},
            ],
        })
        conn.execute(
            """
            INSERT INTO feuilles_terrain (reference, demande_id, code_feuille, resultats_json)
            VALUES ('2026-SP-PMT0701', ?, 'PMT', ?)
            """,
            (demande, payload),
        )
        feuille_id = conn.execute(
            "SELECT id FROM feuilles_terrain WHERE reference = '2026-SP-PMT0701'"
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
        terrain_before = conn.execute("SELECT count(*) FROM points_terrain").fetchone()[0]
        legacy_before = conn.execute("SELECT count(*) FROM plan_implantation_points").fetchone()[0]

    created = create_assemblage(affaire, _plan(document_id), "marco@nge.fr")
    with pytest.raises(ImplantationError) as too_early:
        create_point(created["id"], {"x": 10, "y": 20, "identification": "A"}, "marco@nge.fr")
    assert too_early.value.status == 422

    published = publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Publication de test"})
    revision_id = published["publication"]["id"]
    point = create_point(created["id"], {
        "x": 120.5, "y": 40, "identification": "Libre", "symbole": "carre", "couleur": "#1f8a4c",
        "revision_id": revision_id,
    }, "marco@nge.fr")
    assert point["revision_id"] == revision_id
    moved = update_point(point["id"], {**point, "x": 130, "y": 44}, "marco@nge.fr")
    assert moved["x"] == 130
    assert moved["y"] == 44
    assert point["taille"] == 16
    assert point["epaisseur"] == 2
    assert point["taille_texte"] == 11
    assert point["decalage_libelle"] == 4
    assert point["position_libelle"] == "est"
    assert point["libelle_visible"] is True
    assert point["couleur_texte"] is None
    assert point["taille_rapport"] is None
    for symbol in (
        "cercle", "cercle_vide", "carre", "triangle", "losange", "croix_droite", "croix",
        "cible", "etoile", "hexagone", "sondage", "carottage", "portance", "penetrometre",
        "prelevement", "nivellement", "deflexion", "repere", "observation", "localisation",
    ):
        assert update_point(point["id"], {"symbole": symbol}, "marco@nge.fr")["symbole"] == symbol
    graphic = update_point(point["id"], {
        "couleur_contour": "#9b1c1c",
        "couleur_remplissage": "#ffcc00",
        "taille": 24,
        "rotation": 15,
        "libelle_visible": False,
        "position_libelle": "nord",
    }, "marco@nge.fr")
    assert graphic["symbole"] == "localisation"
    assert graphic["x"] == 130
    assert graphic["couleur_contour"] == "#9b1c1c"
    assert graphic["libelle_visible"] is False
    assert update_point(point["id"], {"couleur_texte": "#1f8a4c"}, "marco@nge.fr")["taille"] == 24
    with pytest.raises(ImplantationError) as bad_symbol:
        update_point(point["id"], {"symbole": "pmt"}, "marco@nge.fr")
    assert bad_symbol.value.status == 422
    with pytest.raises(ImplantationError):
        update_point(point["id"], {"taille": 64}, "marco@nge.fr")
    with pytest.raises(ImplantationError):
        update_point(point["id"], {"taille_rapport": 0}, "marco@nge.fr")
    assert list_points(created["id"])[0]["symbole"] == "localisation"

    changed = _plan(document_id)
    changed["layers"][0]["matrix"]["e"] = 80
    save_assemblage(created["id"], {**changed, "write_version": published["write_version"]}, "marco@nge.fr")
    publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Publication suivante"})
    reopened = list_points(created["id"])
    assert len(reopened) == 1
    assert reopened[0]["id"] == point["id"]
    assert reopened[0]["x"] == 130
    assert reopened[0]["y"] == 44

    linked = associate_point(point["id"], {"feuille_id": feuille_id, "objet_cle": pmt_ids[0]}, "marco@nge.fr")
    assert linked["identification"].startswith("P")
    assert linked["objet_kind"] == "pmt_ligne"
    assert linked["symbole"] == "localisation"
    assert linked["couleur_texte"] == "#1f8a4c"
    with pytest.raises(ImplantationError) as used:
        delete_point(point["id"])
    assert used.value.status == 409

    other = create_point(created["id"], {"x": 1, "y": 2, "revision_id": revision_id}, "marco@nge.fr")
    with pytest.raises(ImplantationError) as duplicate:
        associate_point(other["id"], {"feuille_id": feuille_id, "objet_cle": pmt_ids[0]}, "marco@nge.fr")
    assert duplicate.value.status == 409
    direct = create_point(created["id"], {
        "x": 5, "y": 6, "feuille_id": feuille_id, "objet_cle": pmt_ids[1], "revision_id": revision_id,
    }, "marco@nge.fr")
    assert direct["objet_kind"] == "pmt_ligne"
    assert direct["objet_cle"] == pmt_ids[1]
    assert direct["identification"].startswith("P")
    assert direct["feuille_id"] == feuille_id

    frozen = prepare_restitution(feuille_id, published["publication"]["id"], "marco@nge.fr")
    assert frozen["calages"] == []
    assert [item["identification"][:1] for item in frozen["restitution"]["points"]] == ["P", "P"]
    assert frozen["restitution"]["points"][0]["x"] == 130
    assert frozen["restitution"]["points"][0]["symbole"] == "localisation"
    assert frozen["restitution"]["points"][0]["taille"] == 24
    assert frozen["restitution"]["points"][0]["libelle_visible"] is False
    assert frozen["restitution"]["points"][0]["couleur_texte"] == "#1f8a4c"
    update_point(point["id"], {**linked, "x": 200, "y": 44, "identification": "S1"}, "marco@nge.fr")
    kept = read_restitution(feuille_id)
    assert kept["restitution"]["points"][0]["x"] == 130
    assert kept["restitution"]["points"][0]["symbole"] == "localisation"
    assert kept["revision_id"] == published["publication"]["id"]

    with connect_db() as conn:
        conn.execute(
            """
            UPDATE feuilles_terrain
            SET resultats_json = ?
            WHERE id = ?
            """,
            (json.dumps({"rapport_status": "Émis"}), feuille_id),
        )
    with pytest.raises(ImplantationError) as issued:
        prepare_restitution(feuille_id, published["publication"]["id"], "marco@nge.fr")
    assert issued.value.status == 409
    assert read_restitution(feuille_id)["restitution"]["figee"] is True
    assert read_restitution(feuille_id)["restitution"]["points"][0]["x"] == 130

    with connect_db() as conn:
        assert conn.execute("SELECT count(*) FROM points_terrain").fetchone()[0] == terrain_before
        assert conn.execute("SELECT count(*) FROM plan_implantation_points").fetchone()[0] == legacy_before
        stored_json = json.loads(conn.execute(
            "SELECT resultats_json FROM feuilles_terrain WHERE id = ?",
            (feuille_id,),
        ).fetchone()[0])
        stored_points = conn.execute(
            "SELECT count(*) FROM core.pmt WHERE feuille_id = ?",
            (feuille_id,),
        ).fetchone()[0]
    assert "points_rows" not in stored_json
    assert stored_points == 2


def _plan(document_id: int) -> dict:
    return {
        "nom": "Plan points",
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
            "source_path": "Plans/2026-RA-701/PL1.png",
            "source_name": "PL1.png",
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 12, "f": 0},
            "center_x": 0,
            "center_y": 0,
        }],
        "groups": [],
        "calages": [],
        "calibration": None,
    }
