from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(6000)
    page.on("pageerror", lambda e: print("Page error", e))
    page.goto("http://127.0.0.1:8867/")
    page.get_by_role("button", name="Recorded cases").click()

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    expect(page.locator("h1")).to_have_text("$174,000")
    page.screenshot(path=".data/start.png")
    expect(button("Submit to L1 →")).to_be_disabled()
    button("Findings 2").click()
    page.get_by_placeholder("Review comment").fill(
        "Partial shipment validated against two delivery notes."
    )
    button("Acknowledge").click()
    button("Submit to L1 →").click()
    expect(page.locator("section").last.locator("footer")).to_contain_text("team lead")
    page.locator("header select").select_option("u-dana")
    button("Approve").click()
    expect(page.locator("section").last.locator("footer")).to_contain_text("approved")
    button("Overview").click()
    with page.expect_download() as dl:
        button("Export JSON").click()
    import json

    assert json.load(open(dl.value.path()))["approved_advance_usd"] == 174000
    page.locator("aside .case").last.click()
    expect(page.locator("section").last.locator("footer")).to_contain_text(
        "docs requested"
    )
    expect(button("Submit to L1 →")).to_have_count(0)
    print(
        "Browser: blocked -> ack -> submit -> switch -> approve -> export -> missing documents passed"
    )
    browser.close()
