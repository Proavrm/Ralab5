"""Dépôt des originaux du référentiel FTP.

Le nom fourni par l'utilisateur n'est jamais un chemin. L'empreinte SHA-256
identifie le fichier. PostgreSQL et le disque se compensent explicitement :
une transaction annulée ne retire pas un fichier à elle seule.
"""
from __future__ import annotations

import hashlib
import os
import uuid
from datetime import date
from pathlib import Path

MAX_PDF_BYTES = 25 * 1024 * 1024
RELATIVE_PREFIX = "referentiel/ftp"
ORIGINALS = f"{RELATIVE_PREFIX}/originals"
INCOMING = f"{RELATIVE_PREFIX}/incoming"
ORIGINS = ("interne", "externe", "collaboration", "inconnue")
CONFIDENTIALITY = ("interne", "restreint", "confidentiel")
FORMATS = {
    ".pdf": {"mime": "application/pdf", "magic": b"%PDF-", "marker": b"%%EOF"},
}


class FtpDocumentError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class FtpStorageError(FtpDocumentError):
    pass


def _mark(connection, name: str) -> None:
    marker = getattr(connection, "savepoint", None)
    if marker is not None:
        marker(name)
        return
    connection.execute(f"SAVEPOINT {name}")


def _release(connection, name: str) -> None:
    marker = getattr(connection, "release_savepoint", None)
    if marker is not None:
        marker(name)
        return
    connection.execute(f"RELEASE SAVEPOINT {name}")


def _rollback_mark(connection, name: str) -> None:
    marker = getattr(connection, "rollback_savepoint", None)
    if marker is not None:
        marker(name)
        return
    connection.execute(f"ROLLBACK TO SAVEPOINT {name}")


def storage_root() -> Path:
    override = os.environ.get("RALAB_FTP_STORAGE", "").strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[4] / "storage"


def relative_original(digest: str) -> str:
    return f"{ORIGINALS}/{digest[:2]}/{digest}.pdf"


def _parts(relative: str) -> tuple[str, ...]:
    text = str(relative or "").replace("\\", "/").strip()
    if not text or text.startswith("/") or ":" in text:
        raise FtpDocumentError("Chemin de stockage invalide.")
    parts = Path(text).parts
    if any(part in {"", ".", ".."} for part in parts):
        raise FtpDocumentError("Chemin de stockage invalide.")
    return parts


def absolute_original(root: Path, relative: str) -> Path:
    parts = _parts(relative)
    if len(parts) < 5 or "/".join(parts[:3]) != ORIGINALS:
        raise FtpDocumentError("Chemin de stockage invalide.")
    base = (Path(root) / ORIGINALS).resolve()
    candidate = (Path(root).joinpath(*parts)).resolve()
    if candidate != base and base not in candidate.parents:
        raise FtpDocumentError("Chemin de stockage invalide.")
    return candidate


def _incoming(root: Path, name: str) -> Path:
    folder = Path(root) / INCOMING
    folder.mkdir(parents=True, exist_ok=True)
    candidate = (folder / name).resolve()
    if folder.resolve() not in candidate.parents:
        raise FtpDocumentError("Chemin de stockage invalide.")
    return candidate


def _original_name(filename: str) -> tuple[str, str]:
    name = Path(str(filename or "")).name.replace("\x00", "").strip()
    if not name or name in {".", ".."}:
        raise FtpDocumentError("Nom de fichier absent.")
    suffix = Path(name).suffix.lower()
    if suffix not in FORMATS:
        raise FtpDocumentError("Format non autorisé. Déposez un PDF.")
    return name[:240], suffix


