"""Importation manuelle d'une extraction FTP. Aucune publication."""
from __future__ import annotations

import hashlib
import json

from psycopg.types.json import Json

from app.services.ftp_catalogue import is_documentary_label, label_keys, unit_known
from app.services.ftp_contract import (
    ABSENT_VALUE_FIELDS,
    AXIS_KEYS,
    CONDITION_KEYS,
    CONTRADICTION_KEYS,
    DOCUMENT_KEYS,
    FORMULATION_KEYS,
    LAB_KEYS,
    NATURES,
    NUMERIC_OPERATORS,
    OPERATORS,
    POINT_KEYS,
    PRESENCES,
    PRODUCT_KEYS,
    PROMPT_VERSION,
    ROOT_KEYS,
    SCHEMA_VERSION,
    SERIES_FAMILIES,
    SERIES_KEYS,
    TYPES,
    VALUE_KEYS,
)
from app.services.ftp_document_depot import FtpDocumentError, _mark, _release, _rollback_mark

SERIES = SERIES_FAMILIES


class _Report:
    def __init__(self):
        self.messages: list[str] = []

    def fail(self, path: str, message: str, produit: str = "", parametre: str = "") -> None:
        details = []
        if produit:
            details.append(f"produit {produit}")
        if parametre:
            details.append(f"paramètre {parametre}")
        context = f" — {', '.join(details)}" if details else ""
        line = f"{path}{context} : {message}"
        if line not in self.messages:
            self.messages.append(line)

    def raise_if_any(self) -> None:
        if self.messages:
            raise FtpDocumentError("\n".join(self.messages))


def _identity(raw, products: list[dict] | None = None) -> tuple[str, str]:
    produit = ""
    parametre = ""
    if isinstance(raw, dict):
        temp = raw.get("produit_temp_id")
        if isinstance(temp, str) and temp.strip():
            produit = temp.strip()
            match = next((item for item in products or [] if item["temp_id"] == produit), None)
            if match and match.get("designation"):
                produit = f"{produit} {match['designation']}"
        label = raw.get("libelle") or raw.get("parametre_code") or ""
        if isinstance(label, str):
            parametre = label.strip()
    return produit, parametre


def _object(value, keys: frozenset, path: str, report: _Report, produit: str = "", parametre: str = ""):
    if not isinstance(value, dict):
        report.fail(path, "doit être un objet.", produit, parametre)
        return None
    for key in sorted(set(value) - keys):
        report.fail(f"{path}.{key}", f"Champ inconnu : {key}.", produit, parametre)
    for key in sorted(keys - set(value)):
        report.fail(f"{path}.{key}", f"Champ absent : {key}.", produit, parametre)
    return value


def _text(value, path: str, label: str, report: _Report, required: bool = False, produit: str = "", parametre: str = "") -> str:
    if value is None:
        if required:
            report.fail(path, f"{label} absent.", produit, parametre)
        return ""
    if not isinstance(value, str):
        report.fail(path, f"{label} doit être un texte.", produit, parametre)
        return ""
    text = value.strip()
    if required and not text:
        report.fail(path, f"{label} absent.", produit, parametre)
    return text


def _nullable_text(value, path: str, label: str, report: _Report, produit: str = "", parametre: str = "") -> str | None:
    if value is None:
        return None
    return _text(value, path, label, report, produit=produit, parametre=parametre)


def _string_list(value, path: str, label: str, report: _Report, produit: str = "", parametre: str = "") -> list[str]:
    if not isinstance(value, list):
        report.fail(path, f"{label} doit être une liste.", produit, parametre)
        return []
    items = []
    for index, item in enumerate(value):
        text = _text(item, f"{path}[{index}]", label, report, required=True, produit=produit, parametre=parametre)
        if isinstance(item, str) and item.strip():
            items.append(text)
    return items


def _choice(value, allowed: tuple, label: str, path: str, report: _Report, produit: str = "", parametre: str = "") -> str:
    if not isinstance(value, str) or not value.strip():
        report.fail(path, f"{label} absent.", produit, parametre)
        return ""
    text = value.strip()
    if text not in allowed:
        report.fail(path, f"{label} incompatible : {text}.", produit, parametre)
        return ""
    return text


