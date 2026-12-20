# Ten charts in the dedicated B investor demo. No trading, credentials or profile reuse.
param(
    [Parameter(Mandatory)][string]$LabRoot,
    [Parameter(Mandatory)][ValidateSet('Bare','Active')][string]$Mode
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
$exe=Join-Path $root 'terminal64.exe'
if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'B is running' }
$cfg=Get-Content -LiteralPath (Join-Path $root 'Config\common.ini') -Encoding Unicode -Raw
if ($cfg -notmatch '(?m)^Server=MetaQuotes-Demo\r?$' -or
    $cfg -notmatch '(?ms)^\[Experts\]\s*([^\[]*)' -or
    $Matches[1] -notmatch '(?m)^Enabled=0\r?$') { throw 'Check demo profile and algo settings' }
$symbols='EURUSD','GBPUSD','USDJPY','USDCHF','USDCAD','AUDUSD','NZDUSD','EURGBP','EURJPY','GBPJPY'
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5')) { throw 'Unexpected template' }
$template=$template -replace '(?s)<object>.*?</object>\s*','' -replace 'objects=18','objects=0'
$profile='Scale'+$Mode+[DateTime]::Now.ToString('MMddHHmmss')
$dir=Join-Path $charts $profile
$folder=Join-Path $root ('MQL5\Files\TradeScopeScale\'+$profile)
$target=Join-Path $PSScriptRoot ('..\private\'+$profile)
foreach($path in @($dir,$target,$folder)){ New-Item -ItemType Directory -Path $path | Out-Null }
$names=@()
$baseId=[DateTime]::UtcNow.ToFileTimeUtc()
for ($i=0;$i -lt 10;$i++) {
    $sym=$symbols[$i]
    $chart=$template.Replace('symbol=EURUSD','symbol='+$sym).Replace('Euro vs US Dollar',$sym)
    if ($sym.EndsWith('JPY')) { $chart=$chart.Replace('digits=5','digits=3') }
    $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
    if ($Mode -eq 'Bare') {
        $chart=$chart -replace '(?s)<expert>.*?</expert>',''
    } else {
        $chart=$chart.Replace('name=WarmReplay','name=ScaleLoad').Replace('path=Experts\WarmReplay.ex5','path=Experts\ScaleLoad.ex5')
        $chart=$chart -replace '(?s)<inputs>.*?</inputs>',"<inputs>`r`nSession=$profile`r`nRole=$i`r`n</inputs>"
    }
    $name='chart{0:00}.chr' -f ($i+1)
    $names+=$name
    Set-Content -LiteralPath (Join-Path $dir $name) -Encoding Unicode -NoNewline -Value $chart
}
Set-Content -LiteralPath (Join-Path $dir 'order.wnd') -Encoding Unicode -Value $names
if ($Mode -eq 'Active') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'mql5\ScaleLoad.ex5') -Destination (Join-Path $root 'MQL5\Experts\ScaleLoad.ex5')
}
$proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Minimized -PassThru
Write-Output "Test B PID $($proc.Id), $profile"
$samples=Join-Path $target 'process.tsv'
$writer=[IO.StreamWriter]::new($samples,$false,[Text.Encoding]::ASCII)
$writer.WriteLine("clock`tcores`tcpu_ticks`tworking_bytes`tprivate_bytes")
$start=[Environment]::TickCount64
$cores=[Environment]::ProcessorCount
$prepared=0L
$epoch=0L
$removed=0L
$bare=0L
$poll=0L
try {
    while (!$proc.HasExited) {
        $proc.Refresh()
        $now=[Environment]::TickCount64
        $writer.WriteLine((@($now,$cores,$proc.TotalProcessorTime.Ticks,$proc.WorkingSet64,$proc.PrivateMemorySize64) -join "`t"))
        $writer.Flush()
        if ($now-$start -gt 540000) { throw 'Safety timeout' }
        if ($now -ge $poll) {
            $poll=$now+1000
            if ($Mode -eq 'Bare') {
                if (!$bare -and ($now-$start) -ge 25000) { $bare=$now; Write-Output "Bare $bare" }
                if ($bare -and $now-$bare -ge 61000) { break }
            } elseif (!$prepared) {
                if (@(Get-ChildItem -LiteralPath $folder -Filter 'ready_*.txt').Count -eq 10) {
                    $prepared=$now+20000
                    Set-Content -LiteralPath (Join-Path $folder 'warm.txt') -Encoding ascii -Value $prepared
                    Write-Output "Warm $prepared"
                } elseif ($now-$start -gt 60000) { throw 'Not all ten instances ready' }
            } elseif (!$epoch) {
                if (@(Get-ChildItem -LiteralPath $folder -Filter 'warmed_*.txt').Count -eq 10) {
                    $epoch=$now+6000
                    Set-Content -LiteralPath (Join-Path $folder 'start.txt') -Encoding ascii -Value $epoch
                    Write-Output "Replay $epoch"
                } elseif ($now-$prepared -gt 120000) { throw 'History unavailable' }
            } elseif (!$removed) {
                if (@(Get-ChildItem -LiteralPath $folder -Filter 'done_*.txt').Count -eq 10) {
                    $removed=$now
                    $bare=$now+10000
                    Write-Output "Removed $removed, bare $bare"
                } elseif ($now-$epoch -gt 270000) { throw 'Incomplete replay' }
            } elseif ($now-$bare -ge 61000) { break }
        }
        Start-Sleep -Milliseconds 245
    }
    if ($proc.HasExited) { throw 'Premature terminal exit' }
} finally {
    $writer.Dispose()
    if (!$proc.HasExited) {
        $proc.Refresh()
        if ($proc.Path -ne $exe -or !$proc.CloseMainWindow() -or !$proc.WaitForExit(20000)) {
            throw 'Check test window B'
        }
    }
    foreach ($file in Get-ChildItem -LiteralPath $folder -File) { Copy-Item -LiteralPath $file.FullName -Destination $target }
}
$verified=@(Get-ChildItem -LiteralPath $dir -Filter 'chart*.chr' | ForEach-Object {
    Get-Content -LiteralPath $_.FullName -Encoding Unicode | Where-Object {$_ -match '^symbol='} | Select-Object -First 1
} | Sort-Object -Unique)
if ($verified.Count -ne 10) { throw 'Recheck saved chart symbols' }
[ordered]@{mode=$Mode;start=$start;warm=$prepared;epoch=$epoch;removed=$removed;bare=$bare;symbols=$symbols} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $target 'timing.json') -Encoding ascii
Write-Output $target