def spool(root: Path, stream, filename: str) -> dict:
    original, suffix = _original_name(filename)
    spec = FORMATS[suffix]
    temporary = _incoming(root, f"{uuid.uuid4().hex}.upload")
    hasher = hashlib.sha256()
    size = 0
    head = b""
    tail = b""
    marker_seen = False
    try:
        with temporary.open("wb") as handle:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    raise FtpDocumentError("Fichier trop volumineux (max 25 Mo).")
                hasher.update(chunk)
                handle.write(chunk)
                if len(head) < len(spec["magic"]):
                    head = (head + chunk)[: len(spec["magic"])]
                tail = (tail + chunk)[-4096:]
                if spec["marker"] in chunk or spec["marker"] in tail:
                    marker_seen = True
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    if size == 0:
        temporary.unlink(missing_ok=True)
        raise FtpDocumentError("Fichier vide.")
    if not head.startswith(spec["magic"]) or not marker_seen:
        temporary.unlink(missing_ok=True)
        raise FtpDocumentError("Fichier invalide ou endommagé.")
    digest = hasher.hexdigest()
    return {
        "nom_original": original,
        "empreinte_sha256": digest,
        "type_mime": spec["mime"],
        "taille_octets": size,
        "stockage_chemin": relative_original(digest),
        "temporaire": temporary.name,
    }


def _private_name(name: str) -> str:
    text = Path(str(name or "")).name
    if not text.endswith(".upload") or "/" in text or "\\" in text or text != Path(text).name:
        raise FtpDocumentError("Fichier temporaire invalide.")
    return text


def claim_part(root: Path, digest: str, temporaire: str) -> None:
    """Renomme le fichier privé vers l'empreinte. À appeler sous le verrou."""
    source = _incoming(root, _private_name(temporaire))
    if not source.is_file():
        raise FtpDocumentError("Fichier temporaire absent.")
    part = _incoming(root, f"{digest}.part")
    owner = _incoming(root, f"{digest}.owner")
    try:
        os.replace(source, part)
        owner.write_text(Path(temporaire).stem, encoding="ascii")
    except OSError as exc:
        raise FtpStorageError("Échec d'écriture physique.") from exc


def place(root: Path, digest: str) -> Path:
    final = absolute_original(root, relative_original(digest))
    part = _incoming(root, f"{digest}.part")
    owner = _incoming(root, f"{digest}.owner")
    if final.is_file():
        part.unlink(missing_ok=True)
        owner.unlink(missing_ok=True)
        return final
    if not part.is_file():
        raise FtpDocumentError("Fichier original absent.")
    final.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(part, final)
    except OSError as exc:
        raise FtpStorageError("Échec d'écriture physique.") from exc
    owner.unlink(missing_ok=True)
    return final


def discard_unreferenced(connection, root: Path, digest: str, temporaire: str = "") -> None:
    row = connection.execute(
        "SELECT 1 FROM referentiel.revision_documentaire WHERE empreinte_sha256 = %s",
        (digest,),
    ).fetchone()
    token = Path(temporaire).stem if temporaire else ""
    if temporaire:
        _incoming(root, _private_name(temporaire)).unlink(missing_ok=True)
    if row is not None:
        return
    owner = _incoming(root, f"{digest}.owner")
    current = owner.read_text(encoding="ascii").strip() if owner.is_file() else ""
    if current and token and current != token:
        return
    _incoming(root, f"{digest}.part").unlink(missing_ok=True)
    if not current or current == token:
        owner.unlink(missing_ok=True)


def _unique(exc: Exception) -> bool:
    state = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
    return state == "23505" or "empreinte_sha256" in str(exc)


def _optional_text(value: str | None) -> str:
    return str(value or "").strip()


def _origine(value: str | None) -> str:
    text = _optional_text(value) or "inconnue"
    if text not in ORIGINS:
        raise FtpDocumentError("Origine documentaire inconnue.")
    return text


def _confidentialite(value: str | None) -> str:
    text = _optional_text(value) or "interne"
    if text not in CONFIDENTIALITY:
        raise FtpDocumentError("Confidentialité inconnue.")
    return text


