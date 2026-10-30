"""Phase 2.3.1 — tolérances, calculs sûrs, conformité déclarée et paramètres."""
from __future__ import annotations

import sqlite3

import openpyxl
import pytest

from app.core.database import ensure_ralab5_schema
from app.models.metrology_check import (
    CheckItemWrite,
    CheckMeasureWrite,
    CheckParameterWrite,
    CheckResultWrite,
    CheckSessionStart,
    CheckSessionWrite,
    CheckTemplateWrite,
)
from app.models.qualite import EquipmentCreateSchema
from app.repositories.qualite_repository import EquipmentRepository
from app.services.metrology_check_calc import propose_composite_split
from app.services.metrology_check_import import preview_check_workbook
from app.services.metrology_check_service import CheckValidationError, MetrologyCheckService
from app.services.metrology_tolerance import parse_tolerance


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "checks.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(path))
    monkeypatch.setenv("RALAB5_METROLOGY_STORAGE", str(tmp_path / "storage"))
    ensure_ralab5_schema(path)
    return path


def _start(template, code="EQ"):
    conn = sqlite3.connect(db_path_of())
    conn.execute(
        "UPDATE qualite_metrology_check_template SET review_status='valide' WHERE id=?",
        [template["uid"]],
    )
    conn.commit()
    conn.close()
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code=code,
        label=code,
        equipment_type=template["equipment_type"],
    ))
    session = MetrologyCheckService().start_session(
        equipment.uid,
        CheckSessionStart(template_id=template["uid"], issuing_lab_code="SP"),
    )
    return equipment, session


def db_path_of():
    from app.core.database import get_db_path
    return str(get_db_path())


def test_parser_covers_the_simple_forms_found_in_the_constats():
    plus = parse_tolerance("305 +/- 2 mm")
    assert plus["status"] == "parsed"
    assert plus["nominal"] == 305
    assert plus["tolerance_min"] == 303
    assert plus["tolerance_max"] == 307
    assert plus["unit"] == "mm"
    assert plus["operator"] == "+/-"
    assert parse_tolerance("50 +/- 0,5")["tolerance_min"] == 49.5
    upper = parse_tolerance("≤ 300 g")
    assert upper["tolerance_max"] == 300 and upper["tolerance_min"] is None and upper["unit"] == "g"
    lower = parse_tolerance("≥ 25")
    assert lower["tolerance_min"] == 25 and lower["operator"] == ">="
    assert parse_tolerance("≥ 5 mm")["unit"] == "mm"
    strict = parse_tolerance("< 0.1 mm")
    assert strict["tolerance_max"] == 0.1 and strict["high_inclusive"] is False
    band = parse_tolerance("20 à 45°")
    assert band["tolerance_min"] == 20 and band["tolerance_max"] == 45 and band["unit"] == "°"
    narrow = parse_tolerance("0 à 0,1")
    assert narrow["tolerance_min"] == 0 and narrow["tolerance_max"] == 0.1
    mass = parse_tolerance("2.3 kg +/- 1 kg")
    assert mass["nominal"] == pytest.approx(2.3)
    assert mass["tolerance_min"] == pytest.approx(1.3)
    assert mass["tolerance_max"] == pytest.approx(3.3)
    assert mass["unit"] == "kg"
    ambiguous = parse_tolerance("environ 2 mm")
    assert ambiguous["status"] == "a_valider"
    assert ambiguous["tolerance_min"] is None and ambiguous["tolerance_max"] is None
    assert ambiguous["source"] == "environ 2 mm"


def test_sum_of_two_weighings(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Surcharge",
        equipment_type="Anneau",
        items=[CheckItemWrite(
            item_key="masse",
            label="Masse",
            formula="somme",
            tolerance_text="2.3 kg +/- 1 kg",
            auto_conform=True,
            measurement_count=2,
        )],
    ))
    _, session = _start(template, "SUR")
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="masse", measures=[
            CheckMeasureWrite(position=1, numeric_value=1.17, source_text="1.17"),
            CheckMeasureWrite(position=2, numeric_value=1.171, source_text="1.171"),
        ], source_formula="=1.17+1.171", source_tolerance="2.3kg +/-1kg"),
    ]))
    result = saved["results"][0]
    assert result["numeric_value"] == pytest.approx(2.341)
    assert len(result["measures"]) == 2
    assert result["source_formula"] == "=1.17+1.171"
    assert result["source_tolerance"] == "2.3kg +/-1kg"
    assert result["computed_conformity"] == "conforme"


