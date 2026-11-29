"""
app/models/qualite.py — Modèles Qualité
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from pydantic import BaseModel, Field, field_validator

CATEGORIES_EQ   = ["Labo", "Terrain", "Métrologie", "Informatique", "Tamis", "Vérification", "Autre"]
STATUTS_EQ      = ["En service", "En maintenance", "Hors service", "Réformé", "Non utilisé", "Archivé"]
CONTROL_TYPES   = ["Étalonnage", "Vérification", "Maintenance préventive", "Contrôle interne"]
CONTROL_STATUTS = ["Valide", "Non conforme", "En cours", "Résultat non renseigné"]
METROLOGY_MODES = ["Interne", "Externe", "Mixte"]
USAGE_SCOPE_EXAMPLES = [
    "Labo",
    "Terrain",
    "Mixte",
    "CBR CBRi Proctor",
    "CaO Liant",
    "Energie",
    "Enrobés",
    "Equipement",
    "Granulats",
    "Limite Atterberg",
    "Perméabilité",
    "Portances",
    "Réseaux",
    "Réseaux / Terrassement",
    "Tamis",
    "Terrassement",
    "Tranchées",
    "VBS MB",
    "Étalons de vérification",
    "BALANCES",
    "ETUVES",
    "ESSAI BLEU DE METHYLENE",
    "ESSAI A LA PLAQUE",
    "PROCTOR / IPI",
    "LABORATOIRE ENROBES",
    "PANDA / GAMMA / CAROTTEUSE",
    "TAMIS",
    "COMPARATEURS",
    "DIVERS",
]
PROC_FAMILIES   = ["Essais granulats", "Essais enrobés", "Essais sols", "Essais béton", "Métrologie", "Sécurité", "Management", "Informatique", "Autre"]
STD_FAMILIES    = ["Granulats", "Enrobés", "Sols", "Béton", "Métrologie", "Management qualité", "Géotechnique", "Autre"]
DOC_STATUTS     = ["En vigueur", "En révision", "Obsolète", "Projet"]
NC_SOURCES      = ["Essai", "Audit interne", "Audit externe", "Client", "Fournisseur", "Étalonnage", "Observation interne", "Autre"]
NC_SEVERITES    = ["Mineure", "Majeure", "Observation"]
NC_STATUTS      = ["Ouverte", "En cours", "Clôturée", "Vérifiée"]


def _known_operation_status(value):
    if value is None:
        return None
    text = str(value).strip()
    if text not in CONTROL_STATUTS:
        raise ValueError("Statut d'opération inconnu.")
    return text


def _empty_date_to_none(value):
    """'' ou une chaîne d'espaces ne sont pas une date forcée."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


# ── Equipment ────────────────────────────────────────────────────────────────
@dataclass(slots=True)
class EquipmentRecord:
    uid: int; code: str; label: str; category: str; domain: Optional[str]
    status: str; serial_number: Optional[str]; supplier: Optional[str]
    purchase_date: Optional[str]; lieu: Optional[str]
    etalonnage_interval: Optional[int]; verification_interval: Optional[int]
    presence: Optional[str]; notes: Optional[str]
    # Champs moule (Proctor / CBR)
    m_tare: Optional[float] = None; volume_cm3: Optional[float] = None
    # Champs comparateur
    division: Optional[str] = None; precision: Optional[str] = None
    # Champs anneau dynamométrique / capteur de force (IPI / CBR)
    capacite: Optional[float] = None       # Capacité maximale (kN)
    sensibilite: Optional[float] = None    # Sensibilité nominale (kN/div ou kN/mV)
    facteur_k: Optional[float] = None      # Constante de conversion retenue (kN/division)
    labo_code: Optional[str] = None
    equipment_type: Optional[str] = None
    usage_scope: Optional[str] = None
    metrology_required: bool = False
    created_at: str = ""; updated_at: str = ""
    last_metrology: Optional[str] = None; next_metrology: Optional[str] = None
    last_calibration: Optional[str] = None; next_calibration: Optional[str] = None
    user_labo_code: Optional[str] = None
    current_location: Optional[str] = None
    affectation: Optional[str] = None
    manufacturer: Optional[str] = None
    model_name: Optional[str] = None
    warranty_end_date: Optional[str] = None

