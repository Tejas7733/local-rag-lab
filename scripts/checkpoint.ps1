# checkpoint.ps1 - run at session END or 40% context. Memory lives here + issue, not chat.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\checkpoint.ps1 -Issue 4 -Done "tuple fix" -Remains "conftest guard" -Next "fix conftest" [-ContextPct 62]
param(
  [Parameter(Mandatory=$true)][int]$Issue,
  [Parameter(Mandatory=$true)][string]$Done,
  [Parameter(Mandatory=$true)][string]$Remains,
  [Parameter(Mandatory=$true)][string]$Next,
  [int]$ContextPct = 0,
  [switch]$PostToIssue
)
$sha = git rev-parse --short HEAD
$branch = git branch --show-current
$body = @"
## Checkpoint $(Get-Date -Format 'yyyy-MM-dd HH:mm') branch=$branch sha=$sha context=$ContextPct%
- Done: $Done
- Remains: $Remains
- Next session: $Next
"@
# Local checkpoint (agent reads this first next session)
$body | Set-Content -Encoding utf8 .checkpoint.md
Write-Host $body
if ($PostToIssue) {
  # Needs gh authed as Tejas7733. Comment only, never merge/close.
  $body | gh issue comment $Issue --body-file -
  Write-Host "Posted to Issue #$Issue"
} else {
  Write-Host "Local only. Re-run with -PostToIssue to comment on Issue #$Issue"
}
