from http.client import HTTPConnection
import json
import time
import unittest

from test_container import load


dashboard = load("dashboard")


def broker(method, params=None, timeout=None):
    return {
        "cluster:get-node-id": {"nodeUuid": "local-id", "name": "Test node", "clusterId": "private-id"},
        "nodes:get-initial": {"nodes": [
            {"nodeUuid": "peer-id", "name": "Peer", "state": "member"},
            {"nodeUuid": "offline-id", "name": "Offline peer", "state": "member"},
        ]},
        "discovery:get-nodes": {"nodes": [
            {"hostUuid": "peer-id", "trusted": True, "identityVerification": "pinned",
             "modelsByEngine": {"lmstudio": ["test-model"]}, "loadedByEngine": {"lmstudio": ["test-model"]}},
            {"hostUuid": "offline-id", "identityVerification": "unverified",
             "modelsByEngine": {"ollama": ["unverified-model"]}},
        ]},
        "engine:remote-get-installed": {"engines": [
            {"engine": "lmstudio", "installed": True, "running": True, "healthy": True},
        ]},
        "engine:get-installed": {"engines": [
            {"engine": "ollama", "installed": True, "running": True, "healthy": True, "port": 11434},
        ]},
        "ollama-proxy:get-status": {"ready": True, "port": 11435},
        "engine:models": {"modelsByEngine": {"ollama": ["test-model"]}},
        "workloads:get-initial": {"workloads": [
            {"createdAt": 1, "model": "test-model", "engine": "lmstudio", "state": "completed",
             "originatedFrom": "local-id", "scheduledOn": "peer-id", "error": "private-error"},
        ]},
    }[method]


class DashboardTests(unittest.TestCase):
    def test_job_filters_retain_older_matches_and_count_full_history(self):
        workloads = [
            {"state": "failed", "createdAt": index, "model": f"failure-{index}"}
            for index in range(25)
        ]
        workloads += [
            {"state": "completed", "createdAt": index}
            for index in range(100, 400)
        ]
        workloads += [
            {"state": state, "createdAt": 50 + index}
            for index, state in enumerate(("queued", "pending", "running", "canceled", "cancelled"))
        ]
        result = dashboard.recent_jobs(workloads, {})
        self.assertEqual(len(result["jobs"]), 20)
        self.assertTrue(all(job["state"] == "completed" for job in result["jobs"]))
        self.assertEqual(result["jobTotal"], 330)
        self.assertEqual(result["activeJobs"], 3)
        self.assertEqual(result["jobCounts"], {"active": 3, "completed": 300, "failed": 25, "cancelled": 2})
        failures = [job["model"] for job in result["jobHistory"] if job["group"] == "failed"]
        self.assertEqual(failures, [f"failure-{index}" for index in range(24, 4, -1)])
        self.assertEqual(len(result["jobHistory"]), 45)

    def test_snapshot_reports_paired_nodes_and_routes_without_private_fields(self):
        result = dashboard.snapshot(broker, ["ollama"])
        local, peer, offline = result["nodes"]
        self.assertTrue(local["local"])
        self.assertTrue(peer["online"])
        self.assertTrue(peer["inventory"][0]["models"][0]["loaded"])
        self.assertFalse(offline["online"])
        self.assertEqual(offline["inventory"], [])
        self.assertEqual(result["engines"][0]["proxyPort"], 11435)
        self.assertIsNone(result["engines"][0]["models"][0]["loaded"])
        self.assertEqual(result["jobs"][0]["from"], "Test node")
        self.assertEqual(result["jobs"][0]["ranOn"], "Peer")
        for private in ("private-id", "private-error", "offline-id", "unverified-model"):
            self.assertNotIn(private, json.dumps(result))

    def test_listener_only_serves_fixed_dashboard_routes_and_snapshot(self):
        with dashboard.serve_dashboard(0, broker, ["ollama"], "127.0.0.1") as port:
            connection = HTTPConnection("127.0.0.1", port, timeout=2)
            self.addCleanup(connection.close)
            for method, path, status in (
                ("GET", "/", 200),
                ("HEAD", "/dashboard.js", 200),
                ("POST", "/api/status", 405),
                ("GET", "/api/status?method=shutdown", 404),
                ("GET", "/state/control.sock", 404),
            ):
                with self.subTest(method=method, path=path):
                    connection.request(method, path)
                    response = connection.getresponse()
                    self.assertEqual(response.status, status)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    body = response.read()
                    if path == "/":
                        self.assertIn(b"PAIR dashboard", body)
                    if method == "HEAD":
                        self.assertEqual(body, b"")
            deadline = time.monotonic() + 2
            while True:
                connection.request("GET", "/api/status")
                response = connection.getresponse()
                body = json.loads(response.read())
                if response.status == 200:
                    break
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
            self.assertEqual(body["name"], "Test node")
            self.assertEqual(body["jobs"], body["jobHistory"])
            self.assertEqual(body["jobCounts"]["completed"], 1)
