"""
Life logging system for Cyra.

Automatically extracts timestamped life events from conversation
(e.g. "Went to the gym", "Had a difficult exam") and persists them
to lifelog.json. Events are written in third-person past tense.
"""

import json
import os
import datetime

from .config import LIFELOG_FILE
from .colors import C_ORANGE, C_DIM, C_RESET


# LLM prompt for extracting life events from conversation.
# Returns a JSON array of short event strings in third-person past tense.
LIFELOG_PROMPT = """\
You are a life event extractor. Given this conversation, extract concrete activities, events, or experiences the user mentioned doing, feeling, or planning.
Return ONLY a JSON array of short strings written in third person past tense. No explanation. No markdown. Just raw JSON array.
Examples: ["Went to the gym", "Had a difficult exam", "Started a new project", "Feeling stressed about deadlines", "Ate sushi for the first time"]
Only extract real activities — ignore meta-talk about the AI or technical setup.
If nothing to log, return: []

Conversation:
{conversation}
"""


def load_lifelog():
    """Load saved life log entries from disk."""
    if os.path.exists(LIFELOG_FILE):
        with open(LIFELOG_FILE) as f:
            return json.load(f)
    return []


def save_lifelog(log):
    """Persist the current life log to disk."""
    with open(LIFELOG_FILE, "w") as f:
        json.dump(log, f, indent=2)


def extract_lifelogs(llm, history, existing_log):
    """Use the LLM to extract life events from recent conversation and append them."""
    convo = "\n".join(
        f"{m['role'].upper()}: {m['content']}"
        for m in history[-10:] if m["role"] in ("user", "assistant")
    )
    result = llm.create_chat_completion(
        messages=[{"role": "user", "content": LIFELOG_PROMPT.format(conversation=convo)}],
        temperature=0.2, max_tokens=512, stream=False,
    )
    raw = result["choices"][0]["message"]["content"].strip()
    raw = raw.replace("```json", "").replace("```", "").strip()
    try:
        events = json.loads(raw)
        if isinstance(events, list) and events:
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            new_entries = [{"time": ts, "event": e} for e in events]
            print(f"{C_ORANGE}  lifelog +{len(new_entries)}: {', '.join(events)}{C_RESET}")
            return existing_log + new_entries
    except Exception:
        pass
    return existing_log


def show_lifelog(log, n=None):
    """Display life log entries in the terminal. Optionally show only the last n."""
    if not log:
        print(f"{C_DIM}no life log entries yet.{C_RESET}")
        return
    entries = log[-n:] if n else log
    print(f"{C_ORANGE}── life log ({len(log)} total) ──{C_RESET}")
    offset = len(log) - len(entries)
    for i, entry in enumerate(entries, offset + 1):
        print(f"  {C_DIM}{i}.{C_RESET} {C_DIM}[{entry['time']}]{C_RESET} {entry['event']}")
    print()
