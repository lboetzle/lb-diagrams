<#
.SYNOPSIS
    Starts lb-diagram-api, the single HTTP door to the diagram engines on this machine.

.DESCRIPTION
    Brings up the three Docker containers (PlantUML, Structurizr, Excalidraw) if they are
    not already running, then starts the API on port 9230.

    Run with -Install to register a scheduled task so it comes back after a reboot.

.EXAMPLE
    .\start-lb-diagram-api.ps1              # run in the foreground, Ctrl+C to stop
    .\start-lb-diagram-api.ps1 -Background  # start detached and check it answers
    .\start-lb-diagram-api.ps1 -Install     # register a scheduled task, then exit
#>
param(
    [switch]$Background,
    [switch]$Install,
    [switch]$SkipContainers
)

$ErrorActionPreference = 'Stop'

$here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$apiPath = Join-Path $here 'lb_diagram_api.py'
$compose = Join-Path $here 'docker-compose.yml'
$apiPort = if ($env:LB_DIAGRAM_API_PORT) { [int]$env:LB_DIAGRAM_API_PORT } else { 9230 }

function Get-PythonExe {
    foreach ($candidate in @('python', 'py')) {
        $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    throw "Python was not found on PATH. Install Python 3.8 or later."
}

if ($Install) {
    $python   = Get-PythonExe
    $action   = New-ScheduledTaskAction -Execute $python -Argument "`"$apiPath`"" -WorkingDirectory $here
    $trigger  = New-ScheduledTaskTrigger -AtLogOn
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
                                             -DontStopIfGoingOnBatteries `
                                             -StartWhenAvailable
    Register-ScheduledTask -TaskName 'lb-diagram-api' `
                           -Action $action -Trigger $trigger -Settings $settings `
                           -Description 'Diagram rendering API (PlantUML / Structurizr / Excalidraw)' `
                           -Force | Out-Null
    Write-Host "Scheduled task 'lb-diagram-api' registered - it starts at logon."
    Write-Host "Start it now with:  Start-ScheduledTask -TaskName lb-diagram-api"
    Write-Host "Note: this starts the API only. Docker Desktop must start on its own for"
    Write-Host "      the containers to come back."
    exit 0
}

if (-not $SkipContainers) {
    if (-not (Test-Path $compose)) { throw "docker-compose.yml not found next to this script." }
    Write-Host "Starting the diagram containers..."
    # docker compose writes progress to stderr; in PowerShell 5.1 that alone trips
    # $ErrorActionPreference = 'Stop', so relax it around the call itself.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    docker compose -f $compose up -d | Out-Null
    $code = $LASTEXITCODE
    $ErrorActionPreference = $previous
    if ($code -ne 0) { throw "docker compose exited with code $code. Is Docker Desktop running?" }
    Write-Host "  containers up"
}

$busy = Get-NetTCPConnection -LocalPort $apiPort -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Host "lb-diagram-api is already listening on port $apiPort."
    exit 0
}

$python = Get-PythonExe

if ($Background) {
    Start-Process -FilePath $python -ArgumentList "`"$apiPath`"" -WorkingDirectory $here -WindowStyle Hidden
    Start-Sleep -Seconds 3
    try {
        $health = Invoke-RestMethod -Uri "http://localhost:$apiPort/health" -TimeoutSec 15
    } catch {
        throw "The API did not answer on port $apiPort. Run without -Background to see why."
    }
    Write-Host "lb-diagram-api is up. Engines:"
    $health.services.PSObject.Properties | ForEach-Object {
        Write-Host ("  {0,-12} {1}" -f $_.Name, $(if ($_.Value) { 'up' } else { 'DOWN' }))
    }
    Write-Host ""
    Write-Host "Give the client machine one of these addresses:"
    Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.PrefixOrigin -ne 'WellKnown' -and $_.IPAddress -notlike '127.*' -and $_.InterfaceAlias -notlike 'vEthernet*' } |
        ForEach-Object { Write-Host ("  http://{0}:{1}   ({2})" -f $_.IPAddress, $apiPort, $_.InterfaceAlias) }
} else {
    Write-Host "Starting lb-diagram-api on port $apiPort (Ctrl+C to stop)..."
    & $python $apiPath
}
