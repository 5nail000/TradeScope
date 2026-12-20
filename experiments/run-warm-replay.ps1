# Isolated investor-only WARM-03 replay. No passwords, startup INI or trading commands.
param(
    [Parameter(Mandatory)][string]$LabRoot,
    [Parameter(Mandatory)][ValidateSet(-1,0,1)][int]$HoldSymbol,
    [ValidateRange(0,310)][int]$HoldSeconds=15,
    [ValidateRange(0,2147483647)][int]$ResumeId=0
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
$exe=Join-Path $root 'terminal64.exe'
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$logs=Join-Path $root 'MQL5\Files\TradeScopeLab'
$base=Join-Path $charts 'TradeScopeWarmup'
$cfg=Get-Content -LiteralPath (Join-Path $root 'Config\common.ini') -Encoding Unicode -Raw
if ($cfg -notmatch '(?m)^Server=MetaQuotes-Demo\r?$' -or
    $cfg -notmatch '(?ms)^\[Experts\]\s*([^\[]*)' -or
    $Matches[1] -notmatch '(?m)^Enabled=0\r?$') { throw 'Check demo profile and algo settings' }
$profile='TradeScopeIndependent'+($HoldSymbol+1)+'s'+$HoldSeconds
$out=Join-Path $PSScriptRoot '..\private'
if ($ResumeId) {
    $proc=Get-Process -Id $ResumeId
    if ($proc.Path -ne $exe) { throw 'Not our test instance' }
} else {
    if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'B is running' }
    $chart=Get-Content -LiteralPath (Join-Path $base 'chart01.chr') -Encoding Unicode -Raw
    if (($chart -split '<expert>').Length -ne 2 -or $chart -notmatch '(?m)^symbol=EURUSD\r?$' -or
        !$chart.Contains('path=Experts\WarmReplay.ex5') -or !$chart.Contains('RunSeconds=1200')) {
        throw 'Unexpected template'
    }
    $chart=$chart.Replace('name=WarmReplay','name=IndependentWarmReplay').Replace('path=Experts\WarmReplay.ex5','path=Experts\IndependentWarmReplay.ex5')
    $chart=$chart.Replace('RunSeconds=1200',"RunSeconds=310`r`nHoldSymbol=$HoldSymbol`r`nHoldSeconds=$HoldSeconds")
    $profile+='_'+[DateTime]::Now.ToString('MMddHHmmss')
    $dir=Join-Path $charts $profile
    New-Item -ItemType Directory -Path $dir | Out-Null
    Copy-Item -LiteralPath (Join-Path $base 'order.wnd') -Destination $dir
    Set-Content -LiteralPath (Join-Path $dir 'chart01.chr') -Encoding Unicode -NoNewline -Value $chart
    $binary=Join-Path $PSScriptRoot 'mql5\IndependentWarmReplay.ex5'
    Copy-Item -LiteralPath $binary -Destination (Join-Path $root 'MQL5\Experts\IndependentWarmReplay.ex5')
    $proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Minimized -PassThru
}
Write-Output "B PID $($proc.Id), $profile"
$deadline=(Get-Date).AddSeconds(30)
do {
    if ($proc.HasExited) { throw 'B exited before capture' }
    $file=Get-ChildItem -LiteralPath $logs -Filter 'independent_*.tsv' |
        Where-Object { $_.CreationTime -ge $proc.StartTime.AddSeconds(-1) } |
        Sort-Object CreationTime -Descending | Select-Object -First 1
    if ($file -and $file.Length -gt 0) { break }
    Start-Sleep -Seconds 1
} while ((Get-Date) -lt $deadline)
if (!$file -or !$file.Length) { throw "No capture yet. Check investor login on B. ResumeId $($proc.Id)" }
$meta=(Get-Content -LiteralPath $file.FullName -TotalCount 2)[1] -split "`t"
if ($meta[0] -ne 'independent' -or $meta[2] -ne "$HoldSymbol" -or $meta[3] -ne "$HoldSeconds") {
    throw 'Wrong run parameters'
}
$watch=(Get-Date).AddSeconds(325)
while (!$proc.HasExited -and (Get-Date) -lt $watch) {
    if ((Get-Content -LiteralPath $file.FullName -Tail 1) -match '^stop\t') { break }
    Start-Sleep -Seconds 2
}
if (!$proc.HasExited) {
    $proc.Refresh()
    if ($proc.Path -ne $exe -or !$proc.CloseMainWindow() -or !$proc.WaitForExit(20000)) {
        throw 'Check B window before starting the next trial'
    }
}
$copy=Join-Path $out ($profile+'_'+$file.Name)
Copy-Item -LiteralPath $file.FullName -Destination $copy
Write-Output $copy
$evidence=python (Join-Path $PSScriptRoot 'python\warm_compare.py') (Join-Path $out 'warmup.tsv') --probe $copy
$code=$LASTEXITCODE
Write-Output $evidence
if ($HoldSymbol -ge 0 -and $HoldSeconds -eq 310) {
    $result=$evidence | ConvertFrom-Json
    if ($code -ne 1 -or $result.complete -or !$result.completed_while_peer_unavailable) {
        throw 'Cannot verify isolation during the full delay'
    }
} elseif ($code -ne 0) { throw 'Incomplete evidence. Review test report.' }
