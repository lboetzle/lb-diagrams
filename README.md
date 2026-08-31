# lb-diagrams

**Render real diagram files from an AI agent, using diagram engines hosted on another machine.**

One machine on your network runs PlantUML, Structurizr and Excalidraw in Docker. Your agent —
Kiro, Claude Code, or any MCP client — sends diagram source over the network and gets back PNG
or SVG files written to its own disk, or a URL to a model it can open in a browser.

```
   Agent machine                          Server machine
   -------------                          --------------
   lb-diagram-* skills
          |
   lb_diagrams_mcp.py  ---- LAN :9230 -> lb-diagram-api
   (stdio MCP server)                         |
          |                                   +--> PlantUML     :8080
   files on disk  <--------------------       +--> Structurizr   :9210
   docs/diagrams/*.png                        +--> Excalidraw    :9220
```

Both roles can live on the same machine if you only want a local setup.

## Why

LLM agents write excellent PlantUML and Structurizr DSL. What they cannot do is *render* it —
so diagrams end up as untested text in a markdown file, and nobody notices when the syntax is
wrong. This closes that loop: the agent gets a real image back, or a real error message with a
line number.

## What you get

Four skills:

| Skill | Engine | Good for |
|---|---|---|
| `lb-diagram` | — | Entry point; picks the engine for you |
| `lb-diagram-uml` | PlantUML | Sequence, class, component, state, activity, deployment, ERD, mindmap, gantt, wireframe, standalone C4 |
| `lb-diagram-c4` | Structurizr | A C4 model producing several consistent views, kept as code |
| `lb-diagram-sketch` | Excalidraw | Hand-drawn sketches a human will rework |

Five MCP tools:

| Tool | What it does |
|---|---|
| `diagram_server_health` | Is the server reachable, and which engines are up |
| `render_plantuml` | PlantUML source → a PNG or SVG file on the agent machine |
| `render_structurizr` | Structurizr DSL → one image per declared view |
| `publish_structurizr` | Structurizr DSL → an interactive model in a browser |
| `publish_excalidraw` | Excalidraw scene → a URL that opens it, ready to edit |

## Requirements

| Where | What |
|---|---|
| Server machine | Docker, Python 3.8+, about 2 GB of disk for the images |
| Agent machine | Python 3.8+ — nothing else, the MCP server is standard library only |

No `pip install`, no Node, no build step, on either side.

---

# Install

## Part 1 — the server machine

### 1. Clone and start the engines

```bash
git clone https://github.com/lboetzle/lb-diagrams.git
cd lb-diagrams/server
docker compose up -d
```

First run pulls three images and takes a few minutes. All three are declared
`restart: unless-stopped`, so they come back after a reboot once Docker is running.

### 2. Start the API

The API is the single door the agent talks to. It runs natively — not in a container — because
it needs the `docker` CLI to drive Structurizr.

**Windows:**

```powershell
.\start-lb-diagram-api.ps1 -Background
```

**macOS / Linux:**

```bash
python3 lb_diagram_api.py &
```

Check it:

```bash
curl http://localhost:9230/health
```

Expected:

```json
{"status":"ok","services":{"plantuml":true,"structurizr":true,"excalidraw":true}}
```

### 3. Open the firewall

Skip this if the agent runs on the same machine. Otherwise the agent will simply time out —
this step is not optional.

**Windows**, in an **elevated** PowerShell:

```powershell
New-NetFirewallRule -DisplayName lb-diagram-api -Direction Inbound -Action Allow `
  -Protocol TCP -LocalPort 9230 -Profile Private -RemoteAddress LocalSubnet
New-NetFirewallRule -DisplayName lb-diagram-structurizr -Direction Inbound -Action Allow `
  -Protocol TCP -LocalPort 9210 -Profile Private -RemoteAddress LocalSubnet
New-NetFirewallRule -DisplayName lb-diagram-excalidraw -Direction Inbound -Action Allow `
  -Protocol TCP -LocalPort 9220 -Profile Private -RemoteAddress LocalSubnet
```

`-Profile Private -RemoteAddress LocalSubnet` keeps this to your own network. Check that the
network you are on is actually classified as Private, or the rules never apply:

```powershell
Get-NetConnectionProfile | Select-Object InterfaceAlias, NetworkCategory
```

**Linux (ufw):**

```bash
sudo ufw allow from 192.168.0.0/16 to any port 9230 proto tcp
sudo ufw allow from 192.168.0.0/16 to any port 9210 proto tcp
sudo ufw allow from 192.168.0.0/16 to any port 9220 proto tcp
```

Port 8080 stays closed on purpose — PlantUML is bound to loopback and the API reaches it from
inside the host.

### 4. Note the address

**Windows:**

```powershell
Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.PrefixOrigin -ne 'WellKnown' -and $_.IPAddress -notlike '127.*' } |
  Select-Object IPAddress, InterfaceAlias
