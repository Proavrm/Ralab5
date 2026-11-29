"""Routes du dépôt documentaire FTP. Les droits sont contrôlés ici."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from api.auth import authorizations_for_user, get_current_user
from app.core.domain_connection import open_domain
from app.services.ftp_document_depot import (
    FtpDocumentError,
    FtpStorageError,
    complete_deposit,
    document_detail,
    list_documents,
    read_original,
    reconcile,
    storage_root,
)
from app.services.post_authorizations import cell_allowed

router = APIRouter()
MODULE = "referentiel_ftp"


def ensure_ftp(resolved: dict | None, action: str, confidentialite: str = "interne") -> None:
    if not cell_allowed(resolved, MODULE, action):
        raise HTTPException(status_code=403, detail="Cette action n'est pas ouverte pour votre poste.")
    if confidentialite == "confidentiel" and action == "view" and not cell_allowed(resolved, MODULE, "validate"):
        raise HTTPException(status_code=403, detail="Ce document confidentiel n'est pas ouvert pour votre poste.")


def _metadata(form: dict) -> dict:
    return {key: value for key, value in form.items() if str(value or "").strip()}


@router.get("/documents")
def get_documents(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        return {"documents": list_documents(connection)}
    finally:
        connection.close()


@router.get("/documents/{document_id}")
def get_document(document_id: int, current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        item = document_detail(connection, document_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()
    ensure_ftp(resolved, "view", item["document"]["confidentialite"])
    return item


@router.post("/documents")
def post_document(
    file: UploadFile = File(...),
    document_id: str = Form(""),
    titre: str = Form(""),
    origine: str = Form(""),
    confidentialite: str = Form(""),
    diffusion: str = Form(""),
    famille_id: str = Form(""),
    date_emission: str = Form(""),
    indice: str = Form(""),
    organisation_id: str = Form(""),
    laboratoire_id: str = Form(""),
    laboratoire_externe_id: str = Form(""),
    current=Depends(get_current_user),
):
    action = "update" if str(document_id or "").strip() else "create"
    ensure_ftp(authorizations_for_user(current), action)
    author = str(current.get("sub") or "").strip()
    connection = open_domain("core")
    try:
        return complete_deposit(
            connection,
            storage_root(),
            file.file,
            file.filename or "",
            author,
            _metadata({
                "document_id": document_id,
                "titre": titre,
                "origine": origine,
                "confidentialite": confidentialite,
                "diffusion": diffusion,
                "famille_id": famille_id,
                "date_emission": date_emission,
                "indice": indice,
                "organisation_id": organisation_id,
                "laboratoire_id": laboratoire_id,
                "laboratoire_externe_id": laboratoire_externe_id,
            }),
        )
    except FtpStorageError as exc:
        raise HTTPException(status_code=500, detail=exc.message) from exc
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/revisions/{revision_id}/fichier")
def get_revision_file(revision_id: int, current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        path, item = read_original(connection, storage_root(), revision_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()
    ensure_ftp(resolved, "view", item["document"]["confidentialite"])
    return FileResponse(path, media_type=item["revision"]["type_mime"], filename=item["revision"]["nom_original"])


@router.post("/reconcile")
def post_reconcile(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "validate")
    connection = open_domain("core")
    try:
        return reconcile(connection, storage_root())
    finally:
        connection.close()
