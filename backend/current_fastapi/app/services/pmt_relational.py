"""Lecture et enregistrement opérationnels de la PMT.

Les tables core.pmt_fiche et core.pmt sont la source des mesures et de la
fiche. Le JSON reste un échange API et un snapshot documentaire figé.
Une absence de mesure reste NULL. Le moteur de calcul n'est pas recopié ici :
les résultats déjà produits par le moteur existant restent calculés à la lecture.
La date réelle de référence est core.feuilles_terrain.date_feuille.
"""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.point_metier import (
    allocate_permanent_number,
    permanent_numbering_ready,
    permanent_point_number,
    remember_business_number,
)
from app.services.terrain_preparation import empty_pmt_criteria

PMT_CODE = "PMT"
DIAMETER_COLUMNS = tuple(f"d{index}_mm" for index in range(1, 11))
FICHE_META_KEYS = (
    "section_controlee",
    "partie_ouvrage",
    "description_visuelle",
    "conditions_meteo",
    "ftp_stored_path",
    "ftp_identifiant",
    "ftp_version",
    "ftp_designation",
    "produit_controle",
    "fabricant",
    "lieu_fabrication",
    "numero_formule",
    "couche",
    "epaisseur_couche_cm",
    "date_mise_en_oeuvre",
    "atelier_mise_en_oeuvre",
    "volume_materiau_mm3",
    "acquisition_pmt",
    "criteres",
    "criteria_pmt_min",
    "conclusion_courte",
    "commentaires",
    "designation_enrobe",
    "ftp_lien",
    "ftp_caracteristiques",
    "statistiques_historiques",
    "emplacement",
    "criteria_source",
    "criteria_definition",
    "criteria_conformity_min_pct",
    "date_essai",
    "operateur",
    "operateurs",
    "operateur_identites",
    "norme",
    "laboratoire",
    "chrono",
    "reference_chantier",
    "demande_id",
    "intervention_id",
    "campaign_id",
    "equipement_utilise",
    "constat_visuel",
    "nature_materiau",
    "volume_materiau_texte",
)
ARCHIVE_META_KEYS = (
    "provenance",
    "transfert",
    "contexte_import",
    "synthese_source",
    "valeurs_heritees",
    "signataire_nom",
    "signataire_fonction",
)
LIFECYCLE_JSON_KEYS = (
    "rapport_status",
    "validation_status",
    "report_status",
    "validation_comment",
    "correction_reasons",
    "last_correction_at",
    "correction_requested_by",
    "correction_requested_at",
    "technician_reply",
    "technician_replied_at",
    "technician_replied_by",
    "validation_history",
    "document_signatures",
    "redacteur",
    "resume",
)


def pmt_relational_ready(conn) -> bool:
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'core' AND table_name = 'pmt'
            """
        ).fetchone()
    except Exception:
        return False
    return row is not None


def is_pmt_code(code: object) -> bool:
    return str(code or "").strip().upper() == PMT_CODE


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


def _list(value: object) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        try:
            loaded = json.loads(value)
        except json.JSONDecodeError:
            return []
        return loaded if isinstance(loaded, list) else []
    return []


def parse_measure(value: object) -> Decimal | None:
    """Retourne un nombre, ou None si la mesure est absente. Le zéro saisi reste zéro."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).replace("\u00a0", "").replace("\u202f", "").replace(" ", "").replace(",", ".")
    if not text or text in {".", "-", "+"}:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def format_measure(value: object) -> str:
    number = parse_measure(value)
    if number is None:
        return ""
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _json_param(value: object) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _flag(value: object) -> bool:
    if value is True or value == 1:
        return True
    return _text(value).lower() in {"1", "true", "oui", "actif"}


def _column_ready(conn, table: str, column: str) -> bool:
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'core' AND table_name = ? AND column_name = ?
            """,
            (table, column),
        ).fetchone()
    except Exception:
        return False
    return row is not None


def _table_ready(conn, schema: str, table: str) -> bool:
    try:
        row = conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = ? AND table_name = ?
            """,
            (schema, table),
        ).fetchone()
    except Exception:
        return False
    return row is not None


def _finalisation_ready(conn) -> bool:
    return _column_ready(conn, "pmt_fiche", "emplacement")


def _criteria_columns(criteria: dict) -> dict[str, object]:
    source = criteria if isinstance(criteria, dict) else empty_pmt_criteria()
    individuel = source.get("individuel") if isinstance(source.get("individuel"), dict) else {}
    moyenne = source.get("moyenne") if isinstance(source.get("moyenne"), dict) else {}
    statistique = source.get("statistique") if isinstance(source.get("statistique"), dict) else {}
    return {
        "individuel_actif": _flag(individuel.get("actif")),
        "individuel_pmt_min_mm": _text(individuel.get("pmt_min_mm")),
        "individuel_source": _text(individuel.get("source")),
        "individuel_reference": _text(individuel.get("reference")),
        "moyenne_actif": _flag(moyenne.get("actif")),
        "moyenne_pmt_moyenne_min_mm": _text(moyenne.get("pmt_moyenne_min_mm")),
        "moyenne_source": _text(moyenne.get("source")),
        "moyenne_reference": _text(moyenne.get("reference")),
        "statistique_actif": _flag(statistique.get("actif")),
        "statistique_seuil_pmt_mm": _text(statistique.get("seuil_pmt_mm")),
        "statistique_proportion_min_pct": _text(statistique.get("proportion_min_pct")),
        "statistique_source": _text(statistique.get("source")),
        "statistique_reference": _text(statistique.get("reference")),
    }


def _criteria_from_row(row: dict) -> dict:
    return {
        "individuel": {
            "actif": bool(row.get("individuel_actif")),
            "pmt_min_mm": row.get("individuel_pmt_min_mm") or "",
            "source": row.get("individuel_source") or "",
            "reference": row.get("individuel_reference") or "",
        },
        "moyenne": {
            "actif": bool(row.get("moyenne_actif")),
            "pmt_moyenne_min_mm": row.get("moyenne_pmt_moyenne_min_mm") or "",
            "source": row.get("moyenne_source") or "",
            "reference": row.get("moyenne_reference") or "",
        },
        "statistique": {
            "actif": bool(row.get("statistique_actif")),
            "seuil_pmt_mm": row.get("statistique_seuil_pmt_mm") or "",
            "proportion_min_pct": row.get("statistique_proportion_min_pct") or "",
            "source": row.get("statistique_source") or "",
            "reference": row.get("statistique_reference") or "",
        },
    }


def _planned_positions(values: object) -> tuple[bool, bool, bool]:
    if isinstance(values, str):
        items = [part.strip().upper() for part in values.replace("/", " ").replace(",", " ").split()]
    elif isinstance(values, list):
        items = [_text(item).upper() for item in values]
    else:
        items = []
    return ("G" in items, "A" in items, "D" in items)


def _positions_list(flag_g: object, flag_a: object, flag_d: object) -> list[str]:
    codes = []
    if flag_g:
        codes.append("G")
    if flag_a:
        codes.append("A")
    if flag_d:
        codes.append("D")
    return codes


def _ftp_version_id(meta: dict) -> int | None:
    lien = meta.get("ftp_lien") if isinstance(meta.get("ftp_lien"), dict) else {}
    raw = lien.get("version_id")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _surfaces(payload: dict) -> list[dict]:
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    surfaces = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
    return [item for item in surfaces if isinstance(item, dict)]


def _affaire_id(conn, feuille_id: int) -> int | None:
    row = conn.execute(
        """
        SELECT COALESCE(d.affaire_rst_id, di.affaire_rst_id) AS affaire_id
        FROM feuilles_terrain f
        LEFT JOIN demandes d ON d.id = f.demande_id
        LEFT JOIN interventions i ON i.id = f.intervention_id
        LEFT JOIN demandes di ON di.id = i.demande_id
        WHERE f.id = ?
        """,
        (int(feuille_id),),
    ).fetchone()
    if row is None or row["affaire_id"] is None:
        return None
    return int(row["affaire_id"])


