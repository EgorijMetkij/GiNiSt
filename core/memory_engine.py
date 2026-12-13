#!/usr/bin/env python3
import os
import re
import sys
import json
import time
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.env_detector import detect_environment
# --- GINIST CONTEXT COMPACTION ENGINE V1 ---
import sqlite3 as _cc_sqlite3
import time as _cc_time
import re as _cc_re

def _ginist_compact_context_v1(db_path=None, keep_recent=6, threshold=14):
    try:
        if not db_path:
            db_path = os.path.expanduser("~/.ginist_state/memory.db")
        if not os.path.exists(db_path):
            return False
        conn = _cc_sqlite3.connect(db_path, timeout=5.0)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cur.fetchall()]
        cur.execute(
            "CREATE TABLE IF NOT EXISTS ginist_facts ("
            "key TEXT PRIMARY KEY, value TEXT, updated_at REAL)"
        )
        target_table = None
        for cand in ("messages", "history", "chat_history", "dialog", "conversations"):
            if cand in tables:
                target_table = cand
                break
        if not target_table:
            conn.close()
            return False
        cur.execute(f"PRAGMA table_info({target_table})")
        cols = [r[1] for r in cur.fetchall()]
        id_col = "id" if "id" in cols else ("rowid" if "rowid" in cols else None)
        role_col = next((c for c in ("role", "sender", "author", "type") if c in cols), None)
        text_col = next((c for c in ("content", "text", "message", "body") if c in cols), None)
        if not text_col:
            conn.close()
            return False
        order_expr = f"ORDER BY {id_col} ASC" if id_col else "ORDER BY rowid ASC"
        sel_id = id_col if id_col else "rowid"
        sel_role = role_col if role_col else "'msg'"
        cur.execute(f"SELECT {sel_id}, {sel_role}, {text_col} FROM {target_table} {order_expr}")
        rows = cur.fetchall()
        if len(rows) <= threshold:
            conn.close()
            return False
        to_compact = rows[:-keep_recent]
        ids_to_del = [r[0] for r in to_compact]
        cur.execute("SELECT value FROM ginist_facts WHERE key = 'session_compacted_summary'")
        prev_row = cur.fetchone()
        prev_summary = prev_row[0].strip() if (prev_row and prev_row[0]) else ""
        snippets = []
        for _, r_role, r_txt in to_compact:
            if not r_txt:
                continue
            clean = _cc_re.sub(r"\s+", " ", str(r_txt)).strip()
            if not clean:
                continue
            if len(clean) > 140:
                clean = clean[:137] + "..."
            prefix = "U" if str(r_role).lower() in ("user", "human", "вы") else "A"
            snippets.append(f"{prefix}: {clean}")
        batch_summary = " | ".join(snippets[-12:])
        combined = (prev_summary + " || " + batch_summary).strip(" |") if prev_summary else batch_summary
        if len(combined) > 1800:
            combined = "..." + combined[-1797:]
        cur.execute(
            "INSERT OR REPLACE INTO ginist_facts (key, value, updated_at) VALUES (?, ?, ?)",
            ("session_compacted_summary", combined, _cc_time.time())
        )
        placeholders = ",".join("?" for _ in ids_to_del)
        cur.execute(f"DELETE FROM {target_table} WHERE {sel_id} IN ({placeholders})", ids_to_del)
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False

def _ginist_get_compacted_summary_v1(db_path=None):
    try:
        if not db_path:
            db_path = os.path.expanduser("~/.ginist_state/memory.db")
        if not os.path.exists(db_path):
            return ""
        conn = _cc_sqlite3.connect(db_path, timeout=3.0)
        cur = conn.cursor()
        cur.execute("SELECT value FROM ginist_facts WHERE key = 'session_compacted_summary'")
        row = cur.fetchone()
        conn.close()
        return row[0].strip() if (row and row[0]) else ""
    except Exception:
        return ""
# --- END GINIST CONTEXT COMPACTION ENGINE V1 ---


STATE_DIR = os.path.expanduser("~/.ginist_state")
DB_PATH = os.path.join(STATE_DIR, "memory.db")


