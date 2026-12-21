# Windows / PowerShell 7. Only for the dedicated portable demo B, before MT5 starts.
function Assert-BenchPath([string]$Path) {
    $item=Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked bench path' }
}

function Assert-BenchIdle([string]$Root) {
    $exe=Join-Path $Root 'terminal64.exe'
    if ($Root -notmatch '\\TradeScopeLab_load_[^\\]+\\B\z' -or
        (Resolve-Path -LiteralPath $Root -ErrorAction Stop).Path -ne $Root) { throw 'Expected portable B' }
    Assert-BenchPath (Split-Path -Parent $Root)
    foreach ($part in @('','terminal64.exe','Config','Config\common.ini','MQL5','MQL5\Experts',
                        'MQL5\Profiles','MQL5\Profiles\Charts','MQL5\Files')) {
        Assert-BenchPath (Join-Path $Root $part)
    }
    foreach ($part in 'MQL5\Files\TradeScopeRestart','MQL5\Files\TradeScopeTicks',
                       'MQL5\Profiles\Charts\TradeScopeWarmup','MQL5\Profiles\Charts\TradeScopeWarmup\chart01.chr') {
        $path=Join-Path $Root $part
        if (Test-Path -LiteralPath $path) { Assert-BenchPath $path }
    }
    if (Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object { !$_.Path -or $_.Path -eq $exe }) {
        throw 'B is running or cannot be distinguished'
    }
    $cfg=[IO.File]::ReadAllText((Join-Path $Root 'Config\common.ini'),[Text.Encoding]::Unicode)
    foreach ($rule in @(@('Common','Server','MetaQuotes-Demo'),@('Experts','Enabled','0'))) {
        $section,$key,$expected=$rule
        $blocks=[regex]::Matches($cfg,"(?im)^\s*\[$section\][ \t]*\r?\n([^\[]*)")
        if ($blocks.Count -ne 1) { throw 'Missing or duplicate section' }
        $values=[regex]::Matches($blocks[0].Groups[1].Value,"(?im)^[ \t]*$key[ \t]*=(.*)$")
        if ($values.Count -ne 1 -or $values[0].Groups[1].Value.Trim() -cne $expected) {
            throw 'Check demo profile and algo settings'
        }
    }
    if ($cfg -match '(?im)^\s*\[StartUp\]') { throw 'Unexpected startup configuration' }
}

function Get-BenchExpert([string]$Chart) {
    # Support the simple lab format only. Never return inputs, account data or chart text.
    $tags=[regex]::Matches($Chart,'(?im)^[ \t]*<([^>\r\n]+)>')
    foreach ($tag in $tags) {
        if ($tag.Groups[1].Value -cnotmatch '^/?(chart|expert|inputs|window|indicator|object)$') {
            throw 'Unknown chart component'
        }
    }
    $blocks=[regex]::Matches($Chart,'(?ms)^<expert>\r?\n(.*?)^</expert>\r?$')
    $paths=[regex]::Matches($Chart,'(?im)^[ \t]*path[ \t]*=[ \t]*([^\s\r\n][^\r\n]*)')
    if ($blocks.Count -gt 1 -or $paths.Count -ne $blocks.Count -or
        [regex]::Matches($Chart,'(?im)^[ \t]*</?expert>').Count -ne 2*$blocks.Count -or
        [regex]::Matches($Chart,'(?m)^<chart>\r?$').Count -ne 1 -or
        [regex]::Matches($Chart,'(?m)^</chart>\r?$').Count -ne 1) { throw 'Unsupported chart structure' }
    if (!$blocks.Count) { return }
    $body=$blocks[0].Groups[1].Value
    $path=$paths[0].Groups[1].Value
    if ($path -cnotmatch '^Experts\\([A-Za-z][A-Za-z0-9_]{0,62})\.ex5$') { throw 'Unexpected expert path' }
    $name=$Matches[1]
    if ($body -cnotmatch "(?m)^name=$name\r?$" -or $body -cnotmatch ('(?m)^path='+[regex]::Escape($path)+'\r?$') -or
        [regex]::Matches($body,'(?im)^[ \t]*name[ \t]*=').Count -ne 1) { throw 'Ambiguous expert' }
    return $name
}

