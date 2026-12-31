$ErrorActionPreference = "Stop"
$project = Join-Path $HOME "OneDrive\Desktop\Omni360_2"
$source = $PSScriptRoot

Write-Host "Omni360 update installer" -ForegroundColor Cyan
Write-Host "Project: $project"

$required = @(
    (Join-Path $source "backend\main.py"),
    (Join-Path $source "backend\ai_service.py"),
    (Join-Path $source "frontend\src\App.jsx")
)
foreach ($file in $required) {
    if (!(Test-Path $file)) { throw "Update file missing: $file. Extract the entire ZIP before running this script." }
}
$targets = @(
    (Join-Path $project "backend\main.py"),
    (Join-Path $project "backend\ai_service.py"),
    (Join-Path $project "frontend\src\App.jsx")
)
foreach ($file in $targets) {
    if (!(Test-Path $file)) { throw "Expected project file not found: $file. No files were changed. Confirm the project folder path." }
}
$backup = Join-Path $project ("backup_before_omni360_update_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
Copy-Item $targets[0] (Join-Path $backup "main.py")
Copy-Item $targets[1] (Join-Path $backup "ai_service.py")
Copy-Item $targets[2] (Join-Path $backup "App.jsx")

Copy-Item $required[0] $targets[0] -Force
Copy-Item $required[1] $targets[1] -Force
Copy-Item $required[2] $targets[2] -Force

Write-Host "`nUpdate installed successfully." -ForegroundColor Green
Write-Host "Backup saved to: $backup"
Write-Host "Placement Profile should now appear as a separate Student Dashboard card."
Write-Host "Only one AI Resume Builder card is shown; the duplicate banner was removed."
Write-Host "Restart FastAPI and Vite, then press Ctrl+F5 in the browser."
