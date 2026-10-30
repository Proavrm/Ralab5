"""Chemins documentaires. Aucun fichier n'est ouvert ni copié."""
from __future__ import annotations

_MISMATCH = (
    "Ce chemin ne correspond pas au dossier Normes. "
    "Corrigez-le : il doit contenir le dossier Normes, ou commencer par le dossier configuré sur cet ordinateur."
)


def _windows(value: str | None) -> str:
    return str(value or "").strip().strip('"').strip().replace("/", "\\")


def interpret_pasted_path(raw: str | None, root: str | None = None) -> dict:
    """Extrait le chemin relatif sous Normes. N'enregistre rien."""
    text = _windows(raw)
    if not text:
        return {"ok": False, "reason": "empty", "message": "Indiquez le chemin complet du PDF."}
    relative = ""
    root_norm = _windows(root).rstrip("\\")
    if root_norm and text.lower().startswith(root_norm.lower() + "\\"):
        relative = text[len(root_norm) + 1 :]
    else:
        marker = "\\normes\\"
        index = text.lower().rfind(marker)
        if index >= 0:
            relative = text[index + len(marker) :]
    if relative.lower().startswith("normes\\"):
        relative = relative[len("normes\\") :]
    name = relative.rsplit("\\", 1)[-1] if relative else ""
    if not relative or relative.endswith("\\") or not name or "." not in name:
        return {"ok": False, "reason": "mismatch", "message": _MISMATCH}
    return {
        "ok": True,
        "reason": "ok",
        "message": "",
        "relative_path": relative,
        "file_name": name,
    }


def full_windows_path(root: str | None, relative: str | None) -> dict:
    """Assemble le dossier de cet ordinateur et le chemin relatif, sans guillemets."""
    root_norm = _windows(root).rstrip("\\")
    if not root_norm:
        return {
            "ok": False,
            "reason": "root_missing",
            "message": "Le dossier Normes de cet ordinateur n'est pas configuré.",
        }
    rel = _windows(relative).lstrip("\\")
    if not rel:
        return {"ok": False, "reason": "relative_missing", "message": "Ce document n'a pas de chemin relatif."}
    if root_norm.lower().endswith("\\normes") and rel.lower().startswith("normes\\"):
        rel = rel[len("normes\\") :]
    if rel.lower() == root_norm.lower() or rel.lower().startswith(root_norm.lower() + "\\"):
        return {"ok": True, "reason": "ok", "path": rel, "message": ""}
    return {"ok": True, "reason": "ok", "path": f"{root_norm}\\{rel}", "message": ""}
