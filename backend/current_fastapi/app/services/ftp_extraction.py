"""Importation manuelle d'une extraction FTP. Aucune publication."""
from __future__ import annotations

import hashlib
import json

from psycopg.types.json import Json

from app.services.ftp_document_depot import FtpDocumentError
from app.services.ftp_prompt import PROMPT_VERSION, SCHEMA_VERSION

NATURES = {"mesure", "exigence", "minimale", "maximale", "nominale", "information"}
TYPES = {"numerique", "texte", "classification", "booleen", "intervalle"}
PRESENCES = {"connue", "absente", "inconnue"}
OPERATORS = {"egal", "superieur", "superieur_egal", "inferieur", "inferieur_egal", "intervalle"}
SERIES = {"granulometrie", "composition", "pcg", "module", "fatigue", "ornierage", "autre"}
DOCUMENT_KEYS = {"revision_id", "nom_original", "empreinte_sha256", "famille_code", "indice", "date_emission"}
PRODUCT_KEYS = {
    "temp_id", "designation", "reference", "famille_code", "categorie", "fabricant",
    "fournisseur", "sites", "domaines_emploi", "formulations",
}
FORMULATION_KEYS = {"temp_id", "designation", "laboratoire_formulateur", "sites"}
VALUE_KEYS = {
    "produit_temp_id", "formulation_temp_id", "parametre_code", "libelle", "nature",
    "type_donnee", "presence", "operateur", "valeur", "valeur_min", "valeur_max",
    "valeur_texte", "valeur_bool", "unite_originale", "conditions", "methode", "norme",
    "page", "emplacement",
}
POINT_KEYS = VALUE_KEYS | {"coordonnees"}
CONDITION_KEYS = {"libelle", "valeur", "unite"}
SERIES_KEYS = {"temp_id", "famille_serie", "libelle", "methode", "norme", "axes", "points"}
AXIS_KEYS = {"nom", "unite"}
LAB_KEYS = {"nom", "portee"}
CONTRADICTION_KEYS = {"sujet", "detail"}
ROOT_KEYS = {
    "schema_version", "prompt_version", "document", "produits", "resultats", "series",
    "laboratoires_essais", "auteurs", "organisations_emettrices", "avertissements", "contradictions",
}


def _object(value, keys: set[str], label: str) -> dict:
    if not isinstance(value, dict):
        raise FtpDocumentError(f"{label} doit être un objet.")
    unknown = sorted(set(value) - keys)
    missing = sorted(keys - set(value))
    if unknown:
        raise FtpDocumentError(f"Champ inconnu dans {label} : {unknown[0]}.")
    if missing:
        raise FtpDocumentError(f"Champ absent dans {label} : {missing[0]}.")
    return value


def _text(value, label: str, required: bool = False) -> str:
    if value is None:
        if required:
            raise FtpDocumentError(f"{label} absent.")
        return ""
    if not isinstance(value, str):
        raise FtpDocumentError(f"{label} doit être un texte.")
    text = value.strip()
    if required and not text:
        raise FtpDocumentError(f"{label} absent.")
    return text


def _nullable_text(value, label: str) -> str | None:
    if value is None:
        return None
    return _text(value, label)


def _string_list(value, label: str) -> list[str]:
    if not isinstance(value, list):
        raise FtpDocumentError(f"{label} doit être une liste.")
    return [_text(item, label, required=True) for item in value]


def _choice(value, allowed: set[str], label: str) -> str:
    text = _text(value, label, required=True)
    if text not in allowed:
        raise FtpDocumentError(f"{label} incompatible : {text}.")
    return text


def _number(value, label: str):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FtpDocumentError(f"{label} doit être numérique.")
    return value


