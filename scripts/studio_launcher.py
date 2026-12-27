"""Local supervisor. No installation, process discovery or shell commands."""
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
import json
from importlib.metadata import PackageNotFoundError, version
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
from threading import Event, Thread
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class LaunchError(Exception):
    """Safe message for the local operator."""


@dataclass(frozen=True)
class Config:
    api: int = 8000
    studio: int = 5173
    frontend: Path = ROOT / "frontend"

    @property
    def url(self):
        return f"http://{HOST}:{self.studio}/"


def check_ports(cfg):
    for name, port in (("API", cfg.api), ("Studio", cfg.studio)):
        with socket.socket() as probe:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((HOST, port))
            except OSError:
                raise LaunchError(f"{name} port {port} is busy or reserved. Check for an "
                                  "existing launcher. No existing service was stopped.") from None


def spawn(command, cwd, service=False):
    # Build tools and loopback services have no use for inherited cloud credentials.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATHEXT", "COMSPEC",
               "TMP", "TEMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "PROGRAMW6432",
               "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS", "LANG", "LC_ALL"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="",
               HF_HUB_DISABLE_IMPLICIT_TOKEN="1", HF_HUB_DISABLE_TELEMETRY="1",
               npm_config_offline="true", npm_config_update_notifier="false")
    stream = subprocess.PIPE if service else subprocess.DEVNULL
    return subprocess.Popen(command, cwd=cwd, env=env, stdin=stream, stdout=stream,
                            stderr=subprocess.DEVNULL,
                            creationflags=FLAGS)


def run_step(command, cwd, stop, failure):
    with spawn(command, cwd) as child:
        deadline = monotonic() + 120
        while child.poll() is None:
            if stop.wait(.1) or monotonic() >= deadline:
                child.terminate()
                raise LaunchError(failure)
        if child.returncode:
            raise LaunchError(failure)


def runtime():
    if sys.version_info[:3] == (3, 14, 11) and sys.prefix != sys.base_prefix:
        tools = Path(sys.prefix).parent / "node-v26.15.1-win-x64"
        if not all((tools / name).is_file() for name in ("node.exe", "npm.cmd")):
            raise LaunchError("Missing isolated Node 26.15.1. Check docs/launcher.md.")
        return str(tools / "node.exe"), "requirements-10f.txt", "process.versions.node==='26.15.1'"
    if sys.version_info[:2] != (3, 10) or sys.prefix != sys.base_prefix:
        raise LaunchError("Use the 10F launcher or the original system Python 3.10 launcher.")
    node = shutil.which("node")
    if not node or not shutil.which("npm.cmd"):
        raise LaunchError("Check the existing Node.js and npm.cmd tools on PATH.")
    return node, "requirements-api.txt", "Number(process.versions.node.split('.')[0])>=26"