def _number(value, path: str, label: str, report: _Report, produit: str = "", parametre: str = ""):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        report.fail(path, f"{label} doit être numérique.", produit, parametre)
        return None
    return value


def _page(value, path: str, report: _Report, produit: str = "", parametre: str = "") -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        report.fail(path, "La page doit être un entier.", produit, parametre)
        return None
    if value < 1:
        report.fail(path, "La page doit être positive.", produit, parametre)
        return None
    return value


def _conditions(value, path: str, report: _Report, produit: str = "", parametre: str = "") -> list[dict]:
    if not isinstance(value, list):
        report.fail(path, "Les conditions doivent être une liste.", produit, parametre)
        return []
    items = []
    for index, item in enumerate(value):
        current = f"{path}[{index}]"
        raw = _object(item, CONDITION_KEYS, current, report, produit, parametre)
        if raw is None or any(key not in raw for key in CONDITION_KEYS):
            continue
        libelle = _text(raw["libelle"], f"{current}.libelle", "Libellé de condition", report, required=True, produit=produit, parametre=parametre)
        valeur = _text(raw["valeur"], f"{current}.valeur", "Valeur de condition", report, required=True, produit=produit, parametre=parametre)
        unite = _text(raw["unite"], f"{current}.unite", "Unité de condition", report, produit=produit, parametre=parametre)
        if isinstance(raw["libelle"], str) and raw["libelle"].strip() and isinstance(raw["valeur"], str) and raw["valeur"].strip():
            items.append({"libelle": libelle, "valeur": valeur, "unite": unite})
    return items


def _clear(raw: dict, path: str, report: _Report, produit: str = "", parametre: str = "") -> None:
    for key in ABSENT_VALUE_FIELDS:
        if key not in raw or raw[key] is None:
            continue
        if raw[key] == 0 and not isinstance(raw[key], bool):
            report.fail(path + "." + key, "Une valeur absente ne peut pas être remplacée par zéro.", produit, parametre)
        else:
            report.fail(path + "." + key, "Une valeur absente ou inconnue doit rester nulle.", produit, parametre)
    if "operateur" in raw and raw["operateur"] is not None:
        report.fail(path + ".operateur", "Une valeur absente ou inconnue n'a pas d'opérateur.", produit, parametre)


def _known_value(raw: dict, path: str, report: _Report, kind: str, operator: str, produit: str = "", parametre: str = "") -> dict | None:
    if kind == "numerique":
        refused = False
        if operator not in NUMERIC_OPERATORS:
            report.fail(path + ".operateur", "Opérateur numérique incompatible.", produit, parametre)
            refused = True
        for key in ("valeur_min", "valeur_max", "valeur_texte", "valeur_bool"):
            if raw.get(key) is not None:
                report.fail(path + "." + key, "Une mesure numérique ne porte que sa valeur.", produit, parametre)
                refused = True
        number = _number(raw.get("valeur"), path + ".valeur", "Valeur", report, produit, parametre)
        if number is None or refused:
            return None
        return {"valeur": number}
    if kind == "intervalle":
        refused = False
        if operator != "intervalle":
            report.fail(path + ".operateur", "Un intervalle utilise l'opérateur intervalle.", produit, parametre)
            refused = True
        for key in ("valeur", "valeur_texte", "valeur_bool"):
            if raw.get(key) is not None:
                report.fail(path + "." + key, "Un intervalle ne porte que ses deux bornes.", produit, parametre)
                refused = True
        low = _number(raw.get("valeur_min"), path + ".valeur_min", "Borne minimale", report, produit, parametre)
        high = _number(raw.get("valeur_max"), path + ".valeur_max", "Borne maximale", report, produit, parametre)
        if low is None or high is None or refused:
            return None
        if low > high:
            report.fail(path, "L'intervalle est incohérent.", produit, parametre)
            return None
        return {"valeur_min": low, "valeur_max": high}
    if kind == "booleen":
        refused = False
        if operator != "egal":
            report.fail(path + ".operateur", "Un booléen attend la valeur vrai ou faux.", produit, parametre)
            refused = True
        if not isinstance(raw.get("valeur_bool"), bool):
            report.fail(path + ".valeur_bool", "Un booléen attend la valeur vrai ou faux.", produit, parametre)
            refused = True
        for key in ("valeur", "valeur_min", "valeur_max", "valeur_texte"):
            if raw.get(key) is not None:
                report.fail(path + "." + key, "Un booléen ne porte que sa valeur logique.", produit, parametre)
                refused = True
        if refused:
            return None
        return {"valeur_bool": raw["valeur_bool"]}
    if kind in {"texte", "classification"}:
        refused = False
        if operator != "egal":
            report.fail(path + ".operateur", "Un texte utilise l'opérateur égal.", produit, parametre)
            refused = True
        for key in ("valeur", "valeur_min", "valeur_max", "valeur_bool"):
            if raw.get(key) is not None:
                report.fail(path + "." + key, "Un texte ne porte que sa valeur textuelle.", produit, parametre)
                refused = True
        text = _text(raw.get("valeur_texte"), path + ".valeur_texte", "Valeur textuelle", report, required=True, produit=produit, parametre=parametre)
        if refused or not isinstance(raw.get("valeur_texte"), str) or not raw.get("valeur_texte", "").strip():
            return None
        return {"valeur_texte": text}
    report.fail(path + ".type_donnee", "Type de donnée incompatible.", produit, parametre)
    return None


