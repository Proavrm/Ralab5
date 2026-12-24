"""
api/qualite.py — Endpoints Qualité complets
"""
from __future__ import annotations
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import io
import json
import secrets
import tempfile
import zipfile
from pathlib import Path
from typing import Optional, Any
from pydantic import BaseModel, Field
from fastapi import APIRouter, Header, HTTPException, Query, Depends, UploadFile, File, Form
from api.auth import authorizations_for_user, get_current_user
from app.services.post_authorizations import cell_allowed
from fastapi.responses import FileResponse
from app.models.qualite import (
    EquipmentCreateSchema, EquipmentUpdateSchema, EquipmentResponseSchema,
    EquipmentQualifySchema, EquipmentSuggestionApplySchema, EquipmentBulkResultSchema,
    EquipmentTypeCatalogSchema, EquipmentTypeSuggestionSchema,
    MetrologyCreateSchema, MetrologyUpdateSchema, MetrologyResponseSchema,
    MetrologyPlanCreateSchema, MetrologyPlanUpdateSchema, MetrologyPlanResponseSchema,
    MetrologyReferenceWriteSchema, MetrologyReferenceUpdateSchema, MetrologyReferenceResponseSchema,
    ApplyReferenceSchema, FrequencyParseSchema, PlanPhaseChangeSchema,
    MetrologyDocumentCreateSchema, MetrologyDocumentResponseSchema,
    MetrologyStatusSchema,
    ProcedureCreateSchema, ProcedureUpdateSchema, ProcedureResponseSchema,
    StandardCreateSchema, StandardUpdateSchema, StandardResponseSchema,
    NcCreateSchema, NcUpdateSchema, NcResponseSchema,
    CATEGORIES_EQ, STATUTS_EQ, CONTROL_TYPES, CONTROL_STATUTS, METROLOGY_MODES,
    USAGE_SCOPE_EXAMPLES,
    PROC_FAMILIES, STD_FAMILIES, DOC_STATUTS, NC_SOURCES, NC_SEVERITES, NC_STATUTS,
)
from app.repositories.qualite_repository import (
    EquipmentRepository, MetrologyRepository,
    MetrologyPlanRepository, MetrologyDocumentRepository,
    ProcedureRepository, StandardRepository, NcRepository,
    get_stats,
)
from app.repositories.metrology_reference_repository import MetrologyReferenceRepository
from app.services.metrology_frequency import parse_frequency
from app.services.metrology_staged_frequency import StagedFrequencyError, change_plan_phase
from app.services.metrology_reference_import import compact_preview, finalize_summary, preview_workbook
from app.services.metrology_check_calc import FormulaError
from app.services.metrology_check_service import (
    CheckTemplateInUseError,
    CheckValidationError,
    MetrologyCheckService,
)
from app.services.metrology_check_import import preview_check_workbook
from app.models.metrology_check import (
    CheckParameterWrite,
    CheckSessionStart,
    CheckSessionWrite,
    CheckTemplateUpdate,
    CheckTemplateValidate,
    CheckTemplateWrite,
)
from app.services.metrology_status import (
    AmbiguousMetrologyPlanError,
    MetrologyPlanLinkError,
    fetch_status,
)
from app.services.equipment_retention import EquipmentRetentionError, MetrologyPlanInUseError
from app.services.equipment_type_catalog import recognized_types, suggest_equipment_type
from app.repositories.laboratoires_repository import LaboratoiresRepository
from app.core.database import connect_qsse_db, ensure_qsse_schema, get_db_path
from app.services.equipment_usability import assess_equipment
from app.models.norme_referentiel import (
    ALIAS_ORIGINS,
    EDITION_LIFECYCLES,
    AliasCreateSchema,
    DocumentCreateSchema,
    DocumentPathSchema,
    DocumentResponseSchema,
    DocumentStatusSchema,
    DocumentUpdateSchema,
    ManualNormeStatusSchema,
    NormesDossierSchema,
    EditionResponseSchema,
    EditionUpdateSchema,
    EditionWriteSchema,
    FamilleAssignSchema,
    FamilleResponseSchema,
    EssaiApplicationResponseSchema,
    EssaiApplicationUpdateSchema,
    NormeCreateSchema,
    NormeDuplicateGroupSchema,
    NormeResponseSchema,
    NormeUpdateSchema,
    ReferenceDecisionSchema,
    ReferenceEditionSchema,
    VerificationWriteSchema,
)
from app.repositories.norme_referentiel_repository import NormeReferentielError, NormeReferentielRepository
from app.services.norme_excel_import import plan_norme_workbook
from app.services.norme_excel_preview import store_norme_address_file, store_norme_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.services.qsse_identity_service import (
    casse_sheet_sql,
    display_expr,
    effective_view_ready,
    event_from_clause,
    exercise_year_expr,
    fact_year_expr,
    identity_year_join,
    legacy_replace_blocked,
    record_identity_id,
    statistical_year_ready,
    write_field_override,
)
from app.services.qsse_statistical_year_service import attach_statistical_year
from app.services.qsse_import_service import QsseImportService, WorkbookSource
from app.services.qsse_legacy_correction_service import (
    inspect_legacy_corrections,
    protect_confirmed_corrections,
)
from app.services.qsse_sync_service import QsseSyncService, _SCOPES
from app.services.qsse_rex_draft_service import QsseRexDraftService
from app.services import qsse_rex_case_service as rex_cases

router = APIRouter()
PROJECT_ROOT = Path(__file__).resolve().parents[3]
QSSE_STORAGE_ROOT = PROJECT_ROOT / "storage" / "qsse"
QSSE_LIVE_WORKBOOK_ROOT = PROJECT_ROOT / "storage" / "documents" / "qsse"
QSSE_LIVE_WORKBOOK_EXTENSIONS = {".xlsx"}
QSSE_LIVE_WORKBOOK_SIZE_LIMIT = 40 * 1024 * 1024
QSSE_ATTACHMENTS_ROOT = QSSE_STORAGE_ROOT / "fnc"
QSSE_ATTACHMENT_EXTENSIONS = {".pdf"}
QSSE_ATTACHMENT_SIZE_LIMIT = 25 * 1024 * 1024
QSSE_ATTACHMENT_REGISTER_CODES = {"FNC", "PASD", "BP", "FAE"}
QSSE_ANALYSIS_ATTACHMENTS_ROOT = QSSE_STORAGE_ROOT / "analysis"
QSSE_ANALYSIS_FNC_CODE = "fnc_global"
QSSE_ANALYSIS_PPTX_EXTENSIONS = {".pptx"}
QSSE_ANALYSIS_TEMPLATE_FILES = {
    "exploitation": QSSE_STORAGE_ROOT / "2026.02.25_Réunion exploitation.pptx",
    "codir": QSSE_STORAGE_ROOT / "ORGANIGRAMME 2026.pptx",
}
QSSE_ANALYSIS_TEMPLATE_MODES = set(QSSE_ANALYSIS_TEMPLATE_FILES.keys())
QSSE_EDITABLE_COLUMN_FIELDS = {
    "agency",
    "site",
    "theme",
    "title",
    "cause",
    "treatment",
    "status",
    "severity",
    "date_event",
    "date_closed",
    "date_saisie",
    "person",
    "pilot",
    "document_reference",
    "amount_value",
}

_eq    = EquipmentRepository()
_metro = MetrologyRepository()
_references = MetrologyReferenceRepository()
_checks = MetrologyCheckService()
_plans = MetrologyPlanRepository()
_docs  = MetrologyDocumentRepository()
_proc  = ProcedureRepository()
_std   = StandardRepository()
_normes = NormeReferentielRepository()
_nc    = NcRepository()
_qsse_rex = QsseRexDraftService()
_qsse_sync = QsseSyncService()

def _resp_eq(r)   -> EquipmentResponseSchema:   return EquipmentResponseSchema(**r.__dict__ if hasattr(r,'__dict__') else {f: getattr(r,f) for f in r.__dataclass_fields__})
def _resp_m(r)    -> MetrologyResponseSchema:   return MetrologyResponseSchema(**{f: getattr(r,f) for f in r.__dataclass_fields__})
def _resp_proc(r) -> ProcedureResponseSchema:   return ProcedureResponseSchema(**{f: getattr(r,f) for f in r.__dataclass_fields__})
def _resp_std(r)  -> StandardResponseSchema:    return StandardResponseSchema(**{f: getattr(r,f) for f in r.__dataclass_fields__})
def _resp_nc(r)   -> NcResponseSchema:          return NcResponseSchema(**{f: getattr(r,f) for f in r.__dataclass_fields__})

def _to_dict(record):
    return {f: getattr(record, f) for f in record.__dataclass_fields__}


def _qsse_record_row(conn, record_id: int):
    ready = effective_view_ready(conn)
    title = display_expr(ready, "title")
    return conn.execute(
        f"""
        SELECT r.id, r.register_code, r.record_kind, {title} AS title
        FROM {event_from_clause(ready)}
        WHERE r.id = ?
        """,
        (int(record_id),),
    ).fetchone()


def _serialize_qsse_document(record_id: int, row) -> dict[str, Any]:
    stored_name = str(row["stored_name"] or "")
    suffix = Path(stored_name).suffix.lower()
    return {
        "id": int(row["id"]),
        "record_id": int(record_id),
        "stored_name": stored_name,
        "original_name": row["original_name"] or stored_name,
        "content_type": row["content_type"] or "application/octet-stream",
        "file_size": int(row["file_size"] or 0),
        "created_at": row["created_at"] or "",
        "extension": suffix,
        "is_pdf": suffix == ".pdf",
        "url": f"/api/storage/qsse/fnc/{int(record_id)}/{stored_name}",
    }


def _serialize_qsse_analysis_document(row) -> dict[str, Any]:
    analysis_code = str(row["analysis_code"] or QSSE_ANALYSIS_FNC_CODE).strip() or QSSE_ANALYSIS_FNC_CODE
    source_year = int(row["source_year"] or 0)
    stored_name = str(row["stored_name"] or "")
    return {
        "id": int(row["id"]),
        "analysis_code": analysis_code,
        "source_year": source_year,
        "stored_name": stored_name,
        "original_name": row["original_name"] or stored_name,
        "content_type": row["content_type"] or "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "file_size": int(row["file_size"] or 0),
        "created_at": row["created_at"] or "",
        "url": f"/api/storage/qsse/analysis/{analysis_code}/{source_year}/{stored_name}",
    }


def _qsse_bucket_counter(rows: list[Any], key: str, limit: int = 8) -> list[tuple[str, int]]:
    counter: Counter[str] = Counter()
    for row in rows:
        label = str(row[key] or "").strip() or "Sans valeur"
        counter[label] += 1
    return counter.most_common(limit)


def _clear_presentation_slides(prs) -> None:
    # Remove all template content while preserving theme/layout masters.
    slide_ids = list(prs.slides._sldIdLst)
    for slide_id in slide_ids:
        rel_id = slide_id.rId
        prs.part.drop_rel(rel_id)
        prs.slides._sldIdLst.remove(slide_id)


def _add_bullet_lines(text_frame, lines: list[str]) -> None:
    text_frame.clear()
    for index, line in enumerate(lines):
        paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
        paragraph.text = line


def _set_slide_shape_text(prs, slide_index: int, shape_index: int, value: str) -> None:
    if slide_index < 0 or slide_index >= len(prs.slides):
        return
    slide = prs.slides[slide_index]
    if shape_index < 0 or shape_index >= len(slide.shapes):
        return
    shape = slide.shapes[shape_index]
    if not getattr(shape, "has_text_frame", False):
        return
    shape.text_frame.clear()
    shape.text_frame.paragraphs[0].text = value


def _apply_fnc_template_content(prs, rows: list[Any], year: Optional[int], template_mode: str) -> bool:
    if len(prs.slides) < 8:
        return False

    total = len(rows)
    closed_count = sum(1 for row in rows if str(row["date_closed"] or "").strip())
    open_count = total - closed_count
    cost_sum = sum(float(row["amount_value"] or 0.0) for row in rows)
    closure_rate = round((closed_count / total) * 100.0, 1) if total else 0.0
    top_agencies = _qsse_bucket_counter(rows, "agency", limit=3)
    top_status = _qsse_bucket_counter(rows, "status", limit=3)

    agencies_text = " / ".join(f"{label}: {count}" for label, count in top_agencies) or "Aucune agence"
    status_text = " / ".join(f"{label}: {count}" for label, count in top_status) or "Aucun statut"

    latest_rows = rows[:5]
    latest_text = "\n".join(
        f"- FNC-{int(row['id'])} | {str(row['agency'] or '').strip() or 'Sans agence'} | {(str(row['title'] or '').strip() or 'Sans sujet')[:90]}"
        for row in latest_rows
    ) or "- Aucun événement FNC trouvé"

    perimeter = str(year) if year else "toutes années"
    title_line = f"Réunion {'CODIR' if template_mode == 'codir' else 'Exploitation'} - Analyse FNC {perimeter}"
    kpi_block = (
        f"Synthèse FNC {perimeter}\n"
        f"- Total: {total}\n"
        f"- Ouvertes: {open_count}\n"
        f"- Clôturées: {closed_count} ({closure_rate}%)\n"
        f"- Coût déclaré: {int(round(cost_sum))} EUR\n"
        f"- Top agences: {agencies_text}\n"
        f"- Top statuts: {status_text}"
    )

    _set_slide_shape_text(prs, 0, 2, title_line)
    _set_slide_shape_text(prs, 2, 4, "Objectifs QSSE FNC - pilotage data")
    _set_slide_shape_text(prs, 2, 9, kpi_block)
    _set_slide_shape_text(prs, 3, 4, "Situation FNC actuelle")
    _set_slide_shape_text(
        prs,
        3,
        7,
        (
            f"FNC remontées: {total}\n"
            f"Clôture: {closure_rate}%\n"
            f"Coût consolidé: {int(round(cost_sum))} EUR\n\n"
            f"Top agences: {agencies_text}\n"
            f"Top statuts: {status_text}"
        ),
    )
    _set_slide_shape_text(prs, 12, 4, "Plan d'actions CODIR / exploitation")
    _set_slide_shape_text(
        prs,
        12,
        7,
        (
            "- Prioriser les FNC majeures encore ouvertes\n"
            "- Suivre les plans d'actions hebdomadaires en agence\n"
            "- Renforcer le partage REX sur les causes récurrentes\n"
            "- Actualiser la revue FNC à chaque import"
        ),
    )
    _set_slide_shape_text(prs, 14, 3, "Suivi indicateurs FNC")
    _set_slide_shape_text(prs, 14, 5, f"FNC {perimeter} - total {total}")
    # Slide 14 has no large content zone — shape[7] is the page-number box.
    # Add a text box in the main content area (below the subtitle badge).
    if 14 < len(prs.slides):
        try:
            from pptx.util import Emu, Pt
            slide14 = prs.slides[14]
            txb = slide14.shapes.add_textbox(Emu(1157938), Emu(1280000), Emu(8800000), Emu(4500000))
            tf = txb.text_frame
            tf.word_wrap = True
            _add_bullet_lines(tf, latest_text.split("\n"))
            for para in tf.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(11)
        except Exception:
            pass
    return True


def _resolve_qsse_analysis_template(mode: str) -> Path | None:
    template_path = QSSE_ANALYSIS_TEMPLATE_FILES.get(mode)
    if template_path and template_path.exists():
        return template_path

    fallback = QSSE_ANALYSIS_TEMPLATE_FILES.get("exploitation")
    if fallback and fallback.exists():
        return fallback
    return None


