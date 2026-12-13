import os
import sys
import tty
import termios
import shutil
import subprocess
import zipfile
import tarfile

AUDIO_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".opus", ".aac"}
EXTERNAL_EXTS = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg",
    ".mp4", ".mkv", ".avi", ".mov", ".webm",
    ".pdf", ".epub", ".fb2", ".djvu", ".doc", ".docx", ".xlsx", ".apk"
}
ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".tgz", ".bz2"}


def _human_size(size):
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if size < 1024.0:
            return f"{size:.0f} {unit}" if unit == "Б" else f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} ПБ"


def _read_key(fd):
    ch = os.read(fd, 1)
    if ch == b"\x1b":
        import select
        r, _, _ = select.select([fd], [], [], 0.04)
        if r:
            seq = os.read(fd, 8)
            if seq.startswith(b"[A"):
                return "UP"
            if seq.startswith(b"[B"):
                return "DOWN"
            if seq.startswith(b"[C"):
                return "RIGHT"
            if seq.startswith(b"[D"):
                return "LEFT"
            if seq.startswith(b"[5~"):
                return "PGUP"
            if seq.startswith(b"[6~"):
                return "PGDN"
        return "ESC"
    if ch in (b"\r", b"\n"):
        return "ENTER"
    if ch in (b"\x7f", b"\x08"):
        return "BACKSPACE"
    try:
        return ch.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _read_line_prompt(prompt_text):
    sys.stdout.write(f"\r\n\033[1;32m{prompt_text}\033[0m")
    sys.stdout.flush()
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        val = input()
        return val.strip()
    except Exception:
        return ""
    finally:
        tty.setraw(fd)


def _archive_listing(path):
    lines = ["Содержимое архива:", ""]
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path, "r") as zf:
                for info in zf.infolist()[:120]:
                    lines.append(f"  {info.filename} [{_human_size(info.file_size)}]")
        elif tarfile.is_tarfile(path):
            with tarfile.open(path, "r:*") as tf:
                for m in tf.getmembers()[:120]:
                    lines.append(f"  {m.name} [{_human_size(m.size)}]")
        else:
            lines.append("  Не удалось прочитать структуру архива.")
    except Exception as e:
        lines.append(f"  Ошибка чтения архива: {e}")
    return chr(10).join(lines)


def _preview_text(text_data, title):
    fd = sys.stdin.fileno()
    lines = text_data.splitlines() or ["(пусто)"]
    offset = 0
    while True:
        cols, rows = shutil.get_terminal_size((80, 24))
        page_h = max(6, rows - 5)
        sys.stdout.write("\033[2J\033[H")
        header = f" GiNiSt Предпросмотр: {title} "[:cols - 2]
        sys.stdout.write(f"\033[1;32m┌{header.ljust(cols - 2, '─')}┐\033[0m\r\n")
        for line in lines[offset:offset + page_h]:
            clean = line.replace("\t", "    ")[:cols - 4]
            sys.stdout.write(f"\033[32m│\033[0m {clean.ljust(cols - 4)} \033[32m│\033[0m\r\n")
        for _ in range(max(0, page_h - len(lines[offset:offset + page_h]))):
            sys.stdout.write(f"\033[32m│\033[0m {' ' * (cols - 4)} \033[32m│\033[0m\r\n")
        footer = f" Строки {offset + 1}-{min(len(lines), offset + page_h)}/{len(lines)} | ↑/↓ прокрутка | Esc/q назад "[:cols - 2]
        sys.stdout.write(f"\033[1;32m└{footer.ljust(cols - 2, '─')}┘\033[0m")
        sys.stdout.flush()
        key = _read_key(fd)
        if key in ("ESC", "q", "Q", "LEFT", "BACKSPACE"):
            break
        elif key in ("DOWN", "j") and offset + page_h < len(lines):
            offset += 1
        elif key in ("UP", "k") and offset > 0:
            offset -= 1
        elif key == "PGDN":
            offset = min(max(0, len(lines) - page_h), offset + page_h)
        elif key == "PGUP":
            offset = max(0, offset - page_h)


def _open_external(path):
    if shutil.which("termux-open"):
        subprocess.run(["termux-open", path], check=False)
        return "Открыто во внешнем приложении"
    if shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Открыто через xdg-open"
    return "Утилита termux-open не найдена (pkg install termux-tools)"