class MemoryEngine:
    SCHEMA_VERSION = 1

    def __init__(self, db_path: str = DB_PATH):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self.env = detect_environment()
        self._init_and_migrate()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_and_migrate(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            cur = conn.execute("SELECT value FROM schema_meta WHERE key = 'version'").fetchone()
            ver = int(cur["value"]) if cur else 0

            if ver < 1:
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS core_facts (
                        fact_key TEXT PRIMARY KEY,
                        fact_value TEXT NOT NULL,
                        category TEXT DEFAULT 'general',
                        updated_at REAL NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS sessions (
                        session_id TEXT PRIMARY KEY,
                        env_type TEXT NOT NULL,
                        started_at REAL NOT NULL,
                        ended_at REAL,
                        summary TEXT DEFAULT '',
                        turns_count INTEGER DEFAULT 0
                    );

                    CREATE TABLE IF NOT EXISTS interactions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        ts REAL NOT NULL,
                        user_text TEXT NOT NULL,
                        bot_text TEXT NOT NULL,
                        tags TEXT DEFAULT '',
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_interactions_ts ON interactions(ts DESC);
                """)
                conn.execute(
                    "INSERT OR REPLACE INTO schema_meta (key, value) VALUES ('version', ?)",
                    (str(self.SCHEMA_VERSION),)
                )

    def start_session(self, session_id: str = None) -> str:
        sid = session_id or f"sess_{int(time.time())}_{os.getpid()}"
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO sessions (session_id, env_type, started_at) VALUES (?, ?, ?)",
                (sid, self.env.get("env_type", "unknown"), time.time())
            )
        return sid

    def remember_fact(self, key: str, value: str, category: str = "general") -> dict:
        clean_key = re.sub(r"[^a-zA-Z0-9_а-яА-ЯёЁ-]", "_", key.strip().lower())[:64]
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO core_facts (fact_key, fact_value, category, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(fact_key) DO UPDATE SET
                    fact_value = excluded.fact_value,
                    category = excluded.category,
                    updated_at = excluded.updated_at
            """, (clean_key, value.strip(), category, time.time()))
        return {"ok": True, "key": clean_key, "value": value.strip(), "category": category}

    def get_core_facts(self, limit: int = 30) -> list:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT fact_key, fact_value, category, updated_at FROM core_facts ORDER BY updated_at DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def _extract_auto_facts(self, session_id: str, user_text: str, bot_text: str):
        low = user_text.strip().lower()
        m = re.match(r"^(?:запомни|запиши в память|/remember)[:\s,]+(.+)$", user_text.strip(), flags=re.IGNORECASE)
        if m:
            fact = m.group(1).strip()
            self.remember_fact(f"user_note_{int(time.time()) % 100000}", fact, category="user_explicit")

        if "вызов" in low or "позывной" in low or "обращайся ко мне" in low:
            self.remember_fact("user_preference_callsign", user_text.strip(), category="identity")

    def log_turn(self, session_id: str, user_text: str, bot_text: str, tags: str = "") -> int:
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO interactions (session_id, ts, user_text, bot_text, tags) VALUES (?, ?, ?, ?, ?)",
                (session_id, now, user_text, bot_text, tags)
            )
            conn.execute(
                "UPDATE sessions SET turns_count = turns_count + 1, ended_at = ? WHERE session_id = ?",
                (now, session_id)
            )
            turn_id = cur.lastrowid
        self._extract_auto_facts(session_id, user_text, bot_text)
        return turn_id

    def finalize_session(self, session_id: str) -> dict:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_text, bot_text FROM interactions WHERE session_id = ? ORDER BY id ASC",
                (session_id,)
            ).fetchall()
            if not rows:
                return {"ok": True, "session_id": session_id, "summary": "empty"}

            topics = []
            for r in rows:
                snippet = re.sub(r"\s+", " ", r["user_text"]).strip()[:70]
                if snippet:
                    topics.append(snippet)
            summary = f"[{self.env.get('env_type')}] Реплик: {len(rows)} | Темы: " + "; ".join(topics[:5])
            conn.execute(
                "UPDATE sessions SET ended_at = ?, summary = ? WHERE session_id = ?",
                (time.time(), summary, session_id)
            )
        return {"ok": True, "session_id": session_id, "turns": len(rows), "summary": summary}

    def search_relevant(self, query: str, limit: int = 4) -> list:
        words = [w.lower() for w in re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]{4,}", query)]
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, session_id, ts, user_text, bot_text FROM interactions ORDER BY id DESC LIMIT 120"
            ).fetchall()
        if not words:
            return [dict(r) for r in rows[:limit]]

        scored = []
        for r in rows:
            blob = (r["user_text"] + " " + r["bot_text"]).lower()
            score = sum(1 for w in words if w in blob)
            if score > 0:
                scored.append((score, r["id"], dict(r)))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [item[2] for item in scored[:limit]]

    def build_context_prompt(self, query: str) -> str:
        facts = self.get_core_facts(limit=15)
        rel = self.search_relevant(query, limit=3)
        parts = []
        if facts:
            f_lines = [f"- [{f['category']}] {f['fact_key']}: {f['fact_value']}" for f in facts]
            parts.append("БАЗОВЫЕ ФАКТЫ ПАМЯТИ (GiNiSt):\n" + "\n".join(f_lines))
        if rel:
            r_lines = [f"- Вопрос: {r['user_text'][:120]} -> Ответ: {r['bot_text'][:180]}" for r in rel]
            parts.append("РЕЛЕВАНТНЫЙ ОПЫТ ПРОШЛЫХ СЕССИЙ:\n" + "\n".join(r_lines))
        return "\n\n".join(parts)

    def stats(self) -> dict:
        with self._connect() as conn:
            f_cnt = conn.execute("SELECT COUNT(*) AS c FROM core_facts").fetchone()["c"]
            s_cnt = conn.execute("SELECT COUNT(*) AS c FROM sessions").fetchone()["c"]
            i_cnt = conn.execute("SELECT COUNT(*) AS c FROM interactions").fetchone()["c"]
        size_kb = round(os.path.getsize(self.db_path) / 1024, 2) if os.path.exists(self.db_path) else 0.0
        return {
            "db_path": self.db_path,
            "isolated_from_git": True,
            "schema_version": self.SCHEMA_VERSION,
            "core_facts": f_cnt,
            "sessions": s_cnt,
            "interactions": i_cnt,
            "db_size_kb": size_kb,
        }

