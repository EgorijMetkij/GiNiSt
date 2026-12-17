#!/usr/bin/env python3
"""GiNiSt smoke-тесты. Запуск: python3 bin/sys test [--offline]"""
import sys, os, json, base64, socket, tempfile, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OFFLINE = "--offline" in sys.argv
PASS, FAIL = [], []

def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"  [{detail}]"))

try:
    import core.agent as A
except Exception as e:
    print(f"  FAIL импорт core.agent: {type(e).__name__}: {e}")
    sys.exit(1)

# --- 1. парсер JSON классификатора ---
if hasattr(A, "_ginist_parse_json_v1"):
    f = A._ginist_parse_json_v1
    check("json: fenced-блок", f('```json\n{"tool":"weather","city":"Tokyo"}\n```') == {"tool":"weather","city":"Tokyo"})
    check("json: мусор -> None", f("просто текст без скобок") is None)
    check("json: в середине строки", f('bla {"tool":"rates"} bla') == {"tool":"rates"})
else:
    print("  skip парсер JSON (функции нет)")

import core.tool_router as TR
# --- 2. роутер инструментов (без сети) ---
if hasattr(A.GiNiStAgent, "_route_tool_v1") and hasattr(TR, "_ginist_weather_lookup_v1"):
    ow, orr = TR._ginist_weather_lookup_v1, TR._ginist_rates_lookup_v1
    TR._ginist_weather_lookup_v1 = lambda city: f"W:{city}"
    TR._ginist_rates_lookup_v1 = lambda codes: f"R:{codes}"
    _oc = TR.classify
    TR.classify = lambda agent, text: agent._classify_tool_intent_v1(text)
    def mk(intent):
        s = types.SimpleNamespace()
        s._classify_tool_intent_v1 = lambda text: intent
        return s
    R = A.GiNiStAgent._route_tool_v1
    check("router: погода", R(mk({"tool":"weather","city":"Tokyo"}), "q") == "W:Tokyo")
    check("router: курсы", R(mk({"tool":"rates","currencies":["USD"]}), "q") == "R:['USD']")
    check("router: none -> None", R(mk({"tool":"none"}), "q") is None)
    check("router: классификатор упал -> None", R(mk(None), "q") is None)
    TR._ginist_weather_lookup_v1, TR._ginist_rates_lookup_v1 = ow, orr
    TR.classify = _oc
else:
    print("  skip роутер (функций нет)")

# --- 3. вложения ---
if hasattr(A, "_ginist_build_attachment_part"):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write("привет"); fp = tf.name
    part = A._ginist_build_attachment_part(fp)
    def reached(p_):
        if isinstance(p_, dict):
            d = p_.get("inlineData", {}).get("data")
            if d: return base64.b64decode(d).decode("utf-8", "replace") == "привет"
            return "привет" in p_.get("text", "")
        if isinstance(p_, list): return "привет" in json.dumps(p_, ensure_ascii=False)
        return False
    check("attachment: содержимое доходит до модели", reached(part), str(part)[:150])
    os.unlink(fp)
else:
    print("  skip вложения (функции нет)")

# --- 4. опасные команды ---
if hasattr(A.GiNiStAgent, "_is_dangerous"):
    d = A.GiNiStAgent._is_dangerous
    stub = types.SimpleNamespace()
    check("danger: rm -rf ловится", bool(d(stub, "rm -rf /")))
    check("danger: ls -la пропускается", not d(stub, "ls -la"))
else:
    print("  skip danger-чек (метода нет)")

# --- 5. сеть: классификатор намерений (только с ключом и без --offline) ---
def _port():
    for p in (10808, 10809, 7890, 2080):
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=0.5): return p
        except Exception: pass
    return 0

if not OFFLINE and hasattr(A, "_ginist_get_key_v1") and A._ginist_get_key_v1():
    stub = types.SimpleNamespace()
    stub._ensure_proxy_up = _port
    C = A.GiNiStAgent._classify_tool_intent_v1
    i1 = C(stub, "какая погода в Токио")
    check("intent: «погода в Токио» -> weather", isinstance(i1, dict) and i1.get("tool") == "weather", str(i1))
    if isinstance(i1, dict):
        check("intent: город из вопроса", "tok" in str(i1.get("city", "")).lower(), str(i1))
    i2 = C(stub, "какая температура у процессора")
    check("intent: «температура процессора» -> none", isinstance(i2, dict) and i2.get("tool") == "none", str(i2))
    i3 = C(stub, "сколько стоит евро")
    check("intent: «сколько стоит евро» -> rates", isinstance(i3, dict) and i3.get("tool") == "rates", str(i3))
else:
    print("  skip сетевые тесты (--offline или нет ключа)")


# --- 6. единый шлюз shell (без реального исполнения) ---
if hasattr(A, "_ginist_safe_run"):
    _orig = A.subprocess.run
    reached = []
    def _stub(cmd, *a, **kw):
        reached.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")
    A.subprocess.run = _stub
    for c in ("rm -rf /", "rm -rf  /", "RM -RF /", "reboot", "dd if=/dev/zero"):
        reached.clear()
        try:
            A._ginist_safe_run(c, shell=True)
            check("shell blocked: " + c, False, "дошло до исполнения")
        except ValueError:
            check("shell blocked: " + c, not reached)
        except Exception as e:
            check("shell blocked: " + c, False, type(e).__name__)
    reached.clear()
    try:
        r = A._ginist_safe_run("echo hi", shell=True)
        check("shell safe: echo проходит", bool(reached) and r.returncode == 0)
    except Exception as e:
        check("shell safe: echo проходит", False, str(e))
    A.subprocess.run = _orig
else:
    print("  skip шлюз shell (функции нет)")


# --- 7. покрытие импортов вырезанных модулей ---
import importlib
for _m in ("audio_tools", "web_tools", "file_tools", "tts_tools"):
    try:
        _mod = importlib.import_module("core." + _m)
    except Exception as e:
        check("imports: " + _m, False, str(e)); continue
    _names = getattr(_mod, "__all__", [])
    _miss = [n for n in _names if not hasattr(A, n)]
    check("imports: " + _m + " (" + str(len(_names)) + ")", not _miss, ",".join(_miss[:5]))

print(f"\nИтог: {len(PASS)} ok, {len(FAIL)} fail")
sys.exit(1 if FAIL else 0)
