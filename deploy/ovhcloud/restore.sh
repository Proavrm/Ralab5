#!/bin/sh
# O modo check restaura para ralab5_restore_check. Só replace-service substitui a base ralab5.
# O postgres não lê a pasta da cópia. Recebe um ficheiro temporário, modo 600, apagado no fim.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"
backup=${2:-}
mode=${3:-check}
dump_copy=

remove_dump_copy() {
  if [ -n "$dump_copy" ]; then
    rm -f "$dump_copy"
    dump_copy=
  fi
}
trap remove_dump_copy EXIT

if [ -z "$backup" ] || [ ! -d "$backup" ]; then
  echo "Indique a pasta da cópia: restore.sh --confirm-future-install /var/lib/ralab5/backups/<data> [check|replace-service]" >&2
  exit 1
fi
if [ ! -f "$backup/ralab5.dump" ] || [ ! -f "$backup/storage.tar" ] || [ ! -f "$backup/SHA256SUMS" ]; then
  echo "A pasta da cópia está incompleta. Nada foi restaurado." >&2
  exit 1
fi
case "$mode" in
  check|replace-service) ;;
  *)
    echo "Modo desconhecido: use check ou replace-service. Nada foi restaurado." >&2
    exit 1
    ;;
esac
if ! sha256sum -c "$backup/SHA256SUMS"; then
  echo "A soma da cópia não confere. Nada foi restaurado." >&2
  exit 1
fi

restore_dump_into() {
  target=$1
  case "$target" in
    ralab5_restore_check|ralab5) ;;
    *)
      echo "Destino de restauro recusado." >&2
      return 1
      ;;
  esac
  dump_copy=$(mktemp /tmp/ralab5-restore.XXXXXX)
  chmod 600 "$dump_copy"
  cp -- "$backup/ralab5.dump" "$dump_copy"
  if ! chown postgres:postgres "$dump_copy"; then
    remove_dump_copy
    echo "Não foi possível entregar o dump só ao utilizador postgres." >&2
    return 1
  fi
  if ! sudo -u postgres pg_restore --exit-on-error --no-owner --dbname="$target" "$dump_copy"; then
    remove_dump_copy
    echo "O restauro para $target falhou." >&2
    return 1
  fi
  remove_dump_copy
}

if [ "$mode" = "check" ]; then
  if ! sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ralab5_restore_check"; then
    echo "Não foi possível preparar ralab5_restore_check. A base ralab5 não foi alterada." >&2
    exit 1
  fi
  if ! sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE ralab5_restore_check OWNER ralab5"; then
    echo "Não foi possível criar ralab5_restore_check. A base ralab5 não foi alterada." >&2
    exit 1
  fi
  if ! restore_dump_into ralab5_restore_check; then
    sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ralab5_restore_check" >/dev/null 2>&1 || true
    echo "A verificação falhou. A base ralab5 não foi alterada." >&2
    exit 1
  fi
  if ! sudo -u postgres psql -d ralab5_restore_check -v ON_ERROR_STOP=1 -c "SELECT COUNT(*) FROM core.affaires_rst"; then
    echo "A base de verificação não ficou legível. A base ralab5 não foi alterada." >&2
    exit 1
  fi
  check_dir=$(mktemp -d /tmp/ralab5-storage-check.XXXXXX)
  if ! tar -C "$check_dir" -xf "$backup/storage.tar"; then
    echo "O arquivo de documentos não abriu. A base ralab5 não foi alterada." >&2
    exit 1
  fi
  echo "Verificação concluída em ralab5_restore_check e $check_dir. A base ralab5 não foi substituída."
  exit 0
fi

if ! systemctl stop ralab5.service; then
  echo "O serviço não parou. A base ralab5 não foi substituída." >&2
  exit 1
fi
if ! sudo -u postgres psql -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'ralab5' AND pid <> pg_backend_pid()"; then
  echo "Não foi possível libertar as ligações da base ralab5." >&2
  exit 1
fi
if ! sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ralab5"; then
  echo "Não foi possível recriar a base ralab5. O serviço está parado." >&2
  exit 1
fi
if ! sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE ralab5 OWNER ralab5"; then
  echo "A base ralab5 foi removida e não voltou a ser criada." >&2
  exit 1
fi
if ! restore_dump_into ralab5; then
  echo "O restauro do serviço falhou depois de a base ralab5 ter sido recriada." >&2
  exit 1
fi
rm -rf /var/lib/ralab5/storage
if ! tar -C /var/lib/ralab5 -xf "$backup/storage.tar"; then
  echo "A base foi restaurada, mas o arquivo de documentos falhou." >&2
  exit 1
fi
chown -R ralab5:ralab5 /var/lib/ralab5/storage
install -m 600 "$backup/ralab5.env" /etc/ralab5/ralab5.env
if [ -f "$backup/ralab5.service" ]; then
  install -m 644 "$backup/ralab5.service" /etc/systemd/system/ralab5.service
  systemctl daemon-reload
fi
if ! systemctl start ralab5.service; then
  echo "Os ficheiros foram restaurados, mas o serviço não arrancou." >&2
  exit 1
fi
echo "Serviço restaurado a partir de $backup."
