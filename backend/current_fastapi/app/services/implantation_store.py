"""Persistance des brouillons d'assemblage.

Une écriture tient dans une seule transaction. L'acteur vient de l'appelant,
jamais du corps de la requête. La publication n'est pas ouverte ici.
"""
from __future__ import annotations

from app.core.database import connect_domain
from app.core.domain_connection import DatabaseIntegrityError, ReusedConnection
from app.services.demande_document_storage_service import (
    STORAGE_ROOT,
    list_affaire_plan_images,
    normalize_stored_path,
)
from app.services.implantation_matrix import assert_stable_matrix
from app.services.implantation_spatial import (
    annotate_layers,
    apply_publication_decision,
    cancel_recalage,
    designate_publication,
    prepare_save,
    validate_origin,
    validate_recalage,
)

_WRITE = "implantation_write"


class ImplantationError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def list_assemblages(affaire_id: int) -> list[dict]:
    with _session() as conn:
        _affaire(conn, affaire_id)
        rows = conn.execute(
            """
            SELECT representation.id, representation.nom, revision.etat,
                   revision.write_version, revision.saved_at
            FROM implantation.representation
            JOIN implantation.revision ON revision.representation_id = representation.id
            WHERE representation.affaire_rst_id = ? AND revision.etat = 'brouillon'
            ORDER BY representation.nom
            """,
            (int(affaire_id),),
        ).fetchall()
    return [_summary(row) for row in rows]


def list_affaire_disponibilite() -> list[dict]:
    """Une lecture pour toutes les affaires : plan historique ou brouillon d'assemblage."""
    with _session() as conn:
        rows = conn.execute(
            """
            SELECT affaire_id,
                   bool_or(source = 'plan') AS plan,
                   bool_or(source = 'brouillon') AS brouillon
            FROM (
                SELECT demandes.affaire_rst_id AS affaire_id, 'plan' AS source
                FROM plans_implantation
                JOIN demandes ON demandes.id = plans_implantation.demande_id
                WHERE demandes.affaire_rst_id IS NOT NULL
                UNION ALL
                SELECT representation.affaire_rst_id, 'brouillon'
                FROM implantation.representation
                JOIN implantation.revision
                  ON revision.representation_id = representation.id
                WHERE revision.etat = 'brouillon'
            ) signals
            WHERE affaire_id IS NOT NULL
            GROUP BY affaire_id
            ORDER BY affaire_id
            """
        ).fetchall()
    return [
        {
            "affaire_id": int(row["affaire_id"]),
            "plan": bool(row["plan"]),
            "brouillon": bool(row["brouillon"]),
        }
        for row in rows
    ]


