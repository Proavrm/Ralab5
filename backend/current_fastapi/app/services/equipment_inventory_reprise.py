"""Reprise contrôlée du parc depuis l'inventaire source.

L'analyse ne crée aucun matériel et n'écrit aucune valeur.
L'application n'écrit que les champs explicitement demandés.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook

from app.core.database import get_db_path
from app.models.qualite import STATUTS_EQ
from app.core.database import _ensure_column


def _refuse_sqlite_backup_write() -> None:
    from app.core.db_engine import PostgresAccessError, selected_engine

    if selected_engine() == "postgres":
        raise PostgresAccessError(
            "Cette reprise sauvegarde un fichier SQLite. Elle n'est pas exécutée sur PostgreSQL."
        )


def _open_core(conn=None):
    if conn is not None:
        return conn, False
    from app.core.database import connect_domain

    return connect_domain("core", get_db_path()), True
from app.services.equipment_type_catalog import explain_equipment_type, fold_text, suggest_equipment_type
from app.services.metrology_check_catalog import sources_dir

SOURCE_NAME = "suivi_materiel_laboratoire-1.xlsx"
SHEET_NAME = "Inventaire"
COMPARISONS = (
    "Identique",
    "RaLab vide / source renseignée",
    "Source vide",
    "Différent",
    "Ambigu",
    "Non applicable",
)
WRITABLE_FIELDS = (
    "label",
    "equipment_type",
    "serial_number",
    "labo_code",
    "status",
    "metrology_required",
    "supplier",
)
GENERIC_TYPES = {
    "Tamis",
    "Balance",
    "Règle",
    "Pénétromètre",
    "Masse",
    "Presse",
    "Pompe",
    "Compacteur",
    "Grille",
    "Comparateur",
    "Agitateur",
    "Étuve",
    "Thermomètre",
    "Pycnomètre",
    "Tarière",
    "Malaxeur",
    "Carotteuse",
    "Pales",
    "Vérin",
}
OBVIOUS_STATUS = {
    "en service": "En service",
    "hors service": "Hors service",
    "non utilise": "Non utilisé",
    "en maintenance": "En maintenance",
    "reforme": "Réformé",
    "archive": "Archivé",
}
REVIEW_STATUS = {
    "deplace": "Déplacé décrit une situation ou une affectation, pas l'état physique.",
    "stock": "Stock reste à qualifier avant d'être traduit en état RaLab.",
    "pret": "Prêt décrit un mouvement, pas l'état physique.",
    "hs": "HS n'est pas repris automatiquement vers un état RaLab.",
}
MODEL_LINKS = (
    ("dame_proctor", ("dame", "proctor")),
    ("plateau_gonflement", ("plateau", "gonflement")),
    ("regle_araser", ("regle", "araser")),
    ("disque_cbr", ("disque", "cbr")),
    ("disque_cbr", ("disque", "espacement")),
    ("moule_cbr", ("moule", "cbr")),
    ("plaque_600", ("plaque", "600")),
    ("plaque_600", ("plaque", "chargement")),
    ("anneau_surcharge", ("anneau", "surcharge")),
    ("tamis_trous", ("tamis", "trou")),
    ("tamis_trous", ("tamis", "maille")),
    ("casagrande", ("casagrande",)),
    ("casagrande", ("coupelle",)),
    ("penetrometre_cone", ("penetrometre", "cone")),
    ("distributeur_bleu", ("distributeur", "bleu")),
    ("vase_dewar", ("dewar",)),
    ("poutre_benkelman", ("benkelman",)),
    ("bac_epandage", ("epandage",)),
)


class InventoryRepriseError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def apply_equipment_reprise_schema(conn: sqlite3.Connection) -> None:
    from app.core.db_engine import selected_engine

    if selected_engine() == "postgres":
        return
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS qualite_equipment_reprise_backup (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            backup_path TEXT NOT NULL,
            created_on TEXT NOT NULL,
            created_by TEXT,
            equipment_count INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS qualite_equipment_reprise_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipment_id INTEGER,
            field_name TEXT NOT NULL,
            source_file TEXT,
            source_sheet TEXT,
            old_value TEXT,
            new_value TEXT,
            decision TEXT,
            applied_on TEXT NOT NULL,
            applied_by TEXT,
            backup_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS qualite_equipment_reprise_batch (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_code TEXT NOT NULL UNIQUE,
            phase TEXT NOT NULL,
            created_on TEXT NOT NULL,
            backup_id INTEGER,
            source_file TEXT
        );
        """
    )
    for name, ddl in (
        ("equipment_code", "TEXT"),
        ("confidence", "TEXT"),
        ("match_method", "TEXT"),
        ("suggestion_rule", "TEXT"),
        ("batch_id", "TEXT"),
        ("site_scope", "TEXT"),
    ):
        _ensure_column(conn, "qualite_equipment_reprise_log", name, ddl)
    _ensure_column(conn, "qualite_equipment_reprise_batch", "site_scope", "TEXT")
    _stamp_sp_scope(conn)


def _stamp_sp_scope(conn: sqlite3.Connection) -> None:
    """Marque les lots 3.1 à 3.3 comme périmètre SP. Ne touche pas au parc."""
    if not _table_ready(conn, "qualite_equipment_reprise_batch"):
        return
    conn.execute(
        """UPDATE qualite_equipment_reprise_batch
           SET site_scope='SP'
           WHERE (site_scope IS NULL OR trim(site_scope)='')
             AND (batch_code LIKE 'phase-3.1-%'
                  OR batch_code LIKE 'phase-3.2-%'
                  OR batch_code LIKE 'phase-3.3-%')"""
    )
    if not _table_ready(conn, "qualite_equipment_reprise_log"):
        return
    conn.execute(
        """UPDATE qualite_equipment_reprise_log
           SET site_scope='SP'
           WHERE (site_scope IS NULL OR trim(site_scope)='')
             AND (batch_id LIKE 'phase-3.1-%'
                  OR batch_id LIKE 'phase-3.2-%'
                  OR batch_id LIKE 'phase-3.3-%')"""
    )


