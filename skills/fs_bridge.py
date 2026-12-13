import os


class FSBridge:
    def __init__(self, roots=None):
        home = os.path.expanduser("~")
        shared = "/storage/emulated/0"
        default_roots = [home, shared] if os.path.exists(shared) else [home]
        self.roots = list(roots) if roots else default_roots
        self.allowed_roots = list(self.roots)

    def is_allowed(self, path: str) -> bool:
        if not path:
            return False
        ap = os.path.abspath(os.path.expanduser(path))
        return any(ap == r or ap.startswith(r.rstrip("/") + "/") for r in self.roots)

    def list_dir(self, path: str = None):
        target = os.path.abspath(os.path.expanduser(path or self.roots[0]))
        if not os.path.isdir(target):
            return []
        return sorted(os.listdir(target))

    def read_text(self, path: str, max_chars: int = 12000) -> str:
        target = os.path.abspath(os.path.expanduser(path))
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            return f.read(max_chars)

    def write_text(self, path: str, content: str):
        target = os.path.abspath(os.path.expanduser(path))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return target
