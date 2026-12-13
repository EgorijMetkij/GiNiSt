#!/usr/bin/env python3
import os
import json
import time
import socket
import shutil
import subprocess
import urllib.request
from pathlib import Path

STATE_DIR = Path.home() / ".ginist_state"
STATE_DIR.mkdir(parents=True, exist_ok=True)
PINNED_CFG_FILE = STATE_DIR / "singbox_config_path.txt"
SINGBOX_LOG = STATE_DIR / "singbox.log"

class VPNManager:
    def __init__(self, config_path: str = None, proxy_port: int = None):
        self.config_path = config_path or self.discover_config()
        self.proxy_port = proxy_port or self._detect_port_from_cfg(self.config_path) or 10808

    @staticmethod
    def _is_valid_singbox_json(path: Path) -> bool:
        try:
            if not path.is_file() or path.stat().st_size < 40:
                return False
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
            return isinstance(data, dict) and ("outbounds" in data or "inbounds" in data)
        except Exception:
            return False

    def discover_config(self) -> str:
        if PINNED_CFG_FILE.is_file():
            pinned = PINNED_CFG_FILE.read_text(encoding="utf-8").strip()
            if pinned and self._is_valid_singbox_json(Path(pinned)):
                return pinned

        home = Path.home()
        priority = [
            home / "vpn_config.json",
            home / "sing-box/config.json",
            home / "config.json",
            home / ".config/sing-box/config.json",
            Path("/data/data/com.termux/files/usr/etc/sing-box/config.json"),
        ]
        for p in priority:
            if self._is_valid_singbox_json(p):
                self.pin_config(str(p))
                return str(p)

        search_roots = [home, Path("/storage/emulated/0/Download")]
        for root in search_roots:
            if not root.exists():
                continue
            for p in root.rglob("*.json"):
                if "ginist" in str(p).lower() or "node_modules" in str(p).lower():
                    continue
                if self._is_valid_singbox_json(p):
                    self.pin_config(str(p))
                    return str(p)
        return ""

    @staticmethod
    def pin_config(path: str):
        PINNED_CFG_FILE.write_text(str(Path(path).expanduser().resolve()), encoding="utf-8")

    @staticmethod
    def _detect_port_from_cfg(cfg_path: str) -> int:
        if not cfg_path or not os.path.isfile(cfg_path):
            return 10808
        try:
            data = json.loads(Path(cfg_path).read_text(encoding="utf-8", errors="ignore"))
            for ib in data.get("inbounds", []):
                if ib.get("type") in ("mixed", "socks", "http") and ib.get("listen_port"):
                    return int(ib["listen_port"])
        except Exception:
            pass
        return 10808

    def is_running(self) -> bool:
        for port in {self.proxy_port, 10808, 10809, 7890, 2080}:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.35):
                    self.proxy_port = port
                    return True
            except Exception:
                pass
        return False

    def start(self) -> dict:
        if self.is_running():
            return {"ok": True, "status": "already_running", "port": self.proxy_port, "config": self.config_path}
        if not self.config_path or not os.path.isfile(self.config_path):
            self.config_path = self.discover_config()
        if not self.config_path:
            return {"ok": False, "error": "sing-box JSON config not found"}
        if not shutil.which("sing-box"):
            return {"ok": False, "error": "sing-box binary not installed"}

        self.proxy_port = self._detect_port_from_cfg(self.config_path)
        subprocess.run(["pkill", "-f", "sing-box run"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.2)
        log_f = open(SINGBOX_LOG, "w", encoding="utf-8")
        subprocess.Popen(
            ["sing-box", "run", "-c", self.config_path],
            stdout=log_f,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        for _ in range(20):
            if self.is_running():
                return {"ok": True, "status": "started", "port": self.proxy_port, "config": self.config_path}
            time.sleep(0.2)
        err_tail = SINGBOX_LOG.read_text(encoding="utf-8", errors="ignore")[-300:] if SINGBOX_LOG.exists() else ""
        return {"ok": False, "error": f"port {self.proxy_port} did not open", "log": err_tail}

    def stop(self):
        subprocess.run(["pkill", "-f", "sing-box run"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def check_external_ip(self) -> str:
        if not self.is_running():
            return ""
        proxy_url = f"socks5h://127.0.0.1:{self.proxy_port}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        try:
            with opener.open("https://api.ipify.org", timeout=6) as r:
                return r.read().decode("utf-8").strip()
        except Exception:
            return ""

if __name__ == "__main__":
    vm = VPNManager()
    res = vm.start()
    res["external_ip"] = vm.check_external_ip()
    print(json.dumps(res, ensure_ascii=False, indent=2))
