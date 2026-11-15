"""Arquivo fotográfico imutável no servidor RaLab5.

Os bytes nunca entram no JSON dos ensaios. As revisões validam hashes SHA-256
e caminhos relativos, reutilizando o mesmo ficheiro quando o conteúdo não mudou.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import HTTPException

KIND_ESSAI = "essai"
KIND_FEUILLE = "feuille"

DEFAULT_STORAGE_ROOT = Path(__file__).resolve().parents[4] / "storage"
IMMUTABLE_DIRNAME = "photos_immutable"
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png"}
BLOCKED_STATIC_PREFIXES = frozenset({"photos_immutable", "essais_photos", "feuilles_photos"})


def _fully_unquote(path: str) -> str:
    current = str(path or "")
    for _ in range(6):
        nxt = unquote(current)
        if nxt == current:
            break
        current = nxt
    return current


def is_blocked_static_photo_path(path: str) -> bool:
    """True if a /storage or /api/storage relative path would expose essai photos."""
    raw = _fully_unquote(path).replace("\\", "/")
    parts = [item for item in raw.split("/") if item and item != "."]
    stack: list[str] = []
    for part in parts:
        if part == "..":
            if stack:
                stack.pop()
            continue
        stack.append(part.lower())
    if not stack:
        return False
    return stack[0] in BLOCKED_STATIC_PREFIXES or IMMUTABLE_DIRNAME in stack


def resolved_path_is_blocked_photo(directory: Path, relative: str) -> bool:
    """True if the resolved file would sit in a blocked photo directory, including via symlink."""
    if is_blocked_static_photo_path(relative):
        return True
    try:
        root = Path(directory).resolve()
        candidate = (root / str(relative or "")).resolve()
        rel = candidate.relative_to(root)
    except (OSError, ValueError):
        return True
    return is_blocked_static_photo_path(str(rel).replace("\\", "/"))


def archive_file_is_readable(path: Path, storage_root: Path | None = None) -> bool:
    """Serve only regular files that remain inside photos_immutable."""
    try:
        root = Path(storage_root or get_storage_root()).resolve()
        immutable = (root / IMMUTABLE_DIRNAME).resolve()
        resolved = Path(path).resolve()
        resolved.relative_to(immutable)
    except (OSError, ValueError):
        return False
    return resolved.is_file()


def get_storage_root() -> Path:
    env = str(os.environ.get("RALAB_STORAGE_ROOT") or "").strip()
    if env:
        return Path(env)
    return DEFAULT_STORAGE_ROOT


def working_photos_root(kind: str, storage_root: Path | None = None) -> Path:
    root = Path(storage_root or get_storage_root())
    if kind == KIND_ESSAI:
        return root / "essais_photos"
    if kind == KIND_FEUILLE:
        return root / "feuilles_photos"
    raise ValueError(f"kind fotográfico inválido: {kind}")


def metadata_filename(kind: str, subject_id: int) -> str:
    prefix = "essai" if kind == KIND_ESSAI else "feuille"
    return f"{prefix}_{int(subject_id)}.photos.json"


def immutable_relative_path(sha256: str, suffix: str) -> str:
    ext = _normalize_suffix(suffix)
    digest = str(sha256 or "").strip().lower()
    return f"{IMMUTABLE_DIRNAME}/{digest[:2]}/{digest}{ext}"


def _normalize_suffix(suffix: str) -> str:
    ext = str(suffix or "").strip().lower()
    if not ext.startswith("."):
        ext = f".{ext}" if ext else ".jpg"
    if ext == ".jpeg":
        ext = ".jpg"
    if ext not in {".jpg", ".png"}:
        ext = ".jpg"
    return ext


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def store_immutable_bytes(
    content: bytes,
    *,
    suffix: str,
    original_name: str = "",
    storage_root: Path | None = None,
) -> dict[str, Any]:
    if not content:
        raise HTTPException(status_code=400, detail="Fichier photo vide.")
    digest = sha256_bytes(content)
    rel = immutable_relative_path(digest, suffix)
    root = Path(storage_root or get_storage_root())
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    reused = False
    if dest.exists():
        existing = dest.read_bytes()
        if existing != content:
            raise HTTPException(
                status_code=409,
                detail="Conflit d'intégrité: un fichier immuable existe déjà avec ce hash.",
            )
        reused = True
    else:
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(content)
        tmp.replace(dest)
    return {
        "sha256": digest,
        "relative_path": rel.replace("\\", "/"),
        "original_name": original_name or dest.name,
        "byte_size": len(content),
        "path": dest,
        "reused": reused,
    }


def resolve_immutable_file(sha256: str, storage_root: Path | None = None) -> Path | None:
    digest = str(sha256 or "").strip().lower()
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        return None
    root = Path(storage_root or get_storage_root())
    for ext in (".jpg", ".png"):
        candidate = root / immutable_relative_path(digest, ext)
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _load_metadata(path: Path) -> list[dict[str, Any]]:
    if not path.exists() or not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def list_gallery_records(kind: str, subject_id: int, storage_root: Path | None = None) -> list[dict[str, Any]]:
    root = working_photos_root(kind, storage_root)
    if not root.exists():
        return []
    records: list[dict[str, Any]] = []
    wanted = metadata_filename(kind, subject_id)
    for affaire_dir in root.iterdir():
        if not affaire_dir.is_dir():
            continue
        metadata_path = affaire_dir / wanted
        for item in _load_metadata(metadata_path):
            stored_name = str(item.get("stored_name") or "").strip()
            if not stored_name:
                continue
            file_path = affaire_dir / stored_name
            digest = str(item.get("sha256") or "").strip().lower()
            missing = not (file_path.exists() and file_path.is_file())
            if (not digest) and not missing:
                try:
                    digest = sha256_bytes(file_path.read_bytes())
                except Exception:
                    digest = ""
            records.append({
                "kind": kind,
                "subject_id": int(subject_id),
                "affaire": affaire_dir.name,
                "stored_name": stored_name,
                "original_name": str(item.get("original_name") or stored_name),
                "created_at": str(item.get("created_at") or ""),
                "is_primary": bool(item.get("is_primary")),
                "sha256": digest,
                "missing": missing,
                "path": file_path,
                "coupe_code": str(item.get("coupe_code") or ""),
                "point_code": str(item.get("point_code") or ""),
            })
    records.sort(key=lambda item: (0 if item["is_primary"] else 1, item["created_at"] or "", item["stored_name"]))
    return records


def ensure_immutable_for_record(record: dict[str, Any], storage_root: Path | None = None) -> dict[str, Any]:
    file_path = record.get("path")
    if record.get("missing") or file_path is None or not Path(file_path).exists():
        return {**record, "missing": True}
    content = Path(file_path).read_bytes()
    digest = str(record.get("sha256") or "").strip().lower() or sha256_bytes(content)
    archived = store_immutable_bytes(
        content,
        suffix=Path(file_path).suffix,
        original_name=str(record.get("original_name") or ""),
        storage_root=storage_root,
    )
    return {
        **record,
        "sha256": digest or archived["sha256"],
        "relative_path": archived["relative_path"],
        "missing": False,
        "byte_size": archived["byte_size"],
    }


def snapshot_photo_references(kind: str, subject_id: int, storage_root: Path | None = None) -> list[dict[str, Any]]:
    if kind not in {KIND_ESSAI, KIND_FEUILLE}:
        return []
    refs: list[dict[str, Any]] = []
    for index, record in enumerate(list_gallery_records(kind, subject_id, storage_root)):
        frozen = ensure_immutable_for_record(record, storage_root)
        digest = str(frozen.get("sha256") or "").strip().lower()
        missing = bool(frozen.get("missing") or not digest)
        refs.append({
            "kind": "photo",
            "subject_kind": kind,
            "subject_id": int(subject_id),
            "stored_name": frozen.get("stored_name"),
            "original_name": frozen.get("original_name"),
            "is_primary": bool(frozen.get("is_primary")),
            "sha256": digest or None,
            "relative_path": frozen.get("relative_path"),
            "url": f"/api/photos/archive/{digest}" if digest else "",
            "missing": missing,
            "sort_order": index,
            "affaire": frozen.get("affaire"),
        })
    return refs


def ensure_photo_archive_schema(conn: Any) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS essai_photo_files (
            sha256 TEXT PRIMARY KEY,
            relative_path TEXT NOT NULL,
            original_name TEXT,
            mime_type TEXT,
            byte_size BIGINT,
            created_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS essai_photo_links (
            id BIGSERIAL PRIMARY KEY,
            subject_kind TEXT NOT NULL,
            subject_id BIGINT NOT NULL,
            sha256 TEXT NOT NULL,
            stored_name TEXT NOT NULL,
            original_name TEXT,
            is_primary BOOLEAN DEFAULT FALSE,
            created_at TEXT,
            UNIQUE (subject_kind, subject_id, stored_name)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS essai_revision_photos (
            revision_id BIGINT NOT NULL,
            sha256 TEXT NOT NULL,
            stored_name TEXT NOT NULL,
            original_name TEXT,
            is_primary BOOLEAN,
            sort_order INT,
            missing BOOLEAN DEFAULT FALSE,
            PRIMARY KEY (revision_id, stored_name)
        )
        """
    )
    try:
        conn.execute("CREATE INDEX IF NOT EXISTS essai_photo_links_hash_idx ON essai_photo_links (sha256)")
        conn.execute("CREATE INDEX IF NOT EXISTS essai_revision_photos_hash_idx ON essai_revision_photos (sha256)")
        conn.execute("CREATE INDEX IF NOT EXISTS essai_photo_links_subject_idx ON essai_photo_links (subject_kind, subject_id)")
    except Exception:
        pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def register_photo_file(conn: Any, archive: dict[str, Any]) -> None:
    ensure_photo_archive_schema(conn)
    digest = str(archive.get("sha256") or "").strip().lower()
    if not digest:
        return
    conn.execute(
        """
        INSERT INTO essai_photo_files (sha256, relative_path, original_name, mime_type, byte_size, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (sha256) DO NOTHING
        """,
        (
            digest,
            str(archive.get("relative_path") or ""),
            str(archive.get("original_name") or ""),
            "image/png" if str(archive.get("relative_path") or "").endswith(".png") else "image/jpeg",
            int(archive.get("byte_size") or 0),
            _now(),
        ),
    )


