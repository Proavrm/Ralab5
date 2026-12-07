"""Règles du PIN et de sa réinitialisation, sans base et sans envoi."""
from app.services.pin_security import (
    authorization_block_reason,
    decide_pin_write,
    email_delivery_is_operational,
    recovery_mode_is_allowed,
)
from app.services.signature_pin import hash_pin, pin_is_acceptable, pin_matches


def test_existing_short_pin_still_matches_but_cannot_be_chosen_again():
    salt, digest = hash_pin("1234")
    assert pin_matches("1234", salt, digest)
    assert not pin_is_acceptable("1234")
    assert not pin_is_acceptable("123456")
    assert not pin_is_acceptable("111111")
    assert pin_is_acceptable("864209")
    assert "1234" not in digest


def test_open_session_does_not_replace_a_pin_and_jwt_freshness_is_not_the_gate():
    from app.services.pin_security import new_activation_code

    assert decide_pin_write(
        has_pin=True, pending=False, reset_flag=True, auth_mode="proxy",
        identity_fresh=True, current_ok=False, new_ok=True,
    ) == "reject_self_service_reset"
    assert decide_pin_write(
        has_pin=False, pending=True, reset_flag=False, auth_mode="proxy",
        identity_fresh=False, current_ok=False, new_ok=True,
    ) == "consume_authorization"
    assert decide_pin_write(
        has_pin=False, pending=True, reset_flag=False, auth_mode="proxy",
        identity_fresh=True, current_ok=False, new_ok=True,
    ) == "consume_authorization"
    assert decide_pin_write(
        has_pin=False, pending=False, reset_flag=False, auth_mode="proxy",
        identity_fresh=False, current_ok=False, new_ok=True,
    ) == "reject_needs_authorization"
    assert decide_pin_write(
        has_pin=False, pending=False, reset_flag=False, auth_mode="proxy",
        identity_fresh=False, current_ok=False, new_ok=True, opening_allowed=True,
    ) == "create"
    code = new_activation_code()
    assert len(code) == 8
    assert code.isalpha()
    assert not pin_is_acceptable(code)


def test_email_recovery_stays_disabled_until_delivery_exists():
    assert email_delivery_is_operational() is False
    assert recovery_mode_is_allowed("admin") is True
    assert recovery_mode_is_allowed("email") is False
    assert recovery_mode_is_allowed("both") is False


def test_reset_authorization_is_single_use_and_expires():
    assert authorization_block_reason(None) == "missing"
    assert authorization_block_reason({
        "expires_at": "2099-01-01 00:00:00",
        "consumed_at": None,
        "revoked_at": None,
    }) == ""
    assert authorization_block_reason({
        "expires_at": "2099-01-01 00:00:00",
        "consumed_at": "2026-01-01 00:00:00",
        "revoked_at": None,
    }) == "consumed"
    assert authorization_block_reason({
        "expires_at": "2000-01-01 00:00:00",
        "consumed_at": None,
        "revoked_at": None,
    }) == "expired"
