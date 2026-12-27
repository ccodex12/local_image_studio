import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from .config import DB_PATH


def now() -> str:
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with connect() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS conversations (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN ('user','assistant')),
          content TEXT NOT NULL, image_prompt TEXT, image_path TEXT, created_at TEXT NOT NULL,
          FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, id);
        CREATE TABLE IF NOT EXISTS memories (
          id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL,
          subject TEXT NOT NULL DEFAULT '', content TEXT NOT NULL,
          updated_at TEXT NOT NULL, UNIQUE(category, subject)
        );
        CREATE TABLE IF NOT EXISTS characters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        profile TEXT NOT NULL,
        reference_image_path TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS character_reference_images (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          character_id INTEGER NOT NULL,
          image_path TEXT NOT NULL,
          created_at TEXT NOT NULL,
          FOREIGN KEY(character_id) REFERENCES characters(id) ON DELETE CASCADE,
          UNIQUE(character_id, image_path)
        );
        CREATE INDEX IF NOT EXISTS idx_character_reference_images
          ON character_reference_images(character_id, id);
        """)

def create_conversation(cid: str, title: str):
    with connect() as c:
        c.execute("INSERT INTO conversations(id,title,created_at,updated_at) VALUES(?,?,?,?)", (cid,title,now(),now()))

def list_conversations():
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM conversations ORDER BY updated_at DESC")]

def get_conversation(cid: str):
    with connect() as c:
        row = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
        return dict(row) if row else None

def add_message(cid: str, role: str, content: str, image_prompt=None, image_path=None):
    with connect() as c:
        cur = c.execute("INSERT INTO messages(conversation_id,role,content,image_prompt,image_path,created_at) VALUES(?,?,?,?,?,?)",
                        (cid,role,content,image_prompt,image_path,now()))
        c.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now(),cid))
        row = c.execute("SELECT * FROM messages WHERE id=?", (cur.lastrowid,)).fetchone()
        return dict(row)

def get_messages(cid: str, limit=1000):
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY id LIMIT ?", (cid,limit))]

def recent_messages(cid: str, limit: int):
    with connect() as c:
        rows = c.execute("SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?", (cid,limit)).fetchall()
        return [dict(r) for r in reversed(rows)]

def list_memories(limit=100):
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?", (limit,))]

def upsert_memory(category: str, subject: str, content: str):
    category = (category or "general")[:40]
    subject = (subject or "general")[:100]
    content = (content or "").strip()[:1200]
    if not content: return
    with connect() as c:
        c.execute("""INSERT INTO memories(category,subject,content,updated_at) VALUES(?,?,?,?)
        ON CONFLICT(category,subject) DO UPDATE SET content=excluded.content, updated_at=excluded.updated_at""",
        (category,subject,content,now()))

def delete_memory(memory_id: int):
    with connect() as c:
        c.execute("DELETE FROM memories WHERE id=?", (memory_id,))

def delete_conversation(cid: str):
    with connect() as c:
        c.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        c.execute("DELETE FROM conversations WHERE id=?", (cid,))

def create_character(name: str, profile: str):
    name = (name or "").strip()[:100]
    profile = (profile or "").strip()[:5000]

    if not name or not profile:
        raise ValueError("Character name and profile are required.")

    with connect() as c:
        cur = c.execute(
            """INSERT INTO characters
            (name, profile, created_at, updated_at)
            VALUES (?, ?, ?, ?)""",
            (name, profile, now(), now())
        )
        row = c.execute(
            "SELECT * FROM characters WHERE id=?",
            (cur.lastrowid,)
        ).fetchone()
        return dict(row)


def list_characters():
    with connect() as c:
        return [
            dict(r) for r in c.execute(
                "SELECT * FROM characters ORDER BY updated_at DESC"
            )
        ]


def get_character(character_id: int):
    with connect() as c:
        row = c.execute(
            "SELECT * FROM characters WHERE id=?",
            (character_id,)
        ).fetchone()
        return dict(row) if row else None


def update_character(character_id: int, name: str, profile: str):
    name = (name or "").strip()[:100]
    profile = (profile or "").strip()[:5000]

    if not name or not profile:
        raise ValueError("Character name and profile are required.")

    with connect() as c:
        c.execute(
            """UPDATE characters
            SET name=?, profile=?, updated_at=?
            WHERE id=?""",
            (name, profile, now(), character_id)
        )
        row = c.execute(
            "SELECT * FROM characters WHERE id=?",
            (character_id,)
        ).fetchone()
        return dict(row) if row else None


def delete_character(character_id: int):
    with connect() as c:
        c.execute(
            "DELETE FROM characters WHERE id=?",
            (character_id,)
        )

def set_character_reference_image(character_id: int, image_path: str):
    image_path = (image_path or "").strip()

    with connect() as c:
        c.execute(
            """UPDATE characters
            SET reference_image_path=?, updated_at=?
            WHERE id=?""",
            (image_path, now(), character_id)
        )

        row = c.execute(
            "SELECT * FROM characters WHERE id=?",
            (character_id,)
        ).fetchone()

        return dict(row) if row else None

def list_character_reference_images(character_id: int):
    with connect() as c:
        return [dict(r) for r in c.execute(
            """SELECT id, character_id, image_path, created_at
               FROM character_reference_images WHERE character_id=? ORDER BY id""",
            (character_id,)
        )]


def add_character_reference_image(character_id: int, image_path: str):
    image_path = (image_path or "").strip()
    if not image_path:
        raise ValueError("Image path is required.")
    with connect() as c:
        if not c.execute("SELECT id FROM characters WHERE id=?", (character_id,)).fetchone():
            return None
        c.execute(
            """INSERT OR IGNORE INTO character_reference_images
               (character_id, image_path, created_at) VALUES (?, ?, ?)""",
            (character_id, image_path, now())
        )
        row = c.execute(
            """SELECT id, character_id, image_path, created_at
               FROM character_reference_images WHERE character_id=? AND image_path=?""",
            (character_id, image_path)
        ).fetchone()
        c.execute("UPDATE characters SET updated_at=? WHERE id=?", (now(), character_id))
        return dict(row) if row else None


def delete_character_reference_image(character_id: int, reference_id: int):
    with connect() as c:
        row = c.execute(
            """SELECT id, image_path FROM character_reference_images
               WHERE id=? AND character_id=?""",
            (reference_id, character_id)
        ).fetchone()
        if not row:
            return None
        c.execute(
            "DELETE FROM character_reference_images WHERE id=? AND character_id=?",
            (reference_id, character_id)
        )
        c.execute("UPDATE characters SET updated_at=? WHERE id=?", (now(), character_id))
        return dict(row)

