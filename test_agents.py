"""
Quick local test — run the agent pipeline with a simulated engineer message.
No Twilio needed. Just needs GOOGLE_API_KEY in .env.

Usage:
    python test_agents.py
    python test_agents.py "custom message here"
"""

import asyncio
import os
import sys

from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from agents.incident_response.agent import root_agent


async def test_incident_flow(message: str):
    session_service = InMemorySessionService()
    runner = Runner(
        agent=root_agent,
        app_name="sentinel_call_test",
        session_service=session_service,
    )

    session = await session_service.create_session(
        app_name="sentinel_call_test",
        user_id="test-engineer",
    )

    print("=" * 60)
    print("  SentinelCall Agent Test")
    print("=" * 60)
    print(f"\n  Engineer says: \"{message}\"\n")
    print("-" * 60)

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=message)],
    )

    async for event in runner.run_async(
        user_id="test-engineer",
        session_id=session.id,
        new_message=user_message,
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    author = event.author or "agent"
                    print(f"\n  [{author}]: {part.text}")

    print("\n" + "=" * 60)
    print("  Test complete.")
    print("=" * 60)


if __name__ == "__main__":
    message = (
        sys.argv[1] if len(sys.argv) > 1
        else "I just got paged about a malware alert on prod-db-03. Suspicious process detected and unusual DNS traffic."
    )
    asyncio.run(test_incident_flow(message))