def upsert_live_link(
    conn: Any,
    *,
    kind: str,
    subject_id: int,
    sha256: str,
    stored_name: str,
    original_name: str = "",
    is_primary: bool = False,
) -> None:
    ensure_photo_archive_schema(conn)
    conn.execute(
        """
        INSERT INTO essai_photo_links (
            subject_kind, subject_id, sha256, stored_name, original_name, is_primary, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (subject_kind, subject_id, stored_name) DO UPDATE SET
            sha256 = EXCLUDED.sha256,
            original_name = EXCLUDED.original_name,
            is_primary = EXCLUDED.is_primary
        """,
        (
            kind,
            int(subject_id),
            str(sha256).strip().lower(),
            stored_name,
            original_name,
            bool(is_primary),
            _now(),
        ),
    )


def remove_live_link(conn: Any, *, kind: str, subject_id: int, stored_name: str) -> None:
    ensure_photo_archive_schema(conn)
    conn.execute(
        "DELETE FROM essai_photo_links WHERE subject_kind = ? AND subject_id = ? AND stored_name = ?",
        (kind, int(subject_id), stored_name),
    )


def sha256_is_revision_protected(conn: Any, sha256: str) -> bool:
    digest = str(sha256 or "").strip().lower()
    if not digest:
        return False
    ensure_photo_archive_schema(conn)
    row = conn.execute(
        "SELECT 1 FROM essai_revision_photos WHERE sha256 = ? LIMIT 1",
        (digest,),
    ).fetchone()
    return row is not None