def create_assemblage(affaire_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        affaire = _affaire(conn, affaire_id)
        name = _name(payload.get("nom"))
        shared = conn.execute(
            """
            SELECT representation.referentiel_id
            FROM implantation.plan_general AS plan
            JOIN implantation.representation AS representation
              ON representation.id = plan.representation_id
            WHERE plan.affaire_rst_id = ?
            """,
            (affaire["id"],),
        ).fetchone()
        if shared is not None:
            referentiel_id = int(shared["referentiel_id"])
        else:
            referentiel_id = conn.execute(
                """
                INSERT INTO implantation.referentiel (
                    affaire_rst_id, libelle, nature, unite, georeference, created_by
                ) VALUES (?, ?, 'graphique', 'px', false, ?)
                RETURNING id
                """,
                (affaire["id"], _text(payload.get("referentiel_libelle"), "Référentiel de travail"), actor),
            ).fetchone()[0]
        representation_id = _insert_representation(conn, referentiel_id, affaire["id"], name, actor)
        revision_id = _insert_revision(conn, representation_id)
        notices = _replace_contents(conn, affaire, representation_id, revision_id, payload, actor)
        _trace(conn, representation_id, "creation", actor, name)
        document = _read(conn, representation_id)
        document["spatial_notices"] = notices
        return document

    return _atomic(work)


def open_assemblage(assemblage_id: int) -> dict:
    with _session() as conn:
        return _read(conn, assemblage_id)


def save_assemblage(assemblage_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _lock_draft(conn, assemblage_id)
        expected = payload.get("write_version")
        if expected is None or int(expected) != int(current["write_version"]):
            raise ImplantationError(409, "Conflit de modification.")
        if current["etat"] != "brouillon":
            raise ImplantationError(409, "Cette révision n'est pas un brouillon.")
        affaire = _affaire(conn, current["affaire_rst_id"])
        notices = _replace_contents(conn, affaire, current["representation_id"], current["revision_id"], payload, actor)
        if _text(payload.get("origine"), "manuel") != "auto":
            _trace(conn, current["representation_id"], "enregistrement", actor, current["nom"])
        document = _read(conn, assemblage_id)
        document["spatial_notices"] = notices
        return document

    return _atomic(work)


def save_assemblage_as(assemblage_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _lock_draft(conn, assemblage_id)
        name = _name(payload.get("nom"))
        if name == current["nom"]:
            raise ImplantationError(409, "Choisissez un autre nom.")
        representation_id = _insert_representation(
            conn, current["referentiel_id"], current["affaire_rst_id"], name, actor
        )
        revision_id = _insert_revision(conn, representation_id)
        affaire = _affaire(conn, current["affaire_rst_id"])
        source = _read(conn, assemblage_id)
        document = dict(payload)
        document["layers"] = payload.get("layers", source["layers"])
        document["groups"] = payload.get("groups", source["groups"])
        document["calages"] = payload.get("calages", source["calages"])
        document["calibration"] = payload.get("calibration", source["calibration"])
        notices = _replace_contents(conn, affaire, representation_id, revision_id, document, actor)
        _trace(conn, representation_id, "enregistrer_sous", actor, name)
        created = _read(conn, representation_id)
        created["spatial_notices"] = notices
        return created

    return _atomic(work)


def create_specific_plan(revision_id: int, payload: dict, actor: str) -> dict:
    """Nouveau brouillon dans le même référentiel, sans recopier les implantations."""
    def work(conn):
        source = _read(conn, 0, revision_id=int(revision_id))
        name = _name(payload.get("nom"))
        representation_id = _insert_representation(
            conn, source["referentiel_id"], source["affaire_id"], name, actor,
        )
        draft_id = _insert_revision(conn, representation_id)
        affaire = _affaire(conn, source["affaire_id"])
        document = {
            "layers": [{**layer, "conserver_matrice": True, "spatial_edit": False} for layer in source["layers"]],
            "groups": source["groups"],
            "calages": source["calages"],
            "calibration": source["calibration"],
        }
        notices = _replace_contents(conn, affaire, representation_id, draft_id, document, actor)
        _trace(conn, representation_id, "creation", actor, name)
        created = _read(conn, representation_id)
        created["spatial_notices"] = notices
        return created

    return _atomic(work)


def validate_spatial_origin(assemblage_id: int, actor: str) -> dict:
    def work(conn):
        validate_origin(conn, assemblage_id, actor)
        return _read(conn, assemblage_id)

    return _atomic(work)


def validate_spatial_recalage(assemblage_id: int, actor: str) -> dict:
    def work(conn):
        validate_recalage(conn, assemblage_id, actor)
        return _read(conn, assemblage_id)

    return _atomic(work)


def cancel_spatial_recalage(assemblage_id: int) -> dict:
    def work(conn):
        cancel_recalage(conn, assemblage_id)
        return _read(conn, assemblage_id)

    return _atomic(work)


def designate_spatial_reference(revision_id: int, actor: str) -> dict:
    def work(conn):
        return designate_publication(conn, revision_id, actor)

    return _atomic(work)


def publish_assemblage(assemblage_id: int, actor: str, payload: dict | None = None) -> dict:
    """Fige le brouillon enregistré. Le brouillon reste ouvert pour la révision suivante."""
    meta = payload or {}
    name = _publication_name(meta.get("nom"), required=True)
    note = _publication_note(meta.get("description"))

    def work(conn):
        current = _lock_draft(conn, assemblage_id)
        count = conn.execute(
            "SELECT count(*) AS n FROM implantation.calque WHERE revision_id = ?",
            (current["revision_id"],),
        ).fetchone()["n"]
        if int(count) < 1:
            raise ImplantationError(422, "Le plan publié doit contenir un calque.")
        decision = str(meta.get("decision") or "").strip()
        if decision not in {"", "reprendre", "valider_recalage", "valider_origine"}:
            raise ImplantationError(422, "Décision de publication inconnue.")
        apply_publication_decision(
            conn, int(current["referentiel_id"]), int(current["revision_id"]), decision, actor,
        )
        numero = conn.execute(
            "SELECT COALESCE(MAX(numero), 0) + 1 AS n FROM implantation.revision WHERE representation_id = ?",
            (current["representation_id"],),
        ).fetchone()["n"]
        published_id = int(conn.execute(
            """
            INSERT INTO implantation.revision (
                representation_id, numero, etat, write_version, saved_at, saved_by, nom, description
            ) VALUES (?, ?, 'publiee', 1, now(), ?, ?, ?)
            RETURNING id
            """,
            (current["representation_id"], int(numero), actor, name, note),
        ).fetchone()[0])
        _clone_revision(conn, current["revision_id"], published_id)
        document = _read(conn, assemblage_id)
        document["publication"] = next(item for item in document["publications"] if item["id"] == published_id)
        return document

    return _atomic(work)


def describe_publication(revision_id: int, payload: dict) -> dict:
    """Met à jour le nom et la description. Aucune révision ni géométrie n'est écrite."""
    name = _publication_name((payload or {}).get("nom"), required=False)
    note = _publication_note((payload or {}).get("description"))

    def work(conn):
        row = conn.execute(
            """
            SELECT id, representation_id, etat
            FROM implantation.revision
            WHERE id = ?
            FOR UPDATE
            """,
            (int(revision_id),),
        ).fetchone()
        if row is None:
            raise ImplantationError(404, "Révision introuvable.")
        if row["etat"] != "publiee":
            raise ImplantationError(409, "Seule une révision publiée peut être nommée.")
        before = conn.execute(
            "SELECT count(*) AS n FROM implantation.revision WHERE representation_id = ?",
            (int(row["representation_id"]),),
        ).fetchone()["n"]
        conn.execute(
            """
            UPDATE implantation.revision
            SET nom = ?, description = ?
            WHERE id = ? AND etat = 'publiee'
            """,
            (name, note, int(revision_id)),
        )
        after = conn.execute(
            "SELECT count(*) AS n FROM implantation.revision WHERE representation_id = ?",
            (int(row["representation_id"]),),
        ).fetchone()["n"]
        if int(after) != int(before):
            raise ImplantationError(409, "Le nom d'une publication ne crée pas de révision.")
        found = next(item for item in _publications(conn, int(row["representation_id"])) if item["id"] == int(revision_id))
        return found

    return _atomic(work)


def _publication_name(value, *, required: bool) -> str:
    name = str(value or "").strip()
    if required and not name:
        raise ImplantationError(422, "Indiquez le nom de la publication.")
    if len(name) > 160:
        raise ImplantationError(422, "Le nom de la publication dépasse 160 caractères.")
    return name


def _publication_note(value) -> str:
    note = str(value or "").strip()
    if len(note) > 2000:
        raise ImplantationError(422, "La description dépasse 2000 caractères.")
    return note


def _clone_revision(conn, source_id: int, target_id: int) -> None:
    conn.execute(
        """
        INSERT INTO implantation.groupe (
            revision_id, representation_id, client_key, nom, visible, locked,
            a, b, c, d, e, f, center_x, center_y
        )
        SELECT ?, representation_id, client_key, nom, visible, locked,
               a, b, c, d, e, f, center_x, center_y
        FROM implantation.groupe WHERE revision_id = ?
        """,
        (target_id, source_id),
    )
    conn.execute(
        """
        INSERT INTO implantation.calque (
            revision_id, representation_id, client_key, nom, role, kind, ordre,
            visible, opacity, locked, groupe_id, document_id, demande_id, document_version,
            page_number, source_name, source_path, a, b, c, d, e, f, center_x, center_y,
            crop_x, crop_y, crop_width, crop_height, empreinte_sha256, largeur_native,
            hauteur_native, transformation_reference_id, reprise
        )
        SELECT ?, source.representation_id, source.client_key, source.nom, source.role, source.kind,
               source.ordre, source.visible, source.opacity, source.locked, target_group.id,
               source.document_id, source.demande_id, source.document_version, source.page_number,
               source.source_name, source.source_path, source.a, source.b, source.c, source.d,
               source.e, source.f, source.center_x, source.center_y, source.crop_x, source.crop_y,
               source.crop_width, source.crop_height, source.empreinte_sha256, source.largeur_native,
               source.hauteur_native, source.transformation_reference_id, source.reprise
        FROM implantation.calque AS source
        LEFT JOIN implantation.groupe AS source_group ON source_group.id = source.groupe_id
        LEFT JOIN implantation.groupe AS target_group
          ON target_group.revision_id = ? AND target_group.client_key = source_group.client_key
        WHERE source.revision_id = ?
        """,
        (target_id, target_id, source_id),
    )
    conn.execute(
        """
        INSERT INTO implantation.calage (
            revision_id, representation_id, client_key, reference_client_key, mobile_kind,
            mobile_client_key, methode, etat, tolerance, validated, demonstrative, adjustment,
            note, warning, rms_calcul, max_calcul, rms_controle, max_controle, unite
        )
        SELECT ?, representation_id, client_key, reference_client_key, mobile_kind,
               mobile_client_key, methode, etat, tolerance, validated, demonstrative, adjustment,
               note, warning, rms_calcul, max_calcul, rms_controle, max_controle, unite
        FROM implantation.calage WHERE revision_id = ?
        """,
        (target_id, source_id),
    )
    conn.execute(
        """
        INSERT INTO implantation.repere (
            calage_id, revision_id, client_key, label, source_client_key, source_x, source_y,
            target_x, target_y, target_origin, target_client_key, target_native_x, target_native_y,
            referential_label, role, active, obsolete, obsolete_reason,
            residual_dx, residual_dy, residual_distance
        )
        SELECT target_calage.id, ?, source.client_key, source.label, source.source_client_key,
               source.source_x, source.source_y, source.target_x, source.target_y, source.target_origin,
               source.target_client_key, source.target_native_x, source.target_native_y,
               source.referential_label, source.role, source.active, source.obsolete, source.obsolete_reason,
               source.residual_dx, source.residual_dy, source.residual_distance
        FROM implantation.repere AS source
        JOIN implantation.calage AS source_calage ON source_calage.id = source.calage_id
        JOIN implantation.calage AS target_calage
          ON target_calage.revision_id = ? AND target_calage.client_key = source_calage.client_key
        WHERE source.revision_id = ?
        """,
        (target_id, target_id, source_id),
    )
    conn.execute(
        """
        INSERT INTO implantation.revision_calibration (
            revision_id, definition_id, referentiel_id, factor, ax, ay, bx, by,
            graphic_distance, real_distance, origin, directional_caution
        )
        SELECT ?, definition_id, referentiel_id, factor, ax, ay, bx, by,
               graphic_distance, real_distance, origin, directional_caution
        FROM implantation.revision_calibration WHERE revision_id = ?
        """,
        (target_id, source_id),
    )


def rename_assemblage(assemblage_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _lock_draft(conn, assemblage_id)
        expected = payload.get("write_version")
        if expected is None or int(expected) != int(current["write_version"]):
            raise ImplantationError(409, "Conflit de modification.")
        name = _name(payload.get("nom"))
        conn.execute(
            """
            UPDATE implantation.representation
            SET nom = ?, updated_at = now(), updated_by = ?
            WHERE id = ?
            """,
            (name, actor, current["representation_id"]),
        )
        conn.execute(
            """
            UPDATE implantation.revision
            SET write_version = write_version + 1, saved_at = now(), saved_by = ?
            WHERE id = ?
            """,
            (actor, current["revision_id"]),
        )
        _trace(conn, current["representation_id"], "renommage", actor, name)
        return _read(conn, assemblage_id)

    return _atomic(work)


def _atomic(work):
    conn = connect_domain("core")
    reused = isinstance(conn, ReusedConnection)
    if reused:
        conn.savepoint(_WRITE)
        try:
            result = work(conn)
        except Exception:
            conn.rollback_savepoint(_WRITE)
            conn.release_savepoint(_WRITE)
            raise
        conn.release_savepoint(_WRITE)
        return result
    with conn as transaction:
        return work(transaction)


def _session():
    return connect_domain("core")


def _affaire(conn, affaire_id: int) -> dict:
    row = conn.execute(
        "SELECT id, reference FROM affaires_rst WHERE id = ?",
        (int(affaire_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(404, "Assemblage introuvable.")
    return {"id": int(row["id"]), "reference": row["reference"]}


def _lock_draft(conn, assemblage_id: int) -> dict:
    row = conn.execute(
        """
        SELECT representation.id AS representation_id, representation.nom,
               representation.referentiel_id, representation.affaire_rst_id,
               revision.id AS revision_id, revision.etat, revision.write_version
        FROM implantation.representation
        JOIN implantation.revision ON revision.representation_id = representation.id
        WHERE representation.id = ? AND revision.etat = 'brouillon'
        FOR UPDATE
        """,
        (int(assemblage_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(404, "Assemblage introuvable.")
    return {
        "representation_id": int(row["representation_id"]),
        "nom": row["nom"],
        "referentiel_id": int(row["referentiel_id"]),
        "affaire_rst_id": int(row["affaire_rst_id"]),
        "revision_id": int(row["revision_id"]),
        "etat": row["etat"],
        "write_version": int(row["write_version"]),
    }


def _insert_representation(conn, referentiel_id: int, affaire_id: int, name: str, actor: str) -> int:
    try:
        return int(conn.execute(
            """
            INSERT INTO implantation.representation (
                referentiel_id, affaire_rst_id, nom, created_by, updated_by
            ) VALUES (?, ?, ?, ?, ?)
            RETURNING id
            """,
            (referentiel_id, affaire_id, name, actor, actor),
        ).fetchone()[0])
    except DatabaseIntegrityError as exc:
        raise ImplantationError(409, "Ce nom est déjà utilisé.") from exc


def _insert_revision(conn, representation_id: int) -> int:
    return int(conn.execute(
        """
        INSERT INTO implantation.revision (representation_id, numero, etat, write_version)
        VALUES (?, 1, 'brouillon', 1)
        RETURNING id
        """,
        (representation_id,),
    ).fetchone()[0])


def _replace_contents(conn, affaire: dict, representation_id: int, revision_id: int, payload: dict, actor: str) -> list[str]:
    if payload.get("preview") or any(item.get("preview") for item in payload.get("calages") or []):
        raise ImplantationError(422, "L'aperçu de calage n'est pas enregistré.")
    referentiel_id = int(conn.execute(
        "SELECT referentiel_id FROM implantation.representation WHERE id = ?",
        (representation_id,),
    ).fetchone()[0])
    groups = _groups(payload.get("groups") or [])
    layers = _layers(conn, affaire, payload.get("layers") or [], {group["client_key"] for group in groups})
    notices = prepare_save(conn, referentiel_id, revision_id, layers, groups)
    conn.execute("DELETE FROM implantation.calque WHERE revision_id = ?", (revision_id,))
    conn.execute("DELETE FROM implantation.repere WHERE revision_id = ?", (revision_id,))
    conn.execute("DELETE FROM implantation.calage WHERE revision_id = ?", (revision_id,))
    conn.execute("DELETE FROM implantation.groupe WHERE revision_id = ?", (revision_id,))
    group_ids = {}
    for group in groups:
        group_ids[group["client_key"]] = int(conn.execute(
            """
            INSERT INTO implantation.groupe (
                revision_id, representation_id, client_key, nom, visible, locked,
                a, b, c, d, e, f, center_x, center_y
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                revision_id, representation_id, group["client_key"], group["nom"],
                group["visible"], group["locked"], *group["matrix"], group["center_x"], group["center_y"],
            ),
        ).fetchone()[0])
    for layer in layers:
        conn.execute(
            """
            INSERT INTO implantation.calque (
                revision_id, representation_id, client_key, nom, role, kind, ordre,
                visible, opacity, locked, groupe_id, document_id, demande_id,
                document_version, page_number, source_name, source_path,
                a, b, c, d, e, f, center_x, center_y,
                crop_x, crop_y, crop_width, crop_height,
                empreinte_sha256, largeur_native, hauteur_native,
                transformation_reference_id, reprise
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?
            )
            """,
            (
                revision_id, representation_id, layer["client_key"], layer["nom"], layer["role"],
                layer["kind"], layer["ordre"], layer["visible"], layer["opacity"], layer["locked"],
                group_ids.get(layer["groupe_client_key"]), layer["document_id"], layer["demande_id"],
                layer["document_version"], layer["page_number"], layer["source_name"], layer["source_path"],
                *layer["matrix"], layer["center_x"], layer["center_y"],
                layer["crop_x"], layer["crop_y"], layer["crop_width"], layer["crop_height"],
                layer.get("empreinte_sha256") or "", layer.get("largeur_native"), layer.get("hauteur_native"),
                layer.get("transformation_reference_id"), bool(layer.get("reprise")),
            ),
        )
    for calage in _calages(payload.get("calages") or []):
        calage_id = int(conn.execute(
            """
            INSERT INTO implantation.calage (
                revision_id, representation_id, client_key, reference_client_key,
                mobile_kind, mobile_client_key, methode, etat, tolerance, validated,
                demonstrative, adjustment, note, warning, rms_calcul, max_calcul,
                rms_controle, max_controle, unite
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                revision_id, representation_id, calage["client_key"], calage["reference_client_key"],
                calage["mobile_kind"], calage["mobile_client_key"], calage["methode"], calage["etat"],
                calage["tolerance"], calage["validated"], calage["demonstrative"], calage["adjustment"],
                calage["note"], calage["warning"], calage["rms_calcul"], calage["max_calcul"],
                calage["rms_controle"], calage["max_controle"], calage["unite"],
            ),
        ).fetchone()[0])
        for mark in calage["marks"]:
            conn.execute(
                """
                INSERT INTO implantation.repere (
                    calage_id, revision_id, client_key, label, source_client_key,
                    source_x, source_y, target_x, target_y, target_origin, target_client_key,
                    target_native_x, target_native_y, referential_label, role, active,
                    obsolete, obsolete_reason, residual_dx, residual_dy, residual_distance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    calage_id, revision_id, mark["client_key"], mark["label"], mark["source_client_key"],
                    mark["source_x"], mark["source_y"], mark["target_x"], mark["target_y"],
                    mark["target_origin"], mark["target_client_key"], mark["target_native_x"],
                    mark["target_native_y"], mark["referential_label"], mark["role"], mark["active"],
                    mark["obsolete"], mark["obsolete_reason"], mark["residual_dx"], mark["residual_dy"],
                    mark["residual_distance"],
                ),
            )
    _write_calibration(conn, referentiel_id, representation_id, revision_id, payload.get("calibration"), actor)
    conn.execute(
        """
        UPDATE implantation.revision
        SET write_version = write_version + 1, saved_at = now(), saved_by = ?
        WHERE id = ? AND etat = 'brouillon'
        """,
        (actor, revision_id),
    )
    conn.execute(
        """
        UPDATE implantation.representation
        SET updated_at = now(), updated_by = ?
        WHERE id = ?
        """,
        (actor, representation_id),
    )
    return notices


def _write_calibration(conn, referentiel_id: int, representation_id: int, revision_id: int, calibration, actor: str) -> None:
    conn.execute("DELETE FROM implantation.revision_calibration WHERE revision_id = ?", (revision_id,))
    if not calibration:
        return
    factor = _positive(calibration.get("factor"), "facteur métrique")
    graphic = _positive(calibration.get("graphic_distance"), "distance graphique")
    real = _positive(calibration.get("real_distance"), "distance réelle")
    point = (
        _finite(calibration.get("ax")), _finite(calibration.get("ay")),
        _finite(calibration.get("bx")), _finite(calibration.get("by")),
    )
    origin = _text(calibration.get("origin"), "")
    current = conn.execute(
        """
        SELECT id, numero, factor, ax, ay, bx, by, graphic_distance, real_distance, origin
        FROM implantation.calibration_definition
        WHERE referentiel_id = ? AND etat = 'en_vigueur'
        """,
        (referentiel_id,),
    ).fetchone()
    same = current is not None and all(
        abs(float(current[column]) - value) <= 1e-9
        for column, value in zip(("factor", "ax", "ay", "bx", "by", "graphic_distance", "real_distance"), (factor, *point, graphic, real))
    ) and (current["origin"] or "") == origin
    if same:
        definition_id = int(current["id"])
    else:
        if current is not None:
            conn.execute(
                "UPDATE implantation.calibration_definition SET etat = 'remplacee' WHERE id = ?",
                (int(current["id"]),),
            )
            numero = int(current["numero"]) + 1
        else:
            numero = 1
        definition_id = int(conn.execute(
            """
            INSERT INTO implantation.calibration_definition (
                referentiel_id, numero, etat, ax, ay, bx, by,
                graphic_distance, real_distance, factor, origin, created_by
            ) VALUES (?, ?, 'en_vigueur', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (referentiel_id, numero, *point, graphic, real, factor, origin, actor),
        ).fetchone()[0])
    conn.execute(
        """
        INSERT INTO implantation.revision_calibration (
            revision_id, definition_id, referentiel_id, factor, ax, ay, bx, by,
            graphic_distance, real_distance, origin, directional_caution
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            revision_id, definition_id, referentiel_id, factor, *point, graphic, real, origin,
            bool(calibration.get("directional_caution")),
        ),
    )
    check = calibration.get("check")
    if isinstance(check, dict):
        conn.execute(
            "DELETE FROM implantation.calibration_controle WHERE representation_id = ?",
            (representation_id,),
        )
        conn.execute(
            """
            INSERT INTO implantation.calibration_controle (
                representation_id, definition_id, graphic_distance, predicted_meters,
                expected_meters, delta_meters, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                representation_id, definition_id,
                _finite(check.get("graphic_distance")), _finite(check.get("predicted_meters")),
                _finite(check.get("expected_meters")), _finite(check.get("delta_meters")), actor,
            ),
        )


def open_published_revision(revision_id: int) -> dict:
    with _session() as conn:
        return _read(conn, 0, revision_id=int(revision_id))


def _read(conn, assemblage_id: int, *, revision_id: int | None = None) -> dict:
    if revision_id is None:
        clause = "representation.id = ? AND revision.etat = 'brouillon'"
        params = (int(assemblage_id),)
        missing = "Assemblage introuvable."
    else:
        clause = "revision.id = ? AND revision.etat = 'publiee'"
        params = (int(revision_id),)
        missing = "Révision publiée introuvable."
    head = conn.execute(
        f"""
        SELECT representation.id, representation.nom, representation.affaire_rst_id,
               representation.referentiel_id, referentiel.libelle AS referentiel_libelle,
               referentiel.nature AS referentiel_nature,
               revision.id AS revision_id, revision.numero AS revision_numero,
               revision.etat, revision.write_version, revision.saved_at,
               revision.nom AS publication_nom, revision.description AS publication_description
        FROM implantation.representation
        JOIN implantation.referentiel ON referentiel.id = representation.referentiel_id
        JOIN implantation.revision ON revision.representation_id = representation.id
        WHERE {clause}
        """,
        params,
    ).fetchone()
    if head is None:
        raise ImplantationError(404, missing)
    revision_id = int(head["revision_id"])
    groups = []
    for row in conn.execute(
        """
        SELECT client_key, nom, visible, locked, a, b, c, d, e, f, center_x, center_y
        FROM implantation.groupe WHERE revision_id = ? ORDER BY id
        """,
        (revision_id,),
    ).fetchall():
        groups.append({
            "client_key": row["client_key"],
            "nom": row["nom"],
            "visible": bool(row["visible"]),
            "locked": bool(row["locked"]),
            "matrix": _matrix(row),
            "center_x": row["center_x"],
            "center_y": row["center_y"],
        })
    layers = []
    for row in conn.execute(
        """
        SELECT calque.client_key, calque.nom, calque.role, calque.kind, calque.ordre,
               calque.visible, calque.opacity, calque.locked, groupe.client_key AS groupe_client_key,
               calque.document_id, calque.demande_id, calque.document_version, calque.page_number,
               calque.source_name, calque.source_path, calque.a, calque.b, calque.c, calque.d,
               calque.e, calque.f, calque.center_x, calque.center_y,
               calque.crop_x, calque.crop_y, calque.crop_width, calque.crop_height,
               calque.empreinte_sha256, calque.largeur_native, calque.hauteur_native,
               calque.transformation_reference_id, calque.reprise
        FROM implantation.calque
        LEFT JOIN implantation.groupe ON groupe.id = calque.groupe_id
        WHERE calque.revision_id = ?
        ORDER BY calque.ordre, calque.id
        """,
        (revision_id,),
    ).fetchall():
        available = _source_available(row["source_path"])
        layers.append({
            "client_key": row["client_key"],
            "nom": row["nom"],
            "role": row["role"],
            "kind": row["kind"],
            "ordre": row["ordre"],
            "visible": bool(row["visible"]),
            "opacity": row["opacity"],
            "locked": bool(row["locked"]),
            "groupe_client_key": row["groupe_client_key"],
            "document_id": row["document_id"],
            "demande_id": row["demande_id"],
            "document_version": row["document_version"] or "",
            "page_number": row["page_number"],
            "source_name": row["source_name"] or "",
            "source_path": row["source_path"] or "",
            "source_unavailable": not available,
            "matrix": _matrix(row),
            "center_x": row["center_x"],
            "center_y": row["center_y"],
            "crop": None if row["crop_width"] is None else {
                "x": row["crop_x"], "y": row["crop_y"],
                "width": row["crop_width"], "height": row["crop_height"],
            },
            "empreinte_sha256": row["empreinte_sha256"] or "",
            "largeur_native": row["largeur_native"],
            "hauteur_native": row["hauteur_native"],
            "transformation_reference_id": None if row["transformation_reference_id"] is None else int(row["transformation_reference_id"]),
            "reprise": bool(row["reprise"]),
        })
    calages = []
    for row in conn.execute(
        """
        SELECT id, client_key, reference_client_key, mobile_kind, mobile_client_key, methode,
               etat, tolerance, validated, demonstrative, adjustment, note, warning,
               rms_calcul, max_calcul, rms_controle, max_controle, unite
        FROM implantation.calage WHERE revision_id = ? ORDER BY id
        """,
        (revision_id,),
    ).fetchall():
        marks = []
        for mark in conn.execute(
            """
            SELECT client_key, label, source_client_key, source_x, source_y, target_x, target_y,
                   target_origin, target_client_key, target_native_x, target_native_y,
                   referential_label, role, active, obsolete, obsolete_reason,
                   residual_dx, residual_dy, residual_distance
            FROM implantation.repere WHERE calage_id = ? ORDER BY id
            """,
            (int(row["id"]),),
        ).fetchall():
            residual = None
            if mark["residual_distance"] is not None:
                residual = {
                    "dx": mark["residual_dx"],
                    "dy": mark["residual_dy"],
                    "distance": mark["residual_distance"],
                }
            marks.append({
                "client_key": mark["client_key"],
                "label": mark["label"],
                "source_client_key": mark["source_client_key"],
                "source_x": mark["source_x"],
                "source_y": mark["source_y"],
                "target_x": mark["target_x"],
                "target_y": mark["target_y"],
                "target_origin": mark["target_origin"],
                "target_client_key": mark["target_client_key"],
                "target_native_x": mark["target_native_x"],
                "target_native_y": mark["target_native_y"],
                "referential_label": mark["referential_label"] or "",
                "role": mark["role"],
                "active": bool(mark["active"]),
                "obsolete": bool(mark["obsolete"]),
                "obsolete_reason": mark["obsolete_reason"] or "",
                "residual": residual,
            })
        calages.append({
            "client_key": row["client_key"],
            "reference_client_key": row["reference_client_key"],
            "mobile_kind": row["mobile_kind"],
            "mobile_client_key": row["mobile_client_key"],
            "methode": row["methode"],
            "etat": row["etat"],
            "tolerance": row["tolerance"],
            "validated": bool(row["validated"]),
            "demonstrative": bool(row["demonstrative"]),
            "adjustment": row["adjustment"],
            "note": row["note"] or "",
            "warning": row["warning"] or "",
            "rms_calcul": row["rms_calcul"],
            "max_calcul": row["max_calcul"],
            "rms_controle": row["rms_controle"],
            "max_controle": row["max_controle"],
            "unite": row["unite"] or "px",
            "marks": marks,
        })
    calibration_row = conn.execute(
        """
        SELECT factor, ax, ay, bx, by, graphic_distance, real_distance, origin, directional_caution
        FROM implantation.revision_calibration WHERE revision_id = ?
        """,
        (revision_id,),
    ).fetchone()
    calibration = None
    if calibration_row is not None:
        check = conn.execute(
            """
            SELECT graphic_distance, predicted_meters, expected_meters, delta_meters
            FROM implantation.calibration_controle
            WHERE representation_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (int(head["id"]),),
        ).fetchone()
        calibration = {
            "factor": calibration_row["factor"],
            "ax": calibration_row["ax"],
            "ay": calibration_row["ay"],
            "bx": calibration_row["bx"],
            "by": calibration_row["by"],
            "graphic_distance": calibration_row["graphic_distance"],
            "real_distance": calibration_row["real_distance"],
            "origin": calibration_row["origin"] or "",
            "directional_caution": bool(calibration_row["directional_caution"]),
            "check": None if check is None else {
                "graphic_distance": check["graphic_distance"],
                "predicted_meters": check["predicted_meters"],
                "expected_meters": check["expected_meters"],
                "delta_meters": check["delta_meters"],
            },
        }
    spatial = annotate_layers(conn, int(head["referentiel_id"]), layers)
    return {
        "id": int(head["id"]),
        "nom": head["nom"],
        "affaire_id": int(head["affaire_rst_id"]),
        "referentiel_id": int(head["referentiel_id"]),
        "referentiel_libelle": head["referentiel_libelle"],
        "referentiel_nature": head["referentiel_nature"],
        "revision_id": int(head["revision_id"]),
        "revision_numero": int(head["revision_numero"]),
        "publication_nom": head["publication_nom"] or "",
        "publication_description": head["publication_description"] or "",
        "etat": head["etat"],
        "write_version": int(head["write_version"]),
        "saved_at": None if head["saved_at"] is None else head["saved_at"].isoformat(),
        "layers": layers,
        "groups": groups,
        "calages": calages,
        "calibration": calibration,
        "publications": _publications(conn, int(head["id"])),
        "origine_a_valider": spatial["origine_a_valider"],
        "divergences": spatial["divergences"],
        "spatial_notices": [],
    }


def _publications(conn, representation_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, numero, nom, description, saved_at, saved_by
        FROM implantation.revision
        WHERE representation_id = ? AND etat = 'publiee'
        ORDER BY numero
        """,
        (representation_id,),
    ).fetchall()
    return [
        {
            "id": int(row["id"]),
            "numero": int(row["numero"]),
            "nom": row["nom"] or "",
            "description": row["description"] or "",
            "saved_at": None if row["saved_at"] is None else row["saved_at"].isoformat(),
            "saved_by": row["saved_by"] or "",
        }
        for row in rows
    ]


def _groups(rows: list) -> list[dict]:
    seen = set()
    result = []
    for row in rows:
        key = _key(row.get("client_key"), "groupe")
        if key in seen:
            raise ImplantationError(422, "Groupe en double.")
        seen.add(key)
        matrix = _require_matrix(row.get("matrix"))
        result.append({
            "client_key": key,
            "nom": _text(row.get("nom"), "Groupe"),
            "visible": bool(row.get("visible", True)),
            "locked": bool(row.get("locked", False)),
            "matrix": matrix,
            "center_x": _finite((row.get("center") or {}).get("x", row.get("center_x"))),
            "center_y": _finite((row.get("center") or {}).get("y", row.get("center_y"))),
        })
    return result


def _layers(conn, affaire: dict, rows: list, group_keys: set[str]) -> list[dict]:
    seen = set()
    result = []
    for row in rows:
        key = _key(row.get("client_key"), "calque")
        if key in seen:
            raise ImplantationError(422, "Calque en double.")
        seen.add(key)
        group_key = row.get("groupe_client_key") or None
        if group_key and group_key not in group_keys:
            raise ImplantationError(422, "Le calque cite un groupe d'une autre révision.")
        kind = row.get("kind")
        role = row.get("role")
        if kind not in {"image", "pdf"} or role not in {"technique", "reperage"}:
            raise ImplantationError(422, "Calque incomplet.")
        opacity = _finite(row.get("opacity", 1))
        if opacity < 0 or opacity > 1:
            raise ImplantationError(422, "Opacité hors limites.")
        source = _resolve_source(conn, affaire, row)
        crop = row.get("crop")
        if crop in (None, {}):
            crop_values = (None, None, None, None)
        else:
            crop_values = (
                _finite(crop.get("x")), _finite(crop.get("y")),
                _positive(crop.get("width"), "recadrage"), _positive(crop.get("height"), "recadrage"),
            )
        result.append({
            "client_key": key,
            "nom": _text(row.get("nom"), "Calque"),
            "role": role,
            "kind": kind,
            "ordre": int(row.get("ordre") or 0),
            "visible": bool(row.get("visible", True)),
            "opacity": opacity,
            "locked": bool(row.get("locked", False)),
            "groupe_client_key": group_key,
            **source,
            "matrix": _require_matrix(row.get("matrix")),
            "center_x": _finite((row.get("center") or {}).get("x", row.get("center_x"))),
            "center_y": _finite((row.get("center") or {}).get("y", row.get("center_y"))),
            "crop_x": crop_values[0],
            "crop_y": crop_values[1],
            "crop_width": crop_values[2],
            "crop_height": crop_values[3],
            "spatial_edit": bool(row.get("spatial_edit")),
            "conserver_matrice": bool(row.get("conserver_matrice")),
        })
    return result


def _resolve_source(conn, affaire: dict, row: dict) -> dict:
    document_id = row.get("document_id")
    path = normalize_stored_path(row.get("source_path") or "")
    if document_id not in (None, ""):
        found = conn.execute(
            """
            SELECT demande_documents.id, demande_documents.demande_id,
                   demande_documents.version, demande_documents.stored_path
            FROM demande_documents
            JOIN demandes ON demandes.id = demande_documents.demande_id
            WHERE demande_documents.id = ? AND demandes.affaire_rst_id = ?
            """,
            (int(document_id), affaire["id"]),
        ).fetchone()
        if found is None:
            raise ImplantationError(422, "Le document n'appartient pas à l'affaire.")
        stored = normalize_stored_path(found["stored_path"] or "")
        return {
            "document_id": int(found["id"]),
            "demande_id": int(found["demande_id"]),
            "document_version": str(found["version"] or row.get("document_version") or ""),
            "source_path": stored or path,
            "source_name": _text(row.get("source_name"), stored.rsplit("/", 1)[-1]),
            "page_number": _page(row.get("page_number")),
        }
    if not path:
        raise ImplantationError(422, "Le calque n'a pas de référence documentaire.")
    match = conn.execute(
        """
        SELECT demande_documents.id, demande_documents.demande_id,
               demande_documents.version, demande_documents.stored_path
        FROM demande_documents
        JOIN demandes ON demandes.id = demande_documents.demande_id
        WHERE demandes.affaire_rst_id = ?
        """,
        (affaire["id"],),
    ).fetchall()
    for found in match:
        if normalize_stored_path(found["stored_path"] or "") == path:
            return {
                "document_id": int(found["id"]),
                "demande_id": int(found["demande_id"]),
                "document_version": str(found["version"] or ""),
                "source_path": path,
                "source_name": _text(row.get("source_name"), path.rsplit("/", 1)[-1]),
                "page_number": _page(row.get("page_number")),
            }
    allowed = {
        normalize_stored_path(item.get("path"))
        for item in list_affaire_plan_images(affaire["reference"]).get("files") or []
    }
    if path not in allowed:
        raise ImplantationError(422, "La référence documentaire est inconnue.")
    return {
        "document_id": None,
        "demande_id": None,
        "document_version": _text(row.get("document_version"), ""),
        "source_path": path,
        "source_name": _text(row.get("source_name"), path.rsplit("/", 1)[-1]),
        "page_number": _page(row.get("page_number")),
    }


def _calages(rows: list) -> list[dict]:
    seen = set()
    result = []
    for row in rows:
        key = _key(row.get("client_key"), "calage")
        if key in seen:
            raise ImplantationError(422, "Calage en double.")
        seen.add(key)
        state = row.get("etat") or "non_evaluee"
        method = row.get("methode") or "similitude"
        kind = row.get("mobile_kind") or "layer"
        if state not in {"non_evaluee", "calculee", "validee_manuellement", "obsolete"}:
            raise ImplantationError(422, "État de calage inconnu.")
        if method not in {"translation", "rigide", "similitude", "affine"} or kind not in {"layer", "group"}:
            raise ImplantationError(422, "Calage incomplet.")
        report = row.get("report") or {}
        marks = []
        mark_keys = set()
        for mark in row.get("marks") or []:
            mark_key = _key(mark.get("client_key"), "repere")
            if mark_key in mark_keys:
                raise ImplantationError(422, "Repère en double.")
            mark_keys.add(mark_key)
            residual = mark.get("residual") or {}
            marks.append({
                "client_key": mark_key,
                "label": _text(mark.get("label"), mark_key),
                "source_client_key": mark.get("source_client_key") or None,
                "source_x": _finite(mark.get("source_x")),
                "source_y": _finite(mark.get("source_y")),
                "target_x": _finite(mark.get("target_x")),
                "target_y": _finite(mark.get("target_y")),
                "target_origin": mark.get("target_origin") if mark.get("target_origin") in {"referentiel", "calque", "saisie"} else "saisie",
                "target_client_key": mark.get("target_client_key") or None,
                "target_native_x": _optional_finite(mark.get("target_native_x")),
                "target_native_y": _optional_finite(mark.get("target_native_y")),
                "referential_label": _text(mark.get("referential_label"), ""),
                "role": "controle" if mark.get("role") == "controle" else "calcul",
                "active": bool(mark.get("active", True)),
                "obsolete": bool(mark.get("obsolete", False)),
                "obsolete_reason": _text(mark.get("obsolete_reason"), ""),
                "residual_dx": _optional_finite(residual.get("dx")),
                "residual_dy": _optional_finite(residual.get("dy")),
                "residual_distance": _optional_finite(residual.get("distance")),
            })
        result.append({
            "client_key": key,
            "reference_client_key": row.get("reference_client_key") or None,
            "mobile_kind": kind,
            "mobile_client_key": row.get("mobile_client_key") or None,
            "methode": method,
            "etat": state,
            "tolerance": _optional_finite(row.get("tolerance")),
            "validated": bool(row.get("validated", False)),
            "demonstrative": bool(row.get("demonstrative", False)),
            "adjustment": row.get("adjustment") if row.get("adjustment") in {"minimal", "surabondant"} else None,
            "note": _text(row.get("note"), ""),
            "warning": _text(row.get("warning"), ""),
            "rms_calcul": _optional_finite(report.get("rms_calcul", row.get("rms_calcul"))),
            "max_calcul": _optional_finite(report.get("max_calcul", row.get("max_calcul"))),
            "rms_controle": _optional_finite(report.get("rms_controle", row.get("rms_controle"))),
            "max_controle": _optional_finite(report.get("max_controle", row.get("max_controle"))),
            "unite": _text(row.get("unite"), "px"),
            "marks": marks,
        })
    return result


def _trace(conn, representation_id: int, action: str, actor: str, detail: str) -> None:
    conn.execute(
        """
        INSERT INTO implantation.trace (representation_id, action, acteur, detail)
        VALUES (?, ?, ?, ?)
        """,
        (representation_id, action, actor, detail),
    )


def _summary(row) -> dict:
    return {
        "id": int(row["id"]),
        "nom": row["nom"],
        "etat": row["etat"],
        "write_version": int(row["write_version"]),
        "saved_at": None if row["saved_at"] is None else row["saved_at"].isoformat(),
    }


def _matrix(row) -> dict:
    return {"a": row["a"], "b": row["b"], "c": row["c"], "d": row["d"], "e": row["e"], "f": row["f"]}


def _require_matrix(matrix: dict | None) -> tuple:
    matrix = matrix or {}
    values = tuple(_finite(matrix.get(name)) for name in ("a", "b", "c", "d", "e", "f"))
    try:
        assert_stable_matrix(*values)
    except ValueError as exc:
        raise ImplantationError(422, "Matrice instable.") from exc
    return values


def _source_available(path: str) -> bool:
    normalized = normalize_stored_path(path)
    if not normalized:
        return False
    parts = [segment for segment in normalized.split("/") if segment and segment not in {".", ".."}]
    target = STORAGE_ROOT.joinpath(*parts)
    try:
        target.resolve().relative_to(STORAGE_ROOT.resolve())
    except (OSError, ValueError):
        return False
    return target.is_file()


def _page(value):
    if value in (None, ""):
        return None
    return int(value)


def _name(value) -> str:
    name = _text(value, "")
    if not name:
        raise ImplantationError(422, "Le nom de l'assemblage est requis.")
    return name


def _key(value, label: str) -> str:
    key = _text(value, "")
    if not key:
        raise ImplantationError(422, f"Identifiant de {label} manquant.")
    return key


def _text(value, default: str) -> str:
    if value is None:
        return default
    return str(value).strip() or default


def _finite(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ImplantationError(422, "Valeur numérique invalide.") from exc
    if number != number or number in {float("inf"), float("-inf")}:
        raise ImplantationError(422, "Valeur numérique invalide.")
    return number


def _optional_finite(value):
    if value is None or value == "":
        return None
    return _finite(value)


def _positive(value, label: str) -> float:
    number = _finite(value)
    if number <= 0:
        raise ImplantationError(422, f"{label} invalide.")
    return number
