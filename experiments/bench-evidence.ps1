# WARM-14. Keep the prior paths and file hashes in memory only.
function Read-BenchInventory([string]$Root) {
    $files=@{}
    foreach ($part in 'MQL5\Profiles\Charts','MQL5\Experts','MQL5\Files','TradeScopeChartArchive') {
        $base=Join-Path $Root $part
        if ($part -eq 'TradeScopeChartArchive' -and !(Test-Path -LiteralPath $base)) { continue }
        Assert-BenchPath $base
        foreach ($item in Get-ChildItem -LiteralPath $base -Recurse -Force -ErrorAction Stop) {
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked inventory entry' }
            if ($item.PSIsContainer) { continue }
            $name=[IO.Path]::GetRelativePath($Root,$item.FullName)
            $bytes=[IO.File]::ReadAllBytes($item.FullName)
            $hash=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes))
            $files[$name]=$hash+':'+$item.LastWriteTimeUtc.Ticks
        }
    }
    return $files
}

function Assert-BenchAttachment($Launch,[string]$Folder,[int]$Roles=11) {
    if ($Roles -notin 11,12) { throw 'Unexpected role count' }
    $program=[IO.Path]::GetFileNameWithoutExtension($Launch.Binary)
    $prefix=[IO.File]::ReadAllText((Join-Path $Folder 'ready_0.txt')).Split(':')[0]
    $watch=''
    for ($i=0;$i -lt $Roles;$i++) {
        $line=[IO.File]::ReadAllText((Join-Path $Folder "attached_$i.txt")).TrimEnd()
        $body=$line.Split('|')[0]
        $checksum=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::ASCII.GetBytes($body)))
        $expected="$($prefix):attached_$($i):$($Launch.Profile):$($program):"
        if ($line -cne "$body|$checksum" -or !$body.StartsWith($expected,[StringComparison]::Ordinal)) {
            throw 'Unexpected attachment or program'
        }
        $actual=$body.Substring($expected.Length)
        if ($actual -cnotmatch '^[A-F0-9]{64}\z' -or ($watch -and $watch -cne $actual)) {
            throw 'Inconsistent Market Watch'
        }
        $watch=$actual
    }
}

function Save-BenchEvidence($Launch,$Prior,[string]$Target,[int]$Roles=11) {
    $current=Read-BenchInventory $Launch.Root
    $profile=$Launch.Profile
    $changed=@($Prior.Keys | Where-Object { $current[$_] -cne $Prior[$_] }).Count
    $extra=@($current.Keys | Where-Object {
        !$Prior.ContainsKey($_) -and !$_.StartsWith("MQL5\Files\TradeScopeRestart\$profile\") -and
        !$_.StartsWith("TradeScopeChartArchive\$profile\")
    }).Count
    $archive=Join-Path $Launch.Root "TradeScopeChartArchive\$profile"
    $name=Split-Path -Leaf $Launch.Binary
    $hash=(Get-FileHash -LiteralPath (Join-Path $archive $name)).Hash
    $charts=@(Get-ChildItem -LiteralPath $archive -File -Filter '*.chr').Count
    $report=[ordered]@{
        session=$profile; program=[IO.Path]::GetFileNameWithoutExtension($name); binary=$hash
        profiles=$Launch.Guard.Profiles; charts=$Launch.Guard.Charts; experts=$Launch.Guard.Experts
        prior=$Prior.Count; changed=$changed; unexpected=$extra; archivedCharts=$charts
        exitCode=$Launch.Process.ExitCode
    }
    $report | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Target 'isolation.json') -Encoding ascii
    if ($changed -or $extra -or $charts -ne $Roles -or $report.exitCode -ne 0) {
        throw 'Check inventory and process evidence before another trial'
    }
}
