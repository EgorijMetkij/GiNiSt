"""GiNiSt: классификация намерений + погода/курсы без регексов."""
import os, json, urllib.request, urllib.error
from pathlib import Path

HOME_CITY = os.environ.get("GINIST_HOME_CITY", "Novokuznetsk")
CONF_THRESHOLD = float(os.environ.get("GINIST_CONF_THRESHOLD", "-0.5"))  # log-space, ~60%

def get_key():
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if k: return k
    for f in (Path.home()/".env", Path.home()/".bashrc", Path.home()/".zshrc"):
        if f.is_file():
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "GEMINI_API_KEY" in line and "=" in line:
                    v = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if v: return v
    return ""

def _ginist_parse_json_v1(s):
    if not isinstance(s, str): return None
    t = s.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        t = "\n".join(lines[1:-1] if lines and lines[-1].strip() == "```" else lines[1:]).strip()
    a, b = t.find("{"), t.rfind("}")
    if a == -1 or b <= a: return None
    try:
        d = json.loads(t[a:b+1]); return d if isinstance(d, dict) else None
    except Exception: return None

WMAP = {0:"ясно",1:"преимущественно ясно",2:"переменная облачность",3:"пасмурно",
    45:"туман",48:"изморозь",51:"слабая морось",53:"морось",55:"сильная морось",
    61:"небольшой дождь",63:"дождь",65:"сильный дождь",71:"небольшой снег",73:"снег",
    75:"сильный снег",77:"снежные зёрна",80:"ливень",85:"снегопад",95:"гроза"}

def _ginist_weather_lookup_v1(city):
    import urllib.parse
    city = (city or "").strip() or HOME_CITY
    try:
        g = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city)}&count=1&language=ru&format=json"
        with urllib.request.urlopen(urllib.request.Request(g, headers={"User-Agent":"Mozilla/5.0"}), timeout=6) as r:
            gd = json.loads(r.read().decode("utf-8","replace"))
        res = gd.get("results") or []
        if not res: return f"Не нашёл город «{city}»."
        lat, lon, name = res[0]["latitude"], res[0]["longitude"], res[0].get("name", city)
        f = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
             f"&current=temperature_2m,apparent_temperature,wind_speed_10m,weather_code&wind_speed_unit=ms")
        with urllib.request.urlopen(urllib.request.Request(f, headers={"User-Agent":"Mozilla/5.0"}), timeout=6) as r:
            fd = json.loads(r.read().decode("utf-8","replace"))
        cur = fd.get("current", {}); t = cur.get("temperature_2m")
        sign = "+" if t is not None and float(t) > 0 else ""
        return (f"Погода в {name}: {sign}{t}°C ({WMAP.get(cur.get('weather_code',0),'облачно')}, "
                f"ощущается как {cur.get('apparent_temperature')}°C, ветер {cur.get('wind_speed_10m')} м/с)")
    except Exception as e: return f"Погода в {city}: сервис недоступен ({type(e).__name__})."

def _ginist_rates_lookup_v1(codes):
    codes = [c.upper() for c in (codes or []) if isinstance(c, str)] or ["USD","EUR","CNY"]
    try:
        with urllib.request.urlopen(urllib.request.Request("https://www.cbr-xml-daily.ru/daily_json.js",
                              headers={"User-Agent":"Mozilla/5.0"}), timeout=6) as r:
            d = json.loads(r.read().decode("utf-8","replace"))
        val = d.get("Valute", {}); lines = []
        for c in codes:
            it = val.get(c)
            if it:
                v = float(it.get("Value", 0)) / (float(it.get("Nominal", 1)) or 1)
                lines.append(f"Курс {it.get('Name', c)} ({c}): {v:.2f} руб.")
        return "\n".join(lines) or "Курсы не найдены."
    except Exception: return "Курс валют: ЦБ РФ недоступен."

def classify(self, text):
    sys_prompt = (
        "Ты — классификатор намерений. Отвечай ТОЛЬКО одним JSON-объектом, без пояснений.\n"
        'Схема: {"tool": "weather" | "rates" | "none", "city": "<город латиницей или пусто>", '
        '"currencies": ["USD","EUR","CNY"]}\n'
        "tool=weather — погода, температура воздуха, осадки, прогноз на улице или в городе.\n"
        "tool=rates — курс валют, цена доллара/евро/юаня в рублях.\n"
        "tool=none — всё остальное: техника, код, температура устройств, углы, обучение, музыка.\n"
        "city — город из вопроса латиницей; если не назван или «дома/тут/сейчас» — пустая строка.\n"
        "currencies — коды из вопроса; если не указаны — [\"USD\",\"EUR\",\"CNY\"].\n"
    )
    payload = {
        "system_instruction": {"parts": [{"text": sys_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": text or ""}]}],
        "generationConfig": {"response_mime_type": "application/json", "temperature": 0, },
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    port = self._ensure_proxy_up()
    if port:
        px = f"http://127.0.0.1:{port}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": px, "https": px}))
    else:
        opener = urllib.request.build_opener()
    key = get_key()
    if not key: return None
    for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with opener.open(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            d = _ginist_parse_json_v1(data["candidates"][0]["content"]["parts"][0]["text"])
            if not isinstance(d, dict) or d.get("tool") not in ("weather", "rates", "none"):
                return None
            # logprobs в gemini-3.5-flash-lite недоступны — проверяем явные маркеры в тексте
            if d.get("tool") != "none":
                low = (text or "").lower()
                weather_markers = ("погод", "температур", "градус", "прогноз", "осадк", "снег", "дожд", "ветер")
                rates_markers = ("курс", "доллар", "евро", "юан", "валют", "usd", "eur", "cny", "рубл")
                if d.get("tool") == "weather" and not any(m in low for m in weather_markers):
                    return None
                if d.get("tool") == "rates" and not any(m in low for m in rates_markers):
                    return None
            return d
        except Exception as e:
            if getattr(e, "code", None) in (404, 429, 503): continue
            return None
    return None

def route(self, text):
    intent = classify(self, text)
    if not intent: return None
    tool = intent.get("tool")
    if tool == "weather": return _ginist_weather_lookup_v1(str(intent.get("city") or ""))
    if tool == "rates": return _ginist_rates_lookup_v1(intent.get("currencies") or [])
    return None
