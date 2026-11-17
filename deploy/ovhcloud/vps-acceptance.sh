#!/bin/sh
# Lista de verificação para correr no VPS depois da instalação. Não instala nada.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

"$SCRIPT_DIR/verify.sh" --confirm-future-install
query() {
  if ! sudo -u postgres psql -d ralab5 -v ON_ERROR_STOP=1 -c "$1"; then
    echo "Não foi possível ler a base ralab5." >&2
    exit 1
  fi
}
query "SELECT current_database()"
query "SELECT COUNT(*) FROM security.users"
query "SELECT COUNT(*) FROM security.employment_levels"
query "SELECT COUNT(*) FROM core.affaires_rst"
echo "Aceitação do serviço concluída. Para ensaiar uma cópia sem substituir o serviço:"
echo "restore.sh --confirm-future-install /var/lib/ralab5/backups/<data> check"
