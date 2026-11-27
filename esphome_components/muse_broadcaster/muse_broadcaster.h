#pragma once
// MuSE/LoveSpouse broadcast transmitter for ESPHome (DRAFT, uncompiled).
//
// Controls toys that listen to BLE advertisements instead of GATT: the
// component advertises manufacturer data (company 0xFFF0) whose payload is
// the MuSE command table extracted from LVS-Gateway (research/04-muse-broadcast.md).
//
// Usage note: this uses the BLE advertiser role, so it must NOT be combined
// with esp32_ble_tracker / bluetooth_proxy on the same chip (ESPHome
// component conflict, feature-request #2689). Run it on a dedicated
// ESP32-C3/S2 or wait for #2689.

#include "esphome/components/esp32_ble/ble.h"
#include "esphome/components/number/number.h"
#include "esphome/core/component.h"

#ifdef USE_ESP32

#include <array>
#include <cstdint>

namespace esphome::muse_broadcaster {

class MuseBroadcaster : public Component, public number::Number, public esp32_ble::ESPBTDeviceListener {
 public:
  void setup() override;
  void dump_config() override;
  float get_setup_priority() const override;
  void loop() override;

 protected:
  void control(float value) override;

  void on_advertise_();

  // payloads without the AD header (11 bytes each): all-channels table
  static const std::array<std::array<uint8_t, 11>, 4> PAYLOADS;

  uint8_t index_{0};
  bool dirty_{true};
  uint32_t last_advertise_ms_{0};
};

}  // namespace esphome::muse_broadcaster

#endif  // USE_ESP32
