#!/bin/sh
# Cópia local da base, dos documentos e da configuração. Não envia nada sozinha.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

stamp=$(date -u +%Y%m%dT%H%M%SZ)
dest=/var/lib/ralab5/backups/$stamp
install -d -m 700 "$dest"

sudo -u postgres pg_dump --format=custom --file="/tmp/ralab5-$stamp.dump" ralab5
mv "/tmp/ralab5-$stamp.dump" "$dest/ralab5.dump"
chmod 600 "$dest/ralab5.dump"
tar -C /var/lib/ralab5 -cf "$dest/storage.tar" storage
install -m 600 /etc/ralab5/ralab5.env "$dest/ralab5.env"
if [ -f /etc/systemd/system/ralab5.service ]; then
  install -m 644 /etc/systemd/system/ralab5.service "$dest/ralab5.service"
fi
sha256sum "$dest"/ralab5.dump "$dest"/storage.tar "$dest"/ralab5.env "$dest"/ralab5.service > "$dest/SHA256SUMS" 2>/dev/null || \
  sha256sum "$dest"/ralab5.dump "$dest"/storage.tar "$dest"/ralab5.env > "$dest/SHA256SUMS"
chown -R ralab5:ralab5 "$dest"
chmod 700 "$dest"

pg_restore --list "$dest/ralab5.dump" >/dev/null
tar -tf "$dest/storage.tar" >/dev/null
sha256sum -c "$dest/SHA256SUMS"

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