def _value(raw: dict, path: str, report: _Report, produit: str = "", parametre: str = "") -> dict | None:
    presence = _choice(raw["presence"], PRESENCES, "Présence", path + ".presence", report, produit, parametre) if "presence" in raw else ""
    nature = _choice(raw["nature"], NATURES, "Nature", path + ".nature", report, produit, parametre) if "nature" in raw else ""
    kind = _choice(raw["type_donnee"], TYPES, "Type de donnée", path + ".type_donnee", report, produit, parametre) if "type_donnee" in raw else ""
    if not presence or not nature or not kind:
        if presence in {"absente", "inconnue"}:
            _clear(raw, path, report, produit, parametre)
        return None
    base = {
        "nature": nature,
        "type_donnee": kind,
        "presence": presence,
        "operateur": None,
        "valeur": None,
        "valeur_min": None,
        "valeur_max": None,
        "valeur_texte": None,
        "valeur_bool": None,
        "unite_originale": _text(raw["unite_originale"], path + ".unite_originale", "Unité", report, produit=produit, parametre=parametre) if "unite_originale" in raw else "",
        "conditions": _conditions(raw["conditions"], path + ".conditions", report, produit, parametre) if "conditions" in raw else [],
        "methode": _text(raw["methode"], path + ".methode", "Méthode", report, produit=produit, parametre=parametre) if "methode" in raw else "",
        "norme": _text(raw["norme"], path + ".norme", "Norme", report, produit=produit, parametre=parametre) if "norme" in raw else "",
        "page": _page(raw["page"], path + ".page", report, produit, parametre) if "page" in raw else None,
        "emplacement": _text(raw["emplacement"], path + ".emplacement", "Emplacement", report, produit=produit, parametre=parametre) if "emplacement" in raw else "",
    }
    if presence != "connue":
        _clear(raw, path, report, produit, parametre)
        return base
    operator = _choice(raw["operateur"], OPERATORS, "Opérateur", path + ".operateur", report, produit, parametre) if "operateur" in raw else ""
    if not operator:
        return None
    known = _known_value(raw, path, report, kind, operator, produit, parametre)
    if known is None:
        return None
    base["operateur"] = operator
    base.update(known)
    return base


