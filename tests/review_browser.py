import os
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1440, "height": 940})
    page.set_default_timeout(7000)
    page.on("pageerror", lambda e: print(e, flush=True))
    page.goto(os.environ.get("DESK_URL", "http://127.0.0.1:8867/"))
    page.get_by_text("Recorded cases", exact=True).click()

    def btn(name):
        return page.get_by_role("button", name=name, exact=True)

    page.locator(".ledger-toggle").filter(has_text="NT-24019").click()
    page.locator(".source").filter(has_text="DN-NT-9044").wait_for()
    page.wait_for_timeout(250)
    page.locator("section").last.screenshot(path=".data/invoice-after.png")
    page.locator(".source").filter(has_text="DN-NT-9044").click()
    expect(page.locator(".sheet mark")).to_be_visible()
    page.wait_for_function("document.querySelector('.sheet img')?.naturalWidth>0")
    page.locator("section").last.screenshot(path=".data/evidence-after.png")
    btn("Correct field").click()
    page.locator(".edit-field textarea").fill("12000")
    page.get_by_label("Reason for correction").fill("Correction test")
    btn("Save correction").click()
    expect(page.locator(".ledger-name").filter(has_text="Quantity")).to_contain_text(
        "12,000"
    )
    btn("Overview").click()
    expect(page.locator("h1")).to_have_text("$182,300")
    btn("Reset case").click()
    expect(page.locator("h1")).to_have_text("$174,000")
    btn("Replay").click()
    btn("Pause replay").click()
    page.get_by_label("Seek replay").press("End")
    expect(page.get_by_text("Replay complete")).to_be_visible()
    btn("Close replay").click()
    btn("Policy").click()
    page.get_by_text("Standard · L1 · Switch").click()
    expect(page.locator("section").last).to_contain_text("Full policy")
    btn("Findings 2").click()
    page.get_by_text("Request L3 waiver").click()
    page.get_by_placeholder("Waiver reason").fill("Customer provided extra collateral")
    btn("Request waiver").click()
    btn("Submit to L1 →").click()
    btn("Simulate +5h").click()
    expect(page.locator(".sla")).to_contain_text("overdue")
    page.locator("header select").select_option("u-dana")
    btn("Approve less").click()
    page.get_by_placeholder("USD amount").fill("95000")
    page.locator(".lower input[name=reason]").fill("Reduced exposure")
    btn("Approve lower amount").click()
    expect(page.locator("section").last.locator("footer")).to_contain_text(
        "ops manager"
    )
    page.set_viewport_size({"width": 1150, "height": 780})
    btn("Overview").click()
    assert (
        page.locator("section")
        .last.locator("article")
        .evaluate("a=>a.scrollWidth<=a.clientWidth")
    )
    print(
        "Invoice → evidence → correction → calculation → replay controls → waiver → SLA → lower → L2 passed"
    )
    b.close()
