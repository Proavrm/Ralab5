"""Classification commune du référentiel FTP.

Famille, catégorie et type de produit restent trois niveaux distincts.
Le libellé documentaire d'origine n'est pas remplacé par le libellé normalisé.
"""
from __future__ import annotations

import copy
import json
import re

from app.services.ftp_catalogue import fold_label

BITUMINOUS_CATEGORIES = (
    ("asphaltes_coules", "Asphaltes coulés"),
    ("autres_produits_bitumineux", "Autres produits bitumineux"),
)

ENROBE_TYPES = (
    ("BB", "BB", True, ()),
    ("BBSG", "BBSG", True, ()),
    ("BBME", "BBME", True, ()),
    ("BBM", "BBM", True, ()),
    ("BBTM", "BBTM", True, ()),
    ("BBDr", "BBDr", True, ("BBDR",)),
    ("BBA", "BBA", True, ()),
    ("GB", "GB", True, ()),
    ("EME", "EME", True, ()),
    ("BBMA", "BBMA", False, ()),
    ("BBMB", "BBMB", False, ()),
)

GRANULAT_TYPES = {
    "sables": (
        ("roule", "Roulé"),
        ("concasse", "Concassé"),
        ("mixte", "Mixte"),
    ),
    "gravillons": (
        ("roule", "Roulé"),
        ("concasse", "Concassé"),
        ("mixte", "Mixte"),
    ),
    "graves": (
        ("naturelle", "Naturelle"),
        ("concasse", "Concassée"),
        ("recomposee", "Recomposée"),
    ),
    "fillers": (
        ("calcaire", "Calcaire"),
        ("siliceux", "Siliceux"),
    ),
}

RUTTING_MOTIF = (
    "En-tête du tableau d'orniérage. Condition d'essai, pas un résultat de teneur en vides."
)


def _execute(connection, sql: str, params=None):
    if hasattr(connection, "exec_driver_sql"):
        return connection.exec_driver_sql(sql, params or ())
    return connection.execute(sql, params or ())


def _table_ready(connection) -> bool:
    row = _execute(connection, "SELECT to_regclass('referentiel.type_produit')").fetchone()
    return bool(row and row[0])


def ensure_product_types(connection) -> int:
    """Complète les catégories et les types déjà connus. Ne remplace aucun libellé."""
    if not _table_ready(connection):
        return 0
    created = 0
    for code, label in BITUMINOUS_CATEGORIES:
        row = _execute(
            connection,
            """
            INSERT INTO referentiel.categorie (famille_id, code, libelle)
            SELECT f.id, %s, %s
            FROM referentiel.famille f
            WHERE f.code = 'bitumineux'
            ON CONFLICT (famille_id, code) DO NOTHING
            RETURNING id
            """,
            (code, label),
        ).fetchone()
        if row:
            created += 1
    for code, label, established, synonyms in ENROBE_TYPES:
        row = _execute(
            connection,
            """
            INSERT INTO referentiel.type_produit (categorie_id, code, libelle, etabli)
            SELECT c.id, %s, %s, %s
            FROM referentiel.categorie c
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE f.code = 'bitumineux' AND c.code = 'enrobes'
            ON CONFLICT (categorie_id, code) DO NOTHING
            RETURNING id
            """,
            (code, label, established),
        ).fetchone()
        if row:
            created += 1
        for synonym in synonyms:
            _execute(
                connection,
                """
                INSERT INTO referentiel.type_produit_synonyme (type_produit_id, libelle)
                SELECT t.id, %s
                FROM referentiel.type_produit t
                JOIN referentiel.categorie c ON c.id = t.categorie_id
                JOIN referentiel.famille f ON f.id = c.famille_id
                WHERE f.code = 'bitumineux' AND c.code = 'enrobes' AND t.code = %s
                ON CONFLICT (type_produit_id, libelle) DO NOTHING
                """,
                (synonym, code),
            )
    for category, types in GRANULAT_TYPES.items():
        for code, label in types:
            row = _execute(
                connection,
                """
                INSERT INTO referentiel.type_produit (categorie_id, code, libelle, etabli)
                SELECT c.id, %s, %s, TRUE
                FROM referentiel.categorie c
                JOIN referentiel.famille f ON f.id = c.famille_id
                WHERE f.code = 'granulats' AND c.code = %s
                ON CONFLICT (categorie_id, code) DO NOTHING
                RETURNING id
                """,
                (code, label, category),
            ).fetchone()
            if row:
                created += 1
    return created


