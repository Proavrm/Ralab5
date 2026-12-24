"""Dépôt documentaire FTP. Fichiers et bases isolés uniquement."""
from __future__ import annotations

import hashlib
import io
import os
import threading
from pathlib import Path

import psycopg
import pytest

from api.referentiel_ftp import ensure_ftp
from app.services import ftp_document_depot as depot
from app.services.ftp_document_depot import FtpDocumentError, FtpStorageError
from fastapi import HTTPException
from tests.test_referentiel_ftp import _alembic, _drop, _native, _recreate

DATABASE = "ralab5_beta_tmp_ftp_documents"


def _pdf(body: bytes = b"FTP-essai") -> bytes:
    return b"%PDF-1.4\n" + body + b"\n%%EOF\n"


def _upgrade_ftp(url: str) -> None:
    completed = _alembic(url, "upgrade", "0022_ftp_organisations_sites")
    if completed.returncode != 0:
        raise AssertionError((completed.stderr or "") + (completed.stdout or ""))


@pytest.fixture(scope="module")
def database_url(tmp_path_factory):
    url = _recreate(DATABASE)
    try:
        _upgrade_ftp(url)
        yield url
    finally:
        _drop(DATABASE)


@pytest.fixture()
def root(tmp_path):
    return tmp_path / "storage"


def _deposit(url, root, content: bytes, name: str, **metadata):
    with psycopg.connect(_native(url)) as connection:
        return depot.complete_deposit(connection, root, io.BytesIO(content), name, "marco@nge.fr", metadata)


def test_valid_pdf_is_stored_by_hash_not_by_name(database_url, root):
    content = _pdf(b"valide")
    result = _deposit(database_url, root, content, "fiche originale.pdf", origine="interne", confidentialite="interne")
    digest = hashlib.sha256(content).hexdigest()
    assert result["issue"] == "cree"
    assert result["revision"]["empreinte_sha256"] == digest
    assert result["revision"]["nom_original"] == "fiche originale.pdf"
    assert result["revision"]["type_mime"] == "application/pdf"
    assert result["revision"]["taille_octets"] == len(content)
    stored = root / "referentiel" / "ftp" / "originals" / digest[:2] / f"{digest}.pdf"
    assert stored.read_bytes() == content
    assert "fiche originale" not in str(stored)


def test_empty_invalid_and_foreign_format_are_refused(database_url, root):
    with psycopg.connect(_native(database_url)) as connection:
        before = connection.execute("SELECT count(*) FROM referentiel.document").fetchone()[0]
        with pytest.raises(FtpDocumentError, match="vide"):
            depot.spool(root, io.BytesIO(b""), "vide.pdf")
        with pytest.raises(FtpDocumentError, match="invalide"):
            depot.spool(root, io.BytesIO(b"%PDF-"), "coupe.pdf")
        with pytest.raises(FtpDocumentError, match="Format"):
            depot.spool(root, io.BytesIO(_pdf()), "note.txt")
        assert connection.execute("SELECT count(*) FROM referentiel.document").fetchone()[0] == before


def test_size_limit_uses_the_project_ceiling(root, monkeypatch):
    monkeypatch.setattr(depot, "MAX_PDF_BYTES", 32)
    with pytest.raises(FtpDocumentError, match="volumineux"):
        depot.spool(root, io.BytesIO(_pdf(b"x" * 80)), "gros.pdf")


def test_same_bytes_with_another_name_reuse_the_file(database_url, root):
    content = _pdf(b"identique")
    first = _deposit(database_url, root, content, "a.pdf")
    second = _deposit(database_url, root, content, "b.pdf")
    digest = first["revision"]["empreinte_sha256"]
    folder = root / "referentiel" / "ftp" / "originals" / digest[:2]
    assert second["issue"] == "connu"
    assert second["meme_nom"] is False
    assert second["reprise"] is True
    assert list(folder.glob("*.pdf")) == [folder / f"{digest}.pdf"]


