"""Serve a read-only dashboard backed by snapshots from the local PAIR broker."""

from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import threading
from urllib.parse import parse_qs


ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "/dashboard-models.js": ("dashboard-models.js", "text/javascript; charset=utf-8"),
    "/dashboard.js": ("dashboard.js", "text/javascript; charset=utf-8"),
}
ENGINE_NAMES = {"ollama": "Ollama", "llamacpp": "llama.cpp", "lmstudio": "LM Studio", "vllm": "vLLM"}
JOB_LIMIT = 20
JOB_GROUPS = {
    "pending": "active", "queued": "active", "running": "active",
    "completed": "completed", "failed": "failed",
    "canceled": "cancelled", "cancelled": "cancelled",
}
JOB_STATUSES = frozenset(JOB_GROUPS.values())
UNAVAILABLE = (503, b'{"error":"PAIR status is temporarily unavailable"}')


def model_inventory(inventory, engine, routes=None):
    available = inventory.get("modelsByEngine", {}).get(engine)
    downloaded = inventory.get("downloadedByEngine", {}).get(engine)
    loaded = inventory.get("loadedByEngine", {}).get(engine)
    if available is None and downloaded is None and loaded is None and not routes:
        return None
    return [
        {
            "name": name,
            "loaded": None if loaded is None else name in loaded,
            "available": None if available is None else name in available,
            "cached": None if downloaded is None else name in downloaded,
            "routable": None if routes is None else name in routes,
        }
        for name in sorted(set((available or []) + (downloaded or []) + (loaded or [])) | (routes or set()),
                           key=str.casefold)
    ]


def hardware_info(info, now):
    if not info:
        return None
    age = info.get("msSince")
    sampled = now - age if info.get("telemetryValid") and isinstance(age, int) and 0 <= age <= now else None
    cpu = info.get("cpu") or {}
    memory = info.get("memory") or {}
    return {
        "observedAt": info.get("observedAt"),
        "gpuSampleAt": sampled,
        "cpu": {"name": cpu.get("name"), "cores": cpu.get("cores"), "usage": cpu.get("utilization_percent")},
        "memory": {"total": memory.get("total_bytes"), "used": memory.get("used_bytes")},
        "gpus": [{
            "name": gpu.get("name"),
            "total": gpu.get("vram_bytes"),
            "used": gpu.get("vram_used_bytes") if sampled is not None else None,
            "usage": gpu.get("utilization_percent") if sampled is not None else None,
        } for gpu in info.get("GPUs") or []],
    }


def elapsed(begin, end):
    if isinstance(begin, int) and isinstance(end, int) and 0 < begin <= end:
        return end - begin
    return None


def job_history(workloads, names):
    counts = dict.fromkeys(JOB_GROUPS.values(), 0)
    history = []
    ordered = sorted(workloads, key=lambda job: job.get("createdAt") or 0, reverse=True)
    for job in ordered:
        group = JOB_GROUPS.get(job.get("state"))
        if group:
            counts[group] += 1
        created, started, completed = (job.get(key) for key in ("createdAt", "startedAt", "completedAt"))
        history.append({
            "model": job.get("model"),
            "engine": ENGINE_NAMES.get(job.get("engine"), job.get("engine")),
            "state": job.get("state"),
            "group": group,
            "from": names.get(job.get("originatedFrom")),
            "ranOn": names.get(job.get("scheduledOn")),
            "time": completed or started or created,
            "queueMs": elapsed(created, started),
            "runMs": elapsed(started, completed),
        })
    return {
        "jobs": history, "jobCounts": counts, "jobTotal": len(history), "activeJobs": counts["active"],
    }


