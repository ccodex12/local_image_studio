import json, time, uuid, secrets, asyncio
from pathlib import Path
import httpx
from . import config

class ComfyError(RuntimeError):
    pass

WORKFLOWS = {
    "general": config.ROOT / "workflows" / "z_image_api.json",
    "priya": config.ROOT / "workflows" / "priya_api.json",
}


def _load_workflow(character: str):
    if character not in WORKFLOWS:
        if character in {"radhika", "neha"}:
            raise ComfyError(f"{character.title()} is a placeholder; its LoRA workflow has not been configured yet.")
        raise ComfyError(f"Unknown character selection: {character}")
    path = WORKFLOWS[character]
    if not path.exists():
        raise ComfyError(f"ComfyUI {character} workflow not found: {path}")
    try:
        return path, json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ComfyError(f"Invalid workflow JSON at {path}: {exc}") from exc


def _find_node(workflow, class_types, required_inputs=()):
    for node_id, node in workflow.items():
        if node.get("class_type") in class_types and all(k in node.get("inputs", {}) for k in required_inputs):
            return str(node_id)
    return None


def inspect_workflow(character: str = "priya"):
    try:
        path, workflow = _load_workflow(character)
    except ComfyError as exc:
        return {"loaded": False, "character": character, "message": str(exc)}
    nodes = []
    for node_id, node in workflow.items():
        inputs = node.get("inputs", {})
        if isinstance(inputs, dict) and "text" in inputs:
            nodes.append({"id": str(node_id), "class_type": node.get("class_type"), "preview": str(inputs["text"])[:100]})
    return {
        "loaded": True,
        "character": character,
        "path": str(path),
        "text_nodes": nodes,
        "sampler_nodes": [str(k) for k,v in workflow.items() if v.get("class_type") == "KSampler"],
        "lora_nodes": [str(k) for k,v in workflow.items() if v.get("class_type") in ("LoraLoader", "LoraLoaderModelOnly")],
    }

async def generate(prompt: str, negative_prompt: str = "", lora_strength: float = 1.0,
                   seed: int | None = None, width: int = 1024, height: int = 1024,
                   steps: int = 8, cfg: float = 1.0, character: str = "priya"):
    path, workflow = _load_workflow(character)

    positive_id = _find_node(workflow, {"CLIPTextEncode"}, ("text", "clip"))
    sampler_id = _find_node(workflow, {"KSampler"}, ("seed", "steps", "cfg", "positive", "negative", "latent_image"))
    latent_id = _find_node(workflow, {"EmptySD3LatentImage", "EmptyLatentImage"}, ("width", "height"))
    negative_id = None
    lora_id = None

    # The supplied Priya export has two CLIPTextEncode nodes; identify the negative
    # node by the KSampler connection rather than assuming fixed numeric IDs.
    if sampler_id:
        sampler_inputs = workflow[sampler_id]["inputs"]
        positive_ref = sampler_inputs.get("positive")
        negative_ref = sampler_inputs.get("negative")
        if isinstance(positive_ref, list):
            positive_id = str(positive_ref[0])
        if isinstance(negative_ref, list):
            negative_id = str(negative_ref[0])
    lora_id = _find_node(workflow, {"LoraLoader", "LoraLoaderModelOnly"}, ("strength_model", "model"))

    missing = []
    if not positive_id: missing.append("positive")
    if not negative_id: missing.append("negative")
    if not sampler_id: missing.append("sampler")
    if not latent_id: missing.append("latent")
    if character == "priya" and not lora_id: missing.append("lora")
    if missing:
        raise ComfyError(f"The {character} workflow is missing required nodes: " + ", ".join(missing))

    workflow[positive_id]["inputs"]["text"] = prompt
    if negative_id in workflow and "text" in workflow[negative_id].get("inputs", {}):
        workflow[negative_id]["inputs"]["text"] = negative_prompt or "low quality, bad anatomy, extra digits, missing digits, extra limbs, missing limbs"
    workflow[sampler_id]["inputs"].update({
        "seed": int(seed if seed is not None else secrets.randbelow(2**63)),
        "steps": int(steps), "cfg": float(cfg),
    })
    workflow[latent_id]["inputs"].update({"width": int(width), "height": int(height)})
    if lora_id:
        workflow[lora_id]["inputs"]["strength_model"] = float(lora_strength)

    async with httpx.AsyncClient(timeout=httpx.Timeout(30, read=900)) as client:
        try:
            response = await client.post(config.COMFYUI_URL + "/prompt", json={"prompt": workflow, "client_id": config.COMFYUI_CLIENT_ID})
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise ComfyError(f"Could not submit workflow to ComfyUI at {config.COMFYUI_URL}: {exc}") from exc
        prompt_id = payload.get("prompt_id")
        if not prompt_id:
            raise ComfyError(f"ComfyUI rejected the workflow: {payload}")
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            await asyncio.sleep(2)
            try:
                history_response = await client.get(f"{config.COMFYUI_URL}/history/{prompt_id}")
                history_response.raise_for_status()
                history = history_response.json().get(prompt_id, {})
                status = history.get("status", {})
                if status.get("status_str") == "error":
                    raise ComfyError(f"ComfyUI workflow failed: {status}")
                for output in history.get("outputs", {}).values():
                    for image in output.get("images", []):
                        view = await client.get(config.COMFYUI_URL + "/view", params={"filename": image["filename"], "subfolder": image.get("subfolder", ""), "type": image.get("type", "output")})
                        view.raise_for_status()
                        config.GENERATED_DIR.mkdir(parents=True, exist_ok=True)
                        suffix = Path(image["filename"]).suffix or ".png"
                        filename = f"{uuid.uuid4().hex}{suffix}"
                        (config.GENERATED_DIR / filename).write_bytes(view.content)
                        return {"prompt_id": prompt_id, "filename": filename, "url": f"/generated/{filename}", "seed": workflow[sampler_id]["inputs"]["seed"], "character": character}
                if status.get("completed") and not history.get("outputs"):
                    raise ComfyError("ComfyUI completed without an image. Check the SaveImage node.")
            except ComfyError:
                raise
            except Exception:
                continue
    raise ComfyError("Timed out waiting for ComfyUI. Check its queue and console.")

