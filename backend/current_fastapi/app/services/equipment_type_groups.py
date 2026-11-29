"""Qualification des types par famille homogène.

L'analyse ne écrit aucun champ. L'application n'écrit que equipment_type,
et seulement pour les matériels explicitement gardés dans un groupe.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.database import connect_db, get_db_path
from app.services.equipment_inventory_reprise import (
    InventoryRepriseError,
    _ensure_backup,
    _insert_log,
    compare_code_alias,
    insert_reprise_batch,
    inventory_path,
    list_reprise_batches,
    read_inventory_rows,
)
from app.services.equipment_park_closure import pending_review_codes
from app.services.metrology_reference_import import load_workbook_readonly, norm_code
from app.services.equipment_type_catalog import explain_equipment_type, fold_text, recognized_types

# Familles les plus précises d'abord.
# (id, canonique, confiance, motifs, exclusions, règle, clé de modèle)
_FAMILIES: tuple[tuple[str, str, str, tuple[str, ...], tuple[str, ...], str, str], ...] = (
    ("support-comparateur", "Support de comparateur", "moyenne", ("support", "comparateur"), (), "Désignation « support de comparateur », distincte du comparateur.", ""),
    ("dame-compactage", "Dame de compactage", "forte", ("dame",), ("moule",), "Désignation dame de compactage, distincte du moule.", "dame_proctor"),
    ("moule-proctor", "Moule Proctor", "forte", ("moule", "proctor"), ("dame",), "Désignation moule Proctor, distincte de la dame.", ""),
    ("corps-moule", "Corps de moule", "moyenne", ("corps", "moule"), ("cbr", "proctor"), "Désignation corps de moule, distincte du moule CBR et du moule Proctor.", ""),
    ("piston-compactage", "Piston de compactage", "moyenne", ("piston", "compactage"), ("dame",), "Désignation piston de compactage, distincte de la dame.", ""),
    ("piston-demoulage", "Piston de démoulage", "moyenne", ("piston", "demoulage"), (), "Désignation piston de démoulage.", ""),
    ("anneau-surcharge", "Anneau de surcharge", "forte", ("anneau", "surcharge"), ("dynam",), "Désignation anneau de surcharge.", "anneau_surcharge"),
    ("plateau-gonflement", "Plateau de gonflement", "forte", ("plateau", "gonflement"), (), "Désignation plateau de gonflement.", "plateau_gonflement"),
    ("disque-espacement", "Disque d'espacement", "forte", ("disque", "espacement"), ("moule",), "Désignation disque d'espacement, distincte du moule CBR.", "disque_cbr"),
    ("westergaard", "Westergaard", "forte", ("westergaard",), (), "Désignation Westergaard. Aucun équipement existant n'est reclassé sans ce mot.", ""),
    ("plaque-dynamique", "Plaque dynamique", "moyenne", ("plaque", "dynamique"), ("chargement",), "Désignation plaque dynamique légère (PDL), distincte de la Dynaplaque et de la plaque de portance.", ""),
    ("plaque-chargement", "Plaque de chargement", "forte", ("plaque", "chargement"), ("dynamique",), "Désignation plaque de chargement.", "plaque_600"),
    ("plaque-portance", "Plaque de portance", "moyenne", ("plaque", "portance"), ("dynamique", "chargement"), "Désignation plaque de portance, distincte de la plaque dynamique.", ""),
    ("poutre-benkelman", "Poutre de Benkelman", "forte", ("benkelman",), (), "Désignation poutre de Benkelman.", "poutre_benkelman"),
    ("vase-dewar", "Vase Dewar", "forte", ("dewar",), (), "Désignation vase Dewar.", "vase_dewar"),
    ("batteuse-penetrometre", "Batteuse de pénétromètre", "moyenne", ("batteuse", "penetrometre"), (), "Désignation batteuse de pénétromètre, distincte du pénétromètre.", ""),
    ("penetrometre-dynamique", "Pénétromètre dynamique", "moyenne", ("penetrometre", "dynamique"), ("cone",), "Désignation pénétromètre dynamique, distincte du pénétromètre à cône.", ""),
    ("penetrometre-semi", "Pénétromètre semi-automatique", "moyenne", ("penetrometre", "semi"), ("cone", "dynamique"), "Désignation pénétromètre semi-automatique, distincte du pénétromètre à cône.", ""),
    ("moule-cbr", "Moule CBR", "moyenne", ("moule", "cbr"), ("disque", "dame"), "Désignation moule CBR. La variante (EU) reste sous le même nom canonique.", "moule_cbr"),
    ("malaxeur-couteaux", "Malaxeur à couteaux", "moyenne", ("malaxeur", "couteau"), (), "Désignation malaxeur à couteaux, distincte du malaxeur à mortier.", ""),
    ("malaxeur-mortier", "Malaxeur à mortier", "moyenne", ("malaxeur", "mortier"), (), "Désignation malaxeur à mortier, distincte du malaxeur à couteaux.", ""),
    ("regle-araser", "Règle à araser", "forte", ("regle", "araser"), (), "Désignation règle à araser.", "regle_araser"),
    ("pied-coulisse", "Pied à coulisse", "moyenne", ("pied", "coulisse"), (), "Désignation pied à coulisse. Les graphies proches convergent vers ce nom.", ""),
    ("thermometre-verification", "Thermomètre", "moyenne", ("thermometre", "verification"), (), "Désignation thermomètre de vérification. Le nom enregistré reste Thermomètre.", ""),
    ("thermometre", "Thermomètre", "moyenne", ("thermometre",), ("verification",), "Désignation thermomètre.", ""),
    ("agitateur-magnetique", "Agitateur magnétique", "moyenne", ("agitateur", "magnetique"), (), "Désignation agitateur magnétique, distincte de l'agitateur électrique et de l'agitateur à secousses.", ""),
    ("agitateur-secousses", "Agitateur à secousses", "moyenne", ("agitateur", "secousse"), (), "Désignation agitateur à secousses.", ""),
    ("agitateur-electrique", "Agitateur électrique", "moyenne", ("agitateur", "electrique"), (), "Désignation agitateur électrique.", ""),
    ("tamis", "Tamis", "moyenne", ("tamis",), ("fond",), "Désignation tamis. Les diamètres restent dans la même famille.", ""),
    ("fond-tamis", "Fond 315 mm", "moyenne", ("fond",), ("tamis",), "Désignation fond, accessoire distinct du tamis.", ""),
    ("balance", "Balance", "moyenne", ("balance",), (), "Désignation balance.", ""),
    ("comparateur", "Comparateur", "moyenne", ("comparateur",), ("support",), "Désignation comparateur. Les supports restent hors du groupe.", ""),
    ("etuve", "Étuve", "moyenne", ("etuve",), (), "Désignation étuve.", ""),
    ("agitateur", "Agitateur", "moyenne", ("agitateur",), ("magnetique", "secousse", "electrique"), "Désignation agitateur, sans variante plus précise.", ""),
    ("grille", "Grille", "moyenne", ("grille",), ("tamis",), "Désignation grille. La catégorie source Tamis ne fusionne pas ce groupe avec Tamis.", ""),
    ("pompe", "Pompe", "moyenne", ("pompe",), (), "Désignation pompe.", ""),
    ("verin", "Vérin", "moyenne", ("verin",), (), "Désignation vérin.", ""),
    ("pales", "Pales", "moyenne", ("pales",), (), "Désignation pales.", ""),
    ("presse", "Presse", "moyenne", ("presse",), (), "Désignation presse.", ""),
    ("compacteur", "Compacteur", "moyenne", ("compacteur",), (), "Désignation compacteur.", ""),
    ("tariere", "Tarière", "moyenne", ("tariere",), (), "Désignation tarière.", ""),
    ("masse", "Masse", "moyenne", ("masse",), ("etalon",), "Désignation masse de vérification.", ""),
    ("pycnometre", "Pycnomètre", "moyenne", ("pycnometre",), (), "Désignation pycnomètre.", ""),
    ("gammadensimetre", "Gammadensimètre", "forte", ("gammadens",), (), "Désignation gammadensimètre.", ""),
    ("dynaplaque", "Dynaplaque", "forte", ("dynaplaque",), ("westergaard",), "Désignation Dynaplaque, distincte de la plaque dynamique légère (PDL).", ""),
    ("carotteuse", "Carotteuse", "forte", ("carotteuse",), (), "Désignation carotteuse.", ""),
    ("obturateur", "Obturateur réseau", "moyenne", ("obturateur",), (), "Désignation obturateur réseau.", ""),
    ("cales-portance", "Cales de portance", "moyenne", ("cales", "portance"), (), "Désignation cales de portance.", ""),
    ("cales-verification", "Cales de vérification", "moyenne", ("cales", "verification"), ("portance",), "Désignation cales de vérification.", ""),
    ("cale-traitement", "Cale de traitement", "moyenne", ("cale", "traitement"), (), "Désignation cale de traitement.", ""),
    ("canne-branchement", "Canne de branchement", "moyenne", ("canne", "branchement"), (), "Désignation canne de branchement.", ""),
    ("pot-centrifugation", "Pot de centrifugation", "moyenne", ("pot", "centrifug"), (), "Désignation pot de centrifugation.", ""),
    ("micro-ondes", "Micro-ondes", "moyenne", ("micro", "onde"), (), "Désignation micro-ondes.", ""),
    ("perforateur", "Perforateur", "moyenne", ("perforateur",), (), "Désignation perforateur.", ""),
    ("chauffage", "Chauffage", "moyenne", ("chauffage",), (), "Désignation chauffage.", ""),
    ("distributeur-automatique", "Distributeur automatique", "moyenne", ("distributeur", "automatique"), ("bleu",), "Désignation distributeur automatique, distincte du distributeur de bleu.", ""),
    ("systeme-levage", "Système de levage", "moyenne", ("levage",), (), "Désignation système de levage.", ""),
    ("panier-hydrostatique", "Panier de pesée hydrostatique", "moyenne", ("panier", "hydrostatique"), (), "Désignation panier de pesée hydrostatique.", ""),
)

_FUSION_RISKS = {
    "tamis": "315 mm et 200 mm restent le même type. Aucune mention toile métallique ou tôle perforée dans les désignations. Non fusionné avec Grille ni Fond.",
    "grille": "Catégorie source Tamis, désignation Grille : groupe séparé de Tamis.",
    "fond-tamis": "Accessoire. Non qualifié Tamis.",
    "moule-cbr": "La variante (EU) reste sous le canonique Moule CBR. Non fusionné avec Disque d'espacement ni Dame de compactage.",
    "dame-compactage": "Non fusionné avec Moule Proctor ni Moule CBR.",
    "moule-proctor": "Non fusionné avec Dame de compactage.",
    "disque-espacement": "Non fusionné avec Moule CBR.",
    "plaque-portance": "Non fusionné avec Plaque dynamique ni Plaque de chargement.",
    "plaque-dynamique": "Non fusionné avec Plaque de portance ni Plaque de chargement.",
    "plaque-chargement": "Non fusionné avec Plaque dynamique ni Plaque de portance.",
    "penetrometre-dynamique": "Non fusionné avec le pénétromètre à cône, la batteuse ou le pénétromètre semi-automatique.",
    "penetrometre-semi": "Non fusionné avec le pénétromètre à cône ni le pénétromètre dynamique.",
    "batteuse-penetrometre": "Non fusionné avec le pénétromètre.",
    "comparateur": "Les supports de comparateur sont hors de ce groupe.",
    "thermometre": "Les thermomètres de vérification forment un groupe séparé, avec le même nom canonique.",
    "thermometre-verification": "Même nom canonique Thermomètre, groupe séparé des thermomètres d'usage.",
    "agitateur-magnetique": "Non fusionné avec l'agitateur électrique ni l'agitateur à secousses.",
    "agitateur-electrique": "Non fusionné avec l'agitateur magnétique ni l'agitateur à secousses.",
    "agitateur-secousses": "Non fusionné avec l'agitateur magnétique ni l'agitateur électrique.",
    "support-comparateur": "Non fusionné avec Comparateur.",
    "malaxeur-couteaux": "Non fusionné avec le malaxeur à mortier.",
    "malaxeur-mortier": "Non fusionné avec le malaxeur à couteaux.",
    "distributeur-automatique": "Non fusionné avec le distributeur de bleu.",
    "corps-moule": "Non fusionné avec Moule CBR ni Moule Proctor.",
    "pied-coulisse": "Pied à coulisse, Pied a coulisse et Pied coulisse aboutissent au même nom.",
}

_CRYPTIC = frozenset({"neba", "elios", "hera"})
_CONFIDENCE_ORDER = {"forte": 0, "moyenne": 1, "faible": 2}
_EXCLUDED_GROUP_IDS = frozenset({"tamis"})
_EXCLUDED_CODES = frozenset({
    "200B300",
    "200F084",
    "RA EL 001",
    "RA HE 001",
    "RA CV/PL 001",
    "RA TA 077",
    "RA SC 001",
})
_CANONICAL_LABELS = {
    "bati pesee hyfrostatique": "Bâti de pesée hydrostatique",
    "echelles": "Échelles",
    "groupe electrogene": "Groupe électrogène",
}


def _tokens(text: str) -> list[str]:
    return [token for token in re.split(r"[^a-z0-9]+", fold_text(text)) if token]


def _has(text: str, needle: str) -> bool:
    folded = fold_text(text)
    needle_folded = fold_text(needle)
    if " " in needle_folded:
        return needle_folded in folded
    return any(token == needle_folded or token.startswith(needle_folded) for token in _tokens(folded))


def _family_matches(text: str) -> tuple[list[tuple], list[tuple]]:
    hits = []
    blocked = []
    for family in _FAMILIES:
        _fid, _canonical, _confidence, needles, excludes, _rule, _model = family
        if not all(_has(text, needle) for needle in needles):
            continue
        if any(_has(text, needle) for needle in excludes):
            blocked.append(family)
        else:
            hits.append(family)
    return hits, blocked


def _clean_label(value: str) -> str:
    return " ".join(str(value or "").split())


def _model_view(template: dict | None) -> dict:
    if not template:
        return {"available": False, "operational": False, "label": "", "name": "", "review_status": "", "catalog_key": ""}
    status = template.get("review_status") or ""
    operational = status == "valide" and bool(template.get("active"))
    if operational:
        label = "Modèle de vérification compatible disponible"
    elif status == "a_valider":
        label = "Modèle existant mais À valider"
    else:
        label = "Modèle non utilisable"
    return {
        "available": True,
        "operational": operational,
        "label": label,
        "name": template.get("name") or "",
        "review_status": status,
        "catalog_key": template.get("catalog_key") or "",
    }


def _member(row: dict, designation: str, source_label: str, rule: str) -> dict:
    return {
        "equipment_id": row["id"],
        "code": row.get("code") or "",
        "designation": designation,
        "ralab_label": row.get("label") or "",
        "source_label": source_label,
        "category": row.get("category") or "",
        "source_category": "",
        "rule": rule,
        "default_checked": True,
        "warning": "",
    }


def _individual(row: dict, designation: str, source_label: str, reason: str, detail: str, possible: list[str]) -> dict:
    return {
        "equipment_id": row["id"],
        "code": row.get("code") or "",
        "designation": designation or row.get("label") or "",
        "ralab_label": row.get("label") or "",
        "source_label": source_label,
        "category": row.get("category") or "",
        "reason": reason,
        "detail": detail,
        "possible_types": possible,
    }


def _possible_types(text: str) -> list[str]:
    hits, _blocked = _family_matches(text)
    names = [family[1] for family in hits]
    catalog, _rule = _catalog_rule(text, "", "")
    if catalog and catalog not in names:
        names.append(catalog)
    return names


def _catalog_rule(designation: str, code: str, notes: str) -> tuple[str, str]:
    label, rule = explain_equipment_type({
        "code": code,
        "label": designation,
        "notes": "",
        "domain": "",
        "category": "",
    })
    if label:
        return label or "", rule
    label, rule = explain_equipment_type({
        "code": "",
        "label": "",
        "notes": notes,
        "domain": "",
        "category": "",
    })
    return label or "", rule


def build_type_qualification(path: Path | None = None, conn: sqlite3.Connection | None = None) -> dict:
    """Regroupe les matériels sans type. N'écrit rien."""
    source = path or inventory_path()
    rows = read_inventory_rows(source)
    from app.services.equipment_inventory_reprise import _open_core

    db, own = _open_core(conn)
    db.row_factory = sqlite3.Row
    try:
        equipment = [
            dict(row)
            for row in db.execute(
                """SELECT * FROM qualite_equipment
                   WHERE equipment_type IS NULL OR trim(equipment_type) = ''
                   ORDER BY code, id"""
            )
        ]
        known_types = {
            str(row[0])
            for row in db.execute(
                """SELECT DISTINCT equipment_type FROM qualite_equipment
                   WHERE equipment_type IS NOT NULL AND trim(equipment_type) <> ''"""
            )
            if row[0]
        }
        templates = []
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "qualite_metrology_check_template" in tables:
            templates = [
                dict(row)
                for row in db.execute(
                    """SELECT id, catalog_key, name, equipment_type, review_status, active
                       FROM qualite_metrology_check_template
                       WHERE catalog_key IS NOT NULL AND trim(catalog_key) <> ''"""
                )
            ]
        batches = list_reprise_batches(db)
    finally:
        if own:
            db.close()
    by_template = {}
    for template in templates:
        key = template.get("catalog_key")
        if key and (key not in by_template or template.get("active")):
            by_template[key] = template
    source_groups: dict[str, list[dict]] = {}
    for row in rows:
        source_groups.setdefault(row["code"], []).append(row)

    pending: dict[str, list[dict]] = {}
    family_members: dict[str, list[dict]] = {family[0]: [] for family in _FAMILIES}
    family_exceptions: dict[str, list[dict]] = {family[0]: [] for family in _FAMILIES}
    individual: list[dict] = []

    pending_review = 0
    review_codes = pending_review_codes()
    for row in equipment:
        code = str(row.get("code") or "").strip()
        if code in review_codes:
            pending_review += 1
            continue
        source_rows = source_groups.get(code, [])
        unique = len(source_rows) == 1
        source_label = source_rows[0].get("label") or "" if unique else ""
        source_category = source_rows[0].get("category") or "" if unique else ""
        source_notes = source_rows[0].get("notes") or "" if unique else ""
        ralab_label = row.get("label") or ""
        notes = " ".join(part for part in (row.get("notes") or "", source_notes) if part)
        if len(source_rows) > 1:
            labels = {_clean_label(item.get("label") or "") for item in source_rows}
            labels.discard("")
            signature = {
                tuple((item.get(key) or "") for key in ("label", "serial", "status", "location"))
                for item in source_rows
            }
            contradictory = len(signature) > 1
            reason = "données contradictoires" if contradictory else "code non discriminant"
            detail = "Plusieurs lignes source portent ce code, avec des valeurs différentes." if contradictory else "Plusieurs lignes source identiques portent ce code."
            individual.append(_individual(row, ralab_label, " / ".join(sorted(labels)), reason, detail, []))
            continue
        if unique and ralab_label.strip() and source_label.strip() and fold_text(ralab_label) != fold_text(source_label):
            possible = _possible_types(ralab_label) + [item for item in _possible_types(source_label) if item not in _possible_types(ralab_label)]
            individual.append(_individual(
                row,
                ralab_label,
                source_label,
                "source différente de RaLab",
                f"RaLab « {ralab_label} », source « {source_label} ».",
                list(dict.fromkeys(possible)),
            ))
            continue
        designation = _clean_label(source_label or ralab_label)
        folded = fold_text(designation)
        if not folded:
            individual.append(_individual(row, "", source_label, "manque d'information", "Ni la désignation RaLab ni la source ne portent de libellé.", []))
            continue
        if folded in _CRYPTIC or folded == fold_text(code) or len(folded) <= 2:
            individual.append(_individual(
                row,
                designation,
                source_label,
                "désignation trop générique" if folded in _CRYPTIC or len(folded) <= 2 else "code non discriminant",
                "Le libellé ne permet pas de choisir un type.",
                [],
            ))
            continue
        hits, blocked = _family_matches(designation)
        distinct = {family[1] for family in hits}
        if len(distinct) > 1:
            individual.append(_individual(
                row,
                designation,
                source_label,
                "plusieurs types possibles",
                "Plusieurs familles correspondent à la même désignation.",
                sorted(distinct),
            ))
            continue
        catalog_label, catalog_rule = _catalog_rule(designation, "", notes)
        if len(hits) == 1:
            family = hits[0]
            member = _member(row, designation, source_label, catalog_rule or family[5])
            member["source_category"] = source_category
            if notes and len(notes) <= 80:
                note_hits, _note_blocked = _family_matches(notes)
                note_types = {item[1] for item in note_hits}
                if note_types and family[1] not in note_types:
                    member["warning"] = "Les notes indiquent une autre famille."
                    member["default_checked"] = False
            if catalog_label and catalog_label != family[1]:
                specific = catalog_label not in {"Tamis", "Balance", "Pénétromètre", "Masse", "Malaxeur"}
                if specific and not any(_has(designation, part) for part in fold_text(catalog_label).split()):
                    member["warning"] = member["warning"] or f"Règle catalogue « {catalog_label} » non retenue."
            family_members[family[0]].append(member)
            for other in blocked:
                if other[1] != family[1]:
                    family_exceptions[other[0]].append({
                        "equipment_id": row["id"],
                        "code": code,
                        "designation": designation,
                        "reason": f"Rattaché à {family[1]}, hors de {other[1]}.",
                    })
            continue
        key = folded
        pending.setdefault(key, []).append({
            "row": row,
            "designation": designation,
            "source_label": source_label,
            "source_category": source_category,
            "rule": catalog_rule,
            "catalog_label": catalog_label,
        })

    groups = []
    for family in _FAMILIES:
        members = family_members[family[0]]
        if not members:
            continue
        groups.append(_pack_group(family, members, family_exceptions[family[0]], by_template, known_types))
    for folded, items in pending.items():
        labels = [item["designation"] for item in items]
        canonical = max(set(labels), key=labels.count)
        if len(items) == 1 and " " not in folded and len(folded) < 8:
            row = items[0]["row"]
            individual.append(_individual(
                row,
                items[0]["designation"],
                items[0]["source_label"],
                "désignation trop générique",
                "Libellé isolé, sans famille déjà reconnue.",
                [items[0]["catalog_label"]] if items[0]["catalog_label"] else [],
            ))
            continue
        family = (
            "label-" + re.sub(r"[^a-z0-9]+", "-", folded).strip("-"),
            canonical,
            "moyenne",
            (),
            (),
            "Désignation identique sur tous les matériels du groupe.",
            "",
        )
        members = []
        for item in items:
            member = _member(item["row"], item["designation"], item["source_label"], item["rule"] or family[5])
            member["source_category"] = item["source_category"]
            members.append(member)
        groups.append(_pack_group(family, members, [], by_template, known_types))

    groups.sort(key=lambda item: (_CONFIDENCE_ORDER.get(item["confidence"], 9), -item["count"], item["proposed_type"]))
    qualifiable = sum(item["count"] for item in groups if item["confidence"] in {"forte", "moyenne"})
    new_types = sorted({item["proposed_type"] for item in groups if item["new_type"]})
    fusion = [
        {"type": item["proposed_type"], "risk": item["fusion_risk"]}
        for item in groups
        if item["fusion_risk"]
    ]
    return {
        "analyzed": len(equipment),
        "summary": {
            "analyzed": len(equipment),
            "groups": len(groups),
            "qualifiable": qualifiable,
            "individual": len(individual),
            "pending_review": pending_review,
            "new_types": new_types,
        },
        "groups": groups,
        "individual": individual,
        "fusion_risks": fusion,
        "batches": batches,
        "code_alias": compare_code_alias(path=source),
        "source_file": source.name,
    }


