# Server reference

Installation is in the [README](../README.md). This page is the reference for what the server
actually exposes and how to operate it.

## The pieces

| Port | What | Reachable from the network? |
|---|---|---|
| 9230 | `lb-diagram-api` — the single door the MCP server calls | yes |
| 9210 | Structurizr — browsing a published model | yes |
| 9220 | Excalidraw — opening a published sketch | yes |
| 8080 | PlantUML — the rendering engine | no, bound to loopback |

The API runs natively rather than in a container, because publishing to Structurizr requires
deleting a cache file and running `docker restart`.

## API surface

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/health` | — | engine status and browse URLs |
| POST | `/plantuml/render` | `{source, format}` | raw image bytes |
| POST | `/structurizr/render` | `{dsl, name, format, keys}` | JSON, one entry per view, each with a URL |
| POST | `/structurizr/publish` | `{dsl}` | JSON with the browsable URL |
| POST | `/excalidraw/publish` | `{scene, name}` | JSON with the openable URL |
| GET | `/files/<path>` | — | any generated file |

`format` is `png` or `svg`. `keys` includes the Structurizr legend images, off by default.

URLs in responses are built from the request's `Host` header, so a client calling
`http://192.168.1.42:9230` gets back URLs on that same address rather than `localhost`.

### Examples

```bash
# Health
curl http://localhost:9230/health

# PlantUML -> PNG
curl -X POST http://localhost:9230/plantuml/render \
  -H 'Content-Type: application/json' \
  -d '{"source":"@startuml\nA -> B: hi\n@enduml","format":"png"}' \
  -o diagram.png

# Structurizr DSL -> one image per view
curl -X POST http://localhost:9230/structurizr/render \
  -H 'Content-Type: application/json' \
  -d @workspace.json
```

## How Structurizr rendering works

`render_structurizr` does not use the running Structurizr server. It writes the DSL to a job
folder, runs `structurizr/structurizr export -format plantuml` in a throwaway container, then
sends each generated `.puml` to the PlantUML server. This means:

- Rendering never disturbs whatever model is currently published.
- The output is styled by PlantUML, not by the Structurizr web renderer, so it looks slightly
  different from what the browser shows.
- Each render pulls the Java image once, then reuses it.

`publish_structurizr` is the other path: it writes `workspace.dsl` into the mounted data
folder, deletes the `workspace.json` cache, restarts the container and waits for it to answer.
About 17 seconds.

## Files on disk

```
server/data/structurizr/workspace.dsl     the published model
server/data/structurizr/workspace.json    its cache - deleted on every publish
server/data/out/structurizr/<job>/        rendered views, one folder per render
server/data/out/excalidraw/*.excalidraw   published scenes
```

Nothing prunes `server/data/out`. Delete it when it gets large; the API recreates what it needs.

## Operating

```bash
docker compose -f server/docker-compose.yml ps        # what is running
docker compose -f server/docker-compose.yml logs -f   # follow logs
docker compose -f server/docker-compose.yml restart   # restart the engines
docker compose -f server/docker-compose.yml down      # stop everything
```

The API prints one line per request to stdout. Run it in the foreground when diagnosing.

## Diagnosing a client that cannot connect

Work through this in order — it is almost always one of the first three:

1. Is the server machine awake? Sleep gives a timeout with no useful message.
2. `curl http://localhost:9230/health` **on the server** — is the API itself up?
3. Was the firewall step run, from an **elevated** prompt, and is the active network profile
   `Private`? `Get-NetConnectionProfile` on Windows.
4. `docker ps` — are all three containers running?
5. Are both machines on the same subnet? Guest Wi-Fi isolates clients from each other.
6. Has the server's IP address changed? Check it against `LB_DIAGRAM_API` on the client.

## Security

There is none, by design: this is a LAN tool. Anyone who can reach port 9230 can render a
diagram, can replace the model published on Structurizr, and can read anything under
`server/data/out`. Do not port-forward it, and do not run it on a network you do not control.

If you need it across the internet, put it behind a VPN or a tunnel with its own
authentication rather than adding a password here.
