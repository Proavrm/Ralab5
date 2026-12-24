"""Cobertura dos códigos de ensaio e de folha já existentes."""
from __future__ import annotations

import json
import sqlite3
import threading

import psycopg

from app.core.domain_connection import DatabaseIntegrityError, open_domain, use_bound_connection
from tests.test_postgres_operational import (
    MARKER,
    SQLITE,
    _cleanup_markers,
    _http,
    _pg,
    _postgres,
    _restore_sequences,
    _sequences,
    _signature,
    _url,
)

ESSAI_CASES = [
    ("WE", "Teneur en eau", {"w_moyen": 12.34}, 12.34, "%", "w = 12.34 %"),
    ("GR", "Granulométrie", {"passant_80": 35.126}, 35.13, "%", "P80µm = 35.13 %"),
    ("MB", "Valeur au bleu", {"mb": 1.234}, 1.234, "g/kg", "MB = 1.23 g/kg"),
    ("MBF", "Valeur au bleu", {"mbf": 0.456}, 0.456, "g/kg", "MBF = 0.46 g/kg"),
    ("VBS", "Valeur de bleu", {"determinations": [{"v_bleu": 5, "m_seche": 50, "actif": True}]}, 0.1, "g/100g", "VBS = 0.10 g/100g"),
    ("BM", "Bleu de méthylène", {"determinations": [{"v_bleu": 2, "c_bleu": 5, "m_echantillon": 10, "actif": True}]}, 1.0, "g/kg", "VBS = 1.00 g/kg"),
    ("VB", "Valeur de bleu", {"vbs_moyen": 1.25}, 1.25, "g/100g", "VBS = 1.25 g/100g"),
    ("LCP", "Limites d'Atterberg", {"wl": 35.5, "wp": 18.25}, 17.25, "%", "Ip = 17.25 %"),
    ("EL", "Extraction de liant", {"teneur_liant_ext_percent": 4.25}, 4.25, "%", "Liant ext = 4.25 %"),
    ("IPI", "IPI", {"ipi": 12.5}, 12.5, "%", "IPI = 12.50 %"),
    ("IM", "CBRi", {"cbr": 7.5}, 7.5, "%", "CBRi = 7.50 %"),
    ("CBR", "CBR", {"cbr": 90}, 90.0, "%", "CBR = 90.00 %"),
    ("ID", "Identification GTR", {"gtr_class": "B4", "gtr_state": "h"}, None, "", "GTR = B4 (h)"),
    ("MVA", "Masse volumique des enrobés", {"masse_volumique_eprouvette_kg_m3": 2450.44}, 2450.4, "kg/m3", "rho = 2450.4 kg/m3"),
    ("CFE", "Contrôle de fabrication enrobés", {"teneur_liant_percent": 5.55}, 4.25, "%", "Liant ext = 4.25 %"),
    ("PLD", "Portances des plates-formes Dynaplaque", {}, None, "", ""),
]

FEUILLES = {
    "SC": "Sondage carotté",
    "SO": "Sondage à la pelle",
    "VC": "Feuille de visite chantier",
    "PLD": "Portances dynaplaque",
    "PL": "Portances à la plaque",
    "DF": "Déflexions",
    "FWD": "FWD / déflexions lourdes",
    "DE": "DE",
    "PMT": "PMT",
}


def _login_headers():
    email = _pg(
        """
        SELECT u.email FROM security.users u
        JOIN core.laboratoires l ON upper(u.service_code) = upper(l.code)
        WHERE u.is_active = 1
          AND u.employment_level_code IN ('chef_section_laboratoire', 'chef_section_laboratoire_principal')
        ORDER BY CASE WHEN upper(u.service_code) = 'SP' THEN 0 ELSE 1 END, u.email
        LIMIT 1
        """
    )[0]
    status, login, raw = _http(
        "POST", "/api/auth/login",
        body=json.dumps({"identifier": email}).encode(),
        content_type="application/json",
    )
    assert status == 200, raw
    return {"authorization": f"Bearer {login['token']}"}


def _post(path: str, headers: dict, payload: dict):
    return _http(
        "POST", path, headers=headers,
        body=json.dumps(payload).encode(),
        content_type="application/json",
    )


def _same(left, right) -> bool:
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, (int, float)) or isinstance(right, (int, float)):
        return round(float(left), 6) == round(float(right), 6)
    return str(left) == str(right)


