import re
import subprocess
import time
from pathlib import Path

from assistant.audio_stream import AudioStream

from assistant.executor_common import (
    BRIGHTNESS_STEP,
    VOLUME_STEP,
    BaseExecutor,
    clamp,
    shell_available,
)
from assistant.parser import APP_MAP

MACOS_APP_MAP: dict[str, str] = {
    **APP_MAP,
    "chrome": "Google Chrome",
    "brave": "Brave Browser",
    "edge": "Microsoft Edge",
    "firefox": "Firefox",
    "notepad": "TextEdit",
    "calculator": "Calculator",
    "terminal": "Terminal",
    "explorer": "Finder",
    "spotify": "Spotify",
    "discord": "Discord",
    "slack": "Slack",
    "code": "Visual Studio Code",
    "vlc": "VLC",
    "obs": "OBS Studio",
    "zoom": "zoom.us",
    "teams": "Microsoft Teams",
    "whatsapp": "WhatsApp",
}


class MacOSExecutor(BaseExecutor):
    def _run_applescript(self, script: str) -> tuple[bool, str]:
        try:
            completed = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                check=False,
                timeout=5,
            )
            if completed.returncode == 0:
                return True, completed.stdout.strip()
            return False, completed.stderr.strip()
        except Exception as e:
            return False, str(e)

    def speak(self, msg: str) -> None:
        """Speak msg via macOS `say`, pausing the mic so Jarvis doesn't
        hear itself and re-trigger commands."""
        stream = AudioStream.get()
        stream.stop()           # mute mic input
        try:
            subprocess.run(["say", msg], check=False)
        finally:
            stream.start()      # resume mic
            stream.flush_queue()  # discard any audio captured during restart

    def speak_async(self, msg: str) -> None:
        """On macOS speak synchronously so the mic is fully paused during
        TTS — prevents Jarvis hearing its own voice before the next wake
        word cycle starts."""
        self.speak(msg)

    def _get_volume(self) -> int:
        ok, out = self._run_applescript("output volume of (get volume settings)")
        if ok and out.isdigit():
            return int(out)
        return 50

    def _is_muted(self) -> bool:
        ok, out = self._run_applescript("output muted of (get volume settings)")
        return ok and out.lower() == "true"

    def volume_up(self) -> str:
        cur = self._get_volume()
        new = clamp(cur + int(VOLUME_STEP * 100), 0, 100)
        self._run_applescript(f"set volume output volume {new}")
        return f"Volume up - {new}%"

    def volume_down(self) -> str:
        cur = self._get_volume()
        new = clamp(cur - int(VOLUME_STEP * 100), 0, 100)
        self._run_applescript(f"set volume output volume {new}")
        return f"Volume down - {new}%"

    def mute_toggle(self) -> str:
        muted = self._is_muted()
        target = "false" if muted else "true"
        self._run_applescript(f"set volume output muted {target}")
        return "Unmuted." if muted else "Muted."

    def brightness_up(self) -> str:
        if shell_available("brightness"):
            ok, out = self._run_applescript('do shell script "brightness -l"')
            if ok:
                matches = re.findall(r"brightness\s+([0-9.]+)", out)
                if matches:
                    try:
                        cur = float(matches[0])
                        new = clamp(cur + BRIGHTNESS_STEP / 100.0, 0.0, 1.0)
                        self._run_applescript(f'do shell script "brightness {new}"')
                        return f"Brightness up - {int(new * 100)}%"
                    except Exception:
                        pass
        # Fallback using AppleScript to trigger key codes 144 (brightness up)
        # and 113 (internal keyboard brightness up)
        self._run_applescript('tell application "System Events" to key code 144')
        self._run_applescript('tell application "System Events" to key code 113')
        return "Brightness increased."

    def brightness_down(self) -> str:
        if shell_available("brightness"):
            ok, out = self._run_applescript('do shell script "brightness -l"')
            if ok:
                matches = re.findall(r"brightness\s+([0-9.]+)", out)
                if matches:
                    try:
                        cur = float(matches[0])
                        new = clamp(cur - BRIGHTNESS_STEP / 100.0, 0.0, 1.0)
                        self._run_applescript(f'do shell script "brightness {new}"')
                        return f"Brightness down - {int(new * 100)}%"
                    except Exception:
                        pass
        # Fallback using AppleScript to trigger key codes 145 (brightness down)
        # and 107 (internal keyboard brightness down)
        self._run_applescript('tell application "System Events" to key code 145')
        self._run_applescript('tell application "System Events" to key code 107')
        return "Brightness decreased."

    def open_app(self, app_key: str | None) -> str:
        if not app_key or app_key not in MACOS_APP_MAP:
            return f"App not recognised: {app_key!r}"
        app_name = MACOS_APP_MAP[app_key]
        try:
            subprocess.Popen(["open", "-a", app_name])
            return f"Opening {app_key}."
        except Exception as e:
            return f"Could not open {app_key}: {e}"

    def open_file(self, path: str | None = None) -> str:
        target = path if path and Path(path).exists() else str(Path.home())
        try:
            subprocess.Popen(["open", target])
            return f"Opening {target}."
        except Exception as e:
            return f"Could not open {target}: {e}"

    def take_screenshot(self) -> str:
        shots_dir = Path.home() / "Pictures" / "Jarvis Screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        fname = shots_dir / f"screenshot_{int(time.time())}.png"
        try:
            subprocess.run(["screencapture", "-x", str(fname)], check=True)
            return f"Screenshot saved to {fname}"
        except Exception as e:
            return f"Screenshot error: {e}"

    def lock_screen(self) -> str:
        try:
            subprocess.run(["pmset", "displaysleepnow"], check=True)
            return "Locking screen."
        except Exception as e:
            return f"Lock screen error: {e}"

    def shutdown_pc(self) -> str:
        return "Shutdown command detected, but automatic shutdown is disabled for safety."

    def restart_pc(self) -> str:
        return "Restart command detected, but automatic restart is disabled for safety."