def test_same_name_with_other_bytes_is_a_new_revision(database_url, root):
    first = _deposit(database_url, root, _pdf(b"un"), "meme.pdf", titre="Dossier")
    second = _deposit(
        database_url, root, _pdf(b"deux"), "meme.pdf",
        document_id=first["document"]["id"], origine="externe",
    )
    assert second["issue"] == "revision"
    assert second["revision"]["numero"] == 2
    assert first["revision"]["empreinte_sha256"] != second["revision"]["empreinte_sha256"]
    with psycopg.connect(_native(database_url)) as connection:
        path, item = depot.read_original(connection, root, first["revision"]["id"])
    assert path.read_bytes().startswith(b"%PDF-")
    assert item["revision"]["nom_original"] == "meme.pdf"


def test_concurrent_deposits_keep_one_row_and_one_file(database_url, root):
    content = _pdf(b"course")
    barrier = threading.Barrier(2)
    results = []

    def worker():
        barrier.wait()
        results.append(_deposit(database_url, root, content, "course.pdf"))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    digest = hashlib.sha256(content).hexdigest()
    assert sorted(item["issue"] for item in results) == ["connu", "cree"]
    with psycopg.connect(_native(database_url)) as connection:
        count = connection.execute(
            "SELECT count(*) FROM referentiel.revision_documentaire WHERE empreinte_sha256 = %s",
            (digest,),
        ).fetchone()[0]
    assert count == 1
    assert (root / "referentiel" / "ftp" / "originals" / digest[:2] / f"{digest}.pdf").is_file()


def test_rollback_removes_the_unreferenced_part(database_url, root):
    content = _pdf(b"annule")
    with psycopg.connect(_native(database_url)) as connection:
        stored = depot.spool(root, io.BytesIO(content), "annule.pdf")
        depot.register(connection, stored, "marco@nge.fr", {}, root)
        connection.rollback()
        depot.discard_unreferenced(connection, root, stored["empreinte_sha256"], stored["temporaire"])
        left = connection.execute(
            "SELECT count(*) FROM referentiel.revision_documentaire WHERE empreinte_sha256 = %s",
            (stored["empreinte_sha256"],),
        ).fetchone()[0]
    assert left == 0
    incoming = root / "referentiel" / "ftp" / "incoming"
    assert not (incoming / f"{stored['empreinte_sha256']}.part").exists()
    assert not (incoming / stored["temporaire"]).exists()


def test_each_deposit_keeps_a_private_file_until_the_lock(root):
    content = _pdf(b"prive")
    first = depot.spool(root, io.BytesIO(content), "un.pdf")
    second = depot.spool(root, io.BytesIO(content), "deux.pdf")
    digest = first["empreinte_sha256"]
    assert first["temporaire"] != second["temporaire"]
    assert first["temporaire"].endswith(".upload")
    incoming = root / "referentiel" / "ftp" / "incoming"
    assert (incoming / first["temporaire"]).is_file()
    assert (incoming / second["temporaire"]).is_file()
    assert not (incoming / f"{digest}.part").exists()


def test_discard_does_not_delete_a_part_owned_by_another_attempt(database_url, root):
    content = _pdf(b"proprietaire")
    first = depot.spool(root, io.BytesIO(content), "un.pdf")
    second = depot.spool(root, io.BytesIO(content), "deux.pdf")
    depot.claim_part(root, first["empreinte_sha256"], first["temporaire"])
    owner = root / "referentiel" / "ftp" / "incoming" / f"{first['empreinte_sha256']}.owner"
    owner.write_text(Path(second["temporaire"]).stem, encoding="ascii")
    with psycopg.connect(_native(database_url)) as connection:
        depot.discard_unreferenced(connection, root, first["empreinte_sha256"], first["temporaire"])
    part = root / "referentiel" / "ftp" / "incoming" / f"{first['empreinte_sha256']}.part"
    assert part.is_file()
    with psycopg.connect(_native(database_url)) as connection:
        depot.discard_unreferenced(connection, root, second["empreinte_sha256"], second["temporaire"])
    assert not part.exists()


