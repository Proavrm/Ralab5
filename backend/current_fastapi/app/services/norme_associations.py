"""Associations méthodologie–normes et références figées à la création.

Les liens utilisent les identifiants du référentiel. Une modification ultérieure
du référentiel ne réécrit pas les références déjà enregistrées.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.services.essai_codes_catalog import ESSAI_CODE_BY_CODE, essai_code_label

MISSING_PRINCIPAL = "Référence normative à configurer"
SUBJECT_KINDS = {"feuille": "feuille_id", "essai": "essai_id"}


class NormeAssociationError(ValueError):
    pass


def _now() -> str:
    return datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()


def _code(value: object) -> str:
    return str(value or "").strip().upper()


def schema_ready(conn: Any) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = 'core'
          AND table_name = 'qualite_methodologie_normes'
        """
    ).fetchone()
    return row is not None


def _require_schema(conn: Any) -> None:
    if not schema_ready(conn):
        raise NormeAssociationError("Les associations normatives ne sont pas encore disponibles.")


def _edition_label(conn: Any, edition_id: int | None) -> str:
    if not edition_id:
        return ""
    row = conn.execute(
        "SELECT issue_date, version_label FROM qualite_norme_editions WHERE id = ?",
        (int(edition_id),),
    ).fetchone()
    if row is None:
        return ""
    return str(row["issue_date"] or row["version_label"] or "")


def _norme_row(conn: Any, norme_id: int):
    row = conn.execute(
        "SELECT id, canonical_code, reference_edition_id FROM qualite_normes WHERE id = ?",
        (int(norme_id),),
    ).fetchone()
    if row is None:
        raise NormeAssociationError("La norme indiquée est introuvable.")
    return row


def _procedure_row(conn: Any, procedure_id: int):
    row = conn.execute(
        "SELECT id, code, title, version FROM qualite_procedures WHERE id = ?",
        (int(procedure_id),),
    ).fetchone()
    if row is None:
        raise NormeAssociationError("La procédure indiquée est introuvable.")
    return row


def _require_methodology(essai_code: str) -> str:
    code = _code(essai_code)
    if code not in ESSAI_CODE_BY_CODE:
        raise NormeAssociationError("La méthodologie indiquée est inconnue.")
    return code


def configuration(conn: Any, essai_code: str) -> dict[str, Any]:
    code = _require_methodology(essai_code)
    if not schema_ready(conn):
        return {
            "essai_code": code,
            "essai_label": essai_code_label(code) or code,
            "available": False,
            "principal": None,
            "complementaires": [],
            "procedures": [],
            "missing_principal": True,
            "missing_label": MISSING_PRINCIPAL,
        }
    norms = conn.execute(
        """
        SELECT a.norme_id, a.role, n.canonical_code, n.title, n.reference_edition_id
        FROM qualite_methodologie_normes a
        JOIN qualite_normes n ON n.id = a.norme_id
        WHERE a.essai_code = ?
        ORDER BY a.role, n.canonical_code, a.id
        """,
        (code,),
    ).fetchall()
    procedures = conn.execute(
        """
        SELECT a.procedure_id, p.code, p.title, p.version
        FROM qualite_methodologie_procedures a
        JOIN qualite_procedures p ON p.id = a.procedure_id
        WHERE a.essai_code = ?
        ORDER BY p.code, a.id
        """,
        (code,),
    ).fetchall()
    principal = None
    complementaires = []
    for row in norms:
        item = {
            "norme_id": int(row["norme_id"]),
            "canonical_code": row["canonical_code"],
            "title": row["title"],
            "role": row["role"],
            "reference_edition_id": int(row["reference_edition_id"]) if row["reference_edition_id"] else None,
            "reference_edition_label": _edition_label(conn, row["reference_edition_id"]),
        }
        if row["role"] == "principale":
            principal = item
        else:
            complementaires.append(item)
    return {
        "essai_code": code,
        "essai_label": essai_code_label(code) or code,
        "available": True,
        "principal": principal,
        "complementaires": complementaires,
        "procedures": [
            {
                "procedure_id": int(row["procedure_id"]),
                "code": row["code"],
                "title": row["title"],
                "version": row["version"] or "",
            }
            for row in procedures
        ],
        "missing_principal": principal is None,
        "missing_label": MISSING_PRINCIPAL if principal is None else "",
    }


def list_configurations(conn: Any) -> list[dict[str, Any]]:
    return [configuration(conn, code) for code in sorted(ESSAI_CODE_BY_CODE)]


