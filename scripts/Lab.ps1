#requires -Version 7.0
$ErrorActionPreference='Stop'
$ProjectRoot=Split-Path $PSScriptRoot -Parent
$DataDir=Join-Path $ProjectRoot '.lab'
function Get-LabPython {
    $venv=Join-Path $DataDir 'venv/Scripts/python.exe'
    if(Test-Path $venv){return $venv}
    $candidates=@((Get-Command python -CommandType Application -EA SilentlyContinue | Select-Object -ExpandProperty Source))
    $py=Get-Command py -CommandType Application -EA SilentlyContinue | Select-Object -First 1
    if($py){$found=& $py.Source -3 -c 'import sys;print(sys.executable)' 2>$null;if($LASTEXITCODE -eq 0){$candidates+=@($found)}}
    foreach($candidate in $candidates){if(!$candidate -or $candidate -like '*Microsoft\WindowsApps\python.exe'){continue}
        & $candidate -c 'import sys;sys.exit(0 if sys.version_info >= (3,11) else 1)' 2>$null
        if($LASTEXITCODE -eq 0){return $candidate}
    }
    throw 'Python 3.11 or newer is required. Run INSTALL.ps1.'
}
function Invoke-Engine([string[]]$Arguments){
    & (Get-LabPython) -B (Join-Path $PSScriptRoot 'engine.py') @Arguments
    if($LASTEXITCODE){throw "Lab operation failed ($LASTEXITCODE). Inspect .lab for local evidence."}
}
function Run-Exclusive([scriptblock]$Script){
    [IO.Directory]::CreateDirectory($DataDir)|Out-Null
    try{$handle=[IO.File]::Open((Join-Path $DataDir 'measurement.lock'),'OpenOrCreate','ReadWrite','None')}catch{throw 'Another benchmark owns the measurement lock.'}
    try{& $Script}finally{$handle.Dispose()}
}
