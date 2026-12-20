"""Affaires, demandes, passations e campanhas em PostgreSQL, com anulação das escritas."""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

import psycopg
import pytest

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import open_domain, use_bound_connection
from app.core.postgres_engine import get_engine
from app.models.affaire_rst import AffaireRstRecord
from app.models.demande_rst import DemandeRstCreateSchema
from app.models.passation import PassationCreateSchema, PassationUpdateSchema
from app.repositories.affaire_contacts_repository import AffaireContactsRepository
from app.repositories.affaires_rst_repository import AffairesRstRepository
from app.repositories.demande_documents_repository import DemandeDocumentsRepository
from app.repositories.demandes_rst_repository import DemandesRstRepository
from app.repositories.passations_repository import PassationsRepository
from app.services.intervention_campaign_service import create_campaign, delete_campaign, update_campaign

BACKEND = Path(__file__).resolve().parents[1]
SQLITE = BACKEND / "data" / "ralab5.db"
MARKER = "2099-ZZ-9001"
SCHEMAS = ("core",)


def _postgres(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch, auth=True)


def _url() -> str:
    return os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)


def _pg(sql: str, params=()):
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        row = connection.execute(sql, params).fetchone()
        name = connection.execute("SELECT current_database()").fetchone()[0]
    assert str(name).startswith("ralab5_beta_tmp_")
    return row


def _sequences() -> dict[tuple[str, str], int | None]:
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        rows = connection.execute(
            "SELECT schemaname, sequencename, last_value FROM pg_sequences WHERE schemaname = ANY(%s)",
            (list(SCHEMAS),),
        )
        return {(schema, name): value for schema, name, value in rows}


def _restore_sequences(before: dict[tuple[str, str], int | None]) -> None:
    with psycopg.connect(_url()) as connection:
        for (schema, name), value in before.items():
            if value is None:
                continue
            current = connection.execute(
                "SELECT last_value FROM pg_sequences WHERE schemaname = %s AND sequencename = %s",
                (schema, name),
            ).fetchone()
            if current and current[0] != value:
                connection.execute("SELECT setval(%s::regclass, %s, true)", (f"{schema}.{name}", int(value)))
        connection.commit()


def _signature(table: str) -> tuple:
    return _pg(f"SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM core.{table}")


def _sqlite_signature(table: str) -> tuple:
    connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        return connection.execute(
            f"SELECT COUNT(*), COALESCE(SUM(id), 0), MIN(id), MAX(id) FROM {table}"
        ).fetchone()
    finally:
        connection.close()


