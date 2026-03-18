#!/usr/bin/env python3
import json
import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def env(name: str, default: str = "") -> str:
    value = os.getenv(name, default).strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


PROXMOX_HOST = env("PROXMOX_HOST")
PROXMOX_NODE = env("PROXMOX_NODE")
PROXMOX_VMID = env("PROXMOX_VMID")
PROXMOX_TOKEN_ID = env("PROXMOX_TOKEN_ID")
PROXMOX_TOKEN_SECRET = env("PROXMOX_TOKEN_SECRET")
WEBHOOK_KEY = env("WEBHOOK_KEY")

PORT = int(os.getenv("PORT", "8787"))
COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "8"))
REQUEST_TIMEOUT_SECONDS = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "8"))
VERIFY_SSL = os.getenv("PROXMOX_VERIFY_SSL", "false").lower() in {"1", "true", "yes"}

AUTH_HEADER = f"PVEAPIToken={PROXMOX_TOKEN_ID}={PROXMOX_TOKEN_SECRET}"
BASE_URL = f"https://{PROXMOX_HOST}:8006/api2/json/nodes/{PROXMOX_NODE}/qemu/{PROXMOX_VMID}/status"
SSL_CONTEXT = ssl.create_default_context() if VERIFY_SSL else ssl._create_unverified_context()

_toggle_lock = threading.Lock()
_last_toggle_ts = 0.0


def proxmox_request(method: str, path: str):
    req = urllib.request.Request(
        f"{BASE_URL}/{path}",
        method=method,
        headers={"Authorization": AUTH_HEADER},
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS, context=SSL_CONTEXT) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body)


def get_vm_status() -> str:
    payload = proxmox_request("GET", "current")
    return payload["data"]["status"]


def do_toggle() -> str:
    global _last_toggle_ts

    with _toggle_lock:
        now = time.time()
        if now - _last_toggle_ts < COOLDOWN_SECONDS:
            raise RuntimeError(f"Cooldown active. Wait {COOLDOWN_SECONDS} seconds between scans.")

        status = get_vm_status()
        if status == "running":
            proxmox_request("POST", "stop")
            _last_toggle_ts = now
            return "stopping"
        if status == "stopped":
            proxmox_request("POST", "start")
            _last_toggle_ts = now
            return "starting"
        raise RuntimeError(f"VM is in state '{status}'. Refusing to toggle right now.")


class Handler(BaseHTTPRequestHandler):
    def _write(self, status: int, message: str):
        body = (message + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/toggle":
            self._write(404, "Not found")
            return

        params = urllib.parse.parse_qs(parsed.query)
        key = params.get("key", [""])[0]
        if key != WEBHOOK_KEY:
            self._write(401, "Unauthorized")
            return

        try:
            action = do_toggle()
            self._write(200, f"OK: VM {PROXMOX_VMID} is {action}.")
        except urllib.error.HTTPError as e:
            details = e.read().decode("utf-8", errors="replace")
            self._write(502, f"Proxmox HTTP error {e.code}: {details}")
        except Exception as e:
            self._write(500, f"Toggle failed: {e}")

    def log_message(self, fmt, *args):
        # Keep console output compact and useful.
        print(f"[{self.log_date_time_string()}] {self.client_address[0]} {fmt % args}")


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        exc_type, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, TimeoutError)):
            print(f"[{time.strftime('%d/%b/%Y %H:%M:%S')}] {client_address[0]} disconnected early")
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    print(f"Starting Proxmox toggle webhook on 0.0.0.0:{PORT}")
    print("Endpoint: /toggle?key=<WEBHOOK_KEY>")
    server = QuietThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.serve_forever()
