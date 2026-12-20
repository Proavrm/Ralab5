"""Conservation de la transformation spatiale. Les publications figées ne sont pas réécrites."""
from __future__ import annotations

import struct
import zlib

import pytest

from app.core.database import connect_db
from app.services import demande_document_storage_service as storage
from app.services.implantation_points import associate_point, create_point, list_affaire_points
from app.services.implantation_schema import install_implantation_schema
from app.services.implantation_store import (
    ImplantationError,
    cancel_spatial_recalage,
    create_assemblage,
    create_specific_plan,
    designate_spatial_reference,
    open_assemblage,
    publish_assemblage,
    save_assemblage,
    save_assemblage_as,
    validate_spatial_recalage,
)


def test_imp10_conserve_le_calage_sans_rewriter_l_historique(db_path, monkeypatch, tmp_path):
    del db_path
    monkeypatch.setattr(storage, "STORAGE_ROOT", tmp_path)
    _write_png(tmp_path / "Plans" / "2026-RA-720" / "PL1.png", 8, 6, (10, 20, 30))
    with connect_db() as conn:
        install_implantation_schema(conn)
        conn.execute("INSERT INTO affaires_rst (reference, date_ouverture) VALUES ('2026-RA-720', '2026-12-02')")
        affaire = conn.execute("SELECT id FROM affaires_rst WHERE reference = '2026-RA-720'").fetchone()[0]
        conn.execute(
            "INSERT INTO demandes (reference, affaire_rst_id, date_reception) VALUES ('2026-SP-D0720', ?, '2026-12-02')",
            (affaire,),
        )
        demande = conn.execute("SELECT id FROM demandes WHERE reference = '2026-SP-D0720'").fetchone()[0]
        conn.execute(
            "INSERT INTO demande_documents (demande_id, document_type, stored_path) VALUES (?, 'Plan', ?)",
            (demande, "Plans/2026-RA-720/PL1.png"),
        )
        document_id = conn.execute(
            "SELECT id FROM demande_documents WHERE stored_path = 'Plans/2026-RA-720/PL1.png'"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO feuilles_terrain (reference, demande_id, code_feuille, resultats_json) VALUES ('2026-SP-PMT0720', ?, 'PMT', ?)",
            (demande, '{"points_rows":[{"id":1,"point":"S1","previsionnel":true}]}'),
        )
        feuille_id = conn.execute("SELECT id FROM feuilles_terrain WHERE reference = '2026-SP-PMT0720'").fetchone()[0]
        from app.services.pmt_relational import load_pmt_operational_payload

        load_pmt_operational_payload(conn, feuille_id, '{"points_rows":[{"id":1,"point":"S1","previsionnel":true}]}', "PMT")
        pmt_cle = str(conn.execute(
            "SELECT id FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
            (feuille_id,),
        ).fetchone()[0])

    created = create_assemblage(affaire, _plan(document_id, 12), "marco@nge.fr")
    with pytest.raises(ImplantationError) as missing_origin:
        publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Origine"})
    assert missing_origin.value.status == 409

    published = publish_assemblage(created["id"], "marco@nge.fr", {
        "nom": "Origine",
        "decision": "valider_origine",
    })
    publication_id = published["publication"]["id"]
    assert published["layers"][0]["matrix"]["e"] == 12
    assert published["layers"][0]["spatial"]["statut"] == "reference"
    with connect_db() as conn:
        assert conn.execute("SELECT count(*) FROM implantation.transformation_reference").fetchone()[0] == 1
        assert conn.execute(
            "SELECT origine FROM implantation.transformation_reference"
        ).fetchone()[0] == "initialisation_referentiel"

    cropped = open_assemblage(created["id"])
    cropped["layers"][0]["crop"] = {"x": 1, "y": 1, "width": 4, "height": 3}
    saved = save_assemblage(created["id"], {**cropped, "write_version": cropped["write_version"]}, "marco@nge.fr")
    assert saved["layers"][0]["matrix"]["e"] == 12
    assert saved["layers"][0]["crop"]["width"] == 4
    with connect_db() as conn:
        assert conn.execute("SELECT count(*) FROM implantation.transformation_reference").fetchone()[0] == 1

    moved = open_assemblage(created["id"])
    moved["layers"][0]["matrix"] = {**moved["layers"][0]["matrix"], "e": 40}
    with pytest.raises(ImplantationError) as protected:
        save_assemblage(created["id"], {**moved, "write_version": moved["write_version"]}, "marco@nge.fr")
    assert protected.value.status == 409
    moved["layers"][0]["spatial_edit"] = True
    prepared = save_assemblage(created["id"], {**moved, "write_version": moved["write_version"]}, "marco@nge.fr")
    assert prepared["layers"][0]["matrix"]["e"] == 40
    assert prepared["layers"][0]["spatial"]["divergence"] is True
    with connect_db() as conn:
        assert conn.execute("SELECT count(*) FROM implantation.transformation_reference").fetchone()[0] == 1
        frozen = conn.execute(
            "SELECT e FROM implantation.calque WHERE revision_id = ?",
            (publication_id,),
        ).fetchone()[0]
    assert float(frozen) == 12

    cancelled = cancel_spatial_recalage(created["id"])
    assert cancelled["layers"][0]["matrix"]["e"] == 12

    again = open_assemblage(created["id"])
    again["layers"][0]["matrix"] = {**again["layers"][0]["matrix"], "e": 40}
    again["layers"][0]["spatial_edit"] = True
    prepared = save_assemblage(created["id"], {**again, "write_version": again["write_version"]}, "marco@nge.fr")
    validated = validate_spatial_recalage(created["id"], "marco@nge.fr")
    assert validated["layers"][0]["spatial"]["statut"] == "reference"
    with connect_db() as conn:
        rows = conn.execute(
            "SELECT id, precedente_id, e FROM implantation.transformation_reference ORDER BY id"
        ).fetchall()
        frozen = conn.execute(
            "SELECT e FROM implantation.calque WHERE revision_id = ?",
            (publication_id,),
        ).fetchone()[0]
    assert len(rows) == 2
    assert rows[1]["precedente_id"] == rows[0]["id"]
    assert float(rows[0]["e"]) == 12
    assert float(rows[1]["e"]) == 40
    assert float(frozen) == 12

    reused = save_assemblage_as(created["id"], _plan(document_id, 0, "Plan repris"), "marco@nge.fr")
    assert reused["referentiel_id"] == created["referentiel_id"]
    assert reused["layers"][0]["matrix"]["e"] == 40
    assert reused["layers"][0]["spatial"]["statut"] == "reprise"
    assert reused["spatial_notices"]

    specific = create_specific_plan(publication_id, {"nom": "Plan spécifique"}, "marco@nge.fr")
    assert specific["referentiel_id"] == created["referentiel_id"]
    assert specific["layers"][0]["matrix"]["e"] == 12
    assert specific["layers"][0]["spatial"]["statut"] == "historique"
    with connect_db() as conn:
        assert conn.execute(
            "SELECT count(*) FROM implantation.point WHERE referentiel_id = ?",
            (specific["referentiel_id"],),
        ).fetchone()[0] == 0

    point = create_point(created["id"], {
        "x": 3, "y": 4, "identification": "P1", "revision_id": publication_id,
    }, "marco@nge.fr")
    associated = associate_point(point["id"], {"feuille_id": feuille_id, "objet_cle": pmt_cle}, "marco@nge.fr")
    designate_spatial_reference(publication_id, "marco@nge.fr")
    with connect_db() as conn:
        kept = conn.execute(
            "SELECT x, y, revision_id, feuille_id, objet_cle, objet_kind FROM implantation.point WHERE id = ?",
            (point["id"],),
        ).fetchone()
    assert float(kept["x"]) == 3
    assert float(kept["y"]) == 4
    assert int(kept["revision_id"]) == publication_id
    assert int(kept["feuille_id"]) == feuille_id
    assert kept["objet_cle"] == pmt_cle
    assert kept["objet_kind"] == "pmt_ligne"
    assert associated["feuille_id"] == feuille_id
    listed = list_affaire_points(affaire)
    by_id = {item["id"]: item for item in listed}
    assert by_id[point["id"]]["spatial_statut"] == "reference"

    _write_png(tmp_path / "Plans" / "2026-RA-720" / "PL1.png", 8, 6, (1, 2, 3))
    current = open_assemblage(created["id"])
    current["layers"][0]["matrix"] = {**current["layers"][0]["matrix"], "e": 7}
    current["layers"][0]["spatial_edit"] = True
    changed = save_assemblage(created["id"], {**current, "write_version": current["write_version"]}, "marco@nge.fr")
    assert changed["layers"][0]["spatial"]["statut"] == "a_verifier"
    with pytest.raises(ImplantationError) as changed_source:
        publish_assemblage(created["id"], "marco@nge.fr", {"nom": "Source modifiée"})
    assert changed_source.value.status == 409
    with connect_db() as conn:
        frozen = conn.execute(
            "SELECT e FROM implantation.calque WHERE revision_id = ?",
            (publication_id,),
        ).fetchone()[0]
    assert float(frozen) == 12


def _plan(document_id: int, translation: float, name: str = "Plan graphique") -> dict:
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
            "source_path": "Plans/2026-RA-720/PL1.png",
            "source_name": "PL1.png",
            "matrix": {"a": 1, "b": 0, "c": 0, "d": 1, "e": translation, "f": 0},
            "center_x": 4,
            "center_y": 3,
        }],
        "groups": [],
        "calages": [],
        "calibration": None,
    }


def _write_png(path, width, height, color):
    path.parent.mkdir(parents=True, exist_ok=True)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes(color) * width for _ in range(height))
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
