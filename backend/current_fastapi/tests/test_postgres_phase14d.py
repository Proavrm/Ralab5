"""Isolamento, sequências e atualizações permanentes sobre bases descartáveis."""
from __future__ import annotations

import hashlib
import io
import json
import sqlite3
from pathlib import Path

import psycopg
import pytest
from openpyxl import Workbook
from psycopg import sql

from app.core.database import connect_db
from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import assert_test_input_file
from app.core.postgres_engine import database_url
from tests.postgres_isolation import (
    UPDATE_DATABASE,
    activate_disposable_postgres,
    preserved_test_url,
)
from tests.test_postgres_operational import BACKEND, _http

PROJECT = BACKEND.parents[1]
REFERENCES = PROJECT / "storage" / "references"
QSSE_STORAGE = PROJECT / "storage" / "documents" / "qsse"


def _raw(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _one(url: str, query, params=()):
    with psycopg.connect(_raw(url)) as connection:
        connection.execute("SET default_transaction_read_only = on")
        return connection.execute(query, params).fetchone()


def _workbook_bytes(book: Workbook) -> bytes:
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _affaires_bytes(sample: tuple, observations: str) -> bytes:
    book = Workbook()
    book.active.title = "ignore-1"
    book.create_sheet("ignore-2")
    sheet = book.create_sheet(str(sample[4] or "Agence"))
    sheet.append(["N°Affaire", "Code Agence", "Libellé", "Titulaire", "Observations"])
    sheet.append([sample[0], sample[1], sample[2], sample[3], observations])
    sheet.append(["ZZ-BETA-14D", "SP", "Ligne beta", "ZZ", "nouvelle"])
    sheet.append(["ZZ-BETA-14D", "SP", "Ligne beta", "ZZ", "nouvelle"])
    sheet.append(["", "", "", "", ""])
    return _workbook_bytes(book)


def _etudes_bytes(sample: tuple, pays: str) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Tableau"
    sheet.append(["N° Affaire", "Direction", "Filiale", "Nom affaire", "Pays"])
    sheet.append([sample[0], sample[1], sample[2], sample[3], pays])
    sheet.append(["ZZ-BETA-14D", "ZZ", "ZZ", "Etude beta", "FR"])
    return _workbook_bytes(book)


def _dst_bytes(chrono: str) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "ExcelMergeQuery"
    sheet.append(["N° chrono", "Demandeur"])
    sheet.append([chrono, "ZZ-BETA"])
    sheet.append(["ZZ-BETA-14D", "Nouveau"])
    sheet.append(["", "sem chrono"])
    return _workbook_bytes(book)


def _qsse_bytes() -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Registre FNC"
    sheet["A2"] = "Titre"
    sheet["B2"] = "Agence"
    sheet["A3"] = "Incident beta 14D"
    sheet["B3"] = "ZZ"
    return _workbook_bytes(book)


def _files(root: Path) -> dict[str, int]:
    if not root.exists():
        return {}
    return {
        str(path.relative_to(root)): path.stat().st_size
        for path in root.rglob("*")
        if path.is_file()
    }


def _multipart(filename: str, content: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = "----ralab14d"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def _post_file(path: str, filename: str, content: bytes, headers: dict, params=None):
    body, content_type = _multipart(
        filename,
        content,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    return _http("POST", path, headers=headers, body=body, query=params, content_type=content_type)


def test_permanent_updates_commit_only_on_a_disposable_database(monkeypatch, tmp_path):
    url = activate_disposable_postgres(monkeypatch, auth=True, database=UPDATE_DATABASE)
    references = tmp_path / "references"
    qsse_dir = tmp_path / "qsse"
    references.mkdir()
    qsse_dir.mkdir()
    monkeypatch.setenv("RALAB_REFERENCE_STORAGE", str(references))
    monkeypatch.setenv("RALAB_QSSE_STORAGE", str(qsse_dir))
    stored_references = _files(REFERENCES)
    stored_qsse = _files(QSSE_STORAGE)

    affaire = _one(
        url,
        """
        SELECT "n°affaire", code_agence, "libellé", titulaire, source_sheet, observations, id, responsable
        FROM reference.affaires
        WHERE COALESCE("n°affaire", '') <> '' AND COALESCE(code_agence, '') <> ''
        LIMIT 1
        """,
    )
    kept = _one(
        url,
        """
        SELECT id, observations, responsable FROM reference.affaires
        WHERE id <> %s
        LIMIT 1
        """,
        (affaire[6],),
    )
    etude = _one(
        url,
        """
        SELECT "nAffaire", direction, filiale, "nomAffaire", pays, id, ville
        FROM reference.etudes
        WHERE COALESCE("nAffaire", '') <> ''
        LIMIT 1
        """,
    )
    chrono = _one(url, 'SELECT "N° chrono", "Demandeur" FROM reference.dst WHERE "N° chrono" IS NOT NULL LIMIT 1')
    extra_name = _one(
        url,
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = 'reference' AND table_name = 'dst'
          AND column_name NOT IN ('id', 'N° chrono', 'Demandeur')
        ORDER BY ordinal_position
        LIMIT 1
        """,
    )[0]
    extra_before = _one(
        url,
        sql.SQL("SELECT {} FROM reference.dst WHERE {} = %s").format(
            sql.Identifier(extra_name), sql.Identifier("N° chrono")
        ),
        (chrono[0],),
    )[0]
    before_affaires = _one(url, "SELECT COUNT(*) FROM reference.affaires")[0]
    before_etudes = _one(url, "SELECT COUNT(*) FROM reference.etudes")[0]
    before_dst = _one(url, "SELECT COUNT(*) FROM reference.dst")[0]
    essai_before = _one(
        url,
        """
        SELECT statut, updated_at, resultats, resultat_principal, resultat_unite, resultat_label
        FROM core.essais WHERE id = 959
        """,
    )
    assert affaire and etude and chrono and kept and essai_before

    def refuse_sqlite(*_args, **_kwargs):
        raise AssertionError("SQLite foi aberto durante uma atualização PostgreSQL")

    email = _one(
        url,
        """
        SELECT email FROM security.users
        WHERE is_active = 1 AND employment_level_code = 'referent_scientifique_technique'
        ORDER BY email LIMIT 1
        """,
    )[0]
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:300]
    headers = {"authorization": f"Bearer {login['token']}"}
    monkeypatch.setattr(sqlite3, "connect", refuse_sqlite)

    affaires_file = _affaires_bytes(affaire[:5], "ZZ-BETA-OBS")
    status, preview_body, raw = _post_file(
        "/api/reference-affaires/preview-upload", "liste-affaires.xlsx", affaires_file, headers,
    )
    assert status == 200, raw[:400]
    assert preview_body["preview_row_count"] >= 2
    assert preview_body["change_summary"]["new_rows"] >= 1
    assert isinstance(preview_body["message"], str) and preview_body["message"]
    status, updated_body, raw = _post_file(
        "/api/reference-affaires/update-upload", "liste-affaires.xlsx", affaires_file, headers,
    )
    assert status == 200, raw[:400]
    assert updated_body["after_count"] == before_affaires + 1
    assert "mise à jour" in updated_body["message"]
    status, repeated_body, raw = _post_file(
        "/api/reference-affaires/update-upload", "liste-affaires.xlsx", affaires_file, headers,
    )
    assert status == 200, raw[:300]
    assert repeated_body["after_count"] == before_affaires + 1
    rejected_body, rejected_type = _multipart("liste.txt", b"pas un classeur", "text/plain")
    status, _rejected, raw = _http(
        "POST", "/api/reference-affaires/update-upload",
        headers=headers, body=rejected_body, content_type=rejected_type,
    )
    assert status == 400, raw[:300]
    assert _one(url, "SELECT COUNT(*) FROM reference.affaires")[0] == before_affaires + 1
    changed = _one(url, "SELECT observations, responsable FROM reference.affaires WHERE id = %s", (affaire[6],))
    assert changed[0] == "ZZ-BETA-OBS"
    assert changed[1] == affaire[7]
    survivor = _one(url, "SELECT observations, responsable FROM reference.affaires WHERE id = %s", (kept[0],))
    assert survivor[0] == kept[1] and survivor[1] == kept[2]
    assert _one(url, 'SELECT COUNT(*) FROM reference.affaires WHERE "n°affaire" = %s', ("ZZ-BETA-14D",))[0] == 1

    etudes_file = _etudes_bytes(etude[:4], "ZZ-BETA")
    status, etudes_preview, raw = _post_file(
        "/api/reference-etudes/preview-upload", "etudes.xlsx", etudes_file, headers,
    )
    assert status == 200, raw[:400]
    assert etudes_preview["preview_row_count"] >= 2
    status, etudes_body, raw = _post_file(
        "/api/reference-etudes/update-upload", "etudes.xlsx", etudes_file, headers,
    )
    assert status == 200, raw[:400]
    assert etudes_body["after_count"] == before_etudes + 1
    status, etudes_again, raw = _post_file(
        "/api/reference-etudes/update-upload", "etudes.xlsx", etudes_file, headers,
    )
    assert status == 200, raw[:300]
    assert etudes_again["after_count"] == before_etudes + 1
    invalid_book = Workbook()
    invalid_book.active.title = "sem-entete"
    status, _invalid, raw = _post_file(
        "/api/reference-etudes/update-upload", "etudes-invalido.xlsx", _workbook_bytes(invalid_book), headers,
    )
    assert status >= 400
    assert "entête" in raw.decode("utf-8", errors="replace")
    assert _one(url, "SELECT COUNT(*) FROM reference.etudes")[0] == before_etudes + 1
    pays = _one(url, "SELECT pays, ville FROM reference.etudes WHERE id = %s", (etude[5],))
    assert pays[0] == "ZZ-BETA"
    assert pays[1] == etude[6]

    dst_file = _dst_bytes(str(chrono[0]))
    status, dst_body, raw = _post_file(
        "/api/dst/import", "dst.xlsx", dst_file, headers, {"sheet_name": "ExcelMergeQuery"},
    )
    assert status == 200, raw[:400]
    assert dst_body["updated"] == 1 and dst_body["inserted"] == 1 and dst_body["skipped"] == 1
    status, dst_again, raw = _post_file(
        "/api/dst/import", "dst.xlsx", dst_file, headers, {"sheet_name": "ExcelMergeQuery"},
    )
    assert status == 200, raw[:300]
    assert dst_again["updated"] == 0 and dst_again["inserted"] == 0
    missing_chrono = Workbook()
    missing_chrono.active.title = "ExcelMergeQuery"
    missing_chrono.active.append(["Demandeur"])
    missing_chrono.active.append(["ZZ"])
    status, _bad_dst, raw = _post_file(
        "/api/dst/import", "dst-invalido.xlsx", _workbook_bytes(missing_chrono), headers,
        {"sheet_name": "ExcelMergeQuery"},
    )
    assert status == 422, raw[:300]
    assert _one(url, "SELECT COUNT(*) FROM reference.dst")[0] == before_dst + 1
    demandeur = _one(url, 'SELECT "Demandeur" FROM reference.dst WHERE "N° chrono" = %s', (chrono[0],))
    assert demandeur[0] == "ZZ-BETA"
    extra_after = _one(
        url,
        sql.SQL("SELECT {} FROM reference.dst WHERE {} = %s").format(
            sql.Identifier(extra_name), sql.Identifier("N° chrono")
        ),
        (chrono[0],),
    )[0]
    assert extra_after == extra_before

    status, qsse_body, raw = _post_file(
        "/api/qualite/qsse/refresh-live", "fnc.xlsx", _qsse_bytes(), headers,
        {"year": 2099, "replace_existing": "true"},
    )
    assert status == 409, raw[:400]
    assert "bloqué" in str((qsse_body or {}).get("detail") if isinstance(qsse_body, dict) else raw)
    status, qsse_again, raw = _post_file(
        "/api/qualite/qsse/refresh-live", "fnc.xlsx", _qsse_bytes(), headers,
        {"year": 2099, "replace_existing": "true"},
    )
    assert status == 409, raw[:300]
    stored = _one(
        url,
        "SELECT COUNT(*) FROM qsse.qsse_records WHERE source_year = %s AND title = %s",
        (2099, "Incident beta 14D"),
    )[0]
    assert stored == 0
    bad_qsse, bad_type = _multipart("notes.txt", b"texte", "text/plain")
    status, bad_body, raw = _http(
        "POST", "/api/qualite/qsse/refresh-live",
        headers=headers, body=bad_qsse, query={"year": 2099}, content_type=bad_type,
    )
    assert status == 409, raw[:300]
    assert "bloqué" in str((bad_body or {}).get("detail") if isinstance(bad_body, dict) else raw)

    status, _essai, raw = _http(
        "PUT", "/api/essais/959",
        headers=headers,
        body=json.dumps({"statut": essai_before[0]}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw[:400]

    essai_after = _one(
        url,
        """
        SELECT statut, updated_at, resultats, resultat_principal, resultat_unite, resultat_label
        FROM core.essais WHERE id = 959
        """,
    )
    assert essai_after == essai_before
    assert hashlib.md5(str(essai_after[2] or "").encode()).hexdigest() == hashlib.md5(str(essai_before[2] or "").encode()).hexdigest()

    assert _one(url, "SELECT current_database()")[0] == UPDATE_DATABASE
    assert _files(REFERENCES) == stored_references
    assert _files(QSSE_STORAGE) == stored_qsse
    uploaded = list(references.rglob("*.xlsx")) + list(qsse_dir.rglob("*.xlsx"))
    assert uploaded
    assert all(path.is_relative_to(tmp_path) for path in uploaded)


def test_rolled_back_sequence_advance_is_not_corruption(monkeypatch):
    url = activate_disposable_postgres(monkeypatch, database=UPDATE_DATABASE)
    with psycopg.connect(_raw(url)) as connection:
        before_count = connection.execute("SELECT COUNT(*) FROM core.audits").fetchone()[0]
        before_max = connection.execute("SELECT COALESCE(MAX(id), 0) FROM core.audits").fetchone()[0]
        connection.execute("SELECT nextval(pg_get_serial_sequence('core.audits', 'id'))")
        connection.rollback()
    with psycopg.connect(_raw(url)) as connection:
        after_count = connection.execute("SELECT COUNT(*) FROM core.audits").fetchone()[0]
        qualified = connection.execute(
            "SELECT pg_get_serial_sequence('core.audits', 'id')"
        ).fetchone()[0]
        last_value, is_called = connection.execute(
            f"SELECT last_value, is_called FROM {qualified}"
        ).fetchone()
    assert after_count == before_count
    assert is_called is True
    assert last_value >= before_max
    assert after_count == before_count


def test_tests_cannot_use_persistent_databases_or_operational_files(monkeypatch):
    activate_disposable_postgres(monkeypatch)
    with pytest.raises(PostgresAccessError):
        assert_test_input_file(BACKEND / "data" / "affaires.db")
    with pytest.raises(PostgresAccessError):
        assert_test_input_file(REFERENCES / "affaires" / "liste.xlsx")
    monkeypatch.setenv("RALAB_TEST_DATABASE_URL", preserved_test_url())
    with pytest.raises(PostgresAccessError):
        database_url("test")
    before = (BACKEND / "data" / "security.db").read_bytes()
    with pytest.raises(PostgresAccessError, match="SQLite"):
        connect_db(BACKEND / "data" / "security.db")
    monkeypatch.setenv("RALAB_DB_ENGINE", "sqlite")
    with pytest.raises(PostgresAccessError, match="postgres"):
        connect_db(BACKEND / "data" / "security.db")
    assert (BACKEND / "data" / "security.db").read_bytes() == before
