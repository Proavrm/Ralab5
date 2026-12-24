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


def _actor_display_name(connection, actor: str | None) -> str | None:
    """Nom lisible depuis security.users lorsque disponible ; sinon None (repli e-mail côté UI)."""
    email = str(actor or "").strip()
    if not email:
        return None
    try:
        row = connection.execute(
            "SELECT display_name FROM security.users WHERE lower(email) = lower(?) LIMIT 1",
            (email,),
        ).fetchone()
    except Exception:
        return None
    if row is None:
        return None
    name = str(row["display_name"] or "").strip()
    return name or None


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


def plan_est_archive(connection, plan_id: int) -> bool:
    colonne = connection.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'atelier' AND table_name = 'plan' AND column_name = 'archive'
        """
    ).fetchone()
    if colonne is None:
        return False
    row = connection.execute(
        "SELECT archive FROM atelier.plan WHERE id = ?",
        (int(plan_id),),
    ).fetchone()
    return bool(row and row["archive"])


def exiger_plan_modifiable(connection, plan_id: int) -> None:
    if plan_est_archive(connection, plan_id):
        raise AtelierError(
            409,
            "Plan archivé — lecture seule. Réactiver le plan pour le modifier.",
            "plan_archive",
        )


def _plan_du_calque(connection, calque_id: int) -> int:
    row = _one(
        connection,
        """
        SELECT revision.plan_id
        FROM atelier.calque AS calque
        JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
        WHERE calque.id = ?
        """,
        (int(calque_id),),
    )
    return int(row["plan_id"])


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


def _revision_numero(connection, revision_id) -> int | None:
    if revision_id is None:
        return None
    row = connection.execute(
        "SELECT numero FROM atelier.plan_revision WHERE id = ?",
        (int(revision_id),),
    ).fetchone()
    return None if row is None else int(row["numero"])


def _reference_generale_meta(connection, draft, plan) -> dict | None:
    """État de la référence générale pour un plan spécifique (données réelles uniquement)."""
    if plan is None or plan["kind"] != "specifique" or draft is None:
        return None
    linked_id = draft["plan_general_revision_id"]
    linked = None
    if linked_id is not None:
        linked = connection.execute(
            """
            SELECT revision.id, revision.numero, revision.etat
            FROM atelier.plan_revision AS revision
            WHERE revision.id = ?
            """,
            (int(linked_id),),
        ).fetchone()
    publications = connection.execute(
        """
        SELECT revision.id, revision.numero
        FROM atelier.plan AS plan
        JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
        WHERE plan.espace_id = ? AND plan.kind = 'general' AND revision.etat = 'publiee'
        ORDER BY revision.numero
        """,
        (int(plan["espace_id"]),),
    ).fetchall()
    latest = publications[-1] if publications else None
    revisions = [
        {
            "id": int(item["id"]),
            "numero": int(item["numero"]),
            "derniere": latest is not None and int(item["id"]) == int(latest["id"]),
            "actuelle": linked is not None and int(item["id"]) == int(linked["id"]),
        }
        for item in publications
    ]
    if latest is None and linked is None:
        return {
            "liee_id": None,
            "liee_numero": None,
            "liee_etat": None,
            "derniere_publiee_id": None,
            "derniere_publiee_numero": None,
            "etat": "aucune",
            "revisions": revisions,
        }
    if linked is None or linked["etat"] != "publiee":
        etat = "mise_a_jour_disponible" if latest is not None else "a_mettre_a_jour"
    elif latest is not None and int(latest["id"]) != int(linked["id"]):
        etat = "mise_a_jour_disponible"
    else:
        etat = "a_jour"
    return {
        "liee_id": None if linked is None else int(linked["id"]),
        "liee_numero": None if linked is None else int(linked["numero"]),
        "liee_etat": None if linked is None else linked["etat"],
        "derniere_publiee_id": None if latest is None else int(latest["id"]),
        "derniere_publiee_numero": None if latest is None else int(latest["numero"]),
        "etat": etat,
        "revisions": revisions,
    }


def _ouvrir_espace_cree(connection, kind: str, nom: str, actor: str, affaire_rst_id=None) -> int:
    if kind == "libre":
        espace_id = connection.execute(
            """
            INSERT INTO atelier.espace (kind, nom, created_by)
            VALUES ('libre', ?, ?)
            RETURNING id
            """,
            (nom, actor),
        ).fetchone()["id"]
    else:
        espace_id = connection.execute(
            """
            INSERT INTO atelier.espace (kind, affaire_rst_id, nom, created_by)
            VALUES ('affaire', ?, ?, ?)
            RETURNING id
            """,
            (int(affaire_rst_id), nom, actor),
        ).fetchone()["id"]
    connection.execute(
        "INSERT INTO atelier.referentiel_spatial (espace_id) VALUES (?)",
        (espace_id,),
    )
    plan_id = connection.execute(
        """
        INSERT INTO atelier.plan (espace_id, kind, nom)
        VALUES (?, 'general', 'Plan général')
        RETURNING id
        """,
        (espace_id,),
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


def _normalize_libre_nom(nom: str) -> str:
    return str(nom or "").strip()


def _assert_libre_nom_disponible(connection, nom: str, *, ignore_espace_id: int | None = None) -> str:
    title = _normalize_libre_nom(nom)
    if not title:
        raise AtelierError(422, "Renseigner un nom.")
    params: list = [title.lower()]
    sql = """
        SELECT id, nom FROM atelier.espace
        WHERE kind = 'libre' AND lower(nom) = lower(?)
    """
    if ignore_espace_id is not None:
        sql += " AND id <> ?"
        params.append(int(ignore_espace_id))
    row = connection.execute(sql, tuple(params)).fetchone()
    if row is not None:
        raise AtelierError(
            409,
            f'Un plan nommé "{row["nom"]}" existe déjà. Veuillez choisir un autre nom.',
            "nom_espace",
        )
    return title


def creer_libre(nom: str, actor: str) -> dict:
    def work(connection):
        title = _assert_libre_nom_disponible(connection, nom)
        return _ouvrir_espace_cree(connection, "libre", title, actor)

    return lire(_run(work))


def creer_affaire(affaire_rst_id: int, nom: str, actor: str) -> dict:
    """Ouvre l'espace métier de l'affaire, ou le crée s'il n'existe pas encore."""

    def work(connection):
        affaire = connection.execute(
            """
            SELECT id, reference, chantier
            FROM core.affaires_rst
            WHERE id = ?
            """,
            (int(affaire_rst_id),),
        ).fetchone()
        if affaire is None:
            raise AtelierError(404, "Affaire introuvable.")
        existing = connection.execute(
            "SELECT id FROM atelier.espace WHERE affaire_rst_id = ?",
            (int(affaire_rst_id),),
        ).fetchone()
        if existing:
            return int(existing["id"])
        reference = str(affaire["reference"] or "").strip()
        chantier = str(affaire["chantier"] or "").strip()
        label = str(nom or "").strip()
        if not label:
            label = f"{reference} · {chantier}".strip(" ·") if reference or chantier else f"Affaire {int(affaire_rst_id)}"
        return _ouvrir_espace_cree(connection, "affaire", label, actor, affaire_rst_id=int(affaire_rst_id))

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
            SELECT id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin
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
                SELECT id, numero, plan_general_revision_id, referentiel_fixe,
                       description, created_at, created_by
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
                    "archive": bool(plan["archive"]) if "archive" in plan.keys() else False,
                    "archived_at": (
                        plan["archived_at"].isoformat()
                        if "archived_at" in plan.keys() and hasattr(plan["archived_at"], "isoformat")
                        else (str(plan["archived_at"]) if "archived_at" in plan.keys() and plan["archived_at"] else None)
                    ),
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
                            "plan_general_numero": _revision_numero(connection, item["plan_general_revision_id"]),
                            "description": str(item["description"] or ""),
                            "created_at": (
                                item["created_at"].isoformat()
                                if hasattr(item["created_at"], "isoformat")
                                else (str(item["created_at"]) if item["created_at"] else None)
                            ),
                            "created_by": item["created_by"],
                            "referentiel_fixe": bool(item["referentiel_fixe"]),
                            "derniere": index == len(publications) - 1,
                        }
                        for index, item in enumerate(publications)
                    ],
                    "reference_generale": _reference_generale_meta(connection, draft, plan),
                }
            )
        return {
            "espace": {
                "id": int(espace["id"]),
                "kind": espace["kind"],
                "nom": espace["nom"],
                "affaire_rst_id": None if espace["affaire_rst_id"] is None else int(espace["affaire_rst_id"]),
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
                    **_source_representation_meta(item),
                }
                for item in sources
            ],
            "plans": payload,
        }

    document = _run(work)
    from app.services.atelier_spatial import attacher_lecture

    return attacher_lecture(document)


def enregistrer_sous(espace_id: int, nom: str, actor: str) -> dict:
    """Nouvel atelier : mêmes fichiers, nouvelles identités et transformations copiées."""

    def work(connection):
        origin = _one(connection, "SELECT kind FROM atelier.espace WHERE id = ?", (int(espace_id),))
        if origin["kind"] != "libre":
            raise AtelierError(422, "Enregistrer sous concerne l'implantation libre.")
        title = _assert_libre_nom_disponible(connection, nom)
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
    """Catalogue des espaces atelier. Les plans libres vivent déjà dans PostgreSQL (schéma atelier)."""

    def work(connection):
        rows = connection.execute(
            """
            SELECT
                espace.id,
                espace.kind,
                espace.nom,
                espace.affaire_rst_id,
                espace.created_at,
                espace.created_by,
                espace.write_version,
                (
                    SELECT COUNT(*)
                    FROM atelier.plan AS plan
                    JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
                    JOIN atelier.calque AS calque ON calque.plan_revision_id = revision.id
                    WHERE plan.espace_id = espace.id AND revision.etat = 'brouillon'
                ) AS calques,
                (
                    SELECT MAX(revision.created_at)
                    FROM atelier.plan AS plan
                    JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
                    WHERE plan.espace_id = espace.id
                ) AS derniere_activite
            FROM atelier.espace AS espace
            ORDER BY COALESCE(
                (
                    SELECT MAX(revision.created_at)
                    FROM atelier.plan AS plan
                    JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
                    WHERE plan.espace_id = espace.id
                ),
                espace.created_at
            ) DESC, espace.id DESC
            """
        ).fetchall()
        payload = []
        for row in rows:
            created = row["created_at"]
            activity = row["derniere_activite"] or created
            payload.append(
                {
                    "id": int(row["id"]),
                    "kind": row["kind"],
                    "nom": row["nom"],
                    "affaire_rst_id": None if row["affaire_rst_id"] is None else int(row["affaire_rst_id"]),
                    "created_at": created.isoformat() if hasattr(created, "isoformat") else (str(created) if created else None),
                    "updated_at": activity.isoformat() if hasattr(activity, "isoformat") else (str(activity) if activity else None),
                    "created_by": row["created_by"],
                    "created_by_name": _actor_display_name(connection, row["created_by"]),
                    "calques": int(row["calques"] or 0),
                    "write_version": int(row["write_version"] or 1),
                }
            )
        return payload

    return _run(work)


def _store_bytes(digest: str, data: bytes) -> str:
    folder = _STORAGE / digest[:2]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / digest
    if not path.exists():
        path.write_bytes(data)
    return str(path.relative_to(_STORAGE.parent.parent))


def importer_source_plan_affaire(espace_id: int, stored_path: str, nom: str = "") -> dict:
    """Attache une image Plans de l'affaire comme source atelier, sans recopier le fichier si l'empreinte existe."""
    from io import BytesIO

    from PIL import Image

    from app.services.demande_document_storage_service import _resolve_document_file

    path_text = str(stored_path or "").strip()
    if not path_text:
        raise AtelierError(422, "Chemin du plan manquant.")

    def work(connection):
        espace = _one(connection, "SELECT affaire_rst_id FROM atelier.espace WHERE id = ?", (int(espace_id),))
        if espace["affaire_rst_id"] is None:
            raise AtelierError(422, "Seuls les ateliers métier attachent les plans de l'affaire.")
        affaire = connection.execute(
            "SELECT reference FROM core.affaires_rst WHERE id = ?",
            (int(espace["affaire_rst_id"]),),
        ).fetchone()
        if affaire is None:
            raise AtelierError(404, "Affaire introuvable.")
        try:
            path = _resolve_document_file(path_text, affaire["reference"])
        except ValueError as exc:
            raise AtelierError(422, str(exc)) from exc
        except FileNotFoundError as exc:
            raise AtelierError(404, "Fichier introuvable.") from exc
        data = path.read_bytes()
        try:
            image = Image.open(BytesIO(data))
            image.load()
            largeur, hauteur = image.size
            fmt = (image.format or "").lower()
        except Exception as exc:
            raise AtelierError(422, "Image illisible.") from exc
        media = {"png": "png", "jpeg": "jpeg", "jpg": "jpeg", "webp": "webp", "gif": "gif"}.get(fmt)
        if media is None:
            raise AtelierError(422, "Image PNG, JPEG, WEBP ou GIF requise.")
        title = str(nom or path.name or "").strip()
        if not title:
            raise AtelierError(422, "Renseigner le nom du document.")
        return data, media, int(largeur), int(hauteur), title

    payload = _run(work)
    return importer_source(espace_id, payload[4], payload[0], payload[1], payload[2], payload[3])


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
        # Cadrage initial cohérent avec le Plan général (vue indépendante ensuite).
        user = utilisateur_courant()
        general_plan = connection.execute(
            "SELECT id FROM atelier.plan WHERE espace_id = ? AND kind = 'general'",
            (int(espace_id),),
        ).fetchone()
        source_vue = None
        if general_plan is not None:
            source_vue = connection.execute(
                "SELECT * FROM atelier.vue_travail WHERE plan_id = ? AND utilisateur = ?",
                (int(general_plan["id"]), user),
            ).fetchone()
            if source_vue is None:
                source_vue = connection.execute(
                    "SELECT * FROM atelier.vue_travail WHERE plan_id = ? ORDER BY updated_at DESC NULLS LAST LIMIT 1",
                    (int(general_plan["id"]),),
                ).fetchone()
        if source_vue is not None:
            connection.execute(
                """
                INSERT INTO atelier.vue_travail (plan_id, utilisateur, zoom, centre_x, centre_y, rotation_deg)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    plan_id,
                    user,
                    float(source_vue["zoom"] or 1),
                    float(source_vue["centre_x"] or 0),
                    float(source_vue["centre_y"] or 0),
                    float(source_vue["rotation_deg"] or 0),
                ),
            )
        else:
            connection.execute(
                "INSERT INTO atelier.vue_travail (plan_id, utilisateur) VALUES (?, ?)",
                (plan_id, user),
            )
        return int(espace_id)

    return lire(_run(work))