def _cell(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat().replace("T", " ")
    return value


def _rows(connection, sql: str) -> list[tuple]:
    return [tuple(_cell(item) for item in row) for row in connection.execute(sql).fetchall()]


def _apply_views() -> None:
    views = BACKEND / "postgres" / "operational_views.sql"
    with psycopg.connect(_url()) as probe:
        evolved = probe.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'core'
              AND table_name = 'interventions'
              AND column_name = 'date_debut_prevue'
            """
        ).fetchone()
    if evolved:
        views = BACKEND / "postgres" / "operational_views_0042.sql"
    script = views.read_text(encoding="utf-8")
    statements: list[str] = []
    buffer: list[str] = []
    inside_body = False
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        buffer.append(line)
        if "$$" in line:
            inside_body = not inside_body
        if not inside_body and line.rstrip().endswith(";"):
            statements.append("\n".join(buffer))
            buffer = []
    with psycopg.connect(_url()) as connection:
        assert str(connection.execute("SELECT current_database()").fetchone()[0]).startswith("ralab5_beta_tmp_")
        for statement in statements:
            connection.execute(statement)
        connection.commit()


def _cleanup_markers() -> None:
    with psycopg.connect(_url()) as connection:
        demande_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA'")
        ]
        passation_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM core.passations WHERE client = 'ZZ-BETA'")
        ]
        if demande_ids:
            connection.execute("DELETE FROM core.demande_documents WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.campagnes WHERE demande_id = ANY(%s)", (demande_ids,))
        if passation_ids:
            for table in (
                "passation_documents",
                "passation_actions",
                "passation_role_assignments",
                "passation_participants",
                "passation_perimeter_items",
                "passation_responsibility_items",
                "passation_startup_items",
                "passation_structured_needs",
                "passation_demande_preparation_items",
            ):
                connection.execute(
                    f"DELETE FROM core.{table} WHERE passation_id = ANY(%s)",
                    (passation_ids,),
                )
            connection.execute("DELETE FROM core.passations WHERE id = ANY(%s)", (passation_ids,))
        connection.execute("DELETE FROM core.affaire_contacts WHERE full_name = 'ZZ-BETA'")
        connection.execute("DELETE FROM core.demandes WHERE demandeur = 'ZZ-BETA'")
        connection.execute("DELETE FROM core.affaires_rst WHERE reference = %s", (MARKER,))
        connection.commit()


def _http(method: str, path: str, *, headers=None, body=b"", query=None, content_type=None, server_port=None):
    from api_main import app

    merged = dict(headers or {})
    if content_type:
        merged["content-type"] = content_type
    if "host" not in {key.lower() for key in merged}:
        merged["host"] = "127.0.0.1"

    async def _call():
        payload = {"status": 0, "body": []}
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            if message["type"] == "http.response.start":
                payload["status"] = message["status"]
            elif message["type"] == "http.response.body":
                payload["body"].append(message.get("body") or b"")

        await app({
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": urlencode(query or {}).encode(),
            "headers": [(key.lower().encode(), value.encode()) for key, value in merged.items()],
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", int(server_port if server_port is not None else os.environ.get("RALAB_TEST_HTTP_PORT", "8010"))),
        }, receive, send)
        return payload["status"], b"".join(payload["body"])

    status, raw = asyncio.run(_call())
    parsed = None
    if raw and raw[:1] in (b"{", b"["):
        parsed = json.loads(raw)
    return status, parsed, raw


def test_reads_and_views_match_sqlite(monkeypatch):
    _postgres(monkeypatch)
    _apply_views()
    tables = (
        "affaires_rst",
        "demandes",
        "passations",
        "campagnes",
        "affaire_contacts",
        "demande_documents",
        "echantillons",
        "prelevements",
        "interventions",
    )
    for table in tables:
        assert _signature(table) == _sqlite_signature(table), table

    sample = _pg("SELECT reference FROM core.affaires_rst WHERE reference <> '' ORDER BY id LIMIT 1")[0]
    affaires = AffairesRstRepository().all(search=sample.lower())
    assert any(row.reference == sample for row in affaires)
    assert len(AffairesRstRepository().all()) == _sqlite_signature("affaires_rst")[0]
    assert len(DemandesRstRepository().all()) == _sqlite_signature("demandes")[0]
    assert len(PassationsRepository().list()) == _sqlite_signature("passations")[0]

    document_owner = _pg("SELECT demande_id, COUNT(*) FROM core.demande_documents GROUP BY demande_id ORDER BY demande_id LIMIT 1")
    listed = DemandeDocumentsRepository().list_for_demande(int(document_owner[0]))
    assert len(listed) == int(document_owner[1])
    assert all(int(row["demande_id"]) == int(document_owner[0]) for row in listed) if listed and "demande_id" in listed[0] else True

    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    postgres = psycopg.connect(_url())
    try:
        postgres.execute("SET default_transaction_read_only = on")
        comparisons = {
            "v_affaires_synthese": """
                SELECT id, reference, client, titulaire, chantier, affaire_nge, statut,
                       date_ouverture, date_cloture, responsable, nb_demandes, nb_demandes_actives
                FROM {name} ORDER BY id
            """,
            "v_demandes_synthese": """
                SELECT id, reference, affaire_rst_id, affaire_ref, client, chantier, affaire_nge,
                       numero_dst, type_mission, nature, statut, priorite, demandeur,
                       date_reception, date_echeance, labo_code, a_revoir, dossier_nom,
                       nb_echantillons, nb_interventions
                FROM {name} ORDER BY id
            """,
        }
        for name, sql in comparisons.items():
            left = _rows(sqlite_connection, sql.format(name=name))
            right = _rows(postgres, sql.format(name=f"core.{name}"))
            assert left == right, (name, len(left), len(right), next(
                ((index, left[index], right[index]) for index in range(min(len(left), len(right))) if left[index] != right[index]),
                None,
            ))
        left = _rows(sqlite_connection, """
            SELECT 'prelevement', p.id, p.reference, p.demande_id, p.date_prelevement,
                   p.zone, p.technicien, p.finalite, p.notes,
                   (SELECT COUNT(i.id) FROM interventions i WHERE i.prelevement_id = p.id)
            FROM prelevements p
            WHERE p.intervention_reelle_id IS NULL
            UNION ALL
            SELECT 'raw_intervention', i.id, i.reference, i.demande_id, i.date_intervention,
                   COALESCE(CASE WHEN json_valid(i.observations)
                                 THEN json_extract(i.observations, '$.zone_intervention') END, ''),
                   i.technicien,
                   COALESCE(CASE WHEN json_valid(i.observations)
                                 THEN json_extract(i.observations, '$.finalite_intervention') END, ''),
                   i.tri_comment, 1
            FROM interventions i
            WHERE i.nature_reelle IN ('Essai terrain', 'Sondage', 'Intervention')
              AND COALESCE(i.intervention_reelle_id, 0) = 0
        """)
        right = _rows(postgres, """
            SELECT candidate_type, candidate_id, reference, demande_id, candidate_date,
                   zone, technicien, finalite, notes, source_count
            FROM core.vw_intervention_creation_candidates
        """)
        left = sorted(left, key=lambda row: tuple(str(item) for item in row))
        right = sorted(right, key=lambda row: tuple(str(item) for item in row))
        assert left == right, ("vw_intervention_creation_candidates", len(left), len(right), next(
            ((index, left[index], right[index]) for index in range(min(len(left), len(right))) if left[index] != right[index]),
            None,
        ))
    finally:
        sqlite_connection.close()
        postgres.close()

    def refuse_sqlite(*args, **kwargs):
        raise AssertionError("PostgreSQL abriu SQLite")

    monkeypatch.setattr(sqlite3, "connect", refuse_sqlite)
    assert AffairesRstRepository().get_by_uid(int(_pg("SELECT MIN(id) FROM core.affaires_rst")[0]))
    with pytest.raises(PostgresAccessError, match="SQLite"):
        connect_db(SQLITE)
    assert SQLITE.exists()


def test_repository_writes_roll_back(monkeypatch):
    _postgres(monkeypatch)
    before = _sequences()
    signatures = {table: _signature(table) for table in ("affaires_rst", "demandes", "passations", "campagnes", "affaire_contacts", "demande_documents")}
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            created = AffairesRstRepository().add(AffaireRstRecord(
                uid=0, reference=MARKER, annee=2099, region="ZZ", numero=9001,
                client="ZZ-BETA", titulaire="", chantier="ZZ-BETA", affaire_nge="",
                date_ouverture=date(2099, 1, 2), date_cloture=None, statut="À qualifier",
                statut_offre="", responsable="ZZ-BETA", source_legacy_id=None,
                dossier_nom="", dossier_path="",
            ))
            updated = AffairesRstRepository().update(created.uid, {"client": "ZZ-BETA-2"})
            assert updated.client == "ZZ-BETA-2"
            demande = DemandesRstRepository().add(DemandeRstCreateSchema(
                affaire_rst_id=created.uid,
                demandeur="ZZ-BETA",
                date_reception=date(2099, 1, 3),
                labo_code="ZZ",
            ))
            changed_demande = DemandesRstRepository().update(demande.uid, {"statut": "En cours"})
            assert changed_demande.statut == "En cours"
            documents = DemandeDocumentsRepository().seed_from_documents_fournis(demande.uid, "Plan ZZ-BETA, CCTP ZZ-BETA")
            assert len(documents) == 2
            assert all(int(row["demande_id"]) == demande.uid for row in documents) if "demande_id" in documents[0] else len(documents) == 2
            passation = PassationsRepository().create(PassationCreateSchema(
                affaire_rst_id=created.uid, client="ZZ-BETA", chantier="ZZ-BETA",
            ))
            changed_passation = PassationsRepository().update(passation.uid, PassationUpdateSchema(notes="ZZ-BETA"))
            assert changed_passation.notes == "ZZ-BETA"
            contact = AffaireContactsRepository().upsert({
                "affaire_rst_id": created.uid,
                "full_name": "ZZ-BETA",
                "normalized_key": "zz-beta-pg",
            })
            contact = AffaireContactsRepository().upsert({
                "id": contact["id"],
                "affaire_rst_id": created.uid,
                "full_name": "ZZ-BETA",
                "organisation": "ZZ-BETA",
                "normalized_key": "zz-beta-pg",
            })
            campaign = create_campaign(demande.uid, label="ZZ-BETA", notes="ZZ-BETA", code="ZZB")
            changed_campaign = update_campaign(campaign["uid"], notes="ZZ-BETA-2")
            assert changed_campaign["notes"] == "ZZ-BETA-2"
            assert passation.uid and contact["id"] and campaign["uid"]
            assert delete_campaign(campaign["uid"])["deleted"] is True
            assert AffaireContactsRepository().delete(int(contact["id"]), created.uid)
            assert PassationsRepository().delete(passation.uid)
            DemandeDocumentsRepository().replace_for_demande(demande.uid, [])
            assert DemandesRstRepository().delete(demande.uid)
            assert AffairesRstRepository().delete(created.uid)
            assert AffairesRstRepository().get_by_uid(created.uid) is None
    finally:
        core.close()
        _cleanup_markers()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table


def test_fastapi_operational_flow_rolls_back(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    before = _sequences()
    signatures = {table: _signature(table) for table in ("affaires_rst", "demandes", "passations", "campagnes", "affaire_contacts")}
    email = _pg(
        """
        SELECT u.email FROM security.users u
        JOIN core.laboratoires l ON upper(u.service_code) = upper(l.code)
        WHERE u.is_active = 1
          AND u.employment_level_code IN ('chef_section_laboratoire', 'chef_section_laboratoire_principal')
        ORDER BY CASE WHEN upper(u.service_code) = 'SP' THEN 0 ELSE 1 END, u.email
        LIMIT 1
        """
    )[0]
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw
    headers = {"authorization": f"Bearer {login['token']}"}
    sample = _pg("SELECT reference FROM core.affaires_rst WHERE reference <> '' ORDER BY id LIMIT 1")[0]
    status, listed, raw = _http("GET", "/api/affaires", headers=headers, query={"search": sample.lower()})
    assert status == 200 and any(row["reference"] == sample for row in listed), raw[:400]
    status, _filters, raw = _http("GET", "/api/affaires/filters", headers=headers)
    assert status == 200, raw[:300]
    status, demandes, raw = _http("GET", "/api/demandes_rst", headers=headers, query={"search": "a"})
    assert status == 200 and isinstance(demandes, list), raw[:300]
    status, passations, raw = _http("GET", "/api/passations", headers=headers, query={"search": "a"})
    assert status == 200 and isinstance(passations, list), raw[:300]
    status, campaigns, raw = _http("GET", "/api/intervention-campaigns", headers=headers)
    assert status == 200 and isinstance(campaigns, list), raw[:300]
    assert len(campaigns) == _sqlite_signature("campagnes")[0]

    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, created, raw = _http(
                "POST", "/api/affaires", headers=headers,
                body=json.dumps({
                    "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
                    "adresse_ouvrage": "1 rue ZZ-BETA, 00000 Test",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            affaire_id = created["uid"]
            status, changed, raw = _http(
                "PUT", f"/api/affaires/{affaire_id}", headers=headers,
                body=json.dumps({"client": "ZZ-BETA-2"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and changed["client"] == "ZZ-BETA-2", raw[:400]
            status, demande, raw = _http(
                "POST", "/api/demandes_rst", headers=headers,
                body=json.dumps({
                    "affaire_rst_id": affaire_id,
                    "demandeur": "ZZ-BETA",
                    "date_reception": "2099-01-03",
                    "labo_code": "ZZ",
                    "documents_fournis": "Plan ZZ-BETA",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            status, changed_demande, raw = _http(
                "PUT", f"/api/demandes_rst/{demande['uid']}", headers=headers,
                body=json.dumps({"statut": "En cours"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and changed_demande["statut"] == "En cours", raw[:400]
            status, contact, raw = _http(
                "POST", f"/api/affaires/{affaire_id}/contacts", headers=headers,
                body=json.dumps({"full_name": "ZZ-BETA", "organisation": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            status, passation, raw = _http(
                "POST", "/api/passations", headers=headers,
                body=json.dumps({"affaire_rst_id": affaire_id, "client": "ZZ-BETA", "chantier": "ZZ-BETA"}).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            status, campaign, raw = _http(
                "POST", "/api/intervention-campaigns", headers=headers,
                body=json.dumps({
                    "demande_id": demande["uid"], "label": "ZZ-BETA", "notes": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
                }).encode(),
                content_type="application/json",
            )
            assert status == 201, raw[:500]
            status, changed_campaign, raw = _http(
                "PATCH", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers,
                body=json.dumps({"notes": "ZZ-BETA-2"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and changed_campaign["notes"] == "ZZ-BETA-2", raw[:400]
            status, _deleted, raw = _http("DELETE", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers)
            assert status == 200, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/passations/{passation['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{demande['uid']}", headers=headers)
            assert status == 204, raw[:300]
            status, _deleted, raw = _http(
                "DELETE", f"/api/affaires/{affaire_id}/contacts/{contact['id']}", headers=headers,
            )
            assert status == 204, raw[:300]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire_id}", headers=headers)
            assert status == 204, raw[:300]
    finally:
        core.close()
        _cleanup_markers()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
