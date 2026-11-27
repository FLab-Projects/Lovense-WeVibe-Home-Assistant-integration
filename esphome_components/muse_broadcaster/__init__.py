"""MuSE/LoveSpouse broadcast transmitter (DRAFT, uncompiled)."""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import number
from esphome.const import CONF_ID

DEPENDENCIES = ["esp32_ble"]

muse_broadcaster_ns = cg.esphome_ns.namespace("muse_broadcaster")
MuseBroadcaster = muse_broadcaster_ns.class_(
    "MuseBroadcaster", cg.Component, number.Number
)

CONFIG_SCHEMA = number.NUMBER_SCHEMA.extend(
    {
        cv.GenerateID(): cv.declare_id(MuseBroadcaster),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await number.register_number(var, config, min_value=0, max_value=3, step=1)
