"""Deterministic local HTTP test fixture server for browser operator verification."""

from __future__ import annotations

import http.server
import socket
import threading
from typing import Any
from urllib.parse import parse_qs, urlparse


class WebFixtureHandler(http.server.BaseHTTPRequestHandler):
    server: WebFixtureServer

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress routine HTTP request logging during tests
        pass

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/":
            self._send_html(
                "<h1>ASHER Test Fixture Index</h1>"
                "<ul>"
                "<li><a href='/form/step1'>Multi-step Form</a></li>"
                "<li><a href='/delayed'>Delayed Content</a></li>"
                "<li><a href='/download'>Download Test</a></li>"
                "<li><a href='/checkpoint/captcha'>CAPTCHA Checkpoint</a></li>"
                "<li><a href='/checkpoint/login'>Login Checkpoint</a></li>"
                "<li><a href='/checkpoint/mfa'>MFA Checkpoint</a></li>"
                "<li><a href='/checkpoint/bot'>Bot Blocked Checkpoint</a></li>"
                "</ul>"
            )
        elif path == "/form/step1":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Form Step 1</title></head><body>"
                "<h1>Registration Step 1</h1>"
                "<form method='POST' action='/form/step2'>"
                "  <div><label for='name'>Full Name</label>"
                "  <input type='text' id='name' name='name' aria-label='Full Name' placeholder='Enter your name' required></div>"
                "  <div><label for='email'>Email Address</label>"
                "  <input type='email' id='email' name='email' aria-label='Email Address' placeholder='Enter your email' required></div>"
                "  <button type='submit' role='button' id='next-btn' data-testid='next-step-btn'>Next Step</button>"
                "</form></body></html>"
            )
        elif path == "/form/step2":
            name = query.get("name", ["Alice"])[0]
            email = query.get("email", ["alice@example.com"])[0]
            self._send_html(
                "<!DOCTYPE html><html><head><title>Form Step 2</title></head><body>"
                "<h1>Registration Step 2</h1>"
                f"<p id='applicant-info'>Registering: {name} ({email})</p>"
                "<form method='POST' action='/form/complete'>"
                f"  <input type='hidden' name='name' value='{name}'>"
                f"  <input type='hidden' name='email' value='{email}'>"
                "  <div><label for='role'>Preferred Role</label>"
                "  <select id='role' name='role' aria-label='Preferred Role'>"
                "    <option value='Developer'>Developer</option>"
                "    <option value='Designer'>Designer</option>"
                "    <option value='Manager'>Manager</option>"
                "  </select></div>"
                "  <div><label><input type='checkbox' id='terms' name='terms' aria-label='Accept Terms and Conditions'> Accept Terms and Conditions</label></div>"
                "  <button type='submit' role='button' id='submit-btn' data-testid='submit-registration-btn'>Submit Registration</button>"
                "</form></body></html>"
            )
        elif path == "/form/complete":
            name = query.get("name", ["Alice"])[0]
            email = query.get("email", ["alice@example.com"])[0]
            role = query.get("role", ["Developer"])[0]
            self._send_html(
                "<!DOCTYPE html><html><head><title>Registration Complete</title></head><body>"
                "<h1 data-testid='confirmation-header'>Registration Successful</h1>"
                "<div data-testid='confirmation-banner' class='banner'>Registration Successful</div>"
                f"<p id='record-summary' data-testid='record-summary'>Record saved for {name} ({email}) with role {role}.</p>"
                "<span id='record-id' data-testid='record-id'>REC-984321</span>"
                "</body></html>"
            )
        elif path == "/delayed":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Delayed Content</title></head><body>"
                "<h1>Delayed Loading Page</h1>"
                "<div id='container'><p id='loading-status'>Loading delayed elements...</p></div>"
                "<script>"
                "  setTimeout(function() {"
                "    var container = document.getElementById('container');"
                "    container.innerHTML = '<button id=\"delayed-btn\" data-testid=\"delayed-action-btn\" role=\"button\">Delayed Action Ready</button><div id=\"delayed-text\" data-testid=\"delayed-result\">Async Content Loaded</div>';"
                "  }, 600);"
                "</script>"
                "</body></html>"
            )
        elif path == "/download":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Download Test</title></head><body>"
                "<h1>Download Center</h1>"
                "<p>Click below to download the verification report.</p>"
                "<a href='/download/sample.txt' role='button' id='download-link' data-testid='download-link' download='sample.txt'>Download Report</a>"
                "</body></html>"
            )
        elif path == "/download/sample.txt":
            payload = b"ASHER Verified Browser Artifact\nVersion: 1.0\nStatus: CONFIRMED\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Disposition", 'attachment; filename="sample.txt"')
            self.end_headers()
            self.wfile.write(payload)
        elif path == "/checkpoint/captcha":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Security Checkpoint</title></head><body>"
                "<h1>Human Verification Required</h1>"
                "<div class='g-recaptcha' id='captcha-box' data-testid='captcha-container'>"
                "  <iframe src='about:blank' title='reCAPTCHA' style='width:300px;height:80px;'></iframe>"
                "</div>"
                "<p>Please complete the CAPTCHA challenge below.</p>"
                "<form method='POST' action='/checkpoint/solve'>"
                "  <input type='hidden' name='checkpoint' value='captcha'>"
                "  <button type='submit' id='solve-captcha-btn' role='button'>Simulate Manual Solution</button>"
                "</form>"
                "</body></html>"
            )
        elif path == "/checkpoint/login":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Sign In</title></head><body>"
                "<h1>Account Sign In</h1>"
                "<form method='POST' action='/checkpoint/solve'>"
                "  <input type='hidden' name='checkpoint' value='login'>"
                "  <div><label for='username'>Username</label><input type='text' id='username' name='username'></div>"
                "  <div><label for='password'>Password</label><input type='password' id='password' name='password' data-testid='password-field'></div>"
                "  <button type='submit' role='button' id='login-btn'>Sign In</button>"
                "</form>"
                "</body></html>"
            )
        elif path == "/checkpoint/mfa":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Two-Factor Authentication</title></head><body>"
                "<h1>Two-Factor Authentication</h1>"
                "<p>Enter the 6-digit verification code sent to your device.</p>"
                "<form method='POST' action='/checkpoint/solve'>"
                "  <input type='hidden' name='checkpoint' value='mfa'>"
                "  <div><label for='otp'>Verification Code</label>"
                "  <input type='text' id='otp' name='otp' autocomplete='one-time-code' data-testid='otp-input' placeholder='000000'></div>"
                "  <button type='submit' role='button' id='verify-mfa-btn'>Verify Code</button>"
                "</form>"
                "</body></html>"
            )
        elif path == "/checkpoint/bot":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Attention Required! | Cloudflare</title></head><body>"
                "<h1>Checking your browser before accessing...</h1>"
                "<p>Please stand by while we verify you are not an automated bot.</p>"
                "<div class='cf-turnstile'>Turnstile Verification</div>"
                "</body></html>"
            )
        elif path == "/checkpoint/solved":
            self._send_html(
                "<!DOCTYPE html><html><head><title>Protected Dashboard</title></head><body>"
                "<h1 data-testid='checkpoint-solved'>Verification Complete</h1>"
                "<p id='protected-area' data-testid='protected-content'>Welcome to the authenticated owner dashboard.</p>"
                "</body></html>"
            )
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")

    def do_POST(self) -> None:
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length).decode("utf-8")
        fields = parse_qs(post_data)

        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/form/step2":
            name = fields.get("name", ["Alice"])[0]
            email = fields.get("email", ["alice@example.com"])[0]
            self.send_response(303)
            self.send_header("Location", f"/form/step2?name={name}&email={email}")
            self.end_headers()
        elif path == "/form/complete":
            name = fields.get("name", ["Alice"])[0]
            email = fields.get("email", ["alice@example.com"])[0]
            role = fields.get("role", ["Developer"])[0]
            self.send_response(303)
            self.send_header("Location", f"/form/complete?name={name}&email={email}&role={role}")
            self.end_headers()
        elif path == "/checkpoint/solve":
            self.send_response(303)
            self.send_header("Location", "/checkpoint/solved")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def _send_html(self, content: str) -> None:
        payload = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class WebFixtureServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.server = http.server.ThreadingHTTPServer((host, port), WebFixtureHandler)
        self.server.server = self  # type: ignore[attr-defined]
        self.host, self.port = self.server.server_address
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self) -> str:
        self.thread.start()
        return self.base_url

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3.0)
