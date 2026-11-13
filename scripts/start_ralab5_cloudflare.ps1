param(
    [switch]$OpenBrowser,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$betaPort = 8010
$publicHostname = 'ralab5-test.ralaboratory.com'
$expectedTunnel = '3aab5b60-636b-4442-9ac7-4cea0271cf9c'
$serviceConfig = 'C:\Windows\System32\config\systemprofile\.cloudflared\config.yml'
$serverScript = Join-Path $PSScriptRoot 'start_ralab5_test.ps1'
$ownedProcessIds = New-Object System.Collections.Generic.List[int]

function Test-BetaStatus {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$betaPort/api/status" -TimeoutSec 3
        return $response.Content
    }
    catch {
        return ''
    }
}

function Assert-ExistingTunnel {
    if (-not (Test-Path -LiteralPath $serviceConfig)) {
        Write-Host "Falta a configuração do serviço Cloudflared. A Beta não foi iniciada."
        exit 2
    }

    $content = (Get-Content -LiteralPath $serviceConfig -Raw).TrimStart([char]0xFEFF)
    $tunnelMatch = [regex]::Match($content, '(?m)^\s*tunnel:\s*(\S+)')
    $hostMatch = [regex]::Match($content, '(?m)^\s*-?\s*hostname:\s*(\S+)')
    $serviceMatch = [regex]::Match($content, '(?m)^\s*service:\s*(\S+)')
    if (-not $tunnelMatch.Success -or -not $hostMatch.Success -or -not $serviceMatch.Success) {
        Write-Host "A configuração do túnel está incompleta. A Beta não foi iniciada."
        exit 1
    }

    $tunnel = $tunnelMatch.Groups[1].Value
    $hostname = $hostMatch.Groups[1].Value.Trim().ToLowerInvariant()
    $service = $serviceMatch.Groups[1].Value.Trim()
    if ($tunnel -ne $expectedTunnel -or $hostname -ne $publicHostname -or $service -ne "http://127.0.0.1:$betaPort") {
        Write-Host "O túnel existente não aponta para http://127.0.0.1:$betaPort em ${publicHostname}. A Beta não foi iniciada."
        exit 1
    }

    $cloudflaredService = Get-Service -Name 'Cloudflared' -ErrorAction SilentlyContinue
    if (-not $cloudflaredService -or $cloudflaredService.Status -ne 'Running') {
        Write-Host "O serviço Cloudflared não está a correr. A Beta não foi iniciada e não foi aberto outro túnel."
        exit 1
    }
}

function Stop-ProcessTree {
    param([int]$ProcessId)

    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$ProcessId" -ErrorAction SilentlyContinue
    foreach ($child in $children) {
        Stop-ProcessTree -ProcessId $child.ProcessId
    }
    Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
}

function Stop-OwnedProcesses {
    foreach ($processId in @($ownedProcessIds)) {
        Stop-ProcessTree -ProcessId $processId
    }
}

if (-not ('Ralab5.ProcessJob' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace Ralab5 {
    public static class ProcessJob {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr CreateJobObject(IntPtr attributes, string name);
        [DllImport("kernel32.dll")]
        static extern bool SetInformationJobObject(IntPtr job, int infoClass, IntPtr info, uint length);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
        [DllImport("kernel32.dll")]
        static extern IntPtr OpenProcess(uint access, bool inherit, int processId);
        [StructLayout(LayoutKind.Sequential)]
        struct BasicLimit {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public long Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct IoCounters {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct ExtendedLimit {
            public BasicLimit Basic;
            public IoCounters Io;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }
        const int ExtendedLimitClass = 9;
        const uint KillOnJobClose = 0x2000;
        const uint ProcessAccess = 0x0100 | 0x0001;
        static IntPtr job;
        public static void Create() {
            job = CreateJobObject(IntPtr.Zero, null);
            var info = new ExtendedLimit();
            info.Basic.LimitFlags = KillOnJobClose;
            int size = Marshal.SizeOf(typeof(ExtendedLimit));
            IntPtr pointer = Marshal.AllocHGlobal(size);
            try {
                Marshal.StructureToPtr(info, pointer, false);
                SetInformationJobObject(job, ExtendedLimitClass, pointer, (uint)size);
            }
            finally {
                Marshal.FreeHGlobal(pointer);
            }
        }
        public static void Add(int processId) {
            IntPtr handle = OpenProcess(ProcessAccess, false, processId);
            AssignProcessToJobObject(job, handle);
        }
    }
}
'@
}

$postgresCheck = Join-Path $PSScriptRoot 'assert_postgres_beta.ps1'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $postgresCheck
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Assert-ExistingTunnel
[Ralab5.ProcessJob]::Create()

try {
    $status = Test-BetaStatus
    $startedApi = $false
    if ($status) {
        if ($status -notmatch '0\.1\.0-beta' -or $status -notmatch '"auth_mode"\s*:\s*"proxy"') {
            Write-Host "A porta $betaPort já está ocupada por um serviço que não é a Beta em modo proxy. O túnel não foi alterado."
            exit 1
        }
        Write-Host "A API Beta em modo proxy já escuta em http://127.0.0.1:$betaPort."
    }
    else {
        $apiArguments = @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$serverScript`"",
            '-Proxy', '-PublicHostname', $publicHostname, '-ListenHost', '127.0.0.1'
        )
        if ($SkipBuild) {
            $apiArguments += '-SkipBuild'
        }
        $api = Start-Process -FilePath 'powershell.exe' -WorkingDirectory $repoRoot -WindowStyle Normal -PassThru -ArgumentList $apiArguments
        $ownedProcessIds.Add($api.Id) | Out-Null
        [Ralab5.ProcessJob]::Add($api.Id)
        $startedApi = $true
        $ready = $false
        for ($attempt = 0; $attempt -lt 90; $attempt++) {
            $status = Test-BetaStatus
            if ($status -match '"auth_mode"\s*:\s*"proxy"' -and $status -match '0\.1\.0-beta') {
                $ready = $true
                break
            }
            if ($api.HasExited) {
                break
            }
            Start-Sleep -Seconds 1
        }
        if (-not $ready) {
            Write-Host "A API Beta não ficou pronta em modo proxy."
            exit 1
        }
    }

    Write-Host "Acesso remoto: https://$publicHostname"
    Write-Host "Destino local: http://127.0.0.1:$betaPort. PostgreSQL permanece em 127.0.0.1."
    Write-Host "O serviço Cloudflared já existente é reutilizado. Não foi aberto outro túnel."

    if ($OpenBrowser) {
        Start-Process "https://$publicHostname/"
    }

    if (-not $startedApi) {
        return
    }

    while (-not $api.HasExited) {
        Start-Sleep -Seconds 1
    }
}
finally {
    Stop-OwnedProcesses
}
