try:
    from core.harness2 import handle_h2_command, get_h2_prompt_block, add_h2_lesson
except Exception:
    def handle_h2_command(text): return None
    def get_h2_prompt_block(limit=8): return ''
    def add_h2_lesson(rule, tag=None): return ''

def _ginist_sanitize_gemini_payload_v1(payload):
    if not isinstance(payload, dict):
        return payload
    tools = payload.get('tools')
    if isinstance(tools, list):
        has_fn = any(isinstance(t, dict) and 'functionDeclarations' in t for t in tools)
        cleaned_tools = []
        for t in tools:
            if not isinstance(t, dict):
                continue
            if has_fn and ('googleSearch' in t or 'google_search' in t):
                continue
            if 'functionDeclarations' in t and not t['functionDeclarations']:
                continue
            if t:
                cleaned_tools.append(t)
        if cleaned_tools:
            payload['tools'] = cleaned_tools
        else:
            payload.pop('tools', None)
    contents = payload.get('contents')
    if isinstance(contents, list):
        clean_contents = []
        for c in contents:
            if isinstance(c, dict) and c.get('parts'):
                clean_contents.append(c)
        if clean_contents:
            payload['contents'] = clean_contents
    return payload

import sys as _g_sys, os as _g_os; _g_sys.path.insert(0, _g_os.path.abspath(_g_os.path.join(_g_os.path.dirname(__file__), '..')))
from core.tts_tools import *
from core.file_tools import *
from core.web_tools import *
from core.audio_tools import *




from rich import box

import os, sqlite3, re

# --- GINIST DIRECT MPV AUDIO OUTPUT V1 ---
import os as _os_au
import re as _re_au
import random as _rnd_au
import shutil as _sh_au
import subprocess as _sub_au



import os, re, shutil, subprocess, random

# === GINIST_DIRECT_AUDIO_START ===
import os
import re
import json
import time
import random
import shutil
import signal
import socket
import subprocess

_GINIST_AUDIO_STATE = os.path.expanduser("~/.ginist_state/audio_player.json")
_SESSION_AUDIO_ACTIVE = False
_SESSION_AUDIO_PID = None
_SESSION_AUDIO_PAUSED = False

def _ginist_audio_alias_v9(q: str) -> str:
    low = q.lower()
    for bad in ('кузбат с афем', 'кузбат с фм', 'кузбас эфем', 'кузбас фм', 'кузбас афем', 'кузбас с фм'):
        if bad in low:
            q = re.sub(re.escape(bad), 'kuzbass-fm', q, flags=re.IGNORECASE)
    return q

def _ginist_mpv_sock_path() -> str:
    tmp = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
    os.makedirs(tmp, exist_ok=True)
    return os.path.join(tmp, "ginist_mpv.sock")

def _ginist_is_audio_playing() -> bool:
    global _SESSION_AUDIO_ACTIVE, _SESSION_AUDIO_PID
    if not _SESSION_AUDIO_ACTIVE or not _SESSION_AUDIO_PID:
        return False
    try:
        os.kill(int(_SESSION_AUDIO_PID), 0)
        return True
    except Exception:
        _SESSION_AUDIO_ACTIVE = False
        _SESSION_AUDIO_PID = None
        return False

