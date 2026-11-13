"""Familles, documents certains et suivi de conformité, sans changement de formule."""
from __future__ import annotations

from pathlib import Path

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.norme_referentiel import EssaiApplicationUpdateSchema, NormeCreateSchema
from app.repositories.norme_referentiel_repository import (
    NormeReferentielError,
    NormeReferentielRepository,
    _latest_edition,
)
from app.models.norme_referentiel import EditionWriteSchema
from app.services.norme_application_catalog import sync_norme_applications
from app.services.norme_conformite import (
    OFFICIAL_CONSULTATIONS,
    sync_essai_applications,
    sync_laboratory_references,
    sync_official_consultations,
)
from app.services.norme_document_inventory import preview_inventory
from app.services.norme_documentary_class import parse_documentary_class
from app.services.norme_normative_families import decide_family, reclassify_normative_families


def test_documentary_class_is_not_the_technical_category():
    bitume = parse_documentary_class("Bitume - Enrobés")
    assert bitume["codes"] == ["bitume-enrobes"]
    assert bitume["unmapped"] == []
    both = parse_documentary_class("Essais labo / Essais sur chantier")
    assert both["codes"] == []
    assert both["unmapped"] == ["Essais labo", "Essais sur chantier"]
    cancelled = parse_documentary_class("Normes annulées / Granulats - GNT")
    assert cancelled["codes"] == ["granulats-gnt"]
    assert cancelled["original"] == "Normes annulées / Granulats - GNT"
    assises = parse_documentary_class("Assises de chaussées")
    assert assises["codes"] == ["assises"]
    soils = parse_documentary_class("Sols et roches")
    assert soils["codes"] == []
    assert soils["unmapped"] == ["Sols et roches"]
    assert parse_documentary_class("Déchets")["codes"] == []


def test_soil_and_rock_are_read_from_the_subject_not_the_folder():
    rock = decide_family({
        "canonical_code": "NF EN ISO 14689",
        "title": "Dénomination, description et classification des roches",
        "technical_family": "Reconnaissance et essais géotechniques",
        "documentary_class": "Sols et roches",
        "designation": "Dénomination, description et classification des roches",
        "objet": "",
    })
    assert rock[0] == ("roches",)
    soil = decide_family({
        "canonical_code": "NF EN ISO 14688 - 1",
        "title": "Dénomination, description et classification des sols",
        "technical_family": "Reconnaissance et essais géotechniques",
        "documentary_class": "Sols et roches",
        "designation": "Dénomination, description et classification des sols",
        "objet": "Partie 1: Dénomination et description",
    })
    assert soil[0] == ("sols",)
    both = decide_family({
        "canonical_code": "XP P 94 - 202",
        "title": "Prélèvement des sols et des roches",
        "technical_family": "Sols: Reconnaissance et essais",
        "documentary_class": "Sols et roches",
        "designation": "Prélèvement des sols et des roches",
        "objet": "",
    })
    assert set(both[0]) == {"sols", "roches"}
    stone = decide_family({
        "canonical_code": "NF EN 14157",
        "title": "Méthodes d'essai pour pierres naturelles",
        "technical_family": "",
        "documentary_class": "Sols et roches",
        "designation": "Méthodes d'essai pour pierres naturelles",
        "objet": "Détermination de la résistance à l'usure",
    })
    assert stone[0] == ()
    sport = decide_family({
        "canonical_code": "XP P 90 - 112",
        "title": "Terrains de grands jeux en gazon synthétique",
        "technical_family": "Sols sportifs",
        "documentary_class": "Normes annulées / Sols sportifs",
        "designation": "Terrains de grands jeux en gazon synthétique",
        "objet": "Conditions de réalisation",
    })
    assert sport[0] == ()
    plate = decide_family({
        "canonical_code": "NF P 94 - 117 - 1",
        "title": "Portance des plates-formes",
        "technical_family": "Sols: Reconnaissance et essais",
        "documentary_class": "Essais labo / Essais sur chantier",
        "designation": "Portance des plates-formes",
        "objet": "Partie 1 : Module sous chargement statique à la plaque (EV2)",
    })
    assert plate[0] == ("sols",)
    aggregate = decide_family({
        "canonical_code": "NF EN 1936",
        "title": "Méthodes d'essais des pierres naturelles",
        "technical_family": "",
        "documentary_class": "Granulats - GNT",
        "designation": "Méthodes d'essais des pierres naturelles",
        "objet": "",
    })
    assert aggregate[0] == ("granulats-gnt",)


