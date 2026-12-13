#!/usr/bin/env python3
import os
import sys
import json
import shutil
import platform
import subprocess


def _cmd_exists(name: str) -> bool:
    return shutil.which(name) is not None


def _check_root() -> bool:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return True
    if not _cmd_exists("su"):
        return False
    try:
        res = subprocess.run(["su", "-c", "id -u"], capture_output=True, text=True, timeout=2)
        return res.returncode == 0 and res.stdout.strip() == "0"
    except Exception:
        return False


def _check_adb() -> bool:
    if not _cmd_exists("adb"):
        return False
    try:
        res = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=2)
        lines = [l for l in res.stdout.splitlines()[1:] if "\tdevice" in l]
        return len(lines) > 0
    except Exception:
        return False


def detect_environment() -> dict:
    sys_name = platform.system().lower()
    arch = platform.machine().lower()
    prefix = os.environ.get("PREFIX", "")

    is_termux = "com.termux" in prefix or os.path.exists("/data/data/com.termux")
    is_wsl = False
    if sys_name == "linux" and os.path.exists("/proc/version"):
        try:
            with open("/proc/version", "r", encoding="utf-8", errors="ignore") as f:
                ver = f.read().lower()
                is_wsl = "microsoft" in ver or "wsl" in ver
        except Exception:
            pass

    if is_termux:
        env_type = "termux"
    elif is_wsl:
        env_type = "wsl2"
    elif sys_name == "windows":
        env_type = "windows"
    else:
        env_type = "linux"

    has_root = _check_root()
    has_adb = _check_adb() if env_type in ("termux", "linux", "wsl2") else False
    has_termux_api = _cmd_exists("termux-battery-status") if is_termux else False

    if has_root:
        control_mode = "privileged_root"
    elif has_adb or has_termux_api:
        control_mode = "userland_api_adb"
    else:
        control_mode = "standard_user"

    return {
        "env_type": env_type,
        "platform": sys_name,
        "arch": arch,
        "is_termux": is_termux,
        "is_wsl": is_wsl,
        "has_root": has_root,
        "has_adb": has_adb,
        "has_termux_api": has_termux_api,
        "control_mode": control_mode,
        "tools": {
            "git": _cmd_exists("git"),
            "nix": _cmd_exists("nix"),
            "sing_box": _cmd_exists("sing-box"),
            "yazi": _cmd_exists("yazi"),
            "ffmpeg": _cmd_exists("ffmpeg"),
        },
        "cpu_cores": os.cpu_count() or 1,
    }


if __name__ == "__main__":
    print(json.dumps(detect_environment(), ensure_ascii=False, indent=2))
