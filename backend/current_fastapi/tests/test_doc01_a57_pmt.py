"""DOC01 + A57 : références PMT figées, validation et conservation."""
from __future__ import annotations

import json
import time

from app.core.database import connect_db
from app.models.norme_referentiel import EditionWriteSchema
from app.repositories.norme_referentiel_repository import NormeReferentielRepository
from app.services.norme_associations import replace_configuration
from tests.norme_association_fixture import ensure_principal_association
from tests.postgres_isolation import activate_disposable_postgres
from tests.test_essai_lifecycle import _context
from tests.test_postgres_operational import _http
from tests.test_postgres_phase7c import _login_headers, _post

DATABASE = "ralab5_beta_tmp_doc01_a57"


def _activate(monkeypatch):
    activate_disposable_postgres(monkeypatch, auth=True, database=DATABASE)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)


def _create_pmt(headers, intervention_id, label):
    status, feuille, raw = _post("/api/feuilles-terrain", headers, {
        "intervention_id": intervention_id,
        "code_feuille": "PMT",
        "label": label,
        "date_feuille": "2099-04-08",
        "operateur": "ZZ-DOC01",
    })
    assert status == 201, raw[:400]
    return feuille


def test_pmt_normative_integration(monkeypatch):
    _activate(monkeypatch)
    headers = _login_headers()
    _affaire, _demande, _campaign, intervention = _context(headers)
    connection = connect_db()
    try:
        replace_configuration(
            connection,
            "PMT",
            principal_norme_id=None,
            complementary_norme_ids=[],
            procedure_ids=[],
            actor="responsable-test",
            justification="Remise à zéro de l'association PMT de test",
        )
        connection.commit()
    finally:
        connection.close()

    historical_id = None
    historical_ref = f"PMT-HIST-DOC01-{int(time.time() * 1000)}"
    connection = connect_db()
    try:
        connection.execute(
            """
            INSERT INTO feuilles_terrain (reference, code_feuille, norme, statut)
            VALUES (?, 'PMT', 'texte historique', 'Brouillon')
            """,
            (historical_ref,),
        )
        historical_id = int(connection.execute("SELECT lastval()").fetchone()[0])
        connection.commit()
    finally:
        connection.close()

    bare = _create_pmt(headers, intervention["uid"], "PMT sans norme")
    status, saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{bare['uid']}", headers=headers,
        body=json.dumps({"payload": {"meta": {"date_essai": "2099-04-08"}, "points_rows": [{"point": "P1"}]}, "date_feuille": "2099-04-08"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, refs, raw = _http("GET", f"/api/qualite/references/feuille/{bare['uid']}", headers=headers)
    assert status == 200, raw[:300]
    assert refs.get("frozen") is True
    assert refs.get("missing_label") == "Référence normative à configurer"
    status, gate, raw = _http("GET", f"/api/qualite/references/feuille/{bare['uid']}/validation", headers=headers)
    assert status == 200 and gate.get("allowed") is False, raw[:300]
    status, _blocked, raw = _post(
        f"/api/rapports/validation/PMT:{bare['uid']}/validate", headers, {"comment": "sans norme"},
    )
    assert status == 409, raw[:300]
    assert "Référence normative à configurer" in raw.decode("utf-8", "replace")

    principal = ensure_principal_association("PMT", code="ZZ-PMT-DOC01", edition_date="2010-09-01")
    configured = _create_pmt(headers, intervention["uid"], "PMT avec norme")
    status, frozen, raw = _http("GET", f"/api/qualite/references/feuille/{configured['uid']}", headers=headers)
    assert status == 200, raw[:300]
    assert frozen["normes"][0]["canonical_code"] == "ZZ-PMT-DOC01"
    first_edition = frozen["normes"][0]["edition_id"]
    assert first_edition
    assert frozen["normes"][0]["documents"] == []

    repository = NormeReferentielRepository()
    connection = connect_db()
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_documents (
                norme_id, edition_id, label, file_name, origin, verification_status
            ) VALUES (?, ?, 'PDF', 'pmt-doc01.pdf', 'depot', 'reference_non_verifie')
            """,
            (principal["norme_id"], first_edition),
        )
        connection.commit()
    finally:
        connection.close()
    status, with_pdf, raw = _http("GET", f"/api/qualite/references/feuille/{configured['uid']}", headers=headers)
    assert with_pdf["normes"][0]["documents"], raw[:300]
    assert with_pdf["normes"][0]["documents"][0]["consult_path"].endswith("/fichier")

    later = repository.create_edition(
        principal["norme_id"],
        EditionWriteSchema(issue_date="2024-01-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    repository.set_reference_edition(principal["norme_id"], later["uid"])
    status, kept, raw = _http("GET", f"/api/qualite/references/feuille/{configured['uid']}", headers=headers)
    assert kept["normes"][0]["edition_id"] == first_edition
    newer = _create_pmt(headers, intervention["uid"], "PMT nouvelle édition")
    status, fresh, raw = _http("GET", f"/api/qualite/references/feuille/{newer['uid']}", headers=headers)
    assert fresh["normes"][0]["edition_id"] == later["uid"]

    status, saved, raw = _http(
        "PUT", f"/api/feuilles-terrain/{configured['uid']}", headers=headers,
        body=json.dumps({"payload": {"meta": {"date_essai": "2099-04-08"}, "points_rows": [{"point": "P1"}]}, "date_feuille": "2099-04-08"}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    status, validated, raw = _post(
        f"/api/rapports/validation/PMT:{configured['uid']}/validate", headers, {"comment": "A57"},
    )
    assert status == 200, raw[:400]
    status, revision, raw = _http(
        "GET", f"/api/rapports/validation/PMT:{configured['uid']}/revisions/1", headers=headers,
    )
    assert status == 200, raw[:300]
    snapshot = revision.get("payload") if isinstance(revision.get("payload"), dict) else {}
    stored = snapshot.get("normative_references") or {}
    assert stored.get("normes", [{}])[0].get("edition_id") == first_edition

    status, historical, raw = _http("GET", f"/api/qualite/references/feuille/{historical_id}", headers=headers)
    assert status == 200, raw[:300]
    assert historical.get("historical") is True
    assert historical.get("frozen") is False
    connection = connect_db()
    try:
        row = connection.execute("SELECT norme FROM feuilles_terrain WHERE id = ?", (historical_id,)).fetchone()
    finally:
        connection.close()
    assert row["norme"] == "texte historique"
