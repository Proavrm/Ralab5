"""Phase 1 — les consultations Normes ne réécrivent pas le référentiel."""
from __future__ import annotations

from pathlib import Path

from app.core.database import connect_db, ensure_ralab5_schema
from app.models.norme_referentiel import EditionWriteSchema, NormeCreateSchema
from app.repositories.norme_referentiel_repository import (
    NormeReferentielError,
    NormeReferentielRepository,
)
from app.repositories.qualite_repository import get_stats


def _prepare(tmp_path, monkeypatch) -> Path:
    database = tmp_path / "phase1.db"
    monkeypatch.setenv("RALAB_DB_ENGINE", "sqlite")
    monkeypatch.setenv("RALAB5_DB_PATH", str(database))
    monkeypatch.delenv("RALAB_TEST_DATABASE_URL", raising=False)
    ensure_ralab5_schema(database)
    return database


def _fingerprint(database: Path) -> list:
    connection = connect_db(database)
    try:
        payload = []
        for name in (
            "qualite_normes",
            "qualite_norme_editions",
            "qualite_norme_aliases",
            "qualite_norme_verifications",
            "qualite_norme_documents",
            "qualite_norme_applications",
            "qualite_essai_applications",
            "essais",
        ):
            rows = connection.execute(f"SELECT * FROM {name} ORDER BY id").fetchall()
            payload.append((name, [tuple(row) for row in rows]))
        return payload
    finally:
        connection.close()


def test_reads_leave_the_company_reference_and_the_history(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 933-1", title="Granularité"))
    older = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2012-01-15", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    newer = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2021-05-01", lifecycle="a_confirmer", declared_lifecycle="publiee"),
    )
    chosen = repository.set_reference_edition(norme["uid"], older["uid"])
    assert chosen["reference_edition_id"] == older["uid"]
    assert chosen["reference_basis"] == "manuel"
    assert chosen["latest_edition"]["uid"] == newer["uid"]
    assert chosen["edition_alignment"] == "differente"
    assert chosen["official_status"] == "non_verifiee"
    assert chosen["official_status_source"] == "absent"

    connection = connect_db(database)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_verifications (
                norme_id, edition_id, reference_texte, edition_label,
                official_status, source_name, source_url, verified_at, result
            ) VALUES (?, ?, 'NF EN 933-1', 'mai 2021', 'en_vigueur', 'AFNOR', 'https://exemple.afnor.test/933-1', '2026-10-20', 'Notice conservée')
            """,
            (norme["uid"], newer["uid"]),
        )
        connection.commit()
    finally:
        connection.close()
    link = connect_db(database)
    try:
        link.execute("PRAGMA foreign_keys = OFF")
        link.execute(
            "INSERT INTO essais (intervention_id, essai_code, type_essai, norme) VALUES (1, 'GR', 'Granulométrie', 'NF EN 933-1')"
        )
        link.commit()
    finally:
        link.close()

    before = _fingerprint(database)
    assert repository.list()
    assert repository.list()
    first = repository.get(norme["uid"])
    second = repository.get(norme["uid"])
    repository.conformity()
    repository.list_familles()
    repository.duplicates()
    repository.inventory_norms()
    assert _fingerprint(database) == before
    assert first["reference_edition_id"] == second["reference_edition_id"] == older["uid"]
    assert first["reference_basis"] == "manuel"
    assert first["latest_edition"]["uid"] == newer["uid"]
    assert first["official_status"] == "en_vigueur"
    assert first["official_status_source"] == "verification"
    assert first["edition_alignment"] == "differente"
    connection = connect_db(database)
    try:
        assert connection.execute("SELECT norme FROM essais").fetchone()["norme"] == "NF EN 933-1"
        assert connection.execute("SELECT COUNT(*) FROM qualite_normes").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM qualite_norme_editions").fetchone()[0] == 2
    finally:
        connection.close()

    switched = repository.set_reference_edition(norme["uid"], newer["uid"])
    assert switched["reference_edition_id"] == newer["uid"]
    assert switched["reference_basis"] == "manuel"
    assert switched["reference_source"] == "Décision de l'entreprise enregistrée sur la fiche"
    assert switched["latest_edition"]["uid"] == newer["uid"]
    assert switched["edition_alignment"] == "identique"
    assert repository.get(norme["uid"])["reference_edition_id"] == newer["uid"]


def test_a_declared_published_status_is_not_an_official_confirmation(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    pending = repository.create(NormeCreateSchema(canonical_code="NF P 94-056", title="Granulométrie"))
    repository.create_edition(
        pending["uid"],
        EditionWriteSchema(issue_date="2012-03-01", lifecycle="a_confirmer", declared_lifecycle="publiee"),
    )
    settled = repository.create(NormeCreateSchema(canonical_code="NF P 94-050", title="Teneur en eau"))
    repository.create_edition(
        settled["uid"],
        EditionWriteSchema(issue_date="2010-01-01", lifecycle="publiee", declared_lifecycle="a_confirmer"),
    )
    bare = repository.create(NormeCreateSchema(canonical_code="NF EN 1097-6", title="Masse volumique"))

    pending_row = repository.get(pending["uid"])
    settled_row = repository.get(settled["uid"])
    bare_row = repository.get(bare["uid"])
    assert pending_row["official_status"] == "non_verifiee"
    assert pending_row["official_status_source"] == "absent"
    assert pending_row["editions"][0]["declared_lifecycle"] == "publiee"
    assert pending_row["editions"][0]["lifecycle"] == "a_confirmer"
    assert settled_row["official_status_source"] == "absent"
    assert bare_row["edition_alignment"] == "absente"
    assert repository._edition_alignment(None, {"uid": 4}) == "derniere_absente"

    stats = get_stats()
    assert stats["normes_a_suivre"] == 2
    assert stats["editions_a_confirmer"] == 1
    connection = connect_db(database)
    try:
        counted = connection.execute(
            """
            SELECT canonical_code FROM qualite_normes n
            WHERE EXISTS (
                SELECT 1 FROM qualite_norme_editions e
                WHERE e.norme_id = n.id AND e.lifecycle = 'a_confirmer'
            )
            OR NOT EXISTS (
                SELECT 1 FROM qualite_norme_editions e WHERE e.norme_id = n.id
            )
            ORDER BY canonical_code
            """
        ).fetchall()
    finally:
        connection.close()
    assert [row["canonical_code"] for row in counted] == ["NF EN 1097-6", "NF P 94-056"]


def test_a_deposited_pdf_stays_visible_beside_a_bad_historical_path(tmp_path, monkeypatch):
    database = _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 12697-1", title="Liant"))
    edition = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2020-02-02", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    connection = connect_db(database)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_documents (
                norme_id, edition_id, label, location, relative_path, file_name,
                verification_status, origin
            ) VALUES (?, ?, 'Ancien', ?, ?, 'ancienne.pdf', 'adresse_incorrecte', 'import')
            """,
            (norme["uid"], edition["uid"], r"Granulats\ancienne.pdf", r"Granulats\ancienne.pdf"),
        )
        connection.execute(
            """
            INSERT INTO qualite_norme_documents (
                norme_id, edition_id, label, location, relative_path, file_name,
                verification_status, origin
            ) VALUES (?, ?, 'PDF', '1/depose.pdf', '1/depose.pdf', 'NF-EN-12697-1.pdf', 'verifie', 'depot')
            """,
            (norme["uid"], edition["uid"]),
        )
        connection.commit()
    finally:
        connection.close()

    detail = repository.get(norme["uid"])
    assert detail["document_depot_available"] is True
    assert detail["document_depot_names"] == ["NF-EN-12697-1.pdf"]
    assert detail["document_state"] == "adresse_incorrecte"
    assert r"Granulats\ancienne.pdf" in detail["document_paths"]
    assert "NF-EN-12697-1.pdf" in detail["document_paths"]
    assert detail["reference_edition_id"] is None
    assert detail["edition_alignment"] == "reference_absente"

    only = repository.create(NormeCreateSchema(canonical_code="NF EN 12697-2", title="Granularité bitume"))
    connection = connect_db(database)
    try:
        connection.execute(
            """
            INSERT INTO qualite_norme_documents (
                norme_id, label, relative_path, file_name, verification_status, origin
            ) VALUES (?, 'PDF', '2/seul.pdf', 'seul.pdf', 'verifie', 'depot')
            """,
            (only["uid"],),
        )
        connection.commit()
    finally:
        connection.close()
    stored = repository.get(only["uid"])
    assert stored["document_state"] == "depot_disponible"
    assert stored["document_depot_available"] is True
    assert stored["document_state"] != "verifie"