def _table_ready(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        [name],
    ).fetchone()
    return row is not None


def normalize_site_scope(site_scope: str | None) -> str:
    scope = str(site_scope or "SP").strip().upper()
    if scope not in {"SP", "AUV"}:
        raise InventoryRepriseError("Périmètre inconnu. Les périmètres prévus sont SP et AUV.")
    return scope


def resolve_reprise_source(site_scope: str | None = "SP", path: Path | None = None) -> tuple[str, Path]:
    """Le classeur SP ne sert pas de source AUV. Le moteur de reprise reste le même."""
    scope = normalize_site_scope(site_scope)
    if scope == "AUV" and path is None:
        raise InventoryRepriseError(
            "Le périmètre AUV réutilise le même moteur, avec son propre classeur. Le classeur SP n'est pas repris pour AUV."
        )
    return scope, path or inventory_path()


def inventory_path() -> Path:
    return sources_dir() / SOURCE_NAME


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return str(value).strip()


def _same(left: str, right: str) -> bool:
    return fold_text(left) == fold_text(right)


def _compare(ralab: str, source: str, *, applicable: bool = True, ambiguous: bool = False) -> str:
    if not applicable:
        return "Non applicable"
    if ambiguous:
        return "Ambigu"
    if _same(ralab, source):
        return "Identique"
    if not ralab.strip() and source.strip():
        return "RaLab vide / source renseignée"
    if ralab.strip() and not source.strip():
        return "Source vide"
    return "Différent"


def _field(ralab: str, source: str, *, applicable: bool = True, ambiguous: bool = False, proposal: str = "", note: str = "", safe: bool | None = None) -> dict:
    comparison = _compare(ralab, source, applicable=applicable, ambiguous=ambiguous)
    allowed = comparison == "RaLab vide / source renseignée" and not ambiguous
    return {
        "ralab": ralab,
        "source": source,
        "comparison": comparison,
        "proposal": proposal,
        "note": note,
        "safe": bool(allowed if safe is None else safe and allowed),
    }


def _headers(row: tuple) -> dict[str, int]:
    found = {}
    for index, cell in enumerate(row):
        key = fold_text(cell).replace("°", "").replace("'", "")
        key = " ".join(key.split())
        if key:
            found[key] = index
    aliases = {
        "code": "code",
        "designation": "label",
        "n de serie": "serial",
        "localisation": "location",
        "statut": "status",
        "etalonnage": "calibration",
        "fournisseur": "supplier",
        "marque": "brand",
        "categorie": "category",
        "observations": "notes",
        "pret": "loan",
        "modele": "model_name",
    }
    columns = {}
    for raw, name in aliases.items():
        if raw in found:
            columns[name] = found[raw]
    if "code" not in columns:
        raise InventoryRepriseError("L'onglet Inventaire ne contient pas de colonne Code.")
    return columns


def read_inventory_rows(path: Path) -> list[dict]:
    if not path.exists():
        raise InventoryRepriseError(f"Classeur introuvable : {path.name}")
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        if SHEET_NAME not in book.sheetnames:
            raise InventoryRepriseError("L'onglet Inventaire est absent du classeur.")
        sheet = book[SHEET_NAME]
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        book.close()
    header_index = next(
        (index for index, row in enumerate(rows) if row and fold_text(row[0]) == "code"),
        None,
    )
    if header_index is None:
        raise InventoryRepriseError("La ligne d'en-tête Code est absente.")
    columns = _headers(rows[header_index])
    parsed = []
    for offset, row in enumerate(rows[header_index + 1:], start=header_index + 2):
        if not row or not any(cell not in (None, "") for cell in row):
            continue
        values = {name: _cell_text(row[index]) if index < len(row) else "" for name, index in columns.items()}
        if not values.get("code"):
            continue
        values["excel_row"] = offset
        parsed.append(values)
    return parsed


def _load_context(conn: sqlite3.Connection) -> dict:
    equipment = [dict(row) for row in conn.execute("SELECT * FROM qualite_equipment ORDER BY code, id")]
    labs = [str(row[0] or "").strip().upper() for row in conn.execute("SELECT code FROM laboratoires")]
    templates = []
    plans = []
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "qualite_metrology_check_template" in tables:
        templates = [
            dict(row)
            for row in conn.execute(
                """SELECT id, catalog_key, name, equipment_type, review_status, active
                   FROM qualite_metrology_check_template
                   WHERE catalog_key IS NOT NULL AND trim(catalog_key) <> ''"""
            )
        ]
    if "qualite_metrology_plan" in tables:
        plans = [dict(row) for row in conn.execute(
            "SELECT id, equipment_id, control_type, reference, active, check_template_id FROM qualite_metrology_plan"
        )]
    return {"equipment": equipment, "labs": set(labs), "templates": templates, "plans": plans}


def _status_proposal(source: str) -> tuple[str, str, bool]:
    folded = fold_text(source)
    if not folded:
        return "", "", False
    if folded in OBVIOUS_STATUS:
        return OBVIOUS_STATUS[folded], "", False
    if folded in REVIEW_STATUS:
        return "", REVIEW_STATUS[folded], True
    return "", "Statut source sans correspondance évidente.", True


def _lab_proposal(location: str, labs: set[str]) -> tuple[str, str, bool]:
    text = location.strip()
    if not text:
        return "", "", False
    code = text.upper()
    if code in labs and code not in {"RA", "BFC"}:
        return code, "Correspondance exacte avec un code laboratoire, à confirmer : la colonne source est une localisation.", True
    return "", "Laboratoire à renseigner", True


