# Development helpers — always use project .venv
param(
    [Parameter(Position = 0)]
    [ValidateSet("install", "lint", "typecheck", "test", "run", "qdrant")]
    [string]$Command = "test"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPip = Join-Path $Root ".venv\Scripts\pip.exe"

if (-not (Test-Path $VenvPython)) {
    python -m venv .venv
}

switch ($Command) {
    "install" {
        & $VenvPip install -e ".[dev,embedding]"
    }
    "lint" {
        & "$Root\.venv\Scripts\ruff.exe" check backend
        & "$Root\.venv\Scripts\ruff.exe" format --check backend
    }
    "typecheck" {
        Push-Location backend
        & $VenvPython -m mypy app
        Pop-Location
    }
    "test" {
        Push-Location backend
        & $VenvPython -m pytest tests --cov=app --cov-report=term-missing --cov-fail-under=90 -v
        Pop-Location
    }
    "run" {
        # Load repo-root .env into process env (cwd becomes backend/ for uvicorn)
        $dotenv = Join-Path $Root ".env"
        if (Test-Path $dotenv) {
            Get-Content $dotenv | ForEach-Object {
                $line = $_.Trim()
                if ($line -eq "" -or $line.StartsWith("#")) { return }
                $eq = $line.IndexOf("=")
                if ($eq -lt 1) { return }
                $name = $line.Substring(0, $eq).Trim()
                $value = $line.Substring($eq + 1).Trim()
                if (
                    ($value.StartsWith('"') -and $value.EndsWith('"')) -or
                    ($value.StartsWith("'") -and $value.EndsWith("'"))
                ) {
                    $value = $value.Substring(1, $value.Length - 2)
                }
                Set-Item -Path "Env:$name" -Value $value
            }
        }
        Push-Location backend
        & $VenvPython -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
        Pop-Location
    }
    "qdrant" {
        docker compose up -d qdrant
    }
}
