"""
CLI command handlers for Cyra.

Each ;command maps to a function here. Handles help display, memory management,
voice toggles, temperature control, and life log operations.
"""

from .colors import (
    C_CYAN, C_GREEN, C_YELLOW, C_DIM, C_RESET, C_RED, C_BOLD, C_MAG
)
from .tools import TOOLS_DISPLAY


def make_help(voice_state, ghost_state=False, devmode=False):
    """Build the formatted help menu string with live status indicators."""
    tts_state = f"{C_GREEN}ON{C_RESET}" if voice_state.tts else f"{C_DIM}off{C_RESET}"
    mic_state = f"{C_GREEN}ON{C_RESET}" if voice_state.mic else f"{C_DIM}off{C_RESET}"
    gw_state = f"{C_GREEN}ON{C_RESET}" if ghost_state else f"{C_DIM}off{C_RESET}"
    dev_state = f"{C_GREEN}ON{C_RESET}" if devmode else f"{C_DIM}off{C_RESET}"
    return f"""
{C_MAG}╔══════════════════════════════════════════════════════╗
║                CYRA  —  COMMANDS                     ║
╠══════════════════════════════════════════════════════╣
║  {C_YELLOW};help{C_MAG}              show this help                   ║
║  {C_YELLOW};clear{C_MAG}             clear chat history               ║
║  {C_YELLOW};reset{C_MAG}             reset + reload model             ║
║  {C_YELLOW};save{C_MAG}              force extract + save mem         ║
║  {C_YELLOW};memory{C_MAG}            show saved memory                ║
║  {C_YELLOW};forget <n>{C_MAG}        delete memory entry by #         ║
║  {C_YELLOW};log{C_MAG}               show life log                    ║
║  {C_YELLOW};log <n>{C_MAG}           show last n log entries          ║
║  {C_YELLOW};logdel <n>{C_MAG}        delete log entry by #            ║
║  {C_YELLOW};thoughts{C_MAG}          toggle thought visibility        ║
║  {C_YELLOW};tts{C_MAG}               toggle TTS output  [{tts_state}{C_MAG}]         ║
║  {C_YELLOW};tstop{C_MAG}             stop TTS immediately             ║
║  {C_YELLOW};ghost{C_MAG}             toggle ghost writer [{gw_state}{C_MAG}]         ║
║                     select text + Ctrl+Shift+G       ║
║  {C_YELLOW};mic{C_MAG}               toggle mic input   [{mic_state}{C_MAG}]         ║
║  {C_YELLOW};voice{C_MAG}             toggle both (full voice)         ║
║  {C_YELLOW};temp <n>{C_MAG}          set temperature (0-2)            ║
║  {C_YELLOW};ctx{C_MAG}               show context token count         ║
║  {C_YELLOW};devmode{C_MAG}           toggle generation stats [{dev_state}{C_MAG}]    ║
║  {C_YELLOW};tools{C_MAG}             list available tools             ║
║  {C_YELLOW};export{C_MAG}            export chat history to markdown  ║
║  {C_YELLOW};exit{C_MAG}              quit                             ║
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


def export_chat(history):
    """Export the current session history to a markdown file in the exports/ folder."""
    import os
    import time
    
    if not history:
        print(f"{C_DIM}no history to export{C_RESET}")
        return

    os.makedirs("exports", exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d_%H-%M-%S")
    filepath = os.path.join("exports", f"chat_{timestamp}.md")
    
    try:
        import re
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"# Cyra Chat Export ({time.strftime('%Y-%m-%d %H:%M:%S')})\n\n")
            for msg in history:
                role = "You" if msg["role"] == "user" else "Cyra"
                content = msg["content"].strip()

                def repl_think(m):
                    thought = m.group(1).strip()
                    return "\n".join(f"> {line}" for line in thought.split("\n")) + "\n"
                    
                content = re.sub(r"<think>(.*?)</think>", repl_think, content, flags=re.DOTALL)
                
                f.write(f"**{role}:**\n")
                f.write(content + "\n\n")
        from .colors import C_GREEN
        print(f"{C_GREEN}  ✓ exported session to {filepath}{C_RESET}")
    except Exception as e:
        print(f"{C_RED}error exporting chat: {e}{C_RESET}")
