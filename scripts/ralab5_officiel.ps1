param(
    [ValidateSet('Status', 'Start', 'Stop', 'Restart', 'Build', 'Serve')]
    [string]$Action = 'Status',
    [switch]$Detached,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$betaPort = 8010
$publicHostname = 'ralab5-test.ralaboratory.com'
$windowTitle = 'RaLab5 Beta Officiel'
$taskName = 'RaLab5 Beta Officiel'
$expectedTunnel = '3aab5b60-636b-4442-9ac7-4cea0271cf9c'
$serviceConfig = 'C:\Windows\System32\config\systemprofile\.cloudflared\config.yml'
$runtimeDir = Join-Path $PSScriptRoot '.runtime'
$serverStateFile = Join-Path $runtimeDir 'server.json'
$lockStateFile = Join-Path $runtimeDir 'lock.json'
$frontendDir = Join-Path $repoRoot 'frontend\react'
$serverScript = Join-Path $PSScriptRoot 'start_ralab5_test.ps1'

function Write-Official([string]$Message) {
    Write-Host $Message
}

function Ensure-RuntimeDir {
    if (-not (Test-Path -LiteralPath $runtimeDir)) {
        New-Item -ItemType Directory -Path $runtimeDir | Out-Null
    }
}

function Get-BetaStatusText {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$betaPort/api/status" -TimeoutSec 3
        return [string]$response.Content
    }
    catch {
        return ''
    }
}

function Test-OfficialProxyStatus([string]$StatusText) {
    return [bool]($StatusText -match '0\.1\.0-beta' -and $StatusText -match '"auth_mode"\s*:\s*"proxy"')
}

function Get-ListenerOnOfficialPort {
    $listeners = @(Get-NetTCPConnection -LocalPort $betaPort -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count -eq 0) {
        return $null
    }
    return $listeners | Select-Object -First 1
}

function Get-ProcessById([int]$ProcessId) {
    if ($ProcessId -le 0) {
        return $null
    }
    return Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
}

function Get-OfficialServeProcess {
    return @(Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -and
        $_.CommandLine -match 'ralab5_officiel\.ps1' -and
        $_.CommandLine -match '-Action\s+Serve'
    })
}

function Read-ServerState {
    if (-not (Test-Path -LiteralPath $serverStateFile)) {
        return $null
    }
    try {
        return Get-Content -LiteralPath $serverStateFile -Raw | ConvertFrom-Json
    }
    catch {
        return $null
    }
}

function Save-ServerState {
    param([int]$ProcessId, [string]$LaunchMethod)
    Ensure-RuntimeDir
    $state = [ordered]@{
        pid = $ProcessId
        port = $betaPort
        mode = 'proxy'
        public_hostname = $publicHostname
        window_title = $windowTitle
        started_at = (Get-Date).ToString('o')
        launch_method = $LaunchMethod
    }
    $state | ConvertTo-Json | Set-Content -LiteralPath $serverStateFile -Encoding UTF8
}

function Assert-ExistingTunnel {
    if (-not (Test-Path -LiteralPath $serviceConfig)) {
        Write-Official "Configuration Cloudflared introuvable. Le serveur officiel n'a pas été démarré et le tunnel n'a pas été modifié."
        exit 2
    }

    $content = (Get-Content -LiteralPath $serviceConfig -Raw).TrimStart([char]0xFEFF)
    $tunnelMatch = [regex]::Match($content, '(?m)^\s*tunnel:\s*(\S+)')
    $hostMatch = [regex]::Match($content, '(?m)^\s*-?\s*hostname:\s*(\S+)')
    $serviceMatch = [regex]::Match($content, '(?m)^\s*service:\s*(\S+)')
    if (-not $tunnelMatch.Success -or -not $hostMatch.Success -or -not $serviceMatch.Success) {
        Write-Official "Configuration du tunnel incomplète. Le serveur officiel n'a pas été démarré."
        exit 1
    }

    $tunnel = $tunnelMatch.Groups[1].Value
    $hostname = $hostMatch.Groups[1].Value.Trim().ToLowerInvariant()
    $service = $serviceMatch.Groups[1].Value.Trim()
    if ($tunnel -ne $expectedTunnel -or $hostname -ne $publicHostname -or $service -ne "http://127.0.0.1:$betaPort") {
        Write-Official "Le tunnel existant ne pointe pas vers http://127.0.0.1:$betaPort pour $publicHostname. Aucune modification du tunnel."
        exit 1
    }

    $cloudflaredService = Get-Service -Name 'Cloudflared' -ErrorAction SilentlyContinue
    if (-not $cloudflaredService -or $cloudflaredService.Status -ne 'Running') {
        Write-Official "Le service Cloudflared n'est pas en cours d'exécution. Le serveur officiel n'a pas été démarré et aucun autre tunnel n'a été ouvert."
        exit 1
    }
}