def _build_fnc_analysis_pptx(rows: list[Any], year: Optional[int], template_mode: str) -> bytes:
    try:
        from pptx import Presentation
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="La génération PPTX nécessite python-pptx côté backend.",
        ) from exc

    template_path = _resolve_qsse_analysis_template(template_mode)
    if template_path is not None:
        prs = Presentation(str(template_path))
        if len(prs.slides) < 8 and template_mode == "codir":
            fallback = QSSE_ANALYSIS_TEMPLATE_FILES.get("exploitation")
            if fallback and fallback.exists():
                prs = Presentation(str(fallback))
        if _apply_fnc_template_content(prs, rows, year, template_mode):
            out = io.BytesIO()
            prs.save(out)
            return out.getvalue()
        _clear_presentation_slides(prs)
    else:
        prs = Presentation()

    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = "Analyse globale FNC"
    subtitle = title_slide.placeholders[1]
    subtitle.text = (
        f"Version: {template_mode.upper()}\n"
        f"Périmètre: {year if year else 'toutes années'}\n"
        f"Généré le {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )

    total = len(rows)
    closed_count = sum(1 for row in rows if str(row["date_closed"] or "").strip())
    open_count = total - closed_count
    cost_sum = sum(float(row["amount_value"] or 0.0) for row in rows)
    closure_rate = round((closed_count / total) * 100.0, 1) if total else 0.0

    kpi_slide = prs.slides.add_slide(prs.slide_layouts[1])
    kpi_slide.shapes.title.text = "Indicateurs clés"
    text_frame = kpi_slide.shapes.placeholders[1].text_frame
    _add_bullet_lines(text_frame, [
        f"Total FNC: {total}",
        f"FNC ouvertes: {open_count}",
        f"FNC clôturées: {closed_count}",
        f"Taux de clôture: {closure_rate}%",
        f"Coût déclaré: {int(round(cost_sum))} EUR",
    ])

    status_slide = prs.slides.add_slide(prs.slide_layouts[1])
    status_slide.shapes.title.text = "Répartitions principales"
    status_frame = status_slide.shapes.placeholders[1].text_frame
    status_lines = ["Top statuts"]
    for label, count in _qsse_bucket_counter(rows, "status", limit=6):
        status_lines.append(f"- {label}: {count}")
    status_lines.append("")
    status_lines.append("Top sévérités")
    for label, count in _qsse_bucket_counter(rows, "severity", limit=6):
        status_lines.append(f"- {label}: {count}")
    _add_bullet_lines(status_frame, status_lines)

    agency_slide = prs.slides.add_slide(prs.slide_layouts[1])
    agency_slide.shapes.title.text = "Agences et sujets FNC"
    agency_frame = agency_slide.shapes.placeholders[1].text_frame
    agency_lines = ["Top agences"]
    for label, count in _qsse_bucket_counter(rows, "agency", limit=8):
        agency_lines.append(f"- {label}: {count}")
    agency_lines.append("")
    agency_lines.append("Dernières FNC")
    for row in rows[:8]:
        title = str(row["title"] or "").strip() or "Sans sujet"
        reference = f"FNC-{int(row['id'])}"
        agency = str(row["agency"] or "").strip() or "Sans agence"
        agency_lines.append(f"- {reference} | {agency} | {title[:90]}")
    _add_bullet_lines(agency_frame, agency_lines)

    next_actions_slide = prs.slides.add_slide(prs.slide_layouts[1])
    next_actions_slide.shapes.title.text = "Actions proposées"
    actions_frame = next_actions_slide.shapes.placeholders[1].text_frame
    _add_bullet_lines(actions_frame, [
        "1. Prioriser les FNC majeures encore ouvertes.",
        "2. Suivre un point hebdomadaire de clôture avec les agences les plus exposées.",
        "3. Partager un retour REX ciblé sur les 5 sujets les plus fréquents.",
        "4. Mettre à jour cette présentation après chaque import QSSE.",
    ])

    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()

class EquipmentOptionSchema(BaseModel):
    value: str
    label: str
    equipment_id: int
    code: str
    equipment_label: str
    category: str
    domain: Optional[str] = None
    status: str
    serial_number: Optional[str] = None
    last_metrology: Optional[str] = None
    next_metrology: Optional[str] = None
    calibration_date: Optional[str] = None


class QsseRecordCellUpdateSchema(BaseModel):
    mode: str = "column"
    field: str
    value: Any = None
    aliases: list[str] = []


class QsseSyncDecisionSchema(BaseModel):
    item_id: int
    resolution: str
    identity_id: Optional[int] = None
    field_choices: dict[str, str] = {}
    manual_values: dict[str, str] = {}


class QsseSyncDecisionsSchema(BaseModel):
    decisions: list[QsseSyncDecisionSchema]


class QsseLegacyCorrectionSchema(BaseModel):
    record_id: int
    field: str


class QsseLegacyCorrectionsSchema(BaseModel):
    confirmations: list[QsseLegacyCorrectionSchema]


class QsseMeetingCreateSchema(BaseModel):
    title: str = "Réunion exploitation FNC"
    meeting_type: str = "exploitation"
    statut: str = "Planifie"
    date_debut: str
    date_fin: Optional[str] = None
    lieu: str = ""
    labo_code: str = ""
    organisateur: str = ""
    ordre_du_jour: str = ""
    notes: str = ""
    source_year: Optional[int] = None
    reference: Optional[str] = None


class QsseMeetingUpdateSchema(BaseModel):
    title: Optional[str] = None
    meeting_type: Optional[str] = None
    statut: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    lieu: Optional[str] = None
    labo_code: Optional[str] = None
    organisateur: Optional[str] = None
    ordre_du_jour: Optional[str] = None
    notes: Optional[str] = None
    source_year: Optional[int] = None
    reference: Optional[str] = None
    qsse_analysis_document_id: Optional[int] = None


QSSE_MEETING_TYPES = {"exploitation", "codir", "autre"}
QSSE_MEETING_STATUTS = {"A planifier", "Planifie", "En cours", "Termine", "Annule"}


def _parse_qsse_meeting_date(value: Any, *, field_name: str = "date") -> str:
    text = str(value or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail=f"{field_name} obligatoire (YYYY-MM-DD).")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"{field_name} invalide: {text}") from exc


def _normalize_qsse_meeting_type(value: Any) -> str:
    text = str(value or "exploitation").strip().lower() or "exploitation"
    if text not in QSSE_MEETING_TYPES:
        raise HTTPException(status_code=400, detail=f"Type de réunion invalide: {value}")
    return text


def _normalize_qsse_meeting_statut(value: Any) -> str:
    text = str(value or "Planifie").strip() or "Planifie"
    aliases = {
        "a planifier": "A planifier",
        "planifie": "Planifie",
        "planifiée": "Planifie",
        "planifiee": "Planifie",
        "en cours": "En cours",
        "termine": "Termine",
        "terminée": "Termine",
        "terminee": "Termine",
        "annule": "Annule",
        "annulée": "Annule",
        "annulee": "Annule",
    }
    key = text.lower()
    canonical = aliases.get(key, text)
    if canonical not in QSSE_MEETING_STATUTS:
        raise HTTPException(status_code=400, detail=f"Statut invalide: {value}")
    return canonical


def _build_qsse_meeting_reference(date_debut: str, meeting_type: str) -> str:
    year = date_debut[:4] if len(date_debut) >= 4 else str(datetime.now().year)
    month = date_debut[5:7] if len(date_debut) >= 7 else "00"
    prefix = "CODIR" if meeting_type == "codir" else "FNC"
    return f"{prefix}-REU-{year}-{month}"


def _serialize_qsse_meeting(row) -> dict[str, Any]:
    try:
        participants = json.loads(row["participants_json"] or "[]")
    except Exception:
        participants = []
    if not isinstance(participants, list):
        participants = []
    return {
        "id": int(row["id"]),
        "reference": row["reference"] or "",
        "title": row["title"] or "",
        "meeting_type": row["meeting_type"] or "exploitation",
        "statut": row["statut"] or "Planifie",
        "date_debut": row["date_debut"] or "",
        "date_fin": row["date_fin"] or "",
        "lieu": row["lieu"] or "",
        "labo_code": row["labo_code"] or "",
        "organisateur": row["organisateur"] or "",
        "participants": participants,
        "ordre_du_jour": row["ordre_du_jour"] or "",
        "notes": row["notes"] or "",
        "qsse_analysis_document_id": int(row["qsse_analysis_document_id"]) if row["qsse_analysis_document_id"] is not None else None,
        "source_year": int(row["source_year"] or 0),
        "created_at": row["created_at"] or "",
        "updated_at": row["updated_at"] or "",
        "planning_kind": "reunion_fnc",
        "planning_route": f"/qualite/qsse/planning?meeting={int(row['id'])}",
    }


def _qsse_meeting_row(conn, meeting_id: int):
    return conn.execute(
        """
        SELECT *
        FROM qsse_meetings
        WHERE id = ?
        """,
        (int(meeting_id),),
    ).fetchone()


