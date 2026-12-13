from playwright.sync_api import expect, sync_playwright

with sync_playwright() as p:
    expect.set_options(timeout=120000)
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(60000)
    page.on("pageerror", lambda e: print(e, flush=True))
    page.goto("http://127.0.0.1:8867")
    page.locator(".samples button").first.click()
    page.get_by_role("button", name="Run Agent Team").click()

    def progress():
        panel = page.get_by_role("region", name="Agent run")
        expect(panel).to_be_visible(timeout=3000)
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(panel.locator(".agent-node")).to_have_count(7)
        expect(panel.locator(".now")).to_contain_text("Document")
        expect(panel.locator(".flow")).to_have_count(1)
        print("Classification visible", flush=True)
        expect(panel.locator(".now")).to_contain_text("Recommendation")
        expect(panel.locator(".done")).to_have_count(5)
        print("Handoff visible", flush=True)
        if page.locator(".team").count():
            expect(page.get_by_text("Previous result")).to_be_visible()
            page.screenshot(path=".data/rerun-map.png")
        else:
            page.screenshot(path=".data/initial-map.png")
        expect(panel).to_be_hidden()
        expect(page.locator("h1")).to_have_text("$35,000")
        page.get_by_role("button", name="Audit", exact=True).click()
        page.get_by_text("Agent run · 8 events").click()
        expect(page.locator("details .run-step")).to_have_count(8)
        print("All events + calculation verified", flush=True)

    progress()
    page.get_by_role("button", name="Overview", exact=True).click()
    page.get_by_role("button", name="Run live").click()
    progress()
    browser.close()
