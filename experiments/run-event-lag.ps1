# QUEUE-01. Run via python/event_server.py on the isolated B demo.
param([Parameter(Mandatory)][string]$LabRoot,[switch]$ChartPulse)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
$exe=Join-Path $root 'terminal64.exe'
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5')) { throw 'Unexpected template' }
$template=$template -replace '(?s)<object>.*?</object>\s*','' -replace 'objects=18','objects=0'
foreach ($trial in 1,2) {
    if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'B is running' }
    $cfg=Get-Content -LiteralPath (Join-Path $root 'Config\common.ini') -Encoding Unicode -Raw
    if ($cfg -notmatch '(?m)^Server=MetaQuotes-Demo\r?$' -or
        $cfg -notmatch '(?ms)^\[Experts\]\s*([^\[]*)' -or
        $Matches[1] -notmatch '(?m)^Enabled=0\r?$') { throw 'Check demo profile and algo settings' }
    $profile='EventLag'+[DateTime]::Now.ToString('MMddHHmmss')
    $dir=Join-Path $charts $profile
    $folder=Join-Path $root ('MQL5\Files\TradeScopeEvent\'+$profile)
    $target=Join-Path $PSScriptRoot ('..\private\'+$profile)
    foreach ($path in @($dir,$folder,$target)) { New-Item -ItemType Directory -Path $path | Out-Null }
    $names=@()
    $baseId=[DateTime]::UtcNow.ToFileTimeUtc()
    for ($i=0;$i -lt 10;$i++) {
        $chart=$template.Replace('WarmReplay','EventLag')
        $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
        $fields=@('<inputs>',"Session=$profile","Role=$i","Combined=$trial",("SeparatePulse="+(!$ChartPulse).ToString().ToLowerInvariant()),'</inputs>')
        $chart=$chart -replace '(?s)<inputs>.*?</inputs>',($fields -join [Environment]::NewLine)
        if (!$chart.Contains("Session=$profile")) { throw 'Missing session' }
        $name='chart{0:00}.chr' -f ($i+1)
        $names+=$name
        Set-Content -LiteralPath (Join-Path $dir $name) -Encoding Unicode -NoNewline -Value $chart
    }
    Set-Content -LiteralPath (Join-Path $dir 'order.wnd') -Encoding Unicode -Value $names
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'mql5\EventLag.ex5') -Destination (Join-Path $root 'MQL5\Experts\EventLag.ex5')
    $proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Write-Output "Trial $trial $profile PID $($proc.Id)"
    try {
        $elapsed=[Diagnostics.Stopwatch]::StartNew()
        $go=0
        while (@(Get-ChildItem -LiteralPath $folder -Filter 'done_*.txt').Count -lt 10) {
            if (!$go -and @(Get-ChildItem -LiteralPath $folder -Filter 'ready_*.txt').Count -eq 10) {
                $go=[Environment]::TickCount64+4000
                Set-Content -LiteralPath (Join-Path $folder 'go.txt') -Encoding ascii -Value $go
            }
            if ($proc.HasExited -or $elapsed.Elapsed.TotalSeconds -gt 85) { throw 'Trial interrupted' }
            Start-Sleep -Milliseconds 250
        }
    } finally {
        if (!$proc.HasExited) {
            $proc.Refresh()
            if ($proc.Path -ne $exe -or !$proc.CloseMainWindow() -or !$proc.WaitForExit(20000)) {
                throw 'Check test window B'
            }
        }
        foreach ($file in Get-ChildItem -LiteralPath $folder -Filter 'worker_*.tsv') {
            Copy-Item -LiteralPath $file.FullName -Destination $target
        }
    }
    Write-Output "Closed, exit code $($proc.ExitCode)"
}
