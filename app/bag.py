"""Pack my bag: what goes in your school bag for the next school day, as a list you tick off while you pack.

The list is put together from:
  - what you bring for each subject (the timetable's "for PE I bring my sports kit")
  - what you always bring ("I always bring my keys and my bus pass")
  - one-off things for a day ("on Friday I need to bring the permission slip")
  - homework due that day that is handed in on paper (not what goes in on Google Classroom)

Kept in data/bag.json: the always and one-off things, and which ones you ticked for the day you are packing for
(one-off things are forgotten a week after their day).

    BAG = Bag(path)
    checklist(BAG, day, lessons, due)   -> [{"id", "text", "why"}]
    command(text) -> dict | None        what a chat message asks
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_ARTICLE = re.compile(r"^(?:my|the|a|an|some|our|mon|ma|mes|le|la|les|un|une|des)\s+", re.I)


def clean_item(text: str) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip(" .,;!?\"“”'")
    t = _ARTICLE.sub("", t).strip()
    return t[:60]


def split_items(text: str) -> list[str]:
    """"my calculator, a ruler and my sports kit" -> ["calculator", "ruler", "sports kit"]"""
    parts = re.split(r"\s*(?:,|;|\+|\band\b|\bet\b|&)\s*", str(text or ""), flags=re.I)
    out = []
    for p in parts:
        item = clean_item(p)
        if item and item.lower() not in (o.lower() for o in out):
            out.append(item)
    return out[:12]


def item_id(text: str) -> str:
    return hashlib.sha1(clean_item(text).lower().encode("utf-8")).hexdigest()[:8]


class Bag:
    def __init__(self, path: Path | None):
        self.path = path
        self.lock = threading.Lock()

    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
        except (OSError, ValueError):
            raw = {}
        always = [clean_item(x) for x in raw.get("always", []) if isinstance(x, str) and clean_item(x)][:30]
        once = [{"day": str(o["day"])[:10], "item": clean_item(o["item"])} for o in raw.get("once", [])
                if isinstance(o, dict) and re.fullmatch(r"\d{4}-\d\d-\d\d", str(o.get("day", ""))) and clean_item(o.get("item"))][:60]
        ticks = raw.get("ticks") if isinstance(raw.get("ticks"), dict) else {}
        ticks = {"day": str(ticks.get("day", ""))[:10], "done": [str(x)[:8] for x in ticks.get("done", []) if isinstance(x, str)][:80]}
        return {"always": always, "once": once, "ticks": ticks}

    def _save(self, data: dict) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def data(self, today: date | None = None) -> dict:
        today = today or date.today()
        with self.lock:
            d = self._load()
            d["once"] = sorted((o for o in d["once"] if o["day"] >= (today - timedelta(days=7)).isoformat()), key=lambda o: o["day"])
            return d

    def add_always(self, items: list[str]) -> list[str]:
        with self.lock:
            d = self._load()
            added = []
            for i in items:
                if i.lower() not in (a.lower() for a in d["always"] + added):
                    added.append(i)
            d["always"] = (d["always"] + added)[:30]
            self._save(d)
            return added

    def add_once(self, day: date, items: list[str]) -> list[str]:
        with self.lock:
            d = self._load()
            have = {(o["day"], o["item"].lower()) for o in d["once"]}
            added = []
            for i in items:
                if (day.isoformat(), i.lower()) not in have:
                    have.add((day.isoformat(), i.lower()))
                    added.append(i)
            cutoff = (date.today() - timedelta(days=7)).isoformat()
            d["once"] = [o for o in d["once"] if o["day"] >= cutoff] + [{"day": day.isoformat(), "item": i} for i in added]
            self._save(d)
            return added

    def remove(self, items: list[str], day: date | None = None) -> list[str]:
        """Takes things off the always list and the one-off lists (only that day's when a day is given)."""
        wanted = {i.lower() for i in items}
        gone = []
        with self.lock:
            d = self._load()
            keep = []
            for a in d["always"]:
                (gone if a.lower() in wanted else keep).append(a)
            d["always"] = keep
            keep = []
            for o in d["once"]:
                if o["item"].lower() in wanted and (day is None or o["day"] == day.isoformat()):
                    gone.append(o["item"])
                else:
                    keep.append(o)
            d["once"] = keep
            self._save(d)
        out = []
        for g in gone:
            if g.lower() not in (o.lower() for o in out):
                out.append(g)
        return out

    def ticked(self, day: date) -> set[str]:
        with self.lock:
            t = self._load()["ticks"]
            return set(t["done"]) if t["day"] == day.isoformat() else set()

    def tick(self, day: date, ids: list[str], done: bool = True) -> set[str]:
        with self.lock:
            d = self._load()
            now = set(d["ticks"]["done"]) if d["ticks"]["day"] == day.isoformat() else set()
            now = (now | set(ids)) if done else (now - set(ids))
            d["ticks"] = {"day": day.isoformat(), "done": sorted(now)}
            self._save(d)
            return now


def checklist(bag: Bag, day: date, lessons: list[dict], due: list[str] | None = None) -> list[dict]:
    """Everything to pack for that day, each once: [{"id", "text", "why"}]. `lessons` are the day's lessons (with "bring"),
    `due` the homework handed in that day."""
    found: dict[str, dict] = {}

    def put(text: str, why: str, key: str | None = None):
        k = key or clean_item(text).lower()
        if not k:
            return
        if k in found:
            if why not in found[k]["why"].split(", "):
                found[k]["why"] += ", " + why
            return
        found[k] = {"id": item_id(key or text), "text": text if key else clean_item(text), "why": why}

    d = bag.data(day)
    school = bool(lessons)
    for l in lessons:
        for i in split_items(l.get("bring", "")):
            put(i, l["subject"])
    for o in d["once"]:
        if o["day"] == day.isoformat():
            put(o["item"], "this day only")
    if school:
        for a in d["always"]:
            put(a, "every school day")
        for h in due or []:
            text = "Hand in: " + re.sub(r"\s+", " ", h).strip()[:80]
            put(text, "due that day", key="hand in: " + text.lower())
    return list(found.values())


def extra_items(bag: Bag, day: date, school: bool) -> list[str]:
    """What the timetable's answers add to "Bring:" (the always things on a school day, and the one-off things)."""
    d = bag.data(day)
    once = [o["item"] for o in d["once"] if o["day"] == day.isoformat()]
    return once + ([a for a in d["always"] if a.lower() not in (o.lower() for o in once)] if school else [])


def pick_day(now: datetime, has_lessons, once_days: set[str], first_start=None) -> date | None:
    """The day you are packing for: today if school has not started yet, otherwise the next day with lessons (or with a
    one-off thing to bring) in the coming week."""
    today = now.date()
    if has_lessons(today) and first_start and now < first_start(today):
        return today
    for ahead in range(1, 8):
        day = today + timedelta(days=ahead)
        if has_lessons(day) or day.isoformat() in once_days:
            return day
    return None


def day_from_word(word: str | None, now: datetime) -> date | None:
    w = (word or "").lower().strip()
    w = re.sub(r"^(?:on|for|next|this)\s+", "", w)
    if not w:
        return None
    if w in ("today", "this morning", "aujourd'hui"):
        return now.date()
    if w in ("tomorrow", "demain"):
        return now.date() + timedelta(days=1)
    for i, d in enumerate(DAYS):
        if w.startswith(d[:3]):
            ahead = (i - now.weekday()) % 7
            return now.date() + timedelta(days=ahead or 7)        # "on Monday" said on a Monday: next week's
    return None


def say_day(day: date, today: date) -> str:
    if day == today:
        return "today"
    if day == today + timedelta(days=1):
        return "tomorrow"
    label = day.strftime("%A")
    return label if 0 < (day - today).days < 7 else f"{label} {day.day} {day.strftime('%B')}"


DAYWORD = r"today|tomorrow|(?:on\s+|next\s+|this\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day"


def W(n: str) -> str:
    return rf"(?P<when{n}>{DAYWORD})"


BAG_WORD = r"(?:my\s+)?(?:school\s*)?(?:bag|backpack|rucksack|schoolbag|satchel)"
LIST = re.compile(rf"(?:help\s+me\s+)?pack\s+{BAG_WORD}(?:\s+for\s+{W('a')})?|(?:show\s+|what'?s\s+on\s+)?(?:my\s+)?packing\s+list(?:\s+for\s+{W('b')})?"
                  rf"|what\s+(?:do\s+i\s+(?:need|have)\s+to|should\s+i|must\s+i)\s+pack(?:\s+for\s+{W('c')}|\s+{W('d')})?|what\s+goes\s+in\s+{BAG_WORD}(?:\s+for\s+{W('e')}|\s+{W('f')})?"
                  rf"|(?:show|check)\s+{BAG_WORD}", re.I)
LEFT = re.compile(rf"what'?s\s+(?:left|still)\s+to\s+pack(?:\s+for\s+{W('l')})?|what\s+(?:have\s+i|did\s+i)\s+not\s+packed?(?:\s+yet)?|what\s+(?:did\s+i\s+forget|have\s+i\s+forgotten)(?:\s+to\s+pack)?"
                  rf"|did\s+i\s+(?:pack|forget)\s+(?:everything|anything)|is\s+{BAG_WORD}\s+(?:ready|packed)(?:\s+for\s+{W('m')})?|am\s+i\s+(?:all\s+)?packed", re.I)
ALWAYS = re.compile(rf"i\s+always\s+(?:need\s+to\s+|have\s+to\s+)?(?:bring|pack|take)\s+(?P<items>.+)|always\s+(?:bring|pack)\s+(?P<items2>.+)"
                    rf"|add\s+(?P<items3>.+?)\s+to\s+{BAG_WORD}(?:\s+list)?\s+(?:every\s+(?:school\s+)?day|always|for\s+every\s+day)"
                    rf"|(?:every\s+(?:school\s+)?day|each\s+day)\s*,?\s+i\s+(?:need\s+to\s+|have\s+to\s+)?(?:bring|pack|take)\s+(?P<items4>.+)", re.I)
ONCE = re.compile(rf"{W('')}\s*,?\s+i\s+(?:need\s+to|have\s+to|must|should)\s+(?:bring|pack)\s+(?P<items>.+)"
                  rf"|i\s+(?:need\s+to|have\s+to|must|should)\s+(?:bring|pack)\s+(?P<items2>.+?)\s+{W('2')}"
                  rf"|pack\s+(?P<items3>.+?)\s+(?:for\s+)?(?P<when3>tomorrow|(?:on\s+|next\s+|this\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day)"
                  rf"|add\s+(?P<items4>.+?)\s+to\s+{BAG_WORD}(?:\s+list)?(?:\s+for\s+{W('4')})?", re.I)
REMOVE = re.compile(rf"(?:remove|take|delete)\s+(?P<items>.+?)\s+(?:from|off|out\s+of)\s+{BAG_WORD}(?:\s+list)?|(?:remove|delete)\s+(?P<items3>.+?)\s+from\s+(?:my\s+)?packing\s+list"
                    rf"|i\s+(?:don'?t|do\s+not|no\s+longer)\s+(?:need\s+to\s+|have\s+to\s+)?(?:bring|pack)\s+(?P<items2>.+?)(?:\s+any\s*more)?", re.I)
PACKED = re.compile(rf"(?P<all>{BAG_WORD}\s+is\s+(?:packed|ready)|i'?m\s+all\s+packed|i\s+am\s+all\s+packed|i(?:'ve|\s+have)?\s+packed\s+everything|everything\s+is\s+packed)"
                    rf"|i(?:'ve|\s+have)?\s+packed\s+(?P<items>.+)", re.I)


def command(text: str) -> dict | None:
    t = re.sub(r"^(?:(?:hey\s+)?jarvis[,!.:]?\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|please\s+)?", "", (text or "").strip(), flags=re.I)
    t = re.sub(r"\s+please$", "", t.rstrip(" ?.!"), flags=re.I).strip()
    if re.match(r"remind\s+me\b", t, re.I):
        return None                                              # "remind me to bring…" is a reminder
    if ("?" in (text or "") or re.search(r"\b(?:what|what's|whats|when|where|how|why|who|which|tell|show\s+me|remind)\b", t, re.I)) and not LIST.fullmatch(t) and not LEFT.fullmatch(t):
        return None                                              # a question or a second request: not something to pack
    m = LEFT.fullmatch(t)
    if m:
        when = m.group("whenl") or m.group("whenm")
        return {"do": "left", "when": when} if when else {"do": "left"}
    m = LIST.fullmatch(t)
    if m:
        return {"do": "list", "when": next((v for k, v in m.groupdict().items() if k.startswith("when") and v), None)}
    m = PACKED.fullmatch(t)
    if m:
        return {"do": "packed", "all": True} if m.group("all") else {"do": "packed", "items": split_items(m.group("items"))}
    m = REMOVE.fullmatch(t)
    if m:
        items = split_items(m.group("items") or m.group("items2") or m.group("items3"))
        return {"do": "remove", "items": items} if items else None
    m = ALWAYS.fullmatch(t)
    if m:
        items = split_items(next(g for g in (m.group("items"), m.group("items2"), m.group("items3"), m.group("items4")) if g))
        items = [re.sub(r"\s+(?:to\s+school|every\s+day|each\s+day)$", "", i, flags=re.I) for i in items]
        return {"do": "always", "items": [i for i in items if i]} if items else None
    m = ONCE.fullmatch(t)
    if m:
        items = split_items(next(g for g in (m.group("items"), m.group("items2"), m.group("items3"), m.group("items4")) if g))
        items = [re.sub(r"\s+to\s+school$", "", i, flags=re.I) for i in items]
        when = m.group("when") or m.group("when2") or m.group("when3") or m.group("when4")
        return {"do": "once", "items": [i for i in items if i], "when": when} if items else None
    return None
