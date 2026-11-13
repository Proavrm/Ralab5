#!/bin/sh
# Repete a semente de referenciais. Não apaga linhas existentes.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

release=/opt/ralab5/current/backend/current_fastapi
cd "$release"
RALAB_DATABASE_URL=$("$release/.venv/bin/python" "$SCRIPT_DIR/lib/production_url.py")
export RALAB_DATABASE_URL
"$release/.venv/bin/python" -m app.services.install_reference_seed
unset RALAB_DATABASE_URL
