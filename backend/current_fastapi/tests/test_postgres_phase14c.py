"""Atualizações permanentes Affaires, Études, DST e FNC/QSSE em PostgreSQL.

As escritas ficam numa base ralab5_beta_tmp_14c e são revertidas.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import psycopg
from openpyxl import Workbook

from app.core.domain_connection import open_domain, use_bound_connection
from app.core.postgres_engine import get_engine
from app.services.dst_import_service import DstImportService
from app.services.qsse_import_service import QsseImportService, WorkbookSource
from app.services.reference_sources_service import ReferenceSourcesService
from tests.test_postgres_operational import BACKEND, _postgres

TARGET = "ralab5_beta_tmp_14c"


def _env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _admin_url(database: str) -> str:
    values = _env()
    return (
        f"postgresql://{values['POSTGRES_SUPERUSER']}:{values['POSTGRES_SUPER_PASSWORD']}"
        f"@{values['POSTGRES_HOST']}:{values['POSTGRES_PORT']}/{database}"
    )


def _ensure_tmp() -> None:
    with psycopg.connect(_admin_url("postgres"), autocommit=True) as connection:
        sessions = connection.execute(
            "SELECT COUNT(*) FROM pg_stat_activity WHERE datname = 'ralab5_beta_test'"
        ).fetchone()[0]
        if sessions:
            raise RuntimeError("ralab5_beta_test tem sessões; a cópia foi interrompida")
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (TARGET,)
        ).fetchone()
        if not exists:
            connection.execute(f'CREATE DATABASE "{TARGET}" WITH TEMPLATE ralab5_beta_test OWNER ralab5_beta')


def _use_tmp(monkeypatch) -> str:
    _postgres(monkeypatch)
    _ensure_tmp()
    current = os.environ["RALAB_TEST_DATABASE_URL"]
    if "ralab5_beta_test" not in current:
        raise RuntimeError("a URL de teste não aponta para ralab5_beta_test")
    monkeypatch.setenv("RALAB_TEST_DATABASE_URL", current.replace("ralab5_beta_test", TARGET, 1))
    get_engine.cache_clear()
    return os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)


def _row(url: str, sql: str, params=()):
    with psycopg.connect(url) as connection:
        connection.execute("SET default_transaction_read_only = on")
        return connection.execute(sql, params).fetchone()


def _affaires_book(path: Path, sample: tuple, observations: str) -> None:
    book = Workbook()
    book.active.title = "ignore-1"
    book.create_sheet("ignore-2")
    sheet = book.create_sheet(str(sample[4] or "Agence"))
    sheet.append(["N°Affaire", "Code Agence", "Libellé", "Titulaire", "Observations"])
    sheet.append([sample[0], sample[1], sample[2], sample[3], observations])
    sheet.append(["ZZ-BETA-14C", "SP", "Ligne beta", "ZZ", "nouvelle"])
    sheet.append(["", "", "", "", ""])
    book.save(path)


def _etudes_book(path: Path, sample: tuple, pays: str) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Tableau"
    sheet.append(["N° Affaire", "Direction", "Filiale", "Nom affaire", "Pays"])
    sheet.append([sample[0], sample[1], sample[2], sample[3], pays])
    sheet.append(["ZZ-BETA-14C", "ZZ", "ZZ", "Etude beta", "FR"])
    book.save(path)


def test_permanent_updates_stay_on_postgres(monkeypatch, tmp_path):
    url = _use_tmp(monkeypatch)

    def refuse_sqlite(*_args, **_kwargs):
        raise AssertionError("SQLite foi aberto durante uma atualização PostgreSQL")

    monkeypatch.setattr(sqlite3, "connect", refuse_sqlite)
    affaire = _row(
        url,
        """
        SELECT "n°affaire", code_agence, "libellé", titulaire, source_sheet, observations, id
        FROM reference.affaires
        WHERE COALESCE("n°affaire", '') <> '' AND COALESCE(code_agence, '') <> ''
        LIMIT 1
        """,
    )
    etude = _row(
        url,
        """
        SELECT "nAffaire", direction, filiale, "nomAffaire", pays, id
        FROM reference.etudes
        WHERE COALESCE("nAffaire", '') <> ''
        LIMIT 1
        """,
    )
    chrono = _row(url, 'SELECT "N° chrono", "Demandeur" FROM reference.dst WHERE "N° chrono" IS NOT NULL LIMIT 1')
    assert affaire and etude and chrono
    before_affaires = _row(url, "SELECT COUNT(*) FROM reference.affaires")[0]
    before_etudes = _row(url, "SELECT COUNT(*) FROM reference.etudes")[0]
    before_dst = _row(url, "SELECT COUNT(*) FROM reference.dst")[0]
    kept = _row(
        url,
        """
        SELECT id, observations FROM reference.affaires
        WHERE id <> %s
        LIMIT 1
        """,
        (affaire[6],),
    )

    reference = open_domain("reference", BACKEND / "data" / "affaires.db", rollback=True)
    try:
        with use_bound_connection(reference):
            service = ReferenceSourcesService()
            affaires_file = tmp_path / "liste-affaires.xlsx"
            _affaires_book(affaires_file, affaire[:5], "ZZ-BETA-OBS")
            updated = service.apply_update("affaires", affaires_file)
            assert updated["after_count"] == before_affaires + 1
            changed = reference.execute(
                'SELECT observations FROM affaires WHERE id = ?', (affaire[6],)
            ).fetchone()
            assert changed["observations"] == "ZZ-BETA-OBS"
            inserted = reference.execute(
                'SELECT COUNT(*) FROM affaires WHERE "n°affaire" = ?', ("ZZ-BETA-14C",)
            ).fetchone()
            assert int(inserted[0]) == 1
            repeated = service.apply_update("affaires", affaires_file)
            assert repeated["after_count"] == updated["after_count"]
            survivor = reference.execute(
                "SELECT observations FROM affaires WHERE id = ?", (kept[0],)
            ).fetchone()
            assert survivor["observations"] == kept[1]

            incomplete = tmp_path / "affaires-incompleto.xlsx"
            book = Workbook()
            book.active.title = "sem-entete"
            book.save(incomplete)
            untouched = service.apply_update("affaires", incomplete)
            assert untouched["after_count"] == repeated["after_count"]

            etudes_file = tmp_path / "etudes.xlsx"
            _etudes_book(etudes_file, etude[:4], "ZZ-BETA")
            etudes = service.apply_update("etudes", etudes_file)
            assert etudes["after_count"] == before_etudes + 1
            pays = reference.execute('SELECT pays FROM etudes WHERE id = ?', (etude[5],)).fetchone()
            assert pays["pays"] == "ZZ-BETA"
            again = service.apply_update("etudes", etudes_file)
            assert again["after_count"] == etudes["after_count"]

            invalid = tmp_path / "etudes-invalido.xlsx"
            Workbook().save(invalid)
            try:
                service.apply_update("etudes", invalid)
            except ValueError as exc:
                assert "entête" in str(exc)
            else:
                raise AssertionError("um ficheiro de estudos sem cabeçalho foi aceite")

            dst_file = tmp_path / "dst.xlsx"
            dst_book = Workbook()
            dst_book.active.title = "ExcelMergeQuery"
            dst_book.active.append(["N° chrono", "Demandeur"])
            dst_book.active.append([chrono[0], "ZZ-BETA"])
            dst_book.active.append(["ZZ-BETA-14C", "Nouveau"])
            dst_book.active.append(["", "sem chrono"])
            dst_book.save(dst_file)
            first = DstImportService().import_excel(dst_file)
            assert first.updated == 1 and first.inserted == 1 and first.skipped == 1
            assert reference.execute("SELECT COUNT(*) FROM dst").fetchone()[0] == before_dst + 1
            demandeur = reference.execute(
                'SELECT "Demandeur" FROM dst WHERE "N° chrono" = ?', (chrono[0],)
            ).fetchone()
            assert demandeur["Demandeur"] == "ZZ-BETA"
            second = DstImportService().import_excel(dst_file)
            assert second.updated == 0 and second.inserted == 0
            assert reference.execute("SELECT COUNT(*) FROM dst").fetchone()[0] == before_dst + 1
            bad = tmp_path / "dst-invalido.xlsx"
            bad_book = Workbook()
            bad_book.active.title = "ExcelMergeQuery"
            bad_book.active.append(["Demandeur"])
            bad_book.active.append(["ZZ"])
            bad_book.save(bad)
            try:
                DstImportService().import_excel(bad)
            except ValueError as exc:
                assert "N° chrono" in str(exc)
            else:
                raise AssertionError("um DST sem N° chrono foi aceite")
    finally:
        reference.close()
        get_engine.cache_clear()

    qsse_file = tmp_path / "fnc.xlsx"
    qsse_book = Workbook()
    sheet = qsse_book.active
    sheet.title = "Registre FNC"
    sheet["A2"] = "Titre"
    sheet["B2"] = "Agence"
    sheet["A3"] = "Incident beta 14C"
    sheet["B3"] = "ZZ"
    qsse_book.save(qsse_file)
    qsse = open_domain("qsse", BACKEND / "data" / "qsse.db", rollback=True)
    try:
        with use_bound_connection(qsse):
            summary = QsseImportService().import_sources([
                WorkbookSource(path=qsse_file, source_year=2099, source_mode="live")
            ], replace_existing=True)
            assert summary["inserted_count"] == 1
            repeated = QsseImportService().import_sources([
                WorkbookSource(path=qsse_file, source_year=2099, source_mode="live")
            ], replace_existing=True)
            assert repeated["inserted_count"] == 1
            stored = qsse.execute(
                "SELECT COUNT(*) FROM qsse_records WHERE source_year = ? AND title = ?",
                (2099, "Incident beta 14C"),
            ).fetchone()
            assert int(stored[0]) == 1
    finally:
        qsse.close()
        get_engine.cache_clear()

    assert _row(url, "SELECT COUNT(*) FROM reference.affaires")[0] == before_affaires
    assert _row(url, "SELECT COUNT(*) FROM reference.etudes")[0] == before_etudes
    assert _row(url, "SELECT COUNT(*) FROM reference.dst")[0] == before_dst
    assert _row(url, "SELECT current_database()")[0] == TARGET
