#Requires -Version 7.0
# Windows only. The file is local and the token is encrypted with the Windows user's DPAPI.
[CmdletBinding()]
param([ValidateSet('Save', 'Check', 'List', 'Inspect', 'Charts')][string]$Mode = 'Check')
$ErrorActionPreference = 'Stop'
if (-not $IsWindows) { throw 'Requires Windows DPAPI' }
$endpoint = 'http://127.0.0.1:22346/mcp'
$root = Split-Path -Parent $PSScriptRoot
$folder = Join-Path $root 'private'
$file = Join-Path $folder 'mt5-mcp.local.json'
if ($Mode -eq 'Save') {
    git -C $root check-ignore -q -- private/mt5-mcp.local.json
    if ($LASTEXITCODE -ne 0) { throw 'Local config is not ignored by Git' }
    if (!(Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Path $folder | Out-Null }
    foreach ($item in @($folder,$file)) {
        if ((Test-Path -LiteralPath $item) -and
            ((Get-Item -LiteralPath $item).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Refusing redirected path'
        }
    }
    $secret = Read-Host -Prompt 'MT5 MCP token (hidden)' -AsSecureString
    try {
        if ($secret.Length -lt 16) { throw 'Token too short' }
        $cipher = ConvertFrom-SecureString -SecureString $secret
        @{url=$endpoint; dpapi=$cipher} | ConvertTo-Json |
            Set-Content -LiteralPath $file -Encoding utf8NoBOM
    } finally { $secret.Dispose() }
}

$config = Get-Content -LiteralPath $file -Raw | ConvertFrom-Json
if ($config.url -cne $endpoint) { throw 'Unexpected endpoint' }
$secret = ConvertTo-SecureString -String $config.dpapi
if ($Mode -in 'Save','Check') {
    $secret.Dispose()
    Write-Output 'Local DPAPI config readable'
    return
}

# Only send credentials to the installed MT5 process on loopback.
$listener = @(Get-NetTCPConnection -State Listen -LocalPort 22346 -LocalAddress 127.0.0.1)
if ($listener.Count -ne 1) { throw 'Expected one local MT5 server' }
$program = (Get-Process -Id $listener[0].OwningProcess).Path
if ($program -ne 'C:\Program Files\MetaTrader 5\terminal64.exe' -or
    (Get-AuthenticodeSignature -LiteralPath $program).Status -ne 'Valid') {
    throw 'Unexpected MCP listener'
}
$headers = @{Accept='application/json, text/event-stream'}
function Invoke-Mt5Metadata([string]$Method, $Params, [int]$Number) {
    $payload = @{jsonrpc='2.0'; method=$Method; params=$Params}
    if ($Number) { $payload.id = $Number }
    $response = Invoke-WebRequest -Method Post -Uri $endpoint -Headers $headers -NoProxy -MaximumRedirection 0 `
        -ContentType 'application/json' -Body ($payload | ConvertTo-Json -Depth 8 -Compress) `
        -TimeoutSec 10 -SkipHttpErrorCheck
    if ($response.StatusCode -notin 200,202,204) { throw "MT5 HTTP $($response.StatusCode)" }
    if ($response.Headers['Mcp-Session-Id']) {
        $headers['Mcp-Session-Id'] = [string]($response.Headers['Mcp-Session-Id'] | Select-Object -First 1)
    }
    if (!$Number) { return }
    $body = $response.Content
    if ($body -is [byte[]]) { $body = [Text.Encoding]::UTF8.GetString($body) }
    if ($body -match '(?m)^data:\s*(\{[^\r\n]+\})') { $body = $Matches[1] }
    $message = $body | ConvertFrom-Json -Depth 100
    if ($message.error -or $message.id -ne $Number) { throw "MT5 RPC failure $($message.error.code)" }
    return $message.result
}
try {
    $headers.Authorization = 'Bearer ' + ([Net.NetworkCredential]::new('', $secret)).Password
    $hello = Invoke-Mt5Metadata 'initialize' @{
        protocolVersion='2025-06-18'; capabilities=@{}; clientInfo=@{name='TradeScope';version='0.1'}
    } 1
    $headers['MCP-Protocol-Version'] = $hello.protocolVersion
    Invoke-Mt5Metadata 'notifications/initialized' @{} 0
    if ($Mode -eq 'Charts') {
        $result = Invoke-Mt5Metadata 'tools/call' @{name='list_open_charts';arguments=@{}} 2
        if ($result.isError) { throw 'Chart inventory unavailable' }
        $charts = $result.structuredContent
        if (!$charts) { $charts = $result.content[0].text | ConvertFrom-Json -NoEnumerate }
        if ($null -ne $charts.charts) { $charts = $charts.charts }
        if ($charts -isnot [array]) { throw 'Unexpected chart response format' }
        [pscustomobject]@{LocalCharts=$charts.Count}
        return
    }
    $next = @{}
    $tools = @()
    for ($page=2; $page -le 30; $page++) {
        $batch = Invoke-Mt5Metadata 'tools/list' $next $page
        $tools += @($batch.tools)
        if (!$batch.nextCursor) { break }
        $next = @{cursor=$batch.nextCursor}
    }
    if ($batch.nextCursor -or !$tools.Count) { throw 'Incomplete list' }
    if ($Mode -eq 'Inspect') {
        $tools | Where-Object name -in 'get_terminal_info','list_open_charts','get_terminal_journal','get_expert_journal' |
            ForEach-Object {
                [pscustomobject]@{Name=$_.name; Parameters=$_.inputSchema.properties.PSObject.Properties.Name -join ','
                    Required=$_.inputSchema.required -join ','; VPS=$_.description -match 'VPS|virtual hosting'}
            }
    } else {
        $tools | Select-Object -ExpandProperty name | Sort-Object -Unique
    }
} finally {
    $headers.Clear()
    $secret.Dispose()
}