def _canonical_type(label: str) -> str:
    return _CANONICAL_LABELS.get(fold_text(label), label)


def _pack_group(family: tuple, members: list[dict], exceptions: list[dict], templates: dict, known_types: set[str]) -> dict:
    fid, canonical, confidence, _needles, _excludes, rule, catalog_key = family
    canonical = _canonical_type(canonical)
    designations: dict[str, int] = {}
    for member in members:
        designations[member["designation"]] = designations.get(member["designation"], 0) + 1
    known = known_types | set(recognized_types())
    warnings = [member for member in members if member["warning"] or not member["default_checked"]]
    return {
        "id": fid,
        "proposed_type": canonical,
        "confidence": confidence,
        "rule": rule,
        "count": len(members),
        "codes": [member["code"] for member in members],
        "designations": [{"label": label, "count": count} for label, count in sorted(designations.items(), key=lambda item: (-item[1], item[0]))],
        "examples": [member["designation"] for member in members[:4]],
        "model": _model_view(templates.get(catalog_key)),
        "new_type": canonical not in known,
        "fusion_risk": _FUSION_RISKS.get(fid, ""),
        "exceptions": exceptions + [
            {
                "equipment_id": member["equipment_id"],
                "code": member["code"],
                "designation": member["designation"],
                "reason": member["warning"],
            }
            for member in warnings
        ],
        "members": members,
    }


