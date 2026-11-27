# Верификация интеграции и журнал отладки на реальном HA

Дата: 2026-11-20. Статус: кодовая часть завершена; финальное подтверждение
пользователя на реальном HA — в процессе.

## Что реализовано

- 4 семейства устройств: Lovense (37 моделей, все варианты актуаторов,
  строкеры), WeVibe (16), WeVibe 8-bit (13), WeVibe Chorus/Sync 2 (3).
- Слой соединения (`ButtplugDevice`): бренд-агностичный, GATT через HA
  Bluetooth (локальный адаптер или ESPHome-прокси), keepalive, reconnect с
  backoff, журнал команд.
- Сущности: слайдеры выходов, батарея/модель/прошивка, Stop/Power off,
  Preset-селект, сервис `buttplug.vibrate_pattern`, диагностика.
- Buttplug v4 WebSocket-сервер (`/api/buttplug/ws`) для игровых клиентов.

## Матрица проверок

| Уровень | Что проверено | Как |
|---|---|---|
| Протоколы | порты lovense/wevibe/8bit/chorus (кодирование, парсинг, rotate/Mply/нибблы, строкеры) | 79 юнит-тестов, зеркалящих тесты Rust-ядра |
| Соединение | коннект → discovery → идентификация → команды → обрыв → реконнект | smoke-тесты с фейковым BleakClient |
| Сервисы | регистрация через EntityPlatform (новая эпоха) и module-level (старая) | юнит-тесты + реальный preflight |
| WebSocket | полный стек HTTP→WS→сессия→GATT, fail-safe при закрытии | e2e-тест на реальном aiohttp |
| Manifest | schema HA (script/json_schemas/manifest_schema.json) | tools/validate_manifest.py |
| Реальный HA | все 18 модулей импортируются; ConfigFlow в HANDLERS; сервис регистрируется через реальный EntityPlatform; entity-описания/DeviceInfo конструируются; схема сервиса проходит `make_entity_service_schema` | tools/preflight.py против установленного homeassistant **2026.11.2** (Python 3.14) |
| bleak 3.1.0 | семантика discovery (нет get_services, services-проперти, handle-ключёванная карта) | инспекция установленного пакета + регрессионные тесты |
| habluetooth 7.1.3 | реальный `HaBleakClientWrapper` — класс, который резолвит наша fallback-цепочка | инспекция + preflight |

## Журнал отладки по реальным логам пользователя

1. **«Invalid handler specified»** — module-level `async_register_entity_service`
   удалён из `helpers.entity_platform` в HA 2025.5+; импорт на уровне модуля
   ронял весь пакет. → регистрация перенесена в контекст sensor-платформы
   через `EntityPlatform` с fallback на старую эпоху (0.2.2).
2. **«no lovense UART service found»** — GATT-коннект проходил, сервисов нет.
   Причины на стороне прокси: пассивное сканирование (`active: false`) и
   кэш сервисов. → рекомендация `scan_parameters.active: true` +
   `bluetooth_proxy.cache_services: false`; на нашей стороне — свежий
   discovery, ретрей, динамический резолвер gen-3 UUID, лог найденных сервисов
   (0.2.3).
3. **`TypeError: expected string or bytes-like object, got 'int'`** — в bleak
   3.x карта сервисов ключуется handle'ами (int). → `get_service(uuid)` +
   поиск по `.uuid` в значениях (0.2.5).
4. **`BleakClient.connect() called without bleak-retry-connector`** —
   предупреждение официального пути HA. → переведены на
   `establish_connection()` с ретраями транзиентных сбоев (0.2.5).
5. **`DataUpdateCoordinator` требует `config_entry`** (HA 2026.x) — передан
   явно (0.2.3).

## Чек-лист приёмки (для пользователя)

- [ ] Мастер настройки открывается, устройство находится в списке (за прокси).
- [ ] Устройство добавляется, в карточке появляются сущности:
      слайдеры выходов, батарея, модель, Preset, Stop, Power off.
- [ ] Слайдер вибрации меняет реальный уровень на устройстве.
- [ ] Батарея опрашивается (раз в минуту).
- [ ] `ws://<HA>:8123/api/buttplug/ws` отвечает на handshake из buttplug-py /
      Intiface Central, `DeviceList` отдаёт устройство.
- [ ] При отключении клиента/интеграции выходы останавливаются.

## Конфигурация ESPHome-прокси (итоговая)

```yaml
esp32_ble_tracker:
  scan_parameters:
    active: true

bluetooth_proxy:
  active: true
  cache_services: false   # свежий discovery при каждом подключении
```
