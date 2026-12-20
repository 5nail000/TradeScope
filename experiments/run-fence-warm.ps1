# WARM-08. Ten symbol workers and a local supervisor, investor demo B only.
param([Parameter(Mandatory)][string]$LabRoot,[ValidateSet(0,1,2)][int[]]$Scenarios=@(0,1,2))
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
$exe=Join-Path $root 'terminal64.exe'
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5')) { throw 'Unexpected template' }
$template=$template -replace '(?s)<object>.*?</object>\s*','' -replace 'objects=18','objects=0'
$symbols='EURUSD','GBPUSD','USDJPY','USDCHF','USDCAD','AUDUSD','NZDUSD','EURGBP','EURJPY','GBPJPY','EURUSD'
foreach ($trial in $Scenarios) {
    if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'B is running' }
    $cfg=Get-Content -LiteralPath (Join-Path $root 'Config\common.ini') -Encoding Unicode -Raw
    if ($cfg -notmatch '(?m)^Server=MetaQuotes-Demo\r?$' -or
        $cfg -notmatch '(?ms)^\[Experts\]\s*([^\[]*)' -or
        $Matches[1] -notmatch '(?m)^Enabled=0\r?$') { throw 'Check demo profile and algo settings' }
    $profile='FenceWarm'+[DateTime]::Now.ToString('MMddHHmmss')
    $dir=Join-Path $charts $profile
    $folder=Join-Path $root ('MQL5\Files\TradeScopeFence\'+$profile)
    $target=Join-Path $PSScriptRoot ('..\private\'+$profile)
    foreach ($path in @($dir,$folder,$target)) { New-Item -ItemType Directory -Path $path | Out-Null }
    $names=@()
    $baseId=[DateTime]::UtcNow.ToFileTimeUtc()
    for ($i=0;$i -lt 11;$i++) {
        $sym=$symbols[$i]
        $chart=$template.Replace('WarmReplay','FenceWarm').Replace('symbol=EURUSD','symbol='+$sym).Replace('Euro vs US Dollar',$sym)
        if ($sym.EndsWith('JPY')) { $chart=$chart.Replace('digits=5','digits=3') }
        $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
        $fields=@('<inputs>',"Session=$profile","Role=$i","Scenario=$trial",'</inputs>')
        $chart=$chart -replace '(?s)<inputs>.*?</inputs>',($fields -join [Environment]::NewLine)
        if (!$chart.Contains("Session=$profile")) { throw 'Missing session' }
        $name='chart{0:00}.chr' -f ($i+1)
        $names+=$name
        Set-Content -LiteralPath (Join-Path $dir $name) -Encoding Unicode -NoNewline -Value $chart
    }
    Set-Content -LiteralPath (Join-Path $dir 'order.wnd') -Encoding Unicode -Value $names
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'mql5\FenceWarm.ex5') -Destination (Join-Path $root 'MQL5\Experts\FenceWarm.ex5')
    $proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Write-Output "Trial $trial $profile PID $($proc.Id)"
    try {
        $elapsed=[Diagnostics.Stopwatch]::StartNew()
        $go=0
        while (@(Get-ChildItem -LiteralPath $folder -Filter 'end_*.txt').Count -lt 11) {
            if (!$go -and @(Get-ChildItem -LiteralPath $folder -Filter 'ready_*.txt').Count -eq 11) {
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
        foreach ($file in Get-ChildItem -LiteralPath $folder -File) {
            Copy-Item -LiteralPath $file.FullName -Destination $target
        }
    }
    Write-Output "Closed, exit code $($proc.ExitCode)"
    if (!(Test-Path -LiteralPath (Join-Path $target 'finish.txt'))) { throw 'No verified completion' }
}
