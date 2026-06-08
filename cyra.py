#!/usr/bin/env python3
"""
Cyra — entry point.

Initializes the model, loads persistent memory and life log, starts the
ghost writer, and runs the interactive chat loop with command routing.
"""

import sys
import random
import threading
import os

from src.config import TEMPERATURE, AUTO_EXTRACT_MIN, AUTO_EXTRACT_MAX, N_CTX
from src.colors import C_BOLD, C_CYAN, C_RESET, C_YELLOW, C_DIM, C_RED, C_GREEN
from src.voice import VoiceMode, listen, speak, speak_chunk, clear_tts_queue, reset_tts_stop
from src.model import load_model, count_tokens, chat
from src.memory import load_memory, save_memory, extract_facts
from src.lifelog import load_lifelog, save_lifelog, extract_lifelogs, show_lifelog
from src.commands import (
    make_help, show_memory, forget_memory, delete_lifelog as cmd_delete_lifelog,
    toggle_tts, toggle_mic, toggle_voice, set_temperature, stop_tts, export_chat
)
from src.tools import TOOLS_DISPLAY
from src.ghost_writer import GhostWriter


def print_banner():
    """Display the ASCII art banner on startup."""
    print(f"{C_BOLD}{C_CYAN}")
    print("  ██████╗██╗   ██╗██████╗  █████╗ ")
    print(" ██╔════╝╚██╗ ██╔╝██╔══██╗██╔══██╗")
    print(" ██║      ╚████╔╝ ██████╔╝███████║")
    print(" ██║       ╚██╔╝  ██╔══██╗██╔══██║")
    print(" ╚██████╗   ██║   ██║  ██║██║  ██║")
    print("  ╚═════╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝")
    print(f"{C_RESET}{C_DIM}  gemma-4 · 8k ctx · GPU · tools · memory · voice{C_RESET}\n")
    print(f"  type {C_YELLOW};help{C_RESET} for commands\n")


class AppState:
    """Mutable state container shared across the app and command handlers."""
    def __init__(self):
        self.llm = None
        self.voice = VoiceMode()
        self.history = []
        self.temperature = TEMPERATURE
        self.facts = []
        self.lifelog = []
        self.msg_count = 0
        self.next_extract = random.randint(AUTO_EXTRACT_MIN, AUTO_EXTRACT_MAX)
        self.stop_event = threading.Event()
        self.show_thoughts = False
        self.ghost_writer = GhostWriter()
        self.devmode = False


def process_command(cmd_input, state):
    """Route a ;command to the appropriate handler. Modifies state in place."""
    cmd = cmd_input.split()
    name = cmd[0].lower()

    if name == ";help":
        print(make_help(state.voice, state.ghost_writer.active, state.devmode))

    elif name == ";clear":
        state.history.clear()
        state.msg_count = 0
        state.next_extract = random.randint(AUTO_EXTRACT_MIN, AUTO_EXTRACT_MAX)
        print(f"{C_DIM}history cleared. memory + log kept.{C_RESET}")

    elif name == ";reset":
        # Full model reload — frees VRAM, clears history, fresh start
        state.history.clear()
        state.msg_count = 0
        state.next_extract = random.randint(AUTO_EXTRACT_MIN, AUTO_EXTRACT_MAX)
        if hasattr(state.llm, 'close'):
            state.llm.close()
        del state.llm
        import gc
        gc.collect()
        import time
        time.sleep(1)  # Give GPU driver a moment to reclaim VRAM
        state.llm = load_model()
        os.system("cls")
        print_banner()

    elif name == ";save":
        if len(state.history) < 2:
            print(f"{C_DIM}not enough history.{C_RESET}")
        else:
            state.facts = extract_facts(state.llm, state.history, state.facts)
            save_memory(state.facts)
            state.lifelog = extract_lifelogs(state.llm, state.history, state.lifelog)
            save_lifelog(state.lifelog)
            print(f"{C_DIM}saved. {len(state.facts)} facts, {len(state.lifelog)} log entries.{C_RESET}")

    elif name == ";memory":
        show_memory(state.facts)

    elif name == ";forget":
        state.facts = forget_memory(state.facts, cmd)
        save_memory(state.facts)

    elif name == ";log":
        n = None
        if len(cmd) >= 2:
            try:
                n = int(cmd[1])
            except ValueError:
                print(f"{C_RED}usage: ;log or ;log <number>{C_RESET}")
                return
        show_lifelog(state.lifelog, n)

    elif name == ";logdel":
        state.lifelog = cmd_delete_lifelog(state.lifelog, cmd)
        save_lifelog(state.lifelog)

    elif name == ";tts":
        toggle_tts(state.voice)

    elif name == ";tstop":
        stop_tts()

    elif name == ";thoughts":
        state.show_thoughts = not state.show_thoughts
        state.ghost_writer.update(show_thoughts=state.show_thoughts)
        status = f"{C_GREEN}ON{C_RESET}" if state.show_thoughts else f"{C_DIM}off{C_RESET}"
        print(f"{C_DIM}thought visibility → {status}{C_RESET}")

    elif name == ";voice":
        toggle_voice(state.voice)

    elif name == ";temp":
        temp_result = set_temperature(cmd)
        if temp_result is not None:
            state.temperature = temp_result

    elif name == ";ctx":
        tokens = count_tokens(state.llm, state.history)
        print(f"{C_DIM}context: {tokens} / {N_CTX} tokens{C_RESET}")

    elif name == ";devmode":
        state.devmode = not state.devmode
        status = f"{C_GREEN}ON{C_RESET}" if state.devmode else f"{C_DIM}off{C_RESET}"
        print(f"{C_DIM}devmode → {status}{C_RESET}")

    elif name == ";tools":
        print(TOOLS_DISPLAY)

    elif name == ";export":
        export_chat(state.history)

    elif name == ";ghost":
        if state.ghost_writer.active:
            state.ghost_writer.stop()
            print(f"{C_DIM}ghost writer → {C_DIM}off{C_RESET}")
        else:
            ok = state.ghost_writer.start(state.llm, state.facts, state.temperature, history=state.history, show_thoughts=state.show_thoughts)
            if ok:
                hk = state.ghost_writer.hotkey.upper().replace('+', ' + ')
                print(f"{C_DIM}ghost writer → {C_GREEN}ON{C_RESET}")
                print(f"{C_DIM}  select text anywhere → press {C_BOLD}{hk}{C_RESET}{C_DIM} → Cyra replaces it{C_RESET}")
                print(f"{C_DIM}  Ctrl+Z in the app to undo{C_RESET}")

    elif name == ";exit":
        clear_tts_queue()
        print(f"{C_DIM}bye.{C_RESET}")
        sys.exit(0)

    else:
        print(f"{C_RED}unknown command. try ;help{C_RESET}")


