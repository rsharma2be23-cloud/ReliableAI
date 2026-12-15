[CmdletBinding()]
param(
    [switch]$ConfirmFreePlan,
    [switch]$AuthorizeFreeRun,
    [ValidateSet('full','qwen-diagnostic','oss-only')]
    [string]$Mode = 'full'
)

if (!$ConfirmFreePlan -or !$AuthorizeFreeRun) {
    throw 'Confirm this key belongs to a Groq Free organization and authorize the free run.'
}
if ([string]::IsNullOrWhiteSpace($env:RAI_EVAL_KEY_GROQ)) {
    throw 'RAI_EVAL_KEY_GROQ is absent from this PowerShell process.'
}
$archive = 'E:\ReliableAI-local\research-e1d7a6d-19-23\phase24b'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    . .\scripts\dev-storage.ps1
    & .\backend\.venv\Scripts\python.exe -m reliable_ai.evaluation.groq_free (Join-Path $archive 'free-limits.json') $archive --confirm-free-plan --authorize-free-run --mode $Mode
    $evaluationExit = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($evaluationExit -eq 2) {
    Write-Host "Evaluation paused. The latest report and checkpoint are under $archive."
} elseif ($evaluationExit -ne 0) {
    throw "Groq evaluation exited with code $evaluationExit."
}