def test_manual_status_is_not_presented_as_an_official_verification(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    norme = repository.create(NormeCreateSchema(canonical_code="NF EN 13286-2", title="Proctor"))
    edition = repository.create_edition(
        norme["uid"],
        EditionWriteSchema(issue_date="2010-09-01", lifecycle="publiee", declared_lifecycle="publiee"),
    )
    saved = repository.set_reference_edition(norme["uid"], edition["uid"])
    manual = repository.set_manual_status(norme["uid"], "en_vigueur")
    assert manual["official_status"] == "en_vigueur"
    assert manual["official_status_source"] == "manuel"
    assert manual["reference_edition_id"] == saved["reference_edition_id"] == edition["uid"]
    assert manual["reference_basis"] == "manuel"
    assert all(item["source_url"] != "manuel" or item["source_name"] == "Vérification manuelle" for item in manual["verifications"])


def test_reference_must_still_belong_to_the_norm(tmp_path, monkeypatch):
    _prepare(tmp_path, monkeypatch)
    repository = NormeReferentielRepository()
    first = repository.create(NormeCreateSchema(canonical_code="NF EN 933-8", title="Sable"))
    second = repository.create(NormeCreateSchema(canonical_code="NF EN 933-9", title="Bleu"))
    foreign = repository.create_edition(
        second["uid"],
        EditionWriteSchema(issue_date="2013-04-01", lifecycle="publiee"),
    )
    try:
        repository.set_reference_edition(first["uid"], foreign["uid"])
        refused = False
    except NormeReferentielError:
        refused = True
    assert refused
    assert repository.get(first["uid"])["reference_edition_id"] is None


def test_labels_keep_the_three_statuses_distinct():
    root = Path(__file__).resolve().parents[3] / "frontend" / "react" / "src"
    normes = (root / "components" / "qualite" / "NormesReferentiel.jsx").read_text(encoding="utf-8")
    quality = (root / "pages" / "QualitePage.jsx").read_text(encoding="utf-8")
    dashboard = (root / "pages" / "DashboardPage.jsx").read_text(encoding="utf-8")
    assert "édition de référence du laboratoire" not in normes.lower()
    assert "Édition de référence entreprise" in normes
    assert "Déclarée publiée" in normes
    assert "publiee: 'À jour'" not in normes
    assert "Saisie · " in normes
    assert "Édition de référence différente de la dernière édition connue" in normes
    assert "PDF déposé :" in normes
    assert "Cycle de vie à confirmer" in quality
    assert "Cycle de vie à confirmer" in dashboard
    assert "Cycle à confirmer" in dashboard
