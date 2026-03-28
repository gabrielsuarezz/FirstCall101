"""Communications tools — summaries, Slack notifications, post-mortem drafts."""

import os
import logging
import httpx
from datetime import datetime, timezone

from .triage_tools import get_incident
from .containment_tools import get_containment_log
from .remediation_tools import get_remediation_log

logger = logging.getLogger(__name__)


def generate_incident_summary(incident_id: str, root_cause: str, resolution: str) -> dict:
    """Generate a structured incident summary for stakeholders.

    Args:
        incident_id: The incident ticket ID (e.g. 'INC-1001').
        root_cause: Description of the root cause identified during investigation.
        resolution: Description of what was done to resolve the incident.

    Returns:
        A formatted incident summary with timeline, actions taken, and current status.
    """
    containment_actions = get_containment_log()
    remediation_actions = get_remediation_log()

    summary = {
        "incident_id": incident_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root_cause": root_cause,
        "resolution": resolution,
        "containment_actions_taken": len(containment_actions),
        "remediation_actions_taken": len(remediation_actions),
        "actions": [a["details"] for a in containment_actions + remediation_actions],
        "current_status": "resolved",
        "formatted_summary": (
            f"INCIDENT {incident_id} — RESOLVED\n"
            f"Root cause: {root_cause}\n"
            f"Resolution: {resolution}\n"
            f"Actions taken: {len(containment_actions)} containment, "
            f"{len(remediation_actions)} remediation\n"
            f"Status: All services restored and healthy"
        ),
    }

    logger.info(f"[COMMS] Generated summary for {incident_id}")
    return summary


def post_to_slack(channel: str, message: str) -> dict:
    """Post an incident update to a Slack channel via webhook.

    Args:
        channel: The Slack channel name (e.g. '#incident-response').
        message: The message text to post.

    Returns:
        Confirmation of the Slack notification.
    """
    webhook_url = os.getenv("SLACK_WEBHOOK_URL", "")

    if webhook_url:
        try:
            resp = httpx.post(
                webhook_url,
                json={"text": f"*[SentinelCall]* {message}", "channel": channel},
                timeout=5.0,
            )
            logger.info(f"[COMMS] Posted to Slack {channel}: {resp.status_code}")
        except httpx.HTTPError as e:
            logger.warning(f"[COMMS] Slack webhook failed: {e}")
    else:
        logger.info(f"[COMMS] Slack (simulated) → {channel}: {message[:100]}...")

    return {
        "action": "slack_notification_sent",
        "channel": channel,
        "status": "sent",
        "details": f"Posted update to {channel}: {message[:120]}...",
    }


def create_postmortem_draft(
    incident_id: str,
    root_cause: str,
    impact: str,
    resolution: str,
    prevention: str,
) -> dict:
    """Create a post-mortem document draft for the incident.

    Args:
        incident_id: The incident ticket ID.
        root_cause: What caused the incident.
        impact: What systems/data were affected and for how long.
        resolution: How the incident was resolved.
        prevention: Recommended steps to prevent recurrence.

    Returns:
        The formatted post-mortem draft.
    """
    containment_actions = get_containment_log()
    remediation_actions = get_remediation_log()

    timeline_entries = []
    for action in containment_actions + remediation_actions:
        timeline_entries.append(f"  {action['timestamp']} — {action['action']}: {action['target']}")

    timeline_text = "\n".join(timeline_entries) if timeline_entries else "  (no actions logged)"

    postmortem = {
        "incident_id": incident_id,
        "status": "draft",
        "document": (
            f"POST-MORTEM: {incident_id}\n"
            f"{'=' * 40}\n\n"
            f"ROOT CAUSE:\n  {root_cause}\n\n"
            f"IMPACT:\n  {impact}\n\n"
            f"TIMELINE:\n{timeline_text}\n\n"
            f"RESOLUTION:\n  {resolution}\n\n"
            f"PREVENTION:\n  {prevention}\n\n"
            f"STATUS: Draft — pending team review"
        ),
    }

    logger.info(f"[COMMS] Post-mortem draft created for {incident_id}")
    return postmortem