def test_reclassification_keeps_documents_and_manual_families(tmp_path, monkeypatch):
    db_path = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    rock = repository.create(NormeCreateSchema(canonical_code="NF EN ISO 14689", title="Roches"))
    repository.create_edition(rock["uid"], EditionWriteSchema(
        issue_date="2018-01-01",
        documentary_class="Sols et roches",
        designation="Dénomination, description et classification des roches",
    ))
    connection = connect_db(db_path)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_documents
                (norme_id, label, relative_path, file_name, verification_status, document_kind, origin)
            VALUES (?, 'roche.pdf', 'Essais labo\\Essais en labo\\roche.pdf', 'roche.pdf', 'reference_non_verifie', 'principale', 'inventaire')
            """,
            (rock["uid"],),
        )
        connection.commit()
        first = reclassify_normative_families(connection)
        connection.commit()
        second = reclassify_normative_families(connection)
        connection.commit()
        families = [row[0] for row in connection.execute(
            "SELECT famille_code FROM qualite_norme_famille_liens WHERE norme_id = ? ORDER BY famille_code",
            (rock["uid"],),
        )]
        documents = connection.execute("SELECT relative_path, edition_id FROM qualite_norme_documents").fetchone()
    finally:
        connection.close()
    assert families == ["roches"]
    assert documents["relative_path"] == "Essais labo\\Essais en labo\\roche.pdf"
    assert documents["edition_id"] is None
    assert second["inserted"] == 0
    assert first["inserted"] == 1
    detail = repository.get(rock["uid"])
    assert detail["family_labels"] == ["Roches"]
    assert detail["excel_class"] == "Sols et roches"


def test_latest_known_edition_keeps_the_older_one_in_history():
    latest = _latest_edition([
        {"uid": 1, "issue_date": "1992-09-01"},
        {"uid": 2, "issue_date": "2025-01-01"},
    ])
    assert latest["uid"] == 2


def _prepare(tmp_path, monkeypatch):
    db_path = tmp_path / "conformite.db"
    monkeypatch.setenv("RALAB5_DB_PATH", str(db_path))
    ensure_ralab5_schema(db_path)
    return db_path


def test_families_and_documents_stay_univocal_and_idempotent(tmp_path, monkeypatch):
    db_path = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(
        canonical_code="NF EN 13036-1",
        title="Macrotexture",
        technical_family="Chaussées Excel",
    ))
    other = repository.create(NormeCreateSchema(canonical_code="NF EN 13249", title="Géotextile"))
    inventory = "\n".join([
        r"C:\Labo\Normes\Bitume - Enrobés\NF EN 13036-1.pdf",
        r"C:\Labo\Normes\Chaussées\NF EN 13036-1.pdf",
        r"C:\Labo\Normes\Géotextiles\NF EN 13249 A1.pdf",
        r"C:\Labo\Normes\BITUME~1\NFEN13~1.PDF",
        r"C:\Labo\Normes\Bitume - Enrobés\Extrait NF EN 13036-1.pdf",
    ])
    connection = connect_db(db_path)
    try:
        before_norms = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
        before_editions = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
        before_essais = connection.execute("SELECT COUNT(*), COALESCE(SUM(id), 0) FROM essais").fetchone()
    finally:
        connection.close()

    preview = preview_inventory(inventory, repository.inventory_norms())
    proposals = {item["norme_id"]: item["codes"] for item in preview["familles_proposees"]}
    assert proposals[norme["uid"]] == ["bitume-enrobes", "chaussees"]
    assert other["uid"] not in proposals
    assert preview["counts"]["certaine"] == 2
    assert preview["counts"]["a_confirmer"] == 2

    first = repository.apply_inventory_families(preview["familles_proposees"])
    second = repository.apply_inventory_families(preview["familles_proposees"])
    certain = [item for item in preview["groups"]["certaine"] if item["reason"] == "code_univoque"]
    refused = preview["groups"]["a_confirmer"] + preview["groups"]["non_identifie"]
    documents_first = repository.apply_inventory_documents(certain + refused)
    documents_second = repository.apply_inventory_documents(certain)

    connection = connect_db(db_path)
    try:
        links = connection.execute(
            "SELECT famille_code FROM qualite_norme_famille_liens WHERE norme_id = ? ORDER BY famille_code",
            (norme["uid"],),
        ).fetchall()
        category = connection.execute(
            "SELECT technical_family FROM qualite_normes WHERE id = ?",
            (norme["uid"],),
        ).fetchone()[0]
        documents = connection.execute(
            "SELECT edition_id, verification_status, relative_path, reference_texte FROM qualite_norme_documents ORDER BY relative_path"
        ).fetchall()
        document_families = connection.execute("SELECT COUNT(*) FROM qualite_norme_document_familles").fetchone()[0]
        after_essais = connection.execute("SELECT COUNT(*), COALESCE(SUM(id), 0) FROM essais").fetchone()
        after_norms = connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0]
        after_editions = connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0]
        verified = connection.execute(
            "SELECT lifecycle, lifecycle_verified FROM qualite_norme_editions"
        ).fetchall()
    finally:
        connection.close()

    assert [row["famille_code"] for row in links] == ["bitume-enrobes", "chaussees"]
    assert first["inserted"] == 2
    assert second["inserted"] == 0
    assert category == "Chaussées Excel"
    assert documents_first["inserted"] == 2
    assert documents_first["refused"] == 3
    assert documents_second["inserted"] == 0
    assert documents_second["skipped"] == 2
    assert all(row["edition_id"] is None for row in documents)
    assert {row["verification_status"] for row in documents} == {"reference_non_verifie"}
    assert all(row["reference_texte"] for row in documents)
    detail = repository.get(norme["uid"])
    assert detail["technical_family"] == "Chaussées Excel"
    assert "Chaussées Excel" not in detail["family_labels"]
    assert "Bitume - Enrobés" in detail["family_labels"]
    assert "Chaussées" in detail["family_labels"]
    assert document_families == 2
    assert after_norms == before_norms
    assert after_editions == before_editions
    assert tuple(after_essais) == tuple(before_essais)
    assert all(row["lifecycle_verified"] in (0, None) for row in verified)


def test_official_notice_does_not_validate_method_or_change_formula(tmp_path, monkeypatch):
    db_path = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF P 11-300", title="Classification"))
    connection = connect_db(db_path)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_editions
                (norme_id, version_label, issue_date, lifecycle, declared_lifecycle, lifecycle_verified)
            VALUES (?, '1992', '1992-09-01', 'a_confirmer', 'annulee', 0)
            """,
            (norme["uid"],),
        )
        connection.execute(
            """
            INSERT INTO qualite_norme_editions
                (norme_id, version_label, issue_date, lifecycle, declared_lifecycle, lifecycle_verified)
            VALUES (?, '2025', '2025-01-24', 'a_confirmer', 'publiee', 0)
            """,
            (norme["uid"],),
        )
        connection.commit()
    finally:
        connection.close()

    untouched = repository.get(norme["uid"])
    assert untouched["verifications"] == []
    assert untouched["reference_edition_id"] is None
    assert untouched["official_status_source"] == "absent"
    assert untouched["essai_applications"] == []
    connection = connect_db(db_path)
    try:
        stored = sync_official_consultations(connection)
        ignored = sync_laboratory_references(connection)
        connection.commit()
    finally:
        connection.close()
    assert stored["stored"] == len(OFFICIAL_CONSULTATIONS)
    assert ignored == {"norms": 0, "updated": 0}
    detail = repository.get(norme["uid"])
    states = {item["official_status"] for item in detail["verifications"]}
    assert "annulee" in states
    assert "en_vigueur" in states
    assert detail["latest_edition"]["issue_date"] == "2025-01-24"
    assert detail["official_status"] == "en_vigueur"
    assert detail["official_status_source"] == "verification"
    assert all(edition["lifecycle"] == "a_confirmer" for edition in detail["editions"])
    assert all(not edition["lifecycle_verified"] for edition in detail["editions"])
    current = next(edition for edition in detail["editions"] if edition["issue_date"] == "2025-01-24")
    historical = next(edition for edition in detail["editions"] if edition["issue_date"] == "1992-09-01")
    assert detail["reference_edition_id"] is None
    assert detail["edition_alignment"] == "reference_absente"
    chosen = repository.set_reference_edition(norme["uid"], historical["uid"])
    assert chosen["reference_edition_id"] == historical["uid"]
    assert chosen["reference_basis"] == "manuel"
    assert chosen["latest_edition"]["uid"] == current["uid"]
    assert chosen["edition_alignment"] == "differente"
    assert len(chosen["editions"]) == 2
    connection = connect_db(db_path)
    try:
        sync_norme_applications(connection)
        sync_essai_applications(connection)
        connection.commit()
    finally:
        connection.close()
    detail = repository.get(norme["uid"])
    assert detail["reference_edition_id"] == historical["uid"]
    gtr = next(item for item in detail["essai_applications"] if item["reference_texte"] == "NF P 11-300")
    assert gtr["technical_state"] == "methode_a_mettre_a_jour"
    assert gtr["edition_id"] is None
    assert gtr["reference_gap"] is True
    assert gtr["validated_by"] is None

    try:
        repository.update_essai_application(gtr["uid"], EssaiApplicationUpdateSchema(technical_state="methode_validee"))
        raised = False
    except NormeReferentielError:
        raised = True
    assert raised

    board = repository.conformity()
    absent = next(item for item in board["rows"] if item["reference_texte"] == "NF P 94-090-1")
    assert absent["norme_id"] is None
    assert "ne prouve pas" in absent["action"]
    assert absent["remplacement_applique"] is False
    water = next(item for item in board["rows"] if item["reference_texte"] == "NF P 94-049")
    assert "ne prouve pas" in water["action"]
    assert all(item["procedure"] == "Procédure non identifiée" or item["procedure"].startswith("Identifiée") for item in board["rows"])
    assert board["formulas_changed"] is False
    assert "0,063 mm" in " ".join(board["gtr"]["missing"])

    source = (Path(__file__).resolve().parents[3] / "frontend" / "react" / "src" / "lib" / "gtrEssai.js").read_text(encoding="utf-8")
    assert "if (vbs <= 2.5)" in source
    assert "A1: { nature: 'F', sensibilite: '1', code: 'F1' }" in source
    assert "NF P 11-300:2022 / EN 16907-2" in source
