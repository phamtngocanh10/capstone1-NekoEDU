param(
    [string]$Workbook = 'C:\Users\ACER\Downloads\Nekoedudulieu.xlsx',
    [string]$ObservationEnd = '2026-09-30',
    [string]$TrainingPython,
    [string]$BackendPython
)
$ErrorActionPreference = 'Stop'
$aiRoot = Split-Path -Parent $PSScriptRoot
$projectRoot = Split-Path -Parent $aiRoot
$confirmedHash = 'e88542c3806bf774f5e43870344a786274d1632242840f7a9f85a636b05ecf42'
if (-not (Test-Path -LiteralPath $Workbook)) { throw 'Actual workbook missing. Pass -Workbook with its path.' }
if ((Get-FileHash -LiteralPath $Workbook -Algorithm SHA256).Hash -ne $confirmedHash) {
    throw 'This workbook differs from the user-confirmed actual dataset. Review its provenance and cutoff before training.'
}
if ($ObservationEnd -ne '2026-09-30') { throw 'Only 2026-09-30 has been confirmed as the complete payment observation cutoff.' }
if (-not $BackendPython) { $BackendPython = Join-Path $projectRoot 'backend\.venv\Scripts\python.exe' }
if (-not $TrainingPython) {
    $TrainingPython = Join-Path $aiRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $TrainingPython)) {
        # Reuse only the interpreter/dependencies; never read the older project's data.
        $TrainingPython = Join-Path (Split-Path -Parent $projectRoot) 'NekoEDU-MAIN\ai\.venv\Scripts\python.exe'
    }
}
if (-not (Test-Path -LiteralPath $TrainingPython)) { throw 'Training Python missing; pass -TrainingPython.' }
if (-not (Test-Path -LiteralPath $BackendPython)) { throw 'Profiler Python with openpyxl missing; pass -BackendPython.' }
$runDir = Join-Path $aiRoot ('runs\actual-workbook-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ'))
New-Item -ItemType Directory -Path $runDir | Out-Null
Push-Location $aiRoot
try {
    & $BackendPython -B (Join-Path $PSScriptRoot 'profile_received_workbook.py') --source $Workbook --output-dir $runDir
    if ($LASTEXITCODE -ne 0) { throw 'Workbook profiling failed. No active model was replaced.' }
    & $TrainingPython -B -m neko_ai.workbook_training --run-dir $runDir --observation-end $ObservationEnd
    if ($LASTEXITCODE -ne 0) { throw 'Training failed. No active model was replaced.' }
    & $TrainingPython -B (Join-Path $PSScriptRoot 'activate_workbook.py') --run-dir $runDir --source $Workbook
    if ($LASTEXITCODE -ne 0) { throw 'Activation verification failed. Inspect the run before serving.' }
    Write-Output "Verified actual workbook models activated. Run: $runDir"
} finally {
    Pop-Location
}
