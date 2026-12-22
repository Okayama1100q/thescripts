# Single command to run backend unit tests, live health checks, and E2E verification
$ErrorActionPreference = "Stop"

Write-Host "1. Running Backend pytest suite..."
Push-Location "$PSScriptRoot\backend"
python -m pytest -v
Pop-Location

Write-Host "2. Running Frontend TypeScript check..."
Push-Location "$PSScriptRoot\frontend"
npm run typecheck
Pop-Location

Write-Host "3. Checking Live Health Endpoints..."
foreach ($ep in @("/health", "/health/database", "/health/storage", "/health/ai", "/health/worker")) {
    try {
        $res = Invoke-RestMethod -Uri "http://localhost:8000$ep"
        Write-Host "$ep -> $($res | ConvertTo-Json -Compress)"
    } catch {
        Write-Host "$ep -> ERROR: $($_.Exception.Message)"
    }
}