def test_subtraction_keeps_both_raw_measures(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Moule",
        equipment_type="Moule CBR",
        items=[CheckItemWrite(item_key="embase", label="Épaisseur d'embase", formula="soustraction", measurement_count=2, auto_conform=True, tolerance_min=7)],
    ))
    _, session = _start(template, "MCF")
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="embase", measures=[
            CheckMeasureWrite(position=1, numeric_value=11.49),
            CheckMeasureWrite(position=2, numeric_value=3),
        ], source_formula="=11.49-3"),
    ]))
    result = saved["results"][0]
    assert result["numeric_value"] == pytest.approx(8.49)
    assert [measure["numeric_value"] for measure in result["measures"]] == [11.49, 3]
    assert result["computed_conformity"] == "conforme"


def test_gap_depends_on_the_previous_result(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Bleu",
        equipment_type="Distributeur",
        items=[
            CheckItemWrite(item_key="volume_1", label="Volume 1"),
            CheckItemWrite(item_key="masse_1", label="Masse 1"),
            CheckItemWrite(item_key="volume_2", label="Volume 2"),
            CheckItemWrite(item_key="masse_2", label="Masse 2"),
            CheckItemWrite(item_key="ecart_2", label="Écart 2", result_kind="calculated", formula="ecart_precedent(masse_2, volume_2, masse_1)", auto_conform=True, tolerance_max=1),
        ],
    ))
    _, session = _start(template, "DIS")
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="volume_1", measures=[CheckMeasureWrite(position=1, numeric_value=2)]),
        CheckResultWrite(item_key="masse_1", measures=[CheckMeasureWrite(position=1, numeric_value=2.1)]),
        CheckResultWrite(item_key="volume_2", measures=[CheckMeasureWrite(position=1, numeric_value=4)]),
        CheckResultWrite(item_key="masse_2", measures=[CheckMeasureWrite(position=1, numeric_value=6.7)]),
    ]))
    gap = next(row for row in saved["results"] if row["item_key"] == "ecart_2")
    assert gap["numeric_value"] == pytest.approx(0.6)


def test_measurement_count_can_come_from_the_session(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Série",
        equipment_type="Tamis",
        items=[CheckItemWrite(item_key="trou", label="Trou", measurement_count=1, measurement_count_mode="session", formula="moyenne")],
    ))
    _, session = _start(template, "TAM")
    measures = [CheckMeasureWrite(position=index, numeric_value=4) for index in range(1, 5)]
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="trou", measures=measures),
    ]))
    assert len(saved["results"][0]["measures"]) == 4
    assert saved["results"][0]["numeric_value"] == 4


def test_override_requires_a_reason(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Masse",
        equipment_type="Dame",
        items=[CheckItemWrite(item_key="masse", label="Masse", tolerance_min=10, tolerance_max=12, auto_conform=True)],
    ))
    _, session = _start(template, "DAME")
    with pytest.raises(CheckValidationError):
        MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
            CheckResultWrite(
                item_key="masse",
                measures=[CheckMeasureWrite(position=1, numeric_value=20)],
                declared_conformity="conforme",
                conformity_override="conforme",
            ),
        ]))
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(
            item_key="masse",
            measures=[CheckMeasureWrite(position=1, numeric_value=20)],
            declared_conformity="conforme",
            conformity_override="conforme",
            override_reason="Valeur historique conservée, hors calcul.",
        ),
    ]))
    result = saved["results"][0]
    assert result["computed_conformity"] == "non_conforme"
    assert result["final_conformity"] == "conforme"
    assert result["override_reason"]
    done = MetrologyCheckService().finalize(session["uid"], validate=True)
    assert done["status"] == "validated"


def test_composite_line_is_proposed_and_not_saved(db_path):
    assert propose_composite_split("Nombre et diamètre des trous de l'embase") == ["Nombre de trous", "Diamètre des trous"]
    path = db_path.parent / "moule.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "MPF"
    sheet["E10"] = "Moule CBR fendu"
    sheet["E14"] = "MPFLM0001"
    sheet["C77"] = "Eléments constitutifs du moule"
    sheet["E77"] = "Tolérances"
    sheet["F77"] = "Valeurs mesurées"
    sheet["H77"] = "Conformité"
    sheet["C92"] = "Nombre et diamètre des trous de l'embase"
    sheet["E92"] = "≥ 25"
    sheet["F92"] = 28
    sheet["H92"] = "conforme"
    sheet["E93"] = "2.5+/-1"
    sheet["F93"] = 1.5
    sheet["H93"] = "conforme"
    book.save(path)
    before = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_metrology_check_template").fetchone()[0]
    preview = preview_check_workbook(path)
    after = sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM qualite_metrology_check_template").fetchone()[0]
    assert before == after
    assert preview["saved"] is False
    proposal = next(item for item in preview["proposals"] if item["sheet"] == "MPF")
    labels = [item["label"] for item in proposal["items"]]
    assert "Nombre et diamètre des trous de l'embase" in labels
    assert "2.5+/-1" in labels
    assert proposal["split_proposals"] == [["Nombre de trous", "Diamètre des trous"]]