def jobs_page(snapshot, query="", groups=None, page=1):
    query = query.casefold().strip()
    matches = [
        job for job in snapshot["jobs"]
        if (groups is None or job["group"] in groups) and
        (not query or any(query in (job[key] or "").casefold() for key in ("model", "from", "ranOn")))
    ]
    pages = max(1, (len(matches) + JOB_LIMIT - 1) // JOB_LIMIT)
    page = min(page, pages)
    start = (page - 1) * JOB_LIMIT
    return {
        **snapshot, "jobs": matches[start:start + JOB_LIMIT], "jobMatching": len(matches),
        "jobPage": page, "jobPages": pages, "jobLimit": JOB_LIMIT,
    }


def service_alerts(errors, names):
    alerts = []
    for error in sorted(errors or [], key=lambda item: item.get("timestamp") or 0, reverse=True)[:20]:
        message = error.get("message") or "PAIR reported a service alert."
        message = re.sub(r"https?://\S+", "[URL omitted]", message, flags=re.IGNORECASE)
        message = re.sub(r"\b(Bearer\s+|(?:api[_ -]?key|token|password|secret)\s*[:=]\s*)\S+",
                         r"\1[redacted]", message, flags=re.IGNORECASE)
        engine = error.get("engineType")
        alerts.append({
            "message": message[:500], "node": names.get(error.get("nodeId")),
            "engine": ENGINE_NAMES.get(engine, engine), "severity": error.get("severity"),
            "operation": error.get("operation"), "time": error.get("timestamp"),
        })
    return alerts


def snapshot(rpc, engines):
    def read(method, params=None):
        return rpc(method, params, timeout=5)

    identity = read("cluster:get-node-id")
    members = read("nodes:get-initial")["nodes"]
    discovery = read("discovery:get-nodes")["nodes"]
    peers = {
        node["hostUuid"]: node for node in discovery
        if node.get("hostUuid") and node.get("identityVerification") == "pinned" and node.get("trusted")
    }
    local_id = identity["nodeUuid"]
    local_name = identity["name"]
    local_info = next((node.get("info") for node in discovery
                       if node.get("hostUuid") == local_id and node.get("identityVerification") == "local"), None)
    now = datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    names = {node["nodeUuid"]: node["name"] for node in members if node.get("nodeUuid")}
    names[local_id] = local_name
    proxies = {engine: read(f"{engine}-proxy:get-status") for engine in engines}
    routes = {}
    for engine, proxy in proxies.items():
        if not proxy.get("ready"):
            routes[engine] = {}
            continue
        try:
            routes[engine] = {node["id"]: set(node.get("models") or [])
                              for node in read(f"{engine}-proxy:nodes/list")["nodes"]}
        except (OSError, RuntimeError):
            # An unavailable proxy roster cannot prove routing eligibility.
            pass

    def route_models(engine, node):
        return routes[engine].get(node, set()) if engine in routes else None

    nodes = [{
        "name": local_name, "local": True, "online": True,
        "membership": "member" if identity.get("clusterId") else "unpaired",
        "inventory": [], "hardware": hardware_info(local_info, now_ms),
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
            models = model_inventory(peer, engine, route_models(engine, member.get("nodeUuid")))
            state = peer_engines.get(engine, {})
            if state or models is not None:
                inventory.append({
                    "name": label, "models": models, "installed": state.get("installed"),
                    "running": state.get("running"), "healthy": state.get("healthy"),
                })
        nodes.append({
            "name": member["name"], "local": False, "online": bool(peer),
            "membership": member["state"], "inventory": inventory,
            "hardware": hardware_info(peer.get("info"), now_ms),
        })

    installed = {status["engine"]: status for status in read("engine:get-installed")["engines"]}
    models = read("engine:models")
    local_engines = []
    for engine in engines:
        status = installed.get(engine, {})
        proxy = proxies[engine]
        local_engines.append({
            "name": ENGINE_NAMES[engine],
            "installed": status.get("installed"),
            "running": status.get("running"),
            "healthy": status.get("healthy"),
            "backendPort": status.get("port") or None,
            "proxyPort": proxy.get("port") if proxy.get("ready") else None,
            "models": model_inventory(models, engine, route_models(engine, local_id)),
        })

    workloads = read("workloads:get-initial")["workloads"]
    alerts = None
    try:
        alerts = service_alerts(read("errors:get-initial"), names)
    except (OSError, RuntimeError):
        # The error registry is optional and must not block the other panels.
        pass
    return {
        "name": local_name,
        "updatedAt": now.isoformat(),
        "nodes": nodes,
        "engines": local_engines,
        "alerts": alerts,
        **job_history(workloads, names),
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/api/status":
            self.status_response(query)
        elif self.path in self.server.assets:
            content_type, body = self.server.assets[self.path]
            self.respond(200, content_type, body)
        else:
            self.respond(404, "text/plain", b"Not found\n")

    do_HEAD = do_GET

    def status_response(self, query):
        try:
            params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=3)
            if params.keys() - {"q", "groups", "page"}:
                self.respond(404, "text/plain", b"Not found\n")
                return
            if any(len(values) != 1 for values in params.values()):
                raise ValueError("duplicate query field")
            search = params.get("q", [""])[0]
            page = int(params.get("page", ["1"])[0])
            groups = set(filter(None, params["groups"][0].split(","))) if "groups" in params else None
            if len(search) > 120 or page < 1 or (groups is not None and groups - JOB_STATUSES):
                raise ValueError("invalid job query")
        except ValueError:
            self.respond(400, "application/json", b'{"error":"Invalid job filters"}')
            return
        snapshot = self.server.snapshot
        if snapshot is None:
            status, body = UNAVAILABLE
        else:
            status, body = 200, json.dumps(jobs_page(snapshot, search, groups, page)).encode()
        self.respond(status, "application/json", body)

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
        server.snapshot = None
        stop = threading.Event()

        def refresh():
            while not stop.is_set():
                try:
                    server.snapshot = snapshot(rpc, engines)
                except (OSError, RuntimeError, KeyError, TypeError, ValueError):
                    server.snapshot = None
                stop.wait(5)

        threading.Thread(target=refresh, daemon=True).start()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"PAIR dashboard listening on http://{host}:{server.server_port}", file=sys.stderr)
        try:
            yield server.server_port
        finally:
            stop.set()
            server.shutdown()
