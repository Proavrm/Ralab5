param(
    [switch]$OpenBrowser,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'

$officiel = Join-Path $PSScriptRoot 'ralab5_officiel.ps1'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $officiel -Action Start
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Le terminal « RaLab5 Beta Officiel » porte les logs et survit à la fin de cette commande."
Write-Host "Le build frontend n'est pas lancé par ce démarrage."
if ($SkipBuild) {
    Write-Host "SkipBuild est désormais le comportement permanent du démarrage officiel."
}

if ($OpenBrowser) {
    Start-Process 'https://ralab5-test.ralaboratory.com/'
}
