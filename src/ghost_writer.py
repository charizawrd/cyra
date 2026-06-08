"""
Ghost Writer — global hotkey that writes into any app on Windows.

Select text anywhere (Discord, browser, Word...), press Ctrl+Shift+G,
and Cyra replaces the selection with a generated response. The selected
text can be a prompt, text to improve, or a question to answer.
"""

import threading
import time
import re
import ctypes

from .colors import C_DIM, C_RESET, C_GREEN, C_YELLOW, C_CYAN, C_BOLD, C_MAG, C_RED


# System prompt that instructs the model to act as a ghost writer
GHOST_SYSTEM = (
    "You are a ghost writer. The user selected text in another application and invoked you.\n"
    "Replace their selection with better text. The selection could be:\n"
    "1. A prompt or instruction (e.g. 'Write a professional apology') → generate it\n"
    "2. Existing text to improve (e.g. text with typos or bad phrasing) → fix it\n"
    "3. A question (e.g. 'What is photosynthesis?') → answer it concisely\n\n"
    "Rules:\n"
    "- Output ONLY the replacement text. Nothing else.\n"
    "- No explanations, no preamble, no meta-commentary, no surrounding quotes.\n"
    "- Match the tone and context naturally.\n"
    "- Be concise and direct."
)

# Regex patterns for stripping thought blocks from output
_THOUGHT_RE = re.compile(r'<think>.*?</think>', re.DOTALL)
_OPEN_THOUGHT_RE = re.compile(r'<think>.*', re.DOTALL)

# Windows clipboard format constants
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

DEFAULT_HOTKEY = 'ctrl+shift+g'


