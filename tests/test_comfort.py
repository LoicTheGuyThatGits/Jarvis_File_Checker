"""Game mode, pack my bag, the private journal and tidy Downloads: the rules, the chat commands, the endpoints (and that the
journal and the Downloads stay at the PC), and the cards and Settings in the page."""
import json, os, sys, tempfile, threading, time, http.client, importlib.util
from datetime import date, datetime, timedelta
from pathlib import Path
from http.server import ThreadingHTTPServer
tmp = Path(tempfile.mkdtemp())
from testlib import stage; stage(tmp)
sys.path.insert(0, "app")
import gamemode as gm, bag as bg, journal as jn, tidy as td, proactive as pro

# ---------- game mode: the rules ----------
G = gm.GameMode(tmp / "data" / "gamemode.json")
assert G.observe({"full": True, "app": "Fortnite.exe", "title": "Fortnite"}, 100) is None, "not after one look"
assert G.observe({"full": True, "app": "Fortnite.exe", "title": "Fortnite"}, 111) == "start" and G.active and G.kind == "game" and G.reason == "auto"
assert G.observe({"full": False}, 120) is None and G.active, "a quick Alt+Tab does not end it"
assert G.observe({"full": True, "app": "Fortnite.exe", "title": "Fortnite"}, 125) is None
assert G.observe({"full": False}, 156) == "end" and not G.active
assert "played for less than a minute" in G.ended_text(156, 0, 111) and "held 2 messages" in G.ended_text(4000, 2, 111) and "1 h 04 min" in G.ended_text(111 + 3840, 0, 111)
G2 = gm.GameMode(None)
G2.observe({"full": True, "app": "chrome.exe", "title": "YouTube"}, 0); G2.observe({"full": True, "app": "chrome.exe", "title": "YouTube"}, 11)
assert G2.active and G2.kind == "video" and "watched" in G2.ended_text(100, 0, 11)
assert G2.turn(False, 20) == "end" and G2.snoozed_app == "chrome.exe"
G2.observe({"full": True, "app": "chrome.exe", "title": "YouTube"}, 30); assert not G2.observe({"full": True, "app": "chrome.exe", "title": "YouTube"}, 60), "“off” holds for that app"
G2.observe({"full": False}, 70); G2.observe({"full": False}, 101)
G2.observe({"full": True, "app": "game.exe", "title": "Game"}, 110); assert G2.observe({"full": True, "app": "game.exe", "title": "Game"}, 121) == "start", "works again after"
G3 = gm.GameMode(tmp / "data" / "gm3.json"); G3.set({"ignore": "obs64, Photoshop.exe", "auto": True})
assert G3.config()["ignore"] == ["obs64.exe", "photoshop.exe"]
G3.observe({"full": True, "app": "obs64.exe", "title": "OBS"}, 0); assert G3.observe({"full": True, "app": "OBS64.exe", "title": "OBS"}, 20) is None, "ignored program"
G3.observe({"full": True, "app": "msedge.exe", "title": "Jarvis"}, 30); assert G3.observe({"full": True, "app": "msedge.exe", "title": "Jarvis"}, 50) is None, "not Jarvis itself"
G3.set({"auto": False}); G3.observe({"full": True, "app": "x.exe", "title": "X"}, 60); assert G3.observe({"full": True, "app": "x.exe", "title": "X"}, 80) is None, "auto off"
assert G3.turn(True, 90) == "start" and G3.reason == "manual" and G3.observe({"full": False}, 200) is None and G3.active, "by hand: stays on"
for t, want in [("game mode on", "on"), ("Jarvis, turn on game mode please", "on"), ("I'm gaming", "on"), ("start game mode", "on"), ("game mode off", "off"),
                ("I'm done playing", "off"), ("stop game mode", "off"), ("is game mode on?", "ask"), ("active le mode jeu", "on")]:
    assert gm.command(t) == {"do": want}, t
