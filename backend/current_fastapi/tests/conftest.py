from __future__ import annotations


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