```

**macOS / Linux:** `ip -4 addr` or `ifconfig`.

Ignore `172.x` addresses — those are Docker's internal networks and are useless from outside.
Reserve the address on your router if you can; otherwise you will have to update the client
config every time it moves.

### 5. Survive a reboot (optional)

**Windows:**

```powershell
.\start-lb-diagram-api.ps1 -Install
Start-ScheduledTask -TaskName lb-diagram-api
```

**Linux:** a small systemd unit running `python3 lb_diagram_api.py` does the job.

---

## Part 2 — the agent machine

### The short way (Windows)

One script does everything below: finds Python, checks the server answers, copies the skills,
merges the MCP entry into your existing config without touching other servers, and renders a
real diagram to prove the chain works.

```powershell
git clone https://github.com/lboetzle/lb-diagrams.git
cd lb-diagrams\client
.\install.ps1 -ServerUrl http://192.168.1.42:9230 -Workspace C:\code\my-project
```

Replace the address with your server's, and the workspace with the project you want to draw in.

| Option | Default | Meaning |
|---|---|---|
| `-ServerUrl` | `http://localhost:9230` | The server machine's API |
| `-Workspace` | current directory | The project to install into |
| `-Agent` | `kiro` | `kiro` or `claude` — decides where skills and config go |
| `-Scope` | `workspace` | `user` puts the config in your home directory instead (Kiro only) |
| `-OutputDir` | `./docs/diagrams` | Where rendered diagrams land |
| `-SkipVerify` | off | Skip the test render |

It is safe to run twice: it backs up any existing config, replaces only the `lb-diagrams`
entry, and leaves every other MCP server alone. If the server is unreachable it stops before
changing anything and tells you what to check.

Then restart your agent and ask it for a diagram. The manual steps below do the same thing by
hand, and are the route to follow on macOS and Linux.

### 1. Copy the MCP server

One file. Put it anywhere stable.

```powershell
New-Item -ItemType Directory -Force "$HOME\.kiro\mcp" | Out-Null
Copy-Item .\client\lb_diagrams_mcp.py "$HOME\.kiro\mcp\"
```

```bash
mkdir -p ~/.kiro/mcp && cp client/lb_diagrams_mcp.py ~/.kiro/mcp/
```

### 2. Register it

Merge this into `.kiro/settings/mcp.json` in your workspace, or into
`~/.kiro/settings/mcp.json` to have it everywhere. **Change the path and the IP address.**

```json
{
  "mcpServers": {
    "lb-diagrams": {
      "command": "python",
      "args": ["C:\\Users\\you\\.kiro\\mcp\\lb_diagrams_mcp.py"],
      "env": {
        "LB_DIAGRAM_API": "http://192.168.1.42:9230",
        "LB_DIAGRAM_OUT": "./docs/diagrams"
      },
      "disabled": false,
      "autoApprove": [
        "diagram_server_health",
        "render_plantuml",
        "render_structurizr"
      ]
    }
  }
}
```

- `args` must be an **absolute** path. Double backslashes on Windows, or forward slashes.
- `LB_DIAGRAM_API` is the server machine's address from step 4 above.
- `LB_DIAGRAM_OUT` is where rendered files land. A workspace-relative path like
  `./docs/diagrams` keeps images next to the docs that use them. Any call can override it.
- `autoApprove` lists the tools that only read or write locally. `publish_structurizr` and
  `publish_excalidraw` change shared server state, so they are left out on purpose.

If `python` is not on the agent's `PATH`, give the full interpreter path instead.

The same JSON works for Claude Code — put it in `.mcp.json`, or run
`claude mcp add lb-diagrams python /path/to/lb_diagrams_mcp.py`.

### 3. Install the skills

```powershell
Copy-Item -Recurse .\skills\lb-diagram*  .\.kiro\skills\
```

```bash
cp -r skills/lb-diagram* .kiro/skills/
```

For Claude Code, copy them into `.claude/skills/` instead.

### 4. Check it

Restart the agent so it picks up the MCP server, then ask for a diagram. It should call
`diagram_server_health` first and report three engines up.

Without an agent, straight from a terminal:

```bash
export LB_DIAGRAM_API=http://192.168.1.42:9230
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 ~/.kiro/mcp/lb_diagrams_mcp.py
```

