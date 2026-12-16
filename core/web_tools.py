"""GiNiSt: веб-утилиты."""
import os, re, json, html, urllib.request, urllib.parse, ssl
from pathlib import Path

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

__all__ = [
    "_ginist_clean_net_lookup_v4",
    "_ginist_fast_web_lookup_v3",
    "_ginist_fast_web_lookup_v5",
    "_ginist_inject_web_tools_v1",
    "_ginist_read_url_v1",
    "_ginist_smart_download_v1",
    "_ginist_transparent_md_v1",
]
