"""Persistance des brouillons d'implantation sur une base temporaire."""
from __future__ import annotations

import pytest

from app.core.api_security import storage_auth_required
from app.core.database import connect_db
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import ImplantationError, _calages, create_assemblage, list_affaire_disponibilite, list_assemblages, open_assemblage, publish_assemblage, rename_assemblage, save_assemblage, save_assemblage_as


def test_repere_en_double_est_refuse_sans_assouplir_la_validation():
    with pytest.raises(ImplantationError) as exc:
        _calages([{
            "client_key": "calage-1",
            "methode": "similitude",
            "mobile_kind": "layer",
            "etat": "calculee",
            "marks": [
                {"client_key": "repere-3", "source_x": 0, "source_y": 0, "target_x": 10, "target_y": 0, "role": "calcul"},
                {"client_key": "repere-3", "source_x": 20, "source_y": 0, "target_x": 40, "target_y": 0, "role": "controle"},
            ],
        }])
    assert exc.value.status == 422
    assert exc.value.detail == "Repère en double."


def test_disponibilite_separe_plan_brouillon_et_document_source(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        for reference in ('2026-RA-501', '2026-RA-502', '2026-RA-503'):
            conn.execute(
                "INSERT INTO affaires_rst (reference, date_ouverture) VALUES (?, '2026-06-01')",
                (reference,),
            )
        plan_affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-501'").fetchone()[0]
        draft_affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-502'").fetchone()[0]
        document_affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-503'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0501', ?, '2026-06-01')",
            (plan_affaire,),
        )
        plan_demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0501'").fetchone()[0]
        conn.execute(
            "INSERT INTO plans_implantation (reference, demande_id) VALUES ('2026-SP-PI0501', ?)",
            (plan_demande,),
        )
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0503', ?, '2026-06-01')",
            (document_affaire,),
        )
        document_demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0503'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-503/PL1.png')
            """,
            (document_demande,),
        )
    create_assemblage(draft_affaire, {"nom": "Brouillon disponibilité"}, "marco@nge.fr")
    create_assemblage(plan_affaire, {"nom": "Brouillon avec plan"}, "marco@nge.fr")

    rows = {row["affaire_id"]: row for row in list_affaire_disponibilite()}
    assert rows[plan_affaire]["plan"] is True
    assert rows[plan_affaire]["brouillon"] is True
    assert rows[draft_affaire] == {"affaire_id": draft_affaire, "plan": False, "brouillon": True}
    assert document_affaire not in rows


def test_publication_fige_un_calque_sans_calage_ni_calibration(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-601', '2026-06-01')"
        )
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-601'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0601', ?, '2026-06-01')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0601'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-601/PL1.png')
            """,
            (demande,),
        )
        document_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path = 'Plans/2026-RA-601/PL1.png'"
        ).fetchone()[0]
    created = create_assemblage(affaire, _plan_graphique(document_id), "marco@nge.fr")
    assert created["etat"] == "brouillon"
    assert created["publications"] == []
    assert created["calibration"] is None
    published = publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Publication de test"})
    assert published["etat"] == "brouillon"
    assert published["publication"]["numero"] == 2
    assert [item["numero"] for item in published["publications"]] == [2]
    changed = _plan_graphique(created["layers"][0]["document_id"])
    changed["layers"][0]["matrix"]["e"] = 40
    save_assemblage(created["id"], {**changed, "write_version": published["write_version"]}, "marco@nge.fr")
    again = publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Publication suivante"})
    assert [item["numero"] for item in again["publications"]] == [2, 3]
    with connect_db() as conn:
        rows = conn.execute(
            """
            SELECT revision.numero, calque.e
            FROM implantation.revision
            JOIN implantation.calque ON calque.revision_id = revision.id
            WHERE revision.representation_id = ? AND revision.etat = 'publiee'
            ORDER BY revision.numero
            """,
            (created["id"],),
        ).fetchall()
    assert [float(row["e"]) for row in rows] == [12.0, 40.0]
    empty = create_assemblage(affaire, {"nom": "Plan vide", "layers": []}, "marco@nge.fr")
    with pytest.raises(ImplantationError) as refused:
        publish_assemblage(empty["id"], "marco@nge.fr")
    assert refused.value.status == 422
    assert open_assemblage(created["id"])["layers"][0]["matrix"]["e"] == 40