That prints one JSON line listing the five tools.

---

## Which engine, in one line each

- **PlantUML** — one picture, one shot, layout done for you. The default choice.
- **Structurizr** — one model, many views that stay consistent. Worth it only when several
  views must agree with each other.
- **Excalidraw** — a picture meant to look provisional, that a human will move around by hand.

## Configuration

**Server** (`lb_diagram_api.py`), all optional:

| Variable | Default |
|---|---|
| `LB_DIAGRAM_API_PORT` | `9230` |
| `LB_PLANTUML_URL` | `http://localhost:8080/plantuml` |
| `LB_STRUCTURIZR_URL` | `http://localhost:9210` |
| `LB_EXCALIDRAW_URL` | `http://localhost:9220` |
| `LB_STRUCTURIZR_DATA` | `server/data/structurizr` |
| `LB_DIAGRAM_OUT` | `server/data/out` |
| `LB_STRUCTURIZR_CONTAINER` | `structurizr` |

**Client** (`lb_diagrams_mcp.py`):

| Variable | Default |
|---|---|
| `LB_DIAGRAM_API` | `http://localhost:9230` |
| `LB_DIAGRAM_OUT` | `./diagrams` |
| `LB_DIAGRAM_TIMEOUT` | `300` |

## Troubleshooting

| Symptom | Cause |
|---|---|
| "cannot reach the diagram server" | Server asleep, API not started, or the firewall rule is missing |
| Firewall rules added but still no connection | The network is classified Public, not Private |
| The agent does not list the tools | Wrong path in `args`, or the agent was not restarted |
| `HTTP 500 ... StructurizrDslParserException` | The DSL is wrong; the message names the line |
| The rendered image contains red error text | PlantUML syntax error — the image *is* the error report |
| Files land somewhere unexpected | `LB_DIAGRAM_OUT` is relative to the agent's working directory; use an absolute path |
| Structurizr shows an old model | Its cache won; see the note below |

## Things worth knowing before you rely on it

- **No authentication.** Anyone on the network can render a diagram and can replace the model
  published on Structurizr. Home or office LAN only — do not port-forward 9230.
- **Structurizr publishes one model at a time.** `publish_structurizr` replaces whatever was
  there. `render_structurizr` has no such limit; prefer it.
- **Structurizr caches the model.** It writes `workspace.json` next to `workspace.dsl` and that
  copy wins afterwards. Editing the `.dsl` alone changes nothing, even after a restart. The API
  handles this — it deletes the cache and restarts the container, about 17 seconds. Do the same
  by hand if you edit the file directly.
- **The `structurizr/lite` and `structurizr/cli` images are dead.** Both now print a migration
  notice and exit. This project uses `structurizr/structurizr` with the `local` and `export`
  commands.
- **Excalidraw stores drawings in the browser**, not on the server. A published scene opens as a
  fresh copy; anything worth keeping must be exported by the human.
- **The server must be awake.** Sleep produces a connection timeout, not a helpful error.
- **Generated files accumulate** in `server/data/out`. Nothing prunes it.

## Ports

| Port | Service | Exposed to the network |
|---|---|---|
| 8080 | PlantUML | no — loopback only |
| 9210 | Structurizr | yes |
| 9220 | Excalidraw | yes |
| 9230 | lb-diagram-api | yes |

## Layout

```
lb-diagrams/
  README.md                       this file
  server/                         runs on the server machine
    docker-compose.yml            the three engines
    lb_diagram_api.py             the HTTP API on port 9230
    start-lb-diagram-api.ps1      starts containers + API; -Install for autostart
  client/                         runs on the agent machine
    install.ps1                   one-shot installer: skills + config + verification
    lb_diagrams_mcp.py            the MCP server (stdio, standard library only)
    mcp.json.example              config to merge by hand
  skills/                         copy into .kiro/skills/ or .claude/skills/
    lb-diagram/                   entry point
    lb-diagram-uml/               + references/plantuml-cheatsheet.md
    lb-diagram-c4/                + references/structurizr-dsl-cheatsheet.md
    lb-diagram-sketch/            + references/excalidraw-scene-example.json
  docs/
    SERVER-SETUP.md               API surface and server reference
    CLIENT-SETUP.md               client reference
```

## Licence

MIT. See `LICENSE`.

Bundled projects keep their own licences: [PlantUML](https://plantuml.com) (GPL),
[Structurizr](https://structurizr.com) (Apache 2.0), [Excalidraw](https://excalidraw.com) (MIT).