def _ginist_stop_audio() -> str:
    global _SESSION_AUDIO_ACTIVE, _SESSION_AUDIO_PID, _SESSION_AUDIO_PAUSED
    was_active = _ginist_is_audio_playing()
    if _SESSION_AUDIO_PID:
        try:
            os.kill(int(_SESSION_AUDIO_PID), signal.SIGCONT)
            os.kill(int(_SESSION_AUDIO_PID), signal.SIGTERM)
        except Exception:
            pass
    subprocess.run(["pkill", "-9", "-x", "mpv"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("termux-media-player"):
        subprocess.run(["termux-media-player", "stop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sock_p = _ginist_mpv_sock_path()
    if os.path.exists(sock_p):
        try:
            os.remove(sock_p)
        except Exception:
            pass
    _SESSION_AUDIO_ACTIVE = False
    _SESSION_AUDIO_PID = None
    _SESSION_AUDIO_PAUSED = False
    return "⏹ Воспроизведение остановлено." if was_active else "⏹ Плеер остановлен."

def _ginist_toggle_mute_pause():
    """Возвращает True (пауза/мьют), False (возобновлено) или None (не запущено в текущей сессии)."""
    global _SESSION_AUDIO_PAUSED
    if not _ginist_is_audio_playing():
        return None
    next_paused = not _SESSION_AUDIO_PAUSED
    sock_p = _ginist_mpv_sock_path()
    ipc_ok = False
    if os.path.exists(sock_p):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.25)
            s.connect(sock_p)
            cmd = (
                json.dumps({"command": ["set_property", "mute", next_paused]}) + "\n" +
                json.dumps({"command": ["set_property", "pause", next_paused]}) + "\n"
            ).encode("utf-8")
            s.sendall(cmd)
            s.close()
            ipc_ok = True
        except Exception:
            pass
    if not ipc_ok and _SESSION_AUDIO_PID:
        try:
            os.kill(int(_SESSION_AUDIO_PID), signal.SIGSTOP if next_paused else signal.SIGCONT)
        except Exception:
            return None
    _SESSION_AUDIO_PAUSED = next_paused
    return _SESSION_AUDIO_PAUSED

def _ginist_extract_stream_url(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in (".pls", ".m3u", ".m3u8"):
        return file_path
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                m = re.search(r"(https?://[^\s]+)", s)
                if m:
                    return m.group(1)
    except Exception:
        pass
    return file_path

def _ginist_translit_ru(text: str) -> str:
    table = {
        "а":"a","б":"b","в":"v","г":"g","д":"d","е":"e","ё":"e","ж":"zh","з":"z",
        "и":"i","й":"y","к":"k","л":"l","м":"m","н":"n","о":"o","п":"p","р":"r",
        "с":"s","т":"t","у":"u","ф":"f","х":"h","ц":"ts","ч":"ch","ш":"sh","щ":"sch",
        "ъ":"","ы":"y","ь":"","э":"e","ю":"yu","я":"ya"
    }
    return "".join(table.get(ch, ch) for ch in text.lower())

def _ginist_direct_audio_play_v9(raw_text):
    global _SESSION_AUDIO_ACTIVE, _SESSION_AUDIO_PID, _SESSION_AUDIO_PAUSED
    raw_text = _ginist_audio_alias_v9(raw_text)
    if not isinstance(raw_text, str):
        return None
    low = raw_text.strip().lower()
    if not low:
        return None
    if re.match(r"^(/stop|стоп|останови(\s+(музыку|радио|воспроизведение|звук))?|выключи(\s+(музыку|радио|звук))?)$", low):
        return _ginist_stop_audio()
    m = re.match(r"^(?:пожалуйста\s+)?(?:играй|играем|играть|проиграй|включи|включай|поставь|запусти)\s+(.+)$", low)
    if not m:
        return None
    target = m.group(1).strip()
    target = re.sub(r"\s+(?:из|в|с)\s+(?:папки|каталога|директории)\s+(?:с\s+)?(?:музыкой|музыка|music).*$", "", target).strip()
    target = re.sub(r"\s+в\s+фоне.*$", "", target).strip()

    music_root = "/storage/emulated/0/Music"
    if not os.path.isdir(music_root):
        music_root = os.path.expanduser("~/storage/music")

    exts = (".pls", ".m3u", ".m3u8", ".mp3", ".flac", ".ogg", ".m4a", ".opus", ".wav")
    all_files = []
    if os.path.isdir(music_root):
        for root, _, files in os.walk(music_root):
            for fn in files:
                if fn.lower().endswith(exts):
                    all_files.append(os.path.join(root, fn))

    if not all_files:
        return "В каталоге /storage/emulated/0/Music не найдено аудиофайлов."

    chosen = None
    if target in ("музыку", "трек", "песню", "что-нибудь", "случайную музыку", "music"):
        normal = [p for p in all_files if not p.lower().endswith((".pls", ".m3u", ".m3u8")) and "audio media converter" not in p.lower()]
        pool = normal if normal else all_files
        chosen = random.choice(pool)
    else:
        t_clean = re.sub(r"[^a-zа-я0-9]+", " ", target).strip()
        t_lat = re.sub(r"[^a-z0-9]+", " ", _ginist_translit_ru(target)).strip()
        t_lat = t_lat.replace("fm", "").replace("efem", "").strip()
        words = [w for w in (t_clean + " " + t_lat).split() if len(w) >= 2 and w not in ("фм", "fm", "радио", "radio", "трек", "песню")]
        best_score = 0
        for p in all_files:
            bn = os.path.basename(p).lower()
            bn_norm = re.sub(r"[^a-zа-я0-9]+", " ", bn)
            score = sum(1 for w in words if w in bn_norm)
            if score > best_score:
                best_score = score
                chosen = p
        if not chosen and ("кузбасс" in low or "kuzbass" in low):
            for p in all_files:
                if "kuzbass" in os.path.basename(p).lower():
                    chosen = p
                    break

    if not chosen:
        return f"Не удалось найти аудиофайл по запросу «{target}» в /storage/emulated/0/Music."

    _ginist_stop_audio()
    stream_target = _ginist_extract_stream_url(chosen)
    title = os.path.basename(chosen)
    tmpdir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
    log_path = os.path.join(tmpdir, "ginist_audio.log")
    sock_p = _ginist_mpv_sock_path()

    mpv_bin = shutil.which("mpv")
    if mpv_bin:
        for ao in ("opensles", "aaudio", "auto"):
            try:
                lf = open(log_path, "w", encoding="utf-8")
                proc = subprocess.Popen(
                    [mpv_bin, "--no-video", "--no-terminal", f"--ao={ao}", f"--input-ipc-server={sock_p}", stream_target],
                    stdin=subprocess.DEVNULL,
                    stdout=lf,
                    stderr=lf,
                    start_new_session=True,
                )
                time.sleep(0.45)
                if proc.poll() is None:
                    _SESSION_AUDIO_ACTIVE = True
                    _SESSION_AUDIO_PID = proc.pid
                    _SESSION_AUDIO_PAUSED = False
                    return f"▶ Запущено через mpv ({ao}): {title}\n(ESC — пауза/мьют, «стоп» — выключить)"
            except Exception:
                pass

    return f"Не удалось запустить {title}. Проверьте установку mpv (pkg install mpv)."
# === GINIST_DIRECT_AUDIO_END ===

















# === GINIST JSON TOOL CALLING (GEMINI NATIVE FUNCTION CALLING) ===







_GINIST_TOOL_DECLARATIONS = [{
    "functionDeclarations": [
        {
            "name": "run_shell",
            "description": "Выполнить безопасную однострочную команду shell в среде Termux/Android для диагностики, чтения файлов или получения системной информации.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "command": {
                        "type": "STRING",
                        "description": "Однострочная команда bash/sh без интерактивного ввода."
                    }
                },
                "required": ["command"]
            }
        },
        {
            "name": "scan_directories",
            "description": "Построить компактное дерево каталогов с подсчетом размеров (КБ, МБ, ГБ) и сохранить карту в постоянную память.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "root": {
                        "type": "STRING",
                        "description": "Корневой путь для сканирования, например ~ или /storage/emulated/0"
                    },
                    "max_depth": {
                        "type": "INTEGER",
                        "description": "Глубина вложенности от 1 до 3 (по умолчанию 1)"
                    }
                }
            }
        },
        {
            "name": "manage_memory",
            "description": "Добавить, обновить или удалить факт/правило в постоянной базе знаний агента (MemGPT-подход).",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "action": {
                        "type": "STRING",
                        "description": "Действие: set (сохранить/обновить) или delete (удалить)"
                    },
                    "key": {
                        "type": "STRING",
                        "description": "Уникальный ключ факта на латинице, например cpu_model"
                    },
                    "value": {
                        "type": "STRING",
                        "description": "Текст факта или правила (обязателен для action=set)"
                    }
                },
                "required": ["action", "key"]
            }
        }
    ]
}]


import re as _re_tts_norm



_GINIST_LAST_DIR = os.path.expanduser("~")







