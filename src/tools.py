"""
Function calling (tools) module for Cyra.

Defines 15+ tools the LLM can invoke during conversation: web search, weather,
Wikipedia, music lookup, calculator, media control, system stats, URL reader,
and sandboxed file management. Also handles parsing tool calls from model output
in both custom <tool_call> and Gemma native formats.
"""

import datetime
import json
import math
import re
import urllib.parse
import urllib.request
import urllib.error
import psutil
import os
import subprocess

from .colors import C_YELLOW, C_BLUE, C_MAG, C_RESET
from . import windows_media


# ── Tool definitions (OpenAI function-calling schema) ─────────────────────────
# These are injected into the system prompt so the model knows what tools exist.

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for information. Returns top result summaries.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query e.g. 'Travis Scott Birds In The Trap release date'"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "Get the current local date and time.",
            "parameters": {
                "type": "object",
                "properties": {
                    "timezone": {"type": "string", "description": "Optional timezone e.g. 'Asia/Kolkata'"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get current weather for a city using wttr.in.",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "City name e.g. 'Muscat'"}
                },
                "required": ["location"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "wiki_search",
            "description": "Search Wikipedia and return a short summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Topic to search"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calc",
            "description": "Evaluate a math expression. Supports sqrt, sin, cos, log, **, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Math expression e.g. 'sqrt(144) + 2**8'"}
                },
                "required": ["expression"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_media",
            "description": "Get current media playback info (track, artist, playback time, status).",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "control_media",
            "description": "Control media playback: play, pause, toggle, next, prev.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "description": "Action: play, pause, toggle, next, or prev"}
                },
                "required": ["action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_volume",
            "description": "Set system volume (0-100 percent).",
            "parameters": {
                "type": "object",
                "properties": {
                    "percent": {"type": "string", "description": "Volume percent (0-100)"}
                },
                "required": ["percent"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_volume",
            "description": "Get current system volume level.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "music_search",
            "description": "Look up a song or album: release date, artist, album, genre. Use this for ANY music-related question (release date, album info, track info, lyrics). Better than web_search for music.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Song or album search e.g. 'I Saw Your Face Malcolm Todd' or 'Heaven Or Hell Don Toliver'"},
                    "get_lyrics": {"type": "boolean", "description": "Set to true if the user asks for the lyrics of the song. IMPORTANT: If you fetch lyrics, you MUST print the full lyrics in your response. Do not summarize or provide snippets."}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_stats",
            "description": "Get computer system statistics (CPU usage, RAM usage, Disk space, and Battery). Use this when asked about computer performance or stats.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_url",
            "description": "Fetch and read the text content of a webpage/URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The full URL to read"}
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_home",
            "description": "List all files currently in your home directory.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file in your home directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Name of the file to read"}
                },
                "required": ["filename"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write or overwrite a file in your home directory with new content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Name of the file to write"},
                    "content": {"type": "string", "description": "The text content to write to the file"}
                },
                "required": ["filename", "content"]
            }
        }
    }
]

# Pretty-printed tool list shown by the ;tools command
TOOLS_DISPLAY = f"""
{C_MAG}╔══════════════════════════════════════════════════════╗
║                CYRA  —  TOOLS                        ║
╠══════════════════════════════════════════════════════╣
║  {C_YELLOW}get_time{C_MAG}           current date & time (timezone)   ║
║  {C_YELLOW}get_weather{C_MAG}        weather for any city (wttr.in)   ║
║  {C_YELLOW}web_search{C_MAG}         search the web for info          ║
║  {C_YELLOW}wiki_search{C_MAG}        wikipedia summary                ║
║  {C_YELLOW}music_search{C_MAG}       song/album info, dates & lyrics  ║
║  {C_YELLOW}calc{C_MAG}               math expression evaluator        ║
║  {C_YELLOW}get_media{C_MAG}          current media playback info      ║
║  {C_YELLOW}control_media{C_MAG}      control playback (play/pause)    ║
║  {C_YELLOW}set_volume{C_MAG}         set system volume (0-100%)       ║
║  {C_YELLOW}get_volume{C_MAG}         get current volume level         ║
║  {C_YELLOW}get_system_stats{C_MAG}   get computer CPU/RAM/Battery     ║
║  {C_YELLOW}read_url{C_MAG}           fetch text content from a URL    ║
║  {C_YELLOW}list_home{C_MAG}          list files in home directory     ║
║  {C_YELLOW}read_file{C_MAG}          read text from a local file      ║
║  {C_YELLOW}write_file{C_MAG}         write or overwrite a local file  ║
╚══════════════════════════════════════════════════════╝{C_RESET}"""


