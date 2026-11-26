[CmdletBinding()]param([string]$Config)
. "$PSScriptRoot/scripts/Lab.ps1"
Run-Exclusive {
    & "$PSScriptRoot/DISCOVER.ps1" -Config $Config
    $a=@('optimize');if($Config){$a+=@('--config',$Config)}
    Invoke-Engine $a
}