def stored_name_is_revision_protected(conn: Any, *, kind: str, subject_id: int, stored_name: str) -> bool:
    ensure_photo_archive_schema(conn)
    row = conn.execute(
        """
        SELECT 1
        FROM essai_revision_photos rp
        JOIN essai_revisions r ON r.id = rp.revision_id
        WHERE r.subject_kind = ? AND r.subject_id = ? AND rp.stored_name = ?
        LIMIT 1
        """,
        (kind, int(subject_id), stored_name),
    ).fetchone()
    if row is not None:
        return True
    digest_row = conn.execute(
        """
        SELECT sha256 FROM essai_photo_links
        WHERE subject_kind = ? AND subject_id = ? AND stored_name = ?
        """,
        (kind, int(subject_id), stored_name),
    ).fetchone()
    if digest_row is None:
        return False
    mapped = dict(digest_row) if hasattr(digest_row, "keys") else {"sha256": digest_row[0]}
    digest = str(mapped.get("sha256") or "").strip().lower()
    if not digest:
        return False
    hashed = conn.execute(
        """
        SELECT 1
        FROM essai_revision_photos rp
        JOIN essai_revisions r ON r.id = rp.revision_id
        WHERE r.subject_kind = ? AND r.subject_id = ? AND rp.sha256 = ?
        LIMIT 1
        """,
        (kind, int(subject_id), digest),
    ).fetchone()
    return hashed is not None


