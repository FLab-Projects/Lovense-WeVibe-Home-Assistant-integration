"""Constants for the Lovense & WeVibe integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "lovense_wevibe"

# -- config entry data ---------------------------------------------------------

CONF_ENTRY_TYPE: Final = "entry_type"
ENTRY_TYPE_TOY: Final = "toy"
ENTRY_TYPE_SERVER: Final = "server"

CONF_BRAND: Final = "brand"
CONF_MODEL_KEY: Final = "model_key"
CONF_ADV_NAME: Final = "adv_name"
CONF_MAX_LEVEL: Final = "max_level"

CONF_TOKEN: Final = "token"
CONF_REQUIRE_TOKEN: Final = "require_token"
CONF_LOCAL_ONLY: Final = "local_only"

#: unique id of the single Buttplug server entry
SERVER_UNIQUE_ID: Final = "buttplug_server"

DEFAULT_MAX_LEVEL: Final = 20
#: Intiface Central's default port, so clients work with their defaults
DEFAULT_SERVER_PORT: Final = 12345

# -- connection ----------------------------------------------------------------

#: whole connect + identify attempt
CONNECT_TIMEOUT: Final = 30.0
#: delay before the n-th consecutive reconnect attempt (first one is immediate);
#: attempts are only made while the toy is advertising, so these stay short
RECONNECT_BACKOFF: Final = (0.0, 1.0, 3.0, 5.0, 10.0, 20.0)
#: while disconnected: how often to look for a fresh advertisement that HA did
#: not report (it reports only changed advertisements)
ADVERT_POLL: Final = 2.0
IDENTIFY_ATTEMPTS: Final = 3
IDENTIFY_TIMEOUT: Final = 1.5
REQUEST_TIMEOUT: Final = 3.0

#: idle ping period; consecutive missed replies before the link is dropped
PING_INTERVAL: Final = 30.0
PING_MAX_FAILURES: Final = 2
BATTERY_INTERVAL: Final = 60.0
#: a missed or doubtful battery reading is asked again after this many seconds
BATTERY_RETRY: Final = 5.0
#: a 0% reading is believed only after this many repeats
BATTERY_ZERO_CHECKS: Final = 3

#: minimum gap between output flushes: rapid commands coalesce (latest wins)
MIN_WRITE_INTERVAL: Final = 0.05
#: stroker movement loop tick
MOVEMENT_TICK: Final = 0.1

# -- signals -------------------------------------------------------------------

#: dispatcher signal sent when a toy connects or disconnects
SIGNAL_TOY_CONNECTION: Final = f"{DOMAIN}_toy_connection"

# -- programs on the toy ------------------------------------------------------------

#: entry data: the toy keeps programs (learnt when it first answers about them)
CONF_PROGRAMS: Final = "programs"
#: one digit of a program lasts this long (the toy plays 10 a second)
PROGRAM_STEP_MS: Final = 100
#: the longest program written to a toy (it plays it in a loop)
PROGRAM_MAX_SECONDS: Final = 60
#: pause between the pieces of an upload, as Lovense Remote does
PROGRAM_CHUNK_INTERVAL: Final = 0.5
