# Start Infinite UGC / Drama Studio for local sales demos (no login).
# Usage: powershell -ExecutionPolicy Bypass -File scripts\dev-local.ps1

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

Write-Host "Stopping anything on port 5055..."
Get-NetTCPConnection -LocalPort 5055 -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

Write-Host "Starting API on http://127.0.0.1:5055 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root'; python server.py"

Start-Sleep -Seconds 3

Write-Host "Starting frontend on http://localhost:5173 ..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host ""
Write-Host "Open http://localhost:5173 — auth is bypassed on localhost."
Write-Host "Dismiss onboarding once, or run in DevTools: localStorage.setItem('drama_onboarded','1')"
