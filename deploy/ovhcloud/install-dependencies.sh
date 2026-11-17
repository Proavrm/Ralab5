#!/bin/sh
# Instala pacotes do futuro VPS. Não cria túnel nem transfere dados.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y \
  postgresql-16 \
  python3.12 \
  python3.12-venv \
  python3-pip \
  nodejs \
  npm \
  build-essential \
  gfortran \
  libopenblas-dev \
  ca-certificates \
  curl

if ! id ralab5 >/dev/null 2>&1; then
  useradd --system --create-home --home-dir /var/lib/ralab5 --shell /usr/sbin/nologin ralab5
fi
install -d -o ralab5 -g ralab5 -m 750 /opt/ralab5 /opt/ralab5/releases /var/lib/ralab5 /etc/ralab5
echo "Pacotes instalados. O cloudflared e o túnel ficam para uma autorização posterior."
