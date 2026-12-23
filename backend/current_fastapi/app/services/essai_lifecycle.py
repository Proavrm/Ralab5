"""Ciclo de vida central dos ensaios: validação, bloqueio, versões e eventos.

A cópia de trabalho permanece em core.essais / feuilles_terrain / echantillons.
As versões validadas são linhas imutáveis em core.essai_revisions.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.services.feuille_rapport_validation_service import (
    CORRECTION_REQUESTED_STATUS,
    LOCKED_RAPPORT_STATUSES,
    parse_resultats_payload,
    rapport_status_from_payload,
)
from app.services.post_authorizations import cell_allowed
from app.services.realisation_date import assert_realisation_date, realisation_date

MIGRATION_SQL = (
    Path(__file__).resolve().parents[2] / "postgres" / "migrations" / "2026_11_13_essai_lifecycle.sql"
)

STATUS_BROUILLON = "Brouillon"
STATUS_A_VALIDER = "À valider"
STATUS_VALIDE = "Validé technique"
STATUS_EMIS = "Émis"
STATUS_REFUSE = "Refusé"
ALREADY_VALIDATED = "Cet essai est déjà validé."

LOCKED_STATUSES = LOCKED_RAPPORT_STATUSES
VALIDATED_STATUSES = frozenset({STATUS_VALIDE, STATUS_EMIS, STATUS_REFUSE})
EDITABLE_STATUSES = frozenset({STATUS_BROUILLON, CORRECTION_REQUESTED_STATUS, ""})

KIND_ESSAI = "essai"
KIND_FEUILLE = "feuille"
KIND_TV = "tv"
SUBJECT_KINDS = (KIND_ESSAI, KIND_FEUILLE, KIND_TV)

TV_ESSAI_CODES = frozenset({"ID", "TX", "PH", "MO", "CA"})
FEUILLE_REPORT_CODES = frozenset({
    "DE", "SC", "SO", "VC", "DF", "PL", "PLD", "WES", "FWD", "PMT", "ADH", "ACO", "PA", "PER",
})

SUBJECT_TABLE = {
    KIND_ESSAI: "essais",
    KIND_FEUILLE: "feuilles_terrain",
    KIND_TV: "echantillons",
}
SUBJECT_PAYLOAD_COLUMN = {
    KIND_ESSAI: "resultats",
    KIND_FEUILLE: "resultats_json",
    KIND_TV: "validation_json",
}

LIFECYCLE_COLUMNS = (
    "lifecycle_status",
    "working_revision",
    "current_immutable_revision_id",
    "write_generation",
    "validated_at",
    "validated_by",
)

# Consultar: view. Editar cópia de trabalho: update.
# Validar / recusar: validate. Emitir: sign (com fallback validate).
# Desbloquear: validate — os postos de terreno não têm `close` em affaires_rst.
# Um utilizador com apenas `update` NÃO desbloqueia.
PERMISSION_ACTION = {
    "view": "view",
    "edit": "update",
    "submit": "update",
    "validate": "validate",
    "issue": "sign",
    "unlock": "validate",
    "refuse": "validate",
}

_SCHEMA_READY = False


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _now() -> str:
    """Instant UTC, stocké en texte sans fuseau.

    Dette technique : created_at des événements, validated_at des révisions
    et validated_at de la feuille sont des textes. L'affichage les relit
    comme UTC. Ne pas réécrire l'historique existant et ne pas appliquer
    cette lecture aux dates métier sans heure.
    """
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _now_precise() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")


def _now_display() -> str:
    return datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M")


def _as_dict(row: Any) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, "keys"):
        return {key: row[key] for key in row.keys()}
    return dict(row)


def _json_load(raw: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    text = _clean(raw)
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        return {}


def _json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _payload_from_row(kind: str, row: dict[str, Any]) -> dict[str, Any]:
    column = SUBJECT_PAYLOAD_COLUMN[kind]
    parsed = parse_resultats_payload(row.get(column))
    return parsed if isinstance(parsed, dict) else {}


def is_locked_status(status: str) -> bool:
    normalized = _clean(status)
    if normalized == CORRECTION_REQUESTED_STATUS:
        return False
    if normalized in EDITABLE_STATUSES:
        return False
    return normalized in LOCKED_STATUSES


def is_validated_status(status: str) -> bool:
    return _clean(status) in VALIDATED_STATUSES


def lifecycle_status_from_payload(payload: dict[str, Any], fallback: str = STATUS_BROUILLON) -> str:
    status = rapport_status_from_payload(payload)
    return status or fallback or STATUS_BROUILLON


def lifecycle_status_from_row(kind: str, row: dict[str, Any]) -> str:
    column_status = _clean(row.get("lifecycle_status"))
    if column_status:
        return column_status
    payload = _payload_from_row(kind, row)
    operational = _clean(row.get("statut"))
    from_json = lifecycle_status_from_payload(payload, "")
    if from_json and from_json != STATUS_BROUILLON:
        return from_json
    if operational in LOCKED_STATUSES:
        return operational
    return from_json or STATUS_BROUILLON


LIFECYCLE_PAYLOAD_KEYS = (
    "rapport_status",
    "validation_status",
    "report_status",
    "validation_comment",
    "correction_reasons",
    "last_correction_at",
    "correction_requested_by",
    "correction_requested_at",
    "technician_reply",
    "technician_replied_at",
    "technician_replied_by",
    "validation_history",
    "presentation_model",
    "redacteur",
    "redacteur_history",
    "redacteur_precedent",
    "revision_responsible",
    "redaction_invalid_before",
)


def merge_lifecycle_payload_fields(incoming: Any, previous: Any) -> Any:
    incoming_obj = parse_resultats_payload(incoming)
    previous_obj = parse_resultats_payload(previous)
    if not isinstance(incoming_obj, dict) or not isinstance(previous_obj, dict):
        return incoming
    merged = dict(incoming_obj)
    for key in LIFECYCLE_PAYLOAD_KEYS:
        current_value = merged.get(key)
        previous_value = previous_obj.get(key)
        if key == "validation_history":
            if (not isinstance(current_value, list) or not current_value) and isinstance(previous_value, list):
                merged[key] = previous_value
            continue
        empty = current_value in (None, "", [], {})
        if empty and previous_value not in (None, "", [], {}):
            merged[key] = previous_value
    if isinstance(incoming, str):
        return _json_dump(merged)
    return merged


def public_lifecycle(kind: str, row: dict[str, Any]) -> dict[str, Any]:
    status = lifecycle_status_from_row(kind, row)
    payload = _payload_from_row(kind, row)
    return {
        "lifecycle_status": status,
        "rapport_status": status,
        "lifecycle_locked": is_locked_status(status),
        "working_revision": int(row.get("working_revision") or 1),
        "current_immutable_revision_id": row.get("current_immutable_revision_id"),
        "write_generation": int(row.get("write_generation") or 1),
        "validated_at": _clean(row.get("validated_at")),
        "validated_by": _clean(row.get("validated_by")),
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


def _raw_connection(conn: Any):
    raw = getattr(conn, "_raw", None)
    if raw is not None:
        return raw
    inner = getattr(conn, "_connection", None)
    return getattr(inner, "_raw", None)


def _table_columns(conn: Any, table: str) -> set[str]:
    from app.core.domain_connection import table_columns

    return table_columns(conn, table)


def _has_lifecycle_columns(conn: Any, table: str) -> bool:
    return "lifecycle_status" in _table_columns(conn, table)


def _install_immutable_triggers(conn: Any) -> None:
    raw = _raw_connection(conn)
    if raw is None:
        return
    raw.execute(
        """
        CREATE OR REPLACE FUNCTION core.refuse_essai_archive_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $fn$
        BEGIN
          RAISE EXCEPTION 'essai archive immuable';
        END;
        $fn$
        """
    )
    for table in ("essai_revisions", "essai_events"):
        raw.execute(f"DROP TRIGGER IF EXISTS {table}_immutable ON core.{table}")
        raw.execute(
            f"""
            CREATE TRIGGER {table}_immutable
            BEFORE UPDATE OR DELETE ON core.{table}
            FOR EACH ROW EXECUTE PROCEDURE core.refuse_essai_archive_mutation()
            """
        )
    raw.execute("DROP TRIGGER IF EXISTS essai_revision_documents_delete ON core.essai_revision_documents")
    raw.execute(
        """
        CREATE TRIGGER essai_revision_documents_delete
        BEFORE DELETE ON core.essai_revision_documents
        FOR EACH ROW EXECUTE PROCEDURE core.refuse_essai_archive_mutation()
        """
    )


def _strip_sql_comments(sql: str) -> str:
    lines = []
    for line in sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        lines.append(line)
    return "\n".join(lines)


def ensure_essai_lifecycle_schema(conn: Any) -> None:
    global _SCHEMA_READY
    if "lifecycle_status" in _table_columns(conn, "essais") and _table_columns(conn, "essai_revisions"):
        _SCHEMA_READY = True
        return
    sql = _strip_sql_comments(MIGRATION_SQL.read_text(encoding="utf-8"))
    conn.executescript(sql)
    _install_immutable_triggers(conn)
    _backfill_lifecycle_status(conn)
    _SCHEMA_READY = True


def _backfill_lifecycle_status(conn: Any) -> None:
    specs = (
        (KIND_ESSAI, "essais", "resultats"),
        (KIND_FEUILLE, "feuilles_terrain", "resultats_json"),
        (KIND_TV, "echantillons", "validation_json"),
    )
    for kind, table, column in specs:
        if not _has_lifecycle_columns(conn, table):
            continue
        columns = _table_columns(conn, table)
        if column not in columns:
            continue
        rows = conn.execute(
            f"SELECT id, {column} AS payload, statut, lifecycle_status FROM {table} "
            "WHERE COALESCE(lifecycle_status, '') IN ('', 'Brouillon')"
        ).fetchall()
        for row in rows:
            mapped = _as_dict(row)
            payload = parse_resultats_payload(mapped.get("payload"))
            status = lifecycle_status_from_payload(payload, "")
            operational = _clean(mapped.get("statut"))
            if not status or status == STATUS_BROUILLON:
                if operational in LOCKED_STATUSES:
                    status = operational
                else:
                    continue
            conn.execute(
                f"UPDATE {table} SET lifecycle_status = ? WHERE id = ? AND COALESCE(lifecycle_status, '') IN ('', 'Brouillon')",
                (status, int(mapped["id"])),
            )


def parse_subject_ref(report_id: str) -> tuple[str, int] | None:
    raw = _clean(report_id)
    if not raw or ":" not in raw:
        return None
    prefix, rest = raw.split(":", 1)
    if not rest.strip().isdigit():
        return None
    subject_id = int(rest.strip())
    code = prefix.strip().upper()
    if code == "ESSAI":
        return KIND_ESSAI, subject_id
    if code == "TV":
        return KIND_TV, subject_id
    if code in FEUILLE_REPORT_CODES:
        return KIND_FEUILLE, subject_id
    return KIND_ESSAI, subject_id


def subject_ref(kind: str, subject_id: int, feuille_code: str = "") -> str:
    if kind == KIND_ESSAI:
        return f"ESSAI:{subject_id}"
    if kind == KIND_TV:
        return f"TV:{subject_id}"
    code = _clean(feuille_code).upper() or "SC"
    return f"{code}:{subject_id}"


def permission_modules(kind: str) -> tuple[str, ...]:
    if kind == KIND_FEUILLE:
        return ("laboratoire", "affaires_rst")
    return ("laboratoire",)


def assert_lifecycle_permission(resolved: dict[str, Any] | None, kind: str, action: str) -> None:
    wanted = PERMISSION_ACTION.get(action, action)
    modules = permission_modules(kind)
    if resolved and resolved.get("full_control"):
        return
    if any(cell_allowed(resolved, module, wanted) for module in modules):
        return
    if action == "issue" and any(cell_allowed(resolved, module, "validate") for module in modules):
        return
    if action == "submit" and any(cell_allowed(resolved, module, "validate") for module in modules):
        return
    raise HTTPException(
        status_code=403,
        detail="Cette action n'est pas ouverte pour votre poste.",
    )


def _select_subject(conn: Any, kind: str, subject_id: int, *, for_update: bool = False) -> dict[str, Any] | None:
    table = SUBJECT_TABLE[kind]
    sql = f"SELECT * FROM {table} WHERE id = ?"
    if for_update:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (int(subject_id),)).fetchone()
    return _as_dict(row) if row is not None else None


def load_subject(conn: Any, kind: str, subject_id: int, *, for_update: bool = False) -> dict[str, Any]:
    ensure_essai_lifecycle_schema(conn)
    row = _select_subject(conn, kind, subject_id, for_update=for_update)
    if not row:
        raise HTTPException(status_code=404, detail="Enregistrement introuvable.")
    if kind == KIND_FEUILLE and str(row.get("code_feuille") or "").strip().upper() == "PMT":
        from app.services.pmt_relational import load_pmt_operational_payload
        import json

        payload = load_pmt_operational_payload(conn, int(subject_id), row.get("resultats_json"), "PMT")
        from app.services.document_signature_flow import attach_document_signatures

        attach_document_signatures(conn, kind, int(subject_id), payload)
        row["resultats_json"] = json.dumps(payload, ensure_ascii=False)
    return row


def is_subject_locked(conn: Any, kind: str, subject_id: int) -> bool:
    ensure_essai_lifecycle_schema(conn)
    row = _select_subject(conn, kind, subject_id)
    if not row:
        return False
    if is_locked_status(lifecycle_status_from_row(kind, row)):
        return True
    if kind == KIND_ESSAI:
        echantillon_id = row.get("echantillon_id")
        code = _clean(row.get("essai_code")).upper()
        if echantillon_id and code in TV_ESSAI_CODES:
            parent = _select_subject(conn, KIND_TV, int(echantillon_id))
            if parent and is_locked_status(lifecycle_status_from_row(KIND_TV, parent)):
                return True
    return False


def assert_subject_writable(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    action: str = "modifier cet essai",
    expected_generation: int | None = None,
) -> dict[str, Any]:
    row = load_subject(conn, kind, subject_id, for_update=True)
    status = lifecycle_status_from_row(kind, row)
    if is_locked_status(status):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Enregistrement verrouillé — statut « {status} ». "
                f"Impossible de {action} sans déverrouillage justifié."
            ),
        )
    if kind == KIND_ESSAI:
        echantillon_id = row.get("echantillon_id")
        code = _clean(row.get("essai_code")).upper()
        if echantillon_id and code in TV_ESSAI_CODES:
            parent = _select_subject(conn, KIND_TV, int(echantillon_id), for_update=True)
            if parent and is_locked_status(lifecycle_status_from_row(KIND_TV, parent)):
                raise HTTPException(
                    status_code=409,
                    detail="Rapport terre végétale verrouillé. Impossible de modifier cet essai.",
                )
    if expected_generation is not None:
        current = int(row.get("write_generation") or 1)
        if current != int(expected_generation):
            raise HTTPException(
                status_code=409,
                detail="L'essai a été modifié par un autre utilisateur. Rechargez avant d'enregistrer.",
            )
    return row


def touch_working_copy(conn: Any, kind: str, subject_id: int) -> None:
    table = SUBJECT_TABLE[kind]
    if not _has_lifecycle_columns(conn, table):
        return
    conn.execute(
        f"UPDATE {table} SET write_generation = COALESCE(write_generation, 1) + 1, updated_at = datetime('now') WHERE id = ?",
        (int(subject_id),),
    )


def _extract_equipment_snapshots(payload: dict[str, Any]) -> list[Any]:
    found: list[Any] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            snapshot = node.get("equipment_snapshot") or node.get("equipement_snapshot")
            if isinstance(snapshot, dict) and snapshot:
                found.append(snapshot)
            snapshots = node.get("equipment_snapshots") or node.get("equipements_snapshots")
            if isinstance(snapshots, list):
                found.extend(item for item in snapshots if isinstance(item, dict))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return found


def _extract_norme(row: dict[str, Any], payload: dict[str, Any]) -> dict[str, str]:
    code = _clean(
        payload.get("norme")
        or payload.get("norme_code")
        or payload.get("standard")
        or row.get("norme")
    )
    edition = _clean(
        payload.get("norme_edition")
        or payload.get("edition")
        or payload.get("norme_version")
        or payload.get("model_version")
    )
    return {"code": code, "edition": edition}


def _photo_references(kind: str, subject_id: int) -> list[dict[str, Any]]:
    if kind not in {KIND_ESSAI, KIND_FEUILLE}:
        return []
    from app.services.photo_archive import snapshot_photo_references

    return snapshot_photo_references(kind, int(subject_id))


def _load_related_points(conn: Any, feuille_row: dict[str, Any]) -> list[dict[str, Any]]:
    serie_id = feuille_row.get("serie_id")
    if not serie_id:
        return []
    try:
        point_rows = conn.execute(
            "SELECT * FROM points_terrain WHERE serie_id = ? ORDER BY COALESCE(ordre, 0), id",
            (int(serie_id),),
        ).fetchall()
    except Exception:
        return []
    points = []
    for point in point_rows:
        item = _as_dict(point)
        point_id = int(item.get("id") or 0)
        couches = []
        try:
            couche_rows = conn.execute(
                "SELECT * FROM sondage_couches WHERE point_terrain_id = ? ORDER BY id",
                (point_id,),
            ).fetchall()
            for couche in couche_rows:
                couche_item = _as_dict(couche)
                couche_id = int(couche_item.get("id") or 0)
                try:
                    prelevs = conn.execute(
                        "SELECT * FROM prelevements WHERE sondage_couche_id = ? ORDER BY id",
                        (couche_id,),
                    ).fetchall()
                    couche_item["prelevements"] = [_as_dict(prelev) for prelev in prelevs]
                except Exception:
                    couche_item["prelevements"] = []
                couches.append(couche_item)
        except Exception:
            couches = []
        item["couches"] = couches
        points.append(item)
    return points


def _load_tv_essais(conn: Any, echantillon_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM essais WHERE echantillon_id = ? AND UPPER(COALESCE(essai_code, '')) IN ('ID','TX','PH','MO','CA') ORDER BY id",
        (int(echantillon_id),),
    ).fetchall()
    return [_as_dict(row) for row in rows]


def _load_context(conn: Any, kind: str, row: dict[str, Any]) -> dict[str, Any]:
    demande_id = row.get("demande_id")
    intervention_id = row.get("intervention_id")
    echantillon_id = row.get("echantillon_id")
    campagne_id = row.get("campagne_id") or row.get("campaign_id")
    if kind == KIND_ESSAI and not demande_id:
        linked = conn.execute(
            """
            SELECT COALESCE(ech.demande_id, i.demande_id) AS demande_id,
                   COALESCE(ech.labo_code, d.labo_code) AS labo_code,
                   ech.reference AS echantillon_reference,
                   i.reference AS intervention_reference,
                   i.technicien AS technicien,
                   d.reference AS demande_reference,
                   a.reference AS affaire_reference,
                   a.affaire_nge AS affaire_nge,
                   a.client AS affaire_client,
                   a.chantier AS chantier
            FROM essais e
            LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
            LEFT JOIN interventions i ON i.id = e.intervention_id
            LEFT JOIN demandes d ON d.id = COALESCE(ech.demande_id, i.demande_id)
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            WHERE e.id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        return _as_dict(linked)
    if kind == KIND_TV:
        linked = conn.execute(
            """
            SELECT ech.reference AS echantillon_reference,
                   ech.labo_code AS labo_code,
                   d.reference AS demande_reference,
                   a.reference AS affaire_reference,
                   a.affaire_nge AS affaire_nge,
                   a.client AS affaire_client,
                   a.chantier AS chantier
            FROM echantillons ech
            LEFT JOIN demandes d ON d.id = ech.demande_id
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            WHERE ech.id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        return _as_dict(linked)
    if kind == KIND_FEUILLE:
        table = SUBJECT_TABLE[kind]
        id_col = "ft" if kind == KIND_FEUILLE else "p"
        linked = conn.execute(
            f"""
            SELECT d.reference AS demande_reference,
                   a.reference AS affaire_reference,
                   a.affaire_nge AS affaire_nge,
                   a.client AS affaire_client,
                   a.chantier AS chantier,
                   COALESCE(i.technicien, i.geotechnicien, '') AS technicien,
                   COALESCE(i.labo_code, d.labo_code) AS labo_code,
                   i.reference AS intervention_reference,
                   {id_col}.demande_id AS demande_id,
                   {id_col}.intervention_id AS intervention_id
            FROM {table} {id_col}
            LEFT JOIN demandes d ON d.id = {id_col}.demande_id
            LEFT JOIN affaires_rst a ON a.id = d.affaire_rst_id
            LEFT JOIN interventions i ON i.id = {id_col}.intervention_id
            WHERE {id_col}.id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        data = _as_dict(linked)
        if campagne_id:
            data["campagne_id"] = campagne_id
        if demande_id:
            data["demande_id"] = demande_id
        if intervention_id:
            data["intervention_id"] = intervention_id
        if echantillon_id:
            data["echantillon_id"] = echantillon_id
        return data
    return {
        "demande_id": demande_id,
        "intervention_id": intervention_id,
        "echantillon_id": echantillon_id,
        "campagne_id": campagne_id,
    }


def _frozen_implantation(feuille_id: int) -> dict | None:
    try:
        from app.services.implantation_points import read_restitution_if_ready
    except ImportError:
        return None
    return read_restitution_if_ready(feuille_id)


_FABRICATION_DESIGNATIONS = {
    "CENTRALE_SP": "Centrale Saint-Priest",
    "CENTRALE_PTC": "Centrale Pont-du-Château",
}


def _snapshot_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Fige la désignation au moment de la révision, sans relire le référentiel plus tard.

    Une révision qui ne contient que le code conserve ce code. La désignation
    n'est ajoutée que dans la copie du snapshot, jamais sur la ligne vivante.
    """
    if not isinstance(payload, dict):
        return payload
    meta = payload.get("meta")
    if not isinstance(meta, dict):
        return payload
    frozen = _clean(meta.get("lieu_fabrication_designation"))
    label = frozen or _FABRICATION_DESIGNATIONS.get(_clean(meta.get("lieu_fabrication")), "")
    if not label or frozen:
        return payload
    cloned = dict(payload)
    cloned_meta = dict(meta)
    cloned_meta["lieu_fabrication_designation"] = label
    cloned["meta"] = cloned_meta
    return cloned


def build_snapshot(conn: Any, kind: str, row: dict[str, Any]) -> dict[str, Any]:
    payload = _payload_from_row(kind, row)
    context = _load_context(conn, kind, row)
    equipment = _extract_equipment_snapshots(payload)
    norme = _extract_norme(row, payload)
    related: dict[str, Any] = {}
    if kind == KIND_FEUILLE:
        related["points"] = _load_related_points(conn, row)
        related["implantation"] = _frozen_implantation(int(row["id"]))
    elif kind == KIND_TV:
        related["essais"] = _load_tv_essais(conn, int(row["id"]))
    live = {key: value for key, value in row.items() if key not in {"content"}}
    return {
        "subject_kind": kind,
        "subject_row": live,
        "payload": _snapshot_payload(payload),
        "related": related,
        "photos": _photo_references(kind, int(row["id"])),
        "captured_at": _now(),
        "context": context,
        "equipment_snapshots": equipment,
        "norme_snapshot": norme,
        "normative_references": _normative_references(conn, kind, int(row["id"])),
    }


def _normative_references(conn: Any, kind: str, subject_id: int) -> dict[str, Any] | None:
    if kind not in {KIND_FEUILLE, KIND_ESSAI}:
        return None
    from app.services.norme_associations import read_subject_references

    return read_subject_references(conn, kind, subject_id)


def _sync_payload_status(payload: dict[str, Any], status: str, *, comment: str = "", reasons: list[str] | None = None) -> dict[str, Any]:
    next_payload = dict(payload)
    next_payload["rapport_status"] = status
    next_payload["validation_status"] = status
    next_payload["report_status"] = status
    if comment:
        next_payload["validation_comment"] = comment
    if reasons:
        next_payload["correction_reasons"] = list(reasons)
        next_payload["last_correction_at"] = datetime.now(timezone.utc).isoformat()
    history = next_payload.get("validation_history")
    if not isinstance(history, list):
        history = []
    next_payload["validation_history"] = history[:30]
    return next_payload


def _append_json_history(payload: dict[str, Any], *, actor: str, action: str, status: str, comment: str, reasons: list[str] | None) -> None:
    history = payload.get("validation_history")
    if not isinstance(history, list):
        history = []
    entry = {
        "id": f"hist-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
        "user": actor,
        "action": action,
        "status": status,
        "comment": comment,
        "time": _now_display(),
    }
    if reasons:
        entry["correction_reasons"] = list(reasons)
    history.insert(0, entry)
    payload["validation_history"] = history[:30]


def _write_live_status(
    conn: Any,
    kind: str,
    row: dict[str, Any],
    status: str,
    payload: dict[str, Any],
    *,
    validated_at: str | None = None,
    validated_by: str = "",
    working_revision: int | None = None,
    current_revision_id: int | None = None,
    bump_generation: bool = True,
) -> None:
    table = SUBJECT_TABLE[kind]
    column = SUBJECT_PAYLOAD_COLUMN[kind]
    columns = _table_columns(conn, table)
    values: dict[str, Any] = {}
    if column in columns:
        stored = payload
        if kind == KIND_FEUILLE and str(row.get("code_feuille") or "").strip().upper() == "PMT":
            from app.services.pmt_relational import store_pmt_operational_payload

            store_pmt_operational_payload(conn, int(row["id"]), payload, "PMT")
            from app.services.pmt_relational import strip_pmt_operational_json

            stored = strip_pmt_operational_json(payload)
        values[column] = _json_dump(stored)
    if "updated_at" in columns:
        values["updated_at"] = _now()
    if "lifecycle_status" in columns:
        values["lifecycle_status"] = status
    if working_revision is not None and "working_revision" in columns:
        values["working_revision"] = int(working_revision)
    if current_revision_id is not None and "current_immutable_revision_id" in columns:
        values["current_immutable_revision_id"] = int(current_revision_id)
    if validated_at is not None and "validated_at" in columns:
        values["validated_at"] = validated_at
    if validated_by and "validated_by" in columns:
        values["validated_by"] = validated_by
    if bump_generation and "write_generation" in columns:
        values["write_generation"] = int(row.get("write_generation") or 1) + 1
    if not values:
        return
    clause = ", ".join(f"{key} = ?" for key in values)
    conn.execute(f"UPDATE {table} SET {clause} WHERE id = ?", list(values.values()) + [int(row["id"])])


def _insert_event(
    conn: Any,
    *,
    kind: str,
    subject_id: int,
    event_type: str,
    from_status: str,
    to_status: str,
    reason: str,
    reason_codes: list[str],
    actor_email: str,
    actor_label: str,
    previous_revision_id: int | None,
    new_revision_id: int | None,
    working_revision: int | None,
    details: dict[str, Any] | None = None,
) -> int:
    inserted = conn.execute(
        """
        INSERT INTO essai_events (
            subject_kind, subject_id, event_type, from_status, to_status, reason, reason_codes_json,
            actor_email, actor_label, previous_revision_id, new_revision_id, working_revision, details, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS jsonb), ?)
        RETURNING id
        """,
        (
            kind,
            int(subject_id),
            event_type,
            from_status,
            to_status,
            reason,
            _json_dump(reason_codes),
            actor_email,
            actor_label,
            previous_revision_id,
            new_revision_id,
            working_revision,
            _json_dump(details or {}),
            _now(),
        ),
    ).fetchone()
    created = _as_dict(inserted)
    return int(created.get("id") or 0)


def record_preparation_change(
    conn: Any,
    *,
    kind: str,
    subject_id: int,
    status: str,
    actor_email: str,
    actor_label: str,
    changes: list[dict[str, Any]],
    motif: str = "",
    event_type: str = "preparation_modifiee",
    ecarts: list[dict[str, Any]] | None = None,
) -> None:
    details: dict[str, Any] = {"changes": changes}
    if motif:
        details["motif"] = motif
    if ecarts:
        details["ecarts"] = ecarts
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type=event_type,
        from_status=status,
        to_status=status,
        reason=motif or "Modification de la préparation",
        reason_codes=["preparation", "coherence"] if motif else ["preparation"],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=None,
        new_revision_id=None,
        working_revision=None,
        details=details,
    )


def _next_revision_no(conn: Any, kind: str, subject_id: int) -> int:
    row = conn.execute(
        "SELECT MAX(revision_no) AS max_rev FROM essai_revisions WHERE subject_kind = ? AND subject_id = ?",
        (kind, int(subject_id)),
    ).fetchone()
    mapped = _as_dict(row)
    current = mapped.get("max_rev")
    return int(current or 0) + 1


def _insert_revision(
    conn: Any,
    *,
    kind: str,
    row: dict[str, Any],
    snapshot: dict[str, Any],
    status: str,
    actor_email: str,
    actor_label: str,
    parent_revision_id: int | None,
) -> dict[str, Any]:
    revision_no = _next_revision_no(conn, kind, int(row["id"]))
    context = snapshot.get("context") if isinstance(snapshot.get("context"), dict) else {}
    norme = snapshot.get("norme_snapshot") if isinstance(snapshot.get("norme_snapshot"), dict) else {}
    validated_at = _now()
    report_meta = {
        "status": status,
        "template": _clean(snapshot.get("presentation_model")) or _clean((snapshot.get("payload") or {}).get("presentation_model") if isinstance(snapshot.get("payload"), dict) else "") or _clean((snapshot.get("payload") or {}).get("model_version") if isinstance(snapshot.get("payload"), dict) else ""),
        "archived_pdf": False,
        "document_id": None,
    }
    inserted = conn.execute(
        """
        INSERT INTO essai_revisions (
            subject_kind, subject_id, revision_no, lifecycle_status, working_revision,
            essai_code, type_essai, reference, affaire_reference, demande_reference,
            campagne_id, intervention_id, echantillon_id, labo_code, technicien, operateur,
            date_realisation, norme_code, norme_edition, validated_by_email, validated_by_label,
            validated_at, parent_revision_id, payload, context, equipment_snapshots,
            norme_snapshot, report, created_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            CAST(? AS jsonb), CAST(? AS jsonb), CAST(? AS jsonb), CAST(? AS jsonb), CAST(? AS jsonb), ?
        )
        RETURNING id, revision_no, validated_at
        """,
        (
            kind,
            int(row["id"]),
            revision_no,
            status,
            int(row.get("working_revision") or 1),
            _clean(row.get("essai_code") or row.get("code_feuille") or row.get("code_essai")),
            _clean(row.get("type_essai") or row.get("label") or row.get("code_feuille")),
            _clean(row.get("reference") or row.get("essai_code")),
            _clean(context.get("affaire_reference")),
            _clean(context.get("demande_reference")),
            row.get("campagne_id") or row.get("campaign_id") or context.get("campagne_id"),
            row.get("intervention_id") or context.get("intervention_id"),
            row.get("echantillon_id") or context.get("echantillon_id"),
            _clean(row.get("labo_code") or context.get("labo_code")),
            _clean(context.get("technicien")),
            _clean(row.get("operateur")),
            _clean(realisation_date(kind, row)),
            _clean(norme.get("code")),
            _clean(norme.get("edition")),
            actor_email,
            actor_label,
            validated_at,
            parent_revision_id,
            _json_dump(snapshot),
            _json_dump(context),
            _json_dump(snapshot.get("equipment_snapshots") or []),
            _json_dump(norme),
            _json_dump(report_meta),
            validated_at,
        ),
    ).fetchone()
    created = _as_dict(inserted)
    created["revision_no"] = revision_no
    created["validated_at"] = validated_at
    created["report"] = report_meta
    return created


def normalize_presentation_model(value: object) -> str:
    token = _clean(value).lower().replace(" ", "").replace("-", "").replace("_", "")
    if token == "concept04":
        return "concept04"
    if token == "concept03":
        return "concept03"
    if token in {"actuel", "current"}:
        return "actuel"
    return ""


def resolved_presentation_model(requested: object, payload: dict | None) -> str:
    source = payload if isinstance(payload, dict) else {}
    return normalize_presentation_model(requested) or normalize_presentation_model(source.get("presentation_model"))


def validate_subject(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    actor_email: str,
    actor_label: str,
    comment: str = "",
    to_status: str = STATUS_VALIDE,
    presentation_model: str = "",
) -> dict[str, Any]:
    if to_status not in {STATUS_VALIDE, STATUS_EMIS}:
        to_status = STATUS_VALIDE
    row = load_subject(conn, kind, subject_id, for_update=True)
    assert_realisation_date(kind, row)
    from_status = lifecycle_status_from_row(kind, row)
    if is_locked_status(from_status) and from_status == to_status:
        raise HTTPException(status_code=409, detail=ALREADY_VALIDATED)
    if kind == KIND_FEUILLE:
        from app.services.implantation_points import restitution_obsolete_message

        issue = restitution_obsolete_message(int(subject_id))
        if issue:
            raise HTTPException(status_code=409, detail=issue)
    if kind in {KIND_FEUILLE, KIND_ESSAI}:
        from app.services.norme_associations import assert_validation_allowed

        assert_validation_allowed(conn, kind, int(subject_id))
    snapshot = build_snapshot(conn, kind, row)
    from app.services.report_filename import build_report_filename, naming_context_from_mapping

    naming = naming_context_from_mapping({
        **(snapshot.get("context") if isinstance(snapshot.get("context"), dict) else {}),
        "reference": row.get("reference") or row.get("essai_code"),
    })
    context = dict(snapshot.get("context") or {})
    context.update(naming)
    context["report_filename"] = build_report_filename(
        report_date=_now(),
        affaire_ralab=naming["affaire_ralab"],
        affaire_nge=naming["affaire_nge"],
        chrono=naming["chrono"] or row.get("reference"),
        chantier=naming["chantier"],
        indice=int(row.get("working_revision") or 1),
        draft=False,
    )
    snapshot["context"] = context
    row_payload = _payload_from_row(kind, row)
    model = resolved_presentation_model(presentation_model, row_payload)
    if model:
        context = dict(snapshot.get("context") or {})
        context["presentation_model"] = model
        snapshot["context"] = context
        snapshot["presentation_model"] = model
        inner = snapshot.get("payload")
        if isinstance(inner, dict):
            snapshot["payload"] = {**inner, "presentation_model": model}
    payload = _sync_payload_status(row_payload, to_status, comment=comment)
    if model:
        payload["presentation_model"] = model
    _append_json_history(payload, actor=actor_label, action="technical_validation", status=to_status, comment=comment, reasons=None)
    parent_id = row.get("current_immutable_revision_id")
    revision = _insert_revision(
        conn,
        kind=kind,
        row=row,
        snapshot=snapshot,
        status=to_status,
        actor_email=actor_email,
        actor_label=actor_label,
        parent_revision_id=int(parent_id) if parent_id else None,
    )
    from app.services.photo_archive import attach_revision_photos

    photos = snapshot.get("photos") if isinstance(snapshot.get("photos"), list) else []
    attach_revision_photos(
        conn,
        int(revision["id"]),
        [item for item in photos if isinstance(item, dict) and str(item.get("sha256") or "").strip()],
    )
    _write_live_status(
        conn,
        kind,
        row,
        to_status,
        payload,
        validated_at=revision["validated_at"],
        validated_by=actor_label or actor_email,
        current_revision_id=int(revision["id"]),
    )
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="validate",
        from_status=from_status,
        to_status=to_status,
        reason=comment,
        reason_codes=[],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(parent_id) if parent_id else None,
        new_revision_id=int(revision["id"]),
        working_revision=int(row.get("working_revision") or 1),
        details={"revision_no": revision["revision_no"]},
    )
    return {
        "ok": True,
        "status": to_status,
        "revision_id": int(revision["id"]),
        "revision_no": int(revision["revision_no"]),
        "working_revision": int(row.get("working_revision") or 1),
        "validated_at": revision["validated_at"],
        "validated_by": actor_label or actor_email,
        "report_archived": False,
    }


def unlock_subject(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    actor_email: str,
    actor_label: str,
    reason: str,
    reason_codes: list[str] | None = None,
    reviser_email: str = "",
    reviser_name: str = "",
) -> dict[str, Any]:
    reason_text = _clean(reason)
    codes = [str(item).strip() for item in (reason_codes or []) if str(item).strip()]
    if not reason_text and not codes:
        raise HTTPException(
            status_code=400,
            detail="Le motif de déverrouillage est obligatoire.",
        )
    row = load_subject(conn, kind, subject_id, for_update=True)
    from_status = lifecycle_status_from_row(kind, row)
    if not is_validated_status(from_status):
        raise HTTPException(status_code=409, detail="Une révision ne peut être créée que depuis une version validée ou émise.")
    if from_status == STATUS_REFUSE:
        raise HTTPException(status_code=409, detail="Un rapport refusé ne peut pas ouvrir une nouvelle révision.")
    current_working = int(row.get("working_revision") or 1)
    if lifecycle_status_from_row(kind, row) == STATUS_BROUILLON:
        raise HTTPException(status_code=409, detail="Une révision de travail est déjà ouverte.")
    next_working = current_working + 1
    payload = _sync_payload_status(
        _payload_from_row(kind, row),
        STATUS_BROUILLON,
        comment=reason_text,
        reasons=codes,
    )
    previous_redacteur = payload.get("redacteur") if isinstance(payload.get("redacteur"), dict) else {}
    if previous_redacteur:
        history = payload.get("redacteur_history") if isinstance(payload.get("redacteur_history"), list) else []
        history.append({
            **previous_redacteur,
            "working_revision": current_working,
            "kept_at": _now(),
        })
        payload["redacteur_history"] = history
        payload["redacteur_precedent"] = previous_redacteur
    reviser = _clean(reviser_email).lower() or _clean(actor_email).lower()
    reviser_label = _clean(reviser_name) or (_clean(actor_label) if reviser == _clean(actor_email).lower() else reviser)
    payload["revision_responsible"] = {
        "email": reviser,
        "display_name": reviser_label,
        "designated_by": _clean(actor_email).lower(),
        "designated_at": _now(),
        "role": "reviseur",
    }
    payload["redacteur"] = {
        "email": reviser,
        "display_name": reviser_label,
        "designated_by": _clean(actor_email).lower(),
        "designated_at": _now(),
        "role": "reviseur",
    }
    payload["redaction_invalid_before"] = _now_precise()
    _append_json_history(
        payload,
        actor=actor_label,
        action="revision_created",
        status=STATUS_BROUILLON,
        comment=reason_text,
        reasons=codes,
    )
    previous_revision_id = row.get("current_immutable_revision_id")
    _write_live_status(
        conn,
        kind,
        row,
        STATUS_BROUILLON,
        payload,
        working_revision=next_working,
        current_revision_id=int(previous_revision_id) if previous_revision_id else None,
    )
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="revision_created",
        from_status=from_status,
        to_status=STATUS_BROUILLON,
        reason=reason_text,
        reason_codes=codes,
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(previous_revision_id) if previous_revision_id else None,
        new_revision_id=None,
        working_revision=next_working,
        details={
            "preserved_revision_id": previous_revision_id,
            "reviser": reviser,
            "previous_redacteur": _clean(previous_redacteur.get("email")).lower(),
        },
    )
    return {
        "ok": True,
        "status": STATUS_BROUILLON,
        "working_revision": next_working,
        "preserved_revision_id": previous_revision_id,
        "reason": reason_text,
        "unlocked": True,
        "reviser": reviser,
    }


def request_correction_subject(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    actor_email: str,
    actor_label: str,
    reason: str,
    reason_codes: list[str] | None = None,
) -> dict[str, Any]:
    reason_text = _clean(reason)
    codes = [str(item).strip() for item in (reason_codes or []) if str(item).strip()]
    if not reason_text and not codes:
        raise HTTPException(
            status_code=400,
            detail="Le motif de correction est obligatoire.",
        )
    if "other" in codes and not reason_text:
        raise HTTPException(
            status_code=400,
            detail="« Autre motif » exige une précision écrite.",
        )
    row = load_subject(conn, kind, subject_id, for_update=True)
    from_status = lifecycle_status_from_row(kind, row)
    if from_status != STATUS_A_VALIDER:
        raise HTTPException(
            status_code=409,
            detail="Une demande de correction n'est possible que depuis un rapport à valider.",
        )
    payload = _sync_payload_status(
        _payload_from_row(kind, row),
        CORRECTION_REQUESTED_STATUS,
        comment=reason_text,
        reasons=codes,
    )
    payload["correction_requested_by"] = actor_label or actor_email
    payload["correction_requested_at"] = _now()
    payload["redaction_invalid_before"] = _now_precise()
    payload["technician_reply"] = ""
    payload["technician_replied_at"] = ""
    payload["technician_replied_by"] = ""
    _append_json_history(
        payload,
        actor=actor_label,
        action="correction_requested",
        status=CORRECTION_REQUESTED_STATUS,
        comment=reason_text,
        reasons=codes,
    )
    _write_live_status(conn, kind, row, CORRECTION_REQUESTED_STATUS, payload)
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="correction_requested",
        from_status=from_status,
        to_status=CORRECTION_REQUESTED_STATUS,
        reason=reason_text,
        reason_codes=codes,
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(row["current_immutable_revision_id"]) if row.get("current_immutable_revision_id") else None,
        new_revision_id=None,
        working_revision=int(row.get("working_revision") or 1),
        details={"unlocked": False},
    )
    return {
        "ok": True,
        "status": CORRECTION_REQUESTED_STATUS,
        "working_revision": int(row.get("working_revision") or 1),
        "reason": reason_text,
        "unlocked": False,
    }


def complete_corrections_subject(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    actor_email: str,
    actor_label: str,
    comment: str = "",
) -> dict[str, Any]:
    row = load_subject(conn, kind, subject_id, for_update=True)
    from_status = lifecycle_status_from_row(kind, row)
    if is_locked_status(from_status):
        raise HTTPException(
            status_code=409,
            detail="Enregistrement verrouillé. Utilisez le déverrouillage justifié.",
        )
    if from_status != CORRECTION_REQUESTED_STATUS:
        raise HTTPException(
            status_code=400,
            detail="Aucune correction demandée sur cet essai.",
        )
    assert_realisation_date(kind, row)
    from app.services.document_signature_flow import assert_redaction_signature_for_submit

    assert_redaction_signature_for_submit(conn, kind, subject_id)
    row = load_subject(conn, kind, subject_id, for_update=True)
    current_payload = _payload_from_row(kind, row)
    reply = _clean(comment) or _clean(current_payload.get("technician_reply"))
    payload = _sync_payload_status(current_payload, STATUS_A_VALIDER)
    payload["technician_reply"] = reply
    payload["technician_replied_at"] = _now()
    payload["technician_replied_by"] = actor_label or actor_email
    _append_json_history(
        payload,
        actor=actor_label,
        action="corrections_done",
        status=STATUS_A_VALIDER,
        comment=reply,
        reasons=None,
    )
    _write_live_status(conn, kind, row, STATUS_A_VALIDER, payload)
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="corrections_done",
        from_status=from_status,
        to_status=STATUS_A_VALIDER,
        reason=reply,
        reason_codes=[],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(row["current_immutable_revision_id"]) if row.get("current_immutable_revision_id") else None,
        new_revision_id=None,
        working_revision=int(row.get("working_revision") or 1),
        details={"returned_to_validation": True},
    )
    return {
        "ok": True,
        "status": STATUS_A_VALIDER,
        "working_revision": int(row.get("working_revision") or 1),
        "technician_reply": reply,
    }


def issue_subject(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    actor_email: str,
    actor_label: str,
    comment: str = "",
) -> dict[str, Any]:
    row = load_subject(conn, kind, subject_id, for_update=True)
    assert_realisation_date(kind, row)
    from_status = lifecycle_status_from_row(kind, row)
    if from_status != STATUS_EMIS and not is_locked_status(from_status):
        raise HTTPException(
            status_code=409,
            detail="Validez d'abord techniquement l'essai avant l'émission. L'impression n'émet pas le rapport.",
        )
    validated = {
        "revision_id": row.get("current_immutable_revision_id"),
        "revision_no": None,
    }
    payload = _sync_payload_status(_payload_from_row(kind, row), STATUS_EMIS, comment=comment)
    _append_json_history(payload, actor=actor_label, action="issue", status=STATUS_EMIS, comment=comment, reasons=None)
    _write_live_status(
        conn,
        kind,
        row,
        STATUS_EMIS,
        payload,
        validated_at=_clean(row.get("validated_at")) or _now(),
        validated_by=_clean(row.get("validated_by")) or actor_label,
        current_revision_id=int(row["current_immutable_revision_id"]) if row.get("current_immutable_revision_id") else None,
        bump_generation=True,
    )
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="issue",
        from_status=from_status,
        to_status=STATUS_EMIS,
        reason=comment,
        reason_codes=[],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(row["current_immutable_revision_id"]) if row.get("current_immutable_revision_id") else None,
        new_revision_id=int(row["current_immutable_revision_id"]) if row.get("current_immutable_revision_id") else None,
        working_revision=int(row.get("working_revision") or 1),
        details={"pdf_archived": False, "print_only": True},
    )
    return {
        "ok": True,
        "status": STATUS_EMIS,
        "revision_id": validated.get("revision_id") or row.get("current_immutable_revision_id"),
        "report_archived": False,
        "pdf_archived": False,
        "message": (
            "Émission enregistrée. Le rapport peut être imprimé ou enregistré en PDF depuis le navigateur. "
            "Aucun PDF n'est archivé dans RaLab5."
        ),
    }


def set_preparing_status(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    status: str,
    actor_email: str,
    actor_label: str,
    comment: str = "",
    action: str = "submit",
) -> dict[str, Any]:
    if status not in {STATUS_BROUILLON, STATUS_A_VALIDER, STATUS_REFUSE}:
        raise HTTPException(status_code=400, detail=f"Transition vers « {status} » refusée.")
    row = load_subject(conn, kind, subject_id, for_update=True)
    if status == STATUS_A_VALIDER:
        assert_realisation_date(kind, row)
        from app.services.document_signature_flow import assert_redaction_signature_for_submit

        assert_redaction_signature_for_submit(conn, kind, subject_id)
        row = load_subject(conn, kind, subject_id, for_update=True)
    from_status = lifecycle_status_from_row(kind, row)
    if is_locked_status(from_status):
        raise HTTPException(
            status_code=409,
            detail="Enregistrement verrouillé. Utilisez le déverrouillage justifié.",
        )
    payload = _sync_payload_status(_payload_from_row(kind, row), status, comment=comment)
    _append_json_history(payload, actor=actor_label, action=action, status=status, comment=comment, reasons=None)
    _write_live_status(conn, kind, row, status, payload)
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type=action,
        from_status=from_status,
        to_status=status,
        reason=comment,
        reason_codes=[],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(row["current_immutable_revision_id"]) if row.get("current_immutable_revision_id") else None,
        new_revision_id=None,
        working_revision=int(row.get("working_revision") or 1),
    )
    return {"ok": True, "status": status}


def refuse_subject(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    actor_email: str,
    actor_label: str,
    reason: str,
) -> dict[str, Any]:
    reason_text = _clean(reason)
    if not reason_text:
        raise HTTPException(status_code=400, detail="Le motif de refus est obligatoire.")
    row = load_subject(conn, kind, subject_id, for_update=True)
    from_status = lifecycle_status_from_row(kind, row)
    payload = _sync_payload_status(_payload_from_row(kind, row), STATUS_REFUSE, comment=reason_text)
    _append_json_history(payload, actor=actor_label, action="refuse", status=STATUS_REFUSE, comment=reason_text, reasons=None)
    snapshot = build_snapshot(conn, kind, row)
    parent_id = row.get("current_immutable_revision_id")
    revision = _insert_revision(
        conn,
        kind=kind,
        row=row,
        snapshot=snapshot,
        status=STATUS_REFUSE,
        actor_email=actor_email,
        actor_label=actor_label,
        parent_revision_id=int(parent_id) if parent_id else None,
    )
    _write_live_status(
        conn,
        kind,
        row,
        STATUS_REFUSE,
        payload,
        validated_at=revision["validated_at"],
        validated_by=actor_label or actor_email,
        current_revision_id=int(revision["id"]),
    )
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="refuse",
        from_status=from_status,
        to_status=STATUS_REFUSE,
        reason=reason_text,
        reason_codes=[],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=int(parent_id) if parent_id else None,
        new_revision_id=int(revision["id"]),
        working_revision=int(row.get("working_revision") or 1),
    )
    return {"ok": True, "status": STATUS_REFUSE, "revision_id": int(revision["id"])}


def serialize_revision_row(row: dict[str, Any], *, include_payload: bool = False) -> dict[str, Any]:
    payload = _json_load(row.get("payload"))
    context = _json_load(row.get("context"))
    equipment = _json_load(row.get("equipment_snapshots"))
    norme = _json_load(row.get("norme_snapshot"))
    report = _json_load(row.get("report"))
    data = {
        "id": int(row["id"]),
        "subject_kind": row.get("subject_kind"),
        "subject_id": int(row["subject_id"]),
        "revision_no": int(row["revision_no"]),
        "lifecycle_status": row.get("lifecycle_status"),
        "working_revision": int(row.get("working_revision") or 1),
        "essai_code": _clean(row.get("essai_code")),
        "type_essai": _clean(row.get("type_essai")),
        "reference": _clean(row.get("reference")),
        "affaire_reference": _clean(row.get("affaire_reference")),
        "demande_reference": _clean(row.get("demande_reference")),
        "labo_code": _clean(row.get("labo_code")),
        "technicien": _clean(row.get("technicien")),
        "operateur": _clean(row.get("operateur")),
        "date_realisation": _clean(row.get("date_realisation")),
        "norme_code": _clean(row.get("norme_code")),
        "norme_edition": _clean(row.get("norme_edition")),
        "validated_by_email": _clean(row.get("validated_by_email")),
        "validated_by_label": _clean(row.get("validated_by_label")),
        "validated_at": _clean(row.get("validated_at")),
        "parent_revision_id": row.get("parent_revision_id"),
        "report": report if isinstance(report, dict) else {},
        "report_archived": bool(isinstance(report, dict) and report.get("archived_pdf")),
        "context": context if isinstance(context, dict) else {},
        "equipment_snapshots": equipment if isinstance(equipment, list) else [],
        "norme_snapshot": norme if isinstance(norme, dict) else {},
    }
    if include_payload:
        data["payload"] = payload
        data.update(attach_report_view(data))
    return data


def attach_report_view(revision: dict[str, Any]) -> dict[str, Any]:
    snapshot = revision.get("payload") if isinstance(revision.get("payload"), dict) else {}
    inner = snapshot.get("payload") if isinstance(snapshot.get("payload"), dict) else snapshot
    related = snapshot.get("related") if isinstance(snapshot.get("related"), dict) else {}
    photos = snapshot.get("photos") if isinstance(snapshot.get("photos"), list) else []
    limitations: list[str] = []
    missing_photos = [
        item for item in photos
        if isinstance(item, dict) and (item.get("missing") or not str(item.get("sha256") or "").strip())
    ]
    hashed_photos = [
        item for item in photos
        if isinstance(item, dict) and str(item.get("sha256") or "").strip() and item.get("kind") == "photo"
    ]
    metadata_only = [
        item for item in photos
        if isinstance(item, dict) and item.get("kind") == "metadata"
    ]
    if missing_photos:
        limitations.append(
            "Une ou plusieurs photographies de cette version sont introuvables sur le serveur. "
            "Aucun fichier de remplacement n'a été inventé."
        )
    elif metadata_only and not hashed_photos:
        limitations.append(
            "Les photographies de cette version n'ont pas de référence immuable (SHA-256). "
            "La galerie vivante n'est pas utilisée pour les remplacer."
        )
    equipment = revision.get("equipment_snapshots")
    if not isinstance(equipment, list) or not equipment:
        limitations.append("Aucun snapshot d'équipement n'était enregistré dans cette version.")
    norme = revision.get("norme_snapshot") if isinstance(revision.get("norme_snapshot"), dict) else {}
    if not (_clean(revision.get("norme_code")) or _clean(norme.get("code"))):
        limitations.append("La norme n'était pas renseignée dans le snapshot de cette version.")
    return {
        "pdf_archived": False,
        "historical_data": True,
        "report_view": {
            "historical": True,
            "pdf_archived": False,
            "subject_row": snapshot.get("subject_row") if isinstance(snapshot.get("subject_row"), dict) else {},
            "resultats": inner if isinstance(inner, dict) else {},
            "related": related,
            "photos": photos,
            "context": revision.get("context") if isinstance(revision.get("context"), dict) else {},
            "limitations": limitations,
        },
    }


def list_revisions(conn: Any, kind: str, subject_id: int) -> list[dict[str, Any]]:
    ensure_essai_lifecycle_schema(conn)
    rows = conn.execute(
        """
        SELECT id, subject_kind, subject_id, revision_no, lifecycle_status, working_revision,
               essai_code, type_essai, reference, affaire_reference, demande_reference,
               labo_code, technicien, operateur, date_realisation, norme_code, norme_edition,
               validated_by_email, validated_by_label, validated_at, parent_revision_id,
               context, equipment_snapshots, norme_snapshot, report
        FROM essai_revisions
        WHERE subject_kind = ? AND subject_id = ?
        ORDER BY revision_no ASC
        """,
        (kind, int(subject_id)),
    ).fetchall()
    return [serialize_revision_row(_as_dict(row)) for row in rows]


def get_revision(conn: Any, kind: str, subject_id: int, revision_no: int) -> dict[str, Any]:
    ensure_essai_lifecycle_schema(conn)
    row = conn.execute(
        """
        SELECT * FROM essai_revisions
        WHERE subject_kind = ? AND subject_id = ? AND revision_no = ?
        """,
        (kind, int(subject_id), int(revision_no)),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Révision introuvable.")
    return serialize_revision_row(_as_dict(row), include_payload=True)


def list_events(conn: Any, kind: str, subject_id: int) -> list[dict[str, Any]]:
    ensure_essai_lifecycle_schema(conn)
    rows = conn.execute(
        """
        SELECT id, event_type, from_status, to_status, reason, reason_codes_json,
               actor_email, actor_label, previous_revision_id, new_revision_id,
               working_revision, details, created_at
        FROM essai_events
        WHERE subject_kind = ? AND subject_id = ?
        ORDER BY id ASC
        """,
        (kind, int(subject_id)),
    ).fetchall()
    items = []
    for row in rows:
        mapped = _as_dict(row)
        items.append(
            {
                "id": int(mapped["id"]),
                "event_type": mapped.get("event_type"),
                "from_status": mapped.get("from_status"),
                "to_status": mapped.get("to_status"),
                "reason": _clean(mapped.get("reason")),
                "reason_codes": _json_load(mapped.get("reason_codes_json")) or [],
                "actor_email": _clean(mapped.get("actor_email")),
                "actor_label": _clean(mapped.get("actor_label")),
                "previous_revision_id": mapped.get("previous_revision_id"),
                "new_revision_id": mapped.get("new_revision_id"),
                "working_revision": mapped.get("working_revision"),
                "details": _json_load(mapped.get("details")) or {},
                "created_at": mapped.get("created_at"),
            }
        )
    return items


def diff_revisions(conn: Any, kind: str, subject_id: int, left_no: int, right_no: int) -> dict[str, Any]:
    left = get_revision(conn, kind, subject_id, left_no)
    right = get_revision(conn, kind, subject_id, right_no)
    left_payload = left.get("payload") if isinstance(left.get("payload"), dict) else {}
    right_payload = right.get("payload") if isinstance(right.get("payload"), dict) else {}
    left_live = (left_payload.get("payload") if isinstance(left_payload.get("payload"), dict) else left_payload) or {}
    right_live = (right_payload.get("payload") if isinstance(right_payload.get("payload"), dict) else right_payload) or {}
    keys = sorted(set(left_live) | set(right_live))
    changes = []
    for key in keys:
        if key in {"validation_history"}:
            continue
        if left_live.get(key) != right_live.get(key):
            changes.append({"path": key, "from": left_live.get(key), "to": right_live.get(key)})
    return {
        "left_no": int(left_no),
        "right_no": int(right_no),
        "left": {k: left[k] for k in ("revision_no", "validated_at", "validated_by_label", "lifecycle_status") if k in left},
        "right": {k: right[k] for k in ("revision_no", "validated_at", "validated_by_label", "lifecycle_status") if k in right},
        "changes": changes[:200],
        "change_count": len(changes),
    }


def apply_transition(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    action: str,
    status: str,
    actor_email: str,
    actor_label: str,
    comment: str,
    reason_codes: list[str] | None,
    presentation_model: str = "",
    resolved: dict[str, Any] | None,
    reviser_email: str = "",
    reviser_name: str = "",
) -> dict[str, Any]:
    wanted_action = _clean(action).lower()
    next_status = _clean(status)
    codes = [str(item).strip() for item in (reason_codes or []) if str(item).strip()]

    if wanted_action in {"technical_validation", "validate"} or next_status == STATUS_VALIDE:
        assert_lifecycle_permission(resolved, kind, "validate")
        result = validate_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, comment=comment, to_status=STATUS_VALIDE,
            presentation_model=presentation_model,
        )
        result["action"] = "validate"
        return result
    if wanted_action in {"issue", "sign"} or next_status == STATUS_EMIS:
        assert_lifecycle_permission(resolved, kind, "issue")
        result = issue_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, comment=comment
        )
        result["action"] = "issue"
        return result
    if wanted_action in {"unlock"}:
        assert_lifecycle_permission(resolved, kind, "unlock")
        result = unlock_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, reason=comment, reason_codes=codes,
            reviser_email=reviser_email, reviser_name=reviser_name,
        )
        result["action"] = "unlock"
        return result
    if wanted_action in {"correction_requested", "request_correction"} or next_status == CORRECTION_REQUESTED_STATUS:
        assert_lifecycle_permission(resolved, kind, "validate")
        result = request_correction_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, reason=comment, reason_codes=codes
        )
        result["action"] = "unlock" if result.get("unlocked") else "correction_requested"
        return result
    if wanted_action == "correction_reply":
        assert_lifecycle_permission(resolved, kind, "submit")
        row = load_subject(conn, kind, subject_id, for_update=True)
        if lifecycle_status_from_row(kind, row) != CORRECTION_REQUESTED_STATUS:
            raise HTTPException(status_code=409, detail="Aucune correction demandée sur cet essai.")
        payload = _payload_from_row(kind, row)
        payload["technician_reply"] = _clean(comment)
        payload["technician_replied_at"] = _now()
        payload["technician_replied_by"] = actor_label or actor_email
        _write_live_status(conn, kind, row, CORRECTION_REQUESTED_STATUS, payload)
        _insert_event(
            conn,
            kind=kind,
            subject_id=int(subject_id),
            event_type="correction_reply",
            from_status=CORRECTION_REQUESTED_STATUS,
            to_status=CORRECTION_REQUESTED_STATUS,
            reason=_clean(comment),
            reason_codes=[],
            actor_email=actor_email,
            actor_label=actor_label,
            previous_revision_id=row.get("current_immutable_revision_id"),
            new_revision_id=None,
            working_revision=int(row.get("working_revision") or 1),
            details={"reply": _clean(comment)},
        )
        return {"ok": True, "status": CORRECTION_REQUESTED_STATUS, "action": "correction_reply"}
    if wanted_action in {"corrections_done", "corrections_effectuees", "complete_corrections"}:
        assert_lifecycle_permission(resolved, kind, "submit")
        result = complete_corrections_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, comment=comment
        )
        result["action"] = "corrections_done"
        return result
    if wanted_action == "revision_requested":
        row = load_subject(conn, kind, subject_id, for_update=True)
        if not is_validated_status(lifecycle_status_from_row(kind, row)):
            raise HTTPException(
                status_code=409,
                detail="Créer une révision n'est possible que depuis une version validée ou émise.",
            )
        if not _clean(comment) and not codes:
            raise HTTPException(status_code=400, detail="Le motif de révision est obligatoire.")
        assert_lifecycle_permission(resolved, kind, "unlock")
        result = unlock_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, reason=comment, reason_codes=codes,
            reviser_email=reviser_email, reviser_name=reviser_name,
        )
        result["action"] = "revision_created"
        return result
    if wanted_action in {"refuse", "reject"} or next_status == STATUS_REFUSE:
        assert_lifecycle_permission(resolved, kind, "refuse")
        result = refuse_subject(
            conn, kind, subject_id, actor_email=actor_email, actor_label=actor_label, reason=comment
        )
        result["action"] = "refuse"
        return result
    if next_status in {STATUS_BROUILLON, STATUS_A_VALIDER} or wanted_action in {"submit", "to_validate"}:
        assert_lifecycle_permission(resolved, kind, "submit")
        target = next_status or STATUS_A_VALIDER
        result = set_preparing_status(
            conn,
            kind,
            subject_id,
            status=target,
            actor_email=actor_email,
            actor_label=actor_label,
            comment=comment,
            action=wanted_action or "submit",
        )
        result["action"] = "submit"
        return result
    raise HTTPException(status_code=400, detail=f"Transition « {wanted_action or next_status} » inconnue.")
