"""PMT06 : rôle macrotexture, instantané daté et compétence à la date de l'essai."""
from __future__ import annotations

from datetime import date

from app.models.qualite import EquipmentCreateSchema
from app.repositories.competency_repository import CompetencyRepository
from app.repositories.qualite_repository import EquipmentRepository
from app.services.competency_situation import competency_situation
from app.services.equipment_control_nature import control_nature
from app.services.equipment_trial_selection import list_candidates
from app.services.terrain_preparation import _meta_from_pmt_form


def test_control_natures_stay_distinct():
    assert control_nature("Étalonnage") == "metrologique"
    assert control_nature("Vérification dimensionnelle") == "dimensionnelle"
    assert control_nature("Contrôle d'état") == "etat"
    assert control_nature("Conformité des billes") == "consommable"
    assert control_nature("Vérification") == "verification"


def test_preparation_keeps_recorded_snapshots_and_identities():
    historical = {"equipment_id": 1, "code": "SVV-INS-022", "verdict": "Utilisable", "assessed_on": "2024-01-01"}
    meta = _meta_from_pmt_form({
        "equipement_prevu": {
            "equipment_id": 1,
            "equipment_code": "SVV-INS-022",
            "materiel": "SVV-INS-022 — PMT Andy",
            "equipment_snapshot": historical,
            "equipment_snapshots": [historical, {"equipment_id": 2, "code": "SVV-INS-023"}],
        },
        "operateur_identites": [{"email": "Ada@Labo.fr", "display_name": "Ada"}],
    }, ["Ada"], {"volume_materiau_mm3": "25000"})
    assert meta["volume_materiau_mm3"] == "25000"
    assert meta["equipement_utilise"]["equipment_snapshots"][0]["assessed_on"] == "2024-01-01"
    assert meta["operateur_identites"] == [{"email": "ada@labo.fr", "display_name": "Ada"}]
    kept = _meta_from_pmt_form({"identification": "Zone"}, ["Ada"], meta)
    assert kept["equipement_utilise"]["equipment_snapshot"]["assessed_on"] == "2024-01-01"
    assert kept["operateur_identites"][0]["email"] == "ada@labo.fr"


def test_macrotexture_role_keeps_lab_and_full_snapshot(db_path):
    repository = EquipmentRepository()
    repository.create(EquipmentCreateSchema(
        code="ZZ-PMT-KIT",
        label="PMT Andy",
        category="Terrain",
        status="En service",
        labo_code="LC",
        lieu="MOBILE",
        equipment_type="macrotexture",
        metrology_required=False,
        volume_cm3=25000,
    ))
    repository.create(EquipmentCreateSchema(
        code="ZZ-PMT-CYL",
        label="Cylindre calibré",
        category="Labo",
        status="En service",
        labo_code="LC",
        equipment_type="Cylindre calibré",
        metrology_required=False,
    ))
    repository.create(EquipmentCreateSchema(
        code="ZZ-PMT-SEG",
        label="PMT autre site",
        category="Terrain",
        status="En service",
        labo_code="SEG",
        equipment_type="macrotexture",
        metrology_required=False,
    ))
    from app.core.database import connect_domain

    conn = connect_domain("core")
    rows = list_candidates(
        conn,
        "macrotexture",
        on_date=date(2026, 3, 4),
        labo_code="LC",
        evaluation_scope="reelle",
    )
    codes = {row["code"] for row in rows}
    assert codes == {"ZZ-PMT-KIT"}
    chosen = rows[0]
    assert chosen["verdict"] == "Utilisable"
    assert chosen["snapshot"]["assessed_on"] == "2026-03-04"
    assert chosen["snapshot"]["evaluation_scope"] == "reelle"
    assert chosen["snapshot"]["labo_code"] == "LC"
    assert chosen["snapshot"]["technical"]["volume_cm3"] == 25000
    planned = list_candidates(
        conn,
        "macrotexture",
        on_date=date(2026, 3, 1),
        labo_code="LC",
        evaluation_scope="previsionnelle",
    )
    assert planned[0]["snapshot"]["evaluation_scope"] == "previsionnelle"
    assert planned[0]["snapshot"]["assessed_on"] == "2026-03-01"