class EquipmentCreateSchema(BaseModel):
    code: str = Field(..., min_length=1); label: str = Field(..., min_length=1)
    category: str = "Labo"; domain: Optional[str] = None; status: str = "En service"
    serial_number: Optional[str] = None; supplier: Optional[str] = None
    purchase_date: Optional[str] = None; lieu: Optional[str] = None; labo_code: Optional[str] = None
    etalonnage_interval: Optional[int] = None; verification_interval: Optional[int] = None
    presence: Optional[str] = None; notes: Optional[str] = None
    m_tare: Optional[float] = None; volume_cm3: Optional[float] = None
    division: Optional[str] = None; precision: Optional[str] = None
    capacite: Optional[float] = None; sensibilite: Optional[float] = None
    facteur_k: Optional[float] = None
    equipment_type: Optional[str] = None
    usage_scope: Optional[str] = None
    metrology_required: bool = False
    manufacturer: Optional[str] = None
    model_name: Optional[str] = None
    warranty_end_date: Optional[str] = None
    commissioning_date: Optional[str] = None

class EquipmentQualifySchema(BaseModel):
    """Champs absents du corps : inchangés. Une chaîne vide est ignorée."""
    ids: list[int] = Field(..., min_length=1)
    equipment_type: Optional[str] = None
    usage_scope: Optional[str] = None
    labo_code: Optional[str] = None
    metrology_required: Optional[bool] = None
    status: Optional[str] = None

class EquipmentSuggestionApplySchema(BaseModel):
    ids: list[int] = Field(..., min_length=1)

class EquipmentBulkResultSchema(BaseModel):
    updated: int
    skipped: int

class EquipmentTypeCatalogSchema(BaseModel):
    used: list[str]
    recognized: list[str]

class EquipmentTypeSuggestionSchema(BaseModel):
    equipment_id: int
    suggested_type: str

class EquipmentUpdateSchema(BaseModel):
    code: Optional[str] = None; label: Optional[str] = None; category: Optional[str] = None
    domain: Optional[str] = None; status: Optional[str] = None
    serial_number: Optional[str] = None; supplier: Optional[str] = None
    purchase_date: Optional[str] = None; lieu: Optional[str] = None; labo_code: Optional[str] = None
    etalonnage_interval: Optional[int] = None; verification_interval: Optional[int] = None
    presence: Optional[str] = None; notes: Optional[str] = None
    m_tare: Optional[float] = None; volume_cm3: Optional[float] = None
    division: Optional[str] = None; precision: Optional[str] = None
    capacite: Optional[float] = None; sensibilite: Optional[float] = None
    facteur_k: Optional[float] = None
    equipment_type: Optional[str] = None
    usage_scope: Optional[str] = None
    metrology_required: Optional[bool] = None
    manufacturer: Optional[str] = None
    model_name: Optional[str] = None
    warranty_end_date: Optional[str] = None
    commissioning_date: Optional[str] = None
    owner_lab_reason: Optional[str] = None

class EquipmentResponseSchema(BaseModel):
    uid: int; code: str; label: str; category: str; domain: Optional[str]
    status: str; serial_number: Optional[str]; supplier: Optional[str]
    purchase_date: Optional[str]; lieu: Optional[str]; labo_code: Optional[str] = None
    etalonnage_interval: Optional[int]; verification_interval: Optional[int]
    presence: Optional[str]; notes: Optional[str]
    m_tare: Optional[float] = None; volume_cm3: Optional[float] = None
    division: Optional[str] = None; precision: Optional[str] = None
    capacite: Optional[float] = None; sensibilite: Optional[float] = None
    facteur_k: Optional[float] = None
    equipment_type: Optional[str] = None
    usage_scope: Optional[str] = None
    metrology_required: bool = False
    created_at: str = ""; updated_at: str = ""
    last_metrology: Optional[str] = None; next_metrology: Optional[str] = None
    last_calibration: Optional[str] = None; next_calibration: Optional[str] = None
    user_labo_code: Optional[str] = None
    current_location: Optional[str] = None
    affectation: Optional[str] = None
    manufacturer: Optional[str] = None
    model_name: Optional[str] = None
    warranty_end_date: Optional[str] = None
    model_config = {"from_attributes": True}


