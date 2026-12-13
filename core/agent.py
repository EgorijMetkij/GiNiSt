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

def _ginist_fast_web_lookup_v5(query_text):
    import urllib.request, urllib.parse, json, re
    if not query_text:
        return None
    q_low = query_text.lower()
    has_weather = bool(re.search(r'(погод|температур|градус|холодно|тепло|снег|дожд|прогноз)', q_low))
    has_rate = bool(re.search(r'(курс|доллар|евро|юан|дюйван|валют|usd|eur|cny|рубл|крубл)', q_low))
    if not has_weather and not has_rate:
        return None

    lines = []
    if has_weather:
        city_en = 'Novokuznetsk'
        city_ru = 'Новокузнецке'
        cities = [
            (r'москв[аеуы]', 'Moscow', 'Москве'),
            (r'(санкт-?петербург[аеу]?|питер[аеу]?)', 'Saint Petersburg', 'Санкт-Петербурге'),
            (r'новосибирск[аеу]?', 'Novosibirsk', 'Новосибирске'),
            (r'кемеров[оауе]', 'Kemerovo', 'Кемерово'),
            (r'новокузнецк[аеу]?', 'Novokuznetsk', 'Новокузнецке'),
            (r'екатеринбург[аеу]?', 'Yekaterinburg', 'Екатеринбурге'),
            (r'казан[ьи]', 'Kazan', 'Казани'),
            (r'красноярск[аеу]?', 'Krasnoyarsk', 'Красноярске'),
            (r'томск[аеу]?', 'Tomsk', 'Томске'),
            (r'омск[аеу]?', 'Omsk', 'Омске'),
            (r'сочи', 'Sochi', 'Сочи'),
            (r'владивосток[аеу]?', 'Vladivostok', 'Владивостоке'),
            (r'лондон[аеу]?', 'London', 'Лондоне'),
            (r'дуба[йея]', 'Dubai', 'Дубае'),
            (r'стамбул[аеу]?', 'Istanbul', 'Стамбуле'),
            (r'пекин[аеу]?', 'Beijing', 'Пекине'),
            (r'токио', 'Tokyo', 'Токио'),
        ]
        for pat, en_name, ru_name in cities:
            if re.search(pat, q_low):
                city_en = en_name
                city_ru = ru_name
                break
        else:
            m_city = re.search(r'(?:погод[ауы]?|температур[ауы]?|прогноз)\s+(?:в|во)\s+([а-яёa-z\-]{3,25})', q_low)
            if m_city:
                raw_c = m_city.group(1).strip('.,!? ')
                city_en = urllib.parse.quote(raw_c)
                city_ru = raw_c.capitalize()

        weather_str = None
        # 1. Быстрый JSON API Open-Meteo (geocoding + forecast) — без таймаутов wttr.in
        try:
            geo_url = f'https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city_en)}&count=1&language=ru&format=json'
            req_g = urllib.request.Request(geo_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req_g, timeout=4.5) as rg:
                gdata = json.loads(rg.read().decode('utf-8', errors='ignore'))
            if gdata.get('results'):
                lat = gdata['results'][0]['latitude']
                lon = gdata['results'][0]['longitude']
                f_url = f'https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m,apparent_temperature,wind_speed_10m,weather_code&wind_speed_unit=ms'
                req_f = urllib.request.Request(f_url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req_f, timeout=4.5) as rf:
                    fdata = json.loads(rf.read().decode('utf-8', errors='ignore'))
                cur = fdata.get('current', {})
                temp = cur.get('temperature_2m')
                app_t = cur.get('apparent_temperature')
                wind = cur.get('wind_speed_10m')
                wcode = cur.get('weather_code', 0)
                wmap = {
                    0: 'ясно', 1: 'преимущественно ясно', 2: 'переменная облачность', 3: 'пасмурно',
                    45: 'туман', 48: 'изморозь', 51: 'слабая морось', 53: 'морось', 55: 'сильная морось',
                    61: 'небольшой дождь', 63: 'дождь', 65: 'сильный дождь',
                    71: 'небольшой снег', 73: 'снег', 75: 'сильный снег', 77: 'снежные зёрна',
                    80: 'ливень', 85: 'снегопад', 95: 'гроза'
                }
                desc = wmap.get(wcode, 'облачно')
                if temp is not None:
                    sign = '+' if float(temp) > 0 else ''
                    weather_str = f'Погода в {city_ru}: {sign}{temp}°C ({desc}, ощущается как {app_t}°C, ветер {wind} м/с)'
        except Exception:
            pass

        # 2. Резервный источник wttr.in с увеличенным таймаутом
        if not weather_str:
            try:
                w_url = f'https://wttr.in/{urllib.parse.quote(city_en)}?format=%t+(%C,+%w)&lang=ru'
                req_w = urllib.request.Request(w_url, headers={'User-Agent': 'curl/8.0'})
                with urllib.request.urlopen(req_w, timeout=6.0) as rw:
                    w_txt = rw.read().decode('utf-8', errors='ignore').strip()
                if w_txt and '<html' not in w_txt.lower() and len(w_txt) < 100:
                    weather_str = f'Погода в {city_ru}: {w_txt}'
            except Exception:
                pass

        if weather_str:
            lines.append(weather_str)
        else:
            lines.append(f'Погода в {city_ru}: сервис временно недоступен')

    if has_rate:
        codes = []
        if re.search(r'(доллар|usd)', q_low):
            codes.append('USD')
        if re.search(r'(евро|eur)', q_low):
            codes.append('EUR')
        if re.search(r'(юан|дюйван|cny)', q_low):
            codes.append('CNY')
        if not codes:
            codes = ['USD', 'EUR', 'CNY']
        try:
            r_url = 'https://www.cbr-xml-daily.ru/daily_json.js'
            req_r = urllib.request.Request(r_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req_r, timeout=5.0) as rr:
                rdata = json.loads(rr.read().decode('utf-8', errors='ignore'))
            valute = rdata.get('Valute', {})
            for c in codes:
                if c in valute:
                    item = valute[c]
                    nom = item.get('Nominal', 1)
                    val = float(item.get('Value', 0)) / float(nom or 1)
                    name = item.get('Name', c)
                    lines.append(f'Курс {name} ({c}): {val:.2f} руб.')
        except Exception:
            lines.append('Курс валют: ошибка получения данных ЦБ РФ')

    return chr(10).join(lines) if lines else None