def _type_from_catalog(row: dict) -> tuple[Optional[str], str]:
    return explain_equipment_type({
        "code": row.get("code") or "",
        "label": row.get("label") or "",
        "notes": row.get("notes") or "",
        "domain": "",
        "category": "",
    })


def _type_with_category(row: dict) -> Optional[str]:
    return suggest_equipment_type({
        "code": row.get("code") or "",
        "label": row.get("label") or "",
        "notes": row.get("notes") or "",
        "domain": row.get("category") or "",
        "category": row.get("category") or "",
    })


def _matching_models(text: str, templates: list[dict]) -> list[dict]:
    folded = fold_text(text)
    if not folded:
        return []
    keys = []
    for catalog_key, needles in MODEL_LINKS:
        if all(needle in folded for needle in needles) and catalog_key not in keys:
            keys.append(catalog_key)
    by_key = {}
    for template in templates:
        key = template.get("catalog_key")
        if key in keys and (key not in by_key or template.get("active")):
            by_key[key] = template
    return [by_key[key] for key in keys if key in by_key]


def _classify_type(row: dict, templates: list[dict]) -> dict:
    designation = row.get("label") or ""
    direct, rule = _type_from_catalog(row)
    with_category = _type_with_category(row)
    models = _matching_models(" ".join([designation, direct or "", row.get("model_name") or ""]), templates)
    conflict = bool(direct and with_category and direct != with_category)
    if conflict or len(models) > 1:
        value = direct or (models[0]["equipment_type"] if models else "")
        confidence = "a_valider" if value or models else ""
    elif direct and direct not in GENERIC_TYPES:
        value = direct
        confidence = "forte"
    elif direct:
        value = direct
        confidence = "moyenne"
    elif len(models) == 1:
        value = models[0].get("equipment_type") or models[0].get("name") or ""
        confidence = "moyenne"
    else:
        value = ""
        confidence = ""
    model = models[0] if len(models) == 1 else None
    return {"value": value or "", "confidence": confidence, "model": model, "rule": rule if direct else ""}


def _model_view(info: dict) -> dict:
    model = info.get("model")
    if not model:
        return {"available": False, "operational": False, "label": "", "name": "", "review_status": "", "catalog_key": ""}
    status = model.get("review_status") or ""
    operational = status == "valide"
    if operational:
        label = "Modèle validé disponible"
    elif status == "a_valider":
        label = "Modèle existant mais À valider"
    elif status == "brouillon":
        label = "Modèle brouillon, non utilisable"
    else:
        label = "Modèle non utilisable"
    return {
        "available": True,
        "operational": operational,
        "label": label,
        "name": model.get("name") or "",
        "review_status": status,
        "catalog_key": model.get("catalog_key") or "",
    }


def _agreed(rows: list[dict], key: str) -> tuple[str, bool]:
    values = {row.get(key) or "" for row in rows}
    values.discard("")
    if len(values) > 1:
        return "", False
    if len(values) == 1:
        return next(iter(values)), True
    return "", True


def _plans_for(equipment_id: int, plans: list[dict], templates: list[dict]) -> dict:
    active = [plan for plan in plans if plan.get("equipment_id") == equipment_id and plan.get("active")]
    names = {template["id"]: template for template in templates}
    linked = []
    for plan in active:
        template = names.get(plan.get("check_template_id"))
        if template:
            linked.append({
                "name": template.get("name") or "",
                "review_status": template.get("review_status") or "",
            })
    return {
        "active_count": len(active),
        "control_types": sorted({plan.get("control_type") or "" for plan in active if plan.get("control_type")}),
        "references": sorted({plan.get("reference") or "" for plan in active if plan.get("reference")}),
        "templates": linked,
    }


def _filters(item: dict) -> list[str]:
    fields = item["fields"]
    found = []
    if not str(item["ralab"].get("equipment_type") or "").strip():
        found.append("type_manquant")
    if not str(item["ralab"].get("labo_code") or "").strip():
        found.append("laboratoire_manquant")
    if fields["serial_number"]["comparison"] == "Différent":
        found.append("serie_differente")
    if fields["label"]["comparison"] == "Différent":
        found.append("designation_differente")
    if fields["status"]["comparison"] in {"Ambigu", "Différent"}:
        found.append("statut_a_valider")
    if fields["metrology_required"]["comparison"] == "Différent":
        found.append("suivi_different")
    if item["match"] in {"conflit_source", "doublon_exact", "conflit_ralab"}:
        found.append("code_duplique")
    if any(field["safe"] for field in fields.values()):
        found.append("valeur_sure")
    return found


