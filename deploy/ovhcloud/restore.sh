#!/bin/sh
# Restaura uma cópia para uma base de verificação. Não substitui o serviço sem o segundo argumento.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"
backup=${2:-}
mode=${3:-check}
if [ -z "$backup" ] || [ ! -f "$backup/ralab5.dump" ] || [ ! -f "$backup/storage.tar" ]; then
  echo "Indique a pasta da cópia: restore.sh --confirm-future-install /var/lib/ralab5/backups/<data> [check|replace-service]" >&2
  exit 1
fi
sha256sum -c "$backup/SHA256SUMS"

if [ "$mode" = "check" ]; then
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ralab5_restore_check"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE ralab5_restore_check OWNER ralab5"
  sudo -u postgres pg_restore --dbname=ralab5_restore_check --no-owner "$backup/ralab5.dump"
  sudo -u postgres psql -d ralab5_restore_check -v ON_ERROR_STOP=1 -c "SELECT COUNT(*) FROM core.affaires_rst"
  check_dir=$(mktemp -d)
  tar -C "$check_dir" -xf "$backup/storage.tar"
  echo "Verificação concluída em ralab5_restore_check e $check_dir. A base ralab5 não foi substituída."
  exit 0
fi

if [ "$mode" != "replace-service" ]; then
  echo "Modo desconhecido." >&2
  exit 1
fi
systemctl stop ralab5.service
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'ralab5' AND pid <> pg_backend_pid()"
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ralab5"
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE ralab5 OWNER ralab5"
sudo -u postgres pg_restore --dbname=ralab5 --no-owner "$backup/ralab5.dump"
rm -rf /var/lib/ralab5/storage
tar -C /var/lib/ralab5 -xf "$backup/storage.tar"
chown -R ralab5:ralab5 /var/lib/ralab5/storage
install -m 600 "$backup/ralab5.env" /etc/ralab5/ralab5.env
if [ -f "$backup/ralab5.service" ]; then
  install -m 644 "$backup/ralab5.service" /etc/systemd/system/ralab5.service
  systemctl daemon-reload
fi
systemctl start ralab5.service
echo "Serviço restaurado a partir de $backup."
