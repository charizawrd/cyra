# Cyra

A modular, local Gemma-4 CLI personal assistant with persistent memory, voice I/O, built-in tools, and a system-wide ghost writer. GPU-accelerated. No cloud. Your data stays yours.

### what makes it different

- **modular architecture** — clean separation of concerns across `src/` modules
- **persistent memory** — learns facts about you across sessions
- **life logging** — auto-extracts events from conversation, timestamped and searchable
- **15+ built-in tools** — web search, weather, wikipedia, music + lyrics lookup, calculator, media control, system stats, URL reader, file management
- **ghost writer** — global hotkey (Ctrl+Shift+G) writes into any app: Discord, browser, Word, etc.
- **sentence-streaming TTS** — speaks as it generates, not after full response
- **local voice** — piper TTS + whisper STT, fully offline
- **rich markdown output** — formatted responses with live-updating display
- **thought visibility** — watch the model's reasoning process in real-time
- **clean codebase** — production-ready project structure

---

## setup checklist

### core
- [x] Python 3.10+
- [x] llama-cpp-python with CUDA
  ```powershell
  $env:CMAKE_ARGS="-DGGML_CUDA=on"
  pip install llama-cpp-python --force-reinstall --no-cache-dir
  ```
- [x] other deps
  ```powershell
  pip install -r requirements.txt
  ```
- [x] model downloaded → `models/gemma-4-E4B-it-uncensored-Q4_K_M.gguf`
- [x] mmproj downloaded → `models/mmproj-gemma-4-E4B-it-BF16.gguf`

### voice — TTS (piper)
- [x] piper.exe + DLLs extracted into `voice/`
- [x] voice model downloaded into `voice/`
  ```powershell
  # run from inside voice\ folder
  Invoke-WebRequest -Uri "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx" -OutFile "en_US-hfc_female-medium.onnx"
  Invoke-WebRequest -Uri "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx.json" -OutFile "en_US-hfc_female-medium.onnx.json"
  ```
- [ ] if using a different piper model, update `PIPER_MODEL` path in `src/config.py`
- [ ] test TTS works (run cyra, type `;tts`, send a message)

### voice — mic (whisper.cpp)
- [ ] download whisper-cli.exe (prebuilt windows x64)
      → https://github.com/ggerganov/whisper.cpp/releases/latest
      → look for `whisper-bin-x64.zip`, extract `whisper-cli.exe` into `voice\`
- [ ] download whisper model into `voice\`
  ```powershell
  Invoke-WebRequest -Uri "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin" -OutFile "ggml-base.en.bin"
  ```
- [ ] test mic works (run cyra, type `;mic`, speak)

### media control (Windows SMTC + volume)
- [ ] for media playback info & control:
  ```powershell
  pip install winrt
  ```
- [ ] for volume control (optional, more reliable):
  ```powershell
  pip install pycaw comtypes
  ```
  OR download nircmd.exe and add to `voice\` folder for direct volume control
  - [ ] test with `get_media` and `set_volume 50`

---

## folder structure

```
Cyra/
├── cyra.py                   ← entry point
├── requirements.txt
├── memory.json               ← auto-created, persistent facts
├── lifelog.json              ← auto-created, timestamped life events
├── home/                     ← sandboxed file storage for Cyra
├── src/
│   ├── __init__.py
│   ├── config.py             ← paths, model config, constants
│   ├── colors.py             ← ANSI color codes
│   ├── tools.py              ← function calling (15+ tools)
│   ├── windows_media.py      ← Windows SMTC media & volume control
│   ├── memory.py             ← memory extraction & persistence
│   ├── lifelog.py            ← life event logging
│   ├── voice.py              ← TTS (piper) & STT (whisper)
│   ├── model.py              ← LLM inference & chat loop
│   ├── ghost_writer.py       ← global hotkey ghost writer
│   └── commands.py           ← CLI command handlers
├── models/
│   ├── gemma-4-E4B-it-Q6_K.gguf
│   └── mmproj-gemma-4-E4B-it-BF16.gguf
└── voice/
    ├── piper.exe
    ├── piper_phonemize.dll
    ├── onnxruntime.dll
    ├── onnxruntime_providers_shared.dll
    ├── espeak-ng.dll
    ├── libtashkeel_model.ort
    ├── espeak-ng-data/
    ├── en_US-hfc_female-medium.onnx      ← or your chosen voice
    ├── en_US-hfc_female-medium.onnx.json
    ├── whisper-cli.exe                   ← after setup
    └── ggml-base.en.bin                  ← after setup