def replace_configuration(
    conn: Any,
    essai_code: str,
    *,
    principal_norme_id: int | None,
    complementary_norme_ids: list[int] | None,
    procedure_ids: list[int] | None,
    actor: str,
    justification: str,
) -> dict[str, Any]:
    _require_schema(conn)
    code = _require_methodology(essai_code)
    motif = str(justification or "").strip()
    if not motif:
        raise NormeAssociationError("La justification est obligatoire.")
    principal_id = int(principal_norme_id) if principal_norme_id else None
    extras = []
    for raw in complementary_norme_ids or []:
        norme_id = int(raw)
        if principal_id and norme_id == principal_id:
            raise NormeAssociationError("La norme principale ne peut pas être aussi complémentaire.")
        if norme_id not in extras:
            extras.append(norme_id)
    procedures = []
    for raw in procedure_ids or []:
        procedure_id = int(raw)
        if procedure_id not in procedures:
            procedures.append(procedure_id)
    if principal_id:
        _norme_row(conn, principal_id)
    for norme_id in extras:
        _norme_row(conn, norme_id)
    for procedure_id in procedures:
        _procedure_row(conn, procedure_id)
    conn.execute("DELETE FROM qualite_methodologie_normes WHERE essai_code = ?", (code,))
    conn.execute("DELETE FROM qualite_methodologie_procedures WHERE essai_code = ?", (code,))
    now = _now()
    if principal_id:
        conn.execute(
            """
            INSERT INTO qualite_methodologie_normes (essai_code, norme_id, role, created_at, created_by)
            VALUES (?, ?, 'principale', ?, ?)
            """,
            (code, principal_id, now, actor or None),
        )
    for norme_id in extras:
        conn.execute(
            """
            INSERT INTO qualite_methodologie_normes (essai_code, norme_id, role, created_at, created_by)
            VALUES (?, ?, 'complementaire', ?, ?)
            """,
            (code, norme_id, now, actor or None),
        )
    for procedure_id in procedures:
        conn.execute(
            """
            INSERT INTO qualite_methodologie_procedures (essai_code, procedure_id, created_at, created_by)
            VALUES (?, ?, ?, ?)
            """,
            (code, procedure_id, now, actor or None),
        )
    _write_history(
        conn,
        action="configuration",
        justification=motif,
        actor=actor,
        essai_code=code,
        detail=f"principale={principal_id or ''}; complementaires={','.join(str(item) for item in extras)}; procedures={','.join(str(item) for item in procedures)}",
    )
    return configuration(conn, code)


def _subject_row(conn: Any, subject_kind: str, subject_id: int):
    column = SUBJECT_KINDS.get(subject_kind)
    if column is None:
        raise NormeAssociationError("Le type de sujet est inconnu.")
    return conn.execute(
        f"SELECT * FROM qualite_essai_references_sujets WHERE {column} = ?",
        (int(subject_id),),
    ).fetchone()


def _write_history(
    conn: Any,
    *,
    action: str,
    justification: str,
    actor: str | None,
    essai_code: str | None = None,
    subject_kind: str | None = None,
    subject_id: int | None = None,
    detail: str | None = None,
) -> None:
    feuille_id = int(subject_id) if subject_kind == "feuille" and subject_id else None
    essai_id = int(subject_id) if subject_kind == "essai" and subject_id else None
    conn.execute(
        """
        INSERT INTO qualite_essai_references_historique (
            subject_kind, feuille_id, essai_id, essai_code, action, justification, actor, detail, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (subject_kind, feuille_id, essai_id, essai_code, action, justification, actor or None, detail, _now()),
    )


def _insert_norm_reference(conn: Any, sujet_id: int, role: str, norme_id: int, frozen_at: str) -> None:
    norme = _norme_row(conn, norme_id)
    edition_id = int(norme["reference_edition_id"]) if norme["reference_edition_id"] else None
    if edition_id:
        edition = conn.execute(
            "SELECT id FROM qualite_norme_editions WHERE id = ? AND norme_id = ?",
            (edition_id, int(norme_id)),
        ).fetchone()
        if edition is None:
            edition_id = None
    conn.execute(
        """
        INSERT INTO qualite_essai_references_normatives (
            sujet_id, role, norme_id, edition_id, canonical_code, edition_label, frozen_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(sujet_id),
            role,
            int(norme_id),
            edition_id,
            norme["canonical_code"] or "",
            _edition_label(conn, edition_id),
            frozen_at,
        ),
    )