def build_preview(path: Path | None = None, conn: sqlite3.Connection | None = None, site_scope: str | None = "SP") -> dict:
    scope, source = resolve_reprise_source(site_scope, path)
    rows = read_inventory_rows(source)
    db, own = _open_core(conn)
    db.row_factory = sqlite3.Row
    try:
        context = _load_context(db)
        batches = list_reprise_batches(db)
    finally:
        if own:
            db.close()
    by_code: dict[str, list[dict]] = {}
    for row in context["equipment"]:
        by_code.setdefault(str(row.get("code") or "").strip(), []).append(row)
    source_groups: dict[str, list[dict]] = {}
    for row in rows:
        source_groups.setdefault(row["code"], []).append(row)
    duplicates = []
    for code, group in sorted(source_groups.items()):
        if len(group) < 2:
            continue
        signature = {
            tuple(item.get(key) or "" for key in ("label", "serial", "status", "location", "supplier", "brand", "category"))
            for item in group
        }
        duplicates.append({
            "code": code,
            "row_count": len(group),
            "exact_duplicate": len(signature) == 1,
            "lines": [
                {
                    "excel_row": item["excel_row"],
                    "label": item.get("label") or "",
                    "serial": item.get("serial") or "",
                    "status": item.get("status") or "",
                    "location": item.get("location") or "",
                    "category": item.get("category") or "",
                    "supplier": item.get("supplier") or "",
                    "brand": item.get("brand") or "",
                }
                for item in group
            ],
        })
    equipment_views = []
    for code, equipment_rows in by_code.items():
        source_rows = source_groups.get(code, [])
        critical = len(equipment_rows) > 1
        duplicate_source = len(source_rows) > 1
        contradictory = False
        if duplicate_source:
            contradictory = not next(item["exact_duplicate"] for item in duplicates if item["code"] == code)
        match = "exact"
        if critical:
            match = "conflit_ralab"
        elif not source_rows:
            match = "sans_source"
        elif duplicate_source and contradictory:
            match = "conflit_source"
        elif duplicate_source:
            match = "doublon_exact"
        blocked = match in {"conflit_ralab", "conflit_source", "doublon_exact"}
        representative = equipment_rows[0]
        agreed_label, label_ok = _agreed(source_rows, "label") if source_rows else ("", True)
        agreed_serial, serial_ok = _agreed(source_rows, "serial") if source_rows else ("", True)
        agreed_status, status_ok = _agreed(source_rows, "status") if source_rows else ("", True)
        agreed_location, location_ok = _agreed(source_rows, "location") if source_rows else ("", True)
        agreed_supplier, supplier_ok = _agreed(source_rows, "supplier") if source_rows else ("", True)
        agreed_calibration, calibration_ok = _agreed(source_rows, "calibration") if source_rows else ("", True)
        type_row = {
            "code": code,
            "label": agreed_label,
            "notes": source_rows[0].get("notes") if source_rows else "",
            "category": source_rows[0].get("category") if source_rows else "",
            "model_name": source_rows[0].get("model_name") if source_rows else "",
        }
        type_info = _classify_type(type_row, context["templates"]) if source_rows and label_ok else {"value": "", "confidence": "", "model": None}
        if source_rows and not label_ok:
            type_info = {"value": "", "confidence": "a_valider", "model": None, "rule": ""}
        status_value, status_note, status_ambiguous = _status_proposal(agreed_status)
        if not status_ok:
            status_value, status_note, status_ambiguous = "", "Les lignes source ne portent pas le même statut.", True
        lab_value, lab_note, lab_ambiguous = _lab_proposal(agreed_location, context["labs"])
        if not location_ok:
            lab_value, lab_note, lab_ambiguous = "", "Les lignes source ne portent pas la même localisation.", True
        ralab_type = str(representative.get("equipment_type") or "")
        type_safe = (
            not blocked
            and type_info["confidence"] == "forte"
            and not ralab_type.strip()
            and bool(type_info["value"])
        )
        lab_safe = False
        metro_source = "Oui" if fold_text(agreed_calibration) in {"oui", "o", "yes"} else agreed_calibration
        metro_ambiguous = not calibration_ok or (bool(agreed_calibration) and fold_text(agreed_calibration) not in {"", "oui", "o", "yes", "non"})
        ralab_metro = "Oui" if representative.get("metrology_required") else "Non"
        source_metro = "Oui" if fold_text(agreed_calibration) in {"oui", "o", "yes"} else ("" if not agreed_calibration else agreed_calibration)
        fields = {
            "code": _field(code, code if source_rows else "", ambiguous=blocked),
            "label": _field(
                str(representative.get("label") or ""),
                agreed_label,
                ambiguous=not label_ok or blocked,
            ),
            "equipment_type": _field(
                ralab_type,
                type_info["value"],
                ambiguous=type_info["confidence"] == "a_valider" or not label_ok or blocked,
                proposal=type_info["value"],
                note={"forte": "Confiance forte", "moyenne": "Confiance moyenne", "a_valider": "À valider"}.get(type_info["confidence"], ""),
                safe=type_safe,
            ),
            "serial_number": _field(
                str(representative.get("serial_number") or ""),
                agreed_serial,
                ambiguous=not serial_ok or blocked,
            ),
            "usage_scope": _field(str(representative.get("usage_scope") or ""), "", applicable=False, note="Pas de colonne usage dans l'inventaire."),
            "labo_code": _field(
                str(representative.get("labo_code") or ""),
                lab_value,
                ambiguous=lab_ambiguous or blocked,
                proposal=lab_value,
                note=lab_note,
                safe=lab_safe,
            ),
            "status": _field(
                str(representative.get("status") or ""),
                status_value or agreed_status,
                ambiguous=status_ambiguous or blocked,
                proposal=status_value,
                note=status_note,
                safe=not blocked and not status_ambiguous and not str(representative.get("status") or "").strip() and bool(status_value),
            ),
            "metrology_required": _field(
                ralab_metro,
                source_metro,
                ambiguous=metro_ambiguous or blocked,
                note="Le suivi métrologique ne change que sur validation explicite.",
                safe=False,
            ),
            "supplier": _field(
                str(representative.get("supplier") or ""),
                agreed_supplier,
                ambiguous=not supplier_ok or blocked,
                note=(source_rows[0].get("brand") or "") and f"Marque source : {source_rows[0].get('brand')}" if source_rows else "",
            ),
        }
        metro = fields["metrology_required"]
        if metro["comparison"] != "Ambigu":
            if ralab_metro == "Oui" and not source_metro:
                metro["comparison"] = "Différent"
                metro["note"] = "RaLab indique un suivi, l'inventaire ne montre rien."
            elif ralab_metro == "Non" and not source_metro:
                metro["comparison"] = "Identique"
            elif ralab_metro == "Oui" and fold_text(source_metro) in {"oui", "o", "yes"}:
                metro["comparison"] = "Identique"
        metro["safe"] = False
        if not source_rows:
            for key, field in fields.items():
                if key == "usage_scope":
                    continue
                field["comparison"] = "Source vide" if key != "code" else "Différent"
                field["safe"] = False
        equipment_views.append({
            "equipment_id": representative["id"],
            "ralab_ids": [row["id"] for row in equipment_rows],
            "code": code,
            "match": match,
            "blocked": blocked,
            "source_rows": len(source_rows),
            "ralab": {
                "label": representative.get("label") or "",
                "equipment_type": ralab_type,
                "serial_number": representative.get("serial_number") or "",
                "usage_scope": representative.get("usage_scope") or "",
                "labo_code": representative.get("labo_code") or "",
                "status": representative.get("status") or "",
                "metrology_required": bool(representative.get("metrology_required")),
                "supplier": representative.get("supplier") or "",
            },
            "fields": fields,
            "type_confidence": type_info["confidence"],
            "type_rule": type_info.get("rule") or "",
            "model": _model_view(type_info),
            "plans": _plans_for(representative["id"], context["plans"], context["templates"]),
        })
    for item in equipment_views:
        item["filters"] = _filters(item)
    unknown = []
    for code, group in sorted(source_groups.items()):
        if code in by_code:
            continue
        for item in group:
            unknown.append({
                "code": code,
                "excel_row": item["excel_row"],
                "label": item.get("label") or "",
                "serial": item.get("serial") or "",
                "status": item.get("status") or "",
                "location": item.get("location") or "",
                "category": item.get("category") or "",
                "supplier": item.get("supplier") or "",
                "brand": item.get("brand") or "",
                "calibration": item.get("calibration") or "",
            })
    status_map = []
    seen_status = []
    for row in rows:
        status = row.get("status") or ""
        if status in seen_status:
            continue
        seen_status.append(status)
        proposed, note, ambiguous = _status_proposal(status)
        status_map.append({
            "source": status or "—",
            "proposed": proposed,
            "level": "a_valider" if ambiguous else ("identique" if not status else "evident"),
            "note": note,
        })
    summary = _summary(equipment_views, rows, source_groups, by_code, duplicates, unknown)
    return {
        "site_scope": scope,
        "source_file": source.name,
        "source_sheet": SHEET_NAME,
        "summary": summary,
        "status_map": status_map,
        "equipment": equipment_views,
        "unknown_lines": unknown,
        "duplicates": duplicates,
        "writable_fields": list(WRITABLE_FIELDS),
        "batches": batches,
    }