def _fingerprint(payload: dict) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _catalogue(connection) -> tuple[dict, dict, set[str], set[str]]:
    by_code: dict[str, dict] = {}
    by_label: dict[str, set[int]] = {}
    rows = connection.execute(
        """
        SELECT p.id, p.code, p.libelle, s.libelle, f.code
        FROM referentiel.parametre p
        LEFT JOIN referentiel.parametre_synonyme s ON s.parametre_id = p.id
        LEFT JOIN referentiel.parametre_famille lien ON lien.parametre_id = p.id
        LEFT JOIN referentiel.famille f ON f.id = lien.famille_id
        """
    ).fetchall()
    for parametre_id, code, libelle, synonyme, famille in rows:
        item = by_code.setdefault(code, {"id": int(parametre_id), "code": code, "libelle": libelle, "familles": set(), "labels": set()})
        for name in (libelle, code, synonyme):
            if not name:
                continue
            item["labels"].add(name.casefold())
            for key in label_keys(name):
                by_label.setdefault(key, set()).add(int(parametre_id))
        if famille:
            item["familles"].add(famille)
    units = {row[0].casefold() for row in connection.execute("SELECT symbole FROM referentiel.unite").fetchall() if row[0]}
    families = {row[0] for row in connection.execute("SELECT code FROM referentiel.famille").fetchall()}
    return by_code, by_label, units, families


def _remember(warnings: list[str], message: str) -> None:
    if message not in warnings:
        warnings.append(message)


def _resolve(raw: dict, catalogue, famille_code: str, warnings: list[str], path: str, report: _Report, produit: str, parametre: str, *, coordinate: bool = False) -> dict:
    by_code, by_label, units, _families = catalogue
    code = _text(raw.get("parametre_code"), path + ".parametre_code", "Code paramètre", report, produit=produit, parametre=parametre) if "parametre_code" in raw else ""
    label = _text(raw.get("libelle"), path + ".libelle", "Libellé paramètre", report, produit=produit, parametre=parametre) if "libelle" in raw else ""
    if "parametre_code" in raw and "libelle" in raw and not code and not label:
        report.fail(path, "Paramètre sans libellé.", produit, parametre)
    if coordinate:
        return {"parametre_id": None, "parametre_code": "", "libelle": label, "resolution": "inconnu"}
    found = by_code.get(code) if code else None
    resolution = "connu" if found else "inconnu"
    if found is None and label:
        matches = set()
        for key in label_keys(label):
            matches |= by_label.get(key, set())
        if len(matches) == 1:
            found = next(item for item in by_code.values() if item["id"] in matches)
            resolution = "connu"
        elif len(matches) > 1:
            resolution = "ambigu"
            _remember(warnings, f"Libellé ambigu : {label}.")
    documentary = is_documentary_label(label)
    if found is None and resolution != "ambigu" and (code or label) and not documentary:
        _remember(warnings, f"Paramètre non catalogué : {label or code}.")
    if found is not None and found["familles"] and famille_code and famille_code not in found["familles"]:
        resolution = "hors_famille"
        _remember(warnings, f"Paramètre hors famille : {found['code']}.")
    unit = _text(raw.get("unite_originale"), path + ".unite_originale", "Unité", report, produit=produit, parametre=parametre) if "unite_originale" in raw else ""
    if unit and not unit_known(unit, units):
        _remember(warnings, f"Unité non cataloguée : {unit}.")
    return {
        "parametre_id": None if found is None or resolution == "hors_famille" else found["id"],
        "parametre_code": found["code"] if found and resolution != "ambigu" else code,
        "libelle": label or (found["libelle"] if found else code),
        "resolution": resolution,
    }