def _surface(payload: dict) -> dict:
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    surfaces = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
    return surfaces[0] if surfaces and isinstance(surfaces[0], dict) else {}


def _criteria(meta: dict, surface: dict) -> dict:
    source = meta.get("criteres") if isinstance(meta.get("criteres"), dict) else None
    if source is None and isinstance(surface.get("criteres"), dict):
        source = surface.get("criteres")
    if not isinstance(source, dict):
        return empty_pmt_criteria()
    return source


def _ftp_produit_id(meta: dict) -> int | None:
    lien = meta.get("ftp_lien") if isinstance(meta.get("ftp_lien"), dict) else {}
    raw = lien.get("produit_id")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _positions(row: dict) -> tuple[bool, bool, bool]:
    codes = row.get("position_codes")
    if isinstance(codes, str):
        items = [part.strip().upper() for part in codes.replace("/", " ").replace(",", " ").split()]
    elif isinstance(codes, list):
        items = [_text(item).upper() for item in codes]
    else:
        items = []
        if row.get("position_g"):
            items.append("G")
        if row.get("position_a"):
            items.append("A")
        if row.get("position_d"):
            items.append("D")
    return ("G" in items, "A" in items, "D" in items)


def _diameters(row: dict) -> list[Decimal | None]:
    raw = row.get("diametres_mm")
    values: list[object]
    if isinstance(raw, list):
        values = list(raw[:10])
    else:
        values = [row.get(column) for column in DIAMETER_COLUMNS]
    while len(values) < 10:
        values.append(None)
    return [parse_measure(item) for item in values[:10]]


def _observation(row: dict) -> str:
    return _text(row.get("observation") or row.get("observations"))


def _row_number(row: dict) -> int | None:
    stored = row.get("numero_permanent")
    if stored not in (None, ""):
        try:
            number = int(stored)
        except (TypeError, ValueError):
            number = 0
        if number >= 1:
            return number
    return permanent_point_number(row.get("point") or row.get("numero_point"))


def strip_pmt_operational_json(payload: dict | None) -> dict:
    """Retire du JSON opérationnel toute donnée métier déjà relationnelle."""
    source = dict(payload) if isinstance(payload, dict) else {}
    source.pop("points_rows", None)
    source.pop("points", None)
    source.pop("resume", None)
    for key in LIFECYCLE_JSON_KEYS:
        source.pop(key, None)
    source.pop("preparation_applied", None)
    meta = dict(source.get("meta") or {}) if isinstance(source.get("meta"), dict) else {}
    for key in FICHE_META_KEYS:
        meta.pop(key, None)
    source["meta"] = {key: meta[key] for key in ARCHIVE_META_KEYS if key in meta}
    if not source["meta"]:
        source.pop("meta", None)
    source.pop("preparation", None)
    source.pop("transfert", None)
    source.pop("intervention_id", None)
    source.pop("demande_id", None)
    source.pop("campaign_id", None)
    source.pop("campagne_id", None)
    return source


