# Участие в проекте

## Архитектура

```
custom_components/lovense_wevibe/
├── lovense/, wevibe/   протоколы брендов: чистая логика, без импорта HA (порт Buttplug)
├── protocols.py        общий интерфейс ButtplugProtocol и Request (команда + проверка ответа)
├── device_configs.py   таблицы моделей (генерируются из конфигов Buttplug)
├── catalog.py          распознавание бренда по рекламе, описания моделей, фабрика протоколов
├── connection.py       одна GATT-сессия: характеристики, уведомления, запись, запросы
├── toy.py              жизненный цикл игрушки: подключения, идентификация, выходы
├── pattern_model.py    формат паттерна v2: дорожки ключевых точек (чистая логика)
├── pattern_codec.py    импорт/экспорт: funscript, Lovense, CSV, коды обмена; генераторы
├── library.py          общая библиотека паттернов (.storage + встроенные + набор)
├── channels.py         дорожки паттерна → выходы игрушки (адаптация, чистая логика)
├── pattern_player.py   воспроизведение: тик 100 мс, интенсивность/темп/плавность, очередь
├── websocket.py        WebSocket-команды библиотеки и проверки на игрушке
├── panel.py            регистрация панели Pattern Studio и раздача frontend/
├── frontend/           веб-компонент панели (без сборки):
│   ├── pattern-studio.js   панель: библиотека, редактор, проверка, импорт, обмен
│   ├── studio-model.js     математика паттерна (как pattern_model.py, для браузера)
│   ├── studio-strings.js   строки RU/EN
│   ├── studio-dialogs.js   свои диалоги вместо confirm/alert
│   ├── studio-recorder.js  запись в реальном времени
│   └── studio-audio.js     аудио → паттерн (грузится по требованию)
├── server.py           Buttplug v4 сервер (отдельный порт, по желанию)
└── *.py платформ       сущности — «окна» в состояние Toy и PatternPlayer
```

Ключевые правила ядра:

- **Запись создаётся без игрушки.** Модель определяется один раз в мастере
  настройки и хранится в записи; если позже игрушка ответит другой моделью,
  запись обновляется и перезагружается.
- **Всё, что привязано к соединению, — задача сессии** (`_start_session_task`)
  и отменяется при его потере. После обрыва выходы считаются выключенными,
  и ничего не возобновляется само.
- **Выходы идут через планировщик**: `async_set_level` (слайдеры, действия) и
  `async_apply_output` (паттерны, Buttplug) складывают значения, а запись
  уходит не чаще `MIN_WRITE_INTERVAL`, последнее значение побеждает.
- **Запросы с ответом** (`Request`) сериализуются отдельно от записи и
  принимают только ответ нужного формата.
- **Паттерны не знают об игрушках.** Значения 0–1 масштабируются под диапазон
  и лимит конкретной игрушки только в плеере; новый формат импорта — это
  функция в `pattern_codec.py`, возвращающая `Pattern`, плюс ветка в `parse()`.

## Как добавить бренд

1. Изучите Rust-реализацию в [Buttplug](https://github.com/buttplugio/buttplug):
   `crates/buttplug_server/src/device/protocol_impl/<brand>.rs` и
   `device-config/protocols/<brand>.yml`.
2. Создайте `custom_components/lovense_wevibe/<brand>/__init__.py` —
   наследник `ButtplugProtocol`: `service_candidates()`, `set_output()`,
   `stop_all()` и нужные хуки (`identify_request()`, `battery_request()`,
   `keepalive_request()`, `power_off_command()`, `initialize_commands()`,
   `write_ack_mode`).
3. Добавьте бренд в `SUPPORTED_BRANDS` в `tools/extract_device_configs.py`
   и перегенерируйте `device_configs.py`.
4. Зарегистрируйте протокол и производителя в `catalog.py`, научите
   `detect_brand()` узнавать бренд и добавьте матчеры в `manifest.json`.
   Только характерные признаки: общие UUID (0xFFF0, Nordic UART) и общие имена
   не годятся — `test_manifest_matchers_match_catalog` это проверяет.
5. Тесты: юнит-тесты протокола и профиль игрушки в `tests/conftest.py`
   (`ToyProfile` с GATT-сервисами бренда).

## Как безопасно добавить устройство или паттерн

`tests/test_guardrails.py` проверяет то, что правят чаще всего:

- **модели** — структура таблиц, уникальность выходов, UUID, и что каждая
  модель кодирует любое значение без падений;
- **набор паттернов** `custom_components/lovense_wevibe/pattern_pack.json` — 100 уникальных паттернов
  по 20 шагов в диапазоне 0–20.

## Перед PR

```bash
ruff check . && ruff format --check . && pytest
```

Тесты используют настоящий Home Assistant и имитацию радио (`FakeRadio`,
`FakeClient`), поэтому железо не нужно. CI дополнительно гоняет hassfest и
проверку HACS.

## Чего пока не умеет слой соединения

Нужно для части брендов (например, Satisfyer):

- чтение GATT-характеристик для идентификации;
- запись в разные характеристики (сейчас один tx на устройство);
- периодический повтор последнего пакета как keepalive;
- идентификация по manufacturer data из рекламы.
