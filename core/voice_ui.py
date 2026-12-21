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

def _ginist_toggle_audio_mute_v10():
    import os, json, socket, subprocess
    tmp_dir = os.environ.get('TMPDIR', '/data/data/com.termux/files/usr/tmp')
    state_file = os.path.join(tmp_dir, 'ginist_audio_paused.flag')
    sock_path = os.path.join(tmp_dir, 'ginist_mpv.sock')
    is_paused = os.path.exists(state_file)
    next_state = not is_paused
    try:
        if next_state:
            open(state_file, 'w').close()
        else:
            if os.path.exists(state_file):
                os.remove(state_file)
    except Exception:
        pass
    if os.path.exists(sock_path):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.2)
            s.connect(sock_path)
            msg1 = (json.dumps({'command': ['set_property', 'mute', next_state]}) + chr(10)).encode('utf-8')
            msg2 = (json.dumps({'command': ['set_property', 'pause', next_state]}) + chr(10)).encode('utf-8')
            s.sendall(msg1 + msg2)
            s.close()
        except Exception:
            pass
    try:
        sig = '-STOP' if next_state else '-CONT'
        subprocess.run(['pkill', sig, '-f', 'mpv'], capture_output=True)
    except Exception:
        pass
    try:
        subprocess.run(['termux-media-player', 'pause' if next_state else 'play'], capture_output=True)
    except Exception:
        pass
    return next_state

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
        return False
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
                    if ch in (b'\x1b', '\x1b', 27):
                        import select as _ginist_sel, subprocess as _ginist_sub
                        _r, _, _ = _ginist_sel.select([fd], [], [], 0.045)
                        if not _r:
                            _mpv_up = False
                            try:
                                _pg = _ginist_sub.run(['pgrep', '-f', 'mpv'], capture_output=True, text=True)
                                _mpv_up = bool(_pg.stdout.strip())
                            except Exception:
                                pass
                            if _mpv_up:
                                _is_m = _ginist_toggle_audio_mute_v5()
                                _lbl = '\r\n\x1b[33m🔇 Пауза / Мьют (ESC — вернуть, Пробел — стоп)\x1b[0m\r\n' if _is_m else '\r\n\x1b[32m▶ Воспроизведение возобновлено\x1b[0m\r\n'
                                os.write(1, _lbl.encode('utf-8'))
                                continue
                    # GINIST_ESC_KILL_TTS: остановка озвучки по ESC без потери ввода
                    if ch == "\x1b":
                        import subprocess as _sp
                        for _proc in ("play", "aplay", "mpv", "ffplay", "paplay"):
                            _sp.run(["pkill", "-9", "-x", _proc], stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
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
        self._status_line(f"⠙  Распознавание ({labels.get(eng, eng)})...")
        text = self._transcribe_audio(wav_file)
        self._status_line("")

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
        val = os.environ.get(var_name, "").strip()
        if val:
            return val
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
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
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
        for _p in ("play-audio", "aplay", "sox", "play"):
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

    def speak_async(self, text: str):
        clean = self._clean_for_tts(text)
        if not clean or not self.silero_path or not os.path.exists(self.silero_path):
            return
        MUTE_EVENT.clear()

        def _worker():
            with self._tts_lock:
                try:
                    import torch
                    if self._tts_model is None:
                        imp = torch.package.PackageImporter(self.silero_path)
                        self._tts_model = imp.load_pickle("tts_models", "model")
                        self._tts_model.to(torch.device("cpu"))

                    chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+", clean) if c.strip()]
                    merged = []
                    buf = ""
                    for c in chunks:
                        if len(buf) + len(c) < 300:
                            buf = (buf + " " + c).strip()
                        else:
                            if buf:
                                merged.append(buf)
                            buf = c[:300]
                    if buf:
                        merged.append(buf)

                    tmp_dir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
                    out_wav = os.path.join(tmp_dir, "ginist_tts.wav")
                    for part in merged:
                        if MUTE_EVENT.is_set():
                            break
                        self._tts_model.save_wav(text=part, speaker="eugene", sample_rate=48000, audio_path=out_wav)
                        if MUTE_EVENT.is_set():
                            break
                        player = "play-audio" if shutil.which("play-audio") else ("aplay" if shutil.which("aplay") else None)
                        if player:
                            self._audio_proc = subprocess.Popen(
                                [player, out_wav],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            )
                            while self._audio_proc.poll() is None:
                                if MUTE_EVENT.is_set():
                                    self._audio_proc.terminate()
                                    break
                                time.sleep(0.08)
                except Exception:
                    pass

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
                    _chk = _sub.run(["pgrep", "-f", "mpv"], capture_output=True, text=True)
                    if _chk.returncode == 0 and _chk.stdout.strip():
                        _paused = _ginist_toggle_audio_mute_v10()
                        _msg = "🔇 Пауза / Мьют (ESC — продолжить, Пробел — стоп)" if _paused else "▶ Воспроизведение продолжено"
                        sys.stdout.write("\r\033[K\033[38;5;46m" + _msg + "\033[0m\n")
                        sys.stdout.flush()
                        continue
            # --- GINIST ESC MUTE V5 ---
            if ch in (b'\x1b', '\x1b'):
                import select as _sel, socket as _sock, json as _js, signal as _sig, subprocess as _sub
                _r, _, _ = _sel.select([sys.stdin], [], [], 0.06)
                if not _r:
                    _handled_esc = False
                    _tmp = os.environ.get('TMPDIR', '/data/data/com.termux/files/usr/tmp')
                    _sock_path = os.path.join(_tmp, 'ginist_mpv.sock')
                    _mute_flag = os.path.join(_tmp, 'ginist_audio_muted.flag')
                    _next_m = not os.path.exists(_mute_flag)
                    try:
                        if os.path.exists(_sock_path):
                            _s = _sock.socket(_sock.AF_UNIX, _sock.SOCK_STREAM)
                            _s.settimeout(0.3)
                            _s.connect(_sock_path)
                            _s.sendall((_js.dumps({'command': ['set_property', 'mute', _next_m]}) + '\n').encode())
                            _s.sendall((_js.dumps({'command': ['set_property', 'pause', _next_m]}) + '\n').encode())
                            _s.close()
                            _handled_esc = True
                    except Exception:
                        pass
                    try:
                        _pids = _sub.check_output(['pgrep', '-f', 'mpv']).decode().split()
                        if _pids:
                            for _pid in _pids:
                                os.kill(int(_pid), _sig.SIGSTOP if _next_m else _sig.SIGCONT)
                            _handled_esc = True
                    except Exception:
                        pass
                    if _handled_esc:
                        if _next_m:
                            open(_mute_flag, 'w').close()
                            sys.stdout.write('\r\033[K\033[33m🔇 Пауза / Мьют (ESC — продолжить, Пробел — стоп)\033[0m\r\n')
                        else:
                            if os.path.exists(_mute_flag): os.remove(_mute_flag)
                            sys.stdout.write('\r\033[K\033[32m▶ Воспроизведение продолжено\033[0m\r\n')
                        sys.stdout.flush()
                        continue
            if ch in (b"\r", b"\n"):
                sys.stdout.write("\r\033[2K")
                
                if not buf and not attached_ref.get("path"):
                    termios.tcsetattr(fd, termios.TCSADRAIN, old)
                    spoken = voice.record_and_transcribe()
                    return spoken
                return "".join(buf).strip()

            if ch == b"\x1b":
                seq = b""
                if select.select([sys.stdin], [], [], 0.02)[0]:
                    seq = os.read(fd, 4)
                if not seq:
                    voice.stop_audio()
                    attached_ref["path"] = ""
                continue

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

            if ch == b"\x1b" and not buf and _ginist_ui_check_audio_playing():
                # GINIST_UI_AUDIO_HOOK_START
                _ginist_ui_toggle_mute()
                continue
                # GINIST_UI_AUDIO_HOOK_END
            if ch == b" " and not buf and voice.is_tts_active():
                voice.stop_audio()
                continue
            if ch == b" " and not buf and _ginist_ui_check_audio_playing():
                _ginist_ui_stop_audio()
                continue
            if ch == b" " and not buf:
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
                    b_all += os.read(fd, need)
                char = b_all.decode("utf-8", errors="ignore")
                if char and char.isprintable():
                    buf.append(char)
            except Exception:
                pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def watch_interrupt_keys(voice_engine, done_evt: threading.Event):
    # GINIST_SAFE_WATCH: stdin управляется только в smart_readline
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
    def __init__(self, status_ref: dict):
        self.status_ref = status_ref
        self._stop = threading.Event()
        self._thread = None

    def _draw_bottom(self, idx: int, elapsed: float):
        spin = SPINNER_FRAMES[idx % len(SPINNER_FRAMES)]
        label = self.status_ref.get("text", "Думаю и генерирую ответ")
        cols = max(20, _term_cols() - 1)
        row_b = _visible_bottom_row()
        raw = f"{spin}  {label}... {elapsed:04.1f}с"
        line = _fit_line(raw, cols)
        seq = f"7[2K[1;32m{line}[0m8"
        try:
            os.write(1, seq.encode("utf-8", errors="ignore"))
        except Exception:
            pass

    def start(self):
        self._stop.clear()
        try:
            os.write(1, b"[?25l")
        except Exception:
            pass
        self._draw_bottom(0, 0.0)

        def _loop():
            idx = 1
            t0 = time.time()
            while not self._stop.is_set():
                self._stop.wait(0.08)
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
        row_b = _visible_bottom_row()
        seq = f"7[2K8[?25h"
        try:
            os.write(1, seq.encode("utf-8", errors="ignore"))
        except Exception:
            pass

# GINIST_MUTE_ALIAS_V1
_ginist_toggle_audio_mute_v5 = _ginist_toggle_audio_mute_v10
