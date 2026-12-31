import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "container" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


supervisor = load("supervisor")
fetch = load("fetch")
with patch.dict(sys.modules, {"supervisor": supervisor}):
    admin = load("admin")


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {
            "PAIR_REQUIRE_OLLAMA": "true", "PAIR_OLLAMA_PORT": "11434",
            "PAIR_EXPECT_PROXY_PORT": "11435", "PAIR_ENABLE_LLAMACPP": "false",
            "PAIR_EXPECT_LLAMACPP_PROXY_PORT": "8080", "PAIR_ENABLE_LMSTUDIO": "false",
            "PAIR_EXPECT_LMSTUDIO_PROXY_PORT": "1234",
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)

    @staticmethod
    def replies(method, params=None, timeout=None):
        return {
            "ping": {"pong": True},
            "engine:status": {"healthy": True, "running": True, "port": 11434},
            "ollama-proxy:get-status": {"ready": True, "port": 11435},
        }[method]

    def test_adopted_backend(self):
        with patch.object(supervisor, "checked_rpc", side_effect=self.replies):
            supervisor.health()

    def test_legacy_ollama_template_starts_without_optional_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "Nvidia Corporation/Personal AI Router/settings.json"
            settings.parent.mkdir(parents=True)
            original = '{"force_ports":true}'
            settings.write_text(original)
            legacy_env = {
                "XDG_CONFIG_HOME": directory,
                "PAIR_REQUIRE_OLLAMA": "true",
                "PAIR_OLLAMA_PORT": "11434",
                "PAIR_EXPECT_PROXY_PORT": "11435",
            }
            with (patch.dict(os.environ, legacy_env, clear=True),
                  patch.dict(sys.modules, {"dashboard": None}),
                  patch.object(supervisor.os, "umask"),
                  patch.object(supervisor, "supervise", return_value=0) as supervise,
                  patch.object(supervisor, "checked_rpc", side_effect=self.replies)):
                self.assertEqual(supervisor.serve(), 0)
                supervise.assert_called_once_with(["ollama"])
                supervisor.health()
            self.assertEqual(settings.read_text(), original)

    def test_backend_unhealthy_is_failure(self):
        def reply(method, *args, **kwargs):
            return {"healthy": False} if method == "engine:status" else self.replies(method)
        with patch.object(supervisor, "checked_rpc", side_effect=reply):
            with self.assertRaisesRegex(RuntimeError, "Ollama"):
                supervisor.health()

    def test_router_skips_engine_but_requires_proxy(self):
        with patch.dict(os.environ, {"PAIR_REQUIRE_OLLAMA": "false", "PAIR_EXPECT_PROXY_PORT": "0"}):
            with patch.object(supervisor, "checked_rpc", side_effect=[{"pong": True}, {"ready": True, "port": 11434}]) as rpc:
                supervisor.health()
                self.assertEqual([c.args[0] for c in rpc.call_args_list], ["ping", "ollama-proxy:get-status"])
            with patch.object(supervisor, "checked_rpc", side_effect=[{"pong": True}, {"ready": False}]):
                with self.assertRaises(RuntimeError):
                    supervisor.health()

    def test_wrong_proxy_port_fails(self):
        with patch.dict(os.environ, {"PAIR_EXPECT_PROXY_PORT": "23456"}):
            with patch.object(supervisor, "checked_rpc", side_effect=self.replies):
                with self.assertRaises(RuntimeError):
                    supervisor.health()

    def test_llamacpp_facade_is_opt_in_and_checks_running_engine(self):
        self.assertEqual(supervisor.proxy_engines(), ["ollama"])
        with patch.dict(os.environ, {"PAIR_ENABLE_LLAMACPP": "true", "PAIR_REQUIRE_OLLAMA": "false"}):
            self.assertEqual(supervisor.proxy_engines(), ["ollama", "llamacpp"])
            for status, ready in (
                ({"installed": False}, True),
                ({"running": True, "healthy": False}, False),
                ({"enabled": True, "running": False}, False),
            ):
                with self.subTest(status=status):
                    replies = [{"pong": True}, {"ready": True, "port": 11435},
                               {"ready": True, "port": 8080}, status]
                    with patch.object(supervisor, "checked_rpc", side_effect=replies) as rpc:
                        if ready:
                            supervisor.health()
                        else:
                            with self.assertRaisesRegex(RuntimeError, "llama.cpp router"):
                                supervisor.health()
                        self.assertEqual(rpc.call_args.args, ("engine:status", {"engine": "llamacpp"}))

    def test_llamacpp_wrong_proxy_port_fails(self):
        with patch.dict(os.environ, {"PAIR_ENABLE_LLAMACPP": "true", "PAIR_REQUIRE_OLLAMA": "false"}):
            replies = [{"pong": True}, {"ready": True, "port": 11435}, {"ready": True, "port": 8082}]
            with patch.object(supervisor, "checked_rpc", side_effect=replies):
                with self.assertRaisesRegex(RuntimeError, "llamacpp proxy.*8080"):
                    supervisor.health()

    def test_managed_facades_check_their_own_ports_and_engine_health(self):
        with patch.dict(os.environ, {"PAIR_ENABLE_LLAMACPP": "true", "PAIR_ENABLE_LMSTUDIO": "true",
                                     "PAIR_REQUIRE_OLLAMA": "false", "PAIR_EXPECT_LMSTUDIO_PROXY_PORT": "0"}):
            self.assertEqual(supervisor.proxy_engines(), ["ollama", "llamacpp", "lmstudio"])
            replies = [{"pong": True}, {"ready": True, "port": 11435},
                       {"ready": True, "port": 8080}, {"installed": False},
                       {"ready": True, "port": 1236}, {"enabled": True, "healthy": False}]
            with patch.object(supervisor, "checked_rpc", side_effect=replies) as rpc:
                with self.assertRaisesRegex(RuntimeError, "LM Studio server is unhealthy"):
                    supervisor.health()
                self.assertEqual(rpc.call_args.args, ("engine:status", {"engine": "lmstudio"}))

    def test_initialize_preserves_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}):
                supervisor.initialize()
                settings = Path(directory) / "Nvidia Corporation/Personal AI Router/settings.json"
                self.assertEqual(json.loads(settings.read_text()), {"force_ports": False})
                settings.write_text('{"force_ports":true,"existing":"preserved"}')
                supervisor.initialize()
                self.assertEqual(json.loads(settings.read_text())["existing"], "preserved")

    def test_lmstudio_bootstrap_uses_private_state_scratch(self):
        with tempfile.TemporaryDirectory() as state:
            def check_scratch(engines, env):
                self.assertEqual(engines, ["ollama", "lmstudio"])
                scratch = Path(env["TMPDIR"])
                self.assertEqual(scratch.parent, Path(state))
                self.assertEqual(scratch.stat().st_mode & 0o777, 0o700)
                return 0

            # serve() changes the process umask. Keep that local to the real entry point.
            with (patch.dict(os.environ, {"PAIR_ENABLE_LMSTUDIO": "true"}),
                  patch.object(supervisor, "SOCKET", str(Path(state) / "control.sock")),
                  patch.object(supervisor, "initialize"), patch.object(supervisor.os, "umask"),
                  patch.object(supervisor, "supervise", side_effect=check_scratch)):
                self.assertEqual(supervisor.serve(), 0)
            self.assertEqual(list(Path(state).iterdir()), [])

    def test_invalid_configuration(self):
        for key, value in (("PAIR_REQUIRE_OLLAMA", "typo"), ("PAIR_OLLAMA_PORT", "0"),
                           ("PAIR_EXPECT_PROXY_PORT", "65536"), ("PAIR_ENABLE_LLAMACPP", "yes"),
                           ("PAIR_EXPECT_LLAMACPP_PROXY_PORT", "-1"), ("PAIR_ENABLE_LMSTUDIO", "yes"),
                           ("PAIR_EXPECT_LMSTUDIO_PROXY_PORT", "65536")):
            with self.subTest(key=key), patch.dict(os.environ, {key: value}):
                with self.assertRaises(ValueError):
                    supervisor.initialize()


