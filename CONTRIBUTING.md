# Как добавить новый бренд

Архитектура повторяет Buttplug-ядро: слой соединения (`device.py`,
`ButtplugDevice`) бренд-агностичен и работает через интерфейс
`protocols.ButtplugProtocol`; каждый бренд — отдельный модуль протокола.
Источники для порта: репозиторий Buttplug (github.com/buttplugio/buttplug),
`crates/buttplug_server/src/device/protocol_impl/`
и `device-config/protocols/*.yml`.

## Шаги

1. **Изучить Rust-протокол**: `protocol_impl/<brand>.rs` (кодирование команд,
   идентификация, keepalive-стратегия) и YAML-конфиг (имена/спецификаторы,
   GATT-сервисы, фичи моделей).
2. **Модуль протокола** `custom_components/lovense_wevibe/<brand>/__init__.py`:
   - наследоваться от `protocols.ButtplugProtocol`;
   - `service_candidates()` — карта GATT-сервисов `{service: {tx, rx}}`;
   - `set_output()`/`stop_all()` — байтовые команды;
   - hooks возможностей: `battery_command()`, `power_off_command()`,
     `preset_command()`, `keepalive_command()`, `identifies_device`,
     `write_ack_mode`, `initialize_commands()`, `identify_commands()`,
     `apply_identify_reply()`, `identify_fallback()`;
   - принять `brand_config` (таблица из `device_configs.py`).
3. **Генератор**: добавить имя бренда в `SUPPORTED_BRANDS` в
   `tools/extract_device_configs.py` и перегенерировать
   `custom_components/lovense_wevibe/device_configs.py`.
4. **Обнаружение**: матчеры в `manifest.json` (секция `bluetooth`) и
   `brand_for_advertisement()` в `config_flow.py`; матчеры реконнекта в
   `__init__.py::_advertisement_matchers()`.
5. **Тесты**: юнит-тесты протокола (зеркалить тесты Rust-ядра, если есть),
   smoke-тест соединения с фейковым BleakClient (FakeServices в
   `tests/conftest.py` — добавить GATT-сервисы бренда).
6. **Проверка**: `.venv/bin/python -m pytest tests/ -q`,
   `.venv/bin/ruff check custom_components/ tests/ tools/`,
   `.venv-ha/bin/python tools/preflight.py`.

## Чего не умеет текущий слой соединения

Эти механики нужны для части брендов и пока не реализованы:

- **GATT-read** (идентификация чтением характеристики, напр. Satisfyer
  `RxBLEModel` 0x2A24): в `ButtplugDevice` есть только write+notify.
- **Записи в разные характеристики** (напр. Satisfyer: init → `command`,
  вибрация → `tx`): сейчас один tx-эндпоинт на устройство. Потребуется
  расширить интерфейс протокола до команд вида `(char_uuid, data, ack)`.
- **Keepalive-повтор последнего пакета с таймингом** (Satisfyer: каждые
  500 мс): сейчас keepalive — одиночная команда (`keepalive_command()`).
- **Идентификация по manufacturer data из рекламы** (Satisfyer: числовой
  model ID в advertisement): конфиг-флоу сохраняет только бренд; данные
  рекламы нужно читать через `bluetooth.async_last_service_info()` при
  подключении.
## Как безопасно добавить устройство или паттерн

Любой вклад проходит через защитные тесты (`tests/test_guardrails.py`), которые
CI гоняет автоматически:

- **Новое устройство/вариант** — правки в
  `custom_components/lovense_wevibe/device_configs.py` (или регенерация через
  `tools/extract_device_configs.py`). Защита: `test_device_configs_wellformed`
  проверяет буквы моделей, типы выходов, диапазоны, уникальность пар
  (type, index) и форматы UUID сервисов.
- **Новый паттерн в библиотеке** — `patterns/community_pack.json` (генерируется
  `tools/generate_pattern_pack.py`). Защита: `test_pattern_pack_wellformed`
  требует ровно 100 уникальных паттернов по 20 шагов в диапазоне 0-20.
- **Правки протоколов** — `test_protocols_total_and_safe`: произвольные
  значения не роняют кодировку, а невалидные комбинации (тип выхода не
  подходит варианту) поднимают `LovenseProtocolError`, а не
  ValueError/AttributeError.
- **Сервисы** — `test_modern_service_handlers_dispatch_per_entity` фиксирует
  контракт HA >= 2025.5 (обработчик вызывается как `func(entity, call)`).
- **Хранилище пресетов** — `test_storage_roundtrip_and_legacy_migration`
  защищает от потери пресетов и поломки миграции.

Перед PR локально: `pytest tests/`, `ruff check custom_components/ tests/
tools/`, `tools/validate_manifest.py`, и при наличии реального HA —
`tools/preflight.py`.
