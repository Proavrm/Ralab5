"""
api/auth.py
Router FastAPI — Autenticação
Fluxo: Windows USERNAME → match security.db → JWT token

Endpoints:
  GET  /api/auth/hint     → USERNAME do Windows (auto-detecção)
  GET  /api/auth/users    → lista de utilizadores activos (para fallback)
  POST /api/auth/login    → login por username/email → JWT
  GET  /api/auth/me       → perfil do utilizador autenticado
  POST /api/auth/logout   → invalida token (client-side)
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.responsible_labo import with_responsible_labo_permissions
from app.repositories.security_repository import SecurityRepository
from app.services.post_authorizations import (
    cell_allowed,
    is_authorization_grantor,
    module_http_allowed,
    resolve_authorizations,
)

router = APIRouter()
security = HTTPBearer(auto_error=False)

# ── Configuração auth / JWT ──────────────────────────────────────────────────
AUTH_MODE_ENV_VAR = "RALAB_AUTH_MODE"
AUTH_MODE_PASSWORDLESS = "passwordless"
AUTH_MODE_PROXY = "proxy"
AUTH_MODE_ACCESS_KEY = "access_key"
AUTH_MODES = {AUTH_MODE_PASSWORDLESS, AUTH_MODE_PROXY, AUTH_MODE_ACCESS_KEY}
AUTH_MODE = os.environ.get(AUTH_MODE_ENV_VAR, AUTH_MODE_PASSWORDLESS).strip().lower() or AUTH_MODE_PASSWORDLESS

if AUTH_MODE not in AUTH_MODES:
    raise RuntimeError(
        f"{AUTH_MODE_ENV_VAR} must be one of {sorted(AUTH_MODES)}. Current value: {AUTH_MODE!r}."
    )

PROXY_AUTH_HEADERS_ENV_VAR = "RALAB_PROXY_AUTH_HEADERS"
PROXY_AUTH_HEADERS = tuple(
    header.strip().lower()
    for header in os.environ.get(
        PROXY_AUTH_HEADERS_ENV_VAR,
        "Cf-Access-Authenticated-User-Email,X-Forwarded-Email,X-Auth-Request-Email,X-Forwarded-User,X-Auth-Request-User",
    ).split(",")
    if header.strip()
)
CLOUDFLARE_ACCESS_JWT_HEADER = "cf-access-jwt-assertion"
CLOUDFLARE_ACCESS_COOKIE = "CF_Authorization"
CLOUDFLARE_ACCESS_ISSUER_SUFFIX = ".cloudflareaccess.com"
ACCESS_TEAM_ENV_VAR = "RALAB_ACCESS_TEAM"
ACCESS_AUD_ENV_VAR = "RALAB_ACCESS_AUD"
ACCESS_CLOCK_LEEWAY_SECONDS = 30

ACCESS_KEY_ENV_VAR = "RALAB_ACCESS_KEY"
ACCESS_KEY_ALLOWED_EMAILS_ENV_VAR = "RALAB_ACCESS_KEY_ALLOWED_EMAILS"
ACCESS_KEY_ALLOW_ALL_TOKEN = "*"
ACCESS_KEY = os.environ.get(ACCESS_KEY_ENV_VAR, "")
ACCESS_KEY_ALLOWED_EMAILS_RAW = {
    item.strip().lower()
    for item in os.environ.get(ACCESS_KEY_ALLOWED_EMAILS_ENV_VAR, "").split(",")
    if item.strip()
}
ACCESS_KEY_ALLOW_ALL = ACCESS_KEY_ALLOW_ALL_TOKEN in ACCESS_KEY_ALLOWED_EMAILS_RAW
ACCESS_KEY_ALLOWED_EMAILS = {
    item
    for item in ACCESS_KEY_ALLOWED_EMAILS_RAW
    if item != ACCESS_KEY_ALLOW_ALL_TOKEN
}

PRESENTATION_ADMIN_ROLE_ENV_VAR = "RALAB_PRESENTATION_ADMIN_ROLE"
PRESENTATION_ADMIN_ROLE = os.environ.get(PRESENTATION_ADMIN_ROLE_ENV_VAR, "").strip().lower()

JWT_SECRET_ENV_VAR = "RALAB_JWT_SECRET"
JWT_LEGACY_SECRET = "ralab3-secret-dev-2026"
JWT_DEFAULT_SECRET = "ralab5-dev-jwt-secret-2026-minimum-32-bytes"
JWT_SECRET = os.environ.get(JWT_SECRET_ENV_VAR, JWT_DEFAULT_SECRET)
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 12
JWT_MIN_SECRET_BYTES = 32


def _secret_len(value: str) -> int:
    return len(value.encode("utf-8"))


if _secret_len(JWT_SECRET) < JWT_MIN_SECRET_BYTES:
    raise RuntimeError(
        f"{JWT_SECRET_ENV_VAR} must be at least {JWT_MIN_SECRET_BYTES} bytes for {JWT_ALGORITHM}. "
        f"Current length: {_secret_len(JWT_SECRET)} bytes."
    )

if AUTH_MODE == AUTH_MODE_PROXY and JWT_SECRET == JWT_DEFAULT_SECRET:
    raise RuntimeError(
        f"Set {JWT_SECRET_ENV_VAR} explicitly before using {AUTH_MODE_ENV_VAR}={AUTH_MODE_PROXY!r}."
    )

if AUTH_MODE == AUTH_MODE_ACCESS_KEY:
    if len(ACCESS_KEY) < 8:
        raise RuntimeError(
            f"Set {ACCESS_KEY_ENV_VAR} to a non-empty secret of at least 8 characters before using "
            f"{AUTH_MODE_ENV_VAR}={AUTH_MODE_ACCESS_KEY!r}."
        )
    if not ACCESS_KEY_ALLOW_ALL and not ACCESS_KEY_ALLOWED_EMAILS:
        raise RuntimeError(
            f"Set {ACCESS_KEY_ALLOWED_EMAILS_ENV_VAR} to one or more comma-separated emails or '*' before using "
            f"{AUTH_MODE_ENV_VAR}={AUTH_MODE_ACCESS_KEY!r}."
        )


JWT_DECODE_SECRETS = [JWT_SECRET]
if JWT_SECRET != JWT_LEGACY_SECRET:
    JWT_DECODE_SECRETS.append(JWT_LEGACY_SECRET)

LOCAL_USERNAME_HINT_HOSTS = {"localhost", "127.0.0.1", "::1"}

_sec_repo = SecurityRepository()


# ── Schemas ───────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    identifier: Optional[str] = None
    access_key: Optional[str] = None


class UserSchema(BaseModel):
    email:        str
    display_name: str
    role_code:    str
    service_code: str
    employment_level_code: Optional[str] = None
    employment_level_label: Optional[str] = None
    permissions:  list[str]


class LoginResponse(BaseModel):
    token:        str
    user:         UserSchema
    expires_in:   int          # segundos


class PreviewSessionRequest(BaseModel):
    email: str


class HintResponse(BaseModel):
    auth_mode: str
    windows_username: str
    proxy_identity: Optional[str]
    matched_email:    Optional[str]
    matched_name:     Optional[str]
    can_auto_login:   bool
    access_key_allows_all_users: bool = False


# ── Helpers JWT ───────────────────────────────────────────────────────────────
def _session_role_and_permissions(user: dict) -> tuple[str, list[str]]:
    """Em access_key + RALAB_PRESENTATION_ADMIN_ROLE, eleva o perfil (demo opcao 5)."""
    role_code = user["role_code"]
    if AUTH_MODE == AUTH_MODE_ACCESS_KEY and PRESENTATION_ADMIN_ROLE:
        role_code = PRESENTATION_ADMIN_ROLE
    permissions = _sec_repo.get_permissions_for_role(role_code)
    return role_code, with_responsible_labo_permissions(user, permissions)


def _login_response(user: dict) -> LoginResponse:
    role_code, permissions = _session_role_and_permissions(user)
    token = _create_token(user["email"], role_code, permissions)
    return LoginResponse(
        token=token,
        expires_in=JWT_EXPIRE_HOURS * 3600,
        user=UserSchema(
            email=user["email"],
            display_name=user["display_name"],
            role_code=role_code,
            service_code=user["service_code"],
            employment_level_code=user["employment_level_code"],
            employment_level_label=user["employment_level_label"],
            permissions=permissions,
        ),
    )


def _require_programming_grantor(current: dict) -> None:
    if not is_authorization_grantor(current.get("sub")):
        raise HTTPException(
            status_code=403,
            detail="Réservé à la préparation des sessions.",
        )


def _presence_subject(request: Request, current: dict) -> tuple[str, str | None]:
    """Personne réellement devant l'écran, et l'écran qu'elle prépare."""
    session_email = str(current.get("sub") or "").strip().lower()
    actor_token = (request.headers.get("x-ralab-actor-token") or "").strip()
    if not actor_token:
        return session_email, None

    actor = _decode_token(actor_token)
    actor_email = str(actor.get("sub") or "").strip().lower()
    if not actor_email:
        raise HTTPException(status_code=401, detail="Token inválido.")
    if not is_authorization_grantor(actor_email):
        raise HTTPException(status_code=403, detail="Réservé à la préparation des sessions.")
    if actor_email == session_email:
        return session_email, None
    return actor_email, session_email