import sqlite3 as _sqlite3
import re as _re

def _mem_get_conn(self):
    for attr in ("conn", "_conn", "db", "connection"):
        c = getattr(self, attr, None)
        if c is not None and hasattr(c, "cursor"):
            return c
    db_p = getattr(self, "db_path", None) or os.path.expanduser("~/.ginist_state/memory.db")
    os.makedirs(os.path.dirname(db_p), exist_ok=True)
    c = _sqlite3.connect(db_p, check_same_thread=False)
    self._conn = c
    return c

def _mem_ensure_facts_table(cur):
    cur.execute("CREATE TABLE IF NOT EXISTS ginist_facts (k TEXT PRIMARY KEY, v TEXT, updated_at TEXT)")

def _mem_seed_ginist_context(self):
    defaults = {
        "project_name": "GiNiSt (Git + Nix + Strata) — самособираемый мультиплатформенный ИИ-оркестратор",
        "repo_layout": "Репозиторий ~/ginist: bin/sys (супервизор: run, build, verify, rollback, branch, commit, log, bisect), system.nix, flake.nix, core/agent.py, core/voice_ui.py, core/env_detector.py, core/memory_engine.py, services/vpn_manager.py, services/web_server.py, skills/fs_bridge.py, skills/net_autonomy.py, skills/device_control.py",
        "memory_isolation": "База памяти SQLite хранится изолированно в ~/.ginist_state/memory.db вне дерева Git, поэтому sys rollback и sys bisect не стирают историю сессий и факты",
        "host_device": "Основной узел: Android (Termux, aarch64, Xiaomi 17 Ultra, режим userland_api_adb), локальный Whisper + Silero TTS (eugene) + sing-box VPN",
        "exec_capability": "Агент умеет выполнять команды в оболочке через тег [EXEC: команда], управлять файлами в /storage/emulated/0 и управлять версиями через bin/sys",
    }
    c = _mem_get_conn(self)
    cur = c.cursor()
    _mem_ensure_facts_table(cur)
    for k, v in defaults.items():
        cur.execute(
            "INSERT INTO ginist_facts(k, v, updated_at) VALUES(?, ?, datetime('now')) "
            "ON CONFLICT(k) DO NOTHING",
            (k, v),
        )
    c.commit()

def _mem_set_fact(self, key: str, value: str):
    c = _mem_get_conn(self)
    cur = c.cursor()
    _mem_ensure_facts_table(cur)
    cur.execute(
        "INSERT INTO ginist_facts(k, v, updated_at) VALUES(?, ?, datetime('now')) "
        "ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated_at=datetime('now')",
        (key, value),
    )
    c.commit()

