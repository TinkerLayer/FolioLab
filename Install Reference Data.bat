@echo off
title Folio Lab - optional reference data
cd /d "%~dp0"
echo Installs the optional reference data (IUPAC pKa, NIST SRD 46 and ASD, Burcat, Open Specy) from the original
echo publishers onto this computer. The terms of each source are shown first; nothing is uploaded.
echo.
if exist "tools\node\node.exe" (
  "tools\node\node.exe" scripts\install-data.js %*
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 tools\install_data.py %*
  ) else (
    python tools\install_data.py %*
  )
)
echo.
pause
