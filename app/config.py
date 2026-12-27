from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()

DB_PATH = (ROOT / env("DATABASE_PATH", "data/studio.sqlite3")).resolve()
GENERATED_DIR = (ROOT / env("GENERATED_DIR", "data/generated")).resolve()
WORKFLOW_FILE = (ROOT / env("WORKFLOW_FILE", "workflows/priya_api.json")).resolve()
LLM_PROVIDER = env("LLM_PROVIDER", "openai").lower()
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.5-flash-lite")
OPENAI_MODEL = env("OPENAI_MODEL", "gpt-6-luna")
COMFYUI_URL = env("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
COMFYUI_CLIENT_ID = env("COMFYUI_CLIENT_ID", "local-image-studio")
MAX_HISTORY_MESSAGES = int(env("MAX_HISTORY_MESSAGES", "24"))
MAX_MEMORIES_IN_CONTEXT = int(env("MAX_MEMORIES_IN_CONTEXT", "30"))
