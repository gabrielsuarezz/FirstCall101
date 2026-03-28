"""
SentinelCall Telegram Gateway — Telegram bot bridging messages <-> Google ADK agents.

Commands:
  /start  — Greeting and instructions
  /reset  — Reset the current incident session
  /voice  — Toggle voice responses on/off

Handles:
  Text messages  -> ADK agents -> text reply
  Voice notes    -> Gemini transcription -> ADK agents -> text reply (+ optional voice)
"""

import io
import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from google import genai

from agents.incident_response.agent import root_agent
from .config import TELEGRAM_BOT_TOKEN, GOOGLE_API_KEY


# ─── Logging ────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("sentinel-call")


# ─── ADK Setup ──────────────────────────────────────────────────────────────

session_service = InMemorySessionService()
runner = Runner(
    agent=root_agent,
    app_name="sentinel_call",
    session_service=session_service,
)

# Map Telegram user ID -> ADK session ID
active_sessions: dict[str, str] = {}

# Users who have toggled voice responses on
voice_mode_users: set[str] = set()

# Gemini client for voice transcription
gemini_client = genai.Client(api_key=GOOGLE_API_KEY)


# ─── Core Bridge ────────────────────────────────────────────────────────────

async def get_agent_response(user_id: str, user_text: str) -> str:
    """Send text to the ADK agent pipeline and collect the full response.

    This is the core bridge: Telegram gives us text (typed or transcribed),
    we feed it to the multi-agent system, and return the agents' response
    as a single string.
    """
    if user_id not in active_sessions:
        session = await session_service.create_session(
            app_name="sentinel_call",
            user_id=user_id,
        )
        active_sessions[user_id] = session.id
        logger.info(f"New session for user {user_id}: {session.id}")

    session_id = active_sessions[user_id]

    message = types.Content(
        role="user",
        parts=[types.Part(text=user_text)],
    )

    response_parts: list[str] = []

    try:
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=message,
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        response_parts.append(part.text)
    except Exception as e:
        logger.error(f"Agent error for {user_id}: {e}", exc_info=True)
        return "I hit a snag processing that. Can you repeat what the issue is?"

    if not response_parts:
        return "I'm on it. Give me a moment to assess the situation."

    full_response = " ".join(response_parts)
    logger.info(f"Agent response for {user_id}: {full_response[:200]}...")
    return full_response


async def transcribe_voice(audio_bytes: bytes) -> str:
    """Transcribe a Telegram voice note using Gemini 2.0 Flash."""
    response = await gemini_client.aio.models.generate_content(
        model="gemini-2.0-flash",
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/ogg"),
            "Transcribe this audio exactly as spoken. Return only the transcription, nothing else.",
        ],
    )
    return response.text.strip()


async def send_voice_response(update: Update, text: str):
    """Convert agent response to speech and send as a Telegram voice note."""
    try:
        from gtts import gTTS

        tts = gTTS(text=text, lang="en")
        audio_buffer = io.BytesIO()
        tts.write_to_fp(audio_buffer)
        audio_buffer.seek(0)
        await update.message.reply_voice(voice=audio_buffer)
    except Exception as e:
        logger.warning(f"TTS failed, falling back to text: {e}")
        await update.message.reply_text(text)


# ─── Telegram Handlers ──────────────────────────────────────────────────────

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start — greet the user."""
    await update.message.reply_text(
        "SentinelCall here. I'm your AI incident response team.\n\n"
        "Report an incident by text or voice message and I'll "
        "triage, analyze, contain, remediate, and report.\n\n"
        "Commands:\n"
        "/reset — Start a fresh incident session\n"
        "/voice — Toggle voice responses on/off"
    )


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /reset — clear the user's session."""
    user_id = str(update.message.from_user.id)
    if user_id in active_sessions:
        del active_sessions[user_id]
    await update.message.reply_text("Session reset. Ready for a new incident.")


async def voice_toggle_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /voice — toggle voice responses."""
    user_id = str(update.message.from_user.id)
    if user_id in voice_mode_users:
        voice_mode_users.discard(user_id)
        await update.message.reply_text("Voice responses OFF. You'll get text replies.")
    else:
        voice_mode_users.add(user_id)
        await update.message.reply_text("Voice responses ON. I'll reply with audio.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming text messages — feed to agents and reply."""
    user_id = str(update.message.from_user.id)
    text = update.message.text

    logger.info(f"Text from {user_id}: {text}")
    await update.message.chat.send_action("typing")

    response = await get_agent_response(user_id, text)

    if user_id in voice_mode_users:
        await send_voice_response(update, response)
    else:
        await update.message.reply_text(response)


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming voice notes — transcribe, feed to agents, reply."""
    user_id = str(update.message.from_user.id)

    await update.message.chat.send_action("typing")

    # Download the voice note
    voice = update.message.voice
    file = await context.bot.get_file(voice.file_id)
    audio_bytearray = await file.download_as_bytearray()

    # Transcribe via Gemini
    try:
        transcription = await transcribe_voice(bytes(audio_bytearray))
        logger.info(f"Voice from {user_id} transcribed: {transcription}")
        await update.message.reply_text(f"Heard: \"{transcription}\"\n\nProcessing...")
    except Exception as e:
        logger.error(f"Transcription error: {e}", exc_info=True)
        await update.message.reply_text(
            "Couldn't catch that. Try again or type it out."
        )
        return

    # Feed transcription to agents
    await update.message.chat.send_action("typing")
    response = await get_agent_response(user_id, transcription)

    if user_id in voice_mode_users:
        await send_voice_response(update, response)
    else:
        await update.message.reply_text(response)


# ─── App Factory ────────────────────────────────────────────────────────────

def create_app() -> Application:
    """Build and configure the Telegram bot application."""
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(CommandHandler("voice", voice_toggle_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))

    return app