def apply_type_group(
    group_id: str,
    equipment_ids: list[int],
    *,
    confirmed: bool = False,
    applied_by: Optional[str] = None,
    path: Path | None = None,
    site_scope: str = "SP",
) -> dict:
    """Écrit le type canonique du groupe pour les lignes cochées."""
    report = build_type_qualification(path)
    group = next((item for item in report["groups"] if item["id"] == group_id), None)
    if group is None or group["confidence"] == "faible":
        raise InventoryRepriseError("Ce groupe ne peut pas être appliqué.")
    allowed = {member["equipment_id"]: member for member in group["members"]}
    chosen = []
    for equipment_id in equipment_ids:
        member = allowed.get(equipment_id)
        if member is None or member["code"] in pending_review_codes():
            raise InventoryRepriseError("Un matériel coché ne fait pas partie d'un groupe applicable.")
        chosen.append(member)
    if not chosen:
        raise InventoryRepriseError("Aucun matériel sélectionné.")
    plan = {
        "group_id": group_id,
        "proposed_type": group["proposed_type"],
        "confidence": group["confidence"],
        "rule": group["rule"],
        "equipment_count": len(chosen),
        "written": False,
        "batch_code": "",
        "items": [
            {
                "equipment_id": member["equipment_id"],
                "code": member["code"],
                "old_type": "",
                "new_type": group["proposed_type"],
            }
            for member in chosen
        ],
    }
    if not confirmed:
        return plan
    from app.services.equipment_inventory_reprise import _refuse_sqlite_backup_write

    _refuse_sqlite_backup_write()
    conn = connect_db()
    conn.row_factory = sqlite3.Row
    try:
        backup_id = _ensure_backup(conn, applied_by)
        now = datetime.now().isoformat(timespec="seconds")
        batch_code = "phase-3.2-" + datetime.now().strftime("%Y%m%dT%H%M%S")
        scope = insert_reprise_batch(conn, batch_code, "3.2", now, backup_id, report["source_file"], site_scope)
        written = 0
        for member in chosen:
            current = conn.execute(
                "SELECT equipment_type, code FROM qualite_equipment WHERE id=?",
                [member["equipment_id"]],
            ).fetchone()
            if current is None:
                continue
            old = str(current["equipment_type"] or "")
            if old.strip():
                continue
            conn.execute(
                "UPDATE qualite_equipment SET equipment_type=?, updated_at=? WHERE id=?",
                [group["proposed_type"], now, member["equipment_id"]],
            )
            _insert_log(
                conn,
                {
                    "equipment_id": member["equipment_id"],
                    "code": current["code"] or member["code"],
                    "field": "equipment_type",
                    "old_value": "",
                    "new_value": group["proposed_type"],
                    "confidence": group["confidence"],
                    "suggestion_rule": f"{group['rule']} | désignation source : {member['designation']}",
                    "match_method": "qualification de famille",
                },
                report["source_file"],
                now,
                applied_by,
                backup_id,
                decision="take_source",
                batch_id=batch_code,
                site_scope=scope,
            )
            written += 1
        if written == 0:
            conn.rollback()
            batch_code = ""
        else:
            conn.commit()
    finally:
        conn.close()
    plan["written"] = written > 0
    plan["equipment_count"] = written
    plan["batch_code"] = batch_code
    return plan


