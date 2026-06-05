# End-to-end smoke tests (uses project .venv)
# One-click: .\scripts\e2e.ps1
#
# Prerequisites (auto-handled where possible):
#   - .venv with pip install -e ".[dev]"
#   - Qdrant on localhost:6333 (script tries docker compose up -d qdrant)
#   - optional: DEEPSEEK_API_KEY in .env for chat/summarize LLM steps

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Import-DotEnv {
    param([string]$Path)
    if (-not (Test-Path $Path)) {
        return
    }
    Get-Content $Path | ForEach-Object {
        $line = $_.Trim()
        if ($line -eq "" -or $line.StartsWith("#")) {
            return
        }
        $eq = $line.IndexOf("=")
        if ($eq -lt 1) {
            return
        }
        $name = $line.Substring(0, $eq).Trim()
        $value = $line.Substring($eq + 1).Trim()
        if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        if ($name -and -not (Get-Item -Path "Env:$name" -ErrorAction SilentlyContinue)) {
            Set-Item -Path "Env:$name" -Value $value
        }
    }
}

function Test-QdrantReady {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:6333/readyz" -TimeoutSec 3 -UseBasicParsing
        return ($r.StatusCode -eq 200)
    } catch {
        return $false
    }
}

$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Missing .venv — run: python -m venv .venv && pip install -e `".[dev]`""
    exit 1
}

Import-DotEnv (Join-Path $Root ".env")

Write-Host "=== RAG E2E smoke ==="
Write-Host ""

Write-Host "[1/3] Qdrant ..."
if (Test-QdrantReady) {
    Write-Host "  OK — http://127.0.0.1:6333"
} else {
    Write-Host "  Not ready — starting docker compose up -d qdrant ..."
    docker compose up -d qdrant
    Start-Sleep -Seconds 4
    if (Test-QdrantReady) {
        Write-Host "  OK — Qdrant started"
    } else {
        Write-Host "  WARN — Qdrant still unreachable; tests fall back to :memory:"
    }
}

Write-Host ""
Write-Host "[2/3] DEEPSEEK_API_KEY ..."
if ($env:DEEPSEEK_API_KEY -and $env:DEEPSEEK_API_KEY.Trim() -ne "" -and $env:DEEPSEEK_API_KEY -ne "your_api_key_here") {
    Write-Host "  OK — chat & summarize LLM steps will run"
} else {
    Write-Host "  SKIP — set DEEPSEEK_API_KEY in .env for full chat/summarize coverage"
}

Write-Host ""
Write-Host "[3/3] pytest -m e2e ..."
& $py -m pytest backend/tests/test_e2e.py -m e2e -v --tb=short
$code = $LASTEXITCODE

Write-Host ""
if ($code -eq 0) {
    Write-Host "E2E finished successfully."
} else {
    Write-Host "E2E failed (exit $code)."
}
exit $code
