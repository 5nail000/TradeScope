# POC-003. The only permitted target is the isolated portable investor demo B.
param(
    [Parameter(Mandatory)][string]$LabRoot,
    [ValidateSet('Survey','Archive','Fixture','Live')][string]$Trial='Survey',
    [ValidatePattern('^[A-Za-z0-9._-]{1,24}$')][string]$Pair0='EURUSD',
    [ValidatePattern('^[A-Za-z0-9._-]{1,24}$')][string]$Pair1='GBPUSD',
    [switch]$InterruptArchive,
    [ValidatePattern('^Tick[0-9]{14}$')][string]$ResumeSession
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'bench-profile.ps1')
$root=(Resolve-Path -LiteralPath $LabRoot).Path
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$' -or $Pair0 -eq $Pair1) { throw 'Expected portable B and two symbols' }
Assert-BenchIdle $root
$charts=Join-Path $root 'MQL5\Profiles\Charts'
$template=Get-Content -LiteralPath (Join-Path $charts 'TradeScopeWarmup\chart01.chr') -Raw -Encoding Unicode
if (($template -split '<expert>').Length -ne 2 -or $template -notmatch '(?m)^symbol=EURUSD\r?$' -or
    !$template.Contains('path=Experts\WarmReplay.ex5')) { throw 'Unexpected template' }