def _stored_results(connection, sql: str):
    return [
        (int(row[0]), row[1], row[2] or "", row[3] or "")
        for row in connection.execute(sql).fetchall()
    ]


def _cleanup_phase7c() -> None:
    with psycopg.connect(_url()) as connection:
        connection.execute("DELETE FROM core.sondage_couche_custom_values WHERE champ = 'zz_beta_texture'")
        demande_ids = [
            row[0]
            for row in connection.execute("SELECT id FROM core.demandes WHERE demandeur = 'ZZ-BETA'")
        ]
        if demande_ids:
            connection.execute(
                """
                DELETE FROM core.sondage_couches
                WHERE point_terrain_id IN (SELECT id FROM core.points_terrain WHERE demande_id = ANY(%s))
                """,
                (demande_ids,),
            )
            connection.execute("DELETE FROM core.points_terrain WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute(
                "DELETE FROM core.essais WHERE echantillon_id IN (SELECT id FROM core.echantillons WHERE demande_id = ANY(%s))",
                (demande_ids,),
            )
            connection.execute("DELETE FROM core.echantillons WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.prelevements WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.feuilles_terrain WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.series_essais_terrain WHERE demande_id = ANY(%s)", (demande_ids,))
            connection.execute("DELETE FROM core.task_assignments WHERE demande_id = ANY(%s)", (demande_ids,))
        connection.execute("DELETE FROM core.interventions WHERE sujet = 'ZZ-BETA'")
        connection.commit()
    _cleanup_markers()


def test_stored_results_and_search_match_sqlite(monkeypatch):
    _postgres(monkeypatch)
    sql = """
        SELECT id, resultat_principal, resultat_unite, resultat_label
        FROM essais
        ORDER BY id
    """
    pg_sql = """
        SELECT id, resultat_principal, resultat_unite, resultat_label
        FROM core.essais
        ORDER BY id
    """
    sqlite_connection = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    try:
        expected = _stored_results(sqlite_connection, sql)
        sample_code = sqlite_connection.execute(
            "SELECT essai_code FROM essais WHERE COALESCE(essai_code, '') != '' ORDER BY id LIMIT 1"
        ).fetchone()[0]
        feuille_counts = sqlite_connection.execute(
            "SELECT code_feuille, COUNT(*) FROM feuilles_terrain GROUP BY code_feuille ORDER BY code_feuille"
        ).fetchall()
    finally:
        sqlite_connection.close()

    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        actual = _stored_results(connection, pg_sql)
        pg_counts = connection.execute(
            "SELECT code_feuille, COUNT(*) FROM core.feuilles_terrain GROUP BY code_feuille ORDER BY code_feuille"
        ).fetchall()
    assert len(actual) == len(expected) == 60
    for left, right in zip(expected, actual):
        assert left[0] == right[0]
        assert _same(left[1], right[1]) and left[2] == right[2] and left[3] == right[3], (left, right)
    assert [(code, int(count)) for code, count in pg_counts] == [(code, int(count)) for code, count in feuille_counts]

    headers = _login_headers()
    before = _signature("essais")
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            lowered, raised = sample_code.lower(), sample_code.upper()
            status, lower_rows, raw = _http("GET", "/api/essais", headers=headers, query={"q": lowered, "limit": 300})
            assert status == 200, raw[:300]
            status, upper_rows, raw = _http("GET", "/api/essais", headers=headers, query={"q": raised, "limit": 300})
            assert status == 200, raw[:300]
            assert {item["uid"] for item in lower_rows} == {item["uid"] for item in upper_rows}
            assert any(str(item.get("essai_code") or "").upper() == sample_code.upper() for item in upper_rows)
    finally:
        core.close()
    assert _signature("essais") == before


