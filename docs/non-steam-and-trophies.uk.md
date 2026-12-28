# Ігри не зі Steam, емулятори та трофеї

[English](non-steam-and-trophies.md) · **Українська** · [Русский](non-steam-and-trophies.ru.md)

Continue? працює і з іграми, які ти сам додав у Steam. Він лише читає: ні збереження, ні емулятори не змінюються.

## Копія з Epic, GOG, Heroic або Lutris

Додай її у Steam як сторонню гру. Якщо це одна з [38 підтримуваних ігор](supported-games.uk.md), на її сторінці з’явиться та сама картка, що й у копії зі Steam. Гру Continue? впізнає за назвою ярлика, тому, якщо картки немає, назви ярлик так, як гра називається в крамниці Steam.

Картка показує збереження саме цієї копії:

- **На Windows** більшість ігор тримає збереження в одній теці, з якої б крамниці вони не були.
- **На Steam Deck і Linux** копія має власну теку Proton або Wine. Continue? знаходить її через Steam, параметри запуску (їх пише й NonSteamLaunchers), Heroic або Lutris і читає лише її. Прогрес копії зі Steam на цю сторінку не потрапить.
- **Celeste, Dead Cells, Inscryption і Slay the Spire** зберігаються поруч із самою грою. Вони знаходяться, коли ярлик запускає гру, Heroic або Lutris. Ярлик, який лише відкриває лаунчер Epic, не каже, де лежить гра.

## Емулятори

Ярлики з EmuDeck, Steam ROM Manager і зроблені вручну впізнаються без налаштування.

| Емулятор | Що показує картка |
|---|---|
| RPCS3, shadPS4, PPSSPP | Заголовок і опис, які гра записала у збереження, часто це розділ або місце; кількість збережень і дату |
| PCSX2, Dolphin, RetroArch | Кількість збережень і дату останнього |

Якщо твій емулятор не впізнався, відкрий налаштування цієї гри, натисни **Гра не зі Steam або емулятор**, обери емулятор і впиши код гри (TitleID). Для будь-якого іншого обери **Власний емулятор** і додай теку, де він тримає збереження.

## Трофеї

В ігор у RPCS3 та shadPS4 на сторінці є кнопка **Трофеї**. Вона відкриває весь список: платина, золото, срібло і бронза, отримані й ні. Приховані трофеї не видно, доки сам не попросиш їх показати. Новий трофей спливає просто у грі.

Перемикачі лежать у налаштуваннях у блоці **Трофеї в емуляторах та іграх не зі Steam** (на ПК — у розділі **Підключення**). **Сповіщення про трофеї під час гри** увімкнено одразу, звук вимкнено. Кнопка **Перевірити сповіщення** показує, який це має вигляд.

**RetroAchievements** вимкнено, доки сам не ввімкнеш. Потрібні ім’я користувача й ключ Web API з твого облікового запису на цьому сайті, а в налаштуваннях гри — її номер там (**RetroAchievements Game ID**). Твоє ім’я користувача й ключ зберігаються локально та надсилаються лише до RetroAchievements, коли ти ввімкнеш цю функцію. Якщо ввімкнеш зображення SteamGridDB, його ключ теж зберігається локально й надсилається лише до SteamGridDB.

## Для тих, хто робить порти й інструменти

У порту, мода чи лаунчера можуть бути власні трофеї. Поклади опис у `trophies/<appid>.json` у теці даних Continue?, а значки, якщо вони є, — у `trophies/<appid>/`:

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

Щоб відкрити трофей, додай у `trophies/<appid>.log` рядок `<id> <unix time>`. Те саме можна зробити з командного рядка:

```bash
python tools/create_trophy_pack.py init 2900000105 --title "Example Adventure" --data-dir /path/to/data
python tools/create_trophy_pack.py validate /path/to/data/trophies/2900000105.json
python tools/create_trophy_pack.py unlock 2900000105 1 --data-dir /path/to/data
```

Шлях до портативного емулятора зі збереженнями можна задати змінною середовища: `CONTINUE_EMU_RPCS3_DIR`, `CONTINUE_EMU_SHADPS4_DIR`, `CONTINUE_EMU_PPSSPP_DIR`, `CONTINUE_EMU_PCSX2_DIR`, `CONTINUE_EMU_DOLPHIN_DIR`, `CONTINUE_EMU_RETROARCH_DIR` або `CONTINUE_EMU_CUSTOM_DIR`. Для трофеїв є `CONTINUE_RPCS3_TROPHY_DIR` і `CONTINUE_SHADPS4_TROPHY_DIR`.

Вибір у налаштуваннях гри зберігається в `non_steam_links.json` у тій самій теці. Там ярлик також можна пов’язати з підтримуваною грою за її номером Steam, незалежно від назви ярлика:

```json
{"2900000001": {"reader_appid": 1091500}, "2900000105": {"emulator": "custom", "title_id": "A1B2C3D4E5F60001"}}
```

[Підтримувані ігри](supported-games.uk.md) · [Налаштування на ПК](pc-first-start.uk.md) · [Повідомити про проблему](alpha-testers.uk.md) · [README](../README.uk.md)