def _page(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise FtpDocumentError("La page doit être un entier.")
    if value < 1:
        raise FtpDocumentError("La page doit être positive.")
    return value


def _conditions(value) -> list[dict]:
    if not isinstance(value, list):
        raise FtpDocumentError("Les conditions doivent être une liste.")
    items = []
    for item in value:
        raw = _object(item, CONDITION_KEYS, "condition")
        items.append({
            "libelle": _text(raw["libelle"], "Libellé de condition", required=True),
            "valeur": _text(raw["valeur"], "Valeur de condition", required=True),
            "unite": _text(raw["unite"], "Unité de condition"),
        })
    return items


def _clear(raw: dict) -> None:
    for key in ("valeur", "valeur_min", "valeur_max", "valeur_texte", "valeur_bool"):
        if raw[key] is not None:
            if raw["presence"] != "connue" and raw[key] == 0:
                raise FtpDocumentError("Une valeur absente ne peut pas être remplacée par zéro.")
            raise FtpDocumentError("Une valeur absente ou inconnue doit rester nulle.")
    if raw["operateur"] is not None:
        raise FtpDocumentError("Une valeur absente ou inconnue n'a pas d'opérateur.")


def _known_value(raw: dict) -> dict:
    kind = raw["type_donnee"]
    operator = raw["operateur"]
    if kind == "numerique":
        if operator not in {"egal", "superieur", "superieur_egal", "inferieur", "inferieur_egal"}:
            raise FtpDocumentError("Opérateur numérique incompatible.")
        if any(raw[key] is not None for key in ("valeur_min", "valeur_max", "valeur_texte", "valeur_bool")):
            raise FtpDocumentError("Une mesure numérique ne porte que sa valeur.")
        return {"valeur": _number(raw["valeur"], "Valeur")}
    if kind == "intervalle":
        if operator != "intervalle":
            raise FtpDocumentError("Un intervalle utilise l'opérateur intervalle.")
        if raw["valeur"] is not None or raw["valeur_texte"] is not None or raw["valeur_bool"] is not None:
            raise FtpDocumentError("Un intervalle ne porte que ses deux bornes.")
        low = _number(raw["valeur_min"], "Borne minimale")
        high = _number(raw["valeur_max"], "Borne maximale")
        if low > high:
            raise FtpDocumentError("L'intervalle est incohérent.")
        return {"valeur_min": low, "valeur_max": high}
    if kind == "booleen":
        if operator != "egal" or not isinstance(raw["valeur_bool"], bool):
            raise FtpDocumentError("Un booléen attend la valeur vrai ou faux.")
        if any(raw[key] is not None for key in ("valeur", "valeur_min", "valeur_max", "valeur_texte")):
            raise FtpDocumentError("Un booléen ne porte que sa valeur logique.")
        return {"valeur_bool": raw["valeur_bool"]}
    if kind in {"texte", "classification"}:
        if operator != "egal":
            raise FtpDocumentError("Un texte utilise l'opérateur égal.")
        if any(raw[key] is not None for key in ("valeur", "valeur_min", "valeur_max", "valeur_bool")):
            raise FtpDocumentError("Un texte ne porte que sa valeur textuelle.")
        return {"valeur_texte": _text(raw["valeur_texte"], "Valeur textuelle", required=True)}
    raise FtpDocumentError("Type de donnée incompatible.")


def _value(raw: dict, label: str) -> dict:
    presence = _choice(raw["presence"], PRESENCES, "Présence")
    nature = _choice(raw["nature"], NATURES, "Nature")
    kind = _choice(raw["type_donnee"], TYPES, "Type de donnée")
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
        "unite_originale": _text(raw["unite_originale"], "Unité"),
        "conditions": _conditions(raw["conditions"]),
        "methode": _text(raw["methode"], "Méthode"),
        "norme": _text(raw["norme"], "Norme"),
        "page": _page(raw["page"]),
        "emplacement": _text(raw["emplacement"], "Emplacement"),
    }
    if presence != "connue":
        probe = dict(raw)
        probe["presence"] = presence
        _clear(probe)
        return base
    operator = _choice(raw["operateur"], OPERATORS, "Opérateur")
    base["operateur"] = operator
    base.update(_known_value({**raw, "type_donnee": kind, "operateur": operator}))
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
        item["labels"].add(libelle.casefold())
        if synonyme:
            item["labels"].add(synonyme.casefold())
            by_label.setdefault(synonyme.casefold(), set()).add(int(parametre_id))
        by_label.setdefault(libelle.casefold(), set()).add(int(parametre_id))
        by_label.setdefault(code.casefold(), set()).add(int(parametre_id))
        if famille:
            item["familles"].add(famille)
    units = {row[0].casefold() for row in connection.execute("SELECT symbole FROM referentiel.unite").fetchall() if row[0]}
    families = {row[0] for row in connection.execute("SELECT code FROM referentiel.famille").fetchall()}
    return by_code, by_label, units, families


def _resolve(raw: dict, catalogue, famille_code: str, warnings: list[str]) -> dict:
    by_code, by_label, units, _families = catalogue
    code = _text(raw["parametre_code"], "Code paramètre")
    label = _text(raw["libelle"], "Libellé paramètre")
    if not code and not label:
        raise FtpDocumentError("Paramètre sans libellé.")
    found = by_code.get(code) if code else None
    resolution = "connu" if found else "inconnu"
    if found is None and label:
        matches = by_label.get(label.casefold(), set())
        if len(matches) == 1:
            found = next(item for item in by_code.values() if item["id"] in matches)
            resolution = "connu"
        elif len(matches) > 1:
            resolution = "ambigu"
            warnings.append(f"Libellé ambigu : {label}.")
    if found is None and resolution != "ambigu":
        warnings.append(f"Paramètre non catalogué : {label or code}.")
    if found is not None and found["familles"] and famille_code and famille_code not in found["familles"]:
        resolution = "hors_famille"
        warnings.append(f"Paramètre hors famille : {found['code']}.")
    unit = _text(raw["unite_originale"], "Unité")
    if unit and unit.casefold() not in units:
        warnings.append(f"Unité non cataloguée : {unit}.")
    return {
        "parametre_id": None if found is None or resolution == "hors_famille" else found["id"],
        "parametre_code": found["code"] if found and resolution != "ambigu" else code,
        "libelle": label or (found["libelle"] if found else code),
        "resolution": resolution,
    }