def _summary(equipment, rows, source_groups, by_code, duplicates, unknown) -> dict:
    conf = {"forte": 0, "moyenne": 0, "a_valider": 0}
    designation = serial = status = metro = safe_values = conflicts = labs = 0
    exact = 0
    for item in equipment:
        if item["match"] == "exact":
            exact += 1
        if item["blocked"]:
            conflicts += 1
        confidence = item.get("type_confidence") or ""
        if confidence in conf and item["fields"]["equipment_type"]["proposal"]:
            conf[confidence] += 1
        if item["fields"]["label"]["comparison"] == "Différent":
            designation += 1
        if item["fields"]["serial_number"]["comparison"] == "Différent":
            serial += 1
        if item["fields"]["status"]["comparison"] in {"Différent", "Ambigu"}:
            status += 1
        if item["fields"]["metrology_required"]["comparison"] == "Différent":
            metro += 1
        if item["fields"]["labo_code"]["proposal"]:
            labs += 1
        safe_values += sum(1 for field in item["fields"].values() if field["safe"])
    return {
        "ralab_equipment": len(by_code),
        "excel_rows": len(rows),
        "unique_source_codes": len(source_groups),
        "exact_matches": exact,
        "ralab_without_source": sum(1 for item in equipment if item["match"] == "sans_source"),
        "unknown_rows": len(unknown),
        "unknown_codes": len({item["code"] for item in unknown}),
        "duplicate_codes": len(duplicates),
        "duplicate_exact": sum(1 for item in duplicates if item["exact_duplicate"]),
        "duplicate_contradictory": sum(1 for item in duplicates if not item["exact_duplicate"]),
        "type_forte": conf["forte"],
        "type_moyenne": conf["moyenne"],
        "type_a_valider": conf["a_valider"],
        "designation_differences": designation,
        "serial_differences": serial,
        "status_differences": status,
        "labs_proposed": labs,
        "metrology_differences": metro,
        "safe_values": safe_values,
        "conflicts": conflicts,
    }


def _planned_changes(preview: dict, *, safe_only: bool, decisions: list[dict], equipment_ids: set[int] | None = None) -> tuple[list[dict], int]:
    by_id = {item["equipment_id"]: item for item in preview["equipment"]}
    changes = []
    excluded = 0
    if safe_only:
        targets = [
            (item, name, field)
            for item in preview["equipment"]
            for name, field in item["fields"].items()
            if field["safe"] and name in WRITABLE_FIELDS
        ]
        for item, name, field in targets:
            if equipment_ids is not None and item["equipment_id"] not in equipment_ids:
                continue
            if item["blocked"]:
                excluded += 1
                continue
            changes.append(_change(item, name, field))
        return changes, excluded
    seen = set()
    for decision in decisions:
        equipment_id = int(decision["equipment_id"])
        field_name = decision["field"]
        choice = decision["decision"]
        key = (equipment_id, field_name)
        if key in seen:
            continue
        seen.add(key)
        item = by_id.get(equipment_id)
        if item is None or field_name not in WRITABLE_FIELDS:
            excluded += 1
            continue
        if choice in {"keep_ralab", "ignore"}:
            continue
        if choice != "take_source":
            excluded += 1
            continue
        field = item["fields"][field_name]
        explicit_lab = field_name == "labo_code" and field["comparison"] == "Ambigu" and bool(field.get("proposal"))
        if item["blocked"] or field["comparison"] in {"Identique", "Source vide", "Non applicable"}:
            excluded += 1
            continue
        if field["comparison"] == "Ambigu" and not explicit_lab:
            excluded += 1
            continue
        if field_name == "equipment_type" and item.get("type_confidence") not in {"forte", "moyenne"}:
            excluded += 1
            continue
        if not str(field.get("proposal") or field.get("source") or "").strip():
            excluded += 1
            continue
        changes.append(_change(item, field_name, field))
    return changes, excluded