def test_physical_write_failure_keeps_the_part_for_repair(database_url, root, monkeypatch):
    content = _pdf(b"reprise-disque")
    real = os.replace
    calls = {"n": 0}

    def replace(source, target):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disque")
        return real(source, target)

    monkeypatch.setattr(depot.os, "replace", replace)
    with psycopg.connect(_native(database_url)) as connection:
        with pytest.raises(FtpStorageError, match="écriture"):
            depot.complete_deposit(connection, root, io.BytesIO(content), "disque.pdf", "marco@nge.fr", {})
    digest = hashlib.sha256(content).hexdigest()
    monkeypatch.undo()
    with psycopg.connect(_native(database_url)) as connection:
        report = depot.reconcile(connection, root)
    assert f"referentiel/ftp/originals/{digest[:2]}/{digest}.pdf" in report["reprises"]
    assert (root / "referentiel" / "ftp" / "originals" / digest[:2] / f"{digest}.pdf").is_file()


def test_invalid_storage_paths_and_orphans(database_url, root):
    with pytest.raises(FtpDocumentError, match="invalide"):
        depot.absolute_original(root, "../secrets.pdf")
    with pytest.raises(FtpDocumentError, match="invalide"):
        depot.absolute_original(root, "referentiel/ftp/incoming/x.pdf")
    digest = "ab" + ("c" * 62)
    orphan = root / "referentiel" / "ftp" / "originals" / "ab" / f"{digest}.pdf"
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(_pdf(b"orphelin"))
    with psycopg.connect(_native(database_url)) as connection:
        report = depot.reconcile(connection, root)
    assert not orphan.exists()
    assert report["orphelins_retires"]


def test_unauthorized_and_confidential_access_are_refused():
    anonymous = {"cells": []}
    viewer = {"cells": [{"module_code": "referentiel_ftp", "action_code": "view", "allowed": True}]}
    validator = {"cells": [
        {"module_code": "referentiel_ftp", "action_code": "view", "allowed": True},
        {"module_code": "referentiel_ftp", "action_code": "validate", "allowed": True},
    ]}
    with pytest.raises(HTTPException) as denied:
        ensure_ftp(anonymous, "create")
    assert denied.value.status_code == 403
    with pytest.raises(HTTPException) as secret:
        ensure_ftp(viewer, "view", "confidentiel")
    assert secret.value.status_code == 403
    ensure_ftp(validator, "view", "confidentiel")


def test_alias_row_keeps_ftp_dates_native():
    from datetime import date, datetime, timezone

    from app.services.temporal_socle import alias_row

    stamp = datetime(2026, 12, 21, 10, 34, tzinfo=timezone.utc)
    _columns, values = alias_row(
        ["date_depot", "date_emission", "date_debut_prevue"],
        (stamp, date(2026, 1, 2), date(2026, 3, 4)),
    )
    assert values[0] is stamp
    assert values[1] == date(2026, 1, 2)
    assert values[2] == "2026-03-04"


def test_domain_connection_accepts_the_native_placeholders(database_url, root):
    from app.core.domain_connection import PostgresDomainConnection, translate_sql

    translated, _ = translate_sql("SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)")
    assert translated == "SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)"
    like_sql, _ = translate_sql("SELECT id FROM interventions WHERE type_intervention LIKE '%note%'")
    assert "LIKE '%%note%%'" in like_sql
    with psycopg.connect(_native(database_url)) as raw:
        connection = PostgresDomainConnection(raw, rollback_on_success=False, domain="core")
        result = depot.complete_deposit(
            connection, root, io.BytesIO(_pdf(b"domaine")), "fiche domaine.pdf", "marco@nge.fr", {},
        )
        listed = depot.list_documents(connection)
        history = depot.list_history(connection)
        raw.commit()
    assert result["issue"] == "cree"
    assert result["revision"]["nom_original"] == "fiche domaine.pdf"
    assert "T" in result["revision"]["date_depot"]
    current = next(item for item in listed if item["revision"]["id"] == result["revision"]["id"])
    assert current["revision"]["date_depot"] == result["revision"]["date_depot"]
    assert any(item["survenu_le"] for item in history)