function Assert-PostgresBeta {
    $postgresCheck = Join-Path $PSScriptRoot 'assert_postgres_beta.ps1'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $postgresCheck
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

function Enter-OfficialLock {
    param([string]$Operation)

    $script:OfficialMutex = New-Object System.Threading.Mutex($false, 'Local\RaLab5BetaEnv')
    $script:OfficialLockHeld = $false
    try {
        $script:OfficialLockHeld = $script:OfficialMutex.WaitOne(8000)
    }
    catch [System.Threading.AbandonedMutexException] {
        $script:OfficialLockHeld = $true
        Write-Official "Verrou officiel abandonné repris pour : $Operation"
    }
    if (-not $script:OfficialLockHeld) {
        $holder = ''
        if (Test-Path -LiteralPath $lockStateFile) {
            $holder = (Get-Content -LiteralPath $lockStateFile -Raw -ErrorAction SilentlyContinue)
        }
        Write-Official "Une opération officielle est déjà en cours. Opération refusée : $Operation"
        if ($holder) {
            Write-Official $holder.Trim()
        }
        exit 2
    }
    Ensure-RuntimeDir
    [ordered]@{
        operation = $Operation
        pid = $PID
        started_at = (Get-Date).ToString('o')
    } | ConvertTo-Json | Set-Content -LiteralPath $lockStateFile -Encoding UTF8
}

function Exit-OfficialLock {
    if ($script:OfficialLockHeld) {
        Remove-Item -LiteralPath $lockStateFile -Force -ErrorAction SilentlyContinue
        try {
            $script:OfficialMutex.ReleaseMutex() | Out-Null
        }
        catch {
        }
        $script:OfficialMutex.Dispose()
        $script:OfficialLockHeld = $false
    }
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) {
        return
    }
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$ProcessId" -ErrorAction SilentlyContinue)
    foreach ($child in $children) {
        Stop-ProcessTree -ProcessId ([int]$child.ProcessId)
    }
    Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
}

function Stop-OfficialServeProcess {
    $processes = @(Get-OfficialServeProcess)
    foreach ($proc in $processes) {
        $command = [string]$proc.CommandLine
        if ($command -notmatch 'ralab5_officiel\.ps1' -or $command -notmatch '-Action\s+Serve') {
            Write-Official "Processus $($proc.ProcessId) ignoré : ce n'est pas le terminal officiel."
            continue
        }
        Stop-ProcessTree -ProcessId ([int]$proc.ProcessId)
    }
    Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.State -eq 'Running') {
            Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        }
    }
}

function Test-BuildCurrent {
    $index = Join-Path $frontendDir 'dist\index.html'
    if (-not (Test-Path -LiteralPath $index)) {
        return $false
    }
    $stamp = (Get-Item -LiteralPath $index).LastWriteTimeUtc
    $targets = @(
        (Join-Path $frontendDir 'src'),
        (Join-Path $frontendDir 'index.html'),
        (Join-Path $frontendDir 'vite.config.js'),
        (Join-Path $frontendDir 'package.json'),
        (Join-Path $frontendDir 'package-lock.json')
    )
    foreach ($target in $targets) {
        if (-not (Test-Path -LiteralPath $target)) {
            continue
        }
        $item = Get-Item -LiteralPath $target
        if (-not $item.PSIsContainer) {
            if ($item.LastWriteTimeUtc -gt $stamp) {
                return $false
            }
            continue
        }
        $newer = Get-ChildItem -LiteralPath $target -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTimeUtc -gt $stamp } |
            Select-Object -First 1
        if ($newer) {
            return $false
        }
    }
    return $true
}

