"""
Windows media control module.

Provides media playback info via PowerShell SMTC (System Media Transport Controls),
playback control via Windows virtual media keys, and volume control via pycaw/nircmd.
Compatible with Python 3.11+ — no winrt dependency required.
"""

import subprocess
import json
import os
import ctypes


# ── Windows virtual key codes for media keys ──────────────────────────────────

VK_MEDIA_PLAY_PAUSE = 0xB3
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002


def _press_media_key(vk_code):
    """Simulate a media key press/release via the Windows API. No admin required."""
    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY, 0)
    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)


def _find_nircmd():
    """Locate nircmd.exe in the voice/ folder or on system PATH."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    local_path = os.path.join(base_dir, "voice", "nircmd.exe")
    if os.path.exists(local_path):
        return local_path
    try:
        result = subprocess.run(
            ["where", "nircmd.exe"],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=2
        )
        if result.returncode == 0 and result.stdout and result.stdout.strip():
            return result.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return None


# ── Media info (via PowerShell SMTC) ──────────────────────────────────────────

def get_media_info_sync():
    """
    Get current media playback info using Windows SMTC via PowerShell.
    Works with Spotify, VLC, Windows Media Player, Apple Music, etc.
    Uses a WinRT async bridge compatible with PowerShell 5.1.
    """
    try:
        ps_script = '''
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime

    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and
        $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]

    Function Await($WinRtTask, $ResultType) {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(-1) | Out-Null
        $netTask.Result
    }

    [void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]

    $manager = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
    $session = $manager.GetCurrentSession()

    if ($session) {
        $props = Await ($session.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
        $timeline = $session.GetTimelineProperties()
        $playback = $session.GetPlaybackInfo()

        $info = @{
            title = [string]$props.Title
            artist = [string]$props.Artist
            album = [string]$props.AlbumTitle
            status = $playback.PlaybackStatus.ToString()
            position = [long]$timeline.Position.TotalMilliseconds
            duration = [long]$timeline.EndTime.TotalMilliseconds
        }

        $info | ConvertTo-Json -Compress
    }
} catch {
    Write-Error $_.Exception.Message
}
'''
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8
        )

        stdout = result.stdout or ""
        if result.returncode != 0 or not stdout.strip():
            return "No media currently playing"

        try:
            info = json.loads(stdout.strip())
        except json.JSONDecodeError:
            return "No media currently playing"

        title = info.get("title") or "Unknown"
        artist = info.get("artist") or "Unknown"
        status_str = info.get("status", "Unknown")
        position_ms = int(info.get("position", 0))
        duration_ms = int(info.get("duration", 0))

        # Format timestamps as mm:ss
        pos_min = position_ms // 60000
        pos_sec = (position_ms % 60000) // 1000
        dur_min = duration_ms // 60000
        dur_sec = (duration_ms % 60000) // 1000

        is_playing = status_str == "Playing"
        status = "> Playing" if is_playing else "|| Paused"

        return (f"{status} | {title} by {artist} "
                f"[{pos_min}:{pos_sec:02d} / {dur_min}:{dur_sec:02d}]")
    except subprocess.TimeoutExpired:
        return "Media info check timed out"
    except Exception as e:
        return f"Media info error: {str(e)[:50]}"


# ── Media playback control ────────────────────────────────────────────────────

def control_media_sync(action):
    """Control media playback using simulated Windows media key presses."""
    try:
        action = action.lower().strip()

        if action in ("play", "pause", "toggle"):
            _press_media_key(VK_MEDIA_PLAY_PAUSE)
            labels = {"play": "Playing", "pause": "Paused", "toggle": "Toggled playback"}
            return labels[action]
        elif action == "next":
            _press_media_key(VK_MEDIA_NEXT_TRACK)
            return "Skipped to next track"
        elif action == "prev":
            _press_media_key(VK_MEDIA_PREV_TRACK)
            return "Skipped to previous track"
        else:
            return f"Unknown action: {action}. Use: play, pause, toggle, next, prev"
    except Exception as e:
        return f"Media control error: {str(e)[:50]}"


# ── Volume control ────────────────────────────────────────────────────────────

def set_volume(percent):
    """Set system volume (0-100%). Tries pycaw first, falls back to nircmd."""
    try:
        vol = max(0, min(100, int(float(percent))))
    except (ValueError, TypeError):
        return "Invalid volume value"

    # Preferred: pycaw (Python COM audio control)
    try:
        from pycaw.pycaw import AudioUtilities
        device = AudioUtilities.GetSpeakers()
        volume = device.EndpointVolume
        volume.SetMasterVolumeLevelScalar(vol / 100.0, None)
        return f"Volume set to {vol}%"
    except ImportError:
        pass
    except Exception:
        pass

    # Fallback: nircmd command-line utility
    nircmd = _find_nircmd()
    if nircmd:
        try:
            # nircmd volume range is 0-65535
            result = subprocess.run(
                [nircmd, "setsysvolume", str(int(vol * 655.35))],
                capture_output=True,
                timeout=2
            )
            if result.returncode == 0:
                return f"Volume set to {vol}%"
        except Exception:
            pass

    return "Volume control unavailable. Install: pip install pycaw comtypes"


def get_volume():
    """Get current system volume (0-100%). Requires pycaw."""
    try:
        from pycaw.pycaw import AudioUtilities
        device = AudioUtilities.GetSpeakers()
        volume = device.EndpointVolume
        level = volume.GetMasterVolumeLevelScalar()
        return f"System volume: {int(level * 100)}%"
    except ImportError:
        pass
    except Exception:
        pass

    return "Volume info unavailable. Install: pip install pycaw comtypes"
