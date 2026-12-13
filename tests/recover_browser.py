"""Stage a failed recommendation using the test transport, resume from the real UI."""

import json
from unittest.mock import patch
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from api import main, intake

with (
    patch.object(
        intake, "index", return_value=main.records["IA-APP-26-1101"]["batches"]
    ),
    patch.object(intake, "invoke", side_effect=TimeoutError("Demo interruption")),
):
    res = TestClient(main.app).post(
        "/api/intake", data={"mode": "cloud", "sample": "CASE-001"}
    )
assert "PROCESSING_FAILED" in res.text
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    page.goto("http://127.0.0.1:8867/")
    page.evaluate(
        "(id)=>localStorage.setItem('ia.unfinished',JSON.stringify({[id]:'CASE-001'}))",
        res.headers["x-run-id"],
    )
    page.reload()
    expect(page.locator(".recovery")).to_contain_text("recommendation")
    page.get_by_text("Resume run", exact=True).click()
    expect(page.locator("h1")).to_have_text("$35,000", timeout=90000)
    assert page.evaluate("localStorage.getItem('ia.unfinished')") == "{}"
    page.get_by_text("Audit", exact=True).click()
    page.locator("summary").filter(has_text="Agent run").click()
    expect(page.get_by_text("Resuming from recommendation")).to_be_visible()
    print("Failed run → page refresh → resume recommendation → $35,000")
    b.close()
