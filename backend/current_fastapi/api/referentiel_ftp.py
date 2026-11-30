"""Routes du dépôt documentaire FTP. Les droits sont contrôlés ici."""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from api.auth import authorizations_for_user, get_current_user
from app.core.domain_connection import open_domain
from app.services.ftp_document_depot import (
    FtpDocumentError,
    FtpStorageError,
    complete_deposit,
    document_detail,
    list_documents,
    list_families,
    list_history,
    list_parameters,
    read_original,
    reconcile,
    storage_root,
)
from app.services.ftp_extraction import control, extraction_detail, store
from app.services.ftp_prompt import build_prompt
from app.services.post_authorizations import cell_allowed

router = APIRouter()
MODULE = "referentiel_ftp"


def ensure_ftp(resolved: dict | None, action: str, confidentialite: str = "interne") -> None:
    if not cell_allowed(resolved, MODULE, action):
        raise HTTPException(status_code=403, detail="Cette action n'est pas ouverte pour votre poste.")
    if confidentialite == "confidentiel" and not cell_allowed(resolved, MODULE, "validate"):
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


@router.get("/familles")
def get_families(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        return {"familles": list_families(connection)}
    finally:
        connection.close()


@router.get("/parametres")
def get_parameters(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        return {"parametres": list_parameters(connection)}
    finally:
        connection.close()


@router.get("/historique")
def get_history(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        return {"historique": list_history(connection)}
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


def _revision_confidentialite(connection, revision_id: int) -> str:
    row = connection.execute(
        """
        SELECT d.confidentialite
        FROM referentiel.revision_documentaire r
        JOIN referentiel.document d ON d.id = r.document_id
        WHERE r.id = %s
        """,
        (revision_id,),
    ).fetchone()
    if row is None:
        raise FtpDocumentError("Document introuvable.")
    return row[0]


def _result_body(body: dict) -> dict:
    if not isinstance(body, dict) or set(body) != {"resultat"}:
        raise HTTPException(status_code=400, detail="La requête doit contenir uniquement le résultat JSON.")
    return body["resultat"]


@router.get("/revisions/{revision_id}/prompt")
def get_prompt(revision_id: int, famille_code: str = Query(""), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "view", confidentialite)
        return build_prompt(connection, revision_id, famille_code)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/revisions/{revision_id}/extraction/controle")
def post_extraction_control(revision_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    payload = _result_body(body)
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "view", confidentialite)
        checked = control(connection, revision_id, payload)
        connection.rollback()
        return checked
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/revisions/{revision_id}/extraction")
def post_extraction(revision_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "update")
    payload = _result_body(body)
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "update", confidentialite)
        saved = store(connection, revision_id, payload, str(current.get("sub") or ""))
        connection.commit()
        return saved
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/revisions/{revision_id}/extractions")
def get_extractions(revision_id: int, current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "view", confidentialite)
        from app.services.ftp_extraction import list_extractions
        return {"extractions": list_extractions(connection, revision_id)}
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/extractions/{extraction_id}")
def get_extraction(extraction_id: int, current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        item = extraction_detail(connection, extraction_id)
        confidentialite = _revision_confidentialite(connection, item["revision_id"])
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()
    ensure_ftp(resolved, "view", confidentialite)
    return item
