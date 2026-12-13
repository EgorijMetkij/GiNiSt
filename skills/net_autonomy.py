#!/usr/bin/env python3
import os
import sys
import json
import time
import socket
import shutil
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.env_detector import detect_environment
from services.vpn_manager import VPNManager


class NetAutonomy:
    def __init__(self):
        self.env = detect_environment()
        self.vpn = VPNManager()

    def scan_interfaces(self) -> dict:
        info = {"interfaces": [], "wifi": None, "default_route": ""}
        if shutil.which("ip"):
            try:
                res = subprocess.run(["ip", "-o", "addr", "show"], capture_output=True, text=True, timeout=3)
                for line in res.stdout.splitlines():
                    parts = line.split()
                    if len(parts) >= 4:
                        iface = parts[1]
                        fam = parts[2]
                        addr = parts[3]
                        if iface != "lo" and fam in ("inet", "inet6"):
                            info["interfaces"].append({"iface": iface, "family": fam, "addr": addr})
                r_res = subprocess.run(["ip", "route", "show", "default"], capture_output=True, text=True, timeout=3)
                info["default_route"] = r_res.stdout.strip()
            except Exception:
                pass

        if self.env.get("is_termux") and self.env.get("has_termux_api"):
            try:
                res = subprocess.run(["termux-wifi-connectioninfo"], capture_output=True, text=True, timeout=4)
                if res.returncode == 0 and res.stdout.strip():
                    wdata = json.loads(res.stdout)
                    info["wifi"] = {
                        "ssid": wdata.get("ssid"),
                        "ip": wdata.get("ip"),
                        "link_speed_mbps": wdata.get("link_speed_mbps"),
                        "rssi": wdata.get("rssi"),
                        "supplicant_state": wdata.get("supplicant_state"),
                    }
            except Exception:
                pass
        return info

    def check_direct_connectivity(self, timeout: float = 2.0) -> bool:
        for host, port in (("1.1.1.1", 53), ("8.8.8.8", 53), ("223.5.5.5", 53)):
            try:
                with socket.create_connection((host, port), timeout=timeout):
                    return True
            except Exception:
                continue
        return False

    def bring_up_network(self) -> list:
        actions = []
        etype = self.env.get("env_type")
        if etype == "termux":
            if self.env.get("has_root"):
                for cmd in ("svc wifi enable", "svc data enable"):
                    res = subprocess.run(["su", "-c", cmd], capture_output=True, text=True, timeout=4)
                    actions.append({"cmd": f"su -c {cmd}", "ok": res.returncode == 0})
            elif self.env.get("has_adb"):
                for cmd in ("svc wifi enable", "svc data enable"):
                    res = subprocess.run(["adb", "shell", cmd], capture_output=True, text=True, timeout=4)
                    actions.append({"cmd": f"adb shell {cmd}", "ok": res.returncode == 0})
            elif self.env.get("has_termux_api") and shutil.which("termux-wifi-enable"):
                res = subprocess.run(["termux-wifi-enable", "true"], capture_output=True, text=True, timeout=5)
                actions.append({"cmd": "termux-wifi-enable true", "ok": res.returncode == 0})
        elif etype in ("linux", "wsl2"):
            if shutil.which("nmcli"):
                res = subprocess.run(["nmcli", "networking", "on"], capture_output=True, text=True, timeout=4)
                actions.append({"cmd": "nmcli networking on", "ok": res.returncode == 0})
        return actions

    def ensure_online(self, need_vpn: bool = True) -> dict:
        recovery_log = []
        online = self.check_direct_connectivity()

        if not online:
            recovery_log = self.bring_up_network()
            for _ in range(10):
                time.sleep(0.5)
                if self.check_direct_connectivity():
                    online = True
                    break

        vpn_res = {"ok": False, "skipped": True}
        if online and need_vpn:
            vpn_res = self.vpn.ensure_tunnel()

        return {
            "online_direct": online,
            "recovery_actions": recovery_log,
            "network_map": self.scan_interfaces(),
            "vpn": vpn_res,
            "vpn_status": self.vpn.status() if online else {},
        }


if __name__ == "__main__":
    net = NetAutonomy()
    print(json.dumps(net.ensure_online(need_vpn=True), ensure_ascii=False, indent=2))