def persist_pmt_payload(conn, feuille_id: int, payload: dict | None, *, affaire_id: int | None = None) -> dict:
    """Enregistre la fiche et les points, puis retourne le payload hydraté."""
    if not pmt_relational_ready(conn):
        raise RuntimeError("Les tables relationnelles PMT ne sont pas disponibles.")
    document = dict(payload) if isinstance(payload, dict) else {}
    meta = dict(document.get("meta") or {}) if isinstance(document.get("meta"), dict) else {}
    preparation = dict(document.get("preparation") or {}) if isinstance(document.get("preparation"), dict) else {}
    surface = _surface(document)
    criteria = _criteria(meta, surface)
    positions = surface.get("positions_prevues") if isinstance(surface.get("positions_prevues"), list) else []
    representation_id = parse_measure(surface.get("representation_id"))
    revision_id = parse_measure(surface.get("revision_id"))
    conn.execute(
        """
        INSERT INTO core.pmt_fiche (
            feuille_id, section_controlee, partie_ouvrage, description_visuelle, conditions_meteo,
            ftp_stored_path, ftp_identifiant, ftp_version, ftp_designation, ftp_produit_id,
            produit_controle, fabricant, lieu_fabrication, numero_formule, couche, epaisseur_couche_cm,
            date_mise_en_oeuvre, atelier_mise_en_oeuvre, volume_commun_mm3, mode_acquisition,
            criteres, criteria_pmt_min, conclusion, commentaires, date_prevue, date_fin_prevue,
            heure_debut, heure_fin, nb_points_prevus, instructions, profils_prevus, positions_prevues,
            plan_uid, plan_reference, representation_id, revision_id, designation_enrobe,
            nature_revetement, type_enrobe, statistiques_historiques, ftp_lien, ftp_caracteristiques,
            updated_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?::jsonb, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?::jsonb, ?::jsonb, now()
        )
        ON CONFLICT (feuille_id) DO UPDATE SET
            section_controlee = EXCLUDED.section_controlee,
            partie_ouvrage = EXCLUDED.partie_ouvrage,
            description_visuelle = EXCLUDED.description_visuelle,
            conditions_meteo = EXCLUDED.conditions_meteo,
            ftp_stored_path = EXCLUDED.ftp_stored_path,
            ftp_identifiant = EXCLUDED.ftp_identifiant,
            ftp_version = EXCLUDED.ftp_version,
            ftp_designation = EXCLUDED.ftp_designation,
            ftp_produit_id = EXCLUDED.ftp_produit_id,
            produit_controle = EXCLUDED.produit_controle,
            fabricant = EXCLUDED.fabricant,
            lieu_fabrication = EXCLUDED.lieu_fabrication,
            numero_formule = EXCLUDED.numero_formule,
            couche = EXCLUDED.couche,
            epaisseur_couche_cm = EXCLUDED.epaisseur_couche_cm,
            date_mise_en_oeuvre = EXCLUDED.date_mise_en_oeuvre,
            atelier_mise_en_oeuvre = EXCLUDED.atelier_mise_en_oeuvre,
            volume_commun_mm3 = EXCLUDED.volume_commun_mm3,
            mode_acquisition = EXCLUDED.mode_acquisition,
            criteres = EXCLUDED.criteres,
            criteria_pmt_min = EXCLUDED.criteria_pmt_min,
            conclusion = EXCLUDED.conclusion,
            commentaires = EXCLUDED.commentaires,
            date_prevue = EXCLUDED.date_prevue,
            date_fin_prevue = EXCLUDED.date_fin_prevue,
            heure_debut = EXCLUDED.heure_debut,
            heure_fin = EXCLUDED.heure_fin,
            nb_points_prevus = EXCLUDED.nb_points_prevus,
            instructions = EXCLUDED.instructions,
            profils_prevus = EXCLUDED.profils_prevus,
            positions_prevues = EXCLUDED.positions_prevues,
            plan_uid = EXCLUDED.plan_uid,
            plan_reference = EXCLUDED.plan_reference,
            representation_id = EXCLUDED.representation_id,
            revision_id = EXCLUDED.revision_id,
            designation_enrobe = EXCLUDED.designation_enrobe,
            nature_revetement = EXCLUDED.nature_revetement,
            type_enrobe = EXCLUDED.type_enrobe,
            statistiques_historiques = EXCLUDED.statistiques_historiques,
            ftp_lien = EXCLUDED.ftp_lien,
            ftp_caracteristiques = EXCLUDED.ftp_caracteristiques,
            updated_at = now()
        """,
        (
            int(feuille_id),
            _text(meta.get("section_controlee") or meta.get("emplacement") or surface.get("identification")),
            _text(meta.get("partie_ouvrage") or surface.get("partie_ouvrage")),
            _text(meta.get("description_visuelle")),
            _text(meta.get("conditions_meteo")),
            _text(meta.get("ftp_stored_path") or surface.get("ftp_stored_path")),
            _text(meta.get("ftp_identifiant")),
            _text(meta.get("ftp_version")),
            _text(meta.get("ftp_designation")),
            _ftp_produit_id(meta),
            _text(meta.get("produit_controle") or surface.get("nature_revetement") or surface.get("type_enrobe")),
            _text(meta.get("fabricant")),
            _text(meta.get("lieu_fabrication") or surface.get("lieu_fabrication")),
            _text(meta.get("numero_formule") or surface.get("reference_formulation")),
            _text(meta.get("couche") or surface.get("couche")),
            parse_measure(meta.get("epaisseur_couche_cm")),
            _text(meta.get("date_mise_en_oeuvre") or surface.get("date_mise_en_oeuvre")),
            _text(meta.get("atelier_mise_en_oeuvre")),
            parse_measure(meta.get("volume_materiau_mm3")),
            _text(meta.get("acquisition_pmt")),
            json.dumps(criteria, ensure_ascii=False),
            _text(meta.get("criteria_pmt_min")),
            _text(meta.get("conclusion_courte") or meta.get("conclusion")),
            _text(meta.get("commentaires")),
            _text(preparation.get("date_prevue")),
            _text(preparation.get("date_fin_prevue")),
            _text(preparation.get("heure_debut")),
            _text(preparation.get("heure_fin")),
            _text(preparation.get("nb_points_prevus") or surface.get("nb_points_prevus")),
            _text(preparation.get("instructions") or surface.get("observations")),
            _text(surface.get("profils_prevus")),
            json.dumps(positions, ensure_ascii=False),
            _text(surface.get("plan_uid")),
            _text(surface.get("plan_reference")),
            int(representation_id) if representation_id is not None else None,
            int(revision_id) if revision_id is not None else None,
            _text(meta.get("designation_enrobe")),
            _text(surface.get("nature_revetement") or meta.get("produit_controle")),
            _text(surface.get("type_enrobe")),
            _json_param(meta.get("statistiques_historiques") if isinstance(meta.get("statistiques_historiques"), dict) else None),
            _json_param(meta.get("ftp_lien") if isinstance(meta.get("ftp_lien"), dict) else None),
            _json_param(meta.get("ftp_caracteristiques") if isinstance(meta.get("ftp_caracteristiques"), list) else None),
        ),
    )

    incoming = document.get("points_rows") if isinstance(document.get("points_rows"), list) else []
    existing_rows = conn.execute(
        "SELECT id, numero_point FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
        (int(feuille_id),),
    ).fetchall()
    existing_by_id = {int(row["id"]): dict(row) for row in existing_rows}
    affaire = affaire_id if affaire_id is not None else _affaire_id(conn, int(feuille_id))
    used_numbers = {
        int(row["numero_point"])
        for row in conn.execute(
            """
            SELECT p.numero_point
            FROM core.pmt p
            JOIN feuilles_terrain f ON f.id = p.feuille_id
            LEFT JOIN demandes d ON d.id = f.demande_id
            LEFT JOIN interventions i ON i.id = f.intervention_id
            LEFT JOIN demandes di ON di.id = i.demande_id
            WHERE COALESCE(d.affaire_rst_id, di.affaire_rst_id) IS NOT DISTINCT FROM ?
            """,
            (affaire,),
        ).fetchall()
    } if affaire is not None else {int(row["numero_point"]) for row in existing_rows}

    planned: list[tuple[int | None, int, int, dict]] = []
    kept_ids: set[int] = set()
    ordre = 0
    for raw in incoming:
        if not isinstance(raw, dict):
            continue
        ordre += 1
        current_id = None
        try:
            candidate = int(raw.get("id"))
        except (TypeError, ValueError):
            candidate = 0
        if candidate in existing_by_id and candidate not in kept_ids:
            current_id = candidate
            kept_ids.add(candidate)
        number = _row_number(raw)
        if current_id is not None:
            number = int(existing_by_id[current_id]["numero_point"])
        elif number is None or number in used_numbers:
            if affaire is not None and permanent_numbering_ready(conn):
                number = allocate_permanent_number(conn, int(affaire), PMT_CODE)
            else:
                number = (max(used_numbers) + 1) if used_numbers else ordre
        if affaire is not None:
            remember_business_number(conn, int(affaire), PMT_CODE, int(number))
        used_numbers.add(int(number))
        planned.append((current_id, int(number), ordre, raw))

    for row_id in existing_by_id:
        if row_id not in kept_ids:
            conn.execute("DELETE FROM core.pmt WHERE id = ? AND feuille_id = ?", (row_id, int(feuille_id)))
    if kept_ids:
        conn.execute(
            "UPDATE core.pmt SET ordre = -id WHERE feuille_id = ?",
            (int(feuille_id),),
        )

    for current_id, number, ordre, raw in planned:
        diameters = _diameters(raw)
        position_g, position_a, position_d = _positions(raw)
        mean = parse_measure(
            raw.get("diametre_moyen_tache_mm")
            if raw.get("diametre_moyen_tache_mm") not in (None, "")
            else raw.get("diametre_moyen_mm")
            or raw.get("diametre_moyen_utilise_mm")
            or raw.get("diametre_moyen_calcule_mm")
        )
        pmt_value = parse_measure(
            raw.get("profondeur_macrotexture_mm")
            if raw.get("profondeur_macrotexture_mm") not in (None, "")
            else raw.get("pmt_mm") or raw.get("pmt_calculee_mm") or raw.get("pmt_saisie_mm")
        )
        if current_id is None:
            inserted = conn.execute(
                """
                INSERT INTO core.pmt (
                    feuille_id, numero_point, ordre, profil, position_g, position_a, position_d,
                    observation, acquisition, d1_mm, d2_mm, d3_mm, d4_mm, d5_mm, d6_mm, d7_mm, d8_mm,
                    d9_mm, d10_mm, diametre_moyen_saisi_mm, diametre_moyen_mm, volume_specifique_mm3,
                    volume_utilise_mm3, pmt_saisie_mm, pmt_mm, provenance, moteur_version
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                RETURNING id
                """,
                (
                    int(feuille_id),
                    number,
                    ordre,
                    _text(raw.get("profil")),
                    position_g,
                    position_a,
                    position_d,
                    _observation(raw),
                    _text(raw.get("acquisition")),
                    *diameters,
                    parse_measure(raw.get("diametre_moyen_saisi_mm")),
                    mean,
                    parse_measure(raw.get("volume_specifique_mm3")),
                    parse_measure(raw.get("volume_utilise_mm3")),
                    parse_measure(raw.get("pmt_saisie_mm")),
                    pmt_value,
                    _text(raw.get("provenance") or raw.get("provenance_pmt")),
                    _text(raw.get("moteur_version")),
                ),
            ).fetchone()
            kept_ids.add(int(inserted["id"]))
        else:
            conn.execute(
                """
                UPDATE core.pmt SET
                    numero_point = ?, ordre = ?, profil = ?, position_g = ?, position_a = ?, position_d = ?,
                    observation = ?, acquisition = ?, d1_mm = ?, d2_mm = ?, d3_mm = ?, d4_mm = ?, d5_mm = ?,
                    d6_mm = ?, d7_mm = ?, d8_mm = ?, d9_mm = ?, d10_mm = ?, diametre_moyen_saisi_mm = ?,
                    diametre_moyen_mm = ?, volume_specifique_mm3 = ?, volume_utilise_mm3 = ?,
                    pmt_saisie_mm = ?, pmt_mm = ?, provenance = ?, moteur_version = ?, updated_at = now()
                WHERE id = ? AND feuille_id = ?
                """,
                (
                    number,
                    ordre,
                    _text(raw.get("profil")),
                    position_g,
                    position_a,
                    position_d,
                    _observation(raw),
                    _text(raw.get("acquisition")),
                    *diameters,
                    parse_measure(raw.get("diametre_moyen_saisi_mm")),
                    mean,
                    parse_measure(raw.get("volume_specifique_mm3")),
                    parse_measure(raw.get("volume_utilise_mm3")),
                    parse_measure(raw.get("pmt_saisie_mm")),
                    pmt_value,
                    _text(raw.get("provenance") or raw.get("provenance_pmt")),
                    _text(raw.get("moteur_version")),
                    current_id,
                    int(feuille_id),
                ),
            )
        if _column_ready(conn, "pmt", "surface_key"):
            point_id = current_id
            if point_id is None:
                stored = conn.execute(
                    "SELECT id FROM core.pmt WHERE feuille_id = ? AND numero_point = ?",
                    (int(feuille_id), int(number)),
                ).fetchone()
                point_id = int(stored["id"]) if stored is not None else None
            if point_id is not None:
                conn.execute(
                    "UPDATE core.pmt SET surface_key = ? WHERE id = ? AND feuille_id = ?",
                    (_text(raw.get("surface_id")), int(point_id), int(feuille_id)),
                )
    _persist_fiche_finale(conn, int(feuille_id), document)
    _persist_common_sheet(conn, int(feuille_id), document)
    return hydrate_pmt_payload(conn, int(feuille_id), document)