def _require_active_presence_user(email: str) -> None:
    user = _sec_repo.get_user_by_email(email)
    if user is None or int(user["is_active"]) != 1:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")


def _create_token(email: str, role_code: str, permissions: list[str], preview_actor: str | None = None) -> str:
    payload = {
        "sub":         email,
        "role":        role_code,
        "permissions": permissions,
        "iat":         datetime.now(timezone.utc),
        "exp":         datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    generation = _sec_repo.read_session_generation(email)
    if generation is not None:
        payload["session_generation"] = int(generation)
    actor = str(preview_actor or "").strip().lower()
    if actor and actor != str(email or "").strip().lower():
        payload["preview_actor"] = actor
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _decode_token(token: str) -> dict:
    saw_expired = False

    for secret in JWT_DECODE_SECRETS:
        try:
            return jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
        except jwt.ExpiredSignatureError:
            saw_expired = True
        except jwt.InvalidTokenError:
            continue

    if saw_expired:
        raise HTTPException(status_code=401, detail="Token expirado. Faça login novamente.")

    raise HTTPException(status_code=401, detail="Token inválido.")


ACCESS_FRESH_SECONDS = 15 * 60


def access_identity_proof(request: Request) -> dict:
    """Décrit le JWT Cloudflare Access. Son horodatage n'est pas une nouvelle authentification personnelle.

    Access renouvelle le jeton applicatif à partir de la session globale, sans redemander
    les identifiants. Cette fonction ne doit donc pas autoriser une création ou une
    réinitialisation de PIN.
    """
    mode, _proxy_identity = _resolve_request_auth_context(request)
    if mode != AUTH_MODE_PROXY:
        return {"mode": mode, "available": False, "fresh": False, "email": ""}
    header_token = request.headers.get(CLOUDFLARE_ACCESS_JWT_HEADER, "").strip()
    token = header_token or request.cookies.get(CLOUDFLARE_ACCESS_COOKIE, "").strip()
    claims = _decode_verified_access_token(token) if token else None
    if not claims:
        return {"mode": mode, "available": True, "fresh": False, "email": ""}
    issued = datetime.fromtimestamp(int(claims["iat"]), tz=timezone.utc)
    age = (datetime.now(timezone.utc) - issued).total_seconds()
    return {
        "mode": mode,
        "available": True,
        "fresh": age <= ACCESS_FRESH_SECONDS,
        "email": str(claims.get("email") or "").strip().lower(),
    }


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """Dependency — valida JWT e devolve payload."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Token obrigatório.")
    payload = _decode_token(credentials.credentials)
    email = str(payload.get("sub") or "").strip().lower()
    user = _sec_repo.get_user_by_email(email) if email else None
    if user is None or int(user["is_active"]) != 1:
        raise HTTPException(status_code=401, detail="Compte inactif.")
    generation = _sec_repo.read_session_generation(email)
    if generation is not None:
        claimed = payload.get("session_generation")
        if claimed is None:
            if int(generation) > 0:
                raise HTTPException(status_code=401, detail="Session révoquée. Reconnectez-vous.")
        elif int(claimed) != int(generation):
            raise HTTPException(status_code=401, detail="Session révoquée. Reconnectez-vous.")
    return payload


_LEGACY_PERMISSION_MODULES = {
    "manage_users": "admin",
    "view_tools": "admin",
    "view_dashboard": "pilotage",
    "view_planning": "pilotage",
    "view_demandes": "affaires_rst",
    "view_etudes": "referentiels",
    "view_labo": "laboratoire",
    "view_qualite": "qualite",
}


def authorizations_for_user(current: dict) -> dict:
    return _authorizations_for_current(current)


def _authorizations_for_current(current: dict) -> dict:
    email = str(current.get("sub") or "").strip().lower()
    user = _sec_repo.get_user_by_email(email) if email else None
    if not user:
        return resolve_authorizations(None, email, [], None)
    overrides = [
        {
            "module_code": item["module_code"],
            "action_code": item["action_code"],
            "allowed": bool(item["allowed"]),
        }
        for item in _sec_repo.list_user_authorization_overrides(user["email"])
    ]
    perimeter = _sec_repo.user_authorization_perimeter(user["email"])
    return resolve_authorizations(
        user["employment_level_code"],
        user["email"],
        overrides,
        _sec_repo.saved_post_authorizations(),
        user_lab_scope=perimeter.get("lab_scope_code") or None,
        user_lab_codes=perimeter.get("lab_codes"),
        user_action_scopes=perimeter.get("action_scopes") or None,
    )


def _deny_post_action() -> None:
    raise HTTPException(
        status_code=403,
        detail="Cette action n'est pas ouverte pour votre poste.",
    )


def require_module_http(*module_codes: str):
    """GET exige voir. Les autres méthodes exigent une action d'écriture du module."""
    def checker(request: Request, current=Depends(get_current_user)):
        resolved = _authorizations_for_current(current)
        method = request.method.upper()
        if any(module_http_allowed(resolved, code, method) for code in module_codes):
            return current
        _deny_post_action()
    return checker


def require_module_view(*module_codes: str):
    """Toutes les méthodes : il suffit de voir le module."""
    def checker(current=Depends(get_current_user)):
        resolved = _authorizations_for_current(current)
        if any(cell_allowed(resolved, code, "view") for code in module_codes):
            return current
        _deny_post_action()
    return checker


def require_permission(permission: str):
    """Les anciennes flags de rôle suivent le module du poste. Le reste reste sur le JWT."""
    module_code = _LEGACY_PERMISSION_MODULES.get(permission)

    def checker(request: Request, current=Depends(get_current_user)):
        if module_code:
            resolved = _authorizations_for_current(current)
            if module_http_allowed(resolved, module_code, request.method.upper()):
                return current
            _deny_post_action()
        if permission not in current.get("permissions", []):
            raise HTTPException(status_code=403, detail=f"Permissão '{permission}' necessária.")
        return current
    return checker


def _runtime_auth_mode() -> str:
    mode = os.environ.get(AUTH_MODE_ENV_VAR, "").strip().lower()
    if mode in AUTH_MODES:
        return mode
    return AUTH_MODE if AUTH_MODE in AUTH_MODES else AUTH_MODE_PASSWORDLESS


def _database_purpose() -> str:
    return os.environ.get("RALAB_DB_PURPOSE", "").strip().lower()


def _access_team_name() -> str:
    raw = os.environ.get(ACCESS_TEAM_ENV_VAR, "").strip().lower()
    raw = raw.removeprefix("https://").rstrip("/")
    raw = raw.removesuffix(CLOUDFLARE_ACCESS_ISSUER_SUFFIX)
    if not raw or not raw.replace("-", "").isalnum() or raw.startswith("-") or raw.endswith("-"):
        return ""
    return raw


def _expected_access_issuer() -> str:
    team = _access_team_name()
    if not team:
        return ""
    return f"https://{team}{CLOUDFLARE_ACCESS_ISSUER_SUFFIX}"


def _expected_access_audience() -> str:
    audience = os.environ.get(ACCESS_AUD_ENV_VAR, "").strip()
    if not audience or any(character.isspace() for character in audience):
        return ""
    return audience


def _access_jwt_required() -> bool:
    """Produção exige sempre o JWT. O desenvolvimento só o exige quando a equipa e o AUD estão definidos."""
    if _runtime_auth_mode() != AUTH_MODE_PROXY:
        return False
    if _database_purpose() == "production":
        return True
    require_identity = os.environ.get("RALAB_REQUIRE_PROXY_IDENTITY", "").strip() == "1"
    return require_identity and bool(_expected_access_issuer() and _expected_access_audience())


def ensure_production_access_configuration() -> None:
    if _runtime_auth_mode() != AUTH_MODE_PROXY or _database_purpose() != "production":
        return
    if os.environ.get("RALAB_REQUIRE_PROXY_IDENTITY", "").strip() != "1":
        raise RuntimeError(
            "RALAB_REQUIRE_PROXY_IDENTITY=1 é obrigatório com RALAB_DB_PURPOSE=production."
        )
    if not _expected_access_issuer() or not _expected_access_audience():
        raise RuntimeError(
            "Defina RALAB_ACCESS_TEAM e RALAB_ACCESS_AUD antes de autenticar em produção."
        )


ensure_production_access_configuration()


@lru_cache(maxsize=8)
def _get_cloudflare_jwk_client(issuer: str) -> jwt.PyJWKClient | None:
    issuer = issuer.strip().rstrip("/")
    if not issuer.startswith("https://"):
        return None

    issuer_host = issuer.removeprefix("https://")
    if not issuer_host.endswith(CLOUDFLARE_ACCESS_ISSUER_SUFFIX):
        return None

    return jwt.PyJWKClient(f"{issuer}/cdn-cgi/access/certs")


def _decode_cloudflare_access_token(token: str) -> dict | None:
    token = token.strip()
    if not token:
        return None

    try:
        unverified_claims = jwt.decode(
            token,
            options={
                "verify_signature": False,
                "verify_exp": False,
                "verify_aud": False,
                "verify_iss": False,
            },
        )
    except jwt.InvalidTokenError:
        return None

    issuer = str(unverified_claims.get("iss", "")).strip().rstrip("/")
    if not issuer:
        return None

    jwk_client = _get_cloudflare_jwk_client(issuer)
    if jwk_client is None:
        return None

    try:
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            options={"verify_aud": False},
        )
    except Exception:
        return None

    token_type = str(claims.get("type", "")).strip().lower()
    if token_type and token_type != "app":
        return None

    return claims


