"""
lb-diagram-api - a single HTTP door to the diagram servers running on this machine.

Runs natively on the host (needs the `docker` CLI on PATH). Standard library only.

Endpoints
    GET  /health                     service status
    POST /plantuml/render            {source, format}          -> image bytes
    POST /structurizr/render         {dsl, format, keys}       -> JSON, one entry per view
    POST /structurizr/publish        {dsl}                     -> JSON, browsable URL
    POST /excalidraw/publish         {scene, name}             -> JSON, openable URL
    GET  /files/<path>               serves anything generated above

Every response is JSON except /plantuml/render (raw image) and /files (raw file).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# --- configuration ---------------------------------------------------------

API_PORT = int(os.environ.get("LB_DIAGRAM_API_PORT", "9230"))
PLANTUML_URL = os.environ.get("LB_PLANTUML_URL", "http://localhost:8080/plantuml")
STRUCTURIZR_URL = os.environ.get("LB_STRUCTURIZR_URL", "http://localhost:9210")
EXCALIDRAW_URL = os.environ.get("LB_EXCALIDRAW_URL", "http://localhost:9220")

HERE = os.path.dirname(os.path.abspath(__file__))
STRUCTURIZR_DATA = os.environ.get("LB_STRUCTURIZR_DATA", os.path.join(HERE, "data", "structurizr"))
OUT_DIR = os.environ.get("LB_DIAGRAM_OUT", os.path.join(HERE, "data", "out"))

STRUCTURIZR_CONTAINER = os.environ.get("LB_STRUCTURIZR_CONTAINER", "structurizr")
STRUCTURIZR_IMAGE = os.environ.get("LB_STRUCTURIZR_IMAGE", "structurizr/structurizr:latest")

FORMATS = {"png": "image/png", "svg": "image/svg+xml"}
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")

# --- helpers ---------------------------------------------------------------


def safe_name(name, fallback="diagram"):
    """Strip anything that could escape the output directory."""
    cleaned = SAFE_NAME.sub("-", (name or "").strip()).strip("-.")
    return cleaned or fallback


def render_plantuml(source, fmt):
    """Send PlantUML source to the PlantUML server and return the image bytes."""
    if fmt not in FORMATS:
        raise ValueError("format must be one of: %s" % ", ".join(sorted(FORMATS)))
    request = urllib.request.Request(
        "%s/%s" % (PLANTUML_URL, fmt),
        data=source.encode("utf-8"),
        headers={"Content-Type": "text/plain; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def docker(args, timeout=300):
    """Run a docker command and return (exit_code, combined_output)."""
    proc = subprocess.run(
        ["docker"] + args,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def wait_until_up(url, timeout=120):
    """Poll a URL until it answers, or give up."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=4) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(2)
    return False


def probe(url):
    """True when the URL answers at all (a 404 still means the server is alive)."""
    try:
        with urllib.request.urlopen(url, timeout=4) as response:
            return response.status == 200
    except urllib.error.HTTPError as err:
        return err.code < 500
    except Exception:
        return False


def public(local_url, base_url):
    """Rewrite a localhost URL so a machine on the LAN can reach it."""
    host = base_url.split("//", 1)[-1].split(":")[0]
    return re.sub(r"//(localhost|127\.0\.0\.1)", "//" + host, local_url)


# --- actions ---------------------------------------------------------------


