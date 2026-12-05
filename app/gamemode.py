"""Game mode: while a game, a full-screen video or a slideshow is in front, Jarvis keeps quiet and out of the way.

What it does while on (each part can be switched off in Settings > PC & network > Game mode):
  - holds what Jarvis would say unasked (Proactive Jarvis, the evening notes, the coach...) and gives it afterwards;
    only urgent things (an event about to start, a nearly empty battery) and the timers and reminders you set get through
  - pauses screen awareness, so nothing reads the screen while you play
  - frees the memory the local AI model holds on the graphics card, and loads it again afterwards
  - optionally stops listening for "Hey Jarvis" (game voice chat can sound like it)
When it ends Jarvis says how long you played and gives what it held.

It switches itself on when a window fills the screen with no title bar (or Windows says a full-screen app or a
presentation is running) for 10 seconds, and off 30 seconds after that is over. "Game mode on" switches it on by hand
until "game mode off"; "game mode off" during a game keeps it off until that game is closed.

This file holds the rules only (no Windows calls except windows_fullscreen), so it can be tested on its own.

    GM = GameMode(path)
    GM.observe(probe, now) -> "start" | "end" | None     probe: {"full": bool, "app": "game.exe", "title": "..."} or None
    GM.turn(on, now)       -> "start" | "end" | None     by hand
    GM.active, GM.public(), GM.config(), GM.set({...}), GM.ended_text(now, held)
    command(text) -> {"do": "on" | "off" | "ask"} | None
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

DEFAULTS = {"auto": True, "awareness": True, "free_memory": True, "wake_word": False, "ignore": []}
START_AFTER = 10          # seconds full-screen before it switches on by itself
END_AFTER = 30            # seconds without, before it switches off (a quick Alt+Tab does not end it)
VIDEO_APPS = {"msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe", "opera_gx.exe", "vivaldi.exe", "vlc.exe", "mpc-hc.exe", "mpc-hc64.exe",
              "mpc-be64.exe", "potplayer.exe", "potplayermini64.exe", "wmplayer.exe", "video.ui.exe", "applicationframehost.exe", "netflix.exe", "mpv.exe",
              "disney+.exe", "primevideo.exe", "plex.exe", "kodi.exe"}
SLIDES_APPS = {"powerpnt.exe", "soffice.bin", "simpress.exe"}


def _clean_app(name: str) -> str:
    return re.sub(r"\s+", "", str(name or "").strip().lower())[:60]


class GameMode:
    def __init__(self, path: Path | None):
        self.path = path
        self.lock = threading.Lock()
        self.active = False
        self.reason = ""              # "auto" or "manual"
        self.since = 0.0
        self.app = ""
        self.kind = ""                # "game", "video" or "slides"
        self.full_since = None        # when the current full-screen stretch began
        self.last_full = -1e12
        self.snoozed_app = ""         # "game mode off" during this app: stay off until it is gone
        self.freed = False            # the server unloaded the model (so it loads it again at the end)

    # ---- settings ----
    def config(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
        except (OSError, ValueError):
            raw = {}
        out = dict(DEFAULTS)
        for k in ("auto", "awareness", "free_memory", "wake_word"):
            if isinstance(raw.get(k), bool):
                out[k] = raw[k]
        if isinstance(raw.get("ignore"), list):
            out["ignore"] = [a for a in (_clean_app(x) for x in raw["ignore"][:30]) if a]
        return out

    def set(self, values: dict) -> dict:
        cfg = self.config()
        for k in ("auto", "awareness", "free_memory", "wake_word"):
            if isinstance(values.get(k), bool):
                cfg[k] = values[k]
        if "ignore" in values:
            items = values["ignore"]
            if isinstance(items, str):
                items = re.split(r"[,;\n]+", items)
            if not isinstance(items, list):
                raise ValueError("List the programs to leave alone, separated by commas.")
            clean = []
            for x in items[:30]:
                a = _clean_app(x)
                if a and not a.endswith(".exe") and "." not in a:
                    a += ".exe"
                if a and a not in clean:
                    clean.append(a)
            cfg["ignore"] = clean
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return cfg

    # ---- what is in front ----
    @staticmethod
    def kind_of(app: str, slides: bool = False) -> str:
        a = _clean_app(app)
        if slides or a in SLIDES_APPS:
            return "slides"
        return "video" if a in VIDEO_APPS else "game"

    def _counts(self, probe: dict | None, cfg: dict) -> bool:
        if not probe or not probe.get("full"):
            return False
        app = _clean_app(probe.get("app"))
        if app in cfg["ignore"]:
            return False
        if re.match(r"jarvis\b", str(probe.get("title") or ""), re.I):
            return False                                   # Jarvis's own window made full screen
        return True

    def observe(self, probe: dict | None, now: float | None = None) -> str | None:
        """Called every few seconds with what is in front. Returns "start" or "end" when game mode changes."""
        now = time.time() if now is None else now
        cfg = self.config()
        with self.lock:
            full = self._counts(probe, cfg)
            app = _clean_app((probe or {}).get("app"))
            if full:
                if self.full_since is None:
                    self.full_since = now
                self.last_full = now
            else:
                self.full_since = None
            if self.snoozed_app and (not full or app != self.snoozed_app) and now - self.last_full >= END_AFTER:
                self.snoozed_app = ""                      # that game is over: switching on by itself works again
            if self.active:
                if self.reason == "auto" and now - self.last_full >= END_AFTER:
                    return self._stop()
                if self.reason == "auto" and full and app and app != self.app:
                    self.app, self.kind = app, self.kind_of(app, bool((probe or {}).get("slides")))
                return None
            if cfg["auto"] and full and not self.snoozed_app and now - self.full_since >= START_AFTER:
                return self._start("auto", app, self.kind_of(app, bool((probe or {}).get("slides"))), now)
            return None

    def turn(self, on: bool, now: float | None = None) -> str | None:
        now = time.time() if now is None else now
        with self.lock:
            if on and not self.active:
                return self._start("manual", "", "game", now)
            if on and self.active:
                self.reason = "manual"                     # stays on until "game mode off"
                return None
            if not on and self.active:
                if self.reason == "auto" and self.app:
                    self.snoozed_app = self.app
                return self._stop()
            return None

    def _start(self, reason: str, app: str, kind: str, now: float) -> str:
        self.active, self.reason, self.app, self.kind, self.since = True, reason, app, kind, now
        return "start"

    def _stop(self) -> str:
        self.active = False
        self.full_since = None
        return "end"

    def quiet(self) -> bool:
        return self.active

    def public(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return {"active": self.active, "reason": self.reason if self.active else "", "app": self.app if self.active else "",
                "kind": self.kind if self.active else "", "since": self.since if self.active else None,
                "minutes": int((now - self.since) // 60) if self.active else 0, "config": self.config()}

    # ---- what Jarvis says ----
    def started_text(self) -> str:
        cfg = self.config()
        parts = ["Game mode is on, sir: I will keep quiet and hold anything that is not urgent until you are done"]
        if cfg["free_memory"]:
            parts.append("If the AI model runs on this PC, its memory goes to the game until then")
        return ". ".join(parts) + ". Say “game mode off” to end it."

    def ended_text(self, now: float | None, held: int, since: float) -> str:
        now = time.time() if now is None else now
        verb = {"video": "watched", "slides": "presented"}.get(self.kind, "played")
        mins = max(0, int((now - since) // 60))
        span = (f"{mins // 60} h {mins % 60:02d} min" if mins >= 60 else f"{mins} min") if mins else "less than a minute"
        text = f"Game mode is off, sir. You {verb} for {span}."
        if held:
            text += f" I held {held} message{'s' if held != 1 else ''} for you; here {'they are' if held != 1 else 'it is'}."
        else:
            text += " Nothing came up while you were busy."
        return text


_ON = r"(?:on|in|en)"
COMMAND_ON = re.compile(r"(?:(?:turn|switch|put)\s+on\s+(?:the\s+)?game\s*mode|(?:turn|switch|put)\s+(?:the\s+)?game\s*mode\s+on|(?:start|enable|activate|enter)\s+(?:the\s+)?game\s*mode"
                        r"|game\s*mode(?:\s+on)?|i'?m\s+(?:going\s+to\s+(?:play|game)|about\s+to\s+play|gaming|playing(?:\s+(?:a\s+)?(?:video\s+)?games?)?)(?:\s+now)?"
                        r"|i\s+am\s+(?:gaming|playing(?:\s+(?:a\s+)?(?:video\s+)?games?)?)(?:\s+now)?"
                        r"|(?:active|activer|mets?|lance)\s+(?:le\s+)?mode\s+jeu|mode\s+jeu(?:\s+(?:activé|on))?|je\s+(?:vais\s+)?joue[rs]?(?:\s+(?:à\s+un\s+jeu|aux\s+jeux(?:\s+vidéo)?))?(?:\s+maintenant)?)", re.I)
COMMAND_OFF = re.compile(r"(?:(?:turn|switch|put)\s+off\s+(?:the\s+)?game\s*mode|(?:turn|switch|put)\s+(?:the\s+)?game\s*mode\s+off|(?:stop|end|disable|deactivate|exit|leave|quit|cancel)\s+(?:the\s+)?game\s*mode"
                         r"|game\s*mode\s+off|i'?m\s+(?:done|finished)\s+(?:gaming|playing)|i\s+am\s+(?:done|finished)\s+(?:gaming|playing)|(?:i\s+)?stopped\s+playing"
                         r"|(?:désactive|desactive|désactiver|arrête|arrete|quitte|stoppe)\s+(?:le\s+)?mode\s+jeu|mode\s+jeu\s+(?:off|désactivé)|j['’]ai\s+fini\s+de\s+jouer)", re.I)
COMMAND_ASK = re.compile(r"(?:is|are\s+you\s+in)\s+game\s*mode(?:\s+on)?|game\s*mode\s+status|(?:le\s+)?mode\s+jeu\s+est[- ]il\s+(?:activé|actif)|es[- ]tu\s+en\s+mode\s+jeu", re.I)


def command(text: str) -> dict | None:
    t = re.sub(r"^(?:(?:hey\s+)?jarvis[,!.:]?\s+)?(?:(?:can|could|would)\s+you\s+|please\s+|peux[- ]tu\s+|tu\s+peux\s+)?", "", (text or "").strip(), flags=re.I)
    t = re.sub(r"\s+(?:please|s'il\s+te\s+pla[iî]t|stp)$", "", t.rstrip(" ?.!"), flags=re.I).strip()
    if COMMAND_ASK.fullmatch(t):
        return {"do": "ask"}
    if COMMAND_OFF.fullmatch(t):
        return {"do": "off"}
    if COMMAND_ON.fullmatch(t):
        return {"do": "on"}
    return None


def windows_fullscreen() -> dict:
    """Windows only: whether the window in front fills its screen like a game or a full-screen video does.
    {"full": bool, "slides": bool, "hwnd": int}. A maximised window with a title bar does not count."""
    import ctypes
    from ctypes import wintypes
    user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
    state = ctypes.c_int(0)
    try:
        shell32.SHQueryUserNotificationState(ctypes.byref(state))
    except Exception:
        state.value = 0
    # 2: a full-screen app, 3: a Direct3D full-screen game, 4: presentation mode
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {"full": False, "slides": False, "hwnd": 0}
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return {"full": False, "slides": False, "hwnd": hwnd}            # the desktop itself

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    rect = wintypes.RECT()
    covers = False
    if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        monitor = user32.MonitorFromWindow(hwnd, 2)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            m = info.rcMonitor
            style = user32.GetWindowLongW(hwnd, -16)
            covers = (rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom
                      and (style & 0x00C00000) != 0x00C00000)        # no title bar (WS_CAPTION)
    return {"full": covers or state.value in (2, 3, 4), "slides": state.value == 4, "hwnd": hwnd}
