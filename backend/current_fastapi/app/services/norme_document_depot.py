"""Dépôt local des PDF de normes. PostgreSQL ne reçoit que le chemin interne."""
from __future__ import annotations

import os
from pathlib import Path

from app.repositories.norme_referentiel_repository import NormeReferentielError

DEPOT_ORIGIN = "depot"
MAX_PDF_BYTES = 25 * 1024 * 1024


def depot_root() -> Path:
    override = os.environ.get("RALAB_NORMES_DEPOT", "").strip()
    if override:
        return Path(override)
    beta_root = Path(__file__).resolve().parents[4]
    return beta_root / "storage" / "qualite" / "normes-depot"


def prepare_pdf(content: bytes, filename: str) -> str:
    original = Path(str(filename or "document.pdf")).name.strip() or "document.pdf"
    if Path(original).suffix.lower() != ".pdf":
        raise NormeReferentielError("Format non supporté. Déposez un PDF.")
    if not content:
        raise NormeReferentielError("Fichier vide.")
    if len(content) > MAX_PDF_BYTES:
        raise NormeReferentielError("Fichier trop volumineux (max 25 Mo).")
    if not content.startswith(b"%PDF-"):
        raise NormeReferentielError("Le fichier n'est pas un PDF.")
    return original


def absolute_depot_path(relative: str) -> Path:
    text = str(relative or "").replace("\\", "/").strip()
    parts = Path(text).parts
    if not text or text.startswith("/") or ".." in parts or any(part in {"", ".", ".."} for part in parts):
        raise NormeReferentielError("Chemin de dépôt invalide.")
    root = depot_root().resolve()
    candidate = (root / text).resolve()
    if candidate != root and root not in candidate.parents:
        raise NormeReferentielError("Chemin de dépôt invalide.")
    return candidate
