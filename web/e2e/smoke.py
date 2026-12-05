# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""Browser smoke test for the workbench: fails on any page error.

Needs the API and the web app running (scripts/start.sh, or uvicorn + next start)
and Python Playwright with a Chromium:  pip install playwright && playwright install chromium

    python web/e2e/smoke.py [http://localhost:3000]
"""

import asyncio
import sys

from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
VARGAS = ["2", "3", "4", "7", "10", "12", "16", "20", "24", "27", "30", "40", "45", "60", "9"]


async def open_birth_form(page) -> None:
    """The birth form sits folded under "Change birth details"; open it by its summary."""
    if not await page.evaluate("document.querySelector('.edit-birth').open"):
        await page.click(".edit-birth > summary")
    await page.wait_for_selector(".birth-form", state="visible")


async def main() -> int:
    errors: list[str] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1320, "height": 1000})
        page.on("pageerror", lambda e: errors.append(f"page error: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)

        async def step(name: str, wait_ms: int = 900):
            await page.wait_for_timeout(wait_ms)
            if errors:
                print(f"FAIL at {name}:\n  " + "\n  ".join(errors[:5]))
                raise SystemExit(1)
            print(f"ok  {name}")

        await page.goto(URL)
        await page.wait_for_selector(".chart-svg")
        await step("load", 1500)
        # About: the version, the licence and a link to the source (AGPL).
        await page.click("button.about-open:not(.model-open)")
        await page.wait_for_selector("dialog.about[open] a[href='https://github.com/VU3RAZ/jyotishnet']")
        await page.wait_for_selector("dialog.about .about-version")
        await page.click("dialog.about:not(.model-settings) button:has-text('Close')")
        await page.wait_for_selector("dialog.about:not(.model-settings):not([open])", state="attached")
        await step("about box")
        # Model for readings: shows the model in use; the key field never holds the key.
        await page.click("button.model-open")
        await page.wait_for_selector("dialog.model-settings[open] input[type=password]")
        await page.wait_for_selector("dialog.model-settings[open] :text('Now in use:')")
        await page.click("dialog.model-settings button:has-text('Close')")
        await page.wait_for_selector("dialog.model-settings:not([open])", state="attached")
        await step("model settings")


        for style in ["South Indian", "North Indian"]:
            for v in VARGAS:
                await page.select_option(".varga-pick select", v)
                await step(f"{style} D{v}", 600)
            await page.click(f"text={style}")

        # Rectify: move the birth-time ribbon, then pick a varga while charts are refreshing.
        await page.click("[role=tab]:has-text('Rectify birth time')")
        await page.wait_for_selector("#ribbon-input")
        await page.evaluate("""() => { const i = document.querySelector('#ribbon-input');
            const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
            for (const v of ['300', '-600', '900']) { set.call(i, v); i.dispatchEvent(new Event('input', {bubbles: true})); } }""")
        await page.select_option(".varga-pick select", "60")
        await step("slider + D60 while loading")
        # The trial birth time shows above every workspace until it is set back.
        await page.wait_for_selector(".trial-time")
        await page.click(".trial-time button")
        await page.wait_for_selector(".trial-time", state="detached")
        await step("trial birth time and back")

        # Multi-varga canvas (M3.2): linked highlighting, varga sets.
        await page.click("[role=tab]:has-text('Chart')")
        await page.click("[role=tab]:has-text('Vargas')")
        await page.wait_for_function("document.querySelectorAll('.canvas-grid .chart-svg').length === 10")
        await page.click(".follow-chips button:has-text('Ju')")
        await page.wait_for_function("document.querySelectorAll('.canvas-grid .planet.linked').length === 10")
        await page.wait_for_selector("caption:has-text('Jupiter in each varga')")
        await page.click(".canvas-controls button:has-text('Shodashavarga')")
        await page.wait_for_function("document.querySelectorAll('.canvas-grid .chart-svg').length === 16")
        await page.wait_for_function("document.querySelectorAll('.canvas-grid .planet.linked').length === 16")
        await page.hover(".canvas-grid .chart-card:nth-child(3) .planet >> nth=0")
        await step("varga canvas", 1200)

        for tab in ["Yogas", "Ashtakavarga", "Strengths", "Positions"]:
            await page.click(f"[role=tab]:has-text('{tab}')")
            await step(f"tab {tab}", 1500)
            if tab == "Yogas":
                await page.select_option(".yoga-options label:has-text('Gajakesari') select", "phaladeepika")
                await page.select_option(".yoga-options label:has-text('Strong Lagna') select", "shadbala")
                await page.wait_for_selector(".yoga-group")
            if tab == "Strengths":
                await page.wait_for_selector("caption:has-text('Bhava bala')", state="attached")
                await page.wait_for_selector("caption:has-text('Vimshopaka')", state="attached")
                await page.select_option(".vimshopaka select", "jhora")
                await step("vimshopaka JHora weights", 900)
                await page.wait_for_selector("caption:has-text('Avasthas')", state="attached")
            if tab == "Positions":
                await page.click("summary:has-text('Special lagnas')")
                await page.wait_for_selector("th:has-text('Yama Ghantaka')")
                await page.click("summary:has-text('Chara karakas and arudhas')")
                await page.wait_for_selector("th:has-text('Of house')")
                await page.click("summary:has-text('Panchanga')")
                await page.wait_for_selector("th:has-text('Rahu kala')")
                await page.wait_for_selector("th:has-text('Janma ghatis')")

        # Reading: the classical texts by topic (no model call), then the ranked factors.
        await page.click("[role=tab]:has-text('Reading')")
        await page.wait_for_selector(".topic-list button[aria-pressed=true]")
        await page.wait_for_selector(".topic-lines li .cite")
        total = "[...document.querySelectorAll('.topic-list .count')].reduce((a, e) => a + Number(e.textContent), 0)"
        n_show = await page.evaluate(total)
        await page.click(".topic-list button:has-text('Career')")
        await page.wait_for_selector(".topic-head h3:has-text('Career')")
        # A line counted for other topics links to them, lit up there; verses that read both ways say so.
        await page.click(".topic-lines .also .link-button >> nth=0")
        await page.wait_for_selector(".topic-lines li.focus")
        await page.click(".topic-list button:has-text('Personality')")
        await page.wait_for_selector(".topic-lines .tension")
        await page.click(".topic-list button:has-text('Career')")
        await page.click(".topic-lines li .cite >> nth=0")
        await page.wait_for_selector(".topic-cards[open] .classical-card.focus")
        await page.check(".astrologer-switch input")
        await page.wait_for_function(f"{total} > {n_show}")
        await page.uncheck(".astrologer-switch input")
        await step("classical texts by topic", 600)
        await page.click(".reading-kind button:has-text('Ranked factors')")
        await page.wait_for_selector(".reading-factors tbody tr")
        await page.wait_for_selector(".draft li .cite")
        await page.click(".reading-factors tbody tr:first-child .verdict button:has-text('Accept')")
        await page.wait_for_selector(".reading-factors tbody tr:first-child button[aria-pressed=true]")
        # The default chart (1869) is past its 120-year Vimshottari cycle today: the panel says so.
        await page.wait_for_selector(".reading-periods p:has-text('120-year cycle')")
        await open_birth_form(page)
        await page.select_option(".field.preset select", label="P. V. R. Narasimha Rao")
        await page.wait_for_function("document.querySelectorAll('.reading-periods li').length === 2")
        await page.select_option(".field.preset select", label="Mahatma Gandhi")
        await page.wait_for_selector(".reading-periods p:has-text('120-year cycle')")
        await page.click(".reading-options button:has-text('Natal promise')")
        await page.wait_for_selector(".reading-periods", state="detached")
        await page.select_option(".reading-options select", "health")
        await page.wait_for_selector(".reading-notes .disclaimer:has-text('not medical advice')")
        assert await page.locator(".draft li").count() == 0
        await step("reading health (technical only)", 900)
        await page.select_option(".reading-options select", "disputes")
        await page.wait_for_selector(".reads-as-note:has-text('favours the native')")
        await page.wait_for_selector(".reading-factors .dir:has-text('the native')")
        await step("reading disputes (labels)", 900)
        await page.select_option(".reading-options select", "marriage")
        await page.wait_for_selector(".draft li .cite")
        await step("reading marriage", 900)

        # Timing: one reading date for the dashas, the period verses and the transits.
        await page.fill(".reading-date input", "1915-01-09")
        await page.click("[role=tab]:has-text('Timing')")
        await page.wait_for_selector(".ribbon-moment:has-text('9 Jan 1915')")
        await page.wait_for_selector(".key-facts dd:has-text('Antardasha')")
        await page.wait_for_selector(".period-verses .classical-card")
        await page.wait_for_selector(".ribbon-ticks .tick.strong")
        await page.wait_for_selector(".period-now:has-text('Pratyantardasha of')")
        await page.wait_for_selector(".period-verses .classical-card:has-text('Pratyantardasha of')")
        await step("timing: reading date, periods and their verses", 900)
        await page.select_option(".period-depth select", "5")
        await page.wait_for_selector(".period-now:has-text('Prana of')")
        await page.select_option(".period-depth select", "3")
        await page.wait_for_selector(".period-now:has-text('Prana of')", state="detached")
        await step("timing: periods down to Prana and back", 900)
        await page.click("[role=tab]:has-text('Transits')")
        await page.wait_for_function("document.querySelectorAll('.transit-verses .classical-card').length === 9")
        await page.wait_for_selector(".transit-verses .acting")
        await page.wait_for_selector("caption:has-text('Gochara')", state="attached")
        await page.click("text=±12 years")
        await step("timing: transits, ±12 years", 1500)
        await page.click(".person-controls button:has-text('Today')")
        await page.click("[role=tab]:has-text('Dashas')")
        for system in ["Ashtottari", "Yogini", "Vimshottari"]:
            await page.click(f"text={system}")
            await step(f"dasha {system}", 1200)
        for rasi in ["chara", "narayana", "sudasa", "drig", "shoola", "brahma", "padanaathamsa", "varnada"]:
            await page.select_option(".rasi-pick select", rasi)
            await page.wait_for_selector(".tl-seg")
            await step(f"rasi dasha {rasi}", 1200)
        await page.click("[role=tab]:has-text('Rectify birth time')")
        await step("back to rectify", 1500)

        # Time-zone warning in the birth form (1943 Delhi at +5:30: war time was +6:30).
        await open_birth_form(page)
        await page.fill(".birth-form input[type=date]", "1943-05-01")
        await page.fill(".birth-form label:has-text('Latitude') input", "28.61")
        await page.fill(".birth-form label:has-text('Longitude') input", "77.21")
        await page.fill(".birth-form label:has-text('UTC offset') input", "5.5")
        await page.wait_for_selector(".form-warning", timeout=5000)
        text = await page.inner_text(".form-warning")
        if "war time" not in text:
            print(f"FAIL: expected a war-time warning, got {text!r}")
            raise SystemExit(1)
        await page.fill(".birth-form label:has-text('UTC offset') input", "6.5")
        await page.wait_for_selector(".form-warning", state="detached", timeout=5000)
        await step("birth form time-zone warning")

        # Life events: the fit curve and its significance line on the ribbon.
        for etype, d in [("marriage", "1968-05-01"), ("career", "1965-07-01"), ("child", "1970-03-01")]:
            await page.select_option(".event-form select", etype)
            await page.fill(".event-form input[type=date]", d)
            await page.click(".event-form button:has-text('Add event')")
        await page.wait_for_selector(".fit-significance", timeout=15000)
        sig = await page.inner_text(".fit-significance")
        if "random dates fit as well in" not in sig:
            print(f"FAIL: unexpected significance line {sig!r}")
            raise SystemExit(1)
        await page.wait_for_selector(".event-table .tag.quality-good, .event-table .tag.quality-mixed, .event-table .tag.quality-bad")
        await page.click("[aria-label='Rectification rules'] button:has-text('Modern')")
        await page.wait_for_selector(".event-table th:has-text('Jupiter and Saturn')")
        await page.wait_for_selector(".indicative p:has-text('modern rules')")
        await page.wait_for_selector(".indicative p:has-text('from age 16')")
        await page.click("[aria-label='Rectification rules'] button:has-text('Classical')")
        await page.wait_for_selector(".event-table th:has-text('Period and transit')")
        await page.wait_for_selector(".fit-significance", timeout=15000)
        sig = await page.inner_text(".fit-significance")
        if "No signal" in sig and await page.locator(".fit-curve .best.doubtful").count() != 1:
            print("FAIL: the best-fit line should be marked doubtful when there is no signal")
            raise SystemExit(1)
        await step("life events and fit significance")
        # Varga Lagnas against the events, as rows under the ribbon's fit curve (one per varga,
        # 16); D16 has no event entered here. A click on a row moves the ribbon's time.
        await page.wait_for_function("document.querySelectorAll('.ribbon .lane').length === 16", timeout=15000)
        await page.wait_for_selector(".lane[data-varga='16'] .missing")
        before = await page.inner_text(".ribbon-offset")
        d9 = page.locator(".lane[data-varga='9'] .lane-track")
        await d9.scroll_into_view_if_needed()
        box = await d9.bounding_box()
        await page.mouse.click(box["x"] + box["width"] * 0.8, box["y"] + box["height"] / 2)
        await page.wait_for_function("(b) => document.querySelector('.ribbon-offset').textContent !== b", arg=before,
                                     timeout=5000)
        if "+18 min" not in await page.inner_text(".ribbon-offset"):
            print(f"FAIL: a click at 80% of a ±30 min row should give +18 min, got {await page.inner_text('.ribbon-offset')!r}")
            raise SystemExit(1)
        await page.click(".ribbon-ranges button:has-text('±2 h')")       # the rows follow the range
        await page.wait_for_function("document.querySelector('.lane[data-varga=\"60\"] .lane-track') && "
                                     "document.querySelectorAll('.ribbon .lane').length === 16", timeout=20000)
        await page.click(".ribbon-ranges button:has-text('±30 min')")
        await page.click(".varga-table > summary")
        await page.wait_for_function("document.querySelectorAll('.varga-evidence-table tbody tr').length === 16")
        await step("varga Lagnas and the life events")

        # Saved charts and notes (M3.1): save, annotate, open another, reopen, delete.
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await page.click("summary:has-text('Saved charts and notes')")
        await page.click("button:has-text('Save this chart')")
        await page.wait_for_selector(".library-list li[aria-current=true]")
        saved = (await page.inner_text("h1")).strip()
        await page.fill("textarea[aria-label='New note']", "Smoke-test note")
        await page.click("button:has-text('Add note')")
        await page.wait_for_selector(".note-list p:has-text('Smoke-test note')")
        await step("save chart + note")
        # Life events go with the saved chart: listed in the panel, kept across a reload.
        n_events = await page.locator(".event-table tbody tr").count()
        assert n_events == 3, n_events
        await page.wait_for_selector(".events-stored:has-text('Kept with the saved chart')")
        await page.wait_for_function("document.querySelectorAll('.library-events li').length === 3")
        await page.reload()
        await page.wait_for_function("(s) => document.querySelector('h1').innerText.trim() === s", arg=saved,
                                     timeout=10000)
        await page.wait_for_function("document.querySelectorAll('.event-table tbody tr').length === 3")
        await page.click("summary:has-text('Saved charts and notes')")
        await page.wait_for_selector(".library-list li[aria-current=true]:has-text('3 life events')")
        await step("saved chart and its events reopen after a reload")
        await open_birth_form(page)
        await page.select_option(".field.preset select", index=2)
        await page.wait_for_function("(s) => document.querySelector('h1').innerText.trim() !== s", arg=saved)
        await page.wait_for_selector(".events-stored:has-text('Kept in this browser only')")
        await page.click(f".library-open:has-text('{saved}')")
        await page.wait_for_function("(s) => document.querySelector('h1').innerText.trim() === s", arg=saved,
                                     timeout=5000)
        await page.wait_for_selector(".note-list p:has-text('Smoke-test note')")
        await page.wait_for_function("document.querySelectorAll('.event-table tbody tr').length === 3")
        await step("reopen saved chart")
        await page.click(f".library-list li[aria-current=true] button:has-text('Delete')")
        await page.wait_for_selector(".library-list li[aria-current=true]", state="detached")
        await step("delete saved chart")

        # Phone width (M3.6): no workspace or tab may widen the page; wide tables scroll in their box.
        await page.set_viewport_size({"width": 420, "height": 900})

        async def narrow(label: str):
            await page.wait_for_timeout(1500)
            width = await page.evaluate("document.documentElement.scrollWidth")
            if width > 420:
                print(f"FAIL: {label} widens the page to {width}px at a 420px viewport")
                raise SystemExit(1)

        async def every_view(ws: list[str], chart_tabs: list[str], timing_tabs: list[str], prefix: str = ""):
            await page.click(f"[role=tab]:text-is('{ws[0]}')")
            for tab in chart_tabs:
                await page.click(f"[role=tab]:text-is('{tab}')")
                if tab in ("Ashtakavarga", "अष्टकवर्ग"):
                    await page.wait_for_selector(".sav-chart .sav-bar")
                await narrow(f"{prefix}{ws[0]} / {tab}")
            await page.click(f"[role=tab]:text-is('{ws[1]}')")
            await narrow(f"{prefix}{ws[1]}")
            await page.click(f"[role=tab]:text-is('{ws[2]}')")
            for tab in timing_tabs:
                await page.click(f"[role=tab]:text-is('{tab}')")
                if tab in ("Transits", "गोचर"):
                    await page.wait_for_selector(".cycle .phase")
                await narrow(f"{prefix}{ws[2]} / {tab}")
            await page.click(f"[role=tab]:text-is('{ws[3]}')")
            await narrow(f"{prefix}{ws[3]}")

        await every_view(["Chart", "Reading", "Timing", "Rectify birth time"],
                         ["Positions", "Vargas", "Yogas", "Ashtakavarga", "Strengths"], ["Dashas", "Transits"])
        await step("phone width, every workspace and tab")

        # Hindi and Marathi: interface text, vocabulary and the text the engine writes.
        views = {"हिन्दी": (["कुंडली", "फलादेश", "काल", "जन्म समय शोधन"], ["स्थिति", "वर्ग", "योग", "अष्टकवर्ग", "बल"], ["दशाएँ", "गोचर"]),
                 "मराठी": (["कुंडली", "फलादेश", "काळ", "जन्मवेळ शोधन"], ["स्थिती", "वर्ग", "योग", "अष्टकवर्ग", "बल"], ["दशा", "गोचर"])}
        for lang, (ws, chart_tabs, timing_tabs) in views.items():
            await page.click(f".lang-switch button:has-text('{lang}')")
            await page.wait_for_function("(l) => document.documentElement.lang === l",
                                         arg="hi" if lang == "हिन्दी" else "mr")
            labels = await page.eval_on_selector_all(".workspaces > [role=tablist] [role=tab]", "els => els.map(e => e.innerText.trim())")
            assert labels == ws, labels
            planets = await page.eval_on_selector_all(".charts .planet", "els => els.map(e => e.textContent)")
            assert planets and all(any("\u0900" <= ch <= "\u097f" for ch in t) for t in planets), planets
            await every_view(ws, chart_tabs, timing_tabs, f"{lang}: ")
            await step(f"{lang}: workspaces, tabs, chart labels, phone width")
            # Engine text (layer 3): readings, yoga evidence and event reasons come back in the language.
            deva = "(els) => els.length > 0 && els.every(e => /[\\u0900-\\u097F]/.test(e.innerText))"
            await page.click(f"[role=tab]:has-text('{ws[1]}')")
            await page.click(".reading-kind button >> nth=1")
            await page.wait_for_function(f"({deva})([...document.querySelectorAll('.reading-facts li, td.why')])",
                                         timeout=15000)
            if await page.locator(".draft li").count():
                await page.wait_for_function(f"({deva})([...document.querySelectorAll('.draft li')])")
            await page.click(".reading-kind button >> nth=0")
            await page.click(f"[role=tab]:has-text('{ws[0]}')")
            await page.click(f"[role=tab]:text-is('{chart_tabs[2]}')")
            await page.wait_for_function(f"({deva})([...document.querySelectorAll('.evidence li')])", timeout=15000)
            await page.click(f"[role=tab]:has-text('{ws[3]}')")
            if await page.locator(".event-table td.links small").count():
                await page.wait_for_function(f"({deva})([...document.querySelectorAll('.event-table td.links small')])")
            await step(f"{lang}: readings, yoga evidence and event reasons in the language")
        await page.reload()
        await page.wait_for_selector("[role=tab]:has-text('काळ')")
        await page.click(".lang-switch button:has-text('English')")
        await page.wait_for_selector("[role=tab]:has-text('Timing')")
        await step("language kept across a reload, back to English")
        await browser.close()
    print("smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
