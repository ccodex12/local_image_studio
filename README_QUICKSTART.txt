LOCAL IMAGE STUDIO — GENERAL + PRIYA

1. Back up your existing .env, data/studio.sqlite3, and data/generated folder.
2. Install Python 3.11 (64-bit), start ComfyUI, and confirm http://127.0.0.1:8188 is reachable.
3. For Priya mode, confirm this file exists in ComfyUI's models/loras folder:
   priya_zimage_turbo_v1.safetensors
4. In PowerShell, run: Set-ExecutionPolicy -Scope Process Bypass
5. Run: .\setup.ps1
6. Keep your existing .env and API keys. If configuring Gemini, use GEMINI_MODEL=gemini-3.5-flash-lite.
7. Run: .\run.ps1
8. Open http://127.0.0.1:8000.

The character selector offers General (no LoRA) and Priya. Radhika and Neha are visible placeholders until their LoRAs/workflows are ready.
Priya starts at LoRA strength 1.00. General mode hides/disables LoRA strength. Both modes randomize the seed per render.
Default render settings: 1024x1024, 8 steps, CFG 1.0, res_multistep, simple.
