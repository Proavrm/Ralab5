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

role_code = r"""
import sys
from psycopg import sql
import psycopg

password = sys.stdin.read()
with psycopg.connect("dbname=postgres user=postgres host=/var/run/postgresql") as connection:
    connection.autocommit = True
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = 'ralab5'").fetchone()
    statement = "ALTER ROLE ralab5 PASSWORD {}" if exists else (
        "CREATE ROLE ralab5 LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
    )
    connection.execute(sql.SQL(statement).format(sql.Literal(password)))
    if connection.execute("SELECT 1 FROM pg_database WHERE datname = 'ralab5'").fetchone() is None:
        connection.execute("CREATE DATABASE ralab5 OWNER ralab5")
"""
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

created = subprocess.run(
    ["sudo", "-u", "postgres", sys.executable, "-c", role_code],
    input=password,
    text=True,
    capture_output=True,
    check=False,
)
if created.returncode != 0:
    detail = f"{created.stdout}\n{created.stderr}".replace(password, "***")
    sys.stderr.write(detail)
    raise SystemExit("A criação da base ralab5 falhou.")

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
with psycopg.connect(native) as connection:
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