def action_structurizr_render(payload, base_url):
    """Turn a Structurizr DSL into one image per view, via PlantUML."""
    dsl = payload.get("dsl")
    if not dsl:
        raise ValueError("'dsl' is required")
    fmt = payload.get("format", "png")
    if fmt not in FORMATS:
        raise ValueError("format must be one of: %s" % ", ".join(sorted(FORMATS)))
    include_keys = bool(payload.get("keys", False))

    job = "%s-%s" % (safe_name(payload.get("name"), "workspace"), uuid.uuid4().hex[:8])
    job_dir = os.path.join(OUT_DIR, "structurizr", job)
    os.makedirs(job_dir, exist_ok=True)
    with open(os.path.join(job_dir, "workspace.dsl"), "w", encoding="utf-8") as handle:
        handle.write(dsl)

    mount = job_dir.replace("\\", "/")
    code, output = docker([
        "run", "--rm",
        "-v", "%s:/ws" % mount,
        STRUCTURIZR_IMAGE,
        "export",
        "-workspace", "/ws/workspace.dsl",
        "-format", "plantuml",
        "-output", "/ws/puml",
    ])
    puml_dir = os.path.join(job_dir, "puml")
    if code != 0 or not os.path.isdir(puml_dir):
        raise RuntimeError("structurizr export failed:\n%s" % output[-2000:])

    views = []
    for filename in sorted(os.listdir(puml_dir)):
        if not filename.endswith(".puml"):
            continue
        if filename.endswith("-key.puml") and not include_keys:
            continue
        with open(os.path.join(puml_dir, filename), encoding="utf-8") as handle:
            image = render_plantuml(handle.read(), fmt)
        out_name = filename[: -len(".puml")] + "." + fmt
        with open(os.path.join(job_dir, out_name), "wb") as handle:
            handle.write(image)
        views.append({
            "view": filename[: -len(".puml")],
            "filename": out_name,
            "bytes": len(image),
            "url": "%s/files/structurizr/%s/%s" % (base_url, job, out_name),
        })

    if not views:
        raise RuntimeError("the DSL parsed but declares no view - add a `views { ... }` block")
    return {"job": job, "format": fmt, "views": views}


def action_structurizr_publish(payload, base_url):
    """Load a DSL into the live Structurizr server so a human can browse it."""
    dsl = payload.get("dsl")
    if not dsl:
        raise ValueError("'dsl' is required")

    os.makedirs(STRUCTURIZR_DATA, exist_ok=True)
    with open(os.path.join(STRUCTURIZR_DATA, "workspace.dsl"), "w", encoding="utf-8") as handle:
        handle.write(dsl)
    # The server caches the model in workspace.json and that copy wins over the
    # .dsl. It has to go, and the container has to restart, or nothing changes.
    cache = os.path.join(STRUCTURIZR_DATA, "workspace.json")
    if os.path.exists(cache):
        os.remove(cache)

    code, output = docker(["restart", STRUCTURIZR_CONTAINER], timeout=120)
    if code != 0:
        raise RuntimeError("could not restart %s:\n%s" % (STRUCTURIZR_CONTAINER, output[-1000:]))
    if not wait_until_up(STRUCTURIZR_URL + "/", timeout=150):
        raise RuntimeError("Structurizr restarted but never answered on %s" % STRUCTURIZR_URL)

    return {"published": True, "view_url": public(STRUCTURIZR_URL, base_url)}


def action_excalidraw_publish(payload, base_url):
    """Store an Excalidraw scene and hand back a URL that opens it."""
    scene = payload.get("scene")
    if scene is None:
        raise ValueError("'scene' is required")
    if isinstance(scene, str):
        scene = json.loads(scene)
    if isinstance(scene, list):
        scene = {"elements": scene}
    scene.setdefault("type", "excalidraw")
    scene.setdefault("version", 2)
    scene.setdefault("source", "lb-diagram-api")
    scene.setdefault("appState", {"viewBackgroundColor": "#ffffff", "gridSize": None})
    scene.setdefault("files", {})
    if not isinstance(scene.get("elements"), list):
        raise ValueError("scene.elements must be a list")

    name = safe_name(payload.get("name"), "sketch")
    if not name.endswith(".excalidraw"):
        name += ".excalidraw"
    folder = os.path.join(OUT_DIR, "excalidraw")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
        json.dump(scene, handle, ensure_ascii=False, indent=2)

    file_url = "%s/files/excalidraw/%s" % (base_url, name)
    return {
        "published": True,
        "elements": len(scene["elements"]),
        "file_url": file_url,
        "open_url": "%s/#url=%s" % (public(EXCALIDRAW_URL, base_url), file_url),
        "editor_url": public(EXCALIDRAW_URL, base_url),
    }