def plan_validated_types(path: Path | None = None) -> dict:
    """Lots validés de la phase 3.2. Le groupe Tamis et les cas individuels restent dehors."""
    report = build_type_qualification(path)
    selected = []
    for group in report["groups"]:
        if group["id"] in _EXCLUDED_GROUP_IDS or group["confidence"] not in {"forte", "moyenne"}:
            continue
        members = [member for member in group["members"] if member["code"] not in _EXCLUDED_CODES]
        if not members:
            continue
        selected.append({
            "id": group["id"],
            "proposed_type": group["proposed_type"],
            "confidence": group["confidence"],
            "rule": group["rule"],
            "count": len(members),
            "new_type": group["new_type"],
            "members": members,
        })
    equipment_ids = [member["equipment_id"] for group in selected for member in group["members"]]
    if len(equipment_ids) != len(set(equipment_ids)):
        raise InventoryRepriseError("Un matériel apparaît dans deux groupes.")
    tamis = next((group for group in report["groups"] if group["id"] == "tamis"), None)
    return {
        "analyzed": report["summary"]["analyzed"],
        "groups": len(selected),
        "equipment": len(equipment_ids),
        "canonical_types": sorted({group["proposed_type"] for group in selected}),
        "new_types": sorted({group["proposed_type"] for group in selected if group["new_type"]}),
        "excluded_tamis": 0 if tamis is None else tamis["count"],
        "excluded_individual": len(report["individual"]),
        "remaining_without_type": report["summary"]["analyzed"] - len(equipment_ids),
        "source_file": report["source_file"],
        "selected": selected,
        "written": False,
        "batch_code": "",
    }