for t in ("what is a game mode in Minecraft?", "I'm playing football tomorrow", "play a game with me"):
    assert gm.command(t) is None, t
P = pro.Proactive(tmp / "data" / "pro-test.json")
T0 = datetime(2026, 12, 5, 12, 0).timestamp()                         # midday: no quiet hours
P.offer("mail", "m1", "A new email from school.", now=T0); P.offer("events", "e1", "Maths starts in 10 minutes.", urgent=True, now=T0)
m = P.next_message(T0 + 1, urgent_only=True); assert m and "Maths" in m["text"] and "email" not in m["text"]
assert P.next_message(T0 + 2, urgent_only=True) is None and "email" in P.next_message(T0 + 3)["text"], "the rest waits, then comes"

# ---------- pack my bag: the rules ----------
for t, want in [("pack my bag", {"do": "list", "when": None}), ("pack my bag for Monday", {"do": "list", "when": "Monday"}), ("what's left to pack?", {"do": "left"}),
                ("I always bring my keys and my bus pass", {"do": "always", "items": ["keys", "bus pass"]}),
                ("on Friday I need to bring the permission slip", {"do": "once", "items": ["permission slip"], "when": "on Friday"}),
                ("remove the bus pass from my bag", {"do": "remove", "items": ["bus pass"]}), ("my bag is packed", {"do": "packed", "all": True}),
                ("I packed my calculator", {"do": "packed", "items": ["calculator"]})]:
    assert bg.command(t) == want, (t, bg.command(t))
for t in ("remind me to bring my laptop tomorrow", "take my medicine tomorrow", "what do I need to bring tomorrow?", "pack the car for the trip", "I need to pack my sports bag, and what's on tomorrow"):
    assert bg.command(t) is None, t
B = bg.Bag(tmp / "data" / "bag-test.json")
B.add_always(["keys", "Keys", "bus pass"]); assert B.data()["always"] == ["keys", "bus pass"]
mon = date(2026, 12, 7)
B.add_once(mon, ["permission slip"])
items = bg.checklist(B, mon, [{"subject": "Maths", "bring": "calculator, ruler"}, {"subject": "Physics", "bring": "calculator"}, {"subject": "PE", "bring": "sports kit"}], ["French: essay"])
assert [(i["text"], i["why"]) for i in items] == [("calculator", "Maths, Physics"), ("ruler", "Maths"), ("sports kit", "PE"), ("permission slip", "this day only"),
                                                   ("keys", "every school day"), ("bus pass", "every school day"), ("Hand in: French: essay", "due that day")], items
assert [i["text"] for i in bg.checklist(B, date(2026, 12, 12), [], ["x"])] == [], "no school: nothing (not even the always things)"
B.tick(mon, [items[0]["id"]]); assert B.ticked(mon) == {items[0]["id"]} and B.ticked(mon + timedelta(days=1)) == set()
assert B.remove(["bus pass"]) == ["bus pass"] and B.data()["always"] == ["keys"]
now = datetime(2026, 12, 4, 18, 0)                                   # a Friday evening: Monday is next
has = lambda d: d.weekday() < 5
assert bg.pick_day(now, has, set(), lambda d: datetime.combine(d, datetime.min.time()) + timedelta(hours=8)) == date(2026, 12, 7)
assert bg.pick_day(datetime(2026, 12, 7, 7, 0), has, set(), lambda d: datetime.combine(d, datetime.min.time()) + timedelta(hours=8)) == date(2026, 12, 7), "the morning: today"
assert bg.pick_day(now, has, {"2026-12-05"}, None) == date(2026, 12, 5), "a one-off thing on Saturday"

# ---------- the journal: the rules ----------
for t, want in [("journal: Finished the robot!", {"do": "add", "text": "Finished the robot!", "mood": None}), ("Dear diary, great day, mood 5", {"do": "add", "text": "great day", "mood": 5}),
                ("open my journal", {"do": "open"}), ("what did I write in my journal yesterday?", {"do": "read", "when": "yesterday"}),
                ("search my journal for robot", {"do": "search", "q": "robot"}), ("stop asking me about my day", {"do": "nudge", "on": False})]:
    assert jn.command(t) == want, (t, jn.command(t))
