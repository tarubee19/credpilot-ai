"""Drive the real UI in a headless browser against a running API and frontend.

    python tests/e2e/browser_smoke.py http://127.0.0.1:4173 [screenshot-dir]

Needs `pip install playwright && playwright install chromium`, and a seeded database.
The demo password is read from CREDPILOT_DEMO_PASSWORD or var/demo_password.txt.
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    base = sys.argv[1]
    shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    password = os.getenv("CREDPILOT_DEMO_PASSWORD") or (ROOT / "var" / "demo_password.txt").read_text().strip()
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda e: problems.append(str(e)))

        def shot(name):
            if shots:
                shots.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=shots / f"{name}.png")

        page.goto(base)
        page.get_by_label("Password").fill("wrong-password")
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("alert")).to_contain_text("incorrect")
        page.get_by_label("Email").fill("admin@demo.local")
        page.get_by_label("Password").fill(password)
        page.get_by_role("button", name="Sign in").click()

        # Whatever the mode, the interface must say which one it is.
        status = page.get_by_test_id("llm-status")
        expect(status).to_be_visible(timeout=30000)
        print("llm status:", status.inner_text())
        question = page.get_by_label("Question")
        question.fill("Analyse ABC Ltd. Is it financially healthy and does it comply with our lending policies?")
        page.get_by_role("button", name="Ask", exact=True).last.click()
        expect(page.get_by_text("Overall policy status: Non-compliant")).to_be_visible(timeout=30000)
        mode = page.get_by_test_id("llm-mode").first
        expect(mode).to_be_visible()
        print("result mode:", mode.inner_text())
        shot("01-assessment")
        for tab, needle in [("Agent activity", "evidence verification"), ("SQL", "read-only role"),
                            ("Evidence & citations", "C1"), ("Ratios", "current assets / current liabilities"),
                            ("Policy", "Operating cash flow"), ("Conflicts", "threshold conflict")]:
            page.get_by_role("main").get_by_role("button", name=tab, exact=True).click()
            expect(page.get_by_text(needle).filter(visible=True).first).to_be_visible()
            shot("02-" + tab.split()[0].lower())

        question.fill("Will ABC Ltd revenue grow next year?")
        page.get_by_role("button", name="Ask", exact=True).last.click()
        expect(page.get_by_text("does not forecast")).to_be_visible(timeout=30000)
        shot("03-abstention")

        question.fill("Does ABC Ltd comply with our lending policy?")
        page.get_by_label("Pause adverse results for review").check()
        page.get_by_role("button", name="Ask", exact=True).last.click()
        expect(page.get_by_text("Human review required")).to_be_visible(timeout=30000)
        shot("04-review")
        page.get_by_role("button", name="escalate").click()
        expect(page.get_by_text("Reviewer note")).to_be_visible(timeout=30000)

        nav = page.get_by_role("navigation").first
        for name, needle in [("Companies", "Financial ratios"), ("Documents", "Commercial Lending Policy"),
                             ("Policy", "Effective thresholds"), ("History", "Recent workflows"),
                             ("Evaluation", "split")]:
            nav.get_by_role("button", name=name, exact=True).click()
            expect(page.get_by_text(needle).filter(visible=True).first).to_be_visible(timeout=20000)
            shot("05-" + name.lower())

        nav.get_by_role("button", name="Documents").click()
        page.locator("input[type=file]").set_input_files(files=[{
            "name": "ui-note.txt", "mimeType": "text/plain",
            "buffer": b"Browser test note\nUploaded by the browser smoke test."}])
        page.get_by_placeholder("Title").fill("Browser test note")
        page.get_by_role("button", name="Upload").click()
        expect(page.get_by_role("status")).to_be_visible(timeout=20000)
        with page.expect_download() as saved:
            page.get_by_role("button", name="Original").first.click()
        assert saved.value.path().stat().st_size > 0

        nav.get_by_role("button", name="Users").click()
        email = f"ui-{os.getpid()}@demo.local"
        page.get_by_label("New user email").fill(email)
        page.get_by_label("Initial password").fill("browser-test-pass-42")
        page.get_by_role("button", name="Create").click()
        expect(page.get_by_text(f"Created {email}")).to_be_visible(timeout=20000)
        shot("06-users")
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("button", name="Sign in")).to_be_visible(timeout=20000)

        page.get_by_label("Email", exact=True).fill(email)
        page.get_by_label("Password").fill("browser-test-pass-42")
        page.get_by_role("button", name="Sign in").click()
        nav = page.get_by_role("navigation").first
        expect(nav.get_by_role("button", name="Account")).to_be_visible(timeout=20000)
        expect(nav.get_by_role("button", name="Users")).to_have_count(0)  # viewers do not manage users
        nav.get_by_role("button", name="Account").click()
        page.get_by_label("Current password").fill("browser-test-pass-42")
        page.get_by_label("New password").fill("browser-test-pass-43")
        page.get_by_role("button", name="Change").click()
        expect(page.get_by_text("Password changed")).to_be_visible(timeout=20000)
        shot("07-account")
        browser.close()
    if problems:
        print("page errors:", problems)
        return 1
    print("browser smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
