"""Dedicated Playwright browser operator with owned contexts, domain allowlists, and owner handoff."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
import hashlib
import os
from pathlib import Path
import queue
import re
import threading
import time
from typing import Any, Callable
from urllib.parse import urlparse

from asher.core.cancellation import CancellationToken, CancelledError
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.types import Evidence, EvidenceGrade, RiskLevel, ToolResult, VerificationResult

try:
    from playwright.sync_api import (  # type: ignore[import-untyped]
        Browser,
        BrowserContext,
        Page,
        Playwright,
        TimeoutError as PlaywrightTimeoutError,
        sync_playwright,
    )
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    Playwright = Browser = BrowserContext = Page = Any  # type: ignore[misc,assignment]
    PlaywrightTimeoutError = Exception  # type: ignore[misc,assignment]


@dataclass(frozen=True)
class PlaywrightConfig:
    allowed_domains: tuple[str, ...] = ("localhost", "127.0.0.1")
    allowed_roots: tuple[Path, ...] = ()
    protected_paths: tuple[Path, ...] = ()
    headless: bool = True
    default_timeout_ms: int = 5000
    viewport_width: int = 1280
    viewport_height: int = 800
    profiles_dir: Path | None = None
    downloads_dir: Path | None = None


@dataclass(frozen=True)
class CheckpointResult:
    detected: bool
    kind: str = ""  # "captcha" | "login" | "mfa" | "bot_blocked"
    message: str = ""
    selector: str = ""


def is_domain_allowed(url_or_netloc: str, allowed_domains: tuple[str, ...]) -> bool:
    """Checks whether the hostname in url_or_netloc matches the domain allowlist."""
    target = url_or_netloc if "://" in url_or_netloc else f"http://{url_or_netloc}"
    parsed = urlparse(target)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False
    for pattern in allowed_domains:
        pattern = pattern.strip().lower()
        if not pattern:
            continue
        if pattern == "*":
            return True
        # Strip port if present in pattern
        pattern_host = pattern.split(":")[0]
        if host == pattern_host or host.endswith("." + pattern_host):
            return True
    return False


def validate_url(url: str, allowed_domains: tuple[str, ...]) -> tuple[bool, str, str]:
    """Validates URL scheme, netloc, embedded credentials, and domain allowlist."""
    url = url.strip()
    if not url:
        return False, "invalid_url", "URL cannot be empty."
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False, "invalid_scheme", f"Scheme '{parsed.scheme}' not allowed. Only HTTP and HTTPS are permitted."
    if not parsed.netloc:
        return False, "invalid_url", "URL must specify a valid host."
    if parsed.username or parsed.password:
        return False, "credentials_in_url", "URLs containing embedded credentials are prohibited."
    if not is_domain_allowed(parsed.netloc, allowed_domains):
        return (
            False,
            "domain_not_allowed",
            f"Domain '{parsed.hostname}' is not in the allowed domains list: {allowed_domains}.",
        )
    return True, "", ""


def resolve_safe_path(
    path_str: str,
    allowed_roots: tuple[Path, ...],
    protected_paths: tuple[Path, ...] = (),
) -> tuple[Path | None, str, str]:
    """Resolves and validates a filesystem path against allowed roots and protected paths."""
    if not path_str.strip():
        return None, "invalid_path", "Path string cannot be empty."
    try:
        resolved = Path(path_str).expanduser().resolve()
    except Exception as error:
        return None, "invalid_path", f"Path resolution failed: {type(error).__name__}"

    if not allowed_roots:
        return None, "no_allowed_roots", "No allowed roots configured for file operations."

    is_allowed = False
    for root in allowed_roots:
        try:
            root_res = root.resolve()
            if resolved == root_res or root_res in resolved.parents:
                is_allowed = True
                break
        except Exception:
            continue

    if not is_allowed:
        return None, "path_traversal", f"Target path '{resolved}' is outside all allowed roots: {allowed_roots}"

    for protected in protected_paths:
        try:
            prot_res = protected.resolve()
            if resolved == prot_res or prot_res in resolved.parents:
                return None, "protected_path", f"Target path '{resolved}' collides with protected path '{prot_res}'"
        except Exception:
            continue

    return resolved, "", ""


def detect_checkpoints(page: Page) -> CheckpointResult:
    """Inspects the page DOM and metadata for CAPTCHA, Login, MFA, or Bot blocking barriers."""
    try:
        title = (page.title() or "").lower()
        url = (page.url or "").lower()

        # 1. Bot detection / Cloudflare challenge
        if "cloudflare" in title or "checking your browser" in title or "attention required" in title:
            return CheckpointResult(
                detected=True,
                kind="bot_blocked",
                message="Automated bot detection or Cloudflare verification challenge page detected.",
                selector="title",
            )

        # 2. CAPTCHA challenges
        captcha_selectors = [
            ".g-recaptcha",
            ".h-captcha",
            ".cf-turnstile",
            "[id*='captcha' i]",
            "[class*='captcha' i]",
            "iframe[title*='recaptcha' i]",
            "iframe[src*='recaptcha' i]",
            "iframe[src*='hcaptcha' i]",
            "iframe[src*='turnstile' i]",
        ]
        for sel in captcha_selectors:
            try:
                locator = page.locator(sel)
                if locator.count() > 0 and locator.first.is_visible():
                    return CheckpointResult(
                        detected=True,
                        kind="captcha",
                        message="CAPTCHA challenge detected on the page.",
                        selector=sel,
                    )
            except Exception:
                continue

        # 3. MFA / Two-Factor Authentication challenges
        mfa_selectors = [
            "input[autocomplete*='one-time-code' i]",
            "input[name*='otp' i]",
            "input[name*='2fa' i]",
            "input[id*='otp' i]",
            "input[id*='2fa' i]",
        ]
        for sel in mfa_selectors:
            try:
                locator = page.locator(sel)
                if locator.count() > 0 and locator.first.is_visible():
                    return CheckpointResult(
                        detected=True,
                        kind="mfa",
                        message="Two-factor or MFA authentication verification required.",
                        selector=sel,
                    )
            except Exception:
                continue

        # 4. Login barrier (Password field present when not navigating to a known registration flow)
        try:
            pw_loc = page.locator("input[type='password']")
            if pw_loc.count() > 0 and pw_loc.first.is_visible():
                return CheckpointResult(
                    detected=True,
                    kind="login",
                    message="Password input login barrier detected.",
                    selector="input[type='password']",
                )
        except Exception:
            pass

    except Exception:
        pass

    return CheckpointResult(detected=False)


def _get_semantic_locator(
    page: Page,
    selector_type: str,
    selector_value: str,
    role_name: str | None = None,
) -> Any:
    """Returns a Playwright Locator given a semantic selector specification."""
    st = (selector_type or "css").strip().lower()
    if st == "role":
        if role_name:
            return page.get_by_role(selector_value, name=role_name)
        return page.get_by_role(selector_value)
    elif st == "label":
        return page.get_by_label(selector_value)
    elif st == "test_id":
        return page.get_by_test_id(selector_value)
    elif st == "text":
        return page.get_by_text(selector_value)
    elif st == "placeholder":
        return page.get_by_placeholder(selector_value)
    elif st in {"css", "selector"}:
        return page.locator(selector_value)
    else:
        raise ValueError(f"Unsupported selector_type: '{selector_type}'")


class PlaywrightWorker:
    """Dedicated background worker managing Playwright's single-threaded event loop and browser instances."""

    def __init__(self, config: PlaywrightConfig) -> None:
        self.config = config
        self._cmd_queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._active_profile: str = "ephemeral"
        self._running = False

    def is_alive(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def ensure_started(self) -> None:
        with self._lock:
            if not self.is_alive():
                self._running = True
                self._thread = threading.Thread(target=self._worker_loop, daemon=True, name="AsherPlaywrightWorker")
                self._thread.start()

    def _worker_loop(self) -> None:
        if not PLAYWRIGHT_AVAILABLE:
            self._running = False
            return

        try:
            self._playwright = sync_playwright().start()
        except Exception:
            self._running = False
            return

        while self._running:
            try:
                cmd, args, resp_q, token = self._cmd_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if cmd == "shutdown":
                self._cleanup_browser()
                if self._playwright is not None:
                    try:
                        self._playwright.stop()
                    except Exception:
                        pass
                    self._playwright = None
                resp_q.put((True, None))
                break

            try:
                if token is not None:
                    token.raise_if_cancelled()
                result = self._dispatch_cmd(cmd, args, token)
                if token is not None:
                    token.raise_if_cancelled()
                resp_q.put((True, result))
            except CancelledError as error:
                self._cleanup_browser()
                resp_q.put((False, error))
            except Exception as error:
                resp_q.put((False, error))

        self._running = False

    def _cleanup_browser(self) -> None:
        if self._context is not None:
            try:
                self._context.close()
            except Exception:
                pass
            self._context = None
            self._page = None

        if self._browser is not None:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None

    def _ensure_browser_and_page(self, profile: str = "ephemeral") -> Page:
        if self._playwright is None:
            raise RuntimeError("Playwright runtime is not initialized")

        if self._context is not None and self._active_profile == profile and self._page is not None:
            return self._page

        # Switching profile or cold start
        self._cleanup_browser()
        self._active_profile = profile

        if profile == "ephemeral":
            self._browser = self._playwright.chromium.launch(headless=self.config.headless)
            self._context = self._browser.new_context(
                viewport={"width": self.config.viewport_width, "height": self.config.viewport_height},
                accept_downloads=True,
            )
            self._page = self._context.new_page()
        else:
            # Persistent profile
            profile_dir = (
                (self.config.profiles_dir or (self.config.allowed_roots[0] / "browser_profiles")) / profile
                if self.config.allowed_roots
                else Path(os.getenv("TEMP", ".")) / "asher_browser_profiles" / profile
            )
            profile_dir.mkdir(parents=True, exist_ok=True)
            self._context = self._playwright.chromium.launch_persistent_context(
                str(profile_dir),
                headless=self.config.headless,
                viewport={"width": self.config.viewport_width, "height": self.config.viewport_height},
                accept_downloads=True,
            )
            self._page = self._context.pages[0] if self._context.pages else self._context.new_page()

        return self._page

    def _dispatch_cmd(self, cmd: str, args: dict[str, Any], cancellation=None) -> Any:
        token = cancellation or CancellationToken()
        token.raise_if_cancelled()
        if cmd == "open":
            profile = args.get("profile", "ephemeral")
            url = args["url"]
            timeout_ms = args.get("timeout_ms", self.config.default_timeout_ms)
            page = self._ensure_browser_and_page(profile)

            already_there = False
            if page.url and page.url != "about:blank":
                cp = detect_checkpoints(page)
                parsed_target = urlparse(url)
                parsed_page = urlparse(page.url)
                if not cp.detected and parsed_target.netloc == parsed_page.netloc:
                    if url == page.url or ("checkpoint" in parsed_target.path and "checkpoint" in parsed_page.path):
                        already_there = True

            if not already_there:
                token.raise_if_cancelled()
                page.goto(url, timeout=timeout_ms, wait_until="load")

            checkpoint = detect_checkpoints(page)
            return {
                "url": page.url,
                "title": page.title(),
                "checkpoint": checkpoint,
            }

        elif cmd == "act":
            if self._page is None:
                raise RuntimeError("No active browser page. Call 'open' first.")
            page = self._page
            action = args["action"]
            selector_type = args["selector_type"]
            selector_value = args["selector_value"]
            role_name = args.get("role_name")
            value = args.get("value")
            timeout_ms = args.get("timeout_ms", self.config.default_timeout_ms)

            locator = _get_semantic_locator(page, selector_type, selector_value, role_name)
            locator.wait_for(state="visible", timeout=timeout_ms)
            token.raise_if_cancelled()

            if action == "click":
                locator.click(timeout=timeout_ms)
            elif action == "fill":
                locator.fill(str(value or ""), timeout=timeout_ms)
            elif action == "select":
                locator.select_option(str(value or ""), timeout=timeout_ms)
            elif action == "check":
                locator.check(timeout=timeout_ms)
            elif action == "uncheck":
                locator.uncheck(timeout=timeout_ms)
            elif action == "hover":
                locator.hover(timeout=timeout_ms)
            else:
                raise ValueError(f"Unsupported action: '{action}'")

            # Allow brief time for DOM mutation or navigation
            time.sleep(0.1)
            checkpoint = detect_checkpoints(page)
            return {
                "action": action,
                "url": page.url,
                "title": page.title(),
                "checkpoint": checkpoint,
            }

        elif cmd == "download":
            if self._page is None:
                raise RuntimeError("No active browser page. Call 'open' first.")
            page = self._page
            selector_type = args["selector_type"]
            selector_value = args["selector_value"]
            role_name = args.get("role_name")
            target_path = Path(args["target_path"])
            timeout_ms = args.get("timeout_ms", 10000)

            locator = _get_semantic_locator(page, selector_type, selector_value, role_name)
            with page.expect_download(timeout=timeout_ms) as download_info:
                token.raise_if_cancelled()
                locator.click()

            download = download_info.value
            token.raise_if_cancelled()
            target_path.parent.mkdir(parents=True, exist_ok=True)
            download.save_as(str(target_path))

            file_size = target_path.stat().st_size
            sha256 = hashlib.sha256(target_path.read_bytes()).hexdigest()
            return {
                "saved_path": str(target_path),
                "size": file_size,
                "sha256": sha256,
            }

        elif cmd == "inspect":
            if self._page is None:
                return {"active": False, "url": "", "title": "", "content": ""}
            page = self._page
            selector_type = args.get("selector_type")
            selector_value = args.get("selector_value")
            role_name = args.get("role_name")

            if selector_type and selector_value:
                locator = _get_semantic_locator(page, selector_type, selector_value, role_name)
                text = locator.text_content() or ""
                value = locator.input_value() if locator.evaluate("el => 'value' in el") else None
                return {
                    "active": True,
                    "url": page.url,
                    "title": page.title(),
                    "element_text": text.strip(),
                    "element_value": value,
                }
            return {
                "active": True,
                "url": page.url,
                "title": page.title(),
            }

        elif cmd == "verify":
            if self._page is None:
                raise RuntimeError("No active browser page to verify.")
            page = self._page
            expected_url = args.get("expected_url")
            expected_text = args.get("expected_text")
            selector_type = args.get("selector_type")
            selector_value = args.get("selector_value")
            role_name = args.get("role_name")
            expected_value = args.get("expected_value")

            checkpoint = detect_checkpoints(page)
            if checkpoint.detected:
                return {
                    "matched": False,
                    "reason": f"Checkpoint detected: {checkpoint.kind}",
                    "checkpoint": checkpoint,
                    "evidence": {"checkpoint": checkpoint.kind, "url": page.url},
                }

            matched = True
            mismatch_reasons = []

            if expected_url and expected_url not in page.url:
                matched = False
                mismatch_reasons.append(f"Expected URL '{expected_url}' not in actual '{page.url}'")

            if expected_text:
                body_text = page.locator("body").text_content() or ""
                if expected_text not in body_text:
                    matched = False
                    mismatch_reasons.append(f"Expected text '{expected_text}' not found in page body")

            observed_element_text = ""
            if selector_type and selector_value:
                locator = _get_semantic_locator(page, selector_type, selector_value, role_name)
                if locator.count() == 0 or not locator.first.is_visible():
                    matched = False
                    mismatch_reasons.append(f"Element '{selector_value}' was not visible")
                else:
                    observed_element_text = (locator.first.text_content() or "").strip()
                    if expected_value is not None:
                        actual_val = locator.first.input_value() if locator.first.evaluate("el => 'value' in el") else observed_element_text
                        if actual_val != expected_value:
                            matched = False
                            mismatch_reasons.append(f"Element value '{actual_val}' != expected '{expected_value}'")

            return {
                "matched": matched,
                "reason": "; ".join(mismatch_reasons) if mismatch_reasons else "All expected page postconditions verified.",
                "checkpoint": checkpoint,
                "evidence": {
                    "url": page.url,
                    "title": page.title(),
                    "element_text": observed_element_text,
                    "matched": matched,
                },
            }

        elif cmd == "screenshot":
            if self._page is None:
                raise RuntimeError("No active browser page to capture.")
            target_path = Path(args["target_path"])
            target_path.parent.mkdir(parents=True, exist_ok=True)
            self._page.screenshot(path=str(target_path))
            return {
                "path": str(target_path),
                "size": target_path.stat().st_size,
            }

        elif cmd == "close":
            self._cleanup_browser()
            return {"closed": True}

        else:
            raise ValueError(f"Unknown command: '{cmd}'")

    def execute(
        self,
        cmd: str,
        args: dict[str, Any] | None = None,
        cancellation: CancellationToken | None = None,
        timeout: float = 30.0,
    ) -> Any:
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError("Playwright is not installed in the active Python environment.")

        token = cancellation or CancellationToken()
        token.raise_if_cancelled()
        self.ensure_started()
        resp_q: queue.Queue[tuple[bool, Any]] = queue.Queue()
        self._cmd_queue.put((cmd, args or {}, resp_q, token))
        # Browser APIs stay on their owning thread. Cancelled waits/queued work
        # are followed by closing the owned context, never by a replay.
        token.add_callback(lambda _: self._cmd_queue.put(('close', {}, queue.Queue(), None)))

        start_time = time.monotonic()
        while time.monotonic() - start_time < timeout:
            if cancellation is not None:
                cancellation.raise_if_cancelled()
            try:
                success, val = resp_q.get(timeout=0.2)
                token.raise_if_cancelled()
                if not success:
                    raise val
                return val
            except queue.Empty:
                continue

        token.cancel('Playwright command timed out')
        raise TimeoutError(f"Playwright worker timed out executing command '{cmd}'")

    def close(self) -> None:
        if not self.is_alive():
            return
        resp_q: queue.Queue[tuple[bool, Any]] = queue.Queue()
        self._cmd_queue.put(("shutdown", {}, resp_q, None))
        try:
            resp_q.get(timeout=5.0)
        except Exception:
            pass
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        self._running = False


class PlaywrightTools:
    """ASHER tool definitions for owned Playwright browser navigation, semantic actions, and owner handoff."""

    def __init__(
        self,
        config: PlaywrightConfig,
        worker: PlaywrightWorker | None = None,
    ) -> None:
        self.config = config
        self._worker = worker or PlaywrightWorker(config)

    @property
    def worker(self) -> PlaywrightWorker:
        return self._worker

    def definitions(self) -> tuple[ToolDefinition, ...]:
        return (
            ToolDefinition(
                name="web.open",
                description="Open an allowlisted website URL in an owned Playwright browser context.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "minLength": 8, "maxLength": 2048},
                        "profile": {"type": "string", "enum": ["ephemeral", "persistent"], "default": "ephemeral"},
                    },
                    "required": ["url"],
                    "additionalProperties": False,
                },
                policy=ToolPolicy("public_web", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=20,
                handler=self.open_url,
                preview=lambda args: (args["url"], f"Open {args['url']} in browser", dict(args)),
                verifier=self.verify_open,
                expected_postcondition="The allowlisted web page is loaded and observed.",
                verification_method="playwright.page_loaded",
            ),
            ToolDefinition(
                name="web.act",
                description="Perform a semantic action (click, fill, select, check) on the current browser page.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["click", "fill", "select", "check", "uncheck", "hover"]},
                        "selector_type": {"type": "string", "enum": ["role", "label", "test_id", "text", "css"]},
                        "selector_value": {"type": "string", "minLength": 1, "maxLength": 500},
                        "role_name": {"type": "string", "maxLength": 200},
                        "value": {"type": "string", "maxLength": 5000},
                        "timeout_ms": {"type": "integer", "minimum": 500, "maximum": 15000},
                    },
                    "required": ["action", "selector_type", "selector_value"],
                    "additionalProperties": False,
                },
                policy=ToolPolicy("public_web", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=20,
                handler=self.act,
                preview=lambda args: (
                    args["selector_value"],
                    f"Perform {args['action']} on {args['selector_type']}='{args['selector_value']}'",
                    dict(args),
                ),
            ),
            ToolDefinition(
                name="web.download",
                description="Click a download trigger on the webpage and save the file into a scoped allowed root.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "selector_type": {"type": "string", "enum": ["role", "label", "test_id", "text", "css"]},
                        "selector_value": {"type": "string", "minLength": 1, "maxLength": 500},
                        "role_name": {"type": "string", "maxLength": 200},
                        "target_path": {"type": "string", "minLength": 1, "maxLength": 4096},
                        "timeout_ms": {"type": "integer", "minimum": 1000, "maximum": 30000},
                    },
                    "required": ["selector_type", "selector_value", "target_path"],
                    "additionalProperties": False,
                },
                policy=ToolPolicy("public_web", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=30,
                handler=self.download,
                preview=lambda args: (
                    args["target_path"],
                    f"Download file via {args['selector_value']} to {args['target_path']}",
                    dict(args),
                ),
                verifier=self.verify_download,
                expected_postcondition="The downloaded file exists and is verified in the allowed root.",
                verification_method="playwright.download_verified",
            ),
            ToolDefinition(
                name="web.inspect",
                description="Inspect the active browser page URL, title, or semantic element content.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "selector_type": {"type": "string", "enum": ["role", "label", "test_id", "text", "css"]},
                        "selector_value": {"type": "string", "maxLength": 500},
                        "role_name": {"type": "string", "maxLength": 200},
                    },
                    "additionalProperties": False,
                },
                policy=ToolPolicy("public_web", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=10,
                handler=self.inspect,
                preview=lambda args: ("browser page", "Inspect page content", dict(args)),
                idempotent=True,
            ),
            ToolDefinition(
                name="web.verify",
                description="Independently verify page postconditions (URL, text, element values) and check for checkpoints.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "postcondition": {"type": "string", "minLength": 1, "maxLength": 500},
                        "expected_url": {"type": "string", "maxLength": 2048},
                        "expected_text": {"type": "string", "maxLength": 1000},
                        "selector_type": {"type": "string", "enum": ["role", "label", "test_id", "text", "css"]},
                        "selector_value": {"type": "string", "maxLength": 500},
                        "role_name": {"type": "string", "maxLength": 200},
                        "expected_value": {"type": "string", "maxLength": 5000},
                    },
                    "required": ["postcondition"],
                    "additionalProperties": False,
                },
                policy=ToolPolicy("public_web", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=15,
                handler=self.verify_page_state,
                preview=lambda args: ("page postcondition", f"Verify postcondition: {args['postcondition']}", dict(args)),
                verifier=self.confirm_page_postcondition,
                expected_postcondition="The requested page state and values are verified.",
                verification_method="playwright.dom_postcondition",
                idempotent=True,
            ),
            ToolDefinition(
                name="web.screenshot",
                description="Capture a local viewport screenshot of the current page into an allowed root.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "target_path": {"type": "string", "minLength": 1, "maxLength": 4096},
                    },
                    "required": ["target_path"],
                    "additionalProperties": False,
                },
                policy=ToolPolicy("screenshot", RiskLevel.SENSITIVE),
                timeout_seconds=15,
                handler=self.screenshot,
                preview=lambda args: (args["target_path"], f"Capture browser screenshot to {args['target_path']}", dict(args)),
            ),
            ToolDefinition(
                name="web.close",
                description="Close the current Playwright browser session.",
                input_schema={"type": "object", "properties": {}, "additionalProperties": False},
                policy=ToolPolicy("public_web", RiskLevel.HARMLESS_LOCAL),
                timeout_seconds=10,
                handler=self.close,
                preview=lambda args: ("browser session", "Close browser session", {}),
                idempotent=True,
            ),
        )

    def open_url(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        url = arguments["url"].strip()
        profile = arguments.get("profile", "ephemeral")

        valid, code, msg = validate_url(url, self.config.allowed_domains)
        if not valid:
            return _failure(context, code, msg)

        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                f"Dry run verified open URL: {url}",
                (Evidence("dry_run", "Browser open simulated", {"url": url, "profile": profile}),),
                dry_run=True,
            )

        if not PLAYWRIGHT_AVAILABLE:
            return _failure(context, "playwright_unavailable", "Playwright is not available.")

        context.cancellation.raise_if_cancelled()
        try:
            res = self._worker.execute("open", {"url": url, "profile": profile}, context.cancellation)
        except CancelledError as error:
            return _failure(context, "cancelled", str(error))
        except Exception as error:
            return _failure(context, "navigation_failed", f"Failed to open URL '{url}': {type(error).__name__}")

        checkpoint: CheckpointResult = res.get("checkpoint", CheckpointResult(False))
        if checkpoint.detected:
            return _checkpoint_paused_result(context, checkpoint, res.get("url", url))

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Opened {res.get('url', url)} ({res.get('title', '')}).",
            (
                Evidence(
                    "browser_page_opened",
                    f"Page opened: {res.get('title', '')}",
                    {"url": res.get("url", url), "title": res.get("title", ""), "profile": profile},
                    source="playwright.open",
                ),
            ),
        )

    def verify_open(
        self,
        arguments: dict[str, Any],
        context: ToolContext,
        result: ToolResult,
    ) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        url = arguments["url"].strip()
        parsed_target = urlparse(url)
        opened_evidence = next((item for item in result.evidence if item.kind == "browser_page_opened"), None)
        if not opened_evidence:
            return VerificationResult(
                EvidenceGrade.NOT_OBSERVED,
                "The allowlisted web page is loaded and observed.",
                "playwright.page_loaded",
            )
        opened_url = opened_evidence.data.get("url", "")
        parsed_opened = urlparse(opened_url)
        matches = parsed_opened.hostname == parsed_target.hostname and (
            parsed_target.path in parsed_opened.path
            or parsed_opened.path in parsed_target.path
            or parsed_opened.path.startswith("/checkpoint")
        )
        return VerificationResult(
            EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
            "The allowlisted web page is loaded and observed.",
            "playwright.page_loaded",
            (
                Evidence(
                    "browser_page_verified",
                    "Verified browser page location and title",
                    {"expected_url": url, "actual_url": opened_url, "matches": matches},
                    source="playwright.page_loaded",
                ),
            ),
            "Page load verified." if matches else "Page location did not match expected target.",
        )

    def act(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        action = arguments["action"]
        selector_type = arguments["selector_type"]
        selector_value = arguments["selector_value"]

        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                f"Dry run verified {action} on {selector_type}='{selector_value}'",
                (Evidence("dry_run", f"Simulated {action}", arguments),),
                dry_run=True,
            )

        if not PLAYWRIGHT_AVAILABLE:
            return _failure(context, "playwright_unavailable", "Playwright is not available.")

        context.cancellation.raise_if_cancelled()
        try:
            res = self._worker.execute("act", arguments, context.cancellation)
        except CancelledError as error:
            return _failure(context, "cancelled", str(error))
        except PlaywrightTimeoutError:
            return _failure(
                context,
                "element_timeout",
                f"Timed out waiting for {selector_type}='{selector_value}' to be visible.",
            )
        except Exception as error:
            return _failure(context, "action_failed", f"Action '{action}' failed: {type(error).__name__}")

        checkpoint: CheckpointResult = res.get("checkpoint", CheckpointResult(False))
        if checkpoint.detected:
            return _checkpoint_paused_result(context, checkpoint, res.get("url", ""))

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Executed {action} on {selector_value}.",
            (
                Evidence(
                    "browser_action_dispatched",
                    f"Dispatched {action} on {selector_type}='{selector_value}'",
                    {"action": action, "url": res.get("url", ""), "title": res.get("title", "")},
                    source="playwright.act",
                ),
            ),
        )

    def download(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        raw_path = arguments["target_path"]
        resolved_path, code, msg = resolve_safe_path(raw_path, self.config.allowed_roots, self.config.protected_paths)
        if resolved_path is None:
            return _failure(context, code, msg)

        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                f"Dry run verified download to {resolved_path}",
                (Evidence("dry_run", "Simulated file download", {"target_path": str(resolved_path)}),),
                dry_run=True,
            )

        if not PLAYWRIGHT_AVAILABLE:
            return _failure(context, "playwright_unavailable", "Playwright is not available.")

        context.cancellation.raise_if_cancelled()
        call_args = dict(arguments)
        call_args["target_path"] = str(resolved_path)

        try:
            res = self._worker.execute("download", call_args, context.cancellation)
        except CancelledError as error:
            return _failure(context, "cancelled", str(error))
        except PlaywrightTimeoutError:
            return _failure(context, "download_timeout", "Timed out waiting for file download event.")
        except Exception as error:
            return _failure(context, "download_failed", f"Download failed: {type(error).__name__}")

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Downloaded {res['size']} bytes to {resolved_path.name}.",
            (
                Evidence(
                    "download_completed",
                    f"Saved {resolved_path.name} ({res['size']} bytes)",
                    res,
                    source="playwright.download",
                ),
            ),
        )

    def verify_download(
        self,
        arguments: dict[str, Any],
        context: ToolContext,
        result: ToolResult,
    ) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        raw_path = arguments["target_path"]
        resolved_path, code, _ = resolve_safe_path(raw_path, self.config.allowed_roots, self.config.protected_paths)
        if resolved_path is None or not resolved_path.exists():
            return VerificationResult(
                EvidenceGrade.CONTRADICTED,
                "The downloaded file exists and is verified in the allowed root.",
                "playwright.download_verified",
            )
        size = resolved_path.stat().st_size
        sha256 = hashlib.sha256(resolved_path.read_bytes()).hexdigest()
        matches = size > 0
        return VerificationResult(
            EvidenceGrade.CONFIRMED if matches else EvidenceGrade.CONTRADICTED,
            "The downloaded file exists and is verified in the allowed root.",
            "playwright.download_verified",
            (
                Evidence(
                    "download_verified",
                    f"Independently verified {resolved_path.name} on disk",
                    {"path": str(resolved_path), "size": size, "sha256": sha256},
                    source="playwright.download_verified",
                ),
            ),
            "Downloaded file verified on disk." if matches else "Downloaded file was empty or corrupted.",
        )

    def inspect(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                "Dry run verified inspect",
                (Evidence("dry_run", "Simulated inspect", arguments),),
                dry_run=True,
            )
        if not PLAYWRIGHT_AVAILABLE:
            return _failure(context, "playwright_unavailable", "Playwright is not available.")

        context.cancellation.raise_if_cancelled()
        try:
            res = self._worker.execute("inspect", arguments, context.cancellation)
        except Exception as error:
            return _failure(context, "inspect_failed", f"Inspect failed: {type(error).__name__}")

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Page: '{res.get('title', '')}' ({res.get('url', '')})",
            (Evidence("page_inspected", "Page inspection result", res, source="playwright.inspect"),),
        )

    def verify_page_state(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        postcondition = arguments["postcondition"]
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                f"Dry run verified postcondition: {postcondition}",
                (Evidence("dry_run", "Simulated page verification", arguments),),
                dry_run=True,
            )
        if not PLAYWRIGHT_AVAILABLE:
            return _failure(context, "playwright_unavailable", "Playwright is not available.")

        context.cancellation.raise_if_cancelled()
        try:
            res = self._worker.execute("verify", arguments, context.cancellation)
        except Exception as error:
            return _failure(context, "verification_error", f"DOM verification failed: {type(error).__name__}")

        checkpoint: CheckpointResult = res.get("checkpoint", CheckpointResult(False))
        if checkpoint.detected:
            return _checkpoint_paused_result(context, checkpoint, res.get("evidence", {}).get("url", ""))

        matched = res.get("matched", False)
        if not matched:
            return _failure(context, "postcondition_failed", res.get("reason", "Postcondition not satisfied"))

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Verified: {postcondition}",
            (
                Evidence(
                    "page_postcondition_observed",
                    res.get("reason", "Postcondition verified"),
                    res.get("evidence", {}),
                    source="playwright.dom_postcondition",
                ),
            ),
        )

    def confirm_page_postcondition(
        self,
        arguments: dict[str, Any],
        context: ToolContext,
        result: ToolResult,
    ) -> VerificationResult:
        context.cancellation.raise_if_cancelled()
        postcondition = arguments["postcondition"]
        expected = context.metadata.get("expected_postcondition") or "The requested page state and values are verified."
        method = context.metadata.get("verification_method") or "playwright.dom_postcondition"
        obs = next((item for item in result.evidence if item.kind == "page_postcondition_observed"), None)
        if not obs or not obs.data.get("matched"):
            return VerificationResult(
                EvidenceGrade.CONTRADICTED,
                expected,
                method,
            )

        return VerificationResult(
            EvidenceGrade.CONFIRMED,
            expected,
            method,
            (
                Evidence(
                    "dom_postcondition_confirmed",
                    f"DOM postcondition independently confirmed: {postcondition}",
                    obs.data,
                    source="playwright.dom_postcondition",
                ),
            ),
            f"Confirmed postcondition: {postcondition}",
        )

    def screenshot(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        raw_path = arguments["target_path"]
        resolved_path, code, msg = resolve_safe_path(raw_path, self.config.allowed_roots, self.config.protected_paths)
        if resolved_path is None:
            return _failure(context, code, msg)

        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                f"Dry run verified screenshot to {resolved_path}",
                (Evidence("dry_run", "Simulated browser screenshot", {"path": str(resolved_path)}),),
                dry_run=True,
            )

        if not PLAYWRIGHT_AVAILABLE:
            return _failure(context, "playwright_unavailable", "Playwright is not available.")

        context.cancellation.raise_if_cancelled()
        try:
            res = self._worker.execute("screenshot", {"target_path": str(resolved_path)}, context.cancellation)
        except Exception as error:
            return _failure(context, "screenshot_failed", f"Screenshot failed: {type(error).__name__}")

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            f"Screenshot saved to {resolved_path.name} ({res['size']} bytes).",
            (
                Evidence(
                    "browser_screenshot_captured",
                    f"Captured viewport screenshot: {resolved_path.name}",
                    res,
                    source="playwright.screenshot",
                ),
            ),
        )

    def close(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        if context.dry_run:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                "Dry run verified close browser",
                (Evidence("dry_run", "Simulated browser close"),),
                dry_run=True,
            )

        if not PLAYWRIGHT_AVAILABLE:
            return successful_result(
                context.metadata["call_id"],
                context.metadata["tool_name"],
                "Browser session closed.",
                (Evidence("browser_closed", "Playwright was not running"),),
            )

        try:
            self._worker.execute("close", {}, context.cancellation)
        except Exception:
            pass

        return successful_result(
            context.metadata["call_id"],
            context.metadata["tool_name"],
            "Browser session closed cleanly.",
            (Evidence("browser_closed", "Browser context closed"),),
        )


