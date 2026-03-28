"""Triage tools — classify severity, create tickets, pull alert context."""

import time
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# In-memory incident store (shared across the process)
_incidents: dict[str, dict] = {}
_next_id = 1001


def classify_incident(description: str) -> dict:
    """Classify the severity and category of a reported incident.

    Args:
        description: Natural language description of the incident from the engineer.

    Returns:
        A dict with severity (critical/high/medium/low), category, and reasoning.
    """
    desc_lower = description.lower()

    # Rule-based classification with keyword signals
    severity = "medium"
    category = "general"

    malware_signals = ["malware", "trojan", "ransomware", "suspicious process",
                       "reverse shell", "backdoor", "exfiltration", "c2", "command and control"]
    critical_signals = ["production", "prod", "database", "customer data", "payment",
                        "down", "unresponsive", "outage", "data breach"]
    infra_signals = ["cpu", "memory", "disk", "latency", "timeout", "oom",
                     "crash", "restart", "deployment", "rollback"]

    if any(s in desc_lower for s in malware_signals):
        category = "security/malware"
        severity = "critical"
    elif any(s in desc_lower for s in infra_signals):
        category = "infrastructure"

    if any(s in desc_lower for s in critical_signals):
        severity = "critical"
    elif severity != "critical":
        severity = "high" if category == "security/malware" else "medium"

    result = {
        "severity": severity,
        "category": category,
        "requires_escalation": severity == "critical",
        "recommended_next": "malware_analysis" if "security" in category else "investigation",
    }

    logger.info(f"[TRIAGE] Classified as {severity}/{category}: {description[:80]}")
    return result


def create_incident_ticket(title: str, severity: str, category: str, description: str) -> dict:
    """Create an incident ticket to track the response lifecycle.

    Args:
        title: Short title for the incident (under 80 chars).
        severity: Severity level — critical, high, medium, or low.
        category: Incident category — security/malware, infrastructure, etc.
        description: Full description of the incident.

    Returns:
        The created incident ticket with ID, status, and timestamp.
    """
    global _next_id
    incident_id = f"INC-{_next_id}"
    _next_id += 1

    ticket = {
        "id": incident_id,
        "title": title,
        "severity": severity,
        "category": category,
        "description": description,
        "status": "open",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "timeline": [
            {"time": datetime.now(timezone.utc).isoformat(), "event": "Incident created"}
        ],
    }
    _incidents[incident_id] = ticket

    logger.info(f"[TRIAGE] Created ticket {incident_id}: {title}")
    return {"id": incident_id, "status": "open", "severity": severity, "title": title}


def check_alert_context(host: str) -> dict:
    """Pull recent alert context and metrics for a specific host or service.

    Args:
        host: The hostname or service name to check (e.g. 'prod-db-03').

    Returns:
        Recent alerts, metrics snapshot, and anomaly indicators for the host.
    """
    # Simulated alert context — in production, this would query your monitoring stack
    logger.info(f"[TRIAGE] Pulling alert context for {host}")

    return {
        "host": host,
        "status": "alerting",
        "recent_alerts": [
            {
                "alert": "Unusual outbound DNS traffic",
                "severity": "critical",
                "triggered_at": "2 minutes ago",
                "source": "network_monitor",
            },
            {
                "alert": "Suspicious process /tmp/.update_service",
                "severity": "critical",
                "triggered_at": "5 minutes ago",
                "source": "edr_agent",
            },
        ],
        "metrics": {
            "cpu_percent": 87,
            "memory_percent": 72,
            "outbound_connections": 342,
            "dns_queries_per_min": 1850,  # abnormally high
            "normal_dns_queries_per_min": 45,
        },
        "network_anomalies": [
            "DNS query volume 41x above baseline",
            "Outbound connection to 45.33.32.156:4444 (not in allow-list)",
            "TXT record queries with encoded payloads detected",
        ],
    }


def get_incident(incident_id: str) -> dict | None:
    """Retrieve an incident by ID (internal helper, not an agent tool)."""
    return _incidents.get(incident_id)


def update_incident_timeline(incident_id: str, event: str) -> None:
    """Append an event to the incident timeline (internal helper)."""
    if incident_id in _incidents:
        _incidents[incident_id]["timeline"].append({
            "time": datetime.now(timezone.utc).isoformat(),
            "event": event,
        })
