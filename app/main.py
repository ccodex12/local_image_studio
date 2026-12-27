import uuid
import re
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import db, config
from .llm import chat as llm_chat
from .comfy import generate as comfy_generate, inspect_workflow, ComfyError

app = FastAPI(title="Local Image Studio", version="0.1.0")

CHARACTER_REFS_DIR = Path(__file__).resolve().parent.parent / "data" / "character_refs"
ALLOWED_REFERENCE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_REFERENCE_IMAGE_BYTES = 20 * 1024 * 1024


def _character_reference_folder(character_id: int) -> Path:
    character = db.get_character(character_id)
    if not character:
        raise HTTPException(404, "Character not found")
    # Match the existing folder convention: data/character_refs/<character-name>.
    folder_name = re.sub(r"[^a-z0-9_-]+", "_", character["name"].strip().lower()).strip("_")
    if not folder_name:
        raise HTTPException(400, "Invalid character name for reference folder")
    return CHARACTER_REFS_DIR / folder_name


def _sync_character_reference_folder(character_id: int):
    folder = _character_reference_folder(character_id)
    if not folder.is_dir():
        return
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix.lower() in ALLOWED_REFERENCE_EXTENSIONS:
            relative_path = str(Path("character_refs") / folder.name / path.name)
            db.add_character_reference_image(character_id, relative_path)


def _reference_image_url(character_id: int, filename: str) -> str:
    return f"/character-reference-images/{character_id}/{filename}"

class NewChat(BaseModel):
    title: str = "New chat"
class ChatInput(BaseModel):
    conversation_id: str
    message: str = Field(min_length=1, max_length=12000)
class GenerateInput(BaseModel):
    conversation_id: str
    prompt: str = Field(min_length=1, max_length=12000)
    character: str = Field(default="priya", pattern="^(general|priya|radhika|neha)$")
    negative_prompt: str = ""
    lora_strength: float = Field(default=1.0, ge=0.0, le=2.0)
    seed: int | None = None
    width: int = Field(default=1024, ge=512, le=1536)
    height: int = Field(default=1024, ge=512, le=1536)
    steps: int = Field(default=8, ge=1, le=40)
    cfg: float = Field(default=1.0, ge=0.1, le=20.0)
class MemoryInput(BaseModel):
    category: str = "general"
    subject: str = "general"
    content: str = Field(min_length=1, max_length=1200)
class CharacterInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    profile: str = Field(min_length=1, max_length=5000)

@app.on_event("startup")
def startup():
    db.init_db()
    config.GENERATED_DIR.mkdir(parents=True, exist_ok=True)

@app.get("/api/health")
def health():
    return {"ok": True, "provider": config.LLM_PROVIDER, "comfyui": config.COMFYUI_URL}

@app.get("/api/conversations")
def conversations(): return db.list_conversations()

@app.post("/api/conversations")
def new_conversation(body: NewChat):
    cid = str(uuid.uuid4())
    db.create_conversation(cid, body.title[:80] or "New chat")
    return {"id": cid, "title": body.title}

@app.get("/api/conversations/{cid}")
def conversation(cid: str):
    item = db.get_conversation(cid)
    if not item: raise HTTPException(404, "Conversation not found")
    item["messages"] = db.get_messages(cid)
    return item

@app.delete("/api/conversations/{cid}")
def remove_conversation(cid: str):
    db.delete_conversation(cid)
    return {"ok": True}

@app.post("/api/chat")
def send_chat(body: ChatInput):
    if not db.get_conversation(body.conversation_id): raise HTTPException(404, "Conversation not found")
    db.add_message(body.conversation_id, "user", body.message)
    history = db.recent_messages(body.conversation_id, config.MAX_HISTORY_MESSAGES)
    memories = db.list_memories(config.MAX_MEMORIES_IN_CONTEXT)
    try:
        result, provider = llm_chat(history, memories, [])
    except Exception as exc:
        raise HTTPException(502, str(exc))
    for candidate in result.get("memory_candidates", [])[:4]:
        if isinstance(candidate, dict):
            db.upsert_memory(candidate.get("category", "general"), candidate.get("subject", "general"), candidate.get("content", ""))
    reply = str(result.get("reply", ""))[:12000]
    image_prompt = str(result.get("image_prompt", ""))[:12000] if result.get("image_requested") else ""
    saved = db.add_message(body.conversation_id, "assistant", reply, image_prompt=image_prompt)
    return {"reply": reply, "provider": provider, "image_requested": bool(image_prompt), "image_prompt": image_prompt, "message": saved}

@app.get("/api/memories")
def memories(): return db.list_memories(500)

@app.post("/api/memories")
def save_memory(body: MemoryInput):
    db.upsert_memory(body.category, body.subject, body.content)
    return {"ok": True}

