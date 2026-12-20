# ADAPT-01. A single blank profile, dedicated investor B only, no attached programs.
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'bench-profile.ps1')
$lab=(Resolve-Path -LiteralPath (Join-Path $env:TEMP 'TradeScopeLab_load_20261218\B')).Path
$py=Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
$dest=Join-Path $PSScriptRoot '..\private\adaptive'
if ((Test-Path -LiteralPath $dest) -and (Get-ChildItem -LiteralPath $dest -Filter '*.npz')) { throw 'Existing archive' }
$guard=Enter-BenchGuard $lab
$name='Adaptive'+[datetime]::Now.ToString('yyyyMMddHHmmss')
$dir=Join-Path $lab "MQL5\Profiles\Charts\$name"
$proc=$null
try {
    $chart=Get-Content -Raw -Encoding Unicode -LiteralPath (Join-Path $lab 'MQL5\Profiles\Charts\TradeScopeWarmup\chart01.chr')
    $chart=$chart -replace '(?s)<expert>.*?</expert>','' -replace '(?s)<object>.*?</object>','' -replace 'objects=18','objects=0'
    if ((Get-BenchExpert $chart) -or $chart -notmatch '(?m)^symbol=EURUSD\r?$' -or
        $chart -match '(?i)<expert>|<object>|path=[^\r\n]+' -or
        (@($chart -split '\r?\n' | Where-Object {$_ -match '^name='}) -join ',') -cne 'name=Main') { throw 'Unexpected chart' }
    New-Item -ItemType Directory -Path $dir | Out-Null
    [IO.File]::WriteAllText((Join-Path $dir 'chart01.chr'),$chart,[Text.Encoding]::Unicode)
    [IO.File]::WriteAllLines((Join-Path $dir 'order.wnd'),[string[]]@('chart01.chr'),[Text.Encoding]::Unicode)
    Assert-BenchIdle $lab
    $launch=[pscustomobject]@{Root=$lab;Profile=$name;Process=$null}
    $proc=Start-BenchTerminal $launch
    Start-Sleep -Seconds 7
    if ($proc.HasExited -or $proc.Path -ne (Join-Path $lab 'terminal64.exe')) { throw 'B unavailable' }
    & $py (Join-Path $PSScriptRoot 'python\adaptive_capture.py') $lab
    if ($LASTEXITCODE) {throw 'Quote read stopped'}
} finally {
    try {
        if ($proc -and !$proc.HasExited) {
            $proc.Refresh()
            if ($proc.Path -ne (Join-Path $lab 'terminal64.exe') -or !$proc.CloseMainWindow() -or
                !$proc.WaitForExit(20000)) { throw 'Check test window B' }
            Write-Output "Closed B, exit $($proc.ExitCode)"
        }
    } finally {
        foreach ($handle in $guard.Handles) { $handle.Dispose() }
    }
    Assert-BenchIdle $lab
    $archive=Join-Path $lab 'TradeScopeChartArchive'
    Assert-BenchPath $archive
    Assert-BenchPath $dir
    $target=Join-Path $archive $name
    if ((Resolve-Path -LiteralPath $dir).Path -ne $dir -or (Test-Path -LiteralPath $target)) {throw 'Unsafe archive path'}
    Move-Item -LiteralPath $dir -Destination $target
}