def ajouter_calque(plan_id: int, source_id: int, nom: str) -> dict:
    title = str(nom or "").strip()
    if not title:
        raise AtelierError(422, "Renseigner le nom du calque.")

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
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
        exiger_plan_modifiable(connection, int(row["plan_id"]))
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
        exiger_plan_modifiable(connection, _plan_du_calque(connection, calque_id))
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
        exiger_plan_modifiable(connection, _plan_du_calque(connection, calque_id))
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
        exiger_plan_modifiable(connection, _plan_du_calque(connection, calque_id))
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
        exiger_plan_modifiable(connection, plan_id)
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
        updated = layers
        for key, value in (("x", result["x"]), ("y", result["y"]), ("rotation", result["rotation"]), ("scale", result["scale"])):
            updated = transform_group(updated, int(mobile_id), key, float(value))
        by_id = {int(item["id"]): item for item in updated}
        member_ids = {int(mobile_id)}
        if mobile.get("composante"):
            member_ids |= {
                int(item["id"])
                for item in layers
                if item.get("composante") == mobile.get("composante")
            }
        for member_id in member_ids:
            member = by_id[member_id]
            connection.execute(
                """
                UPDATE atelier.calque
                SET x = ?, y = ?, rotation_deg = ?, scale = ?,
                    validated = true, locked = true, composante = ?, ancre = ?
                WHERE id = ?
                """,
                (
                    float(member["x"]),
                    float(member["y"]),
                    float(member["rotation"]),
                    float(member["scale"]),
                    component,
                    anchored,
                    member_id,
                ),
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


def supprimer_calage(plan_id: int, calque_id: int) -> dict:
    """Retire la liaison spatiale d'un calque sans supprimer le document source."""

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
        if draft["kind"] == "general" and draft["referentiel_fixe"]:
            raise AtelierError(422, "Le référentiel fixé protège les calages. Opération explicite requise.")
        layers = _layers(connection, int(draft["id"]))
        target = next((layer for layer in layers if layer["id"] == int(calque_id)), None)
        if target is None:
            raise AtelierError(404, "Calque introuvable.")
        members = [layer for layer in layers if target["composante"] and layer["composante"] == target["composante"]]
        if not members:
            members = [target]
        for member in members:
            connection.execute(
                """
                UPDATE atelier.calque
                SET validated = false, locked = false, origin = false, composante = NULL, ancre = false
                WHERE id = ?
                """,
                (member["id"],),
            )
            connection.execute(
                """
                DELETE FROM atelier.calage_valide
                WHERE plan_revision_id = ? AND calque_mobile_id = ?
                """,
                (draft["id"], member["id"]),
            )
        return int(draft["espace_id"])

    return lire(_run(work))


def reinitialiser_transformation(calque_id: int) -> dict:
    def work(connection):
        row = _one(
            connection,
            """
            SELECT calque.*, plan.kind, revision.referentiel_fixe, revision.plan_id, plan.espace_id
            FROM atelier.calque AS calque
            JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            WHERE calque.id = ?
            """,
            (int(calque_id),),
        )
        exiger_plan_modifiable(connection, int(row["plan_id"]))
        if row["referentiel_fixe"] and row["kind"] == "general":
            raise AtelierError(422, "La transformation est protégée par le référentiel fixé.")
        if row["validated"] and row["kind"] == "general" and row["referentiel_fixe"]:
            raise AtelierError(422, "La transformation est protégée.")
        if row["ancre"] or (row["validated"] and row["kind"] != "general"):
            raise AtelierError(422, "La transformation validée est protégée.")
        connection.execute(
            """
            UPDATE atelier.calque
            SET x = 0, y = 0, rotation_deg = 0, scale = 1,
                validated = false, locked = false, origin = false, composante = NULL, ancre = false
            WHERE id = ?
            """,
            (int(calque_id),),
        )
        connection.execute(
            "DELETE FROM atelier.calage_valide WHERE plan_revision_id = ? AND calque_mobile_id = ?",
            (row["plan_revision_id"], int(calque_id)),
        )
        return int(row["espace_id"])

    return lire(_run(work))


def fixer(plan_id: int, actor: str) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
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
        exiger_plan_modifiable(connection, plan_id)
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
                    "SELECT id, etat FROM atelier.plan_revision WHERE id = ?",
                    (int(link),),
                ).fetchone()
            latest = connection.execute(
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
            if target is None or target["etat"] != "publiee":
                if latest is not None:
                    raise AtelierError(
                        422,
                        "Une révision générale publiée est disponible. Récupérer la référence liée avant de publier le plan spécifique.",
                        "reference_a_mettre_a_jour",
                    )
                raise AtelierError(422, "Le plan spécifique publié exige une révision générale publiée.")
            if latest is not None and int(latest["id"]) != int(target["id"]):
                raise AtelierError(
                    422,
                    "Une révision générale plus récente est disponible. Récupérer la référence liée avant de publier.",
                    "reference_a_mettre_a_jour",
                )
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
        from app.services.atelier_spatial import ecrire_snapshot

        ecrire_snapshot(connection, int(plan_id), int(published_id))
        return int(draft["espace_id"])

    return lire(_run(work))


def recuperer_general(plan_id: int, confirm: bool) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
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
        exiger_plan_modifiable(connection, plan_id)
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
        exiger_plan_modifiable(connection, plan_id)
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


def _storage_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _absolute_storage(relative: str) -> Path:
    root = _storage_root()
    path = (root / relative).resolve()
    if root.resolve() not in path.parents and path != root.resolve():
        raise AtelierError(404, "Fichier introuvable.")
    return path


def _pref_path(digest: str) -> Path:
    folder = _storage_root() / "storage" / "atelier" / "prefs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{digest}.json"


def _read_pref(digest: str) -> dict:
    path = _pref_path(digest)
    if not path.is_file():
        return {"niveau": 100}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"niveau": 100}