def _date(value: str | None) -> date | None:
    text = _optional_text(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise FtpDocumentError("Date d'émission invalide.") from exc


def _has_column(connection, table: str, column: str) -> bool:
    return connection.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'referentiel' AND table_name = %s AND column_name = %s
        """,
        (table, column),
    ).fetchone() is not None


def _snapshot(connection, revision_id: int) -> dict:
    nature_sql = "COALESCE(d.nature_depot, '')" if _has_column(connection, "document", "nature_depot") else "''"
    row = connection.execute(
        f"""
        SELECT d.id, d.titre, d.origine, d.confidentialite, d.diffusion, d.famille_id,
               r.id, r.numero, r.indice_texte, r.nom_original, r.empreinte_sha256,
               r.type_mime, r.taille_octets, r.depose_par, r.date_depot, r.date_emission,
               r.stockage_chemin,
               COALESCE((
                   SELECT e.statut FROM referentiel.extraction e
                   WHERE e.revision_id = r.id
                   ORDER BY e.id DESC LIMIT 1
               ), ''),
               d.usage,
               {nature_sql}
        FROM referentiel.revision_documentaire r
        JOIN referentiel.document d ON d.id = r.document_id
        WHERE r.id = %s
        """,
        (revision_id,),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Document introuvable.")
    revisions = connection.execute(
        """
        SELECT id, numero, indice_texte, nom_original, empreinte_sha256, date_depot
        FROM referentiel.revision_documentaire
        WHERE document_id = %s
        ORDER BY numero
        """,
        (row[0],),
    ).fetchall()
    events = connection.execute(
        """
        SELECT type_evenement, auteur, survenu_le, detail
        FROM referentiel.evenement
        WHERE revision_id = %s OR (
            revision_id IN (SELECT id FROM referentiel.revision_documentaire WHERE document_id = %s)
        )
        ORDER BY survenu_le, id
        """,
        (revision_id, row[0]),
    ).fetchall()
    extraction_statut = row[17] or "recue"
    from app.services.ftp_dossier import attach_situation
    from app.services.ftp_verification import treatment_statut
    statut = treatment_statut(connection, int(row[6]), extraction_statut)
    if row[5] is not None:
        family = connection.execute(
            "SELECT code, libelle FROM referentiel.famille WHERE id = %s",
            (int(row[5]),),
        ).fetchone()
        if family is not None:
            family_code, family_label = family
        else:
            family_code, family_label = None, None
    else:
        family_code, family_label = None, None
        published_families = connection.execute(
            """
            SELECT DISTINCT f.code, f.libelle
            FROM referentiel.revision_version lien
            JOIN referentiel.version_technique v ON v.id = lien.version_id
            JOIN referentiel.produit p ON p.id = v.produit_id
            JOIN referentiel.categorie c ON c.id = p.categorie_id
            JOIN referentiel.famille f ON f.id = c.famille_id
            WHERE lien.revision_id = %s AND v.statut = 'publiee'
            """,
            (int(row[6]),),
        ).fetchall()
        if len(published_families) == 1:
            family_code, family_label = published_families[0]
    family_sql = "COALESCE(r.famille, '')" if _has_column(connection, "reference_production", "famille") else "''"
    category_sql = "COALESCE(r.categorie, '')" if _has_column(connection, "reference_production", "categorie") else "''"
    has_type = _has_column(connection, "reference_production", "type_produit_id")
    type_sql = "COALESCE(tp.libelle, '')" if has_type else "''"
    type_join = "LEFT JOIN referentiel.type_produit tp ON tp.id = r.type_produit_id" if has_type else ""
    link_rows = connection.execute(
        f"""
        SELECT l.organisation_id, l.site_id, l.catalogue_id, l.reference_id, l.nature,
               COALESCE(r.code, ''),
               COALESCE(s.nom, ''),
               COALESCE(c.titre, ''),
               CASE
                   WHEN o.id IS NULL THEN ''
                   WHEN btrim(COALESCE(o.sigle, '')) <> '' THEN o.sigle
                   ELSE o.nom
               END,
               {family_sql},
               {category_sql},
               {type_sql}
        FROM referentiel.document_lien l
        LEFT JOIN referentiel.reference_production r ON r.id = l.reference_id
        LEFT JOIN referentiel.site s ON s.id = COALESCE(l.site_id, r.site_id)
        LEFT JOIN referentiel.catalogue_production c ON c.id = COALESCE(l.catalogue_id, r.catalogue_id)
        LEFT JOIN LATERAL (
            SELECT so.organisation_id
            FROM referentiel.site_organisation so
            WHERE so.site_id = COALESCE(l.site_id, r.site_id)
            ORDER BY CASE so.role WHEN 'exploitant' THEN 0 ELSE 1 END, so.organisation_id
            LIMIT 1
        ) site_org ON true
        {type_join}
        LEFT JOIN referentiel.organisation o
            ON o.id = COALESCE(l.organisation_id, c.organisation_id, site_org.organisation_id)
        WHERE l.revision_id = %s
        ORDER BY l.id
        """,
        (int(row[6]),),
    ).fetchall()
    snapshot = {
        "document": {
            "id": int(row[0]),
            "titre": row[1],
            "origine": row[2],
            "confidentialite": row[3],
            "diffusion": row[4],
            "famille_id": None if row[5] is None else int(row[5]),
            "famille_code": family_code,
            "famille_libelle": family_label,
            "usage": row[18] or "ftp",
            "nature_depot": row[19] or "",
        },
        "revision": {
            "id": int(row[6]),
            "numero": int(row[7]),
            "indice_texte": row[8],
            "nom_original": row[9],
            "empreinte_sha256": row[10],
            "type_mime": row[11],
            "taille_octets": int(row[12]),
            "depose_par": row[13],
            "date_depot": row[14].isoformat() if row[14] is not None else "",
            "date_emission": row[15].isoformat() if row[15] is not None else "",
        },
        "statut": statut,
        "statut_extraction": extraction_statut,
        "reprise": extraction_statut == "recue",
        "revisions": [
            {
                "id": int(item[0]),
                "numero": int(item[1]),
                "indice_texte": item[2],
                "nom_original": item[3],
                "empreinte_sha256": item[4],
            }
            for item in revisions
        ],
        "historique": [
            {"type": item[0], "auteur": item[1], "survenu_le": item[2].isoformat(), "detail": item[3]}
            for item in events
        ],
        "liens": [
            {
                "organisation_id": None if item[0] is None else int(item[0]),
                "site_id": None if item[1] is None else int(item[1]),
                "catalogue_id": None if item[2] is None else int(item[2]),
                "reference_id": None if item[3] is None else int(item[3]),
                "nature": item[4],
                "reference_code": item[5] or "",
                "site_nom": item[6] or "",
                "catalogue_titre": item[7] or "",
                "organisation_nom": item[8] or "",
                "famille": item[9] or "",
                "categorie": item[10] or "",
                "type": item[11] or "",
            }
            for item in link_rows
        ],
        "stockage_chemin": row[16],
    }
    return attach_situation(connection, snapshot)


def _number(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise FtpDocumentError("Identifiant invalide.") from exc


def _famille(connection, famille_id) -> int | None:
    if famille_id in (None, "", 0, "0"):
        return None
    row = connection.execute(
        "SELECT id FROM referentiel.famille WHERE id = %s",
        (_number(famille_id),),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Famille inconnue dans le référentiel.")
    return int(row[0])


def _emitter(connection, revision_id: int, metadata: dict) -> None:
    organisation = metadata.get("organisation_id")
    laboratoire = metadata.get("laboratoire_id")
    externe = metadata.get("laboratoire_externe_id")
    chosen = [value for value in (organisation, laboratoire, externe) if value not in (None, "", 0, "0")]
    if not chosen:
        return
    if len(chosen) != 1:
        raise FtpDocumentError("Un seul émetteur peut être désigné.")
    if organisation:
        row = connection.execute(
            "SELECT id FROM referentiel.organisation WHERE id = %s",
            (_number(organisation),),
        ).fetchone()
        column = "organisation_id"
    elif laboratoire:
        row = connection.execute(
            "SELECT id FROM core.laboratoires WHERE id = %s",
            (_number(laboratoire),),
        ).fetchone()
        column = "laboratoire_id"
    else:
        row = connection.execute(
            "SELECT id FROM referentiel.laboratoire_externe WHERE id = %s",
            (_number(externe),),
        ).fetchone()
        column = "laboratoire_externe_id"
    if row is None:
        raise FtpDocumentError("Émetteur introuvable.")
    connection.execute(
        f"""
        INSERT INTO referentiel.revision_emetteur
            (revision_id, organisation_id, laboratoire_id, laboratoire_externe_id)
        VALUES (%s, %s, %s, %s)
        """,
        (
            revision_id,
            int(row[0]) if column == "organisation_id" else None,
            int(row[0]) if column == "laboratoire_id" else None,
            int(row[0]) if column == "laboratoire_externe_id" else None,
        ),
    )


def register(connection, stored: dict, author: str, metadata: dict | None = None, root: Path | None = None) -> dict:
    metadata = metadata or {}
    author = _optional_text(author)
    if not author:
        raise FtpDocumentError("Auteur du dépôt absent.")
    digest = stored["empreinte_sha256"]
    connection.execute("SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)", (digest,))
    existing = connection.execute(
        "SELECT id, nom_original FROM referentiel.revision_documentaire WHERE empreinte_sha256 = %s",
        (digest,),
    ).fetchone()
    if existing is not None:
        snapshot = _snapshot(connection, int(existing[0]))
        same_name = existing[1] == stored["nom_original"]
        connection.execute(
            """
            INSERT INTO referentiel.evenement (revision_id, type_evenement, auteur, detail)
            VALUES (%s, 'reprise', %s, %s)
            """,
            (int(existing[0]), author, "Dépôt identique repris sans nouvelle copie."),
        )
        snapshot["issue"] = "connu"
        snapshot["meme_nom"] = same_name
        snapshot["fichier_present"] = False
        return snapshot
    requested = metadata.get("document_id")
    issue = "cree"
    if requested not in (None, "", 0, "0"):
        found = connection.execute(
            "SELECT id FROM referentiel.document WHERE id = %s",
            (_number(requested),),
        ).fetchone()
        if found is None:
            raise FtpDocumentError("Document introuvable.")
        issue = "revision"
    _mark(connection, "ftp_depot")
    try:
        if root is not None:
            claim_part(root, digest, stored.get("temporaire") or "")
        if issue == "cree":
            document_id = connection.execute(
                """
                INSERT INTO referentiel.document (titre, origine, confidentialite, diffusion, famille_id)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    _optional_text(metadata.get("titre")) or stored["nom_original"],
                    _origine(metadata.get("origine")),
                    _confidentialite(metadata.get("confidentialite")),
                    _optional_text(metadata.get("diffusion")),
                    _famille(connection, metadata.get("famille_id")),
                ),
            ).fetchone()[0]
            if _optional_text(metadata.get("usage")) == "justificatif":
                connection.execute(
                    "UPDATE referentiel.document SET usage = 'justificatif' WHERE id = %s",
                    (int(document_id),),
                )
            nature_depot = _optional_text(metadata.get("nature_depot"))
            if nature_depot in {"ftp", "catalogue", "complementaire", "autre"} and _has_column(connection, "document", "nature_depot"):
                connection.execute(
                    "UPDATE referentiel.document SET nature_depot = %s WHERE id = %s",
                    (nature_depot, int(document_id)),
                )
            numero = 1
        else:
            document_id = int(found[0])
            numero = connection.execute(
                "SELECT COALESCE(MAX(numero), 0) + 1 FROM referentiel.revision_documentaire WHERE document_id = %s",
                (document_id,),
            ).fetchone()[0]
        revision_id = connection.execute(
            """
            INSERT INTO referentiel.revision_documentaire (
                document_id, numero, date_emission, empreinte_sha256, stockage_chemin,
                nom_original, type_mime, taille_octets, depose_par, indice_texte
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                int(document_id),
                int(numero),
                _date(metadata.get("date_emission")),
                digest,
                stored["stockage_chemin"],
                stored["nom_original"],
                stored["type_mime"],
                int(stored["taille_octets"]),
                author,
                _optional_text(metadata.get("indice")),
            ),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO referentiel.extraction (revision_id, statut) VALUES (%s, 'recue')
            """,
            (int(revision_id),),
        )
        _emitter(connection, int(revision_id), metadata)
        connection.execute(
            """
            INSERT INTO referentiel.evenement (revision_id, type_evenement, auteur, detail)
            VALUES (%s, 'depot', %s, %s)
            """,
            (int(revision_id), author, stored["nom_original"]),
        )
        _release(connection, "ftp_depot")
    except Exception as exc:
        _rollback_mark(connection, "ftp_depot")
        if not _unique(exc):
            raise
        raced = connection.execute(
            "SELECT id FROM referentiel.revision_documentaire WHERE empreinte_sha256 = %s",
            (digest,),
        ).fetchone()
        snapshot = _snapshot(connection, int(raced[0]))
        snapshot["issue"] = "connu"
        snapshot["meme_nom"] = False
        snapshot["fichier_present"] = False
        return snapshot
    snapshot = _snapshot(connection, int(revision_id))
    snapshot["issue"] = issue
    snapshot["meme_nom"] = True
    snapshot["fichier_present"] = False
    return snapshot