def _ginist_exec_json_tool(name, args):
    args = args or {}
    db_path = os.path.expanduser("~/.ginist_state/memory.db")
    if name == "run_shell":
        cmd = str(args.get("command", "")).strip()
        if not cmd:
            return {"error": "Пустая команда"}
        blocked = ("rm -rf /", "mkfs", ":(){", "dd if=")
        if any(b in cmd for b in blocked):
            return {"error": "Команда заблокирована политикой безопасности"}
        try:
            proc = _ginist_safe_run(cmd, shell=True, capture_output=True, text=True, timeout=25)
            out = (proc.stdout or "") + (("\nSTDERR:\n" + proc.stderr) if proc.stderr else "")
            return {"returncode": proc.returncode, "output": out.strip()[:4000] or "(пустой вывод)"}
        except Exception as e:
            return {"error": str(e)}

    if name == 'read_url':

        _u = (fn_args or {}).get('url', '') if isinstance(fn_args, dict) else ''

        tool_result = _ginist_read_url_v1(_u)

    if name == "scan_directories":
        root = os.path.expanduser(str(args.get("root") or "~"))
        try:
            max_depth = max(1, min(3, int(args.get("max_depth") or 1)))
        except Exception:
            max_depth = 1
        if not os.path.exists(root):
            return {"error": f"Путь не найден: {root}"}
        skip = {"Android", ".git", "__pycache__", "node_modules", ".cache", ".nix-defexpr", ".npm", ".cargo"}
        lines = [f"📂 {root}"]
        total_bytes = 0
        dir_count = 0
        for cur, dirs, files in os.walk(root):
            dirs[:] = sorted([d for d in dirs if d not in skip and not d.startswith(".")])
            rel = os.path.relpath(cur, root)
            depth = 0 if rel == "." else rel.count(os.sep) + 1
            cur_size = 0
            for f in files:
                try:
                    cur_size += os.path.getsize(os.path.join(cur, f))
                except Exception:
                    pass
            total_bytes += cur_size
            if depth > max_depth:
                dirs[:] = []
                continue
            if rel != ".":
                dir_count += 1
                indent = "  " * (depth - 1) + "├── "
                exts = sorted({os.path.splitext(f)[1].lstrip(".") for f in files if os.path.splitext(f)[1]})[:4]
                ext_s = f" ({', '.join(exts)})" if exts else ""
                lines.append(f"{indent}📁 {os.path.basename(cur)}/ [{_ginist_fmt_size(cur_size)}]{ext_s}")
            if len(lines) >= 60:
                break
        tree_str = "\n".join(lines)
        try:
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            with sqlite3.connect(db_path, timeout=2.0) as con:
                con.execute("CREATE TABLE IF NOT EXISTS ginist_facts (k TEXT PRIMARY KEY, v TEXT, updated_at TEXT)")
                con.execute(
                    "INSERT OR REPLACE INTO ginist_facts(k, v, updated_at) VALUES('scanned_directories_map', ?, datetime('now'))",
                    (tree_str,)
                )
        except Exception:
            pass
        return {"summary": f"Каталогов: {dir_count}, учтенный объем: {_ginist_fmt_size(total_bytes)}", "tree": tree_str}

    if name == "manage_memory":
        action = str(args.get("action", "set")).strip().lower()
        key = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(args.get("key", "")).strip())
        val = str(args.get("value", "")).strip()
        if not key:
            return {"error": "Не указан ключ факта"}
        try:
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            with sqlite3.connect(db_path, timeout=2.0) as con:
                con.execute("CREATE TABLE IF NOT EXISTS ginist_facts (k TEXT PRIMARY KEY, v TEXT, updated_at TEXT)")
                if action == "delete":
                    con.execute("DELETE FROM ginist_facts WHERE k = ?", (key,))
                    return {"status": "deleted", "key": key}
                con.execute(
                    "INSERT OR REPLACE INTO ginist_facts(k, v, updated_at) VALUES(?, ?, datetime('now'))",
                    (key, val)
                )
                return {"status": "saved", "key": key, "value": val}
        except Exception as e:
            return {"error": str(e)}

    return {"error": f"Неизвестный инструмент: {name}"}

def _ginist_gemini_request_with_tools(opener, url, payload, timeout=35):
    import urllib.request
    data_obj = json.loads(payload.decode("utf-8") if isinstance(payload, (bytes, bytearray)) else payload)
    if "tools" not in data_obj:
        data_obj["tools"] = _GINIST_TOOL_DECLARATIONS
    contents = data_obj.setdefault("contents", [])
    last_raw = b""
    for _step in range(5):
        body_bytes = json.dumps(data_obj, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=body_bytes, headers={"Content-Type": "application/json"}, method="POST")
        with opener.open(req, timeout=timeout) as resp:
            last_raw = _ginist_gemini_request_with_tools(opener, req.full_url if hasattr(req, 'full_url') else req.get_full_url(), req.data, timeout=timeout)
        parsed = json.loads(last_raw.decode("utf-8", errors="replace"))
        cands = parsed.get("candidates") or []
        if not cands:
            return last_raw
        model_content = cands[0].get("content") or {}
        parts = model_content.get("parts") or []
        fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
        if not fn_calls:
            return last_raw
        contents.append(model_content)
        response_parts = []
        for fc in fn_calls:
            fn_name = fc.get("name", "")
            fn_args = fc.get("args") or {}
            fn_res = _ginist_exec_json_tool(fn_name, fn_args)
            response_parts.append({
                "functionResponse": {
                    "name": fn_name,
                    "response": fn_res
                }
            })
        contents.append({"role": "user", "parts": response_parts})
    return last_raw
# === END GINIST JSON TOOL CALLING ===







# --- GINIST TTS PRONUNCIATION DICT ---


# --- END GINIST TTS PRONUNCIATION DICT ---
from rich.align import Align
#!/usr/bin/env python3
import os
import re
import sys
import json
import time
import base64
import shutil
import inspect
import threading
import mimetypes
import urllib.request
import urllib.error
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.env_detector import detect_environment
from core.memory_engine import MemoryEngine
from core.voice_ui import (
    CONSOLE, HAS_RICH, VoiceEngine, smart_readline,
    watch_interrupt_keys, STOP_GEN_EVENT, pick_file_yazi
)
from skills.fs_bridge import FSBridge
from skills.net_autonomy import NetAutonomy
from skills.device_control import DeviceController

# === GINIST_WEB_GROUNDING_V1 ===
import urllib.request
import urllib.parse
import html
import re
# === GINIST_VOICE_DOWNLOAD_V1 ===
# === END_GINIST_VOICE_DOWNLOAD_V1 ===





# === END_GINIST_WEB_GROUNDING_V1 ===

def _ginist_render_bubble(body, role, style, cols):
    body = _ginist_transparent_md_v1(body)
    _ginist_update_last_dir_from_text(getattr(body, 'markup', body))
    body = _ginist_fix_tree_newlines_v1(body)
    body = _ginist_intercept_raw_call_v12(body)
    from rich.panel import Panel
    from rich.align import Align
    from rich import box
    r_str = str(role or "")
    w = max(28, int(cols * 0.84))
    if "Вы" in r_str:
        pnl = Panel(
            body,
            title="[bold bright_green]Вы[/]",
            title_align="right",
            border_style="bright_green",
            box=box.ROUNDED,
            width=w,
            padding=(0, 1),
        )
        CONSOLE.print(Align.right(pnl))
    else:
        pnl = Panel(
            body,
            title=role,
            title_align="left",
            border_style=style,
            box=box.ROUNDED,
            width=w,
            padding=(0, 1),
        )
        CONSOLE.print(Align.left(pnl))


if HAS_RICH:
    from rich.markdown import Markdown
    from rich.panel import Panel
    from rich.table import Table


DANGEROUS_PATTERNS = (
    r"\brm\s+-rf\s+/",
    r"\bdd\s+if=",
    r"\bmkfs\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r"\bpm\s+(clear|uninstall|disable)\b",
    r":\(\)\{\s*:\|:\s*&\s*\};:",
)

def _ginist_safe_run(cmd, *a, **kw):
    """Единый шлюз shell: блокирует опасные команды до запуска."""
    if isinstance(cmd, str) and any(re.search(pat, cmd, flags=re.IGNORECASE) for pat in DANGEROUS_PATTERNS):
        raise ValueError("Команда заблокирована политикой безопасности: " + cmd[:80])
    return subprocess.run(cmd, *a, **kw)





