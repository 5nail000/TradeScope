@echo off
setlocal
title TradeScope - Tickmill Demo H
pushd "%~dp0.." || exit /b 1
set "capture_mode=--pair"
if /i "%~1"=="watch" (
    title TradeScope - Tickmill Demo H - observer
    echo Continuous demo H observation. The local viewer opens separately.
    echo Ctrl+C stops collection. Close the viewer separately with Ctrl+C.
    set "capture_mode=--saved-investor --interval 60 --resume --viewer"
) else if /i "%~1"=="observe" (
    echo TradeScope - three read-only checks of demo H with saved investor access.
    echo Wait for the dashboard. Ctrl+C cancels.
    set "capture_mode=--saved-investor --interval 20 --cycles 3"
) else (
    echo TradeScope - two read-only snapshots of the dedicated Tickmill Demo H.
    echo Use only the INVESTOR password. Input will be hidden. Ctrl+C cancels.
)
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $roots=@(Get-ChildItem -LiteralPath $env:TEMP -Directory -Filter 'TradeScopeLab_*' | Where-Object {Test-Path -LiteralPath (Join-Path $_.FullName 'H\terminal64.exe')}); if($roots.Count -ne 1){throw 'Expected exactly one dedicated lab H'}; $h=Join-Path $roots[0].FullName 'H'; if(Get-Process -Name terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq (Join-Path $h 'terminal64.exe')}){throw 'Close the dedicated H before starting'}; & '.\.venv\Scripts\python.exe' 'experiments\python\tickmill_capture.py' $h %capture_mode%; exit $LASTEXITCODE"
if errorlevel 1 goto failed
if /i "%~1"=="watch" (
    popd
    exit /b 0
)
echo Verified. Close the dedicated H when finished.
start "" "private\tickmill\TradeScope-Tickmill-v2.html"
popd
exit /b 0
:failed
echo Capture incomplete. Close the dedicated H if it opened.
popd
pause
exit /b 1