def complete_deposit(connection, root: Path, stream, filename: str, author: str, metadata: dict | None = None) -> dict:
    stored = spool(root, stream, filename)
    try:
        result = register(connection, stored, author, metadata, root)
        connection.commit()
    except Exception:
        try:
            connection.rollback()
            discard_unreferenced(connection, root, stored["empreinte_sha256"], stored.get("temporaire") or "")
        except Exception:
            pass
        raise
    if result.get("issue") == "connu":
        final = absolute_original(root, stored["stockage_chemin"])
        source = _incoming(root, _private_name(stored.get("temporaire") or ""))
        if final.is_file():
            source.unlink(missing_ok=True)
        elif source.is_file():
            final.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.replace(source, final)
            except OSError as exc:
                raise FtpStorageError("Échec d'écriture physique.") from exc
        else:
            place(root, stored["empreinte_sha256"])
        result["fichier_present"] = final.is_file()
    else:
        try:
            place(root, stored["empreinte_sha256"])
            result["fichier_present"] = True
        except FtpDocumentError:
            result["fichier_present"] = False
            raise
    public = dict(result)
    public.pop("stockage_chemin", None)
    return public


def read_original(connection, root: Path, revision_id: int) -> tuple[Path, dict]:
    snapshot = _snapshot(connection, revision_id)
    path = absolute_original(root, snapshot["stockage_chemin"])
    if not path.is_file():
        raise FtpDocumentError("Fichier original absent.")
    public = dict(snapshot)
    public.pop("stockage_chemin", None)
    return path, public