class ArchiveTests(unittest.TestCase):
    def archive(self, name):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(name, b"test")
        return stream.getvalue()

    def test_verified_extract(self):
        data = self.archive("nvpair-ui-broker")
        with tempfile.TemporaryDirectory() as directory:
            fetch.extract(data, hashlib.sha256(data).hexdigest(), directory)
            self.assertEqual((Path(directory) / "nvpair-ui-broker").read_bytes(), b"test")

    def test_checksum_rejected_before_extract(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "checksum"):
                fetch.extract(self.archive("nvpair-ui-broker"), "0" * 64, directory)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_traversal_rejected(self):
        data = self.archive("../outside")
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "unsafe"):
                fetch.extract(data, hashlib.sha256(data).hexdigest(), directory)


class AdministrationTests(unittest.TestCase):
    def test_llamacpp_pull_requires_a_cached_model(self):
        model = "example/model:Q4_K_M"
        args = SimpleNamespace(command="llamacpp", operation="pull", model=model)
        with patch.dict(os.environ, {"PAIR_ENABLE_LLAMACPP": "true"}):
            with patch.object(admin, "checked_rpc", side_effect=[{"success": True}, {"data": []}]):
                with self.assertRaisesRegex(RuntimeError, "model cache"):
                    admin.engine_command(args, None)
            inventory = {"data": [{"id": model, "status": {"value": "unloaded"}}]}
            with patch.object(admin, "checked_rpc", side_effect=[{"success": True}, inventory]):
                with patch("sys.stdout", new_callable=io.StringIO) as output:
                    admin.engine_command(args, None)
                self.assertEqual(json.loads(output.getvalue()), {"success": True})

    def test_lmstudio_pull_uses_lms_model_reference_and_download_timeout(self):
        model = "example/model@q4_k_m"
        args = SimpleNamespace(command="lmstudio", operation="pull", model=model)
        with patch.dict(os.environ, {"PAIR_ENABLE_LMSTUDIO": "true"}), patch("sys.stdout", new_callable=io.StringIO):
            with patch.object(admin, "checked_rpc", return_value={"output": "downloaded"}) as rpc:
                admin.engine_command(args, None)
        rpc.assert_called_once_with("engine:action", {
            "engine": "lmstudio", "action": "pull_model", "params": {"model": model},
        }, timeout=supervisor.MANAGED_DOWNLOAD_TIMEOUT + 5)

    def test_unix_rpc_round_trip_and_error(self):
        with tempfile.TemporaryDirectory() as directory:
            address = str(Path(directory) / "control.sock")
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(address)
                server.listen()
                def worker():
                    for response in ({"result": {"pong": True}}, {"error": "denied"}):
                        connection, _ = server.accept()
                        with connection:
                            request = json.loads(connection.makefile("rb").readline())
                            self.assertEqual(request["method"], "ping")
                            connection.sendall(json.dumps(response).encode() + b"\n")
                thread = threading.Thread(target=worker, daemon=True)
                thread.start()
                with patch.object(supervisor, "SOCKET", address):
                    self.assertEqual(supervisor.checked_rpc("ping", timeout=2), {"pong": True})
                    with self.assertRaisesRegex(RuntimeError, "denied"):
                        supervisor.checked_rpc("ping", timeout=2)
                thread.join(timeout=3)
                self.assertFalse(thread.is_alive())

    def test_unraid_template_preserves_nonprivileged_defaults(self):
        root = ET.parse(ROOT / "unraid/nvpair.xml").getroot()
        self.assertEqual(root.findtext("Network"), "host")
        self.assertEqual(root.findtext("Privileged"), "false")
        self.assertNotIn("--user=", root.findtext("ExtraParams"))
        for capability in ("CHOWN", "FOWNER", "DAC_OVERRIDE", "SETUID", "SETGID"):
            self.assertIn(f"--cap-add={capability}", root.findtext("ExtraParams"))
        self.assertIn("--read-only", root.findtext("ExtraParams"))
        configs = {c.attrib["Target"]: c.text for c in root.findall("Config")}
        self.assertEqual(configs["NVIDIA_DRIVER_CAPABILITIES"], "utility")
        self.assertEqual(configs["NVIDIA_VISIBLE_DEVICES"], "void")
        self.assertEqual(configs["PAIR_ENABLE_LLAMACPP"], "false")
        self.assertEqual(configs["PAIR_EXPECT_LLAMACPP_PROXY_PORT"], "8080")
        self.assertEqual(configs["PAIR_ENABLE_LMSTUDIO"], "false")
        self.assertEqual(configs["PAIR_EXPECT_LMSTUDIO_PROXY_PORT"], "1234")
        self.assertEqual(configs["/storage"], "/mnt/user/nvpair")


if __name__ == "__main__":
    unittest.main()
