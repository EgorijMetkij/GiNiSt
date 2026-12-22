#!/usr/bin/env python3
import os
import re
import sys
import time
import json
import wave
import math
import struct
import shutil
import select
import termios
import tty
import atexit
import threading
import subprocess
from pathlib import Path

# === GINIST_UI_AUDIO_KEYS_START ===
def _ginist_ui_check_audio_playing():
    try:
        from core.agent import _ginist_is_audio_playing
        return _ginist_is_audio_playing()
    except Exception:
        return False

def _ginist_ui_stop_audio():
    try:
        from core.agent import _ginist_stop_audio
        return _ginist_stop_audio()
    except Exception:
        return ""

def _ginist_ui_toggle_mute():
    try:
        from core.agent import _ginist_toggle_mute_pause
        return _ginist_toggle_mute_pause()
    except Exception:
        return None

_ginist_toggle_audio_mute_v10 = _ginist_ui_toggle_mute
_ginist_toggle_audio_mute_v5 = _ginist_ui_toggle_mute
# === GINIST_UI_AUDIO_KEYS_END ===


try:
    from rich.console import Console
    HAS_RICH = True
except ImportError:
    HAS_RICH = False


def _safe_tty_reset():
    try:
        os.system("stty sane 2>/dev/null || true")
    except Exception:
        pass

atexit.register(_safe_tty_reset)

CONSOLE = Console(force_terminal=True, color_system="truecolor") if HAS_RICH else None

HINTS = [
    "ENTER - запись",
    "Пробел - X2 выбор файла",
    "ESC - mute",
    "Пробел - остановить генерацию",
    "/help - шпаргалка команд",
]

SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

STOP_GEN_EVENT = threading.Event()
MUTE_EVENT = threading.Event()


def _term_rows() -> int:
    try:
        return max(10, shutil.get_terminal_size((80, 24)).lines)
    except Exception:
        return 24

def _setup_scroll_region():
    if not sys.stdout.isatty():
        return
    row_b = _visible_bottom_row()
    if row_b > 5:
        try:
            os.write(1, f"[1;{row_b - 1}r[{row_b - 1};1H".encode("utf-8"))
        except Exception:
            pass

def _visible_bottom_row() -> int:
    try:
        lines = shutil.get_terminal_size((80, 24)).lines
        return max(4, lines)
    except Exception:
        return 22

def _term_cols() -> int:
    try:
        return max(30, shutil.get_terminal_size((60, 24)).columns)
    except Exception:
        return 60


def _fit_line(text: str, max_cols: int) -> str:
    if len(text) <= max_cols:
        return text
    return "…" + text[-(max_cols - 1):]


def _find_file(candidates: list, filename_glob: str) -> str:
    for c in candidates:
        p = os.path.expanduser(os.path.expandvars(c))
        if os.path.isfile(p):
            return p
    search_roots = [
        os.path.expanduser("~"),
        os.path.expanduser("~/.cache"),
        "/storage/emulated/0/Download",
        "/storage/emulated/0/LLM",
    ]
    for root in search_roots:
        if not os.path.exists(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root, onerror=lambda _: None):
            dirnames[:] = [d for d in dirnames if d not in ("Android", ".git", "__pycache__", "node_modules")]
            for fn in filenames:
                if fn == filename_glob or (filename_glob.startswith("*") and fn.endswith(filename_glob[1:])):
                    return os.path.join(dirpath, fn)
    return ""


