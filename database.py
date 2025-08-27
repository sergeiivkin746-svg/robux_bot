# database.py
import aiosqlite
import time
from typing import Optional, Dict, Any, List
from config import DB_PATH

CREATE_TABLES_SQL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE,
    username TEXT,
    first_name TEXT,
    invited_by INTEGER,
    referrals INTEGER DEFAULT 0,
    balance REAL DEFAULT 0,
    hold_balance REAL DEFAULT 0,
    banned INTEGER DEFAULT 0,
    last_daily INTEGER,
    last_casino INTEGER,
    captcha_next INTEGER,
    op_passed INTEGER DEFAULT 0,
    joined_at INTEGER DEFAULT (strftime('%s','now'))
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    channel_link TEXT,
    source TEXT,      -- 'custom', 'flyer', 'subgram'
    reward REAL DEFAULT 0.30,
    cooldown_days INTEGER DEFAULT 7,
    signature TEXT DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS assigned_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    task_id INTEGER,
    assigned_at INTEGER,
    expires_at INTEGER,
    status TEXT DEFAULT 'pending',  -- pending, completed, skipped
    UNIQUE(user_id, task_id)
);

CREATE TABLE IF NOT EXISTS referrals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    ref_by INTEGER,
    at INTEGER DEFAULT (strftime('%s','now'))
);

CREATE TABLE IF NOT EXISTS withdraws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount REAL,
    method TEXT,
    status TEXT DEFAULT 'pending',  -- pending, processing, done, cancelled
    requested_at INTEGER DEFAULT (strftime('%s','now')),
    details TEXT
);

CREATE TABLE IF NOT EXISTS broadcast_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id INTEGER,
    chat_id INTEGER,
    message_id INTEGER,
    text TEXT,
    buttons TEXT,
    created_at INTEGER DEFAULT (strftime('%s','now')),
    sent INTEGER DEFAULT 0
);
"""

async def init_db():
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.executescript(CREATE_TABLES_SQL)
        await conn.commit()

# User helpers
async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if not row:
            return None
        return dict(row)

async def create_user(user_id: int, username: str, first_name: str, invited_by: Optional[int] = None):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, invited_by) VALUES (?, ?, ?, ?)",
            (user_id, username or "", first_name or "", invited_by)
        )
        if invited_by:
            # give ref bonus to inviter
            cur = await conn.execute("SELECT user_id FROM users WHERE user_id=?", (invited_by,))
            if await cur.fetchone():
                await conn.execute("UPDATE users SET balance = balance + ?, referrals = referrals + 1 WHERE user_id=?", (REF_BONUS, invited_by))
                await conn.execute("INSERT INTO referrals (user_id, ref_by) VALUES (?, ?)", (user_id, invited_by))
        await conn.commit()

async def ensure_user(payload_user) -> Dict[str, Any]:
    """
    payload_user: types.User or dict-like with id, username, first_name
    """
    uid = payload_user.id if hasattr(payload_user, "id") else int(payload_user["id"])
    username = getattr(payload_user, "username", "") or (payload_user.get("username") if isinstance(payload_user, dict) else "")
    first = getattr(payload_user, "first_name", "") or (payload_user.get("first_name") if isinstance(payload_user, dict) else "")
    u = await get_user(uid)
    if not u:
        await create_user(uid, username, first)
        u = await get_user(uid)
    return u
# Balance helpers
async def add_balance(user_id: int, amount: float):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
        await conn.commit()

async def change_balance(user_id: int, amount: float):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
        await conn.commit()

async def set_hold(user_id: int, amount: float):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "UPDATE users SET balance = balance - ?, hold_balance = hold_balance + ? WHERE user_id=?",
            (amount, amount, user_id)
        )
        await conn.commit()

async def release_hold(user_id: int, amount: float):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("UPDATE users SET balance = balance + ?, hold_balance = hold_balance - ? WHERE user_id=?", (amount, amount, user_id))
        await conn.commit()

# Tasks / assigned_tasks helpers
async def insert_task_if_not_exists(title: str, link: str, source: str, reward: float=0.3, signature: Optional[str]=None) -> int:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT id FROM tasks WHERE channel_link=? AND source=?", (link, source))
        row = await cur.fetchone()
        if row:
            return int(row["id"])
        await conn.execute("INSERT INTO tasks (title, channel_link, source, reward, signature) VALUES (?, ?, ?, ?, ?)",
                           (title, link, source, reward, signature))
        await conn.commit()
        cur2 = await conn.execute("SELECT last_insert_rowid() as id")
        r = await cur2.fetchone()
        return int(r[0]) if r else 0

async def assign_task(user_id: int, task_id: int, timeout_seconds: int):
    now_ts = int(time.time())
    expires = now_ts + timeout_seconds
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            "INSERT OR REPLACE INTO assigned_tasks (user_id, task_id, assigned_at, expires_at, status) VALUES (?, ?, ?, ?, ?)",
            (user_id, task_id, now_ts, expires, "pending")
        )
        await conn.commit()
        cur = await conn.execute("SELECT * FROM assigned_tasks WHERE user_id=? AND task_id=?", (user_id, task_id))
        row = await cur.fetchone()
        return dict(row) if row else None

async def complete_assigned(assigned_id: int, user_id: int, reward: float):
    now_ts = int(time.time())
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("UPDATE assigned_tasks SET status='completed', assigned_at=? WHERE id=?", (now_ts, assigned_id))
        await conn.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (reward, user_id))
        await conn.commit()

async def skip_assigned(user_id: int, task_id: int, skip_seconds: int):
    now_ts = int(time.time())
    skip_until = now_ts + skip_seconds
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("INSERT OR REPLACE INTO assigned_tasks (user_id, task_id, assigned_at, expires_at, status) VALUES (?, ?, ?, ?, ?)",
                           (user_id, task_id, now_ts, skip_until, "skipped"))
        await conn.commit()

# Withdraws
async def create_withdraw(user_id: int, amount: float, method: str, details: str):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("INSERT INTO withdraws (user_id, amount, method, status, details) VALUES (?, ?, ?, ?, ?)",
                           (user_id, amount, method, "pending", details))
        await conn.commit()
        cur = await conn.execute("SELECT last_insert_rowid() as id")
        r = await cur.fetchone()
        return int(r[0]) if r else None
async def list_pending_withdraws() -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM withdraws WHERE status='pending' ORDER BY requested_at DESC")
        rows = await cur.fetchall()
        return [dict(r) for r in rows]
async def set_withdraw_status(wid: int, status: str):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("UPDATE withdraws SET status=? WHERE id=?", (status, wid))
        await conn.commit()