def _decode_verified_access_token(token: str) -> dict | None:
    """Valida o JWT só com as chaves da equipa configurada e com o AUD desta aplicação."""
    expected_issuer = _expected_access_issuer()
    expected_audience = _expected_access_audience()
    token = token.strip()
    if not expected_issuer or not expected_audience or token.count(".") != 2:
        return None

    try:
        header = jwt.get_unverified_header(token)
        unverified_claims = jwt.decode(
            token,
            options={
                "verify_signature": False,
                "verify_exp": False,
                "verify_nbf": False,
                "verify_iat": False,
                "verify_aud": False,
                "verify_iss": False,
            },
        )
    except jwt.InvalidTokenError:
        return None

    if str(header.get("alg", "")).strip().upper() != "RS256":
        return None
    issuer = str(unverified_claims.get("iss", "")).strip().rstrip("/")
    if issuer != expected_issuer:
        return None

    jwk_client = _get_cloudflare_jwk_client(expected_issuer)
    if jwk_client is None:
        return None

    try:
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=expected_audience,
            issuer=expected_issuer,
            leeway=ACCESS_CLOCK_LEEWAY_SECONDS,
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_aud": True,
                "verify_iss": True,
                "require": ["exp", "iat", "iss", "aud", "email"],
            },
        )
    except Exception:
        return None

    token_type = str(claims.get("type", "")).strip().lower()
    if token_type and token_type != "app":
        return None
    audience_claim = claims.get("aud")
    if isinstance(audience_claim, str):
        audiences = [audience_claim]
    elif isinstance(audience_claim, list):
        audiences = [str(item) for item in audience_claim]
    else:
        return None
    if audiences != [expected_audience]:
        return None
    email = str(claims.get("email", "")).strip().lower()
    if email.count("@") != 1:
        return None
    claims["email"] = email
    return claims


