param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'
if ($Port -lt 1024 -or $Port -gt 65535) { throw 'Port must be between 1024 and 65535.' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$launcher = Join-Path $root 'launcher.py'
if (-not (Test-Path -LiteralPath $launcher)) { throw 'Claudex launcher is missing.' }
$python = (Get-Command python.exe -ErrorAction Stop).Source
$runtime = (& $python $launcher --prepare | Select-Object -Last 1).Trim()
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $runtime)) { throw 'Claudex runtime preparation failed.' }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$name = 'Claudex MCP v2'
$server = Join-Path $root 'server.py'
$action = New-ScheduledTaskAction -Execute $runtime -Argument ('-X utf8 "{0}" --http --port {1}' -f $server, $Port) -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -MultipleInstances IgnoreNew -StartWhenAvailable
$old = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($old) { throw "Task '$name' already exists. Inspect it before replacing it." }
$watchdogName = 'Claudex MCP v2 Watchdog'
if (Get-ScheduledTask -TaskName $watchdogName -ErrorAction SilentlyContinue) {
    throw "Task '$watchdogName' already exists. Inspect it before replacing it."
}
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Local Claudex MCP v2 HTTP engine and dashboard' | Out-Null
$watchdogScript = Join-Path $PSScriptRoot 'watchdog.ps1'
$watchdogAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -File "{0}" -Port {1}' -f $watchdogScript, $Port) -WorkingDirectory $root
$watchdogTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
$watchdogSettings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $watchdogName -Action $watchdogAction -Trigger $watchdogTrigger -Principal $principal -Settings $watchdogSettings -Description 'Restarts the local Claudex server when health fails' | Out-Null
Start-ScheduledTask -TaskName $name
Write-Output "Installed $name for $user. Check http://127.0.0.1:$Port/health"
