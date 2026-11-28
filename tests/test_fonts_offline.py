"""Jarvis must not wait for the internet to show up: with the Google Fonts request hanging (offline PC, school network
that blocks it), the page and the quick-ask box are ready at once, in Windows fonts."""
import os, sys, tempfile, threading, time, importlib.util
from pathlib import Path
from http.server import ThreadingHTTPServer
tmp = Path(tempfile.mkdtemp())
from testlib import stage; stage(tmp)
sys.path.insert(0, "app")
spec = importlib.util.spec_from_file_location("srv", "app/server.py"); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S); S.ROOT = tmp
app = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler); threading.Thread(target=app.serve_forever, daemon=True).start(); PORT = app.server_address[1]
from playwright.sync_api import sync_playwright
held = []
with sync_playwright() as pw:
    br = pw.chromium.launch(); ctx = br.new_context()
    ctx.route("**/fonts.googleapis.com/**", lambda route: held.append(route))      # never answered
    ctx.route("**/fonts.gstatic.com/**", lambda route: held.append(route))
    pg = ctx.new_page()
    pg.goto(f"http://127.0.0.1:{PORT}/", wait_until="commit"); pg.evaluate("localStorage.setItem('jarvis-boot-mode','never');localStorage.setItem('jarvis-brief-mode','off')")
    t0 = time.time(); pg.reload(wait_until="commit")
    pg.wait_for_function("window.JarvisUI && window.JarvisSuggest && document.querySelector('#message')", timeout=4000)
    took = time.time() - t0; assert took < 4 and held, (took, len(held))
    t0 = time.time(); pg.goto(f"http://127.0.0.1:{PORT}/ask.html", wait_until="commit")
    pg.wait_for_function("window.JarvisAsk", timeout=4000); assert time.time() - t0 < 4
    br.close()
print(f"fonts offline ok ({took:.1f}s with Google Fonts hanging)")
os._exit(0)