def freeze_subject_references(
    conn: Any,
    subject_kind: str,
    subject_id: int,
    essai_code: str,
    actor: str | None = None,
) -> dict[str, Any] | None:
    """Enregistre les références de la méthodologie. Ne réécrit pas un gel déjà posé."""
    if subject_kind not in SUBJECT_KINDS or not schema_ready(conn):
        return None
    existing = _subject_row(conn, subject_kind, subject_id)
    if existing is not None:
        return read_subject_references(conn, subject_kind, subject_id)
    code = _code(essai_code)
    frozen_at = _now()
    feuille_id = int(subject_id) if subject_kind == "feuille" else None
    essai_id = int(subject_id) if subject_kind == "essai" else None
    conn.execute(
        """
        INSERT INTO qualite_essai_references_sujets (
            subject_kind, feuille_id, essai_id, essai_code, frozen_at, frozen_by
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (subject_kind, feuille_id, essai_id, code, frozen_at, actor or None),
    )
    sujet = _subject_row(conn, subject_kind, subject_id)
    config = configuration(conn, code) if code in ESSAI_CODE_BY_CODE else {
        "principal": None,
        "complementaires": [],
        "procedures": [],
    }
    if config.get("principal"):
        _insert_norm_reference(conn, int(sujet["id"]), "principale", int(config["principal"]["norme_id"]), frozen_at)
    for item in config.get("complementaires") or []:
        _insert_norm_reference(conn, int(sujet["id"]), "complementaire", int(item["norme_id"]), frozen_at)
    for item in config.get("procedures") or []:
        procedure = _procedure_row(conn, int(item["procedure_id"]))
        conn.execute(
            """
            INSERT INTO qualite_essai_references_procedures (
                sujet_id, procedure_id, procedure_code, procedure_title, procedure_version, frozen_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                int(sujet["id"]),
                int(procedure["id"]),
                procedure["code"] or "",
                procedure["title"] or "",
                procedure["version"] or "",
                frozen_at,
            ),
        )
    return read_subject_references(conn, subject_kind, subject_id)


def _documents_for_edition(conn: Any, norme_id: int, edition_id: int | None) -> list[dict[str, Any]]:
    if not edition_id:
        return []
    rows = conn.execute(
        """
        SELECT id, file_name, label, origin, edition_id
        FROM qualite_norme_documents
        WHERE norme_id = ? AND edition_id = ? AND origin = 'depot'
        ORDER BY id
        """,
        (int(norme_id), int(edition_id)),
    ).fetchall()
    return [
        {
            "document_id": int(row["id"]),
            "norme_id": int(norme_id),
            "edition_id": int(row["edition_id"]),
            "file_name": row["file_name"] or row["label"] or "PDF",
            "consult_path": f"/api/qualite/normes/{int(norme_id)}/documents/{int(row['id'])}/fichier",
        }
        for row in rows
    ]


def read_subject_references(conn: Any, subject_kind: str, subject_id: int) -> dict[str, Any]:
    if subject_kind not in SUBJECT_KINDS:
        raise NormeAssociationError("Le type de sujet est inconnu.")
    if not schema_ready(conn):
        return {
            "subject_kind": subject_kind,
            "subject_id": int(subject_id),
            "frozen": False,
            "historical": True,
            "missing_principal": False,
            "missing_label": "",
            "normes": [],
            "procedures": [],
            "history": [],
        }
    sujet = _subject_row(conn, subject_kind, subject_id)
    if sujet is None:
        return {
            "subject_kind": subject_kind,
            "subject_id": int(subject_id),
            "frozen": False,
            "historical": True,
            "missing_principal": False,
            "missing_label": "",
            "normes": [],
            "procedures": [],
            "history": [],
        }
    norms = conn.execute(
        """
        SELECT role, norme_id, edition_id, canonical_code, edition_label, frozen_at
        FROM qualite_essai_references_normatives
        WHERE sujet_id = ?
        ORDER BY CASE role WHEN 'principale' THEN 0 ELSE 1 END, id
        """,
        (int(sujet["id"]),),
    ).fetchall()
    procedures = conn.execute(
        """
        SELECT procedure_id, procedure_code, procedure_title, procedure_version, frozen_at
        FROM qualite_essai_references_procedures
        WHERE sujet_id = ?
        ORDER BY id
        """,
        (int(sujet["id"]),),
    ).fetchall()
    history = conn.execute(
        """
        SELECT id, action, justification, actor, detail, created_at
        FROM qualite_essai_references_historique
        WHERE subject_kind = ? AND (
            (subject_kind = 'feuille' AND feuille_id = ?)
            OR (subject_kind = 'essai' AND essai_id = ?)
        )
        ORDER BY id
        """,
        (subject_kind, int(subject_id), int(subject_id)),
    ).fetchall()
    principal = next((row for row in norms if row["role"] == "principale"), None)
    missing = principal is None or not principal["edition_id"]
    return {
        "subject_kind": subject_kind,
        "subject_id": int(subject_id),
        "essai_code": sujet["essai_code"],
        "frozen": True,
        "historical": False,
        "frozen_at": sujet["frozen_at"],
        "missing_principal": principal is None,
        "missing_edition": principal is not None and not principal["edition_id"],
        "missing_label": MISSING_PRINCIPAL if principal is None else "",
        "validation_allowed": not missing,
        "normes": [
            {
                "role": row["role"],
                "norme_id": int(row["norme_id"]),
                "edition_id": int(row["edition_id"]) if row["edition_id"] else None,
                "canonical_code": row["canonical_code"],
                "edition_label": row["edition_label"],
                "frozen_at": row["frozen_at"],
                "documents": _documents_for_edition(conn, int(row["norme_id"]), row["edition_id"]),
            }
            for row in norms
        ],
        "procedures": [
            {
                "procedure_id": int(row["procedure_id"]),
                "code": row["procedure_code"],
                "title": row["procedure_title"],
                "version": row["procedure_version"],
                "frozen_at": row["frozen_at"],
            }
            for row in procedures
        ],
        "history": [
            {
                "uid": int(row["id"]),
                "action": row["action"],
                "justification": row["justification"],
                "actor": row["actor"],
                "detail": row["detail"],
                "created_at": row["created_at"],
            }
            for row in history
        ],
    }


