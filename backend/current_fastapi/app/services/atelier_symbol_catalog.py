"""Bibliothèque de symboles V18.7. Version figée pour la restitution historique."""
from __future__ import annotations

import json
from pathlib import Path

_PATH = Path(__file__).with_name("atelier_symbol_catalog.json")
_DATA = json.loads(_PATH.read_text(encoding="utf-8"))

BIBLIOTHEQUE_VERSION = _DATA["bibliotheque_version"]
SYMBOL_CATALOG = tuple(_DATA["symboles"])
SYMBOL_IDS = frozenset(item["id"] for item in SYMBOL_CATALOG)
PREFIX18 = dict(_DATA["prefix18"])
PREFIX18_SANS_SYMBOLE = tuple(_DATA["prefix18_sans_symbole"])


def symbole(symbole_id: str) -> dict:
    for item in SYMBOL_CATALOG:
        if item["id"] == symbole_id:
            return item
    raise KeyError(symbole_id)


def style_repere(stored: dict | None = None) -> dict:
    symbol = symbole("repere")
    style = {
        "symbol": symbol["id"],
        "stroke": symbol["color"],
        "fill": symbol["color"],
        "background": "#FFFFFF",
        "filled": True,
        "size": 24,
        "thickness": 2,
        "rotation": 0,
        "label": True,
        "text": symbol["color"],
        "font": 12,
        "offset": 5,
        "pos": "NE",
        "labelRotation": 0,
    }
    if stored:
        style.update(stored)
    return style