def _start_audio(path, current_proc):
    if current_proc and current_proc.poll() is None:
        try:
            current_proc.terminate()
        except Exception:
            pass
    for player, args in (
        ("mpv", ["mpv", "--no-video", "--really-quiet", path]),
        ("play", ["play", "-q", path]),
        ("ffplay", ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path]),
    ):
        if shutil.which(player):
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return proc, f"Играет ({player}): {os.path.basename(path)} [s - стоп]"
    if shutil.which("termux-media-player"):
        subprocess.run(["termux-media-player", "play", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        return "TERMUX_MEDIA", f"Играет: {os.path.basename(path)} [s - стоп]"
    msg = _open_external(path)
    return None, msg


def _stop_audio(current_proc):
    if current_proc == "TERMUX_MEDIA":
        subprocess.run(["termux-media-player", "stop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        return None, "Воспроизведение остановлено"
    if current_proc and current_proc.poll() is None:
        try:
            current_proc.terminate()
        except Exception:
            pass
        return None, "Воспроизведение остановлено"
    return None, ""


def launch_inline_fm(start_dir=None):
    cur_dir = os.path.abspath(os.path.expanduser(start_dir or os.getcwd()))
    if not os.path.isdir(cur_dir):
        cur_dir = os.path.expanduser("~")

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    idx = 0
    scroll = 0
    clipboard = None
    status_msg = "Enter: открыть | s: стоп аудио | o: внешн. | c/v: копир. | r: переим. | d: удал. | i: в чат | q: выход"
    selected_for_chat = None
    audio_proc = None

    def list_entries(path):
        items = []
        try:
            names = os.listdir(path)
        except Exception as e:
            return [("..", "..", True, 0, f"Ошибка: {e}")]
        dirs = []
        files = []
        for n in names:
            full = os.path.join(path, n)
            is_d = os.path.isdir(full)
            try:
                sz = 0 if is_d else os.path.getsize(full)
            except Exception:
                sz = 0
            if is_d:
                dirs.append((n, full, True, sz, ""))
            else:
                files.append((n, full, False, sz, ""))
        dirs.sort(key=lambda x: x[0].lower())
        files.sort(key=lambda x: x[0].lower())
        parent = os.path.dirname(path)
        if parent != path:
            items.append(("..", parent, True, 0, ""))
        items.extend(dirs)
        items.extend(files)
        return items

    try:
        tty.setraw(fd)
        while True:
            if audio_proc and audio_proc != "TERMUX_MEDIA" and audio_proc.poll() is not None:
                audio_proc = None

            entries = list_entries(cur_dir)
            if not entries:
                entries = [("..", os.path.dirname(cur_dir), True, 0, "")]
            idx = max(0, min(idx, len(entries) - 1))

            cols, rows = shutil.get_terminal_size((80, 24))
            list_h = max(6, rows - 6)
            if idx < scroll:
                scroll = idx
            elif idx >= scroll + list_h:
                scroll = idx - list_h + 1

            sys.stdout.write("\033[2J\033[H")
            title = f" GiNiSt ФМ: {cur_dir} "
            if len(title) > cols - 2:
                title = " GiNiSt ФМ: ..." + cur_dir[-(cols - 18):] + " "
            sys.stdout.write(f"\033[1;32m┌{title.ljust(cols - 2, '─')}┐\033[0m\r\n")

            visible = entries[scroll:scroll + list_h]
            for row_i, (name, full, is_d, sz, err) in enumerate(visible):
                real_i = scroll + row_i
                icon = "📁 " if is_d else "📄 "
                ext = os.path.splitext(name)[1].lower()
                if not is_d:
                    if ext in AUDIO_EXTS:
                        icon = "🎵 "
                    elif ext in EXTERNAL_EXTS:
                        icon = "🖼 "
                    elif ext in ARCHIVE_EXTS:
                        icon = "📦 "
                size_str = "<DIR>" if is_d else _human_size(sz)
                avail_w = max(10, cols - 6 - len(size_str))
                disp_name = (icon + name)[:avail_w].ljust(avail_w)
                line_body = f"{disp_name} {size_str}"
                if real_i == idx:
                    sys.stdout.write(f"\033[32m│\033[0m\033[7;32m {line_body} \033[0m\033[32m│\033[0m\r\n")
                else:
                    sys.stdout.write(f"\033[32m│\033[0m {line_body} \033[32m│\033[0m\r\n")

            for _ in range(max(0, list_h - len(visible))):
                sys.stdout.write(f"\033[32m│\033[0m {' ' * (cols - 4)} \033[32m│\033[0m\r\n")

            st = f" {status_msg} "[:cols - 2]
            sys.stdout.write(f"\033[32m├{'─' * (cols - 2)}┤\033[0m\r\n")
            sys.stdout.write(f"\033[32m│\033[0m\033[33m{st.ljust(cols - 2)}\033[0m\033[32m│\033[0m\r\n")
            keys_bar = " Enter:открыть  s:стоп  o:внешн.  c/v:копир.  r:переим.  d:удал.  i:в чат  q:выход "[:cols - 2]
            sys.stdout.write(f"\033[1;32m└{keys_bar.ljust(cols - 2, '─')}┘\033[0m")
            sys.stdout.flush()

            key = _read_key(fd)
            cur_name, cur_full, cur_is_dir, _, _ = entries[idx]

            if key in ("ESC", "q", "Q"):
                break
            elif key in ("DOWN", "j"):
                idx = min(len(entries) - 1, idx + 1)
            elif key in ("UP", "k"):
                idx = max(0, idx - 1)
            elif key == "PGDN":
                idx = min(len(entries) - 1, idx + list_h)
            elif key == "PGUP":
                idx = max(0, idx - list_h)
            elif key in ("LEFT", "BACKSPACE"):
                parent = os.path.dirname(cur_dir)
                if parent != cur_dir:
                    cur_dir = parent
                    idx = 0
                    scroll = 0
            elif key in ("ENTER", "RIGHT"):
                if cur_is_dir:
                    cur_dir = cur_full
                    idx = 0
                    scroll = 0
                else:
                    ext = os.path.splitext(cur_name)[1].lower()
                    if ext in AUDIO_EXTS:
                        audio_proc, status_msg = _start_audio(cur_full, audio_proc)
                    elif ext in EXTERNAL_EXTS:
                        status_msg = _open_external(cur_full)
                    elif ext in ARCHIVE_EXTS:
                        _preview_text(_archive_listing(cur_full), cur_name)
                    else:
                        try:
                            with open(cur_full, "r", encoding="utf-8", errors="replace") as f:
                                content = f.read(131072)
                            _preview_text(content, cur_name)
                        except Exception as e:
                            status_msg = f"Ошибка открытия: {e}"
            elif key in ("s", "S"):
                audio_proc, msg = _stop_audio(audio_proc)
                if msg:
                    status_msg = msg
            elif key in ("o", "O") and not cur_is_dir:
                status_msg = _open_external(cur_full)
            elif key in ("c", "C") and cur_name != "..":
                clipboard = cur_full
                status_msg = f"В буфере: {cur_name}"
            elif key in ("v", "V") and clipboard and os.path.exists(clipboard):
                dst = os.path.join(cur_dir, os.path.basename(clipboard))
                if dst == clipboard:
                    base, ext = os.path.splitext(dst)
                    dst = f"{base}_copy{ext}"
                try:
                    if os.path.isdir(clipboard):
                        shutil.copytree(clipboard, dst)
                    else:
                        shutil.copy2(clipboard, dst)
                    status_msg = f"Скопировано: {os.path.basename(dst)}"
                except Exception as e:
                    status_msg = f"Ошибка копирования: {e}"
            elif key in ("r", "R") and cur_name != "..":
                new_name = _read_line_prompt(f"Новое имя для '{cur_name}': ")
                if new_name:
                    try:
                        os.rename(cur_full, os.path.join(cur_dir, new_name))
                        status_msg = f"Переименовано в {new_name}"
                    except Exception as e:
                        status_msg = f"Ошибка: {e}"
            elif key in ("d", "D") and cur_name != "..":
                ans = _read_line_prompt(f"Удалить '{cur_name}'? [y/N]: ")
                if ans.lower() in ("y", "yes", "д", "да"):
                    try:
                        if cur_is_dir:
                            shutil.rmtree(cur_full)
                        else:
                            os.remove(cur_full)
                        status_msg = f"Удалено: {cur_name}"
                    except Exception as e:
                        status_msg = f"Ошибка удаления: {e}"
            elif key in ("e", "E") and not cur_is_dir:
                ed = shutil.which("nano") or shutil.which("micro") or shutil.which("vi")
                if ed:
                    termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
                    subprocess.run([ed, cur_full], check=False)
                    tty.setraw(fd)
                    status_msg = f"Отредактировано: {cur_name}"
                else:
                    status_msg = "Редактор nano/vi не найден"
            elif key in ("i", "I") and cur_name != "..":
                selected_for_chat = cur_full
                break
    finally:
        _stop_audio(audio_proc)
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        sys.stdout.write("\033[2J\033[H")
        sys.stdout.flush()

    return selected_for_chat
