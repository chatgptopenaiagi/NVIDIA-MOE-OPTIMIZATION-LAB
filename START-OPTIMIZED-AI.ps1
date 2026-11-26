[CmdletBinding()]param([ValidateSet('selected','baseline')][string]$Profile='selected',[int]$Port,[switch]$ValidateOnly,[string]$Config)
. "$PSScriptRoot/scripts/Lab.ps1"
& "$PSScriptRoot/scripts/Discover-Environment.ps1" -HardwareOnly
$a=@('launch','--profile',$Profile)
if($Port){$a+=@('--port',"$Port")};if($Config){$a+=@('--config',$Config)};if($ValidateOnly){$a+='--validate-only'}
Invoke-Engine $a
