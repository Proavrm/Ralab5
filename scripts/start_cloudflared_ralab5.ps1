$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$config = Join-Path $repoRoot 'scripts\cloudflared_beta.yml'

if (-not (Test-Path -LiteralPath $config)) {
    Write-Error "Falta scripts\cloudflared_beta.yml. A configuração em $env:USERPROFILE\.cloudflared não é utilizada."
    exit 1
}

$content = Get-Content -LiteralPath $config -Raw
if ($content -match ':8000\b') {
    Write-Error 'scripts\cloudflared_beta.yml aponta para a porta 8000. A Beta recusa esse destino.'
    exit 1
}
if ($content -notmatch '127\.0\.0\.1:8010') {
    Write-Error 'scripts\cloudflared_beta.yml tem de encaminhar o serviço para http://127.0.0.1:8010.'
    exit 1
}

$cloudflared = Get-Command cloudflared.exe -ErrorAction SilentlyContinue
if (-not $cloudflared) {
    Write-Error 'cloudflared.exe não está no PATH.'
    exit 1
}

Write-Host 'Tunnel Cloudflare da Beta, apenas com scripts\cloudflared_beta.yml.'
& $cloudflared.Source tunnel --config $config run