def test_non_conform_count_uses_every_recorded_measure(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Tamis",
        equipment_type="Tamis",
        items=[
            CheckItemWrite(
                item_key="trous",
                label="Ouverture",
                nominal_value="4",
                tolerance_min=3.87,
                tolerance_max=4.13,
                auto_conform=True,
                conformity_scope="each_measure",
                measurement_count_mode="session",
            ),
            CheckItemWrite(
                item_key="nc",
                label="Nombre de trous NC",
                result_kind="calculated",
                formula="compte_nc(trous)",
                auto_conform=True,
                tolerance_max=0,
            ),
        ],
    ))
    _, session = _start(template, "TAMNC")
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="trous", measures=[
            CheckMeasureWrite(position=1, numeric_value=4.05),
            CheckMeasureWrite(position=2, numeric_value=4.2),
            CheckMeasureWrite(position=3, numeric_value=4.0),
        ]),
    ]))
    holes = next(row for row in saved["results"] if row["item_key"] == "trous")
    count = next(row for row in saved["results"] if row["item_key"] == "nc")
    assert holes["computed_conformity"] == "non_conforme"
    assert [measure["computed_conformity"] for measure in holes["measures"]] == ["conforme", "non_conforme", "conforme"]
    assert count["numeric_value"] == 1
    assert count["computed_conformity"] == "non_conforme"


def test_pitch_series_uses_min_and_max(db_path):
    template = MetrologyCheckService().create_template(CheckTemplateWrite(
        name="Entraxe",
        equipment_type="Tamis",
        items=[CheckItemWrite(
            item_key="entraxe",
            label="Entraxe",
            tolerance_min=4.9,
            tolerance_max=6.7,
            auto_conform=True,
            conformity_scope="each_measure",
            measurement_count_mode="session",
        )],
    ))
    _, session = _start(template, "ENT")
    saved = MetrologyCheckService().save_session(session["uid"], CheckSessionWrite(results=[
        CheckResultWrite(item_key="entraxe", measures=[
            CheckMeasureWrite(position=1, numeric_value=5.8),
            CheckMeasureWrite(position=2, numeric_value=7.1),
        ]),
    ]))
    result = saved["results"][0]
    assert result["computed_conformity"] == "non_conforme"
    assert result["measures"][1]["computed_conformity"] == "non_conforme"


def test_equipment_parameters_are_snapshotted(db_path):
    service = MetrologyCheckService()
    template = service.create_template(CheckTemplateWrite(
        name="Tamis à trous",
        equipment_type="Tamis",
        review_status="valide",
        items=[CheckItemWrite(
            item_key="trou",
            label="Ouverture",
            measurement_count=1,
            measurement_count_mode="parameter",
            measurement_count_parameter="nombre_mesures",
            parameter_bindings={"nominal_value": "ouverture", "tolerance_half": "tolerance_trou"},
            auto_conform=True,
            conformity_scope="each_measure",
        )],
    ))
    equipment = EquipmentRepository().create(EquipmentCreateSchema(
        code="TAMLM0010",
        label="Tamis 4 mm",
        equipment_type="Tamis",
    ))
    service.set_equipment_parameters(template["uid"], equipment.uid, [
        CheckParameterWrite(parameter_key="ouverture", numeric_value=4, unit="mm", source_text="4", source_file="tamis.xlsx", source_location="P10"),
        CheckParameterWrite(parameter_key="tolerance_trou", numeric_value=0.13, unit="mm", source_text="0.13"),
        CheckParameterWrite(parameter_key="nombre_mesures", numeric_value=25, text_value="25"),
    ])
    session = service.start_session(equipment.uid, CheckSessionStart(template_id=template["uid"]))
    item = session["template_snapshot"]["items"][0]
    assert item["nominal_value"] == "4.0" or item["nominal_value"] == "4"
    assert item["tolerance_min"] == pytest.approx(3.87)
    assert item["tolerance_max"] == pytest.approx(4.13)
    assert item["measurement_count"] == 25
    assert item["applied_parameters"][0]["source_file"] == "tamis.xlsx"
    service.set_equipment_parameters(template["uid"], equipment.uid, [
        CheckParameterWrite(parameter_key="ouverture", numeric_value=100, unit="mm", source_text="100"),
        CheckParameterWrite(parameter_key="tolerance_trou", numeric_value=0.85, unit="mm", source_text="0.85"),
        CheckParameterWrite(parameter_key="nombre_mesures", numeric_value=1, text_value="1"),
    ])
    kept = service.get_session(session["uid"])
    assert kept["template_snapshot"]["items"][0]["measurement_count"] == 25
    assert float(kept["template_snapshot"]["items"][0]["nominal_value"]) == 4