def _point_payload(row: dict) -> dict:
    diameters = []
    last = 0
    raw_diameters = [row.get(column) for column in DIAMETER_COLUMNS]
    for index, value in enumerate(raw_diameters, start=1):
        if value is not None:
            last = index
    for value in raw_diameters[:last]:
        diameters.append(format_measure(value))
    positions = []
    if row.get("position_g"):
        positions.append("G")
    if row.get("position_a"):
        positions.append("A")
    if row.get("position_d"):
        positions.append("D")
    pmt = format_measure(row.get("pmt_mm"))
    mean = format_measure(row.get("diametre_moyen_mm"))
    observation = row.get("observation") or ""
    payload = {
        "id": int(row["id"]),
        "pmt_id": int(row["id"]),
        "point": f"P{int(row['numero_point']):02d}",
        "numero_permanent": int(row["numero_point"]),
        "ordre": int(row["ordre"]),
        "profil": row.get("profil") or "",
        "position_codes": positions,
        "observation": observation,
        "observations": observation,
        "acquisition": row.get("acquisition") or "",
        "diametres_mm": diameters,
        "diametre_moyen_saisi_mm": format_measure(row.get("diametre_moyen_saisi_mm")),
        "diametre_moyen_mm": mean,
        "diametre_moyen_tache_mm": mean,
        "diametre_moyen_calcule_mm": mean if (row.get("acquisition") or "") == "diametres_individuels" else "",
        "volume_specifique_mm3": format_measure(row.get("volume_specifique_mm3")),
        "volume_utilise_mm3": format_measure(row.get("volume_utilise_mm3")),
        "pmt_saisie_mm": format_measure(row.get("pmt_saisie_mm")),
        "pmt_mm": pmt,
        "profondeur_macrotexture_mm": pmt,
        "provenance": row.get("provenance") or "",
        "provenance_pmt": row.get("provenance") or "",
        "moteur_version": row.get("moteur_version") or "",
        "moteur": "pmt-macrotexture-1" if row.get("moteur_version") else "",
        "previsionnel": pmt == "" and not diameters and format_measure(row.get("diametre_moyen_saisi_mm")) == "",
        "surface_id": row.get("surface_key") or "",
    }
    return payload


def hydrate_pmt_payload(conn, feuille_id: int, payload: dict | None = None) -> dict:
    document = dict(payload) if isinstance(payload, dict) else {}
    if not pmt_relational_ready(conn):
        return document
    fiche = conn.execute("SELECT * FROM core.pmt_fiche WHERE feuille_id = ?", (int(feuille_id),)).fetchone()
    if fiche is None:
        recovered = _recover_if_needed(conn, int(feuille_id), document)
        if recovered is not None:
            return recovered
        document["points_rows"] = []
        return document
    rows = conn.execute(
        "SELECT * FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
        (int(feuille_id),),
    ).fetchall()
    meta = dict(document.get("meta") or {}) if isinstance(document.get("meta"), dict) else {}
    meta.update({
        "section_controlee": fiche["section_controlee"] or "",
        "emplacement": meta.get("emplacement") or fiche["section_controlee"] or "",
        "partie_ouvrage": fiche["partie_ouvrage"] or "",
        "description_visuelle": fiche["description_visuelle"] or "",
        "conditions_meteo": fiche["conditions_meteo"] or "",
        "ftp_stored_path": fiche["ftp_stored_path"] or "",
        "ftp_identifiant": fiche["ftp_identifiant"] or "",
        "ftp_version": fiche["ftp_version"] or "",
        "ftp_designation": fiche["ftp_designation"] or "",
        "produit_controle": fiche["produit_controle"] or "",
        "fabricant": fiche["fabricant"] or "",
        "lieu_fabrication": fiche["lieu_fabrication"] or "",
        "numero_formule": fiche["numero_formule"] or "",
        "couche": fiche["couche"] or "",
        "epaisseur_couche_cm": format_measure(fiche["epaisseur_couche_cm"]),
        "date_mise_en_oeuvre": fiche["date_mise_en_oeuvre"] or "",
        "atelier_mise_en_oeuvre": fiche["atelier_mise_en_oeuvre"] or "",
        "volume_materiau_mm3": format_measure(fiche["volume_commun_mm3"]),
        "acquisition_pmt": fiche["mode_acquisition"] or "",
        "criteres": _object(fiche["criteres"]) or empty_pmt_criteria(),
        "criteria_pmt_min": fiche["criteria_pmt_min"] or "",
        "conclusion_courte": fiche["conclusion"] or "",
        "commentaires": fiche["commentaires"] or "",
        "designation_enrobe": fiche["designation_enrobe"] or "",
    })
    ftp_lien = fiche["ftp_lien"]
    if ftp_lien:
        meta["ftp_lien"] = _object(ftp_lien) if not isinstance(ftp_lien, dict) else ftp_lien
    caracteristiques = fiche["ftp_caracteristiques"]
    if caracteristiques:
        meta["ftp_caracteristiques"] = _list(caracteristiques) if not isinstance(caracteristiques, list) else caracteristiques
    historiques = fiche["statistiques_historiques"]
    if historiques:
        meta["statistiques_historiques"] = _object(historiques) if not isinstance(historiques, dict) else historiques
    document["meta"] = meta
    preparation = dict(document.get("preparation") or {}) if isinstance(document.get("preparation"), dict) else {}
    if preparation or fiche["date_prevue"] or fiche["nb_points_prevus"] or fiche["section_controlee"]:
        preparation.setdefault("code", PMT_CODE)
        preparation["date_prevue"] = fiche["date_prevue"] or preparation.get("date_prevue") or ""
        preparation["date_fin_prevue"] = fiche["date_fin_prevue"] or ""
        preparation["heure_debut"] = fiche["heure_debut"] or ""
        preparation["heure_fin"] = fiche["heure_fin"] or ""
        preparation["nb_points_prevus"] = fiche["nb_points_prevus"] or ""
        preparation["instructions"] = fiche["instructions"] or ""
        surfaces = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
        surface = dict(surfaces[0]) if surfaces and isinstance(surfaces[0], dict) else {"id": "s1"}
        surface.update({
            "identification": fiche["section_controlee"] or "",
            "partie_ouvrage": fiche["partie_ouvrage"] or "",
            "couche": fiche["couche"] or "",
            "nature_revetement": fiche["nature_revetement"] or fiche["produit_controle"] or "",
            "type_enrobe": fiche["type_enrobe"] or "",
            "reference_formulation": fiche["numero_formule"] or "",
            "date_mise_en_oeuvre": fiche["date_mise_en_oeuvre"] or "",
            "nb_points_prevus": fiche["nb_points_prevus"] or "",
            "profils_prevus": fiche["profils_prevus"] or "",
            "positions_prevues": _list(fiche["positions_prevues"]),
            "plan_uid": fiche["plan_uid"] or "",
            "plan_reference": fiche["plan_reference"] or "",
            "criteres": _object(fiche["criteres"]) or empty_pmt_criteria(),
            "observations": fiche["instructions"] or surface.get("observations") or "",
        })
        if fiche["representation_id"] is not None:
            surface["representation_id"] = int(fiche["representation_id"])
        if fiche["revision_id"] is not None:
            surface["revision_id"] = int(fiche["revision_id"])
        preparation["surfaces"] = [surface, *[item for item in surfaces[1:] if isinstance(item, dict)]]
        document["preparation"] = preparation
    document["points_rows"] = [_point_payload(dict(row)) for row in rows]
    _hydrate_fiche_finale(conn, int(feuille_id), document, fiche)
    _hydrate_common_sheet(conn, int(feuille_id), document)
    document.pop("resume", None)
    document.pop("document_signatures", None)
    return document