def _verified_access_email(request: Request) -> str:
    header_token = request.headers.get(CLOUDFLARE_ACCESS_JWT_HEADER, "").strip()
    if header_token:
        token = header_token
    else:
        token = request.cookies.get(CLOUDFLARE_ACCESS_COOKIE, "").strip()
    if not token:
        return ""

    claims = _decode_verified_access_token(token)
    if not claims:
        return ""
    verified_email = str(claims.get("email", "")).strip().lower()
    for header in PROXY_AUTH_HEADERS:
        supplied = request.headers.get(header, "").strip().lower()
        if supplied and supplied != verified_email:
            return ""
    return verified_email


def _extract_cloudflare_access_email(request: Request) -> str:
    token_candidates = [
        request.headers.get(CLOUDFLARE_ACCESS_JWT_HEADER, ""),
        request.cookies.get(CLOUDFLARE_ACCESS_COOKIE, ""),
    ]

    for token in token_candidates:
        claims = _decode_cloudflare_access_token(token)
        if not claims:
            continue

        email = str(claims.get("email", "")).strip()
        if email:
            return email

    return ""


def _extract_proxy_identifier(request: Request) -> str:
    if _access_jwt_required():
        return _verified_access_email(request)
    for header in PROXY_AUTH_HEADERS:
        value = request.headers.get(header, "").strip()
        if value:
            return value
    cloudflare_email = _extract_cloudflare_access_email(request)
    if cloudflare_email:
        return cloudflare_email
    return ""