function Invoke-OfficialBuild {
    if ((Test-BuildCurrent) -and -not $Force) {
        Write-Official "Le build frontend servi est à jour. Compilation non relancée."
        return
    }

    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npm) {
        throw "npm est introuvable. Le dist servi n'a pas été modifié."
    }

    $dist = Join-Path $frontendDir 'dist'
    $next = Join-Path $frontendDir 'dist.next'
    $prev = Join-Path $frontendDir 'dist.prev'
    if (Test-Path -LiteralPath $next) {
        Remove-Item -LiteralPath $next -Recurse -Force
    }

    Push-Location $frontendDir
    try {
        & $npm.Source run build -- --outDir dist.next --emptyOutDir
        if ($LASTEXITCODE -ne 0) {
            throw "Compilation échouée. Le dernier dist servi est conservé."
        }
    }
    catch {
        if (Test-Path -LiteralPath $next) {
            Remove-Item -LiteralPath $next -Recurse -Force -ErrorAction SilentlyContinue
        }
        throw
    }
    finally {
        Pop-Location
    }

    if (-not (Test-Path -LiteralPath (Join-Path $next 'index.html'))) {
        if (Test-Path -LiteralPath $next) {
            Remove-Item -LiteralPath $next -Recurse -Force -ErrorAction SilentlyContinue
        }
        throw "Build incomplet. Le dernier dist servi est conservé."
    }

    if (Test-Path -LiteralPath $prev) {
        Remove-Item -LiteralPath $prev -Recurse -Force
    }
    $movedCurrent = $false
    try {
        if (Test-Path -LiteralPath $dist) {
            Move-Item -LiteralPath $dist -Destination $prev
            $movedCurrent = $true
        }
        Move-Item -LiteralPath $next -Destination $dist
    }
    catch {
        if ($movedCurrent -and (Test-Path -LiteralPath $prev) -and -not (Test-Path -LiteralPath $dist)) {
            Move-Item -LiteralPath $prev -Destination $dist
        }
        throw "Le remplacement de dist a échoué. Le dernier build fonctionnel reste servi."
    }
    Write-Official "Build frontend publié dans frontend\react\dist."
}

