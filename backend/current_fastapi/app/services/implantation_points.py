"""Points d'implantation dans le référentiel de l'affaire.

Le rattachement à une révision publiée est explicite. Une mise à jour
graphique ne le change pas. L'association désigne une ligne PMT déjà
enregistrée et n'en crée pas une autre.
"""
from __future__ import annotations

import json

from app.services.feuille_rapport_validation_service import is_feuille_rapport_locked
from app.services.point_metier import business_point_label, identity_token, plan_point_label, sheet_point_label
from app.core.domain_connection import DatabaseIntegrityError
from app.services.implantation_ddl_graphic import POSITIONS, SYMBOLS
from app.services.implantation_store import (
    ImplantationError,
    _read,
    _session,
    _atomic,
)

_SYMBOLS = set(SYMBOLS)
_POSITIONS = set(POSITIONS)
_STATES = {"previsionnel", "realise"}
_GRAPHIC_COLUMNS = """
    remplissage, couleur_contour, couleur_remplissage, couleur_texte,
    taille, epaisseur, rotation, libelle_visible, taille_texte, position_libelle,
    decalage_libelle, rotation_texte, taille_rapport, epaisseur_rapport,
    taille_texte_rapport, decalage_libelle_rapport
"""


def list_published(affaire_id: int) -> list[dict]:
    with _session() as conn:
        rows = conn.execute(
            """
            SELECT representation.id AS representation_id, representation.nom,
                   representation.referentiel_id, revision.id AS revision_id, revision.numero,
                   revision.nom AS publication_nom, revision.description AS publication_description,
                   revision.saved_at
            FROM implantation.representation
            JOIN implantation.revision ON revision.representation_id = representation.id
            WHERE representation.affaire_rst_id = ? AND revision.etat = 'publiee'
            ORDER BY representation.nom, revision.numero
            """,
            (int(affaire_id),),
        ).fetchall()
    return [_published_row(row) for row in rows]


def list_points(representation_id: int, revision_id: int | None = None) -> list[dict]:
    with _session() as conn:
        referentiel_id = _referentiel_of(conn, representation_id)
        points = _points(conn, referentiel_id)
        if revision_id is None:
            return points
        _require_published_revision(conn, representation_id, revision_id)
        selected = int(revision_id)
        return [point for point in points if point["revision_id"] == selected]


def list_affaire_points(affaire_id: int, filters: dict | None = None) -> list[dict]:
    with _session() as conn:
        _affaire_exists(conn, affaire_id)
        points = _affaire_points(conn, affaire_id)
        from app.services.implantation_spatial import annotate_points
        annotate_points(conn, points)
    return [point for point in points if _matches(point, filters or {})]