# ── Tool implementations ─────────────────────────────────────────────────────

def tool_get_time(timezone=None):
    """Get current local date and time, optionally in a specific timezone."""
    if timezone:
        try:
            import zoneinfo
            now = datetime.datetime.now(zoneinfo.ZoneInfo(timezone))
        except Exception:
            now = datetime.datetime.now()
    else:
        now = datetime.datetime.now()
    return now.strftime("%A, %d %B %Y — %I:%M:%S %p %Z").strip()


def tool_get_weather(location):
    """Fetch current weather from wttr.in (free, no API key needed)."""
    try:
        url = f"https://wttr.in/{urllib.parse.quote(location)}?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "Cyra/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        cur = data["current_condition"][0]
        area = data["nearest_area"][0]
        city = area["areaName"][0]["value"]
        country = area["country"][0]["value"]
        return (f"{city}, {country}: {cur['weatherDesc'][0]['value']}, "
                f"{cur['temp_C']}°C (feels {cur['FeelsLikeC']}°C), "
                f"humidity {cur['humidity']}%, wind {cur['windspeedKmph']} km/h")
    except Exception as e:
        return f"weather fetch failed: {e}"


def _ddg_html_search(query):
    """Scrape DuckDuckGo HTML lite for plain-text result snippets."""
    try:
        url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)
        if not snippets:
            snippets = re.findall(r'result__snippet[^>]*>(.*?)<', html, re.DOTALL)
        if snippets:
            clean = re.sub(r'<[^>]+>', '', snippets[0])
            clean = re.sub(r'\s+', ' ', clean).strip()
            if clean:
                return clean[:500].rsplit(' ', 1)[0] + ('…' if len(clean) > 500 else '')
    except Exception:
        pass
    return None


def _wiki_is_relevant(page_title, query):
    """Check that the Wikipedia page title shares significant words with the query."""
    stop = {"the", "a", "an", "of", "in", "on", "by", "for", "and", "or",
            "is", "was", "are", "from", "to", "at", "with", "its", "it"}
    query_words = {w.lower() for w in re.split(r'\W+', query) if len(w) > 2 and w.lower() not in stop}
    title_words = {w.lower() for w in re.split(r'\W+', page_title) if len(w) > 2 and w.lower() not in stop}
    return bool(query_words & title_words)


