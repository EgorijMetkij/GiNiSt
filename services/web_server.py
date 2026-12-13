#!/usr/bin/env python3
import os
import sys
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.env_detector import detect_environment
from core.memory_engine import MemoryEngine
from skills.fs_bridge import FSBridge
from skills.device_control import DeviceController


class GiNiStHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, data: dict, code: int = 200):
        raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            self._send_json({"ok": True, "service": "ginist-web", "env": detect_environment()})
        elif self.path == "/status":
            self._send_json({
                "env": detect_environment(),
                "disk": FSBridge().disk_usage(),
                "memory": MemoryEngine().stats(),
                "device": DeviceController().get_device_info(),
            })
        else:
            html = (
                "<html><head><meta charset='utf-8'><title>GiNiSt Control</title></head>"
                "<body style='background:#0d1117;color:#c9d1d9;font-family:monospace;padding:20px'>"
                "<h2>GiNiSt Multi-Orchestrator</h2>"
                "<ul><li><a style='color:#58a6ff' href='/health'>/health</a></li>"
                "<li><a style='color:#58a6ff' href='/status'>/status</a></li></ul>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)


def run_server(port: int = 8099):
    srv = HTTPServer(("127.0.0.1", port), GiNiStHandler)
    srv.serve_forever()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    run_server(port)
