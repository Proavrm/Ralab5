"""Un nouveau groupe rejoint le référentiel du plan général, sans fusionner l'historique."""
from __future__ import annotations

from app.core.database import connect_db
from app.services.implantation_points import designate_plan_general
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import create_assemblage, open_assemblage, publish_assemblage


def test_nouveau_groupe_rejoint_le_plan_general_sans_fusionner_l_historique(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-712', '2026-12-03')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-712'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0712', ?, '2026-12-03')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0712'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-712/PL1.png')
            """,
            (demande,),
        )
        document_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path = 'Plans/2026-RA-712/PL1.png'"
        ).fetchone()[0]

    first = create_assemblage(affaire, _plan(document_id, "Plan général"), "marco@nge.fr")
    historical = create_assemblage(affaire, _plan(document_id, "Ancien groupe"), "marco@nge.fr")
    assert historical["referentiel_id"] != first["referentiel_id"]

    published = publish_assemblage(first["id"], "marco@nge.fr", {"nom": "Plan général"})
    designate_plan_general(affaire, {
        "representation_id": first["id"],
        "revision_id": published["publication"]["id"],
    }, "marco@nge.fr")
    group = create_assemblage(affaire, {
        "nom": "Groupe nord",
        "layers": [],
        "groups": [],
        "calages": [],
        "calibration": None,
    }, "marco@nge.fr")

    assert group["referentiel_id"] == first["referentiel_id"]
    assert group["layers"] == []
    assert historical["referentiel_id"] != group["referentiel_id"]
    assert len(open_assemblage(first["id"])["layers"]) == 1
    assert len(open_assemblage(historical["id"])["layers"]) == 1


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
            "source_path": "Plans/2026-RA-712/PL1.png",
            "source_name": "PL1.png",
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 12, "f": 0},
            "center_x": 0,
            "center_y": 0,
        }],
        "groups": [],
        "calages": [],
        "calibration": None,
    }
