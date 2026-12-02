"""Schéma PostgreSQL implantation. Création seule."""
from __future__ import annotations

from app.services.implantation_ddl import MATRIX, REFERENTIEL, REPRESENTATION, REVISION, REVISION_INDEX, SCHEMA
from app.services.implantation_ddl_links import (
    CALAGE,
    CALIBRATION_FUNCTION,
    CALIBRATION_TRIGGER,
    DOCUMENT_FUNCTION,
    DOCUMENT_TRIGGER,
    REPERE,
    TRACE,
)
from app.services.implantation_ddl_graphic import GRAPHIC_STATEMENTS
from app.services.implantation_ddl_points import POINT_STATEMENTS
from app.services.implantation_ddl_publication import PUBLICATION_STATEMENTS
from app.services.implantation_ddl_spatial import SPATIAL_STATEMENTS
from app.services.implantation_ddl_revision import REVISION_PLAN_STATEMENTS
from app.services.implantation_ddl_suite import (
    CALIBRATION,
    CALIBRATION_CONTROL,
    CALIBRATION_INDEX,
    CALQUE,
    GROUPE,
    REVISION_CALIBRATION,
)

IMPLANTATION_STATEMENTS = (
    SCHEMA,
    MATRIX,
    REFERENTIEL,
    REPRESENTATION,
    REVISION,
    REVISION_INDEX,
    CALIBRATION,
    CALIBRATION_INDEX,
    REVISION_CALIBRATION,
    CALIBRATION_CONTROL,
    GROUPE,
    CALQUE,
    CALAGE,
    REPERE,
    TRACE,
    DOCUMENT_FUNCTION,
    "DROP TRIGGER IF EXISTS calque_document_affaire ON implantation.calque",
    DOCUMENT_TRIGGER,
    CALIBRATION_FUNCTION,
    "DROP TRIGGER IF EXISTS revision_calibration_meme_referentiel ON implantation.revision_calibration",
    CALIBRATION_TRIGGER,
    *POINT_STATEMENTS,
    *GRAPHIC_STATEMENTS,
    *REVISION_PLAN_STATEMENTS,
    *PUBLICATION_STATEMENTS,
    *SPATIAL_STATEMENTS,
)


def install_implantation_schema(connection) -> None:
    for statement in IMPLANTATION_STATEMENTS:
        connection.execute(statement)
