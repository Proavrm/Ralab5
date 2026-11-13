#!/bin/sh
# Cria a base vazia ralab5 e aplica a estrutura Alembic. Não copia linhas.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

if [ -z "${RALAB_DB_PASSWORD:-}" ]; then
  echo "Defina RALAB_DB_PASSWORD no ambiente deste comando. Não a grave no Git." >&2
  exit 1
fi

release=/opt/ralab5/current/backend/current_fastapi
if [ ! -x "$release/.venv/bin/python" ]; then
  echo "Falta o ambiente Python da versão em /opt/ralab5/current." >&2
  exit 1
fi

sudo -u postgres env RALAB_DB_PASSWORD="$RALAB_DB_PASSWORD" "$release/.venv/bin/python" - <<'PY'
import os
from psycopg import sql
import psycopg

password = os.environ["RALAB_DB_PASSWORD"]
with psycopg.connect("dbname=postgres user=postgres host=/var/run/postgresql") as connection:
    connection.autocommit = True
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = 'ralab5'").fetchone()
    statement = "ALTER ROLE ralab5 PASSWORD {}" if exists else (
        "CREATE ROLE ralab5 LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
    )
    connection.execute(sql.SQL(statement).format(sql.Literal(password)))
    if connection.execute("SELECT 1 FROM pg_database WHERE datname = 'ralab5'").fetchone() is None:
        connection.execute("CREATE DATABASE ralab5 OWNER ralab5")
PY

export RALAB_DATABASE_URL="postgresql+psycopg://ralab5:${RALAB_DB_PASSWORD}@127.0.0.1:5432/ralab5"
cd "$release"
"$release/.venv/bin/alembic" upgrade head
"$release/.venv/bin/python" -m app.services.install_reference_seed
"$release/.venv/bin/python" - <<'PY'
import os
import psycopg

url = os.environ["RALAB_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
with psycopg.connect(url) as connection:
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
unset RALAB_DATABASE_URL
echo "Estrutura aplicada. Nenhuma linha operacional foi copiada."
