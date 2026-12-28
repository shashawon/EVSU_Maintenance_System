"""Run explicitly with unittest discover -s tests -p browser_flows.py."""

import socket
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright, Error
from sqlalchemy import create_engine

from app.main import app
from app.models import User
from app.security import hash_password
from test_requests import PHOTO, RequestFixture


class BrowserFlows(RequestFixture):
    def fixture_engine(self):
        # Concurrent browser requests need independent SQLite connections.
        return create_engine("sqlite:///" + (self.root / "browser.sqlite").as_posix())

    @patch("psycopg2.connect", side_effect=AssertionError("Browser tests require isolated SQLite"))
    def test_portals(self, postgres):
        password = "fixture-pass"
        for user in self.db.query(User):
            user.password_hash = hash_password(password)
        self.db.commit()
        with socket.socket() as sock, patch("app.codes.send_code") as mail, sync_playwright() as pw:
            sock.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.05)
                self.assertTrue(server.started)
                try:
                    browser = pw.chromium.launch()
                except Error:
                    browser = pw.chromium.launch(channel="chrome")
                page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
                page.set_default_timeout(10000)
                page.set_default_navigation_timeout(30000)
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                try:
                    self.exercise(page, f"http://127.0.0.1:{sock.getsockname()[1]}/", mail, password)
                    self.assertEqual(errors, [])
                    postgres.assert_not_called()
                except Exception:
                    print("Browser workflow failed on", page.url.partition("#")[2].split("/")[0])
                    raise
                finally:
                    browser.close()
            finally:
                server.should_exit = True
                thread.join(5)

    def exercise(self, page, url, mail, password):
        def click(text):
            page.get_by_text(text, exact=True).first.click()

        def wait(text):
            page.get_by_text(text, exact=False).first.wait_for()

        def field(name):
            return page.locator(f'[name="{name}"]').first

        def fit():
            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url)

        def check_portal_widths():
            original = page.viewport_size
            for width in (320, 768, 1024, 1366, 1900):
                page.set_viewport_size({"width": width, "height": 768})
                fit()
                self.assertTrue(page.evaluate("""() => [...document.querySelectorAll('.sidebar,.content')]
                    .every(el => el.scrollWidth <= el.clientWidth)"""), width)
            page.set_viewport_size(original)

        def upload():
            field("photo").set_input_files(dict(name=PHOTO[0], buffer=PHOTO[1], mimeType=PHOTO[2]))

        def report(location):
            field("request_type").select_option("Plumbing")
            field("location_id").select_option(location)
            field("location_details").fill("Room 22")
            field("description").fill("Tap leaking")
            upload()
            field("photo").locator("xpath=ancestor::form").locator(".primary").click()
            wait("Request submitted")
            fit()
            return page.locator("#code").input_value()

        def login(email):
            if not page.url.endswith("#login"):
                page.goto(url + "#login", wait_until="domcontentloaded")
            field("email").fill(email)
            field("password").fill(password)
            click("Sign in")

        def update(state):
            field("status").select_option(state)
            if state == "rejected":
                field("rejection_reason").fill("Duplicate")
            saved("Save update")

        def saved(text):
            with page.expect_response(lambda r: r.request.method in ("PATCH", "POST", "DELETE")) as event:
                click(text)
            self.assertTrue(event.value.ok, event.value.status)
            page.wait_for_function("!document.querySelector('button.primary:disabled, #view[aria-busy=true]')")
            wait("Changes saved.")

        page.set_viewport_size({"width": 375, "height": 812})
        loader = page.locator("#loading-screen")
        pending = []
        page.route("**/static/main.js", lambda route: pending.append(route), times=1)
        page.goto(url, wait_until="commit")
        loader.wait_for()
        pending.pop().continue_()
        wait("Secretary Sign In")
        loader.wait_for(state="hidden")
        fit()
        field("request_code").fill("WRF-")
        for route, title in (("privacy", "Privacy Notice"), ("terms", "Terms")):
            page.locator(f".campus-footer a[href='#{route}']").click()
            page.get_by_role("dialog", name=title).wait_for()
            page.locator(".campus-banner").wait_for()
            fit()
            click("Close")
            page.wait_for_url(url + "#home")
            self.assertEqual(field("request_code").input_value(), "WRF-")
        page.goto(url + "#privacy")
        page.reload()
        page.locator("dialog a[href='#terms']").click()
        page.get_by_role("dialog", name="Terms").wait_for()
        page.reload()
        page.get_by_role("dialog", name="Terms").wait_for()
        page.keyboard.press("Escape")
        page.wait_for_url(url + "#home")
        click("Report an Issue")
        field("request_type").wait_for()
        self.assertEqual(set(page.locator("dialog form [name]").evaluate_all("els => els.map(el => el.name)")),
                         {"request_type", "location_id", "location_details", "description", "photo"})
        code = report("other")
        click("Copy tracking code")
        wait("Copied")
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), code)
        page.locator("dialog a[href='#track']").click()
        page.wait_for_function("document.activeElement.id === 'tracking-code'")
        page.locator(".campus-banner").wait_for()
        field("request_code").fill("bad")
        click("Track Request")
        page.locator("[role=alert]:not(:empty)").wait_for()
        field("request_code").fill(code)
        click("Track Request")
        wait("Unlisted location")
        self.assertNotIn("Room 22", page.locator("#result").inner_text())
        click("Close")
        click("Secretary Sign In")
        page.locator("dialog form[data-action=login]").wait_for()
        page.keyboard.press("Escape")
        page.wait_for_url(url + "#home")
        click("Secretary Sign In")
        click("Department Secretary signup")
        page.locator("dialog form[data-action=register]").wait_for()
        email = "ana.cruz@evsu.edu.ph"
        field("full_name").fill("Ana Cruz")
        field("email").fill(email)
        field("department_id").select_option(label="IT")
        field("password").fill(password)
        click("Register")
        wait("Verify email")
        field("code").fill(mail.call_args.args[2])
        page.locator("dialog form[data-action=verify] .primary").click()
        wait("Await administrator approval")
        login(email)
        wait("active account required")
        page.route("**/accounts/me", lambda route: pending.append(route), times=1)
        login("user0@evsu.edu.ph")
        loader.wait_for()
        pending.pop().fulfill(status=503, json={"detail": "Temporary test error"})
        wait("Temporary test error")
        loader.wait_for(state="hidden")
        click("Retry")
        wait("Recent requests")
        fit()
        click("Accounts")
        wait("Ana Cruz")
        fit()
        saved("Activate")
        click("Campus management")
        wait("Predefined locations")
        check_portal_widths()
        field("name").fill("Arts")
        saved("Add department")
        click("Personnel")
        field("full_name").fill("Ben")
        saved("Add person")
        field("full_name").fill("Chris")
        saved("Add person")
        check_portal_widths()
        page.set_viewport_size({"width": 1366, "height": 900})
        click("Requests")
        click("#1 · Plumbing")
        page.locator(".photos img").wait_for()
        page.locator(".photos button").first.click()
        page.locator("dialog.photo-viewer img").wait_for()
        page.keyboard.press("Escape")
        page.locator("dialog.photo-viewer").wait_for(state="detached")
        check_portal_widths()
        field("budget_status").select_option("unavailable")
        field("materials_status").select_option("partially_available")
        field("estimated_completion_date").fill("2030-05-20")
        update("approved")
        field("remarks").fill("Waiting for supplies")
        update("on_hold")
        wait("Waiting for supplies")
        saved("Assign")
        wait("Remove")
        saved("Remove")
        saved("Assign")
        saved("Assign")
        self.assertEqual(page.get_by_text("Remove", exact=True).count(), 2)
        check_portal_widths()
        field("budget_status").select_option("available")
        field("materials_status").select_option("available")
        update("in_progress")
        page.locator('form[data-action="progress"] input[name="remarks"]').fill("Pipe replaced")
        upload()
        saved("Add progress photo")
        wait("Pipe replaced")
        page.locator(".photos img").nth(1).wait_for()
        update("completed")
        click("History")
        wait("#1 · Plumbing")
        click("Reports")
        wait("Completed this month")
        wait("Ben, Chris")
        wait("Anonymous")
        self.assertNotIn("Tap leaking", page.locator("main").inner_text())
        with page.expect_download(timeout=30000) as download:
            click("Download MAR PDF")
        self.assertTrue(download.value.path().read_bytes().startswith(b"%PDF"))
        click("Sign out")
        wait("Secretary Sign In")
        field("request_code").fill(code)
        click("Track Request")
        page.locator("#result .completed").wait_for()
        tracked = page.locator("#result").inner_text()
        for private in ("Ben", "Chris", "Room 22", "Tap leaking", "Pipe replaced", "Waiting for supplies"):
            self.assertNotIn(private, tracked)
        self.assertNotIn(code, page.url)
        self.assertNotIn(code, tracked)
        click("Close")
        click("Secretary Sign In")
        click("Forgot password?")
        page.locator("dialog form[data-action=forgot-password] input").fill(email)
        click("Send reset code")
        page.locator("dialog form[data-action=reset-password]").wait_for()
        self.assertEqual(field("email").input_value(), email)
        field("code").fill(mail.call_args.args[2])
        field("new_password").fill(password + "-changed")
        page.locator("dialog form .primary").click()
        wait("Password reset. Sign in again.")
        field("password").fill(password + "-changed")
        click("Sign in")
        wait("Recent requests")
        check_portal_widths()
        click("My account")
        wait("Verified · Active")
        click("Submit request")
        report("1")
        page.locator("nav").get_by_text("My requests").click()
        wait("#2 · Plumbing")
        self.assertNotIn("#1 ·", page.locator("main").inner_text())
        click("#2 · Plumbing")
        wait("Progress timeline")
        check_portal_widths()
        self.assertFalse(page.locator('[data-action="assign"]').count())
        self.assertFalse(page.locator('[data-action="review"]').count())
        for route, expected in [("/requests/mine/1", 404), ("/requests/attachments/1", 404),
                                ("/requests/admin", 403), ("/accounts", 403), ("/personnel", 403),
                                ("/reports/monthly.pdf?month=1&year=2026", 403)]:
            self.assertEqual(page.evaluate("""async path => (await fetch(path, {
                headers: {Authorization: 'Bearer ' + sessionStorage.getItem('access')}
            })).status""", route), expected)
        click("Sign out")
        wait("Secretary Sign In")
        login("user0@evsu.edu.ph")
        click("Requests")
        click("#2 · Plumbing")
        update("rejected")
        wait("Duplicate")
