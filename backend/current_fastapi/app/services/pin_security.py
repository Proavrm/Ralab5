"""Réinitialisation commune du PIN. Aucun secret n'entre dans l'historique."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.services.post_authorizations import is_authorization_grantor

RECOVERY_ADMIN = "admin"
RECOVERY_EMAIL = "email"
RECOVERY_BOTH = "both"
RECOVERY_MODES = (RECOVERY_ADMIN, RECOVERY_EMAIL, RECOVERY_BOTH)
RESET_TTL_HOURS = 24
CODE_TTL_MINUTES = 15
CODE_MAX_ATTEMPTS = 5
CODE_COOLDOWN_MINUTES = 15

SCHEMA_MISSING = "La sécurité du PIN n'est pas encore installée sur cette base."
SELF_SERVICE_RESET = "La réinitialisation est autorisée par un administrateur. Le titulaire définit ensuite son nouveau PIN."
ACTIVATION_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ"
ACTIVATION_CODE_LENGTH = 8
NEW_PIN_RULE = "Le nouveau PIN doit contenir exactement six chiffres, être confirmé, et ne pas être une combinaison évidente."
FIRST_PIN_AUTHORIZATION = (
    "La création du premier PIN est autorisée par un administrateur d'autorisations. "
    "Le titulaire le définit ensuite lui-même."
)


def now_text(moment: datetime | None = None) -> str:
    current = moment or datetime.now(timezone.utc)
    return current.strftime("%Y-%m-%d %H:%M:%S")


def parse_moment(value: object) -> datetime | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc)


def email_delivery_is_operational() -> bool:
    """Aucun service d'envoi n'est branché. Le mode email reste donc impossible à activer."""
    return False


def recovery_mode_is_allowed(mode: str) -> bool:
    normalized = str(mode or "").strip().lower()
    if normalized not in RECOVERY_MODES:
        return False
    if normalized == RECOVERY_ADMIN:
        return True
    return email_delivery_is_operational()


def mode_allows_admin(mode: str) -> bool:
    return str(mode or RECOVERY_ADMIN).strip().lower() in {RECOVERY_ADMIN, RECOVERY_BOTH}


def mode_allows_email(mode: str) -> bool:
    return str(mode or "").strip().lower() in {RECOVERY_EMAIL, RECOVERY_BOTH}


def decide_pin_write(
    *,
    has_pin: bool,
    pending: bool,
    reset_flag: bool,
    auth_mode: str,
    identity_fresh: bool,
    current_ok: bool,
    new_ok: bool,
    opening_allowed: bool = False,
) -> str:
    """La date d'émission du JWT Cloudflare n'est pas une preuve et n'intervient pas."""
    del auth_mode, identity_fresh
    if reset_flag:
        return "reject_self_service_reset"
    if pending:
        if not new_ok:
            return "reject_new_pin"
        return "consume_authorization"
    if not has_pin:
        if not opening_allowed:
            return "reject_needs_authorization"
        if not new_ok:
            return "reject_new_pin"
        return "create"
    if not current_ok:
        return "reject_current"
    if not new_ok:
        return "reject_new_pin"
    return "change"


def new_activation_code() -> str:
    """Code remis en main propre. Sans chiffre, il ne peut pas être un PIN à six chiffres."""
    import secrets

    return "".join(secrets.choice(ACTIVATION_CODE_ALPHABET) for _ in range(ACTIVATION_CODE_LENGTH))


class SimulatedMailSender:
    """Boîte utilisée uniquement par les tests. Elle n'ouvre aucun envoi réel."""

    def __init__(self) -> None:
        self.messages: list[dict] = []

    def send(self, recipient: str, code: str, notice: str) -> None:
        self.messages.append({"recipient": recipient, "code": code, "notice": notice})


def authorization_block_reason(record: dict | None, moment: datetime | None = None) -> str:
    if not record:
        return "missing"
    if record.get("consumed_at"):
        return "consumed"
    if record.get("revoked_at"):
        return "revoked"
    expires = parse_moment(record.get("expires_at"))
    current = moment or datetime.now(timezone.utc)
    if expires is None or current >= expires:
        return "expired"
    return ""


def require_grantor(email: str) -> None:
    if not is_authorization_grantor(email):
        raise HTTPException(status_code=403, detail="Réservé aux administrateurs d'autorisations.")


