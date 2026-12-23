from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from api.auth import authorizations_for_user, get_current_user
from app.core.database import get_db_path
from app.services.dossier_emails_service import collect_dossier_emails
from app.services.essai_codes_catalog import LABO_ESSAI_TYPES, TERRAIN_ESSAI_TEMPLATES
from app.repositories.security_repository import SecurityRepository
from app.services.document_signature_flow import designate_redacteur, record_preview_circuit, remember_presentation_model, sign_document
from app.services.essai_lifecycle import (
    KIND_ESSAI,
    KIND_FEUILLE,
    KIND_TV,
    apply_transition,
    assert_lifecycle_permission,
    diff_revisions,
    get_revision,
    issue_subject,
    list_events,
    list_revisions,
    parse_subject_ref,
    unlock_subject,
    validate_subject,
)

router = APIRouter(tags=["Rapports validation"])
DB_PATH = get_db_path()

# Feuilles terrain avec rapport imprimable (file validation unifiée).
VALIDATED_FEUILLE_CODES = (
    "DE", "SC", "SO", "VC", "DF", "PL", "PLD", "WES", "FWD", "PMT", "ADH", "ACO", "PA", "PER",
)
VALIDATED_FEUILLE_CODES_SQL = ", ".join(f"'{code}'" for code in VALIDATED_FEUILLE_CODES)

# Essais labo + terrain stockés dans `essais` et exposés en rapport dédié.
_REPORTABLE_ESSAI_CODES = tuple(
    sorted(
        {
            *(entry["code"] for entry in LABO_ESSAI_TYPES),
            *(
                entry["code"]
                for entry in TERRAIN_ESSAI_TEMPLATES
                if entry["code"]
                not in {"GEN", "PMT", "SC", "SO", "DE"}  # ces méthodes sont des feuilles
            ),
        }
    )
)
_REPORTABLE_ESSAI_CODES_SQL = ", ".join(f"'{code}'" for code in _REPORTABLE_ESSAI_CODES)

# Rapport regroupé terre végétale (par échantillon).
TV_ESSAI_CODES = ("ID", "TX", "PH", "MO", "CA")
TV_ESSAI_CODES_SQL = ", ".join(f"'{code}'" for code in TV_ESSAI_CODES)

_ESSAI_LABELS = {
    **{entry["code"]: entry["label"] for entry in TERRAIN_ESSAI_TEMPLATES},
    **{entry["code"]: entry["label"] for entry in LABO_ESSAI_TYPES},
    "TV": "Terre végétale / substrat (rapport regroupé)",
}


def _conn() -> sqlite3.Connection:
    from app.core.database import connect_domain

    return connect_domain("core")


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _pmt_criteria_map(payload: dict[str, Any]) -> dict[str, Any]:
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    criteres = meta.get("criteres") if isinstance(meta.get("criteres"), dict) else {}
    return criteres


_PMT_SOURCE_LABELS = {
    "CCTP": "CCTP",
    "FTP": "FTP",
    "NORME": "Norme ou référentiel",
    "CLIENT": "Exigence client",
    "INTERNE": "Objectif interne",
    "AUTRE": "Autre",
}


def _pmt_source_label(value: Any) -> str:
    raw = _clean(value)
    return _PMT_SOURCE_LABELS.get(raw.upper(), raw)


def _pmt_active_criterion_sources(payload: dict[str, Any]) -> list[str]:
    sources: list[str] = []
    criteres = _pmt_criteria_map(payload)
    for key in ("individuel", "moyenne", "statistique"):
        item = criteres.get(key) if isinstance(criteres.get(key), dict) else {}
        if item.get("actif") is not True:
            continue
        source = _pmt_source_label(item.get("source"))
        if source and source not in sources:
            sources.append(source)
    return sources


def _pmt_missing_criterion_sources(payload: dict[str, Any]) -> list[str]:
    labels = {
        "individuel": "Seuil individuel minimal",
        "moyenne": "PMT moyenne minimale",
        "statistique": "Critère statistique",
    }
    missing: list[str] = []
    criteres = _pmt_criteria_map(payload)
    for key, label in labels.items():
        item = criteres.get(key) if isinstance(criteres.get(key), dict) else {}
        if item.get("actif") is True and not _clean(item.get("source")):
            missing.append(label)
    return missing


def _pmt_criteria_sources(payload: dict[str, Any]) -> str:
    return " · ".join(_pmt_active_criterion_sources(payload))


def _person_label(value: Any) -> str:
    if isinstance(value, dict):
        return _clean(value.get("display_name") or value.get("nom") or value.get("name") or value.get("email"))
    return _clean(value)


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    text = _clean(raw)
    if not text:
        return {}
    try:
        data = json.loads(text)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _status_from_payload(payload: dict[str, Any]) -> str:
    return _clean(
        payload.get("rapport_status")
        or payload.get("validation_status")
        or payload.get("report_status")
        or "Brouillon"
    )


def _row_lifecycle_status(row: Any, payload: dict[str, Any], fallback: str = "") -> str:
    mapped = dict(row) if row is not None and hasattr(row, "keys") else {}
    column_status = _clean(mapped.get("lifecycle_status"))
    if column_status:
        return column_status
    return _status_from_payload(payload) or _clean(fallback) or "Brouillon"


def _item_search_keys(item: dict[str, Any]) -> set[str]:
    source = _clean(item.get("source_id") or item.get("source_uid") or item.get("essai_id") or item.get("pmt_essai_id"))
    code = _clean(item.get("type")).upper()
    keys = {
        _clean(item.get("id")).upper(),
        _clean(item.get("uid")).upper(),
        _clean(item.get("essai_reference")).upper(),
        source.upper(),
        code,
    }
    if source:
        keys.add(f"ESSAI:{source}".upper())
        if code:
            keys.add(f"{code}:{source}".upper())
            keys.add(f"{code}-{source}".upper())
        parsed = parse_subject_ref(_clean(item.get("uid")))
        if parsed:
            kind, subject_id = parsed
            keys.add(f"{kind.upper()}:{subject_id}")
            if kind == KIND_ESSAI:
                keys.add(f"ESSAI:{subject_id}")
            elif kind == KIND_TV:
                keys.add(f"TV:{subject_id}")
            elif kind == KIND_FEUILLE:
                keys.add(f"{code}:{subject_id}")
    return {key for key in keys if key}


