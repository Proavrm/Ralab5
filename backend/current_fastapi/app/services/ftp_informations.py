"""Informations documentaires hors colonnes fixes.

Une cellule vide reste vide. Une valeur absente n'est pas une cellule.
Une croix, un texte ou un nombre restent tels qu'ils sont écrits.
Aucune lecture technique n'est faite.
"""
from __future__ import annotations

import json
import unicodedata


def _fold(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode().lower().replace("_", " ").replace("-", " ")
    return " ".join(text.split())


_GROUPS = {
    "date formulation": "formulation",
    "date creation": "formulation",
    "date de creation": "formulation",
    "date de formulation": "formulation",
    "provenances": "provenance",
    "provenance": "provenance",
    "codes provenance": "provenance",
    "code provenance": "provenance",
    "legendes": "legende",
    "legende": "legende",
    "constituants": "constituant",
    "constituant": "constituant",
    "origine granulats": "constituant",
    "fraisat": "constituant",
    "filler": "constituant",
    "additifs": "constituant",
    "liants": "liant",
    "dosage liant": "liant",
    "essais": "essai",
    "essai": "essai",
    "essais mentionnes": "essai",
    "observations": "observation",
    "observation": "observation",
    "notes": "observation",
    "note": "observation",
}


def group_for(intitule: str) -> str:
    return _GROUPS.get(_fold(intitule), "")


def documentary_state(value):
    """None : absent. Chaîne vide : cellule vide. Un tiret « - » reste une valeur."""
    if value is None:
        return None
    if isinstance(value, str):
        if value.strip() == "":
            return {"valeur": "", "etat": "vide"}
        if value.casefold() in {"null", "none"}:
            return None
        return {"valeur": value.strip(), "etat": "renseigne"}
    if isinstance(value, bool):
        return {"valeur": "oui" if value else "non", "etat": "renseigne"}
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and value.is_integer():
            text = str(int(value))
        else:
            text = str(value)
        return {"valeur": text, "etat": "renseigne"}
    if isinstance(value, (list, dict)):
        return {"valeur": json.dumps(value, ensure_ascii=False), "etat": "renseigne"}
    text = str(value).strip()
    if not text:
        return {"valeur": "", "etat": "vide"}
    return {"valeur": text, "etat": "renseigne"}


def information_entry(intitule, value, unite="", groupe=""):
    state = documentary_state(value)
    if state is None:
        return None
    title = str(intitule or "").strip() or str(groupe or "").strip() or "Information"
    return {
        "intitule": title,
        "valeur": state["valeur"],
        "unite": str(unite or "").strip(),
        "groupe": str(groupe or "").strip(),
        "etat": state["etat"],
    }


def _declared_entry(entry: dict, groupe: str):
    etat = str(entry.get("etat") or "").strip().lower()
    if etat == "absent":
        return None
    if etat == "vide":
        return {
            "intitule": str(entry.get("intitule") or groupe or "Information").strip() or "Information",
            "valeur": "",
            "unite": str(entry.get("unite") or "").strip(),
            "groupe": str(entry.get("groupe") or groupe or "").strip(),
            "etat": "vide",
        }
    found = information_entry(
        entry.get("intitule") or groupe or "Information",
        entry.get("valeur"),
        unite=entry.get("unite") or "",
        groupe=entry.get("groupe") or groupe,
    )
    return found


def expand_informations(intitule, value, groupe=""):
    """Déplie un objet ou une liste sans transformer le contenu."""
    if value is None:
        return []
    chosen = groupe or group_for(intitule)
    if isinstance(value, list):
        items = []
        for index, entry in enumerate(value, start=1):
            if isinstance(entry, dict) and any(key in entry for key in ("intitule", "valeur", "etat")):
                found = _declared_entry(entry, chosen or intitule)
                if found:
                    items.append(found)
                continue
            if isinstance(entry, dict):
                for key, nested in entry.items():
                    items.extend(expand_informations(str(key), nested, chosen or intitule))
                continue
            found = information_entry(f"{intitule} {index}".strip(), entry, groupe=chosen)
            if found:
                items.append(found)
        return items
    if isinstance(value, dict):
        items = []
        for key, nested in value.items():
            items.extend(expand_informations(str(key), nested, chosen or intitule))
        return items
    found = information_entry(intitule, value, groupe=chosen)
    return [found] if found else []
