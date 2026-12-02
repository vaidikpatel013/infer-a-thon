param(
    [Parameter(Position=0)]
    [ValidateSet("up", "down", "test", "demo", "reset-demo", "eval")]
    [string]$Action = "demo"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }

switch ($Action) {
    "up" {
        $env:MUNIM_MODE = if ($env:MUNIM_MODE) { $env:MUNIM_MODE } else { "replay" }
        & $Py (Join-Path $RepoRoot "scripts\seed.py")
        & $Py (Join-Path $RepoRoot "scripts\run_demo.py")
    }
    "demo" {
        $env:MUNIM_MODE = "replay"
        & $Py (Join-Path $RepoRoot "scripts\seed.py")
        & $Py (Join-Path $RepoRoot "scripts\run_demo.py")
    }
    "down" {
        Get-Process -Name "uvicorn","node" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped Munim backend/frontend processes."
    }
    "test" {
        $env:MUNIM_MODE = "replay"
        & $Py -m pytest -q
    }
    "reset-demo" {
        $Db = Join-Path $RepoRoot "var\munim.db"
        if (Test-Path $Db) { Remove-Item $Db -Force }
        & $Py (Join-Path $RepoRoot "scripts\seed.py")
        Write-Host "Reset and re-seeded var/munim.db."
    }
    "eval" {
        $env:MUNIM_MODE = if ($env:MUNIM_MODE) { $env:MUNIM_MODE } else { "replay" }
        & $Py (Join-Path $RepoRoot "eval\run_eval.py") --mode $env:MUNIM_MODE
    }
}
