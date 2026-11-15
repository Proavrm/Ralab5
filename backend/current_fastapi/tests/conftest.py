from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def db_path(monkeypatch, tmp_path):
    """Base PostgreSQL vazia, com transação revertida no fecho do teste."""
    from tests.postgres_isolation import bound_empty_core

    path = tmp_path / "unused-sqlite-marker"
    monkeypatch.setenv("RALAB5_METROLOGY_STORAGE", str(tmp_path / "storage"))
    monkeypatch.setenv("RALAB_NORMES_DEPOT", str(tmp_path / "depot"))
    with bound_empty_core(monkeypatch):
        yield path


def pytest_sessionstart(session) -> None:
    try:
        from tests.postgres_isolation import drop_campaign_databases

        drop_campaign_databases()
    except Exception:
        return


def pytest_sessionfinish(session, exitstatus) -> None:
    try:
        from tests.postgres_isolation import drop_campaign_databases

        drop_campaign_databases()
    except Exception:
        return