def _qsse_json_object(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _qsse_text_value(value: Any) -> str:
    return str(value or "").strip()


def _qsse_number_value(value: Any) -> float | None:
    if value is None:
        return None
    raw = str(value).strip().replace(" ", "")
    if not raw:
        return None
    try:
        return float(raw.replace(",", "."))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Valeur numérique invalide.") from exc


EQUIPMENT_USAGE_DEFAULTS: dict[str, dict[str, Any]] = {
    "gammadensimetre": {
        "category": "Terrain",
        "status": "En service",
        "terms": ["gamma", "gammadens", "densim", "pqi", "troxler", "nucléaire", "nucleaire"],
    },
    "gammadensimetre_de": {
        "category": "Terrain",
        "status": "En service",
        "terms": ["gamma", "gammadens", "densim", "pqi", "troxler", "nucléaire", "nucleaire"],
    },
    "sondage_carotte_sc": {
        "category": "Terrain",
        "status": "En service",
        "terms": ["carotte", "carotier", "carottage", "foreuse", "couronne", "sondage", "sondeuse", "perceuse"],
    },
}


def _normalize_text(value: Optional[str]) -> str:
    return (value or "").strip().lower()


def _equipment_matches_usage(record, usage: Optional[str]) -> bool:
    if not usage:
        return True

    usage_key = usage.strip().lower()
    config = EQUIPMENT_USAGE_DEFAULTS.get(usage_key)
    if not config:
        return True

    terms = config.get("terms") or []
    if not terms:
        return True

    searchable = " ".join(
        [
            _normalize_text(record.code),
            _normalize_text(record.label),
            _normalize_text(record.domain),
            _normalize_text(record.serial_number),
            _normalize_text(record.notes),
        ]
    )

    return any(term in searchable for term in terms)


def _equipment_option(record) -> EquipmentOptionSchema:
    code = (record.code or "").strip()
    label = (record.label or "").strip()
    serial = (record.serial_number or "").strip()

    if code and label and serial:
        option_label = f"{code} - {label} ({serial})"
    elif code and label:
        option_label = f"{code} - {label}"
    else:
        option_label = label or code or str(record.uid)

    value = code or label or str(record.uid)
    calibration_date = record.last_metrology or ""

    return EquipmentOptionSchema(
        value=value,
        label=option_label,
        equipment_id=record.uid,
        code=code,
        equipment_label=label,
        category=record.category,
        domain=record.domain,
        status=record.status,
        serial_number=record.serial_number,
        last_metrology=record.last_metrology,
        next_metrology=record.next_metrology,
        calibration_date=calibration_date,
    )
# ── Stats ─────────────────────────────────────────────────────────────────────
@router.get("/stats")
def qualite_stats():
    return get_stats()


# ── Meta (listes de valeurs) ──────────────────────────────────────────────────
@router.get("/meta")
def qualite_meta():
    return {
        "categories_eq": CATEGORIES_EQ, "statuts_eq": STATUTS_EQ,
        "control_types": CONTROL_TYPES, "control_statuts": CONTROL_STATUTS,
        "proc_families": PROC_FAMILIES, "std_families": STD_FAMILIES,
        "doc_statuts": DOC_STATUTS,
        "edition_lifecycles": list(EDITION_LIFECYCLES),
        "alias_origins": list(ALIAS_ORIGINS),
        "nc_sources": NC_SOURCES,
        "nc_severites": NC_SEVERITES, "nc_statuts": NC_STATUTS,
    }


# ── Équipements ───────────────────────────────────────────────────────────────
@router.get("/equipment", response_model=list[EquipmentResponseSchema])
def list_equipment(
    search:   Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status:   Optional[str] = Query(None),
    labo_code: Optional[str] = Query(None),
):
    return [EquipmentResponseSchema(**_to_dict(r)) for r in _eq.all(search, category, status, labo_code)]


def _qualify_fields(data: EquipmentQualifySchema) -> dict:
    sent = data.model_fields_set
    fields: dict = {}
    if "equipment_type" in sent:
        text = str(data.equipment_type or "").strip()
        if text:
            fields["equipment_type"] = text
    if "usage_scope" in sent:
        text = str(data.usage_scope or "").strip()
        if text:
            if text not in USAGE_SCOPE_EXAMPLES:
                raise HTTPException(400, "Usage inconnu.")
            fields["usage_scope"] = text
    if "labo_code" in sent:
        text = str(data.labo_code or "").strip().upper()
        if text:
            if LaboratoiresRepository().get_by_code(text) is None:
                raise HTTPException(400, f"Laboratoire inconnu du référentiel : {text}.")
            fields["labo_code"] = text
    if "status" in sent:
        text = str(data.status or "").strip()
        if text:
            if text not in STATUTS_EQ:
                raise HTTPException(400, "État matériel invalide.")
            fields["status"] = text
    if "metrology_required" in sent and data.metrology_required is not None:
        fields["metrology_required"] = bool(data.metrology_required)
    return fields


@router.get("/equipment/type-catalog", response_model=EquipmentTypeCatalogSchema)
def equipment_type_catalog():
    used = sorted({
        str(row.equipment_type or "").strip()
        for row in _eq.all()
        if str(row.equipment_type or "").strip()
    }, key=str.casefold)
    return EquipmentTypeCatalogSchema(used=used, recognized=recognized_types())


@router.get("/equipment/type-suggestions", response_model=list[EquipmentTypeSuggestionSchema])
def equipment_type_suggestions():
    from app.services.equipment_park_closure import pending_review_codes
    held = pending_review_codes()
    found = []
    for row in _eq.all():
        if str(row.equipment_type or "").strip() or str(row.code or "") in held:
            continue
        suggested = suggest_equipment_type(row)
        if not suggested:
            continue
        found.append(EquipmentTypeSuggestionSchema(equipment_id=row.uid, suggested_type=suggested))
    return found


@router.post("/equipment/qualify", response_model=EquipmentBulkResultSchema)
def qualify_equipment(data: EquipmentQualifySchema):
    from app.services.equipment_life import EquipmentLifeError

    fields = _qualify_fields(data)
    if not fields:
        raise HTTPException(400, "Aucun champ à modifier.")
    try:
        updated, skipped = _eq.qualify(data.ids, fields)
    except EquipmentLifeError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    return EquipmentBulkResultSchema(updated=updated, skipped=skipped)


@router.post("/equipment/apply-type-suggestions", response_model=EquipmentBulkResultSchema)
def apply_equipment_type_suggestions(data: EquipmentSuggestionApplySchema):
    updated, skipped = _eq.apply_type_suggestions(data.ids)
    return EquipmentBulkResultSchema(updated=updated, skipped=skipped)


class EquipmentBulkUpdateSchema(BaseModel):
    ids: list[int] = Field(..., min_length=1)
    fields: dict[str, Any]


@router.post("/equipment/bulk-update")
def bulk_update_equipment(data: EquipmentBulkUpdateSchema):
    from app.services.equipment_bulk import EquipmentBulkError, apply_bulk_update

    try:
        return apply_bulk_update(data.ids, data.fields)
    except EquipmentBulkError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


@router.get("/equipment/documents")
def list_shared_equipment_documents(ids: str = Query("")):
    from app.services.equipment_bulk import common_documents

    parsed = []
    for part in str(ids or "").replace(";", ",").split(","):
        text = part.strip()
        if not text:
            continue
        if not text.isdigit():
            raise HTTPException(400, "Identifiant matériel invalide.")
        parsed.append(int(text))
    return {"documents": common_documents(parsed)}


@router.post("/equipment/documents")
async def share_equipment_document(
    file: UploadFile = File(...),
    ids: str = Form(...),
    mode: str = Form(...),
    control_type: str = Form(...),
    document_kind: str = Form("certificat"),
    status: str = Form(""),
    performed_on: str = Form(""),
    reference: str = Form(""),
    provider: str = Form(""),
    notes: str = Form(""),
    operation_ids: str = Form(""),
    plan_signature: str = Form(""),
    valid_until: str = Form(""),
    override_reason: str = Form(""),
):
    from app.services.equipment_bulk import EquipmentBulkError, share_document

    def _parse_ids(raw):
        parsed_ids = []
        for part in str(raw or "").replace(";", ",").split(","):
            text = part.strip()
            if not text:
                continue
            if not text.isdigit():
                raise HTTPException(400, "Identifiant matériel invalide.")
            parsed_ids.append(int(text))
        return parsed_ids

    parsed = _parse_ids(ids)
    pinned = _parse_ids(operation_ids)
    content = await file.read()
    try:
        return share_document(
            parsed,
            mode=mode,
            content=content,
            file_name=file.filename or "document",
            content_type=file.content_type or "",
            document_kind=document_kind,
            control_type=control_type,
            storage_root=PROJECT_ROOT / "storage" / "qualite" / "metrology",
            status=status,
            performed_on=performed_on,
            reference=reference,
            provider=provider,
            notes=notes,
            operation_ids=pinned,
            plan_signature=plan_signature,
            valid_until=valid_until,
            override_reason=override_reason,
        )
    except EquipmentBulkError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


class CollectivePlanApplySchema(BaseModel):
    equipment_ids: list[int] = Field(..., min_length=1)
    confirm: bool = False
    action: Optional[str] = None
    plan_ids: list[int] = Field(default_factory=list)
    reference_rule_id: Optional[int] = None
    plan: Optional[MetrologyPlanCreateSchema] = None


@router.post("/equipment/metrology-plans")
def apply_collective_metrology_plans(data: CollectivePlanApplySchema):
    from app.services.equipment_bulk import EquipmentBulkError, apply_collective_plans

    if data.reference_rule_id is not None and data.plan is not None:
        raise HTTPException(400, "Choisir une règle du formulaire ou une règle du référentiel.")
    if data.plan is not None:
        _validate_metrology_plan(data.plan.mode, data.plan.periodicity_months, mode_sent=True)
    try:
        return apply_collective_plans(
            data.equipment_ids,
            plan=data.plan.model_dump() if data.plan is not None else None,
            reference_rule_id=data.reference_rule_id,
            confirm=data.confirm,
            action=data.action,
            plan_ids=data.plan_ids,
        )
    except EquipmentBulkError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


class SharedDocumentRemovalSchema(BaseModel):
    ids: list[int] = Field(..., min_length=1)
    share_token: str


@router.post("/equipment/documents/removal")
def remove_shared_equipment_document(data: SharedDocumentRemovalSchema):
    from app.services.equipment_bulk import EquipmentBulkError, remove_shared_copies

    try:
        return remove_shared_copies(
            data.ids,
            data.share_token,
            storage_root=PROJECT_ROOT / "storage" / "qualite" / "metrology",
        )
    except EquipmentBulkError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


class InventoryDecisionSchema(BaseModel):
    equipment_id: int
    field: str
    decision: str


class InventoryApplySchema(BaseModel):
    confirmed: bool = False
    safe_only: bool = False
    equipment_ids: list[int] = []
    decisions: list[InventoryDecisionSchema] = []


@router.post("/equipment/inventory-preview")
def preview_equipment_inventory():
    from app.services.equipment_inventory_reprise import InventoryRepriseError, build_preview
    try:
        return build_preview()
    except InventoryRepriseError as exc:
        raise HTTPException(400, exc.message) from exc


@router.post("/equipment/inventory-apply")
def apply_equipment_inventory(
    data: InventoryApplySchema,
    authorization: Optional[str] = Header(None),
):
    from app.services.equipment_inventory_reprise import InventoryRepriseError, apply_reprise
    try:
        return apply_reprise(
            [item.model_dump() for item in data.decisions],
            safe_only=data.safe_only,
            confirmed=data.confirmed,
            applied_by=_optional_validator(authorization),
            equipment_ids=data.equipment_ids,
        )
    except InventoryRepriseError as exc:
        raise HTTPException(400, exc.message) from exc


@router.post("/equipment/inventory-rollback")
def rollback_equipment_inventory():
    from app.services.equipment_inventory_reprise import InventoryRepriseError, rollback_reprise
    try:
        return rollback_reprise()
    except InventoryRepriseError as exc:
        raise HTTPException(400, exc.message) from exc


class TypeGroupApplySchema(BaseModel):
    group_id: str
    equipment_ids: list[int] = []
    confirmed: bool = False


@router.post("/equipment/type-qualification")
def preview_equipment_type_qualification():
    from app.services.equipment_inventory_reprise import InventoryRepriseError
    from app.services.equipment_type_groups import build_type_qualification
    try:
        return build_type_qualification()
    except InventoryRepriseError as exc:
        raise HTTPException(400, exc.message) from exc


@router.get("/equipment/park-closure")
def equipment_park_closure(site_scope: str = Query("SP")):
    from app.services.equipment_inventory_reprise import InventoryRepriseError
    from app.services.equipment_park_closure import build_park_closure
    try:
        return build_park_closure(site_scope)
    except InventoryRepriseError as exc:
        raise HTTPException(400, exc.message) from exc


@router.post("/equipment/type-qualification/apply")
def apply_equipment_type_qualification(
    data: TypeGroupApplySchema,
    authorization: Optional[str] = Header(None),
):
    from app.services.equipment_inventory_reprise import InventoryRepriseError
    from app.services.equipment_type_groups import apply_type_group
    try:
        return apply_type_group(
            data.group_id,
            data.equipment_ids,
            confirmed=data.confirmed,
            applied_by=_optional_validator(authorization),
        )
    except InventoryRepriseError as exc:
        raise HTTPException(400, exc.message) from exc


@router.get("/equipment-candidates")
def equipment_candidates(
    role: str = Query(...),
    on_date: Optional[str] = Query(None),
    evaluation_scope: Optional[str] = Query(None),
    essai_uid: Optional[int] = Query(None),
    echantillon_id: Optional[int] = Query(None),
    intervention_id: Optional[int] = Query(None),
    demande_id: Optional[int] = Query(None),
):
    """Candidats matériel : le laboratoire est résolu côté serveur, jamais lu du client."""
    from datetime import date as date_cls

    from app.services.equipment_trial_selection import ROLES, list_candidates
    from app.services.essai_labo_context import resolve_essai_labo_code

    if role not in ROLES:
        raise HTTPException(400, "Rôle matériel inconnu.")
    if essai_uid is None and echantillon_id is None and intervention_id is None and demande_id is None:
        raise HTTPException(400, "Contexte d'essai requis.")
    parsed = None
    if on_date:
        try:
            parsed = date_cls.fromisoformat(on_date[:10])
        except ValueError as exc:
            raise HTTPException(400, "Date d'évaluation invalide.") from exc
    from app.core.database import connect_domain

    conn = connect_domain("core")
    try:
        labo_code = resolve_essai_labo_code(
            conn,
            essai_uid=essai_uid,
            echantillon_id=echantillon_id,
            intervention_id=intervention_id,
            demande_id=demande_id,
        )
        if not labo_code:
            raise HTTPException(400, "Laboratoire de l'essai introuvable.")
        return list_candidates(
            conn,
            role,
            on_date=parsed,
            labo_code=labo_code,
            evaluation_scope=evaluation_scope,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        conn.close()


@router.get("/competency-situation")
def competency_situation_route(
    method: str = Query(...),
    on_date: Optional[str] = Query(None),
    evaluation_scope: Optional[str] = Query(None),
    email: list[str] = Query(default=[]),
):
    """Lecture datée du catalogue existant. Aucune compétence n'est choisie si le code est ambigu."""
    from datetime import date as date_cls

    from app.services.competency_situation import competency_situation

    parsed = None
    if on_date:
        try:
            parsed = date_cls.fromisoformat(on_date[:10])
        except ValueError as exc:
            raise HTTPException(400, "Date d'évaluation invalide.") from exc
    from app.core.database import connect_domain

    conn = connect_domain("security")
    try:
        return competency_situation(
            conn,
            method,
            parsed,
            email,
            evaluation_scope or "",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        conn.close()


@router.get("/equipment-options", response_model=list[EquipmentOptionSchema])
def list_equipment_options(
    usage: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
):
    usage_key = usage.strip().lower() if usage else None
    defaults = EQUIPMENT_USAGE_DEFAULTS.get(usage_key or "", {})

    resolved_category = category or defaults.get("category")
    resolved_status = status or defaults.get("status")

    if include_inactive:
        resolved_status = status

    rows = _eq.all(
        search=search,
        category=resolved_category,
        status=resolved_status,
    )

    filtered = [row for row in rows if _equipment_matches_usage(row, usage_key)]

    return [_equipment_option(row) for row in filtered]


@router.get("/equipment/{uid}", response_model=EquipmentResponseSchema)
def get_equipment(uid: int):
    r = _eq.get(uid)
    if not r: raise HTTPException(404, "Équipement non trouvé")
    return EquipmentResponseSchema(**_to_dict(r))


@router.post("/equipment", response_model=EquipmentResponseSchema, status_code=201)
def create_equipment(data: EquipmentCreateSchema, authorization: Optional[str] = Header(None)):
    from app.services.equipment_life import EquipmentLifeError

    try:
        created = _eq.create(data, actor=_life_actor(authorization))
    except EquipmentLifeError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    return EquipmentResponseSchema(**_to_dict(created))


@router.put("/equipment/{uid}", response_model=EquipmentResponseSchema)
def update_equipment(uid: int, data: EquipmentUpdateSchema, authorization: Optional[str] = Header(None)):
    from api.auth import _decode_token, authorizations_for_user
    from app.services.equipment_life import EquipmentLifeError, EquipmentLifeService

    authorizations = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token:
            authorizations = authorizations_for_user(_decode_token(token))
    try:
        r = EquipmentLifeService().save_form(uid, data, _life_actor(authorization), authorizations)
    except EquipmentLifeError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    if not r: raise HTTPException(404, "Équipement non trouvé")
    return EquipmentResponseSchema(**_to_dict(r))


def _life_actor(authorization: Optional[str]) -> str:
    return _optional_validator(authorization) or ""


def _life_payload(data: BaseModel) -> dict:
    payload = data.model_dump()
    payload["provided"] = set(data.model_fields_set)
    return payload


def _life_result(action):
    from app.services.equipment_life import EquipmentLifeError, EquipmentLifeService

    try:
        return action(EquipmentLifeService())
    except EquipmentLifeError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


class LifeCommissionSchema(BaseModel):
    start_date: str
    details: Optional[str] = None


class LifeLoanOpenSchema(BaseModel):
    start_date: str
    user_labo_code: str
    current_location: Optional[str] = None
    expected_end_date: Optional[str] = None
    intervener: Optional[str] = None
    reference: Optional[str] = None
    reason: Optional[str] = None


class LifeLoanCloseSchema(BaseModel):
    end_date: str
    user_labo_code: str = ""
    current_location: str = ""
    intervener: Optional[str] = None
    details: Optional[str] = None


class LifeTransferSchema(BaseModel):
    on_date: str
    labo_code: Optional[str] = None
    user_labo_code: Optional[str] = None
    user_decision: Optional[str] = None
    current_location: Optional[str] = None
    affectation: Optional[str] = None
    reason: Optional[str] = None
    reference: Optional[str] = None
    intervener: Optional[str] = None


class LifeStateSchema(BaseModel):
    on_date: str
    status: str
    reason: Optional[str] = None


class LifeServiceOpenSchema(BaseModel):
    event_type: str
    start_date: str
    expected_end_date: Optional[str] = None
    intervener: Optional[str] = None
    reference: Optional[str] = None
    reason: Optional[str] = None


class LifeServiceCloseSchema(BaseModel):
    end_date: str
    metrology_followup: str
    status: Optional[str] = None
    intervener: Optional[str] = None
    reference: Optional[str] = None
    details: Optional[str] = None


class LifeFollowupSchema(BaseModel):
    metrology_followup: str


class LifeEndSchema(BaseModel):
    on_date: str
    reason: Optional[str] = None


@router.get("/equipment/{uid}/life-sheet")
def equipment_life_sheet(uid: int):
    sheet = _life_result(lambda service: service.life_sheet(uid))
    if sheet is None:
        raise HTTPException(404, "Équipement non trouvé")
    return sheet


@router.post("/equipment/{uid}/life/commissioning", status_code=201)
def equipment_life_commissioning(
    uid: int,
    data: LifeCommissionSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.commissioning(
        uid, data.start_date, _life_actor(authorization), data.details,
    ))


@router.post("/equipment/{uid}/life/loans", status_code=201)
def equipment_life_open_loan(
    uid: int,
    data: LifeLoanOpenSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.open_loan(uid, _life_payload(data), _life_actor(authorization)))


@router.get("/equipment/{uid}/life/loans/{event_id}")
def equipment_life_loan_proposal(uid: int, event_id: int):
    return _life_result(lambda service: service.loan_proposal(uid, event_id))


@router.post("/equipment/{uid}/life/loans/{event_id}/close")
def equipment_life_close_loan(
    uid: int,
    event_id: int,
    data: LifeLoanCloseSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.close_loan(
        uid, event_id, _life_payload(data), _life_actor(authorization),
    ))


@router.post("/equipment/{uid}/life/transfers", status_code=201)
def equipment_life_transfer(
    uid: int,
    data: LifeTransferSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.transfer(uid, _life_payload(data), _life_actor(authorization)))


@router.post("/equipment/{uid}/life/state", status_code=201)
def equipment_life_state(
    uid: int,
    data: LifeStateSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.change_state(
        uid, data.on_date, data.status, _life_actor(authorization), data.reason,
    ))


@router.post("/equipment/{uid}/life/services", status_code=201)
def equipment_life_open_service(
    uid: int,
    data: LifeServiceOpenSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.open_service(uid, _life_payload(data), _life_actor(authorization)))


@router.post("/equipment/{uid}/life/services/{event_id}/close")
def equipment_life_close_service(
    uid: int,
    event_id: int,
    data: LifeServiceCloseSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.close_service(
        uid, event_id, _life_payload(data), _life_actor(authorization),
    ))


@router.post("/equipment/{uid}/life/services/{event_id}/followup")
def equipment_life_followup(
    uid: int,
    event_id: int,
    data: LifeFollowupSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.qualify_followup(
        uid, event_id, data.metrology_followup, _life_actor(authorization),
    ))


@router.post("/equipment/{uid}/life/end", status_code=201)
def equipment_life_end(
    uid: int,
    data: LifeEndSchema,
    authorization: Optional[str] = Header(None),
):
    return _life_result(lambda service: service.end_of_life(
        uid, data.on_date, _life_actor(authorization), data.reason,
    ))


LIFE_STORAGE_ROOT = PROJECT_ROOT / "storage" / "qualite" / "life"


def _life_storage_file(stored_path: str) -> Optional[Path]:
    raw = str(stored_path or "").replace("\\", "/").lstrip("/")
    if not raw.startswith("qualite/life/"):
        return None
    root = LIFE_STORAGE_ROOT.resolve()
    target = (PROJECT_ROOT / "storage" / raw).resolve()
    if target != root and root not in target.parents:
        return None
    return target


@router.get("/equipment/life/{event_id}/documents")
def list_equipment_life_documents(event_id: int):
    return _life_result(lambda service: service.list_documents(event_id))


@router.post("/equipment/life/{event_id}/documents/upload", status_code=201)
async def upload_equipment_life_document(
    event_id: int,
    file: UploadFile = File(...),
    document_kind: str = Query("autre"),
    authorization: Optional[str] = Header(None),
):
    original_name = Path(file.filename or "document").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in METROLOGY_DOCUMENT_EXTENSIONS:
        raise HTTPException(400, "Format non supporté. Utilisez un PDF ou une image.")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Fichier vide.")
    if len(content) > METROLOGY_DOCUMENT_SIZE_LIMIT:
        raise HTTPException(400, "Fichier trop volumineux (max 25 Mo).")
    target_dir = LIFE_STORAGE_ROOT / str(int(event_id))
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{secrets.token_hex(12)}{suffix}"
    target_path = target_dir / stored_name
    target_path.write_bytes(content)
    stored_path = f"qualite/life/{int(event_id)}/{stored_name}"
    try:
        return _life_result(lambda service: service.add_document(event_id, {
            "document_kind": (document_kind or "autre").strip() or "autre",
            "file_name": original_name,
            "stored_path": stored_path,
            "content_type": file.content_type or "application/octet-stream",
            "provided": {"document_kind", "file_name", "stored_path", "content_type"},
        }, _life_actor(authorization)))
    except Exception:
        target_path.unlink(missing_ok=True)
        raise


@router.get("/equipment/life/documents/{doc_uid}/fichier")
def read_equipment_life_document(doc_uid: int):
    document = _life_result(lambda service: service.get_document(doc_uid))
    stored = _life_storage_file(document["stored_path"])
    if stored is None or not stored.is_file():
        raise HTTPException(404, "Document non trouvé")
    return FileResponse(
        stored,
        media_type=document["content_type"] or "application/octet-stream",
        filename=document["file_name"] or "document",
        content_disposition_type="inline",
    )


@router.delete("/equipment/life/documents/{doc_uid}", status_code=204)
def delete_equipment_life_document(doc_uid: int):
    document = _life_result(lambda service: service.delete_document(doc_uid))
    stored = _life_storage_file(document["stored_path"])
    if stored is not None and stored.is_file():
        stored.unlink()


@router.delete("/equipment/{uid}", status_code=204)
def delete_equipment(uid: int):
    try:
        _eq.delete(uid)
    except EquipmentRetentionError as exc:
        raise HTTPException(409, exc.message) from exc


# ── Métrologie par équipement ─────────────────────────────────────────────────
@router.get("/equipment/{uid}/metrology", response_model=list[MetrologyResponseSchema])
def list_metrology_for_eq(uid: int):
    return [MetrologyResponseSchema(**_to_dict(r)) for r in _metro.for_equipment(uid)]


@router.get("/metrology/alerts", response_model=list[MetrologyResponseSchema])
def metrology_alerts(days: int = Query(60)):
    return [MetrologyResponseSchema(**_to_dict(r)) for r in _metro.alerts(days)]


@router.get("/metrology/status", response_model=list[MetrologyStatusSchema])
def metrology_status(
    equipment_id: Optional[int] = Query(None),
    labo_code: Optional[str] = Query(None),
    situation: Optional[str] = Query(None),
    days: Optional[int] = Query(None),
    equipment_type: Optional[str] = Query(None),
    control_type: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
    include_not_applicable: bool = Query(False),
):
    return [
        MetrologyStatusSchema(**row)
        for row in fetch_status(
            equipment_id=equipment_id,
            labo_code=labo_code,
            situation=situation,
            horizon_days=days,
            equipment_type=equipment_type,
            control_type=control_type,
            include_inactive=include_inactive,
            include_not_applicable=include_not_applicable,
        )
    ]


@router.get("/metrology/situation", response_model=list[MetrologyStatusSchema])
def metrology_performed_situation(equipment_id: int = Query(...)):
    from app.services.metrology_status import fetch_performed_situation

    return [MetrologyStatusSchema(**row) for row in fetch_performed_situation(equipment_id)]


def _applied_plan_id(result: dict) -> int:
    for key in ("created", "unchanged", "changes"):
        for item in result.get(key) or []:
            if item.get("plan_id"):
                return int(item["plan_id"])
    raise HTTPException(409, "Règle non enregistrée.")


def _confirmation_message(result: dict) -> str:
    changes = result.get("changes") or []
    if changes:
        detail = " ".join(item.get("summary") or "" for item in changes if item.get("summary"))
        return "Cette règle existe déjà. Confirmez la modification de la règle existante." + (f" {detail}" if detail else "")
    if result.get("inapplicable"):
        return "Cette règle du référentiel ne s'applique pas à ce matériel."
    return "Confirmation requise avant de modifier la règle existante."


def _validate_metrology_plan(mode: Optional[str], periodicity_months: Optional[int], *, mode_sent: bool) -> None:
    if mode_sent and mode not in (None, "") and mode not in METROLOGY_MODES:
        raise HTTPException(400, "Mode invalide. Valeurs attendues : Interne, Externe, Mixte.")
    if periodicity_months is not None and int(periodicity_months) < 1:
        raise HTTPException(400, "La périodicité doit être d'au moins 1 mois.")


@router.get("/equipment/{uid}/metrology-plans", response_model=list[MetrologyPlanResponseSchema])
def list_metrology_plans(uid: int):
    if not _eq.get(uid):
        raise HTTPException(404, "Équipement non trouvé")
    return [MetrologyPlanResponseSchema(**_to_dict(r)) for r in _plans.for_equipment(uid)]


@router.post("/equipment/{uid}/metrology-plans", response_model=MetrologyPlanResponseSchema, status_code=201)
def create_metrology_plan(uid: int, data: MetrologyPlanCreateSchema, confirm: bool = Query(False)):
    from app.services.equipment_bulk import EquipmentBulkError, apply_collective_plans

    if not _eq.get(uid):
        raise HTTPException(404, "Équipement non trouvé")
    _validate_metrology_plan(data.mode, data.periodicity_months, mode_sent=True)
    try:
        result = apply_collective_plans([uid], plan=data.model_dump(), confirm=confirm)
    except EquipmentBulkError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    if not result.get("applied"):
        raise HTTPException(409, _confirmation_message(result))
    return MetrologyPlanResponseSchema(**_to_dict(_plans.get(_applied_plan_id(result))))


@router.put("/metrology-plans/{uid}", response_model=MetrologyPlanResponseSchema)
def update_metrology_plan(uid: int, data: MetrologyPlanUpdateSchema):
    from app.repositories.qualite_repository import IdenticalPlanExists

    sent = data.model_fields_set
    _validate_metrology_plan(
        data.mode,
        data.periodicity_months,
        mode_sent="mode" in sent,
    )
    try:
        row = _plans.update(uid, data)
    except IdenticalPlanExists:
        raise HTTPException(409, "Une règle identique existe déjà. Aucune règle n'a été modifiée.")
    if not row:
        raise HTTPException(404, "Règle métrologique non trouvée")
    return MetrologyPlanResponseSchema(**_to_dict(row))


@router.post("/metrology-plans/{uid}/phase", response_model=MetrologyPlanResponseSchema)
def change_metrology_plan_phase(
    uid: int,
    data: PlanPhaseChangeSchema,
    authorization: Optional[str] = Header(None),
):
    actor = _optional_validator(authorization)
    if not actor:
        raise HTTPException(400, "Utilisateur non identifié.")
    from app.core.database import connect_domain, get_db_path

    conn = connect_domain("core")
    try:
        change_plan_phase(conn, uid, data.phase, data.reason, actor)
    except StagedFrequencyError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        conn.close()
    row = _plans.get(uid)
    if not row:
        raise HTTPException(404, "Règle métrologique non trouvée")
    return MetrologyPlanResponseSchema(**_to_dict(row))


class MetrologyPlanRemovalSchema(BaseModel):
    plan_ids: list[int] = Field(..., min_length=1)
    action: str = Field(..., min_length=1)


@router.get("/metrology-plans/dependencies")
def list_metrology_plan_dependencies(ids: str = Query("")):
    from app.services.equipment_retention import MetrologyPlanRemovalError, dependency_map

    parsed = []
    for part in str(ids or "").replace(";", ",").split(","):
        text = part.strip()
        if not text:
            continue
        if not text.isdigit():
            raise HTTPException(400, "Identifiant de règle invalide.")
        parsed.append(int(text))
    if not parsed:
        return {"plans": []}
    try:
        return {"plans": dependency_map(parsed)}
    except MetrologyPlanRemovalError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


@router.post("/metrology-plans/removal")
def remove_selected_metrology_plans(data: MetrologyPlanRemovalSchema):
    from app.services.equipment_retention import MetrologyPlanRemovalError, remove_metrology_plans

    try:
        return remove_metrology_plans(data.plan_ids, data.action)
    except MetrologyPlanInUseError as exc:
        raise HTTPException(409, exc.message) from exc
    except MetrologyPlanRemovalError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc


@router.delete("/metrology-plans/{uid}", status_code=204)
def delete_metrology_plan(uid: int):
    from app.core.domain_connection import DatabaseIntegrityError

    if not _plans.get(uid):
        raise HTTPException(404, "Règle métrologique non trouvée")
    try:
        _plans.delete(uid)
    except MetrologyPlanInUseError as exc:
        raise HTTPException(409, exc.message) from exc
    except DatabaseIntegrityError as exc:
        raise HTTPException(
            409,
            "Suppression impossible : cette règle est encore liée à une donnée. "
            "Désactivez-la. Aucune session n'est supprimée.",
        ) from exc


def _reference_response(record) -> MetrologyReferenceResponseSchema:
    return MetrologyReferenceResponseSchema(**_to_dict(record))


@router.get("/metrology/references", response_model=list[MetrologyReferenceResponseSchema])
def list_metrology_references(
    equipment_type: Optional[str] = None,
    control_type: Optional[str] = None,
    mode: Optional[str] = None,
    needs_validation: Optional[bool] = None,
    search: Optional[str] = None,
    include_inactive: bool = False,
):
    rows = _references.list(
        equipment_type=equipment_type or None,
        control_type=control_type or None,
        mode=mode or None,
        needs_validation=needs_validation,
        search=search,
        include_inactive=include_inactive,
    )
    return [_reference_response(row) for row in rows]


@router.post("/metrology/references/parse")
def parse_metrology_frequency(data: FrequencyParseSchema):
    return parse_frequency(data.frequency_text)


@router.post("/metrology/references", response_model=MetrologyReferenceResponseSchema, status_code=201)
def create_metrology_reference(data: MetrologyReferenceWriteSchema):
    if data.mode not in (None, "") and data.mode not in METROLOGY_MODES:
        raise HTTPException(400, "Mode invalide. Valeurs attendues : Interne, Externe, Mixte.")
    return _reference_response(_references.create(data))


@router.put("/metrology/references/{uid}", response_model=MetrologyReferenceResponseSchema)
def update_metrology_reference(uid: int, data: MetrologyReferenceUpdateSchema):
    if data.mode not in (None, "") and data.mode not in METROLOGY_MODES:
        raise HTTPException(400, "Mode invalide. Valeurs attendues : Interne, Externe, Mixte.")
    row = _references.update(uid, data)
    if not row:
        raise HTTPException(404, "Règle de référentiel non trouvée")
    return _reference_response(row)


@router.post("/metrology/references/{uid}/deactivate", response_model=MetrologyReferenceResponseSchema)
def deactivate_metrology_reference(uid: int):
    row = _references.update(uid, MetrologyReferenceUpdateSchema(active=False))
    if not row:
        raise HTTPException(404, "Règle de référentiel non trouvée")
    return _reference_response(row)


@router.post("/equipment/{uid}/metrology-plans/from-reference", response_model=MetrologyPlanResponseSchema, status_code=201)
def apply_metrology_reference(uid: int, data: ApplyReferenceSchema, confirm: bool = Query(False)):
    from app.services.equipment_bulk import EquipmentBulkError, apply_collective_plans

    if not _eq.get(uid):
        raise HTTPException(404, "Équipement non trouvé")
    try:
        result = apply_collective_plans([uid], reference_rule_id=data.reference_rule_id, confirm=confirm)
    except EquipmentBulkError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    if not result.get("applied"):
        raise HTTPException(409, _confirmation_message(result))
    return MetrologyPlanResponseSchema(**_to_dict(_plans.get(_applied_plan_id(result))))


@router.post("/metrology/reference-import/preview")
async def preview_metrology_reference_import(file: UploadFile = File(...)):
    name = Path(file.filename or "classeur.xlsx").name
    if Path(name).suffix.lower() not in {".xlsx", ".xlsm"}:
        raise HTTPException(400, "Le classeur doit être un fichier .xlsx.")
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Fichier vide.")
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(400, "Fichier trop volumineux.")
    handle = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    try:
        handle.write(raw)
        handle.close()
        equipment = [
            {
                "uid": item.uid,
                "code": item.code,
                "label": item.label,
                "serial_number": item.serial_number,
                "equipment_type": item.equipment_type,
                "category": item.category,
                "notes": item.notes,
                "domain": item.domain,
            }
            for item in _eq.all()
        ]
        plans = [
            {
                "equipment_id": item.equipment_id,
                "control_type": item.control_type,
                "periodicity_months": item.periodicity_months,
                "active": item.active,
            }
            for item in _plans.all()
        ]
        labs = {item.code for item in LaboratoiresRepository().list_all()}
        preview = finalize_summary(preview_workbook(Path(handle.name), equipment, plans, labs))
        payload = compact_preview(preview)
        payload["filename"] = name
        payload["saved"] = False
        return payload
    finally:
        Path(handle.name).unlink(missing_ok=True)


def _check_call(action):
    try:
        return action()
    except CheckTemplateInUseError as exc:
        raise HTTPException(409, exc.message) from exc
    except CheckValidationError as exc:
        raise HTTPException(409, exc.message) from exc
    except FormulaError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/metrology/check-templates")
def list_check_templates(equipment_type: Optional[str] = None, include_inactive: bool = False, operational: bool = False):
    return _checks.list_templates(
        equipment_type=equipment_type or "",
        include_inactive=include_inactive,
        operational=operational,
    )


@router.post("/metrology/check-templates", status_code=201)
def create_check_template(data: CheckTemplateWrite):
    return _check_call(lambda: _checks.create_template(data))


@router.put("/metrology/check-templates/{uid}")
def update_check_template(uid: int, data: CheckTemplateUpdate):
    row = _check_call(lambda: _checks.update_template(uid, data))
    if row is None:
        raise HTTPException(404, "Modèle de vérification non trouvé")
    return row


@router.put("/metrology/check-templates/{uid}/parameters/{equipment_id}")
def set_check_parameters(uid: int, equipment_id: int, parameters: list[CheckParameterWrite]):
    row = _check_call(lambda: _checks.set_equipment_parameters(uid, equipment_id, parameters))
    if row is None:
        raise HTTPException(404, "Modèle de vérification non trouvé")
    return row


def _optional_validator(authorization: Optional[str]) -> Optional[str]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    try:
        from api.auth import _decode_token
        payload = _decode_token(token)
    except Exception:
        return None
    value = payload.get("name") or payload.get("sub")
    text = str(value).strip() if value else ""
    return text or None


@router.post("/metrology/check-templates/{uid}/validate")
def validate_check_template(
    uid: int,
    data: CheckTemplateValidate,
    authorization: Optional[str] = Header(None),
):
    row = _check_call(lambda: _checks.validate_template(
        uid,
        data.acknowledgements,
        validated_by=_optional_validator(authorization),
    ))
    if row is None:
        raise HTTPException(404, "Modèle de vérification non trouvé")
    return row


@router.post("/metrology/check-templates/{uid}/versions", status_code=201)
def version_check_template(uid: int, deactivate_previous: bool = True):
    row = _check_call(lambda: _checks.new_version(uid, deactivate_previous=deactivate_previous))
    if row is None:
        raise HTTPException(404, "Modèle de vérification non trouvé")
    return row


@router.post("/metrology/check-templates/preview")
async def preview_check_template_import(file: UploadFile = File(...)):
    name = Path(file.filename or "constat.xlsx").name
    if Path(name).suffix.lower() not in {".xlsx", ".xlsm"}:
        raise HTTPException(400, "Le classeur doit être un fichier .xlsx.")
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "Fichier vide.")
    handle = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    try:
        handle.write(raw)
        handle.close()
        payload = preview_check_workbook(Path(handle.name))
        payload["filename"] = name
        return payload
    finally:
        Path(handle.name).unlink(missing_ok=True)


@router.get("/equipment/{uid}/metrology-checks")
def list_equipment_checks(uid: int):
    if not _eq.get(uid):
        raise HTTPException(404, "Équipement non trouvé")
    return _checks.list_sessions(uid)


@router.post("/equipment/{uid}/metrology-checks", status_code=201)
def start_equipment_check(uid: int, data: CheckSessionStart):
    if not _eq.get(uid):
        raise HTTPException(404, "Équipement non trouvé")
    return _check_call(lambda: _checks.start_session(uid, data))


@router.get("/equipment/{uid}/compatible-templates")
def compatible_check_templates(uid: int, plan_id: Optional[int] = Query(None)):
    if not _eq.get(uid):
        raise HTTPException(404, "Équipement non trouvé")
    return _check_call(lambda: _checks.compatible_templates(uid, plan_id))


@router.get("/equipment/{uid}/usability")
def equipment_usability(uid: int):
    from app.core.database import connect_domain

    conn = connect_domain("core")
    try:
        row = assess_equipment(conn, uid)
    finally:
        conn.close()
    if row is None:
        raise HTTPException(404, "Équipement non trouvé")
    return row


@router.get("/metrology/checks/open")
def list_open_metrology_checks():
    return _checks.list_open_sessions()


@router.get("/metrology/checks/{uid}")
def get_metrology_check(uid: int):
    row = _checks.get_session(uid)
    if row is None:
        raise HTTPException(404, "Vérification non trouvée")
    return row


@router.put("/metrology/checks/{uid}")
def save_metrology_check(uid: int, data: CheckSessionWrite):
    row = _check_call(lambda: _checks.save_session(uid, data))
    if row is None:
        raise HTTPException(404, "Vérification non trouvée")
    return row


@router.post("/metrology/checks/{uid}/finalize")
def finalize_metrology_check(uid: int):
    row = _check_call(lambda: _checks.finalize(uid, validate=False))
    if row is None:
        raise HTTPException(404, "Vérification non trouvée")
    return row


@router.post("/metrology/checks/{uid}/constat-version")
def new_constat_version(uid: int):
    row = _check_call(lambda: _checks.new_constat_version(uid))
    if row is None:
        raise HTTPException(404, "Vérification non trouvée")
    return row


@router.post("/metrology/checks/{uid}/validate")
def validate_metrology_check(uid: int):
    row = _check_call(lambda: _checks.finalize(uid, validate=True))
    if row is None:
        raise HTTPException(404, "Vérification non trouvée")
    return row


@router.get("/metrology/{uid}/documents", response_model=list[MetrologyDocumentResponseSchema])
def list_metrology_documents(uid: int):
    if not _metro.get(uid):
        raise HTTPException(404, "Opération métrologique non trouvée")
    return [MetrologyDocumentResponseSchema(**_to_dict(r)) for r in _docs.for_operation(uid)]


METROLOGY_STORAGE_ROOT = PROJECT_ROOT / "storage" / "qualite" / "metrology"
METROLOGY_DOCUMENT_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
METROLOGY_DOCUMENT_SIZE_LIMIT = 25 * 1024 * 1024


def _metrology_storage_file(stored_path: str) -> Optional[Path]:
    raw = str(stored_path or "").replace("\\", "/").lstrip("/")
    if not raw.startswith("qualite/metrology/"):
        return None
    root = METROLOGY_STORAGE_ROOT.resolve()
    target = (PROJECT_ROOT / "storage" / raw).resolve()
    if target != root and root not in target.parents:
        return None
    return target


@router.post("/metrology/{uid}/documents", response_model=MetrologyDocumentResponseSchema, status_code=201)
def create_metrology_document(uid: int, data: MetrologyDocumentCreateSchema):
    if not _metro.get(uid):
        raise HTTPException(404, "Opération métrologique non trouvée")
    return MetrologyDocumentResponseSchema(**_to_dict(_docs.create(uid, data)))


@router.post("/metrology/{uid}/documents/upload", response_model=MetrologyDocumentResponseSchema, status_code=201)
async def upload_metrology_document(
    uid: int,
    file: UploadFile = File(...),
    document_kind: str = Query("certificat"),
):
    """Enregistre le fichier dans le stockage RaLab, puis une ligne qualite_metrology_documents."""
    if not _metro.get(uid):
        raise HTTPException(404, "Opération métrologique non trouvée")
    original_name = Path(file.filename or "document").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in METROLOGY_DOCUMENT_EXTENSIONS:
        raise HTTPException(400, "Format non supporté. Utilisez un PDF ou une image.")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Fichier vide.")
    if len(content) > METROLOGY_DOCUMENT_SIZE_LIMIT:
        raise HTTPException(400, "Fichier trop volumineux (max 25 Mo).")

    target_dir = METROLOGY_STORAGE_ROOT / str(int(uid))
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{secrets.token_hex(12)}{suffix}"
    target_path = target_dir / stored_name
    target_path.write_bytes(content)
    stored_path = f"qualite/metrology/{int(uid)}/{stored_name}"
    try:
        created = _docs.create(uid, MetrologyDocumentCreateSchema(
            document_kind=(document_kind or "certificat").strip() or "certificat",
            file_name=original_name,
            stored_path=stored_path,
            content_type=file.content_type or "application/octet-stream",
        ))
    except Exception:
        target_path.unlink(missing_ok=True)
        raise
    return MetrologyDocumentResponseSchema(**_to_dict(created))


@router.delete("/metrology/documents/{doc_uid}", status_code=204)
def delete_metrology_document(doc_uid: int):
    document = _docs.get(doc_uid)
    if not document:
        raise HTTPException(404, "Document non trouvé")
    stored = _metrology_storage_file(document.stored_path)
    _docs.delete(doc_uid)
    if stored is not None and stored.is_file():
        stored.unlink()


@router.get("/metrology/{uid}", response_model=MetrologyResponseSchema)
def get_metrology(uid: int):
    r = _metro.get(uid)
    if not r: raise HTTPException(404)
    return MetrologyResponseSchema(**_to_dict(r))


@router.post("/equipment/{eq_uid}/metrology", response_model=MetrologyResponseSchema, status_code=201)
def create_metrology(eq_uid: int, data: MetrologyCreateSchema):
    raise HTTPException(400, "Le document justificatif est obligatoire pour une nouvelle opération.")


@router.put("/metrology/{uid}", response_model=MetrologyResponseSchema)
def update_metrology(uid: int, data: MetrologyUpdateSchema):
    r = _metro.update(uid, data)
    if not r: raise HTTPException(404)
    return MetrologyResponseSchema(**_to_dict(r))


@router.delete("/metrology/{uid}", status_code=204)
def delete_metrology(uid: int):
    _metro.delete(uid)


# ── Procédures ────────────────────────────────────────────────────────────────
@router.get("/procedures", response_model=list[ProcedureResponseSchema])
def list_procedures(
    search: Optional[str] = Query(None),
    family: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    return [ProcedureResponseSchema(**_to_dict(r)) for r in _proc.all(search, family, status)]


@router.get("/procedures/{uid}", response_model=ProcedureResponseSchema)
def get_procedure(uid: int):
    r = _proc.get(uid)
    if not r: raise HTTPException(404)
    return ProcedureResponseSchema(**_to_dict(r))


@router.post("/procedures", response_model=ProcedureResponseSchema, status_code=201)
def create_procedure(data: ProcedureCreateSchema):
    return ProcedureResponseSchema(**_to_dict(_proc.create(data)))


@router.put("/procedures/{uid}", response_model=ProcedureResponseSchema)
def update_procedure(uid: int, data: ProcedureUpdateSchema):
    r = _proc.update(uid, data)
    if not r: raise HTTPException(404)
    return ProcedureResponseSchema(**_to_dict(r))


@router.delete("/procedures/{uid}", status_code=204)
def delete_procedure(uid: int):
    _proc.delete(uid)


# ── Normes ────────────────────────────────────────────────────────────────────
@router.get("/standards", response_model=list[StandardResponseSchema])
def list_standards(
    search: Optional[str] = Query(None),
    family: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
):
    return [StandardResponseSchema(**_to_dict(r)) for r in _std.all(search, family, status)]


@router.get("/standards/{uid}", response_model=StandardResponseSchema)
def get_standard(uid: int):
    r = _std.get(uid)
    if not r: raise HTTPException(404)
    return StandardResponseSchema(**_to_dict(r))


@router.post("/standards", response_model=StandardResponseSchema, status_code=201)
def create_standard(data: StandardCreateSchema):
    return StandardResponseSchema(**_to_dict(_std.create(data)))


@router.put("/standards/{uid}", response_model=StandardResponseSchema)
def update_standard(uid: int, data: StandardUpdateSchema):
    r = _std.update(uid, data)
    if not r: raise HTTPException(404)
    return StandardResponseSchema(**_to_dict(r))


@router.delete("/standards/{uid}", status_code=204)
def delete_standard(uid: int):
    _std.delete(uid)


def _norme_or_400(action):
    try:
        return action()
    except NormeReferentielError as exc:
        raise HTTPException(400, str(exc)) from exc


# ── Référentiel normatif (phase 1 : identité, alias, éditions) ───────────────
@router.get("/normes", response_model=list[NormeResponseSchema])
def list_normes(
    search: Optional[str] = Query(None),
    family: Optional[str] = Query(None),
    attention: bool = Query(False),
):
    return [NormeResponseSchema(**row) for row in _normes.list(search, family, attention=attention)]


@router.get("/normes/doublons", response_model=list[NormeDuplicateGroupSchema])
def list_norme_duplicates():
    return [NormeDuplicateGroupSchema(**row) for row in _normes.duplicates()]


@router.get("/normes/familles", response_model=list[FamilleResponseSchema])
def list_norme_familles():
    return [FamilleResponseSchema(**row) for row in _normes.list_familles()]


@router.post("/normes/familles", response_model=FamilleResponseSchema, status_code=201)
def create_norme_famille(label: str = Query(...), parent_code: Optional[str] = Query(None)):
    return FamilleResponseSchema(**_norme_or_400(lambda: _normes.create_famille(label, parent_code)))


@router.get("/normes/documents/inventaire")
def preview_norme_document_inventory():
    """Lit l'inventaire de chemins. N'ouvre aucun PDF et n'enregistre aucune association."""
    from app.services.norme_document_inventory import document_root, preview_inventory

    path = PROJECT_ROOT / "storage" / "qualite" / "normes-import" / "adresse-20261020-110601.txt"
    if not path.is_file():
        raise HTTPException(404, "Inventaire de chemins introuvable.")
    result = preview_inventory(path.read_text(encoding="utf-8"), _normes.inventory_norms())
    result["source_file"] = path.name
    result["root"] = document_root()
    result["root_note"] = "Racine de l'installation en entreprise. Les PDF ne sont pas lus sur le poste de développement."
    return result


@router.post("/normes/familles/depuis-inventaire")
def apply_inventory_families():
    """Enregistre les familles des correspondances certaines. N'associe aucun document."""
    from app.services.norme_document_inventory import preview_inventory

    path = PROJECT_ROOT / "storage" / "qualite" / "normes-import" / "adresse-20261020-110601.txt"
    if not path.is_file():
        raise HTTPException(404, "Inventaire de chemins introuvable.")
    preview = preview_inventory(path.read_text(encoding="utf-8"), _normes.inventory_norms())
    applied = _normes.apply_inventory_families(preview["familles_proposees"])
    applied["documents_enregistres"] = 0
    return applied


@router.post("/normes/documents/depuis-inventaire")
def apply_inventory_documents():
    """Enregistre les chemins certains, sans ouvrir les PDF et sans les marquer vérifiés."""
    from app.services.norme_document_inventory import preview_inventory

    path = PROJECT_ROOT / "storage" / "qualite" / "normes-import" / "adresse-20261020-110601.txt"
    if not path.is_file():
        raise HTTPException(404, "Inventaire de chemins introuvable.")
    preview = preview_inventory(path.read_text(encoding="utf-8"), _normes.inventory_norms())
    certain = [
        item for item in preview["groups"]["certaine"]
        if item.get("reason") == "code_univoque" and item.get("document_kind") != "extrait" and item.get("norme_id")
    ]
    applied = _normes.apply_inventory_documents(certain)
    applied["preview_certaine"] = preview["counts"]["certaine"]
    applied["laisses_de_cote"] = preview["counts"]["a_confirmer"] + preview["counts"]["non_identifie"]
    return applied


@router.get("/normes/conformite")
def norme_conformity():
    """Tableau de conformité. Ne modifie ni les formules ni les essais existants."""
    return _normes.conformity()


@router.put("/normes/essais/{application_id}", response_model=EssaiApplicationResponseSchema)
def update_norme_essai_application(application_id: int, data: EssaiApplicationUpdateSchema):
    row = _norme_or_400(lambda: _normes.update_essai_application(application_id, data))
    if not row:
        raise HTTPException(404, "Application d'essai non trouvée")
    return EssaiApplicationResponseSchema(**row)


NORME_EXCEL_EXTENSIONS = {".xlsx", ".xlsm"}
NORME_EXCEL_SIZE_LIMIT = 20 * 1024 * 1024


@router.post("/normes/import-excel/preview")
async def preview_norme_excel(file: UploadFile = File(...)):
    """Reçoit l'Excel envoyé depuis un autre poste. N'écrit aucune norme."""
    original_name = Path(file.filename or "normes.xlsx").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in NORME_EXCEL_EXTENSIONS:
        raise HTTPException(400, "Format non supporté. Envoyez un fichier .xlsx.")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Fichier vide.")
    if len(content) > NORME_EXCEL_SIZE_LIMIT:
        raise HTTPException(400, "Fichier trop volumineux (max 20 Mo).")
    try:
        return store_norme_workbook(content, original_name, PROJECT_ROOT / "storage")
    except Exception as exc:
        raise HTTPException(400, "Le fichier Excel n'a pas pu être lu.") from exc


NORME_ADDRESS_EXTENSIONS = {".txt", ".csv", ".md", ".log", ".text"}
NORME_ADDRESS_SIZE_LIMIT = 2 * 1024 * 1024


@router.post("/normes/import-adresse")
async def receive_norme_address(file: UploadFile = File(...)):
    """Reçoit un fichier texte avec l'adresse des normes. N'écrit aucune norme."""
    original_name = Path(file.filename or "adresse.txt").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in NORME_ADDRESS_EXTENSIONS:
        raise HTTPException(400, "Format non supporté. Envoyez un fichier texte (.txt).")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Fichier vide.")
    if len(content) > NORME_ADDRESS_SIZE_LIMIT:
        raise HTTPException(400, "Fichier trop volumineux (max 2 Mo).")
    return store_norme_address_file(content, original_name, PROJECT_ROOT / "storage")


@router.post("/normes/import-excel/plan")
async def plan_norme_excel(file: UploadFile = File(...)):
    """Prévisualise l'import. N'écrit aucune norme."""
    original_name = Path(file.filename or "normes.xlsx").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in NORME_EXCEL_EXTENSIONS:
        raise HTTPException(400, "Format non supporté. Envoyez un fichier .xlsx.")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Fichier vide.")
    if len(content) > NORME_EXCEL_SIZE_LIMIT:
        raise HTTPException(400, "Fichier trop volumineux (max 20 Mo).")
    from app.core.database import connect_domain, get_db_path

    try:
        with connect_domain("core") as connection:
            return plan_norme_workbook(content, connection, source_name=original_name)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, "Le fichier Excel n'a pas pu être lu.") from exc


@router.get("/normes/dossier", response_model=NormesDossierSchema)
def norme_dossier():
    from app.services.norme_document_inventory import document_root

    root = document_root()
    return NormesDossierSchema(configured=bool(root), root=root)


def _norme_admin_actor(current: dict) -> str:
    resolved = authorizations_for_user(current)
    if not cell_allowed(resolved, "qualite", "validate"):
        raise HTTPException(403, "Un responsable habilité doit effectuer cette opération.")
    actor = str((current or {}).get("sub") or "").strip()
    if not actor:
        raise HTTPException(401, "Identité authentifiée obligatoire.")
    return actor


def _association_conn():
    from app.core.database import connect_domain

    return connect_domain("core")


class MethodologyAssociationWrite(BaseModel):
    principal_norme_id: Optional[int] = None
    complementary_norme_ids: list[int] = []
    procedure_ids: list[int] = []
    justification: str


class ReferenceRegularisationWrite(BaseModel):
    norme_id: int
    edition_id: int
    justification: str


class ReferenceModificationWrite(BaseModel):
    principal_norme_id: int
    principal_edition_id: int
    complementary: list[dict] = []
    procedures: list[dict] = []
    justification: str


@router.get("/normes/methodologies")
def list_methodology_associations():
    from app.services.norme_associations import list_configurations

    with _association_conn() as conn:
        return list_configurations(conn)


@router.get("/normes/methodologies/{essai_code}")
def get_methodology_association(essai_code: str):
    from app.services.norme_associations import NormeAssociationError, configuration

    try:
        with _association_conn() as conn:
            return configuration(conn, essai_code)
    except NormeAssociationError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.put("/normes/methodologies/{essai_code}")
def put_methodology_association(essai_code: str, data: MethodologyAssociationWrite, current=Depends(get_current_user)):
    from app.services.norme_associations import NormeAssociationError, replace_configuration

    actor = _norme_admin_actor(current)
    try:
        with _association_conn() as conn:
            payload = replace_configuration(
                conn,
                essai_code,
                principal_norme_id=data.principal_norme_id,
                complementary_norme_ids=data.complementary_norme_ids,
                procedure_ids=data.procedure_ids,
                actor=actor,
                justification=data.justification,
            )
            conn.commit()
            return payload
    except NormeAssociationError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/normes/{uid}/associations")
def get_norme_associations(uid: int):
    from app.services.norme_associations import associations_for_norme

    with _association_conn() as conn:
        return associations_for_norme(conn, uid)


@router.get("/references/{subject_kind}/{subject_id}")
def get_subject_references(subject_kind: str, subject_id: int):
    from app.services.norme_associations import NormeAssociationError, read_subject_references

    try:
        with _association_conn() as conn:
            return read_subject_references(conn, subject_kind, subject_id)
    except NormeAssociationError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/references/{subject_kind}/{subject_id}/validation")
def get_subject_validation(subject_kind: str, subject_id: int):
    from app.services.norme_associations import NormeAssociationError, validation_status

    try:
        with _association_conn() as conn:
            return validation_status(conn, subject_kind, subject_id)
    except NormeAssociationError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/references/{subject_kind}/{subject_id}/regularisation")
def regularize_subject_references(
    subject_kind: str,
    subject_id: int,
    data: ReferenceRegularisationWrite,
    current=Depends(get_current_user),
):
    from app.services.norme_associations import NormeAssociationError, regularize_subject

    actor = _norme_admin_actor(current)
    try:
        with _association_conn() as conn:
            payload = regularize_subject(
                conn,
                subject_kind,
                subject_id,
                norme_id=data.norme_id,
                edition_id=data.edition_id,
                actor=actor,
                justification=data.justification,
            )
            conn.commit()
            return payload
    except NormeAssociationError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/references/{subject_kind}/{subject_id}/modification")
def modify_subject_references_route(
    subject_kind: str,
    subject_id: int,
    data: ReferenceModificationWrite,
    current=Depends(get_current_user),
):
    from app.services.norme_associations import NormeAssociationError, modify_subject_references

    actor = _norme_admin_actor(current)
    try:
        with _association_conn() as conn:
            payload = modify_subject_references(
                conn,
                subject_kind,
                subject_id,
                principal_norme_id=data.principal_norme_id,
                principal_edition_id=data.principal_edition_id,
                complementary=data.complementary,
                procedures=data.procedures,
                actor=actor,
                justification=data.justification,
            )
            conn.commit()
            return payload
    except NormeAssociationError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/normes/{uid}", response_model=NormeResponseSchema)
def get_norme(uid: int):
    row = _normes.get(uid)
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**row)


@router.post("/normes", response_model=NormeResponseSchema, status_code=201)
def create_norme(data: NormeCreateSchema):
    return NormeResponseSchema(**_normes.create(data))


@router.put("/normes/{uid}/familles", response_model=NormeResponseSchema)
def assign_norme_familles(uid: int, data: FamilleAssignSchema):
    row = _norme_or_400(lambda: _normes.set_familles(uid, data.codes))
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**row)