def main():
    """Initialize everything and run the interactive chat loop."""
    import os
    os.system("cls" if os.name == "nt" else "clear")
    print_banner()

    state = AppState()
    state.llm = load_model()
    state.facts = load_memory()
    state.lifelog = load_lifelog()

    # Enable ghost writer by default on startup
    state.ghost_writer.start(state.llm, state.facts, state.temperature, history=state.history, show_thoughts=state.show_thoughts)

    if state.facts:
        print(f"{C_DIM}  loaded {len(state.facts)} memory entries.{C_RESET}")
    if state.lifelog:
        print(f"{C_DIM}  loaded {len(state.lifelog)} life log entries.{C_RESET}")
    print()

    # ── Main I/O loop ─────────────────────────────────────────────────────────
    while True:
        # Input: mic or keyboard
        if state.voice.mic:
            from src.config import WHISPER_BIN
            if not os.path.exists(WHISPER_BIN):
                print(f"{C_RED}  mic: whisper-cli not found at {WHISPER_BIN}{C_RESET}")
                print(f"{C_YELLOW}  disabling mic mode. see voice/README.md for setup{C_RESET}")
                state.voice.mic = False
            else:
                user_input = listen()
                if not user_input:
                    continue
                print(f"\n{C_YELLOW}>>> (mic){C_RESET} {user_input}")

        if not state.voice.mic:
            try:
                user_input = input(f"\n{C_YELLOW}>>> {C_RESET}").strip()
            except (EOFError, KeyboardInterrupt):
                print(f"\n{C_DIM}bye.{C_RESET}")
                sys.exit(0)

        if not user_input:
            continue

        # Route ;commands
        if user_input.startswith(";"):
            process_command(user_input, state)
            continue

        # Normal message — send to LLM
        state.history.append({"role": "user", "content": user_input})

        reset_tts_stop()
        state.stop_event.clear()

        try:
            reply = chat(state.llm, state.history, state.facts, state.temperature,
                         state.voice, speak, speak_chunk, state.stop_event, state.show_thoughts, devmode=state.devmode)
        except KeyboardInterrupt:
            state.stop_event.set()
            clear_tts_queue()
            print(f"\n{C_YELLOW}(stopped){C_RESET}\n")
            state.history.pop()  # Remove the incomplete user message
            continue

        state.history.append({"role": "assistant", "content": reply})
        state.msg_count += 1
        
        # Keep history from growing indefinitely and crashing the 8k context window
        if len(state.history) > 30:
            state.history = state.history[-30:]

        # Auto-extract memory and life log at randomized intervals
        if state.msg_count >= state.next_extract:
            state.facts = extract_facts(state.llm, state.history, state.facts)
            save_memory(state.facts)
            state.lifelog = extract_lifelogs(state.llm, state.history, state.lifelog)
            save_lifelog(state.lifelog)
            state.msg_count = 0
            state.next_extract = random.randint(AUTO_EXTRACT_MIN, AUTO_EXTRACT_MAX)
            state.ghost_writer.update(facts=state.facts)


if __name__ == "__main__":
    main()
