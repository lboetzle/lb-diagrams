# Client reference

Installation is in the [README](../README.md). This page is the reference for the tools and
for making the agent use them well.

## The tools

### `diagram_server_health`

No arguments. Reports whether the server is reachable and which engines are up. Call it once at
the start of a diagram task — it turns a confusing failure later into a clear one now.

### `render_plantuml`

| Argument | Required | Meaning |
|---|---|---|
| `source` | yes | Full PlantUML source, `@startuml` … `@enduml` |
| `filename` | no | Output name; the extension is added if missing |
| `format` | no | `png` (default) or `svg` |
| `output_dir` | no | Overrides `LB_DIAGRAM_OUT` for this call |

The source travels in the request body, so there is no URL-length limit — long diagrams are
fine. On a syntax error PlantUML returns an image containing the error text; the tool reports
the failure and the message names the line.

### `render_structurizr`

| Argument | Required | Meaning |
|---|---|---|
| `dsl` | yes | Full Structurizr DSL |
| `name` | no | Short slug used in file names |
| `format` | no | `png` (default) or `svg` |
| `include_legend` | no | Also export the legend image per view |
| `output_dir` | no | Overrides `LB_DIAGRAM_OUT` for this call |

One file per view declared in the `views` block. A DSL with no views is an error, not an empty
result.

### `publish_structurizr`

Takes `dsl`. Loads the model into the live Structurizr server and returns a browsable URL.

**The server holds one model at a time** — publishing replaces whatever was there. Say so when
handing over the URL. Takes about 17 seconds because the container restarts.

### `publish_excalidraw`

| Argument | Required | Meaning |
|---|---|---|
| `elements` | one of | List of Excalidraw element objects |
| `scene` | one of | A complete `.excalidraw` scene; wins over `elements` |
| `name` | no | File name for the scene |

Returns a URL of the form `http://server:9220/#url=…` that opens the scene ready to edit.
Excalidraw stores drawings in the browser, so the opened scene is a working copy — anything
worth keeping must be exported by the human.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `LB_DIAGRAM_API` | `http://localhost:9230` | The server's API |
| `LB_DIAGRAM_OUT` | `./diagrams` | Where rendered files land |
| `LB_DIAGRAM_TIMEOUT` | `300` | Seconds allowed per request |

`LB_DIAGRAM_OUT` is resolved against the agent's working directory. Use an absolute path if you
are unsure where that is.

The default timeout is generous on purpose: a Structurizr render starts a Java container, and a
publish restarts one.

## Testing without an agent

```bash
export LB_DIAGRAM_API=http://192.168.1.42:9230

# List the tools
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 lb_diagrams_mcp.py

# Call one
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"diagram_server_health","arguments":{}}}' \
  | python3 lb_diagrams_mcp.py
```

The server speaks newline-delimited JSON-RPC 2.0 on stdin/stdout. Logs go to stderr, so stdout
stays clean for the protocol.

## Using it with something other than Kiro

Any MCP client that can launch a stdio server works. For Claude Code:

```bash
claude mcp add lb-diagrams python /absolute/path/to/lb_diagrams_mcp.py \
  --env LB_DIAGRAM_API=http://192.168.1.42:9230
```

Skills go in `.claude/skills/` instead of `.kiro/skills/`. The skill files themselves are
plain markdown with YAML frontmatter and need no changes.

## Troubleshooting

| Symptom | Cause |
|---|---|
| "cannot reach the diagram server" | Server asleep, API not started, or firewall rule missing |
| The agent does not list the tools | Wrong path in `args`, or the agent was not restarted |
| `HTTP 500 ... StructurizrDslParserException` | The DSL is wrong; the message names the line |
| Rendered image contains red error text | PlantUML syntax error — the image *is* the report |
| `the DSL parsed but declares no view` | Add a `views { ... }` block with `include *` |
| Files land somewhere unexpected | `LB_DIAGRAM_OUT` is relative to the agent's working directory |
| Structurizr shows the previous model | Its cache won; publish again, which clears it |
