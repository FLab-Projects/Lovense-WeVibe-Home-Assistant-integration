"""Constants for the Buttplug Home Assistant integration."""

from __future__ import annotations

DOMAIN = "lovense_wevibe"

CONF_ADDRESS = "address"
CONF_DEVICE_NAME = "device_name"
CONF_BRAND = "brand"
CONF_MAX_LEVEL = "max_level"

#: default user cap for output levels (0-20); per-device option
DEFAULT_MAX_LEVEL = 20

#: hass.data key for per-entry runtime data ({entry_id: {device, coordinator}})
DATA_KEY = f"{DOMAIN}_data"

#: Lovense Bluetooth SIG company identifier (0x026C) and advertisement data prefix
MANUFACTURER_ID = 620
MANUFACTURER_DATA = [255, 33]

#: identification retries/interval (Rust core: 5 x 500ms; proxy adds latency)
IDENTIFY_RETRIES = 5
IDENTIFY_RETRY_DELAY = 0.5

#: seconds to wait for a command reply
CMD_REPLY_TIMEOUT = 3.0

#: pause before retrying GATT service discovery (proxies deliver it late)
DISCOVERY_RETRY_DELAY = 1.0

#: keepalive ping interval while idle, and max consecutive failures before reconnect
PING_INTERVAL = 30.0
PING_MAX_FAILURES = 2

#: battery poll interval
BATTERY_INTERVAL = 60

#: reconnect backoff schedule (seconds)
RECONNECT_BACKOFF = (5.0, 15.0, 30.0, 60.0)

#: default seconds per step in the vibrate_pattern service
DEFAULT_PATTERN_STEP = 0.5

SERVICE_VIBRATE_PATTERN = "vibrate_pattern"
SERVICE_VIBRATE_FOR = "vibrate_for"
MAX_PRESETS = 24
