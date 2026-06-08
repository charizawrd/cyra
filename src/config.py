"""
Configuration constants for Cyra.
All file paths, model settings, and tuning parameters live here.
"""

import os
import threading

# Global lock to synchronize LLM generation across threads (main terminal vs Ghost Writer)
LLM_LOCK = threading.Lock()

# ── Paths ──────────────────────────────────────────────────────────────────────

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BASE_DIR, "models", "gemma-4-E4B-it-uncensored-Q4_K_M.gguf")
MEMORY_FILE = os.path.join(BASE_DIR, "memory.json")
LIFELOG_FILE = os.path.join(BASE_DIR, "lifelog.json")
PIPER_BIN = os.path.join(BASE_DIR, "voice", "piper.exe")
PIPER_MODEL = os.path.join(BASE_DIR, "voice", "en_US-hfc_female-medium.onnx")
WHISPER_BIN = os.path.join(BASE_DIR, "voice", "whisper-cli.exe")
WHISPER_MODEL = os.path.join(BASE_DIR, "voice", "ggml-base.en.bin")

# ── Model hyperparameters ──────────────────────────────────────────────────────

N_CTX = 8192           # Context window size (tokens)
N_GPU_LAYERS = -1      # -1 = offload all layers to GPU
FLASH_ATTN = False     # Use flash attention for faster inference (disabled due to thread crashes)
N_BATCH = 512          # Prompt processing batch size (higher = faster prefill)
TEMPERATURE = 0.7      # Default sampling temperature
TOP_P = 0.9            # Nucleus sampling threshold
MAX_TOKENS = 1024      # Max tokens per response

# ── Memory auto-extraction ─────────────────────────────────────────────────────

AUTO_EXTRACT_MIN = 4   # Min messages before auto-extracting memory
AUTO_EXTRACT_MAX = 5   # Max messages before auto-extracting memory
