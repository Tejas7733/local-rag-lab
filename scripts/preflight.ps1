# preflight.ps1 - run BEFORE every OpenCode session (repo root, ~1 min)
# Checks Strata/Docker/branch, runs tests+ruff with tail-30 diet,
# regenerates REPO_MAP.md, writes .checkpoint.md summary for the agent.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\preflight.ps1 [-TestPath apps/api/tests/test_dedupe.py]
param([string]$TestPath = "apps/api/tests/test_dedupe.py")
$ErrorActionPreference = "Continue"
$lines = @("# .checkpoint.md (preflight $(Get-Date -Format 'yyyy-MM-dd HH:mm'))")

# 1. Strata health (127.0.0.1:8080)
try {
  $r = Invoke-WebRequest -Uri "http://127.0.0.1:8080/health" -TimeoutSec 3 -UseBasicParsing -ErrorAction Stop
  $lines += "Strata: UP ($($r.StatusCode))"
} catch { $lines += "Strata: DOWN - start Ctrl+Alt+S, close Ollama/Brave first (RAM)" }

# 2. Docker DB
$docker = docker ps --format "{{.Names}} {{.Status}}" 2>$null | Select-String "postgres|pgvector"
$lines += if ($docker) { "Docker DB: UP ($docker)" } else { "Docker DB: DOWN - docker compose -f infra/local/docker-compose.yml up -d" }

# 3. Branch + dirty state (names only, no diff)
$lines += "Branch: $(git branch --show-current)"
$dirty = git status --porcelain
$lines += "Dirty files: $(if ($dirty) { ($dirty | Measure-Object).Count } else { 0 })"

# 4. Repo map (signatures only)
python scripts/repo_map.py | Out-Null
$lines += "REPO_MAP.md regenerated"

# 5. Tests + Ruff, tail-30 diet (full logs never reach the model)
$lines += "", "## pytest $TestPath (tail 30)"
$lines += (uv run pytest $TestPath -q --tb=short 2>&1 | Select-Object -Last 30)
$lines += "", "## ruff (tail 30)"
$lines += (uv run ruff check apps/api 2>&1 | Select-Object -Last 30)

# 6. CURRENT task only, not whole TASKS.md
$lines += "", "## CURRENT (from TASKS.md)"
$lines += (Select-String -Path TASKS.md -Pattern "^## CURRENT" -Context 0,8 |
           ForEach-Object { $_.Line; $_.Context.PostContext })

$lines | Set-Content -Encoding utf8 .checkpoint.md
Get-Content .checkpoint.md | Select-Object -First 12
Write-Host "`nDone. Start OpenCode, prompt: Read .checkpoint.md and REPO_MAP.md. Do CURRENT only."
