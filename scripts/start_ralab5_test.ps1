param(
    [int]$Port = 8010,
    [switch]$Reload,
    [switch]$SkipBuild,
    [string]$ListenHost = '127.0.0.1',
    [switch]$UseProxyHeaders,
    [string]$ForwardedAllowIps = '127.0.0.1',
    [switch]$OpenBrowser
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $repoRoot 'frontend\react'
$backendDir = Join-Path $repoRoot 'backend\current_fastapi'

function Import-BetaDotEnv {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    $names = New-Object System.Collections.Generic.List[string]
    if (-not (Test-Path -LiteralPath $Path)) {
        return $names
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
        $names.Add($name)
    }
    return $names
}

function Assert-BetaPath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    $full = [System.IO.Path]::GetFullPath($Path)
    $betaRoot = [System.IO.Path]::GetFullPath($repoRoot).TrimEnd('\')
    $originalRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot '..\RaLab5')).TrimEnd('\')
    $underBeta = $full.Equals($betaRoot, [StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($betaRoot + '\', [StringComparison]::OrdinalIgnoreCase)
    $underOriginal = $full.Equals($originalRoot, [StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($originalRoot + '\', [StringComparison]::OrdinalIgnoreCase)
    if ($underOriginal -or -not $underBeta) {
        throw "A Beta recusa um caminho fora da sua árvore: $full"
    }
}

# O .env desta árvore substitui variáveis herdadas do utilizador Windows.
# Os caminhos e o modo de dossiês são impostos a seguir, só neste processo.
$betaEnvNames = Import-BetaDotEnv -Path (Join-Path $repoRoot '.env')
$env:RALAB_ENV = 'beta'
$env:RALAB_APP_VERSION = '0.1.0-beta.1'
$env:RALAB5_DB_PATH = Join-Path $backendDir 'data\ralab5.db'
$env:RALAB5_QSSE_DB_PATH = Join-Path $backendDir 'data\qsse.db'
$env:RALAB_DOSSIER_MODE = 'pending'
Remove-Item Env:RALAB_AFFAIRES_ROOT -ErrorAction SilentlyContinue
Remove-Item Env:RALAB_DEMANDES_ROOT -ErrorAction SilentlyContinue
Remove-Item Env:RALAB4_DB_PATH -ErrorAction SilentlyContinue
Remove-Item Env:RALAB4_QSSE_DB_PATH -ErrorAction SilentlyContinue
if (-not $betaEnvNames.Contains('RALAB_AUTH_MODE') -or [string]::IsNullOrWhiteSpace($env:RALAB_AUTH_MODE)) {
    $env:RALAB_AUTH_MODE = 'passwordless'
}
Assert-BetaPath -Path $env:RALAB5_DB_PATH
Assert-BetaPath -Path $env:RALAB5_QSSE_DB_PATH
if ($env:RALAB5_METROLOGY_STORAGE) {
    Assert-BetaPath -Path $env:RALAB5_METROLOGY_STORAGE
}
$frontendDist = Join-Path $frontendDir 'dist\index.html'
$backendRequirements = Join-Path $backendDir 'requirements.txt'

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

$pythonCandidates = @(
    (Join-Path $backendDir '.venv\Scripts\python.exe'),
    (Join-Path $repoRoot 'Ralab5.venv\Scripts\python.exe')
)

$pythonExe = $pythonCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $pythonExe) {
    $bootstrapPython = $null
    $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    $systemPython = Get-Command python.exe -ErrorAction SilentlyContinue

    if ($pyLauncher) {
        $bootstrapPython = $pyLauncher.Source
    } elseif ($systemPython) {
        $bootstrapPython = $systemPython.Source
    }

    if (-not $bootstrapPython) {
        Write-Error 'Python is required to start RaLab5.'
        exit 1
    }

    $backendVenvDir = Join-Path $backendDir '.venv'
    Write-Host 'Creating backend virtual environment...'
    & $bootstrapPython -m venv $backendVenvDir
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    $pythonExe = Join-Path $backendVenvDir 'Scripts\python.exe'

    Write-Host 'Installing backend dependencies...'
    & $pythonExe -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    & $pythonExe -m pip install -r $backendRequirements
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

if (-not $SkipBuild) {
    $npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if ($npmCommand) {
        Push-Location $frontendDir
        try {
            if (-not (Test-Path 'node_modules')) {
                Write-Host 'Installing frontend dependencies from package-lock.json...'
                & $npmCommand.Source ci
                if ($LASTEXITCODE -ne 0) {
                    exit $LASTEXITCODE
                }
            }

            Write-Host 'Building frontend...'
            & $npmCommand.Source run build
            if ($LASTEXITCODE -ne 0) {
                exit $LASTEXITCODE
            }
        }
        finally {
            Pop-Location
        }
    } elseif (-not (Test-Path $frontendDist)) {
        Write-Error 'Frontend build is missing and npm is not available.'
        exit 1
    }
}

Push-Location $backendDir
try {
    $uvicornArgs = @('-m', 'uvicorn', 'api_main:app', '--host', $ListenHost, '--port', $Port)
    $browserUrl = "http://localhost:$Port"

    if ($Reload) {
        $uvicornArgs += '--reload'
    }
    if ($UseProxyHeaders) {
        $uvicornArgs += @('--proxy-headers', '--forwarded-allow-ips', $ForwardedAllowIps)
    }

    if ($ListenHost -eq '127.0.0.1' -or $ListenHost -eq 'localhost') {
        Write-Host "Starting RaLab5 behind a reverse proxy on http://$ListenHost`:$Port"
    }
    else {
        Write-Host "Starting RaLab5 on http://localhost:$Port"
        Write-Host "For another PC on the same network, use http://<this-pc-ip>:$Port"
    }

    if ($UseProxyHeaders) {
        Write-Host "Proxy headers enabled; trusted forwarders: $ForwardedAllowIps"
        if (-not $env:RALAB_AUTH_MODE) {
            $env:RALAB_AUTH_MODE = 'proxy'
        }
        if ($env:RALAB_AUTH_MODE -eq 'passwordless') {
            Write-Warning 'RALAB_AUTH_MODE=passwordless behind a reverse proxy is unsafe for internet exposure.'
        }
        Write-Host "Auth mode: $($env:RALAB_AUTH_MODE)"
    }

    if ($OpenBrowser) {
        Write-Host "Browser will open automatically on $browserUrl"
        Start-BrowserWhenReady -Url $browserUrl
    }

    & $pythonExe @uvicornArgs
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}