def _failure(context: ToolContext, code: str, message: str) -> ToolResult:
    now = datetime.now(UTC)
    return ToolResult(
        call_id=context.metadata["call_id"],
        tool_name=context.metadata["tool_name"],
        success=False,
        status="failed",
        message=message,
        error_code=code,
        started_at=now,
        completed_at=now,
    )


def _checkpoint_paused_result(
    context: ToolContext,
    checkpoint: CheckpointResult,
    url: str,
) -> ToolResult:
    """Constructs a paused ToolResult signaling required owner handoff."""
    now = datetime.now(UTC)
    message = (
        f"Paused for owner handoff: {checkpoint.kind.upper()} checkpoint detected at '{url}'. "
        f"Please complete verification in the browser window, then request resume to continue."
    )
    return ToolResult(
        call_id=context.metadata["call_id"],
        tool_name=context.metadata["tool_name"],
        success=False,
        status="paused",
        message=message,
        error_code="checkpoint_detected",
        started_at=now,
        completed_at=now,
        evidence=(
            Evidence(
                "checkpoint_detected",
                f"Owner handoff required: {checkpoint.kind}",
                {
                    "checkpoint_kind": checkpoint.kind,
                    "url": url,
                    "selector": checkpoint.selector,
                    "checkpoint_message": checkpoint.message,
                },
                source="playwright.checkpoint_detector",
            ),
        ),
    )