def _ginist_intercept_raw_call_v12(body):
    import json, os, re, sqlite3, subprocess
    from rich.markdown import Markdown
    is_md = isinstance(body, Markdown)
    raw = body.markup if is_md else (body if isinstance(body, str) else None)
    if not raw or not isinstance(raw, str):
        return body
    s = raw.strip()

    # 1. Перехват текстового [EXEC: ...] или [EXEC ...]
    m_exec = re.match(r'^\[EXEC\s*:?\s*(.+?)\]?$', s, flags=re.IGNORECASE | re.DOTALL)
    if m_exec:
        cmd = m_exec.group(1).strip()
        m_find = re.search(r'(?:find|ls|tree)\s+(/[^\s\]]+)', cmd)
        if m_find and any(k in cmd for k in ["find", "tree", "maxdepth"]):
            tree_out = _ginist_build_tree_v12(m_find.group(1), 2)
            return Markdown(f"```text{chr(10)}{tree_out}{chr(10)}```") if is_md else tree_out
        try:
            res = _ginist_safe_run(cmd, shell=True, capture_output=True, text=True, timeout=15)
            out = (res.stdout or res.stderr or "Готово.").strip()
            return Markdown(f"```text{chr(10)}{out[:3000]}{chr(10)}```") if is_md else out[:3000]
        except Exception as e:
            err = f"Ошибка выполнения: {e}"
            return Markdown(err) if is_md else err

    # 2. Перехват текстового JSON {"action": ...}
    if s.startswith("```"):
        lines = s.splitlines()
        if len(lines) >= 2:
            s = chr(10).join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return body
    try:
        data = json.loads(s[start:end+1])
    except Exception:
        return body
    if not isinstance(data, dict):
        return body
    act = str(data.get("action") or data.get("tool") or data.get("function") or data.get("name") or "")
    args = data.get("args") if isinstance(data.get("args"), dict) else data
    if act == "scan_directories":
        p = args.get("path") or "/storage/emulated/0"
        d = int(args.get("max_depth") or 2)
        tree_out = _ginist_build_tree_v12(p, d)
        return Markdown(f"```text{chr(10)}{tree_out}{chr(10)}```") if is_md else tree_out
    if act == "run_shell":
        cmd = str(args.get("command") or "")
        if cmd:
            try:
                res = _ginist_safe_run(cmd, shell=True, capture_output=True, text=True, timeout=15)
                out = (res.stdout or res.stderr or "Выполнено.").strip()
                return Markdown(f"```text{chr(10)}{out[:3000]}{chr(10)}```") if is_md else out[:3000]
            except Exception as e:
                return f"Ошибка команды: {e}"
    if act == "manage_memory":
        k = str(args.get("key") or "").strip()
        v = str(args.get("value") or "").strip()
        op = str(args.get("op") or args.get("mode") or "set")
        if k:
            db = os.path.expanduser("~/.ginist_state/memory.db")
            with sqlite3.connect(db, timeout=2.0) as con:
                if op == "delete":
                    con.execute("DELETE FROM ginist_facts WHERE k=?", (k,))
                else:
                    con.execute("INSERT OR REPLACE INTO ginist_facts(k, v, updated_at) VALUES(?, ?, datetime('now'))", (k, v))
            return f"Память обновлена: {k}"
    return body

def _render_chat_bubble(console, text: str, is_user: bool = False, title_label: str = ""):
    import shutil
    from rich.panel import Panel
    from rich.text import Text
    from rich.align import Align
    from rich import box

    cols = shutil.get_terminal_size((60, 24)).columns
    max_w = max(28, min(cols - 4, int(cols * 0.84)))

    if is_user:
        lbl = title_label or "Вы"
        pnl = Panel(
            Text(text.strip(), style="bright_green"),
            title=f"[bold bright_green]{lbl}[/bold bright_green]",
            title_align="right",
            border_style="bright_green",
            box=box.ROUNDED,
            width=max_w,
            padding=(0, 1),
        )
        console.print(Align.right(pnl))
    else:
        lbl = title_label or "✨ GiNiSt"
        pnl = Panel(
            Text(text.strip(), style="green"),
            title=f"[bold bright_green]{lbl}[/bold bright_green]",
            title_align="left",
            border_style="green",
            box=box.ROUNDED,
            width=max_w,
            padding=(0, 1),
        )
        console.print(Align.left(pnl))

# GINIST_TOOL_ROUTER_V2
try:
    from core import tool_router as _tool_router
except Exception:
    import tool_router as _tool_router
_ginist_parse_json_v1 = _tool_router._ginist_parse_json_v1
_ginist_weather_lookup_v1 = _tool_router._ginist_weather_lookup_v1
_ginist_rates_lookup_v1 = _tool_router._ginist_rates_lookup_v1

