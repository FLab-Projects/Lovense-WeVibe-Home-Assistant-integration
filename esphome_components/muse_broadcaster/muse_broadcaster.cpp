// MuSE/LoveSpouse broadcast transmitter for ESPHome (DRAFT, uncompiled).
// See muse_broadcaster.h and research/04-muse-broadcast.md.

#include "muse_broadcaster.h"

#ifdef USE_ESP32

#include "esphome/core/log.h"
#include "esphome/core/hal.h"

#include <esp_bt_main.h>
#include <esp_gap_ble_api.h>
#include <cstring>

namespace esphome::muse_broadcaster {

using esp32_ble::global_ble;

static const char *const TAG = "muse_broadcaster";

// command payloads: prefix 6D B6 43 CE 97 FE 42 7C + 3-byte code
const std::array<std::array<uint8_t, 11>, 4> MuseBroadcaster::PAYLOADS = {{
    // stop all channels
    {0x6D, 0xB6, 0x43, 0xCE, 0x97, 0xFE, 0x42, 0x7C, 0xE5, 0x15, 0x7D},
    // all channels speed 1
    {0x6D, 0xB6, 0x43, 0xCE, 0x97, 0xFE, 0x42, 0x7C, 0xE4, 0x9C, 0x6C},
    // all channels speed 2
    {0x6D, 0xB6, 0x43, 0xCE, 0x97, 0xFE, 0x42, 0x7C, 0xE7, 0x07, 0x5E},
    // all channels speed 3
    {0x6D, 0xB6, 0x43, 0xCE, 0x97, 0xFE, 0x42, 0x7C, 0xE6, 0x8E, 0x4F},
}};

void MuseBroadcaster::setup() {
  this->publish_state(0.0f);
  global_ble->register_raw_advertisement_callback([this](bool advertise) {
    if (advertise) {
      this->on_advertise_();
    }
  });
  global_ble->advertising_start();
  ESP_LOGCONFIG(TAG, "MuSE broadcaster ready");
}

void MuseBroadcaster::dump_config() {
  ESP_LOGCONFIG(TAG, "MuSE broadcaster:");
  ESP_LOGCONFIG(TAG, "  Level number '%s'", this->get_name().c_str());
}

float MuseBroadcaster::get_setup_priority() const { return setup_priority::AFTER_BLUETOOTH; }

void MuseBroadcaster::control(float value) {
  uint8_t index = static_cast<uint8_t>(value);
  if (index > 3) {
    index = 3;
  }
  this->index_ = index;
  this->dirty_ = true;
  this->publish_state(index);
}

// Repeat the command roughly once per second so toys that missed the packet
// still receive it (mirrors the LVS-Gateway 1s refresh loop).
void MuseBroadcaster::loop() {
  if (!this->dirty_) {
    return;
  }
  uint32_t now = millis();
  if (now - this->last_advertise_ms_ < 1000) {
    return;
  }
  this->last_advertise_ms_ = now;
  this->on_advertise_();
  // keep re-advertising while a non-zero level is selected
  if (this->index_ == 0) {
    this->dirty_ = false;
  }
}

void MuseBroadcaster::on_advertise_() {
  // AD structure: flags + manufacturer data (company 0xFFF0 + 11-byte payload)
  uint8_t adv_data[2 + 14] = {
      0x02, 0x01, 0x06,  // flags: LE general discoverable, BR/EDR not supported
      0x0E, 0xFF, 0xF0, 0xFF,
  };
  memcpy(&adv_data[5], PAYLOADS[this->index_].data(), 11);

  esp_ble_adv_params_t params = {
      .adv_int_min = 0x40,   // ~64ms
      .adv_int_max = 0x40,
      .adv_type = ADV_TYPE_NONCONN_IND,
      .own_addr_type = BLE_ADDR_TYPE_PUBLIC,
      .peer_addr = {0, 0, 0, 0, 0, 0},
      .peer_addr_type = BLE_ADDR_TYPE_PUBLIC,
      .channel_map = ADV_CHNL_ALL,
      .adv_filter_policy = ADV_FILTER_ALLOW_SCAN_ANY_CON_ANY,
  };

  esp_err_t err = esp_ble_gap_config_adv_data_raw(adv_data, sizeof(adv_data));
  if (err != ESP_OK) {
    ESP_LOGW(TAG, "config_adv_data_raw failed: %s", esp_err_to_name(err));
    return;
  }
  err = esp_ble_gap_start_advertising(&params);
  if (err != ESP_OK) {
    ESP_LOGW(TAG, "start_advertising failed: %s", esp_err_to_name(err));
  }
}

}  // namespace esphome::muse_broadcaster

#endif  // USE_ESP32
