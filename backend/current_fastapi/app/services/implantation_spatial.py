"""Conservation de la transformation spatiale validée d'un document.

Une référence appartient à un référentiel et à une source identifiée par
son empreinte, sa page et ses dimensions natives. Le centre et le recadrage
n'en font pas partie. Les publications déjà figées ne sont pas réécrites.
"""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from app.services.demande_document_storage_service import normalize_stored_path
from app.services import demande_document_storage_service as storage

_KEYS = ("a", "b", "c", "d", "e", "f")


def _error(status: int, detail: str):
    from app.services.implantation_store import ImplantationError

    raise ImplantationError(status, detail)


def resolve_source(path: str) -> Path | None:
    normalized = normalize_stored_path(path or "")
    if not normalized:
        return None
    parts = [segment for segment in normalized.split("/") if segment and segment not in {".", ".."}]
    target = storage.STORAGE_ROOT.joinpath(*parts)
    try:
        target.resolve().relative_to(storage.STORAGE_ROOT.resolve())
    except (OSError, ValueError):
        return None
    return target if target.is_file() else None


def source_identity(path: str, page, document_id) -> dict | None:
    target = resolve_source(path)
    if target is None:
        return None
    payload = target.read_bytes()
    width, height = _image_size(payload)
    if width is None and str(path).lower().endswith(".pdf"):
        width, height = _pdf_page_size(payload, page)
    return {
        "path": normalize_stored_path(path),
        "document_id": None if document_id in (None, "") else int(document_id),
        "empreinte": hashlib.sha256(payload).hexdigest(),
        "page": None if page in (None, "") else int(page),
        "largeur": width,
        "hauteur": height,
        "mesure": width is not None and height is not None,
    }


def prepare_save(conn, referentiel_id: int, revision_id: int, layers: list[dict], groups: list[dict]) -> list[str]:
    """Protège les matrices validées. Reprend la référence pour un calque nouveau."""
    previous = _stored_layers(conn, revision_id)
    previous_groups = _stored_groups(conn, revision_id)
    references = _references(conn, referentiel_id)
    notices = []
    editing = {layer["client_key"] for layer in layers if layer.get("spatial_edit")}
    _protect_groups(groups, layers, previous_groups, references, editing)
    for layer in layers:
        identity = source_identity(layer.get("source_path"), layer.get("page_number"), layer.get("document_id"))
        layer["empreinte_sha256"] = identity["empreinte"] if identity else ""
        layer["largeur_native"] = None if identity is None else identity["largeur"]
        layer["hauteur_native"] = None if identity is None else identity["hauteur"]
        layer["reprise"] = False
        layer["transformation_reference_id"] = None
        if identity is None or not identity["mesure"]:
            continue
        chain = _chain(references, identity)
        active = _active(chain)
        stored = previous.get(layer["client_key"])
        known = _matching(chain, layer["matrix"])
        if active is None:
            continue
        if known is not None:
            layer["transformation_reference_id"] = int(known["id"])
            layer["reprise"] = bool(stored is None and int(known["id"]) == int(active["id"]))
            if layer["reprise"]:
                notices.append(f"Positionnement spatial repris pour {layer['nom']}.")
            continue
        if layer["client_key"] in editing or layer.get("conserver_matrice"):
            continue
        if stored is not None and _close(layer["matrix"], stored["matrix"]):
            layer["transformation_reference_id"] = stored["transformation_reference_id"]
            layer["reprise"] = stored["reprise"]
            continue
        if stored is None:
            layer["matrix"] = _matrix_tuple(active)
            layer["transformation_reference_id"] = int(active["id"])
            layer["reprise"] = True
            notices.append(f"Positionnement spatial repris pour {layer['nom']}.")
            continue
        _error(409, "La transformation spatiale est protégée. Utilisez Recaler le document.")
    return notices


def annotate_layers(conn, referentiel_id: int, layers: list[dict]) -> dict:
    references = _references(conn, referentiel_id)
    divergences = []
    readable = False
    for layer in layers:
        spatial = _status(references, layer)
        layer["spatial"] = spatial
        if spatial["lisible"]:
            readable = True
        if spatial["divergence"]:
            divergences.append(layer["client_key"])
    published = conn.execute(
        """
        SELECT count(*) AS n
        FROM implantation.revision
        JOIN implantation.representation ON representation.id = revision.representation_id
        WHERE representation.referentiel_id = ? AND revision.etat = 'publiee'
        """,
        (int(referentiel_id),),
    ).fetchone()["n"]
    return {
        "origine_a_valider": readable and not references and int(published) == 0,
        "divergences": divergences,
    }


