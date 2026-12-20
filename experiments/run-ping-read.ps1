# LAT-02. Two sequential investor-only portable B sessions, no trade requests.
param([Parameter(Mandatory)][string]$LabRoot,[switch]$HistoryAudit)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
$exe=Join-Path $root 'terminal64.exe'
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5')) { throw 'Unexpected template' }
$template=$template -replace '(?s)<object>.*?</object>\s*','' -replace 'objects=18','objects=0'
$worker=if ($HistoryAudit) { 'LagAudit' } else { 'PingRead' }
$folder=if ($HistoryAudit) { 'TradeScopeLagAudit' } else { 'TradeScopePing' }
$trials=if ($HistoryAudit) { 1 } else { 2 }
foreach ($trial in 1..$trials) {
    if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'B is running' }
    $cfg=Get-Content -LiteralPath (Join-Path $root 'Config\common.ini') -Encoding Unicode -Raw
    if ($cfg -notmatch '(?m)^Server=MetaQuotes-Demo\r?$' -or
        $cfg -notmatch '(?ms)^\[Experts\]\s*([^\[]*)' -or
        $Matches[1] -notmatch '(?m)^Enabled=0\r?$') { throw 'Check demo profile and algo settings' }
    $profile=$worker+[DateTime]::Now.ToString('MMddHHmmss')
    $dir=Join-Path $charts $profile
    $base=Join-Path $root ("MQL5\Files\$folder\"+$profile)
    $target=Join-Path $PSScriptRoot ('..\private\'+$profile+'.tsv')
    if ((Test-Path "$base.tsv") -or (Test-Path "$base.done") -or (Test-Path $target)) { throw 'Used session' }
    New-Item -ItemType Directory -Path $dir | Out-Null
    $chart=$template.Replace('WarmReplay',$worker)
    $chart=$chart -replace '(?m)^id=[0-9]+',('id='+[DateTime]::UtcNow.ToFileTimeUtc())
    $chart=$chart -replace '(?s)<inputs>.*?</inputs>',("<inputs>"+[Environment]::NewLine+"Session=$profile"+[Environment]::NewLine+"</inputs>")
    if (!$chart.Contains("Session=$profile")) { throw 'Missing session' }
    Set-Content -LiteralPath (Join-Path $dir 'chart01.chr') -Encoding Unicode -NoNewline -Value $chart
    Set-Content -LiteralPath (Join-Path $dir 'order.wnd') -Encoding Unicode -Value 'chart01.chr'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "mql5\$worker.ex5") -Destination (Join-Path $root "MQL5\Experts\$worker.ex5")
    $proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Hidden -PassThru
    Write-Output "Trial $trial $profile PID $($proc.Id)"
    try {
        $elapsed=[Diagnostics.Stopwatch]::StartNew()
        while (!(Test-Path -LiteralPath "$base.done")) {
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
        if (Test-Path "$base.tsv") { Copy-Item -LiteralPath "$base.tsv" -Destination $target }
    }
    Write-Output "Closed, exit code $($proc.ExitCode)"
}