def _ginist_clean_net_lookup_v4(user_text: str) -> str:
    import urllib.request
    import json as _json
    import re as _re
    low = (user_text or "").lower()
    want_weather = any(w in low for w in ("погод", "температур", "градус", "прогноз"))
    want_rate = any(w in low for w in ("курс", "доллар", "евро", "юан", "дюйван", "крублю", "рубл", "валют"))
    if not (want_weather or want_rate):
        return ""
    lines = []
    if want_weather:
        try:
            url_w = "https://wttr.in/Novokuznetsk?format=%t+(%C,+ветер+%w)&lang=ru"
            req = urllib.request.Request(url_w, headers={"User-Agent": "curl/7.88.1"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                w_raw = resp.read().decode("utf-8", errors="replace").strip()
            w_clean = _re.sub(r"\s+", " ", w_raw)
            if w_clean and "<html" not in w_clean.lower():
                lines.append("Погода в Новокузнецке: " + w_clean)
            else:
                lines.append("Погода в Новокузнецке: временно недоступна")
        except Exception:
            lines.append("Погода в Новокузнецке: ошибка сети при запросе")
    if want_rate:
        try:
            req_r = urllib.request.Request("https://www.cbr-xml-daily.ru/daily_json.js", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req_r, timeout=6) as resp:
                data = _json.loads(resp.read().decode("utf-8", errors="replace"))
            valute = data.get("Valute", {})
            picked = []
            if any(k in low for k in ("юан", "дюйван", "cny")):
                picked.append("CNY")
            if any(k in low for k in ("доллар", "usd")):
                picked.append("USD")
            if any(k in low for k in ("евро", "eur")):
                picked.append("EUR")
            if not picked:
                picked = ["USD", "EUR", "CNY"]
            for code in picked:
                item = valute.get(code)
                if item:
                    nom = float(item.get("Nominal", 1))
                    val = float(item.get("Value", 0)) / (nom if nom else 1.0)
                    name_ru = {"USD": "Доллар США (USD)", "EUR": "Евро (EUR)", "CNY": "Китайский юань (CNY)"}.get(code, code)
                    lines.append(f"Курс {name_ru}: {val:.2f} руб.")
        except Exception:
            try:
                req_b = urllib.request.Request("https://open.er-api.com/v6/latest/CNY", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req_b, timeout=6) as resp:
                    d2 = _json.loads(resp.read().decode("utf-8", errors="replace"))
                rub = d2.get("rates", {}).get("RUB")
                if rub:
                    lines.append(f"Курс китайского юаня (CNY): {float(rub):.2f} руб.")
            except Exception:
                lines.append("Курс валют: временно недоступен")
    return chr(10).join(lines)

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
import subprocess
try:
    from core.memory_engine import _ginist_compact_context_v1, _ginist_get_compacted_summary_v1
    _ginist_compact_context_v1()
except Exception:
    pass


_GINIST_AUDIO_STATE = os.path.expanduser("~/.ginist_state/audio_player.json")

# --- GINIST FAST WEB & DIRECT GROUNDING V3 ---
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

def _ginist_translit_ru(text):
    if isinstance(text, str):
        _h2_out = handle_h2_command(text)
        if _h2_out is not None:
            return _h2_out
    _web_res_v3 = _ginist_fast_web_lookup_v3(text)
    if _web_res_v3:
        return _web_res_v3
    table = {
        "а":"a","б":"b","в":"v","г":"g","д":"d","е":"e","ё":"e","ж":"zh","з":"z",
        "и":"i","й":"y","к":"k","л":"l","м":"m","н":"n","о":"o","п":"p","р":"r",
        "с":"s","т":"t","у":"u","ф":"f","х":"h","ц":"ts","ч":"ch","ш":"sh","щ":"sch",
        "ъ":"","ы":"y","ь":"","э":"e","ю":"yu","я":"ya"
    }
    return "".join(table.get(ch, ch) for ch in text.lower())

def _ginist_direct_audio_play_v9(raw_text):
    raw_text = _ginist_audio_alias_v9(raw_text)
    if not isinstance(raw_text, str):
        return None
    low = raw_text.strip().lower()
    if not low:
        return None
    if re.match(r"^(/stop|стоп|останови(\s+(музыку|радио|воспроизведение|звук))?|выключи(\s+(музыку|радио|звук))?)$", low):
        return _ginist_stop_audio()
    m = re.match(r"^(?:пожалуйста\s+)?(?:играй|играем|играть|проиграй|включи|включай|поставь|запусти|запусти)\s+(.+)$", low)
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

    mpv_bin = shutil.which("mpv")
    if mpv_bin and os.path.exists(mpv_bin):
        try:
            with open(mpv_bin, "rb") as bf:
                head = bf.read(64)
            if b"python" in head.lower() and not os.path.exists("/data/data/com.termux/files/usr/lib/libmpv.so"):
                mpv_bin = None
        except Exception:
            pass

    if shutil.which("termux-media-player"):
        res = subprocess.run(["termux-media-player", "play", stream_target], capture_output=True, text=True)
        if res.returncode == 0:
            _ginist_save_audio_state({
                "playing": True,
                "paused": False,
                "backend": "termux",
                "title": title,
                "target": stream_target
            })
            return f"▶ Запущено: {title}" + chr(10) + "(Пробел — стоп, ESC — пауза/мьют)"

    if mpv_bin:
        try:
            lf = open(log_path, "w")
            proc = subprocess.Popen(
                [mpv_bin, "--no-video", "--ao=opensles", stream_target],
                stdin=subprocess.DEVNULL,
                stdout=lf,
                stderr=lf,
                start_new_session=True
            )
            time.sleep(0.4)
            if proc.poll() is None:
                _ginist_save_audio_state({
                    "playing": True,
                    "paused": False,
                    "backend": "mpv",
                    "pid": proc.pid,
                    "title": title,
                    "target": stream_target
                })
                return f"▶ Запущено через mpv: {title}" + chr(10) + "(Пробел — стоп, ESC — пауза/мьют)"
        except Exception:
            pass

    return f"Не удалось запустить {title}. Установите termux-api (pkg install termux-api) или нативный mpv (pkg install mpv)."
# === GINIST_DIRECT_AUDIO_END ===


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
    log_path = "/tmp/ginist_mpv.log"
    env = _os_au.environ.copy()
    if _sh_au.which("mpv"):
        for ao in ("opensles", "aaudio", "auto"):
            cmd = ["mpv", "--no-video", f"--input-ipc-server={os.path.join(os.environ.get('TMPDIR', '/tmp'), 'ginist_mpv.sock')}", "--no-terminal", f"--ao={ao}", play_uri]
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



# === GINIST JSON TOOL CALLING (GEMINI NATIVE FUNCTION CALLING) ===


def _ginist_prepare_attached_text(text: str, file_path: str) -> str:
    if not file_path or not isinstance(file_path, str):
        return text
    import os
    p = os.path.expanduser(file_path.strip())
    if not os.path.isfile(p):
        return text
    fname = os.path.basename(p)
    user_q = (text or "").strip()
    if not user_q or user_q.lower() in ("анализ", "проанализируй", "проанализируй файл", "что это", "открой"):
        user_q = "Проанализируй прикреплённый файл " + fname + " и кратко опиши его назначение и содержимое."
    ext = os.path.splitext(fname)[1].lower()
    media_exts = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp3", ".wav", ".ogg", ".m4a", ".pdf", ".mp4")
    if ext in media_exts:
        return user_q
    try:
        size = os.path.getsize(p)
        if size > 250000:
            return user_q + chr(10) + "[Прикреплён крупный файл: " + p + ", размер: " + str(size) + " байт]"
        with open(p, "rb") as f:
            raw = f.read(16000)
        clean = raw.decode("utf-8", errors="ignore").replace(chr(0), "")
        clean = "".join(ch for ch in clean if not (0xD800 <= ord(ch) <= 0xDFFF))
        return user_q + chr(10) + chr(10) + "Содержимое файла `" + fname + "` (" + p + "):" + chr(10) + "```text" + chr(10) + clean[:12000] + chr(10) + "```"
    except Exception as e:
        return user_q + chr(10) + "[Ошибка чтения файла " + p + ": " + str(e) + "]"

def _ginist_build_attachment_prompt(att_path: str, user_text: str) -> str:
    import os
    fname = os.path.basename(att_path)
    q = (user_text or "").strip()
    if not q or q == f"[Файл: {fname}]" or "sys verify" in q.lower():
        q = f"Проанализируй прикреплённый файл '{fname}' ({att_path}) и кратко опиши его назначение и содержимое."
    else:
        q = f"Файл '{fname}' ({att_path}): {q}"
    try:
        size = os.path.getsize(att_path)
        with open(att_path, "rb") as f:
            raw = f.read(16384)
        if b"\x00" not in raw[:1024]:
            txt = raw.decode("utf-8", errors="replace").encode("utf-8", errors="ignore").decode("utf-8")
            return f"{q}\n\nСодержимое файла ({size} байт):\n```\n{txt}\n```"
        return f"{q}\n\n[Бинарный файл: {fname}, размер {size} байт]"
    except Exception as e:
        return f"{q}\n[Не удалось прочитать файл: {e}]"

def _ginist_build_attachment_part(fpath):
    import os, base64
    if not fpath or not os.path.exists(fpath):
        return None
    fname = os.path.basename(fpath)
    ext = os.path.splitext(fname)[1].lower()
    allowed_media = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".pdf": "application/pdf",
        ".mp3": "audio/mp3",
        ".wav": "audio/wav",
        ".ogg": "audio/ogg",
        ".m4a": "audio/mp4",
        ".mp4": "video/mp4",
    }
    size = os.path.getsize(fpath)
    if ext in allowed_media and size <= 15 * 1024 * 1024:
        with open(fpath, "rb") as bf:
            b64 = base64.b64encode(bf.read()).decode("ascii")
        return (_ginist_build_attachment_part(attached_path) if "attached_path" in locals() else _ginist_build_attachment_part(att_path) if "att_path" in locals() else {"text": "[Вложение]"})
    try:
        with open(fpath, "rb") as tf:
            raw = tf.read(24000)
        if b"\x00" in raw:
            return {"text": "[Вложенный бинарный файл: " + fpath + ", размер: " + str(size) + " байт]"}
        txt = raw.decode("utf-8", errors="replace").encode("utf-8", errors="ignore").decode("utf-8")
        nl = chr(10)
        return {"text": "[Содержимое файла " + fpath + " (" + str(size) + " байт)]:" + nl + "```" + nl + txt[:12000] + nl + "```"}
    except Exception as e:
        return {"text": "[Файл " + fpath + ", размер: " + str(size) + " байт, ошибка чтения: " + str(e) + "]"}

def _ginist_clean_surrogates(val):
    if isinstance(val, str):
        return val.encode("utf-8", "replace").decode("utf-8")
    if isinstance(val, list):
        return [_ginist_clean_surrogates(x) for x in val]
    if isinstance(val, dict):
        return {_ginist_clean_surrogates(k): _ginist_clean_surrogates(v) for k, v in val.items()}
    return val

def _ginist_build_attached_context(attached_path: str, user_text: str) -> str:
    if not attached_path or not os.path.exists(attached_path):
        return user_text
    try:
        size = os.path.getsize(attached_path)
        ext = os.path.splitext(attached_path)[1].lower()
        name = os.path.basename(attached_path)
        q = (user_text or "").strip() or "Проанализируй содержимое этого прикреплённого файла."
        if size > 250000 or ext in (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4", ".mkv", ".jpg", ".jpeg", ".png", ".webp", ".pdf", ".apk", ".zip", ".gguf", ".bin"):
            return f"{q}\n\n[Прикреплённый файл: {attached_path} | Размер: {size} байт | Тип: {ext or 'файл'}]"
        with open(attached_path, "rb") as f:
            raw = f.read(12000)
        text = raw.decode("utf-8", errors="replace").replace("\x00", "")
        text = _ginist_clean_surrogates(text)
        return f"{q}\n\n[Прикреплённый файл: {attached_path}]\n```text\n{text}\n```"
    except Exception:
        return user_text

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

def _ginist_inject_attached_file_v2(prompt_val, attached_path):
    try:
        if not attached_path or not isinstance(attached_path, str):
            return prompt_val
        p = os.path.expanduser(attached_path.strip())
        if not os.path.exists(p) or os.path.isdir(p):
            return prompt_val
        base_q = (prompt_val or "").strip()
        if base_q.startswith("[Файл:") and base_q.endswith("]"):
            base_q = ""
        if not base_q:
            base_q = "Проанализируй прикреплённый файл и кратко расскажи о его содержимом."
        size = os.path.getsize(p)
        ext = os.path.splitext(p)[1].lower()
        text_exts = {".py", ".sh", ".json", ".nix", ".md", ".txt", ".log", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".csv", ".xml", ".html", ".css", ".js", ".ts"}
        if ext in text_exts or size <= 120000:
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read(12000)
                trunc = " (показаны первые 12000 символов)" if size > 12000 else ""
                return f"{base_q}\n\n[ПРИКРЕПЛЁННЫЙ ФАЙЛ: {p} | размер: {size} байт{trunc}]\n```\n{content}\n```"
            except Exception as e:
                return f"{base_q}\n\n[ПРИКРЕПЛЁННЫЙ ФАЙЛ: {p} | размер: {size} байт | ошибка чтения: {e}]"
        return f"{base_q}\n\n[ПРИКРЕПЛЁННЫЙ БИНАРНЫЙ ФАЙЛ: {p} | размер: {size} байт | расширение: {ext}]"
    except Exception:
        return prompt_val

def _ginist_update_last_dir_from_text(txt):
    global _GINIST_LAST_DIR
    if not isinstance(txt, str):
        return
    for m in re.finditer(r'(?:/storage/emulated/0(?:/[^\s\)\]\"`\':,;]+)?|~/[^\s\)\]\"`\':,;]+|/data/data/com\.termux/files/home(?:/[^\s\)\]\"`\':,;]+)?)', txt):
        cand = os.path.expanduser(m.group(0).rstrip(".,:;)]}"))
        if os.path.isfile(cand):
            cand = os.path.dirname(cand)
        if os.path.isdir(cand):
            _GINIST_LAST_DIR = cand
            break

def _ginist_run_inline_fm(arg_path=""):
    global _GINIST_LAST_DIR
    target = os.path.expanduser(arg_path.strip()) if arg_path.strip() else _GINIST_LAST_DIR
    if not os.path.isdir(target):
        target = os.path.expanduser("~")
    from core.inline_fm import launch_inline_fm
    picked = launch_inline_fm(target)
    if picked:
        _GINIST_LAST_DIR = os.path.dirname(picked) if os.path.isfile(picked) else picked
    return picked

def _ginist_fix_tree_newlines_v1(body):
    import re
    try:
        from rich.markdown import Markdown
    except Exception:
        Markdown = None

    is_md = Markdown is not None and isinstance(body, Markdown)
    txt = body.markup if is_md else (body if isinstance(body, str) else None)
    if not txt:
        return body

    if "├──" not in txt and "└──" not in txt:
        return body

    # Если модель склеила ветки дерева в одну строку, разбиваем перед ветками и эмодзи папок/файлов
    fixed = re.sub(r'\s+(?=(?:│\s+)*(?:├──|└──))', '\n', txt)
    fixed = re.sub(r'\s+(?=(?:📂|📁|📄)\s)', '\n', fixed)

    # Убираем дублирующиеся обратные кавычки, если они уже были, и оборачиваем блок дерева в ```text
    lines = fixed.splitlines()
    out = []
    in_tree = False
    in_fence = False
    for line in lines:
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        is_tree_line = any(tok in line for tok in ("├──", "└──", "📂", "📁", "📄"))
        if is_tree_line and not in_fence and not in_tree:
            out.append("```text")
            in_tree = True
        elif not is_tree_line and in_tree and s != "":
            out.append("```")
            in_tree = False
        out.append(line)
    if in_tree:
        out.append("```")

    new_txt = "\n".join(out)
    if is_md:
        return Markdown(new_txt)
    return new_txt

def _ginist_normalize_tts(text: str) -> str:
    if not text:
        return text
    t = _re_tts_norm.sub(r"```[\s\S]*?```", " Блок кода выведен на экран. ", text)
    lines = t.splitlines()
    clean_lines = []
    tree_replaced = False
    for line in lines:
        s = line.strip()
        if any(ch in s for ch in ("├──", "└──", "│", "📂", "📁")) or s.startswith("|"):
            if not tree_replaced:
                clean_lines.append("Дерево каталогов выведено на экран.")
                tree_replaced = True
            continue
        clean_lines.append(line)
    t = " ".join(clean_lines)
    t = _re_tts_norm.sub(r"(?:/storage/emulated/0|/data/data/com\.termux|/sdcard|/home/[^\s]+|~/)[A-Za-z0-9_./\-]*", "указанный каталог", t)
    t = _re_tts_norm.sub(r"(\d+(?:[.,]\d+)?)\s*КБ\b", r"\1 килобайт", t, flags=_re_tts_norm.IGNORECASE)
    t = _re_tts_norm.sub(r"(\d+(?:[.,]\d+)?)\s*МБ\b", r"\1 мегабайт", t, flags=_re_tts_norm.IGNORECASE)
    t = _re_tts_norm.sub(r"(\d+(?:[.,]\d+)?)\s*ГБ\b", r"\1 гигабайт", t, flags=_re_tts_norm.IGNORECASE)
    t = _re_tts_norm.sub(r"(\d+(?:[.,]\d+)?)\s*ТБ\b", r"\1 терабайт", t, flags=_re_tts_norm.IGNORECASE)
    t = _re_tts_norm.sub(r"\bКБ\b", "килобайт", t)
    t = _re_tts_norm.sub(r"\bМБ\b", "мегабайт", t)
    t = _re_tts_norm.sub(r"\bГБ\b", "гигабайт", t)
    t = _re_tts_norm.sub(r"\bТБ\b", "терабайт", t)
    t = _re_tts_norm.sub(r"\s+", " ", t).strip()
    return t

def _ginist_fmt_size(num_bytes):
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}" if unit != "Б" else f"{int(num_bytes)} Б"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} ТБ"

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
            proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=25)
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


