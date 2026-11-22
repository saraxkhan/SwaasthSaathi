"""Take screenshots of every SwasthSaathi page using Playwright.

Usage:  python take_screenshots.py
Requires: Streamlit app running on http://localhost:8501 with SS_DB=demo.db
"""
import os
import time
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8501"
OUTDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots")
os.makedirs(OUTDIR, exist_ok=True)

WAIT = 4000  # ms to wait for page to settle after navigation


def wait_for_streamlit(page, timeout=15000):
    """Wait until the Streamlit app is fully loaded (no running indicator)."""
    page.wait_for_timeout(2000)
    try:
        # Wait for the stStatusWidget running indicator to disappear
        page.wait_for_selector('[data-testid="stStatusWidget"]', state="hidden", timeout=timeout)
    except Exception:
        pass
    page.wait_for_timeout(1000)


def click_sidebar_option(page, label_text):
    """Click a sidebar radio option and wait for rerender."""
    page.locator(f'label:has-text("{label_text}")').first.click()
    wait_for_streamlit(page)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # --- 1. Patient Setup (fresh page load) ---
        ctx1 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg1 = ctx1.new_page()
        pg1.goto(BASE)
        wait_for_streamlit(pg1, timeout=20000)
        # Patient Setup is the default first page
        pg1.wait_for_timeout(WAIT)
        pg1.screenshot(path=os.path.join(OUTDIR, "fig5_1_patient_setup.png"), full_page=True)
        print("✓ fig5_1_patient_setup.png")
        ctx1.close()

        # --- 2. Scan Prescription (clean sample upload) ---
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg2 = ctx2.new_page()
        pg2.goto(BASE)
        wait_for_streamlit(pg2, timeout=20000)
        click_sidebar_option(pg2, "Scan Prescription")
        uploader = pg2.locator('input[type="file"]')
        sample = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_rx.png")
        uploader.set_input_files(sample)
        wait_for_streamlit(pg2, timeout=30000)
        pg2.wait_for_timeout(3000)
        pg2.screenshot(path=os.path.join(OUTDIR, "fig5_2_scan_upload.png"), full_page=True)
        print("✓ fig5_2_scan_upload.png")
        ctx2.close()

        # --- 3. Extracted with needs_check warning & ML checkbox visible ---
        # Generate a sample with an unrecognised medicine (Teneligliptin) so needs_check=True triggers the warning
        from make_sample import make, LINES
        lines_nc = list(LINES)
        lines_nc[6] = "3. Tab Teneligliptin 20 mg  1-0-0  before food  x 30 days"
        sample_nc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_rx_needs_check.png")
        make(sample_nc, lines=lines_nc)

        ctx3 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg3 = ctx3.new_page()
        pg3.goto(BASE)
        wait_for_streamlit(pg3, timeout=20000)
        click_sidebar_option(pg3, "Scan Prescription")
        uploader3 = pg3.locator('input[type="file"]')
        uploader3.set_input_files(sample_nc)
        wait_for_streamlit(pg3, timeout=30000)
        # Enable ML checkbox
        ml_label = pg3.locator('label:has-text("ML")')
        if ml_label.count() > 0 and ml_label.first.is_visible():
            ml_label.first.click()
            wait_for_streamlit(pg3, timeout=30000)
        pg3.wait_for_timeout(3000)
        pg3.screenshot(path=os.path.join(OUTDIR, "fig5_3_extracted_needs_check.png"), full_page=True)
        print("✓ fig5_3_extracted_needs_check.png")
        ctx3.close()

        # --- 4. Health Timeline (fresh context) ---
        ctx4 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg4 = ctx4.new_page()
        pg4.goto(BASE)
        wait_for_streamlit(pg4, timeout=20000)
        click_sidebar_option(pg4, "Health Timeline")
        # Expand the first prescription
        expander = pg4.locator('[data-testid="stExpander"]').first
        if expander.count() > 0:
            expander.click()
            pg4.wait_for_timeout(2000)
        pg4.screenshot(path=os.path.join(OUTDIR, "fig5_4_timeline.png"), full_page=True)
        print("✓ fig5_4_timeline.png")
        ctx4.close()

        # --- 5. Today's Reminders (fresh context) ---
        ctx5 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg5 = ctx5.new_page()
        pg5.goto(BASE)
        wait_for_streamlit(pg5, timeout=20000)
        click_sidebar_option(pg5, "Today")
        pg5.screenshot(path=os.path.join(OUTDIR, "fig5_5_todays_reminders.png"), full_page=True)
        print("✓ fig5_5_todays_reminders.png")
        ctx5.close()

        # --- 6. Refill & Follow-up (fresh context) ---
        ctx6 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg6 = ctx6.new_page()
        pg6.goto(BASE)
        wait_for_streamlit(pg6, timeout=20000)
        click_sidebar_option(pg6, "Refill")
        pg6.screenshot(path=os.path.join(OUTDIR, "fig5_6_refill_followup.png"), full_page=True)
        print("✓ fig5_6_refill_followup.png")
        ctx6.close()

        # --- 7 & 8. Family View + Email (fresh context) ---
        ctx7 = browser.new_context(viewport={"width": 1280, "height": 900})
        pg7 = ctx7.new_page()
        pg7.goto(BASE)
        wait_for_streamlit(pg7, timeout=20000)
        click_sidebar_option(pg7, "Family")
        pg7.wait_for_timeout(1000)
        # Enter family code
        code_input = pg7.locator('input[type="text"]').first
        code_input.fill("RK62")
        code_input.press("Enter")
        wait_for_streamlit(pg7)
        pg7.screenshot(path=os.path.join(OUTDIR, "fig5_7_family_view.png"), full_page=True)
        print("✓ fig5_7_family_view.png")

        # Click email button
        email_btn = pg7.locator('button:has-text("Email")')
        if email_btn.count() > 0 and email_btn.first.is_visible():
            email_btn.first.click()
            wait_for_streamlit(pg7)
        pg7.screenshot(path=os.path.join(OUTDIR, "fig5_8_family_email.png"), full_page=True)
        print("✓ fig5_8_family_email.png")
        ctx7.close()

        browser.close()
        print(f"\nAll screenshots saved to {OUTDIR}/")


if __name__ == "__main__":
    main()
