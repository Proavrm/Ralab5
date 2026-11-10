# Regista o cluster já criado da RaLab5 Beta como serviço Windows.
# Exige uma consola elevada. Não altera outras instâncias nem a instalação original.
$ErrorActionPreference = 'Stop'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]$identity
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Esta operação exige uma consola PowerShell executada como administrador.'
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $repoRoot 'backend\current_fastapi\.env.postgres'
$values = @{}
foreach ($rawLine in Get-Content -LiteralPath $envFile) {
    if ($rawLine -match '^\s*#' -or $rawLine -notmatch '=') { continue }
    $eq = $rawLine.IndexOf('=')
    $values[$rawLine.Substring(0, $eq).Trim()] = $rawLine.Substring($eq + 1).Trim()
}

$data = $values['POSTGRES_DATA']
$bin = $values['POSTGRES_BIN']
$pgCtl = Join-Path $bin 'pg_ctl.exe'
$expected = [System.IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'RaLab5-Beta\postgres\data'))
$actual = [System.IO.Path]::GetFullPath($data)
if (-not $actual.Equals($expected, [StringComparison]::OrdinalIgnoreCase)) {
    throw "O diretório de dados não é o cluster da Beta: $actual"
}

& $pgCtl register -N 'ralab5-beta-pg16' -D $data -S auto
if ($LASTEXITCODE -ne 0) { throw "pg_ctl register falhou com código $LASTEXITCODE" }
Write-Host 'Serviço ralab5-beta-pg16 registado. O processo atual pode continuar até ao próximo arranque do Windows.'
