param(
    [string]$Domain = 'beta.local',
    [switch]$RotateJwtSecret
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $repoRoot '.env'

function New-HexSecret {
    param(
        [int]$ByteCount = 48
    )

    $bytes = New-Object byte[] $ByteCount
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    }
    finally {
        $rng.Dispose()
    }

    return -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

function Read-EnvMap {
    param([string]$Path)

    $map = [ordered]@{}
    $lines = @()
    if (Test-Path -LiteralPath $Path) {
        $lines = @(Get-Content -LiteralPath $Path)
    }
    foreach ($rawLine in $lines) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith('#')) {
            continue
        }
        $eq = $line.IndexOf('=')
        if ($eq -lt 1) {
            continue
        }
        $map[$line.Substring(0, $eq).Trim()] = $line.Substring($eq + 1).Trim()
    }
    return @{ Map = $map; Lines = $lines }
}

function Write-EnvMap {
    param(
        $ExistingLines,
        $Map
    )

    $written = New-Object System.Collections.Generic.HashSet[string]
    $output = New-Object System.Collections.Generic.List[string]
    foreach ($rawLine in $ExistingLines) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith('#')) {
            $output.Add($rawLine)
            continue
        }
        $eq = $line.IndexOf('=')
        if ($eq -lt 1) {
            $output.Add($rawLine)
            continue
        }
        $name = $line.Substring(0, $eq).Trim()
        if ($Map.Contains($name)) {
            $output.Add("$name=$($Map[$name])")
            [void]$written.Add($name)
        }
        else {
            $output.Add($rawLine)
        }
    }
    foreach ($name in $Map.Keys) {
        if (-not $written.Contains($name)) {
            $output.Add("$name=$($Map[$name])")
        }
    }
    Set-Content -LiteralPath $envPath -Value $output -Encoding utf8
}

if ([string]::IsNullOrWhiteSpace($Domain)) {
    throw 'Domain must not be empty.'
}

$normalizedDomain = $Domain.Trim().ToLowerInvariant()
$allowedHosts = @($normalizedDomain, '127.0.0.1', 'localhost') -join ','
$allowedOrigins = @(
    "https://$normalizedDomain",
    'http://127.0.0.1:8010',
    'http://localhost:8010',
    'http://127.0.0.1:5174',
    'http://localhost:5174'
) -join ','

$current = Read-EnvMap -Path $envPath
$map = $current.Map
$existingJwtSecret = ''
if ($map.Contains('RALAB_JWT_SECRET')) {
    $existingJwtSecret = $map['RALAB_JWT_SECRET'].Trim('"').Trim("'")
}
$secretStatus = 'kept existing secret'
$jwtSecret = $existingJwtSecret
if ($RotateJwtSecret -or [string]::IsNullOrWhiteSpace($existingJwtSecret)) {
    $jwtSecret = New-HexSecret
    $secretStatus = 'generated new secret'
}

$map['RALAB_ENV'] = 'beta'
$map['RALAB_APP_VERSION'] = '0.1.0-beta.1'
$map['RALAB_AUTH_MODE'] = 'proxy'
$map['RALAB_JWT_SECRET'] = $jwtSecret
$map['RALAB_ALLOWED_HOSTS'] = $allowedHosts
$map['RALAB_ALLOWED_ORIGINS'] = $allowedOrigins
$map['RALAB5_DB_PATH'] = 'data/ralab5.db'
$map['RALAB5_QSSE_DB_PATH'] = 'data/qsse.db'
$map['RALAB_DOSSIER_MODE'] = 'pending'
Write-EnvMap -ExistingLines $current.Lines -Map $map

Write-Host 'Autenticação proxy gravada apenas no .env desta Beta.'
Write-Host 'Nenhuma variável de utilizador ou de sistema do Windows foi alterada.'
Write-Host "  RALAB_AUTH_MODE=proxy"
Write-Host "  RALAB_ALLOWED_HOSTS=$allowedHosts"
Write-Host "  RALAB_ALLOWED_ORIGINS=$allowedOrigins"
Write-Host "  RALAB_JWT_SECRET=<hidden> ($secretStatus)"
Write-Host '  RALAB_DOSSIER_MODE=pending'
Write-Host 'Reinicie o lançador da Beta para carregar este ficheiro no processo.'