def prepare(cfg, stop, status):
    check_ports(cfg)
    node, requirements, condition = runtime()
    for line in (ROOT / "backend" / requirements).read_text(encoding="utf8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, pin = line.split()[0].split("==")
        try:
            if version(name) == pin:
                continue
        except PackageNotFoundError:
            pass
        raise LaunchError(f"Check {name} against backend/{requirements}.")
    front = cfg.frontend
    package = json.loads((front / "package.json").read_text(encoding="utf8"))
    for section in ("dependencies", "devDependencies"):
        for name, pin in package[section].items():
            path = front / "node_modules" / name / "package.json"
            if not path.is_file() or json.loads(path.read_text(encoding="utf8"))["version"] != pin:
                raise LaunchError(f"Missing or mismatched frontend package {name}. Check the approved checkout.")
    run_step([node, "-e", f"process.exit({condition}?0:1)"],
             front, stop, "Check Node.js version against docs/launcher.md.")
    run_step([sys.executable, "-B", "-c", "import uvicorn; from backend.api.main import create_app"],
             ROOT, stop, f"API imports failed. Check backend/{requirements}.")
    status("Building Vision Studio with local packages…")
    # Mirror npm run build directly to avoid orphaned shell/npm grandchildren.
    for step in (["node_modules/typescript/bin/tsc", "-p", "tsconfig.json"], ["build.mjs"]):
        run_step([node, *step], front, stop, "Build failed or timed out. Check npm.cmd run build in frontend.")
    return node


class Child:
    def __init__(self, name, command, cwd):
        self.name = name
        self.ready, self.paired = Event(), Event()
        self.process = spawn(command, cwd, service=True)
        self.reader = Thread(target=self._signals, daemon=True)
        self.reader.start()

    def _signals(self):
        with self.process.stdout as stream:
            for line in stream:
                if line.strip() == b"READY":
                    self.ready.set()
                elif line.strip() == b"PAIRED":
                    self.paired.set()

    def send(self, value):
        self.process.stdin.write((value + "\n").encode("ascii"))
        self.process.stdin.flush()

    def check(self):
        if self.process.poll() is not None:
            raise LaunchError(f"{self.name} exited unexpectedly. Check dependencies and port conflicts.")


def probe(port, path, token=None):
    client = HTTPConnection(HOST, port, timeout=1)
    try:
        headers = {"Authorization": "Bearer " + token} if token else {}
        client.request("GET", path, headers=headers)
        response = client.getresponse()
        return response.status, response.read(16384)
    finally:
        client.close()


class Studio:
    def __init__(self, config=Config()):
        self.config = config
        self.stop, self.renew = Event(), Event()
        self.children = []
        self._token = ""

    def start(self, node, timeout=45):
        cfg = self.config
        check_ports(cfg)
        self._token = secrets.token_urlsafe(32)
        api = Child("API", [sys.executable, "-B", "-m", "scripts.studio_api", str(cfg.api)], ROOT)
        self.children.append(api)
        api.send(self._token)
        self.front = Child("Studio", [node, "server.mjs", "--managed"], cfg.frontend)
        self.children.append(self.front)
        self.wait_ready(timeout)

    def wait_ready(self, timeout):
        deadline = monotonic() + timeout
        while monotonic() < deadline and not self.stop.is_set():
            for child in self.children:
                child.check()
            # Require both private pipe signals before probing any HTTP listener.
            if all(child.ready.is_set() for child in self.children):
                try:
                    status, page = probe(self.config.studio, "/")
                    if status == 200 and b"Vision Studio" in page:
                        status, body = probe(self.config.api, "/api/v1/health", self._token)
                        if status == 200 and json.loads(body) == dict(
                                status="ok", api="v1", mode="local_development", worker_configured=False):
                            return
                except (OSError, HTTPException, ValueError):
                    pass
            self.stop.wait(.1)
        raise LaunchError("Readiness timed out. Check local ports and API dependencies.")

    def issue_code(self):
        code = f"{secrets.randbelow(10**8):08d}"
        self.front.send(code + " " + self._token)
        return code

    def close(self, grace=12):
        self.stop.set()
        self._token = ""
        for child in reversed(self.children):
            try:
                child.process.stdin.close()
            except OSError:
                pass
        forced = False
        for child in reversed(self.children):
            try:
                child.process.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                forced = True
                child.process.terminate()
                child.process.wait(timeout=5)
            child.reader.join(timeout=1)
        return forced

    def run(self, events, open_browser):
        def status(message):
            events.put(("status", message))

        error = ""
        try:
            status("Checking ports and installed dependencies…")
            node = prepare(self.config, self.stop, status)
            status("Starting the API and Vision Studio on loopback…")
            self.start(node)
            self.renew.set()
            opened = False
            while not self.stop.is_set():
                for child in self.children:
                    child.check()
                if self.front.paired.is_set():
                    self.front.paired.clear()
                    events.put(("paired", "Code used. Request a new code to reconnect."))
                if self.renew.is_set():
                    self.renew.clear()
                    events.put(("code", self.issue_code()))
                    if not opened:
                        opened = True
                        try:
                            open_browser(self.config.url)
                        except OSError:
                            status("Open the Studio address below in your browser.")
                self.stop.wait(.1)
        except LaunchError as exc:
            error = str(exc)
        except Exception:
            error = "Could not start or communicate with Studio. Check the local launch guide."
        finally:
            cancelled = self.stop.is_set()
            status("Closing launcher services…")
            try:
                if self.close():
                    error = "An owned service exceeded the shutdown deadline and was terminated."
                    cancelled = False
            except Exception:
                error = "Cleanup incomplete. Check local ports before relaunching."
                cancelled = False
            events.put(("done", "" if cancelled else error))