def _ginist_fmt_size(n):
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024.0 or unit == "ТБ":
            return f"{n:.0f} {unit}" if unit == "Б" else f"{n:.1f} {unit}"
        n /= 1024.0
    return "0 Б"

def _ginist_dir_info(path, skip):
    total = 0
    exts = set()
    try:
        for entry in os.scandir(path):
            if entry.name.startswith(".") or entry.name in skip:
                continue
            try:
                if entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
                    ext = os.path.splitext(entry.name)[1].lstrip(".").lower()
                    if ext:
                        exts.add(ext)
                elif entry.is_dir(follow_symlinks=False):
                    for r, ds, fs in os.walk(entry.path):
                        ds[:] = [d for d in ds if not d.startswith(".") and d not in skip]
                        for f in fs:
                            try:
                                fp = os.path.join(r, f)
                                total += os.path.getsize(fp)
                                ext = os.path.splitext(f)[1].lstrip(".").lower()
                                if ext:
                                    exts.add(ext)
                            except OSError:
                                pass
            except OSError:
                pass
    except OSError:
        pass
    return total, sorted(exts)[:4]

def _ginist_build_tree(roots, max_depth=2):
    skip = {"Android", ".git", "__pycache__", "node_modules", ".cache", ".nix-defexpr", ".termux"}
    out_lines = []
    total_dirs = 0
    grand_size = 0

    def walk_tree(cur_path, prefix, depth):
        nonlocal total_dirs
        if depth >= max_depth:
            return
        try:
            entries = sorted(
                [e for e in os.scandir(cur_path) if e.is_dir(follow_symlinks=False) and not e.name.startswith(".") and e.name not in skip],
                key=lambda e: e.name.lower()
            )
        except OSError:
            return
        entries = entries[:18]
        for idx, entry in enumerate(entries):
            is_last = (idx == len(entries) - 1)
            branch = "└── " if is_last else "├── "
            sz, exts = _ginist_dir_info(entry.path, skip)
            ext_str = f" ({', '.join(exts)})" if exts else ""
            out_lines.append(f"{prefix}{branch}📁 {entry.name}/ [{_ginist_fmt_size(sz)}]{ext_str}")
            total_dirs += 1
            if len(out_lines) >= 70:
                return
            next_prefix = prefix + ("    " if is_last else "│   ")
            walk_tree(entry.path, next_prefix, depth + 1)
            if len(out_lines) >= 70:
                return

    for root in roots:
        if not os.path.exists(root):
            continue
        sz, _ = _ginist_dir_info(root, skip)
        grand_size += sz
        label = "~" if root == os.path.expanduser("~") else root
        out_lines.append(f"📂 {label} [{_ginist_fmt_size(sz)}]")
        walk_tree(root, "", 0)
        out_lines.append("")

    tree_text = "\n".join(out_lines).strip()
    summary = f"Просканировал: найдено {total_dirs} папок, общий объём {_ginist_fmt_size(grand_size)}."
    try:
        db_path = os.path.expanduser("~/.ginist_state/memory.db")
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with sqlite3.connect(db_path, timeout=2.0) as con:
            con.execute("CREATE TABLE IF NOT EXISTS ginist_facts (k TEXT PRIMARY KEY, v TEXT, updated_at TEXT)")
            con.execute("INSERT OR REPLACE INTO ginist_facts(k, v, updated_at) VALUES('scanned_directories_map', ?, datetime('now'))", (tree_text,))
    except Exception:
        pass
    return tree_text, summary

