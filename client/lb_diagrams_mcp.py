#!/usr/bin/env python3
"""
lb-diagrams MCP server.

Runs on the machine that hosts your agent (Kiro, Claude Code, any MCP client).
Talks over the network to lb-diagram-api on the server machine, which drives
PlantUML, Structurizr and Excalidraw.

Standard library only - no pip install, any Python 3.8+.

Configuration (environment variables):
    LB_DIAGRAM_API      base URL of the API        default http://localhost:9230
    LB_DIAGRAM_OUT      where rendered files land  default ./diagrams
    LB_DIAGRAM_TIMEOUT  seconds per request        default 300

Set LB_DIAGRAM_API to the server machine's address, e.g. http://192.168.1.42:9230

Transport: stdio, newline-delimited JSON-RPC 2.0 (the MCP stdio transport).
Nothing but protocol messages ever goes to stdout; logs go to stderr.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("LB_DIAGRAM_API", "http://localhost:9230").rstrip("/")
OUT = os.environ.get("LB_DIAGRAM_OUT", os.path.join(os.getcwd(), "diagrams"))
TIMEOUT = int(os.environ.get("LB_DIAGRAM_TIMEOUT", "300"))

SERVER_NAME = "lb-diagrams"
SERVER_VERSION = "1.0.0"
DEFAULT_PROTOCOL = "2024-11-05"


def log(message):
    sys.stderr.write("[%s] %s\n" % (SERVER_NAME, message))
    sys.stderr.flush()


# --- talking to the laptop -------------------------------------------------


def api_get(path):
    with urllib.request.urlopen(API + path, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def api_post(path, payload, raw=False):
    request = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        body = response.read()
    return body if raw else json.loads(body.decode("utf-8"))


def download(url, target):
    """Fetch a file the API generated. Its URL points at the API's own host."""
    parsed = urllib.parse.urlparse(url)
    api_host = urllib.parse.urlparse(API)
    # The API fills URLs in from the Host header; force our configured host so
    # a "localhost" answer does not send us looking at the wrong machine.
    url = urllib.parse.urlunparse(parsed._replace(netloc=api_host.netloc,
                                                  scheme=api_host.scheme))
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
        data = response.read()
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    with open(target, "wb") as handle:
        handle.write(data)
    return len(data)


def describe_api_error(err):
    if isinstance(err, urllib.error.HTTPError):
        try:
            detail = json.loads(err.read().decode("utf-8")).get("error", "")
        except Exception:
            detail = ""
        return "the diagram server refused the request (HTTP %s). %s" % (err.code, detail)
    if isinstance(err, urllib.error.URLError):
        return (
            "cannot reach the diagram server at %s (%s). Is the server machine awake, "
            "is lb-diagram-api running, and is port 9230 open in its firewall?"
            % (API, err.reason)
        )
    return "%s: %s" % (type(err).__name__, err)


def output_path(output_dir, filename):
    folder = output_dir or OUT
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, filename)


# --- tools -----------------------------------------------------------------


def tool_health(_args):
    status = api_get("/health")
    lines = ["Diagram server: %s" % API]
    for name, up in sorted(status.get("services", {}).items()):
        lines.append("  %-12s %s" % (name, "up" if up else "DOWN"))
    for name, url in sorted(status.get("browse", {}).items()):
        lines.append("  browse %s: %s" % (name, url))
    lines.append("Local output directory: %s" % OUT)
    return "\n".join(lines)


def tool_render_plantuml(args):
    source = args["source"]
    fmt = args.get("format", "png")
    filename = args.get("filename") or "diagram"
    if not filename.endswith("." + fmt):
        filename += "." + fmt
    image = api_post("/plantuml/render", {"source": source, "format": fmt}, raw=True)
    target = output_path(args.get("output_dir"), filename)
    with open(target, "wb") as handle:
        handle.write(image)
    return "Rendered %d bytes to %s" % (len(image), target)


def tool_render_structurizr(args):
    payload = {
        "dsl": args["dsl"],
        "format": args.get("format", "png"),
        "name": args.get("name", "workspace"),
        "keys": bool(args.get("include_legend", False)),
    }
    result = api_post("/structurizr/render", payload)
    lines = ["Exported %d view(s) from the Structurizr model:" % len(result["views"])]
    for view in result["views"]:
        target = output_path(args.get("output_dir"), view["filename"])
        size = download(view["url"], target)
        lines.append("  %-34s -> %s (%d bytes)" % (view["view"], target, size))
    return "\n".join(lines)


def tool_publish_structurizr(args):
    result = api_post("/structurizr/publish", {"dsl": args["dsl"]})
    return (
        "Model loaded into the live Structurizr server.\n"
        "Open it in a browser: %s\n"
        "Note: the server holds one model at a time - publishing again replaces this one."
        % result["view_url"]
    )


def tool_publish_excalidraw(args):
    scene = args.get("scene")
    if isinstance(scene, str):
        scene = json.loads(scene)
    if scene is None:
        scene = {"elements": args.get("elements", [])}
    result = api_post("/excalidraw/publish", {"scene": scene, "name": args.get("name", "sketch")})
    return (
        "Published %d element(s).\n"
        "Open in Excalidraw: %s\n"
        "Raw scene file: %s"
        % (result["elements"], result["open_url"], result["file_url"])
    )


