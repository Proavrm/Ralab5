"""
app/services/dst_import_service.py
Importação de Excel DST → SQLite.
Reutilizado directamente do RALab2 sem alterações.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd


@dataclass(slots=True)
class DstImportResult:
    inserted:      int  = 0
    updated:       int  = 0
    skipped:       int  = 0
    total_rows:    int  = 0
    sheet_name:    str  = "ExcelMergeQuery"
    db_created:    bool = False
    table_created: bool = False


class DstImportService:
    def __init__(self, db_path: str | Path | None = None, table_name: str = "dst") -> None:
        self.db_path = Path(db_path) if db_path else self._default_db_path()
        self.table_name = table_name

    def _default_db_path(self) -> Path:
        return Path(__file__).resolve().parents[2] / "data" / "dst.db"

    def import_excel(self, excel_path: str | Path, sheet_name: str = "ExcelMergeQuery") -> DstImportResult:
        from app.core.db_engine import selected_engine

        excel_path = Path(excel_path)
        if selected_engine() == "postgres":
            return self._import_excel_postgres(excel_path, sheet_name)
        return self._import_excel_sqlite(excel_path, sheet_name)

    def _import_excel_postgres(self, excel_path: Path, sheet_name: str) -> DstImportResult:
        from app.core.database import connect_domain
        from app.core.domain_connection import (
            assert_connection_is_disposable,
            assert_test_input_file,
            relation_exists,
        )

        if not excel_path.exists():
            raise FileNotFoundError(f"Fichier Excel introuvable : {excel_path}")
        assert_test_input_file(excel_path)
        frame = self._normalize_df(pd.read_excel(excel_path, sheet_name=sheet_name))
        if "N° chrono" not in frame.columns:
            raise ValueError("La colonne 'N° chrono' est absente du fichier Excel.")

        result = DstImportResult(total_rows=len(frame), sheet_name=sheet_name)
        with connect_domain("reference", self.db_path) as conn:
            assert_connection_is_disposable(conn)
            if not relation_exists(conn, self.table_name):
                raise ValueError("A tabela DST não existe nesta base PostgreSQL.")
            columns = [
                name for name in self._column_names(conn)
                if name.lower() != "id"
            ]
            if "N° chrono" not in columns:
                raise ValueError("A coluna 'N° chrono' não existe na tabela DST.")
            existing = self._existing_rows(conn, columns)
            for _, row in frame.iterrows():
                chrono = self._norm_cell(row.get("N° chrono"))
                if not chrono:
                    result.skipped += 1
                    continue
                payload = {
                    column: self._norm_cell(row[column])
                    for column in columns
                    if column in row.index
                }
                current = existing.get(str(chrono))
                if current is None:
                    new_id = self._insert(conn, payload)
                    result.inserted += 1
                    if new_id:
                        existing[str(chrono)] = {"id": new_id, **payload}
                    continue
                changed = {
                    column: value
                    for column, value in payload.items()
                    if self._cell_changed(current.get(column), value)
                }
                if not changed:
                    continue
                self._update(conn, int(current["id"]), changed)
                result.updated += 1
                current.update(changed)
        return result

    def _import_excel_sqlite(self, excel_path: Path, sheet_name: str) -> DstImportResult:
        if not excel_path.exists():
            raise FileNotFoundError(f"Fichier Excel introuvable : {excel_path}")

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        df = pd.read_excel(excel_path, sheet_name=sheet_name)
        df = self._normalize_df(df)

        if "N° chrono" not in df.columns:
            raise ValueError("La colonne 'N° chrono' est absente du fichier Excel.")

        result = DstImportResult(total_rows=len(df), sheet_name=sheet_name)
        result.db_created = not self.db_path.exists()

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row

            if not self._table_exists(conn):
                self._create_table(conn, df)
                result.table_created = True

            self._ensure_columns(conn, df)
            db_columns  = self._get_columns(conn)
            existing    = self._get_existing_by_chrono(conn)

            for _, row in df.iterrows():
                chrono = self._norm_cell(row.get("N° chrono"))
                if not chrono:
                    result.skipped += 1
                    continue

                payload = {col: self._norm_cell(row[col]) for col in db_columns if col in row.index}

                if chrono in existing:
                    self._update(conn, existing[chrono], payload)
                    result.updated += 1
                else:
                    new_id = self._insert(conn, payload)
                    result.inserted += 1
                    if new_id:
                        existing[chrono] = new_id

            conn.commit()

        return result

    # ── helpers ────────────────────────────────
    def _table_exists(self, conn: sqlite3.Connection) -> bool:
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (self.table_name,),
        )
        return cur.fetchone() is not None

    def _create_table(self, conn: sqlite3.Connection, df: pd.DataFrame) -> None:
        cols_sql = ['"id" INTEGER PRIMARY KEY AUTOINCREMENT']
        for col in df.columns:
            name = str(col).strip()
            if name and name.lower() != "id":
                cols_sql.append(f'{self._q(name)} TEXT')
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {self._q(self.table_name)} ({', '.join(cols_sql)})"
        )

    def _ensure_columns(self, conn: sqlite3.Connection, df: pd.DataFrame) -> None:
        existing = set(self._get_columns(conn))
        for col in df.columns:
            name = str(col).strip()
            if name and name.lower() != "id" and name not in existing:
                conn.execute(
                    f"ALTER TABLE {self._q(self.table_name)} ADD COLUMN {self._q(name)} TEXT"
                )

    def _get_columns(self, conn: sqlite3.Connection) -> list[str]:
        return [name for name in self._column_names(conn) if name != "id"]

    def _column_names(self, conn) -> list[str]:
        cur = conn.execute(f"PRAGMA table_info({self._q(self.table_name)})")
        return [str(row[1]) for row in cur.fetchall() if row[1]]

    def _existing_rows(self, conn, columns: list[str]) -> dict[str, dict[str, Any]]:
        quoted = ", ".join(self._q(column) for column in columns)
        cur = conn.execute(
            f'SELECT "id", {quoted} FROM {self._q(self.table_name)} '
            f'WHERE {self._q("N° chrono")} IS NOT NULL'
        )
        found: dict[str, dict[str, Any]] = {}
        for row in cur.fetchall():
            chrono = self._norm_cell(row["N° chrono"])
            if not chrono:
                continue
            found[str(chrono)] = {"id": int(row["id"]), **{column: row[column] for column in columns}}
        return found

    @staticmethod
    def _cell_changed(current: Any, incoming: Any) -> bool:
        def normalize(value: Any) -> str | None:
            if value is None:
                return None
            text = str(value).strip()
            return text or None

        return normalize(current) != normalize(incoming)

    def _get_existing_by_chrono(self, conn: sqlite3.Connection) -> dict[str, int]:
        cols = self._get_columns(conn)
        if "N° chrono" not in cols:
            return {}
        cur = conn.execute(
            f'SELECT "id", {self._q("N° chrono")} FROM {self._q(self.table_name)} '
            f'WHERE {self._q("N° chrono")} IS NOT NULL'
        )
        return {str(self._norm_cell(row["N° chrono"])): int(row["id"]) for row in cur.fetchall() if row["N° chrono"]}

    def _insert(self, conn: sqlite3.Connection, payload: dict[str, Any]) -> int | None:
        if not payload:
            return None
        cols  = list(payload.keys())
        q_cols = ", ".join(self._q(c) for c in cols)
        cur = conn.execute(
            f"INSERT INTO {self._q(self.table_name)} ({q_cols}) VALUES ({','.join(['?']*len(cols))})",
            [payload[c] for c in cols],
        )
        return int(cur.lastrowid)

    def _update(self, conn: sqlite3.Connection, row_id: int, payload: dict[str, Any]) -> None:
        if not payload:
            return
        cols = list(payload.keys())
        assignments = ", ".join(f"{self._q(c)} = ?" for c in cols)
        conn.execute(
            f'UPDATE {self._q(self.table_name)} SET {assignments} WHERE "id" = ?',
            [payload[c] for c in cols] + [row_id],
        )

    def _normalize_df(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df.columns = [str(c).strip() for c in df.columns]
        return df

    def _norm_cell(self, value: Any) -> Any:
        try:
            if pd.isna(value):
                return None
        except Exception:
            pass
        if hasattr(value, "to_pydatetime"):
            value = value.to_pydatetime()
        if isinstance(value, str):
            return value.strip() or None
        if hasattr(value, "isoformat"):
            try:
                return value.isoformat(sep=" ")
            except Exception:
                return str(value)
        return value

    @staticmethod
    def _q(name: str) -> str:
        return f'"{name.replace(chr(34), chr(34)+chr(34))}"'
