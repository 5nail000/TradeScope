# WARM-10..15 and WARM-18..20, WARM-22. Ten passive readers on the dedicated investor B only.
param([Parameter(Mandatory)][string]$LabRoot,[ValidateSet(0,1,2,3,4,5,6)][int[]]$Scenarios=@(0,1,2,3),
      [switch]$Cascade,[switch]$Integrity,[switch]$Split,[switch]$Cost,[switch]$Prefetch,[switch]$Journal,[switch]$Tail,[switch]$Entry,[switch]$Repair)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'bench-profile.ps1')
if ($Repair) {
    if ($Entry -or $Tail -or $Journal) { throw 'Select exactly one journal variant' }
    $Entry=$true
}
if ($Entry) {
    if ($Tail -or $Journal) { throw 'Select exactly one journal variant' }
    $Tail=$true
}
if ($Tail) {
    if ($Journal) { throw 'Select exactly one journal variant' }
    $Journal=$true
}
if ($Journal) {
    if ($Cost -or $Prefetch -or $Cascade -or $Split -or $Integrity -or $Scenarios.Count -ne 1 -or $Scenarios[0] -ne 0) {
        throw 'Journal requires a single scenario 0'
    }
    $Cost=$true
}
if ($Cost -or $Prefetch) {
    if ($Prefetch -and ($Cost -or $Cascade -or $Integrity -or $Split -or $Scenarios.Count -ne 1 -or $Scenarios[0] -ne 3)) {
        throw 'Prefetch requires a single scenario 3'
    }
    if ($Cost -and ($Cascade -or $Integrity -or $Split -or $Scenarios.Count -ne 1 -or $Scenarios[0] -ne 0)) {
        throw 'Cost requires a single scenario 0'
    }
    $Cost=$true
    . (Join-Path $PSScriptRoot 'bench-evidence.ps1')
    $Split=$true
}
if ($Integrity -and ($Cascade -or ($Scenarios | Where-Object { $_ -gt 2 }))) { throw 'Integrity requires scenarios 0, 1 or 2 without Cascade' }
if ($Split -and ($Integrity -or $Cascade -or ($Scenarios | Where-Object { $_ -gt 4 }))) { throw 'Split needs scenarios 0..4 alone' }
if (!$Cascade -and !$Split -and ($Scenarios | Where-Object { $_ -gt 3 })) { throw 'Scenarios 4–6 require Cascade' }
$worker=if ($Repair) { 'RepairWarm' } elseif ($Entry) { 'EntryWarm' } elseif ($Tail) { 'TailWarm' } elseif ($Journal) { 'JournalWarm' } elseif ($Prefetch) { 'PrefetchWarm' } elseif ($Cost) { 'CostWarm' } elseif ($Split) { 'SplitWarm' } elseif ($Integrity) { 'IntegrityWarm' } elseif ($Cascade) { 'CascadeWarm' } else { 'RecoverWarm' }
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$') { throw 'Expected portable B' }
Assert-BenchIdle $root
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5')) { throw 'Unexpected template' }
$template=$template -replace '(?s)<object>.*?</object>\s*','' -replace 'objects=18','objects=0'
$symbols='EURUSD','GBPUSD','USDJPY','USDCHF','USDCAD','AUDUSD','NZDUSD','EURGBP','EURJPY','GBPJPY','EURUSD','EURUSD'
if ($Cascade) { $symbols+='EURUSD' }
if ($Integrity -or ($Split -and !$Journal)) { $symbols=$symbols[0..10] }
foreach ($trial in $Scenarios) {
    Assert-BenchIdle $root
    $profile='Warm'+[DateTime]::Now.ToString('yyyyMMddHHmmss')
    $folder=Join-Path $root ('MQL5\Files\TradeScopeRestart\'+$profile)
    $target=Join-Path $PSScriptRoot ('..\private\'+$profile)
    foreach ($path in @($folder,$target)) { New-Item -ItemType Directory -Path $path | Out-Null }
    # Existing terminal-local files are never replaced. Exclusive handles protect them.
    foreach ($marker in 'gate','leader','slot_0','slot_1') {
        $path=Join-Path (Split-Path -Parent $folder) "$marker.lock"
        if (!(Test-Path -LiteralPath $path)) { New-Item -ItemType File -Path $path | Out-Null }
    }
    # Include the four permanent lock files in the baseline even on a fresh bench.
    if ($Cost) { $prior=Read-BenchInventory $root }
    $generated=@()
    $baseId=[DateTime]::UtcNow.ToFileTimeUtc()
    for ($i=0;$i -lt $symbols.Count;$i++) {
        $sym=$symbols[$i]
        $chart=$template.Replace('WarmReplay',$worker).Replace('symbol=EURUSD','symbol='+$sym).Replace('Euro vs US Dollar',$sym)
        if ($sym.EndsWith('JPY')) { $chart=$chart.Replace('digits=5','digits=3') }
        $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
        $fields=@('<inputs>',"Session=$profile","Role=$i","Scenario=$trial",'</inputs>')
        $chart=$chart -replace '(?s)<inputs>.*?</inputs>',($fields -join [Environment]::NewLine)
        if (!$chart.Contains("Session=$profile")) { throw 'Missing session' }
        $generated+=$chart
    }
    $launch=New-BenchLaunch $root $profile $profile $worker $generated $symbols
    try {
        $proc=Start-BenchTerminal $launch
        Write-Output "Trial $trial $profile PID $($proc.Id)"
        $elapsed=[Diagnostics.Stopwatch]::StartNew()
        $go=0
        $required=if (!$Integrity -and !$Split -and !$Cascade -and $trial -eq 0) {12} else {11}
        while (@(Get-ChildItem -LiteralPath $folder -Filter 'end_*.txt').Count -lt $required) {
            if (!$go -and (Test-BenchReady $folder $symbols.Count)) {
                if ($Cost) { Assert-BenchAttachment $launch $folder $symbols.Count }
                $go=[Environment]::TickCount64+1200
                Set-Content -LiteralPath (Join-Path $folder 'go.txt') -Encoding ascii -Value $go
            }
            if ($proc.HasExited -or $elapsed.Elapsed.TotalSeconds -gt 85) { throw 'Trial interrupted' }
            Start-Sleep -Milliseconds 250
        }
    } finally {
        Close-BenchLaunch $launch
        foreach ($file in Get-ChildItem -LiteralPath $folder -File) {
            Copy-Item -LiteralPath $file.FullName -Destination $target
        }
        if ($Cost -and $launch.Process) { Save-BenchEvidence $launch $prior $target $symbols.Count }
    }
    Write-Output "Closed, exit code $($proc.ExitCode)"
    if ($Journal -and ((Test-Path -LiteralPath (Join-Path $target 'end_10.txt')) -or
        !(Test-Path -LiteralPath (Join-Path $target 'end_11.txt')))) { throw 'Unexpected handoff' }
    if (!$Integrity -and !$Split -and ($Cascade -or $trial -ne 0) -and (Test-Path -LiteralPath (Join-Path $target 'end_10.txt'))) { throw 'Dispatcher exited normally' }
    if ($Cascade -and (Test-Path -LiteralPath (Join-Path $target 'end_11.txt'))) { throw 'First reserve exited normally' }
    if (!(Test-Path -LiteralPath (Join-Path $target 'finish.txt'))) { throw 'No verified completion' }
}