# ── Metrology ────────────────────────────────────────────────────────────────
@dataclass(slots=True)
class MetrologyRecord:
    uid: int; equipment_id: int; control_type: str; status: str
    reference: Optional[str]; provider: Optional[str]
    performed_on: Optional[str]; valid_until: Optional[str]; notes: Optional[str]
    created_at: str = ""; eq_code: str = ""; eq_label: str = ""; eq_category: str = ""
    due_date_overridden: bool = False
    override_reason: Optional[str] = None
    updated_at: str = ""
    created_by: Optional[str] = None
    metrology_plan_id: Optional[int] = None
    days_until_due: Optional[int] = None
    metrology_situation: str = ""
    source_periodicity_months: Optional[int] = None
    source_file: Optional[str] = None
    source_sheet: Optional[str] = None
    source_row: Optional[int] = None
    source_fingerprint: Optional[str] = None
    due_origin: Optional[str] = None
    import_batch: Optional[str] = None

class MetrologyCreateSchema(BaseModel):
    equipment_id: int = 0; control_type: str = "Étalonnage"; status: str = "Valide"
    reference: Optional[str] = None; provider: Optional[str] = None
    performed_on: Optional[str] = None; valid_until: Optional[str] = None; notes: Optional[str] = None
    override_reason: Optional[str] = None
    created_by: Optional[str] = None
    metrology_plan_id: Optional[int] = None
    source_periodicity_months: Optional[int] = None
    source_file: Optional[str] = None
    source_sheet: Optional[str] = None
    source_row: Optional[int] = None
    source_fingerprint: Optional[str] = None
    due_origin: Optional[str] = None
    import_batch: Optional[str] = None

    @field_validator("performed_on", "valid_until", mode="before")
    @classmethod
    def blank_dates_are_missing(cls, value):
        return _empty_date_to_none(value)

    @field_validator("status")
    @classmethod
    def known_operation_status(cls, value):
        return _known_operation_status(value)

class MetrologyUpdateSchema(BaseModel):
    control_type: Optional[str] = None; status: Optional[str] = None
    reference: Optional[str] = None; provider: Optional[str] = None
    performed_on: Optional[str] = None; valid_until: Optional[str] = None; notes: Optional[str] = None
    override_reason: Optional[str] = None
    created_by: Optional[str] = None

    @field_validator("performed_on", "valid_until", mode="before")
    @classmethod
    def blank_dates_are_missing(cls, value):
        return _empty_date_to_none(value)

    @field_validator("status")
    @classmethod
    def known_operation_status(cls, value):
        return _known_operation_status(value)

class MetrologyResponseSchema(BaseModel):
    uid: int; equipment_id: int; control_type: str; status: str
    reference: Optional[str]; provider: Optional[str]
    performed_on: Optional[str]; valid_until: Optional[str]; notes: Optional[str]
    created_at: str = ""; eq_code: str = ""; eq_label: str = ""; eq_category: str = ""
    due_date_overridden: bool = False
    override_reason: Optional[str] = None
    updated_at: str = ""
    created_by: Optional[str] = None
    metrology_plan_id: Optional[int] = None
    days_until_due: Optional[int] = None
    metrology_situation: str = ""
    source_periodicity_months: Optional[int] = None
    source_file: Optional[str] = None
    source_sheet: Optional[str] = None
    source_row: Optional[int] = None
    source_fingerprint: Optional[str] = None
    due_origin: Optional[str] = None
    import_batch: Optional[str] = None
    model_config = {"from_attributes": True}


@dataclass(slots=True)
class MetrologyPlanRecord:
    uid: int
    equipment_id: int
    control_type: str
    periodicity_months: Optional[int]
    mode: Optional[str]
    reference: Optional[str]
    intermediate_check: bool
    intermediate_description: Optional[str]
    default_provider: Optional[str]
    active: bool
    created_at: str = ""
    updated_at: str = ""
    reference_rule_id: Optional[int] = None
    frequency_text: Optional[str] = None
    frequency_mode: Optional[str] = None
    interval_value: Optional[int] = None
    interval_unit: Optional[str] = None
    occurrences: Optional[int] = None
    occurrence_period_unit: Optional[str] = None
    trigger_event: Optional[str] = None
    minimum_interval_value: Optional[int] = None
    minimum_interval_unit: Optional[str] = None
    test_reference: Optional[str] = None
    metrology_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    emt: Optional[str] = None
    control_method: Optional[str] = None
    control_equipment_type: Optional[str] = None
    usage_instructions: Optional[str] = None
    needs_validation: bool = False
    validation_note: Optional[str] = None
    check_template_id: Optional[int] = None
    initial_periodicity_months: Optional[int] = None
    nominal_periodicity_months: Optional[int] = None
    transition_mode: Optional[str] = None
    frequency_phase: Optional[str] = None

