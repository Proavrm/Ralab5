"""Préparation technique des essais de terrain.

PL, PLD et WES restent dans ``portance_preparation`` jusqu'à leur reprise.
Le PMT se prépare dans le modal de création et s'enregistre sur la feuille.
Aucun seuil n'est inventé. Une exigence absente reste vide.
"""
from __future__ import annotations

import copy
import json
import re

PMT_CODE = "PMT"
PMT_NORME = "NF EN 13036-1:2010"
PMT_INDICE = "P 98-831-1"
PMT_TITRE = "Mesurage de la profondeur de macrotexture par technique volumétrique à la tache"
PMT_RECOMMANDATION = {
    "reference": "NF EN 13036-1:2010 §5.4",
    "texte": (
        "Au moins quatre essais ponctuels sur la surface contrôlée, "
        "réalisés par le même opérateur en des points sélectionnés au hasard."
    ),
    "blocage": False,
}
CRITERION_SOURCES = ("CCTP", "FTP", "NORME", "CLIENT", "INTERNE", "AUTRE")
POSITIONS = ("G", "A", "D")
MAX_PLANNED_PMT_POINTS = 200
_MEASUREMENT_KEYS = (
    "profondeur_macrotexture_mm",
    "pmt_mm",
    "diametre_moyen_tache_mm",
)


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _object(value: object) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            loaded = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def _flag(value: object) -> bool:
    if value is True or value == 1:
        return True
    return _text(value).lower() in {"1", "true", "oui", "actif"}


def _kept(value: object) -> str:
    """Conserve une saisie, y compris zéro. Une absence reste une chaîne vide."""
    if value is None:
        return ""
    return str(value).strip()


def _positions(value: object) -> list[str]:
    if isinstance(value, str):
        items = [part.strip() for part in value.replace("/", " ").replace(",", " ").split()]
    elif isinstance(value, list):
        items = value
    else:
        items = []
    seen: list[str] = []
    for item in items:
        code = _text(item).upper()
        if code in POSITIONS and code not in seen:
            seen.append(code)
    return seen


def empty_pmt_criteria() -> dict:
    return {
        "individuel": {"actif": False, "pmt_min_mm": "", "source": "", "reference": ""},
        "moyenne": {"actif": False, "pmt_moyenne_min_mm": "", "source": "", "reference": ""},
        "statistique": {
            "actif": False,
            "seuil_pmt_mm": "",
            "proportion_min_pct": "",
            "source": "",
            "reference": "",
        },
    }


def empty_pmt_surface(index: int = 0) -> dict:
    return {
        "id": f"s{index + 1}",
        "identification": "",
        "partie_ouvrage": "",
        "couche": "",
        "nature_revetement": "",
        "type_enrobe": "",
        "reference_formulation": "",
        "date_mise_en_oeuvre": "",
        "nb_points_prevus": "",
        "profils_prevus": "",
        "positions_prevues": [],
        "plan_uid": "",
        "plan_reference": "",
        "observations": "",
        "criteres": empty_pmt_criteria(),
    }


def empty_preparation_essais() -> dict:
    return {"version": 1, "methodes": {"PMT": empty_pmt_method()}}


def empty_pmt_method() -> dict:
    return {
        "technicien_prevu": "",
        "equipement_prevu": None,
        "surfaces": [],
    }


def _normalize_requirement(source: dict, value_keys: tuple[str, ...]) -> dict:
    incoming = source if isinstance(source, dict) else {}
    requirement = {"actif": _flag(incoming.get("actif")), "source": _kept(incoming.get("source")), "reference": _kept(incoming.get("reference"))}
    for key in value_keys:
        requirement[key] = _kept(incoming.get(key))
    return requirement