def _ginist_try_scan(prompt_text):
    low = prompt_text.strip().lower()
    if not (low.startswith("/scan") or "сканируй файловую систему" in low or "просканируй директории" in low):
        return None
    max_depth = 2
    roots = [os.path.expanduser("~"), "/storage/emulated/0"]
    if low.startswith("/scan"):
        parts = prompt_text.strip().split()[1:]
        custom_roots = []
        for p in parts:
            if p.isdigit():
                max_depth = max(1, min(4, int(p)))
            else:
                custom_roots.append(os.path.expanduser(p))
        if custom_roots:
            roots = custom_roots
    return _ginist_build_tree(roots, max_depth=max_depth)


# --- GINIST TTS PRONUNCIATION DICT ---
def _ginist_tts_db_op(mode, word=None, target=None):
    import os, sqlite3
    db_path = os.path.expanduser("~/.ginist_state/memory.db")
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path, timeout=2.0) as con:
        con.execute("CREATE TABLE IF NOT EXISTS tts_pronunciations (word TEXT PRIMARY KEY, stressed TEXT, updated_at TEXT)")
        if mode == "set" and word and target:
            con.execute("INSERT OR REPLACE INTO tts_pronunciations(word, stressed, updated_at) VALUES(?, ?, datetime('now'))", (word.lower(), target))
        elif mode == "del" and word:
            con.execute("DELETE FROM tts_pronunciations WHERE word = ?", (word.lower(),))
        elif mode == "list":
            return con.execute("SELECT word, stressed FROM tts_pronunciations ORDER BY word").fetchall()
    return []

