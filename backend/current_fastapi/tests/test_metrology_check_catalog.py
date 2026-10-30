"""Phase 2.3.2 — les 14 modèles restent non validés et ne créent aucune session."""
from __future__ import annotations

import sqlite3

import pytest

from app.core.database import ensure_ralab5_schema, get_db_path
from app.models.metrology_check import CheckAcknowledgement
from app.models.qualite import EquipmentCreateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.metrology_check_calc import dose_gaps, judge_conformity
from app.services.metrology_check_catalog import install_constat_templates, simulate_catalog, sources_dir
from app.services.metrology_check_service import CheckValidationError, MetrologyCheckService
from app.models.metrology_check import CheckSessionStart


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "catalog.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    ensure_ralab5_schema(path)
    return path


def test_fourteen_models_are_created_without_sessions_or_automatic_validation(db_path):
    if not sources_dir().exists():
        pytest.skip("constats absents")
    stored = install_constat_templates()
    assert len(stored) == 14
    assert len({item["catalog_key"] for item in stored}) == 14
    assert all(item["review_status"] != "valide" for item in stored)
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT COUNT(*) FROM qualite_metrology_check_session").fetchone()[0] == 0
    tamis = next(item for item in stored if item["catalog_key"] == "tamis_trous")
    assert len(tamis["items"]) == 3
    assert any(item["key"] == "ouverture_nominale" for item in tamis["parameter_definitions"])
    dame = next(item for item in stored if item["catalog_key"] == "dame_proctor")
    assert dame["review_status"] == "brouillon"
    assert any(item["key"] == "type_dame" for item in dame["parameter_definitions"])
    moule = next(item for item in stored if item["catalog_key"] == "moule_cbr")
    labels = [item["label"] for item in moule["items"]]
    assert "Nombre et diamètre des trous de l'embase" not in labels
    assert "Nombre de trous de l'embase" in labels
    assert "Diamètre des trous de l'embase" in labels
    waiting = {item["catalog_key"] for item in stored if item["review_status"] == "a_valider"}
    assert waiting == {"vase_dewar", "poutre_benkelman", "bac_epandage"}
    ready = [item for item in stored if item["review_status"] == "brouillon"]
    assert len(ready) == 11


def test_operational_use_requires_validation_and_an_explicit_reason(db_path):
    if not sources_dir().exists():
        pytest.skip("constats absents")
    stored = install_constat_templates()
    dame = next(item for item in stored if item["catalog_key"] == "dame_proctor")
    dewar = next(item for item in stored if item["catalog_key"] == "vase_dewar")
    equipment = EquipmentRepository().create(EquipmentCreateSchema(code="DAME-T", label="Dame test"))
    with pytest.raises(CheckValidationError):
        MetrologyCheckService().start_session(equipment.uid, CheckSessionStart(template_id=dame["uid"]))
    validated = MetrologyCheckService().validate_template(dame["uid"], [])
    assert validated["review_status"] == "valide"
    assert validated["version"] == dame["version"]
    assert validated["source_file"] == dame["source_file"]
    assert validated["source_warnings"] == dame["source_warnings"]
    assert validated["validated_on"]
    assert validated["validated_by"] is None
    with pytest.raises(CheckValidationError):
        MetrologyCheckService().validate_template(dewar["uid"], [])
    with pytest.raises(CheckValidationError):
        MetrologyCheckService().validate_template(dewar["uid"], [
            CheckAcknowledgement(key="masse", reason="Tolérance de masse laissée ouverte, nominal 290 g conservé."),
        ])
    mass = next(item for item in dewar["items"] if item["item_key"] == "masse")
    assert mass["tolerance_status"] == "a_valider"
    assert mass["auto_conform"] is False
    assert mass["nominal_value"] == "290"
    still = MetrologyCheckService().get_template(dewar["uid"])
    assert still["review_status"] == "a_valider"
    operational = MetrologyCheckService().list_templates(operational=True)
    assert {item["catalog_key"] for item in operational} == {"dame_proctor"}
    assert sqlite3.connect(get_db_path()).execute(
        "SELECT COUNT(*) FROM qualite_metrology_check_session"
    ).fetchone()[0] == 0


def test_blue_series_and_catalog_simulation_match_the_source_readings(db_path):
    gaps = dose_gaps([2.1, 6.7, 11.8, 19.8, 29.8], {"baseline": "volume"}, {"volume": [2, 4, 6, 8, 10]})
    assert gaps == pytest.approx([0.1, 0.6, -0.9, 0.0, 0.0])
    assert all(judge_conformity(gap, auto=True, low=-1, high=1) == "conforme" for gap in gaps)
    if not sources_dir().exists():
        pytest.skip("constats absents")
    stored = install_constat_templates()
    results = {item["catalog_key"]: item for item in simulate_catalog(stored)}
    failed = {key: value["problems"] for key, value in results.items() if value["status"] != "OK"}
    assert failed == {}
    dame = results["dame_proctor"]
    assert any("Hauteur" in note for note in dame["divergences"])
    service = MetrologyCheckService()
    target = next(item for item in stored if item["catalog_key"] == "dame_proctor")
    service.record_simulation(target["uid"], {
        "status": dame["status"],
        "problems": dame["problems"],
        "divergences": dame["divergences"],
    })
    frozen = service.get_template(target["uid"])["simulation_snapshot"]
    service.validate_template(target["uid"], [])
    again = {item["catalog_key"]: item for item in simulate_catalog(service.list_templates(include_inactive=True))}
    assert again["dame_proctor"] == dame
    assert service.get_template(target["uid"])["simulation_snapshot"] == frozen