def _normalize_request_host(value: str) -> str:
    raw = value.split(",", 1)[0].strip().lower()
    if not raw:
        return ""
    if raw.startswith("["):
        closing_bracket = raw.find("]")
        if closing_bracket != -1:
            return raw[1:closing_bracket]
    if raw.count(":") == 1:
        return raw.split(":", 1)[0]
    return raw


def _can_use_local_windows_hint(request: Request) -> bool:
    """Passwordless só no browser local.

    O túnel Cloudflare liga-se a 127.0.0.1, por isso o IP do cliente não chega
    para autorizar o modo local. O Host pedido tem de ser local e a ligação
    TCP também. Um X-Forwarded-Host enviado pelo cliente é ignorado.
    Com RALAB_REQUIRE_PROXY_IDENTITY, nem o localhost salta o Cloudflare Access.
    """
    if os.environ.get("RALAB_REQUIRE_PROXY_IDENTITY", "").strip() == "1":
        return False
    host = _normalize_request_host(request.headers.get("host", ""))
    if host not in LOCAL_USERNAME_HINT_HOSTS:
        return False
    if not request.client or not request.client.host:
        return False
    return _normalize_request_host(request.client.host) in LOCAL_USERNAME_HINT_HOSTS


def _resolve_request_auth_context(request: Request) -> tuple[str, str]:
    auth_mode = _runtime_auth_mode()
    if auth_mode != AUTH_MODE_PROXY:
        return auth_mode, ""

    proxy_identity = _extract_proxy_identifier(request)
    if proxy_identity:
        return AUTH_MODE_PROXY, proxy_identity

    if _can_use_local_windows_hint(request):
        return AUTH_MODE_PASSWORDLESS, ""

    return AUTH_MODE_PROXY, ""


# ── Resolução utilizador ──────────────────────────────────────────────────────
def _resolve_user(identifier: str):
    """
    Tenta encontrar o utilizador por:
    1. email exacto
    2. Windows username → comparar com display_name ou prefixo de email
    """
    identifier = identifier.strip().lower()
    if not identifier:
        return None

    # Tentativa 1: email directo
    user = _sec_repo.get_user_by_email(identifier)
    if user:
        return user

    # Tentativa 2: Windows username → procurar em todos os utilizadores
    all_users = _sec_repo.list_active_users()
    for u in all_users:
        email_prefix = u["email"].split("@")[0].lower()
        name_lower   = u["display_name"].lower().replace(" ", ".").replace("-", ".")

        if identifier == email_prefix:
            return _sec_repo.get_user_by_email(u["email"])
        if identifier in name_lower:
            return _sec_repo.get_user_by_email(u["email"])
        # "marco" → "marco.costa", "marco pereira", etc.
        name_parts = u["display_name"].lower().split()
        if identifier in name_parts:
            return _sec_repo.get_user_by_email(u["email"])

    return None


