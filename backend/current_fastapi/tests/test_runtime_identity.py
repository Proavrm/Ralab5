"""Identité publique : commit, empreinte, et refus des chemins."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from app import runtime_identity


class RuntimeIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        runtime_identity._BACKEND_IDENTITY = None

    def test_backend_identity_omits_paths(self) -> None:
        def fake_git(args, cwd):
            if args[0] == "rev-parse":
                return "abc123def456"
            return " M dossier/secret.py\n"

        original = runtime_identity._git
        runtime_identity._git = fake_git
        try:
            payload = runtime_identity.capture_backend_identity()
        finally:
            runtime_identity._git = original
        self.assertEqual(payload["backend_commit"], "abc123def456")
        self.assertIs(payload["backend_dirty"], True)
        self.assertEqual(len(payload["backend_fingerprint"]), 16)
        encoded = json.dumps(payload)
        self.assertNotIn("secret", encoded)
        self.assertNotIn("dossier", encoded)
        self.assertNotIn("\\", encoded)

    def test_frontend_identity_rejects_a_path(self) -> None:
        info = Path(tempfile.mkdtemp()) / "build-info.json"
        try:
            info.write_text(
                json.dumps(
                    {
                        "commit": r"C:\secret\build",
                        "dirty": False,
                        "fingerprint": "0123456789abcdef",
                        "built_at": "2026-12-01T14:00:00+01:00",
                    }
                ),
                encoding="utf-8",
            )
            payload = runtime_identity.read_frontend_identity(info)
        finally:
            shutil.rmtree(info.parent, ignore_errors=True)
        self.assertIsNone(payload["frontend_commit"])
        self.assertIs(payload["frontend_dirty"], False)
        self.assertEqual(payload["frontend_fingerprint"], "0123456789abcdef")
        self.assertEqual(payload["frontend_built_at"], "2026-12-01T14:00:00+01:00")

    def test_second_capture_keeps_the_startup_instant(self) -> None:
        runtime_identity._git = lambda args, cwd: "abc123def456" if args[0] == "rev-parse" else ""
        first = runtime_identity.capture_backend_identity()
        runtime_identity._git = lambda args, cwd: "changed"
        second = runtime_identity.capture_backend_identity()
        self.assertEqual(first["backend_started_at"], second["backend_started_at"])
        self.assertEqual(second["backend_commit"], "abc123def456")


if __name__ == "__main__":
    unittest.main()
