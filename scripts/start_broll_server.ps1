# Start the optional B-roll Express sidecar (Node + Prisma + FFmpeg).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BrollRoot = Join-Path $Root "broll_server"

if (-not (Test-Path $BrollRoot)) {
    Write-Error "B-roll server not found at: $BrollRoot"
}

$env:PORT = if ($env:BROLL_SERVER_PORT) { $env:BROLL_SERVER_PORT } else { "3001" }
Set-Location $BrollRoot

if (-not (Test-Path "node_modules")) {
    Write-Host "Installing B-roll server dependencies..."
    npm install
}

Write-Host "Starting B-roll server on port $env:PORT ..."
node dist/index.js