def _resolve_proxy_user(identifier: str):
    identifier = identifier.strip().lower()
    if not identifier:
        return None

    user = _sec_repo.get_user_by_email(identifier)
    if user:
        return user

    all_users = _sec_repo.list_active_users()
    for u in all_users:
        email_prefix = u["email"].split("@")[0].lower()
        display_name = u["display_name"].lower()
        display_compact = display_name.replace(" ", ".").replace("-", ".")
        name_parts = display_name.split()

        if identifier in {email_prefix, display_name, display_compact}:
            return _sec_repo.get_user_by_email(u["email"])
        if identifier in name_parts:
            return _sec_repo.get_user_by_email(u["email"])

    return None


def _resolve_access_key_user(identifier: str):
    identifier = identifier.strip().lower()
    if not identifier:
        return None

    user = _sec_repo.get_user_by_email(identifier)
    if not user:
        return None

    if ACCESS_KEY_ALLOW_ALL:
        return user

    if user["email"].strip().lower() not in ACCESS_KEY_ALLOWED_EMAILS:
        return None

    return user


# ── GET /api/auth/hint ────────────────────────────────────────────────────────
@router.get(
    "/hint",
    response_model=HintResponse,
    summary="Auto-detecção local do utilizador Windows",
    description="Lê o USERNAME do Windows apenas em acesso local e tenta fazer match com um utilizador do sistema.",
)
def auth_hint(request: Request):
    effective_auth_mode, proxy_identity = _resolve_request_auth_context(request)

    if effective_auth_mode == AUTH_MODE_PROXY:
        user = _resolve_proxy_user(proxy_identity) if proxy_identity else None

        return HintResponse(
            auth_mode=effective_auth_mode,
            windows_username="",
            proxy_identity=proxy_identity or None,
            matched_email=user["email"] if user and int(user["is_active"]) == 1 else None,
            matched_name=user["display_name"] if user and int(user["is_active"]) == 1 else None,
            can_auto_login=bool(user and int(user["is_active"]) == 1),
            access_key_allows_all_users=False,
        )

    if effective_auth_mode == AUTH_MODE_ACCESS_KEY:
        return HintResponse(
            auth_mode=effective_auth_mode,
            windows_username="",
            proxy_identity=None,
            matched_email=None,
            matched_name=None,
            can_auto_login=False,
            access_key_allows_all_users=ACCESS_KEY_ALLOW_ALL,
        )

    if not _can_use_local_windows_hint(request):
        return HintResponse(
            auth_mode=effective_auth_mode,
            windows_username="",
            proxy_identity=None,
            matched_email=None,
            matched_name=None,
            can_auto_login=False,
            access_key_allows_all_users=False,
        )

    windows_username = os.environ.get("USERNAME", "").strip()

    if not windows_username:
        return HintResponse(
            auth_mode=effective_auth_mode,
            windows_username="",
            proxy_identity=None,
            matched_email=None,
            matched_name=None,
            can_auto_login=False,
            access_key_allows_all_users=False,
        )

    user = _resolve_user(windows_username)

    if user and int(user["is_active"]) == 1:
        return HintResponse(
            auth_mode=effective_auth_mode,
            windows_username=windows_username,
            proxy_identity=None,
            matched_email=user["email"],
            matched_name=user["display_name"],
            can_auto_login=True,
            access_key_allows_all_users=False,
        )

    return HintResponse(
        auth_mode=effective_auth_mode,
        windows_username=windows_username,
        proxy_identity=None,
        matched_email=None,
        matched_name=None,
        can_auto_login=False,
        access_key_allows_all_users=False,
    )


# ── GET /api/auth/users ───────────────────────────────────────────────────────
@router.get(
    "/users",
    summary="Lista de utilizadores activos",
    description="Para fallback — mostra lista de utilizadores se auto-detecção falhar.",
)
def list_users(request: Request):
    effective_auth_mode, _ = _resolve_request_auth_context(request)

    if effective_auth_mode in {AUTH_MODE_PROXY, AUTH_MODE_ACCESS_KEY}:
        raise HTTPException(status_code=403, detail="Annuaire désactivé en mode proxy.")

    rows = _sec_repo.list_active_users()
    return [
        {
            "email":        row["email"],
            "display_name": row["display_name"],
            "role_code":    row["role_code"],
            "service_code": row["service_code"],
            "employment_level_code": row["employment_level_code"],
            "employment_level_label": row["employment_level_label"],
            "phone": str(row["phone"] or "").strip(),
            "signature_display_name": str(row["signature_display_name"] or "").strip(),
        }
        for row in rows
    ]


