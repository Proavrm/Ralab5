"""Comportamento dos scripts de cópia, sem a base operacional e sem o VPS."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from psycopg import sql

REPO = Path(__file__).resolve().parents[3]
DEPLOY = REPO / "deploy" / "ovhcloud"
BASH = Path(r"C:\Program Files\Git\bin\bash.exe")
POSIX_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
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
    "lib/guard.sh",
)

DRIVER = r"""
import os
import re
import sys

role = sys.argv[1]
line = " ".join(sys.argv[2:])


def record(name):
    path = os.environ.get(name)
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


if role == "psql":
    record("RALAB_TEST_PSQL_LOG")
    if re.search(r"DROP DATABASE( IF EXISTS)? ralab5([^_A-Za-z0-9]|$)", line):
        sys.exit(99)
    if re.search(r"CREATE DATABASE ralab5([^_A-Za-z0-9]|$)", line):
        sys.exit(99)
    sys.exit(0)

if role == "pg_restore":
    record("RALAB_TEST_RESTORE_LOG")
    if os.environ.get("RALAB_TEST_FAIL_RESTORE") == "1":
        sys.exit(1)
    target = sys.argv[-1].replace("\\", "/")
    if target.endswith("ralab5.dump"):
        sys.exit(98)
    visible = target
    root = os.environ.get("RALAB_TEST_TMP_WIN", "")
    if target.startswith("/tmp/") and root:
        visible = os.path.join(root, target[len("/tmp/"):].replace("/", os.sep))
    if not os.path.isfile(visible):
        sys.exit(97)
    sys.exit(0)

if role == "chown":
    record("RALAB_TEST_CHOWN_LOG")
    if not line.startswith("postgres:postgres "):
        sys.exit(1)
    if sys.argv[-1].replace("\\", "/").endswith("ralab5.dump"):
        sys.exit(96)
    sys.exit(0)

if role == "systemctl":
    record("RALAB_TEST_SYSTEMCTL_LOG")
    sys.exit(0)