def annotate_points(conn, points: list[dict]) -> None:
    cache: dict[int | None, str] = {}
    for point in points:
        revision_id = point.get("revision_id")
        if revision_id not in cache:
            cache[revision_id] = _revision_status(conn, revision_id)
        point["spatial_statut"] = cache[revision_id]


def apply_publication_decision(conn, referentiel_id: int, revision_id: int, decision: str, actor: str) -> None:
    layers = _stored_layers(conn, revision_id)
    references = _references(conn, referentiel_id)
    readable = []
    divergent = []
    changed = []
    for key, layer in layers.items():
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity is None or not identity["mesure"]:
            continue
        readable.append(layer)
        chain = _chain(references, identity)
        if _related(references, identity) and not chain:
            changed.append(layer)
        elif chain and _matching(chain, layer["matrix"]) is None:
            divergent.append(layer)
    if decision == "valider_origine":
        _validate_origin(conn, referentiel_id, readable, actor)
        return
    if changed and decision != "valider_recalage":
        _error(409, "Le contenu source a changé. La transformation connue n'est pas reprise. Validez le positionnement.")
    if divergent and decision not in {"reprendre", "valider_recalage"}:
        _error(409, "Une transformation diffère de la référence. Reprenez la transformation connue ou validez le recalage.")
    if decision == "reprendre":
        _restore(conn, revision_id, divergent or changed, _references(conn, referentiel_id))
        return
    if decision == "valider_recalage":
        _validate_matrices(conn, referentiel_id, divergent or changed, actor, "recalage", None)
        return
    published = conn.execute(
        """
        SELECT count(*) AS n
        FROM implantation.revision
        JOIN implantation.representation ON representation.id = revision.representation_id
        WHERE representation.referentiel_id = ? AND revision.etat = 'publiee'
        """,
        (int(referentiel_id),),
    ).fetchone()["n"]
    if readable and not references and int(published) == 0:
        _error(409, "Validez l'origine du référentiel avant la première publication.")


def validate_origin(conn, assemblage_id: int, actor: str) -> None:
    head = _draft(conn, assemblage_id)
    layers = list(_stored_layers(conn, int(head["revision_id"])).values())
    readable = []
    for layer in layers:
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity and identity["mesure"]:
            readable.append(layer)
    _validate_origin(conn, int(head["referentiel_id"]), readable, actor)


def validate_recalage(conn, assemblage_id: int, actor: str) -> None:
    head = _draft(conn, assemblage_id)
    revision_id = int(head["revision_id"])
    referentiel_id = int(head["referentiel_id"])
    chosen = []
    for layer in _stored_layers(conn, revision_id).values():
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity is None or not identity["mesure"]:
            _error(422, "Le contenu source est indisponible. Le recalage ne peut pas être validé.")
        chain = _chain(_references(conn, referentiel_id), identity)
        if _matching(chain, layer["matrix"]) is None:
            chosen.append(layer)
    if not chosen:
        return
    _validate_matrices(conn, referentiel_id, chosen, actor, "recalage", None)


def cancel_recalage(conn, assemblage_id: int) -> None:
    head = _draft(conn, assemblage_id)
    revision_id = int(head["revision_id"])
    references = _references(conn, int(head["referentiel_id"]))
    restore = []
    for layer in _stored_layers(conn, revision_id).values():
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity is None or not identity["mesure"]:
            continue
        active = _active(_chain(references, identity))
        if active is not None and not _close(layer["matrix"], active):
            restore.append(layer)
    _restore(conn, revision_id, restore, references)


def designate_publication(conn, revision_id: int, actor: str) -> dict:
    head = conn.execute(
        """
        SELECT revision.id, revision.etat, representation.referentiel_id
        FROM implantation.revision
        JOIN implantation.representation ON representation.id = revision.representation_id
        WHERE revision.id = ?
        """,
        (int(revision_id),),
    ).fetchone()
    if head is None or head["etat"] != "publiee":
        _error(404, "Révision publiée introuvable.")
    layers = list(_stored_layers(conn, int(revision_id)).values())
    readable = []
    for layer in layers:
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity is None or not identity["mesure"]:
            _error(422, "Le contenu source est indisponible. La publication ne peut pas devenir une référence.")
        readable.append(layer)
    if not readable:
        _error(422, "La publication ne contient aucun document mesurable.")
    created = _validate_matrices(
        conn, int(head["referentiel_id"]), readable, actor, "designation_historique", int(revision_id),
    )
    return {"revision_id": int(revision_id), "references": created}


