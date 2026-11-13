#!/bin/sh
# Lista de verificação para correr no VPS depois da instalação. Não instala nada.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

"$SCRIPT_DIR/verify.sh" --confirm-future-install
sudo -u postgres psql -d ralab5 -v ON_ERROR_STOP=1 -c "SELECT current_database()"
sudo -u postgres psql -d ralab5 -v ON_ERROR_STOP=1 -c "SELECT COUNT(*) FROM security.users"
sudo -u postgres psql -d ralab5 -v ON_ERROR_STOP=1 -c "SELECT COUNT(*) FROM security.employment_levels"
sudo -u postgres psql -d ralab5 -v ON_ERROR_STOP=1 -c "SELECT COUNT(*) FROM core.affaires_rst"
echo "Aceitação do serviço concluída. Para ensaiar uma cópia sem substituir o serviço:"
echo "restore.sh --confirm-future-install /var/lib/ralab5/backups/<data> check"
