"""
SentinelCall — Entry point.

Run the phone gateway server:
    python run.py

Or with uvicorn directly:
    uvicorn phone_gateway.main:app --host 0.0.0.0 --port 8000 --reload

For local development with Twilio, run ngrok in another terminal:
    ngrok http 8000

Then set the ngrok HTTPS URL as your Twilio webhook:
    Voice: https://<ngrok-id>.ngrok.io/voice/incoming
    SMS:   https://<ngrok-id>.ngrok.io/sms/incoming

To test the agents without Twilio (ADK web UI):
    adk web agents/
"""

import os
import sys
import uvicorn
from dotenv import load_dotenv

load_dotenv()

# Ensure the project root is on the path so imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    # Validate required env vars
    missing = []
    if not os.getenv("GOOGLE_API_KEY"):
        missing.append("GOOGLE_API_KEY")

    if missing:
        print(f"Missing required environment variables: {', '.join(missing)}")
        print("Copy .env.example to .env and fill in your keys.")
        sys.exit(1)

    # Optional: warn about Twilio config
    if not os.getenv("TWILIO_ACCOUNT_SID"):
        print("WARNING: TWILIO_ACCOUNT_SID not set — Twilio validation disabled")
        print("The server will still run and you can test via curl/ADK web UI.\n")

    port = int(os.getenv("PORT", "8000"))

    print("=" * 60)
    print("  SentinelCall — AI Incident Response Hotline")
    print("=" * 60)
    print(f"  Server:   http://0.0.0.0:{port}")
    print(f"  Health:   http://localhost:{port}/health")
    print(f"  Voice:    POST /voice/incoming")
    print(f"  SMS:      POST /sms/incoming")
    print()
    print("  To expose to Twilio, run: ngrok http", port)
    print("=" * 60)
    print()

    uvicorn.run(
        "phone_gateway.main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info",
    )


if __name__ == "__main__":
    main()
