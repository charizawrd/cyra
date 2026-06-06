"""
Persistent memory system for Cyra.

Handles extraction, storage, and retrieval of personal facts about the user.
Facts are saved to memory.json and injected into the system prompt each session
so Cyra remembers the user across conversations.
"""

import json
import os

from .config import MEMORY_FILE
from .colors import C_DIM, C_MAG, C_RESET


# LLM prompt used to extract personal facts from recent conversation history.
# Returns a JSON array of short fact strings, deduplicated against known facts.
EXTRACT_PROMPT = """\
You are a memory extractor. Given the conversation below, extract key personal facts about the user.
Return ONLY a JSON array of short fact strings. No explanation. No markdown. Just raw JSON array.
Example: ["Name is Alex", "Studies Computer Science", "Likes CTF competitions"]
If no new facts found, return empty array: []

Conversation:
{conversation}

Known facts already saved (do not duplicate):
{known}
"""


def load_memory():
    """Load saved facts from disk. Returns empty list if no file exists."""
    if os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE) as f:
            return json.load(f)
    return []


def save_memory(facts):
    """Persist the current facts list to disk."""
    with open(MEMORY_FILE, "w") as f:
        json.dump(facts, f, indent=2)


def memory_to_system_prompt(facts):
    """Build the system prompt with Cyra's personality, tool rules, and known user facts."""
    base = (
        "You are Cyra, a sharp and concise AI assistant running locally. "
        "You speak naturally and casually — not formally. "
        "You have tools and use them immediately without asking the user first.\n"
        "ALWAYS wrap your internal reasoning inside <think>...</think> tags BEFORE you use a tool or reply to the user.\n\n"
        "Tool rules:\n"
        "- NEVER ask for info you can get from a tool. Just call it.\n"
        "- User mentions song/artist/what's playing → call get_media first.\n"
        "- Age/date/time question → call get_time first.\n"
        "- Artist biography or info about a person/band → call wiki_search.\n"
        "- Song/album release date or track info → call music_search.\n"
        "- System stats/CPU/RAM/battery → call get_system_stats.\n"
        "- Read a URL/link/website → call read_url.\n"
        "- ONLY call write_file if user explicitly asks to 'save', 'export', or 'write to a file'. Otherwise, just print code in chat.\n"
        "- List files or see what's in home directory → call list_home.\n"
        "- Read contents of a local file → call read_file.\n"
        "- Uncertain fact → call web_search.\n"
        "- Report ONLY what the tool returned. Never mix in training-data guesses."
    )

    # Append known user facts so the model remembers them
    if facts:
        base += "\n\nWhat you know about the user:\n" + "\n".join(f"- {f}" for f in facts)

    # Inject live system stats for context-aware responses
    try:
        from .tools import tool_get_system_stats
        stats = tool_get_system_stats()
        base += f"\nCurrent System State:\n{stats}"
    except Exception:
        pass

    return base


def extract_facts(llm, history, known_facts):
    """Use the LLM to extract new personal facts from recent conversation history."""
    convo = "\n".join(
        f"{m['role'].upper()}: {m['content']}"
        for m in history[-10:] if m["role"] in ("user", "assistant")
    )
    print(f"{C_DIM}  extracting memory...{C_RESET}", flush=True)
    result = llm.create_chat_completion(
        messages=[{"role": "user", "content": EXTRACT_PROMPT.format(
            conversation=convo, known=json.dumps(known_facts)
        )}],
        temperature=0.2, max_tokens=512, stream=False,
    )
    raw = result["choices"][0]["message"]["content"].strip()
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        new = json.loads(raw)
        if isinstance(new, list):
            added = [f for f in new if f not in known_facts]
            if added:
                print(f"{C_MAG}  memory +{len(added)}: {', '.join(added)}{C_RESET}")
            return known_facts + added
    except Exception:
        pass
    return known_facts
