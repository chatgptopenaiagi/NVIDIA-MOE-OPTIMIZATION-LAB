[CmdletBinding()]param([string]$Config)
& "$PSScriptRoot/scripts/Discover-Environment.ps1" @PSBoundParameters
