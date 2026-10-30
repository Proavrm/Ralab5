"""Modèles de vérification interne et sessions de constat."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

CHECK_STATUSES = ("draft", "in_progress", "completed", "validated")
TEMPLATE_REVIEW_STATUSES = ("brouillon", "a_valider", "valide", "archive")
CONTEXT_FIELDS = (
    "performed_on",
    "operator_name",
    "temperature_start",
    "temperature_end",
    "place",
    "observations",
    "report_number",
)


class CheckItemWrite(BaseModel):
    item_key: Optional[str] = None
    position: int = 0
    label: str = Field(..., min_length=1)
    description: Optional[str] = None
    result_kind: str = "numeric"
    unit: Optional[str] = None
    nominal_value: Optional[str] = None
    tolerance_min: Optional[float] = None
    tolerance_max: Optional[float] = None
    tolerance_text: Optional[str] = None
    emt: Optional[str] = None
    measurement_count: int = 1
    measurement_count_mode: str = "fixed"
    measurement_count_parameter: Optional[str] = None
    parameter_bindings: dict = Field(default_factory=dict)
    calculation_method: Optional[str] = None
    formula: Optional[str] = None
    auto_conform: bool = False
    required: bool = True
    allow_observation: bool = True
    choice_options: list[str] = Field(default_factory=list)
    group_key: Optional[str] = None
    conformity_scope: str = "value"


class CheckTemplateWrite(BaseModel):
    name: str = Field(..., min_length=1)
    equipment_type: str = Field(..., min_length=1)
    control_type: str = "Vérification interne"
    normative_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    active: bool = True
    context_fields: list[str] = Field(default_factory=lambda: list(CONTEXT_FIELDS))
    items: list[CheckItemWrite] = Field(default_factory=list)
    check_reference_id: Optional[int] = None
    review_status: str = "brouillon"
    catalog_key: Optional[str] = None
    source_file: Optional[str] = None
    source_sheets: list[str] = Field(default_factory=list)
    analyzed_on: Optional[str] = None
    source_warnings: list[str] = Field(default_factory=list)
    required_means: list[dict] = Field(default_factory=list)
    parameter_definitions: list[dict] = Field(default_factory=list)
    pending_points: list[dict] = Field(default_factory=list)


class CheckTemplateUpdate(BaseModel):
    name: Optional[str] = None
    equipment_type: Optional[str] = None
    control_type: Optional[str] = None
    normative_reference: Optional[str] = None
    procedure_reference: Optional[str] = None
    active: Optional[bool] = None
    context_fields: Optional[list[str]] = None
    items: Optional[list[CheckItemWrite]] = None


class CheckMeasureWrite(BaseModel):
    position: int = 1
    numeric_value: Optional[float] = None
    text_value: Optional[str] = None
    source_text: Optional[str] = None
    source_formula: Optional[str] = None
    source_location: Optional[str] = None


class CheckResultWrite(BaseModel):
    item_key: str
    measures: list[CheckMeasureWrite] = Field(default_factory=list)
    text_value: Optional[str] = None
    choice_value: Optional[str] = None
    conform_status: Optional[str] = None
    declared_conformity: Optional[str] = None
    conformity_override: Optional[str] = None
    override_reason: Optional[str] = None
    observation: Optional[str] = None
    source_value: Optional[str] = None
    source_tolerance: Optional[str] = None
    source_conformity: Optional[str] = None
    source_formula: Optional[str] = None
    source_location: Optional[str] = None
    source_file: Optional[str] = None


class CheckMeanWrite(BaseModel):
    equipment_id: int


class CheckParameterWrite(BaseModel):
    parameter_key: str = Field(..., min_length=1)
    numeric_value: Optional[float] = None
    text_value: Optional[str] = None
    unit: Optional[str] = None
    source_text: Optional[str] = None
    source_file: Optional[str] = None
    source_location: Optional[str] = None


class CheckSessionWrite(BaseModel):
    status: Optional[str] = None
    issuing_lab_code: Optional[str] = None
    performed_on: Optional[str] = None
    operator_name: Optional[str] = None
    temperature_start: Optional[float] = None
    temperature_end: Optional[float] = None
    place: Optional[str] = None
    observations: Optional[str] = None
    results: Optional[list[CheckResultWrite]] = None
    means: Optional[list[CheckMeanWrite]] = None
    declared_conclusion: Optional[str] = None
    conclusion_override: Optional[str] = None
    conclusion_override_reason: Optional[str] = None
    source_file: Optional[str] = None
    source_conclusion: Optional[str] = None


class CheckSessionStart(BaseModel):
    template_id: int
    plan_id: Optional[int] = None
    issuing_lab_code: Optional[str] = None
    parameters: list[CheckParameterWrite] = Field(default_factory=list)


class CheckAcknowledgement(BaseModel):
    key: str
    reason: str = Field(..., min_length=1)


class CheckTemplateValidate(BaseModel):
    acknowledgements: list[CheckAcknowledgement] = Field(default_factory=list)
