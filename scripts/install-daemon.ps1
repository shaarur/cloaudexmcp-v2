param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'
if ($Port -lt 1024 -or $Port -gt 65535) { throw 'Port must be between 1024 and 65535.' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$launcher = Join-Path $root 'launcher.py'
if (-not (Test-Path -LiteralPath $launcher)) { throw 'Claudex launcher is missing.' }
$python = (Get-Command python.exe -ErrorAction Stop).Source
$runtime = (& $python $launcher --prepare | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $runtime)) { throw 'Claudex runtime preparation failed.' }
$runtimeHidden = Join-Path (Split-Path -Parent $runtime) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $runtimeHidden)) { throw 'Console-free Python runtime is missing.' }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$name = 'Claudex MCP v2'
$server = Join-Path $root 'server.py'
$serverHidden = Join-Path $PSScriptRoot 'server-hidden.py'
$action = New-ScheduledTaskAction -Execute $runtimeHidden -Argument ('-X utf8 "{0}" --http --port {1}' -f $serverHidden, $Port) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -MultipleInstances IgnoreNew -StartWhenAvailable
$old = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
$watchdogName = 'Claudex MCP v2 Watchdog'
$oldWatchdog = Get-ScheduledTask -TaskName $watchdogName -ErrorAction SilentlyContinue
if ($old -and (($old.Actions.Arguments -notlike "*$server*" -and $old.Actions.Arguments -notlike "*$serverHidden*") -or $old.Actions.Arguments -notlike "*--port $Port*")) {
    throw "Task '$name' belongs to a different server or port; inspect it before updating."
}
if ($oldWatchdog -and ($oldWatchdog.Actions.Arguments -notlike "*$PSScriptRoot*" -or $oldWatchdog.Actions.Arguments -notlike "*--port $Port*" -and $oldWatchdog.Actions.Arguments -notlike "*-Port $Port*")) {
    throw "Task '$watchdogName' belongs to a different server or port; inspect it before updating."
}
if ($old) {
    if ($old.State -eq 'Running') { Stop-ScheduledTask -TaskName $name }
    Set-ScheduledTask -TaskName $name -Action $action | Out-Null
} else {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Local Claudex MCP v2 HTTP engine and dashboard' | Out-Null
}
$watchdogScript = Join-Path $PSScriptRoot 'watchdog-hidden.py'
$watchdogAction = New-ScheduledTaskAction -Execute $runtimeHidden -Argument ('-X utf8 "{0}" --port {1}' -f $watchdogScript, $Port) -WorkingDirectory $root
$watchdogTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
$watchdogSettings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
if ($oldWatchdog) {
    Set-ScheduledTask -TaskName $watchdogName -Action $watchdogAction | Out-Null
} else {
    Register-ScheduledTask -TaskName $watchdogName -Action $watchdogAction -Trigger $watchdogTrigger -Principal $principal -Settings $watchdogSettings -Description 'Restarts the local Claudex server when health fails' | Out-Null
}
Start-ScheduledTask -TaskName $name
Write-Output "Installed or updated $name for $user. Check http://127.0.0.1:$Port/health"
