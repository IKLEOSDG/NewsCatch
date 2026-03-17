$ErrorActionPreference = "Stop"

function Write-Info($msg) { Write-Host "[NewsCatch] $msg" }

Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Info "Checking Python..."
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
  Write-Host "Python not found. Install Python 3.10+ from python.org or via winget:" -ForegroundColor Yellow
  Write-Host "  winget install -e --id Python.Python.3.12" -ForegroundColor Yellow
  exit 1
}

function Find-RealPythonExe {
  $base = Join-Path $env:LocalAppData "Programs\\Python"
  if (-not (Test-Path $base)) { return $null }

  $dirs = Get-ChildItem -Path $base -Directory -ErrorAction SilentlyContinue
  $candidates = @()
  foreach ($d in $dirs) {
    if ($d.Name -match '^Python(\d+)$') {
      $ver = [int]$Matches[1]
      $exe = Join-Path $d.FullName "python.exe"
      if (Test-Path $exe) {
        $candidates += [pscustomobject]@{ Ver = $ver; Exe = $exe }
      }
    }
  }

  if ($candidates.Count -eq 0) { return $null }
  return ($candidates | Sort-Object Ver -Descending | Select-Object -First 1).Exe
}

$pythonExe = $python.Source
# WindowsApps placeholder python.exe typically has Version 0.0.0.0 and breaks automation.
if ($pythonExe -like "*WindowsApps*") {
  $real = Find-RealPythonExe
  if ($real) {
    Write-Host "Detected Windows Store placeholder python. Using installed Python instead:" -ForegroundColor Yellow
    Write-Host "  $real" -ForegroundColor Yellow
    $pythonExe = $real
  }
  else {
    Write-Host "Your python points to Microsoft Store placeholder: $pythonExe" -ForegroundColor Yellow
    Write-Host "Disable App Execution Alias for python, or install python.org version, then retry." -ForegroundColor Yellow
    exit 1
  }
}

Write-Info "Creating venv..."
& $pythonExe -m venv .venv
.\\.venv\\Scripts\\Activate.ps1

Write-Info "Upgrading pip..."
python -m pip install --upgrade pip

Write-Info "Installing dependencies..."
pip install -r requirements.txt

Write-Info "Done. Example run:"
Write-Host "  python -m newscatch crawl --month 2026-03 --out .\\data --output-format docx --save-html" -ForegroundColor Cyan
