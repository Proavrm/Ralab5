"""Verifica o pacote sem ligar a bases, sem instalar pacotes e sem ler segredos."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED_ENV = (
    "RALAB_DB_ENGINE=postgres",
    "RALAB_DB_PURPOSE=production",
    "RALAB_PRODUCTION_DATABASE_URL=postgresql+psycopg://ralab5:CHANGE_ME@127.0.0.1:5432/ralab5",
    "RALAB_AUTH_MODE=proxy",
    "RALAB_REQUIRE_PROXY_IDENTITY=1",
    "RALAB_PROXY_AUTH_HEADERS=Cf-Access-Authenticated-User-Email",
    "RALAB_ACCESS_TEAM=CHANGE_ME_CLOUDFLARE_TEAM",
    "RALAB_ACCESS_AUD=CHANGE_ME_ACCESS_AUD",
    "RALAB_NORMES_DEPOT=/var/lib/ralab5/storage/qualite/normes-depot",
    "RALAB_STORAGE_ROOT=/var/lib/ralab5/storage",
    "RALAB_AFFAIRES_ROOT=/var/lib/ralab5/storage/affaires",
    "RALAB_DEMANDES_ROOT=/var/lib/ralab5/storage/demandes",
)
FORBIDDEN_ENV = (
    "RALAB_ALLOW_DEV_DATABASE",
    "RALAB_TEST_DATABASE_URL",
    "RALAB_DATABASE_URL=",
    "ralab5_beta",
    "passwordless",
)
SCRIPTS = (
    "install-dependencies.sh",
    "layout-storage.sh",
    "init-postgres.sh",
    "backup.sh",
    "restore.sh",
    "update-release.sh",
    "verify.sh",
    "seed-reference.sh",
    "vps-acceptance.sh",
)


def main() -> None:
    env = (ROOT / "ralab5.env.example").read_text(encoding="utf-8")
    for item in REQUIRED_ENV:
        if item not in env:
            raise SystemExit(f"Falta no exemplo de ambiente: {item}")
    for item in FORBIDDEN_ENV:
        if item in env:
            raise SystemExit(f"O exemplo de ambiente contém um valor recusado: {item}")
    if "CHANGE_ME" not in env:
        raise SystemExit("O exemplo de ambiente perdeu os marcadores.")

    service = (ROOT / "ralab5.service").read_text(encoding="utf-8")
    for item in ("User=ralab5", "127.0.0.1", "--port 8010", "EnvironmentFile=/etc/ralab5/ralab5.env"):
        if item not in service:
            raise SystemExit(f"A unidade systemd não contém {item}")

    attributes = (ROOT.parents[1] / ".gitattributes").read_text(encoding="utf-8")
    if "deploy/ovhcloud/*.sh text eol=lf" not in attributes:
        raise SystemExit("Falta a regra LF dos scripts em .gitattributes.")
    for name in (*SCRIPTS, "lib/guard.sh"):
        text = (ROOT / name).read_text(encoding="utf-8")
        if "\r" in text:
            raise SystemExit(f"{name} contém finais de linha Windows.")
        if name == "lib/guard.sh":
            continue
        if "confirm_future_install" not in text or "lib/guard.sh" not in text:
            raise SystemExit(f"{name} não está protegido pela confirmação futura.")
    guard = (ROOT / "lib" / "guard.sh").read_text(encoding="utf-8")
    for item in ("Linux", "ralab5_beta", "RALAB_ALLOW_DEV_DATABASE", "production"):
        if item not in guard:
            raise SystemExit(f"A proteção comum não menciona {item}")
    backup = (ROOT / "backup.sh").read_text(encoding="utf-8")
    restore = (ROOT / "restore.sh").read_text(encoding="utf-8")
    for item in ("pg_dump --format=custom", "storage.tar", "ralab5.env", "sha256sum -c", "RALAB_BACKUP_OFFSITE"):
        if item not in backup:
            raise SystemExit(f"backup.sh não contém {item}")
    for item in (
        "ralab5_restore_check",
        "replace-service",
        "core.affaires_rst",
        "mktemp /tmp/ralab5-restore.XXXXXX",
        "chmod 600",
        "chown postgres:postgres",
        "--exit-on-error",
        "A base ralab5 não foi alterada.",
    ):
        if item not in restore:
            raise SystemExit(f"restore.sh não contém {item}")
    if "chmod 755" in restore or "o+r" in restore:
        raise SystemExit("restore.sh abre a cópia a outros utilizadores.")
    if "xlrd>=" not in (ROOT.parents[1] / "backend" / "current_fastapi" / "requirements.txt").read_text(encoding="utf-8"):
        raise SystemExit("xlrd não está declarado em requirements.txt")
    print("package_ok")


if __name__ == "__main__":
    main()