def _change(item: dict, field_name: str, field: dict) -> dict:
    source = field.get("proposal") or field.get("source") or ""
    if field_name == "metrology_required":
        new_value = "1" if fold_text(source) in {"oui", "o", "yes", "1"} else "0"
    elif field_name == "status":
        new_value = field.get("proposal") or source
    else:
        new_value = source
    return {
        "equipment_id": item["equipment_id"],
        "code": item["code"],
        "field": field_name,
        "old_value": field.get("ralab") or "",
        "new_value": new_value,
        "confidence": item.get("type_confidence") or "" if field_name == "equipment_type" else "sûre",
        "suggestion_rule": item.get("type_rule") or "" if field_name == "equipment_type" else "",
        "match_method": "code exact unique",
    }


def summarize_changes(changes: list[dict], excluded: int) -> dict:
    ids = {item["equipment_id"] for item in changes}
    return {
        "equipment_changed": len(ids),
        "types_added": sum(1 for item in changes if item["field"] == "equipment_type"),
        "serials_added": sum(1 for item in changes if item["field"] == "serial_number"),
        "labs_added": sum(1 for item in changes if item["field"] == "labo_code"),
        "statuses_changed": sum(1 for item in changes if item["field"] == "status"),
        "metrology_changed": sum(1 for item in changes if item["field"] == "metrology_required"),
        "fields_changed": len(changes),
        "conflicts_excluded": excluded,
        "changes": changes,
    }


def _stored_value(field_name: str, value: str):
    if field_name == "metrology_required":
        return 1 if str(value) in {"1", "Oui"} else 0
    if field_name == "status" and value not in STATUTS_EQ:
        raise InventoryRepriseError(f"Statut RaLab refusé : {value}")
    return value


def _ensure_backup(conn: sqlite3.Connection, applied_by: Optional[str]) -> int:
    apply_equipment_reprise_schema(conn)
    existing = conn.execute(
        "SELECT id, backup_path FROM qualite_equipment_reprise_backup ORDER BY id LIMIT 1"
    ).fetchone()
    if existing and Path(existing["backup_path"]).exists():
        return int(existing["id"])
    source = get_db_path()
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    dest = source.parent / "backups" / f"parc_avant_reprise_{stamp}.db"
    dest.parent.mkdir(parents=True, exist_ok=True)
    origin = sqlite3.connect(str(source))
    copy = sqlite3.connect(str(dest))
    try:
        origin.backup(copy)
    finally:
        copy.close()
        origin.close()
    count = conn.execute("SELECT COUNT(*) FROM qualite_equipment").fetchone()[0]
    cur = conn.execute(
        """INSERT INTO qualite_equipment_reprise_backup
           (backup_path, created_on, created_by, equipment_count)
           VALUES (?,?,?,?)""",
        [str(dest), datetime.now().isoformat(timespec="seconds"), applied_by, count],
    )
    return int(cur.lastrowid)


def apply_reprise(decisions: list[dict], *, safe_only: bool = False, confirmed: bool = False, applied_by: Optional[str] = None, path: Path | None = None, equipment_ids: list[int] | None = None) -> dict:
    if confirmed:
        _refuse_sqlite_backup_write()
    preview = build_preview(path)
    selected = set(equipment_ids or []) or None
    changes, excluded = _planned_changes(preview, safe_only=safe_only, decisions=decisions, equipment_ids=selected)
    summary = summarize_changes(changes, excluded)
    summary["confirmed"] = confirmed
    summary["source_file"] = preview["source_file"]
    if not confirmed:
        return summary
    if not changes:
        return summary
    conn = sqlite3.connect(str(get_db_path()))
    try:
        backup_id = _ensure_backup(conn, applied_by)
        now = datetime.now().isoformat(timespec="seconds")
        for change in changes:
            stored = _stored_value(change["field"], change["new_value"])
            conn.execute(
                f"UPDATE qualite_equipment SET {change['field']}=?, updated_at=? WHERE id=?",
                [stored, now, change["equipment_id"]],
            )
            _insert_log(conn, change, preview["source_file"], now, applied_by, backup_id, decision="take_source", batch_id="")
        conn.commit()
    finally:
        conn.close()
    summary["backup_ready"] = True
    return summary


def insert_reprise_batch(conn, batch_code: str, phase: str, now: str, backup_id: int, source_file: str, site_scope: str = "SP") -> str:
    apply_equipment_reprise_schema(conn)
    scope = normalize_site_scope(site_scope)
    conn.execute(
        """INSERT INTO qualite_equipment_reprise_batch
           (batch_code, phase, created_on, backup_id, source_file, site_scope)
           VALUES (?,?,?,?,?,?)""",
        [batch_code, phase, now, backup_id, source_file, scope],
    )
    return scope