def _products(payload: dict, report: _Report) -> tuple[list[dict], dict]:
    products = []
    formulations = {}
    items = payload.get("produits")
    if not isinstance(items, list):
        if "produits" in payload:
            report.fail("produits", "Les produits doivent être une liste.")
        return products, formulations
    seen = set()
    for index, item in enumerate(items):
        path = f"produits[{index}]"
        raw = _object(item, PRODUCT_KEYS, path, report)
        if raw is None or any(key not in raw for key in PRODUCT_KEYS):
            continue
        temp_id = _text(raw["temp_id"], path + ".temp_id", "Identifiant de produit", report, required=True)
        if not temp_id:
            continue
        if temp_id in seen:
            report.fail(path + ".temp_id", "Identifiant de produit répété.")
        seen.add(temp_id)
        forms = []
        form_ids = set()
        if not isinstance(raw["formulations"], list):
            report.fail(path + ".formulations", "Les formulations doivent être une liste.")
        else:
            for form_index, form in enumerate(raw["formulations"]):
                form_path = f"{path}.formulations[{form_index}]"
                current = _object(form, FORMULATION_KEYS, form_path, report)
                if current is None or any(key not in current for key in FORMULATION_KEYS):
                    continue
                form_id = _text(current["temp_id"], form_path + ".temp_id", "Identifiant de formulation", report, required=True)
                if not form_id:
                    continue
                if form_id in form_ids:
                    report.fail(form_path + ".temp_id", "Identifiant de formulation répété.")
                form_ids.add(form_id)
                prepared = {
                    "temp_id": form_id,
                    "designation": _text(current["designation"], form_path + ".designation", "Désignation de formulation", report, required=True),
                    "laboratoire_formulateur": _nullable_text(current["laboratoire_formulateur"], form_path + ".laboratoire_formulateur", "Laboratoire formulateur", report),
                    "sites": _string_list(current["sites"], form_path + ".sites", "Site de formulation", report),
                }
                if prepared["designation"]:
                    forms.append(prepared)
                    formulations[(temp_id, form_id)] = prepared
        designation = _text(raw["designation"], path + ".designation", "Désignation de produit", report, required=True)
        if not designation:
            continue
        products.append({
            "temp_id": temp_id,
            "designation": designation,
            "reference": _text(raw["reference"], path + ".reference", "Référence", report),
            "famille_code": _nullable_text(raw["famille_code"], path + ".famille_code", "Famille", report),
            "categorie": _nullable_text(raw["categorie"], path + ".categorie", "Catégorie", report),
            "fabricant": _nullable_text(raw["fabricant"], path + ".fabricant", "Fabricant", report),
            "fournisseur": _nullable_text(raw["fournisseur"], path + ".fournisseur", "Fournisseur", report),
            "sites": _string_list(raw["sites"], path + ".sites", "Site", report),
            "domaines_emploi": _string_list(raw["domaines_emploi"], path + ".domaines_emploi", "Domaine d'emploi", report),
            "formulations": forms,
        })
    return products, formulations


def _attach(raw: dict, products: list[dict], formulations: dict, path: str, report: _Report, produit: str, parametre: str) -> str:
    if "produit_temp_id" not in raw:
        return ""
    temp_id = _text(raw["produit_temp_id"], path + ".produit_temp_id", "Produit du résultat", report, required=True, produit=produit, parametre=parametre)
    product = next((item for item in products if item["temp_id"] == temp_id), None)
    if product is None:
        report.fail(path + ".produit_temp_id", "Le résultat cite un produit absent.", produit, parametre)
        return ""
    if "formulation_temp_id" in raw and raw["formulation_temp_id"] is not None:
        form_id = _text(raw["formulation_temp_id"], path + ".formulation_temp_id", "Formulation du résultat", report, required=True, produit=produit, parametre=parametre)
        if form_id and (temp_id, form_id) not in formulations:
            report.fail(path + ".formulation_temp_id", "Le résultat cite une formulation absente.", produit, parametre)
    return product["famille_code"] or ""


def _coordinates(value, path: str, report: _Report, produit: str, parametre: str) -> dict | None:
    if not isinstance(value, dict) or not value:
        report.fail(path, "Un point de série doit porter ses coordonnées.", produit, parametre)
        return None
    coordinates = {}
    refused = False
    for key, item in value.items():
        if not isinstance(key, str) or isinstance(item, (dict, list, bool)) or item is None:
            report.fail(f"{path}.{key}", "Coordonnée de série incompatible.", produit, parametre)
            refused = True
        else:
            coordinates[key] = item
    if refused:
        return None
    return coordinates