# ── POST /api/auth/login ──────────────────────────────────────────────────────
@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Login por username Windows ou email",
)
def login(body: LoginRequest, request: Request):
    effective_auth_mode, proxy_identity = _resolve_request_auth_context(request)

    if effective_auth_mode == AUTH_MODE_PROXY:
        identifier = proxy_identity
        if not identifier:
            raise HTTPException(
                status_code=401,
                detail="Aucune identité d'authentification fournie par le proxy.",
            )
        user = _resolve_proxy_user(identifier)
    elif effective_auth_mode == AUTH_MODE_ACCESS_KEY:
        identifier = (body.identifier or "").strip().lower()
        access_key = (body.access_key or "").strip()
        if not identifier:
            raise HTTPException(status_code=400, detail="Email professionnel requis.")
        if not access_key:
            raise HTTPException(status_code=400, detail="Clé d'accès requise.")
        if access_key != ACCESS_KEY:
            raise HTTPException(status_code=401, detail="Clé d'accès invalide.")

        user = _resolve_access_key_user(identifier)
    else:
        identifier = (body.identifier or "").strip()
        if not identifier:
            raise HTTPException(status_code=400, detail="Identifiant requis.")
        user = _resolve_user(identifier)

    if user is None:
        raise HTTPException(
            status_code=401,
            detail=f"Utilisateur '{identifier}' introuvable dans le système.",
        )

    if int(user["is_active"]) != 1:
        raise HTTPException(status_code=401, detail="Compte inactif.")

    return _login_response(user)


@router.get("/preview-users", summary="Utilisateurs qu'un compte de préparation peut ouvrir")
def preview_users(current=Depends(get_current_user)):
    _require_programming_grantor(current)
    rows = _sec_repo.list_active_users()
    return [
        {
            "email": row["email"],
            "display_name": row["display_name"],
            "service_code": row["service_code"],
            "employment_level_code": row["employment_level_code"],
            "employment_level_label": row["employment_level_label"],
        }
        for row in rows
    ]


@router.post(
    "/preview-session",
    response_model=LoginResponse,
    summary="Ouvre la session d'un utilisateur pour préparer son écran",
)
def preview_session(body: PreviewSessionRequest, current=Depends(get_current_user)):
    _require_programming_grantor(current)
    email = (body.email or "").strip()
    if not email:
        raise HTTPException(status_code=400, detail="Email requis.")
    if email.lower() == str(current.get("sub") or "").strip().lower():
        raise HTTPException(status_code=400, detail="Session déjà ouverte.")

    user = _sec_repo.get_user_by_email(email)
    if user is None or int(user["is_active"]) != 1:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    role_code, permissions = _session_role_and_permissions(user)
    token = _create_token(
        user["email"],
        role_code,
        permissions,
        preview_actor=str(current.get("sub") or ""),
    )
    return LoginResponse(
        token=token,
        expires_in=JWT_EXPIRE_HOURS * 3600,
        user=UserSchema(
            email=user["email"],
            display_name=user["display_name"],
            role_code=role_code,
            service_code=user["service_code"],
            employment_level_code=user["employment_level_code"],
            employment_level_label=user["employment_level_label"],
            permissions=permissions,
        ),
    )


@router.get("/authorizations", summary="Autorisations effectives de l'utilisateur connecté")
def my_authorizations(current=Depends(get_current_user)):
    user = _sec_repo.get_user_by_email(current["sub"])
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    overrides = [
        {
            "module_code": item["module_code"],
            "action_code": item["action_code"],
            "allowed": bool(item["allowed"]),
        }
        for item in _sec_repo.list_user_authorization_overrides(user["email"])
    ]
    perimeter = _sec_repo.user_authorization_perimeter(user["email"])
    resolved = resolve_authorizations(
        user["employment_level_code"],
        user["email"],
        overrides,
        _sec_repo.saved_post_authorizations(),
        user_lab_scope=perimeter.get("lab_scope_code") or None,
        user_lab_codes=perimeter.get("lab_codes"),
        user_action_scopes=perimeter.get("action_scopes") or None,
    )
    from app.services.operational_access import authorized_labs_for_action

    actor = {
        "email": str(user["email"] or "").strip().lower(),
        "service_code": str(user["service_code"] or "").strip(),
        "employment_level_code": str(user["employment_level_code"] or "").strip(),
    }
    return {
        "full_control": resolved["full_control"],
        "superadmin": resolved.get("superadmin"),
        "scope_code": resolved["scope_code"],
        "scope_label": resolved["scope_label"],
        "lab_scope_code": resolved.get("lab_scope_code"),
        "lab_scope_label": resolved.get("lab_scope_label"),
        "lab_codes": resolved.get("lab_codes") or [],
        "authorized_labs": {
            action: sorted(authorized_labs_for_action(resolved, actor, "laboratoire", action))
            for action in (
                "view",
                "create",
                "campaign_create",
                "intervention_create",
                "prelevement_create",
                "echantillon_create",
                "sheet_create",
                "update",
                "delete",
            )
        },
        "cells": [
            {
                "module_code": cell["module_code"],
                "action_code": cell["action_code"],
                "allowed": cell["allowed"],
                "origin": cell.get("origin"),
                "state": cell.get("state"),
                "lab_scope_code": cell.get("lab_scope_code"),
            }
            for cell in resolved["cells"]
        ],
    }


