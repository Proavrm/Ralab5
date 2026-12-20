"""Lecture et enregistrement opérationnels de la PMT.

Les tables core.pmt_fiche et core.pmt sont la source des mesures et de la
fiche. Le JSON reste un échange API et un snapshot documentaire figé.
Une absence de mesure reste NULL. Le moteur de calcul n'est pas recopié ici :
les résultats déjà produits par le moteur existant sont enregistrés tels quels.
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
    """Retire les mesures et la fiche PMT du JSON opérationnel."""
    source = dict(payload) if isinstance(payload, dict) else {}
    source.pop("points_rows", None)
    source.pop("points", None)
    meta = dict(source.get("meta") or {}) if isinstance(source.get("meta"), dict) else {}
    for key in FICHE_META_KEYS:
        meta.pop(key, None)
    if meta:
        source["meta"] = meta
    elif "meta" in source:
        source["meta"] = meta
    preparation = dict(source.get("preparation") or {}) if isinstance(source.get("preparation"), dict) else None
    if preparation is not None:
        for key in (
            "date_prevue",
            "date_fin_prevue",
            "heure_debut",
            "heure_fin",
            "nb_points_prevus",
            "instructions",
        ):
            preparation.pop(key, None)
        surfaces = preparation.get("surfaces")
        if isinstance(surfaces, list) and surfaces and isinstance(surfaces[0], dict):
            surface = dict(surfaces[0])
            for key in (
                "identification",
                "partie_ouvrage",
                "couche",
                "nature_revetement",
                "type_enrobe",
                "reference_formulation",
                "date_mise_en_oeuvre",
                "nb_points_prevus",
                "profils_prevus",
                "positions_prevues",
                "plan_uid",
                "plan_reference",
                "representation_id",
                "revision_id",
                "criteres",
                "observations",
            ):
                surface.pop(key, None)
            preparation["surfaces"] = [surface, *surfaces[1:]]
        source["preparation"] = preparation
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
        if existing:
            skipped += 1
            continue
        payload = _object(row["resultats_json"])
        persist_pmt_payload(conn, feuille_id, payload)
        remapped += remap_pmt_graphic_keys(conn, feuille_id, payload)
        stripped = strip_pmt_operational_json(hydrate_pmt_payload(conn, feuille_id, payload))
        conn.execute(
            "UPDATE feuilles_terrain SET resultats_json = ? WHERE id = ?",
            (json.dumps(stripped, ensure_ascii=False), feuille_id),
        )
        _strip_series_payload(conn, feuille_id, payload)
        recovered += 1
    return {"recovered": recovered, "skipped": skipped, "seen": len(rows), "graphic_remapped": remapped}
