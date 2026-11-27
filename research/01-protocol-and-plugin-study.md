# ButtplugIO: протокол и архитектура плагинов — конспект изучения

Дата: 2026-11-20. Источники: скачанные репозитории `buttplug-master`, `docs.buttplug.io-master`,
`buttplug-py-master`, `buttplug-js-master`, `buttplug-csharp-master`, `buttplug-unity-master`.

## 1. Что такое Buttplug

Buttplug — открытый фреймворк для подключения интимных/тактильных устройств к приложениям.
Слоган из README ядра: «userland HID manager for things that may not specifically support formal HID»
(аналог VRPN/osculator). Поддерживает BLE, Serial, HID, сетевые устройства и симуляторы.

Брендинг:
- **Buttplug** = библиотеки/протокол (то, что встраивают разработчики).
- **Intiface** = пользовательские продукты (Intiface Central — GUI-сервер, Intiface Engine — headless-сервер).

## 2. Протокол (Buttplug Protocol, текущая версия spec v4)

Источник: `docs.buttplug.io-master/docs/spec/` (v3 заморожена в `versioned_docs/version-spec-v3/`).

### Модель
- **Клиент** — приложение (наш HA-компонент). Никогда не общается с железом напрямую.
- **Сервер** — управляет железом: сканирование, подключение, трансляция абстрактных команд
  в vendor-специфичные протоколы устройств.
- **Connector** — связка клиент-сервер: транспорт (WebSocket, in-process, stdio) + сериализация
  (JSON, CBOR...). `buttplug_core/src/connector/`.
- **Device** = набор **Features** (feature_index); каждый feature может иметь **Output**
  (Vibrate, Rotate, Oscillate, Constrict, Temperature, Led, Position, Spray...) и **Input**
  (Battery, Rssi, Button, Pressure, Depth, Position...).

### Сообщения
- JSON, обёртка — массив сообщений; поля в PascalCase, формат «как у serde-json» (см.
  `docs/spec/messages.md`).
- Поле `Id`: `0` — событие от сервера (ответа не ждёт); `1..2^32-1` — запрос клиента,
  сервер отвечает тем же Id. Порядок сообщений не гарантирован.
- Версия согласуется в handshake через `RequestServerInfo`/`ServerInfo`
  (ProtocolVersionMajor/Minor). Major — жёсткое требование, Minor — аддитивные различия.

### Жизненный цикл сессии (3 стадии)
1. **Identification**: подключение, `RequestServerInfo` → `ServerInfo`; если PingTimeout > 0 —
   клиент шлёт `Ping` примерно каждые PingTime/2.
2. **Enumeration**: `RequestDeviceList` → `DeviceList`; `StartScanning` → поток событий
   `DeviceList` (Id=0) по мере находок; `StopScanning`.
3. **Consummation**: `OutputCmd` (абстрактная команда на feature), `StopCmd` (остановить
   устройство/все), подписка на сенсорные потоки. При отключении клиента сервер сам
   останавливает устройства (fail-safe).

Схема полного обмена: `docs.buttplug.io-master/docs/spec/architecture.md` (mermaid-диаграмма).

## 3. Архитектура сервера и «плагины»

Раскладка крейтов (`buttplug-master/crates/`):

| Крейт | Роль |
|---|---|
| `buttplug_core` | сообщения протокола, ошибки, общие типы, connector |
| `buttplug_client` / `_in_process` | клиентская библиотека (Rust) |
| `buttplug_server` | сервер: менеджер устройств, 123 модуля протоколов |
| `buttplug_server_device_config` | база описаний устройств (YAML → JSON) |
| `buttplug_server_hwmgr_*` | хардварные менеджеры по шинам |
| `buttplug_transport_websocket_tungstenite` | WebSocket-транспорт |
| `intiface_engine` | headless-сервер (CLI), REST, mDNS, ретранслятор |

### Расширяемые точки («плагины» в терминах Buttplug)

1. **Hardware Manager** — открытие/подключение устройств на одной шине. Трейт
   `HardwareCommunicationManager` (`buttplug_server/src/device/hardware/communication.rs`).
   Готовые: `btleplug` (BLE, основной), `serial`, `hid`, `websocket` (форвардеры устройств,
   порт 54817), `lovense_dongle`/`lovense_connect` (deprecated), `sdl_gamepad`, `webbluetooth`,
   `simulated` (в ядре сервера).
2. **Protocol (ProtocolHandler)** — vendor-протокол устройства поверх абстрактного
   `Hardware`. ~123 модуля в `buttplug_server/src/device/protocol_impl/` (lovense/ — каталог с
   разбивкой по типам актуаторов, thehandy/, wevibe*.rs и т.д.). Трейт:
   `buttplug_server/src/device/protocol.rs` (`ButtplugProtocol` в терминологии AGENTS.md).
3. **Device Definition (конфиг устройства)** — статическое описание модели: имя, features,
   диапазоны значений, **specifiers** (как найти устройство: BLE service UUID,
   manufacturer data, HID VID/PID, паттерны serial). YAML в
   `buttplug_server_device_config/device-config/protocols/*.yml` (wevibe.yml, jejoue.yml,
   tcode-v03.yml...), компилируются в `buttplug-device-config-v5.json`
   (JSON-schema v5 рядом). Сами конфиги НЕ содержат логику протокола — только идентификацию
   и описание возможностей.
4. **Connector** — транспорт+сериализация между клиентом и сервером.