def assert_photo_not_protected(
    conn: Any,
    *,
    kind: str,
    subject_id: int,
    stored_name: str = "",
    sha256: str = "",
    action: str = "modifier",
) -> None:
    protected = False
    if stored_name:
        protected = stored_name_is_revision_protected(conn, kind=kind, subject_id=subject_id, stored_name=stored_name)
    if not protected and sha256:
        protected = sha256_is_revision_protected(conn, sha256)
    if protected:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Impossible de {action} cette photographie: elle est associée à une version validée. "
                "Débloquez l'essai, puis enregistrez une nouvelle photographie sans écraser le fichier historique."
            ),
        )


def attach_revision_photos(conn: Any, revision_id: int, photos: list[dict[str, Any]]) -> None:
    ensure_photo_archive_schema(conn)
    for index, item in enumerate(photos or []):
        digest = str(item.get("sha256") or "").strip().lower()
        stored_name = str(item.get("stored_name") or "").strip()
        if not stored_name:
            continue
        if digest:
            register_photo_file(conn, {
                "sha256": digest,
                "relative_path": item.get("relative_path") or immutable_relative_path(digest, ".jpg"),
                "original_name": item.get("original_name") or stored_name,
                "byte_size": item.get("byte_size") or 0,
            })
        conn.execute(
            """
            INSERT INTO essai_revision_photos (
                revision_id, sha256, stored_name, original_name, is_primary, sort_order, missing
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (revision_id, stored_name) DO NOTHING
            """,
            (
                int(revision_id),
                digest,
                stored_name,
                str(item.get("original_name") or stored_name),
                bool(item.get("is_primary")),
                int(item.get("sort_order") or index),
                bool(item.get("missing") or not digest),
            ),
        )


def hash_belongs_to_subject(
    conn: Any,
    sha256: str,
    *,
    kind: str,
    subject_id: int,
    revision_no: int | None = None,
) -> bool:
    digest = str(sha256 or "").strip().lower()
    if len(digest) != 64:
        return False
    ensure_photo_archive_schema(conn)
    if revision_no:
        row = conn.execute(
            """
            SELECT 1
            FROM essai_revision_photos rp
            JOIN essai_revisions r ON r.id = rp.revision_id
            WHERE r.subject_kind = ? AND r.subject_id = ? AND r.revision_no = ? AND rp.sha256 = ?
            LIMIT 1
            """,
            (kind, int(subject_id), int(revision_no), digest),
        ).fetchone()
        return row is not None
    live = conn.execute(
        """
        SELECT 1 FROM essai_photo_links
        WHERE subject_kind = ? AND subject_id = ? AND sha256 = ?
        LIMIT 1
        """,
        (kind, int(subject_id), digest),
    ).fetchone()
    if live is not None:
        return True
    revised = conn.execute(
        """
        SELECT 1
        FROM essai_revision_photos rp
        JOIN essai_revisions r ON r.id = rp.revision_id
        WHERE r.subject_kind = ? AND r.subject_id = ? AND rp.sha256 = ?
        LIMIT 1
        """,
        (kind, int(subject_id), digest),
    ).fetchone()
    return revised is not None


def lookup_archive_access(conn: Any, sha256: str) -> dict[str, Any] | None:
    digest = str(sha256 or "").strip().lower()
    if len(digest) != 64:
        return None
    ensure_photo_archive_schema(conn)
    row = conn.execute(
        "SELECT sha256, relative_path, original_name, mime_type FROM essai_photo_files WHERE sha256 = ?",
        (digest,),
    ).fetchone()
    if row is None:
        link = conn.execute(
            "SELECT sha256 FROM essai_photo_links WHERE sha256 = ? LIMIT 1",
            (digest,),
        ).fetchone()
        revision = conn.execute(
            "SELECT sha256 FROM essai_revision_photos WHERE sha256 = ? LIMIT 1",
            (digest,),
        ).fetchone()
        if link is None and revision is None:
            return None
        path = resolve_immutable_file(digest)
        if path is None or not archive_file_is_readable(path):
            return None
        return {
            "sha256": digest,
            "relative_path": str(path.relative_to(get_storage_root())).replace("\\", "/"),
            "original_name": path.name,
            "mime_type": "image/png" if path.suffix.lower() == ".png" else "image/jpeg",
            "path": path,
        }
    mapped = dict(row) if hasattr(row, "keys") else {
        "sha256": row[0],
        "relative_path": row[1],
        "original_name": row[2],
        "mime_type": row[3],
    }
    rel = str(mapped.get("relative_path") or "")
    path = (get_storage_root() / rel) if rel else resolve_immutable_file(digest)
    if path is None or not archive_file_is_readable(path):
        path = resolve_immutable_file(digest)
    if path is None or not archive_file_is_readable(path):
        return None
    mapped["path"] = path
    return mapped