def list_documents(connection) -> list[dict]:
    rows = connection.execute(
        """
        SELECT r.id
        FROM referentiel.revision_documentaire r
        JOIN referentiel.document d ON d.id = r.document_id
        JOIN (
            SELECT document_id, MAX(numero) AS numero
            FROM referentiel.revision_documentaire
            GROUP BY document_id
        ) AS latest ON latest.document_id = r.document_id AND latest.numero = r.numero
        ORDER BY r.date_depot DESC, r.id DESC
        """
    ).fetchall()
    items = []
    for row in rows:
        item = _snapshot(connection, int(row[0]))
        item.pop("stockage_chemin", None)
        items.append(item)
    return items


def list_families(connection) -> list[dict]:
    rows = connection.execute(
        """
        SELECT f.code, f.libelle, c.code, c.libelle, t.code, t.libelle, syn.libelle
        FROM referentiel.famille f
        LEFT JOIN referentiel.categorie c ON c.famille_id = f.id
        LEFT JOIN referentiel.type_produit t ON t.categorie_id = c.id
        LEFT JOIN referentiel.type_produit_synonyme syn ON syn.type_produit_id = t.id
        ORDER BY f.libelle, c.libelle, t.code, syn.libelle, f.code
        """
    ).fetchall()
    grouped: dict[str, dict] = {}
    for code, libelle, category_code, category_label, type_code, type_label, synonym in rows:
        family = grouped.setdefault(code, {"code": code, "libelle": libelle, "categories": []})
        if not category_code:
            continue
        category = next((item for item in family["categories"] if item["code"] == category_code), None)
        if category is None:
            category = {"code": category_code, "libelle": category_label, "types": []}
            family["categories"].append(category)
        if not type_code:
            continue
        kind = next((item for item in category["types"] if item["code"] == type_code), None)
        if kind is None:
            kind = {"code": type_code, "libelle": type_label, "synonymes": []}
            category["types"].append(kind)
        if synonym and synonym not in kind["synonymes"]:
            kind["synonymes"].append(synonym)
    return list(grouped.values())