def tool_wiki_search(query):
    """Search Wikipedia via the MediaWiki API and return a summary of the best match."""
    try:
        # Find the best matching page title
        search_url = (
            "https://en.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={urllib.parse.quote(query)}&srlimit=3&format=json"
        )
        req = urllib.request.Request(search_url, headers={"User-Agent": "Cyra/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            search_data = json.loads(resp.read().decode())
        results = search_data.get("query", {}).get("search", [])
        if not results:
            return f"wiki search failed: no results for '{query}'"

        page_title = None
        for r in results:
            if _wiki_is_relevant(r["title"], query):
                page_title = r["title"]
                break
        if not page_title:
            return f"wiki search failed: no relevant Wikipedia page for '{query}'"

        # Fetch the page summary
        summary_url = (
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(page_title)}"
        )
        req2 = urllib.request.Request(summary_url, headers={"User-Agent": "Cyra/1.0"})
        with urllib.request.urlopen(req2, timeout=8) as resp2:
            data = json.loads(resp2.read().decode())
        extract = data.get("extract", "No summary found.")
        if len(extract) > 500:
            extract = extract[:500].rsplit(" ", 1)[0] + "…"
        return f"{data.get('title', page_title)}: {extract}"
    except Exception as e:
        return f"wiki search failed: {e}"


def tool_web_search(query):
    """Search the web. Tries DDG instant answers → DDG HTML scrape → Wikipedia."""
    # 1. DuckDuckGo Instant Answer API
    try:
        url = f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}&format=json&no_html=1&skip_disambig=1"
        req = urllib.request.Request(url, headers={"User-Agent": "Cyra/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        result = None
        if data.get("Answer"):
            result = data["Answer"]
        elif data.get("AbstractText") and data["AbstractText"].strip():
            result = data["AbstractText"]
        elif data.get("Definition") and data["Definition"].strip():
            result = data["Definition"]
        elif data.get("RelatedTopics"):
            topics = [t for t in data["RelatedTopics"] if isinstance(t, dict) and t.get("Text")]
            if topics:
                result = topics[0]["Text"]
        if result:
            if len(result) > 500:
                result = result[:500].rsplit(" ", 1)[0] + "…"
            return result
    except Exception:
        pass

    # 2. DuckDuckGo HTML scrape (better for current events)
    html_result = _ddg_html_search(query)
    if html_result:
        return html_result

    # 3. Wikipedia fallback (good for static knowledge)
    wiki_result = tool_wiki_search(query)
    if not wiki_result.startswith("wiki search failed"):
        return wiki_result

    return f"[No information found for: {query}]"


def tool_calc(expression):
    """Safely evaluate a math expression using only math module functions."""
    allowed = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
    allowed.update({"abs": abs, "round": round, "int": int, "float": float})
    try:
        return str(eval(expression, {"__builtins__": {}}, allowed))
    except Exception as e:
        return f"calc error: {e}"


def tool_get_media():
    """Get current media playback info from Windows SMTC."""
    return windows_media.get_media_info_sync()


def tool_control_media(action):
    """Control media playback (play/pause/next/prev)."""
    return windows_media.control_media_sync(action)


def tool_set_volume(percent):
    """Set system volume (0-100%)."""
    return windows_media.set_volume(percent)


def tool_get_volume():
    """Get current system volume level."""
    return windows_media.get_volume()


def tool_music_search(query, get_lyrics=False):
    """Look up song/album info. Tries iTunes Search API first, MusicBrainz as fallback."""
    # 1. iTunes Search API (best for release dates, very comprehensive)
    try:
        itunes_url = (
            f"https://itunes.apple.com/search?term={urllib.parse.quote(query)}"
            "&entity=song&limit=5&country=US"
        )
        req = urllib.request.Request(itunes_url, headers={"User-Agent": "Cyra/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        results = data.get("results", [])
        if results:
            query_lower = query.lower()
            query_words = [w for w in re.split(r'\W+', query_lower) if w]
            # Score each result by query word overlap, weighted toward primary artist
            best = None
            for r in results:
                artist = r.get("artistName", "").lower()
                track = r.get("trackName", "").lower()
                score = sum(1 for w in query_words if w in artist or w in track)
                artist_clean = re.sub(r'\s*&.*', '', artist).strip()
                artist_clean = re.sub(r'\s*&.*', '', artist).strip()
                if any(artist_clean == w for w in query_words):
                    score += 20   # Exact artist name match
                elif any(artist_clean.startswith(w) for w in query_words):
                    score += 10   # Partial artist match
                if best is None or score > best[0]:
                    best = (score, r)
            r = best[1]
            track = r.get("trackName", "Unknown")
            artist = r.get("artistName", "Unknown")
            album = r.get("collectionName", "Unknown")
            release_raw = r.get("releaseDate", "")
            try:
                from datetime import datetime
                release = datetime.fromisoformat(release_raw.replace("Z", "+00:00")).strftime("%B %d, %Y")
            except Exception:
                release = release_raw[:10] if release_raw else "Unknown"
            genre = r.get("primaryGenreName", "")
            parts = [f'"{track}" by {artist}', f'Album: {album}', f'Released: {release}']
            if genre:
                parts.append(f'Genre: {genre}')
            base_info = " | ".join(parts)
            if get_lyrics:
                try:
                    # Try exact match first
                    lrc_url = f"https://lrclib.net/api/get?artist_name={urllib.parse.quote(artist)}&track_name={urllib.parse.quote(track)}"
                    req_lrc = urllib.request.Request(lrc_url, headers={"User-Agent": "Cyra/1.0"})
                    try:
                        with urllib.request.urlopen(req_lrc, timeout=15) as resp_lrc:
                            lrc_data = json.loads(resp_lrc.read().decode())
                            if lrc_data and isinstance(lrc_data, dict) and lrc_data.get("plainLyrics"):
                                return f"{base_info}\n\nLyrics:\n{lrc_data['plainLyrics']}"
                    except urllib.error.HTTPError as e:
                        if e.code != 404: raise e
                    
                    # Fallback to search
                    lrc_url = f"https://lrclib.net/api/search?q={urllib.parse.quote(f'{track} {artist}')}"
                    req_lrc = urllib.request.Request(lrc_url, headers={"User-Agent": "Cyra/1.0"})
                    with urllib.request.urlopen(req_lrc, timeout=12) as resp_lrc:
                        lrc_data = json.loads(resp_lrc.read().decode())
                    if lrc_data and isinstance(lrc_data, list) and lrc_data[0].get("plainLyrics"):
                        lyrics = lrc_data[0]["plainLyrics"]
                        return f"{base_info}\n\nLyrics:\n{lyrics}"
                    return f"{base_info}\n\n(No lyrics found for this track)"
                except Exception as e:
                    return f"{base_info}\n\n(Could not fetch lyrics: {str(e)})"
            return base_info
    except Exception:
        pass

    # 2. MusicBrainz fallback
    try:
        mb_url = (
            f"https://musicbrainz.org/ws/2/recording/"
            f"?query={urllib.parse.quote(query)}&limit=1&fmt=json"
        )
        req = urllib.request.Request(
            mb_url,
            headers={"User-Agent": "Cyra/1.0 (personal assistant; contact@example.com)"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        recordings = data.get("recordings", [])
        if recordings:
            rec = recordings[0]
            title = rec.get("title", "Unknown")
            artists = ", ".join(c["artist"]["name"] for c in rec.get("artist-credit", []) if "artist" in c)
            date = rec.get("first-release-date", "Unknown date")
            releases = rec.get("releases", [])
            album = releases[0].get("title", "") if releases else ""
            parts = [f'"{title}" by {artists}']
            if album:
                parts.append(f'Album: {album}')
            parts.append(f'First released: {date}')
            base_info = " | ".join(parts)
            if get_lyrics:
                try:
                    # Try exact match first
                    lrc_url = f"https://lrclib.net/api/get?artist_name={urllib.parse.quote(artists)}&track_name={urllib.parse.quote(title)}"
                    req_lrc = urllib.request.Request(lrc_url, headers={"User-Agent": "Cyra/1.0"})
                    try:
                        with urllib.request.urlopen(req_lrc, timeout=8) as resp_lrc:
                            lrc_data = json.loads(resp_lrc.read().decode())
                            if lrc_data and isinstance(lrc_data, dict) and lrc_data.get("plainLyrics"):
                                return f"{base_info}\n\nLyrics:\n{lrc_data['plainLyrics']}"
                    except urllib.error.HTTPError as e:
                        if e.code != 404: raise e

                    # Fallback to search
                    lrc_url = f"https://lrclib.net/api/search?q={urllib.parse.quote(f'{title} {artists}')}"
                    req_lrc = urllib.request.Request(lrc_url, headers={"User-Agent": "Cyra/1.0"})
                    with urllib.request.urlopen(req_lrc, timeout=12) as resp_lrc:
                        lrc_data = json.loads(resp_lrc.read().decode())
                    if lrc_data and isinstance(lrc_data, list) and lrc_data[0].get("plainLyrics"):
                        lyrics = lrc_data[0]["plainLyrics"]
                        return f"{base_info}\n\nLyrics:\n{lyrics}"
                    return f"{base_info}\n\n(No lyrics found for this track)"
                except Exception as e:
                    return f"{base_info}\n\n(Could not fetch lyrics: {str(e)})"
            return base_info
    except Exception:
        pass

    return f"[No music info found for: {query}]"


def tool_get_system_stats():
    """Get CPU, RAM, disk, and battery stats via psutil."""
    try:
        cpu = psutil.cpu_percent(interval=0.1)

        mem = psutil.virtual_memory()
        mem_total = mem.total / (1024 ** 3)
        mem_used = mem.used / (1024 ** 3)
        mem_pct = mem.percent

        disk = psutil.disk_usage('C:\\' if os.name == 'nt' else '/')
        disk_total = disk.total / (1024 ** 3)
        disk_free = disk.free / (1024 ** 3)

        stats = [
            f"CPU Usage: {cpu}%",
            f"RAM Usage: {mem_used:.1f}GB / {mem_total:.1f}GB ({mem_pct}%)",
            f"Disk (C:): {disk_free:.1f}GB free of {disk_total:.1f}GB"
        ]

        if hasattr(psutil, "sensors_battery"):
            batt = psutil.sensors_battery()
            if batt:
                plugged = "Plugged In" if batt.power_plugged else "On Battery"
                stats.append(f"Battery: {batt.percent}% ({plugged})")

        return " | ".join(stats)
    except Exception as e:
        return f"Could not get system stats: {e}"


def tool_read_url(url):
    """Fetch clean text content from a URL using Jina's reader API."""
    try:
        req = urllib.request.Request(
            f"https://r.jina.ai/{url}",
            headers={"User-Agent": "Cyra/1.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            text = resp.read().decode('utf-8')

        # Truncate very long pages to save context window
        if len(text) > 15000:
            text = text[:15000] + "\n\n...[Content truncated due to length]..."
        return text
    except Exception as e:
        return f"Failed to read URL {url}: {e}"


# ── Sandboxed file system (restricted to home/ directory) ─────────────────────

def _get_home_dir():
    """Get the path to Cyra's sandboxed home directory, creating it if needed."""
    base = os.path.dirname(os.path.abspath(__file__))
    home = os.path.join(os.path.dirname(base), "home")
    os.makedirs(home, exist_ok=True)
    return home


def _resolve_safe_path(filename):
    """Resolve a filename to an absolute path, ensuring it stays inside home/."""
    home = _get_home_dir()
    target = os.path.abspath(os.path.join(home, filename))
    if not target.startswith(home):
        raise ValueError("Access denied. Path must be inside home directory.")
    return target


def tool_list_home():
    """List all files in Cyra's home directory."""
    home = _get_home_dir()
    files = os.listdir(home)
    if not files:
        return "Home directory is empty."
    return "Files in home directory:\n" + "\n".join(f"- {f}" for f in files)


def tool_read_file(filename):
    """Read a file from the home directory. Truncates at 15k chars."""
    try:
        target = _resolve_safe_path(filename)
        with open(target, 'r', encoding='utf-8') as f:
            content = f.read()
            if len(content) > 15000:
                return content[:15000] + "\n...[Truncated]"
            return content
    except Exception as e:
        return f"Failed to read file: {e}"


def tool_write_file(filename, content):
    """Write content to a file in the home directory."""
    try:
        target = _resolve_safe_path(filename)
        with open(target, 'w', encoding='utf-8') as f:
            f.write(content)
        return f"Successfully wrote to {filename}"
    except Exception as e:
        return f"Failed to write file: {e}"


# ── Tool dispatch ─────────────────────────────────────────────────────────────

# Maps tool names to their handler functions
TOOL_MAP = {
    "get_time": lambda a: tool_get_time(**a),
    "get_weather": lambda a: tool_get_weather(**a),
    "web_search": lambda a: tool_web_search(**a),
    "wiki_search": lambda a: tool_wiki_search(**a),
    "music_search": lambda a: tool_music_search(**a),
    "calc": lambda a: tool_calc(**a),
    "get_media": lambda a: tool_get_media(**a),
    "control_media": lambda a: tool_control_media(**a),
    "set_volume": lambda a: tool_set_volume(**a),
    "get_volume": lambda a: tool_get_volume(**a),
    "get_system_stats": lambda a: tool_get_system_stats(**a),
    "read_url": lambda a: tool_read_url(**a),
    "list_home": lambda a: tool_list_home(**a),
    "read_file": lambda a: tool_read_file(**a),
    "write_file": lambda a: tool_write_file(**a),
}


def dispatch_tool(name, args):
    """Look up a tool by name and execute it. Returns None if unknown."""
    fn = TOOL_MAP.get(name)
    return fn(args) if fn else None


# ── Tool call parsing ─────────────────────────────────────────────────────────
# Supports two formats:
#   1. Custom: <tool_call>{"name": "...", "arguments": {...}}</tool_call>
#   2. Gemma native: <|tool_call>call:TOOLNAME{...}<tool_call|>

_TOOL_RE = re.compile(r"<tool_call>(.*?)</tool_call>", re.DOTALL)
_GEMMA_TOOL_RE = re.compile(r"<\|tool_call>call:(\w+)(\{.*?\})<tool_call\|>", re.DOTALL)
_CODE_FENCE_RE = re.compile(r"```[a-zA-Z]*\n?(.*?)```", re.DOTALL)


def _strip_code_fences(text):
    """Remove markdown code fences so tool calls inside them are still detected."""
    return _CODE_FENCE_RE.sub(r"\1", text)


def parse_tool_calls(text):
    """
    Extract valid tool calls from model output.
    Tolerates alternate key names ("name"/"tool"/"function") and
    handles both custom and Gemma native tool call formats.
    """
    cleaned = _strip_code_fences(text)
    calls = []

    # Format 1: <tool_call>{"name": "...", "arguments": {...}}</tool_call>
    for m in _TOOL_RE.finditer(cleaned):
        try:
            data = json.loads(m.group(1).strip())
            name = (
                data.get("name")
                or data.get("tool")
                or data.get("function")
                or ""
            ).strip()
            if not name or name not in TOOL_MAP:
                continue
            args = data.get("arguments") or data.get("parameters") or {}
            if isinstance(args, str):
                args = json.loads(args)
            if not isinstance(args, dict):
                args = {}
            calls.append((name, args))
        except Exception:
            pass

    # Format 2: <|tool_call>call:TOOLNAME{...}<tool_call|>
    for m in _GEMMA_TOOL_RE.finditer(cleaned):
        try:
            name = m.group(1).strip()
            if not name or name not in TOOL_MAP:
                continue
            args = json.loads(m.group(2).strip())
            if not isinstance(args, dict):
                args = {}
            calls.append((name, args))
        except Exception:
            pass

    return calls