def _item_matches_search(item: dict[str, Any], search: str) -> bool:
    wanted = _clean(search).upper()
    if not wanted:
        return False
    if wanted in _item_search_keys(item):
        return True
    parsed = parse_subject_ref(wanted)
    if not parsed:
        return False
    kind, subject_id = parsed
    uid = _clean(item.get("uid")).upper()
    source = _clean(item.get("source_id") or item.get("source_uid") or item.get("essai_id") or item.get("pmt_essai_id"))
    if source != str(subject_id) and not uid.endswith(f":{subject_id}"):
        return False
    item_type = _clean(item.get("type")).upper()
    if kind == KIND_ESSAI:
        return item_type not in {"SC", "DE", "PL", "PMT", "TV", "VC", "SO", "PLD", "WES", "DF", "FWD"}
    if kind == KIND_TV:
        return item_type == "TV"
    if kind == KIND_FEUILLE:
        return item_type in {"SC", "DE", "PL", "PMT", "VC", "SO", "PLD", "WES", "DF", "FWD"}
    return uid.endswith(f":{subject_id}")


def _item_correction_fields(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "validation_comment": _clean(payload.get("validation_comment")),
        "correction_reasons": list(payload.get("correction_reasons") or [])
        if isinstance(payload.get("correction_reasons"), list)
        else [],
        "correction_requested_by": _clean(payload.get("correction_requested_by")),
        "correction_requested_at": _clean(payload.get("correction_requested_at") or payload.get("last_correction_at")),
        "technician_reply": _clean(payload.get("technician_reply")),
        "technician_replied_at": _clean(payload.get("technician_replied_at")),
        "technician_replied_by": _clean(payload.get("technician_replied_by")),
    }


def _validation_history_from_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw = payload.get("validation_history")
    if not isinstance(raw, list):
        return []

    items: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        items.append(
            {
                "id": _clean(item.get("id")) or f"hist-{index}",
                "user": _clean(item.get("user") or item.get("utilisateur") or item.get("created_by")),
                "action": _clean(item.get("action") or item.get("label") or item.get("event_type")),
                "time": _clean(item.get("time") or item.get("created_at") or item.get("date")),
                "comment": _clean(item.get("comment")),
            }
        )
    return items


def _append_validation_history(payload: dict[str, Any], body: "UpdateStatusBody", next_status: str) -> None:
    history = payload.get("validation_history")
    if not isinstance(history, list):
        history = []

    entry: dict[str, Any] = {
        "id": f"hist-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
        "user": _clean(body.user),
        "action": _clean(body.action) or next_status,
        "status": next_status,
        "comment": _clean(body.comment),
        "time": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M"),
    }
    if body.correction_reasons:
        entry["correction_reasons"] = list(body.correction_reasons)

    history.insert(0, entry)
    payload["validation_history"] = history[:30]


def _persist_feuille_validation(conn: sqlite3.Connection, feuille_id: int, body: "UpdateStatusBody", next_status: str) -> bool:
    row = conn.execute(
        "SELECT resultats_json FROM feuilles_terrain WHERE id = ?",
        (feuille_id,),
    ).fetchone()
    if not row:
        return False

    payload = _parse_json_dict(row["resultats_json"])
    feuille = conn.execute(
        "SELECT code_feuille FROM feuilles_terrain WHERE id = ?",
        (feuille_id,),
    ).fetchone()
    if feuille is not None and str(feuille["code_feuille"] or "").strip().upper() == "PMT":
        from app.services.pmt_relational import load_pmt_operational_payload

        payload = load_pmt_operational_payload(conn, int(feuille_id), payload, "PMT")
    payload["rapport_status"] = next_status
    payload["validation_status"] = next_status
    payload["report_status"] = next_status

    comment = _clean(body.comment)
    if comment:
        payload["validation_comment"] = comment

    if body.correction_reasons:
        payload["correction_reasons"] = list(body.correction_reasons)
        payload["last_correction_at"] = datetime.now(timezone.utc).isoformat()

    _append_validation_history(payload, body, next_status)

    if feuille is not None and str(feuille["code_feuille"] or "").strip().upper() == "PMT":
        from app.services.pmt_relational import store_pmt_operational_payload

        store_pmt_operational_payload(conn, int(feuille_id), payload, "PMT")
        conn.execute(
            "UPDATE feuilles_terrain SET updated_at = datetime('now') WHERE id = ?",
            (feuille_id,),
        )
    else:
        conn.execute(
            """
            UPDATE feuilles_terrain
            SET resultats_json = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (json.dumps(payload, ensure_ascii=False), feuille_id),
        )
    return True


def _ensure_echantillon_validation_column(conn: sqlite3.Connection) -> None:
    from app.core.domain_connection import table_columns

    cols = table_columns(conn, "echantillons")
    if "validation_json" not in cols:
        conn.execute("ALTER TABLE echantillons ADD COLUMN validation_json TEXT")


def _persist_essai_validation(conn: sqlite3.Connection, essai_id: int, body: "UpdateStatusBody", next_status: str) -> bool:
    row = conn.execute(
        "SELECT resultats FROM essais WHERE id = ?",
        (essai_id,),
    ).fetchone()
    if not row:
        return False

    payload = _parse_json_dict(row["resultats"])
    payload["rapport_status"] = next_status
    payload["validation_status"] = next_status
    payload["report_status"] = next_status

    comment = _clean(body.comment)
    if comment:
        payload["validation_comment"] = comment

    if body.correction_reasons:
        payload["correction_reasons"] = list(body.correction_reasons)
        payload["last_correction_at"] = datetime.now(timezone.utc).isoformat()

    _append_validation_history(payload, body, next_status)

    conn.execute(
        """
        UPDATE essais
        SET resultats = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (json.dumps(payload, ensure_ascii=False), essai_id),
    )
    return True


