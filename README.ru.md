<p align="center">
  <img src="custom_components/lovense_wevibe/brand/icon@2x.png" alt="Lovense & We-Vibe для Home Assistant" width="120">
</p>

<h1 align="center">Lovense & We-Vibe для Home Assistant</h1>

<p align="center">
  <b>Игрушки в вашем умном доме — локально, приватно, без приложения и облака.</b><br>
  Управление секс-игрушками по Bluetooth: паттерны, студия паттернов, музыка и автоматизации.
</p>

<p align="center">
  <a href="https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/releases"><img alt="Релиз" src="https://img.shields.io/github/v/release/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration?style=flat-square"></a>
  <a href="https://hacs.xyz"><img alt="HACS custom repository" src="https://img.shields.io/badge/HACS-custom-41BDF5?style=flat-square"></a>
  <img alt="Home Assistant 2026.10+" src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?style=flat-square">
  <a href="https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/actions/workflows/tests.yml"><img alt="Тесты" src="https://img.shields.io/github/actions/workflow/status/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/tests.yml?style=flat-square&label=tests"></a>
  <a href="LICENSE"><img alt="Лицензия: BSD-3-Clause" src="https://img.shields.io/badge/license-BSD--3--Clause-blue?style=flat-square"></a>
</p>

<p align="center">
  <a href="README.md">English</a> · Русский · <a href="SUPPORTED_DEVICES.md">Поддерживаемые устройства</a> · <a href="docs/advanced.ru.md">Подробное руководство</a>
</p>

> 🔞 **Только для взрослых.** Проект посвящён секс-игрушкам. Он не связан с
> Lovense (Hytto Ltd.) и We-Vibe (WOW Tech Group) и управляет устройствами,
> которые принадлежат вам.

Игрушки Lovense и We-Vibe работают по Bluetooth Low Energy — тому же радио,
которым Home Assistant уже опрашивает термометры и датчики растений.
Интеграция подключается к ним напрямую — через Bluetooth-адаптер Home
Assistant или **Bluetooth-прокси на ESPHome** в любой комнате, — и игрушка
становится обычным устройством: ползунки, медиаплеер, датчик батареи,
автоматизации. Без Lovense Remote, без аккаунта, ничего не покидает вашу сеть.

## ✨ Что умеет

- 🔍 **Находит игрушки сама** — включите игрушку, и Home Assistant предложит
  её добавить; модель и прошивка определяются автоматически.
- 🎚️ **Прямое управление** — вибрация, вращение, воздух (сжатие), толчки и
  позиция строкера, у каждого — свой ползунок.
- 📚 **Библиотека паттернов на все игрушки** — 4 генерируемых, набор из 100
  сессий по 8–20 минут, задействующих все движения игрушки, и ваши
  собственные. Любой паттерн играет на любой игрушке.
- 🎨 **Pattern Studio** — панель в боковом меню с тремя режимами: простые
  ползунки, плеер с библиотекой и редактор, где паттерны рисуют и
  записывают, с проверкой прямо на игрушке. Удобна и на телефоне, на весь
  экран.
- 🔗 **Обмен паттернами текстом** — паттерн умещается в один короткий код,
  который можно отправить в любом мессенджере; вставили — и он открылся.
  Без облака и аккаунтов.
- 🎵 **Музыка** — игрушка играет вместе с любым звуком: Music Assistant,
  интернет-радио, ваши файлы. Басы, ритм и мелодия управляют разными
  движениями.
- 🧩 **Паттерны подстраиваются под игрушку** — паттерн для вращающейся Nora
  сыграет и на Max с воздушной помпой, и на простом Lush, используя всё, что
  у игрушки есть.
- 📥 **Импорт откуда угодно** — funscript, паттерны Lovense, CSV, коды
  обмена; свои паттерны можно экспортировать и делиться ими.
- 🤖 **Автоматизации и blueprints** — запуск, остановка и таймеры; восемь
  готовых blueprints импортируются в один клик: будильник, напоминание о
  заряде, голосовые команды и другие.
- 🎙️ **Голосовые команды** — «вибрация на 40 процентов», «сильнее»,
  «выключи игрушку через 20 минут» через Assist; полностью локально, если
  ваш голосовой конвейер локальный.
- ⏱️ **Таймер сна и PIN** — всё плавно затихает к выбранному времени; PIN
  закрывает студию на общем планшете.