for t in ("what's in my diary tomorrow?", "add dentist to my diary on Monday", "what is a journal?", "take a note: buy a journal"):
    assert jn.command(t) is None, t
J = jn.Journal(tmp / "data" / "journal-test.json")
J.add("Morning run.", None, date(2026, 12, 1)); J.add("Evening: finished the robot.", 4, date(2026, 12, 1)); J.add("Café with Léa.", 5, date(2026, 12, 3))
assert J.get(date(2026, 12, 1))["text"] == "Morning run.\n\nEvening: finished the robot." and J.get(date(2026, 12, 1))["mood"] == 4
assert [e["day"] for e in J.search("lea cafe")] == ["2026-12-03"] and [e["day"] for e in J.between(date(2026, 11, 28), date(2026, 12, 2))] == ["2026-12-01"]
assert J.put(date(2026, 12, 3), "") is None and J.get(date(2026, 12, 3)) is None
n = datetime(2026, 12, 5, 21, 0)
assert not J.nudge_due(n) and J.nudge_due(n.replace(hour=21, minute=40)) and not J.nudge_due(n.replace(hour=22)), "once, after 21:30"
assert jn.span_of("on Tuesday", n)[:2] == (date(2026, 12, 1), date(2026, 12, 1)) and jn.span_of("last week", n)[:2] == (date(2026, 11, 28), date(2026, 12, 4))

# ---------- tidy Downloads: the rules ----------
for t, want in [("tidy my downloads", "plan"), ("clean up my downloads folder", "plan"), ("my downloads folder is a mess", "plan"), ("undo the tidy", "undo"), ("put my downloads back", "undo")]:
    assert td.command(t) == {"do": want}, t
assert td.command("download the file") is None and td.command("clean up my temp files") is None
dl = tmp / "Downloads"; dl.mkdir()
old = time.time() - 40 * 86400
for name, body, age in [("notes.pdf", b"same", old), ("notes (1).pdf", b"same", time.time() - 3600), ("setup.exe", b"exe", old), ("fresh.png", b"p", time.time()),
                        ("photo.jpg", b"j", old), ("mystery.xyz", b"?", old), ("film.mp4.crdownload", b"z", old), ("new-setup.msi", b"m", time.time() - 3600)]:
    (dl / name).write_bytes(body); os.utime(dl / name, (age, age))
(dl / "Old stuff").mkdir()
plan = td.plan(dl)
got = {i["name"]: (i["to"], i["group"]) for i in plan["items"]}
assert got == {"notes (1).pdf": ("To delete (Jarvis)", "cleanup"), "notes.pdf": ("Documents", "sort"), "setup.exe": ("To delete (Jarvis)", "cleanup"),
               "photo.jpg": ("Images", "sort"), "new-setup.msi": ("Installers", "sort")}, got
assert plan["skipped_new"] == 1 and plan["busy"] == 1 and plan["left"] == 1 and plan["duplicates"] == 1 and plan["old_installers"] == 1
assert "Nothing has moved yet" in td.summary(plan)
r = td.apply(plan, False, tmp / "data" / "tidy-test.json")
assert r["moved"] == 3 and (dl / "Documents" / "notes.pdf").exists() and (dl / "notes (1).pdf").exists() and (dl / "setup.exe").exists(), "put aside only when asked"
(dl / "photo.jpg").write_bytes(b"another"); assert td.undo(tmp / "data" / "tidy-test.json")["moved_back"] == 3
assert (dl / "notes.pdf").exists() and (dl / "photo (2).jpg").exists() and not (dl / "Documents").exists() and (dl / "Old stuff").is_dir(), "nothing overwritten, empty folders gone"
assert td.undo(tmp / "data" / "tidy-test.json").get("none")

