import os as _os_au
"""GiNiSt: аудио-утилиты."""
import os, re, json, shutil, subprocess

def _ginist_audio_alias_v9(q: str) -> str:
    low = q.lower()
    for bad in ('кузбат с афем', 'кузбат с фм', 'кузбас эфем', 'кузбас фм', 'кузбас афем', 'кузбас с фм'):
        if bad in low:
            q = re.sub(re.escape(bad), 'kuzbass-fm', q, flags=re.IGNORECASE)
    return q
def _ginist_save_audio_state(data):
    try:
        os.makedirs(os.path.dirname(_GINIST_AUDIO_STATE), exist_ok=True)
        with open(_GINIST_AUDIO_STATE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass
def _ginist_load_audio_state():
    try:
        if os.path.exists(_GINIST_AUDIO_STATE):
            with open(_GINIST_AUDIO_STATE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}
def _ginist_is_audio_playing():
    st = _ginist_load_audio_state()
    if not st.get("playing"):
        return False
    pid = st.get("pid")
    if pid:
        try:
            os.kill(int(pid), 0)
            return True
        except Exception:
            pass
    if shutil.which("termux-media-player"):
        try:
            res = subprocess.run(["termux-media-player", "info"], capture_output=True, text=True, timeout=1.5)
            out = (res.stdout or "").lower()
            if "playing" in out or "paused" in out:
                return True
        except Exception:
            pass
    return False
def _ginist_stop_audio():
    st = _ginist_load_audio_state()
    pid = st.get("pid")
    if pid:
        try:
            os.kill(int(pid), 15)
        except Exception:
            pass
    subprocess.run(["pkill", "-f", "mpv --no-video"], capture_output=True)
    if shutil.which("termux-media-player"):
        subprocess.run(["termux-media-player", "stop"], capture_output=True)
    _ginist_save_audio_state({"playing": False})
    return "⏹ Воспроизведение остановлено."
def _ginist_toggle_mute_pause():
    st = _ginist_load_audio_state()
    if not _ginist_is_audio_playing():
        return False
    paused = bool(st.get("paused", False))
    if st.get("backend") == "termux" and shutil.which("termux-media-player"):
        cmd = "play" if paused else "pause"
        subprocess.run(["termux-media-player", cmd], capture_output=True)
        st["paused"] = not paused
        _ginist_save_audio_state(st)
        return True
    pid = st.get("pid")
    if pid:
        try:
            sig = 18 if paused else 19
            os.kill(int(pid), sig)
            st["paused"] = not paused
            _ginist_save_audio_state(st)
            return True
        except Exception:
            pass
    return False
def _ginist_extract_stream_url(file_path):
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
def _ginist_find_audio_player_v5():
    prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
    mpv_bin = os.path.join(prefix, "bin", "mpv")
    if os.path.isfile(mpv_bin) and os.access(mpv_bin, os.X_OK):
        return ("mpv", mpv_bin)
    tmp_player = shutil.which("termux-media-player")
    if tmp_player:
        return ("termux-media-player", tmp_player)
    sox_play = shutil.which("play")
    if sox_play:
        return ("play", sox_play)
    return (None, None)
def _ginist_parse_playlist_v5(fpath):
    ext = os.path.splitext(fpath)[1].lower()
    if ext not in (".pls", ".m3u", ".m3u8"):
        return fpath
    try:
        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if s.lower().startswith("file1="):
                    url = s.split("=", 1)[1].strip()
                    if url.startswith(("http://", "https://")):
                        return url
                if s.startswith(("http://", "https://")):
                    return s
    except Exception:
        pass
    return fpath
def _ginist_translit_ru_v5(text):
    table = {
        "а":"a","б":"b","в":"v","г":"g","д":"d","е":"e","ё":"e","ж":"zh",
        "з":"z","и":"i","й":"y","к":"k","л":"l","м":"m","н":"n","о":"o",
        "п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f","х":"kh","ц":"ts",
        "ч":"ch","ш":"sh","щ":"shch","ъ":"","ы":"y","ь":"","э":"e","ю":"yu","я":"ya"
    }
    out = []
    for ch in text.lower():
        if ch in table:
            out.append(table[ch])
        elif ch.isalnum():
            out.append(ch)
        else:
            out.append(" ")
    return " ".join("".join(out).split())
def _ginist_direct_audio_play_v5(raw_text):
    raw_text = _ginist_audio_alias_v9(raw_text)
    if not isinstance(raw_text, str):
        return None
    low = raw_text.strip().lower()
    if not low:
        return None

    stop_triggers = (
        "останови музыку", "останови радио", "выключи музыку",
        "выключи радио", "стоп музыка", "пауза музыка", "/stop"
    )
    if any(t == low or low.startswith(t) for t in stop_triggers):
        subprocess.run(["pkill", "-9", "-f", "mpv"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["pkill", "-9", "-f", "sox"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if shutil.which("termux-media-player"):
            subprocess.run(["termux-media-player", "stop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Воспроизведение остановлено."

    play_prefixes = ("играй ", "играю ", "проиграй ", "включи ", "поставь ", "запусти музыку", "включи музыку", "играй музыку")
    matched_prefix = None
    for p in play_prefixes:
        if low == p.strip() or low.startswith(p):
            matched_prefix = p
            break
    if not matched_prefix:
        return None

    query_part = low[len(matched_prefix):].strip() if low.startswith(matched_prefix) else ""
    for noise in ("из папки с музыкой", "из папки музыка", "из папки music", "в папке музыка", "в папке music", "радио", "музыку", "песню", "трек"):
        query_part = query_part.replace(noise, " ").strip()
    query_part = " ".join(query_part.split())

    music_root = "/storage/emulated/0/Music"
    if not os.path.isdir(music_root):
        return f"Папка {music_root} не найдена."

    audio_exts = (".mp3", ".flac", ".ogg", ".m4a", ".opus", ".wav", ".pls", ".m3u", ".m3u8")
    all_files = []
    for root_dir, _, files in os.walk(music_root):
        for fn in files:
            if fn.lower().endswith(audio_exts):
                all_files.append(os.path.join(root_dir, fn))

    if not all_files:
        return f"В папке {music_root} не найдено аудиофайлов."

    chosen = None
    if query_part:
        q_lat = _ginist_translit_ru_v5(query_part).replace("fm", "").replace("фм", "").strip()
        q_tokens = [t for t in re.split(r"[\s\-_]+", q_lat) if len(t) >= 2]
        raw_tokens = [t for t in re.split(r"[\s\-_]+", query_part) if len(t) >= 2]
        best_score = 0
        for fp in all_files:
            bn = os.path.basename(fp).lower()
            bn_norm = re.sub(r"[^a-zа-я0-9]+", " ", bn)
            score = 0
            for tok in q_tokens + raw_tokens:
                if tok in bn_norm:
                    score += 2
            if score > best_score:
                best_score = score
                chosen = fp
        if not chosen:
            return f"Не удалось найти аудиофайл по запросу «{query_part}» в {music_root}."
    else:
        clean_tracks = [
            fp for fp in all_files
            if "audio media converter" not in fp.lower()
            and not os.path.basename(fp).lower().startswith("audio_")
            and not fp.lower().endswith((".pls", ".m3u", ".m3u8"))
        ]
        pool = clean_tracks if clean_tracks else all_files
        chosen = random.choice(pool)

    target = _ginist_parse_playlist_v5(chosen)
    ptype, pbin = _ginist_find_audio_player_v5()
    if not ptype:
        return "Не найден ни системный mpv ($PREFIX/bin/mpv), ни termux-media-player. Установите pkg install mpv или termux-api."

    subprocess.run(["pkill", "-9", "-f", "mpv"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("termux-media-player"):
        subprocess.run(["termux-media-player", "stop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    tmpdir = os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
    os.makedirs(tmpdir, exist_ok=True)
    log_path = os.path.join(tmpdir, "ginist_audio_v5.log")

    if ptype == "termux-media-player":
        res = subprocess.run([pbin, "play", target], capture_output=True, text=True)
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip()
            return f"Ошибка termux-media-player при запуске {os.path.basename(chosen)}: {err}"
        return f"Запущено через Android MediaPlayer: {os.path.basename(chosen)}"

    if ptype == "mpv":
        log_f = open(log_path, "w")
        cmd = [pbin, "--no-video", "--ao=opensles", target]
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log_f, stderr=log_f, start_new_session=True)
        return f"Запущено через mpv: {os.path.basename(chosen)}"

    log_f = open(log_path, "w")
    subprocess.Popen([pbin, target], stdin=subprocess.DEVNULL, stdout=log_f, stderr=log_f, start_new_session=True)
    return f"Запущено воспроизведение: {os.path.basename(chosen)}"
def _ginist_stop_audio_v4() -> str:
    stopped = False
    for proc in ("mpv", "play", "sox"):
        if _sub_au.run(["pkill", "-f", proc], stdout=_sub_au.DEVNULL, stderr=_sub_au.DEVNULL).returncode == 0:
            stopped = True
    if _sh_au.which("termux-media-player"):
        _sub_au.run(["termux-media-player", "stop"], stdout=_sub_au.DEVNULL, stderr=_sub_au.DEVNULL)
    return "Воспроизведение остановлено." if stopped else "Активное воспроизведение остановлено."
def _ginist_extract_stream_url(file_path: str) -> str:
    ext = _os_au.path.splitext(file_path)[1].lower()
    if ext not in (".pls", ".m3u", ".m3u8"):
        return file_path
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if s.lower().startswith("file") and "=" in s:
                    url = s.split("=", 1)[1].strip()
                    if url.startswith(("http://", "https://")):
                        return url
                elif s.startswith(("http://", "https://")):
                    return s
    except Exception:
        pass
    return file_path
def _ginist_translit_ru_en(s: str) -> str:
    table = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
        "ы": "y", "э": "e", "ю": "yu", "я": "ya", "ь": "", "ъ": ""
    }
    return "".join(table.get(c, c) for c in s.lower())
def _ginist_find_audio_target(query_words: list) -> str:
    music_root = "/storage/emulated/0/Music"
    if not _os_au.path.isdir(music_root):
        return ""
    audio_exts = (".mp3", ".flac", ".ogg", ".m4a", ".opus", ".wav", ".pls", ".m3u", ".m3u8")
    all_files = []
    for root, dirs, files in _os_au.walk(music_root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            if fn.lower().endswith(audio_exts):
                all_files.append(_os_au.path.join(root, fn))
    if not all_files:
        return ""

    if query_words:
        norm_tokens = []
        for w in query_words:
            wl = w.lower()
            norm_tokens.append(wl)
            tr = _ginist_translit_ru_en(wl)
            if tr != wl:
                norm_tokens.append(tr)
            if wl in ("фм", "эфэм", "fm"):
                norm_tokens.append("fm")
        best_path = ""
        best_score = 0
        for fp in all_files:
            fn_low = _os_au.path.basename(fp).lower()
            score = sum(1 for tok in norm_tokens if len(tok) >= 2 and tok in fn_low)
            if score > best_score:
                best_score = score
                best_path = fp
        if best_score > 0:
            return best_path

    preferred = [
        fp for fp in all_files
        if "audio media converter" not in fp.lower()
        and not _os_au.path.basename(fp).lower().startswith("audio_")
        and not fp.lower().endswith((".pls", ".m3u", ".m3u8"))
    ]
    pool = preferred if preferred else all_files
    return _rnd_au.choice(pool)
def _ginist_launch_audio_bg(target: str) -> tuple:
    _ginist_stop_audio_v4()
    play_uri = _ginist_extract_stream_url(target)
    log_path = _os_au.path.join(_os_au.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp"), "ginist_mpv.log")
    env = _os_au.environ.copy()
    if _sh_au.which("mpv"):
        for ao in ("opensles", "aaudio", "auto"):
            cmd = ["mpv", "--no-video", f"--input-ipc-server={_os_au.path.join(_os_au.environ.get('TMPDIR', '/tmp'), 'ginist_mpv.sock')}", "--no-terminal", f"--ao={ao}", play_uri]
            try:
                log_f = open(log_path, "w", encoding="utf-8")
                proc = _sub_au.Popen(
                    cmd,
                    stdin=_sub_au.DEVNULL,
                    stdout=log_f,
                    stderr=log_f,
                    env=env,
                    start_new_session=True,
                )
                _sub_au.run(["sleep", "0.45"])
                if proc.poll() is None:
                    return True, f"mpv ({ao})", play_uri
            except Exception:
                pass
    if _sh_au.which("termux-media-player") and not play_uri.startswith(("http://", "https://")):
        res = _sub_au.run(["termux-media-player", "play", play_uri], capture_output=True, text=True)
        if res.returncode == 0:
            return True, "termux-media-player", play_uri
    if _sh_au.which("termux-open") and not play_uri.startswith(("http://", "https://")):
        _sub_au.Popen(["termux-open", play_uri], stdout=_sub_au.DEVNULL, stderr=_sub_au.DEVNULL)
        return True, "termux-open", play_uri
    return False, "none", play_uri
def _ginist_normalize_audio_query_v1(text: str) -> str:
    s = (text or "").strip().strip("`")
    low = s.lower()
    triggers = ("играй ", "играю ", "включи ", "поставь ", "проиграй ", "запусти трек ", "запусти песню ")
    if any(low.startswith(t) for t in triggers):
        clean = s.replace("`", "").replace('"', "").replace("'", "")
        return (
            f"Пользователь просит включить аудио: {clean}. "
            "Найди подходящий аудиофайл в /storage/emulated/0/Music с помощью run_shell (например, find /storage/emulated/0/Music -iname '*слово*') "
            "и запусти его в фоне через nohup mpv --no-video '<путь>' >/dev/null 2>&1 & или termux-media-player play '<путь>'. "
            "В аргументе command для run_shell строго запрещены обратные кавычки (`) и незакрытые кавычки."
        )
    return s
def _ginist_sanitize_shell_cmd_v1(cmd: str) -> str:
    if not isinstance(cmd, str):
        return ""
    c = cmd.strip()
    if c.endswith("`") and c.count("`") % 2 == 1:
        c = c[:-1].strip()
    c = c.replace("`", "")
    return c
def _ginist_parse_playlist_url_v6(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if s.lower().startswith("file1="):
                    return s.split("=", 1)[1].strip()
                if s.startswith("http://") or s.startswith("https://"):
                    return s
    except Exception:
        pass
    return path
def _ginist_fuzzy_audio_match(q_norm, fname_norm):
    if not q_norm or not fname_norm:
        return False
    if q_norm in fname_norm:
        return True
    q_clean = re.sub(r'[^a-zа-я0-9]', '', q_norm)
    f_clean = re.sub(r'[^a-zа-я0-9]', '', fname_norm)
    if len(q_clean) >= 4 and q_clean in f_clean:
        return True
    ratio = _ginist_difflib.SequenceMatcher(None, q_clean, f_clean).ratio()
    return ratio >= 0.58
def _ginist_direct_audio_play_v8(text: str):
    q = (text or "").strip().lower()
    if not q:
        return None
    tmpdir = _h2_os.environ.get("TMPDIR", "/data/data/com.termux/files/usr/tmp")
    sock_path = _h2_os.path.join(tmpdir, "ginist_mpv.sock")
    log_path = _h2_os.path.join(tmpdir, "ginist_mpv.log")

    if any(w in q for w in ("останови музыку", "выключи музыку", "выключи радио", "останови радио", "/stop")):
        _h2_subprocess.run(["pkill", "-f", "mpv --no-video"], capture_output=True)
        if _h2_shutil.which("termux-media-player"):
            _h2_subprocess.run(["termux-media-player", "stop"], capture_output=True)
        return "⏹ Воспроизведение остановлено."

    triggers = ("играй ", "играем ", "играть ", "проиграй ", "включи ", "включай ", "поставь ", "запусти ")
    if not any(q.startswith(t) for t in triggers):
        return None
    if not any(w in q for w in ("музык", "трек", "песн", "радио", "фм", "fm", "эфэм", "эфем", "афем", "кузбас")):
        return None

    music_dir = "/storage/emulated/0/Music"
    all_files = []
    for root, _, files in _h2_os.walk(music_dir):
        for fn in files:
            if fn.lower().endswith((".pls", ".m3u", ".mp3", ".flac", ".ogg", ".m4a", ".opus", ".wav")):
                all_files.append(_h2_os.path.join(root, fn))
    if not all_files:
        return "В папке /storage/emulated/0/Music не найдено аудиофайлов или плейлистов."

    chosen = None
    if any(w in q for w in ("кузбас", "радио", "фм", "fm", "эфэм", "эфем", "афем")):
        for p in all_files:
            if "kuzbass" in _h2_os.path.basename(p).lower() or p.lower().endswith((".pls", ".m3u")):
                chosen = p
                break
    if not chosen:
        clean_tracks = [
            p for p in all_files
            if not _h2_os.path.basename(p).lower().startswith("audio_")
            and not p.lower().endswith((".pls", ".m3u"))
        ]
        pool = clean_tracks or all_files
        chosen = _h2_random.choice(pool)

    target = _ginist_parse_playlist_url_v6(chosen) if chosen.lower().endswith((".pls", ".m3u")) else chosen
    _h2_subprocess.run(["pkill", "-f", "mpv --no-video"], capture_output=True)
    try:
        if _h2_os.path.exists(sock_path):
            _h2_os.remove(sock_path)
    except Exception:
        pass

    mpv_bin = _h2_shutil.which("mpv")
    if mpv_bin:
        lf = open(log_path, "w", encoding="utf-8")
        _h2_subprocess.Popen(
            [
                mpv_bin,
                "--no-video",
                "--ao=opensles",
                f"--input-ipc-server={sock_path}",
                target,
            ],
            stdin=_h2_subprocess.DEVNULL,
            stdout=lf,
            stderr=lf,
            start_new_session=True,
        )
        return f"▶ Запущено через mpv: {_h2_os.path.basename(chosen)}\n(ESC — пауза/мьют, Пробел — стоп)"
    if _h2_shutil.which("termux-media-player"):
        _h2_subprocess.Popen(["termux-media-player", "play", target], start_new_session=True)
        return f"▶ Запущено через termux-media-player: {_h2_os.path.basename(chosen)}"
    return "Не найден плеер mpv или termux-media-player."

__all__ = [
    "_ginist_audio_alias_v9",
    "_ginist_direct_audio_play_v5",
    "_ginist_direct_audio_play_v8",
    "_ginist_extract_stream_url",
    "_ginist_find_audio_player_v5",
    "_ginist_find_audio_target",
    "_ginist_fuzzy_audio_match",
    "_ginist_is_audio_playing",
    "_ginist_launch_audio_bg",
    "_ginist_load_audio_state",
    "_ginist_normalize_audio_query_v1",
    "_ginist_parse_playlist_url_v6",
    "_ginist_parse_playlist_v5",
    "_ginist_sanitize_shell_cmd_v1",
    "_ginist_save_audio_state",
    "_ginist_stop_audio",
    "_ginist_stop_audio_v4",
    "_ginist_toggle_mute_pause",
    "_ginist_translit_ru_en",
    "_ginist_translit_ru_v5",
]