def list_parameters(connection) -> list[dict]:
    rows = connection.execute(
        """
        SELECT p.code, p.libelle, COALESCE(f.code, ''), COALESCE(f.libelle, '')
        FROM referentiel.parametre p
        LEFT JOIN referentiel.parametre_famille lien ON lien.parametre_id = p.id
        LEFT JOIN referentiel.famille f ON f.id = lien.famille_id
        ORDER BY p.code, f.code
        """
    ).fetchall()
    grouped: dict[str, dict] = {}
    for code, libelle, family_code, family_label in rows:
        item = grouped.setdefault(code, {"code": code, "libelle": libelle, "familles": []})
        if family_code:
            item["familles"].append({"code": family_code, "libelle": family_label})
    return list(grouped.values())


def list_history(connection) -> list[dict]:
    rows = connection.execute(
        """
        SELECT e.type_evenement, e.auteur, e.survenu_le, e.detail,
               r.nom_original, r.numero, COALESCE(r.indice_texte, ''), d.origine
        FROM referentiel.evenement e
        JOIN referentiel.revision_documentaire r ON r.id = e.revision_id
        JOIN referentiel.document d ON d.id = r.document_id
        ORDER BY e.survenu_le DESC, e.id DESC
        """
    ).fetchall()
    return [
        {
            "type": row[0],
            "auteur": row[1],
            "survenu_le": row[2].isoformat() if row[2] is not None else "",
            "detail": row[3],
            "nom_original": row[4],
            "numero": int(row[5]),
            "indice_texte": row[6],
            "origine": row[7],
        }
        for row in rows
    ]


