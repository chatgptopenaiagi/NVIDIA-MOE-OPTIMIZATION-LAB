[CmdletBinding()]param([int]$Port,[string]$Config,[switch]$ValidateOnly)
& (Join-Path (Split-Path $PSScriptRoot) 'START-OPTIMIZED-AI.ps1') -Profile baseline @PSBoundParameters
