"""Run explicitly with unittest discover -s tests -p browser_flows.py."""

import socket
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright, Error

from app.main import app
from app.models import User
from app.security import hash_password
from test_requests import PHOTO, RequestFixture


class BrowserFlows(RequestFixture):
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

        def upload():
            field("photo").set_input_files(dict(name=PHOTO[0], buffer=PHOTO[1], mimeType=PHOTO[2]))

        def report(location):
            field("request_type").select_option("Plumbing")
            field("location_id").select_option(location)
            field("location_details").fill("Room 22")
            field("description").fill("Tap leaking")
            upload()
            page.locator("form .primary").click()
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
            page.wait_for_function("!document.querySelector('button.primary:disabled')")
            wait("Changes saved.")

        page.set_viewport_size({"width": 375, "height": 812})
        page.goto(url, wait_until="domcontentloaded")
        wait("Secretary Sign In")
        fit()
        click("Report an Issue")
        field("request_type").wait_for()
        self.assertEqual(set(page.locator("form [name]").evaluate_all("els => els.map(el => el.name)")),
                         {"request_type", "location_id", "location_details", "description", "photo"})
        code = report("other")
        click("Copy tracking code")
        wait("Copied")
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), code)
        click("Track Request")
        field("request_code").fill("bad")
        click("Check status")
        page.locator("[role=alert]:not(:empty)").wait_for()
        field("request_code").fill(code)
        click("Check status")
        wait("Unlisted location")
        self.assertNotIn("Room 22", page.locator("#result").inner_text())
        click("← Home")
        click("Secretary Sign In")
        click("Department Secretary signup")
        email = "ana.cruz@evsu.edu.ph"
        field("full_name").fill("Ana Cruz")
        field("email").fill(email)
        field("department_id").select_option(label="IT")
        field("password").fill(password)
        click("Register")
        wait("Verify email")
        field("code").fill(mail.call_args.args[2])
        page.locator("form .primary").click()
        wait("Await administrator approval")
        login(email)
        wait("active account required")
        login("user0@evsu.edu.ph")
        wait("Recent requests")
        fit()
        click("Accounts")
        wait("Ana Cruz")
        fit()
        saved("Activate")
        click("Campus management")
        wait("Predefined locations")
        field("name").fill("Arts")
        saved("Add department")
        click("Personnel")
        field("full_name").fill("Ben")
        saved("Add person")
        field("full_name").fill("Chris")
        saved("Add person")
        page.set_viewport_size({"width": 1366, "height": 900})
        click("Requests")
        click("#1 · Plumbing")
        page.locator(".photos img").wait_for()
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
        click("Track Request")
        field("request_code").fill(code)
        click("Check status")
        page.locator("#result .completed").wait_for()
        tracked = page.locator("#result").inner_text()
        for private in ("Ben", "Chris", "Room 22", "Tap leaking", "Pipe replaced", "Waiting for supplies"):
            self.assertNotIn(private, tracked)
        self.assertNotIn(code, page.url)
        login(email)
        wait("Recent requests")
        click("My account")
        wait("Verified · Active")
        click("Submit request")
        report("1")
        page.locator("nav").get_by_text("My requests").click()
        wait("#2 · Plumbing")
        self.assertNotIn("#1 ·", page.locator("main").inner_text())
        click("#2 · Plumbing")
        wait("Progress timeline")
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
