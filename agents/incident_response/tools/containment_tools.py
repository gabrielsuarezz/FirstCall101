"""Containment tools — isolate hosts, block IPs, kill processes, quarantine files.

In production these would execute real infrastructure commands.
For the hackathon, they log the action and return success — the decision-making
is what judges care about, not actual infrastructure mutation.
"""

import time
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Audit log of every containment action taken
_containment_log: list[dict] = []


def _log_action(action: str, target: str, details: str) -> dict:
    """Record a containment action to the audit log."""
    entry = {
        "action": action,
        "target": target,
        "details": details,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "executed",
    }
    _containment_log.append(entry)
    logger.info(f"[CONTAINMENT] {action}: {target} — {details}")
    return entry


def isolate_host(hostname: str, reason: str) -> dict:
    """Isolate a host from the network to prevent lateral movement or data exfiltration.

    Args:
        hostname: The hostname to isolate (e.g. 'prod-db-03').
        reason: Why the host is being isolated.

    Returns:
        Confirmation of isolation with details.
    """
    time.sleep(0.3)  # simulate API call
    _log_action("isolate_host", hostname, reason)

    return {
        "action": "host_isolated",
        "hostname": hostname,
        "status": "success",
        "details": (
            f"{hostname} has been isolated from the network. "
            f"All inbound/outbound traffic blocked except management port. "
            f"Reason: {reason}"
        ),
    }


def block_ip(ip_address: str, reason: str) -> dict:
    """Block a malicious IP address at the network firewall.

    Args:
        ip_address: The IP address to block (e.g. '45.33.32.156').
        reason: Why this IP is being blocked (e.g. 'C2 server').

    Returns:
        Confirmation of the firewall rule creation.
    """
    time.sleep(0.2)
    _log_action("block_ip", ip_address, reason)

    return {
        "action": "ip_blocked",
        "ip_address": ip_address,
        "status": "success",
        "details": f"Firewall rule created: DROP all traffic to/from {ip_address}. Reason: {reason}",
    }


def block_domain(domain: str, reason: str) -> dict:
    """Block a malicious domain at the DNS resolver level.

    Args:
        domain: The domain to block (e.g. 'evil-example.com').
        reason: Why this domain is being blocked.

    Returns:
        Confirmation of the DNS block.
    """
    time.sleep(0.2)
    _log_action("block_domain", domain, reason)

    return {
        "action": "domain_blocked",
        "domain": domain,
        "status": "success",
        "details": f"DNS sinkhole rule created for {domain} and all subdomains. Reason: {reason}",
    }


def kill_process(hostname: str, process_path: str, reason: str) -> dict:
    """Kill a suspicious or malicious process on a target host.

    Args:
        hostname: The host where the process is running.
        process_path: Full path of the process to kill (e.g. '/tmp/.update_service').
        reason: Why this process is being terminated.

    Returns:
        Confirmation that the process was terminated.
    """
    time.sleep(0.2)
    _log_action("kill_process", f"{hostname}:{process_path}", reason)

    return {
        "action": "process_killed",
        "hostname": hostname,
        "process": process_path,
        "status": "success",
        "details": f"Process {process_path} on {hostname} terminated. Binary quarantined. Reason: {reason}",
    }


def quarantine_file(hostname: str, file_path: str, reason: str) -> dict:
    """Move a malicious file to a quarantine directory and remove execute permissions.

    Args:
        hostname: The host where the file exists.
        file_path: Full path of the file to quarantine.
        reason: Why this file is being quarantined.

    Returns:
        Confirmation of quarantine with the new location.
    """
    time.sleep(0.2)
    quarantine_path = f"/var/quarantine/{file_path.replace('/', '_')}"
    _log_action("quarantine_file", f"{hostname}:{file_path}", reason)

    return {
        "action": "file_quarantined",
        "hostname": hostname,
        "original_path": file_path,
        "quarantine_path": quarantine_path,
        "status": "success",
        "details": f"File moved from {file_path} to {quarantine_path}, permissions stripped. Reason: {reason}",
    }


def get_containment_log() -> list[dict]:
    """Return the full audit log of containment actions (internal helper)."""
    return list(_containment_log)