class MetrologyPlanCreateSchema(BaseModel):
    control_type: str = Field(..., min_length=1)
    periodicity_months: Optional[int] = None
    mode: Optional[str] = None
    reference: Optional[str] = None
    intermediate_check: bool = False
    intermediate_description: Optional[str] = None
    default_provider: Optional[str] = None
    active: bool = True

class MetrologyPlanUpdateSchema(BaseModel):
    control_type: Optional[str] = None
    periodicity_months: Optional[int] = None
    mode: Optional[str] = None
    reference: Optional[str] = None
    intermediate_check: Optional[bool] = None
    intermediate_description: Optional[str] = None
    default_provider: Optional[str] = None
    active: Optional[bool] = None
    check_template_id: Optional[int] = None

class MetrologyPlanResponseSchema(BaseModel):
    uid: int
    equipment_id: int
    control_type: str
    periodicity_months: Optional[int] = None
    mode: Optional[str] = None
    reference: Optional[str] = None
    intermediate_check: bool = False
    intermediate_description: Optional[str] = None
    default_provider: Optional[str] = None
    active: bool = True
    created_at: str = ""
    updated_at: str = ""
    reference_rule_id: Optional[int] = None
    frequency_text: Optional[str] = None
    frequency_mode: Optional[str] = None
    interval_value: Optional[int] = None
    interval_unit: Optional[str] = None
    occurrences: Optional[int] = None
    occurrence_period_unit: Optional[str] = None
    trigger_event: Optional[str] = None
    minimum_interval_value: Optional[int] = None
    minimum_interval_unit: Optional[str] = None
    test_reference: Optional[str] = None
    metrology_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    emt: Optional[str] = None
    control_method: Optional[str] = None
    control_equipment_type: Optional[str] = None
    usage_instructions: Optional[str] = None
    needs_validation: bool = False
    validation_note: Optional[str] = None
    check_template_id: Optional[int] = None
    initial_periodicity_months: Optional[int] = None
    nominal_periodicity_months: Optional[int] = None
    transition_mode: Optional[str] = None
    frequency_phase: Optional[str] = None
    model_config = {"from_attributes": True}


class PlanPhaseChangeSchema(BaseModel):
    phase: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)


FREQUENCY_FIELDS = (
    "frequency_text", "frequency_mode", "interval_value", "interval_unit",
    "occurrences", "occurrence_period_unit", "trigger_event",
    "minimum_interval_value", "minimum_interval_unit", "periodicity_months",
    "initial_periodicity_months", "nominal_periodicity_months", "transition_mode",
    "needs_validation", "validation_note",
)

REFERENCE_DETAIL_FIELDS = (
    "test_reference", "metrology_reference", "procedure_reference",
    "acceptance_criteria", "emt", "control_method", "control_equipment_type",
    "usage_instructions",
)


@dataclass(slots=True)
class MetrologyReferenceRecord:
    uid: int
    equipment_type: str
    control_type: str
    mode: Optional[str] = None
    active: bool = True
    test_reference: Optional[str] = None
    metrology_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    emt: Optional[str] = None
    control_method: Optional[str] = None
    control_equipment_type: Optional[str] = None
    usage_instructions: Optional[str] = None
    frequency_text: Optional[str] = None
    frequency_mode: Optional[str] = None
    interval_value: Optional[int] = None
    interval_unit: Optional[str] = None
    occurrences: Optional[int] = None
    occurrence_period_unit: Optional[str] = None
    trigger_event: Optional[str] = None
    minimum_interval_value: Optional[int] = None
    minimum_interval_unit: Optional[str] = None
    periodicity_months: Optional[int] = None
    needs_validation: bool = False
    validation_note: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""
    check_template_id: Optional[int] = None
    initial_periodicity_months: Optional[int] = None
    nominal_periodicity_months: Optional[int] = None
    transition_mode: Optional[str] = None
    control_links: list = None

    def __post_init__(self):
        if self.control_links is None:
            self.control_links = []


class MetrologyReferenceWriteSchema(BaseModel):
    equipment_type: str = Field(..., min_length=1)
    control_type: str = Field(..., min_length=1)
    mode: Optional[str] = None
    active: bool = True
    test_reference: Optional[str] = None
    metrology_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    emt: Optional[str] = None
    control_method: Optional[str] = None
    control_equipment_type: Optional[str] = None
    usage_instructions: Optional[str] = None
    frequency_text: Optional[str] = None
    check_template_id: Optional[int] = None
    control_equipment_ids: list[int] = Field(default_factory=list)


