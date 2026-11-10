"""Audita referências documentais já importadas, sem alterar ficheiros nem caminhos."""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import psycopg

from postgres.catalog import build_catalog, quote_ident, qualified
from tools.validate_postgres_import import PATH_MARKERS, _beta_root, _classify_path, _redact


def _test_url() -> str:
    if os.environ.get("RALAB_TEST_DATABASE_URL"):
        url = os.environ["RALAB_TEST_DATABASE_URL"]
    else:
        url = ""
        for line in (ROOT / ".env.postgres").read_text(encoding="utf-8").splitlines():
            if line.startswith("RALAB_TEST_DATABASE_URL="):
                url = line.split("=", 1)[1].strip()
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _names_in_beta(beta_root: Path) -> set[str]:
    found: set[str] = set()
    for base in (beta_root / "storage", beta_root / "backend" / "current_fastapi" / "storage"):
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.is_file():
                found.add(path.name.lower())
    return found


def audit_document_paths() -> dict:
    data_dir = ROOT / "data"
    beta_root = _beta_root(data_dir)
    application_root = data_dir.resolve().parent
    names = _names_in_beta(beta_root)
    catalog = build_catalog(data_dir)
    verdicts: Counter[str] = Counter()
    by_column: Counter[str] = Counter()
    examples: dict[str, list[dict]] = {}
    with psycopg.connect(_test_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        for database in catalog["databases"]:
            for table in database["tables"]:
                selected = [column for column in table["columns"] if any(marker in column["name"].lower() for marker in PATH_MARKERS)]
                if not selected:
                    continue
                sql = "SELECT " + ", ".join(quote_ident(column["name"]) for column in selected) + " FROM " + qualified(table["schema"], table["name"])
                for row in connection.execute(sql):
                    for column, value in zip(selected, row):
                        if not isinstance(value, str) or not value.strip():
                            continue
                        verdict = _verdict(value, column["name"], beta_root, application_root, names)
                        verdicts[verdict] += 1
                        by_column[f"{table['schema']}.{table['name']}.{column['name']}|{verdict}"] += 1
                        bucket = examples.setdefault(verdict, [])
                        if len(bucket) < 6:
                            bucket.append({"table": f"{table['schema']}.{table['name']}", "column": column["name"], "path": _redact(value)})
    return {
        "writes_files": False,
        "writes_database": False,
        "verdicts": dict(verdicts),
        "by_column": dict(sorted(by_column.items())),
        "examples": examples,
        "interpretation": {
            "nome_com_ficheiro_na_beta": "Nome sem directório, mas o ficheiro existe no armazenamento da Beta. Falta o directório na referência.",
            "nome_sem_ficheiro": "Nome sem directório e sem ficheiro correspondente na Beta. Referência indisponível.",
            "norma_fora_da_beta": "Caminho relativo de norma. A biblioteca Normes não está na árvore da Beta.",
            "absoluto_existente": "Caminho absoluto exterior que existe neste computador. Válido localmente, precisa de adaptação antes de outro posto.",
            "absoluto_indisponivel": "Caminho absoluto exterior que não existe neste computador.",
            "original_com_equivalente_beta": "Aponta para o RaLab5 original, e o mesmo caminho relativo existe na Beta.",
            "original_sem_equivalente": "Aponta para o RaLab5 original e não foi encontrado na Beta.",
            "sharepoint": "Referência lógica SharePoint, não é um ficheiro local.",
            "presente_na_beta": "Caminho que já resolve para um ficheiro da Beta.",
        },
    }


def _verdict(value: str, column: str, beta_root: Path, application_root: Path, names: set[str]) -> str:
    kind = _classify_path(value, beta_root, application_root)
    if kind == "present_in_beta":
        return "presente_na_beta"
    if kind == "name_only":
        return "nome_com_ficheiro_na_beta" if Path(value).name.lower() in names else "nome_sem_ficheiro"
    if kind == "missing" and "relative" in column.lower():
        return "norma_fora_da_beta"
    if column == "base_path":
        return "sharepoint"
    if kind == "original_installation":
        beta_candidate = Path(value.replace("/", "\\").replace("\\RaLab5\\", "\\RaLab5-Beta\\"))
        return "original_com_equivalente_beta" if beta_candidate.exists() else "original_sem_equivalente"
    if kind == "outside_beta":
        return "absoluto_existente" if Path(value).exists() else "absoluto_indisponivel"
    if kind == "missing":
        return "nome_sem_ficheiro"
    return kind


def write_audit(destination: Path | None = None) -> dict:
    report = audit_document_paths()
    target = destination or (ROOT / "postgres" / "document_path_audit.json")
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = write_audit()
    print(json.dumps(result["verdicts"], ensure_ascii=False, indent=2))
