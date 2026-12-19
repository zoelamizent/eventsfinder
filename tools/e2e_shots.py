"""End-to-end check in a real browser + screenshots for the guides and store listings."""
import os, subprocess, sys, time, tempfile, pathlib, json
from playwright.sync_api import sync_playwright
R = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"); OUT.mkdir(parents=True, exist_ok=True)
STORE = R / "docs" / "store-assets"
env = dict(os.environ, AMI_HOME=tempfile.mkdtemp(), AMI_DESKTOP="1", AMI_QUIET="1", AMI_OPEN_DATA="0", PORT="")
env.pop("PORT")
srv = subprocess.Popen([sys.executable, "-m", "server.app", "--port", "8061"], cwd=R, env=env)
subprocess.run(["node", "scripts/copy-web.mjs", "ios"], cwd=R / "mobile-ios", check=True, capture_output=True)
st = subprocess.Popen([sys.executable, "-m", "http.server", "8062", "-d", str(R / "mobile-ios" / "www")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.2)
errors = []

def watch(page, tag):
    page.on("console", lambda m: errors.append(f"{tag}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"{tag}: {e}"))

def signup(page, email="maya@example.com"):
    page.fill("#authForm input[name=name]", "Maya Patel"); page.fill("#authForm input[name=email]", email)
    page.fill("#authForm input[name=password]", "classdemo123"); page.check("#authForm input[name=agree]")
    page.click("#authSubmit"); page.wait_for_selector("#viewSearch:not(.hidden)")

def search(page, zip_="78701", topic=""):
    page.fill("input[name=zip]", zip_); page.fill("input[name=topic]", topic); page.select_option("select[name=days]", "90")
    page.click("#searchForm button.primary"); page.wait_for_selector(".ev")

try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        # ---------------- desktop (server mode) ----------------
        ctx = b.new_context(viewport={"width": 1400, "height": 900}, timezone_id="America/New_York", device_scale_factor=1)
        page = ctx.new_page(); watch(page, "desktop")
        page.goto("http://127.0.0.1:8061/"); page.wait_for_selector("#viewWelcome:not(.hidden)")
        page.screenshot(path=OUT / "d1_welcome.png")
        signup(page)
        search(page)
        n = page.locator(".ev").count(); print("desktop results:", n)
        assert page.locator("#modeBadge").inner_text() == "SAMPLE"
        page.screenshot(path=OUT / "d2_results.png")
        page.click("#chatFab"); page.fill("#chatForm input", "Which ones are free?"); page.press("#chatForm input", "Enter")
        page.wait_for_timeout(400); page.screenshot(path=OUT / "d3_chat.png")
        assert "free event" in page.locator(".bubble.ai").last.inner_text()
        page.click("#chatClose")
        page.locator("[data-reg]").first.click(); page.wait_for_selector("#dlgRegister[open]")
        page.click("#regSubmit"); page.wait_for_timeout(200); page.screenshot(path=OUT / "d4_register.png")
        page.keyboard.press("Escape")
        page.click("#btnSettings"); page.wait_for_selector("#dlgSettings[open]"); page.wait_for_timeout(300)
        page.screenshot(path=OUT / "d5_settings.png")
        page.keyboard.press("Escape")
        # blocked topic
        page.fill("input[name=topic]", "adults only"); page.click("#searchForm button.primary"); page.wait_for_timeout(300)
        assert "aren't allowed" in page.inner_text("#searchMsg"); page.screenshot(path=OUT / "d6_blocked.png")
        # delete account
        page.click("#btnSettings"); page.click("#btnDelete"); page.fill("#delPw", "classdemo123"); page.click("#delConfirm")
        page.wait_for_selector("#viewWelcome:not(.hidden)"); print("desktop delete account: ok")
        ctx.close()

        # ---------------- phones (device mode, built-in sample events) ----------------
        def phone(name, w, h, scale, tz="America/Chicago", store=None):
            c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale, is_mobile=True, has_touch=True, timezone_id=tz)
            pg = c.new_page(); watch(pg, name)
            pg.goto("http://127.0.0.1:8062/index.html"); pg.wait_for_selector("#viewWelcome:not(.hidden)")
            return c, pg
        c, pg = phone("iphone", 390, 844, 3)
        pg.screenshot(path=OUT / "i1_welcome.png")
        signup(pg, "sam@example.com"); search(pg, "78701", "")
        pg.screenshot(path=OUT / "i2_results.png")
        pg.evaluate("window.scrollTo(0, document.querySelector('.results').offsetTop - 70)"); pg.wait_for_timeout(200)
        pg.screenshot(path=OUT / "i3_cards.png")
        pg.click("#btnExplain"); pg.wait_for_timeout(300); pg.screenshot(path=OUT / "i4_explain.png"); pg.click("#closeExplain")
        pg.click("#chatFab"); pg.fill("#chatForm input", "What is a DevFest?"); pg.press("#chatForm input", "Enter"); pg.wait_for_timeout(300)
        pg.screenshot(path=OUT / "i5_chat.png")
        # reload: stays signed in (device account)
        pg.reload(); pg.wait_for_selector("#viewSearch:not(.hidden)"); print("iphone stays signed in: ok")
        c.close()
        for name, w, h, sc in [("se", 320, 568, 2), ("android", 412, 915, 2.625), ("ipad", 820, 1180, 2)]:
            c, pg = phone(name, w, h, sc); signup(pg, name + "@example.com"); search(pg, "10001" if name != "se" else "94103", "")
            pg.evaluate("window.scrollTo(0, document.querySelector('.results').offsetTop - 70)"); pg.wait_for_timeout(150)
            pg.screenshot(path=OUT / f"s_{name}.png")
            over = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            print(name, "horizontal overflow:", over); assert not over
            c.close()
        # ---------------- store screenshots ----------------
        for tag, (w, h, sc) in {"app-store-6.9in-1320x2868": (440, 956, 3), "play-phone-1080x1920": (360, 640, 3)}.items():
            c, pg = phone(tag, w, h, sc); pg.screenshot(path=STORE / f"{tag}_1_welcome.png")
            signup(pg, tag + "@example.com"); search(pg, "98101", "")
            pg.evaluate("window.scrollTo(0, document.querySelector('.results').offsetTop - 70)"); pg.wait_for_timeout(150)
            pg.screenshot(path=STORE / f"{tag}_2_events.png")
            pg.click("#chatFab"); pg.fill("#chatForm input", "Which ones are free?"); pg.press("#chatForm input", "Enter"); pg.wait_for_timeout(300)
            pg.screenshot(path=STORE / f"{tag}_3_chat.png"); c.close()
        b.close()
finally:
    srv.terminate(); st.terminate()
print("console errors:", errors or "none")
