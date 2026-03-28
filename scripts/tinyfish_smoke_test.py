"""
Run a TinyFish smoke test against a real website.

Usage:
    .venv/bin/python scripts/tinyfish_smoke_test.py
    .venv/bin/python scripts/tinyfish_smoke_test.py --url https://example.com
"""

import argparse
import asyncio
import json

from backend.services.tinyfish_client import tinyfish_client


DEFAULT_URL = "https://example.com"
DEFAULT_GOAL = (
    "Open the website and extract the main heading plus the visible body text. "
    "Return the content from the actual page."
)


async def main():
    parser = argparse.ArgumentParser(description="TinyFish smoke test")
    parser.add_argument("--url", default=DEFAULT_URL, help="URL to visit")
    parser.add_argument("--goal", default=DEFAULT_GOAL, help="TinyFish goal/instructions")
    parser.add_argument(
        "--mode",
        choices=("stream", "sync"),
        default="stream",
        help="Whether to use the streaming or synchronous TinyFish endpoint",
    )
    args = parser.parse_args()

    session = await tinyfish_client.create_session(args.url)
    session_id = session["session_id"]

    async def on_action(message):
        print(f"[action] {message}")

    async def on_streaming_url(url):
        print(f"[preview] {url}")

    try:
        if args.mode == "stream":
            result = await tinyfish_client.run_agent_streaming(
                session_id=session_id,
                instructions=args.goal,
                on_action=on_action,
                on_streaming_url=on_streaming_url,
            )
        else:
            result = await tinyfish_client.run_agent(
                session_id=session_id,
                instructions=args.goal,
                on_action=on_action,
                on_streaming_url=on_streaming_url,
            )

        text = result.get("extracted_text", "")
        print("\n[result]")
        print(text[:2000] if text else json.dumps(result, indent=2, ensure_ascii=True)[:2000])
    finally:
        await tinyfish_client.close_session(session_id)


if __name__ == "__main__":
    asyncio.run(main())
