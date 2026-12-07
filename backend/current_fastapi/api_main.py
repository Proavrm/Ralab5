"""
api_main.py
FastAPI entry point for RaLab5.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import PlainTextResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.auth import require_module_http, require_module_view, require_permission
from api.admin import router as admin_router
from api.affaires import router as affaires_router
from api.contacts import router as contacts_router
from api.audits import router as audits_router
from api.auth import router as auth_router
from api.demande_preparation import router as demande_preparation_router
from api.demandes import router as demandes_router
from api.demandes_rst import router as demandes_rst_router
from api.dst import router as dst_router
from api.essais import router as essais_router
from api.import_audit_post_import import router as audit_post_import_router
from api.import_historique_labo import router as import_historique_labo_router
from api.import_essais_de import router as import_essais_de_router
from api.import_essais_sc import router as import_essais_sc_router
from api.photos import router as photos_router
from api.import_regularisation_affaires import router as regularisation_affaires_router
from api.interventions import router as interventions_router
from api.intervention_campaigns import router as intervention_campaigns_router
from api.intervention_requalification import router as intervention_requalification_router
from api.passations import router as passations_router
from api.planning import router as planning_router
from api.feuille_mission import router as feuille_mission_router
from api.g3 import router as g3_router
from api.calculs import router as calculs_router
from api.avis_technique import router as avis_technique_router
from api.plans_implantation import router as plans_implantation_router
from api.implantation import router as implantation_router
from api.implantation_raccord import router as implantation_raccord_router
from api.atelier import router as atelier_router
from api.nivellements import router as nivellements_router
from api.feuilles_terrain import router as feuilles_terrain_router
from api.consultation import router as consultation_router
from api.qualite import router as qualite_router
from api.work_inbox import router as work_inbox_router
from app.core.database import ensure_ralab5_schema
from app.core.db_engine import selected_engine
from app.middleware.require_auth_middleware import RequireAuthMiddleware
from api.affaires_manual_correction_simple import router as affaires_manual_correction_simple_router
from api.reference_sources import router as reference_sources_router
from api.reference_affaires import router as reference_affaires_router
from api.reference_etudes import router as reference_etudes_router
from api.rapports_validation import router as rapports_validation_router
from api.referentiel_ftp import router as referentiel_ftp_router

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STORAGE_DIR = PROJECT_ROOT / "storage"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "react" / "dist"
FRONTEND_INDEX_FILE = FRONTEND_DIST_DIR / "index.html"
FRONTEND_ASSETS_DIR = FRONTEND_DIST_DIR / "assets"
SPA_RESERVED_PREFIXES = ("api", "docs", "redoc", "openapi.json", "storage")
DEFAULT_ALLOWED_ORIGINS = "http://localhost:5174,http://127.0.0.1:5174,http://localhost:8010,http://127.0.0.1:8010"
FRONTEND_HTML_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}
FRONTEND_ASSET_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
}


def _parse_csv_env(name: str, default: str) -> list[str]:
    raw = os.environ.get(name, default)
    values = [item.strip() for item in raw.split(",") if item.strip()]
    return values or [default]


def _frontend_is_built() -> bool:
    return FRONTEND_INDEX_FILE.exists()


def _frontend_response(file_path: Path) -> FileResponse:
    resolved_path = file_path.resolve()
    headers: dict[str, str] = {}

    if resolved_path.suffix == ".html":
        headers = FRONTEND_HTML_HEADERS
    elif resolved_path.is_relative_to(FRONTEND_ASSETS_DIR.resolve()):
        headers = FRONTEND_ASSET_HEADERS

    return FileResponse(resolved_path, headers=headers)


def _serve_frontend_path(relative_path: str = "") -> FileResponse:
    if not _frontend_is_built():
        raise HTTPException(status_code=404, detail="Frontend build not found.")

    dist_dir = FRONTEND_DIST_DIR.resolve()
    normalized_path = relative_path.strip("/")

    if not normalized_path:
        return _frontend_response(FRONTEND_INDEX_FILE)

    candidate = (dist_dir / normalized_path).resolve()
    if not candidate.is_relative_to(dist_dir):
        raise HTTPException(status_code=404, detail="Not found.")

    if candidate.is_file():
        return _frontend_response(candidate)

    return _frontend_response(FRONTEND_INDEX_FILE)

app = FastAPI(
    title="RaLab5 API",
    version="0.1.0-beta.1",
    description="Geotechnical laboratory management API for RaLab5",
    docs_url="/docs",
    redoc_url="/redoc",
)

allowed_hosts = _parse_csv_env("RALAB_ALLOWED_HOSTS", "*")
allowed_origins = _parse_csv_env("RALAB_ALLOWED_ORIGINS", DEFAULT_ALLOWED_ORIGINS)

if allowed_hosts != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequireAuthMiddleware)

ToolsUser = Depends(require_permission("view_tools"))


def _module(*codes: str):
    return [Depends(require_module_http(*codes))]


def _module_view(*codes: str):
    return [Depends(require_module_view(*codes))]


_AFFAIRES = _module("affaires_rst")
_REFERENTIELS = _module("referentiels")
_G3 = _module("g3_calculs")
_LABO = _module("laboratoire")
_SHARED_DOSSIERS = _module("admin", "affaires_rst", "referentiels")

app.include_router(auth_router, prefix="/api/auth", tags=["Auth"])
app.include_router(admin_router, prefix="/api/admin", tags=["Admin"])
app.include_router(demandes_router, prefix="/api/demandes", tags=["Demandes"], dependencies=_AFFAIRES)
app.include_router(dst_router, prefix="/api/dst", tags=["DST"], dependencies=_REFERENTIELS)
app.include_router(planning_router, prefix="/api/planning", tags=["Planning"], dependencies=_module("pilotage"))
app.include_router(feuille_mission_router, prefix="/api/feuille-mission", tags=["Feuille mission"], dependencies=_module("pilotage"))
app.include_router(g3_router, prefix="/api/g3", tags=["G3"], dependencies=_G3)
app.include_router(calculs_router, prefix="/api/calculs", tags=["Calculs"], dependencies=_G3)
app.include_router(avis_technique_router, prefix="/api/avis-technique", tags=["Avis technique"], dependencies=_G3)
app.include_router(affaires_router, prefix="/api/affaires", tags=["Affaires RST"], dependencies=_AFFAIRES)
app.include_router(contacts_router, prefix="/api/contacts", tags=["Contacts"], dependencies=_SHARED_DOSSIERS)
app.include_router(passations_router, prefix="/api/passations", tags=["Passations"], dependencies=_AFFAIRES)
app.include_router(demande_preparation_router, prefix="/api/demandes_rst", tags=["Demandes RST Configuration"], dependencies=_AFFAIRES)
app.include_router(demandes_rst_router, prefix="/api/demandes_rst", tags=["Demandes RST"], dependencies=_AFFAIRES)
app.include_router(interventions_router, prefix="/api/interventions", tags=["Interventions"], dependencies=_LABO)
app.include_router(intervention_campaigns_router, prefix="/api/intervention-campaigns", tags=["Intervention Campaigns"], dependencies=_LABO)
app.include_router(intervention_requalification_router, prefix="/api/intervention-requalification", tags=["Intervention Requalification"], dependencies=_LABO)
app.include_router(audits_router, prefix="/api/audits", tags=["Audits"], dependencies=_module("qualite"))
app.include_router(essais_router, prefix="/api/essais", tags=["Essais"], dependencies=_LABO)
app.include_router(plans_implantation_router, prefix="/api/plans-implantation", tags=["Plans implantation"], dependencies=_LABO)
app.include_router(implantation_router, prefix="/api/implantation", tags=["Implantation"], dependencies=_LABO)
app.include_router(implantation_raccord_router, prefix="/api/implantation", tags=["Implantation"], dependencies=_LABO)
app.include_router(atelier_router, prefix="/api/atelier", tags=["Atelier"], dependencies=_LABO)
app.include_router(nivellements_router, prefix="/api/nivellements", tags=["Nivellements"], dependencies=_LABO)
app.include_router(feuilles_terrain_router, prefix="/api/feuilles-terrain", tags=["Feuilles terrain"], dependencies=_LABO)
app.include_router(consultation_router, prefix="/api/consultation", tags=["Consultation"], dependencies=_LABO)
app.include_router(qualite_router, prefix="/api/qualite", tags=["Qualité"], dependencies=_module("qualite"))
app.include_router(work_inbox_router, prefix="/api/work/inbox", tags=["Work Inbox"], dependencies=_module_view("pilotage"))
app.include_router(import_historique_labo_router, prefix="/api/import-historique-labo", tags=["Import Historique Labo"], dependencies=[ToolsUser])
app.include_router(import_essais_de_router, prefix="/api/import-essais-de", tags=["Import Essais DE"], dependencies=[ToolsUser])
app.include_router(import_essais_sc_router, dependencies=[ToolsUser])
app.include_router(photos_router, dependencies=_module("laboratoire", "g3_calculs", "affaires_rst"))
app.include_router(audit_post_import_router, prefix="/api/audit-post-import", tags=["Audit Post-Import"], dependencies=[ToolsUser])
app.include_router(regularisation_affaires_router, prefix="/api/regularisation-affaires", tags=["Regularisation Affaires"], dependencies=[ToolsUser])
app.include_router(affaires_manual_correction_simple_router,prefix="/api/affaires-manual-correction-simple",tags=["Affaires Manual Correction Simple"],dependencies=[ToolsUser],)
app.include_router(reference_sources_router, prefix="/api/reference-sources", tags=["Reference Sources"], dependencies=_module("referentiels", "laboratoire", "g3_calculs", "affaires_rst"))
app.include_router(reference_affaires_router, prefix="/api/reference-affaires", tags=["Reference Affaires"], dependencies=_module("referentiels", "affaires_rst", "g3_calculs"))
app.include_router(reference_etudes_router, prefix="/api/reference-etudes", tags=["Reference Etudes"], dependencies=_REFERENTIELS)
app.include_router(
    rapports_validation_router,
    prefix="/api/rapports/validation",
    tags=["Rapports Validation"],
    dependencies=_module("laboratoire", "affaires_rst", "admin"),
)
app.include_router(referentiel_ftp_router, prefix="/api/referentiel-ftp", tags=["Référentiel FTP"])

class PhotoSafeStaticFiles(StaticFiles):
    """Serve documents and plans, never the immutable photo archive."""

    async def get_response(self, path: str, scope):
        from app.services.photo_archive import resolved_path_is_blocked_photo

        normalized = str(path or "").replace("\\", "/").lstrip("/")
        if normalized == "referentiel/ftp" or normalized.startswith("referentiel/ftp/"):
            return PlainTextResponse("Not found", status_code=404)
        if resolved_path_is_blocked_photo(Path(self.directory), path):
            return PlainTextResponse("Not found", status_code=404)
        return await super().get_response(path, scope)


# ── Static files: storage folder (plans, images, etc.) ──────────────────────
if STORAGE_DIR.exists():
    app.mount("/storage", PhotoSafeStaticFiles(directory=str(STORAGE_DIR)), name="storage")
    app.mount("/api/storage", PhotoSafeStaticFiles(directory=str(STORAGE_DIR)), name="api-storage")

@app.on_event("startup")
def startup_event() -> None:
    from app.runtime_identity import capture_backend_identity

    capture_backend_identity()
    ensure_ralab5_schema()
    try:
        from app.repositories.avis_technique_repository import AvisTechniqueRepository

        AvisTechniqueRepository().seed_templates_from_disk(force=False)
    except Exception:
        pass


@app.get("/api/status", tags=["Status"])
def status() -> dict[str, str | bool | None]:
    from app.runtime_identity import public_status_identity

    payload: dict[str, str | bool | None] = {
        "status": "ok",
        "app": "RaLab5 API",
        "version": "0.1.0-beta.1",
        "frontend_built": _frontend_is_built(),
        "auth_mode": os.environ.get("RALAB_AUTH_MODE", "passwordless"),
        "db_engine": selected_engine(),
    }
    payload.update(public_status_identity())
    return payload


@app.get("/", include_in_schema=False, response_model=None)
def root():
    if _frontend_is_built():
        return _frontend_response(FRONTEND_INDEX_FILE)

    return {
        "status": "ok",
        "app": "RaLab5 API",
        "version": "0.1.0-beta.1",
    }


@app.get("/{full_path:path}", include_in_schema=False, response_model=None)
def spa_fallback(full_path: str):
    normalized_path = full_path.strip("/")

    if any(
        normalized_path == prefix or normalized_path.startswith(f"{prefix}/")
        for prefix in SPA_RESERVED_PREFIXES
    ):
        raise HTTPException(status_code=404, detail="Not found.")

    return _serve_frontend_path(normalized_path)
