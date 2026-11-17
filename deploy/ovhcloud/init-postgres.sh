#!/bin/sh
# Cria a base vazia ralab5 e aplica a estrutura Alembic. Não copia linhas.
# A palavra-passe fica em /etc/ralab5/ralab5.env. Não entra na linha de comandos.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

release=/opt/ralab5/current/backend/current_fastapi
if [ ! -x "$release/.venv/bin/python" ]; then
  echo "Falta o ambiente Python da versão em /opt/ralab5/current." >&2
  exit 1
fi
if [ ! -f /etc/ralab5/ralab5.env ]; then
  echo "Falta /etc/ralab5/ralab5.env. A palavra-passe grava-se nesse ficheiro, não no comando." >&2
  exit 1
fi

"$release/.venv/bin/python" - "$release" <<'PY'
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

release = Path(sys.argv[1])
values = {}
for line in Path("/etc/ralab5/ralab5.env").read_text(encoding="utf-8").splitlines():
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    values[key.strip()] = value.strip()
url = values.get("RALAB_PRODUCTION_DATABASE_URL", "")
parsed = urlparse(url.replace("postgresql+psycopg://", "postgresql://", 1))
password = unquote(parsed.password or "")
user = unquote(parsed.username or "")
database = parsed.path.strip("/")
if user != "ralab5" or database != "ralab5" or parsed.hostname not in {"127.0.0.1", "localhost"} or not password:
    raise SystemExit("A URL de produção tem de ficar em localhost, com o utilizador e a base ralab5.")

def quote_sql(value: str) -> str:
    if any(char in value for char in "\r\n\x00"):
        raise SystemExit("A palavra-passe no ficheiro de ambiente não pode conter quebras de linha.")
    return "'" + value.replace("'", "''") + "'"

def psql(sql: str, fail: str) -> str:
    completed = subprocess.run(
        ["sudo", "-u", "postgres", "psql", "-q", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-tA"],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
    )
    detail = f"{completed.stdout}\n{completed.stderr}".replace(password, "***")
    if completed.returncode != 0:
        sys.stderr.write(detail)
        raise SystemExit(fail)
    return completed.stdout.strip()

role_exists = psql("SELECT 1 FROM pg_roles WHERE rolname = 'ralab5';", "A leitura dos papéis PostgreSQL falhou.") == "1"
role_sql = (
    f"ALTER ROLE ralab5 PASSWORD {quote_sql(password)};"
    if role_exists else
    "CREATE ROLE ralab5 LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
    f"PASSWORD {quote_sql(password)};"
)
psql(role_sql, "A criação do papel ralab5 falhou.")
database_exists = psql("SELECT 1 FROM pg_database WHERE datname = 'ralab5';", "A leitura das bases PostgreSQL falhou.") == "1"
if not database_exists:
    psql("CREATE DATABASE ralab5 OWNER ralab5;", "A criação da base ralab5 falhou.")

def run_hidden(command, env=None, fail="A inicialização PostgreSQL falhou."):
    completed = subprocess.run(
        command,
        cwd=release,
        env=env,
        input=None,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = f"{completed.stdout}\n{completed.stderr}".replace(password, "***")
        sys.stderr.write(detail)
        raise SystemExit(fail)
    return completed

env = os.environ.copy()
env["RALAB_DATABASE_URL"] = url
run_hidden(
    [str(release / ".venv" / "bin" / "alembic"), "upgrade", "head"],
    env=env,
    fail="O Alembic falhou.",
)
run_hidden(
    [str(release / ".venv" / "bin" / "python"), "-m", "app.services.install_reference_seed"],
    env=env,
    fail="A semente de referenciais falhou.",
)

import psycopg

native = url.replace("postgresql+psycopg://", "postgresql://", 1)
try:
    connection = psycopg.connect(native)
except Exception as exc:
    sys.stderr.write(str(exc).replace(password, "***") + "\n")
    raise SystemExit("A verificação da base ralab5 falhou.") from None
with connection:
    tables = connection.execute(
        """
        SELECT COUNT(*) FROM information_schema.tables
        WHERE table_schema IN ('core', 'qsse', 'security', 'reference')
          AND table_type = 'BASE TABLE'
        """
    ).fetchone()[0]
    affaires = connection.execute("SELECT COUNT(*) FROM core.affaires_rst").fetchone()[0]
    users = connection.execute("SELECT COUNT(*) FROM security.users").fetchone()[0]
    levels = connection.execute("SELECT COUNT(*) FROM security.employment_levels").fetchone()[0]
print(f"tables={tables} affaires={affaires} users={users} employment_levels={levels}")
if tables < 1 or affaires != 0 or users != 0 or levels < 1:
    raise SystemExit("A base nova não ficou com estrutura e referenciais mínimos.")
PY
echo "Estrutura aplicada. Nenhuma linha operacional foi copiada."
