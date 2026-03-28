"""
TinyFish Web Agent API client.

Supports the current TinyFish automation endpoints and keeps the rest of the
app's session-oriented interface intact.
"""

import asyncio
import json
import logging
import uuid
from urllib.parse import urlparse

import httpx

from backend.config.settings import settings

logger = logging.getLogger("safedeed.tinyfish")

# ── Timeout for a single agent run (seconds) ─────────────────────────────
AGENT_TIMEOUT = 120


class TinyFishClient:
    """Async client for TinyFish Web Agent API."""

    def __init__(self):
        self.api_url = settings.TINYFISH_API_URL.strip()
        self.base_url = settings.TINYFISH_BASE_URL.strip()
        self.api_key = settings.TINYFISH_API_KEY.strip()
        self.browser_profile = settings.TINYFISH_BROWSER_PROFILE.strip() or "stealth"
        self.proxy_enabled = settings.TINYFISH_PROXY_ENABLED
        self.proxy_country_code = settings.TINYFISH_PROXY_COUNTRY_CODE.strip()
        self._pending_sessions: dict[str, str] = {}

    async def create_session(self, start_url: str) -> dict:
        """Register a start URL and return a local session ID."""
        self._validate_config()
        session_id = str(uuid.uuid4())
        self._pending_sessions[session_id] = start_url
        return {"session_id": session_id, "url": start_url}

    async def run_agent(
        self,
        session_id: str,
        instructions: str,
        on_screenshot=None,
        on_action=None,
        on_streaming_url=None,
    ) -> dict:
        """
        Run the agent on an existing session with given instructions.

        The TinyFish automation API is goal-based, so the "session" here is a
        local mapping from session ID to the URL we want TinyFish to open.
        """
        del on_screenshot
        self._validate_config()
        start_url = self._resolve_session_url(session_id)
        logger.info(
            "Starting TinyFish run to %s via %s",
            start_url,
            self._automation_endpoint(streaming=False),
        )
        try:
            async with httpx.AsyncClient(timeout=AGENT_TIMEOUT) as client:
                resp = await client.post(
                    self._automation_endpoint(streaming=False),
                    headers=self._automation_headers(),
                    json=self._automation_payload(start_url, instructions),
                )
                resp.raise_for_status()
                payload = resp.json()
                result = _extract_result(payload)
                preview_url = _first_non_empty(
                    payload.get("streaming_url"),
                    payload.get("streamingUrl"),
                    payload.get("live_preview_url"),
                    payload.get("livePreviewUrl"),
                )
                if preview_url and on_streaming_url:
                    await _maybe_await(on_streaming_url, preview_url)
                if payload.get("status") and on_action:
                    await _maybe_await(on_action, f"TinyFish status: {payload['status']}")
                logger.info(
                    "TinyFish run complete for %s (run_id=%s, preview=%s)",
                    start_url,
                    _first_non_empty(payload.get("run_id"), payload.get("runId"), "-"),
                    "yes" if preview_url else "no",
                )
                return _normalize_result(
                    result=result,
                    run_id=_first_non_empty(payload.get("run_id"), payload.get("runId")),
                    preview_url=preview_url,
                )
        except httpx.ConnectError as e:
            raise RuntimeError(self._connection_error_message()) from e

    async def run_agent_streaming(
        self,
        session_id: str,
        instructions: str,
        on_screenshot=None,
        on_action=None,
        on_streaming_url=None,
    ) -> dict:
        """
        Run agent with SSE streaming.

        TinyFish streams progress, screenshots, and a live preview URL.
        """
        self._validate_config()
        start_url = self._resolve_session_url(session_id)
        logger.info(
            "Starting TinyFish streaming run to %s via %s",
            start_url,
            self._automation_endpoint(streaming=True),
        )
        try:
            async with httpx.AsyncClient(timeout=AGENT_TIMEOUT) as client:
                async with client.stream(
                    "POST",
                    self._automation_endpoint(streaming=True),
                    headers=self._automation_headers(),
                    json=self._automation_payload(start_url, instructions),
                ) as resp:
                    resp.raise_for_status()
                    final_result = {}
                    run_id = ""
                    preview_url = ""

                    sse_event_header = ""
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            sse_event_header = ""  # blank line = SSE event boundary
                            continue

                        # Capture SSE "event:" header (e.g. "event: STREAMING_URL")
                        if line.startswith("event: "):
                            sse_event_header = line[7:].strip()
                            continue

                        event = _parse_sse(line)
                        if not event:
                            continue

                        # Prefer type embedded in JSON body; fall back to SSE event header
                        event_type = str(event.get("type", sse_event_header)).upper()
                        sse_event_header = ""  # consume after use

                        if event_type == "HEARTBEAT":
                            continue

                        if event_type == "STARTED":
                            run_id = _first_non_empty(
                                event.get("run_id"),
                                event.get("runId"),
                                run_id,
                            )
                            logger.info("TinyFish run started for %s (run_id=%s)", start_url, run_id or "-")
                            if on_action:
                                message = f"TinyFish run started ({run_id})" if run_id else "TinyFish run started"
                                await _maybe_await(on_action, message)
                            continue

                        if event_type == "STREAMING_URL":
                            preview_url = _first_non_empty(
                                event.get("streaming_url"),
                                event.get("streamingUrl"),
                                event.get("url"),
                                preview_url,
                            )
                            logger.info("TinyFish live preview available for %s", start_url)
                            if preview_url and on_streaming_url:
                                await _maybe_await(on_streaming_url, preview_url)
                            if preview_url and on_action:
                                await _maybe_await(on_action, f"Live preview ready: {preview_url}")
                            continue

                        if event_type == "PROGRESS":
                            message = _event_message(event)
                            if message and on_action:
                                await _maybe_await(on_action, message)
                            # Check for screenshot in progress event
                            screenshot = _first_non_empty(
                                event.get("screenshot"),
                                event.get("screenshotBase64"),
                                event.get("screenshot_base64"),
                                event.get("image"),
                            )
                            if screenshot and on_screenshot:
                                await _maybe_await(on_screenshot, screenshot)
                            continue

                        if event_type in {"SCREENSHOT", "SCREEN_CAPTURE"}:
                            screenshot = _first_non_empty(
                                event.get("screenshot"),
                                event.get("screenshotBase64"),
                                event.get("screenshot_base64"),
                                event.get("image"),
                                event.get("data"),
                            )
                            if screenshot and on_screenshot:
                                await _maybe_await(on_screenshot, screenshot)
                            continue

                        if event_type in {"COMPLETE", "COMPLETED"}:
                            final_result = _extract_result(event)
                            logger.info("TinyFish run completed for %s (run_id=%s)", start_url, run_id or "-")
                            return _normalize_result(
                                result=final_result,
                                run_id=run_id,
                                preview_url=preview_url,
                            )

                        if event_type == "ERROR":
                            logger.error("TinyFish run failed for %s: %s", start_url, _event_message(event))
                            raise RuntimeError(_event_message(event) or "TinyFish automation failed.")

                        # Unknown event type — log it as an action for visibility
                        message = _event_message(event)
                        if message and on_action:
                            await _maybe_await(on_action, message)
                        # Also check for embedded screenshot
                        screenshot = _first_non_empty(
                            event.get("screenshot"),
                            event.get("screenshotBase64"),
                            event.get("screenshot_base64"),
                            event.get("image"),
                        )
                        if screenshot and on_screenshot:
                            await _maybe_await(on_screenshot, screenshot)

                    return _normalize_result(
                        result=final_result,
                        run_id=run_id,
                        preview_url=preview_url,
                    )
        except httpx.ConnectError as e:
            raise RuntimeError(self._connection_error_message()) from e
        except (httpx.HTTPStatusError, httpx.StreamError):
            logger.info("Streaming unavailable, falling back to synchronous TinyFish run")
            return await self.run_agent(
                session_id=session_id,
                instructions=instructions,
                on_action=on_action,
                on_streaming_url=on_streaming_url,
            )

    async def close_session(self, session_id: str):
        """Close / destroy a local session mapping."""
        self._pending_sessions.pop(session_id, None)

    def _automation_headers(self) -> dict:
        return {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }

    def _automation_payload(self, start_url: str, instructions: str) -> dict:
        payload = {
            "url": start_url,
            "goal": instructions,
            "browser_profile": self.browser_profile,
            "proxy_config": {"enabled": self.proxy_enabled},
        }
        if self.proxy_enabled and self.proxy_country_code:
            payload["proxy_config"]["country_code"] = self.proxy_country_code
        return payload

    def _automation_endpoint(self, streaming: bool) -> str:
        if self.api_url:
            if self.api_url.endswith("/run-sse"):
                return self.api_url if streaming else self.api_url[:-4]
            if self.api_url.endswith("/run"):
                return f"{self.api_url}-sse" if streaming else self.api_url
            return self.api_url

        base = self.base_url.rstrip("/")
        if base.endswith("/automation"):
            return f"{base}/run-sse" if streaming else f"{base}/run"
        if base.endswith("/v1"):
            suffix = "/automation/run-sse" if streaming else "/automation/run"
            return f"{base}{suffix}"

        suffix = "/run-sse" if streaming else "/run"
        return f"{base}{suffix}"

    def _resolve_session_url(self, session_id: str) -> str:
        start_url = self._pending_sessions.get(session_id)
        if not start_url:
            raise RuntimeError("TinyFish session not found. Start a fresh verification request.")
        return start_url

    def _validate_config(self):
        """Fail fast on placeholder or missing configuration."""
        if not self.api_url and not self.base_url:
            raise RuntimeError(
                "TinyFish API URL is missing. Set TINYFISH_API_URL in .env before starting verification."
            )
        if not self.api_key or self.api_key == "your_tinyfish_api_key_here":
            raise RuntimeError(
                "TINYFISH_API_KEY is missing or still set to the example value in .env."
            )

    def _connection_error_message(self) -> str:
        """Return a user-facing connection diagnostic for TinyFish."""
        host = urlparse(self._automation_endpoint(streaming=True)).hostname or self.api_url or self.base_url
        return (
            f"Could not connect to TinyFish at '{host}'. "
            "Check internet/DNS access and confirm the TinyFish endpoint is reachable from this machine."
        )