def _products(payload: dict) -> tuple[list[dict], dict]:
    if not isinstance(payload["produits"], list):
        raise FtpDocumentError("Les produits doivent être une liste.")
    products = []
    formulations = {}
    seen = set()
    for item in payload["produits"]:
        raw = _object(item, PRODUCT_KEYS, "produit")
        temp_id = _text(raw["temp_id"], "Identifiant de produit", required=True)
        if temp_id in seen:
            raise FtpDocumentError("Identifiant de produit répété.")
        seen.add(temp_id)
        forms = []
        if not isinstance(raw["formulations"], list):
            raise FtpDocumentError("Les formulations doivent être une liste.")
        form_ids = set()
        for form in raw["formulations"]:
            current = _object(form, FORMULATION_KEYS, "formulation")
            form_id = _text(current["temp_id"], "Identifiant de formulation", required=True)
            if form_id in form_ids:
                raise FtpDocumentError("Identifiant de formulation répété.")
            form_ids.add(form_id)
            prepared = {
                "temp_id": form_id,
                "designation": _text(current["designation"], "Désignation de formulation", required=True),
                "laboratoire_formulateur": _nullable_text(current["laboratoire_formulateur"], "Laboratoire formulateur"),
                "sites": _string_list(current["sites"], "Site de formulation"),
            }
            forms.append(prepared)
            formulations[(temp_id, form_id)] = prepared
        products.append({
            "temp_id": temp_id,
            "designation": _text(raw["designation"], "Désignation de produit", required=True),
            "reference": _text(raw["reference"], "Référence"),
            "famille_code": _nullable_text(raw["famille_code"], "Famille"),
            "categorie": _nullable_text(raw["categorie"], "Catégorie"),
            "fabricant": _nullable_text(raw["fabricant"], "Fabricant"),
            "fournisseur": _nullable_text(raw["fournisseur"], "Fournisseur"),
            "sites": _string_list(raw["sites"], "Site"),
            "domaines_emploi": _string_list(raw["domaines_emploi"], "Domaine d'emploi"),
            "formulations": forms,
        })
    return products, formulations


def _attach(raw: dict, products: list[dict], formulations: dict) -> str:
    temp_id = _text(raw["produit_temp_id"], "Produit du résultat", required=True)
    product = next((item for item in products if item["temp_id"] == temp_id), None)
    if product is None:
        raise FtpDocumentError("Le résultat cite un produit absent.")
    form_id = raw["formulation_temp_id"]
    if form_id is not None:
        form_id = _text(form_id, "Formulation du résultat", required=True)
        if (temp_id, form_id) not in formulations:
            raise FtpDocumentError("Le résultat cite une formulation absente.")
    return product["famille_code"] or ""