@router.put("/normes/{uid}/edition-reference", response_model=NormeResponseSchema)
def set_norme_reference_edition(uid: int, data: ReferenceEditionSchema):
    row = _norme_or_400(lambda: _normes.set_reference_edition(uid, data.edition_id))
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**row)


@router.post("/normes/{uid}/verifications", response_model=NormeResponseSchema)
def record_norme_verification(uid: int, data: VerificationWriteSchema, current=Depends(get_current_user)):
    actor = str((current or {}).get("sub") or "").strip()
    row = _norme_or_400(lambda: _normes.record_verification(uid, data, actor=actor))
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**row)


@router.post("/normes/{uid}/edition-reference/decision", response_model=NormeResponseSchema)
def decide_norme_reference_edition(uid: int, data: ReferenceDecisionSchema):
    row = _norme_or_400(lambda: _normes.decide_reference_edition(
        uid, data.edition_id, data.decided_by, data.observations, data.decided_at,
    ))
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**row)


@router.put("/normes/{uid}", response_model=NormeResponseSchema)
def update_norme(uid: int, data: NormeUpdateSchema):
    row = _normes.update(uid, data)
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**row)


@router.get("/normes/{uid}/editions", response_model=list[EditionResponseSchema])
def list_norme_editions(uid: int):
    row = _normes.get(uid)
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return [EditionResponseSchema(**edition) for edition in row["editions"]]