def create_point(representation_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        referentiel_id, affaire_id = _published_referentiel(conn, representation_id)
        revision_id = _require_published_revision(conn, representation_id, payload.get("revision_id"))
        columns = [
            "referentiel_id", "affaire_rst_id", "revision_id", "client_key", "identification",
            "symbole", "couleur", "etat", "x", "y", "created_by", "updated_by",
        ]
        values = [
            referentiel_id,
            affaire_id,
            revision_id,
            _next_key(conn, referentiel_id),
            _label(payload.get("identification")),
            _symbol(payload.get("symbole")),
            _color(payload.get("couleur")),
            _state(payload.get("etat")),
            _coordinate(payload.get("x")),
            _coordinate(payload.get("y")),
            actor,
            actor,
        ]
        for key, column, parser in _OPTIONAL_FIELDS:
            if key not in payload:
                continue
            columns.append(column)
            values.append(parser(payload.get(key)))
        placeholders = ", ".join("?" for _ in columns)
        point_id = conn.execute(
            f"""
            INSERT INTO implantation.point ({", ".join(columns)})
            VALUES ({placeholders})
            RETURNING id
            """,
            tuple(values),
        ).fetchone()[0]
        _attach_business_point(conn, int(point_id), affaire_id, payload, actor)
        return _one(conn, int(point_id))

    return _atomic(work)


def update_point(point_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        assignments = []
        values = []
        for key, column, parser in _WRITABLE_FIELDS:
            if key not in payload:
                continue
            assignments.append(f"{column} = ?")
            values.append(parser(payload.get(key)))
        if assignments:
            assignments.extend(["updated_at = now()", "updated_by = ?"])
            values.extend([actor, int(point_id)])
            conn.execute(
                f"UPDATE implantation.point SET {', '.join(assignments)} WHERE id = ?",
                tuple(values),
            )
        return _one(conn, int(point_id))

    return _atomic(work)


def delete_point(point_id: int) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        if current["objet_kind"]:
            raise ImplantationError(409, "Ce point est déjà associé.")
        conn.execute("DELETE FROM implantation.point WHERE id = ?", (int(point_id),))
        return {"id": int(point_id), "deleted": True}

    return _atomic(work)


def attach_revision(point_id: int, revision_id: int, actor: str) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        if current["revision_id"] is not None:
            raise ImplantationError(409, "Cette implantation est déjà rattachée à une révision.")
        revision = _compatible_revision(conn, current, revision_id)
        before = (current["x"], current["y"], current["feuille_id"], current["objet_cle"], current["objet_kind"])
        conn.execute(
            """
            UPDATE implantation.point
            SET revision_id = ?, updated_at = now(), updated_by = ?
            WHERE id = ? AND revision_id IS NULL
            """,
            (revision["id"], actor, int(point_id)),
        )
        saved = _one(conn, int(point_id))
        after = (saved["x"], saved["y"], saved["feuille_id"], saved["objet_cle"], saved["objet_kind"])
        if saved["revision_id"] != revision["id"] or after != before:
            raise ImplantationError(409, "Le rattachement n'a pas été appliqué.")
        return saved

    return _atomic(work)


def read_plan_general(affaire_id: int) -> dict | None:
    with _session() as conn:
        _affaire_exists(conn, affaire_id)
        return _plan_row(conn, affaire_id)


def designate_plan_general(affaire_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        _affaire_exists(conn, affaire_id)
        revision = _plan_revision(conn, affaire_id, payload.get("representation_id"), payload.get("revision_id"))
        existing = _plan_row(conn, affaire_id)
        if existing is None:
            conn.execute(
                """
                INSERT INTO implantation.plan_general (
                    affaire_rst_id, representation_id, revision_id, created_by, updated_by
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (int(affaire_id), revision["representation_id"], revision["id"], actor, actor),
            )
        else:
            conn.execute(
                """
                UPDATE implantation.plan_general
                SET representation_id = ?, revision_id = ?, updated_at = now(), updated_by = ?
                WHERE affaire_rst_id = ?
                """,
                (revision["representation_id"], revision["id"], actor, int(affaire_id)),
            )
        return _plan_row(conn, affaire_id)

    return _atomic(work)


def pmt_context(feuille_id: int) -> dict:
    with _session() as conn:
        feuille = _feuille(conn, feuille_id)
        rows = conn.execute(
            """
            SELECT representation.id AS representation_id, representation.nom,
                   representation.referentiel_id, revision.id AS revision_id, revision.numero,
                   revision.nom AS publication_nom, revision.description AS publication_description,
                   revision.saved_at
            FROM implantation.representation
            JOIN implantation.revision ON revision.representation_id = representation.id
            WHERE representation.affaire_rst_id = ? AND revision.etat = 'publiee'
            ORDER BY representation.nom, revision.numero
            """,
            (feuille["affaire_id"],),
        ).fetchall()
        return {
            "feuille_id": feuille["id"],
            "affaire_id": feuille["affaire_id"],
            "feuille_reference": feuille["reference"],
            "intervention_reference": feuille["intervention_reference"],
            "sondages": feuille["sondages"],
            "selection": _sheet_selection(feuille["payload"]),
            "metier": {"code": "PMT", "designation": "Point de mesure PMT"},
            "publications": [_published_row(row) for row in rows],
        }


def associate_point(point_id: int, payload: dict, actor: str) -> dict:
    def work(conn):
        current = _owned(conn, point_id)
        cle = str(payload.get("objet_cle") or "").strip()
        if not cle:
            conn.execute(
                """
                UPDATE implantation.point
                SET objet_kind = '', feuille_id = NULL, objet_cle = '',
                    updated_at = now(), updated_by = ?
                WHERE id = ?
                """,
                (actor, int(point_id)),
            )
            return _one(conn, int(point_id))
        feuille = _feuille(conn, int(payload.get("feuille_id") or 0))
        if feuille["affaire_id"] != current["affaire_id"]:
            raise ImplantationError(422, "Le point métier n'appartient pas à l'affaire du plan.")
        row = next((item for item in feuille["sondages"] if item["cle"] == cle), None)
        if row is None:
            raise ImplantationError(422, "Point métier introuvable.")
        try:
            conn.execute(
                """
                UPDATE implantation.point
                SET objet_kind = 'pmt_ligne', feuille_id = ?, objet_cle = ?,
                    identification = ?, updated_at = now(), updated_by = ?
                WHERE id = ?
                """,
                (feuille["id"], cle, row["identification"], actor, int(point_id)),
            )
        except DatabaseIntegrityError as exc:
            raise ImplantationError(409, "Ce point métier est déjà implanté.") from exc
        return _one(conn, int(point_id))

    return _atomic(work)


def _record_prepared_document(conn, feuille: dict, document: dict, points: list, existing, previous_records: list) -> None:
    """Enregistre le contenu préparé dans l'empreinte commune, seulement s'il change."""
    from app.services.document_signatures import canonical_restitution, merge_prepared_restitution, restitution_from_records

    payload = feuille.get("payload") if isinstance(feuille.get("payload"), dict) else {}
    stored = canonical_restitution(payload.get("implantation_documentaire"))
    if stored is not None and len(stored["vues"]) > 1:
        return
    view = stored["vues"][0] if stored else {}
    representation_id = int(document["id"])
    revision_id = int(document["revision_id"])
    same_publication = (
        stored is not None
        and stored["publication"]["representation_id"] == representation_id
        and stored["publication"]["revision_id"] == revision_id
    )
    orientation = view.get("orientation", "") if same_publication else ""
    cadrage = view.get("cadrage") if same_publication else {}
    legende = view.get("legende") if same_publication else {}
    composition = view.get("composition") if same_publication else {}
    prepared = restitution_from_records(
        representation_id=representation_id,
        revision_id=revision_id,
        records=points,
        orientation=orientation,
        cadrage=cadrage,
        legende=legende,
        composition=composition,
    )
    previous = None
    if existing is not None:
        previous = restitution_from_records(
            representation_id=existing["representation_id"],
            revision_id=existing["revision_id"],
            records=previous_records,
            orientation=orientation,
            cadrage=cadrage,
            legende=legende,
            composition=composition,
        )
    merged = merge_prepared_restitution(payload, previous, prepared)
    if merged is payload:
        return
    from app.services.pmt_relational import store_pmt_operational_payload

    store_pmt_operational_payload(conn, int(feuille["id"]), merged, "PMT")


def prepare_restitution(feuille_id: int, revision_id: int, actor: str) -> dict:
    with _session() as conn:
        preview = _feuille(conn, feuille_id)
        locked = is_feuille_rapport_locked(preview["payload"])
    if locked:
        def freeze(conn):
            conn.execute(
                "UPDATE implantation.restitution SET figee = true WHERE feuille_id = ?",
                (int(feuille_id),),
            )
        _atomic(freeze)
        raise ImplantationError(409, "La restitution du rapport émis est figée.")

    def work(conn):
        feuille = _feuille(conn, feuille_id)
        if is_feuille_rapport_locked(feuille["payload"]):
            raise ImplantationError(409, "La restitution du rapport émis est figée.")
        document = _read(conn, 0, revision_id=int(revision_id))
        if int(document["affaire_id"]) != feuille["affaire_id"]:
            raise ImplantationError(422, "La révision publiée n'appartient pas à l'affaire.")
        if document.get("etat") not in (None, "publiee"):
            raise ImplantationError(422, "La restitution exige une révision publiée.")
        associated = [
            point for point in _affaire_points(conn, feuille["affaire_id"])
            if point["feuille_id"] == feuille["id"]
        ]
        selected_revision = int(document["revision_id"])
        selected_referentiel = int(document["referentiel_id"])
        points = [
            point for point in associated
            if point["revision_id"] == selected_revision and point["referentiel_id"] == selected_referentiel
        ]
        exclus = [
            _exclusion(point, selected_revision)
            for point in associated
            if point["id"] not in {item["id"] for item in points}
        ]
        if not points:
            if exclus:
                raise ImplantationError(422, _exclusion_message(exclus))
            raise ImplantationError(422, "Aucun sondage n'est positionné sur ce plan.")
        existing = conn.execute(
            "SELECT id, revision_id, representation_id FROM implantation.restitution WHERE feuille_id = ?",
            (feuille["id"],),
        ).fetchone()
        previous_records = []
        if existing is not None:
            previous_records = [
                dict(row) for row in conn.execute(
                    """
                    SELECT point_id, identification, symbole, couleur, etat, x, y,
                           remplissage, couleur_contour, couleur_remplissage, couleur_texte,
                           taille, epaisseur, rotation, libelle_visible, taille_texte, position_libelle,
                           decalage_libelle, rotation_texte, taille_rapport, epaisseur_rapport,
                           taille_texte_rapport, decalage_libelle_rapport
                    FROM implantation.restitution_point
                    WHERE restitution_id = ?
                    ORDER BY id
                    """,
                    (int(existing["id"]),),
                ).fetchall()
            ]
        if existing is None:
            restitution_id = conn.execute(
                """
                INSERT INTO implantation.restitution (
                    feuille_id, revision_id, representation_id, created_by
                ) VALUES (?, ?, ?, ?)
                RETURNING id
                """,
                (feuille["id"], int(document["revision_id"]), int(document["id"]), actor),
            ).fetchone()[0]
        else:
            restitution_id = int(existing["id"])
            conn.execute(
                """
                UPDATE implantation.restitution
                SET revision_id = ?, representation_id = ?, figee = false
                WHERE id = ?
                """,
                (int(document["revision_id"]), int(document["id"]), restitution_id),
            )
            conn.execute(
                "DELETE FROM implantation.restitution_point WHERE restitution_id = ?",
                (restitution_id,),
            )
        for point in points:
            conn.execute(
                """
                INSERT INTO implantation.restitution_point (
                    restitution_id, point_id, identification, symbole, couleur, etat, x, y,
                    remplissage, couleur_contour, couleur_remplissage, couleur_texte,
                    taille, epaisseur, rotation, libelle_visible, taille_texte, position_libelle,
                    decalage_libelle, rotation_texte, taille_rapport, epaisseur_rapport,
                    taille_texte_rapport, decalage_libelle_rapport
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    restitution_id, point["id"], point["identification"], point["symbole"],
                    point["couleur"], point["etat"], point["x"], point["y"],
                    point["remplissage"], point["couleur_contour"], point["couleur_remplissage"],
                    point["couleur_texte"], point["taille"], point["epaisseur"], point["rotation"],
                    point["libelle_visible"], point["taille_texte"], point["position_libelle"],
                    point["decalage_libelle"], point["rotation_texte"], point["taille_rapport"],
                    point["epaisseur_rapport"], point["taille_texte_rapport"],
                    point["decalage_libelle_rapport"],
                ),
            )
        _record_prepared_document(
            conn,
            feuille,
            document,
            points,
            existing,
            previous_records,
        )
        return int(feuille["id"]), exclus

    saved_id, exclus = _atomic(work)
    document = read_restitution(saved_id)
    document["exclus"] = exclus
    return document


def read_restitution_if_ready(feuille_id: int) -> dict | None:
    with _session() as conn:
        if not _table_ready(conn, "implantation", "restitution"):
            return None
        head = conn.execute(
            "SELECT id FROM implantation.restitution WHERE feuille_id = ?",
            (int(feuille_id),),
        ).fetchone()
    if head is None:
        return None
    return read_restitution(feuille_id)


def read_restitution(feuille_id: int) -> dict:
    with _session() as conn:
        head = conn.execute(
            """
            SELECT id, revision_id, figee
            FROM implantation.restitution WHERE feuille_id = ?
            """,
            (int(feuille_id),),
        ).fetchone()
        if head is None:
            raise ImplantationError(404, "Aucune restitution d'implantation.")
        document = _read(conn, 0, revision_id=int(head["revision_id"]))
        rows = conn.execute(
            f"""
            SELECT point_id, identification, symbole, couleur, etat, x, y,
                   {_GRAPHIC_COLUMNS}
            FROM implantation.restitution_point
            WHERE restitution_id = ?
            ORDER BY id
            """,
            (int(head["id"]),),
        ).fetchall()
        feuille = _feuille(conn, feuille_id)
        document["calages"] = []
        frozen = bool(head["figee"])
        document["restitution"] = {
            "figee": frozen,
            "points": [
                {
                    "id": None if row["point_id"] is None else int(row["point_id"]),
                    "identification": (
                        row["identification"]
                        if frozen
                        else (sheet_point_label(_live_restitution_label(conn, feuille, row) or row["identification"]) or row["identification"])
                    ),
                    "identification_metier": (
                        row["identification"]
                        if frozen
                        else _plan_point_label(_live_restitution_label(conn, feuille, row) or row["identification"])
                    ),
                    "symbole": row["symbole"],
                    "couleur": row["couleur"],
                    "etat": row["etat"],
                    "x": row["x"],
                    "y": row["y"],
                    **_graphic_public(row),
                }
                for row in rows
            ],
        }
        return document


def _attach_business_point(conn, point_id: int, affaire_id: int, payload: dict, actor: str) -> None:
    cle = str(payload.get("objet_cle") or "").strip()
    if not cle:
        return
    feuille = _feuille(conn, int(payload.get("feuille_id") or 0))
    if feuille["affaire_id"] != affaire_id:
        raise ImplantationError(422, "Le point métier n'appartient pas à l'affaire du plan.")
    row = next((item for item in feuille["sondages"] if item["cle"] == cle), None)
    if row is None:
        raise ImplantationError(422, "Point métier introuvable.")
    try:
        conn.execute(
            """
            UPDATE implantation.point
            SET objet_kind = 'pmt_ligne', feuille_id = ?, objet_cle = ?,
                identification = ?, updated_at = now(), updated_by = ?
            WHERE id = ?
            """,
            (feuille["id"], cle, row["identification"], actor, int(point_id)),
        )
    except DatabaseIntegrityError as exc:
        raise ImplantationError(409, "Ce point métier est déjà implanté.") from exc


def _require_published_revision(conn, representation_id: int, revision_id) -> int:
    if revision_id is None or revision_id == "":
        raise ImplantationError(422, "Indiquez la révision publiée de l'implantation.")
    try:
        selected = int(revision_id)
    except (TypeError, ValueError):
        raise ImplantationError(422, "Indiquez la révision publiée de l'implantation.") from None
    row = conn.execute(
        """
        SELECT revision.id
        FROM implantation.revision AS revision
        WHERE revision.id = ? AND revision.representation_id = ? AND revision.etat = 'publiee'
        """,
        (selected, int(representation_id)),
    ).fetchone()
    if row is None:
        raise ImplantationError(422, "La révision publiée n'appartient pas à cet assemblage.")
    return int(row["id"])


def _compatible_revision(conn, point: dict, revision_id) -> dict:
    try:
        selected = int(revision_id)
    except (TypeError, ValueError):
        raise ImplantationError(422, "Choisissez une révision publiée compatible.") from None
    row = conn.execute(
        """
        SELECT revision.id, revision.numero, representation.id AS representation_id, representation.nom
        FROM implantation.revision AS revision
        JOIN implantation.representation AS representation
          ON representation.id = revision.representation_id
        WHERE revision.id = ? AND revision.etat = 'publiee'
          AND representation.referentiel_id = ? AND representation.affaire_rst_id = ?
        """,
        (selected, int(point["referentiel_id"]), int(point["affaire_id"])),
    ).fetchone()
    if row is None:
        raise ImplantationError(422, "Cette révision n'est pas compatible avec l'implantation.")
    return {
        "id": int(row["id"]),
        "numero": int(row["numero"]),
        "representation_id": int(row["representation_id"]),
        "nom": row["nom"],
    }


def _plan_revision(conn, affaire_id: int, representation_id, revision_id) -> dict:
    try:
        selected_representation = int(representation_id)
        selected_revision = int(revision_id)
    except (TypeError, ValueError):
        raise ImplantationError(422, "Désignez une représentation et une révision publiée.") from None
    row = conn.execute(
        """
        SELECT revision.id, representation.id AS representation_id
        FROM implantation.revision AS revision
        JOIN implantation.representation AS representation
          ON representation.id = revision.representation_id
        WHERE revision.id = ? AND revision.representation_id = ? AND revision.etat = 'publiee'
          AND representation.affaire_rst_id = ?
        """,
        (selected_revision, selected_representation, int(affaire_id)),
    ).fetchone()
    if row is None:
        raise ImplantationError(422, "Le plan général doit être une révision publiée de l'affaire.")
    return {"id": int(row["id"]), "representation_id": int(row["representation_id"])}


def _plan_row(conn, affaire_id: int) -> dict | None:
    row = conn.execute(
        """
        SELECT plan.affaire_rst_id, plan.representation_id, plan.revision_id,
               representation.nom, representation.referentiel_id, revision.numero,
               revision.nom AS publication_nom, revision.description AS publication_description,
               revision.saved_at
        FROM implantation.plan_general AS plan
        JOIN implantation.representation AS representation ON representation.id = plan.representation_id
        JOIN implantation.revision AS revision ON revision.id = plan.revision_id
        WHERE plan.affaire_rst_id = ?
        """,
        (int(affaire_id),),
    ).fetchone()
    if row is None:
        return None
    return {
        "affaire_id": int(row["affaire_rst_id"]),
        "representation_id": int(row["representation_id"]),
        "revision_id": int(row["revision_id"]),
        "nom": row["nom"],
        "referentiel_id": int(row["referentiel_id"]),
        "numero": int(row["numero"]),
        "publication_nom": row["publication_nom"] or "",
        "publication_description": row["publication_description"] or "",
        "saved_at": None if row["saved_at"] is None else row["saved_at"].isoformat(),
    }


def _affaire_exists(conn, affaire_id: int) -> None:
    row = conn.execute(
        "SELECT id FROM affaires_rst WHERE id = ?",
        (int(affaire_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(404, "Affaire introuvable.")


def _matches(point: dict, filters: dict) -> bool:
    pairs = (
        ("assemblage_id", "representation_id"),
        ("revision_id", "revision_id"),
        ("campagne_id", "campagne_id"),
        ("intervention_id", "intervention_id"),
        ("feuille_id", "feuille_id"),
        ("methodologie", "code_feuille"),
        ("etat", "etat"),
    )
    for key, field in pairs:
        expected = filters.get(key)
        if expected in (None, ""):
            continue
        actual = point.get(field)
        if str("" if actual is None else actual) != str(expected):
            return False
    if filters.get("sans_association") and point.get("objet_kind"):
        return False
    if filters.get("sans_revision") and point.get("revision_id") is not None:
        return False
    return True


def _exclusion(point: dict, selected_revision: int) -> dict:
    if point["revision_id"] is None:
        motif = "sans_revision"
        detail = "sans révision"
    elif point["revision_id"] != selected_revision:
        motif = "autre_revision"
        numero = point.get("revision_numero")
        detail = f"rattachée à la révision n° {numero}" if numero else "rattachée à une autre révision"
    else:
        motif = "autre_referentiel"
        detail = "dans un autre référentiel"
    return {
        "id": point["id"],
        "identification": point.get("identification_metier") or point["identification"],
        "motif": motif,
        "detail": detail,
        "revision_id": point["revision_id"],
        "revision_numero": point.get("revision_numero"),
    }


def _exclusion_message(exclus: list[dict]) -> str:
    details = ", ".join(
        f"{item['identification'] or 'Sans nom'} ({item['detail']})" for item in exclus
    )
    return f"Aucune implantation compatible avec cette révision. Exclues : {details}."


def _published_referentiel(conn, representation_id: int) -> tuple[int, int]:
    row = conn.execute(
        """
        SELECT representation.referentiel_id, representation.affaire_rst_id
        FROM implantation.representation
        WHERE representation.id = ?
          AND EXISTS (
            SELECT 1 FROM implantation.revision
            WHERE representation_id = representation.id AND etat = 'publiee'
          )
        """,
        (int(representation_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(422, "Publiez le plan avant d'implanter un point.")
    return int(row["referentiel_id"]), int(row["affaire_rst_id"])


def _referentiel_of(conn, representation_id: int) -> int:
    row = conn.execute(
        "SELECT referentiel_id FROM implantation.representation WHERE id = ?",
        (int(representation_id),),
    ).fetchone()
    if row is None:
        raise ImplantationError(404, "Assemblage introuvable.")
    return int(row["referentiel_id"])


def _points(conn, referentiel_id: int) -> list[dict]:
    return _load_points(conn, "point.referentiel_id = ?", (int(referentiel_id),))


def _affaire_points(conn, affaire_id: int) -> list[dict]:
    return _load_points(conn, "point.affaire_rst_id = ?", (int(affaire_id),))


def _load_points(conn, clause: str, params: tuple) -> list[dict]:
    graphic = ", ".join(
        f"point.{name.strip()}" for name in _GRAPHIC_COLUMNS.split(",") if name.strip()
    )
    rows = conn.execute(
        f"""
        SELECT point.id, point.client_key, point.identification, point.symbole, point.couleur,
               point.etat, point.x, point.y, point.objet_kind, point.feuille_id, point.objet_cle,
               point.affaire_rst_id, point.referentiel_id, point.revision_id,
               revision.numero AS revision_numero, revision.nom AS revision_nom,
               revision.description AS revision_description, revision.saved_at AS revision_saved_at,
               representation.id AS representation_id, representation.nom AS representation_nom,
               referentiel.libelle AS referentiel_libelle,
               feuille.reference AS feuille_reference, feuille.code_feuille,
               feuille.intervention_id, interventions.reference AS intervention_reference,
               COALESCE(feuille.campagne_id, interventions.campagne_id) AS campagne_id,
               campagne.reference AS campagne_reference,
               {graphic}
        FROM implantation.point AS point
        LEFT JOIN implantation.revision AS revision ON revision.id = point.revision_id
        LEFT JOIN implantation.representation AS representation
          ON representation.id = revision.representation_id
        LEFT JOIN implantation.referentiel AS referentiel ON referentiel.id = point.referentiel_id
        LEFT JOIN feuilles_terrain AS feuille ON feuille.id = point.feuille_id
        LEFT JOIN interventions ON interventions.id = feuille.intervention_id
        LEFT JOIN campagnes AS campagne
          ON campagne.id = COALESCE(feuille.campagne_id, interventions.campagne_id)
        WHERE {clause}
        ORDER BY point.id
        """,
        params,
    ).fetchall()
    result = []
    for row in rows:
        item = _public(row)
        if item["objet_kind"] == "pmt_ligne" and item["feuille_id"] is not None:
            label = _live_label(conn, item["feuille_id"], item["objet_cle"])
            if label:
                item["identification"] = label
            item["identification_metier"] = business_point_label(
                item.get("code_feuille") or "PMT",
                item.get("intervention_reference") or "",
                item["identification"],
            )
        else:
            item["identification_metier"] = ""
        result.append(item)
    return result


def _one(conn, point_id: int) -> dict:
    rows = _load_points(conn, "point.id = ?", (int(point_id),))
    if not rows:
        raise ImplantationError(404, "Point introuvable.")
    return rows[0]


def _owned(conn, point_id: int) -> dict:
    return _one(conn, point_id)


def _public(row) -> dict:
    return {
        "id": int(row["id"]),
        "client_key": row["client_key"],
        "identification": row["identification"] or "",
        "symbole": row["symbole"],
        "couleur": row["couleur"],
        "etat": row["etat"],
        "x": row["x"],
        "y": row["y"],
        "objet_kind": row["objet_kind"] or "",
        "feuille_id": None if row["feuille_id"] is None else int(row["feuille_id"]),
        "objet_cle": row["objet_cle"] or "",
        "affaire_id": int(row["affaire_rst_id"]),
        "referentiel_id": int(row["referentiel_id"]),
        "referentiel_libelle": row["referentiel_libelle"] or "",
        "revision_id": None if row["revision_id"] is None else int(row["revision_id"]),
        "revision_numero": None if row["revision_numero"] is None else int(row["revision_numero"]),
        "revision_nom": row["revision_nom"] or "",
        "revision_description": row["revision_description"] or "",
        "revision_saved_at": None if row["revision_saved_at"] is None else row["revision_saved_at"].isoformat(),
        "representation_id": None if row["representation_id"] is None else int(row["representation_id"]),
        "representation_nom": row["representation_nom"] or "",
        "campagne_id": None if row["campagne_id"] is None else int(row["campagne_id"]),
        "campagne_reference": row["campagne_reference"] or "",
        "intervention_id": None if row["intervention_id"] is None else int(row["intervention_id"]),
        "intervention_reference": row["intervention_reference"] or "",
        "code_feuille": row["code_feuille"] or "",
        "feuille_reference": row["feuille_reference"] or "",
        **_graphic_public(row),
    }


def _graphic_public(row) -> dict:
    return {
        "remplissage": None if row["remplissage"] is None else bool(row["remplissage"]),
        "couleur_contour": row["couleur_contour"],
        "couleur_remplissage": row["couleur_remplissage"],
        "couleur_texte": row["couleur_texte"],
        "taille": float(row["taille"]),
        "epaisseur": float(row["epaisseur"]),
        "rotation": float(row["rotation"]),
        "libelle_visible": bool(row["libelle_visible"]),
        "taille_texte": float(row["taille_texte"]),
        "position_libelle": row["position_libelle"],
        "decalage_libelle": float(row["decalage_libelle"]),
        "rotation_texte": float(row["rotation_texte"]),
        "taille_rapport": None if row["taille_rapport"] is None else float(row["taille_rapport"]),
        "epaisseur_rapport": None if row["epaisseur_rapport"] is None else float(row["epaisseur_rapport"]),
        "taille_texte_rapport": None if row["taille_texte_rapport"] is None else float(row["taille_texte_rapport"]),
        "decalage_libelle_rapport": None if row["decalage_libelle_rapport"] is None else float(row["decalage_libelle_rapport"]),
    }


def _plan_point_label(point: object) -> str:
    return plan_point_label(sheet_point_label(point) or point, "PMT")


def _live_restitution_label(conn, feuille: dict, row) -> str:
    point_id = row["point_id"]
    if point_id is None:
        return ""
    linked = conn.execute(
        "SELECT objet_cle FROM implantation.point WHERE id = ?",
        (int(point_id),),
    ).fetchone()
    if linked is None:
        return ""
    return _live_label(conn, feuille["id"], str(linked["objet_cle"] or ""))


def _live_label(conn, feuille_id: int, cle: str) -> str:
    try:
        feuille = _feuille(conn, feuille_id)
    except ImplantationError:
        return ""
    row = next((item for item in feuille["sondages"] if item["cle"] == cle), None)
    return "" if row is None else row["identification"]


def _sheet_selection(payload: dict) -> dict | None:
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    surfaces = preparation.get("surfaces")
    if not isinstance(surfaces, list):
        return None
    for surface in surfaces:
        if not isinstance(surface, dict):
            continue
        try:
            representation_id = int(surface.get("representation_id") or 0)
            revision_id = int(surface.get("revision_id") or 0)
        except (TypeError, ValueError):
            continue
        if representation_id > 0 and revision_id > 0:
            return {"representation_id": representation_id, "revision_id": revision_id}
    return None


def _table_ready(conn, schema: str, name: str) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = ? AND table_name = ?
        """,
        (schema, name),
    ).fetchone()
    return row is not None


def count_implantation_usage(conn, affaire_id: int | None, feuille_ids: list[int]) -> dict:
    empty = {"metier": 0, "libres": 0, "par_feuille": {}}
    if not _table_ready(conn, "implantation", "point"):
        return empty
    identifiers = [int(item) for item in feuille_ids if int(item) > 0]
    par_feuille: dict[int, int] = {}
    metier = 0
    if identifiers:
        placeholders = ", ".join("?" for _ in identifiers)
        rows = conn.execute(
            f"""
            SELECT feuille_id, count(*) AS n
            FROM implantation.point
            WHERE objet_kind = 'pmt_ligne' AND feuille_id IN ({placeholders})
            GROUP BY feuille_id
            """,
            tuple(identifiers),
        ).fetchall()
        for row in rows:
            count = int(row["n"])
            par_feuille[int(row["feuille_id"])] = count
            metier += count
    libres = 0
    if affaire_id:
        libres = int(conn.execute(
            """
            SELECT count(*) AS n
            FROM implantation.point
            WHERE affaire_rst_id = ? AND COALESCE(objet_kind, '') = ''
            """,
            (int(affaire_id),),
        ).fetchone()["n"])
    return {"metier": metier, "libres": libres, "par_feuille": par_feuille}


def _feuille(conn, feuille_id: int) -> dict:
    row = conn.execute(
        """
        SELECT feuilles_terrain.id, feuilles_terrain.reference, feuilles_terrain.code_feuille,
               feuilles_terrain.resultats_json, interventions.reference AS intervention_reference,
               COALESCE(demande_feuille.affaire_rst_id, demande_intervention.affaire_rst_id) AS affaire_id
        FROM feuilles_terrain
        LEFT JOIN demandes AS demande_feuille ON demande_feuille.id = feuilles_terrain.demande_id
        LEFT JOIN interventions ON interventions.id = feuilles_terrain.intervention_id
        LEFT JOIN demandes AS demande_intervention ON demande_intervention.id = interventions.demande_id
        WHERE feuilles_terrain.id = ?
        """,
        (int(feuille_id),),
    ).fetchone()
    if row is None or str(row["code_feuille"] or "").upper() != "PMT":
        raise ImplantationError(404, "Fiche PMT introuvable.")
    payload = _json_object(row["resultats_json"])
    from app.services.pmt_relational import load_pmt_operational_payload

    payload = load_pmt_operational_payload(conn, int(row["id"]), payload, "PMT")
    affaire_id = None if row["affaire_id"] is None else int(row["affaire_id"])
    if affaire_id is None:
        raise ImplantationError(422, "La fiche PMT n'est pas rattachée à une affaire.")
    return {
        "id": int(row["id"]),
        "reference": row["reference"] or "",
        "intervention_reference": row["intervention_reference"] or "",
        "affaire_id": affaire_id,
        "payload": payload,
        "sondages": _sondages(payload, row["intervention_reference"] or ""),
    }


def _sondages(payload: dict, intervention_reference: str = "") -> list[dict]:
    rows = payload.get("points_rows")
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cle = str(row.get("pmt_id") or row.get("id") or "").strip()
        if not cle:
            continue
        identification = str(row.get("point") or cle).strip() or cle
        result.append({
            "cle": cle,
            "identification": identification,
            "identification_metier": business_point_label("PMT", intervention_reference, identification),
            "previsionnel": bool(row.get("previsionnel")),
        })
    return result


def restitution_obsolete_message(feuille_id: int) -> str | None:
    """Refuse de figer une restitution qui ne décrit plus l'état courant.

    Une consultation ne passe pas ici. L'absence de restitution n'est pas
    une restitution obsolète. Le document retenu contient les calques et
    les chemins graphiques de la publication, relus au moment du contrôle.
    """
    with _session() as conn:
        if not _table_ready(conn, "implantation", "restitution"):
            return None
        head = conn.execute(
            """
            SELECT id, revision_id, representation_id
            FROM implantation.restitution
            WHERE feuille_id = ?
            """,
            (int(feuille_id),),
        ).fetchone()
        if head is None:
            return None
        try:
            feuille = _feuille(conn, feuille_id)
        except ImplantationError:
            return None
        selection = _sheet_selection(feuille["payload"])
        if (
            selection is None
            or int(selection["revision_id"]) != int(head["revision_id"])
            or int(selection["representation_id"]) != int(head["representation_id"])
        ):
            from app.services.document_signatures import restitution_obsolete_detail

            return restitution_obsolete_detail(selection_differs=True)
        live = [
            point for point in _affaire_points(conn, feuille["affaire_id"])
            if point["feuille_id"] == feuille["id"]
            and point["objet_kind"] == "pmt_ligne"
            and point["revision_id"] == int(selection["revision_id"])
        ]
        stored = conn.execute(
            """
            SELECT point_id, identification, symbole, couleur, etat, x, y
            FROM implantation.restitution_point
            WHERE restitution_id = ?
            ORDER BY id
            """,
            (int(head["id"]),),
        ).fetchall()
        live_signature = {
            _point_signature(point["id"], point["x"], point["y"], point["symbole"], point["couleur"], point["etat"], point["identification"])
            for point in live
        }
        stored_signature = {
            _point_signature(row["point_id"], row["x"], row["y"], row["symbole"], row["couleur"], row["etat"], row["identification"])
            for row in stored
        }
        try:
            document = _read(conn, 0, revision_id=int(head["revision_id"]))
            publication_closed = False
        except ImplantationError:
            document = {}
            publication_closed = True
        missing = [
            str(layer.get("nom") or layer.get("source_path") or "fond")
            for layer in document.get("layers") or []
            if layer.get("source_path") and layer.get("source_unavailable")
        ]
        from app.services.document_signatures import restitution_obsolete_detail

        return restitution_obsolete_detail(
            points_differ=live_signature != stored_signature,
            publication_closed=publication_closed,
            missing_layers=missing,
        )


def _point_signature(point_id, x, y, symbole, couleur, etat, identification) -> tuple:
    return (
        None if point_id is None else int(point_id),
        round(float(x), 4),
        round(float(y), 4),
        str(symbole or ""),
        str(couleur or "").lower(),
        str(etat or ""),
        identity_token(identification),
    )


def _json_object(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _next_key(conn, referentiel_id: int) -> str:
    rows = conn.execute(
        "SELECT client_key FROM implantation.point WHERE referentiel_id = ?",
        (int(referentiel_id),),
    ).fetchall()
    highest = 0
    for row in rows:
        tail = str(row["client_key"] or "").rsplit("-", 1)[-1]
        if tail.isdigit():
            highest = max(highest, int(tail))
    return f"point-{highest + 1}"


def _published_row(row) -> dict:
    return {
        "representation_id": int(row["representation_id"]),
        "nom": row["nom"],
        "referentiel_id": int(row["referentiel_id"]),
        "revision_id": int(row["revision_id"]),
        "numero": int(row["numero"]),
        "publication_nom": row["publication_nom"] or "",
        "publication_description": row["publication_description"] or "",
        "saved_at": None if row["saved_at"] is None else row["saved_at"].isoformat(),
    }


def _label(value) -> str:
    return str(value or "").strip()[:80]


def _symbol(value) -> str:
    symbol = str(value or "cercle").strip().lower()
    if symbol not in _SYMBOLS:
        raise ImplantationError(422, "Symbole de point inconnu.")
    return symbol


def _color(value) -> str:
    color = str(value or "#003170").strip().lower()
    if len(color) != 7 or color[0] != "#" or any(char not in "0123456789abcdef" for char in color[1:]):
        raise ImplantationError(422, "Couleur de point invalide.")
    return color


def _state(value) -> str:
    state = str(value or "previsionnel").strip().lower()
    if state not in _STATES:
        raise ImplantationError(422, "État d'implantation inconnu.")
    return state


def _optional_color(value):
    if value is None or str(value).strip() == "":
        return None
    return _color(value)


def _optional_bool(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    raise ImplantationError(422, "Remplissage invalide.")


def _required_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    raise ImplantationError(422, "Visibilité du libellé invalide.")


def _position(value) -> str:
    position = str(value or "est").strip().lower()
    if position not in _POSITIONS:
        raise ImplantationError(422, "Position de libellé inconnue.")
    return position


def _bounded(value, low, high, message: str, *, allow_null: bool = False, strict_low: bool = False) -> float | None:
    if value is None or value == "":
        if allow_null:
            return None
        raise ImplantationError(422, message)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ImplantationError(422, message) from None
    if number != number or (strict_low and number <= low) or (not strict_low and number < low) or number > high:
        raise ImplantationError(422, message)
    return number


def _coordinate(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ImplantationError(422, "Coordonnée de point invalide.") from None
    if number != number or abs(number) > 1e12:
        raise ImplantationError(422, "Coordonnée de point invalide.")
    return number


_WRITABLE_FIELDS = (
    ("identification", "identification", _label),
    ("symbole", "symbole", _symbol),
    ("couleur", "couleur", _color),
    ("etat", "etat", _state),
    ("x", "x", _coordinate),
    ("y", "y", _coordinate),
    ("remplissage", "remplissage", _optional_bool),
    ("couleur_contour", "couleur_contour", _optional_color),
    ("couleur_remplissage", "couleur_remplissage", _optional_color),
    ("couleur_texte", "couleur_texte", _optional_color),
    ("taille", "taille", lambda value: _bounded(value, 8, 48, "Taille de symbole hors limites.")),
    ("epaisseur", "epaisseur", lambda value: _bounded(value, 1, 4, "Épaisseur hors limites.")),
    ("rotation", "rotation", lambda value: _bounded(value, -180, 180, "Rotation hors limites.")),
    ("libelle_visible", "libelle_visible", _required_bool),
    ("taille_texte", "taille_texte", lambda value: _bounded(value, 8, 24, "Taille de texte hors limites.")),
    ("position_libelle", "position_libelle", _position),
    ("decalage_libelle", "decalage_libelle", lambda value: _bounded(value, 0, 24, "Décalage hors limites.")),
    ("rotation_texte", "rotation_texte", lambda value: _bounded(value, -180, 180, "Rotation du texte hors limites.")),
    ("taille_rapport", "taille_rapport", lambda value: _bounded(value, 0, 40, "Taille de rapport hors limites.", allow_null=True, strict_low=True)),
    ("epaisseur_rapport", "epaisseur_rapport", lambda value: _bounded(value, 0, 2, "Épaisseur de rapport hors limites.", allow_null=True, strict_low=True)),
    ("taille_texte_rapport", "taille_texte_rapport", lambda value: _bounded(value, 4, 24, "Taille de texte de rapport hors limites.", allow_null=True)),
    ("decalage_libelle_rapport", "decalage_libelle_rapport", lambda value: _bounded(value, 0, 20, "Décalage de rapport hors limites.", allow_null=True)),
)

_OPTIONAL_FIELDS = tuple(item for item in _WRITABLE_FIELDS if item[0] not in {"identification", "symbole", "couleur", "etat", "x", "y"})
