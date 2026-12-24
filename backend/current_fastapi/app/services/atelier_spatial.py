"""Socle spatial B2 et repères terrain V18.7.

Les écritures comparent write_version. Un conflit refuse l'écriture
et conserve les données. Aucun essai, intervention ou feuille métier.
"""
from __future__ import annotations

import json
import math
import uuid

from app.services.atelier_plans import AtelierError, _one, _run, lire
from app.services.atelier_symbol_catalog import (
    BIBLIOTHEQUE_VERSION,
    SYMBOL_IDS,
    style_repere,
)

VIDE = {
    "bibliotheque_version": BIBLIOTHEQUE_VERSION,
    "calibration": {"etat": "non_calibree", "facteur_valide": None},
    "cotes": [],
    "mesures": [],
    "reperes": [],
    "points_libres": [],
    "associations": [],
}


def _finie(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AtelierError(422, "Valeur géométrique refusée.") from exc
    if not math.isfinite(number):
        raise AtelierError(422, "Valeur géométrique refusée.")
    return number


def _json(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def _style(value) -> dict:
    data = _json(value) if value is not None else {}
    return data if isinstance(data, dict) else {}


def controler_write_version(connection, espace_id: int, attendue) -> int:
    if attendue is None:
        raise AtelierError(422, "Version d'écriture attendue absente.", "write_version")
    try:
        version = int(attendue)
    except (TypeError, ValueError) as exc:
        raise AtelierError(422, "Version d'écriture attendue invalide.", "write_version") from exc
    updated = connection.execute(
        """
        UPDATE atelier.espace
        SET write_version = write_version + 1
        WHERE id = ? AND write_version = ?
        RETURNING write_version
        """,
        (int(espace_id), version),
    ).fetchone()
    if updated is None:
        raise AtelierError(
            409,
            "Conflit d'écriture : les données ont changé. Recharger sans fusion automatique.",
            "conflit_write_version",
        )
    return int(updated["write_version"])


def _espace_du_plan(connection, plan_id: int):
    return _one(
        connection,
        """
        SELECT plan.id, plan.espace_id, plan.kind, espace.kind AS espace_kind,
               espace.write_version, referentiel.etat AS referentiel_etat
        FROM atelier.plan AS plan
        JOIN atelier.espace AS espace ON espace.id = plan.espace_id
        JOIN atelier.referentiel_spatial AS referentiel ON referentiel.espace_id = espace.id
        WHERE plan.id = ?
        """,
        (int(plan_id),),
    )


def _exiger_plan_spatial_modifiable(connection, plan_id: int) -> None:
    from app.services.atelier_plans import exiger_plan_modifiable

    exiger_plan_modifiable(connection, int(plan_id))


def _repere_row(row) -> dict:
    return {
        "id": int(row["id"]),
        "espace_id": int(row["espace_id"]),
        "identite": str(row["identite"]),
        "nom": row["nom"],
        "x": float(row["x"]),
        "y": float(row["y"]),
        "symbole_id": row["symbole_id"],
        "bibliotheque_version": row["bibliotheque_version"],
        "style": _style(row["style"]),
    }


def schema_b2_present(connection) -> bool:
    row = connection.execute("SELECT to_regclass('atelier.repere_terrain') AS nom").fetchone()
    if row is None:
        return False
    valeur = row["nom"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]
    return valeur is not None


def lire_objets(connection, espace_id: int) -> dict:
    if not schema_b2_present(connection):
        return dict(VIDE)
    calibration = connection.execute(
        "SELECT etat, facteur_valide FROM atelier.calibration_metrique WHERE espace_id = ?",
        (int(espace_id),),
    ).fetchone()
    cotes = [
        {
            "id": int(row["id"]),
            "plan_id": int(row["plan_id"]),
            "role": row["role"],
            "active": bool(row["active"]),
            "x1": float(row["x1"]),
            "y1": float(row["y1"]),
            "x2": float(row["x2"]),
            "y2": float(row["y2"]),
            "distance_saisie_m": float(row["distance_saisie_m"]),
        }
        for row in connection.execute(
            "SELECT * FROM atelier.cote_calibration WHERE espace_id = ? ORDER BY id",
            (int(espace_id),),
        ).fetchall()
    ]
    mesures = [
        {
            "id": int(row["id"]),
            "plan_id": int(row["plan_id"]),
            "type": row["type"],
            "points": _json(row["points"]),
            "conservee": bool(row["conservee"]),
            "masquee": bool(row["masquee"]),
            "libelle": row["libelle"],
            "style": _style(row["style"]),
        }
        for row in connection.execute(
            "SELECT * FROM atelier.mesure WHERE espace_id = ? ORDER BY id",
            (int(espace_id),),
        ).fetchall()
    ]
    reperes = [
        _repere_row(row)
        for row in connection.execute(
            "SELECT * FROM atelier.repere_terrain WHERE espace_id = ? ORDER BY id",
            (int(espace_id),),
        ).fetchall()
    ]
    points = [
        {
            "id": int(row["id"]),
            "plan_id": int(row["plan_id"]),
            "identite": str(row["identite"]),
            "nom": row["nom"],
            "symbole_id": row["symbole_id"],
            "bibliotheque_version": row["bibliotheque_version"],
            "x": float(row["x"]),
            "y": float(row["y"]),
            "methode_pose": row["methode_pose"],
            "construction": _json(row["construction"]) or {},
        }
        for row in connection.execute(
            "SELECT * FROM atelier.point_libre WHERE espace_id = ? ORDER BY id",
            (int(espace_id),),
        ).fetchall()
    ]
    associations = [
        {
            "point_libre_id": int(row["point_libre_id"]),
            "repere_id": int(row["repere_id"]),
            "ordre": int(row["ordre"]),
            "distance_prescrite_m": None
            if row["distance_prescrite_m"] is None
            else float(row["distance_prescrite_m"]),
        }
        for row in connection.execute(
            """
            SELECT association.*
            FROM atelier.point_libre_repere AS association
            JOIN atelier.point_libre AS point ON point.id = association.point_libre_id
            WHERE point.espace_id = ?
            ORDER BY association.point_libre_id, association.ordre
            """,
            (int(espace_id),),
        ).fetchall()
    ]
    return {
        "bibliotheque_version": BIBLIOTHEQUE_VERSION,
        "calibration": {
            "etat": calibration["etat"] if calibration else "non_calibree",
            "facteur_valide": None
            if calibration is None or calibration["facteur_valide"] is None
            else float(calibration["facteur_valide"]),
        },
        "cotes": cotes,
        "mesures": mesures,
        "reperes": reperes,
        "points_libres": points,
        "associations": associations,
    }


def attacher_lecture(document: dict) -> dict:
    espace_id = int(document["espace"]["id"])

    def work(connection):
        return lire_objets(connection, espace_id)

    document["spatial"] = _run(work)
    return document


def snapshot_spatial_present(connection, revision_id: int) -> bool:
    if not schema_b2_present(connection):
        return False
    row = connection.execute(
        "SELECT 1 FROM atelier.revision_snapshot_spatial WHERE plan_revision_id = ?",
        (int(revision_id),),
    ).fetchone()
    return row is not None


def collections_historiques(connection, revision_id: int) -> dict:
    if not schema_b2_present(connection):
        return dict(VIDE)
    row = connection.execute(
        "SELECT payload FROM atelier.revision_snapshot_spatial WHERE plan_revision_id = ?",
        (int(revision_id),),
    ).fetchone()
    if row is None:
        return dict(VIDE)
    payload = _json(row["payload"]) or {}
    return {
        "bibliotheque_version": payload.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
        "calibration": {
            "etat": payload.get("calibration_etat") or "non_calibree",
            "facteur_valide": payload.get("facteur_valide"),
        },
        "cotes": payload.get("cotes") or [],
        "mesures": payload.get("mesures") or [],
        "reperes": payload.get("reperes") or [],
        "points_libres": payload.get("points_libres") or [],
        "associations": payload.get("associations") or [],
        "historique": True,
    }


def ecrire_snapshot(connection, plan_id: int, revision_id: int) -> None:
    if not schema_b2_present(connection):
        return
    plan = _espace_du_plan(connection, plan_id)
    objets = lire_objets(connection, int(plan["espace_id"]))
    mesures = [item for item in objets["mesures"] if int(item["plan_id"]) == int(plan_id)]
    points = [item for item in objets["points_libres"] if int(item["plan_id"]) == int(plan_id)]
    point_ids = {item["id"] for item in points}
    associations = [item for item in objets["associations"] if item["point_libre_id"] in point_ids]
    payload = {
        "espace_id": int(plan["espace_id"]),
        "plan_id": int(plan_id),
        "bibliotheque_version": BIBLIOTHEQUE_VERSION,
        "referentiel": {"etat": plan["referentiel_etat"]},
        "facteur_valide": objets["calibration"]["facteur_valide"],
        "calibration_etat": objets["calibration"]["etat"],
        "cotes": objets["cotes"],
        "mesures": mesures,
        "reperes": objets["reperes"],
        "points_libres": points,
        "associations": associations,
    }
    connection.execute(
        """
        INSERT INTO atelier.revision_snapshot_spatial (
            plan_revision_id, schema_version, bibliotheque_version,
            facteur_valide, calibration_etat, payload
        ) VALUES (?, 1, ?, ?, ?, ?::jsonb)
        """,
        (
            int(revision_id),
            BIBLIOTHEQUE_VERSION,
            objets["calibration"]["facteur_valide"],
            objets["calibration"]["etat"],
            json.dumps(payload, ensure_ascii=False),
        ),
    )


def valider_geometrie_mesure(type_mesure: str, points) -> list[dict]:
    if type_mesure not in {"distance", "polyline", "angle", "area", "coord"}:
        raise AtelierError(422, "Type de mesure inconnu.")
    if not isinstance(points, list):
        raise AtelierError(422, "Géométrie de mesure invalide.")
    cleaned = []
    for point in points:
        if not isinstance(point, dict):
            raise AtelierError(422, "Géométrie de mesure invalide.")
        cleaned.append({"x": _finie(point.get("x")), "y": _finie(point.get("y"))})
    n = len(cleaned)
    if type_mesure == "distance" and n != 2:
        raise AtelierError(422, "Une distance exige deux points.")
    if type_mesure == "polyline" and n < 2:
        raise AtelierError(422, "Une polyligne exige au moins deux points.")
    if type_mesure == "angle" and n != 3:
        raise AtelierError(422, "Un angle exige trois points.")
    if type_mesure == "area" and n < 3:
        raise AtelierError(422, "Une surface exige au moins trois points.")
    if type_mesure == "coord" and n != 1:
        raise AtelierError(422, "Une coordonnée exige un point.")

    def dist(a, b):
        return math.hypot(a["x"] - b["x"], a["y"] - b["y"])

    if type_mesure in {"distance", "angle"}:
        for index in range(n - 1):
            if dist(cleaned[index], cleaned[index + 1]) == 0:
                raise AtelierError(422, "Géométrie de mesure dégénérée.")
    if type_mesure == "polyline":
        longueur = sum(dist(cleaned[i], cleaned[i + 1]) for i in range(n - 1))
        if longueur == 0:
            raise AtelierError(422, "Géométrie de mesure dégénérée.")
    if type_mesure == "area":
        aire = 0.0
        for index in range(n):
            a = cleaned[index]
            b = cleaned[(index + 1) % n]
            aire += a["x"] * b["y"] - b["x"] * a["y"]
        if aire == 0:
            raise AtelierError(422, "Géométrie de mesure dégénérée.")
    return cleaned


def creer_mesure_socle(plan_id: int, type_mesure: str, points, actor: str, write_version) -> dict:
    """Socle B2.0 uniquement. Pas d'interface Mesures."""

    def work(connection):
        plan = _espace_du_plan(connection, plan_id)
        _exiger_plan_spatial_modifiable(connection, plan_id)
        cleaned = valider_geometrie_mesure(type_mesure, points)
        controler_write_version(connection, int(plan["espace_id"]), write_version)
        connection.execute(
            """
            INSERT INTO atelier.mesure (espace_id, plan_id, type, points, created_by)
            VALUES (?, ?, ?, ?::jsonb, ?)
            """,
            (int(plan["espace_id"]), int(plan_id), type_mesure, json.dumps(cleaned), actor),
        )
        return int(plan["espace_id"])

    return attacher_lecture(lire(_run(work)))


def creer_point_libre_socle(plan_id: int, nom: str, x, y, actor: str, write_version) -> dict:
    """Socle B2.0. Interdit hors espace libre. Pas d'atelier Implantations."""

    def work(connection):
        plan = _espace_du_plan(connection, plan_id)
        _exiger_plan_spatial_modifiable(connection, plan_id)
        if plan["espace_kind"] != "libre":
            raise AtelierError(422, "Point libre interdit hors implantation libre.")
        label = str(nom or "").strip()
        if not label:
            raise AtelierError(422, "Renseigner une identification.")
        controler_write_version(connection, int(plan["espace_id"]), write_version)
        connection.execute(
            """
            INSERT INTO atelier.point_libre (
                espace_id, plan_id, identite, nom, symbole_id, bibliotheque_version,
                x, y, methode_pose, created_by
            ) VALUES (?, ?, ?, ?, 'circle', ?, ?, ?, 'direct', ?)
            """,
            (
                int(plan["espace_id"]),
                int(plan_id),
                str(uuid.uuid4()),
                label,
                BIBLIOTHEQUE_VERSION,
                _finie(x),
                _finie(y),
                actor,
            ),
        )
        return int(plan["espace_id"])

    return attacher_lecture(lire(_run(work)))


def _exiger_referentiel(plan) -> None:
    if plan["referentiel_etat"] != "fixe":
        raise AtelierError(422, "Fixer la position du Plan général, ou le publier.")


def creer_repere(plan_id: int, nom: str, x, y, style: dict | None, actor: str, write_version) -> dict:
    def work(connection):
        plan = _espace_du_plan(connection, plan_id)
        _exiger_plan_spatial_modifiable(connection, plan_id)
        _exiger_referentiel(plan)
        label = str(nom or "").strip()
        if not label:
            raise AtelierError(422, "Renseigner une identification.")
        merged = style_repere(style)
        if merged["symbol"] not in SYMBOL_IDS:
            raise AtelierError(422, "Symbole inconnu.")
        controler_write_version(connection, int(plan["espace_id"]), write_version)
        created = connection.execute(
            """
            INSERT INTO atelier.repere_terrain (
                espace_id, identite, nom, x, y, symbole_id, bibliotheque_version, style, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
            RETURNING id
            """,
            (
                int(plan["espace_id"]),
                str(uuid.uuid4()),
                label,
                _finie(x),
                _finie(y),
                merged["symbol"],
                BIBLIOTHEQUE_VERSION,
                json.dumps(merged, ensure_ascii=False),
                actor,
            ),
        ).fetchone()
        return int(plan["espace_id"]), int(created["id"])

    espace_id, _repere_id = _run(work)
    return attacher_lecture(lire(espace_id))


def modifier_repere(repere_id: int, payload: dict, actor: str, write_version) -> dict:
    def work(connection):
        row = _one(connection, "SELECT * FROM atelier.repere_terrain WHERE id = ?", (int(repere_id),))
        plan_id = payload.get("plan_id")
        if plan_id is None:
            raise AtelierError(422, "Identité du plan de l'opération absente.")
        plan = _espace_du_plan(connection, int(plan_id))
        _exiger_plan_spatial_modifiable(connection, int(plan_id))
        if int(plan["espace_id"]) != int(row["espace_id"]):
            raise AtelierError(422, "Repère hors de l'espace du plan.")
        _exiger_referentiel(plan)
        nom = row["nom"] if payload.get("nom") is None else str(payload.get("nom") or "").strip()
        if not nom:
            raise AtelierError(422, "Renseigner une identification.")
        x = float(row["x"]) if payload.get("x") is None else _finie(payload.get("x"))
        y = float(row["y"]) if payload.get("y") is None else _finie(payload.get("y"))
        style = _style(row["style"])
        if payload.get("style") is not None:
            style = style_repere({**style, **dict(payload.get("style") or {})})
            if style["symbol"] not in SYMBOL_IDS:
                raise AtelierError(422, "Symbole inconnu.")
        controler_write_version(connection, int(row["espace_id"]), write_version)
        connection.execute(
            """
            UPDATE atelier.repere_terrain
            SET nom = ?, x = ?, y = ?, symbole_id = ?, style = ?::jsonb, updated_at = now()
            WHERE id = ?
            """,
            (nom, x, y, style.get("symbol") or row["symbole_id"], json.dumps(style, ensure_ascii=False), int(repere_id)),
        )
        return int(row["espace_id"])

    return attacher_lecture(lire(_run(work)))


def supprimer_repere(repere_id: int, write_version, plan_id=None) -> dict:
    def work(connection):
        row = _one(connection, "SELECT * FROM atelier.repere_terrain WHERE id = ?", (int(repere_id),))
        if plan_id is None:
            raise AtelierError(422, "Identité du plan de l'opération absente.")
        plan = _espace_du_plan(connection, int(plan_id))
        _exiger_plan_spatial_modifiable(connection, int(plan_id))
        if int(plan["espace_id"]) != int(row["espace_id"]):
            raise AtelierError(422, "Repère hors de l'espace du plan.")
        used = connection.execute(
            "SELECT 1 FROM atelier.point_libre_repere WHERE repere_id = ? LIMIT 1",
            (int(repere_id),),
        ).fetchone()
        if used is not None:
            raise AtelierError(422, "Repère utilisé par une implantation.")
        controler_write_version(connection, int(row["espace_id"]), write_version)
        connection.execute("DELETE FROM atelier.repere_terrain WHERE id = ?", (int(repere_id),))
        return int(row["espace_id"])

    return attacher_lecture(lire(_run(work)))


def _etat_repere(row) -> dict:
    return _etat_attendu(
        {
            "id": row["id"],
            "identite": row["identite"],
            "nom": row["nom"],
            "x": row["x"],
            "y": row["y"],
            "symbole_id": row["symbole_id"],
            "style": _style(row["style"]),
        }
    )


def _etat_attendu(data: dict) -> dict:
    return {
        "id": int(data["id"]),
        "identite": str(data["identite"]),
        "nom": data["nom"],
        "x": float(data["x"]),
        "y": float(data["y"]),
        "symbole_id": data["symbole_id"],
        "style": style_repere(data.get("style") or {}),
    }


def annuler_operation_repere(espace_id: int, operation: dict, write_version) -> dict:
    """Inverse une opération de repère sans restaurer tout l'espace."""

    def work(connection):
        espace = _one(connection, "SELECT id FROM atelier.espace WHERE id = ?", (int(espace_id),))
        kind = str(operation.get("type") or "")
        plan_id = operation.get("plan_id")
        if plan_id is None:
            raise AtelierError(422, "Identité du plan de l'opération absente.")
        plan = _espace_du_plan(connection, int(plan_id))
        _exiger_plan_spatial_modifiable(connection, int(plan_id))
        if int(plan["espace_id"]) != int(espace["id"]):
            raise AtelierError(422, "Opération hors de l'espace.")
        if kind == "create":
            actuel = operation.get("apres") or {}
            row = connection.execute(
                "SELECT * FROM atelier.repere_terrain WHERE identite = ?",
                (str(actuel.get("identite") or ""),),
            ).fetchone()
            if row is None or int(row["espace_id"]) != int(espace_id):
                raise AtelierError(409, "Annulation refusée : le repère a changé.", "conflit_undo")
            if _etat_repere(row) != _etat_attendu(actuel):
                raise AtelierError(409, "Annulation refusée : le repère a changé.", "conflit_undo")
            used = connection.execute(
                "SELECT 1 FROM atelier.point_libre_repere WHERE repere_id = ? LIMIT 1",
                (int(row["id"]),),
            ).fetchone()
            if used is not None:
                raise AtelierError(422, "Repère utilisé par une implantation.")
            controler_write_version(connection, int(espace_id), write_version)
            connection.execute("DELETE FROM atelier.repere_terrain WHERE id = ?", (int(row["id"]),))
        elif kind in {"update", "delete"}:
            avant = operation.get("avant") or {}
            actuel = operation.get("apres")
            row = connection.execute(
                "SELECT * FROM atelier.repere_terrain WHERE identite = ?",
                (str(avant.get("identite") or ""),),
            ).fetchone()
            if kind == "update":
                if row is None:
                    raise AtelierError(409, "Annulation refusée : le repère a changé.", "conflit_undo")
                if _etat_repere(row) != _etat_attendu(actuel):
                    raise AtelierError(409, "Annulation refusée : le repère a changé.", "conflit_undo")
                controler_write_version(connection, int(espace_id), write_version)
                style = avant.get("style") or {}
                connection.execute(
                    """
                    UPDATE atelier.repere_terrain
                    SET nom = ?, x = ?, y = ?, symbole_id = ?, style = ?::jsonb, updated_at = now()
                    WHERE id = ?
                    """,
                    (
                        avant["nom"],
                        _finie(avant["x"]),
                        _finie(avant["y"]),
                        avant["symbole_id"],
                        json.dumps(style, ensure_ascii=False),
                        int(row["id"]),
                    ),
                )
            else:
                if row is not None:
                    raise AtelierError(409, "Annulation refusée : le repère a changé.", "conflit_undo")
                controler_write_version(connection, int(espace_id), write_version)
                style = avant.get("style") or style_repere()
                connection.execute(
                    """
                    INSERT INTO atelier.repere_terrain (
                        id, espace_id, identite, nom, x, y, symbole_id, bibliotheque_version, style, created_by
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
                    """,
                    (
                        int(avant["id"]),
                        int(espace_id),
                        str(avant["identite"]),
                        avant["nom"],
                        _finie(avant["x"]),
                        _finie(avant["y"]),
                        avant["symbole_id"],
                        avant.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
                        json.dumps(style, ensure_ascii=False),
                        "undo",
                    ),
                )
        else:
            raise AtelierError(422, "Opération d'annulation inconnue.")
        return int(espace_id)

    return attacher_lecture(lire(_run(work)))


def retablir_operation_repere(espace_id: int, operation: dict, write_version) -> dict:
    """Réapplique l'opération d'origine après une annulation, sans restaurer tout l'espace."""

    kind = str(operation.get("type") or "")
    plan_id = operation.get("plan_id")
    if plan_id is None:
        raise AtelierError(422, "Identité du plan de l'opération absente.")
    if kind == "create":
        return _recreer_apres_undo(espace_id, operation.get("apres") or {}, plan_id, write_version)
    if kind == "delete":
        avant = operation.get("avant") or {}
        return annuler_operation_repere(
            espace_id,
            {"type": "create", "plan_id": plan_id, "apres": avant},
            write_version,
        )
    if kind == "update":
        return annuler_operation_repere(
            espace_id,
            {
                "type": "update",
                "plan_id": plan_id,
                "avant": operation.get("apres") or {},
                "apres": operation.get("avant") or {},
            },
            write_version,
        )
    raise AtelierError(422, "Opération de rétablissement inconnue.")


def _recreer_apres_undo(espace_id: int, avant: dict, plan_id, write_version) -> dict:
    def work(connection):
        if plan_id is not None:
            _exiger_plan_spatial_modifiable(connection, int(plan_id))
        row = connection.execute(
            "SELECT id FROM atelier.repere_terrain WHERE identite = ?",
            (str(avant.get("identite") or ""),),
        ).fetchone()
        if row is not None:
            raise AtelierError(409, "Rétablissement refusé : le repère a changé.", "conflit_undo")
        controler_write_version(connection, int(espace_id), write_version)
        style = avant.get("style") or style_repere()
        connection.execute(
            """
            INSERT INTO atelier.repere_terrain (
                id, espace_id, identite, nom, x, y, symbole_id, bibliotheque_version, style, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
            """,
            (
                int(avant["id"]),
                int(espace_id),
                str(avant["identite"]),
                avant["nom"],
                _finie(avant["x"]),
                _finie(avant["y"]),
                avant.get("symbole_id") or (avant.get("style") or {}).get("symbol") or "repere",
                avant.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
                json.dumps(style, ensure_ascii=False),
                "redo",
            ),
        )
        return int(espace_id)

    if plan_id is None:
        raise AtelierError(422, "Identité du plan de l'opération absente.")
    return attacher_lecture(lire(_run(work)))


def analyser_restauration_spatiale(connection, plan_id: int, revision_id: int) -> dict:
    """Prépare les conséquences d'une restauration. N'écrit rien."""
    if not snapshot_spatial_present(connection, revision_id):
        return {
            "snapshot_spatial": False,
            "historique": False,
            "incompatibilites": [],
            "consequences": [
                "L'état spatial historique n'a pas été enregistré dans cette publication et ne peut donc pas être restauré.",
                "Les calques, le calage et le référentiel enregistrés seront restaurés.",
                "Les données spatiales actuelles seront conservées.",
            ],
        }
    snapshot = collections_historiques(connection, revision_id)
    plan = _espace_du_plan(connection, plan_id)
    historiques = {str(item.get("identite")): item for item in snapshot.get("reperes") or [] if item.get("identite")}
    courants = {
        str(row["identite"]): row
        for row in connection.execute(
            "SELECT * FROM atelier.repere_terrain WHERE espace_id = ?",
            (int(plan["espace_id"]),),
        ).fetchall()
    }
    incompatibilites = []
    for identite, courant in courants.items():
        if identite in historiques:
            continue
        usages = connection.execute(
            """
            SELECT point.nom, point.plan_id
            FROM atelier.point_libre_repere AS association
            JOIN atelier.point_libre AS point ON point.id = association.point_libre_id
            WHERE association.repere_id = ?
            """,
            (int(courant["id"]),),
        ).fetchall()
        autres = [row for row in usages if int(row["plan_id"]) != int(plan_id)]
        if autres:
            noms = ", ".join(str(row["nom"]) for row in autres)
            incompatibilites.append(
                f"Repère {courant['nom']} créé après la publication et encore utilisé par {noms}."
            )
    for cote in snapshot.get("cotes") or []:
        cible = connection.execute(
            "SELECT id FROM atelier.plan WHERE id = ?",
            (int(cote["plan_id"]),),
        ).fetchone()
        if cible is None:
            incompatibilites.append(
                f"Cote {cote.get('id')} : le plan {cote.get('plan_id')} n'existe plus."
            )
    consequences = [
        "Le brouillon actuel sera remplacé par l'état enregistré dans cette publication.",
        "Les modifications effectuées depuis cette publication seront remplacées.",
        "Les repères et la calibration étant partagés, cette restauration affectera également les brouillons des autres plans.",
        "Les publications existantes resteront inchangées.",
        "Aucune donnée métier ne sera supprimée.",
    ]
    return {
        "snapshot_spatial": True,
        "historique": True,
        "incompatibilites": incompatibilites,
        "consequences": consequences,
        "reperes": len(snapshot.get("reperes") or []),
        "cotes": len(snapshot.get("cotes") or []),
        "mesures": len(snapshot.get("mesures") or []),
    }


def verifier_restauration_points(connection, plan_id: int, snapshot: dict) -> None:
    analyse_inutile = snapshot  # conservé pour compatibilité d'appel interne
    del analyse_inutile
    associations = snapshot.get("associations") or []
    historiques = {item.get("id"): item for item in snapshot.get("reperes") or []}
    incompatibilites = []
    for association in associations:
        historique = historiques.get(association.get("repere_id"))
        if historique is None or not historique.get("identite"):
            incompatibilites.append(
                f"Association : repère {association.get('repere_id')} absent du snapshot."
            )
    if incompatibilites:
        raise AtelierError(
            409,
            "Restauration refusée : " + " ".join(incompatibilites),
            "restauration_incompatible",
        )


def _aligner_sequence(connection, table: str) -> None:
    connection.execute(
        f"""
        SELECT setval(
            pg_get_serial_sequence('atelier.{table}', 'id'),
            COALESCE((SELECT MAX(id) FROM atelier.{table}), 1),
            true
        )
        """
    )


def restaurer_reperes_partages(connection, espace_id: int, snapshot: dict, actor: str) -> None:
    historiques = list(snapshot.get("reperes") or [])
    identites = {str(item.get("identite")) for item in historiques if item.get("identite")}
    courants = connection.execute(
        "SELECT id, identite FROM atelier.repere_terrain WHERE espace_id = ?",
        (int(espace_id),),
    ).fetchall()
    for row in courants:
        if str(row["identite"]) not in identites:
            connection.execute("DELETE FROM atelier.repere_terrain WHERE id = ?", (int(row["id"]),))
    for item in historiques:
        identite = str(item.get("identite") or "")
        if not identite:
            raise AtelierError(422, "Identité historique de repère absente.")
        style = json.dumps(item.get("style") or {}, ensure_ascii=False)
        existant = connection.execute(
            "SELECT id FROM atelier.repere_terrain WHERE identite = ?",
            (identite,),
        ).fetchone()
        if existant is None:
            historique_id = item.get("id")
            if historique_id is not None:
                occupe = connection.execute(
                    "SELECT id FROM atelier.repere_terrain WHERE id = ?",
                    (int(historique_id),),
                ).fetchone()
                if occupe is not None:
                    raise AtelierError(
                        409,
                        f"Identifiant historique {historique_id} déjà utilisé.",
                        "restauration_incompatible",
                    )
                connection.execute(
                    """
                    INSERT INTO atelier.repere_terrain (
                        id, espace_id, identite, nom, x, y, symbole_id,
                        bibliotheque_version, style, created_by
                    ) OVERRIDING SYSTEM VALUE
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
                    """,
                    (
                        int(historique_id),
                        int(espace_id),
                        identite,
                        item["nom"],
                        _finie(item["x"]),
                        _finie(item["y"]),
                        item.get("symbole_id") or "circle",
                        item.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
                        style,
                        actor,
                    ),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO atelier.repere_terrain (
                        espace_id, identite, nom, x, y, symbole_id,
                        bibliotheque_version, style, created_by
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
                    """,
                    (
                        int(espace_id),
                        identite,
                        item["nom"],
                        _finie(item["x"]),
                        _finie(item["y"]),
                        item.get("symbole_id") or "circle",
                        item.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
                        style,
                        actor,
                    ),
                )
        else:
            connection.execute(
                """
                UPDATE atelier.repere_terrain
                SET nom = ?, x = ?, y = ?, symbole_id = ?, bibliotheque_version = ?,
                    style = ?::jsonb, updated_at = now()
                WHERE id = ?
                """,
                (
                    item["nom"],
                    _finie(item["x"]),
                    _finie(item["y"]),
                    item.get("symbole_id") or "circle",
                    item.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
                    style,
                    int(existant["id"]),
                ),
            )
    _aligner_sequence(connection, "repere_terrain")


def restaurer_calibration_et_cotes(connection, espace_id: int, snapshot: dict, actor: str) -> None:
    calibration = snapshot.get("calibration") or {}
    etat = calibration.get("etat") or "non_calibree"
    facteur = calibration.get("facteur_valide")
    actuel = connection.execute(
        "SELECT espace_id FROM atelier.calibration_metrique WHERE espace_id = ?",
        (int(espace_id),),
    ).fetchone()
    if etat == "validee" and facteur is not None:
        if actuel is None:
            connection.execute(
                """
                INSERT INTO atelier.calibration_metrique (
                    espace_id, facteur_valide, etat, validee_at, validee_by
                ) VALUES (?, ?, 'validee', now(), ?)
                """,
                (int(espace_id), float(facteur), actor),
            )
        else:
            connection.execute(
                """
                UPDATE atelier.calibration_metrique
                SET facteur_valide = ?, etat = 'validee', validee_at = now(),
                    validee_by = ?, updated_at = now()
                WHERE espace_id = ?
                """,
                (float(facteur), actor, int(espace_id)),
            )
    else:
        if actuel is None:
            connection.execute(
                """
                INSERT INTO atelier.calibration_metrique (espace_id, etat)
                VALUES (?, 'non_calibree')
                """,
                (int(espace_id),),
            )
        else:
            connection.execute(
                """
                UPDATE atelier.calibration_metrique
                SET facteur_valide = NULL, etat = 'non_calibree',
                    validee_at = NULL, validee_by = NULL, updated_at = now()
                WHERE espace_id = ?
                """,
                (int(espace_id),),
            )
    connection.execute("DELETE FROM atelier.cote_calibration WHERE espace_id = ?", (int(espace_id),))
    for cote in snapshot.get("cotes") or []:
        cote_id = cote.get("id")
        params_communs = (
            int(espace_id),
            int(cote["plan_id"]),
            cote.get("role") or "calcul",
            bool(cote.get("active", True)),
            _finie(cote["x1"]),
            _finie(cote["y1"]),
            _finie(cote["x2"]),
            _finie(cote["y2"]),
            float(cote["distance_saisie_m"]),
            actor,
        )
        if cote_id is None:
            connection.execute(
                """
                INSERT INTO atelier.cote_calibration (
                    espace_id, plan_id, role, active, x1, y1, x2, y2, distance_saisie_m, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                params_communs,
            )
        else:
            connection.execute(
                """
                INSERT INTO atelier.cote_calibration (
                    id, espace_id, plan_id, role, active, x1, y1, x2, y2, distance_saisie_m, created_by
                ) OVERRIDING SYSTEM VALUE
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (int(cote_id), *params_communs),
            )
    _aligner_sequence(connection, "cote_calibration")


def restaurer_points_plan(connection, plan_id: int, revision_id: int, actor: str) -> dict:
    if not schema_b2_present(connection):
        return {"snapshot_spatial": False, "historique": False}
    analyse = analyser_restauration_spatiale(connection, plan_id, revision_id)
    if not analyse.get("snapshot_spatial"):
        return analyse
    if analyse.get("incompatibilites"):
        raise AtelierError(
            409,
            "Restauration refusée : " + " ".join(analyse["incompatibilites"]),
            "restauration_incompatible",
        )
    snapshot = collections_historiques(connection, revision_id)
    plan = _espace_du_plan(connection, plan_id)
    connection.execute(
        """
        DELETE FROM atelier.point_libre_repere
        WHERE point_libre_id IN (SELECT id FROM atelier.point_libre WHERE plan_id = ?)
        """,
        (int(plan_id),),
    )
    connection.execute("DELETE FROM atelier.point_libre WHERE plan_id = ?", (int(plan_id),))
    connection.execute("DELETE FROM atelier.mesure WHERE plan_id = ?", (int(plan_id),))
    restaurer_reperes_partages(connection, int(plan["espace_id"]), snapshot, actor)
    restaurer_calibration_et_cotes(connection, int(plan["espace_id"]), snapshot, actor)
    verifier_restauration_points(connection, plan_id, snapshot)
    id_map = {}
    for point in snapshot.get("points_libres") or []:
        new_id = connection.execute(
            """
            INSERT INTO atelier.point_libre (
                espace_id, plan_id, identite, nom, symbole_id, bibliotheque_version,
                x, y, methode_pose, construction, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?)
            RETURNING id
            """,
            (
                int(plan["espace_id"]),
                int(plan_id),
                str(point.get("identite") or uuid.uuid4()),
                point["nom"],
                point.get("symbole_id") or "circle",
                point.get("bibliotheque_version") or BIBLIOTHEQUE_VERSION,
                _finie(point["x"]),
                _finie(point["y"]),
                point.get("methode_pose") or "direct",
                json.dumps(point.get("construction") or {}, ensure_ascii=False),
                actor,
            ),
        ).fetchone()["id"]
        id_map[point.get("id")] = int(new_id)
    historiques = {item.get("id"): item for item in snapshot.get("reperes") or []}
    for association in snapshot.get("associations") or []:
        historique = historiques.get(association.get("repere_id"))
        courant = connection.execute(
            "SELECT id FROM atelier.repere_terrain WHERE identite = ?",
            (str(historique["identite"]),),
        ).fetchone()
        connection.execute(
            """
            INSERT INTO atelier.point_libre_repere (point_libre_id, repere_id, ordre, distance_prescrite_m)
            VALUES (?, ?, ?, ?)
            """,
            (
                id_map[association["point_libre_id"]],
                int(courant["id"]),
                int(association.get("ordre") or 0),
                association.get("distance_prescrite_m"),
            ),
        )
    for mesure in snapshot.get("mesures") or []:
        cleaned = valider_geometrie_mesure(mesure["type"], mesure.get("points") or [])
        connection.execute(
            """
            INSERT INTO atelier.mesure (espace_id, plan_id, type, points, created_by)
            VALUES (?, ?, ?, ?::jsonb, ?)
            """,
            (int(plan["espace_id"]), int(plan_id), mesure["type"], json.dumps(cleaned), actor),
        )
    return analyse


def supprimer_objets_espace(connection, espace_id: int) -> None:
    if not schema_b2_present(connection):
        return
    connection.execute(
        """
        DELETE FROM atelier.point_libre_repere
        WHERE point_libre_id IN (SELECT id FROM atelier.point_libre WHERE espace_id = ?)
        """,
        (int(espace_id),),
    )
    connection.execute("DELETE FROM atelier.point_libre WHERE espace_id = ?", (int(espace_id),))
    connection.execute("DELETE FROM atelier.repere_terrain WHERE espace_id = ?", (int(espace_id),))
    connection.execute("DELETE FROM atelier.mesure WHERE espace_id = ?", (int(espace_id),))
    connection.execute("DELETE FROM atelier.cote_calibration WHERE espace_id = ?", (int(espace_id),))
    connection.execute("DELETE FROM atelier.calibration_metrique WHERE espace_id = ?", (int(espace_id),))


def refuser_suppression_plan_si_cotes(connection, plan_id: int) -> None:
    n = connection.execute(
        "SELECT COUNT(*) AS n FROM atelier.cote_calibration WHERE plan_id = ?",
        (int(plan_id),),
    ).fetchone()["n"]
    if int(n or 0) > 0:
        raise AtelierError(
            422,
            "Ce plan porte des cotes de calibration. Retirer ou déplacer ces cotes avant de supprimer le plan.",
            "cotes_plan",
        )


def catalogue() -> dict:
    from app.services.atelier_symbol_catalog import PREFIX18, PREFIX18_SYMBOLE, SYMBOL_CATALOG

    symboles = {item["id"]: item for item in SYMBOL_CATALOG}
    return {
        "bibliotheque_version": BIBLIOTHEQUE_VERSION,
        "symboles": list(SYMBOL_CATALOG),
        "methodologies": [
            {
                "id": cle,
                "symbole_id": PREFIX18_SYMBOLE[cle],
                "name": symboles[PREFIX18_SYMBOLE[cle]]["name"],
                "prefix": PREFIX18[cle],
            }
            for cle in PREFIX18
        ],
    }