### Жизненный цикл устройства на сервере
`Scanning → Identification → Connection → Configuration → Operation`, где идентификация и
сопоставление протокола — один шаг: протокол выбирается ПО specifiers находки
(AGENTS.md: «a device is identified *via* its protocol's specifiers»).

### Прочие механики (пригодятся)
- **Simulated devices** — виртуальные устройства (5 архетипов в `simulated.yml`): полный
  жизненный цикл без железа. Идеально для тестов нашей интеграции.
- **Output Observation** — опциональный broadcast каждой команды (device_index,
  feature_index, output_type, value); включается флагом `emit_output_observations`.
- **Keepalive-стратегии протоколов** (`ProtocolKeepaliveStrategy`): повтор пакета/ping —
  важно для BLE-устройств, которые засыпают.

## 4. Клиентские библиотеки

- `buttplug-py` — Python (async): `pip install buttplug`. `ButtplugClient.connect(ws://...)`,
  `start_scanning()`, `device.run_output(DeviceOutputCommand(OutputType.VIBRATE, 0.5))`,
  колбэки на события устройств. Поддерживает spec v4. → наш выбор для HA-компонента.
- `buttplug-js` (TS), `buttplug-csharp`, `buttplug-unity`.

## 5. Home Assistant: существующее и про Bluetooth Proxy

### Существующая интеграция
[DevelopmentalOctopus/ha-buttplug](https://github.com/DevelopmentalOctopus/ha-buttplug) — HACS
custom component: подключается через WebSocket к УЖЕ запущенному Buttplug-серверу
(Intiface Desktop/Central), создаёт сущности для устройств. Сервер в комплекте не идёт,
Bluetooth Proxy не использует. Известные проблемы: нет автовосстановления соединения,
нет обработки одинаковых имён и т.п.

### Bluetooth Proxy (ESPHome) — факты
- ESPHome `bluetooth_proxy` поддерживает **active GATT-соединения** на ESP32 и RP2040/RP2350
  (на ESP32 включено по умолчанию). Источник:
  [esphome.io/components/bluetooth_proxy](https://esphome.io/components/bluetooth_proxy/).
- HA отдаёт GATT интеграциям **только in-process** (bleak поверх `bluetooth`-интеграции,
  `async_ble_device_from_address` + `BleakClient`). Через прокси это работает — так работают
  SwitchBot, замки Yale и др.
- WebSocket API HA НЕ умеет raw GATT: только `bluetooth/subscribe_advertisements`,
  `subscribe_connection_allocations`, `subscribe_scanner_details`
  (см. `homeassistant/components/bluetooth/websocket_api.py`).
- `intiface_engine` общается с BLE через крейт `btleplug` → локальный стек BlueZ/ОС. Устройства,
  «прикрученные» через ESPHome-прокси к HA, для движка НЕ видны (движок ничего не знает об
  API bluetooth-интеграции HA).

### Вывод по Bluetooth Proxy
Прямая связка «Intiface Engine + ESPHome Proxy» **невозможна**. Заработает в двух вариантах:
1. **Нативный GATT в компоненте**: наш компонент сам держит GATT-соединения через
   `bluetooth`-интеграцию HA (прокси подхватывает), а логику протоколов устройств
   реализуем в Python (порт из `protocol_impl/*.rs`). Долгий, но честный путь; начать можно
   с подмножества брендов (Lovense, WeVibe).
2. **ESP32 как device-forwarder**: прошивка ESP32 сама подключается к игрушкам и
   регистрирует их в Intiface Engine через websocket hwmgr (порт 54817). Это отдельное
   железное решение, не «прокси» в смысле ESPHome.

## 6. Варианты архитектуры нашей интеграции

- **A. Addon + компонент (классика).** `intiface_engine` в Docker-аддоне HA с собственным
  BT-адаптером (dongle); компонент на `buttplug-py` через WebSocket. Плюс: вся база из
  150+ вендоров бесплатно, минимум своего кода. Минус: нужен выделенный BT-адаптер, прокси
  не участвует.
- **B. Python-сервер в компоненте (прокси-friendly).** Компонент делает GATT через HA
  Bluetooth (работает с прокси), реализует протоколы в Python. Плюс: прокси, никакого
  второго адаптера. Минус: большой объём, стартуем с подмножества устройств.
- **C. Гибрид.** Попытаться скормить GATT-мост из HA в intiface_engine через websocket hwmgr
  — маловероятно: hwmgr принимает «бутальные» устройства, а не сырой GATT. Не рекомендуется.
- **D. ESP32 device server** (см. выше) — если хочется железную часть (папка PlatformIO
  намекает).

Рекомендация для первой итерации: **A** (быстрый результат, вся база устройств),
затем по желанию развивать B/D.

## 7. Полезные указатели по репозиториям

- Спека: `docs.buttplug.io-master/docs/spec/*.md` (architecture, messages, identification,
  device_discovery, device_information, input, output, status, stop, deprecated, changelog).
- Дев-гайд: `docs.buttplug.io-master/docs/dev-guide/architecture/*.md`, cookbook, appendices.
- STPIHKAL (доки vendor-протоколов): `docs.buttplug.io-master/stpihkal/` + `data/`.
- Конфиги устройств: `buttplug-master/crates/buttplug_server_device_config/device-config/`.
- Протоколы: `buttplug-master/crates/buttplug_server/src/device/protocol_impl/`.
- Трейты: `.../device/protocol.rs`, `.../device/hardware/communication.rs`.
- Python-клиент: `buttplug-py-master/examples/` (готовые примеры).
- Руководства для агентов: `buttplug-master/AGENTS.md`, `buttplug-master/CONTEXT.md`,
  `docs.buttplug.io-master/CLAUDE.md`.
