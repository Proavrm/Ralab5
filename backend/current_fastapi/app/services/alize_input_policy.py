"""Politique d'entrée du module dimensionnement.

Le moteur calcule avec des données explicites. Il ne fabrique pas les
données dont il a besoin.

Hiérarchie (la première valeur non vide gagne) :
1. saisie utilisateur (couche / champ)
2. snapshot FTP / fiche sélectionnée (params.materiaux) — clé active seulement
3. snapshot catalogue / DB déjà recopié dans le calcul
4. règle normative versionnée (hors de ce module)
5. sinon : None / NON RENSEIGNÉ / NON CALCULABLE

Le solveur ne lit jamais une FTP, un catalogue ou une DB en silence.
Les FTP restent dans `ref_materiaux_labo`. Elles ne sont pas copiées dans
`alize_material_properties`.
"""

from __future__ import annotations

from typing import Any

from app.services.traced_value import traced_num


FATIGUE_INPUT_FIELDS = ("eps6", "b", "kc", "sn", "e10", "e_theta")
MECHANICAL_LAYER_FIELDS = ("module", "poisson", "epaisseur", "interface_inf")
FATIGUE_MISSING_LABELS = {
    "e_theta": "E_theta",
    "e10": "E10",
    "eps6": "eps6",
    "b": "b",
    "kc": "kc",
    "sn": "SN",
    "risque": "risque",
    "ks": "ks",
    "epaisseur": "epaisseur",
    "module": "E",
    "poisson": "nu",
}
FIELD_UNITS = {
    "e": "MPa",
    "module": "MPa",
    "e15": "MPa",
    "e10": "MPa",
    "e_theta": "MPa",
    "ratio_E10_E15": "1",
    "theta_eq": "°C",
    "eps6": "µdéf",
    "b": "1",
    "kc": "1",
    "sn": "1",
    "nu": "1",
    "poisson": "1",
    "cam": "1",
    "risque": "%",
    "temperature": "°C",
    "frequence": "Hz",
    "ev2": "MPa",
}

ENTRY_MODES = (
    "applied_from_ftp",
    "applied_from_catalog",
    "manual_user_entry",
    "imported_document",
    "legacy_migration",
    "applied_rule",
)

NON_CALCULABLE = "NON CALCULABLE"
NON_RENSEIGNE = "NON RENSEIGNÉ"

INFORMATIVE_NOT_USED = "Valeur informative — non utilisée dans le calcul actuel"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def unwrap_value(payload: Any) -> Any:
    if isinstance(payload, dict) and "value" in payload:
        return payload.get("value")
    return payload


def explicit_number(payload: Any) -> float | None:
    """Lit un nombre saisi. Ne déduit rien. None si absent."""
    return traced_num(unwrap_value(payload))


def infer_entry_mode(source_type: str | None, explicit: str | None = None) -> str:
    if explicit:
        return str(explicit)
    kind = str(source_type or "").strip().lower()
    if kind == "ftp":
        return "applied_from_ftp"
    if kind in {"catalog"}:
        return "applied_from_catalog"
    if kind == "normative":
        return "applied_from_normative"
    if kind == "user_input":
        return "manual_user_entry"
    if kind in {"document", "document_reference", "imported_document"}:
        return "imported_document"
    if kind == "legacy":
        return "legacy_migration"
    if kind in {"assumed"}:
        return "applied_rule"
    return ""


def empty_property(field: str) -> dict[str, Any]:
    return {
        "value": None,
        "unit": FIELD_UNITS.get(field, ""),
        "source_type": "",
        "source_reference": "",
        "source_version": "",
        "entry_mode": "",
        "status": "missing",
        "chosen_via": None,
    }


def property_record(
    field: str,
    value: Any,
    *,
    source_type: str = "",
    source_reference: str = "",
    source_version: str = "",
    entry_mode: str = "",
    status: str = "",
    chosen_via: str | None = None,
) -> dict[str, Any]:
    src = str(source_type or "")
    mode = infer_entry_mode(src, entry_mode or None)
    missing = value in (None, "")
    return {
        "value": explicit_number(value) if value not in (None, "") else None,
        "unit": FIELD_UNITS.get(field, ""),
        "source_type": src,
        "source_reference": source_reference or "",
        "source_version": source_version or "",
        "entry_mode": mode,
        "status": status or ("missing" if missing else src),
        "chosen_via": chosen_via,
    }


def field_source(container: dict[str, Any] | None, field: str) -> dict[str, Any]:
    container = container or {}
    meta = _as_dict(container.get("meta"))
    sources = _as_dict(container.get("_sources"))
    raw = sources.get(field) or meta.get(field) or {}
    if isinstance(raw, dict) and any(
        raw.get(k) not in (None, "")
        for k in ("source_type", "source_reference", "entry_mode", "status", "source_version")
    ):
        src_type = str(raw.get("source_type") or "")
        return {
            "source_type": src_type,
            "source_reference": raw.get("source_reference") or raw.get("source") or "",
            "source_version": raw.get("source_version") or "",
            "entry_mode": raw.get("entry_mode") or infer_entry_mode(src_type),
            "status": raw.get("status") or src_type or "",
        }
    return {
        "source_type": "",
        "source_reference": "",
        "source_version": "",
        "entry_mode": "",
        "status": "",
    }


def _merge_source(*parts: dict[str, Any]) -> dict[str, Any]:
    out = {
        "source_type": "",
        "source_reference": "",
        "source_version": "",
        "entry_mode": "",
        "status": "",
    }
    for part in parts:
        for key, value in (part or {}).items():
            if value not in (None, "") and not out.get(key):
                out[key] = value
    if out["source_type"] and not out["entry_mode"]:
        out["entry_mode"] = infer_entry_mode(out["source_type"])
    return out


def resolve_explicit_field(
    field: str,
    *,
    layer: dict | None = None,
    snapshot: dict | None = None,
) -> dict[str, Any]:
    """Résout un input selon la hiérarchie 1 puis 2/3 (snapshot déjà recopié)."""
    layer = layer or {}
    snapshot = snapshot or {}
    if snapshot.get("_orphaned"):
        snapshot = {}

    layer_raw = unwrap_value(layer.get(field))
    if layer_raw not in (None, ""):
        src = _merge_source(field_source(layer, field), field_source(snapshot, field))
        return property_record(
            field,
            layer_raw,
            source_type=src.get("source_type") or "",
            source_reference=src.get("source_reference") or "",
            source_version=src.get("source_version") or "",
            entry_mode=src.get("entry_mode") or "",
            status=src.get("status") or src.get("source_type") or "unverified",
            chosen_via="layer",
        )

    snap_raw = unwrap_value(snapshot.get(field))
    if snap_raw not in (None, ""):
        src = field_source(snapshot, field)
        return property_record(
            field,
            snap_raw,
            source_type=src.get("source_type") or "",
            source_reference=src.get("source_reference") or "",
            source_version=src.get("source_version") or "",
            entry_mode=src.get("entry_mode") or "",
            status=src.get("status") or src.get("source_type") or "unverified",
            chosen_via="snapshot",
        )
    return empty_property(field)


