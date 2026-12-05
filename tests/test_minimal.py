"""The Minimal interface: the Settings switch (saved, applied before the first paint), the same conversation, draft, chats and
modes moved between the two layouts, the status line and the reactor, the speaking pulse (words, loudness, or the steady
fallback), the system column, the countdown line, colour styles, a narrow window, contrast, and Classic left as it was."""
import json, os, sys, tempfile, threading, time, importlib.util, re, urllib.request
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
tmp = Path(tempfile.mkdtemp())
from testlib import stage; stage(tmp)
asked = []
class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(json.dumps({"object": "list", "data": [{"id": "llama3.2:3b"}]}).encode())
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); asked.append(body)
        time.sleep(1.2)                                                     # long enough to see "Thinking…"
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": "Plants turn light into sugar, sir."}}]}) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()
fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=fake.serve_forever, daemon=True).start()
for k in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "JARVIS_CLOUD_API_KEY", "JARVIS_PROVIDER"): os.environ.pop(k, None)
os.environ["JARVIS_LOCAL_BASE_URL"] = f"http://127.0.0.1:{fake.server_address[1]}/v1"
sys.path.insert(0, "app")
spec = importlib.util.spec_from_file_location("srv", "app/server.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S); S.ROOT = tmp
reading = {"cpu": 23.0}
S.system_snapshot = lambda: {"cpu": reading["cpu"], "ram": {"used_gb": 6.2, "total_gb": 16.0, "percent": 39.0},
                             "gpu": {"util": 92.0, "mem_used_mb": 2900, "mem_total_mb": 8192, "name": "RTX"}}
app = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler); threading.Thread(target=app.serve_forever, daemon=True).start(); PORT = app.server_address[1]
urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/api/countdowns", data=json.dumps({"name": "Christmas vacation", "start": "2099-12-19", "end": "2100-01-04"}).encode(), headers={"Content-Type": "application/json"})).read()