@router.post("/normes/{uid}/editions", response_model=EditionResponseSchema, status_code=201)
def create_norme_edition(uid: int, data: EditionWriteSchema):
    row = _norme_or_400(lambda: _normes.create_edition(uid, data))
    if not row:
        raise HTTPException(404, "Norme non trouvée")
    return EditionResponseSchema(**row)


@router.put("/normes/{uid}/editions/{edition_id}", response_model=EditionResponseSchema)
def update_norme_edition(uid: int, edition_id: int, data: EditionUpdateSchema):
    row = _norme_or_400(lambda: _normes.update_edition(uid, edition_id, data))
    if not row:
        raise HTTPException(404, "Édition non trouvée")
    return EditionResponseSchema(**row)


@router.post("/normes/{uid}/aliases", response_model=NormeResponseSchema, status_code=201)
def create_norme_alias(uid: int, data: AliasCreateSchema):
    created = _norme_or_400(lambda: _normes.create_alias(uid, data))
    if not created:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**_normes.get(uid))


@router.delete("/normes/{uid}/aliases/{alias_id}", status_code=204)
def delete_norme_alias(uid: int, alias_id: int):
    if not _normes.delete_alias(uid, alias_id):
        raise HTTPException(404, "Référence alternative non trouvée")


@router.delete("/normes/{uid}", status_code=204)
def delete_norme(uid: int):
    if not _normes.delete(uid):
        raise HTTPException(404, "Norme non trouvée")


@router.put("/normes/{uid}/statut", response_model=NormeResponseSchema)
def set_norme_manual_status(uid: int, data: ManualNormeStatusSchema):
    updated = _norme_or_400(lambda: _normes.set_manual_status(uid, data.official_status))
    if not updated:
        raise HTTPException(404, "Norme non trouvée")
    return NormeResponseSchema(**updated)


@router.put("/normes/{uid}/documents/{document_id}/statut", response_model=DocumentResponseSchema)
def set_norme_document_status(uid: int, document_id: int, data: DocumentStatusSchema):
    updated = _norme_or_400(lambda: _normes.set_document_status(uid, document_id, data.verification_status))
    if not updated:
        raise HTTPException(404, "Document non trouvé")
    return DocumentResponseSchema(**updated)


@router.post("/normes/{uid}/documents/depot", response_model=DocumentResponseSchema, status_code=201)
async def deposit_norme_document(
    uid: int,
    file: UploadFile = File(...),
    edition_id: Optional[int] = Form(None),
):
    content = await file.read()
    created = _norme_or_400(
        lambda: _normes.deposit_pdf(uid, content, file.filename or "document.pdf", edition_id)
    )
    if not created:
        raise HTTPException(404, "Norme non trouvée")
    return DocumentResponseSchema(**created)


@router.delete("/normes/{uid}/documents/{document_id}", status_code=204)
def delete_norme_document(uid: int, document_id: int):
    if not _normes.delete_document(uid, document_id):
        raise HTTPException(404, "Document non trouvé")


@router.get("/normes/{uid}/documents/{document_id}/fichier")
def read_norme_document_file(
    uid: int,
    document_id: int,
    telechargement: bool = Query(False),
):
    opened = _norme_or_400(lambda: _normes.open_deposited_file(uid, document_id))
    if not opened:
        raise HTTPException(404, "Document non trouvé")
    path, document = opened
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=document.get("file_name") or "norme.pdf",
        content_disposition_type="attachment" if telechargement else "inline",
    )


@router.post("/normes/{uid}/documents/chemin", response_model=DocumentResponseSchema, status_code=201)
def register_norme_document_path(uid: int, data: DocumentPathSchema):
    created = _norme_or_400(
        lambda: _normes.register_document_path(uid, data.raw_path, data.edition_id, data.root)
    )
    if not created:
        raise HTTPException(404, "Norme non trouvée")
    return DocumentResponseSchema(**created)


@router.post("/normes/{uid}/documents", response_model=DocumentResponseSchema, status_code=201)
def create_norme_document(uid: int, data: DocumentCreateSchema):
    created = _norme_or_400(lambda: _normes.create_document(uid, data.label, data.edition_id, data.location))
    if not created:
        raise HTTPException(404, "Norme non trouvée")
    return DocumentResponseSchema(**created)