$template=$template -replace '(?s)<object>.*?</object>\s*','' -replace 'objects=18','objects=0'
$first=0
if ($InterruptArchive -and ($Trial -ne 'Archive' -or $ResumeSession)) { throw 'Interrupt only a new archive run' }
if ($Trial -eq 'Live' -and !$ResumeSession) {
    # Establish a common start in the feed's own time, without changing Market Watch.
    $survey=@(& $PSCommandPath -LabRoot $root -Trial Survey -Pair0 $Pair0 -Pair1 $Pair1)
    foreach ($pair in @($Pair0,$Pair1)) {
        $sample=@($survey | Where-Object { $_.StartsWith("survey`t$pair`t") })
        if ($sample.Count -ne 1) { throw "No fresh ticks for $pair" }
        $parts=$sample[0] -split "`t"
        if ([long]$parts[2] -le 0 -or [long]$parts[3] -le [long]$parts[2] -or
            $parts[4] -ne 'true' -or $parts[5] -ne 'true') { throw "Feed not ready for $pair" }
        $first=[Math]::Max([long]$first,[long]$parts[3]+1)
    }
}
$session=if ($ResumeSession) { $ResumeSession } else { 'Tick'+[DateTime]::Now.ToString('yyyyMMddHHmmss') }
$folder=Join-Path $root ("MQL5\Files\TradeScopeTicks\"+$session)
$target=Join-Path $PSScriptRoot ('..\private\'+$session)
$roles=1
$phases=1
if ($Trial -ne 'Survey') { $phases=2; $roles=3 }
if ($Trial -eq 'Archive') { $first=1797624670077 }
if ($Trial -eq 'Fixture') { $first=1 }
$plan=Join-Path $target 'run.json'
$binary=Join-Path $PSScriptRoot 'mql5\TickProbe.ex5'
$hash=(Get-FileHash -LiteralPath $binary).Hash
if ($ResumeSession) {
    $saved=Get-Content -LiteralPath $plan -Raw | ConvertFrom-Json
    if ($Trial -eq 'Survey' -or $saved.session -cne $session -or $saved.trial -cne $Trial -or
        $saved.pair0 -cne $Pair0 -or $saved.pair1 -cne $Pair1 -or $saved.hash -cne $hash -or
        [long]$saved.first -lt 1) { throw 'Incompatible session' }
    $first=[long]$saved.first
    foreach ($i in 0,1) {
        if (!(Test-Path -LiteralPath (Join-Path $folder "$i.sqlite") -PathType Leaf) -or
            !(Test-Path -LiteralPath (Join-Path $folder "0_$i.tsv") -PathType Leaf)) {
            throw 'Missing original journal or diagnostic log'
        }
    }
} else {
    if ((Test-Path -LiteralPath $folder) -or (Test-Path -LiteralPath $target)) { throw 'Session collision' }
    foreach ($path in @($folder,$target)) { New-Item -ItemType Directory -Path $path | Out-Null }
    @{session=$session;trial=$Trial;pair0=$Pair0;pair1=$Pair1;first=$first;hash=$hash} |
        ConvertTo-Json | Set-Content -LiteralPath $plan -Encoding ascii
}
Write-Output "$session $Trial"
$interrupt=$InterruptArchive.IsPresent
for ($phase=0;$phase -lt $phases;$phase++) {
    if ($ResumeSession -and @(Get-ChildItem -LiteralPath $folder -Filter "$($phase)_*.done").Count -eq $roles) {
        foreach ($i in 0,1,2) {
            $status=(Get-Content -LiteralPath (Join-Path $folder "$($phase)_$i.done") -Raw).Trim()
            $allowed=if ($i -eq 2) { 'unavailable' } elseif (!$phase) { 'paused' } else { 'complete','conflict' }
            if ($status -notin $allowed) { throw 'Stopped phase cannot be resumed' }
        }
        continue
    }
    Assert-BenchIdle $root
    $profile=$session+'p'+$phase
    if ($ResumeSession -or (!$interrupt -and $InterruptArchive)) { $profile+='r'+[DateTime]::Now.ToString('HHmmssfff') }
    $generated=@()
    $baseId=[DateTime]::UtcNow.ToFileTimeUtc()
    for ($i=0;$i -lt $roles;$i++) {
        $chart=$template.Replace('WarmReplay','TickProbe')
        $chart=$chart -replace '(?m)^id=[0-9]+',('id='+($baseId+$i))
        $fields=@('<inputs>',"Session=$session","Trial=$Trial","Role=$i","Phase=$phase","First=$first","Pair0=$Pair0","Pair1=$Pair1",'</inputs>')
        $chart=$chart -replace '(?s)<inputs>.*?</inputs>',($fields -join [Environment]::NewLine)
        if (!$chart.Contains("Session=$session")) { throw 'Missing session' }
        $generated+=$chart
    }
    $launch=New-BenchLaunch $root $profile $session 'TickProbe' $generated (@('EURUSD')*$roles)
    try {
        $proc=Start-BenchTerminal $launch
        $timeout=if ($Trial -eq 'Live') { 390 } else { 100 }
        $elapsed=[Diagnostics.Stopwatch]::StartNew()
        while (@(Get-ChildItem -LiteralPath $folder -Filter "$($phase)_*.done").Count -lt $roles) {
            if ($proc.HasExited -or $elapsed.Elapsed.TotalSeconds -gt $timeout) { throw 'Trial interrupted' }
            if ($interrupt -and @(Get-ChildItem -LiteralPath $folder -Filter '0_*.tsv' |
                Where-Object { (Get-Content -LiteralPath $_.FullName -Tail 1) -match '^page\s+[1-9][0-9]{2}\s' }).Count -eq 2) { break }
            Start-Sleep -Milliseconds 250
        }
    } finally {
        Close-BenchLaunch $launch
        Get-ChildItem -LiteralPath $folder -File | Copy-Item -Destination $target
        Write-Output "Closed B $phase exit $($proc.ExitCode)"
    }
    if ($interrupt) {
        if (Test-Path -LiteralPath (Join-Path $folder '0_0.done')) { throw 'Interruption came too late' }
        $interrupt=$false
        $phase--
        continue
    }
    for ($i=0;$i -lt $roles;$i++) {
        $status=(Get-Content -LiteralPath (Join-Path $target "$($phase)_$i.done") -Raw).Trim()
        Write-Output "Role $i $status"
        $expected=if ($Trial -eq 'Survey') { 'survey' } elseif ($i -eq 2) { 'unavailable' } elseif (!$phase) { 'paused' } else { 'complete','conflict' }
        if ($status -notin $expected) { throw 'Check trial diagnostics' }
    }
}
if ($Trial -eq 'Survey') {
    Get-Content -LiteralPath (Join-Path $target '0_0.tsv') | Select-String '^survey' | ForEach-Object { $_.Line }
}
