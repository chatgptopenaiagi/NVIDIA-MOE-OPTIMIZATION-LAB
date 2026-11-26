#requires -Version 7.0
[CmdletBinding()]param([switch]$InstallRuntime,[string]$Config)
. "$PSScriptRoot/scripts/Lab.ps1"
[IO.Directory]::CreateDirectory($DataDir)|Out-Null
try{$python=Get-LabPython}catch{
    if(!(Get-Command winget -EA SilentlyContinue)){throw 'Install Python 3.11+ and rerun INSTALL.ps1. Windows Package Manager was unavailable.'}
    & winget install --id Python.Python.3.13 --exact --scope user --accept-package-agreements --accept-source-agreements
    if($LASTEXITCODE){throw 'Python installation failed'}
    $installed=Join-Path $env:LOCALAPPDATA 'Programs/Python/Python313/python.exe'
    $python=if(Test-Path $installed){$installed}else{Get-LabPython}
}
& $python -c 'import requests,psutil,win32job,win32pdh,jsonschema' 2>$null
if($LASTEXITCODE){
    $venv=Join-Path $DataDir venv
    if(!(Test-Path "$venv/Scripts/python.exe")){& $python -m venv $venv;if($LASTEXITCODE){throw 'Could not create a project-local venv'}}
    & "$venv/Scripts/python.exe" -m pip install -r (Join-Path $ProjectRoot 'requirements.txt')
    if($LASTEXITCODE){throw 'Dependency installation failed'}
}
& "$PSScriptRoot/DISCOVER.ps1" -Config $Config
$inventory=Get-Content (Join-Path $DataDir 'inventory.json') -Raw|ConvertFrom-Json
if($InstallRuntime -or !$inventory.engines.Count){
    $a=@('install-runtime');if($Config){$a+=@('--config',$Config)}
    Invoke-Engine $a
    & "$PSScriptRoot/DISCOVER.ps1" -Config $Config
}
Write-Host 'Installation checked. Review .lab/inventory.json, then run BENCHMARK.ps1.'