@router.put("/normes/{uid}/documents/{document_id}", response_model=DocumentResponseSchema)
def update_norme_document(uid: int, document_id: int, data: DocumentUpdateSchema):
    fields = data.model_dump(exclude_unset=True)
    updated = _normes.update_document_location(
        uid,
        document_id,
        fields.get("location"),
        fields.get("label"),
    )
    if not updated:
        raise HTTPException(404, "Document non trouvé")
    return DocumentResponseSchema(**updated)


# ── Non-conformités ───────────────────────────────────────────────────────────
@router.get("/nc", response_model=list[NcResponseSchema])
def list_nc(
    search:      Optional[str] = Query(None),
    status:      Optional[str] = Query(None),
    severity:    Optional[str] = Query(None),
    source_type: Optional[str] = Query(None),
):
    return [NcResponseSchema(**_to_dict(r)) for r in _nc.all(search, status, severity, source_type)]


@router.get("/nc/{uid}", response_model=NcResponseSchema)
def get_nc(uid: int):
    r = _nc.get(uid)
    if not r: raise HTTPException(404)
    return NcResponseSchema(**_to_dict(r))


@router.post("/nc", response_model=NcResponseSchema, status_code=201)
def create_nc(data: NcCreateSchema):
    return NcResponseSchema(**_to_dict(_nc.create(data)))


@router.put("/nc/{uid}", response_model=NcResponseSchema)
def update_nc(uid: int, data: NcUpdateSchema):
    r = _nc.update(uid, data)
    if not r: raise HTTPException(404)
    return NcResponseSchema(**_to_dict(r))


@router.delete("/nc/{uid}", status_code=204)
def delete_nc(uid: int):
    _nc.delete(uid)


def _naive_import_stamp(value: Any) -> datetime | None:
    """Horodatage naïf déjà exprimé en heure locale du laboratoire."""
    if isinstance(value, datetime):
        stamp = value
    else:
        text = str(value or "").strip()
        if not text:
            return None
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
    return stamp.replace(microsecond=0)


def _last_applied_fnc_import(conn) -> str | None:
    """Dernière importation Excel appliquée. Une prévisualisation n'est pas retenue."""
    run_row = conn.execute(
        """
        SELECT updated_at
        FROM qsse_import_runs
        WHERE status = 'done' AND updated_at <> ''
        ORDER BY updated_at DESC
        LIMIT 1
        """
    ).fetchone()
    batch_row = conn.execute(
        """
        SELECT applied_at
        FROM qsse_import_batch
        WHERE status = 'applied' AND applied_at IS NOT NULL
        ORDER BY applied_at DESC
        LIMIT 1
        """
    ).fetchone()
    stamps = []
    if run_row and run_row["updated_at"]:
        parsed = _naive_import_stamp(run_row["updated_at"])
        if parsed is not None:
            stamps.append(parsed)
    if batch_row and batch_row["applied_at"]:
        parsed = _naive_import_stamp(batch_row["applied_at"])
        if parsed is not None:
            stamps.append(parsed)
    if not stamps:
        return None
    latest = max(stamps)
    return f"Dernière importation FNC : {latest:%d/%m/%Y} à {latest:%H}h{latest:%M}"


# ── QSSE / FNC ───────────────────────────────────────────────────────────────
@router.get("/qsse/overview")
def qsse_overview(year: Optional[int] = Query(None)):
    where_clauses = ["1 = 1"]
    params: list[Any] = []

    if year is not None:
        where_clauses.append("source_year = ?")
        params.append(int(year))

    where_sql = " AND ".join(where_clauses)

    with connect_qsse_db() as conn:
        totals = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_records,
                SUM(CASE WHEN record_kind = 'event' THEN 1 ELSE 0 END) AS event_records,
                SUM(CASE WHEN record_kind = 'indicator' THEN 1 ELSE 0 END) AS indicator_records,
                SUM(CASE WHEN source_year = 2025 THEN 1 ELSE 0 END) AS records_2025,
                SUM(CASE WHEN source_year = 2026 THEN 1 ELSE 0 END) AS records_2026
            FROM qsse_records
            WHERE {where_sql}
            """,
            params,
        ).fetchone()

        registers = conn.execute(
            f"""
            SELECT register_code, COUNT(*) AS row_count
            FROM qsse_records
            WHERE {where_sql}
            GROUP BY register_code
            ORDER BY row_count DESC, register_code ASC
            """,
            params,
        ).fetchall()

        years = conn.execute(
            """
            SELECT source_year, COUNT(*) AS row_count
            FROM qsse_records
            GROUP BY source_year
            ORDER BY source_year ASC
            """
        ).fetchall()

        latest_live_run = conn.execute(
            """
            SELECT id, source_file, source_year, source_mode, sheet_count, row_count, inserted_count, skipped_count, status, updated_at
            FROM qsse_import_runs
            WHERE source_mode = 'live'
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()

        latest_run = conn.execute(
            """
            SELECT id, source_file, source_year, source_mode, sheet_count, row_count, inserted_count, skipped_count, status, updated_at
            FROM qsse_import_runs
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()

        last_applied_fnc_import = _last_applied_fnc_import(conn)

    return {
        "filters": {"year": year},
        "totals": {
            "total_records": int((totals["total_records"] if totals else 0) or 0),
            "event_records": int((totals["event_records"] if totals else 0) or 0),
            "indicator_records": int((totals["indicator_records"] if totals else 0) or 0),
            "records_2025": int((totals["records_2025"] if totals else 0) or 0),
            "records_2026": int((totals["records_2026"] if totals else 0) or 0),
        },
        "registers": [{"register_code": row["register_code"], "row_count": int(row["row_count"] or 0)} for row in registers],
        "years": [{"source_year": int(row["source_year"]), "row_count": int(row["row_count"] or 0)} for row in years],
        "latest_live_run": dict(latest_live_run) if latest_live_run else None,
        "latest_run": dict(latest_run) if latest_run else None,
        "last_applied_fnc_import": last_applied_fnc_import,
    }


@router.get("/qsse/records")
def qsse_records(
    year: Optional[int] = Query(None),
    include_backlog: bool = Query(True),
    register_code: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=5000),
):
    where_clauses = ["1 = 1"]
    params: list[Any] = []

    if year is not None:
        where_clauses.append("r.source_year = ?")
        params.append(int(year))

    normalized_register = (register_code or "").strip().upper()
    if normalized_register and normalized_register != "ALL":
        where_clauses.append("r.register_code = ?")
        params.append(normalized_register)

    with connect_qsse_db() as conn:
        ready = effective_view_ready(conn)
        source = event_from_clause(ready)
        title = display_expr(ready, "title")
        site = display_expr(ready, "site")
        agency = display_expr(ready, "agency")
        normalized_search = (search or "").strip().lower()
        if normalized_search:
            where_clauses.append(
                f"LOWER(COALESCE({title}, '') || ' ' || COALESCE(r.description, '') || ' ' || COALESCE({site}, '') || ' ' || COALESCE({agency}, '')) LIKE ?"
            )
            params.append(f"%{normalized_search}%")
        where_sql = " AND ".join(where_clauses)
        stat_ready = ready and statistical_year_ready(conn)
        stat_select = "i.statistical_year AS statistical_year" if stat_ready else "NULL::integer AS statistical_year"
        stat_join = f" {identity_year_join()}" if stat_ready else ""
        shown = {
            "agency": agency,
            "person": display_expr(ready, "person"),
            "site": site,
            "theme": display_expr(ready, "theme"),
            "title": title,
            "cause": display_expr(ready, "cause"),
            "treatment": display_expr(ready, "treatment"),
            "pilot": display_expr(ready, "pilot"),
            "status": display_expr(ready, "status"),
            "severity": display_expr(ready, "severity"),
            "date_event": display_expr(ready, "date_event"),
            "date_closed": display_expr(ready, "date_closed"),
            "date_saisie": display_expr(ready, "date_saisie"),
            "amount_value": display_expr(ready, "amount_value"),
            "document_reference": display_expr(ready, "document_reference"),
        }
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM {source} WHERE {where_sql}",
            params,
        ).fetchone()["n"]

        rows = conn.execute(
            f"""
            SELECT
                r.id,
                r.source_file,
                r.source_year,
                r.source_mode,
                r.sheet_name,
                r.sheet_kind,
                r.row_index,
                r.register_code,
                r.record_kind,
                {shown["agency"]} AS agency,
                r.entity,
                {shown["person"]} AS person,
                {shown["site"]} AS site,
                {shown["theme"]} AS theme,
                {shown["title"]} AS title,
                r.description,
                {shown["cause"]} AS cause,
                {shown["treatment"]} AS treatment,
                r.corrective_action,
                r.action_label,
                {shown["pilot"]} AS pilot,
                {shown["status"]} AS status,
                {shown["severity"]} AS severity,
                {shown["date_event"]} AS date_event,
                {shown["date_closed"]} AS date_closed,
                {shown["date_saisie"]} AS date_saisie,
                {shown["amount_value"]} AS amount_value,
                {shown["document_reference"]} AS document_reference,
                {stat_select},
                (
                    SELECT COUNT(*)
                    FROM qsse_documents doc
                    WHERE doc.qsse_record_id = r.id
                ) AS attachment_count,
                r.metrics_json,
                r.updated_at
            FROM {source}{stat_join}
            WHERE {where_sql}
            ORDER BY r.source_year DESC, COALESCE({shown["date_event"]}, '') DESC, r.id DESC
            LIMIT ?
            """,
            [*params, int(limit)],
        ).fetchall()

    return {
        "total": int(total or 0),
        "limit": int(limit),
        "items": [dict(row) for row in rows],
    }


class StatisticalAttachmentSchema(BaseModel):
    record_ids: list[int]
    statistical_year: int
    justification: str


@router.post("/qsse/statistical-attachments")
def create_statistical_attachments(
    data: StatisticalAttachmentSchema,
    authorization: Optional[str] = Header(None),
):
    author = _optional_validator(authorization)
    if not author:
        raise HTTPException(status_code=400, detail="L'auteur est absent.")
    try:
        with connect_qsse_db() as conn:
            return attach_statistical_year(
                conn,
                data.record_ids,
                data.statistical_year,
                author=author,
                justification=data.justification,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/qsse/records/{record_id}/documents")
def qsse_record_documents(record_id: int):
    with connect_qsse_db() as conn:
        record = _qsse_record_row(conn, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Enregistrement QSSE introuvable.")

        rows = conn.execute(
            """
            SELECT id, stored_name, original_name, content_type, file_size, created_at
            FROM qsse_documents
            WHERE qsse_record_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (int(record_id),),
        ).fetchall()

    return {
        "record_id": int(record_id),
        "documents": [_serialize_qsse_document(record_id, row) for row in rows],
    }


