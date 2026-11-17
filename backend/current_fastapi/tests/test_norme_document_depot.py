"""Dépôt PDF des normes, sur une base jetable et des fichiers temporaires."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
HISTORICAL = r"C:\Users\labo\NGE\Labo ARS - Documents\20 - Rhone-Saone\Technique\Normes\Granulats\ancienne.pdf"


@pytest.fixture()
def client(db_path, tmp_path):
    from api import qualite as qualite_api

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    return TestClient(app), tmp_path / "depot"


def _create_norm(client: TestClient, code: str) -> dict:
    response = client.post("/api/qualite/normes", json={"canonical_code": code, "title": f"Titre {code}"})
    assert response.status_code == 201, response.text
    return response.json()


def _create_edition(client: TestClient, norme_id: int, issue_date: str) -> dict:
    response = client.post(
        f"/api/qualite/normes/{norme_id}/editions",
        json={"issue_date": issue_date, "lifecycle": "publiee", "version_label": issue_date},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _deposit(client: TestClient, norme_id: int, edition_id: int, name: str = "norme.pdf", content: bytes = PDF):
    return client.post(
        f"/api/qualite/normes/{norme_id}/documents/depot",
        data={"edition_id": str(edition_id)},
        files={"file": (name, content, "application/pdf")},
    )


def test_deposit_links_the_chosen_edition_and_keeps_the_old_address(client):
    api, depot = client
    current = _create_norm(api, "NF EN 933-1")
    previous = _create_edition(api, current["uid"], "2012-01-01")
    latest = _create_edition(api, current["uid"], "2021-05-01")
    other = _create_norm(api, "NF P 94-056")
    other_edition = _create_edition(api, other["uid"], "2018-03-01")
    other_before = api.get(f"/api/qualite/normes/{other['uid']}").json()

    historical = api.post(
        f"/api/qualite/normes/{current['uid']}/documents/chemin",
        json={"raw_path": HISTORICAL, "edition_id": previous["uid"]},
    )
    assert historical.status_code == 201, historical.text
    historical_path = historical.json()["relative_path"]

    deposited = _deposit(api, current["uid"], latest["uid"], "NF-EN-933-1.pdf")
    assert deposited.status_code == 201, deposited.text
    body = deposited.json()
    assert body["edition_id"] == latest["uid"]
    assert body["origin"] == "depot"
    assert body["file_name"] == "NF-EN-933-1.pdf"
    assert ":" not in (body["relative_path"] or "")
    assert "\\" not in (body["relative_path"] or "")
    stored = list(depot.rglob("*.pdf"))
    assert len(stored) == 1
    assert stored[0].read_bytes() == PDF

    detail = api.get(f"/api/qualite/normes/{current['uid']}")
    assert detail.status_code == 200
    documents = detail.json()["documents"]
    assert {item["relative_path"] for item in documents} >= {historical_path, body["relative_path"]}
    old = next(item for item in documents if item["relative_path"] == historical_path)
    assert old["origin"] == "saisie"
    assert old["edition_id"] == previous["uid"]
    assert len(detail.json()["editions"]) == 2

    opened = api.get(f"/api/qualite/normes/{current['uid']}/documents/{body['uid']}/fichier")
    assert opened.status_code == 200
    assert opened.content == PDF
    assert opened.headers["content-type"].startswith("application/pdf")
    assert "inline" in opened.headers["content-disposition"]

    downloaded = api.get(
        f"/api/qualite/normes/{current['uid']}/documents/{body['uid']}/fichier",
        params={"telechargement": "true"},
    )
    assert downloaded.status_code == 200
    assert downloaded.content == PDF
    assert "attachment" in downloaded.headers["content-disposition"]
    assert "NF-EN-933-1.pdf" in downloaded.headers["content-disposition"]

    refused = api.get(f"/api/qualite/normes/{current['uid']}/documents/{old['uid']}/fichier")
    assert refused.status_code == 400

    other_after = api.get(f"/api/qualite/normes/{other['uid']}").json()
    assert other_after["canonical_code"] == other_before["canonical_code"]
    assert [item["uid"] for item in other_after["editions"]] == [other_edition["uid"]]
    assert other_after["documents"] == other_before["documents"]


def test_delete_removes_only_that_norm_and_its_deposited_pdf(client):
    from app.core.database import connect_domain

    api, depot = client
    current = _create_norm(api, "FD P 18-542")
    edition = _create_edition(api, current["uid"], "2020-01-01")
    alias = api.post(
        f"/api/qualite/normes/{current['uid']}/aliases",
        json={"reference": "FD P18-542"},
    )
    assert alias.status_code == 201, alias.text
    deposited = _deposit(api, current["uid"], edition["uid"], "fd-p-18-542.pdf")
    assert deposited.status_code == 201, deposited.text
    other = _create_norm(api, "NF EN 932-1")
    other_edition = _create_edition(api, other["uid"], "2019-01-01")
    other_pdf = _deposit(api, other["uid"], other_edition["uid"], "nf-en-932-1.pdf")
    assert other_pdf.status_code == 201, other_pdf.text

    connection = connect_domain("core")
    essais_before = None
    if connection.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'essais'"
    ).fetchone():
        essais_before = connection.execute("SELECT COUNT(*) FROM essais").fetchone()[0]
    connection.execute(
        "INSERT INTO qualite_essai_applications (essai_code, norme_id, reference_texte) VALUES (?, ?, ?)",
        ("ESSAI-CONSERVE", current["uid"], "FD P 18-542"),
    )
    connection.execute(
        "INSERT INTO qualite_essai_applications (essai_code, norme_id, reference_texte) VALUES (?, ?, ?)",
        ("ESSAI-AUTRE", other["uid"], "NF EN 932-1"),
    )

    missing = api.delete("/api/qualite/normes/999999")
    assert missing.status_code == 404

    removed = api.delete(f"/api/qualite/normes/{current['uid']}")
    assert removed.status_code == 204, removed.text
    assert api.get(f"/api/qualite/normes/{current['uid']}").status_code == 404

    kept = api.get(f"/api/qualite/normes/{other['uid']}")
    assert kept.status_code == 200
    assert kept.json()["canonical_code"] == "NF EN 932-1"
    assert [item["uid"] for item in kept.json()["documents"]] == [other_pdf.json()["uid"]]
    assert not (depot / deposited.json()["relative_path"]).exists()
    assert (depot / other_pdf.json()["relative_path"]).is_file()

    kept_link = connection.execute(
        "SELECT norme_id FROM qualite_essai_applications WHERE essai_code = ?",
        ("ESSAI-AUTRE",),
    ).fetchone()
    released = connection.execute(
        "SELECT norme_id, essai_code FROM qualite_essai_applications WHERE essai_code = ?",
        ("ESSAI-CONSERVE",),
    ).fetchone()
    assert int(kept_link["norme_id"]) == other["uid"]
    assert released["essai_code"] == "ESSAI-CONSERVE"
    assert released["norme_id"] is None
    if essais_before is not None:
        assert connection.execute("SELECT COUNT(*) FROM essais").fetchone()[0] == essais_before


def test_delete_document_removes_one_pdf_and_keeps_the_norm(client):
    api, depot = client
    current = _create_norm(api, "FD P 18-542")
    edition = _create_edition(api, current["uid"], "2020-01-01")
    first = _deposit(api, current["uid"], edition["uid"], "repetee-1.pdf")
    second = _deposit(api, current["uid"], edition["uid"], "repetee-2.pdf")
    assert first.status_code == 201
    assert second.status_code == 400
    kept = api.get(f"/api/qualite/normes/{current['uid']}")
    assert [item["uid"] for item in kept.json()["documents"] if item["origin"] == "depot"] == [first.json()["uid"]]

    missing = api.delete(f"/api/qualite/normes/{current['uid']}/documents/999999")
    assert missing.status_code == 404

    removed = api.delete(f"/api/qualite/normes/{current['uid']}/documents/{first.json()['uid']}")
    assert removed.status_code == 204, removed.text
    detail = api.get(f"/api/qualite/normes/{current['uid']}")
    assert detail.status_code == 200
    assert detail.json()["canonical_code"] == "FD P 18-542"
    left = [item["uid"] for item in detail.json()["documents"] if item["origin"] == "depot"]
    assert first.json()["uid"] not in left
    assert not (depot / first.json()["relative_path"]).exists()


def test_invalid_file_is_rejected_without_leaving_a_document(client):
    api, depot = client
    current = _create_norm(api, "NF EN 1097-6")
    edition = _create_edition(api, current["uid"], "2020-02-02")
    before = api.get(f"/api/qualite/normes/{current['uid']}").json()

    cases = [
        ("note.pdf", b"ceci n'est pas un pdf"),
        ("vide.pdf", b""),
        ("note.txt", PDF),
    ]
    for name, content in cases:
        refused = _deposit(api, current["uid"], edition["uid"], name, content)
        assert refused.status_code == 400, refused.text

    foreign = _create_norm(api, "NF EN 933-8")
    foreign_edition = _create_edition(api, foreign["uid"], "2015-06-01")
    mismatched = _deposit(api, current["uid"], foreign_edition["uid"])
    assert mismatched.status_code == 400, mismatched.text

    after = api.get(f"/api/qualite/normes/{current['uid']}").json()
    assert after["documents"] == before["documents"]
    assert [item["uid"] for item in after["editions"]] == [edition["uid"]]
    assert list(depot.rglob("*")) == []


def test_postgres_deposit_uses_a_disposable_database(tmp_path, monkeypatch):
    backend = Path(__file__).resolve().parents[1]
    if not (backend / ".env.postgres").exists():
        pytest.skip("PostgreSQL local indisponível")
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch, database="ralab5_beta_tmp_normes_depot")
    monkeypatch.setenv("RALAB_NORMES_DEPOT", str(tmp_path / "depot"))
    from api import qualite as qualite_api

    app = FastAPI()
    app.include_router(qualite_api.router, prefix="/api/qualite")
    api = TestClient(app)
    code = "NF DEPOT TMP"
    created = api.post("/api/qualite/normes", json={"canonical_code": code, "title": "Dépôt temporaire"})
    assert created.status_code == 201, created.text
    norme_id = created.json()["uid"]
    edition = _create_edition(api, norme_id, "2024-01-15")
    deposited = _deposit(api, norme_id, edition["uid"], "depot-temporaire.pdf")
    assert deposited.status_code == 201, deposited.text
    assert deposited.json()["edition_id"] == edition["uid"]
    assert deposited.json()["origin"] == "depot"
    opened = api.get(f"/api/qualite/normes/{norme_id}/documents/{deposited.json()['uid']}/fichier")
    assert opened.status_code == 200
    assert opened.content == PDF
    stored = list((tmp_path / "depot").rglob("*.pdf"))
    assert stored and stored[0].read_bytes() == PDF
    assert ":" not in deposited.json()["relative_path"]
