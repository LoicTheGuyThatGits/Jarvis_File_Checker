"""Your private journal: a few lines about your day, kept only on this PC.

One entry per day (writing again the same day adds to it), with an optional mood from 1 (bad) to 5 (great).
Kept in data/journal.json. It is never sent to the phone or Telegram, never given to the AI model, never put in the chat
history or the training log, and never learned from. Entries read back in the chat are shown in a card beside the answer,
so they are not saved with the chat either.

    J = Journal(path)
    J.add(text, mood, today) / J.put(day, text, mood) / J.delete(day) / J.get(day) / J.entries() / J.search(q) / J.between(a, b)
    command(text, now) -> dict | None
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

MAX_TEXT = 8000
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
DEFAULTS = {"nudge": True, "time": "21:30"}


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(text or "").casefold()) if not unicodedata.combining(c))


class Journal:
    def __init__(self, path: Path | None):
        self.path = path
        self.lock = threading.Lock()

    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
        except (OSError, ValueError):
            raw = {}
        entries = {}
        for day, e in (raw.get("entries") or {}).items():
            if re.fullmatch(r"\d{4}-\d\d-\d\d", str(day)) and isinstance(e, dict) and isinstance(e.get("text"), str) and e["text"].strip():
                mood = e.get("mood")
                entries[day] = {"text": e["text"][:MAX_TEXT], "mood": mood if mood in (1, 2, 3, 4, 5) else None,
                                "at": float(e.get("at") or 0), "edited": float(e.get("edited") or 0)}
        cfg = dict(DEFAULTS)
        if isinstance(raw.get("nudge"), bool):
            cfg["nudge"] = raw["nudge"]
        if re.fullmatch(r"\d{1,2}:\d\d", str(raw.get("time", ""))):
            cfg["time"] = raw["time"]
        return {"entries": entries, **cfg, "nudged": str(raw.get("nudged", ""))[:10]}

    def _save(self, data: dict) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    # ---- entries ----
    def add(self, text: str, mood: int | None = None, day: date | None = None) -> dict:
        """Adds to the day's entry (a new paragraph when there is one already)."""
        text = str(text or "").strip()
        if not text:
            raise ValueError("Write something first.")
        day = day or date.today()
        with self.lock:
            d = self._load()
            old = d["entries"].get(day.isoformat())
            now = time.time()
            if old:
                old["text"] = (old["text"].rstrip() + "\n\n" + text)[:MAX_TEXT]
                old["edited"] = now
                if mood in (1, 2, 3, 4, 5):
                    old["mood"] = mood
                entry = old
            else:
                entry = {"text": text[:MAX_TEXT], "mood": mood if mood in (1, 2, 3, 4, 5) else None, "at": now, "edited": 0}
                d["entries"][day.isoformat()] = entry
            self._save(d)
            return {"day": day.isoformat(), **entry}

    def put(self, day: date, text: str, mood: int | None = None) -> dict | None:
        """Replaces the day's entry (an empty text deletes it)."""
        text = str(text or "").strip()
        with self.lock:
            d = self._load()
            if not text:
                d["entries"].pop(day.isoformat(), None)
                self._save(d)
                return None
            old = d["entries"].get(day.isoformat())
            entry = {"text": text[:MAX_TEXT], "mood": mood if mood in (1, 2, 3, 4, 5) else None, "at": old["at"] if old else time.time(),
                     "edited": time.time() if old else 0}
            d["entries"][day.isoformat()] = entry
            self._save(d)
            return {"day": day.isoformat(), **entry}

    def delete(self, day: date) -> dict | None:
        with self.lock:
            d = self._load()
            gone = d["entries"].pop(day.isoformat(), None)
            self._save(d)
            return {"day": day.isoformat(), **gone} if gone else None

    def get(self, day: date) -> dict | None:
        with self.lock:
            e = self._load()["entries"].get(day.isoformat())
        return {"day": day.isoformat(), **e} if e else None

    def entries(self) -> list[dict]:
        with self.lock:
            items = self._load()["entries"]
        return [{"day": k, **v} for k, v in sorted(items.items(), reverse=True)]

    def between(self, first: date, last: date) -> list[dict]:
        a, b = first.isoformat(), last.isoformat()
        return [e for e in self.entries() if a <= e["day"] <= b]

    def search(self, query: str, limit: int = 30) -> list[dict]:
        words = [w for w in re.findall(r"\w+", fold(query)) if len(w) > 1 or w.isdigit()]
        if not words:
            return []
        return [e for e in self.entries() if all(w in fold(e["text"]) for w in words)][:limit]

    # ---- the evening question ----
    def config(self) -> dict:
        with self.lock:
            d = self._load()
        return {"nudge": d["nudge"], "time": d["time"]}

    def set_config(self, values: dict) -> dict:
        with self.lock:
            d = self._load()
            if isinstance(values.get("nudge"), bool):
                d["nudge"] = values["nudge"]
            if "time" in values:
                m = re.fullmatch(r"\s*(\d{1,2}):(\d\d)\s*", str(values["time"]))
                if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
                    raise ValueError("Give the time as hours:minutes, for example 21:30.")
                d["time"] = f"{int(m.group(1)):02d}:{m.group(2)}"
            self._save(d)
        return {"nudge": d["nudge"], "time": d["time"]}

    def nudge_due(self, now: datetime) -> bool:
        """Once a day after the chosen time (until midnight), when nothing was written that day."""
        with self.lock:
            d = self._load()
            if not d["nudge"] or d["nudged"] == now.date().isoformat() or now.date().isoformat() in d["entries"]:
                return False
            h, m = (int(x) for x in d["time"].split(":"))
            if now < now.replace(hour=h, minute=m, second=0, microsecond=0):
                return False
            d["nudged"] = now.date().isoformat()
            self._save(d)
            return True