- 💞 **Вместе** — игрушки объединяются в группу, как колонки: один паттерн
  или песня, все в такт, у каждой своя сила.
- 📈 **Следовать за чем угодно** — датчик пульса, ползунок или яркость
  лампы управляют игрушкой вживую.
- 🛑 **Экстренная остановка** — одно действие, кнопка или blueprint сразу
  останавливают все игрушки, паттерны, музыку и игры.
- 🎮 **Игры и синхронизация с видео** — встроенный Buttplug-сервер (по
  желанию): программы для Intiface работают с игрушками, подключёнными к HA.
- 🛡️ **Безопасность** — максимальный уровень для каждой игрушки, которому
  подчиняется всё; таймеры автостопа; после обрыва связи ничего не
  включается само.
- 📡 **Покрытие на весь дом** — сколько угодно игрушек и прокси; Home
  Assistant сам выбирает лучший путь.
- 🌍 **Русский и английский**, оформление в стиле темы Home Assistant.

<p align="center">
  <img src="images/studio-player-ru.png" alt="Pattern Studio, режим «Паттерны»: плеер с библиотекой" width="900">
</p>

## 🚀 Быстрый старт

**Что нужно**

- Home Assistant **2026.10** или новее.
- Bluetooth, который видит Home Assistant: встроенный адаптер, USB-свисток
  или (лучше всего) [Bluetooth-прокси на ESPHome](https://esphome.io/components/bluetooth_proxy.html)
  рядом с местом использования. Прокси должен разрешать подключения
  (`bluetooth_proxy: active: true`).
- [Поддерживаемая игрушка](SUPPORTED_DEVICES.md) — 59 моделей Lovense и
  We-Vibe.

**Установка**

[![Открыть в HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=FLab-Projects&repository=Lovense-WeVibe-Home-Assistant-integration&category=integration)

1. Откройте HACS (в Home Assistant 2026.11+: *Настройки → Marketplace*) и
   добавьте этот репозиторий как пользовательский, тип **Integration** — или
   нажмите кнопку выше.
2. Установите **Lovense & WeVibe** и перезапустите Home Assistant.

<details>
<summary>Ручная установка</summary>

Скачайте `lovense_wevibe.zip` из
[последнего релиза](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/releases/latest),
распакуйте в `config/custom_components/lovense_wevibe/` и перезапустите Home
Assistant.

</details>

**Добавление игрушки**

1. Закройте Lovense Remote / We-Vibe на телефоне — игрушка общается только с
   одним приложением за раз.
2. Включите игрушку. В течение минуты в *Настройки → Устройства и службы*
   она появится как **Обнаружено** — нажмите *Добавить*.
3. Всё. На странице устройства есть всё управление, а в боковом меню
   появится **Pattern Studio**.

[![Добавить интеграцию](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lovense_wevibe)

Игрушку можно выключать: её сущности подождут и оживут, как только она
снова включится.

### Что появится в Home Assistant

Каждая игрушка — обычное устройство Home Assistant. **Управление**: ползунок
на каждое движение, выбор паттерна и плеер с интенсивностью, темпом и
плавностью, кнопки стопа и выключения. **Настройки**: адаптация паттернов,
какие выходы участвуют, задержка музыки и начальный уровень. А ещё
**батарея** и **состояние подключения**:

<table>
  <tr>
    <td valign="top" width="50%"><img src="images/device-controls.png" alt="Управление: уровень воздуха, паттерн, интенсивность, плеер, последовательность, плавность, темп, выключение, сохранить паттерн, стоп, вибрация" width="100%"></td>
    <td valign="top" width="50%">
      <img src="images/device-configuration.png" alt="Настройки: адаптация паттернов, воздух в паттернах, задержка музыки, начальный уровень, вибрация в паттернах" width="100%"><br>
      <img src="images/device-sensors.png" alt="Датчики: батарея" width="100%"><br>
      <img src="images/device-diagnostic.png" alt="Диагностика: подключение" width="100%">
    </td>
  </tr>
</table>

## 🎛️ Как пользоваться

### На дашборде

У интеграции есть своя карточка — экран **«Просто»** или **«Паттерны»**
из студии для одной игрушки, с подключением, зарядом и кнопкой стопа.
Добавьте её из списка карточек (*Lovense & WeVibe toy*) или в YAML:

```yaml
type: custom:lovense-toy-card
device_id: ID_УСТРОЙСТВА_ИГРУШКИ   # необязательно: иначе первая игрушка
mode: simple                       # или: patterns
```

<p align="center">
  <img src="images/card-ru.png" alt="Карточка игрушки в режимах «Просто» и «Паттерны»" width="760">
</p>

Больше нравятся стандартные карточки? У каждой игрушки есть медиаплеер
**«Паттерны»**, список **«Паттерн»**, ползунки и датчик батареи (ID
сущностей зависят от имени игрушки и языка — выберите их в редакторе
карточки):

```yaml
type: vertical-stack
cards:
  - type: media-control
    entity: media_player.lovense_nora_patterns
  - type: entities
    entities:
      - select.lovense_nora_pattern
      - number.lovense_nora_pattern_intensity
      - number.lovense_nora_pattern_tempo
      - number.lovense_nora_vibration
      - number.lovense_nora_rotation
      - sensor.lovense_nora_battery
      - button.lovense_nora_stop
```

Медиаплеер работает как обычно: play, пауза, следующий/предыдущий паттерн,
перемешивание, повтор, а **громкость = общая мощность**.

### Паттерны

Выберите паттерн в списке **«Паттерн»**, в *Обзоре медиа* плеера или
действием `lovense_wevibe.play_pattern`. Три ползунка меняют его на ходу:

- **«Интенсивность паттерна»** — насколько сильно;
- **«Темп паттерна»** — насколько быстро (25–400 %);
- **«Плавность паттерна»** — смягчает резкие скачки.

Малые значения не проваливаются в «ничего»: любой выход начинается с
**«Начального уровня»** (настройки устройства, по умолчанию 15 %) —
увеличьте его, если мягкие настройки не ощущаются. Почему и как —
[насколько сильно — сильно](docs/advanced.ru.md#насколько-сильно--сильно).

Свои паттерны появляются из Pattern Studio, импорта или просто так: введите
уровни в **«Последовательность паттерна»** (`5,10,15,10`) и нажмите
**«Сохранить паттерн»**.

### Pattern Studio

Панель в боковом меню, доступна всем пользователям. Наверху — выбор
игрушки, рядом её подключение и заряд, кнопка полноэкранного режима и
красная **«Стоп всё»**. Управление подстраивается под игрушку: у Nora —
вибрация и вращение, у Max — вибрация и воздух, у Lapis — три мотора.
Три режима:

**«Просто»** — по карточке на канал: ползунок силы, переключатель
«вкл/выкл» и *Выкл / Мягко / Средне / Сильно* сразу для всех. Шар «дышит»
вместе с самым сильным каналом.

**«Паттерны»** — плеер: что играет, его кривая и прогресс, назад /
пауза / вперёд, перемешивание и повтор, интенсивность, темп, плавность и
громкость. **«Каналы»** выбирают, какие движения играют паттерны и
насколько сильно (например, вибрация 100 %, воздух 60 %). Ниже — вся
библиотека с поиском и папками: нажатие запускает паттерн, карандаш
открывает его в редакторе.

**Таймер сна** (под плеером и в режиме «Просто») останавливает всё, что
играет игрушка, через 15 минут — 2 часа: паттерны и музыка затихают за
несколько секунд, а не обрываются. Если тем временем подвинуть ползунок,
таймер не сбрасывается.

<p align="center">
  <img src="images/studio-simple-ru.png" alt="Режим «Просто»: карточка на каждый канал" width="900">
</p>

**«Создать»** — редактор и запись:

- **Все дорожки на одном графике** — дорожки паттерна лежат на одной сетке,
  каждая своим цветом. Яркая — та, что редактируется; нажмите на другую
  кривую (или её значок), чтобы вывести её вперёд. *«Добавить дорожку»*
  предлагает все движения и отмечает те, которых у выбранной игрушки нет.
- **«Точки»** или **«Рисовать»** — кликом добавляйте точки, перетаскивайте
  их или просто нарисуйте кривую пальцем или мышью.
- **«Запись»** — по колонке на каждый канал игрушки: ведите пальцем вверх и
  вниз по колонке — это сила канала, и игрушка сразу её повторяет.
  Несколькими пальцами — несколько каналов сразу; каждый становится своей
  дорожкой. Запись идёт сколько угодно (до 2 часов).
- **«Проверить»** на любой игрушке, с бегущим курсором; правки доходят до
  игрушки без перезапуска.
- **«Длина»** в секундах, с растягиванием по желанию.
- **«Импорт»** — перетащите файл на панель или вставьте код; **«Из аудио»**
  превращает громкость песни в паттерн прямо в браузере.

<p align="center">
  <img src="images/studio-editor-ru.png" alt="Режим «Создать»: три мотора Lapis на одном графике" width="900">
</p>
<p align="center">
  <img src="images/studio-recorder-ru.png" alt="Запись: по колонке на канал" width="800">
</p>

**На телефоне** режимы переезжают в панель внизу, элементы становятся
крупнее под пальцы, а кнопка полноэкранного режима прячет браузер — как в
музыкальном приложении.

<p align="center">
  <img src="images/studio-mobile-ru.png" alt="Pattern Studio на телефоне: «Просто», «Паттерны» и запись" width="900">
</p>

**PIN** — для планшета, которым пользуется вся семья. Администратор задаёт
PIN из 4–8 цифр замком в шапке; дальше студия спрашивает его при открытии
и после нескольких минут без касаний, как телефон. **«Стоп всё»** работает
и на экране блокировки. Это шторка, а не сейф: кто может пользоваться Home
Assistant, доберётся до сущностей игрушки и карточки на дашборде, поэтому
для настоящих ограничений используйте пользователей и дашборды самого Home
Assistant.

<p align="center">
  <img src="images/studio-lock-ru.png" alt="Экран блокировки с PIN" width="700">
</p>

### Обмен паттернами 🔗

Паттерн — это несколько кривых, он маленький, поэтому целиком помещается в
текст.

1. Откройте его в **«Создать»** и нажмите **«Поделиться»**.
2. **«Скопировать»** код обмена (он начинается с `LWP1:`) и отправьте в
   любом мессенджере, письме или заметке.
3. Получатель открывает Pattern Studio и нажимает **Ctrl+V** (или вставляет
   код в **«Импорт»**). Паттерн открывается в редакторе, **«Сохранить»**
   кладёт его в библиотеку.

Что внутри: JSON паттерна (название, дорожки, ключевые точки), сжатый zlib
и записанный в base64 (вариант для ссылок) после `LWP1:`. Ничего никуда не
загружается — ни сервера, ни аккаунта, ни ссылки, которая протухнет; код
*и есть* паттерн. Он играет на любой игрушке, подстраиваясь под её
движения. Код работает и прямо в автоматизациях:
`lovense_wevibe.play_pattern` с `pattern: "LWP1:…"`.

В том же окне можно скачать **JSON** (то же самое в читаемом виде) или
**funscript** (для плееров и других приложений), а также увидеть паттерн
текстом **Lovense Pattern** (`V:1;F:v,r;S:100#…`) для программ, которые
читают этот формат.

### Музыка 🎵

Плеер **«Паттерны»** принимает и звук — не чтобы его играть, а чтобы его
чувствовать. Басы и ритм управляют вибрацией и толчками, мелодия —
вращением, общая громкость — воздушной помпой.

- **С Music Assistant**: в MA откройте *Настройки → Провайдеры плееров →
  Добавить → Home Assistant media players* и отметьте плеер «Паттерны»
  игрушки. Теперь игрушка — плеер в MA: ваша очередь, радио и стриминговые
  сервисы. Объедините игрушку и колонки в *Universal group*, чтобы слышать и
  чувствовать одновременно.
- **Без MA**: *Обзор медиа → Медиа* в плеере игрушки или
  `media_player.play_media` со ссылкой на поток.
- **Не совпадает с колонками?** Колонки придерживают звук в буфере;
  увеличивайте у игрушки **«Задержку музыки»** (страница устройства →
  настройки), пока доли не совпадут — начните примерно с 500 мс.

### Вместе 💞

Объединяйте игрушки в группу, как колонки: кнопка группировки в окне плеера
**«Паттерны»** игрушки или `media_player.join`. Первая игрушка ведёт — её паттерн,
музыка или режим «следовать» играют на всех игрушках группы одновременно,
у каждой — своими движениями, интенсивностью и максимальным уровнем. Пауза
или стоп на любой игрушке группы действуют на всю группу; игрушка, выведенная
из группы (`media_player.unjoin`), выключается.

### Следовать за чем угодно 📈

`lovense_wevibe.follow` отдаёт управление игрушкой другой сущности: датчику
пульса, ползунку на дашборде (числовой помощник), уровню шума, яркости
лампы. Диапазон берётся у самой сущности (или задайте `min` / `max`), а
интенсивность и максимальный уровень игрушки действуют как обычно:

```yaml
action: lovense_wevibe.follow
data:
  device_id: ID_ВАШЕЙ_ИГРУШКИ
  entity_id: input_number.toy_power
```

### Экстренная остановка 🛑

`lovense_wevibe.stop_all` останавливает **все** игрушки сразу — паттерны,
музыку, группы, режим «следовать» — и отключает игровых клиентов. Это же
красная кнопка **«Стоп всё»** в Pattern Studio, а blueprint *«Экстренная
остановка»* вешает её на любую кнопку, пульт или датчик двери. Для дашборда:

```yaml
type: button
name: Остановить все игрушки
icon: mdi:stop-circle
tap_action:
  action: perform-action
  perform_action: lovense_wevibe.stop_all
```

### Blueprints

Готовые автоматизации — нажмите *Import* и заполните форму:

| Blueprint | Что делает | |
|---|---|---|
| **Сигнал по событию** | Несколько коротких импульсов, когда звонят в дверь, приходит сообщение, кончается таймер | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fbuzz_on_event.yaml) |
| **Сеанс по расписанию** | Паттерн в заданное время по выбранным дням, останавливается сам | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Ftimed_session.yaml) |
| **Следовать за датчиком, пока включён переключатель** | Пульс, шум, ползунок на дашборде управляют игрушкой вживую | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Ffollow_while_on.yaml) |
| **Играть вместе с медиаплеером** | Паттерн, пока играет ТВ, стоп на паузе | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fplay_with_media.yaml) |
| **Экстренная остановка** | Любая кнопка, пульт, дверь или человек сразу останавливают все игрушки | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Femergency_stop.yaml) |
| **Будильник** | Паттерн начинается едва ощутимо до времени будильника, к нему выходит на полную силу, затем останавливается сам | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fwake_up_alarm.yaml) |
| **Заряд на исходе** | Напоминание зарядить — уведомление в Home Assistant или на телефон | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Flow_battery.yaml) |
| **Голосовые команды** | Управление игрушкой через Assist (см. ниже) | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fvoice_commands.yaml) |

