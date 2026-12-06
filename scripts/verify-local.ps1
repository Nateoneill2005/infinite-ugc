# Verify local API is Drama Studio (not another process on the same port)
param(
    [int]$ApiPort = 5055
)

$ErrorActionPreference = "Stop"
$healthUrl = "http://127.0.0.1:$ApiPort/api/health"

try {
    $r = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 10
} catch {
    Write-Host "FAIL: Could not reach $healthUrl" -ForegroundColor Red
    Write-Host "Start API: `$env:PORT=$ApiPort; python server.py" -ForegroundColor Yellow
    exit 1
}

if (-not $r.music) {
    Write-Host "FAIL: Wrong server on port $ApiPort (minimal health only). Use drama_studio server.py." -ForegroundColor Red
    exit 1
}

$gemini = $r.llm.gemini
$clone = $null
if ($r.PSObject.Properties.Name -contains "features") {
    $clone = $r.features.clone_reel
}
Write-Host "OK  status=$($r.status) gemini=$gemini clone_reel=$clone" -ForegroundColor Green
if (-not $gemini) {
    Write-Host "WARN: Set GEMINI_API_KEY in .env for Clone Reel" -ForegroundColor Yellow
}
exit 0