def say_day(day: date, today: date) -> str:
    if day == today:
        return f"today ({day.strftime('%A')} {day.day} {day.strftime('%B')})"
    if day == today - timedelta(days=1):
        return f"yesterday ({day.strftime('%A')} {day.day} {day.strftime('%B')})"
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B')}" + (f" {day.year}" if day.year != today.year else "")


def span_of(word: str, now: datetime) -> tuple[date, date, str] | None:
    """“yesterday”, “on Tuesday”, “last week”, “3 December”… -> (first day, last day, how to say it)."""
    w = re.sub(r"\s+", " ", fold(word)).strip(" ?.!")
    w = re.sub(r"^(?:on|for|from|of|in|during)\s+", "", w)
    today = now.date()
    if w in ("today", "aujourd'hui", "aujourdhui"):
        return today, today, "today"
    if w in ("yesterday", "hier"):
        d = today - timedelta(days=1)
        return d, d, "yesterday"
    if w in ("the day before yesterday", "avant-hier", "avant hier"):
        d = today - timedelta(days=2)
        return d, d, "the day before yesterday"
    if w in ("this week", "cette semaine"):
        return today - timedelta(days=today.weekday()), today, "this week"
    if w in ("last week", "the last week", "the past week", "la semaine derniere", "the last 7 days", "the past 7 days"):
        return today - timedelta(days=7), today - timedelta(days=1), "in the last 7 days"
    if w in ("this month", "ce mois-ci", "ce mois"):
        return today.replace(day=1), today, "this month"
    if w in ("last month", "the last month", "the past month", "le mois dernier"):
        return today - timedelta(days=30), today - timedelta(days=1), "in the last 30 days"
    m = re.fullmatch(r"(?:the\s+)?(?:last|past)\s+(\d{1,3})\s+days", w)
    if m:
        n = max(1, min(366, int(m.group(1))))
        return today - timedelta(days=n), today, f"in the last {n} days"
    m = re.fullmatch(r"(?:last\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", w)
    if m:
        back = (today.weekday() - DAYS.index(m.group(1))) % 7
        if w.startswith("last") and back == 0:
            back = 7
        d = today - timedelta(days=back)
        return d, d, say_day(d, today)
    m = re.fullmatch(r"(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([a-z]+)(?:\s+(\d{4}))?|([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", w)
    if m:
        dd, mon, yy = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(5), m.group(4), m.group(6))
        month = next((i + 1 for i, name in enumerate(MONTHS) if mon.startswith(name[:3])), None)
        if month:
            try:
                d = date(int(yy) if yy else today.year, month, int(dd))
                if not yy and d > today:
                    d = d.replace(year=d.year - 1)
                return d, d, say_day(d, today)
            except ValueError:
                return None
    m = re.fullmatch(r"(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?", w)
    if m:
        try:
            y = int(m.group(3)) if m.group(3) else today.year
            d = date(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1)))
            if not m.group(3) and d > today:
                d = d.replace(year=d.year - 1)
            return d, d, say_day(d, today)
        except ValueError:
            return None
    return None


