"""Importações Excel PMT/DE e persistência dos resultados já gravados.

A leitura do Excel é a mesma nos dois motores. O SQLite de desenvolvimento
não é escrito. A igualdade verificada é entre o leitor existente e a linha
gravada em PostgreSQL.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from io import BytesIO

import openpyxl
import psycopg

from api.import_essais_de import _extract_sheet_row
from api.import_essais_pmt import _sheet_payload
from app.core.domain_connection import open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _http,
    _pg,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)
from tests.test_postgres_phase7c import _login_headers, _post

PMT_FILE = "zz-beta-8b-pmt.xlsx"
PMT_EMPTY = "zz-beta-8b-pmt-vide.xlsx"
DE_FILE = "zz-beta-8b-de.xlsx"


def _row_map(row):
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    return {key: row[key] for key in row.keys()}


def _validate_report(headers, report_id, comment="Validation technique isolée"):
    status, body, raw = _post(f"/api/rapports/validation/{report_id}/validate", headers, {"comment": comment})
    assert status == 200 and body.get("persisted") is True, raw[:400]
    assert body.get("revision_no") or body.get("revision_id"), raw[:400]
    return body


def _lifecycle_guard(core, table, subject_id):
    row = core.execute(
        f"""
        SELECT lifecycle_status, working_revision, write_generation,
               current_immutable_revision_id, updated_at
        FROM {table}
        WHERE id = ?
        """,
        (subject_id,),
    ).fetchone()
    return _row_map(row)


def _assert_guard_unchanged(before, after):
    for key in (
        "lifecycle_status",
        "working_revision",
        "write_generation",
        "current_immutable_revision_id",
        "updated_at",
    ):
        assert after[key] == before[key], (key, before[key], after[key])


def _xlsx(build) -> bytes:
    workbook = openpyxl.Workbook()
    build(workbook.active)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pmt_workbook(sheet) -> None:
    sheet.title = "PMT1"
    sheet["J5"] = "ZZ-8B"
    sheet["L5"] = MARKER
    sheet["P5"] = "2099-01-03"
    sheet["A8"] = "Date de l'essai :"
    sheet["B8"] = "2099-01-03"
    sheet["A9"] = "Définition des critères / objectifs :"
    sheet["B9"] = "PMT ≥ 0.40"
    sheet["A10"] = "Section contrôlée :"
    sheet["B10"] = "ZZ-BETA-8B"
    sheet["A11"] = "Opérateur :"
    sheet["B11"] = "ZZ-BETA"
    sheet["C20"] = "N° essai"
    sheet["I20"] = "Diamètre moyen de la tache"
    sheet["O20"] = "Profondeurs de macrotexture"
    sheet["C21"] = "1"
    sheet["D21"] = "P1"
    sheet["F21"] = "Axe"
    sheet["I21"] = 200
    sheet["O21"] = 0.80
    sheet["C22"] = "2"
    sheet["D22"] = "P2"
    sheet["F22"] = "Rive"
    sheet["I22"] = 200
    sheet["O22"] = 1.20


def _de_workbook(sheet) -> None:
    sheet.title = "ZZ-BETA-8B"
    sheet["G11"] = "2099-01-04"
    sheet["G10"] = "ZZ-BETA"
    sheet["L5"] = MARKER
    sheet["S13"] = "ZZ-BETA-8B"
    sheet["B29"] = "P1"
    sheet["I29"] = 2.345
    sheet["L29"] = 96
    sheet["O29"] = 4
    sheet["B50"] = "Moyenne"
    sheet["I50"] = 2.345
    sheet["L50"] = 96
    sheet["O50"] = 4


def _form(filename: str, content: bytes, fields: dict | None = None) -> tuple[bytes, str]:
    boundary = "----ralabphase8b"
    chunks: list[bytes] = []
    for key, value in (fields or {}).items():
        chunks.extend([
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(),
            str(value).encode(),
            b"\r\n",
        ])
    chunks.extend([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n",
        content,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _upload(path: str, headers: dict, filename: str, content: bytes, fields: dict | None = None):
    body, content_type = _form(filename, content, fields)
    return _http("POST", path, headers=headers, body=body, content_type=content_type)


def _pmt_digest() -> str:
    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        sqlite_rows = sqlite_connection.execute(
            "SELECT id, COALESCE(resultats_json, '') FROM pmt_essais ORDER BY id"
        ).fetchall()
    finally:
        sqlite_connection.close()
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        postgres_rows = connection.execute(
            "SELECT id, COALESCE(resultats_json, '') FROM core.pmt_essais ORDER BY id"
        ).fetchall()
    assert [(int(row[0]), row[1]) for row in sqlite_rows] == [(int(row[0]), row[1]) for row in postgres_rows]
    payload = "|".join(f"{row[0]}:{row[1]}" for row in postgres_rows)
    return hashlib.sha256(payload.encode()).hexdigest()


def _purge_phase8b() -> None:
    with psycopg.connect(_url()) as connection:
        files = (PMT_FILE, PMT_EMPTY)
        linked = connection.execute(
            """
            SELECT p.id, d.id, d.affaire_rst_id
            FROM core.pmt_essais p
            LEFT JOIN core.demandes d ON d.id = p.demande_id
            WHERE p.import_source_file = ANY(%s)
            """,
            (list(files),),
        ).fetchall()
        demande_ids = {
            int(row[0])
            for row in connection.execute(
                """
                SELECT id FROM core.demandes
                WHERE demandeur = 'ZZ-BETA' OR observations LIKE %s
                   OR affaire_rst_id IN (SELECT id FROM core.affaires_rst WHERE reference = %s)
                """,
                ("%ZZ-BETA-8B%", MARKER),
            )
        }
        demande_ids.update(int(row[1]) for row in linked if row[1] is not None)
        affaire_ids = {int(row[2]) for row in linked if row[2] is not None}
        pmt_ids = [int(row[0]) for row in linked]
        if pmt_ids:
            connection.execute("DELETE FROM core.pmt_essais_points WHERE pmt_id = ANY(%s)", (pmt_ids,))
            connection.execute("DELETE FROM core.pmt_essais WHERE id = ANY(%s)", (pmt_ids,))
        if demande_ids:
            ids = list(demande_ids)
            connection.execute("DELETE FROM core.points_terrain WHERE demande_id = ANY(%s)", (ids,))
            connection.execute("DELETE FROM core.feuilles_terrain WHERE demande_id = ANY(%s)", (ids,))
            connection.execute("DELETE FROM core.series_essais_terrain WHERE demande_id = ANY(%s)", (ids,))
            connection.execute(
                "DELETE FROM core.essais WHERE intervention_id IN (SELECT id FROM core.interventions WHERE demande_id = ANY(%s))",
                (ids,),
            )
            connection.execute("DELETE FROM core.interventions WHERE demande_id = ANY(%s)", (ids,))
            connection.execute(
                "DELETE FROM core.pmt_campaigns WHERE demande_id = ANY(%s) AND reference LIKE 'PMT-%%'",
                (ids,),
            )
            connection.execute("DELETE FROM core.campagnes WHERE demande_id = ANY(%s)", (ids,))
            connection.execute("DELETE FROM core.demande_enabled_modules WHERE demande_id = ANY(%s)", (ids,))
            connection.execute("DELETE FROM core.demandes WHERE id = ANY(%s)", (ids,))
        if affaire_ids:
            connection.execute(
                "DELETE FROM core.affaires_rst WHERE id = ANY(%s) AND responsable = 'Import PMT'",
                (list(affaire_ids),),
            )
        connection.execute(
            "DELETE FROM core.affaires_rst WHERE reference = %s AND client = 'ZZ-BETA'",
            (MARKER,),
        )
        connection.commit()


def test_excel_imports_and_historical_results(monkeypatch):
    _postgres(monkeypatch)
    original_digest = _pmt_digest()
    original_count = int(_pg("SELECT COUNT(*) FROM core.pmt_essais")[0])
    assert original_count == 9

    pmt_bytes = _xlsx(_pmt_workbook)
    empty_bytes = _xlsx(lambda sheet: setattr(sheet, "title", "PMTVIDE"))
    de_bytes = _xlsx(_de_workbook)
    undated = _xlsx(lambda sheet: setattr(sheet, "title", "ZZ-BETA-8B-SANS-DATE"))
    parsed_pmt = _sheet_payload(
        openpyxl.load_workbook(BytesIO(pmt_bytes), data_only=True).worksheets[0],
        PMT_FILE,
        "comparaison",
    )
    parsed_de = _extract_sheet_row(
        openpyxl.load_workbook(BytesIO(de_bytes), data_only=True).worksheets[0]
    )

    before = _sequences()
    tables = (
        "pmt_essais", "pmt_essais_points", "pmt_campaigns", "feuilles_terrain", "series_essais_terrain",
        "points_terrain", "essais", "interventions", "demandes", "campagnes", "affaires_rst",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, _body, raw = _upload("/api/import-essais-pmt/import-upload", headers, PMT_FILE, b"")
            assert status == 400, raw[:200]
            status, _body, raw = _upload("/api/import-essais-de/preview-upload", headers, "note.txt", b"bonjour")
            assert status == 400, raw[:200]
            status, _body, raw = _upload("/api/import-essais-de/import-sheet-upload", headers, "bad.xlsx", b"pas un excel", {"sheet_name": "ZZ"})
            assert status == 400, raw[:200]
            status, _body, raw = _upload(
                "/api/import-essais-de/import-sheet-upload", headers, DE_FILE, undated,
                {"sheet_name": "ZZ-BETA-8B-SANS-DATE", "affaire_reference": MARKER},
            )
            assert status == 400, raw[:250]
            status, _body, raw = _upload(
                "/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "ABSENTE"},
            )
            assert status == 400, raw[:250]

            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]

            sample_id = int(_pg("SELECT id FROM core.pmt_essais ORDER BY id LIMIT 1")[0])
            consulted = core.execute(
                "SELECT resultats_json, updated_at FROM pmt_essais WHERE id = ?",
                (sample_id,),
            ).fetchone()
            status, _pmt, raw = _http("GET", f"/api/pmt-essais/{sample_id}", headers=headers)
            assert status == 200, raw[:300]
            consulted_after = core.execute(
                "SELECT resultats_json, updated_at FROM pmt_essais WHERE id = ?",
                (sample_id,),
            ).fetchone()
            assert consulted_after["resultats_json"] == consulted["resultats_json"]
            assert consulted_after["updated_at"] == consulted["updated_at"]

            status, preview, raw = _upload("/api/import-essais-pmt/preview-upload", headers, PMT_FILE, pmt_bytes)
            assert status == 200, raw[:400]
            assert preview["sheets"][0]["already_imported"] is False
            assert preview["sheets"][0]["pmt_moyenne_mm"] == parsed_pmt["pmt_moyenne_mm"]

            status, imported, raw = _upload("/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "PMT1"})
            assert status == 200, raw[:800]
            row = imported["imported"][0]
            assert row["action"] == "inserted"
            assert row["points_imported"] == 2
            assert row["affaire_id"] == affaire["uid"]
            assert row["hierarchy_created"]["affaire"] is False
            pmt_id = int(row["pmt_id"])
            stored = core.execute(
                """
                SELECT pmt_moyenne_mm, pmt_min_mm, pmt_max_mm, seuil_pmt_min_mm, nombre_essais, reference_affaire
                FROM pmt_essais WHERE id = ?
                """,
                (pmt_id,),
            ).fetchone()
            assert float(stored["pmt_moyenne_mm"]) == float(parsed_pmt["pmt_moyenne_mm"])
            assert float(stored["pmt_min_mm"]) == float(parsed_pmt["pmt_min_mm"])
            assert float(stored["pmt_max_mm"]) == float(parsed_pmt["pmt_max_mm"])
            assert float(stored["seuil_pmt_min_mm"]) == 0.40
            assert int(stored["nombre_essais"]) == 2
            assert stored["reference_affaire"] == MARKER
            points = core.execute("SELECT COUNT(*) FROM pmt_essais_points WHERE pmt_id = ?", (pmt_id,)).fetchone()[0]
            assert int(points) == 2

            status, again, raw = _upload("/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "PMT1"})
            assert status == 200, raw[:500]
            assert again["imported"][0]["action"] == "updated"
            assert int(again["imported"][0]["pmt_id"]) == pmt_id
            status, repeated_preview, raw = _upload("/api/import-essais-pmt/preview-upload", headers, PMT_FILE, pmt_bytes)
            assert status == 200 and repeated_preview["sheets"][0]["already_imported"] is True

            core.execute(
                "UPDATE pmt_essais SET observations = 'HISTORIQUE', pmt_moyenne_mm = 7.77 WHERE id = ?",
                (pmt_id,),
            )
            status, replaced, raw = _upload("/api/import-essais-pmt/import-upload", headers, PMT_FILE, pmt_bytes, {"sheet_name": "PMT1"})
            assert status == 200, raw[:400]
            overwritten = core.execute(
                "SELECT observations, pmt_moyenne_mm FROM pmt_essais WHERE id = ?",
                (pmt_id,),
            ).fetchone()
            assert overwritten["observations"] != "HISTORIQUE"
            assert float(overwritten["pmt_moyenne_mm"]) == float(parsed_pmt["pmt_moyenne_mm"])

            status, empty, raw = _upload("/api/import-essais-pmt/import-upload", headers, PMT_EMPTY, empty_bytes)
            assert status == 200, raw[:500]
            empty_id = int(empty["imported"][0]["pmt_id"])
            empty_row = core.execute(
                "SELECT nombre_essais, pmt_moyenne_mm FROM pmt_essais WHERE id = ?",
                (empty_id,),
            ).fetchone()
            assert int(empty_row["nombre_essais"] or 0) == 0
            assert empty_row["pmt_moyenne_mm"] is None

            status, de_preview, raw = _upload(
                "/api/import-essais-de/preview-upload", headers, DE_FILE, de_bytes,
                {"affaire_reference": MARKER},
            )
            assert status == 200, raw[:500]
            assert de_preview["sheets"][0]["sheet"] == "ZZ-BETA-8B"
            assert de_preview["sheets"][0]["already_imported"] is False

            status, de_imported, raw = _upload(
                "/api/import-essais-de/import-sheet-upload", headers, DE_FILE, de_bytes,
                {"sheet_name": "ZZ-BETA-8B", "affaire_reference": MARKER},
            )
            assert status == 201 or status == 200, raw[:800]
            assert de_imported["affaire"]["id"] == affaire["uid"]
            assert de_imported["created"]["demande"] is True
            assert de_imported["created"]["terrain"] is True
            feuille_id = int(de_imported["ids"]["feuille_terrain_id"])
            intervention_id = int(de_imported["ids"]["intervention_id"])
            feuille = core.execute(
                "SELECT resultats_json, updated_at, demande_id, intervention_id FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()
            payload = json.loads(feuille["resultats_json"])
            assert payload["resume"]["moyenne_mv"] == parsed_de["moyenne_mv"]
            assert payload["resume"]["moyenne_compacite_pct"] == parsed_de["moyenne_compacite_pct"]
            assert payload["resume"]["moyenne_vides_pct"] == parsed_de["moyenne_vides_pct"]
            assert payload["meta"]["section_controlee"] == "ZZ-BETA-8B"
            assert int(feuille["intervention_id"]) == intervention_id
            assert payload["version"] == 1

            status, loaded, raw = _http("GET", f"/api/feuilles-terrain/{feuille_id}", headers=headers)
            assert status == 200, raw[:300]
            assert loaded["payload"]["resume"]["moyenne_compacite_pct"] == parsed_de["moyenne_compacite_pct"]
            reloaded = core.execute("SELECT resultats_json, updated_at FROM feuilles_terrain WHERE id = ?", (feuille_id,)).fetchone()
            assert reloaded["resultats_json"] == feuille["resultats_json"]
            assert reloaded["updated_at"] == feuille["updated_at"]

            payload["resume"]["moyenne_compacite_pct"] = 7.77
            core.execute(
                "UPDATE feuilles_terrain SET resultats_json = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), feuille_id),
            )
            status, repeated, raw = _upload(
                "/api/import-essais-de/import-sheet-upload", headers, DE_FILE, de_bytes,
                {"sheet_name": "ZZ-BETA-8B", "affaire_reference": MARKER},
            )
            assert status in (200, 201), raw[:500]
            assert repeated["created"]["terrain"] is False
            assert int(repeated["ids"]["feuille_terrain_id"]) == feuille_id
            kept = json.loads(core.execute(
                "SELECT resultats_json FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()["resultats_json"])
            assert kept["resume"]["moyenne_compacite_pct"] == 7.77

            validated = _validate_report(headers, f"DE:{feuille_id}", "DE historique")
            assert validated.get("status") in (None, "Validé technique") or validated.get("lifecycle_status") in (
                None, "Validé technique",
            )
            guard = _lifecycle_guard(core, "feuilles_terrain", feuille_id)
            assert guard["lifecycle_status"] == "Validé technique"
            assert guard["current_immutable_revision_id"]
            revision_row = core.execute(
                "SELECT COUNT(*) AS n FROM essai_revisions WHERE subject_kind = 'feuille' AND subject_id = ?",
                (feuille_id,),
            ).fetchone()
            revisions = int(revision_row["n"] if "n" in revision_row.keys() else revision_row[0])
            assert revisions >= 1
            status, _blocked, raw = _http(
                "PUT", f"/api/feuilles-terrain/{feuille_id}", headers=headers,
                body=json.dumps({"payload": {"resume": {"moyenne_mv": 1}}}).encode(),
                content_type="application/json",
            )
            assert status == 409, raw[:300]
            _assert_guard_unchanged(guard, _lifecycle_guard(core, "feuilles_terrain", feuille_id))
            locked = json.loads(core.execute(
                "SELECT resultats_json FROM feuilles_terrain WHERE id = ?",
                (feuille_id,),
            ).fetchone()["resultats_json"])
            assert locked["resume"]["moyenne_compacite_pct"] == 7.77

            core.execute(
                """
                INSERT INTO essais (
                    intervention_id, essai_code, type_essai, resultats,
                    resultat_principal, resultat_unite, resultat_label
                ) VALUES (?, 'ZZ', 'Historique', '{}', 9.99, 'HIST', 'historique')
                """,
                (intervention_id,),
            )
            essai_id = int(core.execute("SELECT last_insert_rowid()").fetchone()[0])
            status, essai, raw = _http("GET", f"/api/essais/{essai_id}", headers=headers)
            assert status == 200, raw[:400]
            summarized = core.execute(
                "SELECT resultat_principal, resultat_label, resultats FROM essais WHERE id = ?",
                (essai_id,),
            ).fetchone()
            assert summarized["resultats"] == "{}"
            assert summarized["resultat_label"] == "historique"
            assert float(summarized["resultat_principal"]) == 9.99
            assert essai.get("resultat_label") == "historique"

            outside_count = int(_pg("SELECT COUNT(*) FROM core.pmt_essais")[0])
            assert outside_count == original_count
            assert _pmt_digest() == original_digest
            assert int(_pg("SELECT COUNT(*) FROM core.affaires_rst WHERE reference = %s", (MARKER,))[0]) == 0
    finally:
        core.close()
        _purge_phase8b()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table