def _write_pref(digest: str, payload: dict) -> None:
    _pref_path(digest).write_text(json.dumps(payload), encoding="utf-8")


def _derivative_path(digest: str, niveau: int) -> Path:
    folder = _storage_root() / "storage" / "atelier" / "derivatives" / digest[:2]
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{digest}_{int(niveau)}.webp"


def _source_representation_meta(row) -> dict:
    digest = row["empreinte_sha256"]
    relative = row["stockage_chemin"]
    try:
        original = _absolute_storage(relative)
        octets = original.stat().st_size if original.is_file() else None
    except Exception:
        octets = None
    pref = _read_pref(digest)
    niveau = int(pref.get("niveau") or 100)
    if niveau not in {100, 75, 50, 25}:
        niveau = 100
    largeur = int(row["largeur_native"])
    hauteur = int(row["hauteur_native"])
    work_w = max(1, int(round(largeur * niveau / 100)))
    work_h = max(1, int(round(hauteur * niveau / 100)))
    octets_opt = None
    if niveau < 100:
        derived = _derivative_path(digest, niveau)
        if derived.is_file():
            octets_opt = derived.stat().st_size
    return {
        "octets": octets,
        "representation": {
            "niveau": niveau,
            "largeur": work_w if niveau < 100 else largeur,
            "hauteur": work_h if niveau < 100 else hauteur,
            "octets": octets_opt,
        },
    }


def _ensure_derivative(original: Path, digest: str, niveau: int, largeur: int, hauteur: int) -> Path:
    target = _derivative_path(digest, niveau)
    if target.is_file():
        return target
    from PIL import Image

    image = Image.open(original)
    image.load()
    size = (
        max(1, int(round(largeur * niveau / 100))),
        max(1, int(round(hauteur * niveau / 100))),
    )
    resized = image.convert("RGBA") if image.mode in {"P", "RGBA"} else image.convert("RGB")
    resized = resized.resize(size, Image.Resampling.LANCZOS)
    resized.save(target, format="WEBP", quality=82, method=4)
    return target


def chemin_source(source_id: int, niveau: int | None = None) -> Path:
    def work(connection):
        return _one(
            connection,
            """
            SELECT stockage_chemin, empreinte_sha256, largeur_native, hauteur_native
            FROM atelier.source_image WHERE id = ?
            """,
            (int(source_id),),
        )

    row = _run(work)
    original = _absolute_storage(row["stockage_chemin"])
    if not original.is_file():
        raise AtelierError(404, "Fichier introuvable.")
    preferred = int(niveau) if niveau is not None else int(_read_pref(row["empreinte_sha256"]).get("niveau") or 100)
    if preferred not in {100, 75, 50, 25}:
        preferred = 100
    if preferred == 100:
        return original
    return _ensure_derivative(
        original,
        row["empreinte_sha256"],
        preferred,
        int(row["largeur_native"]),
        int(row["hauteur_native"]),
    )


def definir_representation(source_id: int, niveau: int) -> dict:
    level = int(niveau)
    if level not in {100, 75, 50, 25}:
        raise AtelierError(422, "Niveau d'optimisation invalide.")

    def work(connection):
        row = _one(
            connection,
            """
            SELECT id, espace_id, empreinte_sha256, stockage_chemin, largeur_native, hauteur_native
            FROM atelier.source_image WHERE id = ?
            """,
            (int(source_id),),
        )
        original = _absolute_storage(row["stockage_chemin"])
        if not original.is_file():
            raise AtelierError(404, "Fichier introuvable.")
        if level < 100:
            _ensure_derivative(
                original,
                row["empreinte_sha256"],
                level,
                int(row["largeur_native"]),
                int(row["hauteur_native"]),
            )
        _write_pref(row["empreinte_sha256"], {"niveau": level})
        return int(row["espace_id"])

    return lire(_run(work))


