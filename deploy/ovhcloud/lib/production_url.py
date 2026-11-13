"""Lê a URL de produção sem a escrever no repositório."""
from pathlib import Path

values: dict[str, str] = {}
for line in Path("/etc/ralab5/ralab5.env").read_text(encoding="utf-8").splitlines():
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    values[key.strip()] = value.strip()
print(values["RALAB_PRODUCTION_DATABASE_URL"])