def _recover_if_needed(conn, feuille_id: int, payload: dict) -> dict | None:
    """Reprise ponctuelle : une feuille encore uniquement en JSON est recopiée une fois."""
    rows = payload.get("points_rows") if isinstance(payload.get("points_rows"), list) else []
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    if not rows and not meta and not preparation:
        return None
    if not rows and not any(_text(meta.get(key)) for key in ("section_controlee", "couche", "produit_controle", "volume_materiau_mm3")):
        if preparation.get("code") != PMT_CODE:
            return None
    return persist_pmt_payload(conn, feuille_id, payload)


def load_pmt_operational_payload(conn, feuille_id: int, raw_payload: object, code: object) -> dict:
    payload = raw_payload if isinstance(raw_payload, dict) else _object(raw_payload)
    if not is_pmt_code(code):
        return payload
    if not pmt_relational_ready(conn):
        return payload
    return hydrate_pmt_payload(conn, int(feuille_id), payload)


def store_pmt_operational_payload(conn, feuille_id: int, payload: dict | None, code: object, *, affaire_id: int | None = None) -> dict:
    document = dict(payload) if isinstance(payload, dict) else {}
    if not is_pmt_code(code) or not pmt_relational_ready(conn):
        return document
    hydrated = persist_pmt_payload(conn, int(feuille_id), document, affaire_id=affaire_id)
    stripped = strip_pmt_operational_json(hydrated)
    conn.execute(
        "UPDATE feuilles_terrain SET resultats_json = ? WHERE id = ?",
        (json.dumps(stripped, ensure_ascii=False), int(feuille_id)),
    )
    _strip_series_payload(conn, int(feuille_id), hydrated)
    return hydrated


def hydrate_feuille_rows(conn, rows: list[dict]) -> list[dict]:
    if not rows or not pmt_relational_ready(conn):
        return rows
    pmt_ids = [int(row["uid"] if "uid" in row else row["id"]) for row in rows if is_pmt_code(row.get("code_feuille") or row.get("code"))]
    if not pmt_ids:
        return rows
    hydrated = []
    for row in rows:
        item = dict(row)
        code = item.get("code_feuille") or item.get("code")
        if is_pmt_code(code) and "resultats_json" in item:
            feuille_id = int(item["uid"] if "uid" in item else item["id"])
            payload = load_pmt_operational_payload(conn, feuille_id, item.get("resultats_json"), code)
            item["resultats_json"] = json.dumps(payload, ensure_ascii=False)
            item["points_count"] = len(payload.get("points_rows") or [])
        hydrated.append(item)
    return hydrated