function Enter-BenchGuard([string]$Root) {
    $ErrorActionPreference='Stop'
    Assert-BenchIdle $Root
    $charts=Join-Path $Root 'MQL5\Profiles\Charts'
    $templates=Join-Path $Root 'MQL5\Profiles\Templates'
    if (Test-Path -LiteralPath $templates) {
        Assert-BenchPath $templates
        if (Get-ChildItem -LiteralPath $templates -Force -Filter '*.tpl') { throw 'Unreviewed templates on B' }
    }
    if (Get-ChildItem -LiteralPath $charts -File -Force -Filter '*.chr') { throw 'Unscoped chart' }
    $profiles=@(Get-ChildItem -LiteralPath $charts -Directory -Force)
    if ($profiles.Count -ge 99) { throw 'Too many profiles on B' }
    $handles=[Collections.Generic.List[IO.FileStream]]::new()
    $experts=@{}
    $count=0
    $bindings=0
    try {
        foreach ($profile in $profiles) {
            Assert-BenchPath $profile.FullName
            foreach ($file in Get-ChildItem -LiteralPath $profile.FullName -Force) {
                if ($file.PSIsContainer -or $file.Extension -notin '.chr','.wnd' -or
                    ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected profile entry' }
                # Allow reading the existing charts, but prevent rewrites and replacement.
                $handles.Add([IO.File]::Open($file.FullName,'Open','Read','Read'))
                if ($file.Extension -ne '.chr') { continue }
                $count++
                $expert=Get-BenchExpert ([IO.File]::ReadAllText($file.FullName,[Text.Encoding]::Unicode))
                if ($expert) { $experts[$expert]=$true; $bindings++ }
            }
        }
        foreach ($name in $experts.Keys) {
            foreach ($extension in 'ex5','mq5') {
                $file=Join-Path $Root "MQL5\Experts\$name.$extension"
                if (!(Test-Path -LiteralPath $file -PathType Leaf)) {
                    if ($extension -eq 'mq5') { continue }
                    throw 'Missing prior program'
                }
                Assert-BenchPath $file
                # A non-sharing read handle also denies a second reader in another process.
                $handles.Add([IO.File]::Open($file,'Open','Read','None'))
            }
        }
        return [pscustomobject]@{Handles=$handles;Profiles=$profiles.Count;Charts=$count
            Bindings=$bindings;Experts=$experts.Count}
    } catch {
        foreach ($handle in $handles) { $handle.Dispose() }
        throw
    }
}

function Test-BenchReady([string]$Folder,[int]$Roles) {
    # Files in a newly created run folder. Reject mixed identities even at the right count.
    $items=@(Get-ChildItem -LiteralPath $Folder -Filter 'ready_*.txt' -File -ErrorAction Stop)
    if ($items.Count -lt $Roles) { return $false }
    if ($Roles -notin 11,12,13 -or $items.Count -ne $Roles) { throw 'Unexpected readiness count' }
    $context=''
    for ($i=0;$i -lt $Roles;$i++) {
        $path=Join-Path $Folder "ready_$i.txt"
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Missing readiness role' }
        Assert-BenchPath $path
        try { $message=[IO.File]::ReadAllText($path).TrimEnd() }
        catch [IO.IOException] { return $false } # Writer still holds its exclusive handle.
        if ($message -cnotmatch "^([0-9A-F]{64}):ready_$($i):1\|([0-9A-F]{64})\z") { throw 'Malformed readiness' }
        $prefix=$Matches[1]
        $payload=[Text.Encoding]::ASCII.GetBytes($message.Split('|')[0])
        $checksum=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($payload))
        if ($checksum -cne $Matches[2] -or ($context -and $context -cne $prefix)) { throw 'Inconsistent readiness' }
        $context=$prefix
    }
    return $true
}

