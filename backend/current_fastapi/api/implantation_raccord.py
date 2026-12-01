"""Raccordement intervention–représentation.

Le module laboratoire autorise la lecture et l'écriture, comme le reste
d'Implantation. La consultation ne crée ni association ni nivellement.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from api.auth import get_current_user
from api.implantation import _actor, _call
from app.services.implantation_intervention import (
    associate_representation,
    dissociate_representation,
    list_intervention_representations,
)

router = APIRouter()


class AssociationRepresentationPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    representation_id: int


@router.get("/interventions/{intervention_id}/representations")
def get_intervention_representations(intervention_id: int, _current=Depends(get_current_user)):
    return _call(lambda: list_intervention_representations(intervention_id))


@router.post("/interventions/{intervention_id}/representations")
def post_intervention_representation(
    intervention_id: int,
    body: AssociationRepresentationPayload,
    current=Depends(get_current_user),
):
    return _call(lambda: associate_representation(intervention_id, body.representation_id, _actor(current)))


@router.delete("/interventions/{intervention_id}/representations/{representation_id}")
def delete_intervention_representation(
    intervention_id: int,
    representation_id: int,
    _current=Depends(get_current_user),
):
    return _call(lambda: dissociate_representation(intervention_id, representation_id))