```

### module overview

| Module | Purpose |
|--------|---------|
| `config.py` | Paths to models, voice binaries, data files + model hyperparameters |
| `colors.py` | ANSI color constants for terminal output |
| `tools.py` | Function calling (15+ tools: search, weather, music + lyrics, calc, media, files, etc.) |
| `windows_media.py` | Windows SMTC media info/control + pycaw/nircmd volume control |
| `memory.py` | Memory extraction prompts, load/save facts, system prompt building |
| `lifelog.py` | Life event extraction, auto-logging, log display |
| `voice.py` | TTS streaming via piper, STT via whisper, VoiceMode state |
| `model.py` | Model loading, token counting, chat loop with rich markdown rendering |
| `ghost_writer.py` | Global hotkey (Ctrl+Shift+G) ghost writer — writes into any app |
| `commands.py` | CLI command handlers (`;help`, `;memory`, `;tts`, `;ghost`, `;thoughts`, etc.) |
| `cyra.py` | Main entry point, I/O loop, command routing |

---

## run

```powershell
python cyra.py
```

The script will:
1. Load the Gemma-4 model (CPU→GPU offload via CUDA)
2. Load persistent memory and life log
3. Start the interactive chat loop

---

## CLI commands

| command | action |
|---|---|
| `;help` | show help + current voice/ghost mode status |
| `;clear` | clear chat history (keeps memory + log) |
| `;reset` | reload model, clear history |
| `;save` | force extract memory + lifelog now |
| `;memory` | show all remembered facts |
| `;forget <n>` | delete memory fact by number |
| `;log` | show full life log |
| `;log <n>` | show last n log entries |
| `;logdel <n>` | delete log entry by number |
| `;thoughts` | toggle thought process visibility |
| `;tts` | toggle TTS output (type in, hear out) |
| `;tstop` | stop TTS playback immediately |
| `;ghost` | toggle ghost writer (enabled by default) |
| `;mic` | toggle mic input (speak in, read out) |
| `;voice` | toggle full voice mode (speak in, hear out) |
| `;temp <n>` | set temperature 0.0–2.0 (default 0.7) |
| `;ctx` | show context token usage |
| `;devmode` | toggle generation stats (tokens/sec, duration, etc.) |
| `;tools` | list available function call tools |
| `;exit` | quit |

---

## built-in tools (function calling)

Cyra can use these tools during conversation — they're called automatically when relevant:

| tool | description | examples |
|---|---|---|
| `web_search` | search the web (DDG instant answers + HTML scrape) | "Who won the last world cup?" "Latest news on..." |
| `get_time` | current date/time, optional timezone | "What time is it?" "Current time in Tokyo?" |
| `get_weather` | live weather via wttr.in (free, no API key) | "Weather in London" "Is it sunny today?" |
| `wiki_search` | wikipedia summary | "Who is Marie Curie?" "Tell me about Python" |
| `music_search` | song/album info + lyrics via iTunes, MusicBrainz & lrclib | "When did Blinding Lights come out?" "Lyrics for APT" |
| `calc` | safe math evaluator (sqrt, sin, log, ** etc) | "What's 2^10?" "sqrt(144) + 50" |
| `get_media` | get current media playback info (Spotify, VLC, etc) | "What's playing?" "Show current track" |
| `control_media` | control playback (play/pause/next/prev) | "Play music" "Next track" "Pause" |
| `set_volume` | set system volume (0-100%) | "Volume to 50" "Turn it up to 80" |
| `get_volume` | get current system volume level | "How loud is it?" "Current volume?" |
| `get_system_stats` | CPU, RAM, disk, battery info | "How's my CPU?" "Battery level?" |
| `read_url` | fetch & read webpage content (via Jina reader) | "Read this article: https://..." |
| `list_home` | list files in Cyra's home directory | "What files do you have?" |
| `read_file` | read a file from home directory | "Read my notes.txt" |
| `write_file` | write/overwrite a file in home directory | "Save that code to script.py" |

---

## features implemented

### core
- [x] **modular architecture** — clean separation of concerns, extensible
- [x] gemma-4 local inference via llama-cpp-python
- [x] CUDA GPU offload (RTX 3050, 4GB VRAM+)
- [x] 32k context window
- [x] streaming text output with **rich markdown rendering**
- [x] **thought process visibility** — watch model reasoning with `;thoughts` toggle

### memory & logging
- [x] persistent memory (auto every 4–5 msgs + `;save`)
- [x] auto life logging (extracts events silently, timestamped)

### tools (15+)
- [x] `get_time` / `get_weather` / `wiki_search` / `calc`
- [x] `web_search` — DuckDuckGo instant answers + HTML scrape + Wikipedia fallback
- [x] `music_search` — song/album lookup via iTunes Search API + MusicBrainz + **lyrics via lrclib.net**
- [x] **Windows media control** — `get_media`, `control_media`, `set_volume`, `get_volume`
- [x] `get_system_stats` — CPU, RAM, disk, battery via psutil
- [x] `read_url` — fetch webpage content via Jina reader API
- [x] **file management** — `list_home`, `read_file`, `write_file` (sandboxed to `home/`)

### ghost writer
- [x] **global hotkey** — `Ctrl+Shift+G` fires from any app (Discord, browser, Word, etc.)
- [x] **auto-enabled on startup** — always ready, toggle with `;ghost`
- [x] **select → replace** — select text anywhere, press hotkey, Cyra rewrites it in-place
- [x] **smart clipboard pipeline** — copies selection, generates, pastes back; restores clipboard on cancel
- [x] **tool-aware** — ghost writer can call tools (e.g. `web_search`) before generating output
- [x] **thought-strip** — strips `<think>` blocks so only the final text is pasted
- [x] **Windows toast notification** — fires a notification while processing so you know it's working
- [x] **undo-safe** — Ctrl+Z in the target app reverts the paste
- [x] requires `pip install keyboard` (optional dep)

### voice
- [x] sentence-streaming TTS (speaks per sentence, not after full reply)
- [x] piper TTS Windows support
- [x] sounddevice audio (no aplay dependency)
- [x] 3 voice modes: tts / mic / voice
- [x] whisper mic input (setup included)
- [x] TTS stop command (`;tstop`)

---

## roadmap

### high priority
- [ ] **image input (multimodal)** — wire up the mmproj clip model (already downloaded) so users can paste an image path and Cyra describes it. Gemma-4 supports this natively.
- [ ] **timers & reminders** — `set_reminder` tool with background threads. "Remind me in 20 minutes to stretch." Plays TTS or prints notification when it fires.
- [x] **ghost writer** — global hotkey (Ctrl+Shift+G) writes into any app using clipboard. ✅ Done.
- [x] **conversation export / chat history** — `;export` saves conversation to `exports/` as markdown. `;history` to browse past sessions. ✅ Done.

### medium priority
- [ ] **goal tracking with session nudges** — store goals in `goals.json`, Cyra reminds you at session start: "Hey, you wanted to finish that robotics lab today."
- [ ] **conversation summarization on clear** — before wiping history with `;clear`, auto-extract a summary and save it. Long-term episodic memory beyond just facts.
- [ ] **multi-turn tool chaining** — let the model call 2+ tools in sequence (e.g., `get_media` → `wiki_search` on the artist) without extra user prompts.
- [ ] **`;persona` command** — switch personality on the fly: `;persona coder`, `;persona tutor`, `;persona casual`. Stored as JSON presets.

### ambitious
- [ ] **wake word** — always-listening mode with a hotword like "Hey Cyra" using openwakeword or porcupine. Hands-free voice mode.
- [ ] **plugin/skill system** — drop `.py` files into a `skills/` folder that auto-register as new tools. Each skill defines its tool schema + handler.
- [ ] **RAG over local files** — index `home/` files with embeddings so Cyra can answer questions *about* your documents, not just read them raw.

---

## how memory works

### persistent memory (facts)

Every 4–5 messages (configurable), Cyra extracts and saves new facts about you:
- Auto-triggered at randomized intervals
- Manually triggered with `;save`
- Facts are deduplicated and persisted to `memory.json`
- Loaded into system prompt each session so Cyra remembers you

Example facts: "Studies robotics", "Prefers dark mode", "Lives in Bangalore"

### life logging (events)

Simultaneously, Cyra extracts timestamped life events from your conversation:
- Stored in `lifelog.json` with timestamps (YYYY-MM-DD HH:MM)
- Written in third person past tense
- Fully searchable and deletable
- View with `;log` or `;log <n>` for last n entries

Example events: "Went to the gym", "Finished the project", "Had coffee with a friend"

---

## extending cyra

### adding a new tool

1. Add tool definition to `TOOLS` list in `src/tools.py`
2. Implement the handler function (e.g., `tool_my_feature()`)
3. Add to `TOOL_MAP` dict
4. Test with the model

### modifying config

Edit `src/config.py` to adjust:
- Model paths and hyperparameters
- Voice binary locations
- Memory/log file paths
- Auto-extract frequency

### customizing colors

All terminal colors are in `src/colors.py` — modify ANSI codes there.

### ghost writer

`src/ghost_writer.py` runs a background global hotkey listener:
- **Hotkey**: `Ctrl+Shift+G` (configurable via `DEFAULT_HOTKEY`)
- **Trigger**: copies the current selection, sends it to the LLM with a ghost-writer system prompt, pastes the result back
- **Tool support**: the ghost writer can call any tool (e.g. `web_search`) before outputting
- **Undo**: Ctrl+Z in the target app reverts the paste
- Requires `pip install keyboard` and (optionally) `pip install win11toast` for notifications

To change the hotkey, edit `DEFAULT_HOTKEY` at the top of `src/ghost_writer.py`.

### media control integration

`src/windows_media.py` provides utilities for media control:
- `get_media_info_sync()` — returns current track, artist, playback time
- `control_media_sync(action)` — play, pause, toggle, next, prev
- `set_volume(percent)` — set volume (requires pycaw or nircmd)
- `get_volume()` — get current volume (requires pycaw)

These are already integrated as tools. To troubleshoot:
- Verify `pip install winrt` (SMTC support)
- For volume: `pip install pycaw comtypes` OR download nircmd.exe
- Check media player is supported (Spotify, VLC, Windows Media Player work)

---

## performance notes

- **Model loading**: ~10s on RTX 3050 (CUDA offload)
- **Inference**: ~50–100 tokens/sec depending on GPU
- **Memory extraction**: ~2–3s per trigger
- **Voice**: Piper TTS adds <1s latency per sentence

---

## troubleshooting

### "piper not found" warning
- Check `voice/piper.exe` exists
- Add parent path to Windows PATH or update `PIPER_BIN` in `src/config.py`

### "whisper-cli not found" warning
- Download from: https://github.com/ggerganov/whisper.cpp/releases/latest
- Extract into `voice/` folder
- Verify `WHISPER_BIN` path in `src/config.py`

### OOM errors during inference
- Reduce `N_CTX` in `src/config.py` (default 32768)
- Reduce `MAX_TOKENS` for shorter replies
- Ensure no other GPU processes running

### Slow inference
- Check GPU utilization: `nvidia-smi`
- Verify CUDA installation: `python -c "import torch; print(torch.cuda.is_available())"`
- Fallback to CPU if needed (modify `N_GPU_LAYERS` in `src/config.py`)

---

## requirements

See `requirements.txt` + additional deps:

```
llama-cpp-python>=0.2.0
sounddevice>=0.4.6
soundfile>=0.13.0
numpy>=1.24.0
rich                          ← markdown rendering
psutil                        ← system stats tool
```

Optional (for media control):
```
winrt                         ← Windows SMTC media info
pycaw, comtypes                ← volume control
```

Optional (for ghost writer):
```
keyboard                      ← global hotkey listener (required for ghost writer)
win11toast                    ← Windows toast notifications while processing
```

Install with:
```powershell
pip install -r requirements.txt
# ghost writer
pip install keyboard win11toast
```

---

## license

MIT. Do, modify, extend freely.