#!/bin/sh
# Cópia local da base, dos documentos e da configuração. Não envia nada sozinha.
# A pasta fica no modo 700, dono ralab5. O postgres não a lê: o segredo permanece lá.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
dest=/var/lib/ralab5/backups/$stamp
dump_tmp=/tmp/ralab5-$stamp.dump
kept=0
cleanup() {
  if [ "$kept" != 1 ]; then
    rm -rf "$dest"
    rm -f "$dump_tmp"
    echo "A cópia falhou. A pasta incompleta foi removida." >&2
  fi
}
install -d -m 700 "$dest"
trap cleanup EXIT

if ! sudo -u postgres pg_dump --format=custom --file="$dump_tmp" ralab5; then
  echo "A exportação da base ralab5 falhou." >&2
  exit 1
fi
mv "$dump_tmp" "$dest/ralab5.dump"
chmod 600 "$dest/ralab5.dump"
if ! tar -C /var/lib/ralab5 -cf "$dest/storage.tar" storage; then
  echo "O arquivo dos documentos falhou." >&2
  exit 1
fi
install -m 600 /etc/ralab5/ralab5.env "$dest/ralab5.env"
if [ -f /etc/systemd/system/ralab5.service ]; then
  install -m 644 /etc/systemd/system/ralab5.service "$dest/ralab5.service"
fi
if ! sha256sum "$dest"/ralab5.dump "$dest"/storage.tar "$dest"/ralab5.env "$dest"/ralab5.service > "$dest/SHA256SUMS" 2>/dev/null; then
  if ! sha256sum "$dest"/ralab5.dump "$dest"/storage.tar "$dest"/ralab5.env > "$dest/SHA256SUMS"; then
    echo "Não foi possível calcular as somas da cópia." >&2
    exit 1
  fi
fi
chown -R ralab5:ralab5 "$dest"
chmod 700 "$dest"

if ! pg_restore --list "$dest/ralab5.dump" >/dev/null; then
  echo "O dump não ficou legível." >&2
  exit 1
fi
if ! tar -tf "$dest/storage.tar" >/dev/null; then
  echo "O arquivo de documentos não ficou legível." >&2
  exit 1
fi
if ! sha256sum -c "$dest/SHA256SUMS"; then
  echo "A soma da cópia não confere." >&2
  exit 1
fi
kept=1

if [ -n "${RALAB_BACKUP_OFFSITE:-}" ]; then
  if [ ! -d "$RALAB_BACKUP_OFFSITE" ]; then
    echo "RALAB_BACKUP_OFFSITE não é uma pasta local. A cópia em $dest foi conservada." >&2
    exit 1
  fi
  copy="$RALAB_BACKUP_OFFSITE/$stamp"
  mkdir -p "$copy"
  cp -a "$dest/." "$copy/"
  echo "Cópia também em $copy."
fi

find /var/lib/ralab5/backups -mindepth 1 -maxdepth 1 -type d -mtime +14 -exec rm -rf {} +
echo "Cópia local em $dest."