@router.post("/presence", summary="Signale que RaLab est ouvert")
def touch_presence(request: Request, current=Depends(get_current_user)):
    email, preparing_email = _presence_subject(request, current)
    _require_active_presence_user(email)
    _sec_repo.touch_user_presence(email, preparing_email)
    return {"ok": True}


@router.delete("/presence", summary="Retire la personne de la liste des connectés")
def clear_presence(request: Request, current=Depends(get_current_user)):
    email, _preparing_email = _presence_subject(request, current)
    _sec_repo.clear_user_presence(email)
    return {"ok": True}


@router.get("/presence", summary="Personnes qui ont RaLab ouvert")
def list_presence(current=Depends(get_current_user)):
    _require_programming_grantor(current)
    rows = _sec_repo.list_online_users()
    return [
        {
            "email": row["email"],
            "display_name": row["display_name"],
            "service_code": row["service_code"],
            "employment_level_label": row["employment_level_label"] or "",
            "preparing_email": row["preparing_email"],
            "preparing_display_name": row["preparing_display_name"] or "",
            "last_seen_at": row["last_seen_at"],
        }
        for row in rows
    ]


# ── GET /api/auth/me ──────────────────────────────────────────────────────────
@router.get(
    "/me",
    response_model=UserSchema,
    summary="Perfil do utilizador autenticado",
)
def me(current=Depends(get_current_user)):
    user = _sec_repo.get_user_by_email(current["sub"])
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    role_code = current.get("role") or user["role_code"]
    permissions = current.get("permissions") or _sec_repo.get_permissions_for_role(role_code)
    permissions = with_responsible_labo_permissions(user, permissions)
    return UserSchema(
        email=user["email"],
        display_name=user["display_name"],
        role_code=role_code,
        service_code=user["service_code"],
        employment_level_code=user["employment_level_code"],
        employment_level_label=user["employment_level_label"],
        permissions=permissions,
    )


# ── POST /api/auth/logout ─────────────────────────────────────────────────────
@router.post("/logout", summary="Logout (client-side)")
def logout():
    # JWT é stateless — o logout é feito apagando o token no browser
    return {"message": "Déconnecté. Supprimez le token côté client."}


class SignaturePinBody(BaseModel):
    identity_email: str
    pin: str
    pin_confirmation: str
    current_pin: str | None = None
    reset: bool = False
    activation_code: str | None = None


@router.get("/signature-pin")
def read_signature_pin_status(current=Depends(get_current_user)):
    from app.services.document_signature_flow import pin_status

    email = str(current.get("sub") or "").strip().lower()
    return pin_status(email, preview_actor=str(current.get("preview_actor") or ""))


@router.post("/signature-pin")
def write_signature_pin(body: SignaturePinBody, request: Request, current=Depends(get_current_user)):
    from app.services.document_signature_flow import configure_signature_pin

    email = str(current.get("sub") or "").strip().lower()
    auth_mode, proxy_identity = _resolve_request_auth_context(request)
    return configure_signature_pin(
        email=email,
        identity_email=body.identity_email,
        pin=body.pin,
        confirmation=body.pin_confirmation,
        current_pin=body.current_pin or "",
        reset=bool(body.reset),
        preview_actor=str(current.get("preview_actor") or ""),
        auth_mode=auth_mode,
        proxy_identity=proxy_identity,
        activation_code=body.activation_code or "",
    )


class RecoveryCodeBody(BaseModel):
    code: str


@router.post("/signature-pin/email-code")
def request_signature_pin_email_code(current=Depends(get_current_user)):
    from app.services.pin_security import request_email_code

    email = str(current.get("sub") or "").strip().lower()
    return request_email_code(email)


@router.post("/signature-pin/email-code/confirm")
def confirm_signature_pin_email_code(body: RecoveryCodeBody, current=Depends(get_current_user)):
    from app.services.pin_security import confirm_email_code

    email = str(current.get("sub") or "").strip().lower()
    return confirm_email_code(email, body.code)


@router.get("/annuaire-operateurs", summary="Annuaire des opérateurs du périmètre")
def operator_directory(current=Depends(get_current_user)):
    from app.services.document_signatures import signer_in_scope

    email = str(current.get("sub") or "").strip().lower()
    actor = _sec_repo.get_user_by_email(email)
    if actor is None or int(actor["is_active"]) != 1:
        raise HTTPException(status_code=401, detail="Session sans identité officielle.")
    resolved = authorizations_for_user(current)
    people = []
    for user in _sec_repo.list_active_users():
        if not int(user["is_active"] or 0):
            continue
        if not signer_in_scope(
            str(resolved.get("scope_code") or ""),
            str(actor["service_code"] or ""),
            str(user["service_code"] or ""),
            full_control=bool(resolved.get("full_control")),
        ):
            continue
        people.append({
            "email": str(user["email"] or "").strip().lower(),
            "display_name": str(user["display_name"] or "").strip(),
            "service_code": str(user["service_code"] or "").strip(),
        })
    return {"operateurs": people}
