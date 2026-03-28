"""
SentinelCall Phone Gateway — FastAPI server bridging Twilio ↔ Google ADK agents.

Endpoints:
  POST /voice/incoming   — Twilio calls this when someone dials the number
  POST /voice/respond    — Twilio calls this with the transcribed speech
  POST /sms/incoming     — Twilio calls this when an SMS arrives
  GET  /health           — Health check
"""

import asyncio
import logging
import html
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import Response

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .config import TWILIO_PHONE_NUMBER

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("sentinel-call")


# ─── ADK Setup ───────────────────────────────────────────────────────────────

# Import the root agent (this triggers all sub-agent and tool registration)
from agents.incident_response.agent import root_agent

session_service = InMemorySessionService()
runner = Runner(
    agent=root_agent,
    app_name="sentinel_call",
    session_service=session_service,
)

# Map caller phone number → ADK session ID
active_sessions: dict[str, str] = {}


async def get_agent_response(caller: str, user_text: str) -> str:
    """Send text to the ADK agent pipeline and collect the full response.

    This is the core bridge: Twilio gives us text (from speech or SMS),
    we feed it to the multi-agent system, and return the agents' response
    as a single string that Twilio can speak back or send as SMS.
    """
    # Create a session for this caller if we don't have one
    if caller not in active_sessions:
        session = await session_service.create_session(
            app_name="sentinel_call",
            user_id=caller,
        )
        active_sessions[caller] = session.id
        logger.info(f"New session for {caller}: {session.id}")

    session_id = active_sessions[caller]

    message = types.Content(
        role="user",
        parts=[types.Part(text=user_text)],
    )

    # Collect all text responses from the agent chain
    response_parts: list[str] = []

    try:
        async for event in runner.run_async(
            user_id=caller,
            session_id=session_id,
            new_message=message,
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        response_parts.append(part.text)
    except Exception as e:
        logger.error(f"Agent error for {caller}: {e}", exc_info=True)
        return "I hit a snag processing that. Can you repeat what the issue is?"

    if not response_parts:
        return "I'm on it. Give me a moment to assess the situation."

    # Join all agent responses (from transfers across sub-agents)
    full_response = " ".join(response_parts)

    logger.info(f"Agent response for {caller} ({len(response_parts)} parts): {full_response[:200]}...")
    return full_response


def escape_xml(text: str) -> str:
    """Escape text for safe inclusion in TwiML XML."""
    return html.escape(text, quote=True)


# ─── FastAPI App ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("SentinelCall phone gateway starting up")
    logger.info(f"Twilio number: {TWILIO_PHONE_NUMBER}")
    logger.info(f"Root agent: {root_agent.name} with {len(root_agent.sub_agents)} sub-agents")
    yield
    logger.info("SentinelCall phone gateway shutting down")

app = FastAPI(title="SentinelCall Phone Gateway", lifespan=lifespan)


# ─── Voice Endpoints ─────────────────────────────────────────────────────────

@app.post("/voice/incoming")
async def handle_incoming_call(request: Request):
    """First webhook when someone calls the Twilio number.

    Greets the caller and starts listening for speech.
    """
    form = await request.form()
    caller = form.get("From", "unknown")
    logger.info(f"Incoming call from {caller}")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">SentinelCall here. What's the situation?</Say>
    <Gather input="speech"
            action="/voice/respond"
            speechTimeout="auto"
            speechModel="phone_call"
            enhanced="true"
            language="en-US">
    </Gather>
    <Say voice="Polly.Joanna">I didn't catch anything. Call back when you're ready.</Say>
    <Hangup/>
</Response>"""

    return Response(content=twiml, media_type="application/xml")


@app.post("/voice/respond")
async def handle_speech(request: Request):
    """Called by Twilio after speech is transcribed via <Gather>.

    Sends the transcript to the ADK agents, then speaks the response
    back to the caller and listens for the next input.
    """
    form = await request.form()
    caller = form.get("From", "unknown")
    speech = form.get("SpeechResult", "")
    confidence = form.get("Confidence", "0")

    logger.info(f"Speech from {caller} (confidence {confidence}): {speech}")

    if not speech:
        twiml = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">Didn't catch that. Say again?</Say>
    <Gather input="speech"
            action="/voice/respond"
            speechTimeout="auto"
            speechModel="phone_call"
            language="en-US">
    </Gather>
    <Hangup/>
</Response>"""
        return Response(content=twiml, media_type="application/xml")

    # Get response from the multi-agent system
    agent_reply = await get_agent_response(caller, speech)
    safe_reply = escape_xml(agent_reply)

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">{safe_reply}</Say>
    <Gather input="speech"
            action="/voice/respond"
            speechTimeout="auto"
            speechModel="phone_call"
            language="en-US">
    </Gather>
    <Say voice="Polly.Joanna">Anything else? If not, I'll keep monitoring. Stay safe.</Say>
    <Hangup/>
</Response>"""

    return Response(content=twiml, media_type="application/xml")


# ─── SMS Endpoint ────────────────────────────────────────────────────────────

@app.post("/sms/incoming")
async def handle_incoming_sms(request: Request):
    """Webhook for incoming SMS messages.

    Same pipeline as voice — text goes to ADK agents, response goes back as SMS.
    """
    form = await request.form()
    caller = form.get("From", "")
    body = form.get("Body", "").strip()

    logger.info(f"SMS from {caller}: {body}")

    if not body:
        return Response(
            content='<?xml version="1.0" encoding="UTF-8"?><Response><Message>SentinelCall here. Text me the issue and I\'ll handle it.</Message></Response>',
            media_type="application/xml",
        )

    agent_reply = await get_agent_response(caller, body)
    safe_reply = escape_xml(agent_reply)

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Message>{safe_reply}</Message>
</Response>"""

    return Response(content=twiml, media_type="application/xml")


# ─── Utility Endpoints ───────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "sentinel-call",
        "agent": root_agent.name,
        "sub_agents": [a.name for a in root_agent.sub_agents],
        "active_sessions": len(active_sessions),
    }


@app.post("/reset")
async def reset_session(request: Request):
    """Reset a caller's session (useful for demo resets)."""
    form = await request.form()
    caller = form.get("phone", "")
    if caller in active_sessions:
        del active_sessions[caller]
        return {"status": "reset", "caller": caller}
    return {"status": "no_session_found", "caller": caller}
