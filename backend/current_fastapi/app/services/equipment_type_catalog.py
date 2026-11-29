"""Suggestions de type matériel.

Le résultat n'est jamais écrit tout seul. L'enregistrement passe par une
action explicite (qualification ou application des suggestions).
"""
from __future__ import annotations

import unicodedata
from typing import Any, Optional

# (libellé canonique, "all"|"any", motifs déjà sans accent)
_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("Moule Proctor", "all", ("moule", "proctor")),
    ("Moule CBR", "all", ("moule", "cbr")),
    ("Dame de compactage", "any", ("dame de", "dame proctor")),
    ("Gammadensimètre", "any", ("gammadens", "electrodens", "troxler", " pqi", "gamma")),
    ("Anneau dynamométrique", "any", ("anneau dynam", "dynamometre", "capteur de force")),
    ("Comparateur", "any", ("comparateur",)),
    ("Tamis", "any", ("tamis",)),
    ("Balance", "any", ("balance",)),
    ("Thermomètre", "any", ("thermometre",)),
    ("Étuve", "any", ("etuve",)),
    ("Pycnomètre", "any", ("pycnometre",)),
    ("Règle à araser", "all", ("regle", "araser")),
    ("Règle", "any", ("regle",)),
    ("Westergaard", "any", ("westergaard",)),
    ("Dynaplaque", "any", ("dynaplaque",)),
    ("Pales", "any", ("pales",)),
    ("Agitateur", "any", ("agitateur",)),
    ("Infiltromètre", "any", ("infiltrometre",)),
    ("Pénétromètre", "any", ("penetrometre",)),
    ("Tarière", "any", ("tariere",)),
    ("Compresseur", "any", ("compresseur",)),
    ("Presse", "any", ("presse",)),
    ("Compacteur", "any", ("compacteur",)),
    ("Malaxeur", "any", ("malaxeur",)),
    ("Carotteuse", "any", ("carotteuse",)),
    ("Los Angeles", "any", ("los angeles",)),
    ("Micro-Deval", "any", ("micro deval", "micro-deval")),
    ("Concasseur", "any", ("concasseur",)),
    ("Quarteur", "any", ("quarteur", "diviseur echantillon")),
    ("Pied à coulisse", "any", ("pied a coulisse",)),
    ("Cylindre calibré", "any", ("cylindre calibre",)),
    ("Grille", "any", ("grille",)),
    ("Vérin", "any", ("verin",)),
    ("Pompe", "any", ("pompe hydraulique",)),
    ("Masse étalon", "any", ("masse etalon", "poids etalon")),
    ("Masse", "any", ("masse de",)),
)

# Ancienne catégorie utilisable comme suggestion, jamais Labo / Terrain.
_CATEGORY_TYPES = {
    "tamis": "Tamis",
}


def fold_text(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or "").lower())
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn")


def recognized_types() -> list[str]:
    seen: list[str] = []
    for label, _mode, _needles in _RULES:
        if label not in seen:
            seen.append(label)
    for label in _CATEGORY_TYPES.values():
        if label not in seen:
            seen.append(label)
    return seen


def _field(item: Any, name: str) -> str:
    if hasattr(item, "keys"):
        try:
            return str(item[name] or "")
        except (KeyError, IndexError, TypeError):
            pass
    return str(getattr(item, name, "") or "")


def explain_equipment_type(item: Any) -> tuple[Optional[str], str]:
    """Même choix que suggest_equipment_type, avec la règle qui a tranché."""
    blob = fold_text(" ".join(
        _field(item, name) for name in ("code", "label", "notes", "domain", "category")
    ))
    for label, mode, needles in _RULES:
        hits = [needle in blob for needle in needles]
        if (mode == "all" and all(hits)) or (mode == "any" and any(hits)):
            return label, f"{label} ({mode}: {', '.join(needles)})"
    category = fold_text(_field(item, "category"))
    mapped = _CATEGORY_TYPES.get(category)
    if mapped:
        return mapped, f"catégorie {category}"
    return None, ""


def suggest_equipment_type(item: Any) -> Optional[str]:
    label, _rule = explain_equipment_type(item)
    return label