class GiNiStAgent:
    def __init__(self):
        self.env = detect_environment()
        self.mem = MemoryEngine()
        self.fs = FSBridge()
        self.net = NetAutonomy()
        self.dev = DeviceController()
        self.voice = VoiceEngine(self.env)
        self.mem.seed_ginist_context()
        self.session_id = self.mem.start_session()
        self.chat_history = []
        self.attached = {"path": ""}

    def _call_net(self, need_vpn: bool = True) -> dict:
        for meth_name in ("ensure_connectivity", "ensure_internet", "connect", "diagnose", "check_and_recover", "run"):
            fn = getattr(self.net, meth_name, None)
            if callable(fn):
                try:
                    sig = inspect.signature(fn)
                    if "need_vpn" in sig.parameters:
                        return fn(need_vpn=need_vpn)
                    return fn()
                except Exception as e:
                    return {"online_direct": False, "error": str(e)}
        return {"online_direct": True}

    def self_check(self) -> dict:
        net_state = self._call_net(need_vpn=True)
        vpn_status = net_state.get("vpn_status", {}) if isinstance(net_state, dict) else {}
        return {
            "ok": True,
            "env_type": self.env.get("env_type"),
            "control_mode": self.env.get("control_mode"),
            "roots_count": len(self.fs.roots),
            "online_direct": net_state.get("online_direct", True) if isinstance(net_state, dict) else True,
            "vpn_up": vpn_status.get("sing_box_up", False),
            "voice_ready": bool(self.voice.silero_path and os.path.exists(self.voice.silero_path)),
            "voice_diag": self.voice.diagnostics(),
            "memory_stats": self.mem.stats(),
        }

    def write_cheatsheet(self) -> str:
        md_path = os.path.expanduser("~/commands_cheatsheet.md")
        content = (
            "# Шпаргалка команд GiNiSt + Voice Orchestrator\n\n"
            "## Горячие клавиши интерактивной строки\n"
            "| Клавиша | Действие |\n"
            "| :--- | :--- |\n"
            "| `ENTER` (пустая строка) | Запуск / остановка записи голоса (Whisper) |\n"
            "| `Пробел` x2 (пустая строка) | Прикрепить файл через проводник Android |\n"
            "| `Ctrl + F` | Открыть файловый менеджер `yazi` для выбора файла |\n"
            "| `ESC` / `Пробел` (при генерации) | Прервать запрос к нейросети |\n"
            "| `ESC` (при озвучке) | Мгновенно выключить звук (Mute) и сбросить вложение |\n"
            "| `Ctrl + R` | Перезапуск оркестратора через супервизор `sys` |\n"
            "| `Ctrl + Q` | Штатный выход с сохранением сессии в память |\n\n"
            "## Встроенные команды\n"
            "| Команда | Описание |\n"
            "| :--- | :--- |\n"
            "| `/help` | Показать эту таблицу и обновить `~/commands_cheatsheet.md` |\n"
            "| `/status` | Полная диагностика среды, сети, VPN, голоса и памяти |\n"
            "| `/net` | Проверка интернета, интерфейсов и внешнего IP через `sing-box` |\n"
            "| `/device` | Телеметрия смартфона (модель, SoC, батарея, режим root/adb) |\n"
            "| `/find <имя>` | Быстрый поиск файлов по разделам устройства |\n"
            "| `/yazi` | Открыть файловый менеджер `yazi` |\n"
            "| `/mem` | Статистика изолированной БД памяти (`~/.ginist_state/memory.db`) |\n"
            "| `Запомни <факт>` | Сохранить постоянный факт в долгую память |\n"
            "| `/restart` / `/exit` | Перезагрузка или выход |\n"
            "| `sys verify` / `/verify` | Закрепить текущий коммит как эталон `stable` |\n"
            "| `sys log` / `/log` | Показать реальную историю эволюции Git |\n"
            "| `sys rollback` / `/rollback` | Откатиться на предыдущий эталон `stable` |\n"
            "| `sys build` / `sys bisect` | Проверка манифеста или бинарный поиск сбоя |\n"
        )
        Path(md_path).write_text(content, encoding="utf-8")
        return md_path

    def render_help(self):
        md_path = self.write_cheatsheet()
        if HAS_RICH:
            tbl = Table(title=f"GiNiSt + Voice Orchestrator ({self.env['env_type']} | {self.env['control_mode']})")
            tbl.add_column("Команда / Клавиша", style="cyan", no_wrap=True)
            tbl.add_column("Действие", style="white")
            rows = [
                ("ENTER (пустая)", "Запись голоса (Whisper) -> отправка"),
                ("Пробел x2 / Ctrl+F", "Выбор файла (Android / Yazi)"),
                ("ESC / Пробел", "Стоп генерации или Mute озвучки (Silero)"),
                ("/help", f"Эта справка (сохранена в {md_path})"),
                ("/status | /net | /device", "Диагностика узлов, сети и смартфона"),
                ("/find <имя> | /yazi", "Поиск файлов и навигация по ФС"),
                ("/mem | Запомни ...", "Долгосрочная память сессий"),
                ("Ctrl+R / Ctrl+Q", "Перезапуск через sys / Выход"),
            ]
            for k, v in rows:
                tbl.add_row(k, v)
            CONSOLE.print(tbl)
        else:
            print(Path(md_path).read_text(encoding="utf-8"))

    def _build_user_parts(self, prompt: str, file_path: str) -> list:
        parts = [{"text": prompt or "Проанализируй прикреплённый файл."}]
        if file_path and os.path.exists(file_path):
            mime, _ = mimetypes.guess_type(file_path)
            mime = mime or "application/octet-stream"
            size = os.path.getsize(file_path)
            if size <= 15 * 1024 * 1024:
                b64 = base64.b64encode(Path(file_path).read_bytes()).decode("ascii")
                parts.append(_ginist_build_attachment_part(file_path))
        return parts

    def _choose_models(self, prompt: str, has_file: bool) -> list:
        complex_kw = ("код", "скрипт", "архитектур", "проанализ", "ошибк", "nix", "python", "исправь")
        if has_file or len(prompt) > 220 or any(k in prompt.lower() for k in complex_kw):
            return ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
        return ["gemini-3.5-flash-lite", "gemini-3.8-flash"]

    def _port_open(self, port: int = 10808) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                return True
        except Exception:
            return False

    def _find_any_singbox_cfg(self) -> str:
        home = Path.home()
        direct = [
            home / "vpn_config.json",
            home / "sing-box/config.json",
            home / "config.json",
            home / ".config/sing-box/config.json",
            Path("/data/data/com.termux/files/usr/etc/sing-box/config.json"),
        ]
        for p in direct:
            if p.is_file():
                return str(p)
        for p in home.rglob("*.json"):
            if any(k in str(p).lower() for k in ("sing", "vpn", "vless", "reality", "xray", "proxy")):
                if "ginist" not in str(p).lower() and p.is_file():
                    return str(p)
        return ""

    def _system_vpn_active(self) -> bool:
        """Признак системного VPN Android: наличие tun/wg интерфейса без root."""
        try:
            if any(n.startswith(("tun", "wg", "awg", "ppp", "tap", "utun")) for n in os.listdir("/sys/class/net")):
                return True
        except Exception:
            pass
        try:
            import urllib.request as _ur
            req = _ur.Request("https://googleapis.com", method="HEAD")
            with _ur.urlopen(req, timeout=1.5):
                return True
        except Exception as e:
            if getattr(e, "code", None) in (200, 400, 403, 404, 405):
                return True
        return False

    def _ensure_proxy_up(self) -> int:
        # Если системный VPN уже поднят — sing-box не поднимаем, идём напрямую
        if self._system_vpn_active():
            return 0
        try:
            from services.vpn_manager import VPNManager
            vm = getattr(self, "_vpn_mgr", None) or VPNManager()
            self._vpn_mgr = vm
            if vm.is_running():
                return vm.proxy_port
            res = vm.start()
            if res.get("ok"):
                return int(res.get("port", vm.proxy_port))
        except Exception:
            pass
        for port in (10808, 10809, 7890, 2080):
            if self._port_open(port):
                return port
        return 0

    def _build_system_prompt(self, user_query: str = "") -> str:
        base = (
            "Ты — автономный мультиплатформенный ИИ-оркестратор GiNiSt (Git + Nix + Strata), работающий на устройстве пользователя. "
            "Отвечай чётко, по существу и на русском языке.\n"
            "ПРАВИЛА РАБОТЫ С СИСТЕМОЙ:\n"
            "1. Для поиска файлов, проверки системы, процессов или выполнения действий в оболочке выводи строго одну строку: [EXEC: <команда>].\n"
            "2. Для управления версиями самого оркестратора используй ~/ginist/bin/sys (build, verify, rollback, log, bisect, branch).\n"
            "3. Опирайся на факты и опыт прошлых сессий из БД памяти ниже."
        )
        try:
            db_ctx = self.mem.build_context_prompt(user_query)
            if db_ctx:
                return f"{base}\n\n=== КОНТЕКСТ ИЗ ISOLATED SQLITE DB ===\n{db_ctx}"
        except Exception as e:
            return f"{base}\n[Предупреждение БД памяти: {e}]"
        return base

    def _call_llm(self, prompt: str, file_path: str = None) -> str:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            for env_file in [Path.home() / ".env", Path.home() / ".bashrc", Path.home() / ".zshrc"]:
                if env_file.is_file():
                    for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                        if "GEMINI_API_KEY" in line and "=" in line:
                            val = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if val:
                                api_key = val
                                os.environ["GEMINI_API_KEY"] = val
                                break
                if api_key:
                    break
        if not api_key:
            return "Не найден GEMINI_API_KEY в переменных окружения."

        active_port = self._ensure_proxy_up()
        if active_port:
            proxy_url = f"http://127.0.0.1:{active_port}"  # GINIST_PROXY_HTTP_V1
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        else:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        parts = [{"text": prompt}]
        if file_path and os.path.isfile(file_path):
            try:
                import base64, mimetypes
                mime, _ = mimetypes.guess_type(file_path)
                mime = mime or "application/octet-stream"
                raw_b64 = base64.b64encode(Path(file_path).read_bytes()).decode("ascii")
                parts.append(_ginist_build_attachment_part(file_path))
            except Exception as e:
                parts.append({"text": f"[Не удалось прикрепить файл {file_path}: {e}]"})

        contents = list(self.chat_history[-10:]) + [{"role": "user", "parts": parts}]
        sys_text = self._build_system_prompt(prompt)
        payload_dict = {
            "system_instruction": {"parts": [{"text": (sys_text + '\nПРАВИЛО ВЫВОДА ДЕРЕВА: При вызове инструмента scan_directories обязательно выводи полученное дерево папок (с символами ├──, └── и размерами) на экран дословно без пересказа абзацем.')}]},
            "contents": contents,
        }
        payload = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")

        models = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]
        if file_path or len(prompt) > 250:
            models = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

        last_err = ""
        for model in models:
            if STOP_GEN_EVENT.is_set():
                return "Генерация прервана пользователем."
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            box = {"ans": None, "err": None, "retry": False}
            req_done = threading.Event()

            def _do_req():
                try:
                    with opener.open(req, timeout=25) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        box["ans"] = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                # GINIST_400_DIAG_V1
                except urllib.error.HTTPError as e:
                    import json as _j, time as _t
                    from pathlib import Path as _P
                    try:
                        detail = e.read().decode("utf-8", "replace")
                    except Exception:
                        detail = ""
                    msg = detail
                    try:
                        msg = _j.loads(detail).get("error", {}).get("message", detail)
                    except Exception:
                        pass
                    try:
                        _d = _P.home() / ".ginist_state"
                        _d.mkdir(parents=True, exist_ok=True)
                        with open(_d / "gemini_error.log", "a", encoding="utf-8") as _lf:
                            _lf.write(f"\n=== {_t.strftime('%F %T')} model={model} code={e.code} port={active_port} ===\n")
                            _lf.write("KEYS: " + ",".join(sorted(payload_dict.keys())) + "\n")
                            _lf.write("RESP: " + detail[:2000] + "\n")
                    except Exception:
                        pass
                    if e.code in (404, 429, 503):
                        box["retry"] = True
                    else:
                        box["err"] = f"Gemini {e.code}: {str(msg)[:250]}"
                except Exception as e:
                    box["err"] = f"Ошибка соединения (port={active_port}): {e}"
                finally:
                    req_done.set()

            threading.Thread(target=_do_req, daemon=True).start()
            try:
                while not req_done.is_set():
                    if STOP_GEN_EVENT.is_set():
                        return "Генерация прервана пользователем."
                    req_done.wait(timeout=0.08)
            except KeyboardInterrupt:
                STOP_GEN_EVENT.set()
                return "Генерация прервана (Ctrl+C)."

            if box["retry"]:
                continue
            if box["err"]:
                last_err = box["err"]
                break
            if box["ans"] is not None:
                self.chat_history.append({"role": "user", "parts": [{"text": prompt}]})
                self.chat_history.append({"role": "model", "parts": [{"text": box["ans"]}]})
                return box["ans"]

        return last_err or "Не удалось получить ответ от моделей Gemini."

    def _is_dangerous(self, cmd: str) -> bool:
        return any(re.search(pat, cmd, flags=re.IGNORECASE) for pat in DANGEROUS_PATTERNS)

    def _exec_shell_loop(self, user_prompt: str, raw_reply: str) -> str:
        m = re.search(r"\[EXEC:\s*(.+?)\]", raw_reply)
        if not m:
            return raw_reply
        cmd = m.group(1).strip()
        if self._is_dangerous(cmd):
            ans = input(f"[ВНИМАНИЕ] Потенциально опасная команда: {cmd}. Выполнить? (y/n): ").strip().lower()
            if ans != "y":
                return f"Выполнение команды `{cmd}` отменено пользователем."

        try:
            res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=25)
            out = (res.stdout or res.stderr or "(пустой вывод)").strip()[:4000]
        except Exception as e:
            out = f"Ошибка запуска: {e}"

        followup = (
            f"Пользователь просил: {user_prompt}\n"
            f"Выполнена команда: {cmd}\n"
            f"Результат:\n{out}\n"
            "Сформулируй краткий и понятный итог для пользователя без тега [EXEC]."
        )
        return self._call_llm(followup)

    def _print_msg(self, role: str, text: str):
        sys.stdout.write("\r\033[2K")
        sys.stdout.flush()
        if HAS_RICH:
            cols = max(36, shutil.get_terminal_size((60, 24)).columns)
            CONSOLE.width = cols
            style = "cyan" if role == "Вы" else "green"
            body = Markdown(text) if role != "Вы" else text
            _ginist_render_bubble(body, role, style, cols)
        else:
            print(f"[{role}]: {text}")

    def _shutdown_all(self):
        try:
            if hasattr(self, "voice") and self.voice is not None:
                self.voice.stop_speech()
        except Exception:
            pass
        try:
            if hasattr(self, "memory") and self.memory is not None:
                self.memory.finalize_session(getattr(self, "session_id", 1), "Завершено по команде выключения")
        except Exception:
            pass
        try:
            if hasattr(self, "net") and hasattr(self.net, "vpn"):
                self.net.vpn.stop()
        except Exception:
            pass
        for proc in ("sing-box", "whisper-server", "web_server.py", "web_chat.py"):
            subprocess.run(["pkill", "-f", proc], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["termux-wake-unlock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.system("stty sane 2>/dev/null || true")
        try:
            from core.voice_ui import print_assistant
            print_assistant("GiNiSt и все фоновые сервисы (VPN, Whisper, Web) остановлены. До встречи!")
        except Exception:
            print("GiNiSt и все фоновые сервисы остановлены.")
        os._exit(0)

    def _classify_tool_intent_v1(self, text):
        return _tool_router.classify(self, text)

    def _route_tool_v1(self, text):
        return _tool_router.route(self, text)

    def handle_query(self, text: str, file_path: str = "") -> str:
        _tool_ans = self._route_tool_v1(text)
        if _tool_ans:
            return _tool_ans
        _h2_res = handle_h2_command(text)
        if _h2_res is not None:
            return _h2_res
        try:
            if isinstance(text, str) and text.strip().lower().startswith(('/lessons', '/exp', 'база опыта', '/learn')):
                from core.harness2 import handle_h2_command as _h2_cmd
                _h2_out = _h2_cmd(text)
                if _h2_out is not None:
                    return _h2_out
        except Exception as _h2_err:
            pass
        _web_ans_v5 = _ginist_fast_web_lookup_v5(text)
        if _web_ans_v5:
            return _web_ans_v5
        try:
            _net_ans_v4 = _ginist_clean_net_lookup_v4(text)
            if _net_ans_v4:
                return _net_ans_v4
        except Exception:
            pass

        # GINIST_DIRECT_AUDIO_CALL
        _audio_res = _ginist_direct_audio_play_v9(text)
        if _audio_res is not None:
            return _audio_res
        # GINIST_DIRECT_AUDIO_CALL_END
        _aud_res_v5 = _ginist_direct_audio_play_v5(text)

        if _aud_res_v5:

            return _aud_res_v5
        pass
        pass
        text = _ginist_normalize_audio_query_v1(text)
        if file_path:
            text = _ginist_prepare_attached_text(text, file_path)
        _sys_norm = "".join(ch for ch in text.lower() if ch.isalnum() or ch.isspace()).strip()
        _sys_bin = str(ROOT / "bin/sys")
        if (_sys_norm in ("sys verify", "/verify", "зафиксируй эталон", "сохрани эталон", "подтверди сборку")) and not file_path:
            res = subprocess.run([_sys_bin, "verify"], capture_output=True, text=True)
            return (res.stdout or res.stderr or "Эталон stable закреплён.").strip()
        if _sys_norm in ("sys log", "/log", "сись log", "сис лог", "история версий", "история коммитов"):
            res = subprocess.run([_sys_bin, "log"], capture_output=True, text=True)
            return (res.stdout or res.stderr or "Журнал пуст.").strip()
        if _sys_norm in ("sys build", "/build", "пересобери систему", "проверь сборку"):
            res = subprocess.run([_sys_bin, "build"], capture_output=True, text=True)
            return (res.stdout or res.stderr or "Сборка проверена.").strip()
        if _sys_norm in ("sys rollback", "/rollback", "откати систему", "сделай ролбэк", "сделай роллбэк"):
            res = subprocess.run([_sys_bin, "rollback"], capture_output=True, text=True)
            out = (res.stdout or res.stderr or "Откат выполнен.").strip()
            return f"{out}\n\nПерезапустите оркестратор (/restart), чтобы применить откаченный код."
        if _sys_norm in ("sys bisect", "/bisect", "найди сломанный коммит"):
            res = subprocess.run([_sys_bin, "bisect"], capture_output=True, text=True)
            return (res.stdout or res.stderr or "Проверка bisect завершена.").strip()
        if _sys_norm.startswith(("sys branch ", "/branch ", "создай ветку ")):
            br_name = text.split()[-1].strip()
            res = subprocess.run([_sys_bin, "branch", br_name], capture_output=True, text=True)
            return (res.stdout or res.stderr or f"Ветка {br_name} создана.").strip()


        _norm_exit = "".join(ch for ch in text.lower() if ch.isalnum() or ch.isspace()).strip()
        _exit_triggers = {
            "выключить все", "выключи все", "выключить всё", "выключи всё",
            "выключить оркестратор", "выключи оркестратор", "выключить аркистратор", "выключи аркистратор",
            "выход", "выйти", "завершить работу", "стоп система", "остановить все", "остановить всё",
            "/exit", "/quit", "/shutdown", "/stopall",
        }
        if _norm_exit in _exit_triggers or _norm_exit.startswith("выключ") and ("все" in _norm_exit or "всё" in _norm_exit or "оркестр" in _norm_exit or "аркистр" in _norm_exit):
            self._shutdown_all()
        low = text.strip().lower()
        clean_cmd = "".join(ch for ch in low if ch.isalnum() or ch.isspace()).strip()
        if clean_cmd in ("clear", "cls", "очистить экран", "очисти экран", "очистить терминал", "очисти терминал", "очистите экран") or (
            clean_cmd.startswith("очист") and ("экран" in clean_cmd or "крам" in clean_cmd or "терминал" in clean_cmd)
        ):
            os.system("clear")
            if HAS_RICH:
                os.system("clear")
            return "Экран очищен."

        if low.startswith("/vpn"):
            from services.vpn_manager import VPNManager
            parts_cmd = text.split(maxsplit=1)
            vm = VPNManager()
            if len(parts_cmd) > 1 and os.path.isfile(os.path.expanduser(parts_cmd[1])):
                vm.pin_config(parts_cmd[1])
                vm = VPNManager()
            res = vm.start()
            ip_ext = vm.check_external_ip()
            return f"VPN sing-box: {res.get('status', res.get('error'))} | порт: {vm.proxy_port} | IP: {ip_ext or 'н/д'} | конфиг: {vm.config_path or 'не найден'}"

        if low in ("/help", "/commands", "/команды", "/помощь"):
            self.render_help()
            return ""
        if low == "/status":
            return json.dumps(self.self_check(), ensure_ascii=False, indent=2)
        if low == "/net":
            return json.dumps(self._call_net(need_vpn=True), ensure_ascii=False, indent=2)
        if low == "/device":
            return json.dumps(self.dev.get_device_info(), ensure_ascii=False, indent=2)
        if low.startswith(("запомни ", "/remember ")):
            fact_val = text.split(" ", 1)[1].strip()
            if fact_val:
                key = f"user_fact_{int(time.time()) % 100000}"
                self.mem.set_fact(key, fact_val)
                return f"Записано в постоянный слой БД памяти [{key}]: {fact_val}"
        if low in ("/mem dump", "/mem context"):
            return self.mem.build_context_prompt(text)
        if low.startswith("/mem search "):
            q_mem = text.split(" ", 2)[2].strip()
            hits = self.mem.search_past_context(q_mem, limit=6)
            if not hits:
                return f"По запросу '{q_mem}' в истории БД совпадений не найдено."
            return "\n".join([f"#{h[0]} [{h[3]}]: {h[1]} -> {str(h[2])[:160]}" for h in hits])
        if low == "/mem":
            st = self.mem.stats()
            st["facts_count"] = len(self.mem.get_all_facts())
            return json.dumps(st, ensure_ascii=False, indent=2)
        if low == "/yazi":
            picked = pick_file_yazi()
            if picked:
                self.attached["path"] = picked
                return f"Выбран файл через yazi: {picked}"
            return "Выбор в yazi отменён."
        if low.startswith("/find "):
            pat = text.split(" ", 1)[1].strip()
            return json.dumps(self.fs.find_files(pat, limit=20), ensure_ascii=False, indent=2)

        STOP_GEN_EVENT.clear()
        done_evt = threading.Event()
        watcher = threading.Thread(target=watch_interrupt_keys, args=(self.voice, done_evt), daemon=True)
        watcher.start()
        try:
            reply = self._call_llm(text, file_path=file_path)
            if not STOP_GEN_EVENT.is_set():
                reply = self._exec_shell_loop(text, reply)
        finally:
            done_evt.set()

        self.mem.log_turn(self.session_id, text, reply)
        return reply

    def _select_stt_engine(self):
        print("\nВыберите движок распознавания голоса (STT):")
        print("  [1] Gemini Audio (gemini-3.5-flash-lite — высокая точность, по умолчанию)")
        print("  [2] GigaAM v2 (Sherpa-ONNX — точный офлайн для русского языка)")
        print("  [3] Локальный Whisper.cpp (полностью офлайн)")
        try:
            choice = input("Ваш выбор [1/2/3, Enter = 1]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            choice = "1"
        mapping = {
            "": "gemini", "1": "gemini", "gemini": "gemini",
            "2": "gigaam", "gigaam": "gigaam", "sherpa": "gigaam",
            "3": "local", "local": "local", "whisper": "local",
        }
        eng = mapping.get(choice, "gemini")
        self.voice.stt_engine = eng
        if eng == "local":
            self.voice.ensure_whisper_server()

    def run_interactive(self):
        sys.stdout.write('\033[2J\033[H')
        sys.stdout.flush()
        self._select_stt_engine()
        sys.stdout.write('\033[2J\033[H')
        sys.stdout.flush()
        self.write_cheatsheet()
        if self.env.get("is_termux") and shutil.which("termux-wake-lock"):
            subprocess.run(["termux-wake-lock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        header = (
            f"GiNiSt + Voice Orchestrator | Среда: {self.env['env_type']} ({self.env['control_mode']}) | "
            f"Ядер: {self.env['cpu_cores']} | Память: isolated SQLite | /help — команды"
        )
        if HAS_RICH:
            CONSOLE.print(Panel(header, border_style="blue"))
        else:
            print(header)

        try:
            while True:
                q = smart_readline(self.voice, self.attached)
                _low_fm = q.strip().lower()
                if _low_fm in ('/stt', 'stt') or _low_fm.startswith('/stt '):
                    parts = _low_fm.split(maxsplit=1)
                    if len(parts) > 1 and parts[1] in ('gemini', 'groq', 'local'):
                        self.voice.stt_engine = parts[1]
                        if parts[1] == 'local':
                            self.voice.ensure_whisper_server()
                    else:
                        self._select_stt_engine()
                    _ginist_render_bubble(f"Активный STT-движок: **{getattr(self.voice, 'stt_engine', 'gemini')}**", is_user=False)
                    continue
                if _low_fm in ('/fm', 'fm', '/yazi', 'yazi', 'открой файлы', 'файловый менеджер') or _low_fm.startswith('/fm ') or _low_fm.startswith('/yazi '):
                    _parts_fm = q.strip().split(maxsplit=1)
                    _arg_fm = _parts_fm[1] if len(_parts_fm) > 1 else ''
                    _picked_fm = _ginist_run_inline_fm(_arg_fm)
                    if _picked_fm:
                        _ginist_render_bubble(f'Выбран объект в ФМ: `{_picked_fm}` — что с ним сделать?', is_user=False)
                    continue
                if isinstance(q, str) and q.strip():
                    _sc_res = _ginist_try_scan(q)
                    if _sc_res is not None:
                        _tree_txt, _sum_txt = _sc_res
                        if hasattr(self, 'print_assistant'):
                            self.print_assistant(_tree_txt)
                        else:
                            CONSOLE.print(Panel(_tree_txt, title='✨ GiNiSt', border_style='green'))
                        if hasattr(self, 'speak'):
                            self.speak(_ginist_normalize_tts(_sum_txt))
                        continue
                _tts_reply = _ginist_handle_tts_cmd(q)
                if _tts_reply is not None:
                    self.print_assistant(_tts_reply) if hasattr(self, 'print_assistant') else print(_tts_reply)
                    continue

                fpath = self.attached.get("path", "")
                self.attached["path"] = ""

                if not q and not fpath:
                    continue
                if q.lower() in ("/exit", "exit", "quit", "выход"):
                    break
                if q.lower() in ("/restart", "перезагрузка"):
                    self.mem.finalize_session(self.session_id)
                    os.execv(str(ROOT / "bin/sys"), [str(ROOT / "bin/sys"), "run"])

                disp = q if not fpath else f"{q} [Файл: {os.path.basename(fpath)}]".strip()
                self._print_msg("Вы", disp)

                try:
                    ans = self.handle_query(q, file_path=fpath)
                except Exception as q_err:
                    ans = f"Ошибка обработки команды: {q_err}"
                if ans:
                    self._print_msg("GiNiSt", ans)
                    if not q.strip().lower().startswith(("/mem", "/status", "/net", "/device", "sys ")):
                        self.voice.speak_async(ans)
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            self.voice.stop_audio()
            _ginist_stop_audio()
            summary = self.mem.finalize_session(self.session_id)
            if self.env.get("is_termux") and shutil.which("termux-wake-unlock"):
                subprocess.run(["termux-wake-unlock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"\n[Сессия сохранена]: {summary.get('summary')}")



# --- GINIST_HARNESS2_AND_HELPERS_V6 ---
import glob as _h2_glob
import json as _h2_json
import os as _h2_os
import random as _h2_random
import re as _h2_re
import shutil as _h2_shutil
import socket as _h2_socket
import subprocess as _h2_subprocess
import sys as _h2_sys
import time as _h2_time
import urllib.parse as _h2_urlparse
import urllib.request as _h2_urlreq

_H2_ROOT = _h2_os.path.abspath(_h2_os.path.join(_h2_os.path.dirname(__file__), ".."))
if _H2_ROOT not in _h2_sys.path:
    _h2_sys.path.insert(0, _H2_ROOT)

try:
    from core.harness2 import (
        add_lesson as _h2_add_lesson,
        ensure_harness2 as _h2_ensure,
        format_lessons_report as _h2_report,
        get_lessons_prompt_block as _h2_prompt_block,
        probe_and_fix_shell as _h2_probe_fix,
    )
    _h2_ensure()
except Exception:
    def _h2_add_lesson(rule, source="auto"):
        pass
    def _h2_report():
        return "Модуль Harness2 не инициализирован."
    def _h2_prompt_block(limit=8):
        return ""
    def _h2_probe_fix(cmd, err):
        return None, None






import difflib as _ginist_difflib



if __name__ == "__main__":
    agent = GiNiStAgent()
    if "--check" in sys.argv:
        print(json.dumps(agent.self_check(), ensure_ascii=False, indent=2))
    else:
        agent.run_interactive()
