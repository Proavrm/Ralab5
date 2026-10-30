"""Compatibilité entre une règle de plan et un modèle de vérification.

Les libellés historiques restent en base. Cette règle dit seulement
quels modèles peuvent être proposés pour une règle donnée.
"""
from __future__ import annotations

from app.services.metrology_frequency import fold_text

FAMILY_CALIBRATION = "etalonnage"
FAMILY_INTERNAL = "verification_interne"
FAMILY_VERIFICATION = "verification"
FAMILY_OTHER = "autre"


def control_family(control_type: str | None) -> str:
    folded = fold_text(control_type or "")
    if "etalonnage" in folded:
        return FAMILY_CALIBRATION
    if ("verification" in folded or "controle" in folded) and "interne" in folded:
        return FAMILY_INTERNAL
    if "verification" in folded or "controle" in folded:
        return FAMILY_VERIFICATION
    return FAMILY_OTHER


def plan_accepts_template(plan_control_type: str | None, plan_mode: str | None, template_control_type: str | None) -> bool:
    """Un modèle de vérification interne n'est proposé que pour une vérification interne ou mixte."""
    plan_family = control_family(plan_control_type)
    template_family = control_family(template_control_type)
    mode = fold_text(plan_mode or "")
    if template_family == FAMILY_INTERNAL:
        if plan_family == FAMILY_CALIBRATION:
            return False
        if plan_family == FAMILY_INTERNAL:
            return True
        if plan_family == FAMILY_VERIFICATION:
            return mode in {"interne", "mixte"}
        return False
    if template_family == FAMILY_CALIBRATION:
        return plan_family == FAMILY_CALIBRATION
    if template_family == FAMILY_VERIFICATION:
        return plan_family in {FAMILY_VERIFICATION, FAMILY_INTERNAL} and mode != "externe"
    return plan_family == template_family


def types_match(equipment_type: str | None, template_type: str | None) -> bool:
    """Identité exacte du libellé, après normalisation.

    L'inclusion, le préfixe et toute proximité de texte ne sont pas une
    correspondance. Moule CBR n'accepte pas Moule CBR fendu.
    """
    left = fold_text(equipment_type or "")
    right = fold_text(template_type or "")
    return bool(left) and left == right