def control(connection, revision_id: int, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise FtpDocumentError("Le résultat doit être un objet JSON.")
    report = _Report()
    raw = _object(payload, ROOT_KEYS, "résultat", report)
    if raw is None:
        report.raise_if_any()
    if raw.get("schema_version") != SCHEMA_VERSION:
        report.fail("schema_version", f"Schéma incompatible. Attendu : {SCHEMA_VERSION}.")
    if raw.get("prompt_version") != PROMPT_VERSION:
        report.fail("prompt_version", f"Version de prompt incompatible. Attendu : {PROMPT_VERSION}.")
    document = _object(raw.get("document"), DOCUMENT_KEYS, "document", report) if "document" in raw else None
    if document is not None and "revision_id" in document:
        if isinstance(document["revision_id"], bool) or not isinstance(document["revision_id"], int):
            report.fail("document.revision_id", "Identifiant de révision incompatible.")
        elif document["revision_id"] != int(revision_id):
            report.fail("document.revision_id", "Le résultat ne correspond pas au document actif.")
    row = connection.execute(
        """
        SELECT r.nom_original, r.empreinte_sha256, d.confidentialite
        FROM referentiel.revision_documentaire r
        JOIN referentiel.document d ON d.id = r.document_id
        WHERE r.id = %s
        """,
        (int(revision_id),),
    ).fetchone()
    if row is None:
        report.fail("document", "Document introuvable.")
    elif document is not None:
        if "nom_original" in document:
            name = document["nom_original"]
            if not isinstance(name, str) or not name.strip():
                report.fail("document.nom_original", "Nom original absent.")
            elif name.strip() != row[0]:
                report.fail("document.nom_original", "Le nom cité ne correspond pas au document actif.")
        if "empreinte_sha256" in document:
            fingerprint = document["empreinte_sha256"]
            if not isinstance(fingerprint, str) or not fingerprint.strip():
                report.fail("document.empreinte_sha256", "Empreinte absente.")
            elif fingerprint.strip() != row[1]:
                report.fail("document.empreinte_sha256", "L'empreinte citée ne correspond pas au document actif.")
    warnings = []
    catalogue = _catalogue(connection) if row is not None else ({}, {}, set(), set())
    products, formulations = _products(raw, report)
    for product in products:
        if product["famille_code"] and product["famille_code"] not in catalogue[3]:
            _remember(warnings, f"Famille non cataloguée : {product['famille_code']}.")
    results = []
    result_items = raw.get("resultats")
    if "resultats" in raw and not isinstance(result_items, list):
        report.fail("resultats", "Les résultats et les séries doivent être des listes.")
        result_items = []
    for index, item in enumerate(result_items or []):
        path = f"resultats[{index}]"
        produit, parametre = _identity(item, products)
        current = _object(item, VALUE_KEYS, path, report, produit, parametre)
        if current is None or any(key not in current for key in VALUE_KEYS):
            if isinstance(current, dict) and current.get("presence") in {"absente", "inconnue"}:
                _clear(current, path, report, produit, parametre)
            continue
        family = _attach(current, products, formulations, path, report, produit, parametre)
        value = _value(current, path, report, produit, parametre)
        if value is None:
            continue
        results.append({
            **_resolve(current, catalogue, family, warnings, path, report, produit, parametre),
            **value,
            "produit_temp_id": current["produit_temp_id"],
            "formulation_temp_id": current["formulation_temp_id"],
            "origine": "resultat",
        })
    series = []
    series_items = raw.get("series")
    if "series" in raw and not isinstance(series_items, list):
        report.fail("series", "Les résultats et les séries doivent être des listes.")
        series_items = []
    for index, item in enumerate(series_items or []):
        path = f"series[{index}]"
        current = _object(item, SERIES_KEYS, path, report)
        if current is None or any(key not in current for key in SERIES_KEYS):
            continue
        family_series = _choice(current["famille_serie"], SERIES, "Famille de série", path + ".famille_serie", report)
        axes = []
        if not isinstance(current["axes"], list):
            report.fail(path + ".axes", "Les axes et les points doivent être des listes.")
        else:
            for axis_index, axis in enumerate(current["axes"]):
                axis_path = f"{path}.axes[{axis_index}]"
                prepared = _object(axis, AXIS_KEYS, axis_path, report)
                if prepared is None or any(key not in prepared for key in AXIS_KEYS):
                    continue
                name = _text(prepared["nom"], axis_path + ".nom", "Nom d'axe", report, required=True)
                if name:
                    axes.append({"nom": name, "unite": _text(prepared["unite"], axis_path + ".unite", "Unité d'axe", report)})
        points = []
        if not isinstance(current["points"], list):
            report.fail(path + ".points", "Les axes et les points doivent être des listes.")
        else:
            for point_index, point in enumerate(current["points"]):
                point_path = f"{path}.points[{point_index}]"
                produit, parametre = _identity(point, products)
                prepared = _object(point, POINT_KEYS, point_path, report, produit, parametre)
                if prepared is None or any(key not in prepared for key in POINT_KEYS):
                    if isinstance(prepared, dict) and prepared.get("presence") in {"absente", "inconnue"}:
                        _clear(prepared, point_path, report, produit, parametre)
                    continue
                coordinates = _coordinates(prepared["coordonnees"], point_path + ".coordonnees", report, produit, parametre)
                family = _attach(prepared, products, formulations, point_path, report, produit, parametre)
                value = _value(prepared, point_path, report, produit, parametre)
                if coordinates is None or value is None:
                    continue
                points.append({
                    **_resolve(prepared, catalogue, family, warnings, point_path, report, produit, parametre, coordinate=True),
                    **value,
                    "produit_temp_id": prepared["produit_temp_id"],
                    "formulation_temp_id": prepared["formulation_temp_id"],
                    "coordonnees": coordinates,
                    "origine": "serie",
                })
        temp_id = _text(current["temp_id"], path + ".temp_id", "Identifiant de série", report, required=True)
        if temp_id and family_series:
            series.append({
                "temp_id": temp_id,
                "famille_serie": family_series,
                "libelle": _text(current["libelle"], path + ".libelle", "Libellé de série", report),
                "methode": _text(current["methode"], path + ".methode", "Méthode de série", report),
                "norme": _text(current["norme"], path + ".norme", "Norme de série", report),
                "axes": axes,
                "points": points,
            })
    laboratories = []
    laboratory_items = raw.get("laboratoires_essais")
    if "laboratoires_essais" in raw and not isinstance(laboratory_items, list):
        report.fail("laboratoires_essais", "Les laboratoires d'essai doivent être une liste.")
        laboratory_items = []
    for index, item in enumerate(laboratory_items or []):
        path = f"laboratoires_essais[{index}]"
        current = _object(item, LAB_KEYS, path, report)
        if current is None or any(key not in current for key in LAB_KEYS):
            continue
        if current["portee"] != "essai":
            report.fail(path + ".portee", "Le laboratoire formulateur ne se confond pas avec le laboratoire d'essai.")
            continue
        name = _text(current["nom"], path + ".nom", "Laboratoire d'essai", report, required=True)
        if name:
            laboratories.append({"nom": name, "portee": "essai"})
    contradictions = []
    contradiction_items = raw.get("contradictions")
    warning_items = raw.get("avertissements")
    if "contradictions" in raw and not isinstance(contradiction_items, list):
        report.fail("contradictions", "Les avertissements et contradictions doivent être des listes.")
        contradiction_items = []
    if "avertissements" in raw and not isinstance(warning_items, list):
        report.fail("avertissements", "Les avertissements et contradictions doivent être des listes.")
        warning_items = []
    for index, item in enumerate(contradiction_items or []):
        path = f"contradictions[{index}]"
        current = _object(item, CONTRADICTION_KEYS, path, report)
        if current is None or any(key not in current for key in CONTRADICTION_KEYS):
            continue
        subject = _text(current["sujet"], path + ".sujet", "Sujet de contradiction", report, required=True)
        detail = _text(current["detail"], path + ".detail", "Détail de contradiction", report, required=True)
        if subject and detail:
            contradictions.append({"sujet": subject, "detail": detail})
    source_warnings = _string_list(warning_items or [], "avertissements", "Avertissement", report) if isinstance(warning_items, list) else []
    detected_family = None
    if document is not None and "famille_code" in document:
        detected_family = _nullable_text(document["famille_code"], "document.famille_code", "Famille détectée", report)
        if detected_family and detected_family not in catalogue[3]:
            _remember(warnings, f"Famille non cataloguée : {detected_family}.")
    report.raise_if_any()
    interpretation = {
        "produits": products,
        "resultats": results,
        "series": series,
        "laboratoires_essais": laboratories,
        "auteurs": _string_list(raw.get("auteurs"), "auteurs", "Auteur", report),
        "organisations_emettrices": _string_list(raw.get("organisations_emettrices"), "organisations_emettrices", "Organisation émettrice", report),
        "contradictions": contradictions,
        "avertissements_source": source_warnings,
        "avertissements": warnings,
        "publie": False,
    }
    report.raise_if_any()
    return {
        "revision_id": int(revision_id),
        "confidentialite": row[2],
        "empreinte_import": _fingerprint(raw),
        "schema_version": SCHEMA_VERSION,
        "prompt_version": PROMPT_VERSION,
        "interpretation": interpretation,
        "avertissements": warnings,
        "publie": False,
    }


def _public(row: tuple, reprise: bool) -> dict:
    interpretation = row[4] or {}
    return {
        "extraction_id": int(row[0]),
        "revision_id": int(row[1]),
        "statut": row[2],
        "schema_version": row[3],
        "prompt_version": row[5],
        "importe_par": row[6],
        "importe_le": row[7].isoformat() if row[7] is not None else "",
        "avertissements": row[8] or [],
        "interpretation": interpretation,
        "reprise": reprise,
        "publie": False,
    }


def store(connection, revision_id: int, payload: dict, author: str) -> dict:
    author = str(author or "").strip()
    if not author:
        raise FtpDocumentError("Auteur de l'import absent.")
    checked = control(connection, revision_id, payload)
    connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)", (f"ftp-extraction-{int(revision_id)}",))
    existing = connection.execute(
        """
        SELECT id, revision_id, statut, schema_version, interpretation, prompt_version,
               importe_par, importe_le, avertissements
        FROM referentiel.extraction
        WHERE revision_id = %s AND empreinte_import = %s
        """,
        (int(revision_id), checked["empreinte_import"]),
    ).fetchone()
    if existing is not None:
        return _public(existing, True)
    _mark(connection, "ftp_extraction")
    try:
        created = connection.execute(
            """
            INSERT INTO referentiel.extraction (
                revision_id, statut, schema_version, brut, prompt_version, importe_par,
                importe_le, avertissements, interpretation, empreinte_import
            ) VALUES (%s, 'interpretee', %s, %s, %s, %s, now(), %s, %s, %s)
            RETURNING id, revision_id, statut, schema_version, interpretation, prompt_version,
                      importe_par, importe_le, avertissements
            """,
            (
                int(revision_id),
                SCHEMA_VERSION,
                Json(payload),
                PROMPT_VERSION,
                author,
                Json(checked["avertissements"]),
                Json(checked["interpretation"]),
                checked["empreinte_import"],
            ),
        ).fetchone()
        connection.execute(
            """
            INSERT INTO referentiel.evenement (revision_id, type_evenement, auteur, detail)
            VALUES (%s, 'extraction', %s, %s)
            """,
            (int(revision_id), author, checked["empreinte_import"]),
        )
        _release(connection, "ftp_extraction")
    except Exception as exc:
        _rollback_mark(connection, "ftp_extraction")
        if "revision figee" in str(exc):
            raise FtpDocumentError("Cette révision est liée à une version publiée.") from exc
        if getattr(exc, "sqlstate", None) == "23505":
            raced = connection.execute(
                """
                SELECT id, revision_id, statut, schema_version, interpretation, prompt_version,
                       importe_par, importe_le, avertissements
                FROM referentiel.extraction
                WHERE revision_id = %s AND empreinte_import = %s
                """,
                (int(revision_id), checked["empreinte_import"]),
            ).fetchone()
            return _public(raced, True)
        raise
    return _public(created, False)


def extraction_detail(connection, extraction_id: int) -> dict:
    row = connection.execute(
        """
        SELECT id, revision_id, statut, schema_version, interpretation, prompt_version,
               importe_par, importe_le, avertissements, brut
        FROM referentiel.extraction
        WHERE id = %s AND empreinte_import <> ''
        """,
        (int(extraction_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Extraction introuvable.")
    public = _public(row[:9], False)
    public["brut"] = row[9]
    return public


def list_extractions(connection, revision_id: int) -> list[dict]:
    rows = connection.execute(
        """
        SELECT id, revision_id, statut, schema_version, interpretation, prompt_version,
               importe_par, importe_le, avertissements
        FROM referentiel.extraction
        WHERE revision_id = %s AND empreinte_import <> ''
        ORDER BY id
        """,
        (int(revision_id),),
    ).fetchall()
    return [_public(row, False) for row in rows]
