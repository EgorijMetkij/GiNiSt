import os
import sqlite3
from datetime import datetime

STATE_DIR = os.path.expanduser("~/.ginist_state")
EXP_FILE = os.path.join(STATE_DIR, "EXPERIENCE.md")
DB_FILE = os.path.join(STATE_DIR, "memory.db")

DEFAULT_LESSONS = [
    ("Termux Temp Dir", "В Android/Termux нет каталога /tmp — для временных файлов и логов всегда используй $TMPDIR."),
    ("Audio Playback", "Потоки радио (.pls/.m3u) и музыку запускай через mpv --no-video --ao=opensles с IPC-сокетом."),
    ("Clean Output", "Не выводи в финальный ответ сырые служебные теги [EXEC] или JSON.")
]

def _ensure_h2():
    os.makedirs(STATE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute(
        "CREATE TABLE IF NOT EXISTS harness2_lessons ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "title TEXT UNIQUE, "
        "rule TEXT, "
        "hits INTEGER DEFAULT 1, "
        "updated_at TEXT)"
    )
    cur.execute("SELECT COUNT(*) FROM harness2_lessons")
    if cur.fetchone()[0] == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        for t, r in DEFAULT_LESSONS:
            cur.execute(
                "INSERT OR IGNORE INTO harness2_lessons (title, rule, hits, updated_at) VALUES (?, ?, 1, ?)",
                (t, r, now),
            )
    conn.commit()
    cur.execute("SELECT id, title, rule, hits FROM harness2_lessons ORDER BY id ASC")
    rows = cur.fetchall()
    conn.close()
    lines = ["# GiNiSt Harness2 Experience Library\n"]
    for rid, title, rule, hits in rows:
        lines.append(f"- **[{rid}] {title}** (применений: {hits}): {rule}")
    with open(EXP_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return rows

def get_h2_prompt_block():
    try:
        rows = _ensure_h2()
        if not rows:
            return ""
        rules = "\n".join([f"- {r[1]}: {r[2]}" for r in rows[-10:]])
        return "\n[HARNESS2 EXPERIENCE RULES]\n" + rules + "\n"
    except Exception:
        return ""

def handle_h2_command(text):
    if not isinstance(text, str):
        return None
    t = text.strip()
    tl = t.lower()
    if tl in ("/lessons", "/exp", "база опыта", "уроки"):
        rows = _ensure_h2()
        if not rows:
            return "Библиотека опыта Harness2 пока пуста."
        out = ["Библиотека опыта Harness2 (~/.ginist_state/EXPERIENCE.md):"]
        for rid, title, rule, hits in rows:
            out.append(f"{rid}. {title} [x{hits}]: {rule}")
        return "\n".join(out)
    if tl.startswith("/learn "):
        rule_text = t[7:].strip()
        if not rule_text:
            return "Укажите правило после /learn, например: /learn Всегда проверять путь файла"
        _ensure_h2()
        conn = sqlite3.connect(DB_FILE)
        cur = conn.cursor()
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        title = "Rule " + datetime.now().strftime("%H:%M:%S")
        cur.execute(
            "INSERT INTO harness2_lessons (title, rule, hits, updated_at) VALUES (?, ?, 1, ?)",
            (title, rule_text, now),
        )
        conn.commit()
        conn.close()
        _ensure_h2()
        return "Правило сохранено в библиотеку Harness2: " + rule_text
    return None