def apply_validated_types(*, confirmed: bool = False, applied_by: Optional[str] = None, path: Path | None = None, site_scope: str = "SP") -> dict:
    """Écrit un seul lot de types. Aucun autre champ n'est modifié."""
    if confirmed:
        from app.services.equipment_inventory_reprise import _refuse_sqlite_backup_write

        _refuse_sqlite_backup_write()
    plan = plan_validated_types(path)
    public = {key: value for key, value in plan.items() if key != "selected"}
    if not confirmed:
        return public
    if plan["excluded_tamis"] < 1 and path is None:
        raise InventoryRepriseError("Le groupe Tamis est introuvable : écriture interrompue.")
    conn = connect_db()
    conn.row_factory = sqlite3.Row
    try:
        backup_id = _ensure_backup(conn, applied_by)
        now = datetime.now().isoformat(timespec="seconds")
        batch_code = "phase-3.2-" + datetime.now().strftime("%Y%m%dT%H%M%S")
        scope = insert_reprise_batch(conn, batch_code, "3.2", now, backup_id, plan["source_file"], site_scope)
        written = 0
        for group in plan["selected"]:
            for member in group["members"]:
                if member["code"] in _EXCLUDED_CODES or group["id"] in _EXCLUDED_GROUP_IDS:
                    continue
                current = conn.execute(
                    """SELECT code, label, status, serial_number, labo_code, supplier,
                              metrology_required, equipment_type
                       FROM qualite_equipment WHERE id=?""",
                    [member["equipment_id"]],
                ).fetchone()
                if current is None or str(current["equipment_type"] or "").strip():
                    continue
                conn.execute(
                    "UPDATE qualite_equipment SET equipment_type=?, updated_at=? WHERE id=?",
                    [group["proposed_type"], now, member["equipment_id"]],
                )
                _insert_log(
                    conn,
                    {
                        "equipment_id": member["equipment_id"],
                        "code": current["code"] or member["code"],
                        "field": "equipment_type",
                        "old_value": "",
                        "new_value": group["proposed_type"],
                        "confidence": group["confidence"],
                        "suggestion_rule": f"{group['rule']} | désignation source : {member['designation']}",
                        "match_method": "qualification de famille",
                    },
                    plan["source_file"],
                    now,
                    applied_by,
                    backup_id,
                    decision="take_source",
                    batch_id=batch_code,
                    site_scope=scope,
                )
                written += 1
        conn.commit()
    finally:
        conn.close()
    public["written"] = True
    public["equipment"] = written
    public["batch_code"] = batch_code
    return public