def active_material_keys(layers: list[dict] | None) -> set[str]:
    keys: set[str] = set()
    for layer in layers or []:
        for raw in (layer.get("materiau"), layer.get("material_id"), layer.get("code")):
            text = str(raw or "").strip()
            if text:
                keys.add(text)
    return keys


def is_orphaned_entry(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    if entry.get("_orphaned") or entry.get("orphaned"):
        return True
    status = str(entry.get("status") or "").lower()
    return status == "orphaned"


def material_snapshot(params: dict | None, *keys: str) -> dict[str, Any]:
    materiaux = _as_dict((params or {}).get("materiaux"))
    for key in keys:
        if not key:
            continue
        found = materiaux.get(key)
        if isinstance(found, dict) and not is_orphaned_entry(found):
            return found
    return {}


def sanitize_materiaux(
    params: dict | None,
    layers: list[dict] | None = None,
) -> dict[str, Any]:
    """Marque les clés hors couches actives : legacy / unverified / orphaned. Ne les efface pas."""
    params = dict(params or {})
    materiaux = _as_dict(params.get("materiaux"))
    if not materiaux:
        return params
    active = active_material_keys(layers)
    cleaned: dict[str, Any] = {}
    for key, raw in materiaux.items():
        entry = dict(raw) if isinstance(raw, dict) else {"value": raw}
        if key not in active:
            entry["_orphaned"] = True
            entry["orphaned"] = True
            entry["source_type"] = entry.get("source_type") or "legacy"
            entry["status"] = "unverified"
            entry["entry_mode"] = entry.get("entry_mode") or "legacy_migration"
            sources = _as_dict(entry.get("_sources"))
            for field in FATIGUE_INPUT_FIELDS + ("e", "module", "e10", "e_theta"):
                if unwrap_value(entry.get(field)) in (None, "") and field not in sources:
                    continue
                src = dict(sources.get(field) or {})
                src["source_type"] = src.get("source_type") or "legacy"
                src["status"] = "unverified"
                src["entry_mode"] = src.get("entry_mode") or "legacy_migration"
                src["orphaned"] = True
                sources[field] = src
            entry["_sources"] = sources
        cleaned[key] = entry
    params["materiaux"] = cleaned
    return params


def missing_required(values: dict[str, Any], fields: tuple[str, ...]) -> list[str]:
    return [name for name in fields if values.get(name) is None]


def missing_input_labels(fields: list[str]) -> list[str]:
    return [FATIGUE_MISSING_LABELS.get(name, name) for name in fields]


def non_calculable_message(subject: str, missing: list[str]) -> str:
    labels = missing_input_labels(missing)
    raw = ", ".join(missing) if missing else "entrée manquante"
    joined = ", ".join(labels) if labels else "entrée manquante"
    return (
        f"VERIFICATION {subject} {NON_CALCULABLE} — missing_inputs=[{joined}] "
        f"({raw} {NON_RENSEIGNE}). Pas de valeur inventée, pas de repli silencieux."
    )


LAYER_PROPERTY_MAP = (
    ("module", "module"),
    ("e15", "e15"),
    ("ratio_E10_E15", "ratio_E10_E15"),
    ("eps6", "eps6"),
    ("b", "b"),
    ("kc", "kc"),
    ("sn", "sn"),
    ("poisson", "poisson"),
    ("e10", "e10"),
    ("e_theta", "e_theta"),
)

E10_RATIO_FORMULA = "E10 = E15 × ratio_E10_E15"
ETHETA_EQ15_RULE = "Eθ = E15 lorsque θeq = 15 °C"
PROTECTED_E10_MODES = {"applied_from_ftp", "manual_user_entry", "user_input"}
PROTECTED_ETHETA_MODES = {"applied_from_ftp", "manual_user_entry", "user_input"}

BITUMINOUS_POISSON = 0.35
BITUMINOUS_POISSON_REF = "bitumineux"
UNQUALIFIED_STATUSES = {"to_confirm", "to_verify", "unverified", "legacy", "assumed", "provisional"}
QUALIFIED_NORMATIVE_SOURCES = {"normative"}
QUALIFIED_NORMATIVE_STATUSES = {"normative", "verified"}


def is_qualified_normative(rec: dict | None) -> bool:
    """True seulement si source et statut sont réellement normatifs / vérifiés."""
    rec = rec or {}
    source = str(rec.get("source_type") or "").strip().lower()
    status = str(rec.get("status") or "").strip().lower()
    if status in UNQUALIFIED_STATUSES:
        return False
    return source in QUALIFIED_NORMATIVE_SOURCES and status in QUALIFIED_NORMATIVE_STATUSES


def catalog_bucket(rec: dict | None) -> str:
    """Référence stockée dans refs.normative ou refs.catalog."""
    if is_qualified_normative(rec):
        return "normative"
    return "catalog"


def reference_display_label(kind: str, rec: dict | None = None, base_code: str = "") -> str:
    rec = rec or {}
    ref = str(rec.get("source_reference") or "").strip()
    code = base_code or ref
    if kind == "ftp":
        return f"FTP {ref}".strip()
    if kind == "normative" or is_qualified_normative(rec):
        if ref.lower() == "bitumineux":
            return "Normatif bitumineux"
        return f"Normatif {code}".strip()
    if kind in {"catalog", "to_confirm"}:
        if ref.lower() == "bitumineux":
            return "Catalogue bitumineux — à confirmer"
        return f"Catalogue {code or 'matériau'} — à confirmer"
    if kind == "rule":
        return str(rec.get("rule") or "Règle explicite")
    return "Manuel"


def base_material_code(code: str | None) -> str:
    text = str(code or "").strip()
    if not text:
        return ""
    return text.split()[0]


def material_field_raw(material: dict | None, field: str) -> Any:
    """Lit une propriété matériau. E15 ne tombe jamais sur E mécanique."""
    material = material or {}
    props = material.get("properties") if isinstance(material.get("properties"), dict) else {}
    source = str(material.get("source") or "").lower()
    from_ftp = "ftp" in source or source == "labo"

    def _unwrap(candidate: Any) -> Any:
        if isinstance(candidate, dict) and "value" in candidate:
            return candidate.get("value")
        return candidate

    if field in {"e15", "E15"}:
        for candidate in (material.get("e15"), material.get("E15"), props.get("e15")):
            raw = _unwrap(candidate)
            if raw not in (None, ""):
                return raw
        if from_ftp:
            return None
        for candidate in (material.get("e"), props.get("e")):
            raw = _unwrap(candidate)
            if raw not in (None, ""):
                return raw
        return None

    if field in {"e", "module"}:
        for candidate in (material.get("module"), props.get("module")):
            raw = _unwrap(candidate)
            if raw not in (None, ""):
                return raw
        if from_ftp:
            return None
        return None

    raw = material.get(field)
    if raw in (None, "") and field in props:
        raw = props.get(field)
    return _unwrap(raw) if isinstance(raw, dict) and "value" in raw else raw


def reference_payload(
    field: str,
    value: Any,
    *,
    source_type: str,
    source_reference: str = "",
    source_version: str = "",
    status: str = "",
    entry_mode: str = "",
) -> dict[str, Any]:
    return {
        "value": explicit_number(value),
        "unit": FIELD_UNITS.get(field) or FIELD_UNITS.get("e" if field == "module" else field, ""),
        "source_type": source_type,
        "source_reference": source_reference or "",
        "source_version": source_version or "",
        "entry_mode": entry_mode or infer_entry_mode(source_type),
        "status": status or source_type,
    }


def _is_bituminous(layer: dict | None, material: dict | None, catalog: dict | None) -> bool:
    blob = " ".join(
        str(part or "")
        for part in (
            (layer or {}).get("famille"),
            (material or {}).get("famille"),
            (catalog or {}).get("famille"),
            (layer or {}).get("materiau"),
            (material or {}).get("code"),
            (catalog or {}).get("code"),
        )
    ).lower()
    if "bitum" in blob:
        return True
    code = str((material or {}).get("code") or (layer or {}).get("materiau") or "").upper()
    return code.startswith(("BB", "GB", "EME", "BBTM", "BBME"))


def layer_ftp_available(layer: dict | None) -> tuple[bool, str]:
    layer = layer or {}
    source = str(layer.get("source") or layer.get("materiau_source") or "").lower()
    meta = _as_dict(layer.get("meta"))
    ftp_ref = str(layer.get("ftp_reference") or "")
    for layer_key, _catalog_key in LAYER_PROPERTY_MAP:
        refs = _as_dict(_as_dict(meta.get(layer_key)).get("references"))
        ftp = _as_dict(refs.get("ftp"))
        if ftp.get("value") is not None or ftp.get("source_reference"):
            return True, str(ftp.get("source_reference") or ftp_ref)
    if layer.get("ftp_url") or "ftp" in source or source == "labo":
        return True, ftp_ref
    return False, ftp_ref


def compute_material_source_status(layer: dict | None, *, ftp_available: bool) -> str:
    if ftp_available:
        return "ftp_available"
    meta = _as_dict((layer or {}).get("meta"))
    has_normative_applied = False
    has_catalog_applied = False
    has_manual = False
    has_catalog_ref = False
    has_normative_ref = False
    for layer_key, _catalog_key in LAYER_PROPERTY_MAP:
        rec = _as_dict(meta.get(layer_key))
        refs = _as_dict(rec.get("references"))
        if _as_dict(refs.get("catalog")).get("value") is not None:
            has_catalog_ref = True
        if _as_dict(refs.get("normative")).get("value") is not None:
            has_normative_ref = True
        if rec.get("source_type") == "user_input" or rec.get("entry_mode") == "manual_user_entry":
            has_manual = True
        if rec.get("value") is not None:
            if is_qualified_normative(rec) or rec.get("entry_mode") == "applied_from_normative":
                has_normative_applied = True
            elif rec.get("source_type") == "catalog" or rec.get("status") in UNQUALIFIED_STATUSES:
                has_catalog_applied = True
    if has_normative_applied:
        return "no_ftp_normative_fallback"
    if has_catalog_applied:
        return "catalog_to_confirm"
    if has_manual:
        return "manual_override"
    if has_normative_ref:
        return "no_ftp_normative_fallback"
    if has_catalog_ref:
        return "catalog_available"
    return "manual_override"


def principal_source_label(*, ftp_available: bool, ftp_reference: str, status: str) -> str:
    if ftp_available:
        return f"FTP {ftp_reference}".strip() if ftp_reference else "FTP"
    if status == "manual_override":
        return "Manuel"
    if status == "no_ftp_normative_fallback":
        return "Normatif"
    if status in {"catalog_to_confirm", "catalog_available"}:
        return "Catalogue — à confirmer"
    return "Catalogue — à confirmer"


def attach_material_source(
    layer: dict | None,
    params: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Statut global de lecture. Ne remplace pas la provenance par propriété."""
    layer = dict(layer or {})
    params = dict(params or {})
    ftp_ok, ftp_ref = layer_ftp_available(layer)
    status = compute_material_source_status(layer, ftp_available=ftp_ok)
    principal = principal_source_label(ftp_available=ftp_ok, ftp_reference=ftp_ref, status=status)
    layer["material_source_status"] = status
    layer["ftp_available"] = ftp_ok
    layer["ftp_reference"] = ftp_ref
    layer["principal_source"] = principal
    key = str(layer.get("materiau") or "")
    if key:
        materiaux = dict(_as_dict(params.get("materiaux")))
        entry = dict(materiaux.get(key) or {})
        entry["material_source_status"] = status
        entry["ftp_available"] = ftp_ok
        entry["ftp_reference"] = ftp_ref
        entry["principal_source"] = principal
        materiaux[key] = entry
        params["materiaux"] = materiaux
    return layer, params


def preferred_reference(refs: dict | None) -> dict[str, Any]:
    refs = refs or {}
    ftp = refs.get("ftp") if isinstance(refs.get("ftp"), dict) else {}
    normative = refs.get("normative") if isinstance(refs.get("normative"), dict) else {}
    catalog = refs.get("catalog") if isinstance(refs.get("catalog"), dict) else {}
    if ftp.get("value") is not None:
        return ftp
    if normative.get("value") is not None:
        return normative
    if is_qualified_normative(catalog) and catalog.get("value") is not None:
        return catalog
    if catalog.get("value") is not None:
        return catalog
    return {}


def theta_eq_of(layer: dict | None, params: dict | None = None) -> float | None:
    layer = layer or {}
    params = params or {}
    if layer.get("theta_eq") not in (None, ""):
        return explicit_number(layer.get("theta_eq"))
    return None


def _e10_is_protected(meta_rec: dict | None) -> bool:
    rec = meta_rec or {}
    mode = str(rec.get("entry_mode") or "")
    source = str(rec.get("source_type") or "")
    return mode in PROTECTED_E10_MODES or source in {"ftp", "user_input"}


def _etheta_is_protected(meta_rec: dict | None) -> bool:
    rec = meta_rec or {}
    mode = str(rec.get("entry_mode") or "")
    source = str(rec.get("source_type") or "")
    return mode in PROTECTED_ETHETA_MODES or source in {"ftp", "user_input"}


def apply_e10_from_ratio_rule(
    layer: dict | None,
    params: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """E10 = E15 × ratio. N'utilise jamais E mécanique. N'écrase pas FTP/manuel."""
    layer = dict(layer or {})
    params = dict(params or {})
    e15 = explicit_number(layer.get("e15"))
    ratio = explicit_number(layer.get("ratio_E10_E15"))
    meta = _as_dict(layer.get("meta"))
    e10_meta = _as_dict(meta.get("e10"))
    if _e10_is_protected(e10_meta):
        return layer, params
    if e15 is None or ratio is None:
        return layer, params
    e15_meta = _as_dict(meta.get("e15"))
    ratio_meta = _as_dict(meta.get("ratio_E10_E15"))
    e10 = e15 * ratio
    refs = dict(_as_dict(e10_meta.get("references")))
    rec = {
        "value": e10,
        "unit": "MPa",
        "source_type": ratio_meta.get("source_type") or e15_meta.get("source_type") or "catalog",
        "source_reference": ratio_meta.get("source_reference") or e15_meta.get("source_reference") or "",
        "source_version": ratio_meta.get("source_version") or "",
        "entry_mode": "applied_rule",
        "status": ratio_meta.get("status") or e15_meta.get("status") or "to_confirm",
        "rule": E10_RATIO_FORMULA,
        "derived_from": "E15",
        "ratio_used": ratio,
        "formula": E10_RATIO_FORMULA,
        "e15_value": e15,
        "e15_source_type": e15_meta.get("source_type") or "",
        "e15_source_reference": e15_meta.get("source_reference") or "",
    }
    refs["rule"] = dict(rec)
    rec["references"] = refs
    layer["e10"] = e10
    meta["e10"] = rec
    layer["meta"] = meta
    key = str(layer.get("materiau") or "")
    if key:
        materiaux = dict(_as_dict(params.get("materiaux")))
        entry = dict(materiaux.get(key) or {})
        entry["e10"] = e10
        sources = dict(_as_dict(entry.get("_sources")))
        sources["e10"] = {
            "source_type": rec["source_type"],
            "source_reference": rec["source_reference"],
            "entry_mode": rec["entry_mode"],
            "status": rec["status"],
            "rule": rec["rule"],
            "derived_from": rec["derived_from"],
            "ratio_used": rec["ratio_used"],
            "formula": rec["formula"],
        }
        entry["_sources"] = sources
        materiaux[key] = entry
        params["materiaux"] = materiaux
    return layer, params


def apply_e_theta_from_e15_rule(
    layer: dict | None,
    params: dict | None = None,
    *,
    force: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Eθ = E15 si θeq = 15 °C. force=True = application explicite. force=False = rafraîchit/efface seulement une Eθ déjà dérivée."""
    layer = dict(layer or {})
    params = dict(params or {})
    theta = theta_eq_of(layer, params)
    e15 = explicit_number(layer.get("e15"))
    meta = _as_dict(layer.get("meta"))
    et_meta = _as_dict(meta.get("e_theta"))
    if _etheta_is_protected(et_meta):
        return layer, params
    already_derived = (
        et_meta.get("entry_mode") == "applied_rule"
        and et_meta.get("rule") == ETHETA_EQ15_RULE
    )
    if theta != 15 or e15 is None:
        if already_derived:
            layer["e_theta"] = None
            et_meta = {**et_meta, "value": None, "status": "missing"}
            meta["e_theta"] = et_meta
            layer["meta"] = meta
        return layer, params
    if not force and not already_derived:
        return layer, params
    e15_meta = _as_dict(meta.get("e15"))
    refs = dict(_as_dict(et_meta.get("references")))
    rec = {
        "value": e15,
        "unit": "MPa",
        "source_type": e15_meta.get("source_type") or "catalog",
        "source_reference": e15_meta.get("source_reference") or "",
        "source_version": e15_meta.get("source_version") or "",
        "entry_mode": "applied_rule",
        "status": e15_meta.get("status") or "to_confirm",
        "rule": ETHETA_EQ15_RULE,
        "derived_from": "E15",
        "formula": ETHETA_EQ15_RULE,
        "theta_eq": theta,
    }
    refs["rule"] = dict(rec)
    rec["references"] = refs
    layer["e_theta"] = e15
    meta["e_theta"] = rec
    layer["meta"] = meta
    key = str(layer.get("materiau") or "")
    if key:
        materiaux = dict(_as_dict(params.get("materiaux")))
        entry = dict(materiaux.get(key) or {})
        entry["e_theta"] = e15
        sources = dict(_as_dict(entry.get("_sources")))
        sources["e_theta"] = {
            "source_type": rec["source_type"],
            "source_reference": rec["source_reference"],
            "entry_mode": rec["entry_mode"],
            "status": rec["status"],
            "rule": rec["rule"],
            "derived_from": rec["derived_from"],
            "formula": rec["formula"],
        }
        entry["_sources"] = sources
        materiaux[key] = entry
        params["materiaux"] = materiaux
    return layer, params


def apply_material_to_layer(
    layer: dict | None,
    material: dict | None,
    *,
    params: dict | None = None,
    catalog: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Application explicite, propriété par propriété : FTP, puis normatif qualifié.

    Un seed catalogue to_confirm / unverified / legacy n'est jamais un fallback
    automatique. Il est seulement conservé dans references.catalog.
    """
    layer = dict(layer or {})
    material = dict(material or {})
    catalog = dict(catalog or {})
    params = dict(params or {})
    source = str(material.get("source") or "").lower()
    from_ftp = "ftp" in source or source == "labo"
    display = str(material.get("code") or layer.get("materiau") or "")
    ftp_ref = (
        material.get("formule")
        or material.get("source_reference")
        or material.get("label")
        or display
    )
    catalog_ref = (
        catalog.get("source_reference")
        or catalog.get("code")
        or base_material_code(display)
        or ""
    )
    catalog_status = catalog.get("status") or "to_confirm"

    meta = _as_dict(layer.get("meta"))
    layer["materiau"] = display
    layer["material_id"] = material.get("id") or layer.get("material_id") or ""
    layer["from_library"] = True
    layer["modified_manually"] = False
    if from_ftp:
        layer["source"] = "ftp"
        layer["ftp_reference"] = str(ftp_ref)

    def _catalog_raw(field: str) -> Any:
        props = catalog.get("properties") if isinstance(catalog.get("properties"), dict) else {}
        if field == "module":
            return None, None
        if field in {"e15", "E15"}:
            candidates = [catalog.get("e15"), props.get("e15"), catalog.get("e"), props.get("e")]
        elif field in {"e", "module"}:
            candidates = [catalog.get("module"), props.get("module")]
        else:
            candidates = [catalog.get(field), props.get(field)]
        nested = next((item for item in candidates if item not in (None, "")), None)
        if isinstance(nested, dict) and "value" in nested:
            return nested.get("value"), nested
        return nested, nested if isinstance(nested, dict) else None

    ratio_present = False
    ratio_probe, _ratio_meta = _catalog_raw("ratio_E10_E15")
    if ratio_probe in (None, "") and not from_ftp:
        ratio_probe = material_field_raw(material, "ratio_E10_E15")
    ratio_present = ratio_probe not in (None, "")

    for layer_key, catalog_key in LAYER_PROPERTY_MAP:
        prev_meta = _as_dict(meta.get(layer_key))
        prev_refs = _as_dict(prev_meta.get("references"))
        refs = dict(prev_refs)
        ftp_field = "module" if layer_key == "module" else catalog_key
        ftp_raw = material_field_raw(material, ftp_field) if from_ftp else None
        if layer_key == "e15" and from_ftp:
            ftp_raw = material_field_raw(material, "e15")
        cat_raw, cat_meta = _catalog_raw(catalog_key if layer_key != "e15" else "e15")
        if layer_key == "e10" and ratio_present:
            cat_raw, cat_meta = None, None
        if cat_raw in (None, "") and not from_ftp and layer_key not in {"module", "e10"}:
            cat_raw = material_field_raw(material, catalog_key if layer_key != "e15" else "e15")
            cat_meta = {
                "source_type": "catalog" if str(material.get("source") or "").lower() in {"catalog", "biblio", "catalogue_standard", "excel_couches"} else (material.get("source_type") or "catalog"),
                "source_reference": material.get("source_reference") or catalog_ref or material.get("code") or "",
                "status": material.get("status") or catalog_status or "to_confirm",
            }
        if cat_raw in (None, "") and layer_key == "poisson" and _is_bituminous(layer, material, catalog):
            cat_raw = BITUMINOUS_POISSON
            cat_meta = {
                "source_type": "catalog",
                "source_reference": BITUMINOUS_POISSON_REF,
                "status": "to_confirm",
            }

        if ftp_raw not in (None, ""):
            refs["ftp"] = reference_payload(
                catalog_key,
                ftp_raw,
                source_type="ftp",
                source_reference=str(ftp_ref),
                source_version=str(material.get("source_version") or ""),
                status="ftp",
                entry_mode="applied_from_ftp",
            )
        if cat_raw not in (None, ""):
            extra = cat_meta if isinstance(cat_meta, dict) else {}
            source_type = str(extra.get("source_type") or "catalog")
            status = str(extra.get("status") or catalog_status)
            rec = reference_payload(
                catalog_key,
                cat_raw,
                source_type=source_type,
                source_reference=str(extra.get("source_reference") or catalog_ref),
                source_version=str(extra.get("source_version") or catalog.get("source_version") or ""),
                status=status,
                entry_mode="applied_from_normative" if is_qualified_normative({"source_type": source_type, "status": status}) else "applied_from_catalog",
            )
            refs[catalog_bucket(rec)] = rec

        chosen = None
        if refs.get("ftp") and refs["ftp"].get("value") is not None:
            chosen = refs["ftp"]
        elif is_qualified_normative(refs.get("normative")) and refs["normative"].get("value") is not None:
            chosen = refs["normative"]
        elif is_qualified_normative(refs.get("catalog")) and refs["catalog"].get("value") is not None:
            chosen = refs["catalog"]

        if chosen is not None:
            layer[layer_key] = chosen["value"]
            meta[layer_key] = {**chosen, "references": refs}
        else:
            if refs:
                kept = dict(prev_meta)
                kept["references"] = refs
                meta[layer_key] = kept
            # ne pas vider une valeur déjà persistée si aucune source n'a ce champ

    layer["meta"] = meta

    materiaux = dict(_as_dict(params.get("materiaux")))
    if display:
        prev = dict(materiaux.get(display) or {})
        sources = dict(_as_dict(prev.get("_sources")))
        references = dict(_as_dict(prev.get("_references")))
        for layer_key, catalog_key in LAYER_PROPERTY_MAP:
            rec = _as_dict(meta.get(layer_key))
            refs = _as_dict(rec.get("references"))
            if rec.get("value") is not None:
                store_key = "e" if layer_key == "module" else layer_key
                prev[store_key] = rec.get("value")
                sources[store_key] = {
                    "source_type": rec.get("source_type"),
                    "source_reference": rec.get("source_reference"),
                    "source_version": rec.get("source_version"),
                    "entry_mode": rec.get("entry_mode"),
                    "status": rec.get("status"),
                }
            if refs:
                references["e" if layer_key == "module" else layer_key] = refs
        prev["_sources"] = sources
        prev["_references"] = references
        prev["_orphaned"] = False
        materiaux[display] = prev
        params["materiaux"] = materiaux
    layer, params = apply_e10_from_ratio_rule(layer, params)
    return attach_material_source(layer, params)


def apply_property_reference(
    layer: dict | None,
    field: str,
    kind: str,
    *,
    params: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Réapplique FTP ou catalogue sur une seule propriété. Ne touche pas aux autres."""
    layer = dict(layer or {})
    params = dict(params or {})
    layer_key = "module" if field in {"e", "module"} else field
    meta = _as_dict(layer.get("meta"))
    rec = _as_dict(meta.get(layer_key))
    refs = _as_dict(rec.get("references"))
    chosen = refs.get(kind)
    if not isinstance(chosen, dict) or chosen.get("value") is None:
        return layer, params
    applied = {**chosen, "references": refs}
    layer[layer_key] = chosen["value"]
    meta[layer_key] = applied
    layer["meta"] = meta
    key = str(layer.get("materiau") or "")
    if key:
        materiaux = dict(_as_dict(params.get("materiaux")))
        prev = dict(materiaux.get(key) or {})
        store_key = "e" if layer_key == "module" else layer_key
        prev[store_key] = chosen["value"]
        sources = dict(_as_dict(prev.get("_sources")))
        sources[store_key] = {
            "source_type": chosen.get("source_type"),
            "source_reference": chosen.get("source_reference"),
            "source_version": chosen.get("source_version"),
            "entry_mode": chosen.get("entry_mode"),
            "status": chosen.get("status"),
        }
        prev["_sources"] = sources
        materiaux[key] = prev
        params["materiaux"] = materiaux
    if layer_key in {"e15", "ratio_E10_E15"}:
        layer, params = apply_e10_from_ratio_rule(layer, params)
    if layer_key in {"e15", "theta_eq"}:
        layer, params = apply_e_theta_from_e15_rule(layer, params, force=False)
    return attach_material_source(layer, params)


def apply_manual_property(
    layer: dict | None,
    field: str,
    raw: Any,
    *,
    params: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Override ingénieur : source user_input, références FTP/catalogue conservées."""
    layer = dict(layer or {})
    params = dict(params or {})
    layer_key = "module" if field in {"e", "module"} else field
    meta = _as_dict(layer.get("meta"))
    prev = _as_dict(meta.get(layer_key))
    refs = _as_dict(prev.get("references"))
    value = None if raw in (None, "") else explicit_number(raw)
    layer[layer_key] = value if raw not in (None, "") else (None if raw == "" else layer.get(layer_key))
    if raw == "":
        layer[layer_key] = None
        value = None
    pref = preferred_reference(refs)
    meta[layer_key] = {
        "value": value,
        "unit": FIELD_UNITS.get(layer_key) or FIELD_UNITS.get(field, ""),
        "source_type": "user_input",
        "source_reference": "",
        "source_version": "",
        "entry_mode": "manual_user_entry",
        "status": "user_input",
        "selected_value": value,
        "reference_value": pref.get("value"),
        "reference_source_type": pref.get("source_type") or "",
        "reference_source_reference": pref.get("source_reference") or "",
        "references": refs,
    }
    layer["meta"] = meta
    layer["modified_manually"] = True
    key = str(layer.get("materiau") or "")
    if key:
        materiaux = dict(_as_dict(params.get("materiaux")))
        entry = dict(materiaux.get(key) or {})
        store_key = "e" if layer_key == "module" else layer_key
        entry[store_key] = value
        sources = dict(_as_dict(entry.get("_sources")))
        sources[store_key] = {
            "source_type": "user_input",
            "entry_mode": "manual_user_entry",
            "status": "user_input",
            "selected_value": value,
            "reference_value": pref.get("value"),
            "reference_source_type": pref.get("source_type") or "",
            "reference_source_reference": pref.get("source_reference") or "",
        }
        refs_all = dict(_as_dict(entry.get("_references")))
        if refs:
            refs_all[store_key] = refs
        entry["_sources"] = sources
        entry["_references"] = refs_all
        materiaux[key] = entry
        params["materiaux"] = materiaux
    if layer_key in {"e15", "ratio_E10_E15"}:
        layer, params = apply_e10_from_ratio_rule(layer, params)
    if layer_key in {"e15", "theta_eq"}:
        layer, params = apply_e_theta_from_e15_rule(layer, params, force=False)
    return attach_material_source(layer, params)


def reset_properties_from_kind(
    layer: dict | None,
    kind: str,
    *,
    params: dict | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Réinitialise uniquement les propriétés qui ont une référence du kind donné.

    Réinitialiser normatif ne touche pas une propriété qui a déjà une FTP :
    la priorité reste propriété par propriété.
    """
    layer = dict(layer or {})
    params = dict(params or {})
    for layer_key, _catalog_key in LAYER_PROPERTY_MAP:
        rec = _as_dict(_as_dict(layer.get("meta")).get(layer_key))
        refs = _as_dict(rec.get("references"))
        if kind == "catalog" and refs.get("ftp") and refs["ftp"].get("value") is not None:
            continue
        if kind == "normative" and refs.get("ftp") and refs["ftp"].get("value") is not None:
            continue
        target = kind
        if kind == "normative" and not (refs.get("normative") and refs["normative"].get("value") is not None):
            if is_qualified_normative(refs.get("catalog")):
                target = "catalog"
            else:
                continue
        if refs.get(target) and refs[target].get("value") is not None:
            layer, params = apply_property_reference(layer, layer_key, target, params=params)
    layer, params = apply_e10_from_ratio_rule(layer, params)
    layer, params = apply_e_theta_from_e15_rule(layer, params, force=False)
    return attach_material_source(layer, params)


def validate_mechanical_inputs(
    *,
    layers: list[dict] | None = None,
    platform: dict | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    layer_rows: list[dict[str, Any]] = []
    for layer in layers or []:
        if str(layer.get("famille") or "").lower() in {"plateforme", "arase"}:
            continue
        code = str(layer.get("materiau") or layer.get("fonction") or "couche")
        row_missing: list[str] = []
        if explicit_number(layer.get("module")) is None:
            row_missing.append("E")
        if explicit_number(layer.get("poisson")) is None:
            row_missing.append("nu")
        if row_missing:
            missing.extend(row_missing)
        layer_rows.append({"materiau": code, "missing": row_missing})
    pf_nu = explicit_number((platform or {}).get("poisson"))
    if pf_nu is None and layers:
        for layer in layers:
            if str(layer.get("famille") or "").lower() in {"plateforme", "arase"}:
                pf_nu = explicit_number(layer.get("poisson"))
                break
    if pf_nu is None:
        missing.append("nu")
    labels = list(dict.fromkeys(missing))
    return {
        "mechanical_calculable": not labels,
        "missing_inputs": labels,
        "layers": layer_rows,
    }


def validate_fatigue_inputs(
    *,
    layers: list[dict] | None = None,
    params: dict | None = None,
    traffic: dict | None = None,
    platform: dict | None = None,
    structural_only: bool = True,
) -> dict[str, Any]:
    """Liste explicite des inputs fatigue manquants. Pas de simple « fatigue non calculable »."""
    from app.services.alize_reglementaire import (
        extract_platform_levels,
        fatigue_role_applies,
        is_bituminous_layer,
        is_platform_layer,
        ks_for_platform,
    )

    params = sanitize_materiaux(params, layers)
    traffic = traffic or {}
    platform = platform or {}
    missing: list[str] = []
    layer_details: list[dict[str, Any]] = []

    targets = []
    for layer in layers or []:
        if is_platform_layer(layer) or not is_bituminous_layer(layer):
            continue
        if structural_only and not fatigue_role_applies(layer):
            continue
        targets.append(layer)

    for layer in targets:
        snap = material_snapshot(params, layer.get("materiau"), layer.get("material_id"))
        resolved = {field: resolve_explicit_field(field, layer=layer, snapshot=snap) for field in FATIGUE_INPUT_FIELDS}
        layer_missing = [field for field, rec in resolved.items() if rec.get("value") is None]
        if explicit_number(layer.get("epaisseur")) is None:
            layer_missing.append("epaisseur")
        missing.extend(layer_missing)
        layer_details.append(
            {
                "materiau": layer.get("materiau"),
                "missing_inputs": missing_input_labels(layer_missing),
                "fields": resolved,
            }
        )

    if explicit_number(traffic.get("risque") if traffic.get("risque") not in (None, "") else (params or {}).get("risque")) is None:
        missing.append("risque")

    levels = extract_platform_levels(platform)
    ks_info = ks_for_platform(
        classe_plateforme=levels.get("classe_plateforme"),
        module_plateforme_calcul=levels.get("module_plateforme_calcul"),
    )
    if ks_info.get("ks") is None:
        missing.append("ks")

    ordered = []
    for name in ("e_theta", "e10", "eps6", "b", "kc", "sn", "risque", "ks", "epaisseur"):
        if name in missing:
            ordered.append(name)
    for name in missing:
        if name not in ordered:
            ordered.append(name)
    labels = missing_input_labels(list(dict.fromkeys(ordered)))
    return {
        "fatigue_calculable": not labels,
        "missing_inputs": labels,
        "layers": layer_details,
        "ktheta_calculable": "E_theta" not in labels and "E10" not in labels,
    }


def build_input_snapshot(
    *,
    layers: list[dict] | None = None,
    params: dict | None = None,
    traffic: dict | None = None,
    platform: dict | None = None,
    gel: dict | None = None,
    gel_snapshot: dict | None = None,
) -> dict[str, Any]:
    """Instantané des inputs effectifs — reproductible sans relire FTP ni catalogue."""
    params = sanitize_materiaux(params, layers)
    traffic = traffic or {}
    platform = platform or {}
    pf = platform.get("plateforme") if isinstance(platform.get("plateforme"), dict) else {}
    layer_rows = []
    for layer in layers or []:
        snap = material_snapshot(params, layer.get("materiau"), layer.get("material_id"))
        e_rec = resolve_explicit_field("module", layer=layer, snapshot=snap)
        if e_rec.get("value") is None:
            e_src = _merge_source(field_source(layer, "module"), field_source(layer, "e"), field_source(snapshot, "e"))
            e_rec = property_record(
                "e",
                layer.get("module"),
                source_type=e_src.get("source_type") or "",
                source_reference=e_src.get("source_reference") or "",
                source_version=e_src.get("source_version") or "",
                entry_mode=e_src.get("entry_mode") or "",
                status=e_src.get("status") or "",
                chosen_via="layer",
            )
        nu_rec = resolve_explicit_field("poisson", layer=layer, snapshot=snap)
        row: dict[str, Any] = {
            "layer_id": layer.get("id") or layer.get("ordre"),
            "ordre": layer.get("ordre"),
            "materiau": layer.get("materiau"),
            "material": layer.get("materiau"),
            "material_id": layer.get("material_id"),
            "fonction_structurale": layer.get("fonction_structurale") or layer.get("fonction"),
            "e": e_rec.get("value"),
            "e_mecanique": e_rec.get("value"),
            "poisson": nu_rec.get("value"),
            "nu": nu_rec.get("value"),
            "epaisseur": explicit_number(layer.get("epaisseur")),
            "temperature": explicit_number(
                layer.get("temperature_calcul") if layer.get("temperature_calcul") not in (None, "") else params.get("temperature")
            ),
            "frequence": explicit_number(layer.get("frequence") if layer.get("frequence") not in (None, "") else params.get("frequence")),
            "temperature_note": INFORMATIVE_NOT_USED,
            "frequence_note": INFORMATIVE_NOT_USED,
            "sources": {
                "e": {k: e_rec.get(k) for k in ("source_type", "source_reference", "source_version", "entry_mode", "status")},
                "poisson": {k: nu_rec.get(k) for k in ("source_type", "source_reference", "source_version", "entry_mode", "status")},
            },
            "entry_modes": {
                "e": e_rec.get("entry_mode"),
                "poisson": nu_rec.get("entry_mode"),
            },
            "statuses": {
                "e": e_rec.get("status"),
                "poisson": nu_rec.get("status"),
            },
        }
        for field in FATIGUE_INPUT_FIELDS:
            resolved = resolve_explicit_field(field, layer=layer, snapshot=snap)
            row[field] = resolved["value"]
            row[f"{field}_source"] = {
                "source_type": resolved["source_type"],
                "source_reference": resolved["source_reference"],
                "source_version": resolved["source_version"],
                "entry_mode": resolved["entry_mode"],
                "status": resolved["status"],
                "chosen_via": resolved["chosen_via"],
            }
            row["sources"][field] = row[f"{field}_source"]
            row["entry_modes"][field] = resolved["entry_mode"]
            row["statuses"][field] = resolved["status"]
            meta_rec = _as_dict(_as_dict(layer.get("meta")).get(field))
            if meta_rec.get("rule"):
                row[f"{field}_source"]["rule"] = meta_rec.get("rule")
                row["sources"][field]["rule"] = meta_rec.get("rule")
            if meta_rec.get("derived_from"):
                row[f"{field}_source"]["derived_from"] = meta_rec.get("derived_from")
                row["sources"][field]["derived_from"] = meta_rec.get("derived_from")
            if meta_rec.get("formula"):
                row[f"{field}_source"]["formula"] = meta_rec.get("formula")
                row["sources"][field]["formula"] = meta_rec.get("formula")
            if meta_rec.get("ratio_used") is not None:
                row[f"{field}_source"]["ratio_used"] = meta_rec.get("ratio_used")
                row["sources"][field]["ratio_used"] = meta_rec.get("ratio_used")

        def _structured(field: str) -> dict[str, Any]:
            resolved = resolve_explicit_field(field, layer=layer, snapshot=snap)
            meta_rec = _as_dict(_as_dict(layer.get("meta")).get(field))
            packed = {
                "value": resolved.get("value") if resolved.get("value") is not None else explicit_number(layer.get(field)),
                "unit": FIELD_UNITS.get(field, ""),
                "source_type": resolved.get("source_type") or meta_rec.get("source_type") or "",
                "source_reference": resolved.get("source_reference") or meta_rec.get("source_reference") or "",
                "entry_mode": resolved.get("entry_mode") or meta_rec.get("entry_mode") or "",
                "status": resolved.get("status") or meta_rec.get("status") or "",
            }
            for extra in ("rule", "derived_from", "formula", "ratio_used", "e15_value", "e15_source_type", "e15_source_reference", "theta_eq"):
                if meta_rec.get(extra) not in (None, ""):
                    packed[extra] = meta_rec.get(extra)
            return packed

        row["E_mechanical"] = _structured("module")
        row["E15"] = _structured("e15")
        row["E_theta"] = _structured("e_theta")
        row["E10"] = _structured("e10")
        row["ratio_E10_E15"] = _structured("ratio_E10_E15")
        row["theta_eq"] = {
            "value": theta_eq_of(layer, params),
            "unit": "°C",
            "source_type": "user_input" if layer.get("theta_eq") not in (None, "") else "",
            "source_reference": "",
            "entry_mode": "manual_user_entry" if layer.get("theta_eq") not in (None, "") else "",
            "status": "user_input" if layer.get("theta_eq") not in (None, "") else "missing",
        }
        sourced, _params = attach_material_source(dict(layer), params)
        row["material_source_status"] = sourced.get("material_source_status")
        row["ftp_available"] = sourced.get("ftp_available")
        row["ftp_reference"] = sourced.get("ftp_reference")
        row["principal_source"] = sourced.get("principal_source")
        row["base_materiau"] = base_material_code(row.get("materiau"))
        layer_rows.append(row)
    materials_recap = []
    seen: set[str] = set()
    for row in layer_rows:
        key = str(row.get("materiau") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        materials_recap.append({
            "materiau": base_material_code(key) or key,
            "materiau_display": key,
            "material_source_status": row.get("material_source_status"),
            "principal_source": row.get("principal_source"),
            "ftp_available": row.get("ftp_available"),
            "ftp_reference": row.get("ftp_reference"),
        })
    return {
        "layers": layer_rows,
        "traffic": {
            "cam": explicit_number(traffic.get("cam") if traffic.get("cam") not in (None, "") else params.get("cam")),
            "risque": explicit_number(traffic.get("risque") if traffic.get("risque") not in (None, "") else params.get("risque")),
            "mja_pl": explicit_number(traffic.get("mja_pl")),
            "duree_ans": explicit_number(traffic.get("duree_ans")),
        },
        "platform": {
            "classe_plateforme": pf.get("classe_plateforme") or platform.get("classe_plateforme"),
            "module_plateforme_calcul": explicit_number(
                pf.get("module_plateforme_calcul")
                if pf.get("module_plateforme_calcul") not in (None, "")
                else platform.get("module_plateforme_calcul")
            ),
        },
        "gel": gel_snapshot if gel_snapshot is not None else (gel or {}),
        "materials": materials_recap,
        "policy": "explicit_inputs_only",
        "note": "Snapshot figé dans le calcul. Une FTP ou un catalogue ultérieur ne le modifie pas.",
    }


def replay_layers_from_snapshot(snapshot: dict | None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Reconstruit couches + params.materiaux depuis le snapshot, sans lookup FTP."""
    layers: list[dict[str, Any]] = []
    materiaux: dict[str, Any] = {}
    for row in (snapshot or {}).get("layers") or []:
        materiau = row.get("materiau") or row.get("material") or ""
        sources = _as_dict(row.get("sources"))
        layer = {
            "id": row.get("layer_id"),
            "ordre": row.get("ordre"),
            "materiau": materiau,
            "material_id": row.get("material_id"),
            "fonction_structurale": row.get("fonction_structurale"),
            "module": row.get("e_mecanique") if row.get("e_mecanique") not in (None, "") else row.get("e"),
            "poisson": row.get("poisson") if row.get("poisson") not in (None, "") else row.get("nu"),
            "epaisseur": row.get("epaisseur"),
            "meta": sources,
            "material_source_status": row.get("material_source_status"),
            "ftp_available": row.get("ftp_available"),
            "ftp_reference": row.get("ftp_reference"),
            "principal_source": row.get("principal_source"),
        }
        snap_entry: dict[str, Any] = {
            "_sources": {},
            "material_source_status": row.get("material_source_status"),
            "ftp_available": row.get("ftp_available"),
            "ftp_reference": row.get("ftp_reference"),
            "principal_source": row.get("principal_source"),
        }
        e15_pack = row.get("E15") if isinstance(row.get("E15"), dict) else {}
        ratio_pack = row.get("ratio_E10_E15") if isinstance(row.get("ratio_E10_E15"), dict) else {}
        theta_pack = row.get("theta_eq") if isinstance(row.get("theta_eq"), dict) else {}
        mech_pack = row.get("E_mechanical") if isinstance(row.get("E_mechanical"), dict) else {}
        e10_pack = row.get("E10") if isinstance(row.get("E10"), dict) else {}
        etheta_pack = row.get("E_theta") if isinstance(row.get("E_theta"), dict) else {}
        if mech_pack.get("value") not in (None, ""):
            layer["module"] = mech_pack.get("value")
        layer["e15"] = e15_pack.get("value")
        layer["ratio_E10_E15"] = ratio_pack.get("value")
        layer["theta_eq"] = theta_pack.get("value")
        if e10_pack.get("value") not in (None, ""):
            layer["e10"] = e10_pack.get("value")
        if etheta_pack.get("value") not in (None, ""):
            layer["e_theta"] = etheta_pack.get("value")
        snap_entry["e15"] = layer["e15"]
        snap_entry["ratio_E10_E15"] = layer["ratio_E10_E15"]
        for field in FATIGUE_INPUT_FIELDS:
            layer[field] = row.get(field)
            src = _as_dict(sources.get(field) or row.get(f"{field}_source"))
            snap_entry[field] = row.get(field)
            snap_entry["_sources"][field] = src
        materiaux[materiau] = snap_entry
        layers.append(layer)
    return layers, {"materiaux": materiaux}
