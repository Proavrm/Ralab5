# Prepara o PostgreSQL 16 da RaLab5 Beta sem privilégios de administrador.
# Não cria um serviço Windows e não altera outras aplicações.
# O registo do serviço fica em scripts\register_postgres_beta_service.ps1.
$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$zip = Join-Path $env:TEMP 'postgresql-16.15-5-windows-x64-binaries.zip'
$installRoot = Join-Path $env:LOCALAPPDATA 'RaLab5-Beta\pgsql-16'
$bin = Join-Path $installRoot 'pgsql\bin'
$data = Join-Path $env:LOCALAPPDATA 'RaLab5-Beta\postgres\data'
$envFile = Join-Path $repoRoot 'backend\current_fastapi\.env.postgres'
$originalRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot '..\RaLab5')).TrimEnd('\')

function Assert-NotOriginal {
    param([string]$Path)
    $full = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    $underOriginal = $full.Equals($originalRoot, [StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($originalRoot + '\', [StringComparison]::OrdinalIgnoreCase)
    if ($underOriginal) {
        throw "Recusa um caminho da instalação original: $full"
    }
}

Assert-NotOriginal $installRoot
Assert-NotOriginal $data
Assert-NotOriginal $envFile

if (-not (Test-Path $bin)) {
    if (-not (Test-Path $zip)) {
        throw "Falta o arquivo $zip"
    }
    New-Item -ItemType Directory -Force -Path $installRoot | Out-Null
    Expand-Archive -LiteralPath $zip -DestinationPath $installRoot -Force
}

$initdb = Join-Path $bin 'initdb.exe'
$pgCtl = Join-Path $bin 'pg_ctl.exe'
$psql = Join-Path $bin 'psql.exe'
$postgres = Join-Path $bin 'postgres.exe'
foreach ($tool in @($initdb, $pgCtl, $psql, $postgres)) {
    if (-not (Test-Path $tool)) {
        throw "Ferramenta em falta: $tool"
    }
}

function New-HexSecret {
    $bytes = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

$superPassword = $null
$appPassword = $null
if (Test-Path -LiteralPath $envFile) {
    foreach ($rawLine in Get-Content -LiteralPath $envFile) {
        if ($rawLine -match '^\s*POSTGRES_SUPER_PASSWORD=(.*)$') { $superPassword = $Matches[1].Trim() }
        if ($rawLine -match '^\s*POSTGRES_PASSWORD=(.*)$') { $appPassword = $Matches[1].Trim() }
    }
}
if ([string]::IsNullOrWhiteSpace($superPassword)) { $superPassword = New-HexSecret }
if ([string]::IsNullOrWhiteSpace($appPassword)) { $appPassword = New-HexSecret }

if (-not (Test-Path (Join-Path $data 'PG_VERSION'))) {
    New-Item -ItemType Directory -Force -Path (Split-Path $data) | Out-Null
    $pwFile = Join-Path $env:TEMP 'ralab5-beta-pg-super.pw'
    try {
        Set-Content -LiteralPath $pwFile -Value $superPassword -NoNewline -Encoding ascii
        & $initdb -D $data -U postgres -E UTF8 --locale=C --auth-local=scram-sha-256 --auth-host=scram-sha-256 --pwfile=$pwFile
        if ($LASTEXITCODE -ne 0) { throw "initdb falhou com código $LASTEXITCODE" }
    }
    finally {
        Remove-Item -LiteralPath $pwFile -Force -ErrorAction SilentlyContinue
    }
}

$conf = Join-Path $data 'postgresql.conf'
$marker = '# RaLab5 Beta loopback'
if (-not (Select-String -LiteralPath $conf -Pattern ([regex]::Escape($marker)) -Quiet)) {
    @(
        '',
        $marker,
        "listen_addresses = '127.0.0.1'",
        'port = 54329'
    ) | Add-Content -LiteralPath $conf -Encoding ascii
}

@'
# RaLab5 Beta — apenas loopback. Sem acesso de rede.
local all all scram-sha-256
host all all 127.0.0.1/32 scram-sha-256
host all all ::1/128 scram-sha-256
'@ | Set-Content -LiteralPath (Join-Path $data 'pg_hba.conf') -Encoding ascii

$ready = & (Join-Path $bin 'pg_isready.exe') -h 127.0.0.1 -p 54329
if ($LASTEXITCODE -ne 0) {
    & $pgCtl -D $data -l (Join-Path $data 'server.log') -o "-c listen_addresses=127.0.0.1 -c port=54329" start
    if ($LASTEXITCODE -ne 0) { throw "pg_ctl start falhou com código $LASTEXITCODE" }
    $started = $false
    for ($i = 0; $i -lt 30; $i++) {
        & (Join-Path $bin 'pg_isready.exe') -h 127.0.0.1 -p 54329 | Out-Null
        if ($LASTEXITCODE -eq 0) { $started = $true; break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $started) { throw 'O PostgreSQL não ficou pronto em 127.0.0.1:54329.' }
}

$env:PGPASSWORD = $superPassword
$sql = @"
DO `$`$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ralab5_beta') THEN
        CREATE ROLE ralab5_beta LOGIN PASSWORD '$appPassword' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END
`$`$;
SELECT 'CREATE DATABASE ralab5_beta OWNER ralab5_beta'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'ralab5_beta')\gexec
SELECT 'CREATE DATABASE ralab5_beta_test OWNER ralab5_beta'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'ralab5_beta_test')\gexec
REVOKE ALL ON DATABASE ralab5_beta FROM PUBLIC;
REVOKE ALL ON DATABASE ralab5_beta_test FROM PUBLIC;
GRANT CONNECT, TEMP ON DATABASE ralab5_beta TO ralab5_beta;
GRANT CONNECT, TEMP ON DATABASE ralab5_beta_test TO ralab5_beta;
"@
$sql | & $psql -h 127.0.0.1 -p 54329 -U postgres -d postgres -v ON_ERROR_STOP=1 -f -
if ($LASTEXITCODE -ne 0) { throw "A criação das bases falhou com código $LASTEXITCODE" }
Remove-Item Env:PGPASSWORD

@(
    '# Credenciais locais da RaLab5 Beta. Fora do Git. Não copiar para a instalação original.'
    'POSTGRES_SUPERUSER=postgres'
    "POSTGRES_SUPER_PASSWORD=$superPassword"
    'POSTGRES_USER=ralab5_beta'
    "POSTGRES_PASSWORD=$appPassword"
    'POSTGRES_HOST=127.0.0.1'
    'POSTGRES_PORT=54329'
    'POSTGRES_DB=ralab5_beta'
    'POSTGRES_TEST_DB=ralab5_beta_test'
    "POSTGRES_BIN=$bin"
    "POSTGRES_DATA=$data"
    "RALAB_DATABASE_URL=postgresql+psycopg://ralab5_beta:${appPassword}@127.0.0.1:54329/ralab5_beta"
    "RALAB_TEST_DATABASE_URL=postgresql+psycopg://ralab5_beta:${appPassword}@127.0.0.1:54329/ralab5_beta_test"
) | Set-Content -LiteralPath $envFile -Encoding ascii

Write-Host 'POSTGRES_READY'
Write-Host "BIN=$bin"
Write-Host "DATA=$data"
& (Join-Path $bin 'postgres.exe') -V
