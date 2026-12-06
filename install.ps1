<#
  Lamplight installer for Windows 10/11.

  Double-click install.bat, or run:
    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 [-Desktop] [-Rebuild] [-Uninstall]

  -Desktop    also put a shortcut on the desktop
  -Rebuild    download the Bible texts and rebuild the database even if it exists
  -Uninstall  remove the shortcuts (delete this folder to remove everything else)
#>
param(
    [switch]$Desktop,
    [switch]$Rebuild,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$StartMenuLnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Lamplight.lnk'
$DesktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Lamplight.lnk'

function Say([string]$msg) { Write-Host "  $msg" }
function Fail([string]$msg) {
    Write-Host ''
    Write-Host "  $msg" -ForegroundColor Red
    exit 1
}

if ($Uninstall) {
    foreach ($lnk in @($StartMenuLnk, $DesktopLnk)) {
        if (Test-Path $lnk) { Remove-Item $lnk; Say "removed $lnk" }
    }
    Say 'Lamplight shortcuts removed. Delete this folder to remove everything else.'
    exit 0
}

Write-Host ''
Write-Host '  Installing Lamplight' -ForegroundColor Cyan

# 1. Find Python 3.9+: the py launcher first, then python on PATH (skipping the Microsoft Store stub,
#    which opens the Store instead of running Python).
function Get-PythonPath([string]$exe, [string[]]$pre) {
    try {
        $out = & $exe @pre -c "import sys; print(sys.executable if sys.version_info >= (3, 9) else '')" 2>$null
    } catch {
        return $null
    }
    if ($LASTEXITCODE -eq 0 -and $out) { return ("$out").Trim() }
    return $null
}
$Python = $null
if (Get-Command py -ErrorAction SilentlyContinue) { $Python = Get-PythonPath 'py' @('-3') }
if (-not $Python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike '*\WindowsApps\*') { $Python = Get-PythonPath $cmd.Source @() }
}
if (-not $Python) {
    Fail ('Python 3.9 or newer was not found. Install it from https://www.python.org/downloads/ ' +
          '(or run: winget install Python.Python.3.13), then run install.bat again.')
}
Say "Python: $Python"

# 2. The search index needs SQLite's FTS5 module, which python.org builds include.
& $Python -c "import sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE t USING fts5(x)')"
if ($LASTEXITCODE -ne 0) {
    Fail "This Python's SQLite has no FTS5 full-text search. Install Python from https://www.python.org/downloads/ and try again."
}

# 3. Download the Bible texts and build the database (skipped when already built).
$Db = Join-Path $Root 'data\bible.db'
if ($Rebuild -or -not (Test-Path $Db)) {
    Say 'Downloading Bible texts...'
    & $Python (Join-Path $Root 'fetch_modules.py')
    if ($LASTEXITCODE -ne 0) { Fail 'Downloading the Bible texts failed (see the messages above).' }
    Say 'Building the search database...'
    & $Python (Join-Path $Root 'build_db.py')
    if ($LASTEXITCODE -ne 0) { Fail 'Building the database failed (see the messages above).' }
} else {
    Say 'Bible database already built (use -Rebuild to download and build it again).'
}

# 4. Shortcuts run pythonw, which has no console window.
$Pythonw = Join-Path (Split-Path $Python) 'pythonw.exe'
if (-not (Test-Path $Pythonw)) { $Pythonw = $Python }
$Script = Join-Path $Root 'lamplight.py'
$Shell = New-Object -ComObject WScript.Shell
function New-LamplightShortcut([string]$path) {
    $lnk = $Shell.CreateShortcut($path)
    $lnk.TargetPath = $Pythonw
    $lnk.Arguments = '"' + $Script + '"'
    $lnk.WorkingDirectory = $Root
    $lnk.IconLocation = (Join-Path $Root 'static\icon.ico') + ',0'
    $lnk.Description = 'Lamplight Bible reader'
    $lnk.Save()
}
New-LamplightShortcut $StartMenuLnk
Say "Start menu shortcut: $StartMenuLnk"
if ($Desktop) {
    New-LamplightShortcut $DesktopLnk
    Say "Desktop shortcut: $DesktopLnk"
}

$Edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
if (-not (Test-Path $Edge)) {
    Say 'Note: Microsoft Edge was not found in its usual folder; Lamplight will open in Chrome, Brave, or your default browser.'
}

# 5. Start it.
Say 'Starting Lamplight...'
Start-Process -FilePath $Pythonw -ArgumentList ('"' + $Script + '"') -WorkingDirectory $Root
Write-Host ''
Write-Host '  Done. Next time, open Lamplight from the Start menu.' -ForegroundColor Green