def _implantation_points_ready(conn) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = 'implantation' AND table_name = 'point'
        """
    ).fetchone()
    return row is not None


def _graphic_aliases(payload: dict) -> list[tuple[int, set[str]]]:
    aliases: list[tuple[int, set[str]]] = []
    rows = payload.get("points_rows") if isinstance(payload.get("points_rows"), list) else []
    ordre = 0
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        ordre += 1
        keys: set[str] = set()
        for field in ("id", "pmt_id", "point", "numero_permanent"):
            value = raw.get(field)
            if value not in (None, ""):
                keys.add(str(value).strip())
        aliases.append((ordre, keys))
    return aliases


def remap_pmt_graphic_keys(conn, feuille_id: int, payload: dict) -> int:
    """Rattache les points graphiques à core.pmt.id après la reprise."""
    if not _implantation_points_ready(conn):
        return 0
    aliases = _graphic_aliases(payload)
    stored = conn.execute(
        "SELECT id, ordre FROM core.pmt WHERE feuille_id = ? ORDER BY ordre, id",
        (int(feuille_id),),
    ).fetchall()
    by_ordre = {int(row["ordre"]): str(int(row["id"])) for row in stored}
    mapping: dict[str, str] = {}
    for ordre, keys in aliases:
        target = by_ordre.get(ordre)
        if not target:
            continue
        mapping[target] = target
        for key in keys:
            mapping[key] = target
    graphics = conn.execute(
        """
        SELECT id, objet_cle
        FROM implantation.point
        WHERE objet_kind = 'pmt_ligne' AND feuille_id = ?
        """,
        (int(feuille_id),),
    ).fetchall()
    pending: list[tuple[int, str]] = []
    for row in graphics:
        current = str(row["objet_cle"] or "").strip()
        target = mapping.get(current)
        if target and target != current:
            pending.append((int(row["id"]), target))
    for point_id, _target in pending:
        conn.execute(
            "UPDATE implantation.point SET objet_cle = ? WHERE id = ?",
            (f"arch01:{point_id}", point_id),
        )
    for point_id, target in pending:
        conn.execute(
            "UPDATE implantation.point SET objet_cle = ? WHERE id = ?",
            (target, point_id),
        )
    return len(pending)


def _strip_series_payload(conn, feuille_id: int, payload: dict) -> None:
    row = conn.execute(
        "SELECT serie_id FROM feuilles_terrain WHERE id = ?",
        (int(feuille_id),),
    ).fetchone()
    if row is None or row["serie_id"] is None:
        return
    serie = conn.execute(
        "SELECT payload_json FROM series_essais_terrain WHERE id = ?",
        (int(row["serie_id"]),),
    ).fetchone()
    source = _object(serie["payload_json"]) if serie is not None else payload
    stripped = strip_pmt_operational_json(source if source else payload)
    conn.execute(
        "UPDATE series_essais_terrain SET payload_json = ? WHERE id = ?",
        (json.dumps(stripped, ensure_ascii=False), int(row["serie_id"])),
    )


def recover_existing_pmt_sheets(conn) -> dict[str, int]:
    """Reprise ponctuelle des feuilles PMT encore portées par le JSON."""
    if not pmt_relational_ready(conn):
        raise RuntimeError("Les tables relationnelles PMT ne sont pas disponibles.")
    rows = conn.execute(
        """
        SELECT id, resultats_json
        FROM feuilles_terrain
        WHERE UPPER(COALESCE(code_feuille, '')) = 'PMT'
        ORDER BY id
        """
    ).fetchall()
    recovered = 0
    skipped = 0
    remapped = 0
    for row in rows:
        feuille_id = int(row["id"])
        existing = conn.execute("SELECT 1 FROM core.pmt_fiche WHERE feuille_id = ?", (feuille_id,)).fetchone()
        payload = _object(row["resultats_json"])
        serie = conn.execute(
            "SELECT payload_json FROM series_essais_terrain WHERE id = (SELECT serie_id FROM feuilles_terrain WHERE id = ?)",
            (feuille_id,),
        ).fetchone()
        series_payload = _object(serie["payload_json"]) if serie is not None else {}
        if series_payload:
            merged = dict(series_payload)
            merged.update(payload)
            series_meta = series_payload.get("meta") if isinstance(series_payload.get("meta"), dict) else {}
            payload_meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
            merged["meta"] = {**series_meta, **payload_meta}
            if not merged.get("points_rows") and series_payload.get("points_rows"):
                merged["points_rows"] = series_payload.get("points_rows")
            if not merged.get("preparation") and series_payload.get("preparation"):
                merged["preparation"] = series_payload.get("preparation")
            payload = merged
        if existing:
            payload = hydrate_pmt_payload(conn, feuille_id, payload)
        persist_pmt_payload(conn, feuille_id, payload)
        if existing:
            skipped += 1
        remapped += remap_pmt_graphic_keys(conn, feuille_id, payload)
        stripped = strip_pmt_operational_json(hydrate_pmt_payload(conn, feuille_id, payload))
        conn.execute(
            "UPDATE feuilles_terrain SET resultats_json = ? WHERE id = ?",
            (json.dumps(stripped, ensure_ascii=False), feuille_id),
        )
        _strip_series_payload(conn, feuille_id, payload)
        recovered += 1
    return {"recovered": recovered, "skipped": skipped, "seen": len(rows), "graphic_remapped": remapped}


def _persist_fiche_finale(conn, feuille_id: int, payload: dict) -> None:
    if not _finalisation_ready(conn):
        return
    document = payload if isinstance(payload, dict) else {}
    meta = dict(document.get("meta") or {}) if isinstance(document.get("meta"), dict) else {}
    preparation = dict(document.get("preparation") or {}) if isinstance(document.get("preparation"), dict) else {}
    surfaces = _surfaces(document)
    surface = surfaces[0] if surfaces else {}
    criteria = _criteria(meta, surface)
    typed = _criteria_columns(criteria)
    positions = surface.get("positions_prevues") if isinstance(surface.get("positions_prevues"), list) else meta.get("positions_prevues")
    position_g, position_a, position_d = _planned_positions(positions)
    constat = meta.get("constat_visuel") if isinstance(meta.get("constat_visuel"), dict) else {}
    if not constat and isinstance(surface.get("constat_visuel"), dict):
        constat = surface.get("constat_visuel")
    historiques = meta.get("statistiques_historiques") if isinstance(meta.get("statistiques_historiques"), dict) else {}
    conn.execute(
        """
        UPDATE core.pmt_fiche SET
            emplacement = ?, criteria_source = ?, criteria_definition = ?, criteria_conformity_min_pct = ?,
            individuel_actif = ?, individuel_pmt_min_mm = ?, individuel_source = ?, individuel_reference = ?,
            moyenne_actif = ?, moyenne_pmt_moyenne_min_mm = ?, moyenne_source = ?, moyenne_reference = ?,
            statistique_actif = ?, statistique_seuil_pmt_mm = ?, statistique_proportion_min_pct = ?,
            statistique_source = ?, statistique_reference = ?,
            position_prevue_g = ?, position_prevue_a = ?, position_prevue_d = ?,
            ftp_version_id = ?,
            hist_nombre_mesures = ?, hist_pourcentage_conformes = ?, hist_profondeur_moyenne_mm = ?, hist_interpretation = ?,
            constat_etat_apparent = ?, constat_description = ?, constat_anomalies = ?,
            nature_materiau = ?, volume_materiau_texte = ?, preparation_applied = ?,
            evaluation = ?, famille = ?, indice = ?, titre = ?, nature_donnees = ?,
            criteres = '{}'::jsonb, positions_prevues = '[]'::jsonb,
            ftp_lien = NULL, ftp_caracteristiques = NULL, statistiques_historiques = NULL,
            updated_at = now()
        WHERE feuille_id = ?
        """,
        (
            _text(meta.get("emplacement") or meta.get("section_controlee") or surface.get("identification")),
            _text(meta.get("criteria_source")),
            _text(meta.get("criteria_definition")),
            _text(meta.get("criteria_conformity_min_pct")),
            typed["individuel_actif"],
            typed["individuel_pmt_min_mm"],
            typed["individuel_source"],
            typed["individuel_reference"],
            typed["moyenne_actif"],
            typed["moyenne_pmt_moyenne_min_mm"],
            typed["moyenne_source"],
            typed["moyenne_reference"],
            typed["statistique_actif"],
            typed["statistique_seuil_pmt_mm"],
            typed["statistique_proportion_min_pct"],
            typed["statistique_source"],
            typed["statistique_reference"],
            position_g,
            position_a,
            position_d,
            _ftp_version_id(meta),
            _text(historiques.get("nombre_mesures") or historiques.get("nombre_essais")),
            _text(historiques.get("pourcentage_conformes") or historiques.get("pourcentage_valeurs_conformes")),
            _text(historiques.get("profondeur_moyenne_mm") or historiques.get("pmt_moyenne_mm")),
            _text(historiques.get("interpretation")),
            _text(constat.get("etat_apparent")),
            _text(constat.get("description") or meta.get("description_visuelle")),
            _text(constat.get("anomalies")),
            _text(meta.get("nature_materiau")),
            _text(meta.get("volume_materiau_texte")),
            bool(document.get("preparation_applied")),
            _text(preparation.get("evaluation")),
            _text(preparation.get("famille")),
            _text(preparation.get("indice")),
            _text(preparation.get("titre")),
            _text(preparation.get("nature_donnees")),
            int(feuille_id),
        ),
    )
    if not _table_ready(conn, "core", "pmt_surface"):
        return
    conn.execute("DELETE FROM core.pmt_surface WHERE feuille_id = ?", (int(feuille_id),))
    stored_surfaces = surfaces or [surface] if (surface or meta.get("section_controlee")) else []
    for index, item in enumerate(stored_surfaces, start=1):
        zone = item if isinstance(item, dict) else {}
        zone_criteria = zone.get("criteres") if isinstance(zone.get("criteres"), dict) else criteria
        zone_typed = _criteria_columns(zone_criteria)
        zone_g, zone_a, zone_d = _planned_positions(zone.get("positions_prevues"))
        representation_id = parse_measure(zone.get("representation_id"))
        revision_id = parse_measure(zone.get("revision_id"))
        conn.execute(
            """
            INSERT INTO core.pmt_surface (
                feuille_id, ordre, surface_key, identification, partie_ouvrage, couche, nature_revetement,
                type_enrobe, reference_formulation, date_mise_en_oeuvre, nb_points_prevus, profils_prevus,
                position_g, position_a, position_d, plan_uid, plan_reference, representation_id, revision_id,
                observations, individuel_actif, individuel_pmt_min_mm, individuel_source, individuel_reference,
                moyenne_actif, moyenne_pmt_moyenne_min_mm, moyenne_source, moyenne_reference,
                statistique_actif, statistique_seuil_pmt_mm, statistique_proportion_min_pct,
                statistique_source, statistique_reference
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                int(feuille_id),
                index,
                _text(zone.get("id")) or f"s{index}",
                _text(zone.get("identification") or meta.get("section_controlee")),
                _text(zone.get("partie_ouvrage") or meta.get("partie_ouvrage")),
                _text(zone.get("couche") or meta.get("couche")),
                _text(zone.get("nature_revetement") or meta.get("produit_controle")),
                _text(zone.get("type_enrobe")),
                _text(zone.get("reference_formulation") or meta.get("numero_formule")),
                _text(zone.get("date_mise_en_oeuvre") or meta.get("date_mise_en_oeuvre")),
                _text(zone.get("nb_points_prevus") or preparation.get("nb_points_prevus")),
                _text(zone.get("profils_prevus")),
                zone_g,
                zone_a,
                zone_d,
                _text(zone.get("plan_uid")),
                _text(zone.get("plan_reference")),
                int(representation_id) if representation_id is not None else None,
                int(revision_id) if revision_id is not None else None,
                _text(zone.get("observations") or preparation.get("instructions")),
                zone_typed["individuel_actif"],
                zone_typed["individuel_pmt_min_mm"],
                zone_typed["individuel_source"],
                zone_typed["individuel_reference"],
                zone_typed["moyenne_actif"],
                zone_typed["moyenne_pmt_moyenne_min_mm"],
                zone_typed["moyenne_source"],
                zone_typed["moyenne_reference"],
                zone_typed["statistique_actif"],
                zone_typed["statistique_seuil_pmt_mm"],
                zone_typed["statistique_proportion_min_pct"],
                zone_typed["statistique_source"],
                zone_typed["statistique_reference"],
            ),
        )


