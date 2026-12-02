#!/usr/bin/env python3
"""
HeavenOS Agent Bridge - Lightweight HTTP daemon for Verfy-9B & SQUARR.
Runs inside the HeavenOS (LinuxServer Webtop XFCE) container on port 8890.
Provides /health, /screenshot, /exec (bash), and /xdotool (GUI actuation).
"""

import base64
import json
import os
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("HEAVEN_AGENT_PORT", "8890"))


def detect_display() -> str:
    if os.environ.get("DISPLAY"):
        return os.environ["DISPLAY"]
    x11_dir = "/tmp/.X11-unix"
    if os.path.isdir(x11_dir):
        sockets = sorted(os.listdir(x11_dir))
        for s in sockets:
            if s.startswith("X") and s[1:].isdigit():
                return f":{s[1:]}"
    return ":1"


def detect_geometry() -> tuple:
    try:
        res = subprocess.run(
            ["xdotool", "getdisplaygeometry"],
            env=get_env(),
            capture_output=True,
            text=True,
            timeout=2,
        )
        parts = res.stdout.strip().split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            return int(parts[0]), int(parts[1])
    except Exception:
        pass
    return 1280, 720


def get_env() -> dict:
    env = os.environ.copy()
    env["DISPLAY"] = detect_display()
    env.setdefault("HOME", "/config")
    return env


class AgentBridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            w, h = detect_geometry()
            self._send_json(200, {
                "status": "ok",
                "display": detect_display(),
                "width": w,
                "height": h,
                "xdotool": shutil.which("xdotool") is not None,
                "scrot": shutil.which("scrot") is not None,
            })
            return

        if parsed.path == "/screenshot":
            qs = parse_qs(parsed.query)
            out_path = "/tmp/heaven_screen.jpg"
            env = get_env()
            ok = False
            if shutil.which("scrot"):
                res = subprocess.run(
                    ["scrot", "-o", "-q", "80", out_path],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                ok = res.returncode == 0 and os.path.isfile(out_path)
            elif shutil.which("import"):
                res = subprocess.run(
                    ["import", "-window", "root", out_path],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                ok = res.returncode == 0 and os.path.isfile(out_path)

            if not ok:
                self._send_json(503, {"error": "Screen capture failed or scrot/imagemagick unavailable"})
                return

            with open(out_path, "rb") as f:
                data = f.read()

            if qs.get("format", [""])[0] == "base64":
                w, h = detect_geometry()
                self._send_json(200, {
                    "format": "jpeg",
                    "width": w,
                    "height": h,
                    "base64": base64.b64encode(data).decode("ascii"),
                })
            else:
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache, no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        data = self._read_json()
        env = get_env()

        if parsed.path == "/exec":
            cmd = str(data.get("cmd", "")).strip()
            timeout = min(int(data.get("timeout", 15)), 60)
            if not cmd:
                self._send_json(400, {"error": "Empty cmd"})
                return
            try:
                proc = subprocess.run(
                    ["bash", "-c", cmd],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                self._send_json(200, {
                    "stdout": proc.stdout,
                    "stderr": proc.stderr,
                    "exit_code": proc.returncode,
                })
            except subprocess.TimeoutExpired:
                self._send_json(504, {"error": f"Command timed out after {timeout}s"})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        if parsed.path == "/xdotool":
            action = str(data.get("action", "")).strip().lower()
            cmd_args = ["xdotool"]

            if action == "click":
                x, y = int(data.get("x", 0)), int(data.get("y", 0))
                btn = str(int(data.get("button", 1)))
                cmd_args += ["mousemove", "--sync", str(x), str(y), "click", btn]
            elif action == "double_click":
                x, y = int(data.get("x", 0)), int(data.get("y", 0))
                cmd_args += ["mousemove", "--sync", str(x), str(y), "click", "--repeat", "2", "1"]
            elif action == "right_click":
                x, y = int(data.get("x", 0)), int(data.get("y", 0))
                cmd_args += ["mousemove", "--sync", str(x), str(y), "click", "3"]
            elif action == "move":
                x, y = int(data.get("x", 0)), int(data.get("y", 0))
                cmd_args += ["mousemove", "--sync", str(x), str(y)]
            elif action == "type":
                text = str(data.get("text", ""))
                cmd_args += ["type", "--delay", "12", "--", text]
            elif action == "key":
                key = str(data.get("key", "")).strip()
                if not key:
                    self._send_json(400, {"error": "Missing key"})
                    return
                cmd_args += ["key", key]
            elif action == "raw":
                raw_args = str(data.get("args", "")).strip()
                if not raw_args:
                    self._send_json(400, {"error": "Missing args"})
                    return
                cmd_args += raw_args.split()
            else:
                self._send_json(400, {"error": f"Unsupported xdotool action: {action}"})
                return

            try:
                proc = subprocess.run(
                    cmd_args,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self._send_json(200, {
                    "status": "ok" if proc.returncode == 0 else "error",
                    "action": action,
                    "stdout": proc.stdout,
                    "stderr": proc.stderr,
                    "exit_code": proc.returncode,
                })
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        self._send_json(404, {"error": "Not found"})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), AgentBridgeHandler)
    print(f"[HeavenOS Agent Bridge] Listening on 0.0.0.0:{PORT} (DISPLAY={detect_display()})")
    server.serve_forever()
