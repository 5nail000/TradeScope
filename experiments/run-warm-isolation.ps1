# WARM-04. Isolated portable demo only. Never starts more than one terminal.
param([Parameter(Mandatory)][string]$LabRoot)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
$exe=Join-Path $root 'terminal64.exe'
if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'B is running' }
$cfg=Get-Content -LiteralPath (Join-Path $root 'Config\common.ini') -Encoding Unicode -Raw
if ($cfg -notmatch '(?m)^Server=MetaQuotes-Demo\r?$' -or
    $cfg -notmatch '(?ms)^\[Experts\]\s*([^\[]*)' -or
    $Matches[1] -notmatch '(?m)^Enabled=0\r?$') { throw 'Check demo profile and algo settings' }
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5') -or !$template.Contains('RunSeconds=1200')) {
    throw 'Unexpected template'
}
$profile='TradeScopeIsolation_'+[DateTime]::Now.ToString('MMddHHmmss')
$dir=Join-Path $charts $profile
New-Item -ItemType Directory -Path $dir | Out-Null
$names=@()
$baseId=[DateTime]::UtcNow.ToFileTimeUtc()
for ($i=0;$i -lt 3;$i++) {
    $chart=$template.Replace('name=WarmReplay','name=WarmIsolation').Replace('path=Experts\WarmReplay.ex5','path=Experts\WarmIsolation.ex5')
    $chart=$chart.Replace('RunSeconds=1200',"RunSeconds=310`r`nRole=$i")
    $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
    $name='chart0'+($i+1)+'.chr'
    $names+=$name
    Set-Content -LiteralPath (Join-Path $dir $name) -Encoding Unicode -NoNewline -Value $chart
}
Set-Content -LiteralPath (Join-Path $dir 'order.wnd') -Encoding Unicode -Value $names
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'mql5\WarmIsolation.ex5') -Destination (Join-Path $root 'MQL5\Experts\WarmIsolation.ex5')
$proc=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$profile") -WorkingDirectory $root -WindowStyle Minimized -PassThru
Write-Output "Test B PID $($proc.Id), $profile"
$logs=Join-Path $root 'MQL5\Files\TradeScopeLab'
$deadline=(Get-Date).AddSeconds(140)
while (!$proc.HasExited -and (Get-Date) -lt $deadline) {
    $found=@(Get-ChildItem -LiteralPath $logs -Filter 'iso_*.tsv' |
             Where-Object { $_.CreationTime -ge $proc.StartTime.AddSeconds(-1) })
    if ($found.Count -eq 3 -and !($found | Where-Object { (Get-Content $_.FullName -Tail 1) -notmatch '^stop\t' })) { break }
    Start-Sleep -Seconds 2
}
if (!$proc.HasExited) {
    $proc.Refresh()
    if ($proc.Path -ne $exe -or !$proc.CloseMainWindow() -or !$proc.WaitForExit(20000)) {
        throw 'Check test window B'
    }
}
if ($found.Count -ne 3) { throw 'Incomplete profile' }
$target=Join-Path $PSScriptRoot ('..\private\'+$profile)
New-Item -ItemType Directory -Path $target | Out-Null
foreach ($file in $found) { Copy-Item -LiteralPath $file.FullName -Destination $target }
python (Join-Path $PSScriptRoot 'python\warm_isolation.py') (Join-Path $PSScriptRoot '..\private\warmup.tsv') $target
if ($LASTEXITCODE -ne 0) { throw 'Review isolated results' }