_SIEVE_RULE_CODES = frozenset({
    "RA TA 005", "RA TA 020", "RA TA 021", "RA TA 061", "RA TA 062", "RA TA 091",
    "RA TA 098", "RA TA 109", "RA TA 139", "RA TA 141", "RA TA 153", "RA TA 154",
})
_SIEVE_HOLD_GE20 = frozenset({
    "RA TA 071", "RA TA 072", "RA TA 073", "RA TA 074", "RA TA 075", "RA TA 076", "RA TA 140",
})
_SIEVE_ACCESSORY = "RA TA 108"
_RULE_BY_MODEL = "classification par modèle individuel"
_RULE_BY_OPENING = "classification par règle métier ouverture < 20 mm"
_TYPE_WIRE = "Tamis toile métallique"
_TYPE_PLATE = "Tamis tôle perforée"


def _mesh_opening(text: str) -> Optional[float]:
    """Ouverture de la note. La hauteur H n'est pas une ouverture."""
    raw = fold_text(text)
    named = re.search(r"ouv\.?\s*:?\s*(\d+(?:[.,]\d+)?)\s*(µm|um|mm)", raw)
    if named:
        value = float(named.group(1).replace(",", "."))
        if named.group(2) in {"µm", "um"}:
            return value / 1000.0
        return value
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*mm", raw)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _model_family(model: str) -> str:
    folded = fold_text(model)
    if folded in {"", "0", "-", "none"}:
        return "vide"
    if "toile" in folded or "tissee" in folded:
        return "toile"
    if "tole" in folded or "perfor" in folded:
        return "tole"
    return "autre"