def _kept_constat(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    stored = {}
    for slot in ("description", "etat_apparent", "anomalies"):
        if _kept(value.get(slot)):
            stored[slot] = str(value.get(slot))
    return stored or None


def _normalize_surface(item: object, index: int) -> dict:
    zone = item if isinstance(item, dict) else {}
    criteria = zone.get("criteres") if isinstance(zone.get("criteres"), dict) else {}
    constat = _kept_constat(zone.get("constat_visuel"))
    surface = {
        **empty_pmt_surface(index),
        "id": _text(zone.get("id")) or f"s{index + 1}",
        "identification": _kept(zone.get("identification")),
        "partie_ouvrage": _kept(zone.get("partie_ouvrage")),
        "couche": _kept(zone.get("couche")),
        "nature_revetement": _kept(zone.get("nature_revetement")),
        "type_enrobe": _kept(zone.get("type_enrobe")),
        "reference_formulation": _kept(zone.get("reference_formulation")),
        "date_mise_en_oeuvre": _kept(zone.get("date_mise_en_oeuvre")),
        "nb_points_prevus": _kept(zone.get("nb_points_prevus")),
        "profils_prevus": _kept(zone.get("profils_prevus")),
        "positions_prevues": _positions(zone.get("positions_prevues")),
        "plan_uid": _kept(zone.get("plan_uid")),
        "plan_reference": _kept(zone.get("plan_reference")),
        "observations": _kept(zone.get("observations")),
        "criteres": {
            "individuel": _normalize_requirement(criteria.get("individuel"), ("pmt_min_mm",)),
            "moyenne": _normalize_requirement(criteria.get("moyenne"), ("pmt_moyenne_min_mm",)),
            "statistique": _normalize_requirement(
                criteria.get("statistique"),
                ("seuil_pmt_mm", "proportion_min_pct"),
            ),
        },
    }
    if constat:
        surface["constat_visuel"] = constat
    return surface


def _equipment_snapshots(value: dict) -> list[dict]:
    raw = value.get("equipment_snapshots")
    if not isinstance(raw, list):
        return []
    return [dict(item) for item in raw if isinstance(item, dict)]


def _normalize_equipment(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    snapshot = value.get("equipment_snapshot") if isinstance(value.get("equipment_snapshot"), dict) else None
    snapshots = _equipment_snapshots(value)
    kept = {
        "equipment_id": value.get("equipment_id"),
        "equipment_code": _kept(value.get("equipment_code")),
        "materiel": _kept(value.get("materiel")),
        "exterieur": _kept(value.get("exterieur")),
        "equipment_snapshot": snapshot,
    }
    if snapshots:
        kept["equipment_snapshots"] = snapshots
    if not any((kept["equipment_id"], kept["equipment_code"], kept["materiel"], kept["exterieur"], snapshot, snapshots)):
        return None
    return kept


def _operator_identities(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    kept = []
    for item in value:
        if not isinstance(item, dict):
            continue
        name = _text(item.get("display_name"))
        email = _text(item.get("email")).lower()
        if not name and not email:
            continue
        kept_item = {"email": email, "display_name": name}
        source = _text(item.get("source")).lower()
        if source in {"officiel", "externe", "historique"}:
            kept_item["source"] = source
            if source == "externe":
                kept_item["email"] = ""
        kept.append(kept_item)
    return kept


def normalize_pmt_method(raw: object) -> dict:
    source = _object(raw)
    surfaces = source.get("surfaces") if isinstance(source.get("surfaces"), list) else []
    return {
        "technicien_prevu": _kept(source.get("technicien_prevu")),
        "equipement_prevu": _normalize_equipment(source.get("equipement_prevu")),
        "surfaces": [_normalize_surface(item, index) for index, item in enumerate(surfaces)],
    }


def normalize_preparation_essais(raw: object) -> dict:
    source = _object(raw)
    methodes = source.get("methodes") if isinstance(source.get("methodes"), dict) else {}
    normalized = {
        "version": 1,
        "methodes": {
            "PMT": normalize_pmt_method(methodes.get("PMT")),
        },
    }
    for code, value in methodes.items():
        if str(code).upper() == "PMT":
            continue
        normalized["methodes"][str(code)] = value
    return normalized


def _surface_has_content(surface: dict) -> bool:
    scalar_keys = (
        "identification",
        "partie_ouvrage",
        "couche",
        "nature_revetement",
        "type_enrobe",
        "reference_formulation",
        "date_mise_en_oeuvre",
        "nb_points_prevus",
        "profils_prevus",
        "plan_uid",
        "plan_reference",
        "observations",
    )
    if any(_text(surface.get(key)) for key in scalar_keys):
        return True
    if surface.get("positions_prevues"):
        return True
    criteria = surface.get("criteres") if isinstance(surface.get("criteres"), dict) else {}
    for requirement in criteria.values():
        if not isinstance(requirement, dict):
            continue
        if requirement.get("actif"):
            return True
        if any(_text(requirement.get(key)) for key in requirement if key != "actif"):
            return True
    return False


def pmt_method_has_content(method: dict | None) -> bool:
    if not isinstance(method, dict):
        return False
    if _text(method.get("technicien_prevu")) or method.get("equipement_prevu"):
        return True
    return any(_surface_has_content(surface) for surface in method.get("surfaces") or [])


def _context_text(record: dict, *keys: str) -> str:
    for key in keys:
        value = _text(record.get(key))
        if value:
            return value
    return ""


def pmt_preparation_document(source: dict | None) -> dict:
    """Copie des informations déjà présentes. Aucun seuil par défaut."""
    record = source if isinstance(source, dict) else {}
    observations = _object(record.get("observations"))
    stored = normalize_preparation_essais(observations.get("preparation_essais"))
    method = stored["methodes"]["PMT"]
    technician_saisi = _text(method.get("technicien_prevu"))
    technician = technician_saisi or _text(record.get("technicien"))
    return {
        "code": PMT_CODE,
        "famille": "Macrotexture",
        "norme": PMT_NORME,
        "indice": PMT_INDICE,
        "titre": PMT_TITRE,
        "recommandation_quatre_essais": dict(PMT_RECOMMANDATION),
        "affaire_reference": _context_text(record, "affaire_reference", "affaire_ref"),
        "demande_reference": _context_text(record, "demande_reference", "demande_ref"),
        "chantier": _context_text(record, "chantier", "site"),
        "campagne_id": record.get("campagne_id") or record.get("campaign_id"),
        "campagne_reference": _context_text(record, "campagne_reference", "campaign_ref"),
        "campagne_designation": _context_text(record, "campagne_designation", "campaign_designation"),
        "campagne_zone": _context_text(record, "campagne_zone", "campaign_zone"),
        "campagne_criteres_texte": _context_text(record, "campagne_criteres_texte", "campaign_criteres"),
        "campagne_essais": _context_text(record, "campagne_essais", "campaign_essais"),
        "intervention_id": record.get("intervention_id") or record.get("id") or record.get("uid"),
        "intervention_reference": _context_text(record, "intervention_reference", "reference"),
        "technicien_saisi": technician_saisi,
        "technicien_prevu": technician,
        "validateur_prevu": _text(observations.get("responsable_referent")),
        "equipement_prevu": method.get("equipement_prevu"),
        "surfaces": method.get("surfaces") or [],
        "conditions_particulieres": _text(observations.get("prep_contraintes_acces")),
        "nature_donnees": "prevues",
        "evaluation": "reportee_pmt05",
    }


def _numeric_measurement(value: object) -> bool:
    if value is None or value == "":
        return False
    try:
        number = float(str(value).replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return False
    return number == number


def sheet_has_pmt_measurements(payload: dict | None) -> bool:
    record = payload if isinstance(payload, dict) else {}
    rows: list = []
    for key in ("points_rows", "points"):
        value = record.get(key)
        if isinstance(value, list):
            rows.extend(value)
    for row in rows:
        if not isinstance(row, dict):
            continue
        if any(_numeric_measurement(row.get(key)) for key in _MEASUREMENT_KEYS):
            return True
    return False


def planned_pmt_count(value: object) -> int:
    """Nombre de lignes prévisionnelles. Vide vaut zéro. Un texte non entier est refusé."""
    text = _kept(value)
    if not text:
        return 0
    if not text.isdigit():
        raise ValueError("Le nombre d'essais ponctuels prévu doit être un entier positif.")
    number = int(text)
    if number > MAX_PLANNED_PMT_POINTS:
        raise ValueError(
            f"Le nombre d'essais ponctuels prévu ne peut pas dépasser {MAX_PLANNED_PMT_POINTS}."
        )
    return number


def _submitted(form: dict, key: str, fallback: object = "") -> str:
    if key not in form or form.get(key) is None:
        return _text(fallback)
    return _text(form.get(key))


def _forecast_pmt_row(index: int) -> dict:
    return {
        "id": index + 1,
        "point": f"P{index + 1}",
        "profil": "",
        "position_codes": [],
        "diametre_moyen_tache_mm": "",
        "profondeur_macrotexture_mm": "",
        "observation": "",
        "observations": "",
        "previsionnel": True,
    }


def build_pmt_sheet_payload(intervention: dict | None, creation: dict | None) -> dict:
    """Feuille PMT issue du modal. Le contexte connu est repris, rien n'est inventé.

    ``observations.preparation_essais`` n'est pas lu : la feuille créée est la source.
    """
    record = intervention if isinstance(intervention, dict) else {}
    form = creation if isinstance(creation, dict) else {}
    count = planned_pmt_count(form.get("nb_points_prevus"))
    surface = _normalize_surface(
        {
            "plan_uid": form.get("plan_uid"),
            "plan_reference": form.get("plan_reference"),
        },
        0,
    )
    technician = _submitted(form, "technicien_prevu", record.get("technicien"))
    people = planned_people(form)
    if not people and "technicien_prevu" not in form and "techniciens_prevus" not in form and technician:
        people = [technician]
    technician = ", ".join(people)
    start, end, heure_debut, heure_fin = programmation_from_form(form)
    date_prevue = start or _submitted(form, "date_prevue", record.get("date_intervention"))
    document = {
        "code": PMT_CODE,
        "famille": "Macrotexture",
        "norme": PMT_NORME,
        "indice": PMT_INDICE,
        "titre": PMT_TITRE,
        "recommandation_quatre_essais": dict(PMT_RECOMMANDATION),
        "affaire_reference": _context_text(record, "affaire_reference", "affaire_ref"),
        "demande_reference": _context_text(record, "demande_reference", "demande_ref"),
        "chantier": _context_text(record, "chantier", "site"),
        "campagne_id": record.get("campagne_id") or record.get("campaign_id"),
        "campagne_reference": _context_text(record, "campagne_reference", "campaign_ref"),
        "campagne_designation": _context_text(record, "campagne_designation", "campaign_designation"),
        "intervention_id": record.get("id") or record.get("uid"),
        "intervention_reference": _context_text(record, "intervention_reference", "reference"),
        "date_prevue": date_prevue,
        "date_fin_prevue": end,
        "heure_debut": heure_debut,
        "heure_fin": heure_fin,
        "nb_points_prevus": str(count) if count else "",
        "instructions": _text(form.get("instructions")),
        "techniciens_prevus_identites": _operator_identities(form.get("techniciens_prevus_identites")),
        "surfaces": [surface],
        "nature_donnees": "prevues",
        "evaluation": "reportee_pmt05",
    }
    payload = {
        "source": "creation_modal",
        "intervention_id": record.get("id") or record.get("uid"),
        "intervention_reference": document["intervention_reference"],
        "demande_reference": document["demande_reference"],
        "code_feuille": PMT_CODE,
        "preparation": document,
        "preparation_applied": True,
        "meta": _meta_from_pmt_form(form, people),
        "points_rows": [_forecast_pmt_row(index) for index in range(count)],
    }
    _apply_uniform_profile(payload.get("points_rows"), form)
    return payload


def count_pmt_realized(rows: object) -> int:
    """Compte un résultat PMT retenu. Un diamètre seul, ou une série incomplète, n'est pas une mesure exploitable."""
    if not isinstance(rows, list):
        return 0
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        if any(_numeric_measurement(row.get(key)) for key in ("profondeur_macrotexture_mm", "pmt_mm")):
            total += 1
    return total


def pmt_plan_from_payload(payload: object) -> tuple[int | None, str]:
    record = payload if isinstance(payload, dict) else {}
    preparation = record.get("preparation") if isinstance(record.get("preparation"), dict) else {}
    raw = _kept(preparation.get("nb_points_prevus"))
    count = int(raw) if raw.isdigit() else None
    if count is None:
        rows = record.get("points_rows")
        if isinstance(rows, list) and rows:
            count = len(rows)
    return count, _text(preparation.get("date_prevue"))


def retain_pmt_preparation(existing: dict | None, incoming: dict | None, *, explicit_edit: bool = False) -> dict:
    """Gèle la préparation transmise dès la première mesure réelle.

    Tant qu'aucune mesure n'est enregistrée, la préparation envoyée remplace
    la précédente. Une sauvegarde qui omet la clé conserve celle déjà stockée.
    Une modification explicite de la préparation, déjà bornée aux données prévues,
    n'est pas annulée par la présence de résultats.
    """
    previous = existing if isinstance(existing, dict) else {}
    payload = dict(incoming) if isinstance(incoming, dict) else {}
    if "preparation" not in payload and isinstance(previous.get("preparation"), dict):
        payload["preparation"] = previous["preparation"]
    return payload


def _date_only(value: object) -> str:
    match = re.match(r"(\d{4}-\d{2}-\d{2})", _text(value))
    return match.group(1) if match else ""


def _clock(value: object) -> str:
    match = re.match(r"(\d{1,2}):(\d{2})", _text(value))
    if not match:
        return ""
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def programmation_from_form(form: dict | None) -> tuple[str, str, str, str]:
    record = form if isinstance(form, dict) else {}
    start = _date_only(record.get("date_prevue"))
    end = _date_only(record.get("date_fin_prevue")) if record.get("plusieurs_jours") else ""
    if end == start:
        end = ""
    return start, end, _clock(record.get("heure_debut")), _clock(record.get("heure_fin"))


def _filled(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, list):
        return any(_filled(item) for item in value)
    if isinstance(value, dict):
        return any(_filled(item) for item in value.values())
    return _text(value) != ""


def forecast_row_has_useful_content(row: object) -> bool:
    if not isinstance(row, dict):
        return False
    if any(_numeric_measurement(row.get(key)) for key in ("profondeur_macrotexture_mm", "pmt_mm", "diametre_moyen_tache_mm")):
        return True
    if isinstance(row.get("position_codes"), list) and row.get("position_codes"):
        return True
    diameters = row.get("diametres_mm")
    if isinstance(diameters, list) and any(_text(item) for item in diameters):
        return True
    scalars = (
        "diametre_moyen_saisi_mm", "diametre_moyen_calcule_mm", "pmt_saisie_mm",
        "volume_specifique_mm3", "volume_utilise_mm3", "observation", "observations", "profil",
    )
    if any(_text(row.get(key)) for key in scalars):
        return True
    if any(_filled(row.get(key)) for key in ("point_terrain_id", "implantation_id", "plan_point_id")):
        return True
    return any(_filled(row.get(key)) for key in ("photo", "photos", "documents", "document_ids", "pieces_jointes", "fichiers"))


def reconcile_forecast_rows(rows: object, planned_count: int) -> list:
    source = [dict(row) if isinstance(row, dict) else {} for row in rows] if isinstance(rows, list) else []
    target = planned_count if isinstance(planned_count, int) and planned_count >= 0 else len(source)
    if len(source) < target:
        next_rows = list(source)
        while len(next_rows) < target:
            next_rows.append(_forecast_pmt_row(len(next_rows)))
        return next_rows
    next_rows = list(source)
    while len(next_rows) > target and not forecast_row_has_useful_content(next_rows[-1]):
        next_rows.pop()
    return next_rows


def _surface_fields(surface: dict, form: dict, count: int) -> dict:
    updated = dict(surface)
    updated.update({
        "identification": _text(form.get("identification")),
        "partie_ouvrage": _text(form.get("partie_ouvrage") or surface.get("partie_ouvrage")),
        "couche": _text(form.get("couche")),
        "nature_revetement": _text(form.get("nature_revetement")),
        "type_enrobe": _text(form.get("type_enrobe")),
        "reference_formulation": _text(form.get("reference_formulation")),
        "date_mise_en_oeuvre": _date_only(form.get("date_mise_en_oeuvre")),
        "nb_points_prevus": str(count) if count else "",
        "profils_prevus": _text(form.get("profils_prevus")),
        "positions_prevues": form.get("positions_prevues") if isinstance(form.get("positions_prevues"), list) else [],
        "plan_uid": _text(form.get("plan_uid")),
        "plan_reference": _text(form.get("plan_reference")),
        "lieu_fabrication": _text(form.get("lieu_fabrication")),
        "ftp_stored_path": _text(form.get("ftp_stored_path")),
        "observations": _text(form.get("instructions")),
        "criteres": form.get("criteres") if isinstance(form.get("criteres"), dict) else surface.get("criteres") or {},
    })
    if not updated.get("id"):
        updated["id"] = "s1"
    return updated


def _stable(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _preparation_snapshot(preparation: dict) -> dict:
    surfaces = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
    surface = surfaces[0] if surfaces and isinstance(surfaces[0], dict) else {}
    equipment = preparation.get("equipement_prevu") if isinstance(preparation.get("equipement_prevu"), dict) else {}
    return {
        "date_prevue": _text(preparation.get("date_prevue")),
        "date_fin_prevue": _text(preparation.get("date_fin_prevue")),
        "heure_debut": _text(preparation.get("heure_debut")),
        "heure_fin": _text(preparation.get("heure_fin")),
        "technicien_prevu": _text(preparation.get("technicien_prevu")),
        "equipement_prevu": _text(equipment.get("equipment_code") or equipment.get("materiel")),
        "instructions": _text(preparation.get("instructions")),
        "nb_points_prevus": _text(preparation.get("nb_points_prevus")),
        "identification": _text(surface.get("identification")),
        "couche": _text(surface.get("couche")),
        "nature_revetement": _text(surface.get("nature_revetement")),
        "type_enrobe": _text(surface.get("type_enrobe")),
        "reference_formulation": _text(surface.get("reference_formulation")),
        "date_mise_en_oeuvre": _text(surface.get("date_mise_en_oeuvre")),
        "profils_prevus": _text(surface.get("profils_prevus")),
        "positions_prevues": surface.get("positions_prevues") if isinstance(surface.get("positions_prevues"), list) else [],
        "plan_uid": _text(surface.get("plan_uid")),
        "plan_reference": _text(surface.get("plan_reference")),
        "criteres": surface.get("criteres") if isinstance(surface.get("criteres"), dict) else {},
    }


def preparation_changes(before: dict, after: dict) -> list[dict]:
    left = _preparation_snapshot(before)
    right = _preparation_snapshot(after)
    changes = []
    for key in left:
        if _stable(left[key]) != _stable(right[key]):
            changes.append({"champ": key, "ancienne": left[key], "nouvelle": right[key]})
    return changes


_FICHE_FIELDS = (
    "operateurs",
    "operateur",
    "section_controlee",
    "couche",
    "produit_controle",
    "numero_formule",
    "lieu_fabrication",
    "ftp_stored_path",
    "date_mise_en_oeuvre",
    "criteres",
    "criteria_pmt_min",
    "criteria_source",
    "equipement_utilise",
    "operateur_identites",
)


def fiche_field_changes(before_meta: dict | None, after_meta: dict | None) -> list[dict]:
    """Détecte une modification des champs officiels de la fiche."""
    previous = before_meta if isinstance(before_meta, dict) else {}
    current = after_meta if isinstance(after_meta, dict) else {}
    changes = []
    for key in _FICHE_FIELDS:
        if _stable(previous.get(key)) != _stable(current.get(key)):
            changes.append({"champ": key, "ancienne": previous.get(key), "nouvelle": current.get(key)})
    return changes


def planned_people(source: dict | None) -> list[str]:
    record = source if isinstance(source, dict) else {}
    raw = record.get("techniciens_prevus")
    people = [_text(item) for item in raw] if isinstance(raw, list) else []
    people = [item for item in people if item]
    if people:
        return people
    single = _text(record.get("technicien_prevu"))
    if not single:
        return []
    return [item.strip() for item in single.split(",") if item.strip()]


def _same(left: object, right: object) -> bool:
    return _stable(left) == _stable(right)


def _follow(meta: dict, heritage: set[str], key: str, new_value: object, previous_value: object) -> None:
    """Une valeur héritée suit la préparation. Une valeur déjà différente est réelle."""
    current = meta.get(key)
    missing = current in (None, "", [], {})
    proposed = new_value not in (None, "", [], {})
    if not missing and key not in heritage:
        return
    if key in heritage and not missing and not _same(current, previous_value) and not _same(current, new_value):
        heritage.discard(key)
        return
    if not proposed:
        return
    meta[key] = new_value
    heritage.add(key)


def sync_inherited_pmt(payload: dict, previous_preparation: dict | None, sheet_date: object = "") -> None:
    """Recopie les valeurs prévues encore héritées. Une valeur réelle confirmée reste en place."""
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    previous = previous_preparation if isinstance(previous_preparation, dict) else {}
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    payload["meta"] = meta
    heritage = {str(item) for item in meta.get("valeurs_heritees") or [] if str(item).strip()}
    had_program = bool(_date_only(previous.get("date_prevue")) or _clock(previous.get("heure_debut")) or _clock(previous.get("heure_fin")) or _date_only(previous.get("date_fin_prevue")))
    planned_start = _date_only(preparation.get("date_prevue"))
    if not _date_only(meta.get("date_essai")) and _date_only(sheet_date) and not had_program:
        meta["date_essai"] = _date_only(sheet_date)
        heritage.discard("date_essai")
    else:
        _follow(meta, heritage, "date_essai", planned_start, _date_only(previous.get("date_prevue")))
    people = planned_people(preparation)
    previous_people = ", ".join(planned_people(previous))
    _follow(meta, heritage, "operateur", ", ".join(people), previous_people)
    if "operateur" in heritage:
        meta["operateurs"] = people
    surfaces = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
    surface = surfaces[0] if surfaces and isinstance(surfaces[0], dict) else {}
    previous_surfaces = previous.get("surfaces") if isinstance(previous.get("surfaces"), list) else []
    previous_surface = previous_surfaces[0] if previous_surfaces and isinstance(previous_surfaces[0], dict) else {}
    criteria = surface.get("criteres") if isinstance(surface.get("criteres"), dict) else {}
    individual = criteria.get("individuel") if isinstance(criteria.get("individuel"), dict) else {}
    previous_criteria = previous_surface.get("criteres") if isinstance(previous_surface.get("criteres"), dict) else {}
    previous_individual = previous_criteria.get("individuel") if isinstance(previous_criteria.get("individuel"), dict) else {}
    product = _text(surface.get("nature_revetement")) or _text(surface.get("type_enrobe"))
    previous_product = _text(previous_surface.get("nature_revetement")) or _text(previous_surface.get("type_enrobe"))
    _follow(meta, heritage, "section_controlee", _text(surface.get("identification")), _text(previous_surface.get("identification")))
    _follow(meta, heritage, "couche", _text(surface.get("couche")), _text(previous_surface.get("couche")))
    _follow(meta, heritage, "produit_controle", product, previous_product)
    _follow(meta, heritage, "numero_formule", _text(surface.get("reference_formulation")), _text(previous_surface.get("reference_formulation")))
    _follow(meta, heritage, "date_mise_en_oeuvre", _date_only(surface.get("date_mise_en_oeuvre")), _date_only(previous_surface.get("date_mise_en_oeuvre")))
    _follow(meta, heritage, "criteria_pmt_min", _text(individual.get("pmt_min_mm")), _text(previous_individual.get("pmt_min_mm")))
    _follow(meta, heritage, "criteria_source", _text(individual.get("source")), _text(previous_individual.get("source")))
    _follow(meta, heritage, "equipement_utilise", preparation.get("equipement_prevu"), previous.get("equipement_prevu"))
    if not _text(meta.get("emplacement")) or "section_controlee" in heritage:
        meta["emplacement"] = _text(meta.get("section_controlee"))
    meta["valeurs_heritees"] = sorted(heritage)


def _meta_from_pmt_form(form: dict | None, people: list[str], previous: dict | None = None) -> dict:
    """Écrit les informations communes dans la fiche, sans seconde copie."""
    current = dict(previous) if isinstance(previous, dict) else {}
    submitted = form if isinstance(form, dict) else {}
    criteres = submitted.get("criteres") if isinstance(submitted.get("criteres"), dict) else {}
    product = _text(submitted.get("nature_revetement")) or _text(submitted.get("type_enrobe"))
    current["section_controlee"] = _text(submitted.get("identification"))
    if not _text(current.get("emplacement")):
        current["emplacement"] = current["section_controlee"]
    current["couche"] = _text(submitted.get("couche"))
    current["produit_controle"] = product
    current["numero_formule"] = _text(submitted.get("reference_formulation"))
    current["lieu_fabrication"] = _text(submitted.get("lieu_fabrication"))
    current["ftp_stored_path"] = _text(submitted.get("ftp_stored_path"))
    current["date_mise_en_oeuvre"] = _text(submitted.get("date_mise_en_oeuvre"))
    current["operateurs"] = list(people)
    current["operateur"] = ", ".join(people)
    if submitted.get("operateur_identites") is not None:
        current["operateur_identites"] = _operator_identities(submitted.get("operateur_identites"))
    elif "operateur_identites" not in current and submitted.get("techniciens_prevus_identites") is not None:
        current["operateur_identites"] = _operator_identities(submitted.get("techniciens_prevus_identites"))
    if "equipement_prevu" in submitted:
        current["equipement_utilise"] = _normalize_equipment(submitted.get("equipement_prevu"))
    if criteres:
        current["criteres"] = criteres
    return current


def _apply_uniform_profile(rows: object, form: dict | None) -> None:
    """Le profil et les positions de la fiche sont ceux des lignes.

    Une série de profils déjà différents n'est pas écrasée par une seule valeur.
    """
    if not isinstance(rows, list):
        return
    submitted = form if isinstance(form, dict) else {}
    profil = _text(submitted.get("profils_prevus"))
    positions = submitted.get("positions_prevues") if isinstance(submitted.get("positions_prevues"), list) else None
    distinct = list(dict.fromkeys(_text(row.get("profil")) for row in rows if isinstance(row, dict) and _text(row.get("profil"))))
    if profil and (not distinct or distinct == [profil]):
        for row in rows:
            if isinstance(row, dict):
                row["profil"] = profil
    if positions is None:
        return
    existing = list(dict.fromkeys(
        tuple(row.get("position_codes"))
        for row in rows
        if isinstance(row, dict) and isinstance(row.get("position_codes"), list) and row.get("position_codes")
    ))
    target = tuple(positions)
    if not existing or existing == [target]:
        for row in rows:
            if isinstance(row, dict):
                row["position_codes"] = list(positions)


def apply_planned_profile(payload: dict, previous_preparation: dict | None) -> None:
    """Reporte profil et positions prévus sur les lignes encore vides."""
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    previous = previous_preparation if isinstance(previous_preparation, dict) else {}
    surfaces = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
    surface = surfaces[0] if surfaces and isinstance(surfaces[0], dict) else {}
    previous_surfaces = previous.get("surfaces") if isinstance(previous.get("surfaces"), list) else []
    previous_surface = previous_surfaces[0] if previous_surfaces and isinstance(previous_surfaces[0], dict) else {}
    next_profile = _text(surface.get("profils_prevus"))
    previous_profile = _text(previous_surface.get("profils_prevus"))
    next_positions = surface.get("positions_prevues") if isinstance(surface.get("positions_prevues"), list) else []
    previous_positions = previous_surface.get("positions_prevues") if isinstance(previous_surface.get("positions_prevues"), list) else []
    rows = payload.get("points_rows") if isinstance(payload.get("points_rows"), list) else []
    for row in rows:
        if not isinstance(row, dict) or forecast_row_has_useful_content({**row, "profil": "", "position_codes": []}):
            continue
        current_profile = _text(row.get("profil"))
        if next_profile and (not current_profile or current_profile == previous_profile):
            row["profil"] = next_profile
        current_positions = row.get("position_codes") if isinstance(row.get("position_codes"), list) else []
        if next_positions and (not current_positions or current_positions == previous_positions):
            row["position_codes"] = list(next_positions)


def apply_pmt_preparation_edit(existing: dict | None, form: dict | None, *, sheet_date: object = "") -> tuple[dict, list[dict]]:
    """Met à jour uniquement la préparation prévue.

    Les autres surfaces, les résultats, les volumes, la provenance et les
    documents déjà présents restent en place. Aucun résultat n'est recalculé.
    """
    payload = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    previous = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    preparation = dict(previous)
    surfaces = [dict(item) if isinstance(item, dict) else {} for item in preparation.get("surfaces") or []]
    first = surfaces[0] if surfaces else {}
    rest = surfaces[1:]
    submitted = form if isinstance(form, dict) else {}
    previous_meta = copy.deepcopy(payload.get("meta")) if isinstance(payload.get("meta"), dict) else {}
    count = planned_pmt_count(submitted.get("nb_points_prevus"))
    start, end, heure_debut, heure_fin = programmation_from_form(submitted)
    people = planned_people(submitted)
    if first or _text(submitted.get("plan_uid")):
        first = dict(first)
        if "plan_uid" in submitted:
            first["plan_uid"] = _text(submitted.get("plan_uid"))
            first["plan_reference"] = _text(submitted.get("plan_reference"))
        if not first.get("id"):
            first["id"] = "s1"
        surfaces = [first, *rest]
    preparation.update({
        "code": preparation.get("code") or PMT_CODE,
        "date_prevue": start,
        "date_fin_prevue": end,
        "heure_debut": heure_debut,
        "heure_fin": heure_fin,
        "nb_points_prevus": str(count) if count else "",
        "instructions": _text(submitted.get("instructions")),
        "surfaces": surfaces,
        "nature_donnees": preparation.get("nature_donnees") or "prevues",
    })
    if submitted.get("techniciens_prevus_identites") is not None:
        preparation["techniciens_prevus_identites"] = _operator_identities(submitted.get("techniciens_prevus_identites"))
    payload["preparation"] = preparation
    payload["meta"] = _meta_from_pmt_form(submitted, people, payload.get("meta") if isinstance(payload.get("meta"), dict) else {})
    if isinstance(payload.get("points_rows"), list):
        payload["points_rows"] = reconcile_forecast_rows(payload.get("points_rows"), count)
    elif isinstance(payload.get("points"), list):
        payload["points"] = reconcile_forecast_rows(payload.get("points"), count)
    else:
        payload["points_rows"] = reconcile_forecast_rows([], count)
    _apply_uniform_profile(payload.get("points_rows") or payload.get("points"), submitted)
    changes = preparation_changes(previous, preparation)
    known = {item["champ"] for item in changes}
    for item in fiche_field_changes(previous_meta, payload.get("meta") if isinstance(payload.get("meta"), dict) else {}):
        if item["champ"] not in known:
            changes.append(item)
    return payload, changes


def _zones(preparation: dict) -> list[dict]:
    zones = preparation.get("zones")
    if not isinstance(zones, list):
        return []
    return [dict(item) for item in zones if isinstance(item, dict)]


def _zone_quantity(zones: list[dict]) -> str:
    total = 0
    seen = False
    for zone in zones:
        raw = _text(zone.get("nb_points_prevus"))
        if not raw:
            continue
        try:
            total += int(raw)
        except ValueError:
            continue
        seen = True
    return str(total) if seen else ""


def resolved_planned_quantity(preparation: dict | None) -> str:
    """Quantité déjà portée par la préparation, sans en créer une seconde."""
    document = preparation if isinstance(preparation, dict) else {}
    zones = _zones(document)
    if zones:
        return _zone_quantity(zones)
    return _text(document.get("nb_points_prevus"))


def _common_snapshot(preparation: dict) -> dict:
    equipment = preparation.get("equipement_prevu") if isinstance(preparation.get("equipement_prevu"), dict) else {}
    return {
        "date_prevue": _text(preparation.get("date_prevue")),
        "date_fin_prevue": _text(preparation.get("date_fin_prevue")),
        "heure_debut": _text(preparation.get("heure_debut")),
        "heure_fin": _text(preparation.get("heure_fin")),
        "technicien_prevu": _text(preparation.get("technicien_prevu")),
        "equipement_prevu": _text(equipment.get("equipment_code") or equipment.get("materiel")),
        "instructions": _text(preparation.get("instructions")),
        "nb_points_prevus": resolved_planned_quantity(preparation),
    }


def common_preparation_changes(before: dict, after: dict) -> list[dict]:
    left = _common_snapshot(before)
    right = _common_snapshot(after)
    changes = []
    for key in left:
        if _stable(left[key]) != _stable(right[key]):
            changes.append({"champ": key, "ancienne": left[key], "nouvelle": right[key]})
    return changes


def apply_common_preparation_edit(existing: dict | None, form: dict | None) -> tuple[dict, list[dict]]:
    """Enregistre la programmation commune sans remplacer la préparation technique.

    Les zones, critères, résultats et autres clés restent en place. Lorsqu'une
    seule zone porte déjà la quantité, c'est cette quantité qui est ajustée.
    Plusieurs zones ne sont pas résumées dans un second nombre.
    """
    payload = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    previous = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    preparation = dict(previous)
    submitted = form if isinstance(form, dict) else {}
    start, end, heure_debut, heure_fin = programmation_from_form(submitted)
    zones = _zones(preparation)
    incoming_qty = _text(submitted.get("nb_points_prevus"))
    preparation.update({
        "date_prevue": start,
        "date_fin_prevue": end,
        "heure_debut": heure_debut,
        "heure_fin": heure_fin,
        "techniciens_prevus": planned_people(submitted),
        "technicien_prevu": ", ".join(planned_people(submitted)),
        "equipement_prevu": _normalize_equipment(submitted.get("equipement_prevu")),
        "instructions": _text(submitted.get("instructions")),
    })
    if submitted.get("techniciens_prevus_identites") is not None:
        preparation["techniciens_prevus_identites"] = _operator_identities(submitted.get("techniciens_prevus_identites"))
    if len(zones) > 1:
        preparation["zones"] = zones
    elif len(zones) == 1:
        zone = dict(zones[0])
        if incoming_qty != _text(zone.get("nb_points_prevus")):
            zone["nb_points_prevus"] = incoming_qty
        preparation["zones"] = [zone]
    else:
        preparation["nb_points_prevus"] = incoming_qty
    payload["preparation"] = preparation
    return payload, common_preparation_changes(previous, preparation)
