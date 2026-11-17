#!/bin/sh
# Confirma escuta local, autenticação proxy e ligação do armazenamento.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

if ! ss -ltnp | awk '
  /:8010/ && $4 !~ /^127\.0\.0\.1:8010$/ { bad = 1 }
  /:5432/ && $4 !~ /^127\.0\.0\.1:5432$/ { bad = 1 }
  END { exit bad }
'; then
  echo "A API ou o PostgreSQL não escuta apenas em 127.0.0.1." >&2
  exit 1
fi
python3 - <<'PY'
import json
import urllib.request
with urllib.request.urlopen("http://127.0.0.1:8010/api/status", timeout=5) as response:
    body = json.load(response)
assert body.get("status") == "ok", body
assert body.get("frontend_built") is True, body
assert body.get("auth_mode") == "proxy", body
print("status_ok")
PY
if ! mode=$(stat -c %a /etc/ralab5/ralab5.env); then
  echo "Não foi possível ler o modo de /etc/ralab5/ralab5.env." >&2
  exit 1
fi
if [ "$mode" != "600" ]; then
  echo "O ficheiro de ambiente tem de estar no modo 600." >&2
  exit 1
fi
for key in RALAB_DB_PURPOSE=production RALAB_AUTH_MODE=proxy RALAB_REQUIRE_PROXY_IDENTITY=1; do
  if ! grep -q "^${key}$" /etc/ralab5/ralab5.env; then
    echo "Falta ${key} no ficheiro de ambiente." >&2
    exit 1
  fi
done
if grep -q '^RALAB_ALLOW_DEV_DATABASE=' /etc/ralab5/ralab5.env; then
  echo "RALAB_ALLOW_DEV_DATABASE não pode estar no serviço." >&2
  exit 1
fi
if ! link=$(readlink -f /opt/ralab5/current/storage); then
  echo "Não foi possível ler a ligação de armazenamento." >&2
  exit 1
fi
if [ "$link" != "/var/lib/ralab5/storage" ]; then
  echo "O armazenamento da versão não aponta para /var/lib/ralab5/storage." >&2
  exit 1
fi
echo "Verificação local do VPS concluída. O túnel público ainda não faz parte deste passo."
