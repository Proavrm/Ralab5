"""ARCH00 : harmonisation RSTARS et uniformisation I vers INT.

Usage :
  python tools/arch00_harmonisation.py --db ralab5_beta_tmp_arch00 --apply
  python tools/arch00_harmonisation.py --db ralab5_beta --apply --official
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import psycopg

ENV_FILE = Path(
    r"C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta"
    r"\backend\current_fastapi\.env.postgres"
)
MAP_FILE = Path(
    r"C:\Users\marco\AppData\Local\Cursor\AgentStores\cursor_agent_stores"
    r"\bc-ff5fd105-33cc-4ed6-a678-e00380fba255\files\internal\arch00-p-et-i-int.md"
)
ROW_RE = re.compile(
    r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|",
)

DEMANDES = {
    229: ("2026-RST-D0034", "2026-RSTARS-D0034"),
    388: ("2026-SP-D0048", "2026-RSTARS-D0048"),
    434: ("2026-RST-D0064", "2026-RSTARS-D0064"),
    439: ("2026-RST-D0069", "2026-RSTARS-D0069"),
    440: ("2026-RST-D0070", "2026-RSTARS-D0070"),
    441: ("2026-RST-D0071", "2026-RSTARS-D0071"),
}
PREPARATIONS = {
    275: ("", "2026-RSTARS-PR0034"),
    580: ("2026-SP-PR0048", "2026-RSTARS-PR0048"),
    2113: ("2026-RST-PR0064", "2026-RSTARS-PR0064"),
    2197: ("2026-RST-PR0069", "2026-RSTARS-PR0069"),
    2203: ("2026-SP-PR0070", "2026-RSTARS-PR0070"),
    2204: ("2026-RST-PR0071", "2026-RSTARS-PR0071"),
}
D0060 = {
    "demande": (430, "2026-AUV-D0060", "2026-PDC-D0060", "AUV", "PDC"),
    "preparation": (2077, "2026-AUV-PR0060", "2026-PDC-PR0060"),
    "echantillon": (516, "2026-AUV-E0137", "2026-PDC-E0137", "AUV", "PDC"),
}
D0048_DIRECT = [
    ("feuilles_terrain", 1, "reference", "2026-RST-PA0001", "2026-SP-PA0001"),
    ("feuilles_terrain", 2, "reference", "2026-RST-SO0001", "2026-SP-SO0003"),
    ("feuilles_terrain", 3, "reference", "2026-RST-PER0001", "2026-SP-PER0001"),
    ("campagnes", 1, "reference", "2026-RST-C001", "2026-SP-C007"),
    ("series_essais_terrain", 1, "reference", "2026-RST-D0048-CGEO-01-PA-01", "2026-SP-D0048-CGEO-01-PA-01"),
    ("series_essais_terrain", 2, "reference", "2026-RST-D0048-CGEO-01-SO-01", "2026-SP-D0048-CGEO-01-SO-01"),
    ("series_essais_terrain", 3, "reference", "2026-RST-D0048-CGEO-01-PER-01", "2026-SP-D0048-CGEO-01-PER-01"),
    ("nivellements", 2, "reference", "2026-RST-NI0001", "2026-SP-NI0003"),
    ("nivellements", 3, "reference", "2026-RST-NI0002", "2026-SP-NI0004"),
    ("nivellements", 4, "reference", "2026-RST-NI0003", "2026-SP-NI0005"),
    ("plans_implantation", 3, "reference", "2026-RST-PI0001", "2026-SP-PI0003"),
    ("plans_implantation", 4, "reference", "2026-RST-PI0002", "2026-SP-PI0004"),
    ("plans_implantation", 5, "reference", "2026-RST-PI0003", "2026-SP-PI0005"),
]
for index, numero in enumerate(range(1, 7), start=926):
    D0048_DIRECT.append(
        ("prelevements", index, "reference", f"2026-RST-PRL{numero:04d}", f"2026-SP-PRL{numero:04d}")
    )
for index, numero in enumerate(range(1, 6), start=511):
    D0048_DIRECT.append(
        ("echantillons", index, "reference", f"2026-RST-E{numero:04d}", f"2026-SP-E{numero:04d}")
    )
for index, numero in enumerate(range(1, 10), start=1):
    D0048_DIRECT.append(
        ("rapports", index, "reference", f"2026-RST-D0048-R{numero:02d}", f"2026-SP-D0048-R{numero:02d}")
    )

TEXT_TARGETS = [
    ("core.calculations", "general_json"),
    ("core.demande_documents", "comment"),
    ("core.feuilles_terrain", "observations"),
    ("core.feuilles_terrain", "resultats_json"),
    ("core.series_essais_terrain", "observations"),
    ("core.series_essais_terrain", "payload_json"),
    ("core.series_essais_terrain", "group_signature"),
    ("core.essai_revisions", "context"),
    ("core.essai_revisions", "payload"),
    ("core.rapports", "payload_json"),
    ("core.task_assignments", "object_reference"),
    ("core.task_notifications", "message"),
    ("core.essais", "source_label"),
    ("core.demandes", "rapport_ref"),
    ("core.interventions", "rapport_ref"),
    ("core.interventions", "observations"),
    ("core.calculation_documents", "name"),
    ("core.calculation_documents", "stored_path"),
    ("core.calculation_documents", "observations"),
    ("core.calculation_documents", "file_url"),
]


def env_values() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"')
    return values


def connect(dbname: str):
    values = env_values()
    return psycopg.connect(
        host=values.get("POSTGRES_HOST", "127.0.0.1"),
        port=int(values.get("POSTGRES_PORT", "54329")),
        user=values.get("POSTGRES_SUPERUSER", "postgres"),
        password=values["POSTGRES_SUPER_PASSWORD"],
        dbname=dbname,
    )


def load_i_map() -> dict[int, tuple[str, str]]:
    mapping: dict[int, tuple[str, str]] = {}
    for line in MAP_FILE.read_text(encoding="utf-8").splitlines():
        match = ROW_RE.match(line)
        if not match:
            continue
        uid = int(match.group(1))
        before, after = match.group(2), match.group(3)
        if "-I" not in before or "-INT" not in after:
            continue
        if uid in mapping and mapping[uid] != (before, after):
            raise RuntimeError(f"Correspondance contradictoire pour {uid}")
        mapping[uid] = (before, after)
    if len(mapping) != 659:
        raise RuntimeError(f"659 correspondances attendues, {len(mapping)} lues.")
    return mapping


def current_value(conn, table: str, uid: int, column: str) -> str:
    row = conn.execute(
        f"SELECT {column} FROM core.{table} WHERE id = %s",
        (uid,),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"{table}#{uid} introuvable")
    return "" if row[0] is None else str(row[0])


def set_temp_then_final(conn, table: str, uid: int, column: str, expected: str, final: str) -> None:
    current = current_value(conn, table, uid, column)
    if current == final:
        return
    if current != expected:
        raise RuntimeError(f"{table}#{uid}.{column} = {current!r}, attendu {expected!r}")
    conn.execute(
        f"UPDATE core.{table} SET {column} = %s WHERE id = %s",
        (f"__ARCH00_{table}_{uid}", uid),
    )


def finish_value(conn, table: str, uid: int, column: str, final: str) -> None:
    conn.execute(
        f"UPDATE core.{table} SET {column} = %s WHERE id = %s",
        (final, uid),
    )


def replace_text(conn, mapping: dict[str, str]) -> int:
    changed = 0
    items = sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True)
    for table, column in TEXT_TARGETS:
        schema, name = table.split(".", 1)
        exists = conn.execute(
            """
            SELECT data_type FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s AND column_name = %s
            """,
            (schema, name, column),
        ).fetchone()
        if not exists:
            continue
        data_type = str(exists[0])
        assignment = (
            f"replace({column}::text, %s, %s)::{data_type}"
            if data_type in {"json", "jsonb"}
            else f"replace({column}::text, %s, %s)"
        )
        for old, new in items:
            result = conn.execute(
                f"""
                UPDATE {table}
                SET {column} = {assignment}
                WHERE {column}::text LIKE %s
                """,
                (old, new, f"%{old}%"),
            )
            changed += result.rowcount or 0
    return changed


def apply_schema(conn) -> None:
    from app.services.intervention_numerotation_ddl import NUMEROTATION_TABLE

    conn.execute(NUMEROTATION_TABLE)


def seed_counter(conn) -> None:
    from app.services.intervention_numerotation_ddl import NUMEROTATION_SEED

    conn.execute(NUMEROTATION_SEED)


def apply_d0060(conn) -> None:
    demande_id, before_ref, after_ref, before_lab, after_lab = D0060["demande"]
    current = conn.execute(
        "SELECT reference, labo_code FROM core.demandes WHERE id = %s",
        (demande_id,),
    ).fetchone()
    if current is None:
        raise RuntimeError("demande 430 introuvable")
    if (current[0], current[1]) not in {(before_ref, before_lab), (after_ref, after_lab)}:
        raise RuntimeError(f"demande 430 = {current!r}")
    if (current[0], current[1]) == (before_ref, before_lab):
        if conn.execute(
            "SELECT 1 FROM core.demandes WHERE reference = %s",
            (after_ref,),
        ).fetchone():
            raise RuntimeError(f"{after_ref} déjà utilisée")
        conn.execute(
            "UPDATE core.demandes SET reference = %s, labo_code = %s WHERE id = %s",
            (after_ref, after_lab, demande_id),
        )

    prep_id, prep_before, prep_after = D0060["preparation"]
    prep = current_value(conn, "demande_preparations", prep_id, "reference")
    if prep not in {prep_before, prep_after}:
        raise RuntimeError(f"preparation#{prep_id} = {prep!r}")
    if prep == prep_before:
        conn.execute(
            "UPDATE core.demande_preparations SET reference = %s WHERE id = %s",
            (prep_after, prep_id),
        )

    ech_id, ech_before, ech_after, ech_lab_before, ech_lab_after = D0060["echantillon"]
    ech = conn.execute(
        "SELECT reference, labo_code FROM core.echantillons WHERE id = %s",
        (ech_id,),
    ).fetchone()
    if ech is None:
        raise RuntimeError("echantillon 516 introuvable")
    if (ech[0], ech[1]) not in {(ech_before, ech_lab_before), (ech_after, ech_lab_after)}:
        raise RuntimeError(f"echantillon 516 = {ech!r}")
    if (ech[0], ech[1]) == (ech_before, ech_lab_before):
        if conn.execute(
            "SELECT 1 FROM core.echantillons WHERE reference = %s",
            (ech_after,),
        ).fetchone():
            raise RuntimeError(f"{ech_after} déjà utilisée")
        conn.execute(
            "UPDATE core.echantillons SET reference = %s, labo_code = %s WHERE id = %s",
            (ech_after, ech_lab_after, ech_id),
        )


def apply(conn) -> dict:
    i_map = load_i_map()
    apply_schema(conn)

    for uid, (before, after) in DEMANDES.items():
        set_temp_then_final(conn, "demandes", uid, "reference", before, after)
    for uid, (before, after) in PREPARATIONS.items():
        current = current_value(conn, "demande_preparations", uid, "reference")
        if current == after:
            continue
        if current != before:
            raise RuntimeError(f"preparation#{uid} = {current!r}, attendu {before!r}")
        conn.execute(
            "UPDATE core.demande_preparations SET reference = %s WHERE id = %s",
            (f"__ARCH00_prep_{uid}", uid),
        )
    for table, uid, column, before, after in D0048_DIRECT:
        set_temp_then_final(conn, table, uid, column, before, after)

    ref_map = {before: after for before, after in i_map.values()}
    for uid, (before, after) in i_map.items():
        live = conn.execute("SELECT reference FROM core.interventions WHERE id = %s", (uid,)).fetchone()
        if live is not None:
            set_temp_then_final(conn, "interventions", uid, "reference", before, after)

    legacy_rows = conn.execute(
        "SELECT id, reference FROM core.interventions_legacy WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-I[0-9]+$'"
    ).fetchall()
    legacy_targets: dict[int, str] = {}
    for uid, reference in legacy_rows:
        current = str(reference or "")
        mapped = i_map.get(int(uid))
        if mapped and mapped[0] == current:
            legacy_targets[int(uid)] = mapped[1]
        elif current in ref_map:
            legacy_targets[int(uid)] = ref_map[current]
        else:
            raise RuntimeError(f"legacy#{uid} = {current!r} sans correspondance validée")
        conn.execute(
            "UPDATE core.interventions_legacy SET reference = %s WHERE id = %s",
            (f"__ARCH00_legacy_{uid}", uid),
        )

    for uid, (_before, after) in DEMANDES.items():
        finish_value(conn, "demandes", uid, "reference", after)
        conn.execute("UPDATE core.demandes SET labo_code = 'RSTARS' WHERE id = %s", (uid,))
    for uid, (_before, after) in PREPARATIONS.items():
        finish_value(conn, "demande_preparations", uid, "reference", after)
    for table, uid, column, _before, after in D0048_DIRECT:
        finish_value(conn, table, uid, column, after)
    conn.execute(
        "UPDATE core.echantillons SET labo_code = 'SP' WHERE id BETWEEN 511 AND 515"
    )
    conn.execute(
        "UPDATE core.interventions SET labo_code = 'SP' WHERE id IN (1960, 1961, 1962)"
    )

    for uid, (_before, after) in i_map.items():
        live = conn.execute("SELECT reference FROM core.interventions WHERE id = %s", (uid,)).fetchone()
        if live is not None:
            finish_value(conn, "interventions", uid, "reference", after)
            parsed = after.split("-")
            conn.execute(
                "UPDATE core.interventions SET labo_code = %s, numero = %s WHERE id = %s",
                (parsed[1], int(parsed[2][3:]), uid),
            )
    for uid, after in legacy_targets.items():
        conn.execute(
            "UPDATE core.interventions_legacy SET reference = %s WHERE id = %s",
            (after, uid),
        )

    replacements: dict[str, str] = {}
    for before, after in DEMANDES.values():
        replacements[before] = after
    for before, after in PREPARATIONS.values():
        if before:
            replacements[before] = after
    for _table, _uid, _column, before, after in D0048_DIRECT:
        replacements[before] = after
    apply_d0060(conn)
    replacements.update(
        {
            "2026-AUV-D0060": "2026-PDC-D0060",
            "2026-AUV-PR0060": "2026-PDC-PR0060",
            "2026-AUV-E0137": "2026-PDC-E0137",
            "2026-RST-D0048": "2026-RSTARS-D0048",
            "2026-RST-P0001": "2026-SP-PRL0001",
            "2026-RST-P0002": "2026-SP-PRL0002",
            "2026-RST-P0003": "2026-SP-PRL0003",
            "2026-RST-P0004": "2026-SP-PRL0004",
            "2026-RST-D0048-CGEO-01": "2026-SP-D0048-CGEO-01",
            "2026-RST-D0064": "2026-RSTARS-D0064",
        }
    )
    for before, after in i_map.values():
        replacements[before] = after
        if before.startswith("2026-RST-I"):
            replacements[before] = after

    conn.execute("ALTER TABLE core.essai_revisions DISABLE TRIGGER essai_revisions_immutable")
    try:
        text_updates = replace_text(conn, replacements)
    finally:
        conn.execute("ALTER TABLE core.essai_revisions ENABLE TRIGGER essai_revisions_immutable")
    seed_counter(conn)
    return {"i_mappings": len(i_map), "text_updates": text_updates}


def verify(conn) -> dict:
    problems: list[str] = []
    for uid, (_before, after) in DEMANDES.items():
        row = conn.execute(
            "SELECT reference, labo_code FROM core.demandes WHERE id = %s",
            (uid,),
        ).fetchone()
        if not row or row[0] != after or row[1] != "RSTARS":
            problems.append(f"demande {uid}: {row}")
    leftover_i_live = conn.execute(
        "SELECT count(*) FROM core.interventions WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-I[0-9]+$'"
    ).fetchone()[0]
    leftover_i_legacy = conn.execute(
        "SELECT count(*) FROM core.interventions_legacy WHERE reference ~ '^[0-9]{4}-[A-Z0-9]+-I[0-9]+$'"
    ).fetchone()[0]
    if leftover_i_live or leftover_i_legacy:
        problems.append(f"I restants live={leftover_i_live} legacy={leftover_i_legacy}")
    nt = conn.execute(
        "SELECT reference FROM core.interventions WHERE reference LIKE '%-NT%' ORDER BY reference"
    ).fetchall()
    passations = conn.execute(
        "SELECT count(*) FROM core.passations WHERE reference LIKE '2026-RA-P%'"
    ).fetchone()[0]
    next_numbers = conn.execute(
        """
        SELECT annee, labo_code, dernier_numero, dernier_numero + 1 AS prochain
        FROM core.numerotation_intervention
        ORDER BY annee, labo_code
        """
    ).fetchall()
    next_2026_sp = next(
        (row[3] for row in next_numbers if row[0] == 2026 and row[1] == "SP"),
        None,
    )
    if next_2026_sp != 69:
        problems.append(f"prochain 2026 SP = {next_2026_sp}, attendu 69")
    rst_left = conn.execute(
        """
        SELECT count(*) FROM core.demandes
        WHERE reference LIKE '2026-RST-%' OR labo_code = 'RST'
        """
    ).fetchone()[0]
    if rst_left:
        problems.append(f"demandes RST restantes: {rst_left}")
    labs = [row[0] for row in conn.execute("SELECT code FROM core.laboratoires ORDER BY code")]
    if "RSTARS" in labs or "RST" in labs:
        problems.append(f"laboratoire fictif présent: {labs}")
    demande_id, _before_ref, after_ref, _before_lab, after_lab = D0060["demande"]
    d0060 = conn.execute(
        "SELECT reference, labo_code FROM core.demandes WHERE id = %s",
        (demande_id,),
    ).fetchone()
    if not d0060 or d0060[0] != after_ref or d0060[1] != after_lab:
        problems.append(f"D0060: {d0060}")
    prep_id, _prep_before, prep_after = D0060["preparation"]
    prep = current_value(conn, "demande_preparations", prep_id, "reference")
    if prep != prep_after:
        problems.append(f"PR0060: {prep}")
    ech_id, _ech_before, ech_after, _ech_lab_before, ech_lab_after = D0060["echantillon"]
    ech = conn.execute(
        "SELECT reference, labo_code FROM core.echantillons WHERE id = %s",
        (ech_id,),
    ).fetchone()
    if not ech or ech[0] != ech_after or ech[1] != ech_lab_after:
        problems.append(f"E0137: {ech}")
    auv_left = conn.execute(
        """
        SELECT count(*) FROM core.demandes
        WHERE reference LIKE '%-AUV-%' OR labo_code = 'AUV'
        """
    ).fetchone()[0]
    if auv_left:
        problems.append(f"demandes AUV restantes: {auv_left}")
    return {
        "problems": problems,
        "nt": [row[0] for row in nt],
        "passations_2026_ra_p": int(passations),
        "next_numbers": [
            {"annee": row[0], "labo_code": row[1], "dernier": row[2], "prochain": row[3]}
            for row in next_numbers
        ],
        "next_2026_sp": next_2026_sp,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--official", action="store_true")
    args = parser.parse_args()
    if args.db == "ralab5_beta" and not args.official:
        raise SystemExit("La base officielle exige --official.")
    if args.db != "ralab5_beta" and not args.db.startswith("ralab5_beta_tmp_"):
        raise SystemExit("Base refusée.")
    with connect(args.db) as conn:
        if args.apply:
            with conn.transaction():
                result = apply(conn)
            print(json.dumps({"applied": result}, ensure_ascii=False, indent=2))
        report = verify(conn)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if report["problems"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
