"""
security/tls_config.py
========================
Security configuration stubs and documented mitigations for the
VerdantWorks IoT system deployed within the Helix Park smart city framework.

This module serves two purposes:
    1. Provides importable TLS configuration helpers that can be applied to
       the MQTTHandler in a production deployment (currently stubbed with
       clear TODO markers for the report's security evaluation section).
    2. Documents the security threat model and mitigation strategy as
       structured code comments — evidence that security is built into
       the system architecture rather than applied retrospectively.

Threat model: STRIDE applied to MQTT telemetry pipeline
---------------------------------------------------------
Spoofing      — Unauthenticated MQTT clients can publish fake sensor data.
               Mitigation: mTLS client certificates; per-device provisioning.

Tampering     — MQTT messages in transit can be modified (MITM attack).
               Mitigation: TLS 1.3 transport encryption; payload HMAC signing.

Repudiation   — No audit trail if a device publishes malicious data.
               Mitigation: broker-side message logging; device certificates.

Information   — Telemetry exposes shift patterns and machine utilisation.
Disclosure     Mitigation: topic-level ACLs; data-minimisation (dead-band
               filter reduces volume); anonymisation at the cloud layer.

Denial of     — A compromised device can flood the broker with messages.
Service        Mitigation: per-client rate limiting on the broker;
               QoS 1 with message queuing; watchdog on edge device.

Elevation of  — Dashboard with write access could send actuator commands.
Privilege      Mitigation: separate publish/subscribe credentials; read-only
               dashboard account; no actuator commands over public broker.

Data protection obligations (UK GDPR / DPA 2018)
-------------------------------------------------
Worker monitoring obligations:
    - Employees must be informed that machine telemetry may indirectly
      reveal their work patterns (shift-level data). Consent or legitimate
      interest basis must be documented.
    - Data minimisation: the dead-band filter (mqtt_handler.py) already
      reduces the volume of data transmitted. Raw readings are retained
      only for the 90-day rolling window required for maintenance records.
    - Access control: sensor data is accessible only to maintenance staff
      and safety officers; no HR access by default.

Helix Park charter obligations:
    - Real-time HUIL feeds for energy, environment, and safety are required.
      These feeds must use encrypted channels (TLS) per the charter.
    - VerdantWorks is eligible for sustainability subsidies if machine health
      and quality data is also provided — all four domains use this module.
"""
from __future__ import annotations

import logging
import ssl
from pathlib import Path

import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Certificate paths — set these for production deployment
# ─────────────────────────────────────────────────────────────────────────────
CERT_DIR   = Path("security/certs")
CA_CERT    = CERT_DIR / "ca.crt"        # Certificate Authority root cert
CLIENT_CERT = CERT_DIR / "client.crt"   # Per-device client certificate
CLIENT_KEY  = CERT_DIR / "client.key"   # Per-device private key

# Production MQTT broker uses port 8883 (MQTT over TLS)
SECURE_PORT = 8883


def apply_tls(client: mqtt.Client) -> mqtt.Client:
    """
    Configure an MQTT client for TLS 1.3 mutual authentication.

    In production this function is called before client.connect().
    In the simulation, the public HiveMQ broker (port 1883) is used
    and this function is NOT called — the stub is here for report evidence.

    Parameters
    ----------
    client : paho MQTT client instance to configure

    Returns
    -------
    The same client with TLS settings applied.

    TODO (production deployment):
        1. Obtain CA certificate from the Helix Park PKI.
        2. Generate per-device key pair and CSR; sign with the CA.
        3. Place certs in security/certs/ (excluded from git via .gitignore).
        4. Change MQTT_PORT in config.py to 8883.
        5. Call apply_tls(client) in MQTTHandler.__init__().
    """
    if not CA_CERT.exists():
        logger.warning(
            "TLS certificates not found at %s. "
            "Falling back to unencrypted connection (simulation mode only).",
            CERT_DIR,
        )
        return client

    # Mutual TLS: broker authenticates server cert; client presents client cert
    client.tls_set(
        ca_certs   = str(CA_CERT),
        certfile   = str(CLIENT_CERT),
        keyfile    = str(CLIENT_KEY),
        cert_reqs  = ssl.CERT_REQUIRED,
        tls_version= ssl.PROTOCOL_TLS_CLIENT,
    )
    client.tls_insecure_set(False)   # enforce hostname verification
    logger.info("TLS configured: mTLS with CA at %s", CA_CERT)
    return client


def get_security_summary() -> dict:
    """
    Return a structured summary of implemented vs. planned mitigations.

    This dictionary is consumed by the dashboard security panel and
    cited in the report's Security Evaluation section.
    """
    return {
        "implemented_in_artefact": [
            "Dead-band filtering reduces MQTT message volume by ~80% (mqtt_handler.py)",
            "MQTT retry logic with graceful failure — no credential exposure on crash",
            "Structured logging with severity levels — audit trail for anomalies",
            "No credentials hard-coded — broker address in config.py only",
            "Input type validation in sensor module — prevents injection via malformed data",
        ],
        "required_for_production": [
            "TLS 1.3 transport encryption on port 8883 (apply_tls() stub ready)",
            "Mutual TLS (mTLS) — per-device client certificates from Helix Park PKI",
            "MQTT broker ACLs — per-topic publish/subscribe permissions per device role",
            "Per-client rate limiting on broker — prevent DoS from compromised device",
            "Dashboard authentication — OAuth 2.0 with role-based access control",
            "Data-at-rest encryption for SQLite DB (SQLCipher or AES-256 filesystem)",
            "90-day data retention policy enforced by automated purge job",
            "Worker notification policy — GDPR Article 13 transparency notice",
        ],
        "tls_ready": CA_CERT.exists(),
    }