def _type_index(connection) -> dict:
    rows = _execute(
        connection,
        """
        SELECT t.id, t.code, c.id, c.code, c.libelle, f.id, f.code, f.libelle
        FROM referentiel.type_produit t
        JOIN referentiel.categorie c ON c.id = t.categorie_id
        JOIN referentiel.famille f ON f.id = c.famille_id
        """,
    ).fetchall()
    records = {
        int(row[0]): {
            "id": int(row[0]),
            "code": row[1],
            "categorie_id": int(row[2]),
            "categorie_code": row[3],
            "categorie_libelle": row[4],
            "famille_id": int(row[5]),
            "famille_code": row[6],
            "famille_libelle": row[7],
        }
        for row in rows
    }
    index: dict[str, dict] = {}
    ambiguous: set[str] = set()

    def add(key: str, record: dict) -> None:
        if not key or key in ambiguous:
            return
        current = index.get(key)
        if current and current["id"] != record["id"]:
            ambiguous.add(key)
            index.pop(key, None)
            return
        index[key] = record

    for record in records.values():
        add(fold_label(record["code"]), record)
    synonyms = _execute(
        connection,
        "SELECT type_produit_id, libelle FROM referentiel.type_produit_synonyme",
    ).fetchall()
    for type_id, label in synonyms:
        record = records.get(int(type_id))
        if record:
            add(fold_label(label), record)
    return index


def family_compatible(text: str, record: dict) -> bool:
    folded = fold_label(text)
    if not folded:
        return True
    allowed = {
        fold_label(record["famille_code"]),
        fold_label(record["famille_libelle"]),
        fold_label(record["categorie_code"]),
        fold_label(record["categorie_libelle"]),
    }
    return folded in allowed


def link_references(connection) -> int:
    """Renseigne les clés lorsque le libellé correspond à un type établi. Le texte d'origine reste."""
    if not _table_ready(connection):
        return 0
    index = _type_index(connection)
    rows = _execute(
        connection,
        """
        SELECT id, famille, categorie
        FROM referentiel.reference_production
        WHERE type_produit_id IS NULL
        """,
    ).fetchall()
    linked = 0
    for reference_id, family_text, category_text in rows:
        record = index.get(fold_label(category_text))
        if record is None or not family_compatible(family_text, record):
            continue
        _execute(
            connection,
            """
            UPDATE referentiel.reference_production
            SET famille_id = %s, categorie_id = %s, type_produit_id = %s
            WHERE id = %s AND type_produit_id IS NULL
            """,
            (record["famille_id"], record["categorie_id"], record["id"], int(reference_id)),
        )
        linked += 1
    return linked


def site_match(label: str, sites: list[dict]) -> dict | None:
    phrase = fold_label(label)
    if not phrase:
        return None
    hits = []
    for site in sites:
        name = fold_label(site.get("nom"))
        if not name:
            continue
        if name == phrase or (len(name) >= 8 and name in phrase):
            hits.append(site)
    identities = {int(site["id"]) for site in hits}
    if len(identities) != 1:
        return None
    return hits[0]


def _as_dict(value) -> dict:
    if isinstance(value, str):
        value = json.loads(value)
    return value if isinstance(value, dict) else {}