TOOLS = [
    {
        "name": "diagram_server_health",
        "description": (
            "Check that the diagram server on the LAN is reachable and report which "
            "engines (PlantUML, Structurizr, Excalidraw) are up. Run this first when "
            "anything else fails."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "handler": tool_health,
    },
    {
        "name": "render_plantuml",
        "description": (
            "Render PlantUML source into a PNG or SVG file on this machine. Covers "
            "sequence, class, component, state, activity, deployment, ER, mindmap, "
            "gantt and wireframe diagrams, plus C4 via '!include <C4/C4_Container>'. "
            "Use this for any one-off diagram. Source must start with @startuml (or "
            "@startmindmap, @startgantt, @startsalt) and end with the matching @end tag."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Full PlantUML source, @startuml ... @enduml"},
                "filename": {"type": "string", "description": "Output file name, e.g. 'login-sequence'. The extension is added if missing."},
                "format": {"type": "string", "enum": ["png", "svg"], "description": "Image format. Default png. Use svg for docs that need to scale."},
                "output_dir": {"type": "string", "description": "Directory to write into. Defaults to LB_DIAGRAM_OUT."},
            },
            "required": ["source"],
        },
        "handler": tool_render_plantuml,
    },
    {
        "name": "render_structurizr",
        "description": (
            "Render a Structurizr DSL workspace into one image per declared view and "
            "save them on this machine. Use this for C4 architecture models where one "
            "model must produce several consistent views (context, container, "
            "component, deployment). The DSL must declare a 'views { ... }' block."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dsl": {"type": "string", "description": "Full Structurizr DSL, starting with 'workspace \"Name\" {'"},
                "name": {"type": "string", "description": "Short slug used in file names, e.g. 'payments-platform'."},
                "format": {"type": "string", "enum": ["png", "svg"], "description": "Image format. Default png."},
                "include_legend": {"type": "boolean", "description": "Also export the legend/key image for each view. Default false."},
                "output_dir": {"type": "string", "description": "Directory to write into. Defaults to LB_DIAGRAM_OUT."},
            },
            "required": ["dsl"],
        },
        "handler": tool_render_structurizr,
    },
    {
        "name": "publish_structurizr",
        "description": (
            "Load a Structurizr DSL into the live Structurizr server so a human can "
            "browse the model interactively in a browser (pan, zoom, drill down between "
            "views). Returns the URL. The server holds ONE model at a time, so publishing "
            "replaces whatever was there. Use render_structurizr when you want image files."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dsl": {"type": "string", "description": "Full Structurizr DSL."},
            },
            "required": ["dsl"],
        },
        "handler": tool_publish_structurizr,
    },
    {
        "name": "publish_excalidraw",
        "description": (
            "Publish an Excalidraw scene and return a URL that opens it, ready to edit, "
            "in the self-hosted Excalidraw. Use this for sketches, whiteboard-style "
            "diagrams and anything a human should redraw by hand afterwards. Pass either "
            "'elements' (a list of Excalidraw element objects) or a full 'scene' object."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "elements": {"type": "array", "items": {"type": "object"}, "description": "Excalidraw elements. Each needs at least id, type, x, y, width, height."},
                "scene": {"type": "object", "description": "A complete .excalidraw scene object. Overrides 'elements' when given."},
                "name": {"type": "string", "description": "File name for the scene, e.g. 'onboarding-sketch'."},
            },
        },
        "handler": tool_publish_excalidraw,
    },
]

BY_NAME = {tool["name"]: tool for tool in TOOLS}
PUBLIC_TOOLS = [{k: v for k, v in tool.items() if k != "handler"} for tool in TOOLS]


# --- JSON-RPC loop ---------------------------------------------------------


def reply(message_id, result=None, error=None):
    message = {"jsonrpc": "2.0", "id": message_id}
    if error is not None:
        message["error"] = error
    else:
        message["result"] = result
    sys.stdout.write(json.dumps(message) + "\n")
    sys.stdout.flush()


def handle(message):
    method = message.get("method")
    message_id = message.get("id")

    if message_id is None:
        return  # a notification - nothing to answer

    if method == "initialize":
        requested = (message.get("params") or {}).get("protocolVersion") or DEFAULT_PROTOCOL
        return reply(message_id, {
            "protocolVersion": requested,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        })

    if method == "ping":
        return reply(message_id, {})

    if method == "tools/list":
        return reply(message_id, {"tools": PUBLIC_TOOLS})

    if method == "tools/call":
        params = message.get("params") or {}
        tool = BY_NAME.get(params.get("name"))
        if tool is None:
            return reply(message_id, error={"code": -32602, "message": "unknown tool: %s" % params.get("name")})
        try:
            text = tool["handler"](params.get("arguments") or {})
            return reply(message_id, {"content": [{"type": "text", "text": text}], "isError": False})
        except KeyError as err:
            text = "missing required argument: %s" % err
        except Exception as err:  # noqa: BLE001 - the agent needs to read the reason
            text = describe_api_error(err)
        log(text)
        return reply(message_id, {"content": [{"type": "text", "text": text}], "isError": True})

    if method in ("resources/list", "prompts/list"):
        return reply(message_id, {"resources": [], "prompts": []})

    reply(message_id, error={"code": -32601, "message": "method not found: %s" % method})


def main():
    log("ready - API %s, output %s" % (API, OUT))
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as err:
            log("bad JSON on stdin: %s" % err)
            continue
        try:
            handle(message)
        except Exception as err:  # noqa: BLE001 - never let the loop die
            log("handler crashed: %s" % err)
            if message.get("id") is not None:
                reply(message["id"], error={"code": -32603, "message": str(err)})


if __name__ == "__main__":
    main()