def _mem_get_all_facts(self) -> list:
    c = _mem_get_conn(self)
    cur = c.cursor()
    _mem_ensure_facts_table(cur)
    cur.execute("SELECT k, v FROM ginist_facts ORDER BY updated_at DESC")
    rows = list(cur.fetchall())
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='core_facts'")
    if cur.fetchone():
        cur.execute("SELECT * FROM core_facts")
        for r in cur.fetchall():
            if len(r) >= 2:
                rows.append((str(r[0]), str(r[1])))
    return rows

def _mem_search_past_context(self, query: str, limit: int = 5) -> list:
    words = [w.lower() for w in _re.findall(r"[\wа-яА-ЯёЁ]{3,}", query)]
    c = _mem_get_conn(self)
    cur = c.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='interactions'")
    if not cur.fetchone():
        return []
    cur.execute("PRAGMA table_info(interactions)")
    cols = [r[1] for r in cur.fetchall()]
    if len(cols) < 2:
        return []
    id_col = "id" if "id" in cols else "rowid"
    u_col = "user_text" if "user_text" in cols else ("user_msg" if "user_msg" in cols else cols[min(1, len(cols)-1)])
    a_col = "assistant_text" if "assistant_text" in cols else ("assistant_msg" if "assistant_msg" in cols else cols[min(2, len(cols)-1)])
    t_col = "ts" if "ts" in cols else ("created_at" if "created_at" in cols else cols[-1])
    results = []
    seen = set()
    for w in words[:6]:
        like = f"%{w}%"
        cur.execute(
            f"SELECT {id_col}, {u_col}, {a_col}, {t_col} FROM interactions "
            f"WHERE lower({u_col}) LIKE ? OR lower({a_col}) LIKE ? "
            f"ORDER BY {id_col} DESC LIMIT ?",
            (like, like, limit),
        )
        for row in cur.fetchall():
            if row[0] not in seen:
                seen.add(row[0])
                results.append(row)
            if len(results) >= limit:
                break
        if len(results) >= limit:
            break
    if not results:
        cur.execute(f"SELECT {id_col}, {u_col}, {a_col}, {t_col} FROM interactions ORDER BY {id_col} DESC LIMIT 3")
        results = cur.fetchall()
    return results

def _mem_get_recent_sessions(self, limit: int = 3) -> list:
    c = _mem_get_conn(self)
    cur = c.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='sessions'")
    if not cur.fetchone():
        return []
    cur.execute("PRAGMA table_info(sessions)")
    cols = [r[1] for r in cur.fetchall()]
    if "summary" not in cols:
        return []
    id_col = "id" if "id" in cols else ("session_id" if "session_id" in cols else "rowid")
    env_col = "env_type" if "env_type" in cols else ("platform" if "platform" in cols else "'termux'")
    st_col = "started_at" if "started_at" in cols else ("created_at" if "created_at" in cols else "'recent'")
    cur.execute(
        f"SELECT {id_col}, {env_col}, {st_col}, summary FROM sessions "
        f"WHERE summary IS NOT NULL AND summary != '' ORDER BY {id_col} DESC LIMIT ?",
        (limit,),
    )
    return cur.fetchall()

def _mem_build_context_prompt(self, query: str) -> str:
    self.seed_ginist_context()
    blocks = []
    facts = self.get_all_facts()
    if facts:
        f_lines = [f"- [{k}]: {v}" for k, v in facts[:15]]
        blocks.append("ПОСТОЯННЫЕ ФАКТЫ ИЗ БД ПАМЯТИ:\n" + "\n".join(f_lines))
    sess = self.get_recent_sessions(limit=3)
    if sess:
        s_lines = [f"- Сессия #{s[0]} ({s[1]}, {s[2]}): {str(s[3])[:220]}" for s in sess]
        blocks.append("ИТОГИ ПРОШЛЫХ СЕССИЙ:\n" + "\n".join(s_lines))
    past = self.search_past_context(query, limit=4)
    if past:
        p_lines = [f"- [{p[3]}] Пользователь: {str(p[1])[:140]} | Ответ: {str(p[2])[:180]}" for p in past]
        blocks.append("РЕЛЕВАНТНЫЙ ОПЫТ ИЗ ПРОШЛЫХ ДИАЛОГОВ:\n" + "\n".join(p_lines))
    return "\n\n".join(blocks)

MemoryEngine.seed_ginist_context = _mem_seed_ginist_context
MemoryEngine.set_fact = _mem_set_fact
MemoryEngine.get_all_facts = _mem_get_all_facts
MemoryEngine.search_past_context = _mem_search_past_context
MemoryEngine.get_recent_sessions = _mem_get_recent_sessions
MemoryEngine.build_context_prompt = _mem_build_context_prompt
