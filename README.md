# Local Image Studio — General + Priya

This update supports two working generation modes and reserves UI placeholders for two future character LoRAs.

## Modes
- **General**: uses `workflows/z_image_api.json`; no character LoRA is loaded. The workflow has a real negative-prompt encoder.
- **Priya**: uses `workflows/priya_api.json`; applies `priya_zimage_turbo_v1.safetensors` through `LoraLoaderModelOnly`.
- **Radhika / Neha**: visible but disabled placeholders. Their workflows and LoRA files are not configured yet; selecting them through the API returns a clear not-configured error.

The workflow is selected by the `character` field in `POST /api/generate`. `WORKFLOW_FILE` is retained in `.env.example` for compatibility but is no longer used to choose between General and Priya.

## Priya defaults
- LoRA: `priya_zimage_turbo_v1.safetensors`
- LoRA strength: 1.0
- 1024 × 1024, 8 steps, CFG 1.0
- `res_multistep` sampler, `simple` scheduler
- Fresh random seed for every request unless a seed is explicitly supplied

## General defaults
- Same Z-Image Turbo BF16 base model, Qwen CLIP and AE VAE
- No LoRA loader in the workflow
- Negative prompt is connected to a dedicated `CLIPTextEncode` node
- 1024 × 1024, 8 steps, CFG 1.0, random seed

## Setup
1. Back up your existing project, `.env`, `data/studio.sqlite3`, and `data/generated`.
2. Ensure ComfyUI is running at `http://127.0.0.1:8188`.
3. Ensure the Priya LoRA exists at `ComfyUI/models/loras/priya_zimage_turbo_v1.safetensors`.
4. Keep your existing `.env` and API keys. No new API keys are required for this workflow change.
5. Restart the FastAPI app with `.\run.ps1` (PowerShell execution-policy instructions are in the quickstart).

## API
`POST /api/generate` accepts `character` (`general` or `priya`), `conversation_id`, `prompt`, optional `negative_prompt`, `lora_strength`, `seed`, `width`, `height`, `steps`, and `cfg`.

Example:
```json
{"conversation_id":"...","character":"general","prompt":"a quiet mountain lake at sunrise"}
```

For Priya, set `character` to `priya`. Omit `seed` or set it to null for a fresh random seed.

## Notes
- Radhika and Neha are intentionally placeholders; no guessed filenames or workflow node IDs are included.
- The app continues to wait synchronously for ComfyUI to finish. Background job tracking is a later enhancement.
- The app does not overwrite your local SQLite database or generated-image folder when updating.
