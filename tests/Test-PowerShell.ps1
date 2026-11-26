$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$files=@(Get-ChildItem $root -File -Filter '*.ps1')+@(Get-ChildItem "$root/scripts","$root/tests" -File -Filter '*.ps1' -Recurse)
foreach($file in $files){
    $errors=$null
    [System.Management.Automation.Language.Parser]::ParseFile($file.FullName,[ref]$null,[ref]$errors)|Out-Null
    if($errors){throw "$($file.Name) $errors"}
}
Write-Host "$($files.Count) PowerShell files parsed."
. "$root/scripts/Lab.ps1"
$DataDir = Join-Path ([IO.Path]::GetTempPath()) ("moe-lock-test-" + [guid]::NewGuid().ToString('N'))
try {
    Run-Exclusive {
        $rejected = $false
        try { Run-Exclusive { throw 'Second holder obtained the lock' } }
        catch { $rejected = $_.Exception.Message -like '*owns the measurement lock*' }
        if (!$rejected) { throw 'Concurrent measurement guard failed' }
    }
    Run-Exclusive { Write-Host 'Measurement lock released and reacquired.' }
}
finally {
    $lockPath = Join-Path $DataDir 'measurement.lock'
    if (Test-Path -LiteralPath $lockPath) { Remove-Item -LiteralPath $lockPath }
    if (Test-Path -LiteralPath $DataDir) { [IO.Directory]::Delete($DataDir) }
}
