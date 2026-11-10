"""Inventário das construções SQL ainda específicas do SQLite."""
from __future__ import annotations

import json
from pathlib import Path

PATTERNS = (
    "PRAGMA ",
    "INSERT OR IGNORE",
    "INSERT OR REPLACE",
    "INSERT OR ABORT",
    "datetime(",
    "julianday(",
    "strftime(",
    "GROUP_CONCAT(",
    "IFNULL(",
    "GLOB ",
    "lastrowid",
    "AUTOINCREMENT",
    "sqlite_master",
    "RANDOM()",
    "typeof(",
)


def audit_tree(root: Path) -> dict:
    counts: dict[str, int] = {pattern: 0 for pattern in PATTERNS}
    files: dict[str, list[str]] = {pattern: [] for pattern in PATTERNS}
    sqlite_modules = []
    for path in sorted(root.rglob("*.py")):
        if any(part in {".venv", "__pycache__", "postgres"} for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        relative = path.relative_to(root).as_posix()
        if "sqlite3" in text:
            sqlite_modules.append(relative)
        upper_text = text.upper()
        for pattern in PATTERNS:
            found = upper_text.count(pattern.upper())
            if found:
                counts[pattern] += found
                files[pattern].append(relative)
    return {
        "sqlite_modules": len(sqlite_modules),
        "patterns": [
            {"pattern": pattern, "count": counts[pattern], "files": files[pattern]}
            for pattern in PATTERNS
            if counts[pattern]
        ],
        "systemic": [
            "A aplicação usa sqlite3 e placeholders '?'. O psycopg usa '%s'.",
            "lastrowid não existe no psycopg; o equivalente é INSERT ... RETURNING.",
            "PRAGMA table_info, foreign_keys e journal_mode não existem no PostgreSQL.",
            "datetime('now'), julianday, strftime, GROUP_CONCAT, IFNULL e GLOB exigem tradução.",
            "O GROUP BY do SQLite aceita colunas soltas. As views afectadas ficam por portar.",
        ],
    }


def write_audit(root: Path, destination: Path) -> dict:
    report = audit_tree(root)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
