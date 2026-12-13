import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 800})
    page.set_default_timeout(8000)
    page.on("pageerror", lambda e: print(e, flush=True))
    page.goto(os.getenv("DESK_URL", "http://127.0.0.1:8867/"))
    page.get_by_text("Recorded cases", exact=True).click()

    def ask(text):
        box = page.get_by_label("Ask Copilot")
        box.fill(text)
        box.press("Enter")
        expect(box).to_have_value("")

    ask("Simulate strict")
    expect(page.locator(".turn .markdown").last).to_contain_text("$99,000")
    ask("Open Findings")
    ask("Acknowledge T06: Checked both delivery notes")
    expect(page.get_by_text("✓ Checked both delivery notes")).to_be_visible()
    ask("Submit")
    expect(page.locator(".sla")).to_be_visible()
    ask("Advance the business clock by 5 hours")
    expect(page.locator(".sla")).to_contain_text("overdue")
    ask("Switch to Dana and approve")
    page.get_by_text("Confirm switch").click()
    expect(page.get_by_role("button", name="Approve", exact=True)).to_be_visible()
    ask("批准本案")
    expect(page.locator("section").last.locator("footer")).to_contain_text("approved")
    with page.expect_download() as dl:
        ask("export")
    import json

    assert json.load(open(dl.value.path()))["approved_advance_usd"] == 174000
    print(
        "Prompt simulation, acknowledgement, submit, SLA, switch, explicit approval and export passed"
    )
    b.close()