class MetrologyReferenceUpdateSchema(BaseModel):
    equipment_type: Optional[str] = None
    control_type: Optional[str] = None
    mode: Optional[str] = None
    active: Optional[bool] = None
    test_reference: Optional[str] = None
    metrology_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    emt: Optional[str] = None
    control_method: Optional[str] = None
    control_equipment_type: Optional[str] = None
    usage_instructions: Optional[str] = None
    frequency_text: Optional[str] = None
    check_template_id: Optional[int] = None


class MetrologyReferenceResponseSchema(BaseModel):
    uid: int
    equipment_type: str
    control_type: str
    mode: Optional[str] = None
    active: bool = True
    test_reference: Optional[str] = None
    metrology_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    emt: Optional[str] = None
    control_method: Optional[str] = None
    control_equipment_type: Optional[str] = None
    usage_instructions: Optional[str] = None
    frequency_text: Optional[str] = None
    frequency_mode: Optional[str] = None
    interval_value: Optional[int] = None
    interval_unit: Optional[str] = None
    occurrences: Optional[int] = None
    occurrence_period_unit: Optional[str] = None
    trigger_event: Optional[str] = None
    minimum_interval_value: Optional[int] = None
    minimum_interval_unit: Optional[str] = None
    periodicity_months: Optional[int] = None
    needs_validation: bool = False
    validation_note: Optional[str] = None
    check_template_id: Optional[int] = None
    initial_periodicity_months: Optional[int] = None
    nominal_periodicity_months: Optional[int] = None
    transition_mode: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""
    control_links: list[dict] = Field(default_factory=list)
    model_config = {"from_attributes": True}


class ApplyReferenceSchema(BaseModel):
    reference_rule_id: int


class FrequencyParseSchema(BaseModel):
    frequency_text: Optional[str] = None


@dataclass(slots=True)
class MetrologyDocumentRecord:
    uid: int
    metrology_id: int
    document_kind: str
    file_name: str
    stored_path: str
    content_type: str
    created_at: str = ""
    created_by: Optional[str] = None

class MetrologyDocumentCreateSchema(BaseModel):
    document_kind: str = ""
    file_name: str = Field(..., min_length=1)
    stored_path: str = Field(..., min_length=1)
    content_type: str = ""
    created_by: Optional[str] = None

class MetrologyDocumentResponseSchema(BaseModel):
    uid: int
    metrology_id: int
    document_kind: str = ""
    file_name: str
    stored_path: str
    content_type: str = ""
    created_at: str = ""
    created_by: Optional[str] = None
    model_config = {"from_attributes": True}


class MetrologyStatusSchema(BaseModel):
    equipment_id: int
    equipment_code: str
    equipment_label: str
    labo_code: str = ""
    equipment_type: str = ""
    usage_scope: str = ""
    category: str = ""
    equipment_status: str = ""
    metrology_required: bool = False
    plan_id: Optional[int] = None
    control_type: str = ""
    periodicity_months: Optional[int] = None
    mode: Optional[str] = None
    plan_reference: Optional[str] = None
    last_operation_id: Optional[int] = None
    last_performed_on: Optional[str] = None
    last_valid_until: Optional[str] = None
    last_operation_created_at: Optional[str] = None
    last_operation_updated_at: Optional[str] = None
    last_operation_status: Optional[str] = None
    operation_provider: Optional[str] = None
    operation_reference: Optional[str] = None
    days_until_due: Optional[int] = None
    metrology_situation: str
    due_date_overridden: bool = False
    due_origin: Optional[str] = None
    frequency_mode: str = ""
    frequency_text: str = ""
    frequency_phase: str = ""
    check_template_id: Optional[int] = None
    template_name: str = ""
    template_version: Optional[int] = None
    verification_to_perform: bool = False
    usability_verdict: str = ""


# ── Procedures ───────────────────────────────────────────────────────────────
@dataclass(slots=True)
class ProcedureRecord:
    uid: int; code: str; title: str; technical_family: Optional[str]
    version: str; status: str; owner: Optional[str]
    issue_date: Optional[str]; review_date: Optional[str]
    file_path: Optional[str]; notes: Optional[str]
    created_at: str = ""; updated_at: str = ""; review_due: bool = False

