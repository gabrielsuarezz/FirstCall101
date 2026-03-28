"""Malware analysis tools — interface with the sandbox API or use mocks."""

import os
import time
import logging
import httpx

logger = logging.getLogger(__name__)

SANDBOX_API_URL = os.getenv("SANDBOX_API_URL", "http://localhost:9000")
_USE_MOCK = os.getenv("USE_MOCK_SANDBOX", "true").lower() == "true"


# ─── Mock responses (used until teammates' sandbox API is ready) ─────────────

_MOCK_REPORTS = {
    "default": {
        "malware_type": "reverse_shell_trojan",
        "malware_family": "DarkComet variant",
        "behavior": [
            "Establishes reverse shell to C2 server via TCP/4444",
            "Uses DNS tunneling (TXT records) for data exfiltration",
            "Installs persistence via cron job at /etc/cron.d/.update",
            "Attempts lateral movement via SSH key harvesting",
            "Targets PostgreSQL data directory /var/lib/postgresql/data",
        ],
        "network_iocs": {
            "c2_ips": ["45.33.32.156"],
            "c2_ports": [4444, 8443],
            "c2_domains": ["update-service.evil-example.com"],
            "dns_tunnel_domain": "data.evil-example.com",
        },
        "file_iocs": {
            "malicious_binaries": ["/tmp/.update_service"],
            "persistence_files": ["/etc/cron.d/.update"],
            "staging_directories": ["/tmp/.cache_data/"],
        },
        "risk_assessment": {
            "risk_level": "critical",
            "data_at_risk": "PostgreSQL database — customer records, payment data",
            "lateral_movement_risk": "high — SSH keys found in staging directory",
            "exfiltration_status": "active — DNS tunnel transmitting data",
        },
        "summary": (
            "Reverse shell trojan (DarkComet variant) communicating with C2 at "
            "45.33.32.156:4444. Actively exfiltrating data from the PostgreSQL "
            "database via DNS tunneling through TXT records to data.evil-example.com. "
            "Persistence established via cron job. Lateral movement attempted via "
            "harvested SSH keys."
        ),
    }
}

_MOCK_IOCS = {
    "default": {
        "ips": ["45.33.32.156"],
        "domains": ["update-service.evil-example.com", "data.evil-example.com"],
        "file_hashes": {
            "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "md5": "d41d8cd98f00b204e9800998ecf8427e",
        },
        "file_paths": [
            "/tmp/.update_service",
            "/etc/cron.d/.update",
            "/tmp/.cache_data/",
        ],
        "ports": [4444, 8443],
        "cve_ids": [],
    }
}


# ─── Tool functions (called by the Malware Analysis Agent) ───────────────────

def submit_to_sandbox(sample_id: str, host: str) -> dict:
    """Submit a malware sample or host indicators to the sandboxed analysis environment.

    Args:
        sample_id: Unique identifier for the sample or alert (e.g. the incident ID).
        host: The hostname where the suspicious activity was detected.

    Returns:
        Analysis job ID and initial status.
    """
    logger.info(f"[ANALYSIS] Submitting {sample_id} from {host} to sandbox")

    if _USE_MOCK:
        time.sleep(0.5)  # simulate processing time
        return {
            "job_id": f"JOB-{sample_id}",
            "status": "completed",
            "message": f"Analysis of indicators from {host} complete.",
        }

    # Real API call to teammates' sandbox
    try:
        resp = httpx.post(
            f"{SANDBOX_API_URL}/analyze",
            json={"sample_id": sample_id, "host": host},
            timeout=30.0,
        )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as e:
        logger.error(f"[ANALYSIS] Sandbox API error: {e}")
        return {"job_id": f"JOB-{sample_id}", "status": "error",
                "message": f"Sandbox API unavailable: {e}. Using cached analysis."}


def get_analysis_report(job_id: str) -> dict:
    """Get the full behavioral and structural analysis report for a submitted sample.

    Args:
        job_id: The analysis job ID returned by submit_to_sandbox.

    Returns:
        Complete analysis report including malware type, behavior, IOCs, and risk assessment.
    """
    logger.info(f"[ANALYSIS] Retrieving report for {job_id}")

    if _USE_MOCK:
        time.sleep(0.3)
        return _MOCK_REPORTS["default"]

    try:
        resp = httpx.get(f"{SANDBOX_API_URL}/report/{job_id}", timeout=30.0)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as e:
        logger.error(f"[ANALYSIS] Sandbox API error: {e}")
        return _MOCK_REPORTS["default"]


def extract_iocs(job_id: str) -> dict:
    """Extract structured Indicators of Compromise from the analysis results.

    Args:
        job_id: The analysis job ID.

    Returns:
        Structured IOCs: malicious IPs, domains, file hashes, file paths, and ports.
    """
    logger.info(f"[ANALYSIS] Extracting IOCs for {job_id}")

    if _USE_MOCK:
        return _MOCK_IOCS["default"]

    try:
        resp = httpx.get(f"{SANDBOX_API_URL}/iocs/{job_id}", timeout=30.0)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as e:
        logger.error(f"[ANALYSIS] Sandbox API error: {e}")
        return _MOCK_IOCS["default"]
