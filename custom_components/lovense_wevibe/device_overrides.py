"""Models added by this project on top of the Buttplug tables.

``device_configs.py`` is generated from Buttplug and must not be edited by
hand. A toy that Buttplug does not know yet — or knows with wrong outputs —
goes here; entries are merged over the generated tables at import.

Lovense: the key is the model code from the ``DeviceType;`` reply
(``C:11:0082059AD3BD;`` -> ``C``); the Home Assistant log names it when a toy
reports an unknown code. WeVibe: the key is the advertised Bluetooth name,
which also makes the toy discoverable (add it to ``manifest.json`` too).

Outputs: ``vibrate``, ``rotate`` (signed range, e.g. ``[-20, 20]``),
``constrict``, ``oscillate``; indexes count from 0 in the order the protocol
addresses them. See CONTRIBUTING.md -> "Add your toy".

Example::

    EXTRA_DEVICES = {
        "lovense": {
            "XY": {
                "name": "Lovense Example",
                "outputs": [
                    {"type": "vibrate", "index": 0, "range": [0, 20]},
                    {"type": "rotate", "index": 1, "range": [-20, 20]},
                ],
                "inputs": [{"type": "battery", "index": 2, "range": [0, 100]}],
            },
        },
    }
"""

from __future__ import annotations

from typing import Any

EXTRA_DEVICES: dict[str, dict[str, dict[str, Any]]] = {}
