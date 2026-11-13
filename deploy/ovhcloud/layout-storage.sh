#!/bin/sh
# Cria a árvore persistente e liga a versão em serviço a ela.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

root=/var/lib/ralab5/storage
install -d -o ralab5 -g ralab5 -m 750 \
  "$root" \
  "$root/documents" \
  "$root/documents/qsse" \
  "$root/documents/metrologie_sources" \
  "$root/affaires" \
  "$root/demandes" \
  "$root/plans" \
  "$root/qualite" \
  "$root/qualite/metrology" \
  "$root/qualite/normes-depot" \
  "$root/qualite/normes-import" \
  "$root/qsse/fnc" \
  "$root/references" \
  "$root/references/affaires" \
  "$root/references/etudes" \
  "$root/qsse" \
  "$root/feuilles_photos" \
  "$root/essais_photos" \
  "$root/exports" \
  "$root/templates" \
  /var/lib/ralab5/backups

release=/opt/ralab5/current
if [ ! -d "$release" ]; then
  echo "Falta /opt/ralab5/current. Coloque primeiro o commit em /opt/ralab5/releases." >&2
  exit 1
fi
if [ -e "$release/storage" ] && [ ! -L "$release/storage" ]; then
  echo "storage da versão não é uma ligação. Não foi substituída." >&2
  exit 1
fi
ln -sfn "$root" "$release/storage"
echo "Armazenamento persistente ligado a $release/storage"
