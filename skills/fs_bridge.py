#!/usr/bin/env python3
import os
import sys
import json
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.env_detector import detect_environment


class FSBridge:
    def __init__(self):
        self.env = detect_environment()
        self.roots = self._discover_roots()

    def _discover_roots(self) -> dict:
        roots = {"home": str(Path.home())}
        etype = self.env["env_type"]

        if etype == "termux":
            for name, path in {
                "internal_storage": "/storage/emulated/0",
                "downloads": "/storage/emulated/0/Download",
                "termux_downloads": os.path.expanduser("~/storage/downloads"),
                "llm_shared": os.path.expanduser("~/storage/shared/LLM"),
            }.items():
                if os.path.exists(path):
                    roots[name] = path
        elif etype == "wsl2":
            if os.path.exists("/mnt/c/Users"):
                roots["windows_c"] = "/mnt/c"
        elif etype == "windows":
            roots["system_drive"] = os.environ.get("SystemDrive", "C:\\")

        return roots

    def disk_usage(self, key: str = "home") -> dict:
        target = self.roots.get(key, self.roots["home"])
        total, used, free = shutil.disk_usage(target)
        gb = 1024 ** 3
        return {
            "path": target,
            "total_gb": round(total / gb, 2),
            "used_gb": round(used / gb, 2),
            "free_gb": round(free / gb, 2),
        }

    def find_files(self, pattern: str, root_key: str = None, limit: int = 30) -> list:
        base = self.roots.get(root_key) if root_key else self.roots.get("internal_storage", self.roots["home"])
        pat = pattern.lower()
        found = []
        for dirpath, dirnames, filenames in os.walk(base, onerror=lambda _: None):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "Android"]
            for fn in filenames:
                if pat in fn.lower():
                    full = os.path.join(dirpath, fn)
                    try:
                        size_mb = round(os.path.getsize(full) / (1024 * 1024), 2)
                    except OSError:
                        size_mb = 0.0
                    found.append({"path": full, "size_mb": size_mb})
                    if len(found) >= limit:
                        return found
        return found


if __name__ == "__main__":
    fs = FSBridge()
    print(json.dumps({"roots": fs.roots, "disk": fs.disk_usage()}, ensure_ascii=False, indent=2))