class ProcedureCreateSchema(BaseModel):
    code: str = Field(..., min_length=1); title: str = Field(..., min_length=1)
    technical_family: Optional[str] = None; version: str = "1.0"; status: str = "En vigueur"
    owner: Optional[str] = None; issue_date: Optional[str] = None
    review_date: Optional[str] = None; file_path: Optional[str] = None; notes: Optional[str] = None

class ProcedureUpdateSchema(BaseModel):
    code: Optional[str] = None; title: Optional[str] = None
    technical_family: Optional[str] = None; version: Optional[str] = None; status: Optional[str] = None
    owner: Optional[str] = None; issue_date: Optional[str] = None
    review_date: Optional[str] = None; file_path: Optional[str] = None; notes: Optional[str] = None

class ProcedureResponseSchema(BaseModel):
    uid: int; code: str; title: str; technical_family: Optional[str]
    version: str; status: str; owner: Optional[str]
    issue_date: Optional[str]; review_date: Optional[str]
    file_path: Optional[str]; notes: Optional[str]
    created_at: str = ""; updated_at: str = ""; review_due: bool = False
    model_config = {"from_attributes": True}


# ── Standards ────────────────────────────────────────────────────────────────
@dataclass(slots=True)
class StandardRecord:
    uid: int; code: str; title: str; technical_family: Optional[str]
    issuer: Optional[str]; version: Optional[str]; status: str
    issue_date: Optional[str]; notes: Optional[str]
    created_at: str = ""; updated_at: str = ""

class StandardCreateSchema(BaseModel):
    code: str = Field(..., min_length=1); title: str = Field(..., min_length=1)
    technical_family: Optional[str] = None; issuer: Optional[str] = None
    version: Optional[str] = None; status: str = "En vigueur"
    issue_date: Optional[str] = None; notes: Optional[str] = None

class StandardUpdateSchema(BaseModel):
    code: Optional[str] = None; title: Optional[str] = None
    technical_family: Optional[str] = None; issuer: Optional[str] = None
    version: Optional[str] = None; status: Optional[str] = None
    issue_date: Optional[str] = None; notes: Optional[str] = None

class StandardResponseSchema(BaseModel):
    uid: int; code: str; title: str; technical_family: Optional[str]
    issuer: Optional[str]; version: Optional[str]; status: str
    issue_date: Optional[str]; notes: Optional[str]
    created_at: str = ""; updated_at: str = ""
    model_config = {"from_attributes": True}


# ── Non-conformités ──────────────────────────────────────────────────────────
@dataclass(slots=True)
class NcRecord:
    uid: int; reference: str; source_type: str; severity: str; status: str
    source_ref: Optional[str]; title: Optional[str]; description: Optional[str]
    detected_on: Optional[str]; detected_by: Optional[str]
    action_immediate: Optional[str]; corrective_action: Optional[str]
    owner: Optional[str]; due_date: Optional[str]; closure_date: Optional[str]
    created_at: str = ""; updated_at: str = ""; is_late: bool = False

class NcCreateSchema(BaseModel):
    source_type: str = "Essai"; severity: str = "Mineure"; status: str = "Ouverte"
    source_ref: Optional[str] = None; title: Optional[str] = None
    description: Optional[str] = None; detected_on: Optional[str] = None
    detected_by: Optional[str] = None; action_immediate: Optional[str] = None
    corrective_action: Optional[str] = None; owner: Optional[str] = None
    due_date: Optional[str] = None

class NcUpdateSchema(BaseModel):
    source_type: Optional[str] = None; severity: Optional[str] = None; status: Optional[str] = None
    source_ref: Optional[str] = None; title: Optional[str] = None
    description: Optional[str] = None; detected_on: Optional[str] = None
    detected_by: Optional[str] = None; action_immediate: Optional[str] = None
    corrective_action: Optional[str] = None; owner: Optional[str] = None
    due_date: Optional[str] = None; closure_date: Optional[str] = None

class NcResponseSchema(BaseModel):
    uid: int; reference: str; source_type: str; severity: str; status: str
    source_ref: Optional[str]; title: Optional[str]; description: Optional[str]
    detected_on: Optional[str]; detected_by: Optional[str]
    action_immediate: Optional[str]; corrective_action: Optional[str]
    owner: Optional[str]; due_date: Optional[str]; closure_date: Optional[str]
    created_at: str = ""; updated_at: str = ""; is_late: bool = False
    model_config = {"from_attributes": True}
