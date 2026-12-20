# Start a single isolated LoadProbe run after all ten investor-only charts report ready.
param(
    [Parameter(Mandatory)][string]$LabRoot,
    [Parameter(Mandatory)][int]$TerminalId,
    [Parameter(Mandatory)][long]$FirstTickMs,
    [Parameter(Mandatory)][string]$CpuFile,
    [switch]$Loopback,
    [switch]$Split
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $LabRoot).Path
$terminal = Get-Process -Id $TerminalId
if ($root -notmatch '\\TradeScopeLab_load_[^\\]+\\B$' -or
    $terminal.Path -ne (Join-Path $root 'terminal64.exe') -or $FirstTickMs -le 0) {
    throw 'Expected an isolated LoadProbe terminal and a valid reference timestamp'
}
$folder = Join-Path $root 'MQL5\Files\TradeScopeLab'
$duration = 1800000
if ($Loopback -and $Split) { throw 'Select only one network mode' }
if ($Loopback -or $Split) {
    $folder = Join-Path $root $(if ($Split) { 'MQL5\Files\TradeScopeSplit' } else { 'MQL5\Files\TradeScopeHTTP' })
    $duration = if ($Split) { 915000 } else { 1035000 }
    if ($Split -and (Get-ChildItem -LiteralPath $folder -File | Where-Object Name -Match '^(ok_|pending_|stage\.)')) {
        throw 'Expected an empty queue for this run'
    }
    if ((Get-Content -LiteralPath (Join-Path $folder 'http.tsv') -Tail 1) -notmatch '^\-1\tcheck:0:0\t1\t200\t\d+\t\d+\ttrue$') {
        throw 'Missing local WebRequest confirmation'
    }
}
$begin = Join-Path $folder 'begin.txt'
if ((Test-Path -LiteralPath $begin) -or (Test-Path -LiteralPath $CpuFile)) {
    throw 'Use an unused run folder and a new CPU output path'
}
foreach ($i in 0..9) {
    $file = Join-Path $folder "load_$i.tsv"
    if ((Get-Content -LiteralPath $file -First 1) -notmatch "^ready\t$i\t") {
        throw "Missing role $i"
    }
}
$start = [Environment]::TickCount64 + 6000
"elapsed_ms`tprocessors`tcpu_ms`tworking_bytes`tprivate_bytes" | Set-Content -Encoding ascii -LiteralPath $CpuFile
@("$start","$FirstTickMs") | Set-Content -Encoding ascii -LiteralPath $begin
while (!$terminal.HasExited) {
    $terminal.Refresh()
    $t = [Environment]::TickCount64 - $start
    if ($t -gt ($duration + 20000)) { break }
    $cpu = [long]$terminal.TotalProcessorTime.TotalMilliseconds
    "$t`t$([Environment]::ProcessorCount)`t$cpu`t$($terminal.WorkingSet64)`t$($terminal.PrivateMemorySize64)" |
        Add-Content -Encoding ascii -LiteralPath $CpuFile
    if ($t -gt ($duration + 1000)) { break }
    Start-Sleep -Milliseconds 980
}
if ($t -lt $duration) { throw 'Incomplete measurement' }
