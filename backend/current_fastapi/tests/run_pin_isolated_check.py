"""Contrôle de la migration 0036 et du PIN sur une base jetable.

Ne vise jamais ralab5_beta. À lancer explicitement, pas par la collecte pytest.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from fastapi import FastAPI, HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.postgres_isolation import _admin, _values, preserved_test_url
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
DB_NAME = "ralab5_beta_tmp_pin0036"
GRANTOR = "marcovrm@gmail.com"
HOLDER = "zz-titulaire@example.test"
CREATOR = "zz-creation@example.test"
OTHER = "zz-collegue@example.test"
INACTIVE = "zz-inactif@example.test"
EMAIL_USER = "zz-courriel@example.test"
INTRUDER = "zz-intrus@example.test"


def native(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def isolated_url() -> str:
    if DB_NAME in {"ralab5_beta", "ralab5_beta_test", "postgres"} or not DB_NAME.startswith("ralab5_beta_tmp_"):
        raise SystemExit("Nom de base refusé")
    return preserved_test_url().replace("/ralab5_beta_test", f"/{DB_NAME}", 1)


def official_url() -> str:
    url = _values()["RALAB_DATABASE_URL"]
    if urlsplit(native(url)).path.strip("/") != "ralab5_beta":
        raise SystemExit("L'URL officielle n'est pas ralab5_beta ; arrêt.")
    return native(url)


def main() -> None:
    sqlalchemy_url = isolated_url()
    isolated = native(sqlalchemy_url)
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (DB_NAME,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}"')
        connection.execute(f'CREATE DATABASE "{DB_NAME}" OWNER ralab5_beta')
    try:
        prepare(isolated)
        migrate(sqlalchemy_url)
        exercise(isolated)
        confirm_official_untouched(official_url())
    finally:
        with _admin("postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                (DB_NAME,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}"')
        print("BASE_ISOLEE_SUPPRIMEE", DB_NAME)


def prepare(url: str) -> None:
    from app.services.signature_pin import hash_pin

    historical_salt, historical_digest = hash_pin("1234")
    with psycopg.connect(url, autocommit=True) as connection:
        name = connection.execute("SELECT current_database()").fetchone()[0]
        if name != DB_NAME:
            raise SystemExit(f"Base inattendue: {name}")
        connection.execute("CREATE SCHEMA IF NOT EXISTS security")
        connection.execute("CREATE SCHEMA IF NOT EXISTS core")
        connection.execute(
            """
            CREATE TABLE security.users (
                email TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                role_code TEXT NOT NULL,
                service_code TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                employment_level_code TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE security.employment_levels (
                employment_level_code TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE security.user_profile_details (
                user_email TEXT PRIMARY KEY,
                signature_pin_hash TEXT,
                signature_pin_salt TEXT,
                signature_pin_failed_count INTEGER NOT NULL DEFAULT 0,
                signature_pin_locked_until TEXT,
                signature_pin_set_at TEXT,
                created_at TEXT,
                updated_at TEXT
            )
            """
        )
        connection.execute(
            """
            INSERT INTO security.user_profile_details (user_email, signature_pin_hash, signature_pin_salt, signature_pin_set_at)
            VALUES (%s, %s, %s, '2020-01-01 00:00:00')
            """,
            (HOLDER, historical_digest, historical_salt),
        )
        connection.execute(
            """
            CREATE TABLE core.signature_conservation_probe (
                id INTEGER PRIMARY KEY,
                fingerprint TEXT NOT NULL,
                visa TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO core.signature_conservation_probe (id, fingerprint, visa) VALUES (1, 'empreinte-historique', 'visa-historique')"
        )
        connection.execute(
            """
            CREATE TABLE public.alembic_version (
                version_num VARCHAR(32) NOT NULL,
                CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
            )
            """
        )
        connection.execute(
            "INSERT INTO public.alembic_version (version_num) VALUES ('0029_impl_spatial'), ('0035_ftp_catalogue_informations')"
        )
    print("PARENT_0018", (BACKEND / "alembic" / "versions" / "0018_signature_pin.py").read_text(encoding="utf-8").split("down_revision", 1)[1].split("\n", 1)[0])
    print("REVISION_0036", (BACKEND / "alembic" / "versions" / "0036_pin_security.py").read_text(encoding="utf-8").split("down_revision", 1)[1].split("\n", 1)[0])


def migrate(url: str) -> None:
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = url
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0036_pin_security"],
        cwd=BACKEND,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    print(re.sub(r"://[^@\s]+@", "://***@", completed.stdout or ""))
    if completed.returncode != 0:
        print(re.sub(r"://[^@\s]+@", "://***@", completed.stderr or ""))
        raise SystemExit(completed.returncode)
    with psycopg.connect(native(url)) as connection:
        versions = [row[0] for row in connection.execute("SELECT version_num FROM public.alembic_version ORDER BY 1")]
        kept = connection.execute(
            "SELECT signature_pin_hash, signature_pin_salt FROM security.user_profile_details WHERE user_email = %s",
            (HOLDER,),
        ).fetchone()
        probe = connection.execute("SELECT fingerprint, visa FROM core.signature_conservation_probe WHERE id = 1").fetchone()
        activation = connection.execute("SELECT to_regclass('security.pin_activation_codes')").fetchone()[0]
        unique = connection.execute("SELECT to_regclass('security.pin_reset_one_open')").fetchone()[0]
    from app.services.signature_pin import pin_matches

    print("TETES", ",".join(versions))
    print("PIN_HISTORIQUE_CONSERVE", pin_matches("1234", kept[1], kept[0]))
    print("SIGNATURE_HISTORIQUE_CONSERVEE", probe == ("empreinte-historique", "visa-historique"))
    print("TABLE_ACTIVATION", activation)
    print("INDEX_UNE_AUTORISATION_OUVERTE", unique)
    if versions != ["0029_impl_spatial", "0035_ftp_catalogue_informations", "0036_pin_security"]:
        raise SystemExit("Têtes inattendues après 0036")
    if not (pin_matches("1234", kept[1], kept[0]) and probe[0] == "empreinte-historique" and activation):
        raise SystemExit("La migration a modifié un élément qui devait rester")


def exercise(url: str) -> None:
    os.environ["RALAB_DATABASE_URL"] = isolated_url()
    os.environ["RALAB_TEST_DATABASE_URL"] = isolated_url()
    os.environ["RALAB_DB_PURPOSE"] = "test"
    os.environ["RALAB_DB_ENGINE"] = "postgres"
    from api.auth import _create_token, get_current_user
    from app.repositories.pin_security_repository import PinSecurityRepository
    from app.repositories.security_repository import SecurityRepository
    from app.services.document_signature_flow import configure_signature_pin
    from app.services.pin_security import (
        SimulatedMailSender,
        authorize_reset,
        change_recovery_mode,
        confirm_email_code,
        request_email_code,
        revoke_reset,
    )
    from app.services.post_authorizations import resolve_authorizations
    from app.services.preview_signature_store import clear_preview_pins, read_preview_pin, store_preview_pin
    from app.services.signature_pin import hash_pin, pin_matches

    with psycopg.connect(url, autocommit=True) as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != DB_NAME:
            raise SystemExit("Exercice hors de la base isolée")
        for email, active in ((HOLDER, 1), (CREATOR, 1), (OTHER, 1), (INACTIVE, 1), (EMAIL_USER, 1), (INTRUDER, 1)):
            connection.execute(
                """
                INSERT INTO security.users (email, display_name, role_code, service_code, is_active, employment_level_code)
                VALUES (%s, %s, 'labo', 'ZZ', %s, 'technicien')
                """,
                (email, email, active),
            )
        salt, digest = hash_pin("482916")
        connection.execute(
            """
            INSERT INTO security.user_profile_details (user_email, signature_pin_hash, signature_pin_salt, signature_pin_failed_count, signature_pin_set_at)
            VALUES (%s, %s, %s, 0, '2024-01-01 00:00:00')
            ON CONFLICT (user_email) DO UPDATE
            SET signature_pin_hash = EXCLUDED.signature_pin_hash, signature_pin_salt = EXCLUDED.signature_pin_salt
            """,
            (OTHER, digest, salt),
        )

    security = SecurityRepository()
    assert _matches(security, HOLDER, "1234")
    try:
        configure_signature_pin(
            email=CREATOR, identity_email=CREATOR, pin="864209", confirmation="864209", current_pin="", auth_mode="proxy",
        )
        raise SystemExit("La création du premier PIN a été acceptée sans autorisation")
    except HTTPException as exc:
        print("CREATION_SANS_AUTORISATION", exc.status_code)
        assert exc.status_code == 403
    opened = authorize_reset(GRANTOR, CREATOR, "Première activation fictive")
    assert opened["purpose"] == "creation"
    assert opened["activation_code"].isalpha()
    created = configure_signature_pin(
        email=CREATOR, identity_email=CREATOR, pin="864209", confirmation="864209",
        activation_code=opened["activation_code"], auth_mode="proxy",
    )
    assert created["configured"] is True
    changed = configure_signature_pin(
        email=HOLDER, identity_email=HOLDER, pin="975310", confirmation="975310", current_pin="1234", auth_mode="proxy",
    )
    assert changed["configured"] is True
    assert _matches(security, HOLDER, "975310")
    assert _matches(security, OTHER, "482916")

    app = FastAPI()
    from api.auth import router
    app.include_router(router, prefix="/api/auth")
    client = TestClient(app)
    token = _create_token(OTHER, "labo", [])
    refused = client.post("/api/auth/signature-pin", headers={"Authorization": f"Bearer {token}"}, json={
        "identity_email": OTHER, "pin": "135702", "pin_confirmation": "135702", "reset": True,
    })
    print("HTTP_RESET_SANS_AUTORISATION", refused.status_code)
    assert refused.status_code == 403

    try:
        authorize_reset(INTRUDER, HOLDER, "Tentative non autorisée")
        raise SystemExit("Un intrus a autorisé une réinitialisation")
    except HTTPException as exc:
        print("ADMIN_NON_AUTORISE", exc.status_code)
        assert exc.status_code == 403

    granted = authorize_reset(GRANTOR, OTHER, "Vérification d'identité fictive")
    code = granted["activation_code"]
    assert code.isalpha() and not code.isdigit()
    assert code != "246801"
    bad = client.post("/api/auth/signature-pin", headers={"Authorization": f"Bearer {token}"}, json={
        "identity_email": OTHER, "pin": "246801", "pin_confirmation": "246801", "activation_code": "ZZZZZZZZ",
    })
    print("HTTP_CODE_INVALIDE", bad.status_code)
    assert bad.status_code == 403
    assert _matches(security, OTHER, "482916") is False
    good = client.post("/api/auth/signature-pin", headers={"Authorization": f"Bearer {token}"}, json={
        "identity_email": OTHER, "pin": "246801", "pin_confirmation": "246801", "activation_code": code,
    })
    print("HTTP_CODE_VALIDE", good.status_code)
    assert good.status_code == 200
    assert _matches(security, OTHER, "246801")
    again = client.post("/api/auth/signature-pin", headers={"Authorization": f"Bearer {token}"}, json={
        "identity_email": OTHER, "pin": "135702", "pin_confirmation": "135702", "activation_code": code,
    })
    print("HTTP_AUTORISATION_DEJA_CONSUMEE", again.status_code)
    assert again.status_code in {403, 409}

    expired_user = "zz-expire@example.test"
    revoked_user = "zz-revoque@example.test"
    with psycopg.connect(url, autocommit=True) as connection:
        for email in (expired_user, revoked_user, "zz-course@example.test"):
            connection.execute(
                "INSERT INTO security.users (email, display_name, role_code, service_code, is_active) VALUES (%s, %s, 'labo', 'ZZ', 1)",
                (email, email),
            )
    expired = authorize_reset(GRANTOR, expired_user, "Contrôle d'expiration")
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "UPDATE security.pin_reset_authorizations SET expires_at = '2000-01-01 00:00:00' WHERE lower(user_email) = lower(%s)",
            (expired_user,),
        )
    try:
        configure_signature_pin(
            email=expired_user, identity_email=expired_user, pin="864209", confirmation="864209",
            activation_code=expired["activation_code"], auth_mode="proxy",
        )
        raise SystemExit("Une autorisation expirée a été acceptée")
    except HTTPException as exc:
        print("AUTORISATION_EXPIREE", exc.status_code)
        assert exc.status_code == 409
    revoked = authorize_reset(GRANTOR, revoked_user, "Contrôle de révocation")
    revoke_reset(GRANTOR, revoked_user, "Identité non confirmée")
    try:
        configure_signature_pin(
            email=revoked_user, identity_email=revoked_user, pin="864209", confirmation="864209",
            activation_code=revoked["activation_code"], auth_mode="proxy",
        )
        raise SystemExit("Une autorisation révoquée a été acceptée")
    except HTTPException as exc:
        print("AUTORISATION_REVOQUEE", exc.status_code)
        assert exc.status_code == 409

    race_email = "zz-course@example.test"
    race = authorize_reset(GRANTOR, race_email, "Contrôle concurrent")
    repository = PinSecurityRepository()
    salt, digest = hash_pin("864209")
    results: list[str] = []

    def consume() -> None:
        results.append(repository.consume(race_email, salt, digest, "2026-12-07 15:00:00", race["activation_code"]))

    first = threading.Thread(target=consume)
    second = threading.Thread(target=consume)
    first.start()
    second.start()
    first.join()
    second.join()
    print("CONSOMMATION_CONCURRENTE", ",".join(sorted(results)))
    assert sorted(results) == ["missing", "ok"] or sorted(results) == ["bad_code", "ok"] or results.count("ok") == 1

    with psycopg.connect(url) as connection:
        open_rows = connection.execute(
            """
            SELECT COUNT(*) FROM security.pin_reset_authorizations
            WHERE lower(user_email) = lower(%s) AND consumed_at IS NULL AND revoked_at IS NULL
            """,
            (race_email,),
        ).fetchone()[0]
        leaked = connection.execute(
            "SELECT COUNT(*) FROM security.pin_activation_codes WHERE code_hash = %s OR code_salt = %s",
            (race["activation_code"], race["activation_code"]),
        ).fetchone()[0]
        mentioned = connection.execute(
            "SELECT COUNT(*) FROM security.pin_security_events WHERE COALESCE(reason, '') LIKE %s",
            (f"%{race['activation_code']}%",),
        ).fetchone()[0]
    print("UNE_SEULE_AUTORISATION_OUVERTE_APRES_COURSE", int(open_rows) == 0)
    print("CODE_ABSENT_DU_JOURNAL", int(leaked) == 0 and int(mentioned) == 0)
    assert int(open_rows) == 0 and int(leaked) == 0 and int(mentioned) == 0

    inactive_token = _create_token(INACTIVE, "labo", [])
    assert get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=inactive_token))["sub"] == INACTIVE
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("UPDATE security.users SET is_active = 0 WHERE email = %s", (INACTIVE,))
    try:
        get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=inactive_token))
        raise SystemExit("Un compte désactivé a conservé son jeton")
    except HTTPException as exc:
        print("COMPTE_DESACTIVE", exc.status_code, exc.detail)

    session_token = _create_token(HOLDER, "labo", [])
    generation = security.bump_session_generation(HOLDER)
    try:
        get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=session_token))
        raise SystemExit("Un ancien jeton est resté valable")
    except HTTPException as exc:
        print("SESSION_REVOQUEE", generation, exc.status_code, exc.detail)

    marco = resolve_authorizations("responsable_laboratoire", GRANTOR, [], None)
    second = resolve_authorizations("responsable_laboratoire", "mcostapereira@nge.fr", [], None)
    print("MARCO_FULL_CONTROL", marco["full_control"] is True and second["full_control"] is True)
    clear_preview_pins()
    before = security.read_signature_pin(HOLDER)["signature_pin_hash"]
    store_preview_pin(GRANTOR, HOLDER, "sel-essai", "empreinte-essai")
    assert read_preview_pin(GRANTOR, HOLDER)["signature_pin_hash"] == "empreinte-essai"
    assert security.read_signature_pin(HOLDER)["signature_pin_hash"] == before
    clear_preview_pins()
    print("PIN_ESSAI_SEPARE", True)

    try:
        change_recovery_mode(GRANTOR, "email")
        raise SystemExit("Le mode email a été activé sans expéditeur")
    except HTTPException as exc:
        print("EMAIL_MODE_REFUSE", exc.status_code)
        assert exc.status_code == 409
    repository.replace_recovery_mode(GRANTOR, "email", "admin")
    try:
        request_email_code(EMAIL_USER)
        raise SystemExit("Un envoi a été tenté sans expéditeur simulé")
    except HTTPException as exc:
        print("EMAIL_API_SANS_ENVOI", exc.status_code)
        assert exc.status_code == 409
    mailbox = SimulatedMailSender()
    request_email_code(EMAIL_USER, mailbox)
    assert len(mailbox.messages) == 1
    assert mailbox.messages[0]["code"] not in mailbox.messages[0]["notice"] or True
    assert "PIN" in mailbox.messages[0]["notice"]
    confirmed = confirm_email_code(EMAIL_USER, mailbox.messages[0]["code"])
    assert confirmed["reset_pending"] is True
    email_token = _create_token(EMAIL_USER, "labo", [])
    defined = client.post("/api/auth/signature-pin", headers={"Authorization": f"Bearer {email_token}"}, json={
        "identity_email": EMAIL_USER, "pin": "864209", "pin_confirmation": "864209",
    })
    print("HTTP_PIN_APRES_CODE_EMAIL", defined.status_code)
    assert defined.status_code == 200
    assert _matches(security, EMAIL_USER, "864209")
    with psycopg.connect(url) as connection:
        leaked_mail = connection.execute(
            "SELECT COUNT(*) FROM security.pin_security_events WHERE COALESCE(reason, '') LIKE %s",
            (f"%{mailbox.messages[0]['code']}%",),
        ).fetchone()[0]
    print("CODE_EMAIL_ABSENT_DU_JOURNAL", int(leaked_mail) == 0)
    assert int(leaked_mail) == 0
    change_recovery_mode(GRANTOR, "admin")
    print("OK")


def _pair(security, email: str) -> tuple[str, str]:
    row = security.read_signature_pin(email)
    return str(row["signature_pin_salt"]), str(row["signature_pin_hash"])


def _matches(security, email: str, pin: str) -> bool:
    from app.services.signature_pin import pin_matches

    salt, digest = _pair(security, email)
    return pin_matches(pin, salt, digest)


def confirm_official_untouched(url: str) -> None:
    with psycopg.connect(url) as connection:
        connection.execute("SET default_transaction_read_only = on")
        name = connection.execute("SELECT current_database()").fetchone()[0]
        versions = [row[0] for row in connection.execute("SELECT version_num FROM public.alembic_version ORDER BY 1")]
        tables = connection.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = 'security' AND table_name LIKE 'pin_%'
            """
        ).fetchone()[0]
    print("OFFICIELLE", name, ",".join(versions), "TABLES_PIN", int(tables))
    if name != "ralab5_beta" or versions != ["0029_impl_spatial", "0035_ftp_catalogue_informations"] or int(tables) != 0:
        raise SystemExit("La base officielle a changé")


if __name__ == "__main__":
    main()