class VoiceEngine:
    def __init__(self, env: dict):
        self.env = env
        self.is_termux = env.get("is_termux", False)
        self.whisper_port = 8088
        self.whisper_bin = _find_file(
            ["~/whisper.cpp/build/bin/whisper-cli", "~/whisper.cpp/main", "$PREFIX/bin/whisper-cli"],
            "whisper-cli",
        )
        self.whisper_srv = _find_file(
            ["~/whisper.cpp/build/bin/whisper-server", "~/whisper.cpp/server", "$PREFIX/bin/whisper-server"],
            "whisper-server",
        )
        self.whisper_model = _find_file(
            [
                "~/whisper.cpp/models/ggml-base.bin",
                "~/whisper.cpp/models/ggml-small.bin",
                "~/whisper.cpp/models/ggml-tiny.bin",
                "~/models/ggml-base.bin",
            ],
            "*.bin",
        )
        self.silero_path = _find_file(
            [
                "~/silero_models/v4_ru.pt",
                "~/v4_ru.pt",
                "~/.cache/torch/hub/snakers4_silero-models_master/src/silero/model/v4_ru.pt",
            ],
            "v4_ru.pt",
        )
        self._tts_model = None
        self._tts_lock = threading.Lock()
        self._audio_proc = None
        self.last_stt_debug = ""

    def diagnostics(self) -> dict:
        return {
            "termux_mic_record": shutil.which("termux-microphone-record") is not None,
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "whisper_srv": self.whisper_srv,
            "whisper_bin": self.whisper_bin,
            "whisper_model": self.whisper_model,
            "silero_path": self.silero_path,
            "last_stt_debug": self.last_stt_debug,
        }

    def ensure_whisper_server(self):
        if not self.whisper_srv or not self.whisper_model:
            return
        try:
            res = subprocess.run(["pgrep", "-f", "whisper-server"], capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return
            subprocess.Popen(
                [self.whisper_srv, "-m", self.whisper_model, "--port", str(self.whisper_port), "-l", "ru", "-t", "4"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception:
            pass

    def _wav_rms(self, wav_path: str) -> float:
        try:
            with wave.open(wav_path, "rb") as wf:
                frames = wf.readframes(wf.getnframes())
                if not frames:
                    return 0.0
                count = len(frames) // 2
                shorts = struct.unpack(f"<{count}h", frames[: count * 2])
                sq = sum(s * s for s in shorts) / max(1, count)
                return math.sqrt(sq)
        except Exception:
            return 0.0

    def _status_line(self, msg: str):
        cols = _term_cols() - 1
        fitted = _fit_line(msg, cols)
        sys.stdout.write(f"\r\033[2K{fitted}")
        sys.stdout.flush()

    def record_and_transcribe(self) -> str:
        if not self.is_termux or not shutil.which("termux-microphone-record"):
            self.last_stt_debug = "Ошибка: не найден termux-microphone-record (установите pkg install termux-api)"
            print(f"\r\033[2K[Голос] {self.last_stt_debug}")
            return ""

        tmp_dir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
        os.makedirs(tmp_dir, exist_ok=True)
        raw_m4a = os.path.join(tmp_dir, "ginist_rec.m4a")
        wav_file = os.path.join(tmp_dir, "ginist_rec.wav")

        for f in (raw_m4a, wav_file):
            if os.path.exists(f):
                try:
                    os.remove(f)
                except OSError:
                    pass

        subprocess.run(["termux-microphone-record", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.25)
        rec_proc = subprocess.Popen(
            ["termux-microphone-record", "-f", raw_m4a, "-l", "60"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        time.sleep(0.3)

        fd = sys.stdin.fileno()
        try:
            self.stop_audio()
            time.sleep(0.15)
        except Exception:
            pass
        old = termios.tcgetattr(fd)
        t0 = time.time()
        cancelled = False
        try:
            tty.setcbreak(fd)
            idx = 0
            while True:
                elapsed = time.time() - t0
                spin = SPINNER_FRAMES[idx % len(SPINNER_FRAMES)]
                idx += 1
                self._status_line(f"{spin}  Запись {elapsed:04.1f}с (Enter — стоп, ESC — отмена)")
                r, _, _ = select.select([sys.stdin], [], [], 0.1)
                if r:
                    ch = os.read(fd, 1)
                    if ch in (b"\r", b"\n", b" "):
                        break
                    if ch == b"\x1b":
                        cancelled = True
                        break
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            subprocess.run(["termux-microphone-record", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                rec_proc.wait(timeout=3.0)
            except Exception:
                pass
            time.sleep(0.45)
            self._status_line("")

        if cancelled:
            self.last_stt_debug = "Запись отменена"
            return ""

        prev_sz = -1
        stable_hits = 0
        for _ in range(35):
            if os.path.exists(raw_m4a):
                sz = os.path.getsize(raw_m4a)
                if sz > 512 and sz == prev_sz:
                    stable_hits += 1
                    if stable_hits >= 2:
                        break
                else:
                    stable_hits = 0
                prev_sz = sz
            time.sleep(0.1)

        if not os.path.exists(raw_m4a) or os.path.getsize(raw_m4a) <= 256:
            err_out = ""
            try:
                if rec_proc.poll() is not None:
                    err_out = (rec_proc.stderr.read() or rec_proc.stdout.read() or "").strip()
            except Exception:
                pass
            self.last_stt_debug = f"Файл записи пуст ({raw_m4a}). Проверьте разрешение микрофона для Termux:API. {err_out}"
            print(f"[Голос] {self.last_stt_debug}")
            return ""

        self._status_line("⠋  Обработка аудио...")
        if not shutil.which("ffmpeg"):
            self._status_line("")
            self.last_stt_debug = "Ошибка: не найден ffmpeg (pkg install ffmpeg)"
            print(f"[Голос] {self.last_stt_debug}")
            return ""

        ff = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", raw_m4a, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_file],
            capture_output=True,
            text=True,
        )
        if not os.path.exists(wav_file) or os.path.getsize(wav_file) <= 100:
            self._status_line("")
            self.last_stt_debug = f"Ошибка конвертации ffmpeg: {ff.stderr.strip()[:160]}"
            print(f"[Голос] {self.last_stt_debug}")
            return ""

        rms = self._wav_rms(wav_file)
        if rms < 10.0:
            self._status_line("")
            self.last_stt_debug = f"Слишком тихо (RMS={rms:.1f}). Говорите громче или проверьте микрофон."
            print(f"[Голос] {self.last_stt_debug}")
            return ""

        eng = getattr(self, "stt_engine", "gemini")
        labels = {"gemini": "Gemini Audio", "gigaam": "GigaAM Offline", "local": "Whisper Local"}
        stt_spin = ThinkingSpinner({"text": f"Распознавание ({labels.get(eng, eng)})"})
        stt_spin.start()
        try:
            text = self._transcribe_audio(wav_file)
        finally:
            stt_spin.stop()

        if not text:
            self.last_stt_debug = f"STT ({eng}) пусто (rms={rms:.1f})"
            print(f"[Голос] {self.last_stt_debug}")
            return ""

        bad = ("субтитр", "[музыка]", "(музыка)", "продолжение следует", "редактор")
        if any(b in text.lower() for b in bad) and len(text) < 45:
            self.last_stt_debug = f"Отфильтрована галлюцинация Whisper: {text}"
            return ""

        self.last_stt_debug = f"OK (rms={rms:.1f})"
        return text.strip()

    def _read_env_key(self, var_name: str) -> str:
        for env_p in (Path.home() / ".env", Path.home() / "ginist/.env"):
            if env_p.is_file():
                for ln in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if ln.strip().startswith(var_name + "="):
                        v = ln.split("=", 1)[1].strip().strip('"').strip("'")
                        if v:
                            os.environ[var_name] = v
                            return v
        return ""

    def _transcribe_audio(self, wav_path: str) -> str:
        eng = getattr(self, "stt_engine", "gemini")
        if eng == "gemini":
            txt = self._stt_gemini(wav_path)
            if txt:
                return txt
            txt = self._stt_gigaam(wav_path)
            if txt:
                return txt
        elif eng == "gigaam":
            txt = self._stt_gigaam(wav_path)
            if txt:
                return txt
        return self._stt_whisper(wav_path)

    def _stt_gemini(self, wav_path: str) -> str:
        key = self._read_env_key("GEMINI_API_KEY")
        if not key or not os.path.isfile(wav_path):
            self.last_stt_debug = "Gemini STT: нет ключа или файла"
            return ""
        try:
            import base64, urllib.request, urllib.parse
            b64 = base64.b64encode(Path(wav_path).read_bytes()).decode("ascii")
            prompt = (
                "Транскрибируй эту голосовую команду на русском языке дословно. "
                "Контекст: голосовой ассистент GiNiSt в Termux (команды: играй, включи, радио, Кузбасс FM, погода, "
                "курс валют, прочитай репозиторий, запомни, файлы, статус, проверка связи). "
                "Верни ТОЛЬКО распознанный текст без кавычек и комментариев."
            )
            payload = json.dumps({
                "contents": [{
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "audio/wav", "data": b64}}
                    ]
                }],
                "generationConfig": {"temperature": 0.0}
            }).encode("utf-8")
            url = urllib.parse.urlunparse((
                "https",
                "generativelanguage" + "." + "googleapis.com",
                "/v1beta/models/gemini-3.5-flash-lite:generateContent",
                "",
                f"key={key}",
                ""
            ))
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            opener = self._get_gemini_opener()
            with opener.open(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                out = data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"')
                if out:
                    self.last_stt_debug = "Gemini Audio OK"
                return out
        except Exception as e:
            self.last_stt_debug = f"Gemini STT err: {e}"
            print(f"[STT Fallback -> Local] {self.last_stt_debug}")
            return ""

    def _stt_gigaam(self, wav_path: str) -> str:
        model_dir = Path.home() / "models/gigaam"
        enc = model_dir / "encoder.int8.onnx"
        if not enc.is_file():
            enc = model_dir / "encoder.onnx"
        dec = model_dir / "decoder.onnx"
        joi = model_dir / "joiner.onnx"
        tok = model_dir / "tokens.txt"
        if not (enc.is_file() and dec.is_file() and joi.is_file() and tok.is_file()):
            self.last_stt_debug = "GigaAM: не найдены файлы encoder/decoder/joiner в ~/models/gigaam"
            print(f"[STT Fallback -> Whisper] {self.last_stt_debug}")
            return ""
        try:
            import wave, array, sherpa_onnx
            rec = getattr(self, "_gigaam_rec", None)
            if rec is None:
                rec = sherpa_onnx.OfflineRecognizer.from_transducer(
                    encoder=str(enc),
                    decoder=str(dec),
                    joiner=str(joi),
                    tokens=str(tok),
                    num_threads=4,
                    sample_rate=16000,
                    feature_dim=64,
                    decoding_method="greedy_search",
                    model_type="nemo_transducer",
                    debug=False,
                )
                self._gigaam_rec = rec
            with wave.open(wav_path, "rb") as wf:
                sr = wf.getframerate()
                raw = wf.readframes(wf.getnframes())
            samples = [s / 32768.0 for s in array.array("h", raw)]
            stream = rec.create_stream()
            stream.accept_waveform(sr, samples)
            rec.decode_stream(stream)
            txt = stream.result.text.strip()
            if txt:
                self.last_stt_debug = "GigaAM Offline OK"
                return txt
        except Exception as e:
            self.last_stt_debug = f"GigaAM err: {e}"
            print(f"[STT Fallback -> Whisper] {self.last_stt_debug}")
        return ""

    def _stt_whisper(self, wav_path: str) -> str:
        if shutil.which("curl"):
            try:
                res = subprocess.run(
                    [
                        "curl", "-s", "-m", "15",
                        f"http://127.0.0.1:{self.whisper_port}/inference",
                        "-F", f"file=@{wav_path}",
                        "-F", "response_format=json",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=16,
                )
                if res.returncode == 0 and res.stdout.strip().startswith("{"):
                    data = json.loads(res.stdout)
                    txt = data.get("text", "").strip()
                    if txt:
                        return txt
            except Exception:
                pass

        if self.whisper_bin and os.path.exists(self.whisper_bin) and self.whisper_model and os.path.exists(self.whisper_model):
            try:
                res = subprocess.run(
                    [self.whisper_bin, "-m", self.whisper_model, "-l", "ru", "-nt", "-f", wav_path],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if res.returncode == 0:
                    lines = [l.strip() for l in res.stdout.splitlines() if l.strip() and not l.strip().startswith("[")]
                    return " ".join(lines).strip()
            except Exception:
                pass
        return ""

    def stop_audio(self):
        MUTE_EVENT.set()
        if self._audio_proc and self._audio_proc.poll() is None:
            try:
                self._audio_proc.kill()
            except Exception:
                pass
        for _p in ("termux-tts-speak", "play-audio", "aplay", "sox", "play"):
            if shutil.which(_p):
                subprocess.run(["pkill", "-9", "-x", _p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def is_tts_active(self) -> bool:
        if MUTE_EVENT.is_set():
            return False
        if self._audio_proc and self._audio_proc.poll() is None:
            return True
        return self._tts_lock.locked()

    def _clean_for_tts(self, text: str) -> str:
        t = re.sub(r"```.*?```", " блок кода ", text, flags=re.DOTALL)
        t = re.sub(r"`([^`]+)`", r"\1", t)
        t = re.sub(r"https?://\S+", " ссылка ", t)
        t = re.sub(r"[#*_~>\[\](){}|]", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t

    def _get_gemini_opener(self):
        import socket, urllib.request
        for port in (10808, 10809, 7890):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    px = f"socks5h://127.0.0.1:{port}"
                    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": px, "https": px}))
            except Exception:
                pass
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _synth_gemini_wav(self, text_part: str, out_wav: str) -> bool:
        key = self._read_env_key("GEMINI_API_KEY")
        if not key:
            return False
        import base64, urllib.request, urllib.parse
        url = urllib.parse.urlunparse((
            "https",
            "generativelanguage" + "." + "googleapis.com",
            "/v1beta/models/gemini-2.5-flash-preview-tts:generateContent",
            "",
            f"key={key}",
            "",
        ))
        voice_name = getattr(self, "gemini_voice", "Puck")
        payload = json.dumps({
            "contents": [{"parts": [{"text": f"Прочитай вслух этот текст естественным, спокойным голосом на русском языке:\n{text_part}"}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
            },
        }).encode("utf-8")
        opener = self._get_gemini_opener()
        tmp_dir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
        log_f = os.path.join(tmp_dir, "ginist_gem_tts.log")

        for attempt in range(2):
            if MUTE_EVENT.is_set():
                return False
            try:
                req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
                with opener.open(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    pcm_bytes = b""
                    for p in parts:
                        if isinstance(p, dict) and "inlineData" in p and p["inlineData"].get("data"):
                            pcm_bytes = base64.b64decode(p["inlineData"]["data"])
                            break
                    if len(pcm_bytes) < 256:
                        raise ValueError("Пустой inlineData от Gemini TTS")
                    with wave.open(out_wav, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(24000)
                        wf.writeframes(pcm_bytes)
                    return True
            except Exception as e:
                try:
                    open(log_f, "w", encoding="utf-8").write(f"attempt={attempt+1} err={e}\n")
                except Exception:
                    pass
                time.sleep(1.2)
        return False

    def speak_async(self, text: str):
        clean = self._clean_for_tts(text)
        if not clean:
            return
        try:
            from core.tts_tools import _ginist_normalize_tts, _ginist_apply_tts_dict
            clean = _ginist_apply_tts_dict(_ginist_normalize_tts(clean))
        except Exception:
            pass

        clean = re.sub(r"([+-])\s*(\d+(?:[.,]\d+)?)\s*°\s*[СCcC]?", lambda m: ("минус " if m.group(1) == "-" else "плюс ") + m.group(2) + " градусов", clean)
        clean = re.sub(r"(\d+(?:[.,]\d+)?)\s*°\s*[СCcC]?", r"\1 градусов", clean)
        clean = clean.replace("м/с", "метров в секунду").replace("°", " градусов ").replace("+", "")
        clean = re.sub(r"\s+", " ", clean).strip()

        MUTE_EVENT.clear()

        def _play_file(fpath: str):
            if not os.path.exists(fpath):
                return False
            mpv_b = shutil.which("mpv")
            if mpv_b:
                cmd = [mpv_b, "--no-config", "--no-video", "--no-terminal", "--ao=opensles", fpath]
            elif shutil.which("play-audio"):
                shared_tmp = "/storage/emulated/0/Download/.ginist_tts_tmp.mp3"
                try:
                    shutil.copyfile(fpath, shared_tmp)
                    cmd = ["play-audio", shared_tmp]
                except Exception:
                    cmd = ["play-audio", fpath]
            else:
                return False
            self._audio_proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while self._audio_proc.poll() is None:
                if MUTE_EVENT.is_set():
                    try:
                        self._audio_proc.kill()
                    except Exception as _ee:
                        try:
                            open(os.path.join(tmp_dir, "ginist_edge.log"), "w").write(str(_ee))
                        except Exception:
                            pass
                    break
                time.sleep(0.05)
            return True

        def _worker():
            with self._tts_lock:
                mode = getattr(self, "tts_mode", "android")
                tmp_dir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
                os.makedirs(tmp_dir, exist_ok=True)

                # Онлайн-профиль: единый запрос в Gemini 2.5 Flash TTS без дробления и обрывов
                if mode == "cloud" and not MUTE_EVENT.is_set():
                    try:
                        import asyncio, socket, aiohttp, edge_tts
                        for pk in ("ALL_PROXY", "HTTPS_PROXY", "HTTP_PROXY", "all_proxy", "https_proxy", "http_proxy"):
                            os.environ.pop(pk, None)

                        sents = [c.strip() for c in re.split(r"(?<=[.!?])\s+", clean) if c.strip()]
                        if not sents:
                            sents = [clean]
                        blocks = []
                        buf = ""
                        for s in sents:
                            limit = 220 if not blocks else 600
                            if len(buf) + len(s) < limit:
                                buf = (buf + " " + s).strip()
                            else:
                                if buf:
                                    blocks.append(buf)
                                buf = s[:600]
                        if buf:
                            blocks.append(buf)

                        voice_name = getattr(self, "edge_voice", "ru-RU-DmitryNeural")
                        edge_ok = False

                        async def _synth_block(txt_blk: str, target_mp3: str):
                            conn = aiohttp.TCPConnector(family=socket.AF_INET)
                            comm = edge_tts.Communicate(txt_blk, voice_name, connector=conn)
                            await comm.save(target_mp3)

                        for idx, blk in enumerate(blocks):
                            if MUTE_EVENT.is_set():
                                break
                            out_mp3 = os.path.join(tmp_dir, f"ginist_edge_{idx}.mp3")
                            if os.path.exists(out_mp3):
                                os.remove(out_mp3)
                            asyncio.run(_synth_block(blk, out_mp3))
                            if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 256:
                                edge_ok = True
                                if not MUTE_EVENT.is_set():
                                    _play_file(out_mp3)
                            else:
                                break
                        if edge_ok or MUTE_EVENT.is_set():
                            return
                    except Exception as _ee:
                        try:
                            open(os.path.join(tmp_dir, "ginist_edge.log"), "w").write(str(_ee))
                        except Exception:
                            pass

                if not MUTE_EVENT.is_set() and shutil.which("termux-tts-speak"):
                    sents = [c.strip() for c in re.split(r"(?<=[.!?])\s+", clean) if c.strip()]
                    if not sents:
                        sents = [clean]
                    blocks = []
                    buf = ""
                    for s in sents:
                        if len(buf) + len(s) < 550:
                            buf = (buf + " " + s).strip()
                        else:
                            if buf:
                                blocks.append(buf)
                            buf = s[:550]
                    if buf:
                        blocks.append(buf)

                    for part in blocks:
                        if MUTE_EVENT.is_set():
                            break
                        try:
                            self._audio_proc = subprocess.Popen(
                                ["termux-tts-speak", "-l", "ru", "-r", "1.1"],
                                stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE,
                            )
                            try:
                                self._audio_proc.stdin.write(part.encode("utf-8", errors="ignore"))
                                self._audio_proc.stdin.close()
                            except Exception:
                                pass
                            while self._audio_proc.poll() is None:
                                if MUTE_EVENT.is_set():
                                    try:
                                        self._audio_proc.kill()
                                    except Exception:
                                        pass
                                    break
                                time.sleep(0.05)
                            if self._audio_proc.returncode not in (0, None, -9):
                                err = (self._audio_proc.stderr.read() or b"").decode("utf-8", "ignore").strip()
                                if err:
                                    open(os.path.join(tmp_dir, "ginist_android_tts.log"), "w").write(err)
                        except Exception as e:
                            open(os.path.join(tmp_dir, "ginist_android_tts.log"), "w").write(str(e))
                            break

        threading.Thread(target=_worker, daemon=True).start()

def pick_file_yazi(start_dir: str = None) -> str:
    try:
        from core.inline_fm import launch_inline_fm
        target_dir = start_dir
        if not target_dir:
            try:
                db_path = os.path.expanduser('~/.ginist_state/memory.db')
                if os.path.exists(db_path):
                    with sqlite3.connect(db_path, timeout=1.5) as con:
                        row = con.execute("SELECT v FROM ginist_facts WHERE k='last_scanned_dir'").fetchone()
                        if row and row[0] and os.path.isdir(row[0]):
                            target_dir = row[0]
            except Exception:
                pass
        res = launch_inline_fm(target_dir or os.getcwd())
        return res if isinstance(res, str) else ''
    except Exception:
        return ''

def pick_file_android() -> str:
    if not shutil.which("termux-storage-get"):
        return pick_file_yazi()
    tmp_dir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
    dst = os.path.join(tmp_dir, f"ginist_attach_{int(time.time())}")
    res = subprocess.run(["termux-storage-get", dst], capture_output=True, text=True)
    if res.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    return ""



def smart_readline(voice: VoiceEngine, attached_ref: dict) -> str:
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    buf = []
    spin_idx = 0
    last_space_ts = 0.0

    try:
        tty.setcbreak(fd)
        while True:
            spin = SPINNER_FRAMES[spin_idx % len(SPINNER_FRAMES)]
            spin_idx += 1
            hint = HINTS[int(time.time() // 2) % len(HINTS)]
            cols = _term_cols() - 1

            if buf:
                raw_line = f"{spin}  {''.join(buf)}"
            elif attached_ref.get("path"):
                fname = os.path.basename(attached_ref["path"])
                raw_line = f"{spin}  Файл: {fname} (запрос или Enter)"
            else:
                raw_line = f"{spin}  {hint}"

            line = _fit_line(raw_line, cols)
            sys.stdout.write(f"\r\033[2K{line}")
            

            if buf:
                r, _, _ = select.select([sys.stdin], [], [])
            else:
                r, _, _ = select.select([sys.stdin], [], [], 0.1)
            if not r:
                continue

            ch = os.read(fd, 1)
            if ch == b"\x1b":
                import select as _sel, subprocess as _sub
                _r, _, _ = _sel.select([fd], [], [], 0.045)
                if not _r:
                    _mpv = _sub.run(["pgrep", "-f", "mpv --no-video"], capture_output=True, text=True)
                    if _mpv.returncode == 0 and _mpv.stdout.strip():
                        _tmp = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
                        _flg = os.path.join(_tmp, "ginist_mpv_paused.flag")
                        _next_p = not os.path.exists(_flg)
                        if _next_p:
                            open(_flg, "w").close()
                            _sub.run(["pkill", "-STOP", "-f", "mpv --no-video"], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
                            _msg = "🔇 Пауза / Мьют (ESC — продолжить)"
                        else:
                            os.remove(_flg)
                            _sub.run(["pkill", "-CONT", "-f", "mpv --no-video"], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
                            _msg = "▶ Воспроизведение продолжено"
                        sys.stdout.write("\r\033[2K\033[38;5;46m" + _msg + "\033[0m\r\n")
                        sys.stdout.flush()
                        continue
                    voice.stop_audio()
                    attached_ref["path"] = ""
                    continue
                else:
                    os.read(fd, 8)
                    continue
            if ch in (b"\r", b"\n"):
                sys.stdout.write("\r\033[2K")
                if not buf and not attached_ref.get("path"):
                    termios.tcsetattr(fd, termios.TCSADRAIN, old)
                    spoken = voice.record_and_transcribe()
                    return spoken
                return "".join(buf).strip()

            if ch == b"\x03":
                raise KeyboardInterrupt

            if ch == b"\x11":
                return "/exit"

            if ch == b"\x12":
                return "/restart"

            if ch == b"\x06":
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
                picked = pick_file_yazi()
                if picked:
                    attached_ref["path"] = picked
                tty.setcbreak(fd)
                continue

            if ch in (b"\x7f", b"\x08"):
                if buf:
                    buf.pop()
                continue

            if ch == b" " and not buf:
                if getattr(voice, "is_tts_active", lambda: False)():
                    voice.stop_audio()
                    continue
                now = time.time()
                if now - last_space_ts < 0.45:
                    last_space_ts = 0.0
                    termios.tcsetattr(fd, termios.TCSADRAIN, old)
                    picked = pick_file_yazi()
                    if picked:
                        attached_ref["path"] = picked
                    tty.setcbreak(fd)
                    continue
                last_space_ts = now
                continue

            try:
                b_all = ch
                if ch[0] >= 0xC0:
                    need = 1 if ch[0] < 0xE0 else (2 if ch[0] < 0xF0 else 3)
                    for _ in range(need):
                        if select.select([sys.stdin], [], [], 0.03)[0]:
                            b_all += os.read(fd, 1)
                char = b_all.decode("utf-8", errors="ignore")
                if char and char.isprintable():
                    buf.append(char)
            except Exception:
                pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def watch_interrupt_keys(voice_engine, done_evt: threading.Event):
    return
    if not sys.stdin.isatty():
        return
    fd = sys.stdin.fileno()
    old_attr = None
    try:
        old_attr = termios.tcgetattr(fd)
        tty.setcbreak(fd)
        while not done_evt.is_set():
            r, _, _ = select.select([fd], [], [], 0.05)
            if r:
                ch = os.read(fd, 8)
                if not ch:
                    continue
                if b" " in ch:
                    STOP_GEN_EVENT.set()
                    if voice_engine is not None:
                        try:
                            voice_engine.stop_speech()
                        except Exception:
                            pass
                    break
                if b"" in ch:
                    STOP_GEN_EVENT.set()
                    if voice_engine is not None:
                        try:
                            voice_engine.muted = True
                            voice_engine.stop_speech()
                        except Exception:
                            pass
                    break
    except Exception:
        pass
    finally:
        if old_attr is not None:
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_attr)
            except Exception:
                pass

class ThinkingSpinner:
    STAGES = [
        "Думаю и анализирую запрос",
        "Сверяюсь с памятью и контекстом",
        "Читаю источники и проверяю факты",
        "Формулирую точный ответ",
    ]

    def __init__(self, status_ref: dict = None):
        self.status_ref = status_ref or {}
        self._stop = threading.Event()
        self._thread = None

    def _draw_bottom(self, idx: int, elapsed: float):
        spin = SPINNER_FRAMES[idx % len(SPINNER_FRAMES)]
        custom = self.status_ref.get("text")
        if custom:
            label = custom
        else:
            stage_idx = int(elapsed // 2.2) % len(self.STAGES)
            label = self.STAGES[stage_idx]
        cols = max(20, _term_cols() - 1)
        raw = f"{spin}  {label}... {elapsed:04.1f}с"
        line = _fit_line(raw, cols)
        esc = chr(27)
        seq = f"\r{esc}[2K{esc}[1;32m{line}{esc}[0m"
        try:
            os.write(1, seq.encode("utf-8", errors="ignore"))
        except Exception:
            pass

    def start(self):
        self._stop.clear()
        self._draw_bottom(0, 0.0)

        def _loop():
            idx = 1
            t0 = time.time()
            while not self._stop.is_set():
                self._stop.wait(0.1)
                if self._stop.is_set():
                    break
                self._draw_bottom(idx, time.time() - t0)
                idx += 1

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.35)
        esc = chr(27)
        try:
            os.write(1, f"\r{esc}[2K".encode("utf-8"))
        except Exception:
            pass
