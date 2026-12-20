# Run balanced blocks of passive warm-up trials. All files are local to the demo profile.
param([Parameter(Mandatory)][string]$LabRoot,[ValidateSet(0,1,2,3)][int]$OnlyBlock=0)
$ErrorActionPreference='Stop'
function Invoke-StageTrial([int]$block,[int]$strategy,[int]$rotation) {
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
    $profile='StageActive'+[DateTime]::Now.ToString('MMddHHmmss')
    $dir=Join-Path $charts $profile
    $folder=Join-Path $root ('MQL5\Files\TradeScopeStage\'+$profile)
    $target=Join-Path $PSScriptRoot ('..\private\'+$profile)
    foreach($path in @($dir,$target,$folder)){ New-Item -ItemType Directory -Path $path | Out-Null }
    $names=@()
    $baseId=[DateTime]::UtcNow.ToFileTimeUtc()
    for ($i=0;$i -lt 10;$i++) {
        $sym=$symbols[$i]
        $chart=$template.Replace('symbol=EURUSD','symbol='+$sym).Replace('Euro vs US Dollar',$sym)
        if ($sym.EndsWith('JPY')) { $chart=$chart.Replace('digits=5','digits=3') }
        $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
        $chart=$chart.Replace('name=WarmReplay','name=StageWarm').Replace('path=Experts\WarmReplay.ex5','path=Experts\StageWarm.ex5')
        $chart=$chart -replace '(?s)<inputs>.*?</inputs>',"<inputs>`r`nSession=$profile`r`nRole=$i`r`nStrategy=$strategy`r`nRotation=$rotation`r`n</inputs>"
        $name='chart{0:00}.chr' -f ($i+1)
        $names+=$name
        Set-Content -LiteralPath (Join-Path $dir $name) -Encoding Unicode -NoNewline -Value $chart
    }
    Set-Content -LiteralPath (Join-Path $dir 'order.wnd') -Encoding Unicode -Value $names
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'mql5\StageWarm.ex5') -Destination (Join-Path $root 'MQL5\Experts\StageWarm.ex5')
    $proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Minimized -PassThru
    Write-Output "Block $block, strategy $strategy, PID $($proc.Id), $profile"
    $samples=Join-Path $target 'process.tsv'
    $writer=[IO.StreamWriter]::new($samples,$false,[Text.Encoding]::ASCII)
    $writer.WriteLine("clock`tcores`tcpu_ticks`tworking_bytes`tprivate_bytes")
    $start=[Environment]::TickCount64
    $cores=[Environment]::ProcessorCount
    $warm=0L
    $poll=0L
    try {
        while (!$proc.HasExited) {
            $proc.Refresh()
            $now=[Environment]::TickCount64
            $writer.WriteLine((@($now,$cores,$proc.TotalProcessorTime.Ticks,$proc.WorkingSet64,$proc.PrivateMemorySize64) -join "`t"))
            $writer.Flush()
            if ($now-$start -gt 140000) { throw 'Timeout during capture' }
            if ($now -ge $poll) {
                $poll=$now+500
                if (!$warm) {
                    if (@(Get-ChildItem -LiteralPath $folder -Filter 'ready_*.txt').Count -eq 10) {
                        $warm=$now+7000
                        Set-Content -LiteralPath (Join-Path $folder 'warm.txt') -Encoding ascii -Value $warm
                    } elseif ($now-$start -gt 45000) { throw 'Ten observers did not initialize' }
                } elseif (@(Get-ChildItem -LiteralPath $folder -Filter 'done_*.txt').Count -eq 10) { break }
            }
            Start-Sleep -Milliseconds 95
        }
        if ($proc.HasExited) { throw 'Premature exit' }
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
    [ordered]@{block=$block;strategy=$strategy;rotation=$rotation;start=$start;warm=$warm;symbols=$symbols} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $target 'timing.json') -Encoding ascii
    Write-Output $target
}
foreach ($block in 1,2,3) {
    if ($OnlyBlock -and $block -ne $OnlyBlock) { continue }
    foreach ($offset in 0,1,2) {
        Invoke-StageTrial $block (($block-1+$offset)%3) (($block-1)*3)
    }
}
