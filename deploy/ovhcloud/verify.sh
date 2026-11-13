#!/bin/sh
# Confirma escuta local, autenticação proxy e ligação do armazenamento.
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
. "$SCRIPT_DIR/lib/guard.sh"
confirm_future_install "${1:-}"

ss -ltnp | awk '
  /:8010/ && $4 !~ /^127\.0\.0\.1:8010$/ { bad = 1 }
  /:5432/ && $4 !~ /^127\.0\.0\.1:5432$/ { bad = 1 }
  END { exit bad }
'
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
mode=$(stat -c %a /etc/ralab5/ralab5.env)
test "$mode" = "600"
grep -q '^RALAB_DB_PURPOSE=production$' /etc/ralab5/ralab5.env
grep -q '^RALAB_AUTH_MODE=proxy$' /etc/ralab5/ralab5.env
grep -q '^RALAB_REQUIRE_PROXY_IDENTITY=1$' /etc/ralab5/ralab5.env
if grep -q '^RALAB_ALLOW_DEV_DATABASE=' /etc/ralab5/ralab5.env; then
  echo "RALAB_ALLOW_DEV_DATABASE não pode estar no serviço." >&2
  exit 1
fi
link=$(readlink -f /opt/ralab5/current/storage)
test "$link" = "/var/lib/ralab5/storage"
echo "Verificação local do VPS concluída. O túnel público ainda não faz parte deste passo."