### Голосовые команды 🎙️

Blueprint *Voice commands* учит Assist нескольким фразам для одной
игрушки, по-русски и по-английски. Всё работает на вашем Home Assistant:
с локальным голосовым конвейером (Whisper + Piper или просто текст в окне
Assist) ничего не уходит из дома.

| Скажите | Что будет |
|---|---|
| *вибрация на 40 процентов* | Вибрация 40 % (0 — стоп), с автоматической остановкой |
| *включи паттерн Океан 03* | Паттерн по названию |
| *сильнее* / *слабее* | Общая мощность ± 15 % |
| *следующий паттерн*, *поставь игрушку на паузу*, *продолжи* | Плеер |
| *выключи игрушку* | Стоп |
| *выключи игрушку через 20 минут* | Таймер сна |

Все списки фраз меняются в форме blueprint — добавляйте свои слова,
`[необязательные]` части и варианты `(а|б)`.

### Свои автоматизации

Несколько идей — через визуальный редактор или YAML:

```yaml
# Короткий сигнал, когда звонят в дверь
triggers:
  - trigger: state
    entity_id: binary_sensor.doorbell
    to: "on"
actions:
  - action: lovense_wevibe.vibrate_for
    data:
      device_id: ID_ВАШЕЙ_ИГРУШКИ
      level: 8
      minutes: 0.1
```

