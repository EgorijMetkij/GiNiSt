"""GiNiSt: TTS-утилиты (словарь произношений, нормализация текста)."""
import os, re, sqlite3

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

__all__ = [
    "_ginist_apply_tts_dict",
    "_ginist_handle_tts_cmd",
    "_ginist_normalize_tts",
    "_ginist_tts_db_op",
]