def restaurer_brouillon(plan_id: int, referentiel_fixe: bool, layers: list[dict], calages: list[dict] | None = None) -> dict:
    """Rétablit le brouillon. Une révision publiée reste inchangée."""

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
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
                SET ordre = ?, x = ?, y = ?, rotation_deg = ?, scale = ?,
                    crop_x = ?, crop_y = ?, crop_w = ?, crop_h = ?,
                    opacity = ?, visible = ?, locked = ?, validated = ?,
                    origin = ?, composante = ?, ancre = ?, nom = ?
                WHERE id = ? AND plan_revision_id = ?
                """,
                (
                    int(item.get("ordre", 0)),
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
    """Import JSON transactionnel : un seul commit, aucun espace orphelin en cas d'échec."""
    import base64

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
    for layer in plans[0].get("layers") or []:
        source_key = layer["source"]
        if source_key not in assets:
            raise AtelierError(422, f"Document source manquant pour le calque « {layer.get('name') or source_key} ».")
        fallback = chosen.get(source_key) or assets[source_key].get("name")
        layer_title = str(chosen.get(layer.get("id")) or layer.get("name") or fallback or "").strip()
        if not layer_title:
            raise AtelierError(422, "Nom de calque manquant.")
        layer_names.append(layer_title.lower())
    if len(layer_names) != len(set(layer_names)):
        raise AtelierError(409, "Deux calques portent le même nom. Renommer avant l'import.", "nom_calque")

    def work(connection):
        title = _assert_libre_nom_disponible(connection, current.get("workspaceName") or "Plan libre")
        espace_id = _ouvrir_espace_cree(connection, "libre", title, actor)
        source_ids: dict[str, int] = {}
        digests: dict[str, str] = {}
        for key, asset in assets.items():
            raw = str(asset.get("uri") or "")
            if "," not in raw:
                raise AtelierError(422, "Image absente du projet.")
            try:
                data = base64.b64decode(raw.split(",", 1)[1], validate=False)
            except Exception as exc:
                raise AtelierError(422, "Image du projet illisible.") from exc
            media = "png"
            header = raw[:48].lower()
            if "jpeg" in header or "jpg" in header:
                media = "jpeg"
            elif "webp" in header:
                media = "webp"
            elif "gif" in header:
                media = "gif"
            source_title = str(chosen.get(key) or asset.get("name") or "").strip()
            digest = hashlib.sha256(data).hexdigest()
            digests[key] = digest
            path = _store_bytes(digest, data)
            source_ids[key] = int(
                connection.execute(
                    """
                    INSERT INTO atelier.source_image
                        (espace_id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        espace_id,
                        source_title,
                        media,
                        int(asset["w"]),
                        int(asset["h"]),
                        digest,
                        path,
                    ),
                ).fetchone()["id"]
            )
            niveau = int(asset.get("representation") or asset.get("niveau") or 100)
            if niveau in {75, 50, 25}:
                original = _absolute_storage(path)
                _ensure_derivative(original, digest, niveau, int(asset["w"]), int(asset["h"]))
                _write_pref(digest, {"niveau": niveau})
            else:
                _write_pref(digest, {"niveau": 100})
        general = _one(
            connection,
            "SELECT id FROM atelier.plan WHERE espace_id = ? AND kind = 'general'",
            (espace_id,),
        )
        draft = _draft(connection, int(general["id"]))
        # Conserver le nom métier du plan général interne ; le nom utilisateur reste sur l'espace.
        plan_label = str(plans[0].get("name") or "Plan général").strip() or "Plan général"
        connection.execute("UPDATE atelier.plan SET nom = ? WHERE id = ?", (plan_label, general["id"]))
        layer_ids: dict[str, int] = {}
        inserted = []
        for index, layer in enumerate(plans[0].get("layers") or []):
            source_id = source_ids[layer["source"]]
            crop = layer.get("crop")
            layer_title = str(
                chosen.get(layer.get("id"))
                or layer.get("name")
                or chosen.get(layer["source"])
                or assets[layer["source"]]["name"]
            ).strip()
            new_id = int(
                connection.execute(
                    """
                    INSERT INTO atelier.calque (
                        plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                        crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                        origin, composante, ancre, reprise
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        draft["id"],
                        source_id,
                        index,
                        layer_title,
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
                        layer.get("component") or layer.get("composante"),
                        bool(layer.get("ancre")),
                        bool(layer.get("reprise")),
                    ),
                ).fetchone()["id"]
            )
            if layer.get("id") is not None:
                layer_ids[str(layer["id"])] = new_id
            layer_ids[f"idx:{index}"] = new_id
            inserted.append({"id": new_id, "origin": bool(layer.get("origin")), "validated": bool(layer.get("validated"))})
        for item in plans[0].get("calages") or []:
            mobile_key = str(item.get("mobile_id") or item.get("mobile") or "")
            reference_key = item.get("reference_id")
            if reference_key is not None:
                reference_key = str(reference_key)
            mobile = layer_ids.get(mobile_key) or layer_ids.get(f"l{mobile_key}")
            if mobile is None and str(item.get("mobile_index", "")) != "":
                mobile = layer_ids.get(f"idx:{int(item['mobile_index'])}")
            if mobile is None:
                continue
            reference = None
            if reference_key not in (None, "", "reference"):
                reference = layer_ids.get(reference_key) or layer_ids.get(f"l{reference_key}")
            connection.execute(
                """
                INSERT INTO atelier.calage_valide (
                    plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                    paires, x, y, rotation_deg, scale, rms, created_by
                ) VALUES (?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft["id"],
                    mobile,
                    reference,
                    bool(item.get("reference_plan_general")),
                    json.dumps(item.get("pairs") or []),
                    float(item.get("x") or 0),
                    float(item.get("y") or 0),
                    float(item.get("rotation") or 0),
                    float(item.get("scale") or 1),
                    float(item.get("rms") or 0),
                    actor,
                ),
            )
        fixed = bool(plans[0].get("fixed") or plans[0].get("revision") or plans[0].get("referentiel_fixe"))
        if fixed:
            origin = next((row["id"] for row in inserted if row["origin"]), None)
            if origin is None:
                origin = next((row["id"] for row in inserted if row["validated"]), None)
            if origin is None and inserted:
                origin = inserted[0]["id"]
                connection.execute(
                    "UPDATE atelier.calque SET origin = true, validated = true, locked = true WHERE id = ?",
                    (origin,),
                )
            if origin is None:
                raise AtelierError(422, "Un référentiel fixé exige une origine.")
            connection.execute(
                "UPDATE atelier.plan_revision SET referentiel_fixe = true WHERE id = ?",
                (draft["id"],),
            )
            connection.execute(
                """
                UPDATE atelier.referentiel_spatial
                SET etat = 'fixe', origine_calque_id = ?, updated_at = now()
                WHERE espace_id = ?
                """,
                (origin, espace_id),
            )
        vue = plans[0].get("vue") or current.get("vue")
        if isinstance(vue, dict):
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
                (
                    int(general["id"]),
                    utilisateur_courant(),
                    float(vue.get("zoom") or 1),
                    float(vue.get("cx") or 0),
                    float(vue.get("cy") or 0),
                    float(vue.get("rotation") or 0),
                ),
            )
        return int(espace_id)

    try:
        return lire(_run(work))
    except AtelierError:
        raise
    except Exception as exc:
        message = str(exc)
        if "referentiel_origine" in message:
            raise AtelierError(
                422,
                "Import impossible : le référentiel fixé exige une origine. Corrigez le fichier ou réexportez depuis RaLab.",
            ) from exc
        raise AtelierError(500, f"Importation impossible : {message}") from exc



def lire_publication(plan_id: int, revision_id: int) -> dict:
    """Consultation en lecture seule d'une révision publiée — ne remplace pas le brouillon."""

    def work(connection):
        revision = _one(
            connection,
            """
            SELECT revision.*, plan.nom AS plan_nom, plan.kind, plan.espace_id
            FROM atelier.plan_revision AS revision
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            WHERE revision.id = ? AND revision.plan_id = ? AND revision.etat = 'publiee'
            """,
            (int(revision_id), int(plan_id)),
        )
        from app.services.atelier_spatial import collections_historiques

        linked_id = revision["plan_general_revision_id"]
        reference = _layers(connection, int(linked_id)) if linked_id else []
        return {
            "id": int(revision["id"]),
            "plan_id": int(plan_id),
            "plan_nom": revision["plan_nom"],
            "kind": revision["kind"],
            "numero": int(revision["numero"]),
            "description": str(revision["description"] or ""),
            "created_at": (
                revision["created_at"].isoformat()
                if hasattr(revision["created_at"], "isoformat")
                else (str(revision["created_at"]) if revision["created_at"] else None)
            ),
            "created_by": revision["created_by"],
            "created_by_name": _actor_display_name(connection, revision["created_by"]),
            "referentiel_fixe": bool(revision["referentiel_fixe"]),
            "plan_general_revision_id": linked_id,
            "plan_general_numero": _revision_numero(connection, linked_id),
            "calques": _layers(connection, int(revision["id"])),
            "calages": _calages(connection, int(revision["id"])),
            "reference": reference,
            "ref_visible": True,
            "ref_opacite": 1.0,
            "lecture_seule": True,
            "spatial": collections_historiques(connection, int(revision["id"])),
        }

    return _run(work)


def restaurer_publication(plan_id: int, revision_id: int, confirm: bool, actor: str, write_version=None) -> dict:
    """Recopie une révision publiée dans le brouillon. La publication originale reste intacte."""
    if not confirm:
        raise AtelierError(422, "Confirmer la restauration dans le brouillon.")

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
        from app.services.atelier_spatial import controler_write_version, schema_b2_present

        if schema_b2_present(connection):
            controler_write_version(connection, int(draft["espace_id"]), write_version)
        published = _one(
            connection,
            """
            SELECT id, numero FROM atelier.plan_revision
            WHERE id = ? AND plan_id = ? AND etat = 'publiee'
            """,
            (int(revision_id), int(plan_id)),
        )
        source_layers = _layers(connection, int(published["id"]))
        source_calages = _calages(connection, int(published["id"]))
        if draft["kind"] == "general":
            # L'origine du référentiel pointe le calque brouillon : la détacher avant de le remplacer.
            connection.execute(
                """
                UPDATE atelier.referentiel_spatial
                SET etat = 'non_fixe', origine_calque_id = NULL, updated_at = now()
                WHERE espace_id = ?
                """,
                (draft["espace_id"],),
            )
        connection.execute("DELETE FROM atelier.calage_valide WHERE plan_revision_id = ?", (draft["id"],))
        connection.execute("DELETE FROM atelier.calque WHERE plan_revision_id = ?", (draft["id"],))
        id_map = {}
        for layer in source_layers:
            crop = layer.get("crop") or {}
            new_id = int(
                connection.execute(
                    """
                    INSERT INTO atelier.calque (
                        plan_revision_id, source_id, ordre, nom, x, y, rotation_deg, scale,
                        crop_x, crop_y, crop_w, crop_h, opacity, visible, locked, validated,
                        origin, composante, ancre, reprise
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        draft["id"],
                        layer["source_id"],
                        layer["ordre"],
                        layer["nom"],
                        layer["x"],
                        layer["y"],
                        layer["rotation"],
                        layer["scale"],
                        None if layer.get("crop") is None else crop.get("x"),
                        None if layer.get("crop") is None else crop.get("y"),
                        None if layer.get("crop") is None else crop.get("w"),
                        None if layer.get("crop") is None else crop.get("h"),
                        layer["opacity"],
                        layer["visible"],
                        layer["locked"],
                        layer["validated"],
                        layer["origin"],
                        layer.get("composante"),
                        layer.get("ancre"),
                        layer.get("reprise"),
                    ),
                ).fetchone()["id"]
            )
            id_map[int(layer["id"])] = new_id
        for item in source_calages:
            mobile = id_map.get(int(item["mobile_id"]))
            if mobile is None:
                continue
            reference = None if item.get("reference_id") is None else id_map.get(int(item["reference_id"]))
            connection.execute(
                """
                INSERT INTO atelier.calage_valide (
                    plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                    paires, x, y, rotation_deg, scale, rms, created_by
                ) VALUES (?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draft["id"],
                    mobile,
                    reference,
                    bool(item.get("reference_plan_general")),
                    json.dumps(item.get("pairs") or []),
                    item["x"],
                    item["y"],
                    item["rotation"],
                    item["scale"],
                    item["rms"],
                    actor,
                ),
            )
        pub_meta = connection.execute(
            "SELECT plan_general_revision_id, referentiel_fixe, ref_visible, ref_opacite FROM atelier.plan_revision WHERE id = ?",
            (int(published["id"]),),
        ).fetchone()
        if pub_meta is not None:
            connection.execute(
                """
                UPDATE atelier.plan_revision
                SET plan_general_revision_id = ?, referentiel_fixe = ?, ref_visible = ?, ref_opacite = ?
                WHERE id = ?
                """,
                (
                    pub_meta["plan_general_revision_id"],
                    bool(pub_meta["referentiel_fixe"]),
                    bool(pub_meta["ref_visible"]),
                    float(pub_meta["ref_opacite"]),
                    draft["id"],
                ),
            )
        if draft["kind"] == "general":
            origin_layer = next((layer for layer in source_layers if layer.get("origin")), None)
            if origin_layer is None and source_layers:
                origin_layer = source_layers[0]
            new_origin = None if origin_layer is None else id_map.get(int(origin_layer["id"]))
            fixe = bool(pub_meta["referentiel_fixe"]) if pub_meta is not None else False
            if fixe and new_origin is None:
                raise AtelierError(422, "Un référentiel fixé exige une origine.")
            connection.execute(
                """
                UPDATE atelier.referentiel_spatial
                SET etat = ?, origine_calque_id = ?, updated_at = now()
                WHERE espace_id = ?
                """,
                ("fixe" if fixe else "non_fixe", new_origin if fixe else None, draft["espace_id"]),
            )
        from app.services.atelier_spatial import restaurer_points_plan

        analyse = restaurer_points_plan(connection, int(plan_id), int(published["id"]), actor)
        restaure = _layers(connection, int(draft["id"]))
        if [_geometrie_calque(layer) for layer in restaure] != [_geometrie_calque(layer) for layer in source_layers]:
            raise AtelierError(500, "Le brouillon restauré ne correspond pas aux calques de la publication.")
        if len(_calages(connection, int(draft["id"]))) != len(source_calages):
            raise AtelierError(500, "Le brouillon restauré ne correspond pas aux calages de la publication.")
        if not schema_b2_present(connection):
            connection.execute(
                "UPDATE atelier.espace SET write_version = write_version + 1 WHERE id = ?",
                (draft["espace_id"],),
            )
        analyse["revision_id"] = int(published["id"])
        analyse["numero"] = int(published["numero"])
        return int(draft["espace_id"]), analyse

    espace_id, analyse = _run(work)
    document = lire(espace_id)
    document["restauration"] = analyse
    plan = next(item for item in document["plans"] if int(item["id"]) == int(plan_id))
    if [_geometrie_calque(layer) for layer in plan["brouillon"]["calques"]] != [
        _geometrie_calque(layer) for layer in lire_publication(plan_id, revision_id)["calques"]
    ]:
        raise AtelierError(500, "Le brouillon relu ne correspond pas à la publication restaurée.")
    return document


def previsualiser_restauration(plan_id: int, revision_id: int, write_version=None) -> dict:
    def work(connection):
        published = _one(
            connection,
            """
            SELECT id, numero FROM atelier.plan_revision
            WHERE id = ? AND plan_id = ? AND etat = 'publiee'
            """,
            (int(revision_id), int(plan_id)),
        )
        from app.services.atelier_spatial import analyser_restauration_spatiale

        analyse = analyser_restauration_spatiale(connection, int(plan_id), int(published["id"]))
        analyse["revision_id"] = int(published["id"])
        analyse["numero"] = int(published["numero"])
        plan = _one(connection, "SELECT espace_id FROM atelier.plan WHERE id = ?", (int(plan_id),))
        version = connection.execute(
            "SELECT write_version FROM atelier.espace WHERE id = ?",
            (int(plan["espace_id"]),),
        ).fetchone()
        actuelle = int(version["write_version"])
        from app.services.atelier_spatial import schema_b2_present

        if schema_b2_present(connection):
            if write_version is None:
                raise AtelierError(422, "Version d'écriture attendue absente.", "write_version")
            try:
                attendue = int(write_version)
            except (TypeError, ValueError) as exc:
                raise AtelierError(422, "Version d'écriture attendue invalide.", "write_version") from exc
            if attendue != actuelle:
                raise AtelierError(
                    409,
                    "Conflit d'écriture : les données ont changé. Recharger sans fusion automatique.",
                    "conflit_write_version",
                )
        analyse["write_version"] = actuelle
        return analyse

    return _run(work)


def definir_niveau_sources(source_ids: list[int], niveau: int) -> dict:
    """Optimise plusieurs sources du même espace (calques sélectionnés / plan)."""
    level = int(niveau)
    if level not in {100, 75, 50, 25}:
        raise AtelierError(422, "Niveau d'optimisation invalide.")
    ids = [int(item) for item in source_ids or []]
    if not ids:
        raise AtelierError(422, "Aucun document à optimiser.")
    espace_id = None
    for source_id in ids:
        doc = definir_representation(source_id, level)
        espace_id = doc["espace"]["id"]
    return lire(int(espace_id))


def exporter_projet(espace_id: int) -> dict:
    """Export JSON d'un espace libre (format ralab5-implantation).

    Une seule transaction : pas d'appel `lire()` ni de `chemin_source` par document
    (chacun ouvrait une connexion supplémentaire). Les originaux sont lus une fois.
    """
    import base64

    def work(connection):
        espace = _one(
            connection,
            "SELECT id, kind, nom FROM atelier.espace WHERE id = ?",
            (int(espace_id),),
        )
        if espace["kind"] != "libre":
            raise AtelierError(422, "L'exportation JSON concerne l'implantation libre.")
        plan = connection.execute(
            "SELECT id, nom FROM atelier.plan WHERE espace_id = ? ORDER BY kind, id",
            (int(espace_id),),
        ).fetchone()
        if plan is None:
            raise AtelierError(422, "Plan libre vide.")
        draft = connection.execute(
            """
            SELECT id, referentiel_fixe FROM atelier.plan_revision
            WHERE plan_id = ? AND etat = 'brouillon'
            """,
            (int(plan["id"]),),
        ).fetchone()
        if draft is None:
            raise AtelierError(422, "Plan libre vide.")
        vue = connection.execute(
            "SELECT zoom, centre_x, centre_y, rotation_deg FROM atelier.vue_travail WHERE plan_id = ? AND utilisateur = ?",
            (int(plan["id"]), utilisateur_courant()),
        ).fetchone()
        vue_payload = {
            "zoom": float(vue["zoom"]) if vue else 1,
            "cx": float(vue["centre_x"]) if vue else 0,
            "cy": float(vue["centre_y"]) if vue else 0,
            "rotation": float(vue["rotation_deg"]) if vue else 0,
        }
        sources = connection.execute(
            """
            SELECT id, nom, media_type, largeur_native, hauteur_native, empreinte_sha256, stockage_chemin
            FROM atelier.source_image WHERE espace_id = ? ORDER BY id
            """,
            (int(espace_id),),
        ).fetchall()
        assets = {}
        for source in sources:
            original = _absolute_storage(source["stockage_chemin"])
            if not original.is_file():
                raise AtelierError(404, "Fichier introuvable.")
            raw = original.read_bytes()
            media = source["media_type"] or "png"
            mime = "image/jpeg" if media == "jpeg" else f"image/{media}"
            niveau = int(_read_pref(source["empreinte_sha256"]).get("niveau") or 100)
            if niveau not in {100, 75, 50, 25}:
                niveau = 100
            assets[f"s{source['id']}"] = {
                "name": source["nom"],
                "w": int(source["largeur_native"]),
                "h": int(source["hauteur_native"]),
                "representation": niveau,
                "uri": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}",
            }
        layers = []
        for layer in _layers(connection, int(draft["id"])):
            entry = {
                "id": f"l{layer['id']}",
                "name": layer["nom"],
                "source": f"s{layer['source_id']}",
                "x": layer["x"],
                "y": layer["y"],
                "rotation": layer["rotation"],
                "scale": layer["scale"],
                "opacity": layer["opacity"],
                "visible": layer["visible"],
                "locked": layer["locked"],
                "validated": layer["validated"],
                "origin": layer["origin"],
                "ancre": layer.get("ancre"),
                "reprise": layer.get("reprise"),
                "component": layer.get("composante"),
            }
            if layer.get("crop"):
                entry["crop"] = layer["crop"]
            layers.append(entry)
        calages = []
        for item in _calages(connection, int(draft["id"])):
            calages.append(
                {
                    "mobile_id": f"l{item['mobile_id']}",
                    "reference_id": None if item.get("reference_id") is None else f"l{item['reference_id']}",
                    "reference_plan_general": bool(item.get("reference_plan_general")),
                    "pairs": item.get("pairs") or [],
                    "x": item["x"],
                    "y": item["y"],
                    "rotation": item["rotation"],
                    "scale": item["scale"],
                    "rms": item["rms"],
                }
            )
        return {
            "schema": "ralab5-implantation",
            "current": {
                "workspaceName": espace["nom"],
                "assets": assets,
                "vue": vue_payload,
                "plans": [
                    {
                        "id": "general",
                        "name": plan["nom"] or "Plan général",
                        "layers": layers,
                        "calages": calages,
                        "fixed": bool(draft["referentiel_fixe"]),
                        "vue": vue_payload,
                    }
                ],
            },
        }

    return _run(work)


def renommer_espace_libre(espace_id: int, nom: str) -> dict:
    def work(connection):
        espace = _one(connection, "SELECT id, kind FROM atelier.espace WHERE id = ?", (int(espace_id),))
        if espace["kind"] != "libre":
            raise AtelierError(422, "Seul un plan libre peut être renommé ainsi.")
        title = _assert_libre_nom_disponible(connection, nom, ignore_espace_id=int(espace_id))
        connection.execute("UPDATE atelier.espace SET nom = ? WHERE id = ?", (title, int(espace_id)))
        return int(espace_id)

    return lire(_run(work))


def _publications_plan(connection, plan_id: int) -> int:
    return int(
        connection.execute(
            "SELECT COUNT(*) AS n FROM atelier.plan_revision WHERE plan_id = ? AND etat = 'publiee'",
            (int(plan_id),),
        ).fetchone()["n"]
        or 0
    )


def analyser_plan_specifique(plan_id: int) -> dict:
    def work(connection):
        plan = _one(connection, "SELECT * FROM atelier.plan WHERE id = ?", (int(plan_id),))
        publications = _publications_plan(connection, int(plan_id))
        cotes = 0
        mesures = 0
        points = 0
        from app.services.atelier_spatial import schema_b2_present

        if schema_b2_present(connection):
            cotes = int(
                connection.execute(
                    "SELECT COUNT(*) AS n FROM atelier.cote_calibration WHERE plan_id = ?",
                    (int(plan_id),),
                ).fetchone()["n"]
                or 0
            )
            mesures = int(
                connection.execute(
                    "SELECT COUNT(*) AS n FROM atelier.mesure WHERE plan_id = ?",
                    (int(plan_id),),
                ).fetchone()["n"]
                or 0
            )
            points = int(
                connection.execute(
                    "SELECT COUNT(*) AS n FROM atelier.point_libre WHERE plan_id = ?",
                    (int(plan_id),),
                ).fetchone()["n"]
                or 0
            )
        blocages = []
        if plan["kind"] == "general":
            blocages.append("Le Plan général ne peut pas être supprimé.")
        if publications:
            blocages.append("Ce plan possède des publications. L'archivage conserve l'historique.")
        if cotes:
            blocages.append("Ce plan porte des cotes de calibration.")
        if points:
            blocages.append("Ce plan porte des implantations ou points associés.")
        return {
            "plan_id": int(plan["id"]),
            "kind": plan["kind"],
            "nom": plan["nom"],
            "archive": bool(plan["archive"]) if "archive" in plan.keys() else False,
            "publications": publications,
            "cotes": cotes,
            "mesures": mesures,
            "points": points,
            "suppression_autorisee": plan["kind"] == "specifique" and not publications and not cotes and not points,
            "archivage_autorise": plan["kind"] == "specifique" and publications > 0 and not bool(plan["archive"] if "archive" in plan.keys() else False),
            "blocages": blocages,
        }

    return _run(work)


def supprimer_plan_specifique(plan_id: int, confirm: bool, actor: str) -> dict:
    if not confirm:
        raise AtelierError(422, "Confirmer la suppression du plan spécifique.")

    def work(connection):
        plan = _one(connection, "SELECT * FROM atelier.plan WHERE id = ?", (int(plan_id),))
        if plan["kind"] != "specifique":
            raise AtelierError(422, "Le Plan général ne peut pas être supprimé.")
        if _publications_plan(connection, int(plan_id)):
            raise AtelierError(422, "Ce plan possède des publications. Archiver le plan pour le retirer de l'espace courant.")
        from app.services.atelier_spatial import refuser_suppression_plan_si_cotes, schema_b2_present

        if schema_b2_present(connection):
            refuser_suppression_plan_si_cotes(connection, int(plan_id))
            points = connection.execute(
                "SELECT COUNT(*) AS n FROM atelier.point_libre WHERE plan_id = ?",
                (int(plan_id),),
            ).fetchone()["n"]
            if int(points or 0) > 0:
                raise AtelierError(422, "Ce plan possède des associations d'implantation. Résoudre ces associations avant suppression.")
            connection.execute("DELETE FROM atelier.mesure WHERE plan_id = ?", (int(plan_id),))
        espace_id = int(plan["espace_id"])
        connection.execute("DELETE FROM atelier.plan WHERE id = ?", (int(plan_id),))
        connection.execute(
            "UPDATE atelier.espace SET write_version = write_version + 1 WHERE id = ?",
            (espace_id,),
        )
        return espace_id, plan["nom"]

    espace_id, nom = _run(work)
    document = lire(espace_id)
    document["suppression_plan"] = {"id": int(plan_id), "nom": nom, "actor": actor}
    return document


def archiver_plan_specifique(plan_id: int, confirm: bool, actor: str) -> dict:
    if not confirm:
        raise AtelierError(422, "Confirmer l'archivage du plan spécifique.")

    def work(connection):
        plan = _one(connection, "SELECT * FROM atelier.plan WHERE id = ?", (int(plan_id),))
        if plan["kind"] != "specifique":
            raise AtelierError(422, "Le Plan général ne peut pas être archivé.")
        if not _publications_plan(connection, int(plan_id)):
            raise AtelierError(422, "Un plan sans publication se retire par suppression, après confirmation.")
        connection.execute(
            """
            UPDATE atelier.plan
            SET archive = true, archived_at = now(), archived_by = ?
            WHERE id = ?
            """,
            (actor, int(plan_id)),
        )
        connection.execute(
            "UPDATE atelier.espace SET write_version = write_version + 1 WHERE id = ?",
            (int(plan["espace_id"]),),
        )
        return int(plan["espace_id"])

    return lire(_run(work))


def reactiver_plan_specifique(plan_id: int, confirm: bool, actor: str) -> dict:
    if not confirm:
        raise AtelierError(422, "Confirmer la réactivation du plan spécifique.")

    def work(connection):
        plan = _one(connection, "SELECT * FROM atelier.plan WHERE id = ?", (int(plan_id),))
        if plan["kind"] != "specifique":
            raise AtelierError(422, "Seul un plan spécifique archivé peut être réactivé.")
        connection.execute(
            """
            UPDATE atelier.plan
            SET archive = false, archived_at = NULL, archived_by = NULL
            WHERE id = ?
            """,
            (int(plan_id),),
        )
        connection.execute(
            "UPDATE atelier.espace SET write_version = write_version + 1 WHERE id = ?",
            (int(plan["espace_id"]),),
        )
        return int(plan["espace_id"])

    document = lire(_run(work))
    document["reactivation_plan"] = {"id": int(plan_id), "actor": actor}
    return document


def _geometrie_calque(layer: dict) -> tuple:
    crop = layer.get("crop") or {}
    return (
        int(layer["source_id"]),
        round(float(layer["x"]), 6),
        round(float(layer["y"]), 6),
        round(float(layer["rotation"]), 6),
        round(float(layer["scale"]), 9),
        None if layer.get("crop") is None else (
            round(float(crop.get("x") or 0), 6),
            round(float(crop.get("y") or 0), 6),
            round(float(crop.get("w") or 0), 6),
            round(float(crop.get("h") or 0), 6),
        ),
    )


_LIBELLES_NATURE = {
    "position": "Modification de position",
    "rotation": "Modification de rotation",
    "echelle": "Modification d'échelle",
    "recadrage": "Modification du recadrage",
    "source": "Modification ou remplacement d'une source",
    "dependance": "Modification des références ou dépendances de calage",
}

_LIBELLES_ETAT_CALQUE = {
    "a_verifier": "Calage à vérifier",
    "incompatibilite": "Incompatibilité identifiée",
    "non_affecte": "Non affecté",
    "deja_non_cale": "Déjà non calé avant la préparation",
}


def _natures_ecart_geometrie(actuel: dict, cible: dict) -> list[str]:
    natures = []
    if int(actuel["source_id"]) != int(cible["source_id"]):
        natures.append("source")
    if round(float(actuel["x"]), 6) != round(float(cible["x"]), 6) or round(float(actuel["y"]), 6) != round(float(cible["y"]), 6):
        natures.append("position")
    if round(float(actuel["rotation"]), 6) != round(float(cible["rotation"]), 6):
        natures.append("rotation")
    if round(float(actuel["scale"]), 9) != round(float(cible["scale"]), 9):
        natures.append("echelle")
    crop_actuel = _geometrie_calque(actuel)[-1]
    crop_cible = _geometrie_calque(cible)[-1]
    if crop_actuel != crop_cible:
        natures.append("recadrage")
    return natures


def _meme_calage(gauche: dict | None, droite: dict | None) -> bool:
    if not gauche or not droite:
        return False
    if int(gauche.get("mobile_id") or 0) != int(droite.get("mobile_id") or 0):
        return False
    if bool(gauche.get("reference_plan_general")) != bool(droite.get("reference_plan_general")):
        return False
    if (gauche.get("reference_id") is None) != (droite.get("reference_id") is None):
        return False
    if gauche.get("reference_id") is not None and int(gauche["reference_id"]) != int(droite["reference_id"]):
        return False
    for key, digits in (("x", 6), ("y", 6), ("rotation", 6), ("scale", 9)):
        if round(float(gauche.get(key) or 0), digits) != round(float(droite.get(key) or 0), digits):
            return False
    return json.dumps(gauche.get("pairs") or [], sort_keys=True) == json.dumps(droite.get("pairs") or [], sort_keys=True)


def _classer_calques_propres(propres: list[dict], calages: list[dict], fond_modifie: bool, sources_manquantes: set[int]) -> list[dict]:
    by_mobile = {int(item["mobile_id"]): item for item in calages}
    propres_ids = {int(layer["id"]) for layer in propres}
    etats: dict[int, str] = {}
    for layer in propres:
        layer_id = int(layer["id"])
        if not layer.get("validated"):
            etats[layer_id] = "deja_non_cale"
            continue
        calage = by_mobile.get(layer_id)
        if calage is None:
            etats[layer_id] = "a_verifier"
            continue
        if calage.get("reference_plan_general"):
            if sources_manquantes:
                etats[layer_id] = "incompatibilite"
            elif fond_modifie:
                etats[layer_id] = "a_verifier"
            else:
                etats[layer_id] = "non_affecte"
            continue
        reference_id = calage.get("reference_id")
        if reference_id is None or int(reference_id) not in propres_ids:
            etats[layer_id] = "incompatibilite"
            continue
        etats[layer_id] = "en_attente"
    changed = True
    while changed:
        changed = False
        for layer in propres:
            layer_id = int(layer["id"])
            if etats.get(layer_id) != "en_attente":
                continue
            calage = by_mobile.get(layer_id) or {}
            reference_id = int(calage["reference_id"])
            parent = etats.get(reference_id)
            if parent in {"a_verifier", "incompatibilite"}:
                etats[layer_id] = "a_verifier"
                changed = True
            elif parent in {"non_affecte", "deja_non_cale"}:
                etats[layer_id] = "non_affecte" if parent == "non_affecte" else "a_verifier"
                changed = True
    for layer_id, etat in list(etats.items()):
        if etat == "en_attente":
            etats[layer_id] = "a_verifier"
    return [
        {
            "id": int(layer["id"]),
            "nom": layer["nom"],
            "etat": etats[int(layer["id"])],
            "libelle": _LIBELLES_ETAT_CALQUE[etats[int(layer["id"])]],
        }
        for layer in propres
    ]


def _analyse_revision_generale(connection, draft, target_id: int) -> dict:
    current = _layers(connection, int(draft["id"]))
    incoming = _layers(connection, int(target_id))
    incoming_by_source = {int(layer["source_id"]): layer for layer in incoming}
    incompatibilites = []
    recalages = []
    modifications = []
    sources_manquantes: set[int] = set()
    cible_meta = connection.execute(
        "SELECT referentiel_fixe FROM atelier.plan_revision WHERE id = ?",
        (int(target_id),),
    ).fetchone()
    if cible_meta is None or not bool(cible_meta["referentiel_fixe"]):
        incompatibilites.append(
            "La révision générale sélectionnée n'a pas de référentiel fixé. L'association est bloquée."
        )
    espace_ref = connection.execute(
        "SELECT etat FROM atelier.referentiel_spatial WHERE espace_id = ?",
        (int(draft["espace_id"]),),
    ).fetchone()
    if espace_ref is None or espace_ref["etat"] != "fixe":
        incompatibilites.append(
            "Le référentiel spatial de l'affaire n'est pas fixé. L'association est bloquée."
        )
    for layer in current:
        if not layer["reprise"]:
            continue
        source = incoming_by_source.get(int(layer["source_id"]))
        if source is None:
            sources_manquantes.add(int(layer["source_id"]))
            incompatibilites.append(f"{layer['nom']} : source absente de la révision générale sélectionnée.")
    calages = _calages(connection, int(draft["id"]))
    calages_generaux = [item for item in calages if item.get("reference_plan_general")]
    linked_id = draft["plan_general_revision_id"]
    fond_modifie = False
    if linked_id is not None and int(linked_id) != int(target_id):
        actuels = {int(layer["source_id"]): layer for layer in _layers(connection, int(linked_id))}
        for source_id, actuel in actuels.items():
            cible = incoming_by_source.get(source_id)
            if cible is None:
                sources_manquantes.add(int(source_id))
                incompatibilites.append(
                    f"{actuel['nom']} : source de la référence actuelle absente de la révision sélectionnée."
                )
                modifications.append({
                    "nom": actuel["nom"],
                    "source_id": int(source_id),
                    "natures": ["source"],
                    "libelles": [_LIBELLES_NATURE["source"]],
                })
                continue
            natures = _natures_ecart_geometrie(actuel, cible)
            if natures:
                fond_modifie = True
                modifications.append({
                    "nom": actuel["nom"],
                    "source_id": int(source_id),
                    "natures": natures,
                    "libelles": [_LIBELLES_NATURE[item] for item in natures],
                })
                if calages_generaux:
                    details = ", ".join(_LIBELLES_NATURE[item] for item in natures)
                    recalages.append(
                        f"{actuel['nom']} : {details}. "
                        "Évolution du fond : vérifier et recaler explicitement les calques propres concernés."
                    )
        for source_id, cible in incoming_by_source.items():
            if source_id not in actuels:
                fond_modifie = True
                modifications.append({
                    "nom": cible["nom"],
                    "source_id": int(source_id),
                    "natures": ["source"],
                    "libelles": ["Ajout d'un calque dans la révision générale cible"],
                })
    propres = [layer for layer in current if not layer["reprise"]]
    classement = _classer_calques_propres(propres, calages, fond_modifie, sources_manquantes)
    consequences = []
    for item in classement:
        if item["etat"] == "deja_non_cale":
            consequences.append(f"{item['nom']} : déjà non calé avant la préparation, sans lien démontré avec la révision cible.")
        elif item["etat"] == "a_verifier":
            consequences.append(f"{item['nom']} : le calage enregistré dépend du fond général. Vérification nécessaire.")
        elif item["etat"] == "incompatibilite":
            consequences.append(f"{item['nom']} : dépendance de calage incompatible avec la révision cible.")
        else:
            consequences.append(f"{item['nom']} : aucune dépendance enregistrée vers le fond modifié.")
    verifications = []
    if any(item["etat"] == "a_verifier" for item in classement):
        verifications.append(
            "Recaler explicitement, par points homologues, les calques propres dont le calage est à vérifier, "
            "en utilisant la géométrie de la révision générale cible."
        )
    if any(item["etat"] == "incompatibilite" for item in classement) or incompatibilites:
        verifications.append(
            "La cohérence du référentiel spatial ne peut pas être garantie. L'association reste bloquée tant que l'incompatibilité n'est pas levée."
        )
    if any(item["etat"] == "deja_non_cale" for item in classement):
        verifications.append(
            "Les calques déjà non calés avant la préparation ne deviennent pas, par eux-mêmes, une incompatibilité avec la nouvelle association."
        )
    diagnostic = {
        "calques_generaux": modifications,
        "modifications": [
            f"{item['nom']} : {', '.join(item['libelles'])}."
            for item in modifications
        ],
        "consequences": consequences,
        "verifications": verifications,
        "referentiel_garanti": not incompatibilites,
        "calques_propres": classement,
    }
    return {
        "incompatibilites_referentiel": incompatibilites,
        "recalages": recalages,
        "ecarts": incompatibilites + recalages,
        "preparation_requise": bool(recalages) and not incompatibilites,
        "compatible": not incompatibilites and not recalages,
        "diagnostic": diagnostic,
        "calques_propres_etat": classement,
    }


def _ecarts_revision_generale(connection, draft, target_id: int) -> list[str]:
    return _analyse_revision_generale(connection, draft, target_id)["ecarts"]


def _actualiser_calques_herites(connection, draft_id: int, incoming: list[dict]) -> None:
    incoming_by_source = {int(layer["source_id"]): layer for layer in incoming}
    for layer in _layers(connection, int(draft_id)):
        if not layer["reprise"]:
            continue
        source = incoming_by_source.get(int(layer["source_id"]))
        if source is None:
            raise AtelierError(
                409,
                f"{layer['nom']} : source absente de la révision générale sélectionnée.",
                "reference_incompatible",
            )
        crop = source.get("crop") or {}
        connection.execute(
            """
            UPDATE atelier.calque
            SET x = ?, y = ?, rotation_deg = ?, scale = ?,
                crop_x = ?, crop_y = ?, crop_w = ?, crop_h = ?,
                validated = true, locked = true, ancre = true
            WHERE id = ?
            """,
            (
                source["x"],
                source["y"],
                source["rotation"],
                source["scale"],
                None if source.get("crop") is None else crop.get("x"),
                None if source.get("crop") is None else crop.get("y"),
                None if source.get("crop") is None else crop.get("w"),
                None if source.get("crop") is None else crop.get("h"),
                layer["id"],
            ),
        )


def previsualiser_revision_generale(plan_id: int, revision_id: int) -> dict:
    def work(connection):
        draft = _draft(connection, plan_id)
        if draft["kind"] != "specifique":
            raise AtelierError(422, "Le plan général n'a pas de révision générale associée.")
        target = _one(
            connection,
            """
            SELECT revision.id, revision.numero, revision.etat, revision.referentiel_fixe,
                   plan.espace_id, plan.kind
            FROM atelier.plan_revision AS revision
            JOIN atelier.plan AS plan ON plan.id = revision.plan_id
            WHERE revision.id = ?
            """,
            (int(revision_id),),
        )
        if target["kind"] != "general" or int(target["espace_id"]) != int(draft["espace_id"]) or target["etat"] != "publiee":
            raise AtelierError(422, "La révision générale doit être une publication du Plan général de la même affaire.")
        incoming = _layers(connection, int(target["id"]))
        analyse = _analyse_revision_generale(connection, draft, int(target["id"]))
        version = connection.execute(
            "SELECT write_version FROM atelier.espace WHERE id = ?",
            (int(draft["espace_id"]),),
        ).fetchone()
        return {
            "plan_id": int(plan_id),
            "revision_id": int(target["id"]),
            "numero": int(target["numero"]),
            "liee_id": draft["plan_general_revision_id"],
            "liee_numero": _revision_numero(connection, draft["plan_general_revision_id"]),
            "ecarts": analyse["ecarts"],
            "incompatibilites_referentiel": analyse["incompatibilites_referentiel"],
            "recalages": analyse["recalages"],
            "preparation_requise": analyse["preparation_requise"],
            "compatible": analyse["compatible"],
            "diagnostic": analyse["diagnostic"],
            "calques_propres_etat": analyse["calques_propres_etat"],
            "calques_herites": len(incoming),
            "sources": [int(layer["source_id"]) for layer in incoming],
            "reference": incoming,
            "write_version": int(version["write_version"]),
        }

    return _run(work)


def changer_revision_generale(plan_id: int, revision_id: int, confirm: bool, write_version=None) -> dict:
    if not confirm:
        raise AtelierError(422, "Confirmer le changement de révision générale associée.")
    preview = previsualiser_revision_generale(plan_id, revision_id)
    if preview["incompatibilites_referentiel"]:
        raise AtelierError(
            409,
            "Association refusée : " + " ".join(preview["incompatibilites_referentiel"]),
            "reference_incompatible",
        )
    if preview["preparation_requise"]:
        raise AtelierError(
            409,
            "Association refusée : " + " ".join(preview["recalages"]) + " Préparer l'association pour vérifier le calage.",
            "preparation_requise",
        )
    if preview["ecarts"]:
        raise AtelierError(
            409,
            "Association refusée : " + " ".join(preview["ecarts"]),
            "reference_incompatible",
        )

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
        from app.services.atelier_spatial import controler_write_version, schema_b2_present as _schema_b2

        version_controlee = False
        if _schema_b2(connection) and write_version is not None:
            controler_write_version(connection, int(draft["espace_id"]), write_version)
            version_controlee = True
        coords_avant = []
        mesures_avant = []
        points_avant = []
        from app.services.atelier_spatial import schema_b2_present

        if schema_b2_present(connection):
            coords_avant = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.repere_terrain WHERE espace_id = ? ORDER BY id",
                    (int(draft["espace_id"]),),
                ).fetchall()
            ]
            mesures_avant = [
                (int(row["id"]), row["points"])
                for row in connection.execute(
                    "SELECT id, points FROM atelier.mesure WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
            points_avant = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.point_libre WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
        propres = [
            (layer["id"], layer["x"], layer["y"], layer["rotation"], layer["scale"])
            for layer in _layers(connection, int(draft["id"]))
            if not layer["reprise"]
        ]
        incoming = _layers(connection, int(revision_id))
        connection.execute(
            "UPDATE atelier.plan_revision SET plan_general_revision_id = ? WHERE id = ?",
            (int(revision_id), int(draft["id"])),
        )
        _actualiser_calques_herites(connection, int(draft["id"]), incoming)
        apres = [
            (layer["id"], layer["x"], layer["y"], layer["rotation"], layer["scale"])
            for layer in _layers(connection, int(draft["id"]))
            if not layer["reprise"]
        ]
        if propres != apres:
            raise AtelierError(500, "Les calques propres du plan spécifique ont été altérés.")
        if schema_b2_present(connection):
            coords_apres = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.repere_terrain WHERE espace_id = ? ORDER BY id",
                    (int(draft["espace_id"]),),
                ).fetchall()
            ]
            if coords_avant != coords_apres:
                raise AtelierError(500, "Les coordonnées des repères ont été altérées.")
            mesures_apres = [
                (int(row["id"]), row["points"])
                for row in connection.execute(
                    "SELECT id, points FROM atelier.mesure WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
            if mesures_avant != mesures_apres:
                raise AtelierError(500, "Les coordonnées des mesures ont été altérées.")
            points_apres = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.point_libre WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
            if points_avant != points_apres:
                raise AtelierError(500, "Les coordonnées des implantations ont été altérées.")
        reference = _layers(connection, int(revision_id))
        if [_geometrie_calque(layer) for layer in reference] != [_geometrie_calque(layer) for layer in incoming]:
            raise AtelierError(500, "Le fond de la révision générale sélectionnée n'a pas été repris.")
        if not version_controlee:
            connection.execute(
                "UPDATE atelier.espace SET write_version = write_version + 1 WHERE id = ?",
                (int(draft["espace_id"]),),
            )
        return int(draft["espace_id"])

    document = lire(_run(work))
    spec = next(item for item in document["plans"] if int(item["id"]) == int(plan_id))
    reference = spec.get("brouillon", {}).get("reference") or []
    attendu = None
    general = next((item for item in document["plans"] if item["kind"] == "general"), None)
    if general is not None:
        publication = next((item for item in general.get("publications") or [] if int(item["id"]) == int(revision_id)), None)
        if publication is not None:
            attendu = preview["calques_herites"]
    if attendu is not None and len(reference) != attendu:
        raise AtelierError(500, "Le plan spécifique n'affiche pas le fond de la révision générale sélectionnée.")
    document["revision_generale"] = preview
    return document


def preparer_association_revision_generale(plan_id: int, revision_id: int) -> dict:
    """Prépare une association sans écrire. N'altère ni le brouillon ni les publications."""
    preview = previsualiser_revision_generale(plan_id, revision_id)
    if preview["incompatibilites_referentiel"]:
        raise AtelierError(
            409,
            "Préparation refusée : " + " ".join(preview["incompatibilites_referentiel"]),
            "reference_incompatible",
        )
    if not preview["preparation_requise"]:
        raise AtelierError(
            422,
            "Cette révision est compatible. L'association directe suffit.",
            "association_compatible",
        )

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
        propres = [layer for layer in _layers(connection, int(draft["id"])) if not layer["reprise"]]
        return {
            **preview,
            "calques_propres": propres,
            "calages": _calages(connection, int(draft["id"])),
            "lecture_seule_metier": True,
        }

    return _run(work)


def valider_association_preparee(
    plan_id: int,
    revision_id: int,
    confirm: bool,
    write_version,
    calques: list[dict] | None = None,
    calages: list[dict] | None = None,
    actor: str = "session",
) -> dict:
    """Enregistre atomiquement l'association et les calages explicitement fournis."""
    if not confirm:
        raise AtelierError(422, "Confirmer la validation de l'association préparée.")
    preview = previsualiser_revision_generale(plan_id, revision_id)
    if preview["incompatibilites_referentiel"]:
        raise AtelierError(
            409,
            "Association refusée : " + " ".join(preview["incompatibilites_referentiel"]),
            "reference_incompatible",
        )
    if not preview["preparation_requise"] and not preview["compatible"]:
        raise AtelierError(
            409,
            "Association refusée : " + " ".join(preview["ecarts"]),
            "reference_incompatible",
        )

    def work(connection):
        draft = _draft(connection, plan_id)
        exiger_plan_modifiable(connection, plan_id)
        from app.services.atelier_spatial import controler_write_version, schema_b2_present

        if schema_b2_present(connection):
            controler_write_version(connection, int(draft["espace_id"]), write_version)
        coords_avant = []
        mesures_avant = []
        points_avant = []
        if schema_b2_present(connection):
            coords_avant = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.repere_terrain WHERE espace_id = ? ORDER BY id",
                    (int(draft["espace_id"]),),
                ).fetchall()
            ]
            mesures_avant = [
                (int(row["id"]), row["points"])
                for row in connection.execute(
                    "SELECT id, points FROM atelier.mesure WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
            points_avant = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.point_libre WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
        propres = {
            int(layer["id"]): layer
            for layer in _layers(connection, int(draft["id"]))
            if not layer["reprise"]
        }
        analyse = _analyse_revision_generale(connection, draft, int(revision_id))
        originaux = {int(item["mobile_id"]): item for item in _calages(connection, int(draft["id"]))}
        soumis = {int(item["mobile_id"]): item for item in (calages or [])}
        for item in analyse["calques_propres_etat"]:
            if item["etat"] not in {"a_verifier", "incompatibilite"}:
                continue
            actuel = soumis.get(int(item["id"]))
            if actuel is None or _meme_calage(originaux.get(int(item["id"])), actuel):
                raise AtelierError(
                    409,
                    f"{item['nom']} : le calage dépendant du Plan général n'a pas été recalé. "
                    "Valider l'association sans cette correction laisserait une dépendance incompatible.",
                    "calage_non_resolu",
                )
        for item in calques or []:
            layer_id = int(item["id"])
            if layer_id not in propres:
                raise AtelierError(422, "Seuls les calques propres peuvent être recalés pendant la préparation.")
            crop = item["crop"] if "crop" in item else propres[layer_id].get("crop")
            connection.execute(
                """
                UPDATE atelier.calque
                SET x = ?, y = ?, rotation_deg = ?, scale = ?,
                    crop_x = ?, crop_y = ?, crop_w = ?, crop_h = ?
                WHERE id = ?
                """,
                (
                    float(item.get("x", propres[layer_id]["x"])),
                    float(item.get("y", propres[layer_id]["y"])),
                    float(item.get("rotation", propres[layer_id]["rotation"])),
                    float(item.get("scale", propres[layer_id]["scale"])),
                    None if crop is None else crop.get("x"),
                    None if crop is None else crop.get("y"),
                    None if crop is None else crop.get("w"),
                    None if crop is None else crop.get("h"),
                    layer_id,
                ),
            )
        if calages is not None:
            connection.execute(
                "DELETE FROM atelier.calage_valide WHERE plan_revision_id = ?",
                (int(draft["id"]),),
            )
            current_ids = {int(layer["id"]) for layer in _layers(connection, int(draft["id"]))}
            incoming_ids = {int(layer["id"]) for layer in _layers(connection, int(revision_id))}
            for item in calages:
                mobile = int(item["mobile_id"])
                if mobile not in current_ids:
                    continue
                reference = item.get("reference_id")
                general = bool(item.get("reference_plan_general", reference is None))
                if reference is not None and int(reference) not in current_ids and int(reference) in incoming_ids:
                    reference = None
                    general = True
                connection.execute(
                    """
                    INSERT INTO atelier.calage_valide (
                        plan_revision_id, calque_mobile_id, calque_reference_id, reference_plan_general,
                        paires, x, y, rotation_deg, scale, rms, created_by
                    ) VALUES (?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        draft["id"],
                        mobile,
                        None if reference is None else int(reference),
                        general,
                        json.dumps(item.get("pairs") or []),
                        float(item["x"]),
                        float(item["y"]),
                        float(item["rotation"]),
                        float(item["scale"]),
                        float(item.get("rms") or 0),
                        actor,
                    ),
                )
                connection.execute(
                    """
                    UPDATE atelier.calque
                    SET validated = true, locked = true, ancre = true
                    WHERE id = ?
                    """,
                    (mobile,),
                )
        incoming = _layers(connection, int(revision_id))
        connection.execute(
            "UPDATE atelier.plan_revision SET plan_general_revision_id = ? WHERE id = ?",
            (int(revision_id), int(draft["id"])),
        )
        _actualiser_calques_herites(connection, int(draft["id"]), incoming)
        if schema_b2_present(connection):
            coords_apres = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.repere_terrain WHERE espace_id = ? ORDER BY id",
                    (int(draft["espace_id"]),),
                ).fetchall()
            ]
            if coords_avant != coords_apres:
                raise AtelierError(500, "Les coordonnées des repères ont été altérées.")
            mesures_apres = [
                (int(row["id"]), row["points"])
                for row in connection.execute(
                    "SELECT id, points FROM atelier.mesure WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
            if mesures_avant != mesures_apres:
                raise AtelierError(500, "Les coordonnées des mesures ont été altérées.")
            points_apres = [
                (int(row["id"]), float(row["x"]), float(row["y"]))
                for row in connection.execute(
                    "SELECT id, x, y FROM atelier.point_libre WHERE plan_id = ? ORDER BY id",
                    (int(plan_id),),
                ).fetchall()
            ]
            if points_avant != points_apres:
                raise AtelierError(500, "Les coordonnées des implantations ont été altérées.")
        elif write_version is None:
            connection.execute(
                "UPDATE atelier.espace SET write_version = write_version + 1 WHERE id = ?",
                (int(draft["espace_id"]),),
            )
        return int(draft["espace_id"])

    document = lire(_run(work))
    spec = next(item for item in document["plans"] if int(item["id"]) == int(plan_id))
    if int(spec["brouillon"]["plan_general_revision_id"]) != int(revision_id):
        raise AtelierError(500, "L'association préparée n'a pas été enregistrée.")
    document["revision_generale"] = preview
    document["association_preparee"] = {"revision_id": int(revision_id), "numero": preview["numero"]}
    return document


def supprimer_espace_libre(espace_id: int, confirm: bool, actor: str) -> dict:
    """Supprime un espace libre et ses données propres. Les fichiers sources encore référencés ailleurs sont conservés."""
    if not confirm:
        raise AtelierError(422, "Confirmer la suppression du plan libre.")

    def work(connection):
        espace = _one(
            connection,
            "SELECT id, kind, nom, created_by FROM atelier.espace WHERE id = ?",
            (int(espace_id),),
        )
        if espace["kind"] != "libre":
            raise AtelierError(422, "La suppression concerne uniquement les plans libres.")
        calques = connection.execute(
            """
            SELECT COUNT(*) AS n
            FROM atelier.plan AS plan
            JOIN atelier.plan_revision AS revision ON revision.plan_id = plan.id
            JOIN atelier.calque AS calque ON calque.plan_revision_id = revision.id
            WHERE plan.espace_id = ? AND revision.etat = 'brouillon'
            """,
            (int(espace_id),),
        ).fetchone()["n"]
        digests = [
            row["empreinte_sha256"]
            for row in connection.execute(
                "SELECT empreinte_sha256 FROM atelier.source_image WHERE espace_id = ?",
                (int(espace_id),),
            ).fetchall()
        ]
        from app.services.atelier_spatial import supprimer_objets_espace

        supprimer_objets_espace(connection, int(espace_id))
        # Ordre explicite : objets B2, puis calques (via plans) avant sources (FK RESTRICT), puis espace.
        connection.execute(
            "UPDATE atelier.referentiel_spatial SET origine_calque_id = NULL, etat = 'non_fixe' WHERE espace_id = ?",
            (int(espace_id),),
        )
        connection.execute("DELETE FROM atelier.plan WHERE espace_id = ?", (int(espace_id),))
        connection.execute("DELETE FROM atelier.source_image WHERE espace_id = ?", (int(espace_id),))
        connection.execute("DELETE FROM atelier.espace WHERE id = ?", (int(espace_id),))
        # Les blobs partagés par une autre source restent sur disque.
        for digest in digests:
            connection.execute(
                "SELECT 1 FROM atelier.source_image WHERE empreinte_sha256 = ? LIMIT 1",
                (digest,),
            ).fetchone()
        return {
            "deleted_id": int(espace_id),
            "nom": espace["nom"],
            "calques": int(calques or 0),
            "actor": actor,
        }

    return _run(work)
