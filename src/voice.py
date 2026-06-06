"""
Voice I/O module for Cyra.

Provides text-to-speech (TTS) via Piper and speech-to-text (STT) via Whisper.
TTS runs on a background thread with a queue so sentences are spoken as they
stream in from the LLM, not after the full response finishes.
"""

import os
import re
import subprocess
import tempfile
import threading
import queue

from .config import PIPER_BIN, PIPER_MODEL, WHISPER_BIN, WHISPER_MODEL
from .colors import C_RED, C_ORANGE, C_DIM, C_RESET


# Splits text at sentence boundaries for per-sentence TTS streaming
_SENT_RE = re.compile(r'(?<=[.!?])\s+|(?<=[.!?])$')

# Module-level TTS state
_tts_queue = None
_tts_worker = None
_stop_tts = threading.Event()


class VoiceMode:
    """Tracks whether TTS and mic input are currently enabled."""
    tts = False
    mic = False


def clear_tts_queue():
    """Flush all pending TTS items and signal the worker to stop speaking."""
    global _tts_queue
    _stop_tts.set()
    if _tts_queue is not None:
        while not _tts_queue.empty():
            try:
                _tts_queue.get_nowait()
            except:
                break


def reset_tts_stop():
    """Clear the stop signal so TTS can resume for the next generation."""
    _stop_tts.clear()


def clean_for_tts(text):
    """Strip markdown formatting and special characters before sending to TTS."""
    text = re.sub(r'[*_`~\-;:{}\\[\\]()\\\\]', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def strip_ansi(text):
    """Remove ANSI color escape sequences from text."""
    return re.sub(r"\033\[[0-9;]*m", "", text)


def _speak_raw(text):
    """Pipe text through Piper TTS and play the raw PCM audio via sounddevice."""
    try:
        import numpy as np
        import sounddevice as sd
        piper = subprocess.Popen(
            [PIPER_BIN, "--model", PIPER_MODEL, "--output-raw"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        raw, _ = piper.communicate(input=text.encode())
        if raw:
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            sd.play(audio, samplerate=22050)
            sd.wait()
    except ImportError:
        print(f"\n{C_RED}  TTS: run: pip install sounddevice numpy{C_RESET}")
    except Exception as e:
        print(f"\n{C_RED}  TTS error: {e}{C_RESET}")


def _ensure_tts_worker():
    """Lazily start the background TTS worker thread if not already running."""
    global _tts_queue, _tts_worker
    if _tts_queue is None:
        _tts_queue = queue.Queue()
    if _tts_worker is None or not _tts_worker.is_alive():
        def worker():
            while True:
                item = _tts_queue.get()
                if item is None:
                    break
                if not _stop_tts.is_set():
                    _speak_raw(item)
                _tts_queue.task_done()
        _tts_worker = threading.Thread(target=worker, daemon=True)
        _tts_worker.start()


def speak(voice_state, text):
    """Speak a full text string. Used for complete responses (non-streaming)."""
    if not voice_state.tts or not text.strip():
        return
    if not os.path.exists(PIPER_BIN) or not os.path.exists(PIPER_MODEL):
        print(f"{C_RED}  TTS: piper not found at {PIPER_BIN}{C_RESET}")
        return
    _ensure_tts_worker()
    cleaned = clean_for_tts(strip_ansi(text))
    if cleaned:
        _tts_queue.put(cleaned)


def speak_chunk(voice_state, chunk):
    """Speak a sentence chunk. Used during streaming to speak per-sentence."""
    if not voice_state.tts or not chunk.strip():
        return
    if not os.path.exists(PIPER_BIN) or not os.path.exists(PIPER_MODEL):
        return
    _ensure_tts_worker()
    cleaned = clean_for_tts(strip_ansi(chunk))
    if cleaned:
        _tts_queue.put(cleaned)


def listen():
    """Record 5 seconds of audio and transcribe it using Whisper STT."""
    if not os.path.exists(WHISPER_BIN) or not os.path.exists(WHISPER_MODEL):
        print(f"{C_RED}  mic: whisper-cli not found at {WHISPER_BIN}{C_RESET}")
        return None
    try:
        import numpy as np
        import sounddevice as sd
        import soundfile as sf
    except ImportError:
        print(f"{C_RED}  mic: run: pip install sounddevice soundfile numpy{C_RESET}")
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            wav_path = f.name

        print(f"{C_ORANGE}  🎙  listening for 5s... (Ctrl+C to cancel){C_RESET}", flush=True)
        audio = sd.rec(int(5 * 16000), samplerate=16000, channels=1, dtype=np.int16)
        sd.wait()
        sf.write(wav_path, audio, 16000)

        result = subprocess.run(
            [WHISPER_BIN, "-m", WHISPER_MODEL, "-f", wav_path, "--no-timestamps", "-otxt"],
            capture_output=True, text=True
        )
        os.unlink(wav_path)
        txt_path = wav_path + ".txt"
        if os.path.exists(txt_path):
            text = open(txt_path).read().strip()
            os.unlink(txt_path)
            return text if text else None
        lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
        return lines[-1] if lines else None
    except KeyboardInterrupt:
        print(f"{C_DIM}  mic cancelled.{C_RESET}")
        return None
    except Exception as e:
        print(f"{C_RED}  mic error: {e}{C_RESET}")
        return None
