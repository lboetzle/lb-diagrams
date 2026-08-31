<#
.SYNOPSIS
    Installs the lb-diagrams client: registers the MCP server and copies the skills
    into a workspace, then proves the whole chain works end to end.

.DESCRIPTION
    Run this from the cloned repository on the machine that hosts your agent.
    It does not modify the diagram server; it only wires this machine up to it.

    Steps, in order:
      1. find Python
      2. check the diagram server answers
      3. copy the four skills into the workspace
      4. merge the MCP entry into the agent's config, keeping existing servers
      5. render a real diagram to prove it works

.PARAMETER ServerUrl
    Address of lb-diagram-api on the server machine, e.g. http://192.168.1.42:9230
    Defaults to localhost, which is right only if the server runs on this machine.

.PARAMETER Workspace
    The project to install into. Defaults to the current directory.

.PARAMETER Agent
    'kiro' (default) or 'claude'. Decides where the skills and the config go.

.PARAMETER Scope
    'workspace' (default) puts the MCP config in the project.
    'user' puts it in your home directory so every project sees it. Kiro only.

.PARAMETER OutputDir
    Where rendered diagrams land, relative to the workspace. Default ./docs/diagrams

.EXAMPLE
    .\install.ps1 -ServerUrl http://192.168.1.42:9230 -Workspace C:\code\my-project

.EXAMPLE
    .\install.ps1 -ServerUrl http://192.168.1.42:9230 -Scope user
#>
[CmdletBinding()]
param(
    [string]$ServerUrl = 'http://localhost:9230',
    [string]$Workspace = (Get-Location).Path,
    [ValidateSet('kiro', 'claude')][string]$Agent = 'kiro',
    [ValidateSet('workspace', 'user')][string]$Scope = 'workspace',
    [string]$OutputDir = './docs/diagrams',
    [switch]$SkipVerify
)

$ErrorActionPreference = 'Stop'

$here     = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo     = Split-Path -Parent $here
$mcpFile  = Join-Path $here 'lb_diagrams_mcp.py'
$skillSrc = Join-Path $repo 'skills'
$ServerUrl = $ServerUrl.TrimEnd('/')

function Step($n, $text) { Write-Host ""; Write-Host "[$n] $text" -ForegroundColor Cyan }
function Ok($text)       { Write-Host "    OK  $text" -ForegroundColor Green }
function Info($text)     { Write-Host "    $text" }

Write-Host ""
Write-Host "lb-diagrams - client install" -ForegroundColor White
Write-Host "  repository : $repo"
Write-Host "  workspace  : $Workspace"
Write-Host "  server     : $ServerUrl"
Write-Host "  agent      : $Agent"

if (-not (Test-Path $mcpFile))  { throw "lb_diagrams_mcp.py not found - run this script from inside the cloned repository." }
if (-not (Test-Path $skillSrc)) { throw "skills folder not found at $skillSrc" }
if (-not (Test-Path $Workspace)) { throw "workspace not found: $Workspace" }

# --- 1. Python ---------------------------------------------------------------

Step 1 "Looking for Python"
$python = $null
foreach ($candidate in @('python', 'python3', 'py')) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) { $python = $cmd.Source; break }
}
if (-not $python) {
    throw "Python was not found on PATH. Install Python 3.8 or later from https://python.org and run this again."
}
$version = (& $python --version 2>&1) -join ''
Ok "$version at $python"

# --- 2. Reach the server -----------------------------------------------------

Step 2 "Checking the diagram server"
$health = $null
try {
    $health = Invoke-RestMethod -Uri "$ServerUrl/health" -TimeoutSec 15
} catch {
    Write-Host "    Could not reach $ServerUrl" -ForegroundColor Red
    Write-Host ""
    Write-Host "    Check, in this order:"
    Write-Host "      - is the server machine awake?"
    Write-Host "      - is lb-diagram-api running there?   curl http://localhost:9230/health"
    Write-Host "      - was the firewall opened for port 9230, from an elevated prompt?"
    Write-Host "      - are both machines on the same network? guest Wi-Fi isolates clients"
    Write-Host ""
    Write-Host "    If the address is simply wrong, re-run with the right one:"
    Write-Host "      .\install.ps1 -ServerUrl http://<server-ip>:9230" -ForegroundColor Yellow
    throw "diagram server unreachable"
}
Ok "server answered"
$health.services.PSObject.Properties | ForEach-Object {
    $state = if ($_.Value) { 'up' } else { 'DOWN' }
    $colour = if ($_.Value) { 'Green' } else { 'Red' }
    Write-Host ("        {0,-12} {1}" -f $_.Name, $state) -ForegroundColor $colour
}
$down = @($health.services.PSObject.Properties | Where-Object { -not $_.Value })
if ($down.Count -gt 0) {
    Write-Warning "Some engines are down. Install will continue, but those diagram types will fail."
}

# --- 3. Skills ---------------------------------------------------------------

Step 3 "Installing the skills"
$skillDir = if ($Agent -eq 'claude') { Join-Path $Workspace '.claude\skills' } else { Join-Path $Workspace '.kiro\skills' }
New-Item -ItemType Directory -Force -Path $skillDir | Out-Null
foreach ($skill in Get-ChildItem -Path $skillSrc -Directory) {
    Copy-Item -Path $skill.FullName -Destination $skillDir -Recurse -Force
    Info "$($skill.Name)"
}
Ok "four skills in $skillDir"