def test_competency_uses_the_assessment_in_force_and_refuses_an_ambiguous_code(db_path):
    CompetencyRepository().list_levels()
    from app.core.database import connect_domain

    with connect_domain("security") as conn:
        conn.execute("INSERT INTO roles (role_code, label) VALUES ('LAB', 'Laboratoire')")
        conn.execute(
            """INSERT INTO users (email, display_name, role_code, service_code, is_active)
               VALUES ('op@example.fr', 'Op', 'LAB', 'LC', 1)"""
        )
        conn.execute(
            """INSERT INTO users (email, display_name, role_code, service_code, is_active)
               VALUES ('novice@example.fr', 'Novice', 'LAB', 'LC', 1)"""
        )
        conn.execute(
            """INSERT INTO competency_catalog
               (source_key, domain, context_type, label, reference, rst_code, is_active)
               VALUES ('cmp_pmt_a', 'Chaussée', 'Chantier', 'Mesure PMT', 'NF EN 13036-1', 'PMT', 1)"""
        )
        conn.execute(
            """INSERT INTO competency_catalog
               (source_key, domain, context_type, label, reference, rst_code, is_active)
               VALUES ('cmp_pmt_b', 'Chaussée', 'Chantier', 'Détermination PMT', 'NF EN 13036-01', 'PMT', 1)"""
        )
        ambiguous = competency_situation(conn, "PMT", date(2026, 3, 4), ["op@example.fr"], "reelle")
        assert ambiguous["choice"] == "non_automatique"
        assert "Aucune n'est retenue automatiquement" in ambiguous["reason"]
        assert ambiguous["operators"][0]["level_code"] == ""
        assert "valid_until" not in ambiguous["operators"][0]
        conn.execute("UPDATE competency_catalog SET is_active = 0 WHERE source_key = 'cmp_pmt_b'")
        competency_id = int(conn.execute(
            "SELECT competency_id FROM competency_catalog WHERE source_key = 'cmp_pmt_a'"
        ).fetchone()["competency_id"])
        conn.execute(
            """INSERT INTO user_competency_assessments
               (user_email, competency_id, level_code, assessed_at, assessor_name)
               VALUES ('op@example.fr', ?, 'N2', '2026-03-01', 'Eva')""",
            [competency_id],
        )
        conn.execute(
            """INSERT INTO user_competency_assessments
               (user_email, competency_id, level_code, assessed_at, assessor_name)
               VALUES ('op@example.fr', ?, 'N4', '2026-04-01', 'Plus tard')""",
            [competency_id],
        )
        conn.execute(
            """INSERT INTO user_competency_assessments
               (user_email, competency_id, level_code, assessed_at, assessor_name)
               VALUES ('novice@example.fr', ?, 'N1', '2026-02-01', 'Eva')""",
            [competency_id],
        )
        conn.execute(
            """INSERT INTO users (email, display_name, role_code, service_code, is_active)
               VALUES ('silence@example.fr', 'Silence', 'LAB', 'LC', 1)"""
        )
        situation = competency_situation(
            conn,
            "PMT",
            date(2026, 3, 4),
            ["op@example.fr", "novice@example.fr", "silence@example.fr"],
            "reelle",
        )
        by_email = {item["email"]: item for item in situation["operators"]}
        assert situation["choice"] == "unique"
        assert by_email["op@example.fr"]["level_code"] == "N2"
        assert by_email["op@example.fr"]["posterior_assessment_on"] == "2026-04-01"
        assert "postérieure" in by_email["op@example.fr"]["texte"]
        assert by_email["novice@example.fr"]["level_code"] == "N1"
        assert by_email["novice@example.fr"]["level_description"] == "Debutant; realise l'essai avec une supervision."
        assert by_email["novice@example.fr"]["texte"].startswith("N1 — Debutant; realise l'essai avec une supervision.")
        assert "ne constate pas" not in by_email["novice@example.fr"]["texte"]
        conn.execute(
            """INSERT INTO users (email, display_name, role_code, service_code, is_active)
               VALUES ('debut@example.fr', 'Debut', 'LAB', 'LC', 1)"""
        )
        conn.execute(
            """INSERT INTO user_competency_assessments
               (user_email, competency_id, level_code, assessed_at, assessor_name)
               VALUES ('debut@example.fr', ?, 'N0', '2026-01-15', 'Eva')""",
            [competency_id],
        )
        novice = competency_situation(conn, "PMT", date(2026, 3, 4), ["debut@example.fr"], "reelle")
        assert novice["operators"][0]["level_description"] == "Ne connait pas l'essai."
        assert novice["operators"][0]["texte"].startswith("N0 — Ne connait pas l'essai.")
        assert by_email["silence@example.fr"]["texte"].startswith("Compétence non évaluée")
        undated = competency_situation(conn, "PMT", None, ["op@example.fr"], "non_datee")
        assert undated["operators"][0]["level_code"] == ""
        assert "date de réalisation est absente" in undated["operators"][0]["texte"]
