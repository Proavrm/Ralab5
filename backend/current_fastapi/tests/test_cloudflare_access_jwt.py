"""JWT Cloudflare Access exigido em produção, sem tocar na base operacional."""
from __future__ import annotations

import os
import time
import unittest
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from starlette.requests import Request

os.environ["RALAB_AUTH_MODE"] = "proxy"
os.environ["RALAB_JWT_SECRET"] = "c" * 48
os.environ["RALAB_DB_PURPOSE"] = "development"
os.environ["RALAB_REQUIRE_PROXY_IDENTITY"] = "1"
os.environ.pop("RALAB_ACCESS_TEAM", None)
os.environ.pop("RALAB_ACCESS_AUD", None)

from api import auth  # noqa: E402


TEAM = "ralab"
ISSUER = "https://ralab.cloudflareaccess.com"
PRODUCTION_AUD = "production-application-aud"
TEST_AUD = "beta-test-application-aud"
EMAIL = "person@example.com"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _SigningKey:
    def __init__(self, key):
        self.key = key


class _KeyClient:
    def __init__(self, key):
        self.key = key
        self.calls = 0

    def get_signing_key_from_jwt(self, _token):
        self.calls += 1
        return _SigningKey(self.key)


def _request(headers: dict[str, str] | None = None) -> Request:
    raw_headers = []
    for name, value in (headers or {}).items():
        raw_headers.append((name.lower().encode("latin-1"), value.encode("latin-1")))
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/auth/login",
        "raw_path": b"/api/auth/login",
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8010),
    }
    return Request(scope)


def _token(
    *,
    key=PRIVATE_KEY,
    issuer=ISSUER,
    audience=PRODUCTION_AUD,
    email=EMAIL,
    exp_offset=600,
    nbf_offset=-10,
    algorithm="RS256",
    include_email=True,
):
    now = int(time.time())
    payload = {
        "iss": issuer,
        "aud": audience,
        "type": "app",
        "iat": now,
        "nbf": now + nbf_offset,
        "exp": now + exp_offset,
    }
    if include_email:
        payload["email"] = email
    return jwt.encode(payload, key, algorithm=algorithm)


class CloudflareAccessJwtTests(unittest.TestCase):
    def setUp(self):
        os.environ["RALAB_AUTH_MODE"] = "proxy"
        os.environ["RALAB_DB_PURPOSE"] = "production"
        os.environ["RALAB_REQUIRE_PROXY_IDENTITY"] = "1"
        os.environ["RALAB_ACCESS_TEAM"] = TEAM
        os.environ["RALAB_ACCESS_AUD"] = PRODUCTION_AUD
        self.client = _KeyClient(PRIVATE_KEY.public_key())
        self.client_patch = patch.object(auth, "_get_cloudflare_jwk_client", return_value=self.client)
        self.client_patch.start()

    def tearDown(self):
        self.client_patch.stop()
        os.environ["RALAB_DB_PURPOSE"] = "development"
        os.environ.pop("RALAB_ACCESS_TEAM", None)
        os.environ.pop("RALAB_ACCESS_AUD", None)

    def test_configuration_production_requires_team_and_audience(self):
        os.environ["RALAB_ACCESS_AUD"] = ""
        with self.assertRaises(RuntimeError):
            auth.ensure_production_access_configuration()

    def test_development_without_access_settings_keeps_the_email_header(self):
        os.environ["RALAB_DB_PURPOSE"] = "development"
        os.environ.pop("RALAB_ACCESS_TEAM", None)
        os.environ.pop("RALAB_ACCESS_AUD", None)
        request = _request({"Cf-Access-Authenticated-User-Email": EMAIL})
        self.assertEqual(auth._extract_proxy_identifier(request), EMAIL)
        self.assertEqual(self.client.calls, 0)

    def test_missing_token_rejects_email_header(self):
        request = _request({"Cf-Access-Authenticated-User-Email": EMAIL})
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_invalid_token_is_rejected(self):
        request = _request(
            {
                "Cf-Access-Jwt-Assertion": "not-a-token",
                "Cf-Access-Authenticated-User-Email": EMAIL,
            }
        )
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_expired_token_is_rejected(self):
        request = _request({"Cf-Access-Jwt-Assertion": _token(exp_offset=-120)})
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_future_token_is_rejected(self):
        request = _request({"Cf-Access-Jwt-Assertion": _token(nbf_offset=300)})
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_wrong_issuer_is_rejected_without_fetching_keys(self):
        with patch.object(auth, "_get_cloudflare_jwk_client") as fetch:
            request = _request(
                {"Cf-Access-Jwt-Assertion": _token(issuer="https://other.cloudflareaccess.com")}
            )
            self.assertEqual(auth._extract_proxy_identifier(request), "")
            fetch.assert_not_called()

    def test_wrong_audience_is_rejected(self):
        request = _request({"Cf-Access-Jwt-Assertion": _token(audience=TEST_AUD)})
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_invalid_signature_is_rejected(self):
        self.client.key = OTHER_KEY.public_key()
        request = _request({"Cf-Access-Jwt-Assertion": _token()})
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_email_header_must_match_the_token(self):
        request = _request(
            {
                "Cf-Access-Jwt-Assertion": _token(),
                "Cf-Access-Authenticated-User-Email": "other@example.com",
            }
        )
        self.assertEqual(auth._extract_proxy_identifier(request), "")

    def test_valid_token_is_accepted_and_selects_that_user(self):
        request = _request(
            {
                "Cf-Access-Jwt-Assertion": _token(email="Person@Example.com"),
                "Cf-Access-Authenticated-User-Email": "person@example.com",
            }
        )
        user = {"email": EMAIL, "is_active": 1}
        with patch.object(auth, "_resolve_proxy_user", return_value=user) as resolve, patch.object(
            auth, "_login_response", return_value={"ok": True}
        ) as login_response:
            result = auth.login(auth.LoginRequest(), request)
        resolve.assert_called_once_with(EMAIL)
        login_response.assert_called_once_with(user)
        self.assertEqual(result, {"ok": True})
        cookie_request = _request({"Cookie": f"CF_Authorization={_token()}"})
        self.assertEqual(auth._extract_proxy_identifier(cookie_request), EMAIL)

    def test_login_without_a_valid_token_is_rejected(self):
        request = _request({"Cf-Access-Authenticated-User-Email": EMAIL})
        with patch.object(auth, "_resolve_proxy_user") as resolve:
            with self.assertRaises(HTTPException) as raised:
                auth.login(auth.LoginRequest(), request)
        self.assertEqual(raised.exception.status_code, 401)
        resolve.assert_not_called()


if __name__ == "__main__":
    unittest.main()