# --- HTTP plumbing ---------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server_version = "lb-diagram-api/1.0"

    def log_message(self, fmt, *args):
        sys.stdout.write("%s  %s\n" % (self.log_date_time_string(), fmt % args))
        sys.stdout.flush()

    # -- responses --

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_blob(self, data, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def base_url(self):
        host = self.headers.get("Host") or "localhost:%d" % API_PORT
        return "http://%s" % host

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    # -- routes --

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/health"):
            base = self.base_url()
            return self.send_json({
                "status": "ok",
                "api": "lb-diagram-api/1.0",
                "services": {
                    "plantuml": probe(PLANTUML_URL),
                    "structurizr": probe(STRUCTURIZR_URL + "/"),
                    "excalidraw": probe(EXCALIDRAW_URL + "/"),
                },
                "browse": {
                    "structurizr": public(STRUCTURIZR_URL, base),
                    "excalidraw": public(EXCALIDRAW_URL, base),
                },
            })
        if path.startswith("/files/"):
            return self.serve_file(path[len("/files/"):])
        return self.send_json({"error": "unknown path: %s" % path}, status=404)

    def serve_file(self, relative):
        parts = [safe_name(p) for p in relative.split("/") if p not in ("", ".", "..")]
        if not parts:
            return self.send_json({"error": "no file requested"}, status=404)
        target = os.path.join(OUT_DIR, *parts)
        if not os.path.isfile(target):
            return self.send_json({"error": "not found: %s" % relative}, status=404)
        types = {
            ".png": "image/png",
            ".svg": "image/svg+xml",
            ".json": "application/json",
            ".excalidraw": "application/json",
            ".puml": "text/plain; charset=utf-8",
            ".dsl": "text/plain; charset=utf-8",
        }
        extension = os.path.splitext(target)[1].lower()
        with open(target, "rb") as handle:
            self.send_blob(handle.read(), types.get(extension, "application/octet-stream"))

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            payload = self.read_json()
            if path == "/plantuml/render":
                source = payload.get("source")
                if not source:
                    raise ValueError("'source' is required")
                fmt = payload.get("format", "png")
                if fmt not in FORMATS:
                    raise ValueError("format must be one of: %s" % ", ".join(sorted(FORMATS)))
                return self.send_blob(render_plantuml(source, fmt), FORMATS[fmt])
            if path == "/structurizr/render":
                return self.send_json(action_structurizr_render(payload, self.base_url()))
            if path == "/structurizr/publish":
                return self.send_json(action_structurizr_publish(payload, self.base_url()))
            if path == "/excalidraw/publish":
                return self.send_json(action_excalidraw_publish(payload, self.base_url()))
            return self.send_json({"error": "unknown path: %s" % path}, status=404)
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", "replace")[:2000]
            self.send_json({"error": "upstream %s: %s" % (err.code, detail)}, status=502)
        except ValueError as err:
            self.send_json({"error": str(err)}, status=400)
        except Exception as err:  # noqa: BLE001 - the caller needs the reason, whatever it is
            self.send_json({"error": "%s: %s" % (type(err).__name__, err)}, status=500)


def main():
    if not shutil.which("docker"):
        print("WARNING: docker is not on PATH - /structurizr/* will fail.", file=sys.stderr)
    os.makedirs(OUT_DIR, exist_ok=True)
    server = ThreadingHTTPServer(("0.0.0.0", API_PORT), Handler)
    print("lb-diagram-api listening on http://0.0.0.0:%d" % API_PORT)
    print("  plantuml    %s" % PLANTUML_URL)
    print("  structurizr %s  (data: %s)" % (STRUCTURIZR_URL, STRUCTURIZR_DATA))
    print("  excalidraw  %s" % EXCALIDRAW_URL)
    print("  output      %s" % OUT_DIR)
    sys.stdout.flush()
    server.serve_forever()


if __name__ == "__main__":
    main()