def _single_model(rows: list[str], code: str, source: str) -> str:
    families = {_model_family(value) for value in rows}
    if len(rows) != 1 or len(families) != 1:
        raise InventoryRepriseError(f"{code} : modèle {source} absent ou contradictoire.")
    return rows[0]


def _etalonnage_models(path: Path) -> dict[str, list[str]]:
    book = load_workbook_readonly(path)
    try:
        sheet = book["Étalonnage"]
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        book.close()
    header_index = next(
        (index for index, row in enumerate(rows) if row and fold_text(row[0]) == "code"),
        None,
    )
    if header_index is None:
        raise InventoryRepriseError("L'onglet Étalonnage ne contient pas de colonne Code.")
    headers = {
        fold_text(cell): index
        for index, cell in enumerate(rows[header_index])
        if fold_text(cell)
    }
    if "modele" not in headers:
        raise InventoryRepriseError("L'onglet Étalonnage ne contient pas de colonne Modèle.")
    model_index = headers["modele"]
    found: dict[str, list[str]] = {}
    for row in rows[header_index + 1:]:
        code = norm_code(row[0] if row else "")
        if not code:
            continue
        value = row[model_index] if model_index < len(row) else ""
        found.setdefault(code, []).append("" if value is None else str(value).strip())
    return found


def plan_sieve_types(path: Path | None = None) -> dict:
    """Prépare les 140 types validés. Le seuil de 4 mm n'est pas utilisé."""
    source = path or inventory_path()
    inventory_rows: dict[str, list[str]] = {}
    for row in read_inventory_rows(source):
        inventory_rows.setdefault(norm_code(row["code"]), []).append(row.get("model_name") or "")
    etalonnage = _etalonnage_models(source)
    from app.services.equipment_inventory_reprise import _open_core

    conn, _own = _open_core()
    conn.row_factory = sqlite3.Row
    try:
        equipment = [
            dict(row)
            for row in conn.execute(
                """SELECT id, code, label, notes, equipment_type
                   FROM qualite_equipment
                   ORDER BY code, id"""
            )
        ]
    finally:
        conn.close()
    wire_model = []
    plate_model = []
    wire_rule = []
    for row in equipment:
        code = str(row["code"] or "")
        if code in _EXCLUDED_CODES or code == _SIEVE_ACCESSORY or code in _SIEVE_HOLD_GE20:
            continue
        if not fold_text(row["label"]).startswith("tamis"):
            continue
        if str(row["equipment_type"] or "").strip():
            continue
        inventory_model = _single_model(inventory_rows.get(norm_code(code), []), code, "inventaire")
        etalonnage_model = _single_model(etalonnage.get(norm_code(code), []), code, "étalonnage")
        inventory_family = _model_family(inventory_model)
        etalonnage_family = _model_family(etalonnage_model)
        if inventory_family != etalonnage_family:
            raise InventoryRepriseError(f"{code} : inventaire et étalonnage ne portent pas le même modèle.")
        opening = _mesh_opening(row["notes"] or "")
        item = {
            "equipment_id": row["id"],
            "code": code,
            "designation": row["label"],
            "opening": opening,
            "model": inventory_model,
        }
        if inventory_family == "toile":
            item["new_type"] = _TYPE_WIRE
            item["confidence"] = "forte"
            item["match_method"] = _RULE_BY_MODEL
            item["suggestion_rule"] = f"{_RULE_BY_MODEL} | modèle : {inventory_model}"
            wire_model.append(item)
        elif inventory_family == "tole":
            item["new_type"] = _TYPE_PLATE
            item["confidence"] = "forte"
            item["match_method"] = _RULE_BY_MODEL
            item["suggestion_rule"] = f"{_RULE_BY_MODEL} | modèle : {inventory_model}"
            plate_model.append(item)
        elif inventory_family == "vide" and code in _SIEVE_RULE_CODES:
            if opening is None or opening >= 20:
                raise InventoryRepriseError(f"{code} : ouverture absente ou supérieure au seuil de 20 mm.")
            item["new_type"] = _TYPE_WIRE
            item["confidence"] = "regle_metier"
            item["match_method"] = _RULE_BY_OPENING
            item["suggestion_rule"] = (
                f"{_RULE_BY_OPENING} | sans modèle individuel | ouverture : {row['notes'] or ''}"
            )
            wire_rule.append(item)
    rule_codes = {item["code"] for item in wire_rule}
    if rule_codes != _SIEVE_RULE_CODES:
        missing = sorted(_SIEVE_RULE_CODES - rule_codes)
        extra = sorted(rule_codes - _SIEVE_RULE_CODES)
        raise InventoryRepriseError(
            "Les 12 tamis de la règle d'ouverture ne correspondent pas à la liste validée "
            f"(absents : {', '.join(missing) or '—'} ; en trop : {', '.join(extra) or '—'})."
        )
    selected_codes = [item["code"] for item in wire_model + plate_model + wire_rule]
    if len(selected_codes) != len(set(selected_codes)):
        raise InventoryRepriseError("Un matériel apparaît dans deux classifications de tamis.")
    blocked = _EXCLUDED_CODES | _SIEVE_HOLD_GE20 | {_SIEVE_ACCESSORY}
    if blocked & set(selected_codes):
        raise InventoryRepriseError("Un matériel exclu est entré dans le lot de tamis.")
    if (len(wire_model), len(plate_model), len(wire_rule)) != (104, 24, 12):
        raise InventoryRepriseError(
            "Comptes inattendus : "
            f"{len(wire_model)} toile par modèle, {len(plate_model)} tôle, {len(wire_rule)} règle d'ouverture."
        )
    return {
        "source_file": source.name,
        "toile_model": len(wire_model),
        "tole_model": len(plate_model),
        "toile_rule": len(wire_rule),
        "equipment": 140,
        "written": False,
        "batch_code": "",
        "items": wire_model + plate_model + wire_rule,
    }


