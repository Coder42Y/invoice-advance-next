from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(base_url="http://127.0.0.1:8867", viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: print(e, flush=True))
    page.set_default_timeout(8000)
    page.goto("http://127.0.0.1:8867")
    run = page.get_by_role("button", name="Run Agent Team")
    expect(run).to_be_disabled()
    page.locator(".samples button").nth(1).click()
    page.screenshot(path=".data/intake.png")

    def execute(expected):
        with page.expect_response("**/api/intake", timeout=180000) as req:
            run.click()
        response = req.value
        assert response.ok, response.text()[:250]
        expect(page.locator("h1")).to_have_text(expected, timeout=180000)
        print(expected, "live run passed", flush=True)

    execute("$174,000")
    page.locator("aside button").first.click()
    page.locator(".setup select").first.select_option("local")
    page.locator("input[type=file]").set_input_files(
        sorted(Path("cases/CASE-001").glob("*.pdf"))
    )
    execute("$35,000")
    page.get_by_role("button", name="Evidence", exact=True).click()
    href = page.get_by_text("Open original").get_attribute("href")
    assert page.request.get(href).body().startswith(b"%PDF-")
    page.get_by_role("button", name="Submit to L1 →").click()
    expect(page.locator("section").last.locator("footer")).to_contain_text("team lead")
    page.reload()
    page.locator("aside .case").last.click()
    expect(page.locator("h1")).to_have_text("$174,000")
    page.locator("aside .case").first.click()
    expect(page.locator("section").last.locator("footer")).to_contain_text("team lead")
    print("Original PDF and session history after reload passed")
    b.close()