def _plan_graphique(document_id: int) -> dict:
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
            "source_path": "Plans/2026-RA-601/PL1.png",
            "source_name": "PL1.png",
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 12, "f": 0},
            "center_x": 0,
            "center_y": 0,
        }],
        "groups": [],
        "calages": [],
        "calibration": None,
    }


def test_proxy_exige_une_authentification_du_stockage(monkeypatch):
    monkeypatch.setenv("RALAB_AUTH_MODE", "proxy")
    monkeypatch.delenv("RALAB_PROTECT_STORAGE", raising=False)
    assert storage_auth_required() is True


def test_assemblages_viennois_sans_identifiant_fige(db_path):
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-023', '2026-06-01')"
        )
        conn.execute(
            "INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-099', '2026-06-01')"
        )
        vienne = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-023'").fetchone()[0]
        autre = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-099'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0052', ?, '2026-06-01')",
            (vienne,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0052'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-023/PL1.png')
            """,
            (demande,),
        )
        document_id = conn.execute("SELECT id FROM demande_documents").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0099', ?, '2026-06-01')",
            (autre,),
        )
        autre_demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0099'").fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-099/secret.png')
            """,
            (autre_demande,),
        )
        secret_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path LIKE '%secret%'"
        ).fetchone()[0]
        conn.execute(
            """
            INSERT INTO demande_documents (demande_id, document_type, stored_path)
            VALUES (?, 'Plan', 'Plans/2026-RA-023/absent.png')
            """,
            (demande,),
        )
        missing_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path LIKE '%absent%'"
        ).fetchone()[0]

    assert vienne != 97
    created = create_assemblage(vienne, _document(document_id, missing_id), "marco@nge.fr")
    assert created["nom"] == "Assemblage Vienne"
    assert created["write_version"] == 2
    assert len(created["layers"]) == 4
    assert len(created["calages"]) == 4
    assert created["layers"][0]["document_id"] == document_id
    assert created["layers"][1]["document_id"] == document_id
    assert created["layers"][3]["document_id"] == missing_id
    assert created["layers"][0]["crop"]["width"] == 100
    assert created["groups"][0]["nom"] == "EXE"
    assert created["calibration"]["factor"] == 0.25
    assert created["layers"][3]["source_unavailable"] is True

    reopened = open_assemblage(created["id"])
    assert reopened["layers"][0]["matrix"]["e"] == 12
    assert [item["client_key"] for item in reopened["calages"]] == ["c1", "c2", "c3", "c4"]
    assert reopened["calages"][0]["marks"][0]["residual"]["distance"] == 0

    saved = save_assemblage(created["id"], {**_document(document_id, missing_id), "write_version": created["write_version"], "origine": "auto"}, "marco@nge.fr")
    traces = connect_db().execute(
        "SELECT action FROM implantation.trace WHERE representation_id = ?",
        (created["id"],),
    ).fetchall()
    assert [row["action"] for row in traces] == ["creation"]
    assert saved["write_version"] == created["write_version"] + 1

    copied = save_assemblage_as(created["id"], {"nom": "Copie Vienne"}, "marco@nge.fr")
    assert copied["id"] != created["id"]
    assert copied["referentiel_id"] == created["referentiel_id"]
    renamed = rename_assemblage(copied["id"], {"nom": "Copie renommée", "write_version": copied["write_version"]}, "marco@nge.fr")
    assert renamed["nom"] == "Copie renommée"

    changed = _document(document_id, missing_id)
    changed["calibration"] = {**changed["calibration"], "factor": 0.5, "real_distance": 50}
    save_assemblage(created["id"], {**changed, "write_version": saved["write_version"]}, "marco@nge.fr")
    frozen = open_assemblage(copied["id"])
    assert frozen["calibration"]["factor"] == 0.25

    with pytest.raises(ImplantationError) as conflict:
        save_assemblage(created["id"], {**_document(document_id, missing_id), "write_version": 1}, "marco@nge.fr")
    assert conflict.value.status == 409
    assert open_assemblage(created["id"])["calibration"]["factor"] == 0.5

    foreign_document = _document(secret_id, secret_id)
    foreign_document["nom"] = "Assemblage interdit"
    with pytest.raises(ImplantationError) as foreign:
        create_assemblage(vienne, foreign_document, "marco@nge.fr")
    assert foreign.value.status == 422
    assert len(list_assemblages(vienne)) == 2

    broken = _document(document_id, missing_id)
    broken["layers"][0]["matrix"] = {"a": 0, "b": 0, "c": 0, "d": 0, "e": 0, "f": 0}
    with pytest.raises(ImplantationError) as unstable:
        save_assemblage(created["id"], {**broken, "write_version": open_assemblage(created["id"])["write_version"]}, "marco@nge.fr")
    assert unstable.value.status == 422
    assert open_assemblage(created["id"])["layers"][0]["matrix"]["a"] == 1

    with pytest.raises(ImplantationError) as missing:
        list_assemblages(999999)
    assert missing.value.status == 404