def apply_sieve_types(*, confirmed: bool = False, applied_by: Optional[str] = None, path: Path | None = None, site_scope: str = "SP") -> dict:
    """Écrit les 140 types de tamis validés. Aucun autre champ métier n'est modifié."""
    if confirmed:
        from app.services.equipment_inventory_reprise import _refuse_sqlite_backup_write

        _refuse_sqlite_backup_write()
    plan = plan_sieve_types(path)
    public = {key: value for key, value in plan.items() if key != "items"}
    if not confirmed:
        return public
    conn = connect_db()
    conn.row_factory = sqlite3.Row
    try:
        backup_id = _ensure_backup(conn, applied_by)
        now = datetime.now().isoformat(timespec="seconds")
        batch_code = "phase-3.3-" + datetime.now().strftime("%Y%m%dT%H%M%S")
        scope = insert_reprise_batch(conn, batch_code, "3.3", now, backup_id, plan["source_file"], site_scope)
        written = {"model_wire": 0, "model_plate": 0, "opening_rule": 0}
        for item in plan["items"]:
            current = conn.execute(
                "SELECT * FROM qualite_equipment WHERE id=?",
                [item["equipment_id"]],
            ).fetchone()
            if current is None or str(current["code"] or "") != item["code"]:
                raise InventoryRepriseError(f"{item['code']} est introuvable.")
            if str(current["equipment_type"] or "").strip():
                raise InventoryRepriseError(f"{item['code']} a déjà un type.")
            before = {
                key: current[key]
                for key in current.keys()
                if key not in {"equipment_type", "updated_at"}
            }
            conn.execute(
                "UPDATE qualite_equipment SET equipment_type=?, updated_at=? WHERE id=?",
                [item["new_type"], now, item["equipment_id"]],
            )
            after = conn.execute(
                "SELECT * FROM qualite_equipment WHERE id=?",
                [item["equipment_id"]],
            ).fetchone()
            drifted = [
                key for key, value in before.items()
                if after[key] != value
            ]
            if drifted or after["equipment_type"] != item["new_type"]:
                raise InventoryRepriseError(f"{item['code']} : un champ autre que le type a changé.")
            _insert_log(
                conn,
                {
                    "equipment_id": item["equipment_id"],
                    "code": item["code"],
                    "field": "equipment_type",
                    "old_value": "",
                    "new_value": item["new_type"],
                    "confidence": item["confidence"],
                    "suggestion_rule": f"{item['suggestion_rule']} | désignation source : {item['designation']}",
                    "match_method": item["match_method"],
                },
                plan["source_file"],
                now,
                applied_by,
                backup_id,
                decision="take_source",
                batch_id=batch_code,
                site_scope=scope,
            )
            if item["match_method"] == _RULE_BY_OPENING:
                written["opening_rule"] += 1
            elif item["new_type"] == _TYPE_PLATE:
                written["model_plate"] += 1
            else:
                written["model_wire"] += 1
        if written != {"model_wire": 104, "model_plate": 24, "opening_rule": 12}:
            raise InventoryRepriseError("Le lot écrit ne contient pas 104, 24 et 12 valeurs.")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    public["written"] = True
    public["equipment"] = 140
    public["batch_code"] = batch_code
    public["toile_model"] = written["model_wire"]
    public["tole_model"] = written["model_plate"]
    public["toile_rule"] = written["opening_rule"]
    return public