def validation_status(conn: Any, subject_kind: str, subject_id: int) -> dict[str, Any]:
    payload = read_subject_references(conn, subject_kind, subject_id)
    if not payload.get("frozen"):
        return {
            "allowed": True,
            "historical": True,
            "reason": "",
            "missing_label": "",
        }
    allowed = bool(payload.get("validation_allowed"))
    reason = ""
    if not allowed:
        reason = MISSING_PRINCIPAL if payload.get("missing_principal") else "Édition de référence normative à régulariser"
    return {
        "allowed": allowed,
        "historical": False,
        "reason": reason,
        "missing_label": payload.get("missing_label") or "",
    }


def assert_validation_allowed(conn: Any, subject_kind: str, subject_id: int) -> None:
    status = validation_status(conn, subject_kind, subject_id)
    if not status["allowed"]:
        raise HTTPException(status_code=409, detail=status["reason"])


def regularize_subject(
    conn: Any,
    subject_kind: str,
    subject_id: int,
    *,
    norme_id: int,
    edition_id: int,
    actor: str,
    justification: str,
) -> dict[str, Any]:
    _require_schema(conn)
    motif = str(justification or "").strip()
    if not motif:
        raise NormeAssociationError("La justification est obligatoire.")
    sujet = _subject_row(conn, subject_kind, subject_id)
    if sujet is None:
        raise NormeAssociationError("Cet essai n'a pas de références figées à régulariser.")
    norme = _norme_row(conn, int(norme_id))
    edition = conn.execute(
        "SELECT id, norme_id FROM qualite_norme_editions WHERE id = ?",
        (int(edition_id),),
    ).fetchone()
    if edition is None or int(edition["norme_id"]) != int(norme["id"]):
        raise NormeAssociationError("L'édition doit appartenir à la norme indiquée.")
    current = conn.execute(
        """
        SELECT id FROM qualite_essai_references_normatives
        WHERE sujet_id = ? AND role = 'principale'
        """,
        (int(sujet["id"]),),
    ).fetchone()
    label = _edition_label(conn, int(edition_id))
    if current is None:
        conn.execute(
            """
            INSERT INTO qualite_essai_references_normatives (
                sujet_id, role, norme_id, edition_id, canonical_code, edition_label, frozen_at
            ) VALUES (?, 'principale', ?, ?, ?, ?, ?)
            """,
            (int(sujet["id"]), int(norme["id"]), int(edition_id), norme["canonical_code"] or "", label, _now()),
        )
    else:
        conn.execute(
            """
            UPDATE qualite_essai_references_normatives
            SET norme_id = ?, edition_id = ?, canonical_code = ?, edition_label = ?
            WHERE id = ?
            """,
            (int(norme["id"]), int(edition_id), norme["canonical_code"] or "", label, int(current["id"])),
        )
    _write_history(
        conn,
        action="regularisation",
        justification=motif,
        actor=actor,
        essai_code=sujet["essai_code"],
        subject_kind=subject_kind,
        subject_id=subject_id,
        detail=f"norme_id={int(norme['id'])}; edition_id={int(edition_id)}",
    )
    return read_subject_references(conn, subject_kind, subject_id)


