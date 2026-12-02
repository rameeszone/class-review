"""Local-only end-to-end check of the HOSTED app in a fresh browser context (like a private window). PAID.

Usage:  python scripts/hosted_check.py URL VIDEO [--vtt VTT]
        python scripts/hosted_check.py URL --bad-link
Needs Playwright (dev only: `pip install playwright && python -m playwright install chromium`).
The recording goes only to our own server over HTTPS and is deleted after the analysis.
Prints only the page's headings, the rating line, the confidence, counts and timings: no transcript text.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

TIMEOUT_MS = 20 * 60 * 1000  # a video-only class can take several minutes on the server


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("video", nargs="?", type=Path)
    parser.add_argument("--vtt", type=Path)
    parser.add_argument("--bad-link", action="store_true", help="check the error for a non-https link")
    args = parser.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context().new_page()  # fresh context: no cookies, no sign-in
        start = time.perf_counter()
        page.goto(args.url)
        page.get_by_role("heading", name="Class quality review").wait_for(timeout=60_000)
        headings = [h.strip() for h in page.locator("h1, h2").all_inner_texts() if h.strip()]
        print(f"page loaded in {time.perf_counter() - start:.1f} s; headings: {headings}")

        if args.bad_link:
            # find controls by role and accessible name, as a screen reader does
            page.get_by_role("radio", name="Paste a link").check(force=True)
            page.get_by_role("textbox", name="Link to the recording", exact=False).fill(
                "http://example.com/class.mp4")
            page.keyboard.press("Enter")
            page.get_by_role("button", name="Assess the recording").click()
            page.get_by_text("Please give an https:// link.").wait_for(timeout=60_000)
            print("bad link: clear error shown")
            browser.close()
            return 0

        uploads = page.locator('input[type="file"]')
        chips = page.locator('[data-testid="stFileChipName"]')  # Streamlit shows each uploaded file as a chip
        t = time.perf_counter()
        # (waiting for the file name as text fails: browsers show "a  b" with one space)
        uploads.nth(0).set_input_files(str(args.video))
        chips.nth(0).wait_for(timeout=TIMEOUT_MS)
        if args.vtt:
            uploads.nth(1).set_input_files(str(args.vtt))
            chips.nth(1).wait_for(timeout=120_000)
        page.wait_for_function(  # an uploading file's chip shows a spinner until the upload is complete
            "() => !document.querySelector('[data-testid=\"stFileChipIconSpinner\"]')", timeout=TIMEOUT_MS)
        print(f"upload done in {time.perf_counter() - t:.0f} s ({args.video.stat().st_size / 1e6:.0f} MB)")

        page.wait_for_timeout(2000)
        t = time.perf_counter()
        page.get_by_role("button", name="Assess the recording").click()
        result = page.get_by_role("heading", name="3. Result")
        while not result.count():  # stop at once on an error message instead of waiting the full timeout
            alerts = page.get_by_role("alert").all_inner_texts()
            if alerts:
                print(f"the page showed an alert after {time.perf_counter() - t:.0f} s: {alerts[0][:160]}")
                browser.close()
                return 1
            if time.perf_counter() - t > TIMEOUT_MS / 1000:
                print("no result within the time limit")
                browser.close()
                return 1
            page.wait_for_timeout(2000)
        # the result streams in; the download button is the last element, so wait for it before reading
        page.get_by_role("button", name="Download the report (.txt)").wait_for(timeout=60_000)
        rating = page.locator("h3").filter(has_text="Rating:").first.inner_text()
        confidence = page.get_by_text("Confidence:", exact=False).first.inner_text()
        problems = page.get_by_text("Problems during the analysis").count()
        rows = page.locator("table tbody tr").count()
        download = page.get_by_role("button", name="Download the report (.txt)").count()
        print(f"analysis done in {time.perf_counter() - t:.0f} s")
        print(f"{rating} | {confidence} | criteria table rows: {rows} | problems section: "
              f"{'yes' if problems else 'no'} | download button: {'yes' if download else 'no'}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
