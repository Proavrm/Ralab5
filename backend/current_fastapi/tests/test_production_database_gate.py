"""A produção só aceita a base ralab5. Não abre ligações."""
from __future__ import annotations

import pytest

from app.core.db_engine import PostgresAccessError
from app.core.domain_connection import accept_postgres_database


def test_production_accepts_only_ralab5(monkeypatch):
    monkeypatch.delenv("RALAB_ALLOW_DEV_DATABASE", raising=False)
    accept_postgres_database("ralab5", "production")
    with pytest.raises(PostgresAccessError):
        accept_postgres_database("ralab5_beta", "production")
    with pytest.raises(PostgresAccessError):
        accept_postgres_database("ralab5_beta_test", "production")


def test_production_refuses_the_dev_escape(monkeypatch):
    monkeypatch.setenv("RALAB_ALLOW_DEV_DATABASE", "1")
    with pytest.raises(PostgresAccessError):
        accept_postgres_database("ralab5", "production")


def test_development_rule_stays(monkeypatch):
    monkeypatch.delenv("RALAB_ALLOW_DEV_DATABASE", raising=False)
    accept_postgres_database("ralab5_beta_test", "development")
    accept_postgres_database("ralab5_beta_tmp_suite", "development")
    with pytest.raises(PostgresAccessError):
        accept_postgres_database("ralab5_beta", "development")
    monkeypatch.setenv("RALAB_ALLOW_DEV_DATABASE", "1")
    accept_postgres_database("ralab5_beta", "development")