# ---------- in the server ----------
spec = importlib.util.spec_from_file_location("srv", "app/server.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S); S.ROOT = tmp
td_folder = td.downloads_folder; S.tidy_module.downloads_folder = lambda: dl
(dl / "photo (2).jpg").unlink()                                         # photo.jpg itself is now too new to touch
app = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler); threading.Thread(target=app.serve_forever, daemon=True).start(); PORT = app.server_address[1]
def call(path, body=None, phone=False):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60)
    c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
    r = c.getresponse(); return r.status, json.loads(r.read() or b"{}")
def say(text, **extra):
    return call("/api/chat", {"messages": [{"role": "user", "content": text}], **extra})[1]

# the journal: saved, never in the chat history, read back in a card only, never from the phone
d = say("journal: Today I finished the robot and Léa liked it")
assert d.get("private") == "journal" and "robot" not in d["reply"] and S.journal_obj().get(date.today())["text"].startswith("Today I finished the robot")
hist = tmp / "data" / "history"
assert not hist.exists() or "robot" not in "".join(p.read_text(encoding="utf-8", errors="replace") for p in hist.rglob("*") if p.is_file()), "not in the chat history"
d = say("what did I write in my journal today?"); assert "robot" not in d["reply"] and "robot" in d["journal"][0]["text"], d
d = say("search my journal for Léa"); assert len(d["journal"]) == 1
assert say("open my journal")["open"] == "journal"
d = say("journal: from the bus", source="telegram"); assert "stays at the PC" in d["reply"] and "bus" not in S.journal_obj().get(date.today())["text"]
assert call("/api/journal")[0] == 200
S.Handler._from_phone_test = True
orig_init = S.Handler.setup
def phone_setup(self):
    orig_init(self); self._from_phone = True
S.Handler.setup = phone_setup
for path in ("/api/journal", "/api/tidy"):
    assert call(path)[0] == 403, path
assert call("/api/journal", {"day": date.today().isoformat(), "text": "x"})[0] == 403 and call("/api/tidy", {"plan": True})[0] == 403 and call("/api/game", {"active": True})[0] == 403
S.Handler.setup = orig_init
st, d = call("/api/journal", {"day": (date.today() + timedelta(days=2)).isoformat(), "text": "future"}); assert st == 400
st, d = call("/api/journal", {"config": {"time": "25:00"}}); assert st == 400

# pack my bag, with the timetable
tt = S.timetable_obj()
tomorrow = date.today() + timedelta(days=1)
tt.add(tomorrow.weekday(), "08:15", "09:00", "Maths", bring="calculator"); tt.add(tomorrow.weekday(), "10:00", "10:45", "PE", bring="sports kit")
assert "keys" in say("I always bring my keys")["reply"]
d = say("pack my bag for tomorrow")
names = [i["text"] for i in d["bag"]["items"]]
assert names == ["calculator", "sports kit", "keys"], names
assert "calculator" in d["reply"] and "Tick them off" in d["reply"]
d = say("I packed the calculator and my keys"); assert "Still to pack: sports kit" in d["reply"], d["reply"]
st, d = call("/api/bag", {"tick": {"day": tomorrow.isoformat(), "id": [i for i in d["bag"]["items"] if i["text"] == "sports kit"][0]["id"], "done": True}})
assert st == 200 and say("what's left to pack for tomorrow")["reply"].startswith("All packed"), "ticks from the card count"
assert "Bring: calculator (Maths), sports kit (PE), keys." in S.timetable_module.evening_note(tt, datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=19), S.day_off, S.timetable_extras())

