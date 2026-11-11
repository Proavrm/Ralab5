"""Régions orga (ARS) et agences (RA, AUV) — référentiel en base."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.core.database import get_db_path

ORG_DDL = """
CREATE TABLE IF NOT EXISTS org_regions (
    code TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    actif INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS agences (
    code TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    region_code TEXT NOT NULL,
    actif INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (region_code) REFERENCES org_regions(code)
);
"""

DEFAULT_ORG_REGIONS = [
    ("ARS", "Auvergne-Rhône-Saône"),
]

DEFAULT_AGENCES = [
    ("RA", "Rhône-Ain", "ARS"),
    ("AUV", "Auvergne", "ARS"),
]

DEFAULT_LAB_AGENCE = {
    "SP": "RA",
    "PDC": "AUV",
}


@dataclass(slots=True)
class OrgRegionRecord:
    code: str
    label: str
    actif: bool = True


@dataclass(slots=True)
class AgenceRecord:
    code: str
    label: str
    region_code: str
    actif: bool = True


class OrgRepository:
    def __init__(self, db_path=None):
        self.db_path = db_path or get_db_path()

    def _connect(self):
        from app.core.domain_connection import bound_connection, open_domain

        bound = bound_connection()
        if bound is not None and getattr(bound, "domain", None) == "core":
            return bound
        return open_domain("core", self.db_path)

    def ensure_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(ORG_DDL)

    def seed_defaults(self, conn: sqlite3.Connection) -> None:
        """Seed initial orga — n'écrase pas les libellés déjà configurés en Admin."""
        for code, label in DEFAULT_ORG_REGIONS:
            conn.execute(
                """
                INSERT INTO org_regions (code, label, actif)
                VALUES (?, ?, 1)
                ON CONFLICT(code) DO NOTHING
                """,
                (code, label),
            )
        for code, label, region_code in DEFAULT_AGENCES:
            conn.execute(
                """
                INSERT INTO agences (code, label, region_code, actif)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(code) DO NOTHING
                """,
                (code, label, region_code),
            )
        for lab_code, agence_code in DEFAULT_LAB_AGENCE.items():
            conn.execute(
                """
                UPDATE laboratoires
                SET
                    agence_code = ?,
                    region = CASE WHEN trim(COALESCE(region, '')) = '' THEN 'ARS' ELSE region END
                WHERE upper(code) = ?
                  AND trim(COALESCE(agence_code, '')) = ''
                """,
                (agence_code, lab_code.upper()),
            )

    def list_regions(self, active_only: bool = False) -> list[OrgRegionRecord]:
        clause = " WHERE actif = 1" if active_only else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT code, label, actif FROM org_regions{clause} ORDER BY code"
            ).fetchall()
        return [OrgRegionRecord(code=r["code"], label=r["label"], actif=bool(r["actif"])) for r in rows]

    def list_agences(self, active_only: bool = False, region_code: str | None = None) -> list[AgenceRecord]:
        clauses: list[str] = []
        params: list[str] = []
        if active_only:
            clauses.append("actif = 1")
        if region_code:
            clauses.append("upper(region_code) = ?")
            params.append(str(region_code).strip().upper())
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT code, label, region_code, actif FROM agences{where} ORDER BY code",
                params,
            ).fetchall()
        return [
            AgenceRecord(
                code=r["code"],
                label=r["label"],
                region_code=r["region_code"],
                actif=bool(r["actif"]),
            )
            for r in rows
        ]

    def get_region(self, code: str) -> OrgRegionRecord | None:
        key = str(code or "").strip().upper()
        if not key:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT code, label, actif FROM org_regions WHERE upper(code) = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        return OrgRegionRecord(code=row["code"], label=row["label"], actif=bool(row["actif"]))

    def get_agence(self, code: str) -> AgenceRecord | None:
        key = str(code or "").strip().upper()
        if not key:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT code, label, region_code, actif FROM agences WHERE upper(code) = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        return AgenceRecord(
            code=row["code"],
            label=row["label"],
            region_code=row["region_code"],
            actif=bool(row["actif"]),
        )

    def upsert_region(self, code: str, label: str, actif: bool = True) -> OrgRegionRecord:
        key = str(code or "").strip().upper()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO org_regions (code, label, actif)
                VALUES (?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    label = excluded.label,
                    actif = excluded.actif
                """,
                (key, str(label or "").strip(), 1 if actif else 0),
            )
            conn.commit()
        record = self.get_region(key)
        if record is None:
            raise LookupError(f"Région {key} introuvable")
        return record

    def upsert_agence(
        self,
        code: str,
        label: str,
        region_code: str,
        actif: bool = True,
    ) -> AgenceRecord:
        key = str(code or "").strip().upper()
        region = str(region_code or "").strip().upper()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agences (code, label, region_code, actif)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    label = excluded.label,
                    region_code = excluded.region_code,
                    actif = excluded.actif
                """,
                (key, str(label or "").strip(), region, 1 if actif else 0),
            )
            conn.commit()
        record = self.get_agence(key)
        if record is None:
            raise LookupError(f"Agence {key} introuvable")
        return record

    def rename_agence(self, old_code: str, new_code: str, security_db_path: Path | None = None) -> dict:
        old = str(old_code or "").strip().upper()
        new = str(new_code or "").strip().upper()
        if not old:
            raise ValueError("Code actuel requis.")
        if not new:
            raise ValueError("Nouveau code requis.")
        if old == new:
            raise ValueError("Le nouveau code est identique à l'actuel.")
        if not re.fullmatch(r"[A-Z0-9_]{2,12}", new):
            raise ValueError("Code invalide (2–12 caractères alphanumériques).")
        if self.get_agence(old) is None:
            raise LookupError(f"Agence {old} introuvable.")
        if self.get_agence(new) is not None:
            raise ValueError(f"Le code {new} est déjà utilisé.")

        stats: dict[str, int] = {}
        with self._connect() as conn:
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
                table = str(row[0])
                if table.startswith("sqlite_"):
                    continue
                columns = [info[1] for info in conn.execute(f"PRAGMA table_info({table})")]
                if "agence_code" not in columns:
                    continue
                cur = conn.execute(
                    f"UPDATE {table} SET agence_code = ? WHERE upper(trim(agence_code)) = ?",
                    (new, old),
                )
                stats[f"{table}.agence_code"] = cur.rowcount
            cur = conn.execute(
                "UPDATE agences SET code = ? WHERE upper(code) = ?",
                (new, old),
            )
            stats["agences"] = cur.rowcount
            conn.commit()

        stats["users.service_code"] = _rename_security_service_code(old, new, security_db_path)
        record = self.get_agence(new)
        if record is None:
            raise LookupError(f"Renommage échoué pour {old} → {new}")
        return {"old_code": old, "new_code": new, "stats": stats, "agence": record}


def _rename_security_service_code(old: str, new: str, security_db_path: Path | None) -> int:
    if security_db_path is None:
        from app.repositories.security_repository import SecurityRepository

        security_db_path = SecurityRepository().db_path
    from app.core.db_engine import selected_engine
    from app.core.domain_connection import open_domain

    if selected_engine() == "sqlite" and not security_db_path.exists():
        return 0

    updated = 0
    with open_domain("security", security_db_path) as conn:
        tables = [
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if not str(row[0]).startswith("sqlite_")
        ]
        for table in tables:
            columns = [info[1] for info in conn.execute(f"PRAGMA table_info({table})")]
            if "service_code" not in columns:
                continue
            cur = conn.execute(
                f"UPDATE {table} SET service_code = ? WHERE upper(trim(service_code)) = ?",
                (new, old),
            )
            updated += cur.rowcount
        conn.commit()
    return updated