@app.delete("/api/memories/{memory_id}")
def forget_memory(memory_id: int):
    db.delete_memory(memory_id)
    return {"ok": True}

@app.get("/api/characters")
def characters():
    return db.list_characters()


@app.post("/api/characters")
def create_character(body: CharacterInput):
    try:
        return db.create_character(body.name, body.profile)
    except Exception as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/characters/{character_id}")
def get_character(character_id: int):
    item = db.get_character(character_id)
    if not item:
        raise HTTPException(404, "Character not found")
    return item


@app.put("/api/characters/{character_id}")
def update_character(character_id: int, body: CharacterInput):
    try:
        item = db.update_character(
            character_id, body.name, body.profile
        )
    except Exception as exc:
        raise HTTPException(400, str(exc))

    if not item:
        raise HTTPException(404, "Character not found")
    return item


@app.delete("/api/characters/{character_id}")
def remove_character(character_id: int):
    db.delete_character(character_id)
    return {"ok": True}



@app.get("/api/characters/{character_id}/reference-images")
def list_character_reference_images(character_id: int):
    if not db.get_character(character_id):
        raise HTTPException(404, "Character not found")
    _sync_character_reference_folder(character_id)
    items = db.list_character_reference_images(character_id)
    for item in items:
        item["url"] = _reference_image_url(character_id, Path(item["image_path"]).name)
    return items


@app.post("/api/characters/{character_id}/reference-images")
async def upload_character_reference_image(character_id: int, file: UploadFile = File(...)):
    folder = _character_reference_folder(character_id)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_REFERENCE_EXTENSIONS:
        raise HTTPException(400, "Unsupported image type. Use PNG, JPG, JPEG, or WEBP.")
    if file.content_type and not file.content_type.lower().startswith("image/"):
        raise HTTPException(400, "The uploaded file must be an image.")
    data = await file.read(MAX_REFERENCE_IMAGE_BYTES + 1)
    await file.close()
    if not data:
        raise HTTPException(400, "The uploaded image is empty.")
    if len(data) > MAX_REFERENCE_IMAGE_BYTES:
        raise HTTPException(413, "Image is too large. Maximum size is 20 MB.")
    signatures = {
        ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": data.startswith(b"\xff\xd8\xff"),
        ".jpeg": data.startswith(b"\xff\xd8\xff"),
        ".webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
    }
    if not signatures[suffix]:
        raise HTTPException(400, "The file contents do not match the image extension.")
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{suffix}"
    target = folder / filename
    target.write_bytes(data)
    relative_path = str(Path("character_refs") / str(character_id) / filename)
    try:
        item = db.add_character_reference_image(character_id, relative_path)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    if not item:
        target.unlink(missing_ok=True)
        raise HTTPException(404, "Character not found")
    item["url"] = _reference_image_url(character_id, filename)
    return item


@app.delete("/api/characters/{character_id}/reference-images/{reference_id}")
def remove_character_reference_image(character_id: int, reference_id: int):
    item = db.delete_character_reference_image(character_id, reference_id)
    if not item:
        raise HTTPException(404, "Reference image not found")
    (_character_reference_folder(character_id) / Path(item["image_path"]).name).unlink(missing_ok=True)
    return {"ok": True}


@app.get("/character-reference-images/{character_id}/{filename}")
def serve_character_reference_image(character_id: int, filename: str):
    if Path(filename).name != filename:
        raise HTTPException(400, "Invalid filename")
    path = _character_reference_folder(character_id) / filename
    if not path.is_file():
        raise HTTPException(404, "Reference image not found")
    return FileResponse(path)

@app.get("/api/workflow/inspect")
def workflow_inspect(character: str = "priya"): return inspect_workflow(character)

@app.post("/api/generate")
async def generate_image(body: GenerateInput):
    if not db.get_conversation(body.conversation_id): raise HTTPException(404, "Conversation not found")
    try:
        result = await comfy_generate(body.prompt, body.negative_prompt, body.lora_strength, body.seed, body.width, body.height, body.steps, body.cfg, body.character)
    except ComfyError as exc:
        raise HTTPException(502, str(exc))
    db.add_message(body.conversation_id, "assistant", "Image generated.", image_prompt=body.prompt, image_path=result["url"])
    return result

@app.get("/generated/{filename}")
def generated(filename: str):
    # Prevent path traversal: only serve a basename from the generated directory.
    if Path(filename).name != filename: raise HTTPException(400, "Invalid filename")
    path = config.GENERATED_DIR / filename
    if not path.exists(): raise HTTPException(404, "Image not found")
    return FileResponse(path)

app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

@app.get("/")
def index(): return FileResponse(Path(__file__).parent / "static" / "index.html")