def _ginist_apply_tts_dict(text):
    import re
    if not text:
        return text
    try:
        rows = _ginist_tts_db_op("list")
        for w, st in rows:
            pattern = re.compile(r'(?<![\wа-яА-ЯёЁ])' + re.escape(w) + r'(?![\wа-яА-ЯёЁ])', re.IGNORECASE)
            text = pattern.sub(st, text)
    except Exception:
        pass
    return text

def _ginist_handle_tts_cmd(raw_prompt):
    import re
    p = (raw_prompt or "").strip()
    low = p.lower()
    if low in ("/tts list", "/tts", "словарь ударений"):
        rows = _ginist_tts_db_op("list")
        if not rows:
            return "Словарь ударений пуст. Отправьте слово со знаком + (например: тишин+а) или /tts add GiNiSt=джин+ист"
        lines = ["Словарь ударений диктора:"] + [f"• {w} -> {st}" for w, st in rows]
        return chr(10).join(lines)
    if low.startswith("/tts del "):
        w = p[9:].strip().lower()
        _ginist_tts_db_op("del", word=w)
        return f"Удалено из словаря диктора: {w}"
    if low.startswith("/tts add ") and "=" in p[9:]:
        w, st = p[9:].split("=", 1)
        w, st = w.strip().lower(), st.strip()
        _ginist_tts_db_op("set", word=w, target=st)
        return f"Запомнил произношение для диктора: {w} -> {st}"
    # Перехват любого слова со знаком + перед гласной (например: тишин+а, примен+ять)
    m = re.search(r'([а-яА-ЯёЁa-zA-Z]*\+[а-яА-ЯёЁa-zA-Z]+)', p)
    if m and not p.startswith("/") and len(p.split()) <= 6:
        stressed = m.group(1)
        clean_w = stressed.replace("+", "").lower()
        if len(clean_w) >= 2:
            _ginist_tts_db_op("set", word=clean_w, target=stressed)
            return f"Запомнил ударение для диктора: {clean_w} -> {stressed}"
    return None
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
def _ginist_smart_download_v1(query_text):
    import os, re, json, urllib.request, urllib.parse, ssl
    from pathlib import Path

    if not query_text or not isinstance(query_text, str):
        return None
    q = query_text.strip()
    ql = q.lower()

    triggers = ("скачай", "загрузи", "выкачай", "скачать", "загрузить", "download")
    if not any(t in ql for t in triggers):
        return None

    dl_dir = Path("/storage/emulated/0/Download")
    if not dl_dir.exists():
        dl_dir = Path.home() / "storage" / "downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ua = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) GiNiSt/1.0"}

    def _safe_name(name, default_name="downloaded_file"):
        name = urllib.parse.unquote(name or "").strip()
        name = re.sub(r'[\\/*?:"<>|]+', "_", name)
        return name[:120] if name else default_name

    def _download_url(url, custom_name=None):
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
            cd = resp.headers.get("Content-Disposition", "")
            fname = custom_name
            if not fname and "filename=" in cd:
                m_cd = re.search(r'filename[*]?=(?:UTF-8\'\')?["\']?([^"\';]+)', cd, re.I)
                if m_cd:
                    fname = m_cd.group(1)
            if not fname:
                path_part = urllib.parse.urlparse(resp.geturl()).path
                fname = os.path.basename(path_part)
            fname = _safe_name(fname, "file_" + str(abs(hash(url)) % 100000))
            dest = dl_dir / fname
            if dest.exists():
                stem, ext = os.path.splitext(fname)
                idx = 1
                while (dl_dir / f"{stem}_{idx}{ext}").exists():
                    idx += 1
                dest = dl_dir / f"{stem}_{idx}{ext}"
            total = 0
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
            size_str = f"{total / 1048576:.2f} МБ" if total >= 1048576 else f"{max(1, total // 1024)} КБ"
            return dest.name, str(dest), size_str

    url_match = re.search(r'(https?://\S+)', q)
    if url_match:
        raw_url = url_match.group(1).rstrip(".,);]")
        try:
            fname, fpath, fsize = _download_url(raw_url)
            try:
                import sqlite3
                db_p = os.path.expanduser("~/.ginist_state/memory.db")
                if os.path.exists(db_p):
                    conn = sqlite3.connect(db_p)
                    conn.execute("CREATE TABLE IF NOT EXISTS ginist_facts (key TEXT PRIMARY KEY, value TEXT)")
                    conn.execute("INSERT OR REPLACE INTO ginist_facts(key, value) VALUES (?, ?)", ("last_scanned_dir", str(dl_dir)))
                    conn.commit()
                    conn.close()
            except Exception:
                pass
            return f"Скачан файл: {fname} ({fsize})\nПуть: {fpath}\nНажмите Пробел x2, чтобы открыть папку Download."
        except Exception as e:
            return f"Ошибка скачивания по ссылке: {e}"

    clean_topic = re.sub(r'^(пожалуйста|эй|джинист|ginist)[,\s]+', '', ql)
    clean_topic = re.sub(r'\b(скачай|загрузи|выкачай|скачать|загрузить|download|файл|файлы|из интернета|в папку download|в загрузки|пожалуйста)\b', ' ', clean_topic)
    clean_topic = re.sub(r'\s+', ' ', clean_topic).strip(" .,!?")
    if not clean_topic:
        return None

    try:
        gh_q = urllib.parse.quote(clean_topic)
        gh_url = f"https://api.github.com/search/repositories?q={gh_q}&sort=stars&order=desc&per_page=1"
        req = urllib.request.Request(gh_url, headers={"User-Agent": "GiNiSt-Agent", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        items = data.get("items") or []
        if items and any(w in ql for w in ("репозиторий", "github", "гитхаб", "исходники", "код", "скрипт", "архив")):
            repo = items[0]
            full_name = repo["full_name"]
            branch = repo.get("default_branch", "main")
            zip_url = f"https://github.com/{full_name}/archive/refs/heads/{branch}.zip"
            repo_slug = full_name.replace("/", "_") + ".zip"
            fname, fpath, fsize = _download_url(zip_url, custom_name=repo_slug)
            return f"Скачан репозиторий {full_name}: {fname} ({fsize})\nПуть: {fpath}\nНажмите Пробел x2, чтобы открыть папку Download."
    except Exception:
        pass

    return None
# === END_GINIST_VOICE_DOWNLOAD_V1 ===


def _ginist_transparent_md_v1(obj):
    try:
        from rich.markdown import Markdown
        from rich.theme import Theme
        from rich.console import Console
        if isinstance(obj, Markdown):
            raw = getattr(obj, 'markup', '')
            if isinstance(raw, str):
                cleaned = re.sub(r'^```[a-zA-Z0-9_-]*\n?', '', raw.strip())
                cleaned = re.sub(r'\n?```$', '', cleaned)
                return Markdown(cleaned, code_theme="none")
        if isinstance(obj, str):
            cleaned = re.sub(r'^```[a-zA-Z0-9_-]*\n?', '', obj.strip())
            cleaned = re.sub(r'\n?```$', '', cleaned)
            return cleaned
    except Exception:
        pass
    return obj


def _ginist_read_url_v1(url: str, max_chars: int = 10000) -> str:
    try:
        u = str(url or "").strip()
        if not u:
            return "Ошибка: пустой URL."
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        req = urllib.request.Request(
            u,
            headers={
                "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124.0 Mobile Safari/537.36",
                "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read(350000).decode("utf-8", errors="replace")
        raw = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", " ", raw)
        text = html.unescape(text)
        text = re.sub(r"[ \t\r\f\v]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        if not text:
            return "Страница загружена, но текстовое содержимое не найдено."
        return f"Содержимое {u}:\n" + text[:max_chars]
    except Exception as e:
        return f"Ошибка чтения URL ({url}): {e}"

def _ginist_inject_web_tools_v1(payload: dict) -> dict:
    try:
        if not isinstance(payload, dict):
            return payload
        tools = payload.get("tools")
        if not isinstance(tools, list):
            tools = []
            payload["tools"] = tools

        read_url_decl = {
            "name": "read_url",
            "description": "Загрузить конкретную веб-страницу, статью или документацию по URL и извлечь её чистый текст без HTML-тегов.",
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "url": {
                        "type": "STRING",
                        "description": "Полный HTTP или HTTPS адрес веб-страницы."
                    }
                },
                "required": ["url"]
            }
        }

        has_func_block = False
        for item in tools:
            if isinstance(item, dict) and isinstance(item.get("functionDeclarations"), list):
                has_func_block = True
                names = {d.get("name") for d in item["functionDeclarations"] if isinstance(d, dict)}
                if "read_url" not in names:
                    item["functionDeclarations"].append(read_url_decl)
                break

        if not has_func_block:
            tools.append({"functionDeclarations": [read_url_decl]})

        has_search = any(isinstance(t, dict) and ("googleSearch" in t or "google_search" in t) for t in tools)
        if not has_search:
            tools.append()
    except Exception:
        pass
    return payload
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



def _ginist_fmt_size_v12(n):
    for u in ["Б", "КБ", "МБ", "ГБ", "ТБ"]:
        if n < 1024 or u == "ТБ":
            return f"{n:.1f} {u}" if u != "Б" else f"{int(n)} Б"
        n /= 1024.0
    return "0 Б"

def _ginist_build_tree_v12(root_path, max_depth=2):
    import os
    root_path = os.path.expanduser(root_path)
    if not os.path.exists(root_path):
        return f"Путь не найден: {root_path}"
    skip = {"Android", ".git", "__pycache__", "node_modules", ".cache", ".nix-defexpr"}
    def dir_size(p):
        total = 0
        for cur, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".")]
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(cur, f))
                except Exception:
                    pass
        return total

    lines = [f"📂 {root_path} [{_ginist_fmt_size_v12(dir_size(root_path))}]"]
    def walk_tree(cur, prefix, depth):
        if depth > max_depth or len(lines) > 85:
            return
        try:
            entries = sorted(os.listdir(cur))
        except Exception:
            return
        sub_dirs = [e for e in entries if e not in skip and not e.startswith(".") and os.path.isdir(os.path.join(cur, e))]
        sub_files = [e for e in entries if not e.startswith(".") and os.path.isfile(os.path.join(cur, e))]
        items = [("d", d) for d in sub_dirs]
        if not sub_dirs or depth == max_depth:
            items += [("f", f) for f in sub_files[:25]]
        for idx, (kind, name) in enumerate(items):
            if len(lines) > 85:
                lines.append(f"{prefix}└── ...")
                break
            is_last = (idx == len(items) - 1)
            conn = "└── " if is_last else "├── "
            next_pref = prefix + ("    " if is_last else "│   ")
            full = os.path.join(cur, name)
            if kind == "d":
                sz = _ginist_fmt_size_v12(dir_size(full))
                lines.append(f"{prefix}{conn}📁 {name}/ [{sz}]")
                walk_tree(full, next_pref, depth + 1)
            else:
                try:
                    sz = _ginist_fmt_size_v12(os.path.getsize(full))
                except Exception:
                    sz = "0 Б"
                lines.append(f"{prefix}{conn}📄 {name} [{sz}]")
    walk_tree(root_path, "", 1)
    return chr(10).join(lines)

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
            res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=15)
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
                res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=15)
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
                parts.append((_ginist_build_attachment_part(attached_path) if "attached_path" in locals() else _ginist_build_attachment_part(att_path) if "att_path" in locals() else {"text": "[Вложение]"}))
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

    def _ensure_proxy_up(self) -> int:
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
            opener = urllib.request.build_opener()

        parts = [{"text": prompt}]
        if file_path and os.path.isfile(file_path):
            try:
                import base64, mimetypes
                mime, _ = mimetypes.guess_type(file_path)
                mime = mime or "application/octet-stream"
                raw_b64 = base64.b64encode(Path(file_path).read_bytes()).decode("ascii")
                parts.append((_ginist_build_attachment_part(attached_path) if "attached_path" in locals() else _ginist_build_attachment_part(att_path) if "att_path" in locals() else {"text": "[Вложение]"}))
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
                    with opener.open(req, timeout=45) as resp:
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

    def run_interactive(self):
        sys.stdout.write('\033[2J')
        sys.stdout.flush()
        os.system('clear')
        self.write_cheatsheet()
        self.voice.ensure_whisper_server()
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