CONTRAST = """(pairs)=>{
  const rgb=c=>{const m=c.match(/rgba?\\(([^)]+)\\)/);if(m)return m[1].split(',').slice(0,3).map(Number);
    const n=c.match(/color\\(srgb ([\\d.]+) ([\\d.]+) ([\\d.]+)/);return n?[+n[1]*255,+n[2]*255,+n[3]*255]:null};
  const lum=a=>{const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(a[0])+.7152*f(a[1])+.0722*f(a[2])};
  const bg=rgb(getComputedStyle(document.querySelector('.m-shell')).backgroundColor);
  return pairs.map(sel=>{const el=document.querySelector(sel);const c=rgb(getComputedStyle(el).color);const a=lum(c),b=lum(bg);return [sel,+((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(2)]});
}"""
TEXTS = ["#m-status", ".m-label", "#m-voice", ".m-clock", ".m-word", "#m-new", "#m-delete", ".m-count", ".m-stat-head span"]
from playwright.sync_api import sync_playwright
errs = []
with sync_playwright() as pw:
    br = pw.chromium.launch()
    ctx = br.new_context(viewport={"width": 1440, "height": 900})
    ctx.route("**/fonts.googleapis.com/**", lambda r: r.abort())
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(f"http://127.0.0.1:{PORT}/"); pg.evaluate("localStorage.setItem('jarvis-boot-mode','never');localStorage.setItem('jarvis-brief-mode','off')"); pg.reload(); pg.wait_for_timeout(600)
    # ---------- Classic by default, untouched ----------
    assert pg.get_attribute("html", "data-ui") is None and pg.is_hidden("#m-shell") and pg.is_visible(".shell")
    assert pg.evaluate("document.getElementById('conversation').parentNode.classList.contains('main-pane') && document.getElementById('composer').parentNode.classList.contains('main-pane')")
    classic_box = pg.evaluate("JSON.stringify(document.getElementById('composer').getBoundingClientRect())")
    # ---------- switch in Settings, with a draft and Voice on ----------
    pg.fill("#message", "half a thought"); pg.click("#voice-toggle"); assert pg.get_attribute("#voice-toggle", "aria-pressed") == "true"
    pg.evaluate("window.JarvisUI.openPane('look')")
    LOOK = "(()=>{const p=getComputedStyle(document.getElementById('settings')),t=getComputedStyle(document.querySelector('.settings-tab'));return [p.borderTopLeftRadius,t.textTransform,p.backgroundImage==='none']})()"
    assert pg.evaluate(LOOK)[:2] == ["0px", "uppercase"], "Classic's Settings as before"
    pg.select_option("#ui-mode", "minimal")
    assert pg.evaluate(LOOK) == ["18px", "none", True], "Settings take Minimal's look"
    pg.click("#settings-close")
    assert pg.get_attribute("html", "data-ui") == "minimal" and pg.is_visible("#m-shell") and pg.is_hidden(".shell")
    assert pg.evaluate("document.getElementById('conversation').parentNode.id") == "m-log" and pg.evaluate("document.getElementById('composer').parentNode.id") == "m-input-slot"
    assert pg.input_value("#message") == "half a thought", "the draft comes along"
    assert pg.text_content("#m-voice") == "Voice on" and pg.get_attribute("#m-voice", "aria-pressed") == "true"
    assert pg.evaluate("document.activeElement.id") == "m-settings", "closing Settings lands on Minimal's Settings button"
    assert pg.evaluate("localStorage.getItem('jarvis-ui-mode')") == "minimal"
    # saved, and applied before the page is drawn
    pg.reload(); pg.wait_for_timeout(800)
    assert pg.evaluate("document.documentElement.dataset.ui") == "minimal" and pg.is_visible("#m-reactor")
    pg.evaluate("localStorage.setItem('x-early', document.documentElement.outerHTML.slice(0, 50))")
    assert pg.is_visible("#m-empty") and pg.text_content("#m-empty") == "How can I help?"
    # ---------- mic and send are labelled, Enter sends ----------
    assert pg.get_attribute("#mic", "aria-label") and pg.get_attribute("#composer .send-button", "aria-label") == "Send message"
    pg.fill("#message", "Explain photosynthesis"); pg.keyboard.press("Enter")
    pg.wait_for_function("document.getElementById('m-status').textContent === 'Thinking…'", timeout=3000)
    assert pg.get_attribute("#m-reactor", "data-state") == "busy"
    pg.wait_for_selector("#m-log .message-row.assistant .bubble", timeout=8000); pg.wait_for_function("document.getElementById('m-status').textContent === ''")
    assert pg.is_hidden("#m-empty") and pg.get_attribute("#m-reactor", "data-state") == "idle"
    user_style = pg.evaluate("(()=>{const b=document.querySelector('#m-log .user .bubble'),s=getComputedStyle(b);return [s.textAlign,s.backgroundColor,s.borderTopWidth]})()")
    assert user_style[0] == "right" and user_style[1] in ("rgba(0, 0, 0, 0)", "transparent") and user_style[2] == "0px", user_style
    bub = pg.evaluate("(()=>{const s=getComputedStyle(document.querySelector('#m-log .assistant .bubble'));return [s.borderTopLeftRadius,s.borderBottomLeftRadius,s.backgroundColor,s.fontWeight]})()")
    assert bub[0] == "18px" and bub[1] == "4px" and bub[2] == "rgb(11, 30, 38)" and bub[3] == "300", bub
    assert pg.evaluate("getComputedStyle(document.getElementById('m-log')).scrollbarWidth") == "none"
    # the thinking bubble: Classic's indicator as three 7px accent dots
    pg.evaluate("document.getElementById('thinking').classList.remove('hidden')")
    dots = pg.evaluate("[...document.querySelectorAll('#thinking span')].map(s=>{const c=getComputedStyle(s);return [c.width,c.borderRadius,c.animationName,c.animationDelay]})")
    assert len(dots) == 3 and all(d[0] == "7px" and d[2] == "m-dot" for d in dots) and dots[1][3] == "0.16s", dots
    pg.evaluate("document.getElementById('thinking').classList.add('hidden')")
    # ---------- the speaking pulse ----------
    pg.evaluate("document.documentElement.setAttribute('data-speaking','')"); pg.wait_for_timeout(250)
    assert pg.get_attribute("#m-reactor", "data-state") == "speaking" and pg.text_content("#m-status") == "Speaking…"
    pg.evaluate("window.dispatchEvent(new Event('jarvis:speech-beat'))"); assert pg.evaluate("window.JarvisMinimal.level()") >= 0.55, "a word is a beat"
    pg.evaluate("window.dispatchEvent(new CustomEvent('jarvis:speech-level',{detail:{level:.8}}))"); assert abs(pg.evaluate("window.JarvisMinimal.level()") - 0.8) < 0.01, "real loudness"
    assert "scale(" in pg.evaluate("getComputedStyle(document.querySelector('.m-core')).transform") or pg.evaluate("getComputedStyle(document.querySelector('.m-core')).transform") != "none"
    seen = set()
    pg.wait_for_timeout(700)                                   # no word and no loudness for a while: the steady beat takes over
    for _ in range(12): seen.add(round(pg.evaluate("window.JarvisMinimal.level()"), 2)); pg.wait_for_timeout(60)
    assert len(seen) >= 3, seen
    pg.evaluate("document.documentElement.removeAttribute('data-speaking')"); pg.wait_for_timeout(250)
    assert pg.get_attribute("#m-reactor", "data-state") == "idle" and pg.evaluate("window.JarvisMinimal.level()") == 0
    # ---------- the system column and the countdown ----------
    pg.wait_for_function("document.querySelectorAll('.m-stat').length === 4", timeout=5000)
    heads = pg.locator(".m-stat-head").all_inner_texts()
    assert [h.split("\n")[0] for h in heads] == ["CPU", "GPU", "RAM", "VRAM"] and "6.2 GB" in heads[2] and "2.8 GB" in heads[3], heads
    gpu_col = pg.evaluate("getComputedStyle(document.querySelector('[data-k=gpu] .m-stat-head span:last-child')).color")
    cpu_col = pg.evaluate("getComputedStyle(document.querySelector('[data-k=cpu] .m-stat-head span:last-child')).color")
    assert gpu_col == "rgb(255, 90, 90)" and cpu_col == "rgb(56, 214, 245)", (gpu_col, cpu_col)
    assert "usage over time, now 92 percent, high" in pg.get_attribute("[data-k=gpu] svg", "aria-label")
    reading["cpu"] = 95.0; pg.wait_for_function("getComputedStyle(document.querySelector('[data-k=cpu] .m-stat-head span:last-child')).color === 'rgb(255, 90, 90)'", timeout=5000)
    assert re.fullmatch(r"\d+ days to Christmas vacation", pg.text_content("#m-count")), pg.text_content("#m-count")
    assert pg.evaluate("getComputedStyle(document.querySelector('#m-count b')).color") == "rgb(56, 214, 245)"
    # clock
    assert re.fullmatch(r"\d\d:\d\d", pg.text_content("#m-time")) and pg.text_content("#m-date")
    # ---------- chats: new, delete (with Undo), select ----------
    n_before = pg.locator("#chat-list .chat-item").count()
    pg.click("#m-new"); assert pg.is_visible("#m-empty")
    pg.fill("#message", "second chat"); pg.keyboard.press("Enter"); pg.wait_for_function("document.querySelectorAll('#m-log .assistant .bubble').length===1", timeout=8000)
    assert pg.locator("#chat-list .chat-item").count() == n_before + 1
    pg.click("#m-delete"); assert pg.is_visible("#undo-toast") and pg.evaluate("document.getElementById('undo-toast').parentNode.id") == "m-shell"
    pg.click("#undo-button"); pg.locator("#chat-list .chat-item").first.click()
    active = pg.evaluate("getComputedStyle(document.querySelector('#chat-list .chat-item.active')).color")
    assert active == "rgb(56, 214, 245)", active
    # ---------- computer mode and calls press Classic's buttons ----------
    pg.click("#m-computer"); pg.wait_for_timeout(200)
    assert pg.get_attribute("#computer-mode", "aria-pressed") == "true" and pg.text_content("#m-computer") == "Computer on"
    pg.click("#m-computer"); pg.wait_for_timeout(200); assert pg.get_attribute("#computer-mode", "aria-pressed") == "false"
    pg.click("#m-call"); pg.wait_for_timeout(500)
    if pg.is_visible("#call-screen"):
        assert pg.text_content("#m-call") == "End call" or pg.evaluate("document.getElementById('call-screen').dataset.phase") in ("idle", "ended")
        pg.evaluate("window.JarvisCall && window.JarvisCall.hangup()"); pg.wait_for_timeout(300)
    # ---------- a long chat scrolls inside; the columns and the reactor stay where they are ----------
    top0 = pg.evaluate("document.getElementById('m-reactor').getBoundingClientRect().top")
    pg.evaluate("""()=>{const c=document.getElementById('conversation');for(let i=0;i<30;i++){const r=document.createElement('div');r.className='message-row assistant';
      const b=document.createElement('div');b.className='bubble';b.textContent='A long answer number '+i+' that takes up a line or two of the conversation.';r.append(b);c.append(r)}}""")
    pg.wait_for_timeout(200)
    geo = pg.evaluate("({page:document.scrollingElement.scrollHeight,win:innerHeight,top:document.getElementById('m-reactor').getBoundingClientRect().top,del:document.getElementById('m-delete').getBoundingClientRect().bottom,log:document.getElementById('m-log').scrollHeight>document.getElementById('m-log').clientHeight})")
    assert geo["page"] <= geo["win"] and geo["top"] == top0 and geo["del"] <= geo["win"] and geo["log"], geo
    # the rods: dashes measured in degrees, so every gap is the same
    assert pg.get_attribute(".m-coil circle", "stroke-dasharray") == "27 9" and pg.get_attribute(".m-coil circle", "pathLength") == "360"
    assert pg.get_attribute(".m-arcs circle", "stroke-dasharray") == "72 18" and pg.get_attribute(".m-arcs circle", "pathLength") == "360", "four equal gaps"
    # messages fade out under the reactor: the conversation's mask is clear at the reactor and solid below the status line
    mask = pg.evaluate("getComputedStyle(document.getElementById('m-log')).maskImage || getComputedStyle(document.getElementById('m-log')).webkitMaskImage")
    assert "linear-gradient" in mask and pg.evaluate("parseInt(getComputedStyle(document.getElementById('m-log')).paddingTop)") > 200, mask
    pg.evaluate("document.querySelectorAll('#conversation .message-row.assistant').forEach((r,i)=>{if(r.textContent.startsWith('A long answer'))r.remove()})")
    # ---------- Classic again: everything back where it was ----------
    pg.fill("#message", "keep me")
    pg.evaluate("window.JarvisUI.openPane('look')"); pg.select_option("#ui-mode", "classic"); pg.click("#settings-close")
    assert pg.get_attribute("html", "data-ui") is None and pg.is_visible(".shell") and pg.is_hidden("#m-shell")
    assert pg.evaluate("document.getElementById('conversation').parentNode.classList.contains('main-pane')") and pg.input_value("#message") == "keep me"
    assert pg.evaluate("document.getElementById('chat-list').parentNode.classList.contains('sidebar')") and pg.evaluate("document.getElementById('timer-chip').parentNode.classList.contains('topbar-right')")
    assert pg.get_attribute("#voice-toggle", "aria-pressed") == "true", "Voice stays on"
    assert pg.evaluate("[...document.querySelector('.topbar-right').children].map(e=>e.id).filter(Boolean).slice(0,5).join()") == "timer-chip,game-chip,wake-chip,aware-badge,call-button", "chips back in their order"
    back = json.loads(pg.evaluate("JSON.stringify(document.getElementById('composer').getBoundingClientRect())"))
    assert abs(back["width"] - json.loads(classic_box)["width"]) < 2, "Classic's message box looks as before"
    pg.screenshot(path=str(tmp / "classic.png"))
    # ---------- contrast (default style, then a colour style) ----------
    pg.evaluate("window.JarvisMinimal.apply('minimal')"); pg.wait_for_timeout(300)
    low = [p for p in pg.evaluate(CONTRAST, TEXTS) if p[1] < 4.5]; assert not low, low
    pg.screenshot(path=str(tmp / "minimal.png"))
    for theme, accent in (("stark", "rgb(245, 189, 80)"), ("emerald", "rgb(98, 245, 170)"), ("midnight", "rgb(111, 157, 255)")):
        pg.evaluate("t=>{document.documentElement.setAttribute('data-theme',t)}", theme); pg.wait_for_timeout(150)
        assert pg.evaluate("getComputedStyle(document.getElementById('m-new')).color") == accent, theme
        low = [p for p in pg.evaluate(CONTRAST, TEXTS) if p[1] < 4.5]; assert not low, (theme, low)
    pg.screenshot(path=str(tmp / "minimal-midnight.png"))
    pg.evaluate("document.documentElement.removeAttribute('data-theme')")
    # ---------- narrow window: the columns stack, nothing sideways ----------
    pg.set_viewport_size({"width": 700, "height": 900}); pg.wait_for_timeout(300)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 700
    y = pg.evaluate("['.m-centre','.m-chats','.m-system'].map(s=>document.querySelector(s).getBoundingClientRect().top)")
    assert y[0] < y[1] < y[2], y
    pg.screenshot(path=str(tmp / "minimal-narrow.png"), full_page=True)
    pg.set_viewport_size({"width": 1440, "height": 900})
    # ---------- French menus ----------
    pg.evaluate("fetch('/api/language',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ui:'fr'})})"); pg.wait_for_timeout(300)
    pg.reload(); pg.wait_for_function("document.documentElement.lang === 'fr'"); pg.wait_for_timeout(600)
    assert pg.text_content("#m-voice") != "Voice on" and pg.text_content("#m-empty") != "How can I help?" and "Christmas vacation" in pg.text_content("#m-count")
    br.close()
    # ---------- a natural voice: the reactor follows its real loudness ----------
    import io, math, struct, wave
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
    w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * 220 * i / 16000) * (0.5 + 0.5 * math.sin(2 * math.pi * 3 * i / 16000)))) for i in range(16000 * 2))); w.close()
    WAV = b.getvalue()
    br = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"]); ctx = br.new_context()
    ctx.route("**/fonts.googleapis.com/**", lambda r: r.abort())
    ctx.route("**/api/tts/status", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"cloud": False, "piper": True, "piper_models": ["en_GB-test-medium"], "cloud_voices": ["onyx"]})))
    ctx.route("**/api/tts", lambda r: r.fulfill(status=200, content_type="audio/wav", body=WAV))
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(f"http://127.0.0.1:{PORT}/")
    pg.evaluate("localStorage.setItem('jarvis-boot-mode','never');localStorage.setItem('jarvis-brief-mode','off');localStorage.setItem('jarvis-ui-mode','minimal');localStorage.setItem('jarvis-voice-v1',JSON.stringify({engine:'piper',piperModel:'en_GB-test-medium',on:true}))")
    pg.reload(); pg.wait_for_timeout(1200); pg.click("#m-new")
    pg.evaluate("window.__lv=[];window.addEventListener('jarvis:speech-level',e=>window.__lv.push(e.detail.level));window.__st=new Set();setInterval(()=>window.__st.add(document.getElementById('m-reactor').dataset.state),50)")
    pg.evaluate("window.JarvisVoice.say('Hello there, this is the speaking pulse.')"); pg.wait_for_timeout(1500)
    lv = pg.evaluate("window.__lv"); assert len(lv) > 10 and max(lv) > 0.5 and len(set(round(x, 2) for x in lv)) > 5, lv[:20]
    assert "speaking" in pg.evaluate("[...window.__st]")
    br.close()
assert not errs, errs
print("minimal ok", tmp)
os._exit(0)
