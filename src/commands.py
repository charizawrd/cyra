"""
CLI command handlers for Cyra.

Each ;command maps to a function here. Handles help display, memory management,
voice toggles, temperature control, and life log operations.
"""

from .colors import (
    C_CYAN, C_GREEN, C_YELLOW, C_DIM, C_RESET, C_RED, C_BOLD
)
from .tools import TOOLS_DISPLAY


def make_help(voice_state, ghost_state=False):
    """Build the formatted help menu string with live status indicators."""
    tts_state = f"{C_GREEN}ON{C_RESET}" if voice_state.tts else f"{C_DIM}off{C_RESET}"
    mic_state = f"{C_GREEN}ON{C_RESET}" if voice_state.mic else f"{C_DIM}off{C_RESET}"
    gw_state = f"{C_GREEN}ON{C_RESET}" if ghost_state else f"{C_DIM}off{C_RESET}"
    return f"""
{C_CYAN}╔══════════════════════════════════════════════════════╗
║                CYRA  —  COMMANDS                     ║
╠══════════════════════════════════════════════════════╣
║  ;help              show this help                   ║
║  ;clear             clear chat history               ║
║  ;reset             reset + reload model             ║
║  ;save              force extract + save mem         ║
║  ;memory            show saved memory                ║
║  ;forget <n>        delete memory entry by #         ║
║  ;log               show life log                    ║
║  ;log <n>           show last n log entries          ║
║  ;logdel <n>        delete log entry by #            ║
║  ;thoughts          toggle thought visibility        ║
║  ;tts               toggle TTS output  [{tts_state}{C_CYAN}]         ║
║  ;tstop             stop TTS immediately             ║
║  ;ghost             toggle ghost writer [{gw_state}{C_CYAN}]         ║
║                     select text + Ctrl+Shift+G       ║
║  ;mic               toggle mic input   [{mic_state}{C_CYAN}]         ║
║  ;voice             toggle both (full voice)         ║
║  ;temp <n>          set temperature (0-2)            ║
║  ;ctx               show context token count         ║
║  ;tools             list available tools             ║
║  ;exit              quit                             ║
╚══════════════════════════════════════════════════════╝{C_RESET}"""


def show_memory(facts):
    """Display all remembered facts about the user."""
    if not facts:
        print(f"{C_DIM}no memory yet.{C_RESET}")
    else:
        from .colors import C_MAG
        print(f"{C_MAG}── memory ({len(facts)} facts) ──{C_RESET}")
        for i, f in enumerate(facts, 1):
            print(f"  {C_DIM}{i}.{C_RESET} {f}")
        print()


def forget_memory(facts, cmd):
    """Delete a specific memory entry by its 1-based index."""
    if len(cmd) < 2:
        print(f"{C_YELLOW}usage: ;forget <number>{C_RESET}")
        return facts
    try:
        idx = int(cmd[1]) - 1
        if 0 <= idx < len(facts):
            removed = facts.pop(idx)
            print(f"{C_DIM}forgot: {removed}{C_RESET}")
        else:
            print(f"{C_RED}invalid number{C_RESET}")
    except ValueError:
        print(f"{C_RED}invalid number{C_RESET}")
    return facts


def delete_lifelog(lifelog, cmd):
    """Delete a specific life log entry by its 1-based index."""
    if len(cmd) < 2:
        print(f"{C_YELLOW}usage: ;logdel <number>{C_RESET}")
        return lifelog
    try:
        idx = int(cmd[1]) - 1
        if 0 <= idx < len(lifelog):
            removed = lifelog.pop(idx)
            print(f"{C_DIM}deleted: {removed['event']}{C_RESET}")
        else:
            print(f"{C_RED}invalid number{C_RESET}")
    except ValueError:
        print(f"{C_RED}invalid number{C_RESET}")
    return lifelog


def stop_tts():
    """Immediately stop any pending or playing TTS audio."""
    from .voice import clear_tts_queue
    clear_tts_queue()
    print(f"{C_DIM}TTS stopped.{C_RESET}")


def toggle_tts(voice_state):
    """Toggle text-to-speech output on/off."""
    voice_state.tts = not voice_state.tts
    state = f"{C_GREEN}ON{C_RESET}" if voice_state.tts else f"{C_DIM}off{C_RESET}"
    print(f"{C_DIM}TTS → {state}{C_RESET}")
    import os
    from .config import PIPER_BIN
    if voice_state.tts and not os.path.exists(PIPER_BIN):
        print(f"{C_YELLOW}  warning: piper not found at {PIPER_BIN}{C_RESET}")
        print(f"{C_YELLOW}  see voice/README.md for setup{C_RESET}")


def toggle_mic(voice_state):
    """Toggle microphone (speech-to-text) input on/off."""
    voice_state.mic = not voice_state.mic
    state = f"{C_GREEN}ON{C_RESET}" if voice_state.mic else f"{C_DIM}off{C_RESET}"
    print(f"{C_DIM}mic → {state}{C_RESET}")
    import os
    from .config import WHISPER_BIN
    if voice_state.mic and not os.path.exists(WHISPER_BIN):
        print(f"{C_YELLOW}  warning: whisper-cli not found at {WHISPER_BIN}{C_RESET}")
        print(f"{C_YELLOW}  see voice/README.md for setup{C_RESET}")


def toggle_voice(voice_state):
    """Toggle full voice mode (both TTS and mic) on/off."""
    both = not (voice_state.tts and voice_state.mic)
    voice_state.tts = both
    voice_state.mic = both
    state = f"{C_GREEN}ON{C_RESET}" if both else f"{C_DIM}off{C_RESET}"
    print(f"{C_DIM}voice mode (tts + mic) → {state}{C_RESET}")


def set_temperature(cmd):
    """Set the LLM sampling temperature. Returns the new value or None on error."""
    if len(cmd) < 2:
        print(f"{C_YELLOW}usage: ;temp <0.0-2.0>{C_RESET}")
        return None
    try:
        temp = float(cmd[1])
        print(f"{C_DIM}temperature → {temp}{C_RESET}")
        return temp
    except ValueError:
        print(f"{C_RED}invalid value{C_RESET}")
        return None
