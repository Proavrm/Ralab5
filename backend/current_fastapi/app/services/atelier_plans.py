"""Persistance Plans & Calage V18.7.

Les actions validées sont enregistrées. Un aperçu de calage et un
recadrage non appliqué restent dans le navigateur. Aucune coordonnée
des tables historiques n'est écrite.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import math
from pathlib import Path

from app.core.database import connect_domain
from app.services.atelier_geometry import compute_calage, transform_group

_STORAGE = Path(__file__).resolve().parents[2] / "data" / "atelier"
_UTILISATEUR = contextvars.ContextVar("atelier_utilisateur", default="")


def definir_utilisateur(nom: str):
    return _UTILISATEUR.set(str(nom or ""))


def reinitialiser_utilisateur(jeton) -> None:
    _UTILISATEUR.reset(jeton)


def utilisateur_courant() -> str:
    return _UTILISATEUR.get()


def _finie(value: float) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise AtelierError(422, "Valeur géométrique refusée.")
    return number


class AtelierError(Exception):
    def __init__(self, status: int, message: str, code: str = ""):
        self.status = status
        self.message = message
        self.code = code
        super().__init__(message)


def _run(work):
    connection = connect_domain("core")
    with connection as transaction:
        return work(transaction)


def _one(connection, sql: str, params=()):
    row = connection.execute(sql, params).fetchone()
    if row is None:
        raise AtelierError(404, "Élément introuvable.")
    return row


def _layer(row) -> dict:
    return {
        "id": int(row["id"]),
        "source_id": int(row["source_id"]),
        "ordre": int(row["ordre"]),
        "nom": row["nom"],
        "x": float(row["x"]),
        "y": float(row["y"]),
        "rotation": float(row["rotation_deg"]),
        "scale": float(row["scale"]),
        "crop": None
        if row["crop_w"] is None
        else {
            "x": float(row["crop_x"]),
            "y": float(row["crop_y"]),
            "w": float(row["crop_w"]),
            "h": float(row["crop_h"]),
        },
        "opacity": float(row["opacity"]),
        "visible": bool(row["visible"]),
        "locked": bool(row["locked"]),
        "validated": bool(row["validated"]),
        "origin": bool(row["origin"]),
        "composante": row["composante"],
        "ancre": bool(row["ancre"]),
        "reprise": bool(row["reprise"]),
    }


def _can_move(layer: dict, layers: list[dict], fixe: bool) -> bool:
    if layer["ancre"]:
        return False
    if not layer["validated"]:
        return not layer["locked"]
    if not layer["composante"] or fixe:
        return False
    group = [item for item in layers if item["composante"] == layer["composante"]]
    return not any(item["ancre"] for item in group)


def _draft(connection, plan_id: int):
    return _one(
        connection,
        """
        SELECT revision.id, revision.plan_id, revision.referentiel_fixe,
               revision.plan_general_revision_id, plan.espace_id, plan.kind, plan.nom
        FROM atelier.plan_revision AS revision
        JOIN atelier.plan AS plan ON plan.id = revision.plan_id
        WHERE revision.plan_id = ? AND revision.etat = 'brouillon'
        """,
        (int(plan_id),),
    )


def _calages(connection, revision_id: int) -> list[dict]:
    rows = connection.execute(
        "SELECT * FROM atelier.calage_valide WHERE plan_revision_id = ? ORDER BY id",
        (int(revision_id),),
    ).fetchall()
    found = []
    for row in rows:
        pairs = row["paires"]
        if isinstance(pairs, str):
            pairs = json.loads(pairs)
        found.append({
            "mobile_id": int(row["calque_mobile_id"]),
            "reference_id": None if row["calque_reference_id"] is None else int(row["calque_reference_id"]),
            "reference_plan_general": bool(row["reference_plan_general"]),
            "pairs": pairs,
            "x": float(row["x"]),
            "y": float(row["y"]),
            "rotation": float(row["rotation_deg"]),
            "scale": float(row["scale"]),
            "rms": float(row["rms"]),
        })
    return found


def _layers(connection, revision_id: int) -> list[dict]:
    rows = connection.execute(
        """
        SELECT * FROM atelier.calque
        WHERE plan_revision_id = ?
        ORDER BY ordre, id
        """,
        (int(revision_id),),
    ).fetchall()
    return [_layer(row) for row in rows]


def _name_taken(connection, sql: str, params) -> bool:
    return connection.execute(sql, params).fetchone() is not None


def creer_libre(nom: str, actor: str) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner un nom.")

    def work(connection):
        espace_id = connection.execute(
            """
            INSERT INTO atelier.espace (kind, nom, created_by)
            VALUES ('libre', ?, ?)
            RETURNING id
            """,
            (title, actor),
        ).fetchone()["id"]
        connection.execute(
            "INSERT INTO atelier.referentiel_spatial (espace_id) VALUES (?)",
            (espace_id,),
        )
        plan_id = connection.execute(
            """
            INSERT INTO atelier.plan (espace_id, kind, nom)
            VALUES (?, 'general', ?)
            RETURNING id
            """,
            (espace_id, title),
        ).fetchone()["id"]
        connection.execute(
            """
            INSERT INTO atelier.plan_revision (plan_id, numero, etat, created_by)
            VALUES (?, 0, 'brouillon', ?)
            """,
            (plan_id, actor),
        )
        connection.execute(
            "INSERT INTO atelier.vue_travail (plan_id, utilisateur) VALUES (?, ?)",
            (plan_id, utilisateur_courant()),
        )
        return int(espace_id)

    return lire(_run(work))


def lire(espace_id: int) -> dict:
    def work(connection):
        espace = _one(connection, "SELECT * FROM atelier.espace WHERE id = ?", (int(espace_id),))
        referentiel = _one(
            connection,
            "SELECT * FROM atelier.referentiel_spatial WHERE espace_id = ?",
            (int(espace_id),),
        )
        sources = connection.execute(
            """
            SELECT id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256
            FROM atelier.source_image WHERE espace_id = ? ORDER BY id
            """,
            (int(espace_id),),
        ).fetchall()
        plans = connection.execute(
            "SELECT * FROM atelier.plan WHERE espace_id = ? ORDER BY kind, id",
            (int(espace_id),),
        ).fetchall()
        payload = []
        for plan in plans:
            vue = connection.execute(
                "SELECT * FROM atelier.vue_travail WHERE plan_id = ? AND utilisateur = ?",
                (plan["id"], utilisateur_courant()),
            ).fetchone()
            draft = connection.execute(
                """
                SELECT * FROM atelier.plan_revision
                WHERE plan_id = ? AND etat = 'brouillon'
                """,
                (plan["id"],),
            ).fetchone()
            publications = connection.execute(
                """
                SELECT id, numero, plan_general_revision_id, referentiel_fixe
                FROM atelier.plan_revision
                WHERE plan_id = ? AND etat = 'publiee'
                ORDER BY numero
                """,
                (plan["id"],),
            ).fetchall()
            linked = None
            if draft and draft["plan_general_revision_id"]:
                linked = _layers(connection, int(draft["plan_general_revision_id"]))
            payload.append(
                {
                    "id": int(plan["id"]),
                    "kind": plan["kind"],
                    "nom": plan["nom"],
                    "vue": {
                        "zoom": float(vue["zoom"]) if vue else 1,
                        "cx": float(vue["centre_x"]) if vue else 0,
                        "cy": float(vue["centre_y"]) if vue else 0,
                        "rotation": float(vue["rotation_deg"]) if vue else 0,
                    },
                    "brouillon": None
                    if draft is None
                    else {
                        "id": int(draft["id"]),
                        "referentiel_fixe": bool(draft["referentiel_fixe"]),
                        "plan_general_revision_id": draft["plan_general_revision_id"],
                        "ref_visible": bool(draft["ref_visible"]),
                        "ref_opacite": float(draft["ref_opacite"]),
                        "calques": _layers(connection, int(draft["id"])),
                        "calages": _calages(connection, int(draft["id"])),
                        "reference": linked,
                    },
                    "publications": [
                        {
                            "id": int(item["id"]),
                            "numero": int(item["numero"]),
                            "plan_general_revision_id": item["plan_general_revision_id"],
                        }
                        for item in publications
                    ],
                }
            )
        return {
            "espace": {
                "id": int(espace["id"]),
                "kind": espace["kind"],
                "nom": espace["nom"],
                "write_version": int(espace["write_version"]),
            },
            "referentiel": {
                "id": int(referentiel["id"]),
                "etat": referentiel["etat"],
                "origine_calque_id": referentiel["origine_calque_id"],
            },
            "sources": [
                {
                    "id": int(item["id"]),
                    "nom": item["nom"],
                    "media_type": item["media_type"],
                    "largeur": int(item["largeur_native"]),
                    "hauteur": int(item["hauteur_native"]),
                    "empreinte": item["empreinte_sha256"],
                }
                for item in sources
            ],
            "plans": payload,
        }

    return _run(work)


def enregistrer_sous(espace_id: int, nom: str, actor: str) -> dict:
    """Nouvel atelier : mêmes fichiers, nouvelles identités et transformations copiées."""
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner un nom.")

    def work(connection):
        origin = _one(connection, "SELECT kind FROM atelier.espace WHERE id = ?", (int(espace_id),))
        if origin["kind"] != "libre":
            raise AtelierError(422, "Enregistrer sous concerne l'implantation libre.")
        created = connection.execute(
            """
            INSERT INTO atelier.espace (kind, nom, created_by)
            VALUES ('libre', ?, ?)
            RETURNING id
            """,
            (title, actor),
        ).fetchone()["id"]
        connection.execute(
            "INSERT INTO atelier.referentiel_spatial (espace_id) VALUES (?)",
            (created,),
        )
        sources = connection.execute(
            "SELECT * FROM atelier.source_image WHERE espace_id = ? ORDER BY id",
            (int(espace_id),),
        ).fetchall()
        source_map = {}
        for source in sources:
            source_map[int(source["id"])] = int(connection.execute(
                """
                INSERT INTO atelier.source_image
                    (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    created,
                    source["nom"],
                    source["media_type"],
                    source["largeur_native"],
                    source["hauteur_native"],
                    source["empreinte_sha256"],
                    source["stockage_chemin"],
                ),
            ).fetchone()["id"])
        plans = connection.execute(
            "SELECT * FROM atelier.plan WHERE espace_id = ? ORDER BY id",
            (int(espace_id),),
        ).fetchall()
        revision_map = {}
        layer_map = {}
        for plan in plans:
            plan_id = int(connection.execute(
                """
                INSERT INTO atelier.plan (espace_id, kind, nom)
                VALUES (?, ?, ?)
                RETURNING id
                """,
                (created, plan["kind"], plan["nom"]),
            ).fetchone()["id"])
            connection.execute(
                """
                INSERT INTO atelier.vue_travail (plan_id, utilisateur, zoom, centre_x, centre_y, rotation_deg)
                SELECT ?, utilisateur, zoom, centre_x, centre_y, rotation_deg
                FROM atelier.vue_travail WHERE plan_id = ?
                """,
                (plan_id, plan["id"]),
            )
            revisions = connection.execute(
                "SELECT * FROM atelier.plan_revision WHERE plan_id = ? ORDER BY numero, id",
                (plan["id"],),
            ).fetchall()
            for revision in revisions:
                previous = revision["plan_general_revision_id"]
                linked = None if previous is None else revision_map.get(int(previous))
                new_revision = int(connection.execute(
                    """
                    INSERT INTO atelier.plan_revision (
                        plan_id, numero, etat, description, referentiel_fixe,
                        plan_general_revision_id, ref_visible, ref_opacite, created_by
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        plan_id,
                        revision["numero"],
                        revision["etat"],
                        revision["description"],
                        revision["referentiel_fixe"],
                        linked,
                        revision["ref_visible"],
                        revision["ref_opacite"],
                        actor,
                    ),
                ).fetchone()["id"])
                revision_map[int(revision["id"])] = new_revision
                layers = connection.execute(
                    "SELECT * FROM atelier.calque WHERE plan_revision_id = ? ORDER BY ordre, id",
                    (revision["id"],),
                ).fetchall()
                for layer in layers:
                    layer_map[int(layer["id"])] = int(connection.execute(
                        """
                        INSERT INTO atelier.calque (
                            plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                            crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                            origin, composante, ancre, reprise
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        RETURNING id
                        """,
                        (
                            new_revision,
                            source_map[int(layer["source_id"])],
                            layer["ordre"],
                            layer["nom"],
                            layer["x"],
                            layer["y"],
                            layer["rotation_deg"],
                            layer["scale"],
                            layer["crop_x"],
                            layer["crop_y"],
                            layer["crop_w"],
                            layer["crop_h"],
                            layer["opacity"],
                            layer["visible"],
                            layer["locked"],
                            layer["validated"],
                            layer["origin"],
                            layer["composante"],
                            layer["ancre"],
                            layer["reprise"],
                        ),
                    ).fetchone()["id"])
        spatial = _one(
            connection,
            "SELECT etat, origine_calque_id FROM atelier.referentiel_spatial WHERE espace_id = ?",
            (int(espace_id),),
        )
        origin_id = spatial["origine_calque_id"]
        connection.execute(
            """
            UPDATE atelier.referentiel_spatial
            SET etat = ?, origine_calque_id = ?, updated_at = now()
            WHERE espace_id = ?
            """,
            (
                spatial["etat"],
                None if origin_id is None else layer_map.get(int(origin_id)),
                created,
            ),
        )
        return int(created)

    return lire(_run(work))


def liste() -> list[dict]:
    def work(connection):
        rows = connection.execute(
            """
            SELECT id, kind, nom FROM atelier.espace
            ORDER BY id DESC
            """
        ).fetchall()
        return [{"id": int(row["id"]), "kind": row["kind"], "nom": row["nom"]} for row in rows]

    return _run(work)


def _store_bytes(digest: str, data: bytes) -> str:
    folder = _STORAGE / digest[:2]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / digest
    if not path.exists():
        path.write_bytes(data)
    return str(path.relative_to(_STORAGE.parent.parent))


def importer_source(espace_id: int, nom: str, data: bytes, media: str, largeur: int, hauteur: int) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner le nom du document.")
    if media not in {"png", "jpeg", "webp", "gif"}:
        raise AtelierError(422, "Image PNG, JPEG, WEBP ou GIF requise.")
    if not data or largeur < 1 or hauteur < 1:
        raise AtelierError(422, "Image illisible.")
    digest = hashlib.sha256(data).hexdigest()

    def work(connection):
        if _name_taken(
            connection,
            "SELECT id FROM atelier.source_image WHERE espace_id = ? AND lower(nom) = lower(?)",
            (int(espace_id), title),
        ):
            raise AtelierError(409, "Ce nom de document est déjà utilisé.", "nom_source")
        path = _store_bytes(digest, data)
        connection.execute(
            """
            INSERT INTO atelier.source_image
                (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (int(espace_id), title, media, int(largeur), int(hauteur), digest, path),
        )
        return int(espace_id)

    try:
        _run(work)
    except AtelierError:
        raise
    return lire(espace_id)


def renommer_source(source_id: int, nom: str) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner un nom.")

    def work(connection):
        row = _one(connection, "SELECT espace_id FROM atelier.source_image WHERE id = ?", (int(source_id),))
        if _name_taken(
            connection,
            """
            SELECT id FROM atelier.source_image
            WHERE espace_id = ? AND lower(nom) = lower(?) AND id <> ?
            """,
            (row["espace_id"], title, int(source_id)),
        ):
            raise AtelierError(409, "Ce nom de document est déjà utilisé.", "nom_source")
        connection.execute(
            "UPDATE atelier.source_image SET nom = ? WHERE id = ?",
            (title, int(source_id)),
        )
        return int(row["espace_id"])

    return lire(_run(work))


def creer_plan(espace_id: int, nom: str, actor: str) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner un nom.")

    def work(connection):
        if _name_taken(
            connection,
            "SELECT id FROM atelier.plan WHERE espace_id = ? AND lower(nom) = lower(?)",
            (int(espace_id), title),
        ):
            raise AtelierError(409, "Ce nom existe déjà.")
        general = connection.execute(
            """
            SELECT revision.id
            FROM atelier.plan
            JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
            WHERE plan.espace_id = ? AND plan.kind = 'general' AND revision.etat = 'brouillon'
            """,
            (int(espace_id),),
        ).fetchone()
        published = connection.execute(
            """
            SELECT revision.id
            FROM atelier.plan
            JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
            WHERE plan.espace_id = ? AND plan.kind = 'general' AND revision.etat = 'publiee'
            ORDER BY revision.numero DESC
            LIMIT 1
            """,
            (int(espace_id),),
        ).fetchone()
        link = int(published["id"]) if published else (int(general["id"]) if general else None)
        plan_id = connection.execute(
            """
            INSERT INTO atelier.plan (espace_id, kind, nom)
            VALUES (?, 'specifique', ?)
            RETURNING id
            """,
            (int(espace_id), title),
        ).fetchone()["id"]
        connection.execute(
            """
            INSERT INTO atelier.plan_revision
                (plan_id, numero, etat, plan_general_revision_id, created_by)
            VALUES (?, 0, 'brouillon', ?, ?)
            """,
            (plan_id, link, actor),
        )
        connection.execute(
            "INSERT INTO atelier.vue_travail (plan_id, utilisateur) VALUES (?, ?)",
            (plan_id, utilisateur_courant()),
        )
        return int(espace_id)

    return lire(_run(work))


def ajouter_calque(plan_id: int, source_id: int, nom: str) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner le nom du calque.")

    def work(connection):
        draft = _draft(connection, plan_id)
        source = _one(
            connection,
            "SELECT id, espace_id FROM atelier.source_image WHERE id = ?",
            (int(source_id),),
        )
        if int(source["espace_id"]) != int(draft["espace_id"]):
            raise AtelierError(422, "Document hors de l'atelier.")
        if _name_taken(
            connection,
            """
            SELECT id FROM atelier.calque
            WHERE plan_revision_id = ? AND lower(nom) = lower(?)
            """,
            (draft["id"], title),
        ):
            raise AtelierError(409, "Ce nom de calque est déjà utilisé.", "nom_calque")
        count = connection.execute(
            "SELECT COUNT(*) AS n FROM atelier.calque WHERE plan_revision_id = ?",
            (draft["id"],),
        ).fetchone()["n"]
        connection.execute(
            """
            INSERT INTO atelier.calque
                (plan_revision_id, source_id, ordre, nom, scale)
            VALUES (?, ?, ?, ?, 1)
            """,
            (draft["id"], int(source_id), int(count), title),
        )
        return int(draft["espace_id"])

    return lire(_run(work))


def renommer_calque(calque_id: int, nom: str) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner un nom.")

    def work(connection):
        row = _one(
            connection,
            """
            SELECT calque.plan_revision_id, revision.plan_id, plan.espace_id
            FROM atelier.calque AS calque
            JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            WHERE calque.id = ? AND revision.etat = 'brouillon'
            """,
            (int(calque_id),),
        )
        if _name_taken(
            connection,
            """
            SELECT id FROM atelier.calque
            WHERE plan_revision_id = ? AND lower(nom) = lower(?) AND id <> ?
            """,
            (row["plan_revision_id"], title, int(calque_id)),
        ):
            raise AtelierError(409, "Ce nom de calque est déjà utilisé.", "nom_calque")
        connection.execute("UPDATE atelier.calque SET nom = ? WHERE id = ?", (title, int(calque_id)))
        return int(row["espace_id"])

    return lire(_run(work))


def recadrer(calque_id: int, crop: dict | None) -> dict:
    def work(connection):
        row = _one(
            connection,
            """
            SELECT plan.espace_id, source.largeur_native, source.hauteur_native
            FROM atelier.calque AS calque
            JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            JOIN atelier.source_image AS source ON source.id = calque.source_id
            WHERE calque.id = ? AND revision.etat = 'brouillon'
            """,
            (int(calque_id),),
        )
        if crop is None:
            values = (None, None, None, None, int(calque_id))
        else:
            x = _finie(crop["x"])
            y = _finie(crop["y"])
            width = _finie(crop["w"])
            height = _finie(crop["h"])
            if x < 0 or y < 0 or width < 1 or height < 1:
                raise AtelierError(422, "Recadrage hors de l'image.")
            if x + width > float(row["largeur_native"]) + 1e-6 or y + height > float(row["hauteur_native"]) + 1e-6:
                raise AtelierError(422, "Recadrage hors de l'image.")
            values = (x, y, width, height, int(calque_id))
        connection.execute(
            """
            UPDATE atelier.calque
            SET crop_x = ?, crop_y = ?, crop_w = ?, crop_h = ?
            WHERE id = ?
            """,
            values,
        )
        return int(row["espace_id"])

    return lire(_run(work))


def affichage(calque_id: int, visible: bool | None, opacity: float | None) -> dict:
    def work(connection):
        row = _one(
            connection,
            """
            SELECT plan.espace_id
            FROM atelier.calque AS calque
            JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            WHERE calque.id = ? AND revision.etat = 'brouillon'
            """,
            (int(calque_id),),
        )
        if opacity is not None and not 0 <= float(opacity) <= 1:
            raise AtelierError(422, "Opacité hors limites.")
        if visible is not None:
            connection.execute(
                "UPDATE atelier.calque SET visible = ? WHERE id = ?",
                (bool(visible), int(calque_id)),
            )
        if opacity is not None:
            connection.execute(
                "UPDATE atelier.calque SET opacity = ? WHERE id = ?",
                (float(opacity), int(calque_id)),
            )
        return int(row["espace_id"])

    return lire(_run(work))


def transformer(calque_id: int, key: str, value: float) -> dict:
    def work(connection):
        found = _one(
            connection,
            """
            SELECT calque.plan_revision_id, plan.espace_id, plan.kind, revision.referentiel_fixe
            FROM atelier.calque AS calque
            JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            WHERE calque.id = ? AND revision.etat = 'brouillon'
            """,
            (int(calque_id),),
        )
        if found["kind"] == "general" and found["referentiel_fixe"]:
            raise AtelierError(422, "La transformation validée est protégée.")
        layers = _layers(connection, int(found["plan_revision_id"]))
        current = next(layer for layer in layers if layer["id"] == int(calque_id))
        if not _can_move(current, layers, bool(found["referentiel_fixe"])):
            raise AtelierError(422, "La transformation validée est protégée.")
        updated = transform_group(layers, int(calque_id), key, _finie(value))
        for layer in updated:
            connection.execute(
                """
                UPDATE atelier.calque
                SET x = ?, y = ?, rotation_deg = ?, scale = ?
                WHERE id = ?
                """,
                (layer["x"], layer["y"], layer["rotation"], layer["scale"], layer["id"]),
            )
        return int(found["espace_id"])

    return lire(_run(work))


def valider_calage(plan_id: int, mobile_id: int, reference_id: int | None, pairs: list[dict], actor: str) -> dict:
    try:
        result = compute_calage(pairs)
    except ValueError as exc:
        raise AtelierError(422, str(exc)) from exc

    def work(connection):
        draft = _draft(connection, plan_id)
        if draft["kind"] == "general" and draft["referentiel_fixe"]:
            raise AtelierError(422, "La transformation validée est protégée.")
        layers = _layers(connection, int(draft["id"]))
        mobile = next((layer for layer in layers if layer["id"] == int(mobile_id)), None)
        if mobile is None:
            raise AtelierError(422, "Document mobile introuvable.")
        component = mobile["composante"] or f"c{mobile_id}"
        if reference_id is not None:
            reference = next((layer for layer in layers if layer["id"] == int(reference_id)), None)
            if reference is None:
                raise AtelierError(422, "Référence introuvable.")
            if not reference["validated"]:
                connection.execute(
                    """
                    UPDATE atelier.calque
                    SET validated = true, locked = true, origin = false, composante = ?
                    WHERE id = ?
                    """,
                    (reference["composante"] or component, int(reference_id)),
                )
                component = reference["composante"] or component
            else:
                component = reference["composante"] or component
        anchored = draft["kind"] != "general"
        connection.execute(
            """
            UPDATE atelier.calque
            SET x = ?, y = ?, rotation_deg = ?, scale = ?,
                validated = true, locked = true, composante = ?, ancre = ?
            WHERE id = ?
            """,
            (result["x"], result["y"], result["rotation"], result["scale"], component, anchored, int(mobile_id)),
        )
        connection.execute(
            """
            INSERT INTO atelier.calage_valide (
                plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                paires, x, y, rotation_deg, scale, rms, created_by
            ) VALUES (?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft["id"],
                int(mobile_id),
                None if reference_id is None else int(reference_id),
                reference_id is None,
                json.dumps(pairs),
                result["x"],
                result["y"],
                result["rotation"],
                result["scale"],
                result["rms"],
                actor,
            ),
        )
        return int(draft["espace_id"])

    return lire(_run(work))


def fixer(plan_id: int, actor: str) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        if draft["kind"] != "general":
            raise AtelierError(422, "Le référentiel se fixe sur le plan général.")
        layers = _layers(connection, int(draft["id"]))
        if not layers:
            raise AtelierError(422, "Ajouter un document.")
        if len(layers) == 1:
            layer = layers[0]
            component = layer["composante"] or f"o{layer['id']}"
            connection.execute(
                """
                UPDATE atelier.calque
                SET validated = true, locked = true, origin = true, composante = ?
                WHERE id = ?
                """,
                (component, layer["id"]),
            )
            origin_id = layer["id"]
        else:
            if not all(layer["validated"] for layer in layers):
                raise AtelierError(422, "Caler les documents avant de fixer le référentiel.")
            origin = next((layer for layer in layers if layer["origin"]), layers[0])
            origin_id = origin["id"]
        connection.execute(
            """
            UPDATE atelier.referentiel_spatial
            SET etat = 'fixe', origine_calque_id = ?, updated_at = now()
            WHERE espace_id = ?
            """,
            (origin_id, draft["espace_id"]),
        )
        connection.execute(
            "UPDATE atelier.plan_revision SET referentiel_fixe = true WHERE id = ?",
            (draft["id"],),
        )
        return int(draft["espace_id"])

    return lire(_run(work))


def publier(plan_id: int, description: str, actor: str) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        layers = _layers(connection, int(draft["id"]))
        if draft["kind"] == "general":
            ready = bool(layers) and (len(layers) == 1 or all(layer["validated"] for layer in layers))
        else:
            ready = all(layer["validated"] for layer in layers) if layers else False
        if not ready:
            raise AtelierError(422, "La publication est bloquée : des documents restent à caler.")
        if draft["kind"] == "specifique":
            link = draft["plan_general_revision_id"]
            target = None
            if link is not None:
                target = connection.execute(
                    "SELECT etat FROM atelier.plan_revision WHERE id = ?",
                    (int(link),),
                ).fetchone()
            if target is None or target["etat"] != "publiee":
                raise AtelierError(422, "Le plan spécifique publié exige une révision générale publiée.")
        if draft["kind"] == "general" and len(layers) == 1:
            layer = layers[0]
            component = layer["composante"] or f"o{layer['id']}"
            connection.execute(
                """
                UPDATE atelier.calque
                SET validated = true, locked = true, origin = true, composante = ?
                WHERE id = ?
                """,
                (component, layer["id"]),
            )
            connection.execute(
                """
                UPDATE atelier.referentiel_spatial
                SET etat = 'fixe', origine_calque_id = ?, updated_at = now()
                WHERE espace_id = ?
                """,
                (layer["id"], draft["espace_id"]),
            )
            connection.execute(
                "UPDATE atelier.plan_revision SET referentiel_fixe = true WHERE id = ?",
                (draft["id"],),
            )
            layers = _layers(connection, int(draft["id"]))
        numero = connection.execute(
            "SELECT COALESCE(MAX(numero), 0) AS n FROM atelier.plan_revision WHERE plan_id = ?",
            (int(plan_id),),
        ).fetchone()["n"]
        published_id = connection.execute(
            """
            INSERT INTO atelier.plan_revision (
                plan_id, numero, etat, description, referentiel_fixe,
                plan_general_revision_id, ref_visible, ref_opacite, created_by
            )
            SELECT plan_id, ?, 'publiee', ?, referentiel_fixe,
                   plan_general_revision_id, ref_visible, ref_opacite, ?
            FROM atelier.plan_revision WHERE id = ?
            RETURNING id
            """,
            (int(numero) + 1, description or "", actor, draft["id"]),
        ).fetchone()["id"]
        copied = {}
        for layer in layers:
            crop = layer["crop"] or {}
            copied[layer["id"]] = int(connection.execute(
                """
                INSERT INTO atelier.calque (
                    plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                    crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                    origin, composante, ancre, reprise
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    published_id,
                    layer["source_id"],
                    layer["ordre"],
                    layer["nom"],
                    layer["x"],
                    layer["y"],
                    layer["rotation"],
                    layer["scale"],
                    None if layer["crop"] is None else crop["x"],
                    None if layer["crop"] is None else crop["y"],
                    None if layer["crop"] is None else crop["w"],
                    None if layer["crop"] is None else crop["h"],
                    layer["opacity"],
                    layer["visible"],
                    layer["locked"],
                    layer["validated"],
                    layer["origin"],
                    layer["composante"],
                    layer["ancre"],
                    layer["reprise"],
                ),
            ).fetchone()["id"])
        stored = connection.execute(
            "SELECT * FROM atelier.calage_valide WHERE plan_revision_id = ?",
            (draft["id"],),
        ).fetchall()
        for item in stored:
            mobile = copied.get(int(item["calque_mobile_id"]))
            reference = None if item["calque_reference_id"] is None else copied.get(int(item["calque_reference_id"]))
            if mobile is None:
                continue
            connection.execute(
                """
                INSERT INTO atelier.calage_valide (
                    plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                    paires, x, y, rotation_deg, scale, rms, created_by
                ) VALUES (?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)
                """,
                (
                    published_id,
                    mobile,
                    reference,
                    bool(item["reference_plan_general"]),
                    item["paires"] if isinstance(item["paires"], str) else json.dumps(item["paires"]),
                    item["x"],
                    item["y"],
                    item["rotation_deg"],
                    item["scale"],
                    item["rms"],
                    actor,
                ),
            )
        return int(draft["espace_id"])

    return lire(_run(work))


def recuperer_general(plan_id: int, confirm: bool) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        if draft["kind"] != "specifique":
            raise AtelierError(422, "Le plan général n'a pas de référence à récupérer.")
        target = connection.execute(
            """
            SELECT revision.id
            FROM atelier.plan AS plan
            JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
            WHERE plan.espace_id = ? AND plan.kind = 'general' AND revision.etat = 'publiee'
            ORDER BY revision.numero DESC
            LIMIT 1
            """,
            (draft["espace_id"],),
        ).fetchone()
        if target is None:
            target = connection.execute(
                """
                SELECT revision.id
                FROM atelier.plan AS plan
                JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
                WHERE plan.espace_id = ? AND plan.kind = 'general'
                  AND revision.etat = 'brouillon' AND revision.referentiel_fixe
                """,
                (draft["espace_id"],),
            ).fetchone()
        if target is None:
            raise AtelierError(422, "Aucune révision du plan général à récupérer.")
        current = _layers(connection, int(draft["id"]))
        incoming = _layers(connection, int(target["id"]))
        incoming_by_source = {layer["source_id"]: layer for layer in incoming}
        ecarts = []
        for layer in current:
            if not layer["reprise"]:
                continue
            source = incoming_by_source.get(layer["source_id"])
            if source is None:
                ecarts.append(f"{layer['nom']} : source absente de la révision générale.")
                continue
            if abs(source["x"] - layer["x"]) > 1e-6 or abs(source["rotation"] - layer["rotation"]) > 1e-6 or abs(source["scale"] - layer["scale"]) > 1e-9:
                ecarts.append(f"{layer['nom']} : la similitude du plan général a changé.")
        if ecarts and not confirm:
            return {"espace_id": int(draft["espace_id"]), "applique": False, "ecarts": ecarts}
        if confirm or not ecarts:
            connection.execute(
                "UPDATE atelier.plan_revision SET plan_general_revision_id = ? WHERE id = ?",
                (target["id"], draft["id"]),
            )
            for layer in current:
                if not layer["reprise"]:
                    continue
                source = incoming_by_source.get(layer["source_id"])
                if source is None:
                    continue
                connection.execute(
                    """
                    UPDATE atelier.calque
                    SET x = ?, y = ?, rotation_deg = ?, scale = ?, validated = true, locked = true, ancre = true
                    WHERE id = ?
                    """,
                    (source["x"], source["y"], source["rotation"], source["scale"], layer["id"]),
                )
        return {"espace_id": int(draft["espace_id"]), "applique": True, "ecarts": ecarts}

    outcome = _run(work)
    document = lire(outcome["espace_id"])
    document["recuperation"] = {"applique": outcome["applique"], "ecarts": outcome["ecarts"]}
    return document


def enregistrer_vue(plan_id: int, zoom: float, centre_x: float, centre_y: float, rotation: float) -> dict:
    zoom_value = _finie(zoom)
    centre_x_value = _finie(centre_x)
    centre_y_value = _finie(centre_y)
    rotation_value = _finie(rotation)
    if zoom_value <= 0:
        raise AtelierError(422, "Zoom de vue invalide.")

    def work(connection):
        row = _one(connection, "SELECT espace_id FROM atelier.plan WHERE id = ?", (int(plan_id),))
        connection.execute(
            """
            INSERT INTO atelier.vue_travail (plan_id, utilisateur, zoom, centre_x, centre_y, rotation_deg)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (plan_id, utilisateur) DO UPDATE SET
                zoom = EXCLUDED.zoom,
                centre_x = EXCLUDED.centre_x,
                centre_y = EXCLUDED.centre_y,
                rotation_deg = EXCLUDED.rotation_deg
            """,
            (int(plan_id), utilisateur_courant(), zoom_value, centre_x_value, centre_y_value, rotation_value),
        )
        return int(row["espace_id"])

    return lire(_run(work))


def presentation_reference(plan_id: int, visible: bool, opacite: float) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        connection.execute(
            """
            UPDATE atelier.plan_revision
            SET ref_visible = ?, ref_opacite = ?
            WHERE id = ?
            """,
            (bool(visible), float(opacite), draft["id"]),
        )
        return int(draft["espace_id"])

    return lire(_run(work))


def chemin_source(source_id: int) -> Path:
    def work(connection):
        row = _one(
            connection,
            "SELECT stockage_chemin FROM atelier.source_image WHERE id = ?",
            (int(source_id),),
        )
        return Path(row["stockage_chemin"])

    relative = _run(work)
    root = Path(__file__).resolve().parents[2]
    path = (root / relative).resolve()
    if root.resolve() not in path.parents:
        raise AtelierError(404, "Fichier introuvable.")
    if not path.is_file():
        raise AtelierError(404, "Fichier introuvable.")
    return path


def restaurer_brouillon(plan_id: int, referentiel_fixe: bool, layers: list[dict], calages: list[dict] | None = None) -> dict:
    """Rétablit le brouillon. Une révision publiée reste inchangée."""

    def work(connection):
        draft = _draft(connection, plan_id)
        current = _layers(connection, int(draft["id"]))
        wanted = {int(item["id"]): item for item in layers}
        if draft["kind"] == "general":
            origin = next((int(item["id"]) for item in layers if item.get("origin")), None)
            if origin is not None and origin not in wanted:
                origin = None
            if referentiel_fixe and origin is None:
                raise AtelierError(422, "Un référentiel fixé exige une origine.")
            connection.execute(
                """
                UPDATE atelier.referentiel_spatial
                SET etat = ?, origine_calque_id = ?, updated_at = now()
                WHERE espace_id = ?
                """,
                ("fixe" if referentiel_fixe else "non_fixe", origin if referentiel_fixe else None, draft["espace_id"]),
            )
        connection.execute(
            "DELETE FROM atelier.calage_valide WHERE plan_revision_id = ?",
            (draft["id"],),
        )
        for layer in current:
            if layer["id"] in wanted:
                continue
            connection.execute("DELETE FROM atelier.calque WHERE id = ?", (layer["id"],))
        for layer_id, item in wanted.items():
            if layer_id not in {layer["id"] for layer in current}:
                continue
            crop = item.get("crop")
            connection.execute(
                """
                UPDATE atelier.calque
                SET x = ?, y = ?, rotation_deg = ?, scale = ?,
                    crop_x = ?, crop_y = ?, crop_w = ?, crop_h = ?,
                    opacity = ?, visible = ?, locked = ?, validated = ?,
                    origin = ?, composante = ?, ancre = ?, nom = ?
                WHERE id = ? AND plan_revision_id = ?
                """,
                (
                    _finie(item["x"]),
                    _finie(item["y"]),
                    _finie(item["rotation"]),
                    _finie(item["scale"]),
                    None if not crop else _finie(crop["x"]),
                    None if not crop else _finie(crop["y"]),
                    None if not crop else _finie(crop["w"]),
                    None if not crop else _finie(crop["h"]),
                    _finie(item.get("opacity", 1)),
                    bool(item.get("visible", True)),
                    bool(item.get("locked", False)),
                    bool(item.get("validated", False)),
                    bool(item.get("origin", False)),
                    item.get("composante"),
                    bool(item.get("ancre", False)),
                    str(item.get("nom") or "Calque"),
                    layer_id,
                    draft["id"],
                ),
            )
        connection.execute(
            "UPDATE atelier.plan_revision SET referentiel_fixe = ? WHERE id = ?",
            (bool(referentiel_fixe), draft["id"]),
        )
        kept = {int(item["id"]) for item in layers}
        for item in calages or []:
            mobile_id = int(item["mobile_id"])
            if mobile_id not in kept:
                continue
            reference_id = item.get("reference_id")
            connection.execute(
                """
                INSERT INTO atelier.calage_valide (
                    plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                    paires, x, y, rotation_deg, scale, rms, created_by
                ) VALUES (?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft["id"],
                    mobile_id,
                    None if reference_id is None else int(reference_id),
                    bool(item.get("reference_plan_general")),
                    json.dumps(item.get("pairs") or []),
                    _finie(item["x"]),
                    _finie(item["y"]),
                    _finie(item["rotation"]),
                    _finie(item["scale"]),
                    _finie(item["rms"]),
                    "restauration",
                ),
            )
        return int(draft["espace_id"])

    return lire(_run(work))


def comptages_historiques() -> dict:
    def work(connection):
        def count(name: str) -> int | None:
            if connection.execute("SELECT to_regclass(?)", (name,)).fetchone()[0] is None:
                return None
            return int(connection.execute(f"SELECT COUNT(*) AS n FROM {name}").fetchone()["n"])

        return {
            "points": count("implantation.point"),
            "restitutions": count("implantation.restitution"),
        }

    return _run(work)


def importer_projet(document: dict, renames: dict, actor: str) -> dict:
    current = document.get("current") if isinstance(document, dict) else None
    if not isinstance(current, dict) or document.get("schema") != "ralab5-implantation":
        raise AtelierError(422, "Format de projet incompatible.")
    assets = current.get("assets") or {}
    plans = current.get("plans") or []
    if not plans or plans[0].get("id") != "general":
        raise AtelierError(422, "Projet incompatible ou incomplet.")
    chosen = dict(renames or {})
    names = []
    for key, asset in assets.items():
        title = str(chosen.get(key) or asset.get("name") or "").strip()
        if not title:
            raise AtelierError(422, "Nom de document manquant.")
        names.append(title.lower())
    if len(names) != len(set(names)):
        raise AtelierError(409, "Deux documents portent le même nom. Renommer avant l'import.", "nom_source")
    layer_names = []
    for layer in (plans[0].get("layers") or []):
        source_key = layer["source"]
        fallback = chosen.get(source_key) or assets[source_key].get("name")
        layer_title = str(chosen.get(layer.get("id")) or layer.get("name") or fallback or "").strip()
        if not layer_title:
            raise AtelierError(422, "Nom de calque manquant.")
        layer_names.append(layer_title.lower())
    if len(layer_names) != len(set(layer_names)):
        raise AtelierError(409, "Deux calques portent le même nom. Renommer avant l'import.", "nom_calque")
    nom = str(current.get("workspaceName") or "Plan libre").strip() or "Plan libre"
    espace_id = creer_libre(nom, actor)["espace"]["id"]
    source_ids = {}

    def attach(connection):
        for key, asset in assets.items():
            raw = str(asset.get("uri") or "")
            if "," not in raw:
                raise AtelierError(422, "Image absente du projet.")
            import base64

            data = base64.b64decode(raw.split(",", 1)[1])
            media = "png"
            if "jpeg" in raw[:40] or "jpg" in raw[:40]:
                media = "jpeg"
            elif "webp" in raw[:40]:
                media = "webp"
            elif "gif" in raw[:40]:
                media = "gif"
            title = str(renames.get(key) or asset.get("name"))
            digest = hashlib.sha256(data).hexdigest()
            path = _store_bytes(digest, data)
            source_ids[key] = int(
                connection.execute(
                    """
                    INSERT INTO atelier.source_image
                        (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (espace_id, title, media, int(asset["w"]), int(asset["h"]), digest, path),
                ).fetchone()["id"]
            )
        general = _one(
            connection,
            "SELECT id FROM atelier.plan WHERE espace_id = ? AND kind = 'general'",
            (espace_id,),
        )
        draft = _draft(connection, int(general["id"]))
        connection.execute("UPDATE atelier.plan SET nom = ? WHERE id = ?", (plans[0].get("name") or nom, general["id"]))
        for index, layer in enumerate(plans[0].get("layers") or []):
            source_id = source_ids[layer["source"]]
            crop = layer.get("crop")
            title = str(chosen.get(layer.get("id")) or layer.get("name") or chosen.get(layer["source"]) or assets[layer["source"]]["name"])
            connection.execute(
                """
                INSERT INTO atelier.calque (
                    plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                    crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated, origin, composante
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft["id"],
                    source_id,
                    index,
                    title,
                    float(layer.get("x") or 0),
                    float(layer.get("y") or 0),
                    float(layer.get("rotation") or 0),
                    float(layer.get("scale") or 1),
                    None if not crop else float(crop["x"]),
                    None if not crop else float(crop["y"]),
                    None if not crop else float(crop["w"]),
                    None if not crop else float(crop["h"]),
                    float(layer.get("opacity") if layer.get("opacity") is not None else 1),
                    bool(layer.get("visible", True)),
                    bool(layer.get("locked")),
                    bool(layer.get("validated")),
                    bool(layer.get("origin")),
                    layer.get("component"),
                ),
            )
        if plans[0].get("fixed") or plans[0].get("revision"):
            connection.execute(
                "UPDATE atelier.plan_revision SET referentiel_fixe = true WHERE id = ?",
                (draft["id"],),
            )
            connection.execute(
                "UPDATE atelier.referentiel_spatial SET etat = 'fixe', updated_at = now() WHERE espace_id = ?",
                (espace_id,),
            )
        return espace_id

    try:
        _run(attach)
    except Exception:
        raise
    return lire(espace_id)