# game mode through the chat and the endpoint; what Jarvis says unasked is held and given at the end
assert "already off" in say("game mode off")["reply"]
assert "only be switched on at the PC" in say("game mode on", source="telegram")["reply"] and not S.game_active()
d = say("game mode on"); assert "Game mode is on" in d["reply"] and S.game_active()
assert call("/api/game")[1]["active"] is True
q = __import__("queue").Queue()
with S.SUBSCRIBERS_LOCK: S.SUBSCRIBERS.append(q)
S.publish_event({"type": "proactive", "id": "x1", "text": "Recap time", "chat": True})
S.publish_event({"type": "proactive", "id": "x2", "text": "Bus in 5 minutes", "chat": True, "urgent": True})
got = []
while not q.empty(): got.append(q.get())
assert [e["id"] for e in got] == ["x2"], got
S.awareness_tick()                                                        # does nothing while a game runs (no error either)
d = say("game mode off"); assert "Game mode is off" in d["reply"] and "held 1 message" in d["reply"] and not S.game_active()
got = []
while not q.empty(): got.append(q.get())
assert [e.get("id") for e in got if e["type"] == "proactive"] == ["x1"] and any(e["type"] == "game" and e["active"] is False for e in got), got
st, d = call("/api/game", {"auto": False, "ignore": "obs64"}); assert d["config"]["auto"] is False and d["config"]["ignore"] == ["obs64.exe"]

# journal nudge reaches the PC page only
phone_q = __import__("queue").Queue()
with S.SUBSCRIBERS_LOCK: S.PHONE_SUBSCRIBERS.append(phone_q)
S.journal_obj().set_config({"time": "00:00"}); S.journal_obj().delete(date.today()); S.journal_tick()
got = []
while not q.empty(): got.append(q.get())
assert any(str(e.get("id", "")).startswith("journal-") for e in got) and phone_q.empty(), "the evening question is not sent to the phone"

# tidy Downloads through the chat and the card
assert "at the PC only" in say("tidy my downloads", source="telegram")["reply"]
d = say("tidy my downloads"); assert d["tidy"]["sort"] == 2 and d["tidy"]["cleanup"] == 2 and "Nothing has moved yet" in d["reply"]
assert (dl / "notes.pdf").exists(), "nothing moves before Tidy now"
st, r = call("/api/tidy", {"apply": "wrong", "cleanup": True}); assert st == 400
st, r = call("/api/tidy", {"apply": d["tidy"]["id"], "cleanup": True}); assert st == 200 and r["moved"] == 4 and (dl / "To delete (Jarvis)" / "setup.exe").exists()
assert call("/api/tidy")[1]["undo"]["moved"] == 4
d = say("undo the tidy"); assert "4 files are back" in d["reply"] and (dl / "setup.exe").exists() and not (dl / "To delete (Jarvis)").exists()

# Your data lists the journal
assert any(g["key"] == "journal" for g in call("/api/privacy")[1]["groups"])
print("ok: rules and server")

