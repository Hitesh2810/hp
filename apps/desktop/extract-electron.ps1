param(
  [Parameter(Mandatory = $true)]
  [string]$Archive,
  [Parameter(Mandatory = $true)]
  [string]$Destination
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Archive -PathType Leaf)) {
  throw "Electron archive not found: $Archive"
}

New-Item -ItemType Directory -Path $Destination -Force | Out-Null
Expand-Archive -LiteralPath $Archive -DestinationPath $Destination -Force
