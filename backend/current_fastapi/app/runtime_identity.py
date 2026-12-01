"""Identité publique du processus et du build servi.

Aucune valeur renvoyée ne contient de chemin, de secret ou de différence Git.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

_BACKEND_IDENTITY: dict[str, str | bool | None] | None = None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _git(args: list[str], cwd: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if completed.returncode != 0:
        return ""
    return completed.stdout.strip()


def _fingerprint(value: str) -> str | None:
    if not value.strip():
        return None
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return digest[:16]


def _public_text(value: object, limit: int = 40) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > limit:
        return None
    if "\\" in text or ".." in text or text.startswith("/"):
        return None
    return text


def capture_backend_identity() -> dict[str, str | bool | None]:
    """Fige le commit et l'état local au démarrage du processus."""

    global _BACKEND_IDENTITY
    if _BACKEND_IDENTITY is not None:
        return dict(_BACKEND_IDENTITY)
    root = _repo_root()
    commit = _git(["rev-parse", "--short=12", "HEAD"], root)
    porcelain = _git(["status", "--porcelain"], root)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    _BACKEND_IDENTITY = {
        "environment": os.environ.get("RALAB_ENV", "beta"),
        "backend_commit": commit or None,
        "backend_dirty": bool(porcelain),
        "backend_fingerprint": _fingerprint(f"{commit}\n{porcelain}"),
        "backend_started_at": started,
    }
    return dict(_BACKEND_IDENTITY)


def frontend_info_path() -> Path:
    return _repo_root() / "frontend" / "react" / "dist" / "build-info.json"


def read_frontend_identity(path: Path | None = None) -> dict[str, str | bool | None]:
    info_path = path or frontend_info_path()
    empty: dict[str, str | bool | None] = {
        "frontend_commit": None,
        "frontend_dirty": None,
        "frontend_fingerprint": None,
        "frontend_built_at": None,
    }
    if not info_path.is_file():
        return empty
    try:
        data = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return empty
    if not isinstance(data, dict):
        return empty
    dirty = data.get("dirty")
    empty["frontend_commit"] = _public_text(data.get("commit"), 40)
    empty["frontend_dirty"] = dirty if isinstance(dirty, bool) else None
    empty["frontend_fingerprint"] = _public_text(data.get("fingerprint"), 40)
    empty["frontend_built_at"] = _public_text(data.get("built_at"), 40)
    return empty


def public_status_identity() -> dict[str, str | bool | None]:
    payload = capture_backend_identity()
    payload.update(read_frontend_identity())
    return payload