def control(connection, revision_id: int, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise FtpDocumentError("Le résultat doit être un objet JSON.")
    raw = _object(payload, ROOT_KEYS, "résultat")
    if raw["schema_version"] != SCHEMA_VERSION:
        raise FtpDocumentError(f"Schéma incompatible. Attendu : {SCHEMA_VERSION}.")
    if raw["prompt_version"] != PROMPT_VERSION:
        raise FtpDocumentError(f"Version de prompt incompatible. Attendu : {PROMPT_VERSION}.")
    document = _object(raw["document"], DOCUMENT_KEYS, "document")
    if isinstance(document["revision_id"], bool) or not isinstance(document["revision_id"], int):
        raise FtpDocumentError("Identifiant de révision incompatible.")
    if document["revision_id"] != int(revision_id):
        raise FtpDocumentError("Le résultat ne correspond pas au document actif.")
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
        raise FtpDocumentError("Document introuvable.")
    if _text(document["nom_original"], "Nom original", required=True) != row[0]:
        raise FtpDocumentError("Le nom cité ne correspond pas au document actif.")
    if _text(document["empreinte_sha256"], "Empreinte", required=True) != row[1]:
        raise FtpDocumentError("L'empreinte citée ne correspond pas au document actif.")
    warnings = []
    catalogue = _catalogue(connection)
    products, formulations = _products(raw)
    for product in products:
        if product["famille_code"] and product["famille_code"] not in catalogue[3]:
            warnings.append(f"Famille non cataloguée : {product['famille_code']}.")
    if not isinstance(raw["resultats"], list) or not isinstance(raw["series"], list):
        raise FtpDocumentError("Les résultats et les séries doivent être des listes.")
    results = []
    for item in raw["resultats"]:
        current = _object(item, VALUE_KEYS, "résultat technique")
        family = _attach(current, products, formulations)
        results.append({
            **_resolve(current, catalogue, family, warnings),
            **_value(current, "résultat"),
            "produit_temp_id": current["produit_temp_id"],
            "formulation_temp_id": current["formulation_temp_id"],
            "origine": "resultat",
        })
    series = []
    for item in raw["series"]:
        current = _object(item, SERIES_KEYS, "série")
        family_series = _choice(current["famille_serie"], SERIES, "Famille de série")
        if not isinstance(current["axes"], list) or not isinstance(current["points"], list):
            raise FtpDocumentError("Les axes et les points doivent être des listes.")
        axes = []
        for axis in current["axes"]:
            prepared = _object(axis, AXIS_KEYS, "axe")
            axes.append({
                "nom": _text(prepared["nom"], "Nom d'axe", required=True),
                "unite": _text(prepared["unite"], "Unité d'axe"),
            })
        points = []
        for point in current["points"]:
            prepared = _object(point, POINT_KEYS, "point")
            if not isinstance(prepared["coordonnees"], dict) or not prepared["coordonnees"]:
                raise FtpDocumentError("Un point de série doit porter ses coordonnées.")
            coordinates = {}
            for key, value in prepared["coordonnees"].items():
                if not isinstance(key, str) or isinstance(value, (dict, list, bool)) or value is None:
                    raise FtpDocumentError("Coordonnée de série incompatible.")
                coordinates[key] = value
            family = _attach(prepared, products, formulations)
            points.append({
                **_resolve(prepared, catalogue, family, warnings),
                **_value(prepared, "point"),
                "produit_temp_id": prepared["produit_temp_id"],
                "formulation_temp_id": prepared["formulation_temp_id"],
                "coordonnees": coordinates,
                "origine": "serie",
            })
        series.append({
            "temp_id": _text(current["temp_id"], "Identifiant de série", required=True),
            "famille_serie": family_series,
            "libelle": _text(current["libelle"], "Libellé de série"),
            "methode": _text(current["methode"], "Méthode de série"),
            "norme": _text(current["norme"], "Norme de série"),
            "axes": axes,
            "points": points,
        })
    laboratories = []
    if not isinstance(raw["laboratoires_essais"], list):
        raise FtpDocumentError("Les laboratoires d'essai doivent être une liste.")
    for item in raw["laboratoires_essais"]:
        current = _object(item, LAB_KEYS, "laboratoire d'essai")
        if current["portee"] != "essai":
            raise FtpDocumentError("Le laboratoire formulateur ne se confond pas avec le laboratoire d'essai.")
        laboratories.append({"nom": _text(current["nom"], "Laboratoire d'essai", required=True), "portee": "essai"})
    contradictions = []
    if not isinstance(raw["contradictions"], list) or not isinstance(raw["avertissements"], list):
        raise FtpDocumentError("Les avertissements et contradictions doivent être des listes.")
    for item in raw["contradictions"]:
        current = _object(item, CONTRADICTION_KEYS, "contradiction")
        contradictions.append({
            "sujet": _text(current["sujet"], "Sujet de contradiction", required=True),
            "detail": _text(current["detail"], "Détail de contradiction", required=True),
        })
    source_warnings = _string_list(raw["avertissements"], "Avertissement")
    detected_family = _nullable_text(document["famille_code"], "Famille détectée")
    if detected_family and detected_family not in catalogue[3]:
        warnings.append(f"Famille non cataloguée : {detected_family}.")
    interpretation = {
        "produits": products,
        "resultats": results,
        "series": series,
        "laboratoires_essais": laboratories,
        "auteurs": _string_list(raw["auteurs"], "Auteur"),
        "organisations_emettrices": _string_list(raw["organisations_emettrices"], "Organisation émettrice"),
        "contradictions": contradictions,
        "avertissements_source": source_warnings,
        "avertissements": warnings,
        "publie": False,
    }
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
    connection.execute("SAVEPOINT ftp_extraction")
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
        connection.execute("RELEASE SAVEPOINT ftp_extraction")
    except Exception as exc:
        connection.execute("ROLLBACK TO SAVEPOINT ftp_extraction")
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
