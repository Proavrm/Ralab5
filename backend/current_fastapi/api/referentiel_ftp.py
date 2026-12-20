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
def get_parameters(q: str = Query(""), famille: str = Query(""), actif: str = Query(""), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import list_catalogue
        return list_catalogue(connection, q, famille, actif)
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
    usage: str = Form(""),
    nature_depot: str = Form(""),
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
                "usage": usage,
                "nature_depot": nature_depot,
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


@router.get("/revisions/{revision_id}/prompt-catalogue")
def get_catalogue_prompt(revision_id: int, current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_prompt import build_catalogue_prompt
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "view", confidentialite)
        return build_catalogue_prompt(connection, revision_id)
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


@router.get("/produits")
def get_products(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import list_products
        return {"produits": list_products(connection)}
    finally:
        connection.close()


@router.get("/produits/{product_id}")
def get_product(product_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import product_sheet
        return product_sheet(connection, product_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/produits/{product_id}/exploitation")
def get_product_exploitation(product_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_exploitation import product_exploitation
        return product_exploitation(connection, product_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/utilisations")
def post_utilisation(body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_exploitation import record_utilisation
        saved = record_utilisation(
            connection,
            int(body.get("version_id")),
            str(body.get("consommateur") or ""),
            body.get("caracteristiques") or [],
        )
        connection.commit()
        return saved
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except (TypeError, ValueError) as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail="Version technique absente.") from exc
    finally:
        connection.close()


@router.get("/produits/{product_id}/retrait")
def get_product_withdrawal(product_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "validate")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import withdrawal_preview
        return withdrawal_preview(connection, product_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/produits/{product_id}/retrait")
def post_product_withdrawal(product_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "validate")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import withdraw_published
        return withdraw_published(connection, product_id, str(current.get("sub") or ""), str(body.get("motif") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/produits/{product_id}/correction")
def post_product_correction(product_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import begin_correction
        return begin_correction(connection, product_id, str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/produits/{product_id}/correction/abandon")
def post_product_correction_abandon(product_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import abandon_correction
        return abandon_correction(connection, product_id, str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/produits/{product_id}/correction/publier")
def post_product_correction_publish(product_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "validate")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import publish_correction
        return publish_correction(connection, product_id, str(current.get("sub") or ""), str(body.get("motif") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/produits/{product_id}/disponibilite")
def post_product_availability(product_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "validate")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import set_availability
        return set_availability(
            connection,
            product_id,
            str(current.get("sub") or ""),
            str(body.get("motif") or ""),
            bool(body.get("suspendue")),
        )
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/produits/{product_id}/versions")
def post_product_version(product_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import prepare_next_version
        return prepare_next_version(connection, product_id, str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/organisations")
def get_organisations(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import list_organisations
        return list_organisations(connection)
    finally:
        connection.close()


def _annuaire_call(action: str, callback, current):
    ensure_ftp(authorizations_for_user(current), action)
    connection = open_domain("core")
    try:
        return callback(connection, str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/annuaire")
def get_directory(current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import list_directory
        return list_directory(connection)
    finally:
        connection.close()


@router.get("/bibliotheque/facettes")
def get_library_facets(
    current=Depends(get_current_user),
    dimension: str = "family",
    q: str = "",
    famille: str = "",
    categorie: str = "",
    type: str = "",
    site: int = 0,
    organisation: int = 0,
    catalogue: int = 0,
    statut: str = "all",
    avec_vides: str = "",
):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_bibliotheque import library_facets
        return library_facets(connection, dimension, {
            "q": q, "famille": famille, "categorie": categorie, "type": type, "site": site,
            "organisation": organisation, "catalogue": catalogue, "statut": statut,
            "avec_vides": avec_vides,
        })
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/bibliotheque/entrees")
def get_library_entries(
    current=Depends(get_current_user),
    q: str = "",
    famille: str = "",
    categorie: str = "",
    type: str = "",
    site: int = 0,
    organisation: int = 0,
    catalogue: int = 0,
    statut: str = "all",
    ids: str = "",
    limit: int = 40,
    offset: int = 0,
):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_bibliotheque import library_entries
        return library_entries(connection, {
            "q": q, "famille": famille, "categorie": categorie, "type": type, "site": site,
            "organisation": organisation, "catalogue": catalogue, "statut": statut,
            "ids": ids, "limit": limit, "offset": offset,
        })
    finally:
        connection.close()


@router.get("/recherche")
def get_search(current=Depends(get_current_user), q: str = "", famille: str = "", categorie: str = "", fabricant: str = "", fournisseur: str = "", site: str = "", code: str = ""):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import search_fiches
        return search_fiches(connection, {
            "q": q, "famille": famille, "categorie": categorie, "fabricant": fabricant,
            "fournisseur": fournisseur, "site": site, "code": code,
        })
    finally:
        connection.close()


@router.get("/organisations/{organisation_id}")
def get_organisation(organisation_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import organisation_sheet
        return organisation_sheet(connection, organisation_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/organisations")
def post_organisation(body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import create_organisation
    return _annuaire_call("create", lambda connection, author: create_organisation(connection, body, author), current)


@router.patch("/organisations/{organisation_id}")
def patch_organisation(organisation_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import update_organisation
    return _annuaire_call("update", lambda connection, author: update_organisation(connection, organisation_id, body, author), current)


@router.post("/organisations/{organisation_id}/contacts")
def post_contact(organisation_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import add_contact
    return _annuaire_call("update", lambda connection, author: add_contact(connection, organisation_id, body, author), current)


@router.get("/sites/{site_id}")
def get_site(site_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import site_sheet
        return site_sheet(connection, site_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/sites/{site_id}/catalogues")
def get_site_catalogues(site_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import site_catalogues
        return {"catalogues": site_catalogues(connection, site_id)}
    finally:
        connection.close()


@router.post("/sites")
def post_site(body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import create_site
    return _annuaire_call("create", lambda connection, author: create_site(connection, body, author), current)


@router.post("/sites/{site_id}/organisations")
def post_site_organisation(site_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import add_site_organisation
    return _annuaire_call("update", lambda connection, author: add_site_organisation(connection, site_id, body, author), current)


@router.post("/sites/{site_id}/informations")
def post_site_information(site_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import add_site_information
    return _annuaire_call("update", lambda connection, author: add_site_information(connection, site_id, body, author), current)


@router.patch("/sites/{site_id}")
def patch_site(site_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import update_site
    return _annuaire_call("update", lambda connection, author: update_site(connection, site_id, body, author), current)


@router.patch("/sites/{site_id}/informations/{information_id}")
def patch_site_information(site_id: int, information_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import update_site_information
    return _annuaire_call(
        "update",
        lambda connection, author: update_site_information(connection, site_id, information_id, body, author),
        current,
    )


@router.patch("/sites/{site_id}/organisations")
def patch_site_organisation(site_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import change_site_organisation
    return _annuaire_call("update", lambda connection, author: change_site_organisation(connection, site_id, body, author), current)


@router.post("/sites/{site_id}/organisations/retrait")
def post_site_organisation_removal(site_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import remove_site_organisation
    return _annuaire_call("update", lambda connection, author: remove_site_organisation(connection, site_id, body, author), current)


@router.post("/sites/{site_id}/produits")
def post_site_product(site_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import link_site_product
    return _annuaire_call("update", lambda connection, author: link_site_product(connection, site_id, body, author), current)


def _deposit_linked(file: UploadFile, nature: str, target: dict, sheet, current):
    from app.services.ftp_annuaire import DOCUMENT_NATURES, link_document
    chosen = str(nature or "autre").strip() or "autre"
    if chosen not in DOCUMENT_NATURES:
        raise HTTPException(status_code=400, detail="Nature documentaire inconnue.")
    ensure_ftp(authorizations_for_user(current), "create")
    author = str(current.get("sub") or "").strip()
    connection = open_domain("core")
    try:
        deposited = complete_deposit(
            connection,
            storage_root(),
            file.file,
            file.filename or "",
            author,
            {"usage": "justificatif", "titre": file.filename or "", "origine": "inconnue", "confidentialite": "interne"},
        )
        link_document(connection, {"revision_id": deposited["revision"]["id"], "nature": chosen, **target}, author)
        return sheet(connection)
    except FtpStorageError as exc:
        raise HTTPException(status_code=500, detail=exc.message) from exc
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/sites/{site_id}/documents")
def post_site_document(
    site_id: int,
    file: UploadFile = File(...),
    nature: str = Form("autre"),
    current=Depends(get_current_user),
):
    from app.services.ftp_annuaire import site_sheet
    return _deposit_linked(file, nature, {"site_id": site_id}, lambda connection: site_sheet(connection, site_id), current)


@router.post("/organisations/{organisation_id}/documents")
def post_organisation_document(
    organisation_id: int,
    file: UploadFile = File(...),
    nature: str = Form("autre"),
    current=Depends(get_current_user),
):
    from app.services.ftp_annuaire import organisation_sheet
    return _deposit_linked(
        file, nature, {"organisation_id": organisation_id},
        lambda connection: organisation_sheet(connection, organisation_id), current,
    )


@router.post("/catalogues/{catalogue_id}/documents")
def post_catalogue_document(
    catalogue_id: int,
    file: UploadFile = File(...),
    nature: str = Form("autre"),
    current=Depends(get_current_user),
):
    from app.services.ftp_annuaire import catalogue_sheet
    return _deposit_linked(
        file, nature, {"catalogue_id": catalogue_id},
        lambda connection: catalogue_sheet(connection, catalogue_id), current,
    )


@router.get("/revisions-disponibles")
def get_available_revisions(q: str = "", current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import list_revisions
        return list_revisions(connection, q)
    finally:
        connection.close()


@router.post("/laboratoires-externes")
def post_external_laboratory(body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import create_external_laboratory
    return _annuaire_call("create", lambda connection, author: create_external_laboratory(connection, body, author), current)


@router.get("/references/{reference_id}/dossier")
def get_reference_dossier(reference_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_dossier import reference_dossier
        return reference_dossier(connection, reference_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/produits/{produit_id}/dossier")
def get_product_dossier(produit_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_dossier import product_dossier
        return product_dossier(connection, produit_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/suivi-documentaire")
def post_documentary_followup(body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    author = str(current.get("sub") or "").strip()
    connection = open_domain("core")
    try:
        from app.services.ftp_dossier import record_suivi
        return record_suivi(connection, body, author)
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/catalogues/{catalogue_id}")
def get_catalogue(catalogue_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "view")
    connection = open_domain("core")
    try:
        from app.services.ftp_annuaire import catalogue_sheet
        return catalogue_sheet(connection, catalogue_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/catalogues")
def post_catalogue(body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import create_catalogue
    return _annuaire_call("create", lambda connection, author: create_catalogue(connection, body, author), current)


@router.patch("/catalogues/{catalogue_id}")
def patch_catalogue(catalogue_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import update_catalogue
    return _annuaire_call("update", lambda connection, author: update_catalogue(connection, catalogue_id, body, author), current)


@router.post("/catalogues/{catalogue_id}/references")
def post_reference(catalogue_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import add_reference
    return _annuaire_call("create", lambda connection, author: add_reference(connection, catalogue_id, body, author), current)


@router.patch("/catalogues/{catalogue_id}/references/{reference_id}")
def patch_reference(catalogue_id: int, reference_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import update_reference
    return _annuaire_call(
        "update",
        lambda connection, author: update_reference(connection, catalogue_id, reference_id, body, author),
        current,
    )


@router.post("/catalogues/{catalogue_id}/references/{reference_id}/ftp")
def post_reference_ftp(catalogue_id: int, reference_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import attach_existing_ftp
    if not body.get("produit_id"):
        raise HTTPException(status_code=400, detail="Aucune FTP publiée n'a été choisie.")
    return _annuaire_call(
        "update",
        lambda connection, author: attach_existing_ftp(connection, catalogue_id, reference_id, int(body.get("produit_id")), author),
        current,
    )


@router.delete("/catalogues/{catalogue_id}/references/{reference_id}/ftp")
def delete_reference_ftp(catalogue_id: int, reference_id: int, current=Depends(get_current_user)):
    from app.services.ftp_annuaire import detach_reference_ftp
    return _annuaire_call(
        "update",
        lambda connection, author: detach_reference_ftp(connection, catalogue_id, reference_id, author),
        current,
    )


@router.post("/catalogues/import/excel")
def post_new_catalogue_excel(file: UploadFile = File(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_import import preview_excel
        return preview_excel(connection, file.file.read())
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/catalogues/import/controle")
def post_new_catalogue_control(body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_import import control_catalogue_json
        return control_catalogue_json(connection, body.get("resultat") if isinstance(body, dict) else None)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/catalogues/import")
def post_new_catalogue_import(body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_catalogue_import import begin_catalogue_import
    return _annuaire_call("create", lambda connection, author: begin_catalogue_import(connection, body, author), current)


@router.post("/catalogues/{catalogue_id}/import/excel")
def post_catalogue_excel(catalogue_id: int, file: UploadFile = File(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_import import preview_excel
        from app.services.ftp_annuaire import catalogue_sheet
        catalogue_sheet(connection, catalogue_id)
        return preview_excel(connection, file.file.read())
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/catalogues/{catalogue_id}/import/controle")
def post_catalogue_control(catalogue_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_import import control_catalogue_json
        from app.services.ftp_annuaire import catalogue_sheet
        catalogue_sheet(connection, catalogue_id)
        return control_catalogue_json(connection, body.get("resultat") if isinstance(body, dict) else None)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/catalogues/{catalogue_id}/import")
def post_catalogue_import(catalogue_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_catalogue_import import commit_catalogue_import
    return _annuaire_call(
        "create",
        lambda connection, author: commit_catalogue_import(connection, catalogue_id, body, author),
        current,
    )


@router.delete("/catalogues/{catalogue_id}")
def delete_catalogue(catalogue_id: int, current=Depends(get_current_user)):
    from app.services.ftp_annuaire import delete_empty_catalogue
    return _annuaire_call("update", lambda connection, author: delete_empty_catalogue(connection, catalogue_id, author), current)


@router.post("/liens-documentaires")
def post_document_link(body: dict = Body(...), current=Depends(get_current_user)):
    from app.services.ftp_annuaire import link_document
    return _annuaire_call("update", lambda connection, author: link_document(connection, body, author), current)


@router.post("/familles")
def post_family(body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import add_family
        created = add_family(connection, body.get("code"), body.get("libelle"))
        connection.commit()
        return created
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/categories")
def post_category(body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import add_category
        created = add_category(connection, body.get("famille_code"), body.get("code"), body.get("libelle"))
        connection.commit()
        return created
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/parametres")
def post_parameter(body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import add_parameter
        created = add_parameter(connection, body)
        connection.commit()
        return created
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/parametres/{code}/synonymes")
def post_synonym(code: str, body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import add_synonym
        created = add_synonym(
            connection, code, body.get("libelle"), body.get("famille_code") or "",
            body.get("categorie_code") or "", body.get("methode") or "",
        )
        connection.commit()
        return created
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/parametres/{code}/unites")
def post_unit(code: str, body: dict = Body(...), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import add_unit
        created = add_unit(connection, code, body.get("symbole"), body.get("grandeur") or "", bool(body.get("reference")))
        connection.commit()
        return created
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/parametres/{code}/desactiver")
def post_deactivate(code: str, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_catalogue_store import deactivate_parameter
        updated = deactivate_parameter(connection, code)
        connection.commit()
        return updated
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/fiches-manuelles")
def post_manual_sheet(body: dict | None = Body(None), current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "create")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import create_manual_sheet
        payload = body or {}
        return create_manual_sheet(connection, str(current.get("sub") or ""), str(payload.get("designation") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/revisions/{revision_id}/saisie-manuelle")
def post_manual_transcription(revision_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import begin_manual_transcription
        return begin_manual_transcription(connection, int(revision_id), str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.delete("/revisions/{revision_id}/brouillon")
def delete_draft(revision_id: int, current=Depends(get_current_user)):
    ensure_ftp(authorizations_for_user(current), "update")
    connection = open_domain("core")
    try:
        from app.services.ftp_verification import delete_unpublished_draft
        return delete_unpublished_draft(connection, int(revision_id), str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.get("/revisions/{revision_id}/verification")
def get_verification(revision_id: int, extraction_id: int | None = Query(None), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "view", confidentialite)
        from app.services.ftp_verification import open_verification
        return open_verification(connection, revision_id, extraction_id)
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.put("/revisions/{revision_id}/verification")
def put_verification(revision_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "update")
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "update", confidentialite)
        from app.services.ftp_verification import save_draft
        return save_draft(
            connection, revision_id, int(body.get("extraction_id")),
            str(current.get("sub") or ""), body.get("contenu") or {},
        )
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/revisions/{revision_id}/verification/reinterpretation")
def post_reinterpret(revision_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "view")
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "view", confidentialite)
        from app.services.ftp_verification import open_verification, refresh_correspondences
        opened = open_verification(connection, revision_id, int(body.get("extraction_id")))
        source = body.get("contenu") if isinstance(body.get("contenu"), dict) else opened["contenu"]
        return {"contenu": refresh_correspondences(source, connection)}
    except FtpDocumentError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()


@router.post("/revisions/{revision_id}/verification/publier")
def post_publish(revision_id: int, body: dict = Body(...), current=Depends(get_current_user)):
    resolved = authorizations_for_user(current)
    ensure_ftp(resolved, "validate")
    connection = open_domain("core")
    try:
        confidentialite = _revision_confidentialite(connection, revision_id)
        ensure_ftp(resolved, "validate", confidentialite)
        from app.services.ftp_verification import publish
        return publish(connection, revision_id, int(body.get("extraction_id")), str(current.get("sub") or ""))
    except FtpDocumentError as exc:
        connection.rollback()
        raise HTTPException(status_code=400, detail=exc.message) from exc
    finally:
        connection.close()