def _normalize_result(result, run_id: str = "", preview_url: str = "") -> dict:
    """Coerce TinyFish result payloads into the shape expected by the app."""
    normalized = {
        "run_id": run_id,
        "live_preview_url": preview_url,
    }

    if isinstance(result, dict):
        normalized["json"] = result
        text = _first_non_empty(
            result.get("extracted_text"),
            result.get("text"),
            result.get("content"),
            result.get("markdown"),
        )
        if not text:
            text = json.dumps(result, ensure_ascii=True)
    elif isinstance(result, str):
        text = result
    else:
        text = str(result)

    normalized["text"] = text
    normalized["extracted_text"] = text
    return normalized


def _event_message(event: dict) -> str:
    """Extract a readable log line from a TinyFish SSE event."""
    message = _first_non_empty(
        event.get("message"),
        event.get("description"),
        event.get("purpose"),
        event.get("status"),
        event.get("detail"),
        event.get("error"),
    )
    if message:
        return message

    progress = event.get("progress")
    if isinstance(progress, dict):
        current = progress.get("current")
        total = progress.get("total")
        if current and total:
            return f"Step {current}/{total}"

    return json.dumps(event, ensure_ascii=True)


def _extract_result(payload: dict):
    """Extract the result body from either sync or SSE TinyFish payloads."""
    if not isinstance(payload, dict):
        return payload

    for key in ("result", "resultJson", "data", "output"):
        if key in payload and payload[key] not in (None, ""):
            return payload[key]

    return payload


def _first_non_empty(*values):
    """Return the first non-empty string-like value."""
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _parse_sse(line: str) -> dict | None:
    """Parse a Server-Sent Event data line."""
    if line.startswith("data: "):
        try:
            return json.loads(line[6:])
        except json.JSONDecodeError:
            return None
    return None


async def _maybe_await(fn, *args):
    """Call fn(*args), awaiting if it returns a coroutine."""
    result = fn(*args)
    if asyncio.iscoroutine(result):
        await result


# Singleton
tinyfish_client = TinyFishClient()