J = r"(?:my\s+)?(?:journal|diary\s+entry|journal\s+entry)"
ADD = re.compile(r"(?:journal|dear\s+(?:diary|journal)|cher\s+journal)\s*[:,–—-]\s*(?P<a>.+)|(?:add|write|put)\s+(?:this\s+)?(?:to|in|into)\s+my\s+journal\s*[:,–—-]?\s*(?:that\s+)?(?P<b>.+)"
                 r"|(?:write|note)\s+in\s+my\s+journal\s+(?:that\s+)?(?P<c>.+)|my\s+journal\s+(?:for\s+)?today\s*[:,–—-]\s*(?P<d>.+)", re.I | re.S)
OPEN = re.compile(r"(?:open|show)\s+(?:me\s+)?my\s+journal|my\s+journal|(?:i\s+want\s+to\s+)?write\s+in\s+my\s+journal|journal", re.I)
READ = re.compile(rf"what\s+did\s+i\s+write\s+in\s+my\s+journal\s+(?P<a>.+)|what\s+did\s+i\s+write\s+(?P<b>.+?)\s+in\s+my\s+journal"
                  rf"|(?:read|show)\s+(?:me\s+)?{J}\s+(?:for|from|of)\s+(?P<c>.+)|(?:read|show)\s+(?:me\s+)?(?P<d>yesterday|today|last\s+\w+day|\w+day)'?s\s+{J}"
                  rf"|(?:read|show)\s+(?:me\s+)?{J}\s+(?P<e>yesterday|today|last\s+week|this\s+week)", re.I)
SEARCH = re.compile(r"(?:search|look\s+through)\s+my\s+journal\s+for\s+(?P<a>.+)|(?:when|what)\s+did\s+i\s+write\s+about\s+(?P<b>.+?)\s+in\s+my\s+journal"
                    r"|(?:find|search(?:\s+for)?)\s+(?P<c>.+?)\s+in\s+my\s+journal|(?:cherche|trouve)\s+(?P<d>.+?)\s+dans\s+mon\s+journal", re.I)
NUDGE_OFF = re.compile(r"(?:stop|don'?t|do\s+not)\s+(?:asking|ask)\s+(?:me\s+)?(?:about\s+my\s+day|how\s+my\s+day\s+was|how\s+was\s+my\s+day)|(?:turn|switch)\s+off\s+(?:the\s+)?journal\s+(?:reminders?|question)", re.I)
NUDGE_ON = re.compile(r"ask\s+me\s+(?:about\s+my\s+day|how\s+my\s+day\s+was)(?:\s+(?:every|each)\s+(?:evening|night))?|(?:turn|switch)\s+on\s+(?:the\s+)?journal\s+(?:reminders?|question)", re.I)
_MOOD = re.compile(r"[\s,.;]*\(?\s*mood\s*[:=]?\s*([1-5])(?:\s*/\s*5)?\s*\)?\s*$", re.I)


def command(text: str) -> dict | None:
    raw = (text or "").strip()
    t = re.sub(r"^(?:(?:hey\s+)?jarvis[,!.:]?\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|please\s+)?", "", raw, flags=re.I)
    m = ADD.fullmatch(t)
    if m:
        body = next(g for g in m.groups() if g).strip()
        mood = None
        mm = _MOOD.search(body)
        if mm:
            mood, body = int(mm.group(1)), body[:mm.start()].rstrip()
        return {"do": "add", "text": body, "mood": mood} if body else None
    t = t.rstrip(" ?.!")
    if NUDGE_OFF.fullmatch(t):
        return {"do": "nudge", "on": False}
    if NUDGE_ON.fullmatch(t):
        return {"do": "nudge", "on": True}
    m = SEARCH.fullmatch(t)
    if m:
        return {"do": "search", "q": next(g for g in m.groups() if g).strip(" “”\"'")}
    m = READ.fullmatch(t)
    if m:
        return {"do": "read", "when": next(g for g in m.groups() if g)}
    if OPEN.fullmatch(t):
        return {"do": "open"}
    return None


def preview(text: str, n: int = 90) -> str:
    one = re.sub(r"\s+", " ", text).strip()
    return one if len(one) <= n else one[: n - 1].rstrip() + "…"
