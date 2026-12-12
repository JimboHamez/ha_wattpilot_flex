"""Constants for Fronius Wattpilot."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "wattpilot_flex"
# Plain strings rather than homeassistant.const.Platform members: const.py is
# deliberately free of Home Assistant imports so tests/test_const.py can load it
# in isolation, without pulling in the whole HA stack.
SUPPORTED_PLATFORMS: Final = ("binary_sensor", "button", "number", "select", "sensor", "switch", "update")

DEFAULT_NAME: Final = "Wattpilot"
CONF_DBG_PROPS: Final = "debug_properties"
CONF_CLOUD_API: Final = "cloud_api"
CONF_CLOUD: Final = "cloud"
CONF_CONNECTION: Final = "connection"
CONF_DAY_TYPE: Final = "day_type"
CONF_LIMIT_CHARGING_TIMES: Final = "limit_charging_times"
CONF_LOCAL: Final = "local"
CONF_PV_SURPLUS_OUTSIDE_TIMES: Final = "pv_surplus_outside_times"
CONF_RANGES: Final = "ranges"
CONF_SERIAL: Final = "serial"

DEFAULT_TIMEOUT: Final = 15

# How often the charger connection state is sampled. A change is logged and
# makes every entity of the entry write its state, so that push-updated entities
# go unavailable instead of showing their last value through an outage. The
# client waits at least 5 s before it reconnects, so sampling at that interval
# catches nearly every drop. A sample only reads two attributes.
AVAILABILITY_SCAN_INTERVAL: Final = timedelta(seconds=5)

# Consecutive password rejections during setup tolerated before a reauth flow is
# started. A just-re-powered charger can briefly reject the (correct) password
# while its auth subsystem boots, so early failures are retried as "not ready"
# and only a persistent rejection is treated as genuinely wrong credentials.
AUTH_FAILURE_REAUTH_THRESHOLD: Final = 3

# Credentials (the cloud key, the WiFi access-point keys, OCPP secrets) and
# anything that identifies the charger, its network or its users: serial, names,
# hostname, SSIDs, MAC addresses, the OCPP server URL and the RFID card names.
# Diagnostics redacts these, and utils.py masks their values in every log line
# that prints a property, since logs get pasted into issues.
REDACT_ALLPROPS: Final = {
    "c0n",
    "c1n",
    "c2n",
    "c3n",
    "c4n",
    "c5n",
    "c6n",
    "c7n",
    "c8n",
    "c9n",
    "cak",
    "cards",
    "ccw",
    "data",
    "dll",
    "facwak",
    "ffna",
    "fna",
    "fwan",
    "host",
    "maca",
    "macs",
    "ocppcc",
    "ocppck",
    "ocppsc",
    "ocppu",
    "scan",
    "sse",
    "wak",
    "wan",
    "wcb",
    "wfb",
    "wifis",
    "wpb",
    "wss",
}
# The mask logged in place of a redacted value, the same one diagnostics uses.
REDACTED: Final = "**REDACTED**"

EVENT_PROPS_ID: Final = DOMAIN + "_property_message"
# Properties re-broadcast as events. Events land in the recorder and reach every
# subscriber, so never add a secret here: 'cak' (the go-e cloud API key) was
# removed for that reason.
EVENT_PROPS: Final = ("ftt",)

CLOUD_API_URL_PREFIX: Final = "https://"
CLOUD_API_URL_POSTFIX: Final = ".api.v3.go-e.io/api/"
