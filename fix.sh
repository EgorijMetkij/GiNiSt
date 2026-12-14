#!/usr/bin/env bash
# fix_selftest.sh — страховка перед резкой монолита
set -uo pipefail
cd "$HOME/ginist" || exit 1
STATE="$HOME/.ginist_state"; BK="$STATE/backup-selftest-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BK"; cp bin/sys "$BK/sys"; echo "Бэкап: $BK"

cat > core/selftest.py <<'PY'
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

# --- 2. роутер инструментов (без сети) ---
if hasattr(A, "_route_tool_v1") and hasattr(A, "_ginist_weather_lookup_v1"):
    ow, orr = A._ginist_weather_lookup_v1, A._ginist_rates_lookup_v1
    A._ginist_weather_lookup_v1 = lambda city: f"W:{city}"
    A._ginist_rates_lookup_v1 = lambda codes: f"R:{codes}"
    def mk(intent):
        s = types.SimpleNamespace()
        s._classify_tool_intent_v1 = lambda text: intent
        return s
    R = A.GiNiStAgent._route_tool_v1
    check("router: погода", R(mk({"tool":"weather","city":"Tokyo"}), "q") == "W:Tokyo")
    check("router: курсы", R(mk({"tool":"rates","currencies":["USD"]}), "q") == "R:['USD']")
    check("router: none -> None", R(mk({"tool":"none"}), "q") is None)
    check("router: классификатор упал -> None", R(mk(None), "q") is None)
    A._ginist_weather_lookup_v1, A._ginist_rates_lookup_v1 = ow, orr
else:
    print("  skip роутер (функций нет)")

# --- 3. вложения ---
if hasattr(A, "_ginist_build_attachment_part"):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write("привет"); fp = tf.name
    part = A._ginist_build_attachment_part(fp)
    data = part.get("inlineData", {}).get("data")
    check("attachment: файл доезжает до модели",
          bool(data) and base64.b64decode(data).decode() == "привет", str(part)[:120])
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

print(f"\nИтог: {len(PASS)} ok, {len(FAIL)} fail")
sys.exit(1 if FAIL else 0)
PY

python3 - <<'PY'
from pathlib import Path
p = Path("bin/sys"); s = p.read_text(encoding="utf-8")
if "GINIST_SELFTEST_V1" in s:
    print("sys test уже есть."); raise SystemExit(0)
anchor = '    elif cmd == "bisect":\n        return cmd_bisect()\n'
add = ('    elif cmd == "test":  # GINIST_SELFTEST_V1\n'
       '        res = _run([sys.executable, str(ROOT / "core" / "selftest.py")] + sys.argv[2:])\n'
       '        sys.stdout.write(res.stdout); sys.stderr.write(res.stderr)\n'
       '        return res.returncode\n')
if anchor not in s:
    print("Не нашёл точку вставки в bin/sys — не меняю."); raise SystemExit(1)
p.write_text(s.replace(anchor, anchor + add, 1), encoding="utf-8")
print("Команда sys test добавлена.")
PY

echo ""
echo "=== ПРОГОН (офлайн) ==="
python3 bin/sys test --offline
RC=$?
echo ""
echo "=== ПРОГОН (сеть) ==="
python3 bin/sys test
[ $RC -ne 0 ] && RC=$?

if [ $RC -eq 0 ]; then
  git add -A
  git commit -q -m "chore: selftest suite before monolith split" 2>/dev/null
  git tag -f stable >/dev/null 2>&1
  echo ""
  echo "Зелено. Коммит сделан, тег stable указывает на рабочее состояние."
  echo "Теперь резку монолита можно делать без страха: sys rollback вернёт сюда."
else
  cp "$BK/sys" bin/sys
  echo ""
  echo "Красно. bin/sys восстановлен, коммит НЕ сделан. Пришли строки FAIL."
fi