def prepare_draft(contenu: dict, sites: list[dict] | None = None, types: dict | None = None) -> tuple[dict, bool]:
    """Corrige le brouillon. L'objet original de chaque information reste intact."""
    data = copy.deepcopy(_as_dict(contenu))
    changed = False
    level = None
    for item in data.get("resultats") or []:
        original = dict(item.get("original") or {})
        label = fold_label(original.get("libelle"))
        context = fold_label(f"{original.get('methode') or ''} {original.get('emplacement') or ''}")
        if "vides" in label and "ornier" in context and item.get("section") != "condition":
            item["section"] = "condition"
            item["resolution"] = "documentaire"
            item["parametre_code"] = ""
            item["motif"] = RUTTING_MOTIF
            corrected = dict(item.get("corrige") or {})
            corrected["nature"] = "condition_essai"
            item["corrige"] = corrected
            item["original"] = original
            changed = True
        if "formulation" in label and "niveau" in label:
            found = re.search(r"niveau\s+([0-9]+)", label)
            if found:
                level = int(found.group(1))
    if level is not None and not isinstance(data.get("niveau_formulation"), dict):
        source = next(
            (
                item.get("original") or {}
                for item in data.get("resultats") or []
                if "formulation" in fold_label((item.get("original") or {}).get("libelle"))
                and "niveau" in fold_label((item.get("original") or {}).get("libelle"))
            ),
            {},
        )
        data["niveau_formulation"] = {
            "valeur": level,
            "provenance": "document",
            "libelle": source.get("libelle") or "",
        }
        changed = True
    family = dict(data.get("famille") or {})
    if types and family.get("categorie_code") == "enrobes" and not family.get("type_code"):
        name = str((data.get("produit") or {}).get("nom") or "")
        token = fold_label(name.split()[0] if name.split() else "")
        record = types.get(token)
        if record and record.get("categorie_code") == "enrobes":
            family["type_code"] = record["code"]
            data["famille"] = family
            changed = True
    known = site_match(
        ((data.get("identification_complementaire") or {}).get("sites") or [{}])[0].get("valeur")
        if (data.get("identification_complementaire") or {}).get("sites")
        else "",
        sites or [],
    )
    if known:
        complement = dict(data.get("identification_complementaire") or {})
        places = []
        for place in complement.get("sites") or []:
            current = dict(place)
            if current.get("entite_id") in (None, ""):
                current["entite_id"] = int(known["id"])
                changed = True
            places.append(current)
        if places:
            complement["sites"] = places
            data["identification_complementaire"] = complement
        actors = []
        for actor in data.get("acteurs") or []:
            current = dict(actor)
            if current.get("role") == "site" and current.get("entite_id") in (None, "") and fold_label(current.get("nom")) == fold_label(places[0].get("valeur") if places else ""):
                current["entite_id"] = int(known["id"])
                changed = True
            actors.append(current)
        data["acteurs"] = actors
    return data, changed


def correct_drafts(connection) -> int:
    if not _table_ready(connection):
        return 0
    sites = [
        {"id": int(row[0]), "nom": row[1]}
        for row in _execute(connection, "SELECT id, nom FROM referentiel.site").fetchall()
    ]
    types = _type_index(connection)
    rows = _execute(
        connection,
        """
        SELECT b.extraction_id, b.contenu, rev.nom_original
        FROM referentiel.verification_brouillon b
        JOIN referentiel.revision_documentaire rev ON rev.id = b.revision_id
        """,
    ).fetchall()
    corrected = 0
    for extraction_id, contenu, filename in rows:
        if "hydrovia" in fold_label(filename):
            continue
        prepared, changed = prepare_draft(contenu, sites, types)
        if not changed:
            continue
        _execute(
            connection,
            """
            UPDATE referentiel.verification_brouillon
            SET contenu = %s::jsonb
            WHERE extraction_id = %s
            """,
            (json.dumps(prepared, ensure_ascii=False), int(extraction_id)),
        )
        corrected += 1
    return corrected