def _persist_tv_validation(conn: sqlite3.Connection, echantillon_id: int, body: "UpdateStatusBody", next_status: str) -> bool:
    _ensure_echantillon_validation_column(conn)
    row = conn.execute(
        "SELECT id, validation_json FROM echantillons WHERE id = ?",
        (echantillon_id,),
    ).fetchone()
    if not row:
        return False

    payload = _parse_json_dict(row["validation_json"])
    payload["rapport_status"] = next_status
    payload["validation_status"] = next_status
    payload["report_status"] = next_status

    comment = _clean(body.comment)
    if comment:
        payload["validation_comment"] = comment

    if body.correction_reasons:
        payload["correction_reasons"] = list(body.correction_reasons)
        payload["last_correction_at"] = datetime.now(timezone.utc).isoformat()

    _append_validation_history(payload, body, next_status)

    conn.execute(
        """
        UPDATE echantillons
        SET validation_json = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (json.dumps(payload, ensure_ascii=False), echantillon_id),
    )
    return True


def _default_status_for_essai(payload: dict[str, Any], statut_essai: str) -> str:
    explicit = _status_from_payload(payload)
    if explicit and explicit != "Brouillon":
        return explicit
    if explicit == "Brouillon" and (
        payload.get("rapport_status")
        or payload.get("validation_status")
        or payload.get("report_status")
    ):
        return explicit
    st = _clean(statut_essai).lower()
    if "termin" in st or "import" in st:
        return "À valider"
    return "Brouillon"


def _append_essai_items(conn: sqlite3.Connection, items: list[dict[str, Any]], search: str, limit: int) -> None:
    search_like = f"%{search}%"
    if search:
        rows = conn.execute(
            f"""
            SELECT
                e.id,
                e.essai_code,
                e.type_essai,
                e.statut,
                e.lifecycle_status,
                e.resultats,
                e.operateur,
                e.norme,
                e.updated_at,
                e.created_at,
                e.echantillon_id,
                ech.reference AS echantillon_reference,
                ech.localisation AS echantillon_localisation,
                ech.designation AS echantillon_designation,
                d.reference AS demande_reference,
                a.reference AS affaire_reference,
                a.client AS affaire_client
            FROM essais e
            LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
            LEFT JOIN demandes d ON d.id = ech.demande_id
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            WHERE UPPER(COALESCE(e.essai_code, '')) IN ({_REPORTABLE_ESSAI_CODES_SQL})
              AND (
                    UPPER(COALESCE(e.essai_code, '') || '-' || CAST(e.id AS TEXT)) LIKE ?
                 OR UPPER(COALESCE(ech.reference, '')) LIKE ?
                 OR UPPER(COALESCE(d.reference, '')) LIKE ?
                 OR UPPER(COALESCE(a.reference, '')) LIKE ?
                 OR CAST(e.id AS TEXT) = ?
                 OR UPPER('ESSAI:' || CAST(e.id AS TEXT)) = ?
                 OR UPPER(COALESCE(e.essai_code, '') || ':' || CAST(e.id AS TEXT)) = ?
                 OR UPPER(COALESCE(e.essai_code, '') || '-' || CAST(e.id AS TEXT)) = ?
                 OR UPPER(COALESCE(e.type_essai, '')) LIKE ?
              )
            ORDER BY e.updated_at DESC, e.id DESC
            LIMIT ?
            """,
            (search_like, search_like, search_like, search_like, search, search, search, search, search_like, int(limit)),
        ).fetchall()
    else:
        rows = conn.execute(
            f"""
            SELECT
                e.id,
                e.essai_code,
                e.type_essai,
                e.statut,
                e.lifecycle_status,
                e.resultats,
                e.operateur,
                e.norme,
                e.updated_at,
                e.created_at,
                e.echantillon_id,
                ech.reference AS echantillon_reference,
                ech.localisation AS echantillon_localisation,
                ech.designation AS echantillon_designation,
                d.reference AS demande_reference,
                a.reference AS affaire_reference,
                a.client AS affaire_client
            FROM essais e
            LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
            LEFT JOIN demandes d ON d.id = ech.demande_id
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            WHERE UPPER(COALESCE(e.essai_code, '')) IN ({_REPORTABLE_ESSAI_CODES_SQL})
              AND (
                    UPPER(COALESCE(e.statut, '')) LIKE 'TERMIN%'
                 OR UPPER(COALESCE(e.statut, '')) LIKE 'IMPORT%'
                 OR COALESCE(e.lifecycle_status, '') IN ('À valider', 'Correction demandée', 'Validé technique', 'Émis')
                 OR (
                        e.resultats IS NOT NULL
                    AND TRIM(e.resultats) NOT IN ('', '{{}}', 'null', 'NULL')
                 )
              )
            ORDER BY e.updated_at DESC, e.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()

    for row in rows:
        code = _clean(row["essai_code"]).upper()
        essai_id = int(row["id"])
        payload = _parse_json_dict(row["resultats"])
        validation = _validation_fields_from_payload(payload, _default_status_for_essai(payload, _clean(row["statut"])))
        status = _row_lifecycle_status(
            row,
            payload,
            validation["status"] or _default_status_for_essai(payload, _clean(row["statut"])),
        )
        ref = f"{code}-{essai_id}"
        label = _ESSAI_LABELS.get(code) or _clean(row["type_essai"]) or f"Essai {code}"
        items.append(
            {
                "id": ref,
                "uid": f"ESSAI:{essai_id}",
                "type": code,
                "title": f"Rapport {code} — {label}",
                "status": status,
                "author": _clean(row["operateur"]),
                "date": _clean(row["updated_at"] or row["created_at"]),
                "pages": 1,
                "warnings": 0,
                "blockers": 0,
                "source": _clean(row["norme"] or payload.get("norme")),
                "model": "",
                "affair": _clean(row["affaire_reference"]),
                "client": _clean(row["affaire_client"]),
                "site": _clean(
                    row["echantillon_localisation"]
                    or row["echantillon_designation"]
                    or row["echantillon_reference"]
                ),
                "source_uid": str(essai_id),
                "source_id": str(essai_id),
                "essai_id": str(essai_id),
                "essai_reference": ref,
                "echantillon_id": _clean(row["echantillon_id"]),
                "validation_comment": validation["validation_comment"],
                "correction_reasons": validation["correction_reasons"],
                "correction_requested_by": validation.get("correction_requested_by"),
                "correction_requested_at": validation.get("correction_requested_at"),
                "technician_reply": validation.get("technician_reply"),
                "technician_replied_at": validation.get("technician_replied_at"),
                "technician_replied_by": validation.get("technician_replied_by"),
                "history": validation["history"],
            }
        )


def _append_tv_items(conn: sqlite3.Connection, items: list[dict[str, Any]], search: str, limit: int) -> None:
    _ensure_echantillon_validation_column(conn)
    search_like = f"%{search}%"
    search_upper = search.upper()
    tv_id_from_search = ""
    match = re.match(r"^TV[-:]?(\d+)$", search_upper)
    if match:
        tv_id_from_search = match.group(1)

    if search:
        rows = conn.execute(
            f"""
            SELECT
                ech.id,
                ech.reference,
                ech.designation,
                ech.localisation,
                ech.statut,
                ech.validation_json,
                ech.updated_at,
                ech.created_at,
                d.reference AS demande_reference,
                a.reference AS affaire_reference,
                a.client AS affaire_client,
                (
                    SELECT COUNT(*)
                    FROM essais e
                    WHERE e.echantillon_id = ech.id
                      AND UPPER(COALESCE(e.essai_code, '')) IN ({TV_ESSAI_CODES_SQL})
                      AND (
                            UPPER(COALESCE(e.statut, '')) LIKE 'TERMIN%'
                         OR UPPER(COALESCE(e.statut, '')) LIKE 'IMPORT%'
                         OR (
                                e.resultats IS NOT NULL
                            AND TRIM(e.resultats) NOT IN ('', '{{}}', 'null', 'NULL')
                         )
                      )
                ) AS tv_essais_ready
            FROM echantillons ech
            LEFT JOIN demandes d ON d.id = ech.demande_id
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            WHERE (
                    CAST(ech.id AS TEXT) = ?
                 OR UPPER('TV-' || CAST(ech.id AS TEXT)) LIKE ?
                 OR UPPER(COALESCE(ech.reference, '')) LIKE ?
                 OR UPPER(COALESCE(d.reference, '')) LIKE ?
                 OR UPPER(COALESCE(a.reference, '')) LIKE ?
              )
              AND EXISTS (
                    SELECT 1 FROM essais e
                    WHERE e.echantillon_id = ech.id
                      AND UPPER(COALESCE(e.essai_code, '')) IN ({TV_ESSAI_CODES_SQL})
              )
            ORDER BY ech.updated_at DESC, ech.id DESC
            LIMIT ?
            """,
            (
                tv_id_from_search or search,
                search_like,
                search_like,
                search_like,
                search_like,
                int(limit),
            ),
        ).fetchall()
    else:
        rows = conn.execute(
            f"""
            SELECT
                ech.id,
                ech.reference,
                ech.designation,
                ech.localisation,
                ech.statut,
                ech.validation_json,
                ech.updated_at,
                ech.created_at,
                d.reference AS demande_reference,
                a.reference AS affaire_reference,
                a.client AS affaire_client,
                (
                    SELECT COUNT(*)
                    FROM essais e
                    WHERE e.echantillon_id = ech.id
                      AND UPPER(COALESCE(e.essai_code, '')) IN ({TV_ESSAI_CODES_SQL})
                      AND (
                            UPPER(COALESCE(e.statut, '')) LIKE 'TERMIN%'
                         OR UPPER(COALESCE(e.statut, '')) LIKE 'IMPORT%'
                         OR (
                                e.resultats IS NOT NULL
                            AND TRIM(e.resultats) NOT IN ('', '{{}}', 'null', 'NULL')
                         )
                      )
                ) AS tv_essais_ready
            FROM echantillons ech
            LEFT JOIN demandes d ON d.id = ech.demande_id
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            WHERE EXISTS (
                SELECT 1 FROM essais e
                WHERE e.echantillon_id = ech.id
                  AND UPPER(COALESCE(e.essai_code, '')) IN ({TV_ESSAI_CODES_SQL})
                  AND (
                        UPPER(COALESCE(e.statut, '')) LIKE 'TERMIN%'
                     OR UPPER(COALESCE(e.statut, '')) LIKE 'IMPORT%'
                     OR (
                            e.resultats IS NOT NULL
                        AND TRIM(e.resultats) NOT IN ('', '{{}}', 'null', 'NULL')
                     )
                  )
            )
            ORDER BY ech.updated_at DESC, ech.id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()

    for row in rows:
        ech_id = int(row["id"])
        payload = _parse_json_dict(row["validation_json"])
        validation = _validation_fields_from_payload(payload)
        status = _clean(
            payload.get("rapport_status")
            or payload.get("validation_status")
            or payload.get("report_status")
        )
        if not status:
            status = "À valider" if int(row["tv_essais_ready"] or 0) > 0 else "Brouillon"
        ref = f"TV-{ech_id}"
        items.append(
            {
                "id": ref,
                "uid": f"TV:{ech_id}",
                "type": "TV",
                "title": "Rapport TV — terre végétale / substrat",
                "status": status,
                "author": "",
                "date": _clean(row["updated_at"] or row["created_at"]),
                "pages": 1,
                "warnings": 0,
                "blockers": 0,
                "source": "ID · TX · PH · MO · CA",
                "model": "",
                "affair": _clean(row["affaire_reference"]),
                "client": _clean(row["affaire_client"]),
                "site": _clean(row["localisation"] or row["designation"] or row["reference"]),
                "source_uid": str(ech_id),
                "source_id": str(ech_id),
                "echantillon_id": str(ech_id),
                "essai_reference": _clean(row["reference"]) or ref,
                "validation_comment": validation["validation_comment"],
                "correction_reasons": validation["correction_reasons"],
                "correction_requested_by": validation.get("correction_requested_by"),
                "correction_requested_at": validation.get("correction_requested_at"),
                "technician_reply": validation.get("technician_reply"),
                "technician_replied_at": validation.get("technician_replied_at"),
                "technician_replied_by": validation.get("technician_replied_by"),
                "history": validation["history"],
            }
        )


def _validation_fields_from_payload(payload: dict[str, Any], fallback_status: str = "") -> dict[str, Any]:
    status = _status_from_payload(payload) if payload else _clean(fallback_status)
    if not status:
        status = _clean(fallback_status) or "Brouillon"
    correction_reasons = payload.get("correction_reasons")
    extra = _item_correction_fields(payload if isinstance(payload, dict) else {})
    return {
        "status": status,
        "validation_comment": extra["validation_comment"],
        "correction_reasons": list(correction_reasons)
        if isinstance(correction_reasons, list)
        else extra["correction_reasons"],
        "correction_requested_by": extra["correction_requested_by"],
        "correction_requested_at": extra["correction_requested_at"],
        "technician_reply": extra["technician_reply"],
        "technician_replied_at": extra["technician_replied_at"],
        "technician_replied_by": extra["technician_replied_by"],
        "history": _validation_history_from_payload(payload),
    }


def _find_sc_point(payload: dict[str, Any], point_uid: str, reference: str) -> dict[str, Any] | None:
    points = payload.get("points")
    if not isinstance(points, list):
        return None

    clean_uid = _clean(point_uid)
    if clean_uid:
        for point in points:
            if not isinstance(point, dict):
                continue
            if _clean(point.get("uid") or point.get("id")) == clean_uid:
                return point

    text = _clean(reference).upper()
    match = re.search(r"SC(\d+)$", text)
    wanted_code = f"SC{int(match.group(1))}" if match else ""
    if wanted_code:
        for point in points:
            if not isinstance(point, dict):
                continue
            point_code = _clean(point.get("point_code")).upper()
            if point_code == wanted_code:
                return point

    for point in points:
        if isinstance(point, dict):
            return point
    return None


def _carotte_coupes_count(point_payload: dict[str, Any]) -> int:
    coupes = point_payload.get("carotte_coupes")
    if isinstance(coupes, list) and coupes:
        return max(1, len(coupes))
    return 0


def _sc_report_pages(
    conn: sqlite3.Connection,
    feuille_id: str,
    payload: dict[str, Any],
    point_uid: str,
    reference: str,
) -> int:
    explicit = payload.get("pages")
    if explicit is not None:
        try:
            pages = int(explicit)
            if pages >= 1:
                return pages
        except (TypeError, ValueError):
            pass

    point = _find_sc_point(payload, point_uid, reference)
    if point:
        count = _carotte_coupes_count(point)
        if count:
            return count

    clean_point_uid = _clean(point_uid)
    if clean_point_uid.isdigit():
        row = conn.execute(
            "SELECT payload_json FROM points_terrain WHERE id = ?",
            (int(clean_point_uid),),
        ).fetchone()
        if row:
            count = _carotte_coupes_count(_parse_json_dict(row["payload_json"]))
            if count:
                return count

    clean_feuille_id = _clean(feuille_id)
    if clean_feuille_id.isdigit():
        row = conn.execute(
            """
            SELECT pt.payload_json
            FROM points_terrain pt
            INNER JOIN feuilles_terrain ft ON ft.serie_id = pt.serie_id
            WHERE ft.id = ?
            ORDER BY COALESCE(pt.ordre, 0), pt.id
            LIMIT 1
            """,
            (int(clean_feuille_id),),
        ).fetchone()
        if row:
            count = _carotte_coupes_count(_parse_json_dict(row["payload_json"]))
            if count:
                return count

    return 1


def _point_uid_from_reference(
    reference: str,
    payload: dict[str, Any],
    fallback_uid: str,
    point_prefix: str = "SC",
) -> str:
    text = _clean(reference).upper()
    prefix = _clean(point_prefix).upper() or "SC"
    match = re.search(rf"{re.escape(prefix)}(\d+)$", text)
    wanted_code = f"{prefix}{int(match.group(1))}" if match else ""
    points = payload.get("points")
    if isinstance(points, list) and wanted_code:
        for point in points:
            if not isinstance(point, dict):
                continue
            point_code = _clean(point.get("point_code")).upper()
            if point_code == wanted_code:
                point_uid = _clean(point.get("uid") or point.get("id"))
                if point_uid:
                    return point_uid
    return _clean(fallback_uid)


@router.get("")
def list_validation_reports(
    q: str | None = Query(default=None),
    reference: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
):
    search = _clean(reference or q).upper()
    search_like = f"%{search}%"
    items: list[dict[str, Any]] = []

    with _conn() as conn:
        if search:
            terrain_rows = conn.execute(
                f"""
                SELECT
                    ft.id,
                    ft.code_feuille,
                    ft.reference,
                    ft.lifecycle_status,
                    ft.working_revision,
                    ft.resultats_json,
                    ft.demande_id,
                    ft.intervention_id,
                    ft.campagne_id,
                    ft.created_at,
                    ft.updated_at,
                    (
                        SELECT CAST(pt.id AS TEXT)
                        FROM points_terrain pt
                        WHERE pt.serie_id = ft.serie_id
                        ORDER BY COALESCE(pt.ordre, 0), pt.id
                        LIMIT 1
                    ) AS sc_point_uid,
                    d.reference AS demande_reference,
                    a.reference AS affaire_reference,
                    a.affaire_nge AS affaire_nge,
                    a.chantier AS affaire_chantier,
                    a.client AS affaire_client,
                    COALESCE(i.sujet, i.type_intervention, '') AS intervention_label
                FROM feuilles_terrain ft
                LEFT JOIN demandes d ON d.id = ft.demande_id
                LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
                LEFT JOIN interventions i ON i.id = ft.intervention_id
                WHERE UPPER(COALESCE(ft.code_feuille, '')) IN ({VALIDATED_FEUILLE_CODES_SQL})
                  AND (
                        UPPER(COALESCE(ft.reference, '')) LIKE ?
                     OR CAST(ft.id AS TEXT) = ?
                     OR UPPER(COALESCE(ft.code_feuille, '') || ':' || CAST(ft.id AS TEXT)) = ?
                     OR UPPER(COALESCE(ft.code_feuille, '') || '-' || CAST(ft.id AS TEXT)) = ?
                  )
                ORDER BY ft.updated_at DESC, ft.id DESC
                LIMIT ?
                """,
                (search_like, search, search, search, int(limit)),
            ).fetchall()
        else:
            terrain_rows = conn.execute(
                f"""
                SELECT
                    ft.id,
                    ft.code_feuille,
                    ft.reference,
                    ft.lifecycle_status,
                    ft.working_revision,
                    ft.resultats_json,
                    ft.demande_id,
                    ft.intervention_id,
                    ft.campagne_id,
                    ft.created_at,
                    ft.updated_at,
                    (
                        SELECT CAST(pt.id AS TEXT)
                        FROM points_terrain pt
                        WHERE pt.serie_id = ft.serie_id
                        ORDER BY COALESCE(pt.ordre, 0), pt.id
                        LIMIT 1
                    ) AS sc_point_uid,
                    d.reference AS demande_reference,
                    a.reference AS affaire_reference,
                    a.affaire_nge AS affaire_nge,
                    a.chantier AS affaire_chantier,
                    a.client AS affaire_client,
                    COALESCE(i.sujet, i.type_intervention, '') AS intervention_label
                FROM feuilles_terrain ft
                LEFT JOIN demandes d ON d.id = ft.demande_id
                LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
                LEFT JOIN interventions i ON i.id = ft.intervention_id
                WHERE UPPER(COALESCE(ft.code_feuille, '')) IN ({VALIDATED_FEUILLE_CODES_SQL})
                ORDER BY ft.updated_at DESC, ft.id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()

        for row in terrain_rows:
            code = _clean(row["code_feuille"]).upper()
            ref = _clean(row["reference"])
            payload = _parse_json_dict(row["resultats_json"])
            if code == "PMT":
                from app.services.pmt_relational import load_pmt_operational_payload

                payload = load_pmt_operational_payload(conn, int(row["id"]), payload, "PMT")
            terrain_validation = _validation_fields_from_payload(payload)
            uid = _clean(row["id"])
            sc_point_uid = (
                _point_uid_from_reference(ref, payload, _clean(row["sc_point_uid"]), code)
                if code in {"SC", "SO"}
                else ""
            )
            contexte = payload.get("contexte") if isinstance(payload.get("contexte"), dict) else {}
            title = "Compte rendu visite chantier" if code == "VC" else f"Rapport {code}"
            site = _clean(
                contexte.get("zone")
                or payload.get("site")
                or payload.get("chantier")
                or row["intervention_label"]
            )
            items.append(
                {
                    "id": ref or f"{code}-{uid}",
                    "uid": f"{code}:{uid}",
                    "type": code,
                    "title": title,
                    "status": _row_lifecycle_status(row, payload, terrain_validation["status"]),
                    "author": _person_label(payload.get("redacteur")) or _person_label(payload.get("author")),
                    "date": _clean(payload.get("date_rapport") or row["updated_at"] or row["created_at"]),
                    "pages": _sc_report_pages(conn, uid, payload, sc_point_uid, ref)
                    if code == "SC"
                    else max(1, int(payload.get("pages") or 1)),
                    "warnings": int(payload.get("warnings") or 0),
                    "blockers": int(payload.get("blockers") or 0),
                    "source": _pmt_criteria_sources(payload) if code == "PMT" else _clean(payload.get("criteria_source") or payload.get("source_criteres")),
                    "criterion_sources": _pmt_active_criterion_sources(payload) if code == "PMT" else [],
                    "missing_criterion_sources": _pmt_missing_criterion_sources(payload) if code == "PMT" else [],
                    "model": _clean(payload.get("model_version") or payload.get("template_version")),
                    "affair": _clean(row["affaire_reference"]),
                    "affaire_nge": _clean(row["affaire_nge"]),
                    "client": _clean(row["affaire_client"]),
                    "site": site,
                    "chantier": _clean(row["affaire_chantier"]) or site,
                    "working_revision": int(row["working_revision"] or 1),
                    "redacteur": _person_label(payload.get("redacteur")),
                    "source_uid": uid,
                    "source_id": ref,
                    "essai_reference": ref,
                    "point_uid": sc_point_uid,
                    "validation_comment": terrain_validation["validation_comment"],
                    "correction_reasons": terrain_validation["correction_reasons"],
                    "correction_requested_by": terrain_validation.get("correction_requested_by"),
                    "correction_requested_at": terrain_validation.get("correction_requested_at"),
                    "technician_reply": terrain_validation.get("technician_reply"),
                    "technician_replied_at": terrain_validation.get("technician_replied_at"),
                    "technician_replied_by": terrain_validation.get("technician_replied_by"),
                    "history": terrain_validation["history"],
                }
            )

        _append_essai_items(conn, items, search, limit)
        _append_tv_items(conn, items, search, limit)

    # Unified ordering across types: most recent first.
    # Keep exact-match reference pinned first when a search term is provided.
    if search:
        exact = [item for item in items if _item_matches_search(item, search)]
        non_exact = [item for item in items if not _item_matches_search(item, search)]
        non_exact.sort(key=lambda item: _clean(item.get("date")), reverse=True)
        return exact + non_exact

    items.sort(key=lambda item: _clean(item.get("date")), reverse=True)
    return items


class UpdateStatusBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    action: str | None = None
    status: str | None = None
    comment: str | None = None
    user: str | None = None
    correction_reasons: list[str] | None = None
    presentation_model: str | None = None


def _actor(current: dict[str, Any], body_user: str = "") -> tuple[str, str]:
    email = _clean(current.get("sub") or current.get("email"))
    label = _clean(body_user) or _clean(current.get("display_name")) or email
    return email, label


def _preview_actor(current: dict[str, Any]) -> str:
    return _clean(current.get("preview_actor")).lower()


def _preview_circuit_response(report_id: str, current: dict[str, Any], action: str, requested_status: str = "") -> dict[str, Any] | None:
    actor = _preview_actor(current)
    if not actor:
        return None
    parsed = parse_subject_ref(_clean(report_id))
    message = "Acte de test enregistré. Le circuit officiel et les signatures officielles restent inchangés."
    if not parsed:
        return {"ok": True, "preview": True, "persisted": False, "report_id": _clean(report_id), "message": message}
    kind, subject_id = parsed
    with _conn() as conn:
        result = record_preview_circuit(
            conn,
            kind,
            subject_id,
            session_email=_clean(current.get("sub")),
            preview_actor=actor,
            action=action,
            requested_status=requested_status,
        )
    result.update({"report_id": _clean(report_id)})
    return result


def _require_subject(report_id: str) -> tuple[str, int]:
    parsed = parse_subject_ref(report_id)
    if not parsed:
        raise HTTPException(status_code=404, detail="Identifiant de rapport inconnu.")
    return parsed


@router.post("/{report_id}/status")
def update_report_status(report_id: str, body: UpdateStatusBody, current=Depends(get_current_user)):
    preview = _preview_circuit_response(report_id, current, _clean(body.action) or "status", _clean(body.status))
    if preview:
        return preview
    raw_id = _clean(report_id)
    next_status = _clean(body.status)
    email, label = _actor(current, _clean(body.user))
    parsed = parse_subject_ref(raw_id)
    if not parsed:
        return {
            "ok": True,
            "persisted": False,
            "report_id": raw_id,
            "status": next_status or "Brouillon",
            "action": _clean(body.action),
            "message": "Décision mémorisée côté interface uniquement.",
        }
    kind, subject_id = parsed
    with _conn() as conn:
        result = apply_transition(
            conn,
            kind,
            subject_id,
            action=_clean(body.action),
            status=next_status,
            actor_email=email,
            actor_label=label,
            comment=_clean(body.comment),
            reason_codes=list(body.correction_reasons or []),
            presentation_model=_clean(body.presentation_model),
            resolved=authorizations_for_user(current),
            reviser_email=_clean(getattr(body, "reviser_email", None) or (body.model_extra or {}).get("reviser_email")),
            reviser_name=_clean(getattr(body, "reviser_name", None) or (body.model_extra or {}).get("reviser_name")),
        )
    result.update({
        "ok": True,
        "persisted": True,
        "report_id": raw_id,
        "message": "Décision enregistrée.",
        "action": result.get("action") or _clean(body.action),
    })
    return result


class UnlockBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    reason: str | None = None
    comment: str | None = None
    correction_reasons: list[str] | None = None
    user: str | None = None


class CommentBody(BaseModel):
    model_config = ConfigDict(extra="allow")
    comment: str | None = None
    user: str | None = None


@router.post("/{report_id}/validate")
def validate_report(report_id: str, body: CommentBody, current=Depends(get_current_user)):
    preview = _preview_circuit_response(report_id, current, "validate", "Validé technique")
    if preview:
        return preview
    kind, subject_id = _require_subject(report_id)
    email, label = _actor(current, _clean(body.user))
    resolved = authorizations_for_user(current)
    assert_lifecycle_permission(resolved, kind, "validate")
    with _conn() as conn:
        result = validate_subject(
            conn, kind, subject_id, actor_email=email, actor_label=label, comment=_clean(body.comment)
        )
    result.update({"ok": True, "persisted": True, "report_id": _clean(report_id)})
    return result


@router.post("/{report_id}/unlock")
def unlock_report(report_id: str, body: UnlockBody, current=Depends(get_current_user)):
    preview = _preview_circuit_response(report_id, current, "unlock")
    if preview:
        return preview
    kind, subject_id = _require_subject(report_id)
    email, label = _actor(current, _clean(body.user))
    resolved = authorizations_for_user(current)
    assert_lifecycle_permission(resolved, kind, "unlock")
    with _conn() as conn:
        result = unlock_subject(
            conn,
            kind,
            subject_id,
            actor_email=email,
            actor_label=label,
            reason=_clean(body.reason) or _clean(body.comment),
            reason_codes=list(body.correction_reasons or []),
            reviser_email=_clean(getattr(body, "reviser_email", None) or (body.model_extra or {}).get("reviser_email")),
            reviser_name=_clean(getattr(body, "reviser_name", None) or (body.model_extra or {}).get("reviser_name")),
        )
    result.update({"ok": True, "persisted": True, "report_id": _clean(report_id)})
    return result


@router.post("/{report_id}/issue")
def issue_report(report_id: str, body: CommentBody, current=Depends(get_current_user)):
    preview = _preview_circuit_response(report_id, current, "issue", "Émis")
    if preview:
        return preview
    kind, subject_id = _require_subject(report_id)
    email, label = _actor(current, _clean(body.user))
    resolved = authorizations_for_user(current)
    assert_lifecycle_permission(resolved, kind, "issue")
    with _conn() as conn:
        result = issue_subject(
            conn, kind, subject_id, actor_email=email, actor_label=label, comment=_clean(body.comment)
        )
    result.update({"ok": True, "persisted": True, "report_id": _clean(report_id)})
    return result


class SignatureBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    responsibility: str
    pin: str
    identity_email: str
    competence_ack: str | None = None
    write_generation: int | None = None


class RedacteurBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    email: str


class ReportModelBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    model: str


def _session_signer(current: dict) -> tuple[str, str, str, dict]:
    email = _clean(current.get("sub")).lower()
    user = SecurityRepository().get_user_by_email(email) if email else None
    if not user:
        raise HTTPException(status_code=401, detail="Session sans identité officielle.")
    resolved = authorizations_for_user(current)
    return email, _clean(user["display_name"]), _clean(user["service_code"]), resolved


@router.get("/{report_id}/signataires")
def list_report_signers(report_id: str, current=Depends(get_current_user)):
    kind, subject_id = _require_subject(report_id)
    _email, _label, _service, resolved = _session_signer(current)
    repo = SecurityRepository()
    with _conn() as conn:
        from app.services.document_signature_flow import document_lab_code
        from app.services.document_signatures import signer_in_scope
        from app.services.essai_lifecycle import load_subject

        row = load_subject(conn, kind, subject_id)
        lab = document_lab_code(conn, kind, row)
    if not signer_in_scope(_clean(resolved.get("scope_code")), _service, lab, full_control=bool(resolved.get("full_control"))):
        raise HTTPException(status_code=403, detail="Ce document est hors de votre périmètre.")
    people = []
    for user in repo.list_active_users():
        if not int(user["is_active"] or 0):
            continue
        candidate = authorizations_for_user({"sub": _clean(user["email"])})
        if signer_in_scope(_clean(candidate.get("scope_code")), _clean(user["service_code"]), lab, full_control=bool(candidate.get("full_control"))):
            people.append({"email": _clean(user["email"]), "display_name": _clean(user["display_name"])})
    return {"signataires": people}


@router.post("/{report_id}/signatures")
def sign_report(report_id: str, body: SignatureBody, current=Depends(get_current_user)):
    if _clean(body.identity_email).lower() != _clean(current.get("sub")).lower():
        raise HTTPException(status_code=403, detail="La signature ne peut pas être faite au nom d'un autre utilisateur.")
    kind, subject_id = _require_subject(report_id)
    email, label, service_code, resolved = _session_signer(current)
    with _conn() as conn:
        result = sign_document(
            conn,
            kind,
            subject_id,
            responsibility=_clean(body.responsibility),
            actor_email=email,
            actor_label=label,
            service_code=service_code,
            scope_code=_clean(resolved.get("scope_code")),
            full_control=bool(resolved.get("full_control")),
            pin=body.pin,
            resolved=resolved,
            preview_actor=_preview_actor(current),
            competence_ack=_clean(body.competence_ack),
            write_generation=body.write_generation,
        )
    result.update({
        "ok": True,
        "persisted": not bool(result.get("preview")),
        "preview": bool(result.get("preview")),
        "report_id": _clean(report_id),
    })
    return result


@router.put("/{report_id}/redacteur")
def assign_report_redacteur(report_id: str, body: RedacteurBody, current=Depends(get_current_user)):
    kind, subject_id = _require_subject(report_id)
    email, _label, service_code, resolved = _session_signer(current)
    chosen = SecurityRepository().get_user_by_email(_clean(body.email).lower())
    if not chosen or not int(chosen["is_active"] or 0):
        raise HTTPException(status_code=404, detail="Rédacteur introuvable.")
    with _conn() as conn:
        from app.services.document_signature_flow import document_lab_code
        from app.services.document_signatures import signer_in_scope
        from app.services.essai_lifecycle import load_subject

        row = load_subject(conn, kind, subject_id)
        lab = document_lab_code(conn, kind, row)
        chosen_auth = authorizations_for_user({"sub": _clean(chosen["email"])})
        if not signer_in_scope(_clean(chosen_auth.get("scope_code")), _clean(chosen["service_code"]), lab, full_control=bool(chosen_auth.get("full_control"))):
            raise HTTPException(status_code=403, detail="Ce rédacteur est hors du périmètre du document.")
        if not signer_in_scope(_clean(resolved.get("scope_code")), service_code, lab, full_control=bool(resolved.get("full_control"))):
            raise HTTPException(status_code=403, detail="Ce document est hors de votre périmètre.")
        from app.services.essai_lifecycle import assert_lifecycle_permission
        assert_lifecycle_permission(resolved, kind, "submit")
        redacteur = designate_redacteur(
            conn,
            kind,
            subject_id,
            actor_email=email,
            redacteur_email=_clean(chosen["email"]),
            redacteur_name=_clean(chosen["display_name"]),
        )
    return {"ok": True, "redacteur": redacteur}


@router.put("/{report_id}/modele")
def remember_report_model(report_id: str, body: ReportModelBody, current=Depends(get_current_user)):
    kind, subject_id = _require_subject(report_id)
    _email, _label, service_code, resolved = _session_signer(current)
    with _conn() as conn:
        from app.services.document_signature_flow import document_lab_code
        from app.services.document_signatures import signer_in_scope
        from app.services.essai_lifecycle import assert_lifecycle_permission, load_subject

        row = load_subject(conn, kind, subject_id)
        lab = document_lab_code(conn, kind, row)
        if not signer_in_scope(_clean(resolved.get("scope_code")), service_code, lab, full_control=bool(resolved.get("full_control"))):
            raise HTTPException(status_code=403, detail="Ce document est hors de votre périmètre.")
        assert_lifecycle_permission(resolved, kind, "submit")
        model = remember_presentation_model(conn, kind, subject_id, body.model)
    return {"ok": True, "presentation_model": model}


@router.get("/{report_id}/revisions")
def list_report_revisions(report_id: str, current=Depends(get_current_user)):
    kind, subject_id = _require_subject(report_id)
    assert_lifecycle_permission(authorizations_for_user(current), kind, "view")
    with _conn() as conn:
        items = list_revisions(conn, kind, subject_id)
        events = list_events(conn, kind, subject_id)
    return {"ok": True, "report_id": _clean(report_id), "revisions": items, "events": events}


@router.get("/{report_id}/revisions/{revision_no}")
def get_report_revision(report_id: str, revision_no: int, current=Depends(get_current_user)):
    kind, subject_id = _require_subject(report_id)
    assert_lifecycle_permission(authorizations_for_user(current), kind, "view")
    with _conn() as conn:
        revision = get_revision(conn, kind, subject_id, revision_no)
    revision["pdf_archived"] = False
    revision["historical_data"] = True
    revision["historical_report_note"] = (
        "Les données techniques proviennent de la version immuable. "
        "Le PDF n'est pas archivé : l'impression ou l'enregistrement se fait dans le navigateur."
    )
    return revision


@router.get("/{report_id}/revisions/{left_no}/diff/{right_no}")
def diff_report_revisions(report_id: str, left_no: int, right_no: int, current=Depends(get_current_user)):
    kind, subject_id = _require_subject(report_id)
    assert_lifecycle_permission(authorizations_for_user(current), kind, "view")
    with _conn() as conn:
        return diff_revisions(conn, kind, subject_id, left_no, right_no)


@router.post("/{report_id}/preview")
def refresh_report_preview(report_id: str):
    return {"ok": True, "report_id": _clean(report_id)}


@router.get("/{report_id}/dossier-emails")
def get_report_dossier_emails(report_id: str):
    with _conn() as conn:
        return collect_dossier_emails(conn, report_id)