def modify_subject_references(
    conn: Any,
    subject_kind: str,
    subject_id: int,
    *,
    principal_norme_id: int,
    principal_edition_id: int,
    complementary: list[dict[str, int]] | None,
    procedures: list[dict[str, int]] | None,
    actor: str,
    justification: str,
) -> dict[str, Any]:
    _require_schema(conn)
    motif = str(justification or "").strip()
    if not motif:
        raise NormeAssociationError("La justification est obligatoire.")
    sujet = _subject_row(conn, subject_kind, subject_id)
    if sujet is None:
        raise NormeAssociationError("Cet essai n'a pas de références figées à modifier.")
    regularize_subject(
        conn,
        subject_kind,
        subject_id,
        norme_id=int(principal_norme_id),
        edition_id=int(principal_edition_id),
        actor=actor,
        justification=motif,
    )
    conn.execute(
        "DELETE FROM qualite_essai_references_normatives WHERE sujet_id = ? AND role = 'complementaire'",
        (int(sujet["id"]),),
    )
    conn.execute(
        "DELETE FROM qualite_essai_references_procedures WHERE sujet_id = ?",
        (int(sujet["id"]),),
    )
    frozen_at = _now()
    for item in complementary or []:
        norme_id = int(item["norme_id"])
        edition_id = int(item["edition_id"]) if item.get("edition_id") else None
        norme = _norme_row(conn, norme_id)
        if edition_id:
            edition = conn.execute(
                "SELECT id FROM qualite_norme_editions WHERE id = ? AND norme_id = ?",
                (edition_id, norme_id),
            ).fetchone()
            if edition is None:
                raise NormeAssociationError("L'édition complémentaire doit appartenir à la norme indiquée.")
        conn.execute(
            """
            INSERT INTO qualite_essai_references_normatives (
                sujet_id, role, norme_id, edition_id, canonical_code, edition_label, frozen_at
            ) VALUES (?, 'complementaire', ?, ?, ?, ?, ?)
            """,
            (int(sujet["id"]), norme_id, edition_id, norme["canonical_code"] or "", _edition_label(conn, edition_id), frozen_at),
        )
    for item in procedures or []:
        procedure = _procedure_row(conn, int(item["procedure_id"]))
        version = str(item.get("version") or procedure["version"] or "")
        conn.execute(
            """
            INSERT INTO qualite_essai_references_procedures (
                sujet_id, procedure_id, procedure_code, procedure_title, procedure_version, frozen_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (int(sujet["id"]), int(procedure["id"]), procedure["code"] or "", procedure["title"] or "", version, frozen_at),
        )
    _write_history(
        conn,
        action="modification_exceptionnelle",
        justification=motif,
        actor=actor,
        essai_code=sujet["essai_code"],
        subject_kind=subject_kind,
        subject_id=subject_id,
        detail="références figées modifiées",
    )
    return read_subject_references(conn, subject_kind, subject_id)


def associations_for_norme(conn: Any, norme_id: int) -> dict[str, Any]:
    if not schema_ready(conn):
        return {"norme_id": int(norme_id), "methodologies": [], "procedures": []}
    rows = conn.execute(
        """
        SELECT essai_code, role
        FROM qualite_methodologie_normes
        WHERE norme_id = ?
        ORDER BY essai_code, role
        """,
        (int(norme_id),),
    ).fetchall()
    methodologies = []
    procedure_ids: set[int] = set()
    for row in rows:
        code = row["essai_code"]
        methodologies.append({
            "essai_code": code,
            "essai_label": essai_code_label(code) or code,
            "role": row["role"],
        })
        linked = conn.execute(
            "SELECT procedure_id FROM qualite_methodologie_procedures WHERE essai_code = ?",
            (code,),
        ).fetchall()
        procedure_ids.update(int(item["procedure_id"]) for item in linked)
    procedures = []
    for procedure_id in sorted(procedure_ids):
        procedure = conn.execute(
            "SELECT id, code, title, version FROM qualite_procedures WHERE id = ?",
            (procedure_id,),
        ).fetchone()
        if procedure:
            procedures.append({
                "procedure_id": int(procedure["id"]),
                "code": procedure["code"],
                "title": procedure["title"],
                "version": procedure["version"] or "",
            })
    return {"norme_id": int(norme_id), "methodologies": methodologies, "procedures": procedures}


def server_verification_date() -> str:
    return _today()
