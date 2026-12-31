"""Serve a read-only dashboard backed by snapshots from the local PAIR broker."""

from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading


ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "/dashboard.js": ("dashboard.js", "text/javascript; charset=utf-8"),
}
ENGINE_NAMES = {"ollama": "Ollama", "llamacpp": "llama.cpp", "lmstudio": "LM Studio", "vllm": "vLLM"}
JOB_LIMIT = 20
JOB_GROUPS = {
    "pending": "active", "queued": "active", "running": "active",
    "completed": "completed", "failed": "failed",
    "canceled": "cancelled", "cancelled": "cancelled",
}
UNAVAILABLE = (503, b'{"error":"PAIR status is temporarily unavailable"}')


def model_inventory(inventory, engine):
    available = inventory.get("modelsByEngine", {}).get(engine)
    downloaded = inventory.get("downloadedByEngine", {}).get(engine)
    loaded = inventory.get("loadedByEngine", {}).get(engine)
    if available is None and downloaded is None and loaded is None:
        return None
    return [
        {"name": name, "loaded": None if loaded is None else name in loaded}
        for name in sorted(set((available or []) + (downloaded or []) + (loaded or [])), key=str.casefold)
    ]


def recent_jobs(workloads, names):
    counts = dict.fromkeys(JOB_GROUPS.values(), 0)
    recent, history = [], []
    ordered = sorted(workloads, key=lambda job: job.get("createdAt") or 0, reverse=True)
    for index, job in enumerate(ordered):
        group = JOB_GROUPS.get(job.get("state"))
        if group:
            counts[group] += 1
        # Retain enough entries for any combination of filters to fill the list.
        in_history = group is not None and counts[group] <= JOB_LIMIT
        if index >= JOB_LIMIT and not in_history:
            continue
        entry = {
            "model": job.get("model"),
            "engine": ENGINE_NAMES.get(job.get("engine"), job.get("engine")),
            "state": job.get("state"),
            "group": group,
            "from": names.get(job.get("originatedFrom")),
            "ranOn": names.get(job.get("scheduledOn")),
            "time": job.get("completedAt") or job.get("startedAt") or job.get("createdAt"),
        }
        if index < JOB_LIMIT:
            recent.append(entry)
        if in_history:
            history.append(entry)
    return {
        "jobs": recent, "jobHistory": history, "jobCounts": counts,
        "jobLimit": JOB_LIMIT, "jobTotal": len(workloads), "activeJobs": counts["active"],
    }


def snapshot(rpc, engines):
    def read(method, params=None):
        return rpc(method, params, timeout=5)

    identity = read("cluster:get-node-id")
    members = read("nodes:get-initial")["nodes"]
    peers = {
        node["hostUuid"]: node for node in read("discovery:get-nodes")["nodes"]
        if node.get("hostUuid") and node.get("identityVerification") == "pinned" and node.get("trusted")
    }
    local_id = identity["nodeUuid"]
    local_name = identity["name"]
    names = {node["nodeUuid"]: node["name"] for node in members if node.get("nodeUuid")}
    names[local_id] = local_name
    nodes = [{
        "name": local_name, "local": True, "online": True,
        "membership": "member" if identity.get("clusterId") else "unpaired",
        "inventory": [],
    }]
    for member in members:
        if member.get("nodeUuid") == local_id:
            continue
        peer = peers.get(member.get("nodeUuid"), {})
        peer_engines = {}
        if peer:
            try:
                result = read("engine:remote-get-installed", {"node": peer["hostUuid"]})
                peer_engines = {engine["engine"]: engine for engine in result["engines"] if engine.get("installed")}
            except (OSError, RuntimeError):
                # A peer can still advertise inventory while a status read is unavailable.
                pass
        inventory = []
        for engine, label in ENGINE_NAMES.items():
            models = model_inventory(peer, engine)
            state = peer_engines.get(engine, {})
            if state or models is not None:
                inventory.append({
                    "name": label, "models": models, "installed": state.get("installed"),
                    "running": state.get("running"), "healthy": state.get("healthy"),
                })
        nodes.append({
            "name": member["name"], "local": False, "online": bool(peer),
            "membership": member["state"], "inventory": inventory,
        })

    installed = {status["engine"]: status for status in read("engine:get-installed")["engines"]}
    models = read("engine:models")
    local_engines = []
    for engine in engines:
        status = installed.get(engine, {})
        proxy = read(f"{engine}-proxy:get-status")
        local_engines.append({
            "name": ENGINE_NAMES[engine],
            "installed": status.get("installed"),
            "running": status.get("running"),
            "healthy": status.get("healthy"),
            "backendPort": status.get("port") or None,
            "proxyPort": proxy.get("port") if proxy.get("ready") else None,
            "models": model_inventory(models, engine),
        })

    workloads = read("workloads:get-initial")["workloads"]
    return {
        "name": local_name,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "nodes": nodes,
        "engines": local_engines,
        **recent_jobs(workloads, names),
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def do_GET(self):
        if self.path == "/api/status":
            status, body = self.server.snapshot
            self.respond(status, "application/json", body)
        elif self.path in self.server.assets:
            content_type, body = self.server.assets[self.path]
            self.respond(200, content_type, body)
        else:
            self.respond(404, "text/plain", b"Not found\n")

    do_HEAD = do_GET

    def do_POST(self):
        self.respond(405, "text/plain", b"Read only\n")

    def respond(self, status, content_type, body):
        self.send_response(status)
        if status == 405:
            self.send_header("Allow", "GET, HEAD")
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_message(self, *_):
        # Polling clients do not need a container log entry for each refresh.
        pass


@contextmanager
def serve_dashboard(port, rpc, engines, host="0.0.0.0"):
    try:
        server = ThreadingHTTPServer((host, port), DashboardHandler)
    except OSError as error:
        print(f"PAIR dashboard could not listen on TCP {port}: {error}", file=sys.stderr)
        yield
        return
    with server:
        directory = Path(__file__).with_name("web")
        server.assets = {
            route: (media, (directory / filename).read_bytes())
            for route, (filename, media) in ASSETS.items()
        }
        server.snapshot = UNAVAILABLE
        stop = threading.Event()

        def refresh():
            while not stop.is_set():
                try:
                    server.snapshot = (200, json.dumps(snapshot(rpc, engines)).encode())
                except (OSError, RuntimeError, KeyError, TypeError, ValueError):
                    server.snapshot = UNAVAILABLE
                stop.wait(5)

        threading.Thread(target=refresh, daemon=True).start()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"PAIR dashboard listening on http://{host}:{server.server_port}", file=sys.stderr)
        try:
            yield server.server_port
        finally:
            stop.set()
            server.shutdown()
