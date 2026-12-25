"""Use the whole app as a learner would, in a real browser.

  python -m eval.e2e [base_url] [language] [quick]

Start the server with PADHIBA_LIMIT_SCALE=50 when running several at once.

`quick` reads one word per lesson and skips the rest, then the whole note.

The microphone is replaced by Bulbul reading whatever is on screen, so every
step really goes browser -> server -> Saaras and back. Screenshots go to
private/shots. This checks that the app works, not how accurate it is on people.
"""

import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
LANG = sys.argv[2] if len(sys.argv) > 2 else "od-IN"
QUICK = "quick" in sys.argv
SHOTS = Path(__file__).resolve().parent.parent / "private" / "shots" / LANG
SHOTS.mkdir(parents=True, exist_ok=True)

FAKE_MIC = """
navigator.mediaDevices.getUserMedia = async () => {
  const el = document.querySelector('.line .word') || document.querySelector('.word');
  const text = window.__say || el.innerText.trim(); window.__say = null;
  const ctx = new AudioContext(); await ctx.resume();
  const res = await fetch('/api/say?' + new URLSearchParams({text, lang: '%s'}));
  if (!res.ok) console.error("fake mic: no audio", res.status);
  const buf = await ctx.decodeAudioData(await res.arrayBuffer());
  const src = ctx.createBufferSource(), out = ctx.createMediaStreamDestination();
  src.buffer = buf; src.connect(out); src.start(ctx.currentTime + 0.4);
  return out.stream;
};""" % LANG


def main() -> None:
    began, problems = time.time(), []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        page = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.add_init_script(FAKE_MIC)
        page.on("pageerror", lambda e: problems.append(f"page error: {e}"))
        page.on("console", lambda m: m.type == "error" and "fake mic" in m.text and problems.append(m.text))
        page.on("response", lambda r: r.status >= 400 and problems.append(f"{r.status} {r.url[:120]}"))
        page.goto(BASE)
        page.get_by_label("I speak").select_option(LANG)
        page.screenshot(path=SHOTS / "1-home.png")
        page.get_by_role("button", name="Try a sample note").click()
        page.get_by_role("button", name="Make my lessons").click()
        page.locator(".count").wait_for()
        page.screenshot(path=SHOTS / "2-path.png", full_page=True)
        read_in = set()
        tally, seen = {"first try": 0, "later": 0, "shown": 0}, set()

        def shot(name):
            if name not in seen:
                seen.add(name)
                page.screenshot(path=SHOTS / f"{name}.png")

        for _ in range(400):
            if page.get_by_role("button", name="Read the note aloud").count():
                break
            if page.get_by_role("button", name=re.compile("Start (the first )?lesson")).count():
                shot("6-path-after-lesson" if tally["first try"] else "2b-path")
                page.get_by_role("button", name=re.compile("Start (the first )?lesson")).click()
            elif page.get_by_role("button", name="Got it").count():
                shot("3-meet")
                page.get_by_role("button", name="Got it").click()
            elif page.locator(".options").count():
                want = page.locator("h2 .known").inner_text()
                shot("4-pick")
                letters = page.evaluate("JSON.parse(localStorage['padhiba.v1']).plan.lessons.flatMap(l => l.letters)")
                hit = next(l["text"] for l in letters if l["bridge"].strip("\u25cc") == want.strip("\u25cc")
                           and page.locator(".options button", has_text=l["text"]).count())
                btns = page.locator(".options button")
                next(btns.nth(i) for i in range(btns.count()) if btns.nth(i).inner_text().strip("\u25cc") == hit).click()
                page.get_by_role("button", name="Continue").click()
            elif page.locator(".word").count():
                word = page.locator(".word").inner_text()
                lesson = page.locator(".bar .quiet").inner_text()
                if QUICK and lesson in read_in:
                    page.get_by_role("button", name="Show me").click()
                    page.get_by_role("button", name="Continue").click()
                    continue
                read_in.add(lesson)
                for attempt in range(2):
                    page.locator(".mic").click()
                    page.wait_for_function("(() => { const m = document.querySelector('.mic'); return !m || (!m.disabled && !m.classList.contains('on')) })()", timeout=30000)
                    page.wait_for_timeout(100)
                    if page.locator(".word.lit").count():
                        page.wait_for_timeout(400)
                        shot("5-read")
                        tally["first try" if attempt == 0 else "later"] += 1
                        break
                    print("  not accepted:", word, "|", page.locator(".feedback").inner_text().replace("\n", " "))
                    shot("5b-near")
                else:
                    page.get_by_role("button", name=re.compile("Show me")).click()
                    tally["shown"] += 1
                page.get_by_role("button", name="Continue").click()
            page.wait_for_timeout(60)
        print("words read:", tally)
        page.get_by_role("button", name="Read the note aloud").click()
        for _ in range(16):
            if page.locator(".payoff h1").count():
                break
            if page.get_by_role("button", name="Move on").count():
                missed = page.evaluate("[...document.querySelectorAll('.line .word span:not(.lit)')].map(e => e.innerText.trim()).join(' ')")
                print("  moved on, not heard:", missed)
                page.get_by_role("button", name="Move on").click()
                continue
            page.locator(".mic").click()
            shot("7-payoff")
            page.wait_for_function("(() => { const m = document.querySelector('.mic'); return !m || (!m.disabled && !m.classList.contains('on')) })()", timeout=40000)
            page.wait_for_timeout(200)
        page.wait_for_timeout(1500)
        page.screenshot(path=SHOTS / "8-end.png", full_page=True)
        print("end:", page.locator(".payoff h1").inner_text())
        b.close()
    print("problems:", problems or "none", f"| {time.time() - began:.0f}s")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