def _persist_common_sheet(conn, feuille_id: int, payload: dict) -> None:
    document = payload if isinstance(payload, dict) else {}
    meta = dict(document.get("meta") or {}) if isinstance(document.get("meta"), dict) else {}
    preparation = dict(document.get("preparation") or {}) if isinstance(document.get("preparation"), dict) else {}
    feuille = conn.execute("SELECT * FROM feuilles_terrain WHERE id = ?", (int(feuille_id),)).fetchone()
    if feuille is None:
        return
    updates: dict[str, object] = {}
    if "date_essai" in meta:
        updates["date_feuille"] = _text(meta.get("date_essai"))
    if "norme" in meta:
        updates["norme"] = _text(meta.get("norme"))
    from app.services.sujet_commun import persist_equipements, persist_operateurs

    operator_text = persist_operateurs(
        conn,
        "feuille",
        int(feuille_id),
        "realisation",
        meta,
        _text(meta.get("operateur") or feuille["operateur"]),
    )
    if operator_text or "operateur" in meta or "operateurs" in meta or "operateur_identites" in meta:
        updates["operateur"] = operator_text or _text(meta.get("operateur"))
    persist_operateurs(
        conn,
        "feuille",
        int(feuille_id),
        "prevu",
        {
            "operateur_identites": preparation.get("techniciens_prevus_identites"),
            "operateurs": preparation.get("techniciens_prevus"),
            "operateur": preparation.get("technicien_prevu"),
        },
        _text(preparation.get("technicien_prevu")),
    )
    if "equipement_utilise" in meta:
        persist_equipements(conn, "feuille", int(feuille_id), "utilise", meta.get("equipement_utilise"))
    if "equipement_prevu" in preparation:
        persist_equipements(conn, "feuille", int(feuille_id), "prevu", preparation.get("equipement_prevu"))
    redacteur = document.get("redacteur") if isinstance(document.get("redacteur"), dict) else {}
    if redacteur and _column_ready(conn, "feuilles_terrain", "redacteur_email"):
        updates["redacteur_email"] = _text(redacteur.get("email")).lower()
        updates["redacteur_display_name"] = _text(redacteur.get("display_name"))
        updates["redacteur_designated_by"] = _text(redacteur.get("designated_by")).lower()
        updates["redacteur_designated_at"] = _text(redacteur.get("designated_at"))
    if updates:
        clause = ", ".join(f"{key} = ?" for key in updates)
        conn.execute(
            f"UPDATE feuilles_terrain SET {clause} WHERE id = ?",
            list(updates.values()) + [int(feuille_id)],
        )
    serie_id = feuille["serie_id"]
    if serie_id is not None:
        series_updates = {}
        if "date_feuille" in updates:
            series_updates["date_essai"] = updates["date_feuille"]
        if "operateur" in updates:
            series_updates["operateur"] = updates["operateur"]
        if series_updates:
            clause = ", ".join(f"{key} = ?" for key in series_updates)
            conn.execute(
                f"UPDATE series_essais_terrain SET {clause} WHERE id = ?",
                list(series_updates.values()) + [int(serie_id)],
            )


def _hydrate_fiche_finale(conn, feuille_id: int, document: dict, fiche) -> None:
    if not _finalisation_ready(conn):
        return
    row = dict(fiche)
    meta = dict(document.get("meta") or {}) if isinstance(document.get("meta"), dict) else {}
    typed_criteria = _criteria_from_row(row)
    if any(
        typed_criteria[group].get(key)
        for group in typed_criteria
        for key in typed_criteria[group]
        if key != "actif"
    ) or any(typed_criteria[group]["actif"] for group in typed_criteria):
        meta["criteres"] = typed_criteria
    elif not meta.get("criteres"):
        meta["criteres"] = _object(row.get("criteres")) or empty_pmt_criteria()
    meta["emplacement"] = row.get("emplacement") or meta.get("emplacement") or row.get("section_controlee") or ""
    meta["criteria_source"] = row.get("criteria_source") or meta.get("criteria_source") or ""
    meta["criteria_definition"] = row.get("criteria_definition") or meta.get("criteria_definition") or ""
    meta["criteria_conformity_min_pct"] = row.get("criteria_conformity_min_pct") or meta.get("criteria_conformity_min_pct") or ""
    meta["nature_materiau"] = row.get("nature_materiau") or meta.get("nature_materiau") or ""
    meta["volume_materiau_texte"] = row.get("volume_materiau_texte") or meta.get("volume_materiau_texte") or ""
    constat = {
        "etat_apparent": row.get("constat_etat_apparent") or "",
        "description": row.get("constat_description") or "",
        "anomalies": row.get("constat_anomalies") or "",
    }
    if any(constat.values()):
        meta["constat_visuel"] = constat
    historiques = {
        "nombre_mesures": row.get("hist_nombre_mesures") or "",
        "pourcentage_conformes": row.get("hist_pourcentage_conformes") or "",
        "profondeur_moyenne_mm": row.get("hist_profondeur_moyenne_mm") or "",
        "interpretation": row.get("hist_interpretation") or "",
    }
    if any(historiques.values()):
        meta["statistiques_historiques"] = historiques
    _hydrate_ftp(conn, meta, row)
    document["meta"] = meta
    if row.get("preparation_applied"):
        document["preparation_applied"] = True
    preparation = dict(document.get("preparation") or {}) if isinstance(document.get("preparation"), dict) else {}
    prepared = bool(
        preparation
        or row.get("preparation_applied")
        or row.get("date_prevue")
        or row.get("nb_points_prevus")
        or row.get("section_controlee")
    )
    if not prepared:
        return
    preparation.setdefault("code", PMT_CODE)
    if row.get("evaluation"):
        preparation["evaluation"] = row.get("evaluation")
    if row.get("famille"):
        preparation["famille"] = row.get("famille")
    if row.get("indice"):
        preparation["indice"] = row.get("indice")
    if row.get("titre"):
        preparation["titre"] = row.get("titre")
    if row.get("nature_donnees"):
        preparation["nature_donnees"] = row.get("nature_donnees")
    planned = _positions_list(row.get("position_prevue_g"), row.get("position_prevue_a"), row.get("position_prevue_d"))
    surfaces = []
    if _table_ready(conn, "core", "pmt_surface"):
        stored = conn.execute(
            "SELECT * FROM core.pmt_surface WHERE feuille_id = ? ORDER BY ordre, id",
            (int(feuille_id),),
        ).fetchall()
        for item in stored:
            zone = dict(item)
            surface = {
                "id": zone.get("surface_key") or f"s{zone.get('ordre')}",
                "identification": zone.get("identification") or "",
                "partie_ouvrage": zone.get("partie_ouvrage") or "",
                "couche": zone.get("couche") or "",
                "nature_revetement": zone.get("nature_revetement") or "",
                "type_enrobe": zone.get("type_enrobe") or "",
                "reference_formulation": zone.get("reference_formulation") or "",
                "date_mise_en_oeuvre": zone.get("date_mise_en_oeuvre") or "",
                "nb_points_prevus": zone.get("nb_points_prevus") or "",
                "profils_prevus": zone.get("profils_prevus") or "",
                "positions_prevues": _positions_list(zone.get("position_g"), zone.get("position_a"), zone.get("position_d")),
                "plan_uid": zone.get("plan_uid") or "",
                "plan_reference": zone.get("plan_reference") or "",
                "observations": zone.get("observations") or "",
                "criteres": _criteria_from_row(zone),
            }
            if zone.get("representation_id") is not None:
                surface["representation_id"] = int(zone["representation_id"])
            if zone.get("revision_id") is not None:
                surface["revision_id"] = int(zone["revision_id"])
            surfaces.append(surface)
    if not surfaces:
        existing = preparation.get("surfaces") if isinstance(preparation.get("surfaces"), list) else []
        first = dict(existing[0]) if existing and isinstance(existing[0], dict) else {"id": "s1"}
        first["positions_prevues"] = planned or first.get("positions_prevues") or []
        first["criteres"] = meta.get("criteres") or first.get("criteres") or empty_pmt_criteria()
        surfaces = [first, *[item for item in existing[1:] if isinstance(item, dict)]]
    elif planned and not surfaces[0].get("positions_prevues"):
        surfaces[0]["positions_prevues"] = planned
    preparation["surfaces"] = surfaces
    document["preparation"] = preparation