def document_detail(connection, document_id: int) -> dict:
    row = connection.execute(
        """
        SELECT id FROM referentiel.revision_documentaire
        WHERE document_id = %s
        ORDER BY numero DESC LIMIT 1
        """,
        (document_id,),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Document introuvable.")
    item = _snapshot(connection, int(row[0]))
    item.pop("stockage_chemin", None)
    return item


def reconcile(connection, root: Path) -> dict:
    referenced = {
        row[0]
        for row in connection.execute(
            "SELECT stockage_chemin FROM referentiel.revision_documentaire"
        ).fetchall()
    }
    originals = Path(root) / ORIGINALS
    removed = []
    if originals.exists():
        for path in originals.rglob("*"):
            if not path.is_file():
                continue
            relative = path.resolve().relative_to(Path(root).resolve()).as_posix()
            if relative not in referenced:
                path.unlink()
                removed.append(relative)
    missing = []
    repaired = []
    for relative in sorted(referenced):
        try:
            path = absolute_original(root, relative)
        except FtpDocumentError:
            missing.append(relative)
            continue
        if path.is_file():
            continue
        digest = path.stem
        part = _incoming(root, f"{digest}.part")
        if part.is_file():
            place(root, digest)
            repaired.append(relative)
        else:
            missing.append(relative)
    incoming = Path(root) / INCOMING
    if incoming.exists():
        known = {
            row[0]
            for row in connection.execute(
                "SELECT empreinte_sha256 FROM referentiel.revision_documentaire"
            ).fetchall()
        }
        for path in list(incoming.glob("*.part")):
            if path.stem not in known:
                path.unlink()
                removed.append(path.name)
        for path in list(incoming.glob("*.upload")):
            path.unlink()
            removed.append(path.name)
        for path in list(incoming.glob("*.owner")):
            if not (incoming / f"{path.stem}.part").is_file():
                path.unlink()
                removed.append(path.name)
    return {"orphelins_retires": removed, "fichiers_absents": missing, "reprises": repaired}
