#!/bin/sh
# Publica um commit novo sem mexer nos documentos persistentes.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"
commit=${2:-}
archive=${3:-}
if [ -z "$commit" ] || [ -z "$archive" ] || [ ! -f "$archive" ]; then
  echo "Uso: update-release.sh --confirm-future-install <commit> <arquivo.tar.gz>" >&2
  exit 1
fi

"$SCRIPT_DIR/backup.sh" --confirm-future-install
target=/opt/ralab5/releases/$commit
install -d -o ralab5 -g ralab5 "$target"
tar -C "$target" -xzf "$archive"
rm -rf "$target/storage"
ln -sfn /var/lib/ralab5/storage "$target/storage"
python3.12 -m venv "$target/backend/current_fastapi/.venv"
"$target/backend/current_fastapi/.venv/bin/pip" install --upgrade pip
"$target/backend/current_fastapi/.venv/bin/pip" install \
  -r "$target/backend/current_fastapi/requirements.txt" \
  -r "$target/backend/current_fastapi/requirements-postgres.txt"
( cd "$target/frontend/react" && npm ci && npm run build )
previous=$(readlink -f /opt/ralab5/current || true)
ln -sfn "$target" /opt/ralab5/current
set +e
(
  cd "$target/backend/current_fastapi"
  RALAB_DATABASE_URL=$("$target/backend/current_fastapi/.venv/bin/python" "$SCRIPT_DIR/lib/production_url.py")
  export RALAB_DATABASE_URL
  "$target/backend/current_fastapi/.venv/bin/alembic" upgrade heads
  "$target/backend/current_fastapi/.venv/bin/python" -m app.services.install_reference_seed
)
status=$?
set -e
if [ "$status" -ne 0 ]; then
  if [ -n "$previous" ]; then
    ln -sfn "$previous" /opt/ralab5/current
  fi
  echo "Alembic falhou. A ligação current voltou à versão anterior. Restaure a cópia se a estrutura tiver mudado." >&2
  exit "$status"
fi
systemctl restart ralab5.service
echo "Versão $commit em serviço. Confirme /api/status antes de aceitar a mudança."
