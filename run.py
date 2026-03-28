"""
SentinelCall — Entry point.

Run the Telegram bot:
    python run.py

To test the agents without Telegram (local CLI):
    python test_agents.py

To test via ADK web UI:
    adk web agents/
"""

import os
import sys
from dotenv import load_dotenv

load_dotenv()

# Ensure the project root is on the path so imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    # Validate required env vars
    missing = []
    if not os.getenv("GOOGLE_API_KEY"):
        missing.append("GOOGLE_API_KEY")
    if not os.getenv("TELEGRAM_BOT_TOKEN"):
        missing.append("TELEGRAM_BOT_TOKEN")

    if missing:
        print(f"Missing required environment variables: {', '.join(missing)}")
        print("Copy .env.example to .env and fill in your keys.")
        sys.exit(1)

    from phone_gateway.main import create_app
    from agents.incident_response.agent import root_agent

    print("=" * 60)
    print("  SentinelCall — AI Incident Response via Telegram")
    print("=" * 60)
    print(f"  Root agent: {root_agent.name}")
    print(f"  Sub-agents: {', '.join(a.name for a in root_agent.sub_agents)}")
    print()
    print("  Bot is running. Send a message on Telegram!")
    print("  Press Ctrl+C to stop.")
    print("=" * 60)
    print()

    app = create_app()
    app.run_polling()


if __name__ == "__main__":
    main()
