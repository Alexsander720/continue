<div align="center">

<img src="docs/img/banner-ru.jpg" alt="Continue? Твои игры помнят, где ты остановился. Страница Cyberpunk 2077 на Steam Deck" width="100%">

[English](README.md) · [Українська](README.uk.md) · **Русский**

</div>

Continue? показывает, где ты остановился в игре, прямо на её странице в Steam: глава, место и текущая цель из твоего же сохранения. Фоном идёт трейлер или твой собственный записанный геймплей.

Работает на **Steam Deck** как плагин Decky, а на **Windows** и в Big Picture, и в обычном окне Steam. Бесплатно, с открытым кодом, публичная альфа.

[Установить](#install) · [Поддерживаемые игры](docs/supported-games.ru.md) · [Вопросы](#faq) · [Примеры в браузере](https://alexsander720.github.io/continue/)

<div align="center">

<img src="docs/img/hero-live-steam.webp" alt="Шесть страниц игр в Steam Big Picture с Continue?: SILENT HILL 2, God of War Ragnarök, Clair Obscur: Expedition 33, Marvel's Spider-Man 2, Hollow Knight и Until Dawn" width="100%">

<sub>Записано в Steam Big Picture на Windows с настоящими сохранениями. <a href="docs/img/hero-live-steam.mp4">Смотреть в MP4</a> · <a href="https://www.youtube.com/watch?v=oEFTgzL4z_Y">Живая запись бесшовного перехода в меню игры (YouTube)</a></sub>

</div>

## В обычном окне Steam (Windows)

Живые полноэкранные снимки обычного десктопного Steam — со стилем под каждую игру, фильтром по дискам (`Все / C: / E:`), строкой запуска (время сюжета, на 100%, размер на диске) и опциональной компактной страницей:

<img src="docs/img/desktop-gow-full.jpg" alt="God of War Ragnarök в обычном окне Steam с Continue?: карточка сохранения, фильтр дисков, HLTB и размер в строке запуска, компактная страница" width="100%">

<img src="docs/img/desktop-sm2-full.jpg" alt="Marvel's Spider-Man 2 в обычном окне Steam с Continue?: своя тема и шрифт игры, счётчики сохранения, фильтр дисков и компактная страница" width="100%">

## Что оно делает

- **Напоминает, где ты был.** Сначала место и задание, потом несколько фактов, важных именно в этой игре: кто ещё жив в Until Dawn, что осталось в карманах у Джеймса в SILENT HILL 2, сколько печатей собрано в Nine Sols. Для [38 игр](docs/supported-games.ru.md) есть собственный разбор сохранений.
- **Говорит, что изменилось с прошлого раза:** «В прошлый раз: +1 ч 25 мин · +2 достижения · Зеленая тропа → Город слез».
- **Помогает и с остальной библиотекой.** Другие игры показывают последнее достижение и следующее, последний скриншот и что делают кнопки контроллера. Время на прохождение сюжета стоит рядом с «Играть».
- **Заполняет страницу игрой.** Фон: трейлер из Steam, твоя запись из Steam, видео с YouTube, если разрешишь, или просто картинка. Музыка по желанию.
- **Показывает только то, что хочешь ты.** Сначала на карточке только главное. Выбери **Коротко**, **Главное** или **Всё** для всех игр или для одной, а любую строку включай и выключай отдельно.

<img src="docs/img/card-levels-ru.jpg" alt="Hades II в трёх видах: «Коротко», «Главное» и «Всё»" width="100%">

<img src="docs/img/before-after-steam.png" alt="Страница Until Dawn в Steam Big Picture без Continue? и с ним" width="100%">

## Сделано с ИИ, внутри ИИ нет

Большая часть кода написана с помощью ИИ-агентов. Что делать, решаю я, и каждая версия перед выходом проверена на моём ПК и моём Steam Deck. Магазин Decky такие плагины не принимает, поэтому Continue? там нет и ставится он из ZIP-файла.

В самом плагине ИИ нет. Он читает поля из сохранения и берёт названия из файлов игры. Чтобы попасть на карточку, поле должно правильно меняться между разными сохранениями прохождения; в [таблице игр](docs/supported-games.ru.md) написано, на скольких сохранениях проверена каждая игра. Чего доказать не удалось, того на карточке нет: никаких догадок.

<a id="install"></a>

## Установка

**Steam Deck** (нужен [Decky Loader](https://decky.xyz))

1. Скачай `continue-deck-0.3.0.zip` из [последнего релиза](https://github.com/Alexsander720/continue/releases/latest). Распаковывать не надо.
2. В игровом режиме нажми `…`, открой настройки Decky и включи **Общее → Режим разработчика**. Затем **Разработчик → Установить плагин из ZIP файла** и выбери файл.
3. Открой любую игру. Настройки в панели Decky, пункт **Continue**.

В режиме рабочего стола то же самое делает [одна команда](docs/install-deck.ru.md#одной-командой), и сначала она сверяет SHA-256 файла. [Полная инструкция: обновление, удаление, проблемы](docs/install-deck.ru.md)

**Windows 10 и 11**

1. Скачай `continue-pc-0.3.0.zip` [оттуда же](https://github.com/Alexsander720/continue/releases/latest) и распакуй в обычную папку.
2. Закрой игры и запусти `Continue\setup.cmd`.
3. Установщик спросит, можно ли включить локальный порт отладки Steam: через него Continue? добавляет себя на страницы Steam. Steam один раз перезапустится.

[Полная инструкция](docs/install-pc.ru.md) · [Обычное окно Steam](docs/desktop-steam.ru.md)

**Linux без Decky** пока [экспериментальный](docs/install-linux.md).

## Игры

Alan Wake, Balatro, Celeste, Clair Obscur: Expedition 33, Crash Bandicoot N. Sane Trilogy, Cult of the Lamb, Cyberpunk 2077, Dead Cells, DEATH STRANDING, Dispatch, Fran Bow, Ghost of Tsushima, God of War Ragnarök, Graveyard Keeper 2, Hades, Hades II, Hogwarts Legacy (только ПК), Hollow Knight, Horizon Forbidden West, Inscryption, It Takes Two, Life is Strange 2, Life is Strange: Double Exposure, Little Nightmares, Little Nightmares II, Marvel's Spider-Man 2, NieR:Automata, Nine Sols, REANIMAL, Sally Face, SILENT HILL 2, SILENT HILL f, Slay the Spire, Stardew Valley, The Last of Us Part II, UNCHARTED: Legacy of Thieves, UNDERTALE, Until Dawn.

[Что показывает каждая карточка](docs/supported-games.ru.md). Копии из Epic, GOG, Heroic и Lutris тоже читаются, а игры в эмуляторах показывают дату сохранения и трофеи: [игры не из Steam](docs/non-steam-and-trophies.ru.md).

**Твоей игры тут нет?** Включи [список игр от сообщества](community_readers/README.md), [опиши сохранение сам](docs/community-readers.md) в одном JSON-файле или пришли от двух до четырёх сохранений одного прохождения в [Discussions](https://github.com/Alexsander720/continue/discussions).

## Дополнительно, всё по желанию

- [Фоновые сцены](docs/scene-packs.ru.md): своё зацикленное видео вместо трейлера, при желании по времени суток.
- Deck: вкладки **Установлено** и **С ПК** в библиотеке, полоса яркости, живой фон на главной.
- [Обычное окно Steam](docs/desktop-steam.ru.md): аккуратная страница игры и фильтр по дискам.
- [Одинаковая карточка на обоих устройствах](docs/profile-sync.ru.md): спрятанные поля и их порядок передаются с ПК на Deck или обратно файлом либо через твой Wi-Fi.
- [Трофеи](docs/non-steam-and-trophies.ru.md) для эмуляторов и копий из других магазинов, включая RetroAchievements.
- [TEKKEN 8](docs/tekken-wavu.ru.md): твой ранг из открытой статистики Wavu Wank.
- Режим, который прячет карточку и видео в играх для взрослых.

## Сохранения и приватность

- Сохранения только читаются, ничего в них не записывается. На Deck и в Linux читалки используют изолированную среду без доступа к сети, когда она доступна; иначе работают в основном процессе. См. [SECURITY.md](docs/SECURITY.md).
- Нет ни аккаунта, ни телеметрии, ни моего сервера. Сохранения остаются на твоём устройстве.
- В сеть Continue? ходит за трейлерами и картинками в Steam, за временем прохождения в HowLongToBeat, за отметкой ProtonDB на Deck и раз в сутки за обновлениями на GitHub. В этих запросах есть игра, но никогда нет тебя. YouTube, музыка, SteamGridDB, RetroAchievements, TEKKEN 8 и список сообщества выключены, пока ты их не включишь.
- В Windows порт отладки слушает только `127.0.0.1`. Другие компьютеры до него не доберутся, а любая программа под твоей учётной записью Windows может. Установщик спрашивает разрешение. Когда ты удалишь Continue? и перезапустишь Steam, включённая Continue? отладка отключится; настройки отладки, которые были до установки, сохранятся.

Подробнее в [SECURITY.md](docs/SECURITY.md).

<a id="faq"></a>

## Вопросы

**Карточка отстаёт или не показывает прогресс.** Она показывает последнее сохранение. Если играть дальше без сохранения или открыть страницу, пока Steam Cloud ещё не подтянул файл, будет более старое состояние.

**Может ли оно испортить сохранение или само запустить игру?** Нет. Сохранения открываются только для чтения, а игры плагин не запускает.

**На одном Deck играют несколько человек.** Данные Steam, привязанные к аккаунту, берутся для аккаунта, под которым ты вошёл. Сохранения в общих папках игры зависят от того, как сама игра разделяет аккаунты. Если Steam не может определить аккаунт, могут использоваться самые свежие локальные данные, а неоднозначные источники могут быть пропущены. См. [SECURITY.md](docs/SECURITY.md).

**Сколько это съедает батареи?** На моём Steam Deck OLED страница игры с видео 1080p и музыкой потребляла 6,5 Вт, та же страница с неподвижной картинкой 4,9 Вт (среднее за 45 секунд, яркость 13%). Обычный пресет «Лёгкий» от батареи показывает неподвижную картинку, а на главной видео не включает.

**Переживёт ли оно обновления Steam?** Не всегда само. Steam время от времени меняет интерфейс: декабрьский клиент 2026 года полностью сломал версию 0.1.7. Когда часть Steam, на которую опирается Continue?, исчезает, эта функция выключается, а страница Steam остаётся обычной до обновления.

**Какие есть языки?** Русский, английский, украинский, немецкий, испанский, бразильский португальский и упрощённый китайский. Язык берётся из Steam.

**Что за тема на снимках с Deck?** CSS Loader с Clean Gameview и Round. Для Continue? они не нужны.

**А DeckyHub?** Он узнаёт Continue?, так что плагин виден там как установленный.

<a id="contributors"></a>

## Помочь

- [Добавь игру](docs/add-a-game.md), с программированием или без.
- Что-то не так? [Напиши мне](docs/alpha-testers.ru.md) на любом языке. **Собрать отчёт для разработчика** в настройках сложит технические подробности в ZIP, без сохранений, имён и Steam ID.
- Код и переводы: [CONTRIBUTING.md](CONTRIBUTING.md). Планы: [roadmap](docs/ROADMAP.md). Изменения: [changelog](CHANGELOG.md).

Спасибо [@Guacam-Ole](https://github.com/Guacam-Ole) за чтение сохранений Graveyard Keeper 2, изоляцию читателей в Linux и исправления для Python в Decky и настольного Linux.

<a id="support"></a>

## Поддержать

Continue? бесплатный и таким останется. Донаты идут на разработку и подписку на ИИ, с помощью которого он сделан.

<table align="center"><tr>
<td align="center"><img src="site/img/qr-mono.png" width="132" alt="QR: банка monobank"><br><b>банка monobank</b></td>
<td align="center"><img src="site/img/qr-trc20.png" width="132" alt="QR: USDT TRC20"><br><b>USDT · TRC20</b></td>
<td align="center"><img src="site/img/qr-bep20.png" width="132" alt="QR: USDT BEP20"><br><b>USDT · BEP20</b></td>
</tr></table>

- **Банка monobank** — <https://send.monobank.ua/jar/3zsHTXdRbt> · карта банки `4874 1000 3320 3608`
- **PayPal** — [реквизиты на сайте проекта](https://alexsander720.github.io/continue/#support)
- **USDT · TRC20** (Tron) — `TKhmtVEnuU5w73YMPT8adh7t3VZKJUUxmC`
- **USDT · BEP20** (BNB Smart Chain) — `0xDC0c682922bF3194693774743fBB3fd20E7754c3`

<a id="license"></a>

## Лицензия

Код распространяется по **GNU GPL v3** с дополнительными условиями в [NOTICE.md](NOTICE.md): сохраняй указание авторства, отмечай свои изменения и не создавай впечатления поддержки со стороны автора с помощью названия или логотипа. См. [LICENSE](LICENSE).

Названия игр, логотипы, арт и видео принадлежат их владельцам, лицензия кода на них не распространяется. Значки и портреты только обозначают игры; чтобы что-то убрать, напиши в issue. В ZIP-пакетах релиза нет чужих видео и музыки; на сайте есть немые фрагменты трейлеров с указанием источников. [Источники картинок](site/img/ASSET_SOURCES.md) · [Источники примеров](site/DEMO_SOURCES.md). Continue? не связан с Valve.

**Continue? by Doctor_Nerd — https://github.com/Alexsander720/continue**

<div align="center"><sub>Сделано в Украине. Doctor_Nerd · <a href="https://github.com/Alexsander720">@Alexsander720</a></sub></div>
