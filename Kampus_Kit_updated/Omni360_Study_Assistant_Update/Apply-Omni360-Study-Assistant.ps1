[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [string]$ProjectRoot = ""
)

$ErrorActionPreference = "Stop"
$PatchRoot = $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = Read-Host "Enter the full path to your Omni360_2 project folder (the folder containing backend and frontend)"
}
if ([string]::IsNullOrWhiteSpace($ProjectRoot)) { throw "ProjectRoot is required. No files were changed." }
if (-not (Test-Path -LiteralPath $ProjectRoot -PathType Container)) { throw "Project folder not found: $ProjectRoot" }
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path

$required = @("backend\main.py", "frontend\src\App.jsx")
foreach ($relative in $required) {
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot $relative) -PathType Leaf)) {
        throw "This does not look like the Omni360 project root. Missing: $relative. No files were changed."
    }
}

$files = @(
    "backend\main.py",
    "backend\study_routes.py",
    "frontend\src\App.jsx",
    "frontend\src\StudyAssistant.jsx",
    "README.md",
    "README_INSTALL.txt",
    "docs\STUDY_ASSISTANT_ARCHITECTURE.md"
)
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupRoot = Join-Path $ProjectRoot ("backups\before_study_assistant_" + $stamp)
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null

foreach ($relative in $files) {
    $source = Join-Path $PatchRoot $relative
    $destination = Join-Path $ProjectRoot $relative
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
        throw "Patch package is incomplete. Missing source file: $relative. No project files have been copied yet."
    }
}

foreach ($relative in $files) {
    $destination = Join-Path $ProjectRoot $relative
    if (Test-Path -LiteralPath $destination -PathType Leaf) {
        $backup = Join-Path $backupRoot $relative
        $backupDirectory = Split-Path -Parent $backup
        New-Item -ItemType Directory -Path $backupDirectory -Force | Out-Null
        Copy-Item -LiteralPath $destination -Destination $backup -Force
    }
    $destinationDirectory = Split-Path -Parent $destination
    New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $PatchRoot $relative) -Destination $destination -Force
    Write-Host "Updated: $relative" -ForegroundColor Green
}

Write-Host "" 
Write-Host "Omni360 Study Assistant files copied successfully." -ForegroundColor Green
Write-Host "Backup location: $backupRoot" -ForegroundColor Cyan
Write-Host "Next: activate venv and run: python -m uvicorn backend.main:app --reload" -ForegroundColor Yellow
Write-Host "In a second terminal, run: cd frontend; npm run dev" -ForegroundColor Yellow
