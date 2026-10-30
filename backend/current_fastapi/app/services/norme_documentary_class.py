"""Lit le classement documentaire importé de l'Excel.

`documentary_class` n'est pas la catégorie technique (`technical_family`).
Les correspondances ambiguës de l'inventaire ne sont pas interprétées ici.
"""
from __future__ import annotations

import unicodedata

from app.services.norme_referentiel_migration import DOCUMENT_FAMILIES, NON_NORMATIVE_FAMILY_CODES

_PREFIXES = {
    "normes annulees",
    "norme annulees",
    "normes annulee",
    "norme annulee",
}

_ALIASES = {
    "terrassement": "terrassements",
    "matriel": "materiel",
    "enrobes": "bitume enrobes",
    "assainissement": "assainissement et canalisations",
}

# Ces libellés ne deviennent pas une famille par simple ressemblance de texte.
_HELD_FRAGMENTS = {
    "sols et roches",
    "sols sportifs",
    "essais labo",
    "essais en labo",
    "essais sur chantier",
    "essaiss labo",
    "non existante",
    "?",
}


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    text = "".join(character for character in text if not unicodedata.combining(character))
    text = text.replace("/", " ").replace("-", " ").replace("–", " ")
    return " ".join(text.split())


def _catalog() -> list[tuple[str, str, str]]:
    catalog = []
    hidden = set(NON_NORMATIVE_FAMILY_CODES)
    for code, label, _parent, _order in DOCUMENT_FAMILIES:
        if code in hidden:
            continue
        catalog.append((code, label, _fold(label)))
    return sorted(catalog, key=lambda item: len(item[2]), reverse=True)


def parse_documentary_class(value: str | None) -> dict:
    """Retourne les familles reconnues et les fragments d'origine non reconnus."""
    original = " ".join(str(value or "").split())
    if not original:
        return {"codes": [], "labels": [], "unmapped": [], "original": ""}
    catalog = _catalog()
    codes = []
    labels = []
    unmapped = []
    for part in str(value).split("/"):
        fragment = " ".join(part.split())
        if not fragment:
            continue
        folded = _ALIASES.get(_fold(fragment), _fold(fragment))
        if folded in _PREFIXES:
            continue
        if folded in _HELD_FRAGMENTS:
            unmapped.append(fragment)
            continue
        remaining = f" {folded} "
        found = []
        for code, label, key in catalog:
            needle = f" {key} "
            if needle in remaining:
                found.append((code, label))
                remaining = remaining.replace(needle, " ")
        if not found:
            unmapped.append(fragment)
            continue
        for code, label in found:
            if code not in codes:
                codes.append(code)
                labels.append(label)
    return {
        "codes": codes,
        "labels": labels,
        "unmapped": unmapped,
        "original": original,
    }


def combine_families(documentary_class: str | None, linked: list[dict]) -> dict:
    """Complète le classement Excel par les familles d'inventaire déjà enregistrées."""
    parsed = parse_documentary_class(documentary_class)
    codes = list(parsed["codes"])
    labels = list(parsed["labels"])
    for item in linked:
        code = item.get("code")
        label = item.get("label")
        if code and code not in codes:
            codes.append(code)
            if label:
                labels.append(label)
    labels.extend(parsed["unmapped"])
    return {
        "codes": codes,
        "labels": labels,
        "unmapped": parsed["unmapped"],
        "original": parsed["original"],
    }