def _validate_origin(conn, referentiel_id: int, layers: list[dict], actor: str) -> None:
    if _references(conn, referentiel_id):
        _error(409, "L'origine de ce référentiel est déjà définie.")
    published = conn.execute(
        """
        SELECT count(*) AS n
        FROM implantation.revision
        JOIN implantation.representation ON representation.id = revision.representation_id
        WHERE representation.referentiel_id = ? AND revision.etat = 'publiee'
        """,
        (int(referentiel_id),),
    ).fetchone()["n"]
    if int(published):
        _error(409, "Ce référentiel a déjà des publications. Désignez explicitement une publication historique.")
    if not layers:
        _error(422, "Le contenu source est indisponible. L'origine ne peut pas être validée.")
    _validate_matrices(conn, referentiel_id, layers, actor, "initialisation_referentiel", None)


def _validate_matrices(conn, referentiel_id: int, layers: list[dict], actor: str, origine: str, revision_id) -> list[int]:
    created = []
    for layer in layers:
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity is None or not identity["mesure"]:
            _error(422, "Le contenu source est indisponible. La référence ne peut pas être validée.")
        references = _references(conn, referentiel_id)
        chain = _chain(references, identity)
        active = _active(chain)
        known = _matching(chain, layer["matrix"])
        layer["empreinte_sha256"] = identity["empreinte"]
        layer["largeur_native"] = identity["largeur"]
        layer["hauteur_native"] = identity["hauteur"]
        if known is not None and active is not None and int(known["id"]) == int(active["id"]):
            created.append(int(known["id"]))
            if origine != "designation_historique":
                _remember(conn, layer, int(known["id"]), False)
            continue
        reference_id = int(conn.execute(
            """
            INSERT INTO implantation.transformation_reference (
                referentiel_id, document_id, empreinte_sha256, page_number,
                largeur_native, hauteur_native, a, b, c, d, e, f,
                origine, precedente_id, revision_origine_id, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                int(referentiel_id), identity["document_id"], identity["empreinte"], identity["page"],
                identity["largeur"], identity["hauteur"], *_matrix_tuple(layer["matrix"]),
                origine, None if active is None else int(active["id"]), revision_id, actor,
            ),
        ).fetchone()[0])
        created.append(reference_id)
        if origine != "designation_historique":
            _remember(conn, layer, reference_id, False)
    return created


def _restore(conn, revision_id: int, layers: list[dict], references: list[dict]) -> None:
    for layer in layers:
        identity = source_identity(layer["source_path"], layer["page_number"], layer["document_id"])
        if identity is None:
            continue
        active = _active(_chain(references, identity))
        if active is None:
            continue
        matrix = _matrix_tuple(active)
        conn.execute(
            """
            UPDATE implantation.calque
            SET a = ?, b = ?, c = ?, d = ?, e = ?, f = ?,
                transformation_reference_id = ?, reprise = true
            WHERE revision_id = ? AND client_key = ?
            """,
            (*matrix, int(active["id"]), int(revision_id), layer["client_key"]),
        )


def _remember(conn, layer: dict, reference_id: int, reprise: bool) -> None:
    if "revision_id" not in layer:
        return
    conn.execute(
        """
        UPDATE implantation.calque
        SET transformation_reference_id = ?, reprise = ?, empreinte_sha256 = ?,
            largeur_native = ?, hauteur_native = ?
        WHERE revision_id = ? AND client_key = ?
        """,
        (
            int(reference_id), bool(reprise), layer.get("empreinte_sha256") or "",
            layer.get("largeur_native"), layer.get("hauteur_native"),
            int(layer["revision_id"]), layer["client_key"],
        ),
    )


def _protect_groups(groups, layers, previous_groups, references, editing) -> None:
    del editing
    protected = set()
    for layer in layers:
        identity = source_identity(layer.get("source_path"), layer.get("page_number"), layer.get("document_id"))
        if identity and identity["mesure"] and _chain(references, identity):
            if layer.get("groupe_client_key"):
                protected.add(layer["groupe_client_key"])
    for group in groups:
        stored = previous_groups.get(group["client_key"])
        if stored is None or group["client_key"] not in protected:
            continue
        if not _close(group["matrix"], stored):
            _error(409, "La transformation du groupe est protégée. Utilisez Recaler le document.")


def _status(references: list[dict], layer: dict) -> dict:
    identity = source_identity(layer.get("source_path"), layer.get("page_number"), layer.get("document_id"))
    base = {
        "lisible": bool(identity and identity["mesure"]),
        "empreinte": "" if identity is None else identity["empreinte"],
        "page": None if identity is None else identity["page"],
        "largeur": None if identity is None else identity["largeur"],
        "hauteur": None if identity is None else identity["hauteur"],
        "document_id": None if identity is None else identity["document_id"],
        "statut": "a_verifier",
        "protege": False,
        "divergence": False,
        "reprise": bool(layer.get("reprise")),
        "reference_id": layer.get("transformation_reference_id"),
    }
    if identity is None or not identity["mesure"]:
        base["statut"] = "a_verifier" if layer.get("source_path") else "premier_calage"
        return base
    chain = _chain(references, identity)
    if _related(references, identity) and not chain:
        base["statut"] = "a_verifier"
        return base
    if not chain:
        base["statut"] = "premier_calage"
        return base
    known = _matching(chain, layer.get("matrix"))
    active = _active(chain)
    if known is None:
        base["statut"] = "a_verifier"
        base["protege"] = True
        base["divergence"] = True
        return base
    base["reference_id"] = int(known["id"])
    base["protege"] = True
    if active is not None and int(known["id"]) == int(active["id"]):
        base["statut"] = "reprise" if layer.get("reprise") else "reference"
        return base
    base["statut"] = "historique"
    base["reprise"] = False
    return base


def _revision_status(conn, revision_id) -> str:
    if revision_id is None:
        return "a_verifier"
    head = conn.execute(
        """
        SELECT representation.referentiel_id
        FROM implantation.revision
        JOIN implantation.representation ON representation.id = revision.representation_id
        WHERE revision.id = ?
        """,
        (int(revision_id),),
    ).fetchone()
    if head is None:
        return "a_verifier"
    layers = list(_stored_layers(conn, int(revision_id)).values())
    if not layers:
        return "a_verifier"
    statuses = [_status(_references(conn, int(head["referentiel_id"])), layer)["statut"] for layer in layers]
    for statut in ("a_verifier", "premier_calage", "historique", "reprise", "reference"):
        if statut in statuses:
            return statut
    return "a_verifier"


def _stored_layers(conn, revision_id: int) -> dict[str, dict]:
    rows = conn.execute(
        """
        SELECT calque.client_key, calque.revision_id, calque.document_id, calque.page_number,
               calque.source_path, calque.a, calque.b, calque.c, calque.d, calque.e, calque.f,
               calque.empreinte_sha256, calque.largeur_native, calque.hauteur_native,
               calque.transformation_reference_id, calque.reprise, groupe.client_key AS groupe_client_key
        FROM implantation.calque
        LEFT JOIN implantation.groupe ON groupe.id = calque.groupe_id
        WHERE calque.revision_id = ?
        """,
        (int(revision_id),),
    ).fetchall()
    return {
        row["client_key"]: {
            "client_key": row["client_key"],
            "revision_id": int(row["revision_id"]),
            "document_id": row["document_id"],
            "page_number": row["page_number"],
            "source_path": row["source_path"] or "",
            "matrix": {key: row[key] for key in _KEYS},
            "empreinte_sha256": row["empreinte_sha256"] or "",
            "largeur_native": row["largeur_native"],
            "hauteur_native": row["hauteur_native"],
            "transformation_reference_id": None if row["transformation_reference_id"] is None else int(row["transformation_reference_id"]),
            "reprise": bool(row["reprise"]),
            "groupe_client_key": row["groupe_client_key"],
        }
        for row in rows
    }


def _stored_groups(conn, revision_id: int) -> dict[str, dict]:
    rows = conn.execute(
        """
        SELECT client_key, a, b, c, d, e, f
        FROM implantation.groupe WHERE revision_id = ?
        """,
        (int(revision_id),),
    ).fetchall()
    return {row["client_key"]: {key: row[key] for key in _KEYS} for row in rows}


def _references(conn, referentiel_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, document_id, empreinte_sha256, page_number, largeur_native, hauteur_native,
               a, b, c, d, e, f, origine, precedente_id, revision_origine_id
        FROM implantation.transformation_reference
        WHERE referentiel_id = ?
        ORDER BY id
        """,
        (int(referentiel_id),),
    ).fetchall()
    return [dict(row) for row in rows]


def _chain(references: list[dict], identity: dict) -> list[dict]:
    return [
        row for row in references
        if row["empreinte_sha256"] == identity["empreinte"]
        and _same_page(row["page_number"], identity["page"])
        and _same_size(row["largeur_native"], identity["largeur"])
        and _same_size(row["hauteur_native"], identity["hauteur"])
    ]


def _related(references: list[dict], identity: dict) -> bool:
    for row in references:
        same_document = identity["document_id"] is not None and row["document_id"] == identity["document_id"]
        if same_document and row["empreinte_sha256"] != identity["empreinte"]:
            return True
    return False


def _active(chain: list[dict]) -> dict | None:
    if not chain:
        return None
    succeeded = {int(row["precedente_id"]) for row in chain if row["precedente_id"] is not None}
    active = [row for row in chain if int(row["id"]) not in succeeded]
    return active[-1] if active else chain[-1]


def _matching(chain: list[dict], matrix) -> dict | None:
    found = None
    active = _active(chain)
    for row in chain:
        if not _close(matrix, row):
            continue
        if active is not None and int(row["id"]) == int(active["id"]):
            return row
        if found is None:
            found = row
    return found


def _close(left, right) -> bool:
    for key in _KEYS:
        if abs(float(_value(left, key)) - float(_value(right, key))) > 1e-4:
            return False
    return True


def _value(matrix, key: str):
    if isinstance(matrix, dict):
        return matrix[key]
    return matrix[_KEYS.index(key)]


def _matrix_tuple(matrix) -> tuple:
    return tuple(float(_value(matrix, key)) for key in _KEYS)


def _same_page(left, right) -> bool:
    if left in (None, "") and right in (None, ""):
        return True
    return left == right


def _same_size(left, right) -> bool:
    if left is None or right is None:
        return False
    return abs(float(left) - float(right)) < 0.5


def _draft(conn, assemblage_id: int) -> dict:
    row = conn.execute(
        """
        SELECT representation.id, representation.referentiel_id, revision.id AS revision_id, revision.etat
        FROM implantation.representation
        JOIN implantation.revision ON revision.representation_id = representation.id
        WHERE representation.id = ? AND revision.etat = 'brouillon'
        FOR UPDATE
        """,
        (int(assemblage_id),),
    ).fetchone()
    if row is None:
        _error(404, "Assemblage introuvable.")
    return row


def _image_size(payload: bytes) -> tuple[float | None, float | None]:
    png = _png_size(payload)
    if png:
        return png
    return _jpeg_size(payload)


def _png_size(payload: bytes) -> tuple[float, float] | None:
    signature = b"\x89PNG\r\n\x1a\n"
    if len(payload) < 24 or payload[:8] != signature:
        return None
    width, height = struct.unpack(">II", payload[16:24])
    if width < 1 or height < 1:
        return None
    return float(width), float(height)


def _jpeg_size(payload: bytes) -> tuple[float | None, float | None]:
    if len(payload) < 4 or payload[0:2] != b"\xff\xd8":
        return None, None
    offset = 2
    while offset + 9 < len(payload):
        if payload[offset] != 0xFF:
            return None, None
        marker = payload[offset + 1]
        length = struct.unpack(">H", payload[offset + 2:offset + 4])[0]
        if length < 2:
            return None, None
        if 0xC0 <= marker <= 0xCF and marker not in {0xC4, 0xC8, 0xCC}:
            height, width = struct.unpack(">HH", payload[offset + 5:offset + 9])
            return float(width), float(height)
        offset += 2 + length
    return None, None


def _pdf_page_size(payload: bytes, page) -> tuple[float | None, float | None]:
    wanted = 1 if page in (None, "") else int(page)
    boxes = []
    start = 0
    text = payload
    while True:
        found = text.find(b"MediaBox", start)
        if found < 0:
            break
        open_at = text.find(b"[", found, found + 80)
        close_at = text.find(b"]", found, found + 120)
        if open_at > 0 and close_at > open_at:
            raw = text[open_at + 1:close_at].replace(b"\n", b" ").split()
            if len(raw) >= 4:
                try:
                    x0, y0, x1, y1 = (float(item) for item in raw[:4])
                    boxes.append((abs(x1 - x0), abs(y1 - y0)))
                except ValueError:
                    pass
        start = found + 8
    if wanted < 1 or wanted > len(boxes):
        return None, None
    width, height = boxes[wanted - 1]
    if width <= 0 or height <= 0:
        return None, None
    return width, height

