#!/usr/bin/env python3
import os
import sys
import json
import shutil
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.env_detector import detect_environment


class DeviceController:
    def __init__(self):
        self.env = detect_environment()
        self.mode = self.env.get("control_mode", "standard_user")
        self.is_termux = self.env.get("is_termux", False)

    def _run(self, cmd, timeout: int = 5):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return res.returncode == 0, res.stdout.strip(), res.stderr.strip()
        except Exception as e:
            return False, "", str(e)

    def _exec_privileged(self, shell_cmd: str, timeout: int = 5):
        if self.env.get("has_root"):
            return self._run(["su", "-c", shell_cmd], timeout=timeout)
        if self.env.get("has_adb"):
            return self._run(["adb", "shell", shell_cmd], timeout=timeout)
        return False, "", "no_root_or_adb"

    def connect_wireless_adb(self, port: int = 5555) -> dict:
        if not shutil.which("adb"):
            return {"ok": False, "error": "adb не установлен (pkg install android-tools)"}
        ok, out, err = self._run(["adb", "connect", f"127.0.0.1:{port}"], timeout=5)
        self.env = detect_environment()
        self.mode = self.env.get("control_mode", "standard_user")
        return {"ok": self.env.get("has_adb", False), "output": out or err, "mode": self.mode}

    def pair_wireless_adb(self, port: int, pairing_code: str) -> dict:
        if not shutil.which("adb"):
            return {"ok": False, "error": "adb не установлен"}
        ok, out, err = self._run(["adb", "pair", f"127.0.0.1:{port}", str(pairing_code)], timeout=8)
        return {"ok": ok, "output": out or err}

    def get_battery(self) -> dict:
        if self.is_termux and self.env.get("has_termux_api"):
            ok, out, _ = self._run(["termux-battery-status"], timeout=4)
            if ok and out:
                try:
                    return json.loads(out)
                except Exception:
                    pass
        ok, out, _ = self._exec_privileged("dumpsys battery")
        if ok and out:
            info = {}
            for line in out.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    info[k.strip().lower()] = v.strip()
            return info
        return {"status": "unavailable"}

    def get_device_info(self) -> dict:
        props = {}
        for key, prop in {
            "brand": "ro.product.brand",
            "model": "ro.product.model",
            "android_version": "ro.build.version.release",
            "sdk": "ro.build.version.sdk",
            "soc": "ro.board.platform",
        }.items():
            ok, out, _ = self._run(["getprop", prop], timeout=2)
            if ok and out:
                props[key] = out
        return {
            "control_mode": self.mode,
            "has_root": self.env.get("has_root"),
            "has_adb": self.env.get("has_adb"),
            "has_termux_api": self.env.get("has_termux_api"),
            "hardware": props,
            "battery": self.get_battery(),
        }

    def set_brightness(self, level: int) -> dict:
        level = max(0, min(255, int(level)))
        if self.is_termux and self.env.get("has_termux_api"):
            ok, _, err = self._run(["termux-brightness", str(level)])
            if ok:
                return {"ok": True, "backend": "termux-api", "brightness": level}
        ok, _, err = self._exec_privileged(f"settings put system screen_brightness {level}")
        return {"ok": ok, "backend": "privileged_shell", "brightness": level, "error": err}

    def set_volume(self, stream: str = "music", level: int = 7) -> dict:
        if self.is_termux and self.env.get("has_termux_api"):
            ok, _, err = self._run(["termux-volume", stream, str(level)])
            if ok:
                return {"ok": True, "backend": "termux-api", "stream": stream, "level": level}
        stream_map = {"music": 3, "ring": 2, "alarm": 4, "notification": 5}
        idx = stream_map.get(stream, 3)
        ok, _, err = self._exec_privileged(f"cmd media_session volume --stream {idx} --set {level}")
        return {"ok": ok, "backend": "privileged_shell", "error": err}

    def notify(self, title: str, text: str, notif_id: str = "ginist_alert") -> dict:
        if self.is_termux and self.env.get("has_termux_api"):
            ok, _, err = self._run(["termux-notification", "--id", notif_id, "--title", title, "--content", text])
            return {"ok": ok, "backend": "termux-api", "error": err}
        return {"ok": False, "error": "notifications_unavailable"}

    def launch_app(self, package_name: str) -> dict:
        ok, out, err = self._exec_privileged(f"monkey -p {package_name} -c android.intent.category.LAUNCHER 1")
        if ok:
            return {"ok": True, "backend": "privileged_shell", "package": package_name}
        if self.is_termux:
            ok2, out2, err2 = self._run([
                "am", "start", "--user", "0", "-a", "android.intent.action.MAIN",
                "-c", "android.intent.category.LAUNCHER", "-p", package_name
            ])
            return {"ok": ok2, "backend": "termux_am", "output": out2 or err2}
        return {"ok": False, "error": err}

    def open_url(self, url: str) -> dict:
        if self.is_termux and shutil.which("termux-open-url"):
            ok, _, err = self._run(["termux-open-url", url])
            return {"ok": ok, "backend": "termux-open-url", "error": err}
        ok, _, err = self._exec_privileged(f"am start -a android.intent.action.VIEW -d '{url}'")
        return {"ok": ok, "backend": "privileged_shell", "error": err}

    def set_clipboard(self, text: str) -> dict:
        if self.is_termux and shutil.which("termux-clipboard-set"):
            try:
                subprocess.run(["termux-clipboard-set"], input=text, text=True, timeout=3, check=True)
                return {"ok": True, "backend": "termux-api"}
            except Exception as e:
                return {"ok": False, "error": str(e)}
        return {"ok": False, "error": "clipboard_unavailable"}

    def get_clipboard(self) -> str:
        if self.is_termux and shutil.which("termux-clipboard-get"):
            ok, out, _ = self._run(["termux-clipboard-get"], timeout=3)
            if ok:
                return out
        return ""

    def input_keyevent(self, keycode: int) -> dict:
        ok, _, err = self._exec_privileged(f"input keyevent {int(keycode)}")
        return {"ok": ok, "keycode": keycode, "error": err}

    def input_tap(self, x: int, y: int) -> dict:
        ok, _, err = self._exec_privileged(f"input tap {int(x)} {int(y)}")
        return {"ok": ok, "x": x, "y": y, "error": err}

    def get_setting(self, namespace: str, key: str) -> str:
        ok, out, _ = self._exec_privileged(f"settings get {namespace} {key}")
        return out if ok else ""

    def put_setting(self, namespace: str, key: str, value: str) -> dict:
        ok, _, err = self._exec_privileged(f"settings put {namespace} {key} {value}")
        return {"ok": ok, "namespace": namespace, "key": key, "value": value, "error": err}

    def power_control(self, action: str) -> dict:
        action = action.lower()
        if action == "reboot":
            ok, _, err = self._exec_privileged("svc power reboot || reboot")
            return {"ok": ok, "action": "reboot", "error": err}
        if action in ("shutdown", "poweroff"):
            ok, _, err = self._exec_privileged("svc power shutdown || reboot -p")
            return {"ok": ok, "action": "poweroff", "error": err}
        if action == "screen_off":
            return self.input_keyevent(26)
        return {"ok": False, "error": f"unknown_action: {action}"}


if __name__ == "__main__":
    dc = DeviceController()
    print("=== ТЕСТ УПРАВЛЕНИЯ УСТРОЙСТВОМ (STEP 3) ===")
    print(json.dumps(dc.get_device_info(), ensure_ascii=False, indent=2))
