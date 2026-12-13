import urllib.request


class NetAutonomy:
    def __init__(self, timeout: int = 8):
        self.timeout = timeout

    def check_online(self) -> bool:
        try:
            urllib.request.urlopen("https://www.google.com/generate_204", timeout=4)
            return True
        except Exception:
            return False

    def fetch_url(self, url: str, max_bytes: int = 65536) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": "GiNiSt/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return resp.read(max_bytes).decode("utf-8", errors="replace")
