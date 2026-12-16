"""GiNiSt: работа с файлами, вложениями и деревом каталогов."""
import os, re, base64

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
def _ginist_fmt_size(num_bytes):
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}" if unit != "Б" else f"{int(num_bytes)} Б"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} ТБ"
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

__all__ = [
    "_ginist_build_attached_context",
    "_ginist_build_attachment_part",
    "_ginist_build_attachment_prompt",
    "_ginist_build_tree",
    "_ginist_build_tree_v12",
    "_ginist_clean_surrogates",
    "_ginist_dir_info",
    "_ginist_fix_tree_newlines_v1",
    "_ginist_fmt_size",
    "_ginist_fmt_size_v12",
    "_ginist_inject_attached_file_v2",
    "_ginist_prepare_attached_text",
    "_ginist_run_inline_fm",
    "_ginist_try_scan",
    "_ginist_update_last_dir_from_text",
]
