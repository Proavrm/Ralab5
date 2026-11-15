# Verifica o PostgreSQL da Beta e prepara o processo atual.
# A base de utilização normal é POSTGRES_DB (ralab5_beta).
# ralab5_beta_test não é aberta. Não cria bases nem importa dados.

$ErrorActionPreference = 'Stop'

function Import-BetaEnvFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    if (-not (Test-Path -LiteralPath $Path)) {
        return $false
    }

    foreach ($rawLine in Get-Content -LiteralPath $Path) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith('#')) {
            continue
        }
        $eq = $line.IndexOf('=')
        if ($eq -lt 1) {
            continue
        }
        $name = $line.Substring(0, $eq).Trim()
        $value = $line.Substring($eq + 1).Trim()
        if (
            ($value.StartsWith('"') -and $value.EndsWith('"')) -or
            ($value.StartsWith("'") -and $value.EndsWith("'"))
        ) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        Set-Item -Path "Env:$name" -Value $value
    }
    return $true
}

$betaScriptsDir = $PSScriptRoot
if (-not $betaScriptsDir -and $MyInvocation.MyCommand.Path) {
    $betaScriptsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}
$betaRoot = Split-Path -Parent $betaScriptsDir
$postgresEnv = Join-Path $betaRoot 'backend\current_fastapi\.env.postgres'
$pythonExe = Join-Path $betaRoot 'backend\current_fastapi\.venv\Scripts\python.exe'

if (-not (Import-BetaEnvFile -Path $postgresEnv)) {
    Write-Host "Falta backend\current_fastapi\.env.postgres. A Beta não foi iniciada e não passou para SQLite."
    exit 5
}

$expectedDb = [string]$env:POSTGRES_DB
$databaseUrl = [string]$env:RALAB_DATABASE_URL
if (-not $expectedDb -or -not $databaseUrl) {
    Write-Host "A configuração PostgreSQL não tem POSTGRES_DB ou RALAB_DATABASE_URL. A Beta não foi iniciada."
    exit 4
}

$urlName = ($databaseUrl -split '/')[-1]
$urlName = ($urlName -split '\?')[0]
if (
    $urlName -ne $expectedDb -or
    $expectedDb -eq 'ralab5_beta_test' -or
    $expectedDb.StartsWith('ralab5_beta_tmp_')
) {
    Write-Host "A configuração não aponta para a base persistente de utilização normal. ralab5_beta_test não é utilizada. A Beta não foi iniciada."
    exit 4
}

$env:RALAB_DB_ENGINE = 'postgres'
$env:RALAB_DB_PURPOSE = 'development'
$env:RALAB_ALLOW_DEV_DATABASE = '1'
Remove-Item Env:RALAB_ALLOW_PERSISTENT_TEST_DATABASE -ErrorAction SilentlyContinue

if (-not (Test-Path -LiteralPath $pythonExe)) {
    Write-Host "Falta o Python da Beta em backend\current_fastapi\.venv. A Beta não foi iniciada e não passou para SQLite."
    exit 5
}

$check = @'
import os
import sys
import psycopg

host = os.environ["POSTGRES_HOST"]
port = int(os.environ["POSTGRES_PORT"])
user = os.environ["POSTGRES_USER"]
password = os.environ["POSTGRES_PASSWORD"]
expected = os.environ["POSTGRES_DB"]

try:
    connection = psycopg.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname=expected,
        connect_timeout=5,
    )
except psycopg.OperationalError as exc:
    if exc.sqlstate == "3D000":
        print(
            f"A base {expected} não existe em {host}:{port}. "
            "A Beta não foi iniciada e não passou para SQLite."
        )
        sys.exit(2)
    print(
        f"O PostgreSQL não responde em {host}:{port}. "
        "A Beta não foi iniciada e não passou para SQLite."
    )
    sys.exit(1)

with connection:
    current = connection.execute("SELECT current_database()").fetchone()[0]
    schemas = connection.execute(
        """
        SELECT COUNT(*) FROM information_schema.schemata
        WHERE schema_name = ANY(ARRAY['core', 'security', 'qsse', 'reference'])
        """
    ).fetchone()[0]
    ready = connection.execute(
        """
        SELECT to_regclass('security.users') IS NOT NULL
           AND to_regclass('core.affaires_rst') IS NOT NULL
           AND to_regclass('core.demandes') IS NOT NULL
           AND to_regclass('core.campagnes') IS NOT NULL
           AND to_regclass('qsse.qsse_records') IS NOT NULL
           AND to_regclass('reference.reference_sync_state') IS NOT NULL
        """
    ).fetchone()[0]
    ready = bool(ready) and schemas == 4

if current != expected:
    print(f"A ligação abriu {current}. A base pedida é {expected}. A Beta não foi iniciada.")
    sys.exit(4)

if not ready:
    print(
        f"O PostgreSQL responde em {host}:{port}. "
        f"A base persistente de utilização normal é {expected}, mas não tem as tabelas da aplicação. "
        "O lançador não usa ralab5_beta_test, não cria outra base e não importa dados. "
        "A Beta não foi iniciada."
    )
    sys.exit(3)

print(f"PostgreSQL disponível em {host}:{port}. Base persistente: {current}.")
'@

$check | & $pythonExe -
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
