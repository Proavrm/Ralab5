"""Référentiel normatif — identité, alias et éditions.

L'état `lifecycle` décrit la publication de l'édition.
Il est indépendant d'une future mise en application dans un laboratoire.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

EDITION_LIFECYCLES = ("projet", "publiee", "remplacee", "annulee", "a_confirmer")
ALIAS_ORIGINS = ("manuel", "import", "catalogue", "autre")

# Correspondances explicites. Tout autre statut hérité reste à confirmer :
# « Obsolète » peut être un remplacement ou une annulation, « En révision »
# n'est pas un état de publication.
LEGACY_LIFECYCLE = {
    "En vigueur": "publiee",
    "Projet": "projet",
}


def _blank_to_none(value):
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _required_text(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError("Texte obligatoire.")
    return text


class NormeCreateSchema(BaseModel):
    canonical_code: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    issuer: Optional[str] = None
    technical_family: Optional[str] = None
    cobaz_listed: bool = False

    @field_validator("canonical_code", "title")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        return _required_text(value)

    @field_validator("issuer", "technical_family")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class NormeUpdateSchema(BaseModel):
    canonical_code: Optional[str] = None
    title: Optional[str] = None
    issuer: Optional[str] = None
    technical_family: Optional[str] = None
    cobaz_listed: Optional[bool] = None

    @field_validator("canonical_code", "title")
    @classmethod
    def _strip_required(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _required_text(value)

    @field_validator("issuer", "technical_family")
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


DECLARED_LIFECYCLES = ("publiee", "annulee", "a_confirmer")


def _known_declared(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text not in DECLARED_LIFECYCLES:
        raise ValueError("État déclaré inconnu.")
    return text


class EditionWriteSchema(BaseModel):
    version_label: Optional[str] = ""
    issue_date: Optional[str] = None
    lifecycle: str = "projet"
    supersedes_edition_id: Optional[int] = None
    notes: Optional[str] = None
    objet: Optional[str] = None
    designation: Optional[str] = None
    category: Optional[str] = None
    european_index: Optional[str] = None
    french_index: Optional[str] = None
    classification_code: Optional[str] = None
    documentary_class: Optional[str] = None
    declared_lifecycle: Optional[str] = None
    review_project_date: Optional[str] = None
    cancellation_date_text: Optional[str] = None
    replacement_date_text: Optional[str] = None
    replacement_reference: Optional[str] = None
    replacement_note: Optional[str] = None

    @field_validator("version_label")
    @classmethod
    def _strip_label(cls, value: Optional[str]) -> str:
        return str(value or "").strip()

    @field_validator(
        "issue_date", "notes", "objet", "designation", "category", "european_index", "french_index", "classification_code",
        "documentary_class", "review_project_date", "cancellation_date_text",
        "replacement_date_text", "replacement_reference", "replacement_note",
    )
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)

    @field_validator("lifecycle")
    @classmethod
    def _known_lifecycle(cls, value: str) -> str:
        text = str(value or "").strip()
        if text not in EDITION_LIFECYCLES:
            raise ValueError("État normatif inconnu.")
        return text

    @field_validator("declared_lifecycle")
    @classmethod
    def _declared(cls, value: Optional[str]) -> Optional[str]:
        return _known_declared(value)


class EditionUpdateSchema(BaseModel):
    version_label: Optional[str] = None
    issue_date: Optional[str] = None
    lifecycle: Optional[str] = None
    supersedes_edition_id: Optional[int] = None
    notes: Optional[str] = None
    objet: Optional[str] = None
    designation: Optional[str] = None
    category: Optional[str] = None
    european_index: Optional[str] = None
    french_index: Optional[str] = None
    classification_code: Optional[str] = None
    documentary_class: Optional[str] = None
    declared_lifecycle: Optional[str] = None
    review_project_date: Optional[str] = None
    cancellation_date_text: Optional[str] = None
    replacement_date_text: Optional[str] = None
    replacement_reference: Optional[str] = None
    replacement_note: Optional[str] = None

    @field_validator("version_label")
    @classmethod
    def _strip_label(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return str(value).strip()

    @field_validator(
        "issue_date", "notes", "objet", "designation", "category", "european_index", "french_index", "classification_code",
        "documentary_class", "review_project_date", "cancellation_date_text",
        "replacement_date_text", "replacement_reference", "replacement_note",
    )
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)

    @field_validator("lifecycle")
    @classmethod
    def _known_lifecycle(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        text = str(value).strip()
        if text not in EDITION_LIFECYCLES:
            raise ValueError("État normatif inconnu.")
        return text

    @field_validator("declared_lifecycle")
    @classmethod
    def _declared(cls, value: Optional[str]) -> Optional[str]:
        return _known_declared(value)


class AliasCreateSchema(BaseModel):
    reference: str = Field(..., min_length=1)
    origin: str = "manuel"

    @field_validator("reference")
    @classmethod
    def _strip_reference(cls, value: str) -> str:
        return _required_text(value)

    @field_validator("origin")
    @classmethod
    def _known_origin(cls, value: str) -> str:
        text = str(value or "").strip() or "manuel"
        if text not in ALIAS_ORIGINS:
            raise ValueError("Origine d'alias inconnue.")
        return text


class AliasResponseSchema(BaseModel):
    uid: int
    norme_id: int
    reference: str
    origin: str
    created_at: str = ""


class EditionResponseSchema(BaseModel):
    uid: int
    norme_id: int
    version_label: str = ""
    issue_date: Optional[str] = None
    lifecycle: str
    supersedes_edition_id: Optional[int] = None
    notes: Optional[str] = None
    objet: Optional[str] = None
    designation: Optional[str] = None
    category: Optional[str] = None
    legacy_standard_id: Optional[int] = None
    legacy_status: Optional[str] = None
    declared_lifecycle: Optional[str] = None
    change_kind: Optional[str] = None
    european_index: Optional[str] = None
    french_index: Optional[str] = None
    classification_code: Optional[str] = None
    documentary_class: Optional[str] = None
    issue_date_raw: Optional[str] = None
    cancellation_date_text: Optional[str] = None
    replacement_date_text: Optional[str] = None
    replacement_reference: Optional[str] = None
    replacement_note: Optional[str] = None
    review_project_date: Optional[str] = None
    lifecycle_verified: Optional[int] = None
    source_file: Optional[str] = None
    source_sheet: Optional[str] = None
    source_row: Optional[int] = None
    source_rows: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""


class RevueResponseSchema(BaseModel):
    uid: int
    norme_id: Optional[int] = None
    canonical_code: Optional[str] = None
    kind: str
    source_file: Optional[str] = None
    source_sheet: Optional[str] = None
    source_row: Optional[int] = None
    detail: Optional[str] = None
    created_at: str = ""


class DocumentPathSchema(BaseModel):
    raw_path: str
    edition_id: Optional[int] = None
    root: Optional[str] = None

    @field_validator("raw_path")
    @classmethod
    def _strip_path(cls, value: str) -> str:
        return str(value or "").strip()

    @field_validator("root")
    @classmethod
    def _strip_root(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class NormesDossierSchema(BaseModel):
    configured: bool = False
    root: Optional[str] = None


class DocumentCreateSchema(BaseModel):
    label: str = ""
    edition_id: Optional[int] = None
    location: Optional[str] = None

    @field_validator("label")
    @classmethod
    def _strip_label(cls, value: str) -> str:
        return str(value or "").strip()

    @field_validator("location")
    @classmethod
    def _strip_location(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class DocumentStatusSchema(BaseModel):
    verification_status: str

    @field_validator("verification_status")
    @classmethod
    def _known_status(cls, value: str) -> str:
        status = str(value or "").strip()
        if status not in {"reference_non_verifie", "verifie", "adresse_incorrecte"}:
            raise ValueError("Statut documentaire inconnu.")
        return status


class ManualNormeStatusSchema(BaseModel):
    official_status: str

    @field_validator("official_status")
    @classmethod
    def _known_status(cls, value: str) -> str:
        status = str(value or "").strip()
        if status not in {"non_verifiee", "en_vigueur", "annulee", "remplacee"}:
            raise ValueError("Statut normatif inconnu.")
        return status


class DocumentUpdateSchema(BaseModel):
    label: Optional[str] = None
    location: Optional[str] = None

    @field_validator("label")
    @classmethod
    def _strip_label(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return str(value).strip()

    @field_validator("location")
    @classmethod
    def _strip_location(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class DocumentResponseSchema(BaseModel):
    uid: int
    norme_id: int
    edition_id: Optional[int] = None
    label: str = ""
    location: Optional[str] = None
    relative_path: Optional[str] = None
    file_name: Optional[str] = None
    verification_status: str = "non_reference"
    document_kind: Optional[str] = None
    origin: Optional[str] = None
    reference_texte: Optional[str] = None
    famille_labels: list[str] = []
    created_at: str = ""
    updated_at: str = ""


class FamilleResponseSchema(BaseModel):
    code: str
    label: str
    parent_code: Optional[str] = None
    sort_order: int = 0


class FamilleAssignSchema(BaseModel):
    codes: list[str] = []


class ReferenceEditionSchema(BaseModel):
    edition_id: Optional[int] = None


class ReferenceDecisionSchema(BaseModel):
    edition_id: int
    decided_by: str
    observations: Optional[str] = None
    decided_at: Optional[str] = None


class VerificationWriteSchema(BaseModel):
    edition_id: Optional[int] = None
    official_status: str = "non_verifiee"
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    verified_at: Optional[str] = None
    verified_by: Optional[str] = None
    observations: Optional[str] = None
    replacement_reference: Optional[str] = None
    follow_up: Optional[str] = "confirmee"


class ApplicationResponseSchema(BaseModel):
    essai_code: str
    essai_label: str = ""
    domain: Optional[str] = None
    methode: str = ""
    sources: list[str] = []
    procedure_state: str = "non_identifiee"
    procedure_ref: Optional[str] = None
    feuille_state: str = "non_identifiee"
    feuille_ref: Optional[str] = None
    feuille_kind: Optional[str] = None
    feuille_location: Optional[str] = None
    conformity: str = "a_verifier"
    contradiction: bool = False
    rapport_location: Optional[str] = None
    technical_states: list[str] = []
    notes: list[str] = []
    reference_gap: bool = False


class VerificationResponseSchema(BaseModel):
    uid: int
    norme_id: Optional[int] = None
    edition_id: Optional[int] = None
    reference_texte: str
    edition_label: str = ""
    publication_date: Optional[str] = None
    official_status: str = "non_verifiee"
    official_label: str = ""
    replacement_reference: Optional[str] = None
    source_name: Optional[str] = None
    source_url: str = ""
    source_link: Optional[str] = None
    verified_by: Optional[str] = None
    follow_up: Optional[str] = None
    verified_at: Optional[str] = None
    result: Optional[str] = None
    reserves: Optional[str] = None
    observations: Optional[str] = None


class SuiviJournalSchema(BaseModel):
    uid: str
    date: str = ""
    operation: str
    edition: str = ""
    official_status: Optional[str] = None
    actor: Optional[str] = None
    source: Optional[str] = None
    source_link: Optional[str] = None
    observations: Optional[str] = None
    previous_edition: str = ""
    new_edition: str = ""


class EssaiApplicationResponseSchema(BaseModel):
    uid: int
    essai_code: str
    norme_id: Optional[int] = None
    reference_texte: str = ""
    edition_id: Optional[int] = None
    application_date: Optional[str] = None
    validated_by: Optional[str] = None
    method_version: Optional[str] = None
    feuille_version: Optional[str] = None
    procedure_version: Optional[str] = None
    rapport_version: Optional[str] = None
    technical_state: str = "reference_a_verifier"
    technical_label: str = ""
    note: Optional[str] = None
    reference_gap: bool = False


class EssaiApplicationUpdateSchema(BaseModel):
    edition_id: Optional[int] = None
    application_date: Optional[str] = None
    validated_by: Optional[str] = None
    method_version: Optional[str] = None
    feuille_version: Optional[str] = None
    procedure_version: Optional[str] = None
    rapport_version: Optional[str] = None
    technical_state: Optional[str] = None
    note: Optional[str] = None

    @field_validator(
        "application_date", "validated_by", "method_version", "feuille_version",
        "procedure_version", "rapport_version", "technical_state", "note",
    )
    @classmethod
    def _strip_optional(cls, value: Optional[str]) -> Optional[str]:
        return _blank_to_none(value)


class NormeResponseSchema(BaseModel):
    uid: int
    canonical_code: str
    title: str
    issuer: Optional[str] = None
    technical_family: Optional[str] = None
    cobaz_listed: bool = False
    reference_edition_id: Optional[int] = None
    reference_confirmed: bool = False
    reference_basis: Optional[str] = None
    reference_source: Optional[str] = None
    reference_role: str = "norme"
    parent_reference: Optional[str] = None
    parent_norme_id: Optional[int] = None
    reference_gap: bool = False
    work_list: bool = True
    document_state: str = "non_reference"
    document_paths: list[str] = []
    document_depot_names: list[str] = []
    document_depot_available: bool = False
    procedure_state: str = "sans_essai"
    feuille_state: str = "sans_essai"
    feuilles: list[str] = []
    essai_count: int = 0
    excel_class: str = ""
    family_codes: list[str] = []
    family_labels: list[str] = []
    family_unmapped: list[str] = []
    official_status: str = "non_verifiee"
    official_status_source: str = "absent"
    edition_alignment: str = "absente"
    suivi_state: str = "a_verifier"
    reference_decision_needed: bool = False
    newer_edition_pending: bool = False
    proposed_edition_id: Optional[int] = None
    technical_states: list[str] = []
    intervention: bool = False
    familles: list[FamilleResponseSchema] = []
    created_at: str = ""
    updated_at: str = ""
    aliases: list[AliasResponseSchema] = []
    editions: list[EditionResponseSchema] = []
    latest_edition: Optional[EditionResponseSchema] = None
    documents: list[DocumentResponseSchema] = []
    applications: list[ApplicationResponseSchema] = []
    essai_applications: list[EssaiApplicationResponseSchema] = []
    verifications: list[VerificationResponseSchema] = []
    suivi_journal: list[SuiviJournalSchema] = []
    revues: list[RevueResponseSchema] = []


class NormeDuplicateItemSchema(BaseModel):
    uid: int
    canonical_code: str
    title: str
    issuer: Optional[str] = None


class NormeDuplicateGroupSchema(BaseModel):
    normalized_key: str
    normes: list[NormeDuplicateItemSchema]
