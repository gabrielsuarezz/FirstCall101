import os
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
SANDBOX_API_URL = os.getenv("SANDBOX_API_URL", "http://localhost:9000")
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
