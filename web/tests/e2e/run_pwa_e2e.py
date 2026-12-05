"""End-to-end Playwright PWA verification + mobile viewport screenshot capture.

Flow tested:
  signup -> onboarding -> add patient -> scan sample_rx.png -> edit dose -> confirm
  -> see doses in Today -> mark taken -> go offline -> mark taken offline
  -> go online -> reconnect sync -> create invite -> caregiver accepts -> sees update.
"""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[3]
WEB_DIR = REPO_ROOT / "web"
SCREENSHOTS_DIR = REPO_ROOT / "screenshots"


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def kill_proc_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def wait_for_http(url: str, timeout_s: float = 30.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for {url}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ci", action="store_true", help="Skip saving screenshots")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        db_file = tmp_path / "e2e.db"
        up_dir = tmp_path / "uploads"
        up_dir.mkdir()

        api_port = get_free_port()
        web_port = get_free_port()

        env = os.environ.copy()
        env["ENV"] = "development"
        env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
        env["UPLOAD_DIR"] = str(up_dir)
        env["CORS_ORIGINS"] = f"http://127.0.0.1:{web_port},http://localhost:{web_port}"
        env["VITE_API_TARGET"] = f"http://127.0.0.1:{api_port}"
        env["PYTHONPATH"] = f"{REPO_ROOT / 'backend'}{os.pathsep}{REPO_ROOT}"

        api_log = (tmp_path / "api.log").open("wb")
        web_log = (tmp_path / "web.log").open("wb")
        api_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(REPO_ROOT / "backend"), "--host", "127.0.0.1", "--port", str(api_port)],
            env=env,
            stdout=api_log,
            stderr=subprocess.STDOUT,
        )
        web_cmd = ["npx.cmd" if os.name == "nt" else "npx", "vite", "preview", "--host", "127.0.0.1", "--port", str(web_port), "--strictPort"]
        web_proc = subprocess.Popen(
            web_cmd,
            cwd=str(WEB_DIR),
            env=env,
            stdout=web_log,
            stderr=subprocess.STDOUT,
        )

        try:
            wait_for_http(f"http://127.0.0.1:{api_port}/api/v1/health", 30)
            wait_for_http(f"http://127.0.0.1:{web_port}/", 30)
            base_url = f"http://127.0.0.1:{web_port}"

            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)

                # Owner mobile context (390x844)
                ctx = browser.new_context(viewport={"width": 390, "height": 844})
                page = ctx.new_page()
                page.goto(f"{base_url}/welcome", wait_until="networkidle")
                page.wait_for_selector("text=SwasthSaathi")
                if not args.ci:
                    SCREENSHOTS_DIR.mkdir(exist_ok=True)
                    page.screenshot(path=str(SCREENSHOTS_DIR / "pwa_welcome.png"), full_page=True)

                # 1. Signup
                page.get_by_role("tab", name="Create account").click()
                page.locator("#fullName").fill("Ramesh E2E")
                page.locator("#identifier").fill("e2e_owner@example.com")
                page.locator("#password").fill("StrongPassword123!")
                page.locator("input[type='checkbox']").first.check()
                page.get_by_role("button", name="Create account").click()

                # 2. Onboarding -> create patient -> go to /scan
                page.wait_for_url("**/onboarding", timeout=15000)
                page.get_by_role("button", name="Continue").click()
                page.get_by_role("button", name="Continue").click()
                page.locator("input[placeholder='Ramesh Kumar']").fill("Ramesh E2E")
                page.get_by_role("button", name="Scan").click()
                page.wait_for_url("**/scan", timeout=15000)

                # 3. Upload sample_rx.png -> scan -> edit dose -> confirm
                page.locator("input[type='file']").set_input_files(str(REPO_ROOT / "sample_rx.png"))
                page.wait_for_selector("button:has-text('Scan prescription')", timeout=15000)
                page.get_by_role("button", name="Scan prescription").click()
                page.wait_for_selector("text=Confirm & save to schedule", timeout=30000)
                if not args.ci:
                    page.screenshot(path=str(SCREENSHOTS_DIR / "pwa_scan_review.png"), full_page=True)

                # Edit first dose field to 850 mg
                dose_inputs = page.locator("xpath=//label[contains(., 'Dose')]/following-sibling::input")
                assert dose_inputs.count() > 0, "Expected dose input field"
                dose_inputs.first.fill("850 mg")
                assert dose_inputs.first.input_value() == "850 mg"
                page.get_by_role("button", name="Confirm & save to schedule").click()
                page.wait_for_url("**/today", timeout=15000)
                try:
                    page.wait_for_selector("text=850 mg", timeout=10000)
                except Exception:
                    print("TODAY BODY TEXT:", page.locator("body").inner_text())
                    print("API LOG:", (tmp_path / "api.log").read_text(errors="replace"))
                    raise

                # 4. Mark first dose taken online
                taken_btns = page.get_by_role("button", name="Taken")
                assert taken_btns.count() >= 2
                taken_btns.first.click()
                page.wait_for_timeout(800)

                # 5. Offline test: mark another dose taken while offline -> back online -> sync -> reload
                ctx.set_offline(True)
                taken_btns = page.get_by_role("button", name="Taken")
                if taken_btns.count() >= 1:
                    taken_btns.first.click()
                    page.wait_for_timeout(800)
                ctx.set_offline(False)
                page.evaluate("window.dispatchEvent(new Event('online'))")
                page.wait_for_timeout(1500)
                page.reload(wait_until="networkidle")
                page.wait_for_selector("text=850 mg", timeout=15000)
                page.wait_for_timeout(1000)
                assert page.locator("text=queued update").count() == 0
                assert page.get_by_text("taken", exact=True).count() >= 2
                if not args.ci:
                    page.screenshot(path=str(SCREENSHOTS_DIR / "pwa_today.png"), full_page=True)

                # Timeline screenshot
                page.goto(f"{base_url}/timeline", wait_until="networkidle")
                page.wait_for_selector("text=Health timeline")
                if not args.ci:
                    page.screenshot(path=str(SCREENSHOTS_DIR / "pwa_timeline.png"), full_page=True)

                # 6. Create family invite & accept as caregiver in fresh browser context
                page.goto(f"{base_url}/family", wait_until="networkidle")
                page.get_by_role("button", name="Create invite link & QR").click()
                page.wait_for_selector("text=/invite/", timeout=10000)
                if not args.ci:
                    page.screenshot(path=str(SCREENSHOTS_DIR / "pwa_family.png"), full_page=True)
                invite_text = page.locator("p.font-mono").first.inner_text()
                invite_url = invite_text.strip()

                cg_ctx = browser.new_context(viewport={"width": 390, "height": 844})
                cg_page = cg_ctx.new_page()
                cg_page.goto(f"{base_url}/welcome", wait_until="networkidle")
                cg_page.get_by_role("tab", name="Create account").click()
                cg_page.locator("#identifier").fill("e2e_caregiver@example.com")
                cg_page.locator("#password").fill("StrongPassword123!")
                cg_page.locator("input[type='checkbox']").first.check()
                cg_page.get_by_role("button", name="Create account").click()
                cg_page.wait_for_url("**/onboarding", timeout=15000)
                cg_page.goto(invite_url, wait_until="networkidle")
                cg_page.wait_for_url("**/family", timeout=15000)
                cg_page.wait_for_selector("text=Ramesh E2E", timeout=15000)

                # Verify disclaimer on visible UI
                footer_txt = cg_page.locator("footer").inner_text().lower()
                assert "does not give medical advice" in footer_txt

                cg_ctx.close()
                ctx.close()
                browser.close()
                print("Playwright PWA E2E flow PASSED cleanly!")
        finally:
            kill_proc_tree(api_proc)
            kill_proc_tree(web_proc)
            api_log.close()
            web_log.close()


if __name__ == "__main__":
    main()