def test_existing_codes_custom_lists_and_concurrency(monkeypatch):
    _postgres(monkeypatch)
    monkeypatch.setattr("api.affaires._dossiers.sync", lambda record: None)
    before = _sequences()
    tables = (
        "essais", "feuilles_terrain", "points_terrain", "series_essais_terrain",
        "sondage_couches", "sondage_couche_custom_values", "echantillons", "prelevements",
        "interventions", "demandes", "campagnes", "affaires_rst",
    )
    signatures = {table: _signature(table) for table in tables}
    headers = _login_headers()
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            status, affaire, raw = _post("/api/affaires", headers, {
                "reference": MARKER, "client": "ZZ-BETA", "chantier": "ZZ-BETA", "responsable": "ZZ-BETA",
            })
            assert status == 201, raw[:300]
            status, demande, raw = _post("/api/demandes_rst", headers, {
                "affaire_rst_id": affaire["uid"], "demandeur": "ZZ-BETA",
                "date_reception": "2099-01-03", "labo_code": "ZZ",
            })
            assert status == 201, raw[:300]
            demande_id = demande["uid"]
            status, _modules, raw = _http(
                "PUT", f"/api/demandes_rst/{demande_id}/enabled-modules", headers=headers,
                body=json.dumps({"modules": [
                    {"module_code": "interventions", "is_enabled": True},
                    {"module_code": "echantillons", "is_enabled": True},
                    {"module_code": "essais_laboratoire", "is_enabled": True},
                ]}).encode(),
                content_type="application/json",
            )
            assert status == 200, raw[:300]
            status, campaign, raw = _post("/api/intervention-campaigns", headers, {
                "demande_id": demande_id, "label": "ZZ-BETA", "code": "ZZB", "labo_code": "SP",
            })
            assert status == 201, raw[:300]
            status, intervention, raw = _post("/api/interventions", headers, {
                "demande_id": demande_id, "campagne_id": campaign["uid"], "sujet": "ZZ-BETA",
                "date_intervention": "2099-01-04", "statut": "Planifiée", "type_intervention": "Visite de contrôle",
                "labo_code": "SP",
            })
            assert status == 201, raw[:400]
            status, prelevement, raw = _post(
                "/api/intervention-requalification/prelevements", headers,
                {"raw_ids": [intervention["uid"]], "notes": "ZZ-BETA"},
            )
            assert status == 201, raw[:300]
            status, sample, raw = _post("/api/essais/echantillons", headers, {
                "demande_id": demande_id, "prelevement_id": prelevement["uid"],
                "designation": "ZZ-BETA", "localisation": "Zone beta", "statut": "Reçu",
            })
            assert status == 201, raw[:400]

            created = []
            for code, type_essai, payload, principal, unit, label in ESSAI_CASES:
                status, essai, raw = _post("/api/essais", headers, {
                    "echantillon_id": sample["uid"],
                    "essai_code": code,
                    "type_essai": type_essai,
                    "statut": "Programmé",
                    "resultats": json.dumps(payload),
                })
                assert status == 201, (code, raw[:400])
                assert essai["resultat_unite"] == unit, code
                assert essai["resultat_label"] == label, code
                assert _same(essai["resultat_principal"], principal), (code, essai["resultat_principal"])
                created.append(essai)

            status, listed, raw = _http(
                "GET", "/api/essais", headers=headers,
                query={"q": sample["reference"].lower(), "limit": 300},
            )
            assert status == 200, raw[:300]
            status, listed_upper, raw = _http(
                "GET", "/api/essais", headers=headers,
                query={"q": sample["reference"].upper(), "limit": 300},
            )
            assert {item["uid"] for item in listed} == {item["uid"] for item in listed_upper} == {item["uid"] for item in created}
            water = next(item for item in created if item["essai_code"] == "WE")
            status, planned, raw = _http(
                "PATCH", f"/api/planning/items/essai/{water['uid']}", headers=headers,
                body=json.dumps({"start": "2099-01-10"}).encode(),
                content_type="application/json",
            )
            assert status == 200 and str(planned.get("start") or "").startswith("2099-01-10"), raw[:300]

            for code, label in FEUILLES.items():
                status, feuille, raw = _post("/api/feuilles-terrain", headers, {
                    "intervention_id": intervention["uid"],
                    "code_feuille": code,
                    "date_feuille": "2099-01-04",
                    "observations": "ZZ-BETA",
                })
                assert status == 201 and feuille["label"] == label, (code, raw[:400])
                assert feuille["intervention_id"] == intervention["uid"]
                assert feuille["demande_id"] == demande_id
                if code == "SC":
                    status, detailed, raw = _post(
                        f"/api/feuilles-terrain/{feuille['uid']}/points", headers,
                        {"point_code": "ZZ-SC", "point_type": "", "notes": "ZZ-BETA"},
                    )
                    assert status == 200, raw[:400]
                    point = next(item for item in detailed["points"] if item.get("point_code") == "ZZ-SC")
                    assert point["point_type"] == "SONDAGE_CAROTTE"
                status, found, raw = _http(
                    "GET", "/api/feuilles-terrain", headers=headers,
                    query={"q": label.lower(), "code_feuille": code, "limit": 20},
                )
                assert status == 200 and any(item["uid"] == feuille["uid"] for item in found), (code, raw[:300])
                status, found_upper, raw = _http(
                    "GET", "/api/feuilles-terrain", headers=headers,
                    query={"q": label.upper(), "code_feuille": code, "limit": 20},
                )
                assert any(item["uid"] == feuille["uid"] for item in found_upper), code
                status, _deleted, raw = _http("DELETE", f"/api/feuilles-terrain/{feuille['uid']}", headers=headers)
                assert status == 200, (code, raw[:300])

            status, saved, raw = _post("/api/feuilles-terrain/custom-values", headers, {
                "champ": "zz_beta_texture", "valeur": "ZZ-Beta",
            })
            assert status == 200 and saved["ok"] is True, raw[:200]
            status, again, raw = _post("/api/feuilles-terrain/custom-values", headers, {
                "champ": "zz_beta_texture", "valeur": "ZZ-Beta",
            })
            assert status == 200 and again["ok"] is True, raw[:200]
            status, catalog, raw = _http("GET", "/api/feuilles-terrain/custom-values", headers=headers)
            assert status == 200, raw[:200]
            values = catalog["zz_beta_texture"]
            assert values[0]["valeur"] == "ZZ-Beta" and int(values[0]["nb_usages"]) == 2
            status, removed, raw = _http(
                "DELETE", "/api/feuilles-terrain/custom-values/zz_beta_texture/ZZ-Beta", headers=headers,
            )
            assert status == 200 and removed["ok"] is True, raw[:200]

            core._raw.execute("SAVEPOINT phase7c")
            try:
                status, _body, raw = _http(
                    "DELETE", f"/api/essais/echantillons/{sample['uid']}", headers=headers,
                )
            except DatabaseIntegrityError as exc:
                assert "fk_essais_1" in str(exc)
            else:
                raise AssertionError(
                    "DELETE de amostra com ensaios associados devolveu HTTP "
                    f"{status} em vez de recusar a FK: {raw[:300]}"
                )
            core._raw.execute("ROLLBACK TO SAVEPOINT phase7c")
            core._raw.execute("RELEASE SAVEPOINT phase7c")
            for essai in created:
                status, _deleted, raw = _http("DELETE", f"/api/essais/{essai['uid']}", headers=headers)
                assert status == 204, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/essais/echantillons/{sample['uid']}", headers=headers)
            assert status == 204, raw[:200]
            core.execute("DELETE FROM prelevements WHERE id = ?", (prelevement["uid"],))
            status, _deleted, raw = _http("DELETE", f"/api/interventions/{intervention['uid']}", headers=headers)
            assert status == 204, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/intervention-campaigns/{campaign['uid']}", headers=headers)
            assert status == 200, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/demandes_rst/{demande_id}", headers=headers)
            assert status == 204, raw[:200]
            status, _deleted, raw = _http("DELETE", f"/api/affaires/{affaire['uid']}", headers=headers)
            assert status == 204, raw[:200]
    finally:
        core.close()
        _cleanup_phase7c()
        _restore_sequences(before)
    for table, signature in signatures.items():
        assert _signature(table) == signature, table


def test_concurrent_essai_updates_roll_back(monkeypatch):
    _postgres(monkeypatch)
    essai_id, original = _pg("SELECT id, observations FROM core.essais ORDER BY id LIMIT 1")
    before = _signature("essais")
    errors: list[BaseException] = []

    def update(text: str) -> None:
        try:
            with psycopg.connect(_url()) as connection:
                connection.execute(
                    "UPDATE core.essais SET observations = %s WHERE id = %s",
                    (text, essai_id),
                )
                threading.Event().wait(0.4)
                connection.rollback()
        except BaseException as exc:
            errors.append(exc)

    first = threading.Thread(target=update, args=("ZZ-BETA-A",))
    second = threading.Thread(target=update, args=("ZZ-BETA-B",))
    first.start()
    second.start()
    first.join(5)
    second.join(5)
    assert not errors
    assert not first.is_alive() and not second.is_alive()
    assert _pg("SELECT observations FROM core.essais WHERE id = %s", (essai_id,))[0] == original
    assert _signature("essais") == before