def _document(document_id: int, missing_id: int) -> dict:
    def layer(key, name, document=None, path="", crop=None, tx=0.0):
        return {
            "client_key": key,
            "nom": name,
            "role": "reperage" if "fond" in name else "technique",
            "kind": "image",
            "ordre": int(key[-1]),
            "visible": True,
            "opacity": 0.8,
            "locked": key == "l4",
            "groupe_client_key": "g1" if key == "l4" else None,
            "document_id": document,
            "source_path": path,
            "source_name": name,
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": tx, "f": 0},
            "center_x": 10,
            "center_y": 20,
            "crop": crop,
        }

    return {
        "nom": "Assemblage Vienne",
        "layers": [
            layer("l1", "PL1", document_id, "Plans/2026-RA-023/PL1.png", {"x": 1, "y": 2, "width": 100, "height": 80}, 12),
            layer("l2", "PL2", None, "Plans/2026-RA-023/PL1.png"),
            layer("l3", "PL3", None, "Plans/2026-RA-023/PL1.png"),
            layer("l4", "fond", missing_id, "Plans/2026-RA-023/absent.png"),
        ],
        "groups": [{
            "client_key": "g1",
            "nom": "EXE",
            "visible": True,
            "locked": False,
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 4, "f": 5},
            "center_x": 0,
            "center_y": 0,
        }],
        "calages": [
            _calage("c1", "l1", "l2"),
            _calage("c2", "l2", "l3"),
            _calage("c3", "l3", "l4"),
            _calage("c4", "l1", "g1", "group"),
        ],
        "calibration": {
            "factor": 0.25,
            "ax": 0, "ay": 0, "bx": 100, "by": 0,
            "graphic_distance": 100,
            "real_distance": 25,
            "origin": "mesure locale",
            "directional_caution": False,
            "check": {
                "graphic_distance": 40,
                "predicted_meters": 10,
                "expected_meters": 10,
                "delta_meters": 0,
            },
        },
    }


def _calage(key, reference, mobile, kind="layer"):
    return {
        "client_key": key,
        "reference_client_key": reference,
        "mobile_kind": kind,
        "mobile_client_key": mobile,
        "methode": "similitude",
        "etat": "calculee",
        "validated": False,
        "demonstrative": False,
        "adjustment": "minimal",
        "marks": [{
            "client_key": f"{key}-r",
            "label": key,
            "source_client_key": mobile if kind == "layer" else reference,
            "source_x": 0,
            "source_y": 0,
            "target_x": 1,
            "target_y": 1,
            "target_origin": "saisie",
            "role": "calcul",
            "active": True,
            "residual": {"dx": 0, "dy": 0, "distance": 0},
        }],
    }
