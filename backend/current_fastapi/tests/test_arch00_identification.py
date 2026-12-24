import pytest

from app.services.identification_codes import (
    IdentificationError,
    demande_code_for_user,
    executing_lab_for_user,
    is_rst_post,
    is_rst_rattachement,
)
from app.services.intervention_reference_service import parse_intervention_reference


class FakeConn:
    def execute(self, sql, params=()):
        text = " ".join(str(sql).split()).lower()
        if "from laboratoires" in text and "distinct region" in text:
            return FakeResult([{"region": "ARS"}, {"region": "SVV"}])
        if "from laboratoires" in text and "where upper(code)" in text:
            code = str(params[0]).upper()
            regions = {"SP": "ARS", "PDC": "ARS", "LC": "SVV", "SEG": "SVV"}
            return FakeResult([{"region": regions[code]}] if code in regions else [])
        if "from laboratoires" in text:
            return FakeResult([{"code": "LC"}, {"code": "PDC"}, {"code": "SEG"}, {"code": "SP"}])
        raise AssertionError(sql)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


def test_rst_ars_demande_code():
    user = {"employment_level_code": "referent_scientifique_technique", "service_code": "ARS"}
    assert demande_code_for_user(FakeConn(), user) == "RSTARS"


def test_rst_adjoint_on_sp_uses_lab_region():
    user = {"employment_level_code": "referent_scientifique_technique_adjoint", "service_code": "SP"}
    assert demande_code_for_user(FakeConn(), user) == "RSTARS"


def test_lab_user_keeps_lab_code():
    user = {"employment_level_code": "technicien_laboratoire", "service_code": "PDC"}
    assert demande_code_for_user(FakeConn(), user) == "PDC"
    assert executing_lab_for_user(FakeConn(), user) == "PDC"
    with pytest.raises(IdentificationError, match="rattachement"):
        executing_lab_for_user(FakeConn(), user, "SP")


def test_rst_without_session_cannot_invent_an_execution_lab():
    user = {"employment_level_code": "referent_scientifique_technique", "service_code": "ARS"}
    with pytest.raises(IdentificationError, match="Laboratoire"):
        executing_lab_for_user(FakeConn(), user, "SP")


def test_rst_helpers():
    assert is_rst_post("referent_scientifique_technique")
    assert is_rst_rattachement("RSTARS")
    assert parse_intervention_reference("2026-SP-INT0069") == (2026, "SP", 69)
    assert parse_intervention_reference("2026-SP-I0001") == (2026, "SP", 1)


def test_inherited_lab_is_kept_when_already_defined():
    user = {"employment_level_code": "technicien_laboratoire", "service_code": "SP", "email": ""}
    assert executing_lab_for_user(FakeConn(), user, "PDC", inherited_lab="SP") == "SP"
    with pytest.raises(IdentificationError, match="rattachement"):
        executing_lab_for_user(
            FakeConn(),
            {"employment_level_code": "technicien_laboratoire", "service_code": "PDC"},
            inherited_lab="SP",
        )
