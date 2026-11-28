# Участие в проекте

> 📖 [English version](CONTRIBUTING.md)

Спасибо за помощь! Чтобы помочь, не обязательно писать код:

| Можно… | Как |
|---|---|
| **Подтвердить, что ваша игрушка работает** | Issue «Модель X работает ✅» — она получит ✅ в [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) |
| **Сообщить о недостающей игрушке** | [Issue «New device»](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/issues/new?template=new_device.yml) с диагностикой |
| **Добавить игрушку самому** | [Добавьте свою игрушку](#добавьте-свою-игрушку) — обычно одна запись |
| **Перевести** | [Переводы](#переводы) — два файла |
| **Исправить или сделать что-то новое** | [Разработка](#разработка) |

- [Добавьте свою игрушку](#добавьте-свою-игрушку)
- [Переводы](#переводы)
- [Разработка](#разработка)
- [Архитектура](#архитектура)
- [Новый бренд](#новый-бренд)
- [Выпуск релиза](#выпуск-релиза)

## Добавьте свою игрушку

Таблицы устройств берутся из открытого проекта [Buttplug](https://buttplug.io)
и генерируются в `device_configs.py` — этот файл руками не правят. Ваша
игрушка добавляется в
[`device_overrides.py`](custom_components/lovense_wevibe/device_overrides.py),
который накладывается поверх.

### 1. Узнайте код модели

- **Lovense**: включите игрушку и дайте Home Assistant подключиться. Для
  незнакомой модели в журнале появится предупреждение: *«… reports the
  unknown model code 'XY' (firmware 3)»*. Код есть и в диагностике
  устройства (`gatt_history`, ответ на `DeviceType;` вида
  `XY:3:0082059AD3BD;`).
- **We-Vibe**: код — это Bluetooth-имя игрушки (его показывает монитор
  рекламных пакетов в настройках интеграции Bluetooth или любой BLE-сканер,
  например nRF Connect).

### 2. Опишите, что она умеет

Выходы — в том порядке, в котором к ним обращается игрушка:

| Выход | Диапазон | Что это |
|---|---|---|
| `vibrate` | `[0, 20]` Lovense, `[0, 15]` We-Vibe | вибромотор; несколько → индексы 0, 1, … |
| `rotate` | `[-20, 20]` | вращение, знак — направление |
| `constrict` | `[0, 3]` | воздушная помпа (Lovense Max) |
| `oscillate` | `[0, 20]` | толчки / осцилляция |

Для Lovense протокол выбирается по выходам так же, как в Buttplug: один
выход; вибрация + воздух (как Max); вибрация + вращение (как Nora);
несколько вибромоторов (`Mply`). Если игрушка похожа на существующую
модель, скопируйте её выходы из [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) /
`device_configs.py`.

### 3. Добавьте запись

```python
# custom_components/lovense_wevibe/device_overrides.py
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
```

У **We-Vibe** ключ — Bluetooth-имя, и это заодно делает игрушку
обнаруживаемой: выберите семейство с подходящим протоколом (`wevibe`,
`wevibe-8bit`, `wevibe-chorus`) и добавьте матчер в `manifest.json`:
`{"local_name": "Glow"}`. Слишком общие имена (вроде «Sync») вместо этого
идут в `GENERIC_WEVIBE_NAMES` в `catalog.py` — такие игрушки добавляют
вручную.

### 4. Проверьте и отправьте

```bash
python3 tools/generate_supported_devices.py   # обновит SUPPORTED_DEVICES.md
pytest tests/test_guardrails.py tests/test_protocols.py
```

Тесты-ограждения сами проверяют каждую модель: корректные выходы,
уникальные индексы и что любое значение превращается в правильную команду.
Проверили на настоящей игрушке? Добавьте её название в `TESTED` в
`tools/generate_supported_devices.py`. Затем откройте pull request.

Всем поможет, если вы отправите модель и в
[Buttplug](https://github.com/buttplugio/buttplug)
(`crates/buttplug_server_device_config/device-config/protocols/`); когда
она появится там, запись из overrides можно будет убрать.

## Переводы

1. Скопируйте `custom_components/lovense_wevibe/translations/en.json` в
   `<язык>.json` (например, `de.json`) и переведите значения. `{Подстановки}`
   оставьте как есть — тест проверяет каждый ключ и каждую подстановку.
2. Pattern Studio: добавьте блок для своего языка в `STRINGS` в
   `custom_components/lovense_wevibe/frontend/studio-strings.js`
   (недостающие строки берутся из английского).
3. Названия встроенных паттернов — в разделе `selector` того же JSON.

## Разработка

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest
```

- Тесты идут на настоящем Home Assistant с имитацией Bluetooth-радио
  (`FakeRadio`, `FakeClient` в `tests/conftest.py`) — железо не нужно.
  Сквозному тесту музыки нужен `ffmpeg` в PATH, без него тест пропускается.
- Pattern Studio — обычные JavaScript-модули, без сборки. Правьте
  `frontend/*.js` и обновляйте страницу (в адресе хэш содержимого, кэш
  обновится сам). `node --check frontend/*.js` ловит синтаксические ошибки.
- Чтобы попробовать изменения в настоящем Home Assistant, скопируйте
  `custom_components/lovense_wevibe` в его `config/custom_components/` и
  перезапустите.
- CI на каждый push гоняет ruff, тесты, hassfest и проверку HACS.

## Архитектура

```
custom_components/lovense_wevibe/
├── lovense/, wevibe/   протоколы брендов: чистая логика, без импорта HA (порт Buttplug)
├── protocols.py        общий интерфейс ButtplugProtocol и Request (команда + проверка ответа)
├── device_configs.py   таблицы моделей, генерируются из Buttplug — не править
├── device_overrides.py модели, добавленные или исправленные в этом проекте
├── catalog.py          распознавание бренда по рекламе, описания моделей, фабрика протоколов
├── connection.py       одна GATT-сессия: характеристики, уведомления, запись, запросы
├── toy.py              жизненный цикл игрушки: подключения, идентификация, выходы
├── pattern_model.py    формат паттерна v2: дорожки ключевых точек (чистая логика)
├── pattern_codec.py    импорт/экспорт: funscript, Lovense, CSV, коды обмена; генераторы
├── library.py          общая библиотека паттернов (.storage + встроенные + набор)
├── pattern_pack.py     набор паттернов: 100 рецептов, сессии сочиняются при первом запуске
│                       (после правок: python tools/generate_pack_previews.py)
├── channels.py         дорожки паттерна → выходы игрушки (адаптация, чистая логика)
├── music.py            музыка: ffmpeg → басы/середина/верха → дорожки (анализатор — чистая логика)
├── studio_lock.py      PIN студии (хэш с солью в .storage)
├── user_data.py        избранное и плейлисты каждого пользователя Home Assistant
├── pattern_player.py   воспроизведение: тик 100 мс, интенсивность/темп/плавность, очередь, live, музыка, «следовать», группы
├── websocket.py        WebSocket-команды библиотеки и Pattern Studio
├── panel.py            регистрация панели Pattern Studio и раздача frontend/
├── frontend/           панель, обычные веб-компоненты (без сборки):
│   ├── pattern-studio.js   оболочка: игрушка, статус, режимы; редактор (один график), проверка, импорт, обмен
│   ├── studio-control.js   режимы «Просто» и «Паттерны» (через сущности игрушки)
│   ├── studio-select.js    выпадающие списки в стиле студии (без системного <select>)
│   ├── studio-lock.js      экран блокировки PIN (PIN хранит studio_lock.py)
│   ├── studio-picker.js    стартовая страница «Создать»: плитки и библиотека карточками
│   ├── studio-theme.js     цвета, вибро-отклик, спокойный режим (в браузере); миниатюры
│   ├── lovense-toy-card.js карточка для дашборда (на основе studio-control.js)
│   ├── studio-model.js     математика паттерна (как pattern_model.py, для браузера)
│   ├── studio-strings.js   строки RU/EN
│   ├── studio-dialogs.js   свои диалоги вместо confirm/alert
│   ├── studio-recorder.js  запись в реальном времени, колонка на канал
│   └── studio-audio.js     аудио → паттерн (грузится по требованию)
├── server.py           Buttplug v4 сервер (отдельный порт, по желанию)
└── файлы платформ      сущности — «окна» в состояние Toy и PatternPlayer
blueprints/automation/lovense_wevibe/   готовые автоматизации (тесты в tests/test_blueprints.py)
images/logo.svg                         исходник логотипа; tools/generate_icons.py рисует brand/
```

Ключевые правила ядра:

- **Запись создаётся без игрушки.** Модель определяется один раз при
  добавлении и хранится в записи; если позже игрушка ответит другой моделью,
  запись обновляется и перезагружается.
- **Всё, что привязано к соединению, — задача сессии**
  (`_start_session_task`) и отменяется при его потере. После обрыва выходы
  считаются выключенными, и ничего не возобновляется само.
- **Выходы идут через планировщик**: `async_set_level` (ползунки, действия)
  и `async_apply_output` (паттерны, Buttplug) складывают значения, а запись
  уходит не чаще `MIN_WRITE_INTERVAL`, последнее значение побеждает.
- **Запросы с ответом** (`Request`) сериализуются отдельно от записи и
  принимают только ответ нужного формата.
- **Паттерны не знают об игрушках.** Значения 0–1 масштабируются под
  диапазон и лимит игрушки только в плеере, после того как `channels.py`
  сопоставил дорожки выходам. Новый формат импорта — это функция в
  `pattern_codec.py`, возвращающая `Pattern`, плюс ветка в `parse()`.

## Новый бренд

1. Изучите Rust-реализацию в [Buttplug](https://github.com/buttplugio/buttplug):
   `crates/buttplug_server/src/device/protocol_impl/<brand>.rs` и
   `device-config/protocols/<brand>.yml`.
2. Создайте `custom_components/lovense_wevibe/<brand>/__init__.py` —
   наследник `ButtplugProtocol`: `service_candidates()`, `set_output()`,
   `stop_all()` и нужные хуки (`identify_request()`, `battery_request()`,
   `keepalive_request()`, `power_off_command()`, `initialize_commands()`,
   `write_ack_mode`).
3. Добавьте бренд в `SUPPORTED_BRANDS` в `tools/extract_device_configs.py`
   и перегенерируйте `device_configs.py` (скрипт читает исходники Buttplug).
4. Зарегистрируйте протокол и производителя в `catalog.py`, научите
   `detect_brand()` узнавать бренд и добавьте матчеры в `manifest.json`.
   Только характерные признаки: общие UUID (0xFFF0, Nordic UART) и общие
   имена отклоняет `test_manifest_matchers_match_catalog`.
5. Тесты: юнит-тесты протокола и профиль игрушки в `tests/conftest.py`
   (`ToyProfile` с GATT-сервисами бренда).

Чего пока не умеет слой соединения (нужно части брендов, например
Satisfyer): чтение GATT-характеристик для идентификации, запись в разные
характеристики, повтор последнего пакета как keepalive, идентификация по
manufacturer data.

## Выпуск релиза

1. Обновите [CHANGELOG.md](CHANGELOG.md).
2. Опубликуйте релиз на GitHub с тегом `vX.Y.Z` —
   [workflow релиза](.github/workflows/release.yml) проставит версию в
   манифест, соберёт `lovense_wevibe.zip` и приложит его
   (`zip_release: true`, `filename` в [hacs.json](hacs.json)).
