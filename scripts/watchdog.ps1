param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'
$task = Get-ScheduledTask -TaskName 'Claudex MCP v2' -ErrorAction Stop
$expected = (Resolve-Path (Join-Path $PSScriptRoot '..\server.py')).Path
$expectedHidden = (Resolve-Path (Join-Path $PSScriptRoot 'server-hidden.py')).Path
if (($task.Actions.Arguments -notlike "*$expected*" -and $task.Actions.Arguments -notlike "*$expectedHidden*") -or $task.Actions.Arguments -notlike "*--port $Port*") {
    throw 'Scheduled task does not match this Claudex server and port.'
}
try {
    $reply = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
    $manifest = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..')).Path 'plugin.json'
    $expectedVersion = (Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json).version
    if ($reply.status -eq 'ready' -and $reply.version -eq $expectedVersion) { return }
} catch { }
if ($task.State -eq 'Running') { Stop-ScheduledTask -TaskName 'Claudex MCP v2' }
Start-ScheduledTask -TaskName 'Claudex MCP v2'