def assert_write_allowed(action: str) -> None:
    if action == "reject_needs_authorization":
        raise HTTPException(status_code=403, detail=FIRST_PIN_AUTHORIZATION)
    if action == "reject_self_service_reset":
        raise HTTPException(status_code=403, detail=SELF_SERVICE_RESET)
    if action == "reject_new_pin":
        raise HTTPException(status_code=400, detail=NEW_PIN_RULE)
    if action == "reject_current":
        raise HTTPException(status_code=403, detail="Code PIN incorrect.")


def reset_deadline(moment: datetime | None = None) -> str:
    current = moment or datetime.now(timezone.utc)
    return (current + timedelta(hours=RESET_TTL_HOURS)).strftime("%Y-%m-%d %H:%M:%S")


def code_deadline(moment: datetime | None = None) -> str:
    current = moment or datetime.now(timezone.utc)
    return (current + timedelta(minutes=CODE_TTL_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")


def _store():
    from app.repositories.pin_security_repository import PinSecurityRepository

    return PinSecurityRepository()


def require_schema() -> None:
    if not _store().ready():
        raise HTTPException(status_code=503, detail=SCHEMA_MISSING)


def public_pin_security(email: str) -> dict:
    store = _store()
    ready = store.ready()
    pending = store.open_authorization(email) if ready else None
    reason = authorization_block_reason(pending)
    usable = ready and pending is not None and reason == ""
    return {
        "schema_ready": ready,
        "recovery_mode": store.recovery_mode(),
        "email_delivery_operational": email_delivery_is_operational(),
        "reset_pending": usable,
        "reset_expires_at": pending.get("expires_at") if usable and pending else "",
        "reset_channel": pending.get("channel") if usable and pending else "",
    }


def change_recovery_mode(actor_email: str, mode: str) -> dict:
    require_grantor(actor_email)
    require_schema()
    normalized = str(mode or "").strip().lower()
    if not recovery_mode_is_allowed(normalized):
        raise HTTPException(
            status_code=409,
            detail="Le mode email reste désactivé tant que l'envoi n'est pas opérationnel.",
        )
    store = _store()
    previous = store.recovery_mode()
    if previous != normalized:
        store.replace_recovery_mode(actor_email, normalized, previous)
    return {
        "recovery_mode": normalized,
        "previous_mode": previous,
        "email_delivery_operational": False,
        "events": store.setting_events(),
    }


def authorize_reset(actor_email: str, subject_email: str, reason: str) -> dict:
    require_grantor(actor_email)
    require_schema()
    cleaned = str(reason or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Le motif est obligatoire.")
    store = _store()
    if not mode_allows_admin(store.recovery_mode()):
        raise HTTPException(status_code=403, detail="Le mode administratif n'est pas autorisé.")
    from app.repositories.security_repository import SecurityRepository

    subject = str(subject_email or "").strip().lower()
    actor = str(actor_email or "").strip().lower()
    if actor == subject:
        raise HTTPException(
            status_code=403,
            detail=(
                "Un administrateur d'autorisations ne peut pas autoriser son propre PIN. "
                "L'autre administrateur le fait après avoir vérifié son identité."
            ),
        )
    if SecurityRepository().get_user_by_email(subject) is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    current = store.open_authorization(subject)
    if current is not None and authorization_block_reason(current) == "":
        raise HTTPException(
            status_code=409,
            detail="Une autorisation est déjà en cours. Révoquez-la pour en délivrer une nouvelle.",
        )
    from app.services.signature_pin import hash_pin

    record = SecurityRepository().read_signature_pin(subject)
    has_pin = bool(record and record["signature_pin_hash"])
    code = new_activation_code()
    salt, digest = hash_pin(code)
    granted = store.authorize(
        actor_email,
        subject,
        cleaned,
        reset_deadline(),
        "admin",
        activation_salt=salt,
        activation_digest=digest,
        activation_expires_at=code_deadline(),
        event_type="reset_authorized" if has_pin else "creation_authorized",
    )
    return {
        "ok": True,
        **granted,
        "user_email": subject,
        "activation_code": code,
        "activation_expires_at": granted.get("activation_expires_at") or "",
        "purpose": "reset" if has_pin else "creation",
    }


def revoke_reset(actor_email: str, subject_email: str, reason: str) -> dict:
    require_grantor(actor_email)
    require_schema()
    cleaned = str(reason or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Le motif est obligatoire.")
    found = _store().revoke(actor_email, str(subject_email or "").strip().lower(), cleaned)
    if not found:
        raise HTTPException(status_code=404, detail="Aucune autorisation de réinitialisation en cours.")
    return {"ok": True}


def security_history(actor_email: str, subject_email: str) -> dict:
    require_grantor(actor_email)
    subject = str(subject_email or "").strip().lower()
    store = _store()
    status = public_pin_security(subject)
    return {**status, "events": store.events_for(subject), "setting_events": store.setting_events()}


def note_pin_defined(email: str, created: bool) -> None:
    _store().record_pin_defined(email, created)


def note_pin_failure(email: str, locked: bool) -> None:
    store = _store()
    store.record_event("pin_locked" if locked else "pin_failure", email, email, "refuse", "")


def consume_reset(email: str, salt_hex: str, digest_hex: str, set_at: str, activation_code: str, new_pin: str) -> None:
    require_schema()
    if activation_code and normalize_activation(activation_code) == normalize_activation(new_pin):
        raise HTTPException(status_code=400, detail="Le code remis par l'administrateur ne peut pas servir de PIN.")
    result = _store().consume(email, salt_hex, digest_hex, set_at, activation_code)
    if result == "ok":
        return
    if result == "locked":
        raise HTTPException(status_code=429, detail="Trop de tentatives sur le code d'activation. Demandez un nouveau code.")
    if result == "bad_code":
        raise HTTPException(status_code=403, detail="Code d'activation invalide ou expiré.")
    raise HTTPException(status_code=409, detail="L'autorisation de réinitialisation n'est plus utilisable.")


def normalize_activation(value: str) -> str:
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def request_email_code(email: str, sender: SimulatedMailSender | None = None) -> dict:
    """Prépare un code à usage unique. Sans expéditeur injecté, aucun envoi n'est tenté."""
    require_schema()
    store = _store()
    if not mode_allows_email(store.recovery_mode()):
        raise HTTPException(status_code=403, detail="La récupération par email n'est pas autorisée.")
    if sender is None or not email_delivery_is_operational():
        if sender is None or not isinstance(sender, SimulatedMailSender):
            raise HTTPException(status_code=409, detail="L'envoi d'email n'est pas opérationnel.")
    from app.services.signature_pin import hash_pin

    current = store.open_challenge(email)
    created = parse_moment(current.get("created_at")) if current else None
    if created is not None and datetime.now(timezone.utc) < created + timedelta(minutes=CODE_COOLDOWN_MINUTES):
        raise HTTPException(status_code=429, detail="Une demande vient déjà d'être envoyée. Réessayez plus tard.")
    code = f"{secrets_token():06d}"
    salt, digest = hash_pin(code)
    notice = "Code de récupération RaLab à usage unique. Il ne constitue pas votre PIN."
    store.save_challenge(email, salt, digest, code_deadline())
    sender.send(str(email or "").strip().lower(), code, notice)
    store.record_event("recovery_code_sent", "systeme", email, "emis", "")
    return {"ok": True, "sent": True}


def secrets_token() -> int:
    import secrets

    return secrets.randbelow(1000000)


def confirm_email_code(email: str, code: str) -> dict:
    require_schema()
    store = _store()
    if not mode_allows_email(store.recovery_mode()):
        raise HTTPException(status_code=403, detail="La récupération par email n'est pas autorisée.")
    from app.services.signature_pin import pin_matches

    challenge = store.open_challenge(email)
    if challenge is None or authorization_block_reason(
        {"expires_at": challenge.get("expires_at"), "consumed_at": challenge.get("consumed_at"), "revoked_at": None}
    ):
        raise HTTPException(status_code=403, detail="Code temporaire invalide ou expiré.")
    if int(challenge.get("attempts") or 0) >= CODE_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Trop de tentatives. Demandez un nouveau code.")
    if not pin_matches(code, str(challenge.get("code_salt") or ""), str(challenge.get("code_hash") or "")):
        attempts = store.add_challenge_failure(int(challenge["id"]), email)
        if attempts >= CODE_MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Trop de tentatives. Demandez un nouveau code.")
        raise HTTPException(status_code=403, detail="Code temporaire invalide ou expiré.")
    store.consume_challenge(int(challenge["id"]), email)
    granted = store.authorize(email, email, "Code email confirmé.", reset_deadline(), "email")
    return {"ok": True, "reset_pending": True, "expires_at": granted["expires_at"]}
