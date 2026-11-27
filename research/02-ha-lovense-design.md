# Дизайн интеграции Buttplug-Lovense для Home Assistant (вариант B)

Дата: 2026-11-20. Статус: принят пользователем — вариант B (GATT через HA Bluetooth /
ESPHome-прокси), первый бренд — Lovense.

> Обновление (раунд 4): архитектура обобщена под мультибренд — слой соединения
> (`device.py`, класс `ButtplugDevice`) теперь бренд-агностичен и работает через
> общий интерфейс `protocols.ButtplugProtocol`; бренд-модули: `lovense/` (ASCII,
> идентификация `DeviceType;`), `wevibe/` (бинарный, идентификация по имени,
> GATT-ack записи). Таблицы устройств всех поддерживаемых брендов генерируются
> в `device_configs.py` скриптом `tools/extract_device_configs.py`.

## Цель v1

Кастомный компонент HA, который:
1. Находит Lovense-устройства через bluetooth-интеграцию HA (в т.ч. за ESPHome
   Bluetooth Proxy — active GATT соединения).
2. Держит BLE-соединение, говорит на протоколе Lovense (порт из Rust-ядра Buttplug).
3. Создаёт сущности: слайдеры вибрации/вращения/надува, сенсоры (батарея, модель,
   прошивка), кнопку PowerOff, сервис вибро-паттерна.
4. Умеет переподключаться, отправляет keepalive-пинги, корректно стопает всё при
   выгрузке.

## Архитектура (зеркалит архитектуру Buttplug-сервера)

```
HA bluetooth integration / ESPHome proxy
        │  (BLE advertisement callbacks, BleakClient через BLEDevice)
        ▼
LovenseConnection (device.py)      — «Hardware Manager»: connect/reconnect,
        │                            notify-подписка, write, аккумулятор ответов,
        │                            keepalive. Аналог btleplug hwmgr.
        ▼
LovenseProtocol (lovense/__init__.py) — «ProtocolHandler»: чистые функции
        │                            encode(command)/parse(response). Порт
        │                            protocol_impl/lovense/*.rs.
        ▼
LovenseDevice (device.py)          — «Device»: выбор варианта актуаторов
                                     (single/dual/rotate/max/mply) по модели.
        │
        ▼
Entities (number/sensor/button) + coordinator (battery poll)
```

Сущности работают через `DataUpdateCoordinator` (опрос батареи раз в 60 c; статус
соединения в данных координатора).

## Слой данных: `lovense_devices.py`

Генерируется из `buttplug_server_device_config/device-config/protocols/lovense.yml`
скриптом `tools/extract_lovense_config.py`. Таблица: letter → {name, outputs: [{type,
min, max, index}], has_battery}. BLE-маппинг: 37 сервисов {tx, rx}, списки
advertised_services, имена, manufacturer data (company 620, data FF 21).

## Протокол Lovense (порт из Rust)

- Идентификация: подписаться на rx-нотификации, `DeviceType;` в tx → ответ
  `C:11:0082059AD3BD;` (модель:версия:MAC). 5 попыток × 500 мс, fallback — имя
  `LVS-([A-Z]+)\d+`.
- Батарея: `Battery;` → `85;` (или `s85;`); парсер: убрать `;`, убрать ведущий `s`.
- Выходы:
  - vibrate/oscillate, 1 выход: `Vibrate:N;`
  - 2 вибратора: `Vibrate:N;` + `Vibrate2:N;`
  - Mply (Flexer/Lapis/Solace и >2 выходов): `Mply:a:b:c;`, -1 = не менять
  - Max: vibrate → `Vibrate:N;`, constrict → `Air:Level:N;` (0–3)
  - Nora (rotate): `Rotate:N;` 0–20 + `RotateChange;` при смене знака. Направление
    локально: стартовое clockwise=true (положительная скорость = направление
    включения); переключение только при смене знака, не при 0.
- Keepalive: `DeviceType;` (как в Rust `keepalive_strategy()`), раз в 30 с при
  простое; после 2 таймаутов — reconnect.
- Power off: `PowerOff;`.
- Паттерн (софтовый): последовательность `Vibrate:N;` с таймингом из сервиса.

Строкеры (H=Solace, BA=Solace Pro) реализованы в v1.5: осцилляция `Mply:speed:20;`
(стоп у «H» — `Mply:0:0;`, у «BA» — `Mply:0:20;`), линейная позиция — фоновый
цикл `FSetSite:{pos};` шагами по 100 мс (порт `update_linear_movement`), остановка
держит текущую позицию. Акселерометр — в v2.

## BLE-слой и HA-специфика

- Обнаружение: `bluetooth.async_register_callback` с matcher'ами
  `{local_name: "LVS-*"}` и `{manufacturer_id: 620, manufacturer_data_start: [255,33]}`
  (fnmatch-матчинг подтверждён в `components/bluetooth/match.py`).
- Манифест: те же matcher'ы в секции `bluetooth` для автообнаружения в UI.
- Соединение: `bluetooth.async_ble_device_from_address(hass, address, connectable=True)`
  → `BleakClientWithConnection(ble_device, disconnected_callback, max_attempts=1)`
  из `homeassistant.components.bluetooth.wrappers`. НИКОГДА не переиспользуем клиент
  между соединениями (рекомендация developers.home-assistant).
- Запись команд: `write_gatt_char(tx, data, response=False)` (как в btleplug WriteType::WithoutResponse).
- Ответы Lovense дробятся на BLE-пакеты → аккумулятор до `;`.
- Reconnect: backoff 5/15/30/60 c; проверка `bluetooth.async_last_service_info` —
  пока нет свежей рекламы, не дёргаемся, ждём advertisement callback.

## Статусы и отказоустойчивость

- При отключении: сущности недоступны, coordinator оповещает.
- При выгрузке HA/удалении устройства: `Vibrate:0;` (и `Mply:0:0:0;` где нужно) +
  `PowerOff;` не шлём автоматически (резкое выключение устройства — не наш выбор),
  но стоп обязателен.
- Fail-safe при неожиданном отключении HA: ESPHome-прокси закрывает GATT-сессию,
  Lovense с включённой настройкой AutoSwith сам остановится (настраивается в
  Lovense Remote) — упомянем в README.

## Тестирование

- Юнит-тесты протокола (encode/parse, rotate-логика, Mply, аккумулятор) — pytest,
  без HA.
- Smoke-тест HA: `pytest` с моками bleak/coordinator; реальное железо — по
  инструкции в README (как отладить через прокси, логи `bluetooth` integration).
