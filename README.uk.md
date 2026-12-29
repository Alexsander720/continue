<div align="center">

<img src="docs/img/banner-uk.jpg" alt="Continue? Твої ігри пам'ятають, де ти зупинився. Сторінка Cyberpunk 2077 на Steam Deck" width="100%">

[English](README.md) · **Українська** · [Русский](README.ru.md)

</div>

Continue? показує, де ти зупинився у грі, просто на її сторінці в Steam: розділ, місце й поточну ціль із твого ж збереження. Позаду грає трейлер або твій власний записаний геймплей.

Працює на **Steam Deck** як плагін Decky, а на **Windows** і в Big Picture, і у звичайному вікні Steam. Безкоштовно, з відкритим кодом, публічна альфа.

[Встановити](#install) · [Підтримувані ігри](docs/supported-games.uk.md) · [Питання](#faq) · [Приклади в браузері](https://alexsander720.github.io/continue/)

<div align="center">

<img src="docs/img/hero-live-steam.webp" alt="Шість сторінок ігор у Steam Big Picture з Continue?: SILENT HILL 2, God of War Ragnarök, Clair Obscur: Expedition 33, Marvel's Spider-Man 2, Hollow Knight і Until Dawn" width="100%">

<sub>Записано у Steam Big Picture на Windows зі справжніми збереженнями. <a href="docs/img/hero-live-steam.mp4">Дивитися в MP4</a> · <a href="https://www.youtube.com/watch?v=oEFTgzL4z_Y">Живий запис безшовного переходу в меню гри (YouTube)</a></sub>

</div>

## У звичайному вікні Steam (Windows)

Живі повноекранні знімки звичайного десктопного Steam — зі стилем під кожну гру, фільтром за дисками (`Усі / C: / E:`), рядком запуску (час сюжету, на 100%, розмір на диску) й опціональною компактною сторінкою:

<img src="docs/img/desktop-gow-full.jpg" alt="God of War Ragnarök у звичайному вікні Steam із Continue?: картка збереження, фільтр дисків, HLTB і розмір у рядку запуску, компактна сторінка" width="100%">

<img src="docs/img/desktop-sm2-full.jpg" alt="Marvel's Spider-Man 2 у звичайному вікні Steam із Continue?: власна тема та шрифт гри, лічильники збереження, фільтр дисків і компактна сторінка" width="100%">

## Що воно робить

- **Нагадує, де ти був.** Спочатку місце й завдання, потім кілька фактів, важливих саме в цій грі: хто ще живий в Until Dawn, що лишилося в кишенях Джеймса в SILENT HILL 2, скільки печаток зібрано в Nine Sols. Для [38 ігор](docs/supported-games.uk.md) є власний розбір збережень.
- **Каже, що змінилося з минулого разу:** «Минулого разу: +1 год 25 хв · +2 досягнення · Greenpath → City of Tears».
- **Допомагає і з рештою бібліотеки.** Інші ігри показують останнє досягнення й наступне, останній знімок екрана та що роблять кнопки контролера. Час на проходження сюжету стоїть поруч із «Грати».
- **Заповнює сторінку грою.** Тло: трейлер зі Steam, твій запис зі Steam, відео з YouTube, якщо дозволиш, або просто картинка. Музика за бажанням.
- **Показує лише те, що хочеш ти.** Спершу на картці лише головне. Обери **Коротко**, **Головне** або **Усе** для всіх ігор чи для однієї, а будь-який рядок вмикай і вимикай окремо.

<img src="docs/img/card-levels-uk.jpg" alt="Hades II у трьох виглядах: «Коротко», «Головне» й «Усе»" width="100%">

<img src="docs/img/before-after-steam.png" alt="Сторінка Until Dawn у Steam Big Picture без Continue? і з ним" width="100%">

## Зроблено зі ШІ, всередині ШІ немає

Більшість коду написано за допомогою ШІ-агентів. Що робити, вирішую я, і кожну версію перед виходом перевірено на моєму ПК і моєму Steam Deck. Магазин Decky таких плагінів не приймає, тому Continue? там немає і ставиться він із ZIP-файлу.

У самому плагіні ШІ немає. Він читає поля зі збереження й бере назви з файлів гри. Щоб потрапити на картку, поле має правильно змінюватися між різними збереженнями проходження; у [таблиці ігор](docs/supported-games.uk.md) написано, на скількох збереженнях перевірено кожну гру. Чого не вдалося довести, того на картці немає: ніяких здогадок.

<a id="install"></a>

## Встановлення

**Steam Deck** (потрібен [Decky Loader](https://decky.xyz))

1. Завантаж `continue-deck-0.3.0.zip` з [останнього релізу](https://github.com/Alexsander720/continue/releases/latest). Розпаковувати не треба.
2. В ігровому режимі натисни `…`, відкрий налаштування Decky й увімкни **Загальне → Розробницький режим**. Потім **Розробник → Встановити плагін з ZIP-файлу** й обери файл.
3. Відкрий будь-яку гру. Налаштування в панелі Decky, пункт **Continue**.

У режимі робочого столу те саме робить [одна команда](docs/install-deck.uk.md#однією-командою), і спершу вона звіряє SHA-256 файлу. [Повна інструкція: оновлення, видалення, проблеми](docs/install-deck.uk.md)

**Windows 10 і 11**

1. Завантаж `continue-pc-0.3.0.zip` [звідти ж](https://github.com/Alexsander720/continue/releases/latest) і розпакуй у звичайну папку.
2. Закрий ігри й запусти `Continue\setup.cmd`.
3. Встановлювач запитає, чи можна ввімкнути локальний порт налагодження Steam: через нього Continue? додає себе на сторінки Steam. Steam один раз перезапуститься.

[Повна інструкція](docs/install-pc.uk.md) · [Звичайне вікно Steam](docs/desktop-steam.uk.md)

**Linux без Decky** поки що [експериментальний](docs/install-linux.md).

## Ігри

Alan Wake, Balatro, Celeste, Clair Obscur: Expedition 33, Crash Bandicoot N. Sane Trilogy, Cult of the Lamb, Cyberpunk 2077, Dead Cells, DEATH STRANDING, Dispatch, Fran Bow, Ghost of Tsushima, God of War Ragnarök, Graveyard Keeper 2, Hades, Hades II, Hogwarts Legacy (лише ПК), Hollow Knight, Horizon Forbidden West, Inscryption, It Takes Two, Life is Strange 2, Life is Strange: Double Exposure, Little Nightmares, Little Nightmares II, Marvel's Spider-Man 2, NieR:Automata, Nine Sols, REANIMAL, Sally Face, SILENT HILL 2, SILENT HILL f, Slay the Spire, Stardew Valley, The Last of Us Part II, UNCHARTED: Legacy of Thieves, UNDERTALE, Until Dawn.

[Що показує кожна картка](docs/supported-games.uk.md). Копії з Epic, GOG, Heroic і Lutris теж читаються, а ігри в емуляторах показують дату збереження й трофеї: [ігри не зі Steam](docs/non-steam-and-trophies.uk.md).

**Твоєї гри тут немає?** Увімкни [список ігор від спільноти](community_readers/README.md), [опиши збереження сам](docs/community-readers.md) в одному JSON-файлі або надішли від двох до чотирьох збережень одного проходження в [Discussions](https://github.com/Alexsander720/continue/discussions).

## Додатково, усе за бажанням

- [Фонові сцени](docs/scene-packs.uk.md): своє зациклене відео замість трейлера, за бажанням за часом доби.
- Deck: вкладки **Встановлено** й **З ПК** у бібліотеці, смуга яскравості, живе тло на головній.
- [Звичайне вікно Steam](docs/desktop-steam.uk.md): охайніша сторінка гри та фільтр за дисками.
- [Однакова картка на обох пристроях](docs/profile-sync.uk.md): сховані поля та їхній порядок передаються з ПК на Deck або назад файлом чи через твій Wi-Fi.
- [Трофеї](docs/non-steam-and-trophies.uk.md) для емуляторів і копій з інших магазинів, зокрема RetroAchievements.
- [TEKKEN 8](docs/tekken-wavu.uk.md): твій ранг із відкритої статистики Wavu Wank.
- Режим, який ховає картку й відео в іграх для дорослих.

## Збереження й приватність

- Збереження лише читаються, нічого в них не записується. На Deck і в Linux читачі використовують ізольоване середовище без доступу до мережі, коли воно доступне; інакше працюють в основному процесі. Див. [SECURITY.md](docs/SECURITY.md).
- Немає ні акаунта, ні телеметрії, ні мого сервера. Збереження лишаються на твоєму пристрої.
- У мережу Continue? ходить по трейлери й картинки до Steam, по час проходження до HowLongToBeat, по позначку ProtonDB на Deck і раз на добу по оновлення до GitHub. У цих запитах є гра, але ніколи немає тебе. YouTube, музика, SteamGridDB, RetroAchievements, TEKKEN 8 і список спільноти вимкнені, доки ти їх не ввімкнеш.
- У Windows порт налагодження слухає лише `127.0.0.1`. Інші комп'ютери до нього не дістануться, а будь-яка програма під твоїм обліковим записом Windows може. Встановлювач питає дозволу. Коли ти видалиш Continue? і перезапустиш Steam, увімкнене Continue? налагодження вимкнеться; налаштування налагодження, які були до встановлення, збережуться.

Докладніше в [SECURITY.md](docs/SECURITY.md).

<a id="faq"></a>

## Питання

**Картка відстає або не показує прогресу.** Вона показує останнє збереження. Якщо грати далі без збереження або відкрити сторінку, доки Steam Cloud ще не підтягнув файл, буде старіший стан.

**Чи може воно зіпсувати збереження або саме запустити гру?** Ні. Збереження відкриваються лише для читання, а ігор плагін не запускає.

**На одному Deck грає кілька людей.** Дані Steam, прив'язані до акаунта, беруться для акаунта, під яким ти увійшов. Збереження у спільних папках гри залежать від того, як сама гра розділяє акаунти. Якщо Steam не може визначити акаунт, можуть використовуватися найсвіжіші локальні дані, а неоднозначні джерела можуть бути пропущені. Див. [SECURITY.md](docs/SECURITY.md).

**Скільки це з'їдає батареї?** На моєму Steam Deck OLED сторінка гри з відео 1080p і музикою споживала 6,5 Вт, та сама сторінка з нерухомою картинкою 4,9 Вт (середнє за 45 секунд, яскравість 13%). Типовий пресет «Легкий» від батареї показує нерухому картинку, а на головній відео не вмикає.

**Чи переживе воно оновлення Steam?** Не завжди саме. Steam час від часу змінює інтерфейс: грудневий клієнт 2026 року повністю зламав версію 0.1.7. Коли частина Steam, на яку спирається Continue?, зникає, ця функція вимикається, а сторінка Steam лишається звичайною до оновлення.

**Які мови є?** Українська, англійська, російська, німецька, іспанська, бразильська португальська та спрощена китайська. Мова береться зі Steam.

**Що за тема на знімках із Deck?** CSS Loader з Clean Gameview і Round. Для Continue? вони не потрібні.

**А DeckyHub?** Він упізнає Continue?, тож плагін видно там як встановлений.

<a id="contributors"></a>

## Допомогти

- [Додай гру](docs/add-a-game.md), з програмуванням чи без.
- Щось не так? [Напиши мені](docs/alpha-testers.uk.md) будь-якою мовою. **Зібрати звіт для розробника** в налаштуваннях складе технічні подробиці в ZIP, без збережень, імен і Steam ID.
- Код і переклади: [CONTRIBUTING.md](CONTRIBUTING.md). Плани: [roadmap](docs/ROADMAP.md). Зміни: [changelog](CHANGELOG.md).

Дякую [@Guacam-Ole](https://github.com/Guacam-Ole) за читання збережень Graveyard Keeper 2, ізоляцію читачів у Linux і виправлення для Python у Decky та настільного Linux.

<a id="support"></a>

## Підтримати

Continue? безкоштовний і таким лишиться. Донати йдуть на розробку й підписку на ШІ, за допомогою якого його зроблено.

<table align="center"><tr>
<td align="center"><img src="site/img/qr-mono.png" width="132" alt="QR: банка monobank"><br><b>банка monobank</b></td>
<td align="center"><img src="site/img/qr-trc20.png" width="132" alt="QR: USDT TRC20"><br><b>USDT · TRC20</b></td>
<td align="center"><img src="site/img/qr-bep20.png" width="132" alt="QR: USDT BEP20"><br><b>USDT · BEP20</b></td>
</tr></table>

- **Банка monobank** — <https://send.monobank.ua/jar/3zsHTXdRbt> · картка банки `4874 1000 3320 3608`
- **PayPal** — [реквізити на сайті проєкту](https://alexsander720.github.io/continue/#support)
- **USDT · TRC20** (Tron) — `TKhmtVEnuU5w73YMPT8adh7t3VZKJUUxmC`
- **USDT · BEP20** (BNB Smart Chain) — `0xDC0c682922bF3194693774743fBB3fd20E7754c3`

<a id="license"></a>

## Ліцензія

Код поширюється за **GNU GPL v3** з додатковими умовами в [NOTICE.md](NOTICE.md): зберігай зазначення авторства, познач свої зміни й не створюй враження підтримки з боку автора за допомогою назви чи логотипа. Див. [LICENSE](LICENSE).

Назви ігор, логотипи, арт і відео належать їхнім власникам, ліцензія коду на них не поширюється. Значки й портрети лише позначають ігри; щоб щось прибрати, напиши в issue. У ZIP-пакетах релізу немає чужих відео й музики; на сайті є німі фрагменти трейлерів із зазначенням джерел. [Джерела картинок](site/img/ASSET_SOURCES.md) · [Джерела прикладів](site/DEMO_SOURCES.md). Continue? не пов'язаний із Valve.

**Continue? by Doctor_Nerd — https://github.com/Alexsander720/continue**

<div align="center"><sub>Зроблено в Україні. Doctor_Nerd · <a href="https://github.com/Alexsander720">@Alexsander720</a></sub></div>