def _insert_log(conn, change: dict, source_file: str, now: str, applied_by: Optional[str], backup_id: int, *, decision: str, batch_id: str, site_scope: str = "SP") -> None:
    apply_equipment_reprise_schema(conn)
    scope = normalize_site_scope(site_scope)
    conn.execute(
        """INSERT INTO qualite_equipment_reprise_log
           (equipment_id, equipment_code, field_name, source_file, source_sheet, old_value, new_value,
            decision, applied_on, applied_by, backup_id, confidence, match_method, suggestion_rule, batch_id, site_scope)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        [
            change.get("equipment_id"), change.get("code"), change["field"], source_file, SHEET_NAME,
            change.get("old_value") or "", change.get("new_value") or "", decision, now, applied_by, backup_id,
            change.get("confidence") or "", change.get("match_method") or "", change.get("suggestion_rule") or "",
            batch_id, scope,
        ],
    )


def safe_breakdown(preview: dict | None = None, path: Path | None = None) -> dict:
    preview = preview or build_preview(path)
    counts = {name: 0 for name in ("equipment_type", "usage_scope", "serial_number", "label", "status", "labo_code", "metrology_required", "supplier")}
    for item in preview["equipment"]:
        if item["match"] != "exact":
            continue
        for name, field in item["fields"].items():
            if field["safe"] and name in counts:
                counts[name] += 1
    return {
        "by_field": counts,
        "values": sum(counts.values()),
        "equipment": len({
            item["equipment_id"]
            for item in preview["equipment"]
            if item["match"] == "exact" and any(field["safe"] for field in item["fields"].values())
        }),
    }


def list_reprise_batches(conn: sqlite3.Connection) -> list[dict]:
    """Compte les matériels réellement écrits, à partir du journal."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "qualite_equipment_reprise_log" not in tables:
        return []
    rows = conn.execute(
        """SELECT log.batch_id,
                  COUNT(DISTINCT log.equipment_id) AS equipment_changed,
                  COUNT(*) AS values_written,
                  MAX(batch.phase) AS phase,
                  MAX(COALESCE(NULLIF(trim(batch.site_scope), ''), NULLIF(trim(log.site_scope), ''))) AS site_scope
           FROM qualite_equipment_reprise_log AS log
           LEFT JOIN qualite_equipment_reprise_batch AS batch
             ON batch.batch_code = log.batch_id
           WHERE log.decision='take_source' AND log.batch_id IS NOT NULL AND trim(log.batch_id) <> ''
           GROUP BY log.batch_id
           ORDER BY log.batch_id"""
    ).fetchall()
    return [
        {
            "batch_code": row["batch_id"],
            "phase": row["phase"] or "",
            "site_scope": row["site_scope"] or "",
            "equipment_changed": int(row["equipment_changed"] or 0),
            "values_written": int(row["values_written"] or 0),
            "rollback_available": True,
        }
        for row in rows
    ]


def _status_relation(left: str, right: str) -> str:
    """Compatibilité sémantique limitée à l'analyse d'alias. N'écrit aucun statut."""
    folded_left = fold_text(left)
    folded_right = fold_text(right)
    if folded_left == folded_right:
        return "identique" if folded_left else ""
    equivalents = {"hs", "hors service"}
    if folded_left in equivalents and folded_right in equivalents:
        return "semantique"
    return ""


def compare_code_alias(ralab_code: str = "2006244.0", source_code: str = "2006244", path: Path | None = None) -> dict:
    """Compare deux codes proches. N'écrit rien et ne crée pas d'alias."""
    source_rows = [row for row in read_inventory_rows(path or inventory_path()) if row["code"] == source_code]
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    try:
        equipment = conn.execute("SELECT * FROM qualite_equipment WHERE code=?", [ralab_code]).fetchone()
    finally:
        conn.close()
    source = source_rows[0] if len(source_rows) == 1 else None
    if equipment is None or source is None or len(source_rows) != 1:
        return {
            "ralab_code": ralab_code,
            "source_code": source_code,
            "verdict": "Correspondance non établie",
            "reason": "Le code RaLab ou le code source n'est pas unique.",
            "written": False,
        }
    designation_ok = _same(str(equipment["label"] or ""), source.get("label") or "")
    serial_ok = _same(str(equipment["serial_number"] or ""), source.get("serial") or "")
    status_relation = _status_relation(str(equipment["status"] or ""), source.get("status") or "")
    status_ok = status_relation in {"identique", "semantique"}
    lieu = str(equipment["lieu"] or "")
    labo = str(equipment["labo_code"] or "")
    location = source.get("location") or ""
    if not location:
        location_state = "vide des deux côtés" if not lieu and not labo else "source vide"
        location_ok = not lieu and not labo
    elif _same(location, lieu) or _same(location, labo):
        location_state = "identique"
        location_ok = True
    elif not lieu and not labo:
        location_state = "non comparable"
        location_ok = False
    else:
        location_state = "différente"
        location_ok = False
    probable = designation_ok and serial_ok and status_ok and location_ok
    return {
        "ralab_code": ralab_code,
        "source_code": source_code,
        "ralab": {
            "label": equipment["label"] or "",
            "serial_number": equipment["serial_number"] or "",
            "status": equipment["status"] or "",
            "lieu": lieu,
            "labo_code": labo,
            "supplier": equipment["supplier"] or "",
        },
        "source": {
            "label": source.get("label") or "",
            "serial_number": source.get("serial") or "",
            "status": source.get("status") or "",
            "location": location,
            "category": source.get("category") or "",
            "supplier": source.get("supplier") or "",
            "brand": source.get("brand") or "",
        },
        "designation": "identique" if designation_ok else "différente",
        "serial": "identique" if serial_ok else "différent",
        "status": "sémantiquement compatible" if status_relation == "semantique" else ("identique" if status_ok else "différent"),
        "location": location_state,
        "verdict": "Correspondance probable forte" if probable else "Correspondance non établie",
        "written": False,
    }


def apply_safe_phase(path: Path | None = None, applied_by: Optional[str] = None, site_scope: str = "SP") -> dict:
    """Écrit uniquement les valeurs sûres et ouvre la revue de la désignation divergente."""
    preview = build_preview(path)
    breakdown = safe_breakdown(preview)
    changes, _excluded = _planned_changes(preview, safe_only=True, decisions=[])
    conn = sqlite3.connect(str(get_db_path()))
    try:
        apply_equipment_reprise_schema(conn)
        backup_id = _ensure_backup(conn, applied_by)
        now = datetime.now().isoformat(timespec="seconds")
        batch_code = "phase-3.1-" + datetime.now().strftime("%Y%m%dT%H%M%S")
        scope = insert_reprise_batch(conn, batch_code, "3.1", now, backup_id, preview["source_file"], site_scope)
        for change in changes:
            stored = _stored_value(change["field"], change["new_value"])
            conn.execute(
                f"UPDATE qualite_equipment SET {change['field']}=?, updated_at=? WHERE id=?",
                [stored, now, change["equipment_id"]],
            )
            _insert_log(conn, change, preview["source_file"], now, applied_by, backup_id, decision="take_source", batch_id=batch_code, site_scope=scope)
        reviews = []
        for item in preview["equipment"]:
            field = item["fields"]["label"]
            if item["match"] == "exact" and field["comparison"] == "Différent":
                review = {
                    "equipment_id": item["equipment_id"],
                    "code": item["code"],
                    "field": "label",
                    "old_value": field["ralab"],
                    "new_value": field["source"],
                    "confidence": "",
                    "suggestion_rule": "",
                    "match_method": "code exact unique",
                }
                _insert_log(conn, review, preview["source_file"], now, applied_by, backup_id, decision="revue", batch_id=batch_code, site_scope=scope)
                reviews.append(review)
        conn.commit()
    finally:
        conn.close()
    backup = sqlite3.connect(str(get_db_path()))
    try:
        row = backup.execute("SELECT backup_path FROM qualite_equipment_reprise_backup WHERE id=?", [backup_id]).fetchone()
    finally:
        backup.close()
    return {
        "batch_code": batch_code,
        "backup_id": backup_id,
        "backup_path": row[0] if row else "",
        "breakdown": breakdown,
        "equipment_changed": len({item["equipment_id"] for item in changes}),
        "values_written": len(changes),
        "by_field": {name: sum(1 for item in changes if item["field"] == name) for name in breakdown["by_field"]},
        "reviews": reviews,
        "source_file": preview["source_file"],
    }


def rollback_batch(batch_code: str) -> dict:
    """Annule seulement les écritures du lot demandé."""
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    try:
        apply_equipment_reprise_schema(conn)
        rows = list(conn.execute(
            """SELECT * FROM qualite_equipment_reprise_log
               WHERE batch_id=? AND decision='take_source'
               ORDER BY id DESC""",
            [batch_code],
        ))
        if not rows:
            raise InventoryRepriseError(f"Aucune écriture à annuler pour le lot {batch_code}.")
        now = datetime.now().isoformat(timespec="seconds")
        restored = 0
        for row in rows:
            field_name = row["field_name"]
            if field_name not in WRITABLE_FIELDS:
                continue
            old_value = row["old_value"] or ""
            if field_name in {"serial_number", "supplier", "equipment_type", "usage_scope"} and not old_value:
                old_value = None
            conn.execute(
                f"UPDATE qualite_equipment SET {field_name}=?, updated_at=? WHERE id=?",
                [old_value, now, row["equipment_id"]],
            )
            restored += 1
        conn.execute(
            """INSERT INTO qualite_equipment_reprise_log
               (equipment_id, field_name, source_file, source_sheet, old_value, new_value,
                decision, applied_on, applied_by, backup_id, batch_id, match_method)
               VALUES (NULL, 'rollback', '', ?, '', ?, 'rollback', ?, NULL, NULL, ?, 'lot ciblé')""",
            [SHEET_NAME, batch_code, now, batch_code],
        )
        conn.commit()
    finally:
        conn.close()
    return {"batch_code": batch_code, "restored_values": restored}


def rollback_reprise() -> dict:
    _refuse_sqlite_backup_write()
    conn = sqlite3.connect(str(get_db_path()))
    conn.row_factory = sqlite3.Row
    try:
        apply_equipment_reprise_schema(conn)
        backup = conn.execute(
            "SELECT * FROM qualite_equipment_reprise_backup ORDER BY id LIMIT 1"
        ).fetchone()
        if backup is None or not Path(backup["backup_path"]).exists():
            raise InventoryRepriseError("Aucune sauvegarde de parc n'est disponible.")
        saved = sqlite3.connect(backup["backup_path"])
        saved.row_factory = sqlite3.Row
        try:
            rows = list(saved.execute(
                """SELECT id, label, equipment_type, serial_number, usage_scope, labo_code,
                          status, metrology_required, supplier
                   FROM qualite_equipment"""
            ))
        finally:
            saved.close()
        now = datetime.now().isoformat(timespec="seconds")
        restored = 0
        for row in rows:
            current = conn.execute("SELECT id FROM qualite_equipment WHERE id=?", [row["id"]]).fetchone()
            if current is None:
                continue
            conn.execute(
                """UPDATE qualite_equipment
                   SET label=?, equipment_type=?, serial_number=?, usage_scope=?, labo_code=?,
                       status=?, metrology_required=?, supplier=?, updated_at=?
                   WHERE id=?""",
                [
                    row["label"], row["equipment_type"], row["serial_number"], row["usage_scope"],
                    row["labo_code"], row["status"], row["metrology_required"], row["supplier"],
                    now, row["id"],
                ],
            )
            restored += 1
        conn.execute(
            """INSERT INTO qualite_equipment_reprise_log
               (equipment_id, field_name, source_file, source_sheet, old_value, new_value,
                decision, applied_on, applied_by, backup_id)
               VALUES (NULL, 'rollback', ?, ?, '', '', 'rollback', ?, NULL, ?)""",
            [Path(backup["backup_path"]).name, SHEET_NAME, now, backup["id"]],
        )
        conn.commit()
    finally:
        conn.close()
    return {"restored_equipment": restored, "backup_id": backup["id"]}
