"""
LLM inference and chat loop for Cyra.

Handles model loading, streaming token generation, thought block rendering,
tool call detection/dispatch, and sentence-streaming TTS integration.
Uses Rich for live-updating markdown output in the terminal.
"""

from llama_cpp import Llama

from .config import MODEL_PATH, N_CTX, N_GPU_LAYERS, TOP_P, MAX_TOKENS, FLASH_ATTN, N_BATCH, LLM_LOCK
from .colors import C_DIM, C_GREEN, C_RESET, C_CYAN, C_BOLD, C_YELLOW
from .tools import TOOLS, parse_tool_calls, dispatch_tool
from .memory import memory_to_system_prompt
import json
import re
import os
import sys
import time

# Regex to strip tool call tags from final output
_TOOL_TAG_RE = re.compile(
    r"<tool_call>.*?</tool_call>"
    r"|<\|tool_call>.*?<tool_call\|>",
    re.DOTALL
)

# Regex patterns for detecting <think>...</think> blocks in model output
_THOUGHT_RE = re.compile(r"<think>.*?</think>\n*", re.DOTALL)
_OPEN_THOUGHT_RE = re.compile(r"<think>.*", re.DOTALL)

# Splits text at sentence boundaries for per-sentence TTS
_SENT_RE = re.compile(r'(?<=[.!?])\s+|(?<=[.!?])$')


def load_model():
    """Load the Gemma-4 GGUF model with GPU offload. Suppresses llama.cpp debug output."""
    print(f"{C_DIM}loading model...{C_RESET}", flush=True)
    stderr_bak = sys.stderr
    sys.stderr = open(os.devnull, 'w')
    try:
        llm = Llama(
            model_path=MODEL_PATH,
            n_ctx=N_CTX,
            n_gpu_layers=N_GPU_LAYERS,
            flash_attn=FLASH_ATTN,
            n_batch=N_BATCH,
            verbose=False,
        )
    finally:
        sys.stderr.close()
        sys.stderr = stderr_bak
    print(f"{C_GREEN}Cyra ready.{C_RESET}\n")
    return llm


def count_tokens(llm, history):
    """Estimate token count for the current conversation history."""
    text = " ".join(m["content"] for m in history if isinstance(m.get("content"), str))
    return len(llm.tokenize(text.encode()))


def _clean_for_tts(text):
    """Strip markdown formatting characters so TTS doesn't read them aloud."""
    text = re.sub(r'[*_`~#|>]', '', text)
    return text.strip()