@router.get("/qsse/records/{record_id}/corrections")
def qsse_record_corrections(record_id: int):
    """Lecture seule des corrections locales. N'écrit rien et ne lance pas de synchronisation."""
    with connect_qsse_db() as conn:
        record = _qsse_record_row(conn, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Enregistrement QSSE introuvable.")
        table = conn.execute("SELECT to_regclass('qsse.qsse_field_override')").fetchone()
        if not table or not table[0]:
            return {
                "record_id": int(record_id),
                "identity_ready": False,
                "stable_key": "",
                "corrections": [],
            }
        identity_id = record_identity_id(conn, int(record_id))
        if identity_id is None:
            return {
                "record_id": int(record_id),
                "identity_ready": True,
                "stable_key": "",
                "corrections": [],
            }
        identity = conn.execute(
            "SELECT stable_key FROM qsse_fnc_identity WHERE id = ?",
            (identity_id,),
        ).fetchone()
        rows = conn.execute(
            """
            SELECT field_name, value_text, excel_value_at_edit, pending_excel_value, has_excel_conflict
            FROM qsse_field_override
            WHERE identity_id = ?
            ORDER BY field_name
            """,
            (identity_id,),
        ).fetchall()
    return {
        "record_id": int(record_id),
        "identity_ready": True,
        "stable_key": "" if identity is None or identity["stable_key"] is None else str(identity["stable_key"]),
        "corrections": [
            {
                "field": row["field_name"],
                "local_value": "" if row["value_text"] is None else str(row["value_text"]),
                "excel_value_at_edit": "" if row["excel_value_at_edit"] is None else str(row["excel_value_at_edit"]),
                "excel_value": "" if row["pending_excel_value"] is None else str(row["pending_excel_value"]),
                "conflict": bool(row["has_excel_conflict"]),
            }
            for row in rows
        ],
    }


@router.patch("/qsse/records/{record_id}")
def update_qsse_record_cell(record_id: int, data: QsseRecordCellUpdateSchema):
    mode = str(data.mode or "column").strip().lower()
    field = str(data.field or "").strip()
    if not field:
        raise HTTPException(status_code=400, detail="Champ QSSE invalide.")

    with connect_qsse_db() as conn:
        record = conn.execute(
            """
            SELECT id, record_kind, register_code, metrics_json
            FROM qsse_records
            WHERE id = ?
            """,
            (int(record_id),),
        ).fetchone()
        if record is None:
            raise HTTPException(status_code=404, detail="Enregistrement QSSE introuvable.")

        if mode == "column":
            if field not in QSSE_EDITABLE_COLUMN_FIELDS:
                raise HTTPException(status_code=400, detail="Champ QSSE non modifiable dans la table.")

            if field == "amount_value":
                numeric_value = _qsse_number_value(data.value)
                amount_text = "" if numeric_value is None else str(numeric_value)
                if not write_field_override(conn, int(record_id), field, amount_text):
                    conn.execute(
                        """
                        UPDATE qsse_records
                        SET amount_value = ?, amount_text = ?, updated_at = datetime('now')
                        WHERE id = ?
                        """,
                        (numeric_value, amount_text, int(record_id)),
                    )
            else:
                text_value = _qsse_text_value(data.value)
                if not write_field_override(conn, int(record_id), field, text_value):
                    conn.execute(
                        f"UPDATE qsse_records SET {field} = ?, updated_at = datetime('now') WHERE id = ?",
                        (text_value, int(record_id)),
                    )

        elif mode == "metric":
            metric_key = field.lower()
            if not metric_key or len(metric_key) > 120:
                raise HTTPException(status_code=400, detail="Clé métrique QSSE invalide.")

            aliases = [str(alias or "").strip().lower() for alias in (data.aliases or [])]
            aliases = [alias for alias in aliases if alias and len(alias) <= 120]
            if metric_key not in aliases:
                aliases.append(metric_key)

            metrics = _qsse_json_object(record["metrics_json"])
            for alias in aliases:
                metrics.pop(alias, None)

            metric_value = _qsse_text_value(data.value)
            if metric_value:
                metrics[metric_key] = metric_value

            conn.execute(
                """
                UPDATE qsse_records
                SET metrics_json = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (json.dumps(metrics, ensure_ascii=False), int(record_id)),
            )
        else:
            raise HTTPException(status_code=400, detail="Mode de mise à jour QSSE invalide.")

        conn.execute(
            """
            UPDATE qsse_rex_drafts
            SET status = 'stale', updated_at = datetime('now')
            WHERE qsse_record_id = ?
            """,
            (int(record_id),),
        )

        updated = conn.execute(
            """
            SELECT id, updated_at
            FROM qsse_records
            WHERE id = ?
            """,
            (int(record_id),),
        ).fetchone()

    return {
        "ok": True,
        "record_id": int(record_id),
        "mode": mode,
        "field": field,
        "updated_at": updated["updated_at"] if updated else "",
    }


@router.post("/qsse/records/{record_id}/documents")
async def upload_qsse_record_document(record_id: int, file: UploadFile = File(...)):
    original_name = Path(file.filename or "document").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in QSSE_ATTACHMENT_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Format non supporté. Utilisez uniquement un PDF.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide.")
    if len(content) > QSSE_ATTACHMENT_SIZE_LIMIT:
        raise HTTPException(status_code=400, detail="Fichier trop volumineux (max 25 Mo).")

    with connect_qsse_db() as conn:
        record = _qsse_record_row(conn, record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Enregistrement QSSE introuvable.")
        if str(record["record_kind"] or "").lower() != "event" or str(record["register_code"] or "").upper() not in QSSE_ATTACHMENT_REGISTER_CODES:
            raise HTTPException(status_code=400, detail="Les annexes QSSE sont activées pour les enregistrements FNC, PASD, BP et FAE.")

        target_dir = QSSE_ATTACHMENTS_ROOT / str(int(record_id))
        target_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{secrets.token_hex(12)}{suffix}"
        target_path = target_dir / stored_name
        target_path.write_bytes(content)

        try:
            cursor = conn.execute(
                """
                INSERT INTO qsse_documents (
                    qsse_record_id,
                    stored_name,
                    original_name,
                    content_type,
                    file_size
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    int(record_id),
                    stored_name,
                    original_name,
                    file.content_type or "application/octet-stream",
                    len(content),
                ),
            )
            row = conn.execute(
                """
                SELECT id, stored_name, original_name, content_type, file_size, created_at
                FROM qsse_documents
                WHERE id = ?
                """,
                (int(cursor.lastrowid),),
            ).fetchone()
        except Exception:
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            raise

    return {
        "ok": True,
        "record_id": int(record_id),
        "document": _serialize_qsse_document(record_id, row),
    }


@router.delete("/qsse/documents/{document_id}")
def delete_qsse_document(document_id: int):
    with connect_qsse_db() as conn:
        row = conn.execute(
            """
            SELECT id, qsse_record_id, stored_name
            FROM qsse_documents
            WHERE id = ?
            """,
            (int(document_id),),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Document QSSE introuvable.")

        target_path = QSSE_ATTACHMENTS_ROOT / str(int(row["qsse_record_id"])) / str(row["stored_name"] or "")
        conn.execute("DELETE FROM qsse_documents WHERE id = ?", (int(document_id),))

    if target_path.exists():
        target_path.unlink(missing_ok=True)

    return {
        "ok": True,
        "document_id": int(document_id),
        "record_id": int(row["qsse_record_id"]),
    }


@router.get("/qsse/fnc-analysis/presentations")
def list_qsse_fnc_analysis_presentations(year: Optional[int] = Query(None)):
    params: list[Any] = [QSSE_ANALYSIS_FNC_CODE]
    where_sql = "analysis_code = ?"
    if year is not None:
        where_sql += " AND source_year = ?"
        params.append(int(year))

    with connect_qsse_db() as conn:
        rows = conn.execute(
            f"""
            SELECT id, analysis_code, source_year, stored_name, original_name, content_type, file_size, created_at
            FROM qsse_analysis_documents
            WHERE {where_sql}
            ORDER BY source_year DESC, created_at DESC, id DESC
            """,
            params,
        ).fetchall()

    return {
        "analysis_code": QSSE_ANALYSIS_FNC_CODE,
        "year": int(year) if year is not None else None,
        "documents": [_serialize_qsse_analysis_document(row) for row in rows],
    }


@router.post("/qsse/fnc-analysis/presentations")
async def upload_qsse_fnc_analysis_presentation(
    file: UploadFile = File(...),
    year: Optional[int] = Query(None),
):
    original_name = Path(file.filename or "presentation.pptx").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in QSSE_ANALYSIS_PPTX_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Format non supporté. Utilisez un fichier PPTX.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide.")
    if len(content) > QSSE_ATTACHMENT_SIZE_LIMIT:
        raise HTTPException(status_code=400, detail="Fichier trop volumineux (max 25 Mo).")

    source_year = int(year or 0)
    target_dir = QSSE_ANALYSIS_ATTACHMENTS_ROOT / QSSE_ANALYSIS_FNC_CODE / str(source_year)
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{secrets.token_hex(12)}{suffix}"
    target_path = target_dir / stored_name
    target_path.write_bytes(content)

    with connect_qsse_db() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO qsse_analysis_documents (
                    analysis_code,
                    source_year,
                    stored_name,
                    original_name,
                    content_type,
                    file_size
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    QSSE_ANALYSIS_FNC_CODE,
                    source_year,
                    stored_name,
                    original_name,
                    file.content_type or "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    len(content),
                ),
            )
            row = conn.execute(
                """
                SELECT id, analysis_code, source_year, stored_name, original_name, content_type, file_size, created_at
                FROM qsse_analysis_documents
                WHERE id = ?
                """,
                (int(cursor.lastrowid),),
            ).fetchone()
        except Exception:
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            raise

    return {
        "ok": True,
        "analysis_code": QSSE_ANALYSIS_FNC_CODE,
        "document": _serialize_qsse_analysis_document(row),
    }


@router.delete("/qsse/fnc-analysis/presentations/{document_id}")
def delete_qsse_fnc_analysis_presentation(document_id: int):
    with connect_qsse_db() as conn:
        row = conn.execute(
            """
            SELECT id, analysis_code, source_year, stored_name
            FROM qsse_analysis_documents
            WHERE id = ?
            """,
            (int(document_id),),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Présentation FNC introuvable.")

        target_path = (
            QSSE_ANALYSIS_ATTACHMENTS_ROOT
            / str(row["analysis_code"] or QSSE_ANALYSIS_FNC_CODE)
            / str(int(row["source_year"] or 0))
            / str(row["stored_name"] or "")
        )
        conn.execute("DELETE FROM qsse_analysis_documents WHERE id = ?", (int(document_id),))

    if target_path.exists():
        target_path.unlink(missing_ok=True)

    return {
        "ok": True,
        "document_id": int(document_id),
    }


def _fnc_presentation_rows(conn, year: Optional[int]):
    ready = effective_view_ready(conn)
    source = event_from_clause(ready)
    title = display_expr(ready, "title")
    agency = display_expr(ready, "agency")
    status = display_expr(ready, "status")
    severity = display_expr(ready, "severity")
    amount = display_expr(ready, "amount_value")
    closed = display_expr(ready, "date_closed")
    event = display_expr(ready, "date_event")
    stat_ready = ready and statistical_year_ready(conn)
    if year is None:
        clause, params = "", ()
    elif stat_ready:
        clause, params = f"AND {exercise_year_expr(event)} = ?", (str(int(year)),)
    elif ready:
        clause, params = f"AND {fact_year_expr(event)} = ?", (str(int(year)),)
    else:
        clause, params = "AND r.source_year = ?", (int(year),)
    if stat_ready:
        source = f"{source} {identity_year_join()}"
        scope = f"r.register_code = 'FNC' AND r.record_kind = 'event' AND NOT ({casse_sheet_sql()})"
    else:
        scope = "r.register_code = 'FNC' AND r.record_kind = 'event'"
    return conn.execute(
        f"""
        SELECT r.id,
               {title} AS title,
               {agency} AS agency,
               {status} AS status,
               {severity} AS severity,
               {amount} AS amount_value,
               {closed} AS date_closed
        FROM {source}
        WHERE {scope} {clause}
        ORDER BY COALESCE({event}, '') DESC, r.id DESC
        """,
        params,
    ).fetchall()


@router.post("/qsse/fnc-analysis/presentations/generate")
def generate_qsse_fnc_analysis_presentation(
    year: Optional[int] = Query(None),
    template_mode: str = Query("exploitation"),
):
    source_year = int(year or 0)
    mode = str(template_mode or "exploitation").strip().lower()
    if mode not in QSSE_ANALYSIS_TEMPLATE_MODES:
        raise HTTPException(status_code=400, detail="Mode de template invalide. Utilisez codir ou exploitation.")

    with connect_qsse_db() as conn:
        rows = _fnc_presentation_rows(conn, year)

    if not rows:
        raise HTTPException(status_code=400, detail="Aucune FNC disponible pour générer la présentation.")

    content = _build_fnc_analysis_pptx(rows, year, mode)
    target_dir = QSSE_ANALYSIS_ATTACHMENTS_ROOT / QSSE_ANALYSIS_FNC_CODE / str(source_year)
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{secrets.token_hex(12)}.pptx"
    target_path = target_dir / stored_name
    target_path.write_bytes(content)

    original_name = (
        f"FNC_Analyse_{mode.upper()}_{source_year if source_year else 'ALL'}_{datetime.now().strftime('%Y%m%d_%H%M')}.pptx"
    )

    with connect_qsse_db() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO qsse_analysis_documents (
                    analysis_code,
                    source_year,
                    stored_name,
                    original_name,
                    content_type,
                    file_size
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    QSSE_ANALYSIS_FNC_CODE,
                    source_year,
                    stored_name,
                    original_name,
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    len(content),
                ),
            )
            row = conn.execute(
                """
                SELECT id, analysis_code, source_year, stored_name, original_name, content_type, file_size, created_at
                FROM qsse_analysis_documents
                WHERE id = ?
                """,
                (int(cursor.lastrowid),),
            ).fetchone()
        except Exception:
            if target_path.exists():
                target_path.unlink(missing_ok=True)
            raise

    return {
        "ok": True,
        "analysis_code": QSSE_ANALYSIS_FNC_CODE,
        "template_mode": mode,
        "document": _serialize_qsse_analysis_document(row),
    }


@router.get("/qsse/analysis-stats")
def qsse_analysis_stats(
    year: Optional[int] = Query(None),
    include_backlog: bool = Query(True),
    backlog_year: Optional[int] = Query(None),
):
    """Retorna statistiques QSSE avec données trimestrales et comparaison année N-1"""

    def get_date_year(date_str: Any) -> Optional[int]:
        raw = str(date_str or "").strip()
        if not raw or raw == "/":
            return None
        if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
            try:
                return int(raw[:4])
            except ValueError:
                return None
        if len(raw) == 10 and raw[2] == "/" and raw[5] == "/":
            try:
                return int(raw[6:10])
            except ValueError:
                return None
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).year
        except ValueError:
            return None
    
    def get_quarter_from_date(date_str: str) -> Optional[str]:
        """Retourne '2026-Q1' à partir d'une date ISO ou JJ/MM/AAAA. Une date illisible est ignorée."""
        raw = str(date_str or "").strip()
        if not raw or raw == "/":
            return None

        year_part: Optional[int] = None
        month: Optional[int] = None
        if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
            try:
                year_part = int(raw[:4])
                month = int(raw[5:7])
            except ValueError:
                return None
        elif len(raw) >= 8 and raw[2] == "/" and raw[5] == "/":
            try:
                month = int(raw[3:5])
                year_text = raw[6:10]
                if len(year_text) == 4 and year_text.isdigit():
                    year_part = int(year_text)
                elif len(raw) == 8 and raw[6:8].isdigit():
                    year_part = 2000 + int(raw[6:8])
                else:
                    return None
            except ValueError:
                return None
        else:
            try:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                return None
            year_part = parsed.year
            month = parsed.month

        if year_part is None or month is None or not 1 <= month <= 12:
            return None
        quarter = (month - 1) // 3 + 1
        return f"{year_part}-Q{quarter}"
    
    def fetch_year_data(
        conn,
        target_year: Optional[int],
        *,
        include_backlog_scope: bool,
        backlog_year_scope: Optional[int],
    ) -> dict:
        """Récupère toutes les données QSSE pour une année donnée"""
        reference_year = int(target_year or backlog_year_scope or datetime.now().year)
        ready = effective_view_ready(conn)
        source = event_from_clause(ready)
        date_event = display_expr(ready, "date_event")
        date_closed = display_expr(ready, "date_closed")
        agency = display_expr(ready, "agency")
        amount = display_expr(ready, "amount_value")
        stat_ready = ready and statistical_year_ready(conn)
        if target_year is None:
            yc = ""
            ya = []
        elif ready:
            yc = f"AND {fact_year_expr(date_event)} = ?"
            ya = [str(int(target_year))]
        else:
            yc = "AND r.source_year = ?"
            ya = [int(target_year)]
        if target_year is None:
            fnc_yc, fnc_ya = "", []
        elif stat_ready:
            fnc_yc = f"AND {exercise_year_expr(date_event)} = ?"
            fnc_ya = [str(int(target_year))]
        else:
            fnc_yc, fnc_ya = yc, ya
        fnc_source = f"{source} {identity_year_join()}" if stat_ready else source
        fnc_scope = (
            f"r.register_code = 'FNC' AND r.record_kind = 'event' AND NOT ({casse_sheet_sql()})"
            if stat_ready
            else "r.register_code = 'FNC' AND r.record_kind = 'event'"
        )
        stat_select = "i.statistical_year AS statistical_year" if stat_ready else "NULL::integer AS statistical_year"

        def is_backlog_record(row: Any) -> bool:
            if str(row["register_code"] or "").strip().upper() != "FNC":
                return False
            closed_year = get_date_year(row["date_closed"])
            if ready:
                return get_date_year(row["date_event"]) == reference_year and closed_year == reference_year - 1
            try:
                source_year = int(row["source_year"] or 0)
            except (TypeError, ValueError):
                return False
            return source_year == reference_year and closed_year == reference_year - 1

        # FNC with date_event for quarters
        fnc_rows = conn.execute(
            f"""
            SELECT r.id, {agency} AS agency, r.source_year, r.register_code,
                   {date_closed} AS date_closed, {amount} AS amount_value,
                   r.amount_text, {date_event} AS date_event,
                   {stat_select}
            FROM {fnc_source}
            WHERE {fnc_scope} {fnc_yc}
            ORDER BY r.id DESC
            """,
            fnc_ya,
        ).fetchall()
        if not include_backlog_scope:
            fnc_rows = [row for row in fnc_rows if not is_backlog_record(row)]
        fnc_total = len(fnc_rows)
        fnc_closed = sum(1 for r in fnc_rows if str(r["date_closed"] or "").strip())
        fnc_cost = sum(float(r["amount_value"] or 0.0) for r in fnc_rows)
        fnc_with_cost_analysis = sum(
            1
            for r in fnc_rows
            if r["amount_value"] is not None or (not ready and str(r["amount_text"] or "").strip())
        )
        fnc_without_cost_analysis = max(0, fnc_total - fnc_with_cost_analysis)
        fnc_by_ag: dict[str, dict] = {}
        fnc_by_quarter: Counter[str] = Counter()
        
        for r in fnc_rows:
            ag = str(r["agency"] or "").strip() or "—"
            d = fnc_by_ag.setdefault(ag, {"agency": ag, "total": 0, "closed": 0, "open": 0, "cost": 0.0})
            d["total"] += 1
            if str(r["date_closed"] or "").strip():
                d["closed"] += 1
            else:
                d["open"] += 1
            d["cost"] += float(r["amount_value"] or 0.0)
            retained = r["statistical_year"]
            fact_year = get_date_year(r["date_event"])
            if retained is not None and fact_year != int(retained):
                fnc_by_quarter["undetermined"] += 1
                continue
            de = str(r["date_event"] or "").strip()
            q = get_quarter_from_date(de)
            if q:
                fnc_by_quarter[q] += 1
        
        fnc_by_agency = sorted(fnc_by_ag.values(), key=lambda x: -x["total"])
        for item in fnc_by_agency:
            item["cost"] = int(round(item["cost"]))
        casse_total = 0
        if stat_ready:
            casse_rows = conn.execute(
                f"""
                SELECT COUNT(*) AS n
                FROM {source}
                WHERE r.register_code = 'FNC' AND r.record_kind = 'event'
                  AND {casse_sheet_sql()} {yc}
                """,
                ya,
            ).fetchone()
            casse_total = int(casse_rows["n"] or 0)

        # PASD
        pasd_rows = conn.execute(
            f"SELECT {agency} AS agency, {date_event} AS date_event FROM {source} WHERE r.register_code='PASD' AND r.record_kind='event' {yc}",
            ya,
        ).fetchall()
        pasd_ag: Counter[str] = Counter()
        pasd_month: Counter[str] = Counter()
        pasd_by_quarter: Counter[str] = Counter()
        
        for r in pasd_rows:
            pasd_ag[str(r["agency"] or "").strip() or "—"] += 1
            de = str(r["date_event"] or "").strip()
            if len(de) >= 7:
                pasd_month[de[:7]] += 1
            q = get_quarter_from_date(de)
            if q:
                pasd_by_quarter[q] += 1

        # AT
        at_rows = conn.execute(
            f"SELECT {agency} AS agency, {date_event} AS date_event FROM {source} WHERE r.register_code='AT' AND r.record_kind='event' {yc}",
            ya,
        ).fetchall()
        at_ag: Counter[str] = Counter()
        at_by_quarter: Counter[str] = Counter()
        
        for r in at_rows:
            at_ag[str(r["agency"] or "").strip() or "—"] += 1
            de = str(r["date_event"] or "").strip()
            q = get_quarter_from_date(de)
            if q:
                at_by_quarter[q] += 1

        # BP
        bp_rows = conn.execute(
            f"SELECT {agency} AS agency, {date_event} AS date_event FROM {source} WHERE r.register_code='BP' AND r.record_kind='event' {yc}",
            ya,
        ).fetchall()
        bp_ag: Counter[str] = Counter()
        bp_by_quarter: Counter[str] = Counter()
        
        for r in bp_rows:
            bp_ag[str(r["agency"] or "").strip() or "—"] += 1
            de = str(r["date_event"] or "").strip()
            q = get_quarter_from_date(de)
            if q:
                bp_by_quarter[q] += 1

        # FAE
        fae_rows = conn.execute(
            f"SELECT {agency} AS agency, {date_event} AS date_event FROM {source} WHERE r.register_code='FAE' AND r.record_kind='event' {yc}",
            ya,
        ).fetchall()
        fae_ag: Counter[str] = Counter()
        fae_by_quarter: Counter[str] = Counter()
        
        for r in fae_rows:
            fae_ag[str(r["agency"] or "").strip() or "—"] += 1
            de = str(r["date_event"] or "").strip()
            q = get_quarter_from_date(de)
            if q:
                fae_by_quarter[q] += 1

        # Combined per-agency table
        all_agencies = set(fnc_by_ag) | set(pasd_ag) | set(at_ag) | set(bp_ag) | set(fae_ag)
        fnc_map = {item["agency"]: item for item in fnc_by_agency}
        by_agency_all = sorted(
            [
                {
                    "agency": ag,
                    "fnc": fnc_map.get(ag, {}).get("total", 0),
                    "fnc_open": fnc_map.get(ag, {}).get("open", 0),
                    "pasd": pasd_ag.get(ag, 0),
                    "at": at_ag.get(ag, 0),
                    "bp": bp_ag.get(ag, 0),
                    "fae": fae_ag.get(ag, 0),
                }
                for ag in all_agencies
            ],
            key=lambda x: -(x["fnc"] + x["pasd"] + x["at"] + x["bp"] + x["fae"]),
        )

        return {
            "fnc": {
                "total": fnc_total,
                "closed": fnc_closed,
                "open": fnc_total - fnc_closed,
                "cost_total": int(round(fnc_cost)),
                "with_cost_analysis": int(fnc_with_cost_analysis),
                "without_cost_analysis": int(fnc_without_cost_analysis),
                "by_agency": fnc_by_agency,
                "by_quarter": [{"quarter": k, "total": v} for k, v in sorted(fnc_by_quarter.items())],
                "undetermined_quarter": int(fnc_by_quarter.get("undetermined", 0)),
            },
            "casses": {"total": int(casse_total)},
            "pasd": {
                "total": len(pasd_rows),
                "by_agency": [{"agency": k, "total": v} for k, v in pasd_ag.most_common()],
                "by_month": [{"month": k, "total": v} for k, v in sorted(pasd_month.items())],
                "by_quarter": [{"quarter": k, "total": v} for k, v in sorted(pasd_by_quarter.items())],
            },
            "at": {
                "total": len(at_rows),
                "by_agency": [{"agency": k, "total": v} for k, v in at_ag.most_common()],
                "by_quarter": [{"quarter": k, "total": v} for k, v in sorted(at_by_quarter.items())],
            },
            "bp": {
                "total": len(bp_rows),
                "by_agency": [{"agency": k, "total": v} for k, v in bp_ag.most_common()],
                "by_quarter": [{"quarter": k, "total": v} for k, v in sorted(bp_by_quarter.items())],
            },
            "fae": {
                "total": len(fae_rows),
                "by_agency": [{"agency": k, "total": v} for k, v in fae_ag.most_common()],
                "by_quarter": [{"quarter": k, "total": v} for k, v in sorted(fae_by_quarter.items())],
            },
            "by_agency_all": by_agency_all,
        }

    with connect_qsse_db() as conn:
        current_data = fetch_year_data(
            conn,
            year,
            include_backlog_scope=include_backlog,
            backlog_year_scope=backlog_year,
        )
        
        # Year-over-year: fetch previous year if current year is specified
        prev_year_data = None
        if year:
            prev_year_data = fetch_year_data(
                conn,
                year - 1,
                include_backlog_scope=include_backlog,
                backlog_year_scope=year - 1,
            )

    return {
        "year": year,
        **current_data,
        "year_over_year": {
            "previous_year": year - 1 if year else None,
            "fnc_total_prev": prev_year_data["fnc"]["total"] if prev_year_data else None,
            "pasd_total_prev": prev_year_data["pasd"]["total"] if prev_year_data else None,
            "at_total_prev": prev_year_data["at"]["total"] if prev_year_data else None,
            "bp_total_prev": prev_year_data["bp"]["total"] if prev_year_data else None,
            "fae_total_prev": prev_year_data["fae"]["total"] if prev_year_data else None,
        } if prev_year_data else None,
    }