sys.exit(95)
"""


def bash_path(path: Path) -> str:
    text = path.resolve().as_posix()
    if len(text) > 2 and text[1] == ":":
        return f"/{text[0].lower()}{text[2:]}"
    return text


def run_bash(command: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    if not BASH.is_file():
        pytest.skip("Git Bash não está instalado")
    merged = os.environ.copy()
    if env:
        merged.update(env)
    if env is None or "PATH" not in env:
        merged["PATH"] = POSIX_PATH
    return subprocess.run(
        [str(BASH), "--noprofile", "--norc", *command],
        cwd=REPO,
        env=merged,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )


def test_linux_scripts_are_lf_and_executable():
    attributes = (REPO / ".gitattributes").read_text(encoding="utf-8")
    assert "deploy/ovhcloud/*.sh text eol=lf" in attributes
    listed = subprocess.check_output(["git", "ls-files", "-s"], cwd=REPO, text=True)
    modes = {}
    for line in listed.splitlines():
        mode, _, _, path = line.split(maxsplit=3)
        modes[path.replace("\\", "/")] = mode
    for name in SCRIPTS:
        path = DEPLOY / name
        assert b"\r" not in path.read_bytes(), name
        assert modes[f"deploy/ovhcloud/{name}"] == "100755"
        syntax = run_bash(["-n", bash_path(path)])
        assert syntax.returncode == 0, syntax.stderr


def _environment(tmp: Path, backup: Path, **extra: str) -> dict[str, str]:
    tmp.mkdir(parents=True, exist_ok=True)
    driver = tmp / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8", newline="\n")
    python = Path(sys.executable).as_posix()
    mocks = tmp / "mocks.sh"
    mocks.write_text(
        "\n".join(
            [
                "uname() { echo Linux; }",
                "sudo() { if [ \"$1\" = -u ]; then shift 2; fi; \"$@\"; }",
                f'psql() {{ "{python}" "{driver.as_posix()}" psql "$@"; }}',
                f'pg_restore() {{ "{python}" "{driver.as_posix()}" pg_restore "$@"; }}',
                f'chown() {{ "{python}" "{driver.as_posix()}" chown "$@"; }}',
                f'systemctl() {{ "{python}" "{driver.as_posix()}" systemctl "$@"; }}',
                "",
            ]
        ),
        encoding="utf-8",
        newline="\n",
    )
    env = os.environ.copy()
    for key in (
        "RALAB_ALLOW_DEV_DATABASE",
        "RALAB_DB_NAME",
        "RALAB_DATABASE_URL",
        "RALAB_PRODUCTION_DATABASE_URL",
        "RALAB_TEST_DATABASE_URL",
        "PGPASSWORD",
    ):
        env.pop(key, None)
    env.update(
        {
            "PATH": POSIX_PATH,
            "BASH_ENV": bash_path(mocks),
            "RALAB_DB_PURPOSE": "production",
            "RALAB_TEST_PYTHON": python,
            "RALAB_TEST_DRIVER": driver.as_posix(),
            "RALAB_TEST_BACKUP": backup.resolve().as_posix(),
            "RALAB_TEST_TMP_WIN": os.environ.get("TEMP", ""),
            "RALAB_TEST_PSQL_LOG": str(tmp / "psql.log"),
            "RALAB_TEST_RESTORE_LOG": str(tmp / "restore.log"),
            "RALAB_TEST_CHOWN_LOG": str(tmp / "chown.log"),
            "RALAB_TEST_SYSTEMCTL_LOG": str(tmp / "systemctl.log"),
            "LANG": "C.UTF-8",
        }
    )
    env.update(extra)
    return env


def _backup(tmp: Path) -> Path:
    backup = tmp / "backup"
    backup.mkdir(parents=True)
    (backup / "ralab5.dump").write_bytes(b"PGDMP-test")
    (backup / "documento.txt").write_text("documento", encoding="utf-8")
    archived = run_bash(
        [
            "-c",
            'tar -C "$1" -cf "$2/storage.tar" documento.txt',
            "bash",
            bash_path(backup),
            bash_path(backup),
        ]
    )
    assert archived.returncode == 0, archived.stderr
    (backup / "documento.txt").unlink()
    summed = run_bash(
        [
            "-c",
            'sha256sum "$1/ralab5.dump" "$1/storage.tar" > "$1/SHA256SUMS"',
            "bash",
            bash_path(backup),
        ]
    )
    assert summed.returncode == 0, summed.stderr
    return backup


def _restore(tmp: Path, backup: Path, args: list[str], **extra: str) -> subprocess.CompletedProcess[str]:
    env = _environment(tmp, backup, **extra)
    return subprocess.run(
        [str(BASH), "--noprofile", "--norc", bash_path(DEPLOY / "restore.sh"), *args],
        cwd=tmp,
        env=env,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )


def test_check_restores_a_private_copy_and_leaves_the_main_database(tmp_path: Path):
    backup = _backup(tmp_path)
    result = _restore(tmp_path, backup, ["--confirm-future-install", bash_path(backup), "check"])
    assert result.returncode == 0, result.stderr
    assert "A base ralab5 não foi substituída." in result.stdout
    psql = (tmp_path / "psql.log").read_text(encoding="utf-8")
    assert "DROP DATABASE IF EXISTS ralab5_restore_check" in psql
    assert "CREATE DATABASE ralab5_restore_check OWNER ralab5" in psql
    assert "core.affaires_rst" in psql
    assert "DROP DATABASE IF EXISTS ralab5;" not in psql
    restored = (tmp_path / "restore.log").read_text(encoding="utf-8")
    assert "--dbname=ralab5_restore_check" in restored
    assert "--dbname=ralab5 " not in restored
    dump_path = restored.split()[-1]
    assert "ralab5-restore." in dump_path
    assert not dump_path.replace("\\", "/").endswith("ralab5.dump")
    assert not Path(dump_path).exists()
    chown = (tmp_path / "chown.log").read_text(encoding="utf-8")
    assert chown.startswith("postgres:postgres ")
    assert "ralab5.dump" not in chown
    assert not (tmp_path / "systemctl.log").exists()
    assert (backup / "ralab5.dump").is_file()


def test_check_reports_errors_without_touching_the_main_database(tmp_path: Path):
    missing = _restore(tmp_path, tmp_path, ["--confirm-future-install", bash_path(tmp_path / "ausente")])
    assert missing.returncode == 1
    assert "Indique a pasta da cópia" in missing.stderr
    assert not (tmp_path / "psql.log").exists()

    incomplete = tmp_path / "incompleta"
    incomplete.mkdir()
    (incomplete / "ralab5.dump").write_bytes(b"PGDMP-test")
    partial = _restore(tmp_path / "partial", incomplete, ["--confirm-future-install", bash_path(incomplete), "check"])
    assert partial.returncode == 1
    assert "incompleta" in partial.stderr

    backup = _backup(tmp_path / "good")
    unknown = _restore(tmp_path / "mode", backup, ["--confirm-future-install", bash_path(backup), "outro"])
    assert unknown.returncode == 1
    assert "Modo desconhecido" in unknown.stderr
    assert not (tmp_path / "mode" / "psql.log").exists()

    sums = (backup / "SHA256SUMS").read_text(encoding="utf-8")
    (backup / "SHA256SUMS").write_text(sums.replace(sums[:8], "00000000"), encoding="utf-8", newline="\n")
    mismatch = _restore(tmp_path / "sum", backup, ["--confirm-future-install", bash_path(backup), "check"])
    assert mismatch.returncode == 1
    assert "não confere" in mismatch.stderr
    assert not (tmp_path / "sum" / "psql.log").exists()

    backup = _backup(tmp_path / "again")
    failed = _restore(
        tmp_path / "fail",
        backup,
        ["--confirm-future-install", bash_path(backup), "check"],
        RALAB_TEST_FAIL_RESTORE="1",
    )
    assert failed.returncode == 1
    assert "A base ralab5 não foi alterada." in failed.stderr
    restored = (tmp_path / "fail" / "restore.log").read_text(encoding="utf-8")
    failed_dump = restored.split()[-1]
    assert "ralab5-restore." in failed_dump
    assert not Path(failed_dump).exists()
    psql = (tmp_path / "fail" / "psql.log").read_text(encoding="utf-8")
    assert psql.count("DROP DATABASE IF EXISTS ralab5_restore_check") == 2
    assert "DROP DATABASE IF EXISTS ralab5;" not in psql


def test_restore_refuses_windows_and_local_beta_databases(tmp_path: Path):
    refused = run_bash([bash_path(DEPLOY / "restore.sh"), "--confirm-future-install", "/tmp/qualquer"])
    assert refused.returncode == 2
    assert "não corre no posto Windows" in refused.stderr

    no_flag = run_bash([bash_path(DEPLOY / "restore.sh")])
    assert no_flag.returncode == 2
    assert "Recusado" in no_flag.stderr

    backup = _backup(tmp_path)
    beta = _restore(
        tmp_path / "beta",
        backup,
        ["--confirm-future-install", bash_path(backup), "check"],
        RALAB_DB_NAME="ralab5_beta_tmp_restore_obs",
    )
    assert beta.returncode == 2
    assert "base local da Beta" in beta.stderr
    development = _restore(
        tmp_path / "dev",
        backup,
        ["--confirm-future-install", bash_path(backup), "check"],
        RALAB_ALLOW_DEV_DATABASE="1",
    )
    assert development.returncode == 2
    assert "RALAB_ALLOW_DEV_DATABASE" in development.stderr


def test_check_does_not_change_a_disposable_database(tmp_path: Path):
    from tests.postgres_isolation import _admin

    name = "ralab5_beta_tmp_restore_obs"
    with _admin("postgres") as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
            (name,),
        )
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        with _admin(name) as connection:
            connection.execute("CREATE TABLE marker (id integer)")
            connection.execute("INSERT INTO marker VALUES (7)")
            connection.commit()
        backup = _backup(tmp_path)
        result = _restore(tmp_path, backup, ["--confirm-future-install", bash_path(backup), "check"])
        assert result.returncode == 0, result.stderr
        with _admin(name) as connection:
            assert connection.execute("SELECT id FROM marker").fetchone()[0] == 7
        with _admin("postgres") as connection:
            assert connection.execute(
                "SELECT 1 FROM pg_database WHERE datname = 'ralab5_beta'"
            ).fetchone() == (1,)
    finally:
        with _admin("postgres") as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
                (name,),
            )
            connection.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))