def chat(llm, history, facts, temperature, voice_state, speak_func, speak_chunk_func, stop_event=None, show_thoughts=False, system_override=None):
    """
    Main chat loop. Streams tokens from the LLM, handles tool calls,
    renders thoughts, displays Rich markdown, and drives TTS.

    The loop re-enters when tool calls are detected: it dispatches the tool,
    injects the result as a user message, and lets the model respond again.
    Returns the final cleaned response text.
    """
    # Build system prompt with tools and memory
    if system_override:
        system = system_override
    else:
        system = memory_to_system_prompt(facts)
        tool_desc = "\n".join(
            f"- {t['function']['name']}: {t['function']['description']} "
            f"Args: {json.dumps(t['function']['parameters']['properties'])}"
            for t in TOOLS
        )
        system += (
            "\nYou have access to tools. If you need to use a tool, output exactly ONE tool call "
            "on its own line — no other text before or after it:\n"
            "<tool_call>{\"name\": \"tool_name\", \"arguments\": {\"arg\": \"value\"}}</tool_call>\n"
            "After the tool runs, you will receive its result and should reply naturally.\n"
            "NEVER output a tool call and a normal reply in the same message.\n"
            f"Available tools:\n{tool_desc}"
        )
    messages = [{"role": "system", "content": system}] + history

    from rich.live import Live
    from rich.markdown import Markdown
    from rich.console import Console
    console = Console()

    header_printed = False

    # Main generation loop — re-enters on tool calls
    while True:
        with LLM_LOCK:
            resp = llm.create_chat_completion(
                messages=messages,
                temperature=temperature,
                top_p=TOP_P,
                max_tokens=MAX_TOKENS,
                stream=True,
            )

            raw_text = ""
            is_tool = None       # None = undecided, True = tool call, False = normal text
            buf = ""             # TTS sentence buffer

            live = Live(Markdown(""), console=console, refresh_per_second=20, transient=False)
            live_started = False

            try:
                for chunk in resp:
                    # Check if user requested stop (Ctrl+C in main loop)
                    if stop_event and stop_event.is_set():
                        if live_started: live.stop()
                        print(f"{C_YELLOW}(stopped){C_RESET}\n")
                        stop_event.clear()
                        return _TOOL_TAG_RE.sub("", raw_text).strip()

                    delta = chunk["choices"][0]["delta"].get("content", "")
                    if not delta: continue
                    raw_text += delta

                    # ── Detect output type (tool call vs normal text) ──
                    if is_tool is None:
                        stripped = raw_text.lstrip()
                        if not stripped: continue
                        if stripped.startswith("<"):
                            # Wait for enough chars to distinguish tag types
                            if len(stripped) < 15: continue
                            if stripped.startswith("<tool_call>") or stripped.startswith("<|tool_call>"):
                                is_tool = True
                            else:
                                is_tool = False
                        else:
                            is_tool = False

                    # Start live display ONLY once
                    if not live_started:
                        if not header_printed:
                            print(f"\n{C_CYAN}{C_BOLD}Cyra:{C_RESET} ")
                            header_printed = True
                        live.start()
                        live_started = True

                    # Accumulate text for TTS during normal output
                    if is_tool == False and voice_state.tts:
                        buf += delta

                    # ── Render output (both tool wait & normal text) ──
                    if live_started:
                        match_open = _OPEN_THOUGHT_RE.search(raw_text)
                        match_closed = _THOUGHT_RE.search(raw_text)
                        
                        thought_display = ""
                        normal_text = raw_text

                        if match_closed:
                            normal_text = _THOUGHT_RE.sub("", raw_text)
                            if show_thoughts:
                                thought_content = match_closed.group(0).replace("<think>", "").replace("</think>", "").strip()
                                thought_display = "> *Thinking...*\n"
                                for line in thought_content.split('\n'):
                                    if line.strip():
                                        thought_display += f"> *{line.strip()}*\n"
                        elif match_open:
                            normal_text = ""  # Hide anything caught in the greedy .*
                            thought_content = match_open.group(0).replace("<think>", "").strip()
                            hint = "" if show_thoughts else " (will collapse when finished)"
                            thought_display = f"> *Thinking...{hint}*\n"
                            for line in thought_content.split('\n'):
                                if line.strip():
                                    thought_display += f"> *{line.strip()}*\n"

                        # Strip tool tags from final display
                        normal_text = _TOOL_TAG_RE.sub("", normal_text)
                        
                        final_md = ""
                        if thought_display:
                            final_md += thought_display + "\n\n"
                        if normal_text.strip():
                            final_md += normal_text.strip()
                            
                        live.update(Markdown(final_md))
                        
                    if is_tool == True:
                        continue

                    # ── Stream TTS per sentence ──
                    if voice_state.tts and is_tool == False:
                        tts_buf = _THOUGHT_RE.sub("", buf)
                        tts_buf = _OPEN_THOUGHT_RE.sub("", tts_buf)
                        parts = _SENT_RE.split(tts_buf)
                        if len(parts) > 1:
                            for sentence in parts[:-1]:
                                clean = _clean_for_tts(sentence)
                                if clean: speak_chunk_func(voice_state, clean)
                            buf = parts[-1]

            except KeyboardInterrupt:
                if live_started: live.stop()
                print(f"{C_YELLOW}(interrupted){C_RESET}\n")
                if stop_event: stop_event.set()
                clean_text = _TOOL_TAG_RE.sub("", raw_text).strip()
                return clean_text

        # ── Finalize live display ──
        if live_started:
            match_closed = _THOUGHT_RE.search(raw_text)
            if match_closed:
                if show_thoughts:
                    thought_content = match_closed.group(0).replace("<think>", "").replace("</think>", "").strip()
                    formatted_thought = "> *Thinking...*\n"
                    for line in thought_content.split('\n'):
                        if line.strip():
                            formatted_thought += f"> *{line.strip()}*\n"
                    final_display = _THOUGHT_RE.sub(formatted_thought.strip() + "\n\n", raw_text)
                else:
                    final_display = _THOUGHT_RE.sub("", raw_text)

                final_display = _TOOL_TAG_RE.sub("", final_display)
                live.update(Markdown(final_display.strip()))
            live.stop()
            print()

        # ── Fallback print if live display never started ──
        if is_tool is None or is_tool == False:
            if not live_started:
                if not header_printed:
                    print(f"\n{C_CYAN}{C_BOLD}Cyra:{C_RESET} ")
                    header_printed = True
                console.print(Markdown(raw_text.strip()))
                print()

            # Speak the full response if TTS is on
            if voice_state.tts and raw_text.strip() and is_tool == False:
                tts_text = _THOUGHT_RE.sub("", raw_text)
                clean = _clean_for_tts(tts_text)
                if clean: speak_chunk_func(voice_state, clean)

        # Flush any remaining TTS buffer
        if voice_state.tts and is_tool == False and buf.strip():
            tts_buf = _THOUGHT_RE.sub("", buf)
            tts_buf = _OPEN_THOUGHT_RE.sub("", tts_buf)
            clean = _clean_for_tts(tts_buf)
            if clean: speak_chunk_func(voice_state, clean)

        # ── Tool call dispatch ──
        # If the model output contains tool calls, execute them and loop back
        tool_calls = parse_tool_calls(raw_text)
        if tool_calls:
            tool_response_parts = []
            for fn_name, fn_args in tool_calls:
                result = dispatch_tool(fn_name, fn_args)
                if result is None: continue
                print(f"{C_DIM}  ⚙ {fn_name}({fn_args}){C_RESET}", flush=True)
                print(f"{C_DIM}    → {result}{C_RESET}", flush=True)
                tool_response_parts.append(f'Tool "{fn_name}" result: {result}')
            if tool_response_parts:
                # Inject tool results and re-enter the generation loop
                messages.append({"role": "assistant", "content": raw_text})
                messages.append({
                    "role": "user",
                    "content": "\n".join(tool_response_parts) + "\nNow reply naturally based on these results."
                })
                continue

        # No tool calls — return the cleaned response
        return _TOOL_TAG_RE.sub("", raw_text).strip()