@router.get("/qsse/records/{record_id}/rex-draft")
def qsse_record_rex_draft(record_id: int):
    try:
        draft = _qsse_rex.get_for_record(record_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "record_id": int(record_id),
        "draft": draft,
    }


@router.post("/qsse/records/{record_id}/rex-draft/generate")
def generate_qsse_record_rex_draft(record_id: int):
    try:
        draft = _qsse_rex.generate_for_record(record_id)
    except ValueError as exc:
        message = str(exc)
        status_code = 404 if "introuvable" in message.lower() else 400
        raise HTTPException(status_code=status_code, detail=message) from exc

    return {
        "ok": True,
        "record_id": int(record_id),
        "draft": draft,
    }


class RexCaseCreateSchema(BaseModel):
    record_ids: list[int]
    title: str = ""
    family: str = ""
    subfamily: str = ""
    nature: str = ""


class RexCaseMemberSchema(BaseModel):
    record_ids: list[int]


class RexCaseUpdateSchema(BaseModel):
    title: Optional[str] = None
    family: Optional[str] = None
    subfamily: Optional[str] = None
    nature: Optional[str] = None
    problem_description: Optional[str] = None
    common_cause: Optional[str] = None
    recurrence_notes: Optional[str] = None
    technical_consequences: Optional[str] = None
    financial_consequences: Optional[str] = None
    lessons: Optional[str] = None
    preventive_action: Optional[str] = None


class RexCaseStatusSchema(BaseModel):
    action: str


def _rex_author(authorization: Optional[str]) -> str:
    author = _optional_validator(authorization)
    if not author:
        raise HTTPException(status_code=400, detail="L'auteur du REX est absent.")
    return author


def _rex_call(action):
    try:
        with connect_qsse_db() as conn:
            return action(conn)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/qsse/rex/cases")
def list_rex_cases(
    library: bool = Query(False),
    status: str = Query(""),
    family: str = Query(""),
    search: str = Query(""),
):
    with connect_qsse_db() as conn:
        return rex_cases.list_cases(conn, library=library, status=status, family=family, search=search)


@router.get("/qsse/rex/sources")
def search_rex_sources(
    search: str = Query(""),
    limit: int = Query(30, ge=1, le=50),
    offset: int = Query(0, ge=0),
    ids: bool = Query(False),
):
    with connect_qsse_db() as conn:
        return rex_cases.search_sources(conn, search, limit, offset, ids_only=ids)


@router.get("/qsse/rex/recurrences")
def rex_recurrence_proposals():
    with connect_qsse_db() as conn:
        return rex_cases.recurrence_proposals(conn)


@router.get("/qsse/rex/cases/{case_id}")
def get_rex_case(case_id: int):
    return _rex_call(lambda conn: rex_cases.get_case(conn, case_id))


@router.post("/qsse/rex/cases")
def create_rex_case(
    data: RexCaseCreateSchema,
    authorization: Optional[str] = Header(None),
):
    author = _rex_author(authorization)
    return _rex_call(
        lambda conn: rex_cases.create_case(
            conn,
            data.record_ids,
            title=data.title,
            family=data.family,
            subfamily=data.subfamily,
            nature=data.nature,
            author=author,
        )
    )


@router.patch("/qsse/rex/cases/{case_id}")
def update_rex_case(
    case_id: int,
    data: RexCaseUpdateSchema,
    authorization: Optional[str] = Header(None),
):
    author = _rex_author(authorization)
    return _rex_call(lambda conn: rex_cases.update_case(conn, case_id, data.model_dump(exclude_unset=True), author=author))


@router.post("/qsse/rex/cases/{case_id}/members")
def add_rex_case_members(
    case_id: int,
    data: RexCaseMemberSchema,
    authorization: Optional[str] = Header(None),
):
    author = _rex_author(authorization)
    return _rex_call(lambda conn: rex_cases.add_members(conn, case_id, data.record_ids, author=author))


@router.delete("/qsse/rex/cases/{case_id}")
def delete_rex_case(
    case_id: int,
    authorization: Optional[str] = Header(None),
):
    author = _rex_author(authorization)
    return _rex_call(lambda conn: rex_cases.delete_case(conn, case_id, author=author))


@router.delete("/qsse/rex/cases/{case_id}/members/{identity_id}")
def remove_rex_case_member(
    case_id: int,
    identity_id: int,
    authorization: Optional[str] = Header(None),
):
    author = _rex_author(authorization)
    return _rex_call(lambda conn: rex_cases.remove_member(conn, case_id, identity_id, author=author))


@router.post("/qsse/rex/cases/{case_id}/status")
def change_rex_case_status(
    case_id: int,
    data: RexCaseStatusSchema,
    authorization: Optional[str] = Header(None),
):
    author = _rex_author(authorization)
    return _rex_call(lambda conn: rex_cases.change_status(conn, case_id, data.action, author=author))


def _safe_qsse_workbook_name(original_name: str) -> str:
    raw_name = Path(original_name or "").name.replace("\\", "_").replace("/", "_").strip()
    cleaned = []
    for char in raw_name:
        if char in '<>:"|?*' or ord(char) < 32:
            cleaned.append("_")
        else:
            cleaned.append(char)
    name = "".join(cleaned).strip(" .")
    suffix = Path(name).suffix.lower()
    stem = Path(name).stem.strip(" .")
    if not name or not stem or suffix not in QSSE_LIVE_WORKBOOK_EXTENSIONS or name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide. Utilisez un fichier XLSX.")
    return name


def _qsse_sync_error(exc: Exception) -> HTTPException:
    message = str(exc)
    status_code = 409 if isinstance(exc, ValueError) else 400
    return HTTPException(status_code=status_code, detail=message)


@router.get("/qsse/sync/capability")
def qsse_sync_capability():
    return _qsse_sync.capability()


@router.post("/qsse/sync/preview")
async def qsse_sync_preview(
    file: UploadFile = File(...),
    year: int = Query(...),
    scope: str = Query("fnc_register"),
):
    source_year = int(year)
    if scope not in _SCOPES:
        raise HTTPException(status_code=400, detail="Périmètre de synchronisation inconnu.")
    safe_name = _safe_qsse_workbook_name(file.filename or "")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide.")
    if len(content) > QSSE_LIVE_WORKBOOK_SIZE_LIMIT:
        raise HTTPException(status_code=400, detail="Fichier trop volumineux (max 40 Mo).")
    target = Path(tempfile.gettempdir()) / "ralab5-qsse-sync-upload" / safe_name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    try:
        return _qsse_sync.preview(target, source_year, scope=scope)
    except ValueError as exc:
        raise _qsse_sync_error(exc) from exc
    finally:
        if target.exists():
            target.unlink(missing_ok=True)


@router.get("/qsse/sync/batches/{batch_id}")
def qsse_sync_batch(batch_id: int):
    try:
        return _qsse_sync.get_batch(batch_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/qsse/sync/batches/{batch_id}/decisions")
def qsse_sync_decisions(batch_id: int, data: QsseSyncDecisionsSchema):
    try:
        return _qsse_sync.decide(batch_id, [item.model_dump() for item in data.decisions])
    except ValueError as exc:
        raise _qsse_sync_error(exc) from exc


@router.get("/qsse/sync/legacy-corrections")
def qsse_legacy_corrections():
    with connect_qsse_db() as conn:
        return inspect_legacy_corrections(conn)


@router.post("/qsse/sync/legacy-corrections")
def qsse_protect_legacy_corrections(data: QsseLegacyCorrectionsSchema):
    try:
        with connect_qsse_db() as conn:
            return protect_confirmed_corrections(
                conn,
                [item.model_dump() for item in data.confirmations],
            )
    except ValueError as exc:
        raise _qsse_sync_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/qsse/sync/batches/{batch_id}/apply")
def qsse_sync_apply(batch_id: int):
    try:
        report = _qsse_sync.apply(batch_id)
    except ValueError as exc:
        raise _qsse_sync_error(exc) from exc
    if report.get("status") != "applied" or int(report.get("ambiguous") or 0):
        raise HTTPException(status_code=409, detail="La synchronisation n'est pas terminée.")
    return report


@router.post("/qsse/refresh-live")
async def qsse_refresh_live(
    file: UploadFile = File(...),
    year: int = Query(...),
    replace_existing: bool = Query(True),
):
    source_year = int(year)
    if source_year < 2000 or source_year > 2100:
        raise HTTPException(status_code=400, detail="Année invalide.")

    with connect_qsse_db() as conn:
        if legacy_replace_blocked(conn):
            raise HTTPException(
                status_code=409,
                detail="Le réimport Excel est bloqué tant que le rapprochement sécurisé n'est pas en service.",
            )

    safe_name = _safe_qsse_workbook_name(file.filename or "")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide.")
    if len(content) > QSSE_LIVE_WORKBOOK_SIZE_LIMIT:
        raise HTTPException(status_code=400, detail="Fichier trop volumineux (max 40 Mo).")

    import os

    override = os.environ.get("RALAB_QSSE_STORAGE", "").strip()
    if os.environ.get("RALAB_DB_PURPOSE", "").strip().lower() == "test" and not override:
        raise HTTPException(status_code=409, detail="Le test QSSE exige un dossier temporaire.")
    workbook_root = Path(override) if override else QSSE_LIVE_WORKBOOK_ROOT
    target_dir = workbook_root / str(source_year)
    target_dir.mkdir(parents=True, exist_ok=True)
    workbook_path = target_dir / safe_name
    workbook_path.write_bytes(content)

    service = QsseImportService()
    try:
        result = service.import_sources(
            (
                WorkbookSource(
                    path=workbook_path,
                    source_year=source_year,
                    source_mode="live",
                ),
            ),
            replace_existing=replace_existing,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (InvalidFileException, zipfile.BadZipFile) as exc:
        raise HTTPException(status_code=400, detail="Fichier Excel illisible. Utilisez un XLSX valide.") from exc

    return {
        "message": f"QSSE {source_year} refreshed successfully.",
        "year": source_year,
        "source_file": safe_name,
        "replace_existing": bool(replace_existing),
        "result": result,
    }


# ── QSSE meetings (planning FNC / exploitation) ───────────────────────────────
@router.get("/qsse/meetings")
def list_qsse_meetings(
    year: Optional[int] = Query(None),
    meeting_type: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None, alias="from"),
    date_to: Optional[str] = Query(None, alias="to"),
):
    ensure_qsse_schema()
    clauses: list[str] = ["1=1"]
    params: list[Any] = []
    if year is not None:
        clauses.append("(source_year = ? OR substr(date_debut, 1, 4) = ?)")
        params.extend([int(year), str(int(year))])
    if meeting_type:
        clauses.append("meeting_type = ?")
        params.append(_normalize_qsse_meeting_type(meeting_type))
    if statut:
        clauses.append("statut = ?")
        params.append(_normalize_qsse_meeting_statut(statut))
    if date_from:
        clauses.append("date_debut >= ?")
        params.append(_parse_qsse_meeting_date(date_from, field_name="from"))
    if date_to:
        clauses.append("date_debut <= ?")
        params.append(_parse_qsse_meeting_date(date_to, field_name="to"))

    where_sql = " AND ".join(clauses)
    with connect_qsse_db() as conn:
        rows = conn.execute(
            f"""
            SELECT *
            FROM qsse_meetings
            WHERE {where_sql}
            ORDER BY date_debut ASC, id ASC
            """,
            params,
        ).fetchall()
    return {
        "total": len(rows),
        "items": [_serialize_qsse_meeting(row) for row in rows],
    }


@router.post("/qsse/meetings")
def create_qsse_meeting(data: QsseMeetingCreateSchema):
    ensure_qsse_schema()
    meeting_type = _normalize_qsse_meeting_type(data.meeting_type)
    statut = _normalize_qsse_meeting_statut(data.statut)
    date_debut = _parse_qsse_meeting_date(data.date_debut, field_name="date_debut")
    date_fin = _parse_qsse_meeting_date(data.date_fin or date_debut, field_name="date_fin")
    title = str(data.title or "").strip() or "Réunion exploitation FNC"
    reference = str(data.reference or "").strip() or _build_qsse_meeting_reference(date_debut, meeting_type)
    source_year = int(data.source_year) if data.source_year is not None else int(date_debut[:4])

    with connect_qsse_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO qsse_meetings (
                reference, title, meeting_type, statut,
                date_debut, date_fin, lieu, labo_code, organisateur,
                ordre_du_jour, notes, source_year
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reference,
                title,
                meeting_type,
                statut,
                date_debut,
                date_fin,
                str(data.lieu or "").strip(),
                str(data.labo_code or "").strip().upper(),
                str(data.organisateur or "").strip(),
                str(data.ordre_du_jour or "").strip(),
                str(data.notes or "").strip(),
                source_year,
            ),
        )
        meeting_id = int(cur.lastrowid)
        conn.commit()
        row = _qsse_meeting_row(conn, meeting_id)
    return {"ok": True, "item": _serialize_qsse_meeting(row)}


@router.get("/qsse/meetings/{meeting_id}")
def get_qsse_meeting(meeting_id: int):
    ensure_qsse_schema()
    with connect_qsse_db() as conn:
        row = _qsse_meeting_row(conn, meeting_id)
        if not row:
            raise HTTPException(status_code=404, detail="Réunion QSSE introuvable.")
    return {"item": _serialize_qsse_meeting(row)}


@router.patch("/qsse/meetings/{meeting_id}")
def update_qsse_meeting(meeting_id: int, data: QsseMeetingUpdateSchema):
    ensure_qsse_schema()
    payload = data.model_dump(exclude_unset=True)
    if not payload:
        raise HTTPException(status_code=400, detail="Aucune modification fournie.")

    fields: dict[str, Any] = {}
    if "title" in payload:
        fields["title"] = str(payload["title"] or "").strip() or "Réunion exploitation FNC"
    if "meeting_type" in payload:
        fields["meeting_type"] = _normalize_qsse_meeting_type(payload["meeting_type"])
    if "statut" in payload:
        fields["statut"] = _normalize_qsse_meeting_statut(payload["statut"])
    if "date_debut" in payload:
        fields["date_debut"] = _parse_qsse_meeting_date(payload["date_debut"], field_name="date_debut")
    if "date_fin" in payload:
        fields["date_fin"] = _parse_qsse_meeting_date(payload["date_fin"], field_name="date_fin")
    if "lieu" in payload:
        fields["lieu"] = str(payload["lieu"] or "").strip()
    if "labo_code" in payload:
        fields["labo_code"] = str(payload["labo_code"] or "").strip().upper()
    if "organisateur" in payload:
        fields["organisateur"] = str(payload["organisateur"] or "").strip()
    if "ordre_du_jour" in payload:
        fields["ordre_du_jour"] = str(payload["ordre_du_jour"] or "").strip()
    if "notes" in payload:
        fields["notes"] = str(payload["notes"] or "").strip()
    if "source_year" in payload and payload["source_year"] is not None:
        fields["source_year"] = int(payload["source_year"])
    if "reference" in payload:
        fields["reference"] = str(payload["reference"] or "").strip()
    if "qsse_analysis_document_id" in payload:
        fields["qsse_analysis_document_id"] = (
            int(payload["qsse_analysis_document_id"])
            if payload["qsse_analysis_document_id"] is not None
            else None
        )

    fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clause = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [int(meeting_id)]

    with connect_qsse_db() as conn:
        cur = conn.execute(f"UPDATE qsse_meetings SET {clause} WHERE id = ?", values)
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Réunion QSSE introuvable.")
        conn.commit()
        row = _qsse_meeting_row(conn, meeting_id)
    return {"ok": True, "item": _serialize_qsse_meeting(row)}


@router.delete("/qsse/meetings/{meeting_id}")
def delete_qsse_meeting(meeting_id: int):
    """Soft-delete: marque la réunion comme Annule."""
    ensure_qsse_schema()
    with connect_qsse_db() as conn:
        cur = conn.execute(
            """
            UPDATE qsse_meetings
            SET statut = 'Annule', updated_at = datetime('now')
            WHERE id = ?
            """,
            (int(meeting_id),),
        )
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Réunion QSSE introuvable.")
        conn.commit()
        row = _qsse_meeting_row(conn, meeting_id)
    return {"ok": True, "item": _serialize_qsse_meeting(row)}