def _hydrate_ftp(conn, meta: dict, fiche: dict) -> None:
    produit_id = fiche.get("ftp_produit_id")
    version_id = fiche.get("ftp_version_id")
    lien = {
        "produit_id": int(produit_id) if produit_id not in (None, "") else None,
        "version_id": int(version_id) if version_id not in (None, "") else None,
        "identifiant": fiche.get("ftp_identifiant") or "",
        "version": fiche.get("ftp_version") or "",
        "designation": fiche.get("ftp_designation") or "",
    }
    caracteristiques: list = []
    if lien["produit_id"]:
        try:
            from app.services.ftp_exploitation import product_exploitation

            published = product_exploitation(conn, int(lien["produit_id"]))
            lien["produit_id"] = published.get("produit_id") or lien["produit_id"]
            lien["version_id"] = published.get("version_id") or lien["version_id"]
            lien["version"] = published.get("version_numero") if published.get("version_numero") is not None else lien["version"]
            lien["version_statut"] = published.get("version_statut") or ""
            lien["identifiant"] = lien["identifiant"] or _text(published.get("nom"))
            caracteristiques = [
                {
                    "parametre_code": item.get("parametre_code") or "",
                    "libelle": item.get("libelle") or "",
                    "valeur": item.get("valeur"),
                    "unite": item.get("unite") or "",
                    "methode": item.get("methode") or "",
                    "norme": item.get("norme") or "",
                }
                for item in published.get("resultats") or []
                if isinstance(item, dict)
            ]
        except Exception:
            leftover = meta.get("ftp_caracteristiques")
            if isinstance(leftover, list):
                caracteristiques = leftover
    if lien["produit_id"] or lien["identifiant"] or lien["version"]:
        meta["ftp_lien"] = {key: value for key, value in lien.items() if value not in (None, "")}
        meta["ftp_lien"]["produit_id"] = lien["produit_id"]
    if caracteristiques:
        meta["ftp_caracteristiques"] = caracteristiques
    elif "ftp_caracteristiques" in meta and not lien["produit_id"]:
        meta.pop("ftp_caracteristiques", None)


def _hydrate_common_sheet(conn, feuille_id: int, document: dict) -> None:
    feuille = conn.execute("SELECT * FROM feuilles_terrain WHERE id = ?", (int(feuille_id),)).fetchone()
    if feuille is None:
        return
    row = dict(feuille)
    meta = dict(document.get("meta") or {}) if isinstance(document.get("meta"), dict) else {}
    column_date = _text(row.get("date_feuille"))
    leftover_date = _text(meta.get("date_essai"))
    meta["date_essai"] = column_date or leftover_date
    if _text(row.get("norme")):
        meta["norme"] = _text(row.get("norme"))
    elif not _text(meta.get("norme")):
        meta["norme"] = ""
    if row.get("demande_id") is not None:
        meta["demande_id"] = int(row["demande_id"])
    if row.get("intervention_id") is not None:
        meta["intervention_id"] = int(row["intervention_id"])
    if row.get("campagne_id") is not None:
        meta["campaign_id"] = int(row["campagne_id"])
    meta["chrono"] = _text(row.get("reference")) or meta.get("chrono") or ""
    context = conn.execute(
        """
        SELECT d.labo_code AS demande_labo, i.labo_code AS intervention_labo,
               a.chantier AS chantier, a.reference AS affaire_reference
        FROM feuilles_terrain f
        LEFT JOIN demandes d ON d.id = f.demande_id
        LEFT JOIN interventions i ON i.id = f.intervention_id
        LEFT JOIN affaires_rst a ON a.id = COALESCE(d.affaire_rst_id, (
            SELECT di.affaire_rst_id FROM interventions ii
            LEFT JOIN demandes di ON di.id = ii.demande_id
            WHERE ii.id = f.intervention_id
        ))
        WHERE f.id = ?
        """,
        (int(feuille_id),),
    ).fetchone()
    if context is not None:
        labo = _text(context["intervention_labo"] or context["demande_labo"])
        if labo:
            meta["laboratoire"] = labo
        chantier = _text(context["chantier"])
        if chantier:
            meta["reference_chantier"] = chantier
    from app.services.sujet_commun import load_equipement, load_operateurs

    identities = load_operateurs(conn, "feuille", int(feuille_id), "realisation")
    if identities:
        meta["operateur_identites"] = identities
        meta["operateurs"] = [item["display_name"] for item in identities if item.get("display_name")]
        meta["operateur"] = ", ".join(meta["operateurs"])
    elif _text(row.get("operateur")):
        meta["operateur"] = _text(row.get("operateur"))
    equipment = load_equipement(conn, "feuille", int(feuille_id), "utilise")
    if equipment:
        meta["equipement_utilise"] = equipment
    preparation = dict(document.get("preparation") or {}) if isinstance(document.get("preparation"), dict) else {}
    planned = load_operateurs(conn, "feuille", int(feuille_id), "prevu")
    if planned:
        preparation["techniciens_prevus_identites"] = planned
        preparation["technicien_prevu"] = ", ".join(item["display_name"] for item in planned if item.get("display_name"))
    planned_equipment = load_equipement(conn, "feuille", int(feuille_id), "prevu")
    if planned_equipment:
        preparation["equipement_prevu"] = planned_equipment
    if preparation:
        document["preparation"] = preparation
    if _column_ready(conn, "feuilles_terrain", "redacteur_email") and _text(row.get("redacteur_email") or row.get("redacteur_display_name")):
        document["redacteur"] = {
            "email": _text(row.get("redacteur_email")).lower(),
            "display_name": _text(row.get("redacteur_display_name")),
            "designated_by": _text(row.get("redacteur_designated_by")),
            "designated_at": _text(row.get("redacteur_designated_at")),
        }
    _hydrate_lifecycle(conn, int(feuille_id), document, row)
    document["meta"] = meta
    document["intervention_id"] = meta.get("intervention_id")
    if row.get("reference"):
        document.setdefault("code_feuille", PMT_CODE)


def _hydrate_lifecycle(conn, feuille_id: int, document: dict, feuille: dict) -> None:
    status = _text(feuille.get("lifecycle_status"))
    if status:
        document["rapport_status"] = status
        document["validation_status"] = status
        document["report_status"] = status
    if not _table_ready(conn, "core", "essai_events"):
        return
    events = conn.execute(
        """
        SELECT event_type, to_status, reason, reason_codes_json, actor_label, created_at, details
        FROM essai_events
        WHERE subject_kind = 'feuille' AND subject_id = ?
        ORDER BY id ASC
        """,
        (int(feuille_id),),
    ).fetchall()
    history = []
    latest_correction = None
    latest_reply = None
    latest_comment = ""
    for event in events:
        item = dict(event)
        event_type = _text(item.get("event_type"))
        if event_type in {
            "submit",
            "validate",
            "issue",
            "refuse",
            "unlock",
            "correction_requested",
            "corrections_done",
            "status",
        }:
            codes = item.get("reason_codes_json")
            if isinstance(codes, str):
                try:
                    codes = json.loads(codes)
                except json.JSONDecodeError:
                    codes = []
            history.insert(0, {
                "user": _text(item.get("actor_label")),
                "action": event_type,
                "status": _text(item.get("to_status")),
                "comment": _text(item.get("reason")),
                "time": _text(item.get("created_at")),
                **({"correction_reasons": codes} if isinstance(codes, list) and codes else {}),
            })
            if _text(item.get("reason")):
                latest_comment = _text(item.get("reason"))
        if event_type in {"unlock", "correction_requested"}:
            latest_correction = item
        if event_type == "corrections_done":
            latest_reply = item
    if history:
        document["validation_history"] = history[:30]
    if latest_comment:
        document["validation_comment"] = latest_comment
    if latest_correction is not None:
        codes = latest_correction.get("reason_codes_json")
        if isinstance(codes, str):
            try:
                codes = json.loads(codes)
            except json.JSONDecodeError:
                codes = []
        document["correction_reasons"] = codes if isinstance(codes, list) else []
        document["correction_requested_by"] = _text(latest_correction.get("actor_label"))
        document["correction_requested_at"] = _text(latest_correction.get("created_at"))
        document["last_correction_at"] = document["correction_requested_at"]
    if latest_reply is not None:
        document["technician_reply"] = _text(latest_reply.get("reason"))
        document["technician_replied_at"] = _text(latest_reply.get("created_at"))
        document["technician_replied_by"] = _text(latest_reply.get("actor_label"))