function New-BenchLaunch([string]$Root,[string]$Profile,[string]$Session,[string]$Worker,
                         [string[]]$Charts,[string[]]$Symbols) {
    $ErrorActionPreference='Stop'
    if ($Worker -notin 'RecoverWarm','CascadeWarm','IntegrityWarm','SplitWarm','CostWarm','PrefetchWarm','JournalWarm','TailWarm','EntryWarm','RepairWarm','TickProbe' -or
        ($Worker -eq 'TickProbe' -and ($Session -cnotmatch '^Tick[0-9]{14}\z' -or
            $Profile -cnotmatch "^$($Session)p[01](r[0-9]{9})?\z" -or $Charts.Count -notin 1,3)) -or
        ($Worker -ne 'TickProbe' -and ($Session -cnotmatch '^Warm[0-9]{14}\z' -or $Session -cne $Profile -or
            $Charts.Count -ne @{RecoverWarm=12;CascadeWarm=13;SplitWarm=11;IntegrityWarm=11;CostWarm=11;PrefetchWarm=11;JournalWarm=12;TailWarm=12;EntryWarm=12;RepairWarm=12}[$Worker])) -or
        $Charts.Count -ne $Symbols.Count) { throw 'Unexpected launch plan' }
    $guard=Enter-BenchGuard $Root
    try {
        $aliasName='TS'+[Guid]::NewGuid().ToString('N').Substring(0,20)
        $dir=Join-Path $Root "MQL5\Profiles\Charts\$Profile"
        $archive=Join-Path $Root 'TradeScopeChartArchive'
        if (!(Test-Path -LiteralPath $archive)) { New-Item -ItemType Directory -Path $archive | Out-Null }
        Assert-BenchPath $archive
        if (Test-Path -LiteralPath (Join-Path $archive $Profile)) { throw 'Profile already archived' }
        $names=@()
        $rendered=@()
        for ($i=0;$i -lt $Charts.Count;$i++) {
            $chart=$Charts[$i]
            if ((Get-BenchExpert $chart) -cne $Worker) { throw 'Wrong worker' }
            foreach ($pair in @(@('Session',$Session),@('Role',"$i"),@('symbol',$Symbols[$i]))) {
                $key,$value=$pair
                $fields=[regex]::Matches($chart,"(?im)^[ \t]*$key[ \t]*=([^\r\n]+)")
                if ($fields.Count -ne 1 -or $fields[0].Groups[1].Value -cne $value) { throw 'Wrong chart assignment' }
            }
            $rendered+=$chart.Replace("name=$Worker","name=$aliasName").Replace("Experts\$Worker.ex5","Experts\$aliasName.ex5")
            $names+=('chart{0:00}.chr' -f ($i+1))
        }
        New-Item -ItemType Directory -Path $dir | Out-Null
        $source=Join-Path $PSScriptRoot "mql5\$Worker.ex5"
        $binary=Join-Path $Root "MQL5\Experts\$aliasName.ex5"
        [IO.File]::Copy($source,$binary,$false)
        $guard.Handles.Add([IO.File]::Open($binary,'Open','Read','Read'))
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $binary).Hash) {
            throw 'Worker copy mismatch'
        }
        for ($i=0;$i -lt $names.Count;$i++) {
            $path=Join-Path $dir $names[$i]
            [IO.File]::WriteAllText($path,$rendered[$i],[Text.Encoding]::Unicode)
            if ((Get-BenchExpert ([IO.File]::ReadAllText($path,[Text.Encoding]::Unicode))) -cne $aliasName) {
                throw 'Worker binding mismatch'
            }
        }
        [IO.File]::WriteAllLines((Join-Path $dir 'order.wnd'),[string[]]$names,[Text.Encoding]::Unicode)
        Assert-BenchIdle $Root
        return [pscustomobject]@{Guard=$guard;Root=$Root;Profile=$Profile;Binary=$binary;Process=$null}
    } catch {
        foreach ($handle in $guard.Handles) { $handle.Dispose() }
        throw
    }
}

function Start-BenchTerminal($Launch) {
    $exe=Join-Path $Launch.Root 'terminal64.exe'
    $Launch.Process=Start-Process -FilePath $exe -ArgumentList @('/portable',"/profile:$($Launch.Profile)") -WorkingDirectory $Launch.Root -WindowStyle Hidden -PassThru -ErrorAction Stop
    return $Launch.Process
}

function Close-BenchLaunch($Launch) {
    $ErrorActionPreference='Stop'
    $proc=$Launch.Process
    $root=$Launch.Root
    try {
        if ($proc -and !$proc.HasExited) {
            # A disconnected terminal can close a dialog first. Refresh the same process
            # before retrying, while retaining the guard on all earlier programs.
            for ($attempt=0;$attempt -lt 3 -and !$proc.HasExited;$attempt++) {
                $proc.Refresh()
                if ($proc.HasExited) { break }
                if ($proc.Path -ne (Join-Path $root 'terminal64.exe')) { throw 'Check test window B' }
                [void]$proc.CloseMainWindow()
                if ($proc.WaitForExit(20000)) { break }
            }
            if (!$proc.HasExited) { throw 'Check test window B' }
        }
    } finally {
        foreach ($handle in $Launch.Guard.Handles) { $handle.Dispose() }
    }
    Assert-BenchIdle $root
    $profile=$Launch.Profile
    if ($profile -cnotmatch '^(Warm[0-9]{14}|Tick[0-9]{14}p[01](r[0-9]{9})?)\z') { throw 'Wrong profile' }
    $dir=Join-Path $root "MQL5\Profiles\Charts\$profile"
    $archive=Join-Path $root 'TradeScopeChartArchive'
    $destination=Join-Path $archive $profile
    $binary=$Launch.Binary
    foreach ($path in $dir,$archive,$binary) {
        Assert-BenchPath $path
        if ((Resolve-Path -LiteralPath $path).Path -ne $path) { throw 'Unexpected archive path' }
    }
    if ((Split-Path -Parent $binary) -ne (Join-Path $root 'MQL5\Experts') -or
        (Split-Path -Leaf $binary) -cnotmatch '^TS[a-f0-9]{20}\.ex5\z' -or
        (Test-Path -LiteralPath $destination)) { throw 'Unsafe archive destination' }
    Move-Item -LiteralPath $dir -Destination $destination -ErrorAction Stop
    Move-Item -LiteralPath $binary -Destination $destination -ErrorAction Stop
}