# ---------- in the page ----------
from playwright.sync_api import sync_playwright
S.journal_obj().put(date.today(), "Today I finished the robot and Léa liked it", 4)
with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(f"http://127.0.0.1:{PORT}/"); pg.evaluate("localStorage.setItem('jarvis-boot-mode','never');localStorage.setItem('jarvis-brief-mode','off')"); pg.reload(); pg.wait_for_timeout(700)
    def send(text):
        n = pg.locator(".message-row.assistant").count()
        pg.fill("#message", text); pg.press("#message", "Enter")
        pg.wait_for_function(f"document.querySelectorAll('.message-row.assistant').length > {n}"); pg.wait_for_timeout(300)
    # a journal entry written in the chat: the saved chat keeps a placeholder, not the words
    send("journal: secret crush on the new song")
    assert "secret crush" not in pg.locator(".message-row.user").last.inner_text() and "Journal entry" in pg.locator(".message-row.user").last.inner_text()
    saved = pg.evaluate("localStorage.getItem('jarvis-chats-v1') || JSON.stringify(Object.keys(localStorage).map(k => localStorage.getItem(k)))")
    assert "secret crush" not in saved, "not in the saved chats"
    send("what did I write in my journal today?")
    card = pg.locator(".journal-card").last; assert "secret crush" in card.inner_text() and "🙂" in card.inner_text()
    card.locator("button").click(); pg.wait_for_selector("#pane-journal:not(.hidden)")
    assert pg.input_value("#journal-day") == date.today().isoformat() and "secret crush" in pg.input_value("#journal-text")
    assert pg.locator(".journal-mood.on").get_attribute("data-mood") == "4"
    pg.fill("#journal-text", "Rewritten: a calm day."); pg.click(".journal-mood[data-mood='5']"); pg.click("#journal-save"); pg.wait_for_timeout(400)
    assert S.journal_obj().get(date.today()) == {**S.journal_obj().get(date.today()), "text": "Rewritten: a calm day.", "mood": 5}
    assert "Rewritten" in pg.locator("#journal-list").inner_text()
    pg.fill("#journal-find", "nothing-like-this"); pg.wait_for_timeout(600); assert "Nothing found" in pg.locator("#journal-list").inner_text()
    pg.click("#settings-close") if pg.locator("#settings-close").count() else pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    # pack my bag: tick in the card
    S.bag_obj().tick(tomorrow, [i["id"] for i in S.bag_card(tomorrow)["items"]], False)
    send("pack my bag for tomorrow")
    bagc = pg.locator(".bag-card").last; assert bagc.locator(".bag-item").count() == 3 and "0 of 3 packed" in bagc.inner_text()
    bagc.locator(".bag-item input").first.check(); pg.wait_for_timeout(400)
    assert "1 of 3 packed" in bagc.inner_text() and len(S.bag_obj().ticked(tomorrow)) == 1
    # tidy Downloads: the card moves nothing until Tidy now, then Undo
    send("tidy my downloads")
    tc = pg.locator(".tidy-card").last; assert "Documents" in tc.inner_text() and (dl / "notes.pdf").exists()
    tc.locator("summary").click(); assert "a copy of notes.pdf" in tc.inner_text()
    tc.locator(".tidy-keep input").uncheck(); tc.get_by_text("Tidy now").click(); pg.wait_for_timeout(600)
    assert (dl / "Documents" / "notes.pdf").exists() and (dl / "setup.exe").exists() and "2 files moved" in tc.inner_text()
    tc.get_by_text("Undo").click(); pg.wait_for_timeout(600); assert (dl / "notes.pdf").exists() and not (dl / "Documents").exists()
    # game mode: the chip shows while it is on, and a click ends it
    send("game mode on"); pg.evaluate("window.dispatchEvent(new CustomEvent('jarvis:game'))"); pg.wait_for_selector("#game-chip:not(.hidden)")
    pg.click("#game-chip"); pg.wait_for_selector("#game-chip.hidden", state="attached"); assert not S.game_active()
    pg.evaluate("window.JarvisUI.openPane('pc')"); pg.wait_for_timeout(400)
    assert pg.is_checked("#game-awareness") and not pg.is_checked("#game-auto") and pg.input_value("#game-ignore") == "obs64.exe"
    pg.check("#game-wake"); pg.wait_for_timeout(300); assert S.game_obj().config()["wake_word"] is True
    pg.evaluate("window.JarvisUI.openPane('school')"); pg.wait_for_timeout(400)
    assert "keys" in pg.locator("#bag-always-list").inner_text()
    pg.fill("#bag-once-item", "swimsuit"); pg.click("#bag-once-add"); pg.wait_for_timeout(300)
    assert any(o["item"] == "swimsuit" for o in S.bag_obj().data()["once"]) and "swimsuit" in pg.locator("#bag-once-list").inner_text()
    pg.click("#bag-show"); pg.wait_for_timeout(300); assert "swimsuit" in pg.locator("#bag-preview").inner_text()
    # Minimal: the chip has a place there too
    pg.evaluate("window.JarvisMinimal && window.JarvisMinimal.apply('minimal')"); pg.wait_for_timeout(300)
    assert pg.evaluate("!!document.querySelector('#m-chips #game-chip') || !window.JarvisMinimal")
    assert not errs, errs
    b.close()
print("ok: page")
