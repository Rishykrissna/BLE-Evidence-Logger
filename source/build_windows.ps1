$ErrorActionPreference = "Stop"
$Project = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Project

Write-Host "Checking Python Tk/Tcl runtime..."
@"
import tkinter as tk
root = tk.Tk()
root.withdraw()
root.destroy()
"@ | python -
if ($LASTEXITCODE -ne 0) { throw "Tkinter/Tcl is unavailable. Repair or install Python with Tcl/Tk, then rerun this script." }

Write-Host "Installing project dependencies and PyInstaller..."
python -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed (exit $LASTEXITCODE)." }

Write-Host "Building BLE_Evidence_Logger.exe..."
python -m PyInstaller --clean --noconfirm BLE_Evidence_Logger.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit $LASTEXITCODE)." }

$Output = Join-Path $Project "dist\BLE_Evidence_Logger.exe"
if (-not (Test-Path -LiteralPath $Output)) { throw "Build completed without producing $Output" }
Write-Host "Build complete: $Output"