function Get-ServeCommandLine {
    $powershellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $scriptPath = Join-Path $PSScriptRoot 'ralab5_officiel.ps1'
    return "`"$powershellExe`" -NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Action Serve -Detached"
}

function Start-OfficialByScheduledTask {
    $powershellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $scriptPath = Join-Path $PSScriptRoot 'ralab5_officiel.ps1'
    $argument = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -Action Serve -Detached"
    $action = New-ScheduledTaskAction -Execute $powershellExe -Argument $argument -WorkingDirectory $repoRoot
    $principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
    $trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddYears(5))
    Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Settings $settings -Trigger $trigger -Force | Out-Null
    Start-ScheduledTask -TaskName $taskName
    return 'scheduled-task'
}

function Start-OfficialByBreakaway {
    if (-not ('Ralab5.OfficialDetach' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
namespace Ralab5 {
    public static class OfficialDetach {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct StartupInfo {
            public int cb;
            public string lpReserved;
            public string lpDesktop;
            public string lpTitle;
            public int dwX;
            public int dwY;
            public int dwXSize;
            public int dwYSize;
            public int dwXCountChars;
            public int dwYCountChars;
            public int dwFillAttribute;
            public int dwFlags;
            public short wShowWindow;
            public short cbReserved2;
            public IntPtr lpReserved2;
            public IntPtr hStdInput;
            public IntPtr hStdOutput;
            public IntPtr hStdError;
        }
        [StructLayout(LayoutKind.Sequential)]
        public struct ProcessInfo {
            public IntPtr hProcess;
            public IntPtr hThread;
            public int dwProcessId;
            public int dwThreadId;
        }
        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern bool CreateProcess(string app, string command, IntPtr processAttributes, IntPtr threadAttributes, bool inherit, uint flags, IntPtr environment, string directory, ref StartupInfo startup, out ProcessInfo process);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool CloseHandle(IntPtr handle);
        public static int Start(string command, string directory, string title) {
            var startup = new StartupInfo();
            startup.cb = Marshal.SizeOf(typeof(StartupInfo));
            startup.lpTitle = title;
            uint flags = 0x00000010 | 0x00000200 | 0x01000000;
            ProcessInfo process;
            if (!CreateProcess(null, command, IntPtr.Zero, IntPtr.Zero, false, flags, IntPtr.Zero, directory, ref startup, out process)) {
                throw new Win32Exception(Marshal.GetLastWin32Error());
            }
            CloseHandle(process.hProcess);
            CloseHandle(process.hThread);
            return process.dwProcessId;
        }
    }
}
'@
    }
    $command = Get-ServeCommandLine
    [Ralab5.OfficialDetach]::Start($command, $repoRoot, $windowTitle) | Out-Null
    return 'breakaway'
}

function Wait-OfficialServeProcess {
    $deadline = (Get-Date).AddSeconds(25)
    do {
        $found = @(Get-OfficialServeProcess)
        if ($found.Count -gt 0) {
            return $found[0]
        }
        Start-Sleep -Milliseconds 400
    } while ((Get-Date) -lt $deadline)
    return $null
}

function Wait-OfficialReady {
    param($ServeProcess)
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        $status = Get-BetaStatusText
        if (Test-OfficialProxyStatus $status) {
            return $status
        }
        $stillThere = Get-ProcessById -ProcessId ([int]$ServeProcess.ProcessId)
        if (-not $stillThere) {
            return ''
        }
        Start-Sleep -Seconds 1
    }
    return ''
}

function Start-OfficialServer {
    Assert-PostgresBeta
    Assert-ExistingTunnel

    $index = Join-Path $frontendDir 'dist\index.html'
    if (-not (Test-Path -LiteralPath $index)) {
        Write-Official "frontend\react\dist est absent. Lancer -Action Build. Le démarrage n'a pas lancé de compilation."
        exit 1
    }

    $status = Get-BetaStatusText
    if (Test-OfficialProxyStatus $status) {
        Write-Official "Le serveur officiel est déjà en service sur http://127.0.0.1:$betaPort."
        Write-Official $status
        return
    }
    $listener = Get-ListenerOnOfficialPort
    if ($listener) {
        Write-Official "Le port $betaPort est occupé par le processus $($listener.OwningProcess), qui n'est pas la Beta en mode proxy. Il n'a pas été arrêté."
        exit 1
    }

    Enter-OfficialLock -Operation 'start'
    try {
        $status = Get-BetaStatusText
        if (Test-OfficialProxyStatus $status) {
            Write-Official "Le serveur officiel est déjà en service sur http://127.0.0.1:$betaPort."
            Write-Official $status
            return
        }
        Stop-OfficialServeProcess
        Start-Sleep -Milliseconds 400

        $method = $null
        try {
            $method = Start-OfficialByScheduledTask
        }
        catch {
            Write-Official "Le planificateur de tâches n'a pas pu ouvrir le terminal officiel. Tentative hors du job Cursor."
            $method = Start-OfficialByBreakaway
        }

        $serve = Wait-OfficialServeProcess
        if (-not $serve) {
            throw "Le terminal « $windowTitle » n'est pas apparu."
        }
        Save-ServerState -ProcessId ([int]$serve.ProcessId) -LaunchMethod $method
        $ready = Wait-OfficialReady -ServeProcess $serve
        if (-not $ready) {
            throw "Le terminal « $windowTitle » est ouvert, mais l'API proxy n'est pas prête sur le port $betaPort."
        }
        $alive = Get-Process -Id ([int]$serve.ProcessId) -ErrorAction SilentlyContinue
        if (-not $alive) {
            throw "Le terminal officiel s'est arrêté pendant le démarrage."
        }
        Write-Official "Terminal officiel : $windowTitle (PID $($serve.ProcessId), $method)."
        Write-Official "Ce lanceur se termine. Le serveur continue dans ce terminal."
        Write-Official $ready
        Write-Official "Accès public : https://$publicHostname"
    }
    finally {
        Exit-OfficialLock
    }
}

function Stop-OfficialServer {
    Enter-OfficialLock -Operation 'stop'
    try {
        $before = @(Get-OfficialServeProcess)
        if ($before.Count -eq 0) {
            $listener = Get-ListenerOnOfficialPort
            if ($listener) {
                Write-Official "Aucun terminal officiel identifié. Le port $betaPort reste occupé par le processus $($listener.OwningProcess), qui n'a pas été arrêté."
                exit 1
            }
            Write-Official "Le serveur officiel est déjà arrêté."
            return
        }
        Stop-OfficialServeProcess
        Start-Sleep -Seconds 1
        $still = @(Get-OfficialServeProcess)
        if ($still.Count -gt 0) {
            throw "Le terminal officiel n'a pas pu être arrêté."
        }
        $listener = Get-ListenerOnOfficialPort
        if ($listener) {
            $owner = Get-ProcessById -ProcessId ([int]$listener.OwningProcess)
            $command = [string]$owner.CommandLine
            if ($command -match 'start_ralab5_test\.ps1' -or $command -match 'uvicorn') {
                Stop-ProcessTree -ProcessId ([int]$listener.OwningProcess)
                Start-Sleep -Seconds 1
                $listener = Get-ListenerOnOfficialPort
            }
        }
        if ($listener) {
            throw "Le port $betaPort est encore occupé par le processus $($listener.OwningProcess)."
        }
        Remove-Item -LiteralPath $serverStateFile -Force -ErrorAction SilentlyContinue
        Write-Official "Serveur officiel arrêté. Le tunnel Cloudflare n'a pas été modifié."
    }
    finally {
        Exit-OfficialLock
    }
}

function Show-OfficialStatus {
    $status = Get-BetaStatusText
    $listener = Get-ListenerOnOfficialPort
    $serve = @(Get-OfficialServeProcess)
    $state = Read-ServerState
    $lockText = ''
    if (Test-Path -LiteralPath $lockStateFile) {
        $lockText = (Get-Content -LiteralPath $lockStateFile -Raw -ErrorAction SilentlyContinue)
    }

    Write-Official "Port $betaPort : $(if ($listener) { 'en écoute (PID ' + $listener.OwningProcess + ')' } else { 'libre' })"
    if ($status) {
        Write-Official "API : $status"
    }
    else {
        Write-Official "API : aucune réponse"
    }
    if ($serve.Count -gt 0) {
        $proc = $serve[0]
        $parent = Get-ProcessById -ProcessId ([int]$proc.ParentProcessId)
        $parentName = if ($parent) { $parent.Name } else { 'aucun' }
        Write-Official "Terminal « $windowTitle » : PID $($proc.ProcessId), parent $parentName ($($proc.ParentProcessId))."
    }
    else {
        Write-Official "Terminal « $windowTitle » : absent."
    }
    if ($state) {
        Write-Official "État enregistré : PID $($state.pid), méthode $($state.launch_method), démarré $($state.started_at)."
    }
    if ($lockText) {
        Write-Official "Verrou : $($lockText.Trim())"
    }
    if ($listener -and (Test-OfficialProxyStatus $status) -and $serve.Count -gt 0) {
        exit 0
    }
    exit 1
}

function Set-OfficialWindowTitle {
    if (-not ('Ralab5.OfficialWindow' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace Ralab5 {
    public static class OfficialWindow {
        public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
        [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc callback, IntPtr lParam);
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
        [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern bool SetWindowText(IntPtr hWnd, string text);
        public static void Title(int processId, string title) {
            EnumWindows((hWnd, lParam) => {
                uint owner = 0;
                GetWindowThreadProcessId(hWnd, out owner);
                if (owner == (uint)processId && IsWindowVisible(hWnd)) {
                    SetWindowText(hWnd, title);
                }
                return true;
            }, IntPtr.Zero);
        }
        public static void Keep(int processId, string title) {
            var thread = new System.Threading.Thread(() => {
                while (true) {
                    Title(processId, title);
                    System.Threading.Thread.Sleep(2000);
                }
            });
            thread.IsBackground = true;
            thread.Start();
        }
    }
}
'@
    }
    try {
        $Host.UI.RawUI.WindowTitle = $windowTitle
    }
    catch {
    }
    [Ralab5.OfficialWindow]::Title($PID, $windowTitle)
}

function Invoke-ServeWindow {
    if (-not $Detached) {
        Write-Official "Le mode Serve est interne au terminal officiel. Utiliser -Action Start."
        exit 1
    }
    Set-OfficialWindowTitle
    [Ralab5.OfficialWindow]::Keep($PID, $windowTitle)
    $env:RALAB_OFFICIAL_SERVE = '1'
    Save-ServerState -ProcessId $PID -LaunchMethod 'serve-window'
    Write-Official "Terminal $windowTitle. PID $PID. Indépendant des tâches Cursor."
    Write-Official "Les logs HTTP restent dans cette fenêtre."
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $serverScript -Proxy -PublicHostname $publicHostname -ListenHost 127.0.0.1 -SkipBuild
    Write-Official "Le processus serveur s'est arrêté (code $LASTEXITCODE). Cette fenêtre reste ouverte."
}

switch ($Action) {
    'Serve' { Invoke-ServeWindow }
    'Status' { Show-OfficialStatus }
    'Start' { Start-OfficialServer }
    'Stop' { Stop-OfficialServer }
    'Restart' {
        $serve = @(Get-OfficialServeProcess)
        $serverUp = Test-OfficialProxyStatus (Get-BetaStatusText)
        if ($serve.Count -gt 0 -or $serverUp) {
            Stop-OfficialServer
        }
        Start-OfficialServer
    }
    'Build' {
        Enter-OfficialLock -Operation 'build'
        try {
            Invoke-OfficialBuild
        }
        finally {
            Exit-OfficialLock
        }
    }
}
