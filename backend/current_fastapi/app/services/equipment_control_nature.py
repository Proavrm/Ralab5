"""Nature d'un contrôle, lue sur son libellé.

Le plan métrologique n'est pas modifié. Cette lecture distingue seulement
un étalonnage, une vérification dimensionnelle, un contrôle d'état et un consommable.
"""
from __future__ import annotations

from app.services.metrology_control_compatibility import (
    FAMILY_CALIBRATION,
    FAMILY_INTERNAL,
    FAMILY_VERIFICATION,
    control_family,
)
from app.services.metrology_frequency import fold_text

NATURE_METROLOGY = "metrologique"
NATURE_DIMENSION = "dimensionnelle"
NATURE_CONDITION = "etat"
NATURE_CONSUMABLE = "consommable"
NATURE_VERIFICATION = "verification"
NATURE_OTHER = "autre"


def control_nature(control_type: str | None) -> str:
    folded = fold_text(control_type)
    if not folded:
        return NATURE_OTHER
    if any(token in folded for token in ("consommable", "bille", "sable")):
        return NATURE_CONSUMABLE
    if "dimension" in folded:
        return NATURE_DIMENSION
    if any(token in folded for token in ("etat", "visuel", "aspect")):
        return NATURE_CONDITION
    if "metrolog" in folded or control_family(control_type) == FAMILY_CALIBRATION:
        return NATURE_METROLOGY
    if control_family(control_type) in {FAMILY_VERIFICATION, FAMILY_INTERNAL}:
        return NATURE_VERIFICATION
    return NATURE_OTHER
