# Игры не из Steam, эмуляторы и трофеи

[English](non-steam-and-trophies.md) · [Українська](non-steam-and-trophies.uk.md) · **Русский**

Continue? работает и с играми, которые ты сам добавил в Steam. Он только читает: ни сохранения, ни эмуляторы не меняются.

## Копия из Epic, GOG, Heroic или Lutris

Добавь её в Steam как стороннюю игру. Если это одна из [38 поддерживаемых игр](supported-games.ru.md), на её странице появится та же карточка, что и у копии из Steam. Игру Continue? узнаёт по названию ярлыка, поэтому, если карточки нет, назови ярлык так, как игра называется в магазине Steam.

Карточка показывает сохранение именно этой копии:

- **На Windows** большинство игр хранит сохранения в одной папке, из какого бы магазина они ни были.
- **На Steam Deck и Linux** у копии своя папка Proton или Wine. Continue? находит её через Steam, параметры запуска (их пишет и NonSteamLaunchers), Heroic или Lutris и читает только её. Прогресс копии из Steam на эту страницу не попадёт.
- **Celeste, Dead Cells, Inscryption и Slay the Spire** сохраняются рядом с самой игрой. Они находятся, когда ярлык запускает игру, Heroic или Lutris. Ярлык, который только открывает лаунчер Epic, не говорит, где лежит игра.

## Эмуляторы

Ярлыки из EmuDeck, Steam ROM Manager и сделанные вручную узнаются без настройки.

| Эмулятор | Что показывает карточка |
|---|---|
| RPCS3, shadPS4, PPSSPP | Заголовок и описание, которые игра записала в сохранение, часто это глава или место; число сохранений и дату |
| PCSX2, Dolphin, RetroArch | Число сохранений и дату последнего |

Если твой эмулятор не узнался, открой настройки этой игры, нажми **Игра не из Steam или эмулятор**, выбери эмулятор и впиши код игры (TitleID). Для любого другого выбери **Свой эмулятор** и добавь папку, где он хранит сохранения.

## Трофеи

У игр в RPCS3 и shadPS4 на странице есть кнопка **Трофеи**. Она открывает весь список: платина, золото, серебро и бронза, полученные и нет. Скрытые трофеи не видны, пока сам не попросишь их показать. Новый трофей всплывает прямо в игре.

Переключатели лежат в настройках в блоке **Трофеи в эмуляторах и играх не из Steam** (на ПК — в разделе **Подключения**). **Уведомления о трофеях во время игры** включены сразу, звук выключен. Кнопка **Проверить уведомление** показывает, как это выглядит.

**RetroAchievements** выключены, пока сам не включишь. Нужны имя пользователя и ключ Web API из твоего аккаунта на этом сайте, а в настройках игры — её номер там (**RetroAchievements Game ID**). Твоё имя пользователя и ключ хранятся локально и отправляются только в RetroAchievements, когда ты включишь эту функцию. Если включишь картинки SteamGridDB, его ключ тоже хранится локально и отправляется только в SteamGridDB.

## Для тех, кто делает порты и инструменты

У порта, мода или лаунчера могут быть свои трофеи. Положи описание в `trophies/<appid>.json` в папке данных Continue?, а значки, если они есть, — в `trophies/<appid>/`:

```json
{
  "title": {"en": "Example Adventure", "ru": "Пример приключения"},
  "items": [
    {"id": 0, "grade": "platinum", "hidden": false, "name": "Platinum", "desc": "Unlock every trophy"},
    {"id": 1, "grade": "bronze", "hidden": false, "name": "First Step", "desc": "Finish Chapter 1", "icon": "TROP001.PNG"},
    {"id": 2, "grade": "silver", "hidden": true, "name": "Secret Boss", "desc": "Defeat the hidden boss"}
  ]
}
```

Чтобы открыть трофей, добавь в `trophies/<appid>.log` строку `<id> <unix time>`. То же можно сделать из командной строки:

```bash
python tools/create_trophy_pack.py init 2900000105 --title "Example Adventure" --data-dir /path/to/data
python tools/create_trophy_pack.py validate /path/to/data/trophies/2900000105.json
python tools/create_trophy_pack.py unlock 2900000105 1 --data-dir /path/to/data
```

Путь к переносному эмулятору с сохранениями можно задать переменной окружения: `CONTINUE_EMU_RPCS3_DIR`, `CONTINUE_EMU_SHADPS4_DIR`, `CONTINUE_EMU_PPSSPP_DIR`, `CONTINUE_EMU_PCSX2_DIR`, `CONTINUE_EMU_DOLPHIN_DIR`, `CONTINUE_EMU_RETROARCH_DIR` или `CONTINUE_EMU_CUSTOM_DIR`. Для трофеев есть `CONTINUE_RPCS3_TROPHY_DIR` и `CONTINUE_SHADPS4_TROPHY_DIR`.

Выбор в настройках игры хранится в `non_steam_links.json` в той же папке. Там ярлык можно связать с поддерживаемой игрой по её номеру Steam, независимо от названия ярлыка:

```json
{"2900000001": {"reader_appid": 1091500}, "2900000105": {"emulator": "custom", "title_id": "A1B2C3D4E5F60001"}}
```

[Поддерживаемые игры](supported-games.ru.md) · [Настройки на ПК](pc-first-start.ru.md) · [Сообщить о проблеме](alpha-testers.ru.md) · [README](../README.ru.md)
