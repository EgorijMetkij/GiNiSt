import shutil
import subprocess


class DeviceController:
    def __init__(self):
        self.has_termux_api = bool(shutil.which("termux-battery-status"))

    def run_cmd(self, args, timeout: int = 10):
        try:
            res = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
            return res.stdout.strip()
        except Exception:
            return ""

    def battery_status(self) -> str:
        return self.run_cmd(["termux-battery-status"]) if self.has_termux_api else "{}"


DeviceControl = DeviceController