class GhostWriter:
    """Background global hotkey listener that ghost-writes into any app."""

    def __init__(self):
        self.active = False
        self.llm = None
        self.facts = []
        self.temperature = 0.7
        self.show_thoughts = False
        self.hotkey = DEFAULT_HOTKEY
        self._hook = None
        self._busy = threading.Lock()

    def start(self, llm, facts, temperature, history=None, show_thoughts=False):
        """Register the global hotkey and start listening."""
        try:
            import keyboard
        except ImportError:
            print(f"{C_RED}  ghost writer requires 'keyboard': pip install keyboard{C_RESET}")
            return False

        self.llm = llm
        self.facts = facts
        self.temperature = temperature
        self.history = history
        self.show_thoughts = show_thoughts
        self.active = True
        self._hook = keyboard.add_hotkey(self.hotkey, self._on_trigger, suppress=True)
        return True

    def stop(self):
        """Unregister the hotkey and deactivate."""
        try:
            import keyboard
            if self._hook is not None:
                keyboard.remove_hotkey(self._hook)
                self._hook = None
        except Exception:
            pass
        self.active = False

    def update(self, facts=None, temperature=None, llm=None, show_thoughts=None):
        """Keep ghost writer in sync with current app state."""
        if facts is not None:
            self.facts = facts
        if temperature is not None:
            self.temperature = temperature
        if llm is not None:
            self.llm = llm
        if show_thoughts is not None:
            self.show_thoughts = show_thoughts

    def _on_trigger(self):
        """Hotkey callback — kicks off processing in a background thread."""
        if not self.active or not self.llm:
            return
        t = threading.Thread(target=self._process, daemon=True)
        t.start()

    def _process(self):
        """Acquire the busy lock and run the ghost writer pipeline."""
        if not self._busy.acquire(blocking=False):
            print(f"\n{C_YELLOW}  ⚡ ghost writer: busy, try again in a moment{C_RESET}")
            return

        try:
            self._do_ghost()
        except Exception as e:
            print(f"\n{C_RED}  ⚡ ghost writer error: {e}{C_RESET}")
        finally:
            self._busy.release()

    def _do_ghost(self):
        """Main pipeline: copy selection → generate response → paste back."""
        import keyboard
        user32 = ctypes.windll.user32

        # Remember which window is active so we can paste back to it
        target_window = user32.GetForegroundWindow()

        # Step 1: Copy the selected text via Ctrl+C
        old_clipboard = _get_clipboard()
        time.sleep(0.05)
        keyboard.press_and_release('ctrl+c')
        time.sleep(0.2)

        prompt = _get_clipboard()

        # Immediately restore the old clipboard so accidental pastes don't paste the prompt
        if old_clipboard:
            _set_clipboard(old_clipboard)
        else:
            _set_clipboard("")

        if not prompt or not prompt.strip():
            return
        # If clipboard didn't change, nothing was selected
        if prompt.strip() == (old_clipboard or "").strip():
            return

        prompt = prompt.strip()

        # Fire a Windows toast notification for user feedback
        def _notify():
            try:
                import subprocess
                subprocess.Popen(
                    ['python', '-c', "import win11toast; win11toast.toast('Cyra', 'Processing request...')"],
                    creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
                )
            except Exception as e:
                pass
        _notify()

        # Step 2: Show the captured prompt in the terminal
        # Erase the currently pending ">>> " prompt printed by the main thread
        print("\r\033[2K\033[1A\033[2K", end="", flush=True)

        display = prompt[:120] + ('...' if len(prompt) > 120 else '')
        print(f"{C_YELLOW}>>> {C_RESET}{display}")

        # Step 3: Build the system prompt with memory + tools
        from .memory import memory_to_system_prompt
        from .tools import TOOLS
        import json

        system = memory_to_system_prompt(self.facts)
        system += f"\n\n{GHOST_SYSTEM}"

        tool_desc = "\n".join(
            f"- {t['function']['name']}: {t['function']['description']} "
            f"Args: {json.dumps(t['function']['parameters']['properties'])}"
            for t in TOOLS
        )
        system += (
            "\n\nYou have access to tools. If you need to use a tool (like web_search), output exactly ONE tool call "
            "on its own line:\n"
            "<tool_call>{\"name\": \"tool_name\", \"arguments\": {\"arg\": \"value\"}}</tool_call>\n"
            "After the tool runs, you will receive its result and should output the final replacement text based on the result.\n"
            f"Available tools:\n{tool_desc}"
        )

        # Step 4: Generate the response using the main chat loop
        from .model import chat
        from .voice import VoiceMode

        ghost_history = []
        if hasattr(self, 'history') and self.history:
            # Only append the last 10 messages (5 recent turns) to prevent context overflow
            ghost_history.extend(self.history[-10:])
        ghost_history.append({"role": "user", "content": prompt})

        # Disable TTS for ghost writer — output goes to clipboard, not speaker
        dummy_voice = VoiceMode()
        dummy_voice.tts = False

        def dummy_speak(*args, **kwargs): pass

        hk = self.hotkey.upper().replace('+', ' + ')
        clean = chat(
            llm=self.llm,
            history=ghost_history,
            facts=self.facts,
            temperature=self.temperature,
            voice_state=dummy_voice,
            speak_func=dummy_speak,
            speak_chunk_func=dummy_speak,
            show_thoughts=self.show_thoughts,
            system_override=system,
            panel_title=f"Ghost writer ({hk})"
        )

        # Step 5: Clean the response — strip thought blocks and wrapping quotes
        from .model import _THOUGHT_RE, _OPEN_THOUGHT_RE

        if clean:
            clean = _THOUGHT_RE.sub('', clean).strip()
            clean = _OPEN_THOUGHT_RE.sub('', clean).strip()

            if len(clean) > 2 and clean.startswith('"') and clean.endswith('"'):
                clean = clean[1:-1]

        if not clean:
            print(f"{C_DIM}  ✗ empty response, nothing pasted{C_RESET}")
            print(f"\n{C_YELLOW}>>> {C_RESET}", end="", flush=True)
            return

        _set_clipboard(clean)

        current_window = user32.GetForegroundWindow()
        if target_window and current_window != target_window:
            user32.SetForegroundWindow(target_window)
            time.sleep(0.1)

        time.sleep(0.1)
        keyboard.press_and_release('ctrl+v')

        print(f"{C_DIM}  ✓ pasted ({len(clean)} chars) · Ctrl+Z to undo{C_RESET}")
        print(f"\n{C_YELLOW}>>> {C_RESET}", end="", flush=True)


# ── Windows clipboard helpers (pure ctypes, no external deps) ─────────────────

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.GetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardData.argtypes = [ctypes.c_uint]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]


def _get_clipboard():
    """Read Unicode text from the Windows clipboard."""
    if not user32.OpenClipboard(0):
        return ""
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return ""
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""

        p_data = kernel32.GlobalLock(handle)
        if not p_data:
            return ""

        try:
            text = ctypes.c_wchar_p(p_data).value or ""
            return text
        finally:
            kernel32.GlobalUnlock(handle)

    except Exception as e:
        print(f"clipboard error: {e}")
        return ""
    finally:
        user32.CloseClipboard()


def _set_clipboard(text):
    """Write Unicode text to the Windows clipboard."""
    encoded = (text + '\0').encode('utf-16le')

    if not user32.OpenClipboard(0):
        return
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not h:
            return
        p = kernel32.GlobalLock(h)
        if not p:
            kernel32.GlobalFree(h)
            return
        ctypes.memmove(p, encoded, len(encoded))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(CF_UNICODETEXT, h)
    finally:
        user32.CloseClipboard()