# --- 4. MCP config -----------------------------------------------------------

Step 4 "Registering the MCP server"
if ($Agent -eq 'claude') {
    $configPath = Join-Path $Workspace '.mcp.json'
} elseif ($Scope -eq 'user') {
    $configPath = Join-Path $HOME '.kiro\settings\mcp.json'
} else {
    $configPath = Join-Path $Workspace '.kiro\settings\mcp.json'
}
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $configPath) | Out-Null

if (Test-Path $configPath) {
    $backup = "$configPath.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
    Copy-Item $configPath $backup
    Info "existing config backed up to $(Split-Path -Leaf $backup)"
}

# The merge runs in Python: it keeps every server already declared, and only
# replaces the lb-diagrams entry. PowerShell 5.1 has no -AsHashtable, which makes
# a faithful round-trip of unknown JSON awkward.
$mergeScript = Join-Path ([System.IO.Path]::GetTempPath()) ("lb-merge-" + [guid]::NewGuid().ToString('N') + ".py")
@'
import json, os, sys

config_path, mcp_path, server_url, output_dir = sys.argv[1:5]

data = {}
if os.path.isfile(config_path):
    with open(config_path, encoding="utf-8-sig") as handle:
        text = handle.read().strip()
    if text:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            sys.exit("existing config is not valid JSON (%s) - fix or move it, then retry" % err)
if not isinstance(data, dict):
    sys.exit("existing config is not a JSON object")

servers = data.setdefault("mcpServers", {})
if not isinstance(servers, dict):
    sys.exit("'mcpServers' in the existing config is not an object")

existed = "lb-diagrams" in servers
servers["lb-diagrams"] = {
    "command": "python",
    "args": [mcp_path],
    "env": {
        "LB_DIAGRAM_API": server_url,
        "LB_DIAGRAM_OUT": output_dir,
        "LB_DIAGRAM_TIMEOUT": "300",
    },
    "disabled": False,
    "autoApprove": [
        "diagram_server_health",
        "render_plantuml",
        "render_structurizr",
    ],
}

with open(config_path, "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=2, ensure_ascii=False)
    handle.write("\n")

others = sorted(name for name in servers if name != "lb-diagrams")
print("replaced" if existed else "added")
print(len(others))
for name in others:
    print(name)
'@ | Set-Content -Path $mergeScript -Encoding utf8

try {
    $result = & $python $mergeScript $configPath $mcpFile $ServerUrl $OutputDir
    if ($LASTEXITCODE -ne 0) { throw ($result -join "`n") }
} finally {
    Remove-Item $mergeScript -Force -ErrorAction SilentlyContinue
}

$action = $result[0]
$otherCount = [int]$result[1]
Ok "lb-diagrams $action in $configPath"
if ($otherCount -gt 0) {
    Info "left untouched: $($result[2..($otherCount + 1)] -join ', ')"
}

# --- 5. Prove it works -------------------------------------------------------

if (-not $SkipVerify) {
    Step 5 "Rendering a test diagram"
    $probe = Join-Path ([System.IO.Path]::GetTempPath()) ("lb-probe-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $probe | Out-Null

    $source = "@startuml`ntitle lb-diagrams is working`nAgent -> Server: render this`nServer --> Agent: install-check.png`n@enduml"
    $request = @{
        jsonrpc = "2.0"; id = 1; method = "tools/call"
        params = @{
            name = "render_plantuml"
            arguments = @{ source = $source; filename = "install-check"; format = "png"; output_dir = $probe }
        }
    } | ConvertTo-Json -Depth 8 -Compress

    $requestFile = Join-Path $probe 'request.json'
    Set-Content -Path $requestFile -Value $request -Encoding utf8

    $env:LB_DIAGRAM_API = $ServerUrl
    # The MCP server logs to stderr by design. In PowerShell 5.1 any stderr from a
    # native command trips $ErrorActionPreference = 'Stop', so relax it for the call.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $reply = Get-Content $requestFile -Raw | & $python $mcpFile 2>$null
    $ErrorActionPreference = $previous

    $rendered = Join-Path $probe 'install-check.png'
    if ((Test-Path $rendered) -and ((Get-Item $rendered).Length -gt 0)) {
        Ok "rendered $((Get-Item $rendered).Length) bytes - the whole chain works"
        Info "sample: $rendered"
    } else {
        Write-Warning "The MCP server did not produce an image. Raw reply:"
        Write-Host $reply
        throw "verification failed"
    }
}

# --- done --------------------------------------------------------------------

Write-Host ""
Write-Host "Done." -ForegroundColor Green
Write-Host ""
Write-Host "  Next: restart $Agent so it picks up the new MCP server, then ask it for a diagram."
Write-Host "  Rendered files will land in $OutputDir inside the workspace."
Write-Host ""
Write-Host "  Browse published models at:"
if ($health.browse) {
    $health.browse.PSObject.Properties | ForEach-Object { Write-Host ("    {0,-12} {1}" -f $_.Name, $_.Value) }
}
Write-Host ""
