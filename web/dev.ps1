<#
Marine AI web platform — native Windows workflow (no make needed).

    .\web\dev.ps1 infra     # postgres, redis, S3 (RustFS), mailpit in docker
    .\web\dev.ps1 migrate   # alembic upgrade head
    .\web\dev.ps1 dev       # API + worker + frontend in three windows
    .\web\dev.ps1 seed      # demo@example.org / reefdemo2026 with a site and analyses
    .\web\dev.ps1 test      # backend pytest + reef_ai suite + frontend typecheck
    .\web\dev.ps1 e2e       # Playwright flow + screenshots (stack must be running)

Python comes from the repo's .venv (the TF/SurfPerch environment). Web deps:
    uv pip install -r web\backend\requirements.txt
Settings are read from web\.env (copy web\.env.example).
#>
param([Parameter(Position = 0)][ValidateSet("infra", "migrate", "dev", "seed", "test", "e2e", "snapshot")][string]$Target = "dev")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Backend = Join-Path $PSScriptRoot "backend"
$Frontend = Join-Path $PSScriptRoot "frontend"

switch ($Target) {
    "infra" {
        docker compose -f (Join-Path $PSScriptRoot "docker-compose.yml") up -d postgres redis s3 mailpit
    }
    "migrate" {
        Push-Location $Backend; try { & $Py -m alembic upgrade head } finally { Pop-Location }
    }
    "dev" {
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Backend'; & '$Py' -m uvicorn app.main:app --reload --port 8000"
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Backend'; & '$Py' -m celery -A app.worker.celery_app worker --pool=solo -l info"
        Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Frontend'; npm run dev"
        Write-Host "API http://localhost:8000/docs · app http://localhost:3000 · mail http://localhost:8025"
    }
    "seed" {
        & $Py (Join-Path $Backend "scripts\seed.py")
    }
    "snapshot" {
        # Regenerate derived assets from real audio (landing snippet, reference ranges, logo mark).
        & $Py (Join-Path $Backend "scripts\build_reference_ranges.py")
        & $Py (Join-Path $Backend "scripts\build_example_snapshot.py")
        & $Py (Join-Path $Backend "scripts\extract_logo_mark.py")
    }
    "test" {
        Push-Location $Backend; try { & $Py -m pytest -q } finally { Pop-Location }
        Push-Location $Root; try { & $Py -m pytest tests -q } finally { Pop-Location }
        Push-Location $Frontend; try { npx tsc --noEmit } finally { Pop-Location }
    }
    "e2e" {
        Push-Location $Frontend; try { npx playwright test } finally { Pop-Location }
    }
}
