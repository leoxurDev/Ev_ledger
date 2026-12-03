"""End-to-end Playwright browser verification and responsive screenshot audit."""

import csv
import io
import os
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = Path(
    "/Users/hariprasathm/.gemini/antigravity/brain/eab1a841-455e-4ffa-bc41-de7c7171c72f/scratch/screenshots"
)
IST = ZoneInfo("Asia/Kolkata")
PORT = 8765
BASE_URL = f"http://127.0.0.1:{PORT}"


def wait_for_server(url: str, timeout: float = 20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=2) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Server at {url} did not become ready in time.")


def ist_input(dt: datetime) -> str:
    return dt.astimezone(IST).strftime("%Y-%m-%dT%H:%M")


def check_no_horizontal_overflow(page, label: str):
    metrics = page.evaluate(
        """() => ({
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
            bodyScrollWidth: document.body.scrollWidth
        })"""
    )
    if metrics["scrollWidth"] > metrics["innerWidth"]:
        raise AssertionError(
            f"Horizontal overflow at {label}: scrollWidth={metrics['scrollWidth']} > innerWidth={metrics['innerWidth']}"
        )


def main():
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_db = Path(tempfile.gettempdir()) / "evlog_playwright_verify.sqlite3"
    if tmp_db.exists():
        tmp_db.unlink()

    env = os.environ.copy()
    env["DEBUG"] = "False"
    env["SECRET_KEY"] = secrets.token_urlsafe(48)
    env["ALLOWED_HOSTS"] = "127.0.0.1,localhost"
    env["CSRF_TRUSTED_ORIGINS"] = BASE_URL
    env["SQLITE_DB_PATH"] = str(tmp_db)
    env["SESSION_COOKIE_SECURE"] = "False"
    env["CSRF_COOKIE_SECURE"] = "False"

    py = str(BASE_DIR / ".venv" / "bin" / "python")
    subprocess.run([py, "manage.py", "migrate"], cwd=BASE_DIR, env=env, check=True)
    subprocess.run([py, "manage.py", "load_cars"], cwd=BASE_DIR, env=env, check=True)
    subprocess.run([py, "manage.py", "collectstatic", "--noinput"], cwd=BASE_DIR, env=env, check=True)

    server = subprocess.Popen(
        [py, "manage.py", "runserver", f"127.0.0.1:{PORT}", "--noreload"],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        wait_for_server(f"{BASE_URL}/accounts/login/")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1366, "height": 768}, accept_downloads=True)
            page = context.new_page()

            # 1. Signup -> empty dashboard with Add your first car
            page.goto(f"{BASE_URL}/accounts/signup/")
            page.fill('input[name="username"]', "pw_driver")
            page.fill('input[name="password1"]', "PlaywrightEv2026!")
            page.fill('input[name="password2"]', "PlaywrightEv2026!")
            page.click('main button[type="submit"]')
            page.wait_for_url(f"{BASE_URL}/")
            assert "Add your first car" in page.content()

            # 2. Catalogue search + filter + copy with overridden capacity 40.00 kWh
            page.click("text=Add your first car")
            page.wait_for_url(f"{BASE_URL}/garage/catalogue/")
            page.select_option('select[name="brand"]', "Tata")
            page.fill('input[name="q"]', "Nexon")
            page.click('button:has-text("Filter")')
            page.locator('a:has-text("Copy to Garage")').first.click()
            page.fill('input[name="name"]', "My Nexon 40")
            page.fill('input[name="usable_capacity_kwh"]', "40.00")
            page.click('main button[type="submit"]')
            page.wait_for_load_state("networkidle")
            assert "My Nexon 40" in page.content()

            # 3. Custom car path
            page.goto(f"{BASE_URL}/garage/add-custom/")
            page.fill('input[name="name"]', "City Custom 24")
            page.fill('input[name="usable_capacity_kwh"]', "24.00")
            page.fill('input[name="max_ac_kw"]', "3.30")
            page.click('main button[type="submit"]')
            page.wait_for_load_state("networkidle")
            assert "City Custom 24" in page.content()

            # 4. Log 20% -> 80% on 40 kWh car at ₹18.50/kWh => 24.000 kWh, ₹444.00
            now = datetime.now(IST)
            page.goto(f"{BASE_URL}/log/")
            page.select_option('select[name="car"]', label="My Nexon 40")
            page.check('input[name="charger_type"][value="AC"]')
            page.fill('input[name="charged_at"]', ist_input(now - timedelta(hours=10)))
            page.check('input[name="input_mode"][value="percent"]')
            page.fill('input[name="start_percent"]', "20")
            page.fill('input[name="end_percent"]', "80")
            page.fill('input[name="manual_rate_inr"]', "18.50")
            page.click('main button[type="submit"]')
            page.wait_for_url(f"{BASE_URL}/")
            dash_text = page.inner_text("main")
            assert "24.000 kWh" in dash_text
            assert "₹444.00" in dash_text

            # Verify CSV download contains the charge
            with page.expect_download() as dl_info:
                page.goto(f"{BASE_URL}/sessions/")
                page.click('a:has-text("Export CSV")')
            dl_path = dl_info.value.path()
            csv_rows = list(csv.reader(io.StringIO(Path(dl_path).read_text(encoding="utf-8"))))
            assert len(csv_rows) == 2
            assert csv_rows[1][6] == "24.000"
            assert csv_rows[1][8] == "444.00"

            # 5. Log kWh mode 12 kWh from 10% on 40 kWh => 40.0%
            page.goto(f"{BASE_URL}/log/")
            page.select_option('select[name="car"]', label="My Nexon 40")
            page.check('input[name="charger_type"][value="AC"]')
            page.fill('input[name="charged_at"]', ist_input(now - timedelta(hours=8)))
            page.check('input[name="input_mode"][value="kwh"]')
            page.fill('input[name="start_percent"]', "10")
            page.fill('input[name="kwh_added"]', "12")
            page.fill('input[name="manual_rate_inr"]', "10.00")
            page.click('main button[type="submit"]')
            page.wait_for_url(f"{BASE_URL}/")
            assert "40.0%" in page.inner_text("main")

            # 6. Log 3 DC charges on My Nexon 40 to trigger banner
            for hrs in (5, 4, 3):
                page.goto(f"{BASE_URL}/log/")
                page.select_option('select[name="car"]', label="My Nexon 40")
                page.check('input[name="charger_type"][value="DC"]')
                page.fill('input[name="charged_at"]', ist_input(now - timedelta(hours=hrs)))
                page.check('input[name="input_mode"][value="percent"]')
                page.fill('input[name="start_percent"]', "20")
                page.fill('input[name="end_percent"]', "75")
                page.click('main button[type="submit"]')
                page.wait_for_url(f"{BASE_URL}/")

            dash_text = page.inner_text("main")
            assert "Use AC for your next charge" in dash_text
            assert "DC streak: 3/3" in dash_text

            # 7. Import 127.50 manufacturer cycles on My Nexon 40 + invalid CSV preserves 127.50
            page.locator('a:has-text("My Nexon 40")').first.click()
            page.wait_for_load_state("networkidle")
            car_detail_url = page.url

            good_csv = Path(tempfile.gettempdir()) / "pw_cycles_good.csv"
            good_csv.write_text("cycle_count\n127.50\n", encoding="utf-8")
            page.set_input_files('input[name="csv_file"]', str(good_csv))
            page.click('button:has-text("Import cycle reading")')
            page.wait_for_load_state("networkidle")
            assert "127.50" in page.inner_text("main")

            bad_csv = Path(tempfile.gettempdir()) / "pw_cycles_bad.csv"
            bad_csv.write_text("cycle_count\n-10\n", encoding="utf-8")
            page.set_input_files('input[name="csv_file"]', str(bad_csv))
            page.click('button:has-text("Import cycle reading")')
            page.wait_for_load_state("networkidle")
            assert "127.50" in page.inner_text("main")

            # 8. Also log one AC session on City Custom 24 so multi-car dashboard looks complete
            page.goto(f"{BASE_URL}/log/")
            page.select_option('select[name="car"]', label="City Custom 24")
            page.check('input[name="charger_type"][value="AC"]')
            page.fill('input[name="charged_at"]', ist_input(now - timedelta(hours=2)))
            page.check('input[name="input_mode"][value="percent"]')
            page.fill('input[name="start_percent"]', "25")
            page.fill('input[name="end_percent"]', "85")
            page.click('main button[type="submit"]')
            page.wait_for_url(f"{BASE_URL}/")

            # 9. Test Service Worker & Offline Fallback
            sw_ready = page.evaluate(
                """async () => {
                    if (!('serviceWorker' in navigator)) return false;
                    const reg = await navigator.serviceWorker.ready;
                    return Boolean(reg && reg.active);
                }"""
            )
            assert sw_ready, "Service worker did not activate"
            # Wait briefly to ensure precache completes, then reload once so SW controls page
            page.reload()
            page.wait_for_load_state("networkidle")
            context.set_offline(True)
            page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
            offline_text = page.inner_text("main")
            assert "Offline charge entry is not supported" in offline_text
            assert "My Nexon 40" not in offline_text
            context.set_offline(False)

            # 10. Theme selection persistence across reload
            page.goto(f"{BASE_URL}/accounts/settings/")
            page.select_option("#id_theme", "dark")
            page.click('button:has-text("Save preferences")')
            page.wait_for_load_state("networkidle")
            page.reload()
            assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"

            # 11. Viewport & theme screenshot sweep
            standard_viewports = [
                (200, 200),
                (360, 800),
                (768, 1024),
                (1366, 768),
                (1920, 1080),
                (3840, 2160),
                (7680, 4320),
            ]

            for theme in ("light", "dark"):
                page.goto(f"{BASE_URL}/accounts/settings/")
                page.select_option("#id_theme", theme)
                page.select_option("#id_display_mode", "auto")
                page.click('button:has-text("Save preferences")')
                page.wait_for_load_state("networkidle")

                for w, h in standard_viewports:
                    page.set_viewport_size({"width": w, "height": h})
                    page.goto(f"{BASE_URL}/")
                    page.wait_for_load_state("networkidle")
                    check_no_horizontal_overflow(page, f"{theme}-{w}x{h}")
                    page.screenshot(path=str(SCREENSHOT_DIR / f"dash-{theme}-{w}x{h}.png"))

                # Verify phone forms (/log/ and /accounts/settings/) have no horizontal overflow
                page.set_viewport_size({"width": 360, "height": 800})
                for extra_path, name in (("/log/", "log"), ("/accounts/settings/", "settings")):
                    page.goto(f"{BASE_URL}{extra_path}")
                    page.wait_for_load_state("networkidle")
                    check_no_horizontal_overflow(page, f"{theme}-360x800-{name}")

                # Dashboard mode at 1280x480
                page.goto(f"{BASE_URL}/accounts/settings/")
                page.select_option("#id_theme", theme)
                page.select_option("#id_display_mode", "dashboard")
                page.click('button:has-text("Save preferences")')
                page.wait_for_load_state("networkidle")
                page.set_viewport_size({"width": 1280, "height": 480})
                page.goto(f"{BASE_URL}/")
                page.wait_for_load_state("networkidle")
                check_no_horizontal_overflow(page, f"dashboard-mode-{theme}-1280x480")
                page.screenshot(path=str(SCREENSHOT_DIR / f"dashmode-{theme}-1280x480.png"))

            browser.close()
            print(f"Playwright verification passed! Screenshots saved to {SCREENSHOT_DIR}")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
        if tmp_db.exists():
            tmp_db.unlink()


if __name__ == "__main__":
    main()
