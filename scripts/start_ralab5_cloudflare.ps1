param(
    [switch]$OpenBrowser,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$betaPort = 8010
$postgresCheck = Join-Path $PSScriptRoot 'assert_postgres_beta.ps1'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $postgresCheck
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
$serverLauncher = Join-Path $repoRoot 'launch_ralab5_test.cmd'
$tunnelLauncher = Join-Path $repoRoot 'scripts\start_cloudflared_ralab5.ps1'
$betaTunnelConfig = Join-Path $repoRoot 'scripts\cloudflared_beta.yml'

function Test-PortListening {
    param(
        [Parameter(Mandatory = $true)]
        [int]$Port
    )

    try {
        return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -First 1)
    }
    catch {
        return $false
    }
}

function Test-BetaApi {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$betaPort/api/status" -TimeoutSec 3
        return $response.Content -match '0\.1\.0-beta'
    }
    catch {
        return $false
    }
}

function Start-BrowserWhenReady {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Url
    )

    $escapedUrl = $Url.Replace("'", "''")
    $probeScript = @"
`$targetUrl = '$escapedUrl'
for (`$attempt = 0; `$attempt -lt 60; `$attempt++) {
    try {
        Invoke-WebRequest -UseBasicParsing `$targetUrl | Out-Null
        Start-Process `$targetUrl
        exit 0
    }
    catch {
        Start-Sleep -Milliseconds 500
    }
}
Start-Process `$targetUrl
"@

    Start-Process -FilePath 'powershell.exe' -ArgumentList @(
        '-NoProfile',
        '-WindowStyle', 'Hidden',
        '-Command',
        $probeScript
    ) | Out-Null
}

if (Test-PortListening -Port $betaPort) {
    if (-not (Test-BetaApi)) {
        Write-Error "A porta $betaPort está ocupada por um processo que não é a API RaLab5 Beta. Nada foi iniciado."
        exit 1
    }
    Write-Host "A API Beta já escuta em http://127.0.0.1:$betaPort."
}
else {
    $command = "`"$serverLauncher`""
    if ($SkipBuild) {
        $command += ' -SkipBuild'
    }
    Write-Host "A iniciar a API Beta em http://127.0.0.1:$betaPort."
    Write-Host 'A porta 8000 da instalação original não é utilizada.'
    Start-Process -FilePath 'cmd.exe' -WorkingDirectory $repoRoot -ArgumentList @('/k', $command) | Out-Null
}

if (Get-Process cloudflared -ErrorAction SilentlyContinue | Select-Object -First 1) {
    Write-Warning 'Já existe um processo cloudflared. Foi deixado intacto: pode pertencer à instalação original.'
}
elseif (-not (Test-Path -LiteralPath $betaTunnelConfig)) {
    Write-Host 'Tunnel Cloudflare da Beta não configurado.'
    Write-Host 'Crie scripts\cloudflared_beta.yml a partir de scripts\cloudflared_beta.yml.example.'
    Write-Host 'A configuração em %USERPROFILE%\.cloudflared não é lida nem alterada.'
}
else {
    Write-Host 'A iniciar o tunnel definido só em scripts\cloudflared_beta.yml...'
    Start-Process -FilePath 'powershell.exe' -WorkingDirectory $repoRoot -ArgumentList @(
        '-NoExit',
        '-ExecutionPolicy', 'Bypass',
        '-File', "`"$tunnelLauncher`""
    ) | Out-Null
}

$localUrl = "http://127.0.0.1:$betaPort"
Write-Host ''
Write-Host 'RaLab5 Beta.'
Write-Host "URL local: $localUrl"

if ($OpenBrowser) {
    Start-BrowserWhenReady -Url $localUrl
}

Write-Host ''
Write-Host 'Este lançador não escreve nas bases nem no armazenamento da instalação original.'
Write-Host 'Use launch_ralab5_test.cmd para uso apenas local.'