def _ginist_fast_web_lookup_v3(text: str):
    q = (text or "").strip().lower()
    if not q:
        return None
    parts = []
    if any(w in q for w in ("погод", "температур", "градус")):
        city_ru = "Новокузнецк"
        city_en = "Novokuznetsk"
        cities = {
            "москв": ("Москва", "Moscow"),
            "питер": ("Санкт-Петербург", "Saint Petersburg"),
            "петербург": ("Санкт-Петербург", "Saint Petersburg"),
            "новосибирск": ("Новосибирск", "Novosibirsk"),
            "кемеров": ("Кемерово", "Kemerovo"),
            "сочи": ("Сочи", "Sochi"),
            "казан": ("Казань", "Kazan"),
            "екатеринбург": ("Екатеринбург", "Yekaterinburg"),
        }
        for k, (ru_n, en_n) in cities.items():
            if k in q:
                city_ru, city_en = ru_n, en_n
                break
        try:
            geo_u = f"https://geocoding-api.open-meteo.com/v1/search?name={_h2_urlparse.quote(city_en)}&count=1&language=ru&format=json"
            geo = _h2_json.loads(_h2_urlreq.urlopen(geo_u, timeout=6).read().decode())
            res = (geo.get("results") or [{}])[0]
            lat, lon = res.get("latitude", 53.75), res.get("longitude", 87.11)
            w_u = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m,apparent_temperature,wind_speed_10m,weather_code&wind_speed_unit=ms"
            w = _h2_json.loads(_h2_urlreq.urlopen(w_u, timeout=6).read().decode()).get("current", {})
            t = w.get("temperature_2m")
            app = w.get("apparent_temperature")
            wind = w.get("wind_speed_10m")
            parts.append(f"Погода в г. {city_ru}: {t}°C (ощущается как {app}°C, ветер {wind} м/с)")
        except Exception as e:
            parts.append(f"Погода в г. {city_ru}: временно недоступна ({e})")

    if any(w in q for w in ("курс", "доллар", "евро", "юан", "валют", "usd", "eur", "cny", "дюйван")):
        try:
            cbr = _h2_json.loads(_h2_urlreq.urlopen("https://www.cbr-xml-daily.ru/daily_json.js", timeout=6).read().decode())
            val = cbr.get("Valute", {})
            picked = []
            if any(w in q for w in ("доллар", "usd")):
                picked.append("USD")
            if any(w in q for w in ("евро", "eur")):
                picked.append("EUR")
            if any(w in q for w in ("юан", "cny", "дюйван")):
                picked.append("CNY")
            if not picked:
                picked = ["USD", "EUR", "CNY"]
            for code in picked:
                if code in val:
                    v = val[code]
                    parts.append(f"Курс {v.get('Name')} ({code}): {v.get('Value'):.2f} руб.")
        except Exception as e:
            parts.append(f"Курсы валют: ошибка запроса ({e})")

    return "\n".join(parts) if parts else None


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


import difflib as _ginist_difflib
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


if __name__ == "__main__":
    agent = GiNiStAgent()
    if "--check" in sys.argv:
        print(json.dumps(agent.self_check(), ensure_ascii=False, indent=2))
    else:
        agent.run_interactive()