```yaml
# 20 минут расслабления перед сном, потом остановка сама
triggers:
  - trigger: time
    at: "23:00:00"
actions:
  - action: lovense_wevibe.play_pattern
    data:
      device_id: ID_ВАШЕЙ_ИГРУШКИ
      pattern: generated:wave  # или название любого паттерна
      intensity: 40
      minutes: 20
```

```yaml
# Остановить всё, когда открылась входная дверь
triggers:
  - trigger: state
    entity_id: binary_sensor.front_door
    to: "on"
actions:
  - action: lovense_wevibe.stop_all
```

Все действия и параметры — в [подробном руководстве](docs/advanced.ru.md#действия).

### Игры и синхронизация с видео 🎮

Включите **Buttplug-сервер** (*Добавить интеграцию → Lovense & WeVibe →
Включить Buttplug-сервер*) и укажите в играх или плеерах скриптов,
поддерживающих Intiface, адрес `ws://<ip-home-assistant>:12345`. Сервер
работает на своём порту, по умолчанию только для локальной сети. Подробнее —
в [подробном руководстве](docs/advanced.ru.md#buttplug-сервер-игры-синхронизация-с-видео).

## 🔒 Приватность и безопасность

- **Всё локально.** Ни облака, ни аккаунта, ни телеметрии.
- **Максимальный уровень** для каждой игрушки (*Настроить* на странице
  устройства) ограничивает любые ползунки, паттерны, музыку и игры.
- **Таймеры останавливаются сами**, а после обрыва связи ничего не
  включается без вас.
- **Деликатность**: Home Assistant хранит историю всех изменений. Несколько
  строк в `configuration.yaml` уберут игрушки из истории и журнала, а также
  из голосовых ассистентов — см.
  [чек-лист приватности](docs/advanced.ru.md#чек-лист-приватности).

## ❓ Если что-то не так

<details>
<summary><b>Игрушка не находится</b></summary>

- Закройте Lovense Remote / We-Vibe и выключите Bluetooth на телефоне —
  подключённая игрушка перестаёт себя рекламировать.
- Выключите и включите игрушку; поднесите её ближе к адаптеру или прокси.
- Прокси на ESPHome нужен `bluetooth_proxy: active: true`; активное
  сканирование (`esp32_ble_tracker: scan_parameters: active: true`) тоже
  помогает.
- Всё равно нет? *Добавить интеграцию → Lovense & WeVibe → Добавить
  игрушку* показывает все поддерживаемые игрушки, которые слышит Home
  Assistant. Некоторые модели We-Vibe с общими Bluetooth-именами (Sync, Wish,
  Nova…) добавляются только так.

</details>

<details>
<summary><b>Подключается и отваливается</b></summary>

- Каждая подключённая игрушка занимает один слот подключения прокси (по
  умолчанию их 3); когда все заняты, появляется уведомление о проблеме.
- Расстояние и стены важны; самый стабильный вариант — прокси с Ethernet.
- При переходе в другую комнату связь держится на первом прокси, пока не
  оборвётся, потом за секунды переподключается через ближайший.

</details>

<details>
<summary><b>Игрушка только вибрирует / называется общим именем</b></summary>

Скорее всего, модель новая. Она работает как простой вибратор, а в журнале
указан код модели, который она сообщила.
[Создайте issue «New device»](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/issues/new?template=new_device.yml)
и приложите диагностику устройства — добавление модели обычно занимает
одну строку.

</details>

<details>
<summary><b>Music Assistant не видит игрушку</b></summary>

Сначала добавьте в MA провайдер-плагин *Home Assistant*, затем провайдер
плееров *Home Assistant media players* и отметьте в его настройках плеер
«Паттерны» игрушки.

</details>

<details>
<summary><b>Pattern Studio нет в боковом меню</b></summary>

Обновите страницу браузера после установки или обновления. Если панели всё
равно нет, проверьте, не скрыта ли она в настройках бокового меню вашего
профиля.

</details>

Сообщая об ошибке, приложите диагностику устройства (*страница устройства →
⋮ → Скачать диагностику*) — адреса в ней скрыты.

## 📱 Поддерживаемые устройства

**Lovense** — 36 моделей, среди них Lush, Hush, Nora, Max, Edge, Domi,
Ferri, Gush, Ridge, Gravity, Solace и Sex Machine. **We-Vibe** — 23 модели,
среди них Sync, Chorus, Nova, Melt, Moxie, Wand и Bond. Полный список с
возможностями каждой игрушки — в [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md).
Проверено на реальном железе: Lovense Nora и Max 2 — расскажите о своей!

## 🤝 Участие

Вашей игрушки нет в списке или она ведёт себя странно? Хотите перевести
интеграцию на свой язык или улучшить паттерны? Всё нужное — включая
пошаговое руководство **[«Добавьте свою игрушку»](CONTRIBUTING.ru.md#добавьте-свою-игрушку)** —
в [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md). Ошибки и идеи — в
[issues](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/issues).

## 📄 Лицензия и благодарности

BSD 3-Clause. Логика протоколов и таблицы устройств взяты из открытого
проекта [Buttplug](https://buttplug.io) (© Nonpolynomial Labs, LLC,
BSD 3-Clause) — см. [LICENSE](LICENSE) и [NOTICE](NOTICE). Lovense и We-Vibe —
товарные знаки их владельцев; это независимый проект сообщества.
