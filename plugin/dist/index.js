// Continue? for Steam Deck: the page of a game, the home screen, the "…" panel. No bundler: SP_REACT and DFL are globals of Decky.

const manifest = { "name": "Continue", "author": "Doctor_Nerd", "flags": [], "api_version": 1 };
const API_VERSION = 2;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) throw new Error("[Continue?] Decky loader API is not initialized");
let api;
try { api = internalAPIConnection.connect(API_VERSION, manifest.name); }
catch { api = internalAPIConnection.connect(1, manifest.name); }
const call = api.call;
const routerHook = api.routerHook;

const React = window.SP_REACT;
const DFL = window.DFL;
const h = React.createElement;
const { useState, useEffect, useRef, useLayoutEffect } = React;
// the plugin is renamed when Continue? is packed, so the address of its data comes from the manifest (the PC build replaces this line)
const DATA = "http://127.0.0.1:1337/plugins/" + encodeURIComponent(manifest.name) + "/data/";
const log = (...a) => console.log("%c Continue? ", "background:#c8a96a;color:#111", ...a);

// ───────────── small helpers ─────────────

const I18N = {
  "ru": {
    "library_tabs": "Вкладки Continue?",
    "library_tabs_desc": "«Установлено» на этом устройстве и «С ПК». После изменения открой библиотеку заново.",
    "library_tabs_conflict": "Вкладками управляет TabMaster. Отключи его, чтобы включить вкладки Continue?.",
    "library_installed": "Установлено",
    "months": [
      "января",
      "февраля",
      "марта",
      "апреля",
      "мая",
      "июня",
      "июля",
      "августа",
      "сентября",
      "октября",
      "ноября",
      "декабря"
    ],
    "today": "сегодня",
    "yesterday": "вчера",
    "days": [
      "день",
      "дня",
      "дней"
    ],
    "weeks": [
      "неделю",
      "недели",
      "недель"
    ],
    "months_ago": [
      "месяц",
      "месяца",
      "месяцев"
    ],
    "years": [
      "год",
      "года",
      "лет"
    ],
    "ago": "назад",
    "hour_short": "ч",
    "bg_auto": "Авто",
    "bg_trailer": "Трейлер",
    "bg_gameplay": "Мой геймплей",
    "bg_image": "Картинка игры",
    "bg_steam": "Обложка Steam",
    "steam_stats": [
      "Вы играли",
      "Последний запуск",
      "Требуется места",
      "Запуск",
      "Наиграно",
      "Размер"
    ],
    "last_played": "Запуск",
    "played": "Наиграно",
    "space": "Размер",
    "pdb_native": "Нативная Linux",
    "pdb_platinum": "Платина",
    "pdb_gold": "Золото",
    "pdb_silver": "Серебро",
    "pdb_bronze": "Бронза",
    "pdb_borked": "Не работает",
    "pdb_pending": "Мало отчётов",
    "pdb_none": "Нет отчётов",
    "pdb_reports": " · отчётов {0}",
    "stream": "Играть с ПК (трансляция)",
    "store": "Магазин и отзывы",
    "save_prefix": "Сохранение от ",
    "story": "Сюжет",
    "completionist": "На 100%",
    "achievements": "Достижения",
    "save_frame": "кадр сохранения",
    "last_achievement": "Последнее достижение",
    "pc_tab": "С ПК",
    "now": "Сейчас: {0}",
    "background": "Фон: {0}",
    "game_live": "Живой фон этой игры",
    "no_video": "Для этой игры нет видео — только картинка",
    "version_now": "Установлена версия {0}",
    "update_to": "Обновить до {0}",
    "version_latest": "Последняя версия: {0}",
    "update_offline": "Не удалось проверить — нет сети?",
    "version_check": "Версия {0} · проверить",
    "charging": "Только на зарядке",
    "always": "Всегда",
    "off": "Выключен",
    "hub_status": "Из хаба: {0} игр",
    "synced": " · обновлено {0} ({1})",
    "not_synced": " · ещё не синхронизировано",
    "reader_status": "\nСейвы читаются на Деке: {0} игр · HLTB в кэше: {1}",
    "brightness": "Полоса яркости",
    "brightness_other": "Стоит плагин Brightness Bar — показывает он",
    "brightness_desc": "Как полоса громкости, при смене яркости (и в игре)",
    "home_live": "Главная: живой фон игры",
    "home_live_desc": "Видео и логотип выбранной игры на фоне главной",
    "home_music": "Главная: музыка игры",
    "home_music_desc": "Тема выбранной игры играет, пока листаешь обложки",
    "installed_first": "Главная: сначала установленные",
    "live_policy": "Живой фон (общий)",
    "live_policy_desc": "Для игр без отдельного выбора. Около 0,4 Вт, во время игры стоит на паузе.",
    "pdb_page": "ProtonDB на странице игры",
    "pdb_page_desc": "Совместимость с Linux; нажатие — отзывы",
    "pdb_tiles": "ProtonDB на обложках",
    "pdb_tiles_desc": "Рядом со значком Steam Deck в библиотеке",
    "hub_music": "Музыка из хаба",
    "hub_music_desc": "Темы игр, выбранные в Continue?, для Game Theme Music",
    "startup_movie": "Видеозаставка Steam",
    "startup_movie_desc": "Ролик при включении и входе в Big Picture",
    "media_deferred": "Подготовка продолжится на зарядке, когда игра закрыта.",
    "media_setup_failed": "Не удалось подготовить YouTube. Можно оставить фон из Steam.",
    "preset": "Расход батареи",
    "preset_light": "Лёгкий",
    "preset_balanced": "Сбалансированный",
    "preset_maximum": "Максимум",
    "preset_desc": "Лёгкий: от батареи неподвижная картинка, на главной без видео. Максимум: видео 1080p везде.",
    "bg_source": "Источник живого фона",
    "source_for_game": "Источник для этой игры",
    "source_steam": "Магазин Steam",
    "source_youtube": "YouTube (экспериментально)",
    "source_recording": "Записи моей игры",
    "youtube_optin": "Искать видео на YouTube",
    "youtube_desc": "Скачивает программу yt-dlp. Надёжнее работает после настройки музыки: она добавляет недостающие инструменты.",
    "recording_optin": "Брать видео из фоновой записи Steam",
    "recording_desc": "Записи обрабатываются только на зарядке и никогда во время игры.",
    "disk_limit": "Место для фонов",
    "clear_cache": "Очистить кеш фонов",
    "original_description": "в Steam нет перевода"
  },
  "en": {
    "library_tabs": "Continue? library tabs",
    "library_tabs_desc": "Installed on this device and From PC. Reopen the library after changing this option.",
    "library_tabs_conflict": "TabMaster manages your tabs. Disable it to use Continue? library tabs.",
    "library_installed": "Installed",
    "months": [
      "January",
      "February",
      "March",
      "April",
      "May",
      "June",
      "July",
      "August",
      "September",
      "October",
      "November",
      "December"
    ],
    "today": "today",
    "yesterday": "yesterday",
    "days": [
      "day",
      "days",
      "days"
    ],
    "weeks": [
      "week",
      "weeks",
      "weeks"
    ],
    "months_ago": [
      "month",
      "months",
      "months"
    ],
    "years": [
      "year",
      "years",
      "years"
    ],
    "ago": "ago",
    "hour_short": "h",
    "bg_auto": "Auto",
    "bg_trailer": "Trailer",
    "bg_gameplay": "My gameplay",
    "bg_image": "Game art",
    "bg_steam": "Steam artwork",
    "steam_stats": [
      "You've played",
      "Last played",
      "Space required",
      "Last played",
      "Played",
      "Size"
    ],
    "last_played": "Last played",
    "played": "Played",
    "space": "Size",
    "pdb_native": "Native Linux",
    "pdb_platinum": "Platinum",
    "pdb_gold": "Gold",
    "pdb_silver": "Silver",
    "pdb_bronze": "Bronze",
    "pdb_borked": "Does not work",
    "pdb_pending": "Few reports",
    "pdb_none": "No reports",
    "pdb_reports": " · {0} reports",
    "stream": "Stream from PC",
    "store": "Store and reviews",
    "save_prefix": "Saved on ",
    "story": "Main story",
    "completionist": "Completionist",
    "achievements": "Achievements",
    "save_frame": "save screenshot",
    "last_achievement": "Latest achievement",
    "pc_tab": "From PC",
    "now": "Now playing: {0}",
    "background": "Background: {0}",
    "game_live": "Live background for this game",
    "no_video": "This game has an image only; no video is available",
    "version_now": "Installed version: {0}",
    "update_to": "Update to {0}",
    "version_latest": "Latest version: {0}",
    "update_offline": "Could not check. Are you offline?",
    "version_check": "Version {0} · check for updates",
    "charging": "Only while charging",
    "always": "Always",
    "off": "Off",
    "hub_status": "From the hub: {0} games",
    "synced": " · updated {0} ({1})",
    "not_synced": " · not synced yet",
    "reader_status": "\nSave readers on Deck: {0} games · Cached HLTB entries: {1}",
    "brightness": "Brightness bar",
    "brightness_other": "The Brightness Bar plugin is handling this",
    "brightness_desc": "Shown when brightness changes, including in games",
    "home_live": "Home: live game background",
    "home_live_desc": "Show the selected game's video and logo on Home",
    "home_music": "Home: game music",
    "home_music_desc": "Play the selected game's theme as you browse your Library",
    "installed_first": "Home: installed games first",
    "live_policy": "Live background (default)",
    "live_policy_desc": "For games without a choice of their own. About 0.4 W, paused while you play.",
    "pdb_page": "ProtonDB on game pages",
    "pdb_page_desc": "Linux compatibility; select to read reports",
    "pdb_tiles": "ProtonDB on Library artwork",
    "pdb_tiles_desc": "Beside the Steam Deck badge in your Library",
    "hub_music": "Music from the hub",
    "hub_music_desc": "Use themes selected in Continue? with Game Theme Music",
    "startup_movie": "Steam startup movie",
    "startup_movie_desc": "Play a movie at startup and when entering Big Picture",
    "media_deferred": "Setup will continue on AC power when no game is running.",
    "media_setup_failed": "YouTube setup failed. Steam backgrounds remain available.",
    "preset": "Battery use",
    "preset_light": "Light",
    "preset_balanced": "Balanced",
    "preset_maximum": "Maximum",
    "preset_desc": "Light: a still picture on battery, no video on Home. Maximum: 1080p video everywhere.",
    "bg_source": "Live-background source",
    "source_for_game": "Source for this game",
    "source_steam": "Steam Store",
    "source_youtube": "YouTube (experimental)",
    "source_recording": "My gameplay recordings",
    "youtube_optin": "Look for videos on YouTube",
    "youtube_desc": "Downloads the yt-dlp program. More reliable once music is set up, because that adds the missing tools.",
    "recording_optin": "Use Steam Background Recording",
    "recording_desc": "Recordings are prepared only while charging and never during a game.",
    "disk_limit": "Video cache limit",
    "clear_cache": "Clear background cache",
    "original_description": "no translation on Steam"
  },
  "uk": {
    "library_tabs": "Вкладки Continue?",
    "library_tabs_desc": "«Встановлено» на цьому пристрої та «З ПК». Після зміни відкрий бібліотеку знову.",
    "library_tabs_conflict": "Вкладками керує TabMaster. Вимкни його, щоб увімкнути вкладки Continue?.",
    "library_installed": "Встановлено",
    "months": [
      "січня",
      "лютого",
      "березня",
      "квітня",
      "травня",
      "червня",
      "липня",
      "серпня",
      "вересня",
      "жовтня",
      "листопада",
      "грудня"
    ],
    "today": "сьогодні",
    "yesterday": "вчора",
    "days": [
      "день",
      "дні",
      "днів"
    ],
    "weeks": [
      "тиждень",
      "тижні",
      "тижнів"
    ],
    "months_ago": [
      "місяць",
      "місяці",
      "місяців"
    ],
    "years": [
      "рік",
      "роки",
      "років"
    ],
    "ago": "тому",
    "hour_short": "год",
    "bg_auto": "Авто",
    "bg_trailer": "Трейлер",
    "bg_gameplay": "Мій ігровий процес",
    "bg_image": "Зображення гри",
    "bg_steam": "Обкладинка Steam",
    "steam_stats": [
      "Ви грали",
      "Востаннє запущено",
      "Потрібне місце",
      "Запуск",
      "Зіграно",
      "Розмір"
    ],
    "last_played": "Запуск",
    "played": "Зіграно",
    "space": "Розмір",
    "pdb_native": "Версія для Linux",
    "pdb_platinum": "Платина",
    "pdb_gold": "Золото",
    "pdb_silver": "Срібло",
    "pdb_bronze": "Бронза",
    "pdb_borked": "Не працює",
    "pdb_pending": "Мало звітів",
    "pdb_none": "Немає звітів",
    "pdb_reports": " · звітів: {0}",
    "stream": "Транслювати з ПК",
    "store": "Крамниця й огляди",
    "save_prefix": "Збереження від ",
    "story": "Основний сюжет",
    "completionist": "На 100%",
    "achievements": "Досягнення",
    "save_frame": "знімок збереження",
    "last_achievement": "Останнє досягнення",
    "pc_tab": "З ПК",
    "now": "Зараз у грі: {0}",
    "background": "Тло: {0}",
    "game_live": "Живе тло цієї гри",
    "no_video": "Для цієї гри є лише зображення — відео немає",
    "version_now": "Встановлено версію {0}",
    "update_to": "Оновити до {0}",
    "version_latest": "Остання версія: {0}",
    "update_offline": "Не вдалося перевірити — немає мережі?",
    "version_check": "Версія {0} · перевірити оновлення",
    "charging": "Лише під час заряджання",
    "always": "Завжди",
    "off": "Вимкнено",
    "hub_status": "Із хаба: {0} ігор",
    "synced": " · оновлено {0} ({1})",
    "not_synced": " · ще не синхронізовано",
    "reader_status": "\nЗбереження на Deck: {0} ігор · HLTB у кеші: {1}",
    "brightness": "Індикатор яскравості",
    "brightness_other": "Це показує встановлений плагін Brightness Bar",
    "brightness_desc": "Показується при зміні яскравості, зокрема й у грі",
    "home_live": "Головна: живе тло гри",
    "home_live_desc": "Відео й логотип вибраної гри на тлі головної сторінки",
    "home_music": "Головна: музика гри",
    "home_music_desc": "Тема вибраної гри звучить, поки гортаєш обкладинки",
    "installed_first": "Головна: спочатку встановлені ігри",
    "live_policy": "Живе тло (загальне)",
    "live_policy_desc": "Для ігор без окремого вибору. Близько 0,4 Вт, під час гри стоїть на паузі.",
    "pdb_page": "ProtonDB на сторінці гри",
    "pdb_page_desc": "Сумісність із Linux; натисни, щоб прочитати відгуки",
    "pdb_tiles": "ProtonDB на обкладинках",
    "pdb_tiles_desc": "Поруч зі значком Steam Deck у бібліотеці",
    "hub_music": "Музика з хаба",
    "hub_music_desc": "Теми ігор, вибрані в Continue?, для Game Theme Music",
    "startup_movie": "Відеозаставка Steam",
    "startup_movie_desc": "Відео під час увімкнення й переходу в Big Picture",
    "media_deferred": "Підготовка продовжиться під час заряджання, коли гру закрито.",
    "media_setup_failed": "Не вдалося підготувати YouTube. Тло зі Steam доступне.",
    "preset": "Витрата батареї",
    "preset_light": "Легкий",
    "preset_balanced": "Збалансований",
    "preset_maximum": "Максимум",
    "preset_desc": "Легкий: від батареї нерухома картинка, на головній без відео. Максимум: відео 1080p усюди.",
    "bg_source": "Джерело живого тла",
    "source_for_game": "Джерело для цієї гри",
    "source_steam": "Крамниця Steam",
    "source_youtube": "YouTube (експериментально)",
    "source_recording": "Записи моєї гри",
    "youtube_optin": "Шукати відео на YouTube",
    "youtube_desc": "Завантажує програму yt-dlp. Надійніше працює після налаштування музики: воно додає потрібні інструменти.",
    "recording_optin": "Брати відео з фонового запису Steam",
    "recording_desc": "Записи обробляються лише на зарядці й ніколи під час гри.",
    "disk_limit": "Місце для тла",
    "clear_cache": "Очистити кеш тла",
    "original_description": "у Steam немає перекладу"
  },
  "de": {
    "library_tabs": "Continue?-Bibliothekstabs",
    "library_tabs_desc": "Auf diesem Gerät installiert und Vom PC. Öffne die Bibliothek nach der Änderung neu.",
    "library_tabs_conflict": "TabMaster verwaltet deine Tabs. Deaktiviere es, um Continue?-Tabs zu nutzen.",
    "library_installed": "Installiert",
    "months": [
      "Januar",
      "Februar",
      "März",
      "April",
      "Mai",
      "Juni",
      "Juli",
      "August",
      "September",
      "Oktober",
      "November",
      "Dezember"
    ],
    "today": "heute",
    "yesterday": "gestern",
    "days": [
      "Tag",
      "Tagen",
      "Tagen"
    ],
    "weeks": [
      "Woche",
      "Wochen",
      "Wochen"
    ],
    "months_ago": [
      "Monat",
      "Monaten",
      "Monaten"
    ],
    "years": [
      "Jahr",
      "Jahren",
      "Jahren"
    ],
    "ago": "zuvor",
    "hour_short": "Std.",
    "bg_auto": "Auto",
    "bg_trailer": "Trailer",
    "bg_gameplay": "Mein Gameplay",
    "bg_image": "Spielbild",
    "bg_steam": "Steam-Artwork",
    "steam_stats": [
      "Spielzeit",
      "Zuletzt gespielt",
      "Speicherplatz",
      "Zuletzt gespielt",
      "Gespielt",
      "Größe"
    ],
    "last_played": "Zuletzt gespielt",
    "played": "Gespielt",
    "space": "Größe",
    "pdb_native": "Nativ Linux",
    "pdb_platinum": "Platin",
    "pdb_gold": "Gold",
    "pdb_silver": "Silber",
    "pdb_bronze": "Bronze",
    "pdb_borked": "Funktioniert nicht",
    "pdb_pending": "Wenige Berichte",
    "pdb_none": "Keine Berichte",
    "pdb_reports": " · {0} Berichte",
    "stream": "Vom PC streamen",
    "store": "Shop und Reviews",
    "save_prefix": "Gespeichert am ",
    "story": "Hauptstory",
    "completionist": "100 %",
    "achievements": "Errungenschaften",
    "save_frame": "Speicher-Screenshot",
    "last_achievement": "Letzte Errungenschaft",
    "pc_tab": "Vom PC",
    "now": "Läuft gerade: {0}",
    "background": "Hintergrund: {0}",
    "game_live": "Live-Hintergrund für dieses Spiel",
    "no_video": "Für dieses Spiel ist nur ein Bild verfügbar",
    "version_now": "Installierte Version: {0}",
    "update_to": "Auf {0} aktualisieren",
    "version_latest": "Neueste Version: {0}",
    "update_offline": "Prüfung fehlgeschlagen. Offline?",
    "version_check": "Version {0} · nach Updates suchen",
    "charging": "Nur beim Laden",
    "always": "Immer",
    "off": "Aus",
    "hub_status": "Aus dem Hub: {0} Spiele",
    "synced": " · aktualisiert {0} ({1})",
    "not_synced": " · noch nicht synchronisiert",
    "reader_status": "\nSave-Reader auf dem Deck: {0} Spiele · HLTB-Cache: {1}",
    "brightness": "Helligkeitsleiste",
    "brightness_other": "Das Brightness-Bar-Plugin übernimmt das",
    "brightness_desc": "Wird bei Helligkeitsänderung angezeigt, auch im Spiel",
    "home_live": "Startseite: Live-Hintergrund",
    "home_live_desc": "Video und Logo des ausgewählten Spiels auf der Startseite",
    "home_music": "Startseite: Spielmusik",
    "home_music_desc": "Spielt das Thema des gewählten Spiels beim Durchblättern",
    "installed_first": "Startseite: Installierte zuerst",
    "live_policy": "Live-Hintergrund (Standard)",
    "live_policy_desc": "Für Spiele ohne eigene Auswahl. Etwa 0,4 W, im Spiel pausiert.",
    "pdb_page": "ProtonDB auf Spielseiten",
    "pdb_page_desc": "Linux-Kompatibilität; auswählen für Berichte",
    "pdb_tiles": "ProtonDB auf Bibliothekskacheln",
    "pdb_tiles_desc": "Neben dem Steam-Deck-Symbol in der Bibliothek",
    "hub_music": "Musik aus dem Hub",
    "hub_music_desc": "In Continue? gewählte Themen für Game Theme Music nutzen",
    "startup_movie": "Steam-Startvideo",
    "startup_movie_desc": "Video beim Start und beim Wechsel in Big Picture",
    "media_deferred": "Einrichtung wird am Netzteil ohne laufendes Spiel fortgesetzt.",
    "media_setup_failed": "YouTube-Einrichtung fehlgeschlagen. Steam-Hintergründe bleiben verfügbar.",
    "preset": "Akkuverbrauch",
    "preset_light": "Leicht",
    "preset_balanced": "Ausgewogen",
    "preset_maximum": "Maximum",
    "preset_desc": "Leicht: Standbild im Akkubetrieb, kein Video auf der Startseite. Maximum: überall Video in 1080p.",
    "bg_source": "Quelle für Live-Hintergrund",
    "source_for_game": "Quelle für dieses Spiel",
    "source_steam": "Steam-Shop",
    "source_youtube": "YouTube (experimentell)",
    "source_recording": "Meine Spielaufnahmen",
    "youtube_optin": "Videos auf YouTube suchen",
    "youtube_desc": "Lädt das Programm yt-dlp. Zuverlässiger, sobald Musik eingerichtet ist, denn das bringt die fehlenden Werkzeuge mit.",
    "recording_optin": "Steam-Hintergrundaufnahme nutzen",
    "recording_desc": "Aufnahmen werden nur beim Laden vorbereitet, nie während eines Spiels.",
    "disk_limit": "Video-Cache-Limit",
    "clear_cache": "Hintergrund-Cache leeren",
    "original_description": "auf Steam nicht übersetzt"
  },
  "es": {
    "library_tabs": "Pestañas de Continue?",
    "library_tabs_desc": "Instalados en este dispositivo y Desde PC. Vuelve a abrir la biblioteca tras cambiarlo.",
    "library_tabs_conflict": "TabMaster gestiona tus pestañas. Desactívalo para usar las de Continue?.",
    "library_installed": "Instalados",
    "months": [
      "enero",
      "febrero",
      "marzo",
      "abril",
      "mayo",
      "junio",
      "julio",
      "agosto",
      "septiembre",
      "octubre",
      "noviembre",
      "diciembre"
    ],
    "today": "hoy",
    "yesterday": "ayer",
    "days": [
      "día",
      "días",
      "días"
    ],
    "weeks": [
      "semana",
      "semanas",
      "semanas"
    ],
    "months_ago": [
      "mes",
      "meses",
      "meses"
    ],
    "years": [
      "año",
      "años",
      "años"
    ],
    "ago": "atrás",
    "hour_short": "h",
    "bg_auto": "Auto",
    "bg_trailer": "Tráiler",
    "bg_gameplay": "Mi partida",
    "bg_image": "Imagen del juego",
    "bg_steam": "Arte de Steam",
    "steam_stats": [
      "Has jugado",
      "Última vez",
      "Espacio necesario",
      "Última vez",
      "Jugado",
      "Tamaño"
    ],
    "last_played": "Última vez",
    "played": "Jugado",
    "space": "Tamaño",
    "pdb_native": "Linux nativo",
    "pdb_platinum": "Platino",
    "pdb_gold": "Oro",
    "pdb_silver": "Plata",
    "pdb_bronze": "Bronce",
    "pdb_borked": "No funciona",
    "pdb_pending": "Pocos informes",
    "pdb_none": "Sin informes",
    "pdb_reports": " · {0} informes",
    "stream": "Retransmitir desde PC",
    "store": "Tienda y reseñas",
    "save_prefix": "Guardado el ",
    "story": "Historia",
    "completionist": "Al 100 %",
    "achievements": "Logros",
    "save_frame": "captura de guardado",
    "last_achievement": "Último logro",
    "pc_tab": "Desde PC",
    "now": "En pantalla: {0}",
    "background": "Fondo: {0}",
    "game_live": "Fondo animado de este juego",
    "no_video": "Este juego solo tiene imagen; no hay vídeo disponible",
    "version_now": "Versión instalada: {0}",
    "update_to": "Actualizar a {0}",
    "version_latest": "Última versión: {0}",
    "update_offline": "No se pudo comprobar. ¿Sin conexión?",
    "version_check": "Versión {0} · buscar actualizaciones",
    "charging": "Solo cargando",
    "always": "Siempre",
    "off": "Desactivado",
    "hub_status": "Desde el hub: {0} juegos",
    "synced": " · actualizado {0} ({1})",
    "not_synced": " · sin sincronizar",
    "reader_status": "\nLectores de guardado en Deck: {0} juegos · Caché HLTB: {1}",
    "brightness": "Barra de brillo",
    "brightness_other": "El plugin Brightness Bar gestiona esto",
    "brightness_desc": "Se muestra al cambiar el brillo, también dentro del juego",
    "home_live": "Inicio: fondo animado",
    "home_live_desc": "Muestra el vídeo y el logo del juego seleccionado en Inicio",
    "home_music": "Inicio: música del juego",
    "home_music_desc": "Reproduce el tema del juego seleccionado al navegar por la biblioteca",
    "installed_first": "Inicio: instalados primero",
    "live_policy": "Fondo animado (predeterminado)",
    "live_policy_desc": "Para juegos sin elección propia. Unos 0,4 W, en pausa mientras juegas.",
    "pdb_page": "ProtonDB en páginas de juego",
    "pdb_page_desc": "Compatibilidad con Linux; pulsa para ver informes",
    "pdb_tiles": "ProtonDB en portadas",
    "pdb_tiles_desc": "Junto al icono de Steam Deck en tu biblioteca",
    "hub_music": "Música del hub",
    "hub_music_desc": "Usar temas elegidos en Continue? con Game Theme Music",
    "startup_movie": "Vídeo de inicio de Steam",
    "startup_movie_desc": "Reproduce un vídeo al arrancar y al entrar en Big Picture",
    "media_deferred": "La preparación seguirá cargando y sin juegos abiertos.",
    "media_setup_failed": "Error al preparar YouTube. Los fondos de Steam siguen disponibles.",
    "preset": "Consumo de batería",
    "preset_light": "Ligero",
    "preset_balanced": "Equilibrado",
    "preset_maximum": "Máximo",
    "preset_desc": "Ligero: imagen fija con batería, sin vídeo en Inicio. Máximo: vídeo 1080p en todas partes.",
    "bg_source": "Fuente del fondo animado",
    "source_for_game": "Fuente para este juego",
    "source_steam": "Tienda de Steam",
    "source_youtube": "YouTube (experimental)",
    "source_recording": "Mis grabaciones",
    "youtube_optin": "Buscar vídeos en YouTube",
    "youtube_desc": "Descarga el programa yt-dlp. Va mejor tras configurar la música, que añade las herramientas que faltan.",
    "recording_optin": "Usar Grabación en segundo plano de Steam",
    "recording_desc": "Las grabaciones se preparan solo al cargar y nunca durante un juego.",
    "disk_limit": "Límite de caché de vídeo",
    "clear_cache": "Vaciar caché de fondos",
    "original_description": "sin traducción en Steam"
  },
  "pt-br": {
    "library_tabs": "Abas do Continue?",
    "library_tabs_desc": "Instalados neste dispositivo e Do PC. Reabra a biblioteca após alterar.",
    "library_tabs_conflict": "O TabMaster gerencia suas abas. Desative-o para usar as abas do Continue?.",
    "library_installed": "Instalados",
    "months": [
      "janeiro",
      "fevereiro",
      "março",
      "abril",
      "maio",
      "junho",
      "julho",
      "agosto",
      "setembro",
      "outubro",
      "novembro",
      "dezembro"
    ],
    "today": "hoje",
    "yesterday": "ontem",
    "days": [
      "dia",
      "dias",
      "dias"
    ],
    "weeks": [
      "semana",
      "semanas",
      "semanas"
    ],
    "months_ago": [
      "mês",
      "meses",
      "meses"
    ],
    "years": [
      "ano",
      "anos",
      "anos"
    ],
    "ago": "atrás",
    "hour_short": "h",
    "bg_auto": "Automático",
    "bg_trailer": "Trailer",
    "bg_gameplay": "Meu gameplay",
    "bg_image": "Imagem do jogo",
    "bg_steam": "Arte do Steam",
    "steam_stats": [
      "Tempo de jogo",
      "Última sessão",
      "Espaço necessário",
      "Última sessão",
      "Jogado",
      "Tamanho"
    ],
    "last_played": "Última sessão",
    "played": "Jogado",
    "space": "Tamanho",
    "pdb_native": "Linux nativo",
    "pdb_platinum": "Platina",
    "pdb_gold": "Ouro",
    "pdb_silver": "Prata",
    "pdb_bronze": "Bronze",
    "pdb_borked": "Não funciona",
    "pdb_pending": "Poucos relatos",
    "pdb_none": "Sem relatos",
    "pdb_reports": " · {0} relatos",
    "stream": "Transmitir do PC",
    "store": "Loja e análises",
    "save_prefix": "Salvo em ",
    "story": "História",
    "completionist": "100%",
    "achievements": "Conquistas",
    "save_frame": "captura do save",
    "last_achievement": "Última conquista",
    "pc_tab": "Do PC",
    "now": "Exibindo: {0}",
    "background": "Fundo: {0}",
    "game_live": "Fundo animado deste jogo",
    "no_video": "Este jogo só tem imagem; não há vídeo disponível",
    "version_now": "Versão instalada: {0}",
    "update_to": "Atualizar para {0}",
    "version_latest": "Última versão: {0}",
    "update_offline": "Não foi possível verificar. Sem internet?",
    "version_check": "Versão {0} · buscar atualizações",
    "charging": "Só carregando",
    "always": "Sempre",
    "off": "Desativado",
    "hub_status": "Do hub: {0} jogos",
    "synced": " · atualizado {0} ({1})",
    "not_synced": " · ainda não sincronizado",
    "reader_status": "\nLeitores de save no Deck: {0} jogos · Cache HLTB: {1}",
    "brightness": "Barra de brilho",
    "brightness_other": "O plugin Brightness Bar já cuida disso",
    "brightness_desc": "Exibida ao ajustar o brilho, inclusive durante jogos",
    "home_live": "Início: fundo animado",
    "home_live_desc": "Exibe vídeo e logotipo do jogo selecionado na tela inicial",
    "home_music": "Início: música do jogo",
    "home_music_desc": "Toca o tema do jogo selecionado ao navegar na biblioteca",
    "installed_first": "Início: instalados primeiro",
    "live_policy": "Fundo animado (padrão)",
    "live_policy_desc": "Para jogos sem escolha própria. Cerca de 0,4 W, pausado enquanto você joga.",
    "pdb_page": "ProtonDB nas páginas de jogo",
    "pdb_page_desc": "Compatibilidade Linux; selecione para ler relatos",
    "pdb_tiles": "ProtonDB nas capas",
    "pdb_tiles_desc": "Ao lado do selo do Steam Deck na biblioteca",
    "hub_music": "Música do hub",
    "hub_music_desc": "Usar temas escolhidos no Continue? com o Game Theme Music",
    "startup_movie": "Vídeo de inicialização do Steam",
    "startup_movie_desc": "Reproduz vídeo ao iniciar e ao entrar no Big Picture",
    "media_deferred": "A preparação continuará na tomada e sem jogo aberto.",
    "media_setup_failed": "Falha ao configurar o YouTube. Os fundos do Steam continuam ativos.",
    "preset": "Consumo de bateria",
    "preset_light": "Leve",
    "preset_balanced": "Equilibrado",
    "preset_maximum": "Máximo",
    "preset_desc": "Leve: imagem parada na bateria, sem vídeo no Início. Máximo: vídeo 1080p em tudo.",
    "bg_source": "Fonte do fundo animado",
    "source_for_game": "Fonte para este jogo",
    "source_steam": "Loja Steam",
    "source_youtube": "YouTube (experimental)",
    "source_recording": "Minhas gravações",
    "youtube_optin": "Procurar vídeos no YouTube",
    "youtube_desc": "Baixa o programa yt-dlp. Funciona melhor depois de configurar a música, que adiciona as ferramentas que faltam.",
    "recording_optin": "Usar Gravação em segundo plano do Steam",
    "recording_desc": "As gravações são preparadas só durante a recarga, nunca durante um jogo.",
    "disk_limit": "Limite do cache de vídeo",
    "clear_cache": "Limpar cache de fundos",
    "original_description": "sem tradução no Steam"
  },
  "zh-cn": {
    "library_tabs": "Continue? 库标签页",
    "library_tabs_desc": "本机已安装与来自电脑标签页。更改后请重新打开游戏库。",
    "library_tabs_conflict": "当前由 TabMaster 管理标签页。请先禁用它再启用 Continue? 标签页。",
    "library_installed": "已安装",
    "months": [
      "1月",
      "2月",
      "3月",
      "4月",
      "5月",
      "6月",
      "7月",
      "8月",
      "9月",
      "10月",
      "11月",
      "12月"
    ],
    "today": "今天",
    "yesterday": "昨天",
    "days": [
      "天",
      "天",
      "天"
    ],
    "weeks": [
      "周",
      "周",
      "周"
    ],
    "months_ago": [
      "个月",
      "个月",
      "个月"
    ],
    "years": [
      "年",
      "年",
      "年"
    ],
    "ago": "前",
    "hour_short": "小时",
    "bg_auto": "自动",
    "bg_trailer": "预告片",
    "bg_gameplay": "我的录像",
    "bg_image": "游戏图片",
    "bg_steam": "Steam 封面",
    "steam_stats": [
      "游玩时间",
      "最后运行",
      "所需空间",
      "最后运行",
      "已玩",
      "大小"
    ],
    "last_played": "最后运行",
    "played": "已玩",
    "space": "大小",
    "pdb_native": "原生 Linux",
    "pdb_platinum": "白金",
    "pdb_gold": "黄金",
    "pdb_silver": "白银",
    "pdb_bronze": "青铜",
    "pdb_borked": "无法运行",
    "pdb_pending": "报告较少",
    "pdb_none": "暂无报告",
    "pdb_reports": " · {0} 份报告",
    "stream": "从电脑串流",
    "store": "商店与评测",
    "save_prefix": "存档于 ",
    "story": "主线时长",
    "completionist": "全收集",
    "achievements": "成就",
    "save_frame": "存档画面",
    "last_achievement": "最新成就",
    "pc_tab": "来自电脑",
    "now": "当前：{0}",
    "background": "背景：{0}",
    "game_live": "此游戏的动态背景",
    "no_video": "此游戏仅有静图，暂无可用视频",
    "version_now": "已安装版本：{0}",
    "update_to": "更新至 {0}",
    "version_latest": "最新版本：{0}",
    "update_offline": "检查失败，是否处于离线状态？",
    "version_check": "版本 {0} · 检查更新",
    "charging": "仅充电时",
    "always": "始终开启",
    "off": "关闭",
    "hub_status": "来自 Hub：{0} 款游戏",
    "synced": " · 更新于 {0}（{1}）",
    "not_synced": " · 尚未同步",
    "reader_status": "\nDeck 存档读取器：{0} 款游戏 · HLTB 缓存：{1}",
    "brightness": "亮度条",
    "brightness_other": "当前由 Brightness Bar 插件接管",
    "brightness_desc": "调节亮度时显示（包含游戏内）",
    "home_live": "主页：动态游戏背景",
    "home_live_desc": "在主页背景显示所选游戏的视频与徽标",
    "home_music": "主页：游戏音乐",
    "home_music_desc": "浏览游戏库时播放所选游戏的主题曲",
    "installed_first": "主页：优先显示已安装游戏",
    "live_policy": "动态背景（默认）",
    "live_policy_desc": "用于没有单独设置的游戏。约 0.4 W，游玩时暂停。",
    "pdb_page": "游戏页显示 ProtonDB",
    "pdb_page_desc": "Linux 兼容性，选中可查看报告",
    "pdb_tiles": "库封面显示 ProtonDB",
    "pdb_tiles_desc": "显示在库中 Steam Deck 徽章旁",
    "hub_music": "来自 Hub 的音乐",
    "hub_music_desc": "将 Continue? 选中的主题曲用于 Game Theme Music",
    "startup_movie": "Steam 启动动画",
    "startup_movie_desc": "开机及进入大屏幕模式时播放动画",
    "media_deferred": "将在连接电源且未运行游戏时继续准备。",
    "media_setup_failed": "YouTube 准备失败，Steam 背景仍可正常使用。",
    "preset": "电量消耗",
    "preset_light": "轻量",
    "preset_balanced": "均衡",
    "preset_maximum": "极致",
    "preset_desc": "轻量：使用电池时显示静态图片，主页不播放视频。极致：全部使用 1080p 视频。",
    "bg_source": "动态背景来源",
    "source_for_game": "此游戏的背景来源",
    "source_steam": "Steam 商店",
    "source_youtube": "YouTube（实验性）",
    "source_recording": "我的游戏录像",
    "youtube_optin": "在 YouTube 上查找视频",
    "youtube_desc": "下载 yt-dlp 程序。设置音乐后会补齐所需工具，更加稳定。",
    "recording_optin": "使用 Steam 后台录制",
    "recording_desc": "仅在充电时处理录像，游戏运行时绝不处理。",
    "disk_limit": "视频缓存上限",
    "clear_cache": "清除背景缓存",
    "original_description": "Steam 上没有译文"
  }
};

Object.assign(I18N.ru, {
  hide_launch_notice: "Скрывать подсказку о раскладке при запуске игры", music_provider: "Кто играет музыку",
  music_auto: "Авто", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "Собрать отчёт для разработчика", report_description: "Сначала покажет, что попадёт в файл, потом сохранит ZIP, который можно приложить к сообщению на GitHub.",
  report_title: "Проверка отчёта", report_privacy: "В ZIP попадёт только текст ниже: версии, язык, настройки, конец журнала, установленные игры и прочитались ли их сохранения, состояние кеша. Самих сохранений, картинок и музыки там нет. Имена, личные папки и Steam ID скрыты. Просмотри текст перед сохранением.",
  report_save: "Сохранить ZIP", report_saved: "Сохранено: {0}/{1}", report_failed: "Не удалось собрать или сохранить отчёт: {0}",
  report_busy: "Собираем отчёт…", dialog_cancel: "Отмена", dialog_accept: "Разрешить", consent_title: "Разрешить yt-dlp?",
  consent_youtube: "Continue? скачает программу yt-dlp, проверит её контрольную сумму и будет искать на YouTube трейлеры игр, которые ты открываешь. Выключить можно в этом же меню.",
});
Object.assign(I18N.en, {
  hide_launch_notice: "Hide the controller layout hint when a game starts", music_provider: "Music player",
  music_auto: "Automatic", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "Collect a developer report", report_description: "First shows what goes into the file, then saves a ZIP you can attach to your message on GitHub.",
  report_title: "Review the report", report_privacy: "Only the text below goes into the ZIP: versions, language, settings, the end of the log, installed games and whether their saves could be read, the state of the cache. No saves, pictures or music. Names, personal folders and Steam IDs are hidden. Review it before saving.",
  report_save: "Save ZIP", report_saved: "Saved: {0}/{1}", report_failed: "Could not collect or save the report: {0}",
  report_busy: "Collecting report…", dialog_cancel: "Cancel", dialog_accept: "Allow", consent_title: "Allow yt-dlp?",
  consent_youtube: "Continue? will download the yt-dlp program, check its checksum and look on YouTube for trailers of the games you open. You can switch this off in the same menu.",
});
Object.assign(I18N.uk, {
  hide_launch_notice: "Приховувати підказку про розкладку під час запуску гри", music_provider: "Хто відтворює музику",
  music_auto: "Авто", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "Зібрати звіт для розробника", report_description: "Спершу покаже, що потрапить у файл, потім збереже ZIP, який можна додати до повідомлення на GitHub.",
  report_title: "Перевірка звіту", report_privacy: "До ZIP потрапить лише текст нижче: версії, мова, налаштування, кінець журналу, встановлені ігри та чи прочиталися їхні збереження, стан кешу. Самих збережень, зображень і музики там немає. Імена, особисті теки та Steam ID приховано. Переглянь текст перед збереженням.",
  report_save: "Зберегти ZIP", report_saved: "Збережено: {0}/{1}", report_failed: "Не вдалося зібрати або зберегти звіт: {0}",
  report_busy: "Збираємо звіт…", dialog_cancel: "Скасувати", dialog_accept: "Дозволити", consent_title: "Дозволити yt-dlp?",
  consent_youtube: "Continue? завантажить програму yt-dlp, перевірить її контрольну суму й шукатиме на YouTube трейлери ігор, які ти відкриваєш. Вимкнути можна в цьому ж меню.",
});
Object.assign(I18N.de, {
  hide_launch_notice: "Hinweis zum Controller-Layout beim Spielstart ausblenden", music_provider: "Musikplayer",
  music_auto: "Automatisch", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "Entwicklerbericht erstellen", report_description: "Zeigt zuerst, was in die Datei kommt, und speichert dann eine ZIP-Datei für deine Meldung auf GitHub.",
  report_title: "Bericht prüfen", report_privacy: "In die ZIP-Datei kommt nur der Text unten: Versionen, Sprache, Einstellungen, das Ende des Protokolls, installierte Spiele und ob ihre Spielstände lesbar waren, Zustand des Caches. Keine Spielstände, Bilder oder Musik. Namen, persönliche Ordner und Steam-IDs sind ausgeblendet. Sieh den Text vor dem Speichern durch.",
  report_save: "ZIP speichern", report_saved: "Gespeichert: {0}/{1}", report_failed: "Bericht konnte nicht erstellt oder gespeichert werden: {0}",
  report_busy: "Bericht wird erstellt…", dialog_cancel: "Abbrechen", dialog_accept: "Erlauben", consent_title: "yt-dlp erlauben?",
  consent_youtube: "Continue? lädt das Programm yt-dlp, prüft dessen Prüfsumme und sucht auf YouTube nach Trailern der Spiele, die du öffnest. Im selben Menü lässt sich das wieder ausschalten.",
});
Object.assign(I18N.es, {
  hide_launch_notice: "Ocultar el aviso de disposición del mando al iniciar un juego", music_provider: "Reproductor de música",
  music_auto: "Automático", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "Crear informe para el desarrollador", report_description: "Primero muestra lo que va en el archivo y luego guarda un ZIP que puedes adjuntar a tu mensaje en GitHub.",
  report_title: "Revisar el informe", report_privacy: "En el ZIP entra solo el texto de abajo: versiones, idioma, ajustes, final del registro, juegos instalados y si se pudieron leer sus partidas, estado de la caché. Sin partidas, imágenes ni música. Los nombres, las carpetas personales y los Steam ID están ocultos. Revisa el texto antes de guardar.",
  report_save: "Guardar ZIP", report_saved: "Guardado: {0}/{1}", report_failed: "No se pudo crear ni guardar el informe: {0}",
  report_busy: "Recopilando informe…", dialog_cancel: "Cancelar", dialog_accept: "Permitir", consent_title: "¿Permitir yt-dlp?",
  consent_youtube: "Continue? descargará el programa yt-dlp, comprobará su suma de verificación y buscará en YouTube tráileres de los juegos que abras. Puedes desactivarlo en este mismo menú.",
});
Object.assign(I18N["pt-br"], {
  hide_launch_notice: "Ocultar o aviso de layout do controle ao iniciar um jogo", music_provider: "Reprodutor de música",
  music_auto: "Automático", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "Coletar relatório de diagnóstico", report_description: "Primeiro mostra o que vai no arquivo e depois salva um ZIP que você pode anexar à mensagem no GitHub.",
  report_title: "Revisar relatório", report_privacy: "Só o texto abaixo entra no ZIP: versões, idioma, configurações, fim do registro, jogos instalados e se os saves deles puderam ser lidos, estado do cache. Nenhum save, imagem ou música. Nomes, pastas pessoais e Steam IDs ficam ocultos. Confira o texto antes de salvar.",
  report_save: "Salvar ZIP", report_saved: "Salvo: {0}/{1}", report_failed: "Não foi possível coletar ou salvar o relatório: {0}",
  report_busy: "Coletando relatório…", dialog_cancel: "Cancelar", dialog_accept: "Permitir", consent_title: "Permitir yt-dlp?",
  consent_youtube: "O Continue? baixará o programa yt-dlp, conferirá a soma de verificação e procurará no YouTube trailers dos jogos que você abrir. Dá para desligar neste mesmo menu.",
});
Object.assign(I18N["zh-cn"], {
  hide_launch_notice: "启动游戏时隐藏手柄布局提示", music_provider: "音乐播放器",
  music_auto: "自动", music_theme: "Game Theme Music", music_continue: "Continue?",
  report_collect: "收集开发者报告", report_description: "先显示文件内容，再保存 ZIP，可附在 GitHub 反馈中。",
  report_title: "查看报告", report_privacy: "ZIP 只包含下方文字：版本、语言、设置、日志末尾、已安装的游戏及其存档能否读取、缓存状态。不含存档、图片或音乐。姓名、个人文件夹和 Steam ID 均已隐藏。保存前请先查看。",
  report_save: "保存 ZIP", report_saved: "已保存：{0}/{1}", report_failed: "无法收集或保存报告：{0}",
  report_busy: "正在收集报告…", dialog_cancel: "取消", dialog_accept: "允许", consent_title: "允许下载 yt-dlp？",
  consent_youtube: "Continue? 会下载 yt-dlp 程序并核对校验和，然后在 YouTube 上查找你打开的游戏的预告片。可在同一菜单中关闭。",
});
// Universal card + resume notes i18n
Object.assign(I18N.ru, { resume_note_label: "Моя заметка", resume_note_placeholder: "На чём остановился…", resume_note_add: "Добавить заметку", resume_note_edit: "Изменить", resume_note_save: "Сохранить", resume_note_clear: "Удалить", controls_label: "Управление / подсказки", controls_placeholder: "LT/RT — прицел/выстрел…", universal_playtime: "Наиграно", universal_facts_toggle: "Данные Steam", universal_facts_desc: "Последнее и следующее достижение, последний скриншот, кнопки контроллера и время в игре.", universal_screenshot_label: "Скриншоты Steam" });
Object.assign(I18N.en, { resume_note_label: "My note", resume_note_placeholder: "Where I left off…", resume_note_add: "Add note", resume_note_edit: "Edit", resume_note_save: "Save", resume_note_clear: "Clear", controls_label: "Controls / keybinds", controls_placeholder: "LT/RT — aim/fire…", universal_playtime: "Playtime", universal_facts_toggle: "Data from Steam", universal_facts_desc: "The latest and the next achievement, the last screenshot, controls and playtime.", universal_screenshot_label: "Steam screenshots" });
Object.assign(I18N.uk, { resume_note_label: "Моя нотатка", resume_note_placeholder: "На чому зупинився…", resume_note_add: "Додати нотатку", resume_note_edit: "Змінити", resume_note_save: "Зберегти", resume_note_clear: "Видалити", controls_label: "Керування / підказки", controls_placeholder: "LT/RT — приціл/постріл…", universal_playtime: "Зіграно", universal_facts_toggle: "Дані Steam", universal_facts_desc: "Останнє й наступне досягнення, останній знімок екрана, кнопки контролера й час у грі.", universal_screenshot_label: "Знімки екрана Steam" });
Object.assign(I18N.de, { resume_note_label: "Meine Notiz", resume_note_placeholder: "Wo ich aufgehört habe…", resume_note_add: "Notiz hinzufügen", resume_note_edit: "Bearbeiten", resume_note_save: "Speichern", resume_note_clear: "Löschen", controls_label: "Steuerung / Tasten", controls_placeholder: "LT/RT — Zielen/Schießen…", universal_playtime: "Spielzeit", universal_facts_toggle: "Daten aus Steam", universal_facts_desc: "Die letzte und die nächste Errungenschaft, der letzte Screenshot, die Steuerung und die Spielzeit.", universal_screenshot_label: "Steam-Screenshots" });
Object.assign(I18N.es, { resume_note_label: "Mi nota", resume_note_placeholder: "Donde lo dejé…", resume_note_add: "Añadir nota", resume_note_edit: "Editar", resume_note_save: "Guardar", resume_note_clear: "Borrar", controls_label: "Controles / teclas", controls_placeholder: "LT/RT — apuntar/disparar…", universal_playtime: "Tiempo jugado", universal_facts_toggle: "Datos de Steam", universal_facts_desc: "El último logro y el siguiente, la última captura, los controles y el tiempo de juego.", universal_screenshot_label: "Capturas de Steam" });
Object.assign(I18N["pt-br"], { resume_note_label: "Minha nota", resume_note_placeholder: "Onde eu parei…", resume_note_add: "Adicionar nota", resume_note_edit: "Editar", resume_note_save: "Salvar", resume_note_clear: "Limpar", controls_label: "Controles / teclas", controls_placeholder: "LT/RT — mirar/atirar…", universal_playtime: "Tempo jogado", universal_facts_toggle: "Dados do Steam", universal_facts_desc: "A última conquista e a próxima, a última captura, os controles e o tempo de jogo.", universal_screenshot_label: "Capturas do Steam" });
Object.assign(I18N["zh-cn"], { resume_note_label: "我的备注", resume_note_placeholder: "上次停在哪里…", resume_note_add: "添加备注", resume_note_edit: "编辑", resume_note_save: "保存", resume_note_clear: "清除", controls_label: "操控 / 按键", controls_placeholder: "LT/RT — 瞄准/射击…", universal_playtime: "游玩时长", universal_facts_toggle: "Steam 数据", universal_facts_desc: "最新与下一个成就、最近截图、手柄按键和游戏时间。", universal_screenshot_label: "Steam 截图" });
// Explicit local export and PC updates. All status output uses React text nodes.
Object.assign(I18N.en, {resume_note_placeholder:"Where you left off, next objective, or controls (e.g. RB = parry)...",collect_save:"Collect save for game request",bundle_collecting:"Collecting local saves…",bundle_saved:"Saved {0} · {1} files. Review it, then share in GitHub Discussions #6.",bundle_no_saves:"No saves found. Save in the game once and try again.",bundle_failed:"Could not collect saves. Check output permissions and whether a bundle already exists.",install_update:"Install update",update_installing:"Downloading and verifying update…",update_failed:"Update could not be installed. Your previous installation is kept; try again.",update_restart:"Update prepared. Continue? is restarting…"});
Object.assign(I18N.ru, {resume_note_placeholder:"Где остановился, следующая цель или управление (например, RB = парирование)...",collect_save:"Собрать сохранение для заявки на игру",bundle_collecting:"Собираем локальные сохранения…",bundle_saved:"Сохранён {0} · файлов: {1}. Проверь архив и поделись в GitHub Discussions #6.",bundle_no_saves:"Сохранения не найдены. Сохранись в игре и попробуй ещё раз.",bundle_failed:"Не удалось собрать сохранения. Проверь права на запись и нет ли уже такого архива.",install_update:"Установить обновление",update_installing:"Загружаем и проверяем обновление…",update_failed:"Не удалось установить обновление. Прежняя установка сохранена; попробуй ещё раз.",update_restart:"Обновление подготовлено. Continue? перезапускается…"});
Object.assign(I18N.uk, {resume_note_placeholder:"Де зупинився, наступна ціль або керування (наприклад, RB = парирування)...",collect_save:"Зібрати збереження для заявки на гру",bundle_collecting:"Збираємо локальні збереження…",bundle_saved:"Збережено {0} · файлів: {1}. Перевір архів і поділися в GitHub Discussions #6.",bundle_no_saves:"Збережень не знайдено. Збережися в грі та спробуй ще раз.",bundle_failed:"Не вдалося зібрати збереження. Перевір права на запис і чи немає вже такого архіву.",install_update:"Встановити оновлення",update_installing:"Завантажуємо й перевіряємо оновлення…",update_failed:"Не вдалося встановити оновлення. Попереднє встановлення збережено; спробуй ще раз.",update_restart:"Оновлення підготовлено. Continue? перезапускається…"});
Object.assign(I18N.de, {resume_note_placeholder:"Letzter Stand, nächstes Ziel oder Steuerung (z. B. RB = Parieren)...",collect_save:"Spielstand für Spielanfrage sammeln",bundle_collecting:"Lokale Spielstände werden gesammelt…",bundle_saved:"{0} gespeichert · {1} Dateien. Archiv prüfen und in GitHub Discussions #6 teilen.",bundle_no_saves:"Keine Spielstände gefunden. Speichere einmal im Spiel und versuche es erneut.",bundle_failed:"Spielstände konnten nicht gesammelt werden. Schreibrechte und vorhandene Archive prüfen.",install_update:"Update installieren",update_installing:"Update wird geladen und geprüft…",update_failed:"Update fehlgeschlagen. Die vorherige Installation bleibt erhalten. Bitte erneut versuchen.",update_restart:"Update vorbereitet. Continue? startet neu…"});
Object.assign(I18N.es, {resume_note_placeholder:"Dónde lo dejaste, próximo objetivo o controles (p. ej., RB = parar ataque)...",collect_save:"Recopilar partida para solicitar un juego",bundle_collecting:"Recopilando partidas locales…",bundle_saved:"Guardado {0} · {1} archivos. Revísalo y compártelo en GitHub Discussions #6.",bundle_no_saves:"No se encontraron partidas. Guarda una vez en el juego e inténtalo de nuevo.",bundle_failed:"No se pudieron recopilar las partidas. Revisa los permisos y si el archivo ya existe.",install_update:"Instalar actualización",update_installing:"Descargando y verificando la actualización…",update_failed:"No se pudo instalar. Se conserva la instalación anterior; vuelve a intentarlo.",update_restart:"Actualización preparada. Continue? se está reiniciando…"});
Object.assign(I18N['pt-br'], {resume_note_placeholder:"Onde parou, próximo objetivo ou controles (ex.: RB = aparar)...",collect_save:"Coletar save para solicitar um jogo",bundle_collecting:"Coletando saves locais…",bundle_saved:"Salvo {0} · {1} arquivos. Confira e compartilhe no GitHub Discussions #6.",bundle_no_saves:"Nenhum save encontrado. Salve uma vez no jogo e tente de novo.",bundle_failed:"Não foi possível coletar os saves. Verifique as permissões e se o arquivo já existe.",install_update:"Instalar atualização",update_installing:"Baixando e verificando atualização…",update_failed:"Não foi possível instalar. A instalação anterior foi mantida; tente novamente.",update_restart:"Atualização preparada. O Continue? está reiniciando…"});
Object.assign(I18N['zh-cn'], {resume_note_placeholder:"上次进度、下个目标或操作提示（如 RB = 招架）...",collect_save:"为游戏支持请求收集存档",bundle_collecting:"正在收集本地存档…",bundle_saved:"已保存 {0} · {1} 个文件。检查后请分享到 GitHub Discussions #6。",bundle_no_saves:"未找到存档。请先在游戏中存档一次，然后重试。",bundle_failed:"无法收集存档。请检查写入权限以及是否已有同名压缩包。",install_update:"安装更新",update_installing:"正在下载并验证更新…",update_failed:"无法安装更新。已保留原安装，请重试。",update_restart:"更新已准备好。Continue? 正在重新启动…"});
let LANGUAGE = "ru";
function steamLang(value) {
  const v = String(value || "").trim().toLowerCase().replace(/_/g, "-");
  const map = {
    russian: "ru", ukrainian: "uk", english: "en",
    german: "de", deutsch: "de",
    spanish: "es", latam: "es",
    brazilian: "pt-br", portuguese: "pt-br", "pt-br": "pt-br",
    schinese: "zh-cn", tchinese: "zh-cn", "zh-cn": "zh-cn", "zh-hans": "zh-cn"
  };
  if (map[v]) return map[v];
  const prefix = /^(ru|uk|en|de|es|pt|zh)(?:-|$)/.exec(v)?.[1];
  return ({ ru: "ru", uk: "uk", en: "en", de: "de", es: "es", pt: "pt-br", zh: "zh-cn" })[prefix] || "en";
}
function t(key, ...args) {
  const dict = I18N[LANGUAGE] || I18N.en;
  const value = dict[key];
  if (value === undefined) throw new Error("Unknown interface key: " + key);
  return typeof value === "string" ? value.replace(/\{(\d+)\}/g, (_, i) => String(args[i] ?? "")) : value;
}
function plural(n, one, few, many) {
  if (LANGUAGE === "ru" || LANGUAGE === "uk") {
    const m10 = n % 10, m100 = n % 100;
    return m10 === 1 && m100 !== 11 ? one : (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20) ? few : many);
  }
  return n === 1 ? one : many;
}
const MONTHS = Object.fromEntries(Object.entries(I18N).map(([k, v]) => [k, v.months]));
function dateRu(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const months = MONTHS[LANGUAGE] || MONTHS.en;
  if (LANGUAGE === "zh-cn") return `${d.getFullYear() !== now.getFullYear() ? d.getFullYear() + "年" : ""}${months[d.getMonth()]}${d.getDate()}日`;
  return `${d.getDate()} ${months[d.getMonth()]}${d.getFullYear() !== now.getFullYear() ? " " + d.getFullYear() : ""}`;
}
function ago(ts) {
  const days = Math.floor((Date.now() / 1000 - ts) / 86400);
  if (days <= 0) return t("today");
  if (days === 1) return t("yesterday");
  const shown = (n, key) => LANGUAGE === "zh-cn" ? `${n} ${plural(n, ...t(key))}${t("ago")}`
    : (LANGUAGE === "de" || LANGUAGE === "es" || LANGUAGE === "pt-br"
      ? `${t("ago")} ${n} ${plural(n, ...t(key))}`
      : `${n} ${plural(n, ...t(key))} ${t("ago")}`);
  if (days < 14) return shown(days, "days");
  if (days < 60) return shown(Math.round(days / 7), "weeks");
  if (days < 365) return shown(Math.round(days / 30), "months_ago");
  return shown(Math.round(days / 365), "years");
}
const intlLocale = () => ({ ru: "ru-RU", en: "en-US", uk: "uk-UA", de: "de-DE", es: "es-ES", "pt-br": "pt-BR", "zh-cn": "zh-CN" }[LANGUAGE] || "en-US");
const withUnit = (n, unit) => Number(n).toLocaleString(intlLocale(), { style: "unit", unit, unitDisplay: "short", maximumFractionDigits: 1 });   // "2 GB", "2 ГБ"
const hours = v => (Math.round(v * 10) / 10).toLocaleString(intlLocale());
Object.assign(I18N["en"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "TEKKEN 8 ranked card (Wavu Wank)", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "Your Tekken ID is sent to the public site wank.wavu.wiki, at most every 30 minutes.", "tekken_wavu_refresh": "Refresh ranked card", "tekken_wavu_source": "Wavu Wank (ranked replays)", "tekken_wavu_stale": "Cached data; refresh unavailable", "tekken_wavu_unavailable": "Ranked replay data is unavailable"});
Object.assign(I18N["ru"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Рейтинговая карточка TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "Твой Tekken ID отправляется на открытый сайт wank.wavu.wiki, не чаще раза в 30 минут.", "tekken_wavu_refresh": "Обновить рейтинговую карточку", "tekken_wavu_source": "Wavu Wank (рейтинговые повторы)", "tekken_wavu_stale": "Данные из кеша; обновление недоступно", "tekken_wavu_unavailable": "Данные рейтинговых повторов недоступны"});
Object.assign(I18N["uk"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Рейтингова картка TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "Твій Tekken ID надсилається на відкритий сайт wank.wavu.wiki, не частіше ніж раз на 30 хвилин.", "tekken_wavu_refresh": "Оновити рейтингову картку", "tekken_wavu_source": "Wavu Wank (рейтингові повтори)", "tekken_wavu_stale": "Дані з кешу; оновлення недоступне", "tekken_wavu_unavailable": "Дані рейтингових повторів недоступні"});
Object.assign(I18N["de"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "TEKKEN 8 Ranglistenkarte (Wavu Wank)", "tekken_wavu_id": "Tekken-ID", "tekken_wavu_privacy": "Deine Tekken ID wird an die öffentliche Seite wank.wavu.wiki gesendet, höchstens alle 30 Minuten.", "tekken_wavu_refresh": "Ranglistenkarte aktualisieren", "tekken_wavu_source": "Wavu Wank (Ranglisten-Replays)", "tekken_wavu_stale": "Gespeicherte Daten; Aktualisierung nicht verfügbar", "tekken_wavu_unavailable": "Ranglisten-Replaydaten sind nicht verfügbar"});
Object.assign(I18N["es"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Tarjeta clasificatoria de TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "ID de Tekken", "tekken_wavu_privacy": "Tu Tekken ID se envía al sitio público wank.wavu.wiki, como máximo cada 30 minutos.", "tekken_wavu_refresh": "Actualizar tarjeta clasificatoria", "tekken_wavu_source": "Wavu Wank (repeticiones clasificatorias)", "tekken_wavu_stale": "Datos en caché; actualización no disponible", "tekken_wavu_unavailable": "Datos de repeticiones clasificatorias no disponibles"});
Object.assign(I18N["pt-br"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Cartão ranqueado de TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "ID de Tekken", "tekken_wavu_privacy": "Seu Tekken ID é enviado ao site público wank.wavu.wiki, no máximo a cada 30 minutos.", "tekken_wavu_refresh": "Atualizar cartão ranqueado", "tekken_wavu_source": "Wavu Wank (replays ranqueados)", "tekken_wavu_stale": "Dados em cache; atualização indisponível", "tekken_wavu_unavailable": "Dados de replays ranqueados indisponíveis"});
Object.assign(I18N["zh-cn"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "TEKKEN 8 排名卡片（Wavu Wank）", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "你的 Tekken ID 会发送到公开网站 wank.wavu.wiki，最多每 30 分钟一次。", "tekken_wavu_refresh": "刷新排名卡片", "tekken_wavu_source": "Wavu Wank（排名赛回放）", "tekken_wavu_stale": "缓存数据；暂时无法刷新", "tekken_wavu_unavailable": "排名赛回放数据不可用"});
Object.assign(I18N.en, {sfw_mode:"No card or video in adult games",universal_clip_label:"Steam clip",universal_recording_markers:"{0} timeline markers",universal_recording_clips:"{0} clips"});
Object.assign(I18N.ru, {sfw_mode:"Без карточки и видео в играх для взрослых",universal_clip_label:"Клип Steam",universal_recording_markers:"меток на записи: {0}",universal_recording_clips:"клипов: {0}"});
Object.assign(I18N.uk, {sfw_mode:"Без картки й відео в іграх для дорослих",universal_clip_label:"Кліп Steam",universal_recording_markers:"міток на записі: {0}",universal_recording_clips:"кліпів: {0}"});
Object.assign(I18N.de, {sfw_mode:"Keine Karte und kein Video in Spielen ab 18",universal_clip_label:"Steam-Clip",universal_recording_markers:"{0} Aufnahme-Marken",universal_recording_clips:"{0} Clips"});
Object.assign(I18N.es, {sfw_mode:"Sin tarjeta ni vídeo en juegos para adultos",universal_clip_label:"Clip de Steam",universal_recording_markers:"{0} marcadores de grabación",universal_recording_clips:"{0} clips"});
Object.assign(I18N["pt-br"], {sfw_mode:"Sem cartão nem vídeo em jogos adultos",universal_clip_label:"Clipe do Steam",universal_recording_markers:"{0} marcadores de gravação",universal_recording_clips:"{0} clipes"});
Object.assign(I18N["zh-cn"], {sfw_mode:"成人游戏不显示卡片和视频",universal_clip_label:"Steam 录屏片段",universal_recording_markers:"{0} 个录屏标记",universal_recording_clips:"{0} 个片段"});
Object.assign(I18N.en, {profile_sync_title:"Card settings: PC ↔ Deck",profile_sync_desc:"Hidden fields and their order go to the other device through a file or over Wi-Fi. Saves, Steam IDs and keys are never included.",profile_export:"Save to a file",profile_import:"Take from a file",profile_import_confirm:"Merge",profile_exported:"Saved: {0}/{1}. Card settings: {3}, notes: {2}.",profile_preview:"Found {0}/{1}. Card settings: {3}, notes: {2}.",profile_imported:"Merged. Card settings: {1}, notes: {0}.",profile_not_found:"No continue-profile*.json found in Desktop or Downloads.",profile_changed:"The file has changed since then. Take it again.",profile_failed:"It did not work. Check the file in Desktop or Downloads."});
Object.assign(I18N.ru, {profile_sync_title:"Настройки карточек: ПК ↔ Deck",profile_sync_desc:"Скрытые поля и их порядок передаются на другое устройство файлом или по Wi-Fi. Сохранений, Steam ID и ключей там нет.",profile_export:"Сохранить в файл",profile_import:"Взять из файла",profile_import_confirm:"Объединить",profile_exported:"Сохранено: {0}/{1}. Настроек карточек: {3}, заметок: {2}.",profile_preview:"Найден {0}/{1}. Настроек карточек: {3}, заметок: {2}.",profile_imported:"Объединено. Настроек карточек: {1}, заметок: {0}.",profile_not_found:"На рабочем столе и в загрузках нет файла continue-profile*.json.",profile_changed:"Файл с тех пор изменился. Возьми его ещё раз.",profile_failed:"Не получилось. Проверь файл на рабочем столе или в загрузках."});
Object.assign(I18N.uk, {profile_sync_title:"Налаштування карток: ПК ↔ Deck",profile_sync_desc:"Приховані поля та їхній порядок передаються на інший пристрій файлом або через Wi-Fi. Збережень, Steam ID і ключів там немає.",profile_export:"Зберегти у файл",profile_import:"Узяти з файлу",profile_import_confirm:"Об'єднати",profile_exported:"Збережено: {0}/{1}. Налаштувань карток: {3}, нотаток: {2}.",profile_preview:"Знайдено {0}/{1}. Налаштувань карток: {3}, нотаток: {2}.",profile_imported:"Об'єднано. Налаштувань карток: {1}, нотаток: {0}.",profile_not_found:"На робочому столі та в завантаженнях немає файлу continue-profile*.json.",profile_changed:"Файл відтоді змінився. Візьми його ще раз.",profile_failed:"Не вийшло. Перевір файл на робочому столі або в завантаженнях."});
Object.assign(I18N.de, {profile_sync_title:"Karteneinstellungen: PC ↔ Deck",profile_sync_desc:"Ausgeblendete Felder und ihre Reihenfolge gelangen per Datei oder WLAN auf das andere Gerät. Spielstände, Steam-IDs und Schlüssel sind nie dabei.",profile_export:"In Datei speichern",profile_import:"Aus Datei übernehmen",profile_import_confirm:"Zusammenführen",profile_exported:"Gespeichert: {0}/{1}. Karteneinstellungen: {3}, Notizen: {2}.",profile_preview:"Gefunden: {0}/{1}. Karteneinstellungen: {3}, Notizen: {2}.",profile_imported:"Zusammengeführt. Karteneinstellungen: {1}, Notizen: {0}.",profile_not_found:"Keine continue-profile*.json auf Desktop oder in Downloads gefunden.",profile_changed:"Die Datei hat sich seitdem geändert. Übernimm sie erneut.",profile_failed:"Das hat nicht geklappt. Prüfe die Datei auf dem Desktop oder in den Downloads."});
Object.assign(I18N.es, {profile_sync_title:"Ajustes de tarjetas: PC ↔ Deck",profile_sync_desc:"Los campos ocultos y su orden pasan al otro dispositivo en un archivo o por Wi-Fi. Nunca incluye partidas, Steam ID ni claves.",profile_export:"Guardar en un archivo",profile_import:"Tomar de un archivo",profile_import_confirm:"Combinar",profile_exported:"Guardado: {0}/{1}. Ajustes de tarjetas: {3}, notas: {2}.",profile_preview:"Encontrado: {0}/{1}. Ajustes de tarjetas: {3}, notas: {2}.",profile_imported:"Combinado. Ajustes de tarjetas: {1}, notas: {0}.",profile_not_found:"No se encontró continue-profile*.json en el Escritorio ni en Descargas.",profile_changed:"El archivo ha cambiado. Tómalo de nuevo.",profile_failed:"No ha funcionado. Revisa el archivo en el Escritorio o en Descargas."});
Object.assign(I18N["pt-br"], {profile_sync_title:"Ajustes dos cartões: PC ↔ Deck",profile_sync_desc:"Os campos ocultos e a ordem vão para o outro dispositivo em um arquivo ou pelo Wi-Fi. Saves, Steam IDs e chaves nunca são incluídos.",profile_export:"Salvar em um arquivo",profile_import:"Carregar de um arquivo",profile_import_confirm:"Mesclar",profile_exported:"Salvo: {0}/{1}. Ajustes de cartões: {3}, notas: {2}.",profile_preview:"Encontrado: {0}/{1}. Ajustes de cartões: {3}, notas: {2}.",profile_imported:"Mesclado. Ajustes de cartões: {1}, notas: {0}.",profile_not_found:"Nenhum continue-profile*.json encontrado na Área de Trabalho ou em Downloads.",profile_changed:"O arquivo mudou desde então. Carregue-o de novo.",profile_failed:"Não deu certo. Confira o arquivo na Área de Trabalho ou em Downloads."});
Object.assign(I18N["zh-cn"], {profile_sync_title:"卡片设置：PC ↔ Deck",profile_sync_desc:"隐藏的字段及其顺序可通过文件或 Wi-Fi 传到另一台设备，绝不包含存档、Steam ID 或密钥。",profile_export:"保存到文件",profile_import:"从文件读取",profile_import_confirm:"合并",profile_exported:"已保存：{0}/{1}。卡片设置 {3} 项，备注 {2} 条。",profile_preview:"找到 {0}/{1}。卡片设置 {3} 项，备注 {2} 条。",profile_imported:"已合并。卡片设置 {1} 项，备注 {0} 条。",profile_not_found:"在桌面或“下载”文件夹中未找到 continue-profile*.json。",profile_changed:"文件已更改，请重新读取。",profile_failed:"未能完成。请检查桌面或“下载”文件夹中的文件。"});
Object.assign(I18N.en, {lan_share:"Share over Wi-Fi",lan_stop:"Stop sharing",lan_receive:"Receive over Wi-Fi",lan_sharing_info:"Address: {0} · PIN: {1} · {2} s left",lan_addr_label:"Address of the other device",lan_pin_label:"6-digit PIN",lan_preview_btn:"Connect",lan_preview_msg:"{0}. Card settings: {2}, notes: {1}.",lan_err_addr:"Type the address shown on the other device.",lan_err_pin:"Wrong PIN.",lan_err_locked:"Too many wrong PINs. The other device has stopped sharing.",lan_err_expired:"The time is up or the settings were already taken. Start sharing again.",lan_err_unreachable:"The other device does not answer. Check the address, the Wi-Fi and the firewall."});
Object.assign(I18N.ru, {lan_share:"Поделиться по Wi-Fi",lan_stop:"Прекратить раздачу",lan_receive:"Принять по Wi-Fi",lan_sharing_info:"Адрес: {0} · PIN: {1} · осталось {2} с",lan_addr_label:"Адрес другого устройства",lan_pin_label:"6-значный PIN",lan_preview_btn:"Подключиться",lan_preview_msg:"{0}. Настроек карточек: {2}, заметок: {1}.",lan_err_addr:"Введи адрес, который показывает другое устройство.",lan_err_pin:"Неверный PIN.",lan_err_locked:"Слишком много неверных PIN. Другое устройство прекратило раздачу.",lan_err_expired:"Время вышло, или настройки уже забрали. Начни раздачу заново.",lan_err_unreachable:"Другое устройство не отвечает. Проверь адрес, Wi-Fi и брандмауэр."});
Object.assign(I18N.uk, {lan_share:"Поділитися через Wi-Fi",lan_stop:"Припинити роздачу",lan_receive:"Прийняти через Wi-Fi",lan_sharing_info:"Адреса: {0} · PIN: {1} · лишилося {2} с",lan_addr_label:"Адреса іншого пристрою",lan_pin_label:"6-значний PIN",lan_preview_btn:"Під'єднатися",lan_preview_msg:"{0}. Налаштувань карток: {2}, нотаток: {1}.",lan_err_addr:"Введи адресу, яку показує інший пристрій.",lan_err_pin:"Неправильний PIN.",lan_err_locked:"Забагато неправильних PIN. Інший пристрій припинив роздачу.",lan_err_expired:"Час вийшов, або налаштування вже забрали. Почни роздачу знову.",lan_err_unreachable:"Інший пристрій не відповідає. Перевір адресу, Wi-Fi і брандмауер."});
Object.assign(I18N.de, {lan_share:"Über WLAN teilen",lan_stop:"Teilen beenden",lan_receive:"Über WLAN empfangen",lan_sharing_info:"Adresse: {0} · PIN: {1} · noch {2} s",lan_addr_label:"Adresse des anderen Geräts",lan_pin_label:"6-stellige PIN",lan_preview_btn:"Verbinden",lan_preview_msg:"{0}. Karteneinstellungen: {2}, Notizen: {1}.",lan_err_addr:"Gib die Adresse ein, die das andere Gerät zeigt.",lan_err_pin:"Falsche PIN.",lan_err_locked:"Zu viele falsche PINs. Das andere Gerät teilt nicht mehr.",lan_err_expired:"Die Zeit ist um oder die Einstellungen wurden schon abgeholt. Starte das Teilen neu.",lan_err_unreachable:"Das andere Gerät antwortet nicht. Prüfe Adresse, WLAN und Firewall."});
Object.assign(I18N.es, {lan_share:"Compartir por Wi-Fi",lan_stop:"Dejar de compartir",lan_receive:"Recibir por Wi-Fi",lan_sharing_info:"Dirección: {0} · PIN: {1} · quedan {2} s",lan_addr_label:"Dirección del otro dispositivo",lan_pin_label:"PIN de 6 dígitos",lan_preview_btn:"Conectar",lan_preview_msg:"{0}. Ajustes de tarjetas: {2}, notas: {1}.",lan_err_addr:"Escribe la dirección que muestra el otro dispositivo.",lan_err_pin:"PIN incorrecto.",lan_err_locked:"Demasiados PIN incorrectos. El otro dispositivo ha dejado de compartir.",lan_err_expired:"Se acabó el tiempo o los ajustes ya se recogieron. Vuelve a compartir.",lan_err_unreachable:"El otro dispositivo no responde. Revisa la dirección, el Wi-Fi y el cortafuegos."});
Object.assign(I18N["pt-br"], {lan_share:"Compartilhar via Wi-Fi",lan_stop:"Parar de compartilhar",lan_receive:"Receber via Wi-Fi",lan_sharing_info:"Endereço: {0} · PIN: {1} · restam {2} s",lan_addr_label:"Endereço do outro dispositivo",lan_pin_label:"PIN de 6 dígitos",lan_preview_btn:"Conectar",lan_preview_msg:"{0}. Ajustes de cartões: {2}, notas: {1}.",lan_err_addr:"Digite o endereço mostrado no outro dispositivo.",lan_err_pin:"PIN incorreto.",lan_err_locked:"Muitos PINs incorretos. O outro dispositivo parou de compartilhar.",lan_err_expired:"O tempo acabou ou os ajustes já foram recebidos. Compartilhe de novo.",lan_err_unreachable:"O outro dispositivo não responde. Confira o endereço, o Wi-Fi e o firewall."});
Object.assign(I18N["zh-cn"], {lan_share:"通过 Wi-Fi 分享",lan_stop:"停止分享",lan_receive:"通过 Wi-Fi 接收",lan_sharing_info:"地址：{0} · PIN：{1} · 剩余 {2} 秒",lan_addr_label:"另一台设备的地址",lan_pin_label:"6 位 PIN 码",lan_preview_btn:"连接",lan_preview_msg:"{0}。卡片设置 {2} 项，备注 {1} 条。",lan_err_addr:"请输入另一台设备上显示的地址。",lan_err_pin:"PIN 错误。",lan_err_locked:"PIN 错误次数过多，另一台设备已停止分享。",lan_err_expired:"时间已到或设置已被领取，请重新开始分享。",lan_err_unreachable:"另一台设备没有响应。请检查地址、Wi-Fi 和防火墙。"});
Object.assign(I18N["en"], {trophies_label:"Trophies",trophies_earned:"Earned",trophies_locked:"Locked",trophies_hidden:"Hidden trophy",trophies_show_hidden:"Show hidden",trophies_hide_hidden:"Hide hidden",trophies_empty:"No trophies unlocked yet",trophies_loading:"Loading trophies…",trophies_error:"Could not load trophies",trophy_platinum:"Platinum",trophy_gold:"Gold",trophy_silver:"Silver",trophy_bronze:"Bronze"});
Object.assign(I18N["ru"], {trophies_label:"Трофеи",trophies_earned:"Получено",trophies_locked:"Не получено",trophies_hidden:"Скрытый трофей",trophies_show_hidden:"Показать скрытые",trophies_hide_hidden:"Спрятать скрытые",trophies_empty:"Первый трофей ещё впереди",trophies_loading:"Загружаем трофеи…",trophies_error:"Не удалось открыть трофеи",trophy_platinum:"Платина",trophy_gold:"Золото",trophy_silver:"Серебро",trophy_bronze:"Бронза"});
Object.assign(I18N["uk"], {trophies_label:"Трофеї",trophies_earned:"Отримано",trophies_locked:"Не отримано",trophies_hidden:"Прихований трофей",trophies_show_hidden:"Показати приховані",trophies_hide_hidden:"Сховати приховані",trophies_empty:"Перший трофей ще попереду",trophies_loading:"Завантажуємо трофеї…",trophies_error:"Не вдалося відкрити трофеї",trophy_platinum:"Платина",trophy_gold:"Золото",trophy_silver:"Срібло",trophy_bronze:"Бронза"});
Object.assign(I18N["de"], {trophies_label:"Trophäen",trophies_earned:"Freigeschaltet",trophies_locked:"Gesperrt",trophies_hidden:"Versteckte Trophäe",trophies_show_hidden:"Versteckte zeigen",trophies_hide_hidden:"Versteckte ausblenden",trophies_empty:"Noch keine Trophäen freigeschaltet",trophies_loading:"Trophäen werden geladen…",trophies_error:"Trophäen konnten nicht geladen werden",trophy_platinum:"Platin",trophy_gold:"Gold",trophy_silver:"Silber",trophy_bronze:"Bronze"});
Object.assign(I18N["es"], {trophies_label:"Trofeos",trophies_earned:"Obtenidos",trophies_locked:"Pendientes",trophies_hidden:"Trofeo oculto",trophies_show_hidden:"Mostrar ocultos",trophies_hide_hidden:"Ocultar spoilers",trophies_empty:"Aún no hay trofeos desbloqueados",trophies_loading:"Cargando trofeos…",trophies_error:"No se pudieron cargar los trofeos",trophy_platinum:"Platino",trophy_gold:"Oro",trophy_silver:"Plata",trophy_bronze:"Bronce"});
Object.assign(I18N["pt-br"], {trophies_label:"Troféus",trophies_earned:"Conquistados",trophies_locked:"Bloqueados",trophies_hidden:"Troféu oculto",trophies_show_hidden:"Mostrar ocultos",trophies_hide_hidden:"Ocultar spoilers",trophies_empty:"Nenhum troféu conquistado ainda",trophies_loading:"Carregando troféus…",trophies_error:"Não foi possível carregar os troféus",trophy_platinum:"Platina",trophy_gold:"Ouro",trophy_silver:"Prata",trophy_bronze:"Bronze"});
Object.assign(I18N["zh-cn"], {trophies_label:"奖杯",trophies_earned:"已获得",trophies_locked:"未获得",trophies_hidden:"隐藏奖杯",trophies_show_hidden:"显示隐藏",trophies_hide_hidden:"隐藏剧透",trophies_empty:"尚未解锁任何奖杯",trophies_loading:"正在加载奖杯…",trophies_error:"无法加载奖杯列表",trophy_platinum:"白金",trophy_gold:"黄金",trophy_silver:"白银",trophy_bronze:"青铜"});
Object.assign(I18N["en"], {lan_scan_btn:"Find on Wi-Fi",lan_scan_none:"No device is sharing on this Wi-Fi."});
Object.assign(I18N["ru"], {lan_scan_btn:"Найти в Wi-Fi",lan_scan_none:"В этой сети никто не раздаёт настройки."});
Object.assign(I18N["uk"], {lan_scan_btn:"Знайти у Wi-Fi",lan_scan_none:"У цій мережі ніхто не роздає налаштування."});
Object.assign(I18N["de"], {lan_scan_btn:"Im WLAN suchen",lan_scan_none:"In diesem WLAN teilt gerade kein Gerät."});
Object.assign(I18N["es"], {lan_scan_btn:"Buscar en el Wi-Fi",lan_scan_none:"Ningún dispositivo comparte en este Wi-Fi."});
Object.assign(I18N["pt-br"], {lan_scan_btn:"Procurar no Wi-Fi",lan_scan_none:"Nenhum dispositivo está compartilhando neste Wi-Fi."});
Object.assign(I18N["zh-cn"], {lan_scan_btn:"在 Wi-Fi 中查找",lan_scan_none:"此 Wi-Fi 中没有设备正在分享。"});
Object.assign(I18N["en"], {universal_next_achievement:"Next: {0}",universal_auto_controls:"Steam Input: {0}"});
Object.assign(I18N["ru"], {universal_next_achievement:"Дальше: {0}",universal_auto_controls:"Steam Input: {0}"});
Object.assign(I18N["uk"], {universal_next_achievement:"Далі: {0}",universal_auto_controls:"Steam Input: {0}"});
Object.assign(I18N["de"], {universal_next_achievement:"Als Nächstes: {0}",universal_auto_controls:"Steam Input: {0}"});
Object.assign(I18N["es"], {universal_next_achievement:"Siguiente: {0}",universal_auto_controls:"Steam Input: {0}"});
Object.assign(I18N["pt-br"], {universal_next_achievement:"Próxima: {0}",universal_auto_controls:"Steam Input: {0}"});
Object.assign(I18N["zh-cn"], {universal_next_achievement:"下一个：{0}",universal_auto_controls:"Steam Input：{0}"});
Object.assign(I18N["en"], {trophy_alerts_title:"Trophies in emulators and non-Steam games",trophy_toast_enabled:"In-game trophy alerts",trophy_sound_enabled:"Trophy unlock sound (Steam chime)",trophy_test_btn:"Test trophy alert",trophy_test_sent:"Test trophy alert sent",trophy_alerts_disabled_msg:"In-game trophy alerts are turned off",ra_toggle_label:"RetroAchievements",ra_user_label:"RetroAchievements username",ra_key_label:"RetroAchievements Web API key",ra_saved_msg:"RetroAchievements credentials saved",ra_err_msg:"Check username and API key"});
Object.assign(I18N["ru"], {trophy_alerts_title:"Трофеи в эмуляторах и играх не из Steam",trophy_toast_enabled:"Уведомления о трофеях во время игры",trophy_sound_enabled:"Звук трофея (родной звук Steam)",trophy_test_btn:"Проверить уведомление",trophy_test_sent:"Тестовый трофей отправлен",trophy_alerts_disabled_msg:"Уведомления о трофеях выключены",ra_toggle_label:"RetroAchievements",ra_user_label:"Имя пользователя RetroAchievements",ra_key_label:"Web API ключ RetroAchievements",ra_saved_msg:"Ключ RetroAchievements сохранён",ra_err_msg:"Проверь логин и API-ключ"});
Object.assign(I18N["uk"], {trophy_alerts_title:"Трофеї в емуляторах та іграх не зі Steam",trophy_toast_enabled:"Сповіщення про трофеї під час гри",trophy_sound_enabled:"Звук трофея (рідний звук Steam)",trophy_test_btn:"Перевірити сповіщення",trophy_test_sent:"Тестовий трофей надіслано",trophy_alerts_disabled_msg:"Сповіщення про трофеї вимкнено",ra_toggle_label:"RetroAchievements",ra_user_label:"Ім'я користувача RetroAchievements",ra_key_label:"Web API ключ RetroAchievements",ra_saved_msg:"Ключ RetroAchievements збережено",ra_err_msg:"Перевір логін та API-ключ"});
Object.assign(I18N["de"], {trophy_alerts_title:"Trophäen in Emulatoren und Nicht-Steam-Spielen",trophy_toast_enabled:"Trophäen-Hinweise im Spiel",trophy_sound_enabled:"Trophäen-Sound (Steam-Ton)",trophy_test_btn:"Hinweis testen",trophy_test_sent:"Test-Trophäe gesendet",trophy_alerts_disabled_msg:"Trophäen-Hinweise sind deaktiviert",ra_toggle_label:"RetroAchievements",ra_user_label:"RetroAchievements-Benutzername",ra_key_label:"RetroAchievements-Web-API-Schlüssel",ra_saved_msg:"RetroAchievements-Daten gespeichert",ra_err_msg:"Benutzername und API-Schlüssel prüfen"});
Object.assign(I18N["es"], {trophy_alerts_title:"Trofeos en emuladores y juegos ajenos a Steam",trophy_toast_enabled:"Alertas de trofeos en juego",trophy_sound_enabled:"Sonido de trofeo (sonido de Steam)",trophy_test_btn:"Probar alerta",trophy_test_sent:"Alerta de prueba enviada",trophy_alerts_disabled_msg:"Las alertas de trofeos están desactivadas",ra_toggle_label:"RetroAchievements",ra_user_label:"Usuario de RetroAchievements",ra_key_label:"Clave API web de RetroAchievements",ra_saved_msg:"Credenciales de RetroAchievements guardadas",ra_err_msg:"Comprueba el usuario y la clave API"});
Object.assign(I18N["pt-br"], {trophy_alerts_title:"Troféus em emuladores e jogos de fora do Steam",trophy_toast_enabled:"Alertas de troféu no jogo",trophy_sound_enabled:"Som de troféu (som do Steam)",trophy_test_btn:"Testar alerta",trophy_test_sent:"Alerta de teste enviado",trophy_alerts_disabled_msg:"Alertas de troféu estão desativados",ra_toggle_label:"RetroAchievements",ra_user_label:"Usuário do RetroAchievements",ra_key_label:"Chave API Web do RetroAchievements",ra_saved_msg:"Credenciais do RetroAchievements salvas",ra_err_msg:"Verifique usuário e chave API"});
Object.assign(I18N["zh-cn"], {trophy_alerts_title:"模拟器与非 Steam 游戏的奖杯",trophy_toast_enabled:"游戏内奖杯弹窗提醒",trophy_sound_enabled:"奖杯解锁提示音（Steam 原声）",trophy_test_btn:"测试奖杯提醒",trophy_test_sent:"已发送测试奖杯提醒",trophy_alerts_disabled_msg:"游戏内奖杯提醒已关闭",ra_toggle_label:"RetroAchievements",ra_user_label:"RetroAchievements 用户名",ra_key_label:"RetroAchievements Web API 密钥",ra_saved_msg:"RetroAchievements 凭据已保存",ra_err_msg:"请检查用户名和 API 密钥"});
Object.assign(I18N["en"], {"scene_auto": "{0}: by time of day", "scene_import": "Import background pack (ZIP)", "scene_import_ok": "Background pack installed.", "scene_not_found": "Put continue-scene-….zip for this game in Downloads first.", "scene_damaged": "This background pack is damaged or not supported.", "scene_no_space": "Not enough free space for this background pack.", "scene_copying": "Still copying. The background will appear when it finishes.", "scene_remove": "Remove pack: {0}", "scene_remove_confirm": "Press again to remove: {0}", "scene_busy": "This pack is in use. Change the background and try again.", "scene_change": "Change background"});
Object.assign(I18N["en"], {"scene_limit": "Up to 8 background packs per game. Remove a pack before adding another."});
Object.assign(I18N["ru"], {"scene_auto": "{0}: по времени суток", "scene_import": "Импортировать набор фонов (ZIP)", "scene_import_ok": "Набор фонов установлен.", "scene_not_found": "Сначала положи continue-scene-….zip для этой игры в «Загрузки».", "scene_damaged": "Набор фонов повреждён или не поддерживается.", "scene_no_space": "Не хватает свободного места для набора фонов.", "scene_copying": "Копирование ещё идёт. Фон появится, когда оно закончится.", "scene_remove": "Удалить набор: {0}", "scene_remove_confirm": "Нажми ещё раз, чтобы удалить: {0}", "scene_busy": "Набор сейчас используется. Смени фон и повтори.", "scene_change": "Сменить фон"});
Object.assign(I18N["ru"], {"scene_limit": "Для игры можно установить до 8 наборов фонов. Удали один, чтобы добавить другой."});
Object.assign(I18N["uk"], {"scene_auto": "{0}: за часом доби", "scene_import": "Імпортувати набір фонів (ZIP)", "scene_import_ok": "Набір фонів установлено.", "scene_not_found": "Спершу поклади continue-scene-….zip для цієї гри в «Завантаження».", "scene_damaged": "Набір фонів пошкоджений або не підтримується.", "scene_no_space": "Не вистачає вільного місця для набору фонів.", "scene_copying": "Копіювання ще триває. Тло з’явиться, коли воно завершиться.", "scene_remove": "Видалити набір: {0}", "scene_remove_confirm": "Натисни ще раз, щоб видалити: {0}", "scene_busy": "Набір зараз використовується. Зміни тло й повтори.", "scene_change": "Змінити тло"});
Object.assign(I18N["uk"], {"scene_limit": "Для гри можна встановити до 8 наборів тла. Видали один, щоб додати інший."});
Object.assign(I18N["de"], {"scene_auto": "{0}: nach Tageszeit", "scene_import": "Hintergrundpaket importieren (ZIP)", "scene_import_ok": "Hintergrundpaket installiert.", "scene_not_found": "Lege zuerst continue-scene-….zip für dieses Spiel in „Downloads“ ab.", "scene_damaged": "Dieses Hintergrundpaket ist beschädigt oder wird nicht unterstützt.", "scene_no_space": "Nicht genug freier Speicher für dieses Hintergrundpaket.", "scene_copying": "Der Kopiervorgang läuft noch. Der Hintergrund erscheint danach.", "scene_remove": "Paket entfernen: {0}", "scene_remove_confirm": "Zum Entfernen erneut drücken: {0}", "scene_busy": "Das Paket wird gerade verwendet. Wechsle den Hintergrund und versuche es erneut.", "scene_change": "Hintergrund wechseln"});
Object.assign(I18N["de"], {"scene_limit": "Bis zu 8 Hintergrundpakete pro Spiel. Entferne ein Paket, bevor du ein weiteres hinzufügst."});
Object.assign(I18N["es"], {"scene_auto": "{0}: según la hora del día", "scene_import": "Importar paquete de fondos (ZIP)", "scene_import_ok": "Paquete de fondos instalado.", "scene_not_found": "Primero pon continue-scene-….zip de este juego en Descargas.", "scene_damaged": "Este paquete de fondos está dañado o no es compatible.", "scene_no_space": "No hay espacio libre suficiente para este paquete de fondos.", "scene_copying": "La copia sigue en curso. El fondo aparecerá al terminar.", "scene_remove": "Eliminar paquete: {0}", "scene_remove_confirm": "Pulsa otra vez para eliminar: {0}", "scene_busy": "El paquete está en uso. Cambia el fondo e inténtalo de nuevo.", "scene_change": "Cambiar fondo"});
Object.assign(I18N["es"], {"scene_limit": "Hasta 8 paquetes de fondos por juego. Elimina uno antes de añadir otro."});
Object.assign(I18N["pt-br"], {"scene_auto": "{0}: conforme a hora do dia", "scene_import": "Importar pacote de fundos (ZIP)", "scene_import_ok": "Pacote de fundos instalado.", "scene_not_found": "Primeiro coloque continue-scene-….zip deste jogo em Downloads.", "scene_damaged": "Este pacote de fundos está danificado ou não é compatível.", "scene_no_space": "Não há espaço livre suficiente para este pacote de fundos.", "scene_copying": "A cópia ainda está em andamento. O fundo aparecerá ao terminar.", "scene_remove": "Remover pacote: {0}", "scene_remove_confirm": "Pressione de novo para remover: {0}", "scene_busy": "O pacote está em uso. Troque o fundo e tente de novo.", "scene_change": "Trocar fundo"});
Object.assign(I18N["pt-br"], {"scene_limit": "Até 8 pacotes de fundos por jogo. Remova um antes de adicionar outro."});
Object.assign(I18N["zh-cn"], {"scene_auto": "{0}：随时间变化", "scene_import": "导入背景包（ZIP）", "scene_import_ok": "背景包已安装。", "scene_not_found": "请先将此游戏的 continue-scene-….zip 放入“下载”文件夹。", "scene_damaged": "此背景包已损坏或不受支持。", "scene_no_space": "可用空间不足，无法安装此背景包。", "scene_copying": "仍在复制，完成后会显示背景。", "scene_remove": "移除背景包：{0}", "scene_remove_confirm": "再按一次以移除：{0}", "scene_busy": "背景包正在使用，请更换背景后重试。", "scene_change": "更换背景"});
Object.assign(I18N["zh-cn"], {"scene_limit": "每个游戏最多安装 8 个背景包。请先移除一个背景包再添加。"});
Object.assign(I18N["en"], {non_steam_link_title:"Non-Steam game or emulator",non_steam_emu_label:"Emulator",non_steam_emu_auto:"Automatic",non_steam_emu_custom:"Custom Emulator",non_steam_custom_dirs_label:"Custom save folder (absolute path)",non_steam_custom_add_btn:"Add save folder",non_steam_custom_clear_btn:"Clear custom folders",non_steam_custom_dirs_empty:"No custom save folders configured",non_steam_custom_dirs_err:"Folder must exist and be an absolute path",non_steam_custom_dirs_limit:"Folder limit reached (max 16)",non_steam_custom_added_msg:"Save folder added",non_steam_custom_cleared_msg:"Custom save folders cleared",non_steam_tid_label:"TitleID / Serial (optional)",non_steam_ra_label:"RetroAchievements Game ID (optional)",non_steam_save_btn:"Save link",non_steam_clear_btn:"Clear link",non_steam_saved_msg:"Game link updated",non_steam_err_msg:"Check TitleID or Game ID",community_import_btn:"Add a game description (JSON)",community_import_ok:"The game description is added.",community_import_none:"Place <appid>.json in Downloads first."});
Object.assign(I18N["ru"], {non_steam_link_title:"Игра не из Steam или эмулятор",non_steam_emu_label:"Эмулятор",non_steam_emu_auto:"Автоматически",non_steam_emu_custom:"Свой эмулятор",non_steam_custom_dirs_label:"Папка сохранений (абсолютный путь)",non_steam_custom_add_btn:"Добавить папку сохранений",non_steam_custom_clear_btn:"Очистить папки",non_steam_custom_dirs_empty:"Папки своего эмулятора не заданы",non_steam_custom_dirs_err:"Укажи абсолютный путь к существующей папке",non_steam_custom_dirs_limit:"Достигнут лимит папок (макс. 16)",non_steam_custom_added_msg:"Папка сохранений добавлена",non_steam_custom_cleared_msg:"Папки своего эмулятора очищены",non_steam_tid_label:"TitleID / код игры (необязательно)",non_steam_ra_label:"RetroAchievements Game ID (необязательно)",non_steam_save_btn:"Сохранить связь",non_steam_clear_btn:"Сбросить связь",non_steam_saved_msg:"Связь игры обновлена",non_steam_err_msg:"Проверь TitleID или Game ID",community_import_btn:"Добавить описание игры (JSON)",community_import_ok:"Описание игры добавлено.",community_import_none:"Сначала положи <appid>.json в «Загрузки»."});
Object.assign(I18N["uk"], {non_steam_link_title:"Гра не зі Steam або емулятор",non_steam_emu_label:"Емулятор",non_steam_emu_auto:"Автоматично",non_steam_emu_custom:"Власний емулятор",non_steam_custom_dirs_label:"Тека збережень (абсолютний шлях)",non_steam_custom_add_btn:"Додати теку збережень",non_steam_custom_clear_btn:"Очистити теки",non_steam_custom_dirs_empty:"Теки власного емулятора не задані",non_steam_custom_dirs_err:"Вкажи абсолютний шлях до наявної теки",non_steam_custom_dirs_limit:"Досягнуто ліміту тек (макс. 16)",non_steam_custom_added_msg:"Теку збережень додано",non_steam_custom_cleared_msg:"Теки власного емулятора очищено",non_steam_tid_label:"TitleID / код гри (необов'язково)",non_steam_ra_label:"RetroAchievements Game ID (необов'язково)",non_steam_save_btn:"Зберегти зв'язок",non_steam_clear_btn:"Скинути зв'язок",non_steam_saved_msg:"Зв'язок гри оновлено",non_steam_err_msg:"Перевір TitleID або Game ID",community_import_btn:"Додати опис гри (JSON)",community_import_ok:"Опис гри додано.",community_import_none:"Спочатку поклади <appid>.json у «Завантаження»."});
Object.assign(I18N["de"], {non_steam_link_title:"Nicht-Steam-Spiel oder Emulator",non_steam_emu_label:"Emulator",non_steam_emu_auto:"Automatisch",non_steam_emu_custom:"Eigener Emulator",non_steam_custom_dirs_label:"Speicherordner (absoluter Pfad)",non_steam_custom_add_btn:"Speicherordner hinzufügen",non_steam_custom_clear_btn:"Ordnerliste leeren",non_steam_custom_dirs_empty:"Keine eigenen Speicherordner konfiguriert",non_steam_custom_dirs_err:"Ordner muss existieren (absoluter Pfad)",non_steam_custom_dirs_limit:"Ordnerlimit erreicht (max. 16)",non_steam_custom_added_msg:"Speicherordner hinzugefügt",non_steam_custom_cleared_msg:"Ordnerliste geleert",non_steam_tid_label:"TitleID / Seriennummer (optional)",non_steam_ra_label:"RetroAchievements-Spiel-ID (optional)",non_steam_save_btn:"Verknüpfung speichern",non_steam_clear_btn:"Verknüpfung löschen",non_steam_saved_msg:"Spielverknüpfung aktualisiert",non_steam_err_msg:"TitleID oder Spiel-ID prüfen",community_import_btn:"Spielbeschreibung hinzufügen (JSON)",community_import_ok:"Die Spielbeschreibung ist hinzugefügt.",community_import_none:"Zuerst <appid>.json in Downloads ablegen."});
Object.assign(I18N["es"], {non_steam_link_title:"Juego ajeno a Steam o emulador",non_steam_emu_label:"Emulador",non_steam_emu_auto:"Automático",non_steam_emu_custom:"Emulador personalizado",non_steam_custom_dirs_label:"Carpeta de guardados (ruta absoluta)",non_steam_custom_add_btn:"Añadir carpeta",non_steam_custom_clear_btn:"Vaciar lista de carpetas",non_steam_custom_dirs_empty:"Sin carpetas personalizadas",non_steam_custom_dirs_err:"La carpeta debe existir y ser ruta absoluta",non_steam_custom_dirs_limit:"Límite de carpetas alcanzado (máx. 16)",non_steam_custom_added_msg:"Carpeta de guardados añadida",non_steam_custom_cleared_msg:"Lista de carpetas vaciada",non_steam_tid_label:"TitleID / código (opcional)",non_steam_ra_label:"ID de juego RetroAchievements (opcional)",non_steam_save_btn:"Guardar vínculo",non_steam_clear_btn:"Borrar vínculo",non_steam_saved_msg:"Vínculo actualizado",non_steam_err_msg:"Comprueba el TitleID o Game ID",community_import_btn:"Añadir la descripción de un juego (JSON)",community_import_ok:"Descripción del juego añadida.",community_import_none:"Coloca <appid>.json en Descargas primero."});
Object.assign(I18N["pt-br"], {non_steam_link_title:"Jogo de fora do Steam ou emulador",non_steam_emu_label:"Emulador",non_steam_emu_auto:"Automático",non_steam_emu_custom:"Emulador personalizado",non_steam_custom_dirs_label:"Pasta de saves (caminho absoluto)",non_steam_custom_add_btn:"Adicionar pasta",non_steam_custom_clear_btn:"Limpar pastas",non_steam_custom_dirs_empty:"Nenhuma pasta personalizada",non_steam_custom_dirs_err:"A pasta precisa existir e ser caminho absoluto",non_steam_custom_dirs_limit:"Limite de pastas atingido (máx. 16)",non_steam_custom_added_msg:"Pasta de saves adicionada",non_steam_custom_cleared_msg:"Pastas personalizadas limpas",non_steam_tid_label:"TitleID / código (opcional)",non_steam_ra_label:"ID do jogo RetroAchievements (opcional)",non_steam_save_btn:"Salvar vínculo",non_steam_clear_btn:"Limpar vínculo",non_steam_saved_msg:"Vínculo atualizado",non_steam_err_msg:"Verifique o TitleID ou Game ID",community_import_btn:"Adicionar a descrição de um jogo (JSON)",community_import_ok:"Descrição do jogo adicionada.",community_import_none:"Coloque <appid>.json em Downloads primeiro."});
Object.assign(I18N["zh-cn"], {non_steam_link_title:"非 Steam 游戏或模拟器",non_steam_emu_label:"模拟器",non_steam_emu_auto:"自动",non_steam_emu_custom:"自定义模拟器",non_steam_custom_dirs_label:"存档目录（绝对路径）",non_steam_custom_add_btn:"添加存档目录",non_steam_custom_clear_btn:"清空自定义目录",non_steam_custom_dirs_empty:"尚未配置自定义存档目录",non_steam_custom_dirs_err:"目录必须存在且为绝对路径",non_steam_custom_dirs_limit:"目录数量已达上限（最多 16 个）",non_steam_custom_added_msg:"存档目录已添加",non_steam_custom_cleared_msg:"已清空自定义存档目录",non_steam_tid_label:"TitleID / 编号（可选）",non_steam_ra_label:"RetroAchievements 游戏 ID（可选）",non_steam_save_btn:"保存关联",non_steam_clear_btn:"清除关联",non_steam_saved_msg:"游戏关联已更新",non_steam_err_msg:"请检查 TitleID 或游戏 ID",community_import_btn:"添加游戏描述（JSON）",community_import_ok:"游戏描述已添加。",community_import_none:"请先将 <appid>.json 放入下载目录。"});
Object.assign(I18N["en"], {"catalog_title": "Games added by the community", "catalog_desc": "Cards for more games, described by other players. Continue? downloads one list from its GitHub page and checks it for changes once a week. Nothing about you is sent.", "catalog_checking": "Getting the list…", "catalog_state": "Games in the list: {0}. Checked: {1}.", "catalog_empty": "The list is empty so far.", "catalog_failed": "Could not get the list. Try again later.", "catalog_kept": "Could not check for changes. The saved list still works, games: {0}.", "catalog_now": "Check now", "community_by": "Support for this game comes from the community, author: {0}"});
Object.assign(I18N["ru"], {"catalog_title": "Поддержка игр от сообщества", "catalog_desc": "Карточки для игр, которые описали другие игроки. Continue? скачивает один список со своей страницы на GitHub и раз в неделю проверяет, не изменился ли он. О тебе ничего не отправляется.", "catalog_checking": "Получаю список…", "catalog_state": "Игр в списке: {0}. Проверено {1}.", "catalog_empty": "В списке пока нет игр.", "catalog_failed": "Не удалось получить список. Попробуй позже.", "catalog_kept": "Не удалось проверить обновления. Работает сохранённый список, игр: {0}.", "catalog_now": "Проверить сейчас", "community_by": "Поддержка этой игры от сообщества, автор: {0}"});
Object.assign(I18N["uk"], {"catalog_title": "Підтримка ігор від спільноти", "catalog_desc": "Картки для ігор, які описали інші гравці. Continue? завантажує один список зі своєї сторінки на GitHub і раз на тиждень перевіряє, чи він не змінився. Про тебе нічого не надсилається.", "catalog_checking": "Отримую список…", "catalog_state": "Ігор у списку: {0}. Перевірено {1}.", "catalog_empty": "У списку поки немає ігор.", "catalog_failed": "Не вдалося отримати список. Спробуй пізніше.", "catalog_kept": "Не вдалося перевірити оновлення. Працює збережений список, ігор: {0}.", "catalog_now": "Перевірити зараз", "community_by": "Підтримка цієї гри від спільноти, автор: {0}"});
Object.assign(I18N["de"], {"catalog_title": "Spiele aus der Community", "catalog_desc": "Karten für weitere Spiele, beschrieben von anderen Spielern. Continue? lädt eine Liste von seiner GitHub-Seite und prüft sie einmal pro Woche auf Änderungen. Über dich wird nichts gesendet.", "catalog_checking": "Liste wird geladen…", "catalog_state": "Spiele in der Liste: {0}. Geprüft: {1}.", "catalog_empty": "Die Liste ist noch leer.", "catalog_failed": "Liste konnte nicht geladen werden. Versuche es später erneut.", "catalog_kept": "Änderungen konnten nicht geprüft werden. Die gespeicherte Liste funktioniert weiter, Spiele: {0}.", "catalog_now": "Jetzt prüfen", "community_by": "Unterstützung für dieses Spiel aus der Community, Autor: {0}"});
Object.assign(I18N["es"], {"catalog_title": "Juegos añadidos por la comunidad", "catalog_desc": "Tarjetas para más juegos, descritas por otros jugadores. Continue? descarga una lista de su página de GitHub y comprueba los cambios una vez por semana. No se envía nada sobre ti.", "catalog_checking": "Obteniendo la lista…", "catalog_state": "Juegos en la lista: {0}. Comprobado: {1}.", "catalog_empty": "La lista todavía está vacía.", "catalog_failed": "No se pudo obtener la lista. Inténtalo más tarde.", "catalog_kept": "No se pudieron comprobar los cambios. La lista guardada sigue funcionando, juegos: {0}.", "catalog_now": "Comprobar ahora", "community_by": "Compatibilidad con este juego creada por la comunidad, autor: {0}"});
Object.assign(I18N["pt-br"], {"catalog_title": "Jogos adicionados pela comunidade", "catalog_desc": "Cartões para mais jogos, descritos por outros jogadores. O Continue? baixa uma lista da sua página no GitHub e verifica mudanças uma vez por semana. Nada sobre você é enviado.", "catalog_checking": "Obtendo a lista…", "catalog_state": "Jogos na lista: {0}. Verificado: {1}.", "catalog_empty": "A lista ainda está vazia.", "catalog_failed": "Não foi possível obter a lista. Tente mais tarde.", "catalog_kept": "Não foi possível verificar mudanças. A lista salva continua funcionando, jogos: {0}.", "catalog_now": "Verificar agora", "community_by": "Suporte a este jogo criado pela comunidade, autor: {0}"});
Object.assign(I18N["zh-cn"], {"catalog_title": "社区添加的游戏", "catalog_desc": "为更多游戏显示卡片，内容由其他玩家提供。Continue? 会从其 GitHub 页面下载一份列表，并每周检查一次更新。不会发送任何关于你的信息。", "catalog_checking": "正在获取列表…", "catalog_state": "列表中的游戏：{0}。检查时间：{1}。", "catalog_empty": "列表目前是空的。", "catalog_failed": "无法获取列表，请稍后重试。", "catalog_kept": "无法检查更新。已保存的列表仍可使用，游戏数：{0}。", "catalog_now": "立即检查", "community_by": "此游戏由社区提供支持，作者：{0}"});
Object.assign(I18N.en, {scene_failed:"Could not change the background pack. Try again."});
Object.assign(I18N.ru, {scene_failed:"Не удалось изменить набор фонов. Попробуй ещё раз."});
Object.assign(I18N.uk, {scene_failed:"Не вдалося змінити набір фонів. Спробуй ще раз."});
Object.assign(I18N.de, {scene_failed:"Hintergrundpaket konnte nicht geändert werden. Erneut versuchen."});
Object.assign(I18N.es, {scene_failed:"No se pudo cambiar el paquete de fondos. Inténtalo de nuevo."});
Object.assign(I18N["pt-br"], {scene_failed:"Não foi possível alterar o pacote de fundos. Tente novamente."});
Object.assign(I18N["zh-cn"], {scene_failed:"无法更改背景包，请重试。"});
Object.assign(I18N["en"], {settings_save_error:"Could not save setting. Try again."});
Object.assign(I18N["ru"], {settings_save_error:"Не удалось сохранить настройку. Попробуй ещё раз."});
Object.assign(I18N["uk"], {settings_save_error:"Не вдалося зберегти налаштування. Спробуй ще раз."});
Object.assign(I18N["de"], {settings_save_error:"Einstellung konnte nicht gespeichert werden. Erneut versuchen."});
Object.assign(I18N["es"], {settings_save_error:"No se pudo guardar el ajuste. Inténtalo de nuevo."});
Object.assign(I18N["pt-br"], {settings_save_error:"Não foi possível salvar a configuração. Tente novamente."});
Object.assign(I18N["zh-cn"], {settings_save_error:"无法保存设置，请重试。"});
Object.assign(I18N["en"], {fact_next_goal:"Next achievement",fact_recording:"Recording"});
Object.assign(I18N["ru"], {fact_next_goal:"Следующее достижение",fact_recording:"Запись игры"});
Object.assign(I18N["uk"], {fact_next_goal:"Наступне досягнення",fact_recording:"Запис гри"});
Object.assign(I18N["de"], {fact_next_goal:"Nächste Errungenschaft",fact_recording:"Aufnahme"});
Object.assign(I18N["es"], {fact_next_goal:"Siguiente logro",fact_recording:"Grabación"});
Object.assign(I18N["pt-br"], {fact_next_goal:"Próxima conquista",fact_recording:"Gravação"});
Object.assign(I18N["zh-cn"], {fact_next_goal:"下一个成就",fact_recording:"游戏录制"});
Object.assign(I18N["en"], {"clear_cache_done": "Cache cleared.", "clear_cache_busy": "Cache is busy. Try again shortly.", "clear_cache_failed": "Could not clear the cache. Try again.", "standalone_status_unknown": "Saves: unknown · Backgrounds: {1}", "standalone_status_partial": "Saves found so far: {0} · Backgrounds: {1}"});
Object.assign(I18N["ru"], {"clear_cache_done": "Кеш очищен.", "clear_cache_busy": "Кеш занят. Попробуй чуть позже.", "clear_cache_failed": "Не удалось очистить кеш. Попробуй ещё раз.", "standalone_status_unknown": "Сохранения: пока неизвестно · Фоны: {1}", "standalone_status_partial": "Найдено сохранений пока: {0} · Фоны: {1}"});
Object.assign(I18N["uk"], {"clear_cache_done": "Кеш очищено.", "clear_cache_busy": "Кеш зайнятий. Спробуй трохи пізніше.", "clear_cache_failed": "Не вдалося очистити кеш. Спробуй ще раз.", "standalone_status_unknown": "Збереження: поки невідомо · Фони: {1}", "standalone_status_partial": "Знайдено збережень поки що: {0} · Фони: {1}"});
Object.assign(I18N["de"], {"clear_cache_done": "Cache geleert.", "clear_cache_busy": "Der Cache ist beschäftigt. Versuche es gleich noch einmal.", "clear_cache_failed": "Der Cache konnte nicht geleert werden. Versuche es erneut.", "standalone_status_unknown": "Spielstände: unbekannt · Hintergründe: {1}", "standalone_status_partial": "Bisher gefundene Spielstände: {0} · Hintergründe: {1}"});
Object.assign(I18N["es"], {"clear_cache_done": "Caché borrada.", "clear_cache_busy": "La caché está ocupada. Inténtalo en un momento.", "clear_cache_failed": "No se pudo borrar la caché. Inténtalo de nuevo.", "standalone_status_unknown": "Guardados: aún sin comprobar · Fondos: {1}", "standalone_status_partial": "Guardados encontrados hasta ahora: {0} · Fondos: {1}"});
Object.assign(I18N["pt-br"], {"clear_cache_done": "Cache limpo.", "clear_cache_busy": "O cache está ocupado. Tente novamente em instantes.", "clear_cache_failed": "Não foi possível limpar o cache. Tente novamente.", "standalone_status_unknown": "Saves: ainda desconhecidos · Fundos: {1}", "standalone_status_partial": "Saves encontrados até agora: {0} · Fundos: {1}"});
Object.assign(I18N["zh-cn"], {"clear_cache_done": "缓存已清除。", "clear_cache_busy": "缓存正忙，请稍后重试。", "clear_cache_failed": "无法清除缓存，请重试。", "standalone_status_unknown": "存档：尚不确定 · 背景：{1}", "standalone_status_partial": "目前已找到存档：{0} · 背景：{1}"});
// I18N_END
Object.assign(I18N["en"], {"sh2_vital_fine":"Fine","sh2_vital_caution":"Caution","sh2_vital_danger":"Danger","sh2_vital_critical":"Critical","sh2_vital_unknown":"Unknown","sh2_condition_label":"Condition","sh2_dossier_label":"Survival Dossier","sh2_vitals_tab":"Vitals & Combat","sh2_pocket_tab":"Pockets & Archive","sh2_drinks_label":"Drinks","sh2_syringes_label":"Syringes","sh2_combat_diff_label":"Combat difficulty","sh2_puzzle_diff_label":"Puzzle difficulty","sh2_weapons_label":"Weapons","sh2_ammo_label":"Loose ammo","sh2_pocket_label":"Pockets","sh2_photos_label":"Polaroids","sh2_memos_label":"Memos","sh2_maps_label":"Maps","sh2_glimpses_label":"Glimpses of the Past","sh2_kills_label":"Kills","sh2_distance_label":"Distance"});
Object.assign(I18N["ru"], {"sh2_vital_fine":"Норма","sh2_vital_caution":"Осторожно","sh2_vital_danger":"Опасно","sh2_vital_critical":"Критично","sh2_vital_unknown":"Неизвестно","sh2_condition_label":"Состояние","sh2_dossier_label":"Досье выжившего","sh2_vitals_tab":"Состояние и бой","sh2_pocket_tab":"Карманы и архив","sh2_drinks_label":"Напитки","sh2_syringes_label":"Шприцы","sh2_combat_diff_label":"Сложность боёв","sh2_puzzle_diff_label":"Сложность загадок","sh2_weapons_label":"Оружие","sh2_ammo_label":"Патроны","sh2_pocket_label":"Карманы","sh2_photos_label":"Поляроиды","sh2_memos_label":"Записки","sh2_maps_label":"Карты","sh2_glimpses_label":"Отголоски прошлого","sh2_kills_label":"Убийства","sh2_distance_label":"Путь"});
Object.assign(I18N["uk"], {"sh2_vital_fine":"Норма","sh2_vital_caution":"Обережно","sh2_vital_danger":"Небезпечно","sh2_vital_critical":"Критично","sh2_vital_unknown":"Невідомо","sh2_condition_label":"Стан","sh2_dossier_label":"Досьє вцілілого","sh2_vitals_tab":"Стан та бій","sh2_pocket_tab":"Кишені та архів","sh2_drinks_label":"Напої","sh2_syringes_label":"Шприци","sh2_combat_diff_label":"Складність боїв","sh2_puzzle_diff_label":"Складність загадок","sh2_weapons_label":"Зброя","sh2_ammo_label":"Набої","sh2_pocket_label":"Кишені","sh2_photos_label":"Поляроїди","sh2_memos_label":"Записки","sh2_maps_label":"Карти","sh2_glimpses_label":"Відлуння минулого","sh2_kills_label":"Убивства","sh2_distance_label":"Шлях"});
Object.assign(I18N["de"], {"sh2_vital_fine":"Gut","sh2_vital_caution":"Vorsicht","sh2_vital_danger":"Gefahr","sh2_vital_critical":"Kritisch","sh2_vital_unknown":"Unbekannt","sh2_condition_label":"Zustand","sh2_dossier_label":"Überlebens-Dossier","sh2_vitals_tab":"Zustand & Kampf","sh2_pocket_tab":"Taschen & Archiv","sh2_drinks_label":"Getränke","sh2_syringes_label":"Spritzen","sh2_combat_diff_label":"Kampfschwierigkeit","sh2_puzzle_diff_label":"Rätselschwierigkeit","sh2_weapons_label":"Waffen","sh2_ammo_label":"Lose Munition","sh2_pocket_label":"Taschen","sh2_photos_label":"Polaroids","sh2_memos_label":"Notizen","sh2_maps_label":"Karten","sh2_glimpses_label":"Blicke in die Vergangenheit","sh2_kills_label":"Tötungen","sh2_distance_label":"Strecke"});
Object.assign(I18N["es"], {"sh2_vital_fine":"Bien","sh2_vital_caution":"Precaución","sh2_vital_danger":"Peligro","sh2_vital_critical":"Crítico","sh2_vital_unknown":"Desconocido","sh2_condition_label":"Estado","sh2_dossier_label":"Dossier de supervivencia","sh2_vitals_tab":"Estado y combate","sh2_pocket_tab":"Bolsillos y archivo","sh2_drinks_label":"Bebidas","sh2_syringes_label":"Jeringas","sh2_combat_diff_label":"Dificultad de combate","sh2_puzzle_diff_label":"Dificultad de los puzles","sh2_weapons_label":"Armas","sh2_ammo_label":"Munición suelta","sh2_pocket_label":"Bolsillos","sh2_photos_label":"Polaroids","sh2_memos_label":"Notas","sh2_maps_label":"Mapas","sh2_glimpses_label":"Destellos del pasado","sh2_kills_label":"Bajas","sh2_distance_label":"Distancia"});
Object.assign(I18N["pt-br"], {"sh2_vital_fine":"Bem","sh2_vital_caution":"Cuidado","sh2_vital_danger":"Perigo","sh2_vital_critical":"Crítico","sh2_vital_unknown":"Desconhecido","sh2_condition_label":"Estado","sh2_dossier_label":"Dossiê de sobrevivência","sh2_vitals_tab":"Vitalidade e combate","sh2_pocket_tab":"Bolsos e arquivo","sh2_drinks_label":"Bebidas","sh2_syringes_label":"Seringas","sh2_combat_diff_label":"Dificuldade de combate","sh2_puzzle_diff_label":"Dificuldade dos quebra-cabeças","sh2_weapons_label":"Armas","sh2_ammo_label":"Munição solta","sh2_pocket_label":"Bolsos","sh2_photos_label":"Polaroids","sh2_memos_label":"Notas","sh2_maps_label":"Mapas","sh2_glimpses_label":"Vislumbres do passado","sh2_kills_label":"Abates","sh2_distance_label":"Distância"});
Object.assign(I18N["zh-cn"], {"sh2_vital_fine":"良好","sh2_vital_caution":"注意","sh2_vital_danger":"危险","sh2_vital_critical":"危急","sh2_vital_unknown":"未知","sh2_condition_label":"状态","sh2_dossier_label":"生存档案","sh2_vitals_tab":"生命值与战斗","sh2_pocket_tab":"物品与档案","sh2_drinks_label":"饮品","sh2_syringes_label":"注射器","sh2_combat_diff_label":"战斗难度","sh2_puzzle_diff_label":"谜题难度","sh2_weapons_label":"武器","sh2_ammo_label":"备用弹药","sh2_pocket_label":"物品栏","sh2_photos_label":"宝丽来","sh2_memos_label":"备忘录","sh2_maps_label":"地图","sh2_glimpses_label":"记忆闪回","sh2_kills_label":"击杀","sh2_distance_label":"路程"});

// Initialize in the shared body: the PC bundler drops only the Decky wrapper.
const languageListeners = new Set();
const languageReady = Promise.resolve().then(() => window.SteamClient?.Settings?.GetCurrentLanguage?.()).catch(() => null)
  .then(value => {
    LANGUAGE = steamLang(value || navigator.language || "english");
    return call("set_lang", LANGUAGE);
  }).catch(e => log("language", e)).then(() => { languageListeners.forEach(f => f(LANGUAGE)); return LANGUAGE; });
function useLanguage() {
  const [code, setCode] = useState(LANGUAGE);
  useEffect(() => { languageListeners.add(setCode); languageReady.then(setCode); return () => languageListeners.delete(setCode); }, []);
  return code;
}
async function localizedCall(...args) { await languageReady; return call(...args); }

let pluginSettings = {};
Object.assign(I18N["en"], {"close": "Close", "group_look": "Interface", "group_backgrounds": "Live backgrounds", "group_help": "Profile and help"});
Object.assign(I18N["ru"], {"close": "Закрыть", "group_look": "Интерфейс", "group_backgrounds": "Живые фоны", "group_help": "Профиль и помощь"});
Object.assign(I18N["uk"], {"close": "Закрити", "group_look": "Інтерфейс", "group_backgrounds": "Живе тло", "group_help": "Профіль і допомога"});
Object.assign(I18N["de"], {"close": "Schließen", "group_look": "Oberfläche", "group_backgrounds": "Live-Hintergründe", "group_help": "Profil und Hilfe"});
Object.assign(I18N["es"], {"close": "Cerrar", "group_look": "Interfaz", "group_backgrounds": "Fondos animados", "group_help": "Perfil y ayuda"});
Object.assign(I18N["pt-br"], {"close": "Fechar", "group_look": "Interface", "group_backgrounds": "Fundos animados", "group_help": "Perfil e ajuda"});
Object.assign(I18N["zh-cn"], {"close": "关闭", "group_look": "界面", "group_backgrounds": "动态背景", "group_help": "配置与帮助"});
Object.assign(I18N["en"], {"card_layout_title": "Customize card fields", "card_layout_reset": "Reset card fields", "card_layout_show": "Show", "card_layout_up": "Move up", "card_layout_down": "Move down", "card_layout_label": "Label", "card_layout_value": "Value", "card_layout_add": "Add your own field", "card_layout_remove": "Remove", "card_layout_save": "Save", "card_layout_error": "Could not save card fields. Try again.", "card_layout_place": "Where you left off", "card_layout_objective": "Objective", "card_layout_achievements": "Achievements", "card_layout_note": "Resume note & controls", "card_layout_screenshot": "Last screenshot", "card_details": "How much to show", "card_details_desc": "Brief: three facts. Essentials: where you are and how far you got. Everything: all the save has. Any line can be switched on or off on its own.", "card_details_few": "Brief", "card_details_main": "Essentials", "card_details_all": "Everything", "card_details_game": "In this game", "card_details_same": "Same as in all games"});
Object.assign(I18N["ru"], {"card_layout_title": "Поля на карточке", "card_layout_reset": "Сбросить поля карточки", "card_layout_show": "Показывать", "card_layout_up": "Вверх", "card_layout_down": "Вниз", "card_layout_label": "Название", "card_layout_value": "Значение", "card_layout_add": "Добавить своё поле", "card_layout_remove": "Удалить", "card_layout_save": "Сохранить", "card_layout_error": "Не удалось сохранить поля. Повтори попытку.", "card_layout_place": "Где вы остановились", "card_layout_objective": "Цель", "card_layout_achievements": "Достижения", "card_layout_note": "Заметка и управление", "card_layout_screenshot": "Последний скриншот", "card_details": "Сколько показывать", "card_details_desc": "Коротко: три показателя. Главное: где ты сейчас и сколько пройдено. Всё: всё, что есть в сохранении. Любую строку можно включить или выключить отдельно.", "card_details_few": "Коротко", "card_details_main": "Главное", "card_details_all": "Всё", "card_details_game": "В этой игре", "card_details_same": "Как во всех играх"});
Object.assign(I18N["uk"], {"card_layout_title": "Поля на картці", "card_layout_reset": "Скинути поля картки", "card_layout_show": "Показувати", "card_layout_up": "Вгору", "card_layout_down": "Вниз", "card_layout_label": "Назва", "card_layout_value": "Значення", "card_layout_add": "Додати власне поле", "card_layout_remove": "Видалити", "card_layout_save": "Зберегти", "card_layout_error": "Не вдалося зберегти поля. Спробуй ще раз.", "card_layout_place": "Де ви зупинилися", "card_layout_objective": "Мета", "card_layout_achievements": "Досягнення", "card_layout_note": "Нотатка та керування", "card_layout_screenshot": "Останній знімок екрана", "card_details": "Скільки показувати", "card_details_desc": "Коротко: три показники. Головне: де ти зараз і скільки пройдено. Усе: усе, що є у збереженні. Будь-який рядок можна ввімкнути або вимкнути окремо.", "card_details_few": "Коротко", "card_details_main": "Головне", "card_details_all": "Усе", "card_details_game": "У цій грі", "card_details_same": "Як у всіх іграх"});
Object.assign(I18N["de"], {"card_layout_title": "Kartenfelder anpassen", "card_layout_reset": "Kartenfelder zurücksetzen", "card_layout_show": "Anzeigen", "card_layout_up": "Nach oben", "card_layout_down": "Nach unten", "card_layout_label": "Bezeichnung", "card_layout_value": "Wert", "card_layout_add": "Eigenes Feld hinzufügen", "card_layout_remove": "Entfernen", "card_layout_save": "Speichern", "card_layout_error": "Kartenfelder konnten nicht gespeichert werden. Erneut versuchen.", "card_layout_place": "Wo du aufgehört hast", "card_layout_objective": "Ziel", "card_layout_achievements": "Errungenschaften", "card_layout_note": "Notiz und Steuerung", "card_layout_screenshot": "Letzter Screenshot", "card_details": "Wie viel anzeigen", "card_details_desc": "Kurz: drei Werte. Das Wichtigste: wo du bist und wie weit du gekommen bist. Alles: alles aus dem Spielstand. Jede Zeile lässt sich einzeln ein- und ausschalten.", "card_details_few": "Kurz", "card_details_main": "Das Wichtigste", "card_details_all": "Alles", "card_details_game": "In diesem Spiel", "card_details_same": "Wie in allen Spielen"});
Object.assign(I18N["es"], {"card_layout_title": "Personalizar campos de tarjeta", "card_layout_reset": "Restablecer campos", "card_layout_show": "Mostrar", "card_layout_up": "Subir", "card_layout_down": "Bajar", "card_layout_label": "Etiqueta", "card_layout_value": "Valor", "card_layout_add": "Añadir campo propio", "card_layout_remove": "Eliminar", "card_layout_save": "Guardar", "card_layout_error": "No se pudieron guardar los campos. Inténtalo de nuevo.", "card_layout_place": "Donde lo dejaste", "card_layout_objective": "Objetivo", "card_layout_achievements": "Logros", "card_layout_note": "Nota y controles", "card_layout_screenshot": "Última captura", "card_details": "Cuánto mostrar", "card_details_desc": "Breve: tres datos. Lo principal: dónde estás y cuánto llevas. Todo: todo lo que hay en la partida. Cada línea se activa o desactiva por separado.", "card_details_few": "Breve", "card_details_main": "Lo principal", "card_details_all": "Todo", "card_details_game": "En este juego", "card_details_same": "Como en todos los juegos"});
Object.assign(I18N["pt-br"], {"card_layout_title": "Personalizar campos do cartão", "card_layout_reset": "Redefinir campos", "card_layout_show": "Mostrar", "card_layout_up": "Mover para cima", "card_layout_down": "Mover para baixo", "card_layout_label": "Rótulo", "card_layout_value": "Valor", "card_layout_add": "Adicionar campo próprio", "card_layout_remove": "Remover", "card_layout_save": "Salvar", "card_layout_error": "Não foi possível salvar os campos. Tente novamente.", "card_layout_place": "Onde você parou", "card_layout_objective": "Objetivo", "card_layout_achievements": "Conquistas", "card_layout_note": "Nota e controles", "card_layout_screenshot": "Última captura", "card_details": "Quanto mostrar", "card_details_desc": "Breve: três dados. O principal: onde você está e quanto já avançou. Tudo: tudo o que há no save. Cada linha pode ser ligada ou desligada separadamente.", "card_details_few": "Breve", "card_details_main": "O principal", "card_details_all": "Tudo", "card_details_game": "Neste jogo", "card_details_same": "Como em todos os jogos"});
Object.assign(I18N["zh-cn"], {"card_layout_title": "自定义卡片字段", "card_layout_reset": "重置卡片字段", "card_layout_show": "显示", "card_layout_up": "上移", "card_layout_down": "下移", "card_layout_label": "标签", "card_layout_value": "数值", "card_layout_add": "添加自定义字段", "card_layout_remove": "移除", "card_layout_save": "保存", "card_layout_error": "无法保存字段，请重试。", "card_layout_place": "上次游玩位置", "card_layout_objective": "目标", "card_layout_achievements": "成就", "card_layout_note": "继续游戏备注与操作", "card_layout_screenshot": "最新截图", "card_details": "显示多少内容", "card_details_desc": "精简：三项数据。重点：你在哪里、进度如何。全部：存档里的所有内容。每一行都可以单独开关。", "card_details_few": "精简", "card_details_main": "重点", "card_details_all": "全部", "card_details_game": "在这个游戏中", "card_details_same": "与所有游戏相同"});
// BEGIN CARD SETTINGS STATUS - shared evidence and copy for Deck and PC.
Object.assign(I18N["en"], {"card_status_title": "Card status", "card_status_ready": "Ready — card active", "card_status_no_save": "No local save found yet.", "card_status_play": "Play and save once to create a local save.", "card_status_reader_error": "Save read failed.", "card_status_unsupported": "No built-in or local save reader for this game yet.", "card_status_hidden": "Card fields are hidden by current settings.", "card_status_unavailable": "Card service unavailable. Refresh to check again.", "card_status_sfw": "Hidden by SFW settings or pending SFW verification.", "card_status_retry": "Retry / Refresh", "card_status_fields": "Show field controls", "quick_saved_scope": "Save fields — this game", "quick_view_scope": "Appearance — this view", "quick_library_scope": "Library default affects other games.", "quick_preset_hint": "Changing this preset resets custom per-field toggles.", "quick_reset_view": "Reset view overrides", "quick_reset_fields": "Use default saved-card fields", "quick_saving": "Saving…", "card_status_loading": "Checking card…", "quick_scene_scope": "Scene choice applies to this game in all views."});
Object.assign(I18N["ru"], {"card_status_title": "Статус карточки", "card_status_ready": "Готово — карточка активна", "card_status_no_save": "Локальное сохранение пока не найдено.", "card_status_play": "Поиграй и сохранись один раз, чтобы создать локальный сейв.", "card_status_reader_error": "Не удалось прочитать сохранение.", "card_status_unsupported": "Для этой игры пока нет встроенного или локального ридера.", "card_status_hidden": "Поля карточки скрыты текущими настройками.", "card_status_unavailable": "Сервис карточек недоступен. Обнови, чтобы проверить снова.", "card_status_sfw": "Скрыто настройками SFW или до завершения проверки SFW.", "card_status_retry": "Повторить / Обновить", "card_status_fields": "Перейти к полям", "quick_saved_scope": "Поля сохранения — эта игра", "quick_view_scope": "Оформление — этот вид", "quick_library_scope": "Настройка по умолчанию влияет и на другие игры библиотеки.", "quick_preset_hint": "Смена пресета сбрасывает выбор отдельных полей.", "quick_reset_view": "Сбросить оформление вида", "quick_reset_fields": "Вернуть поля карточки по умолчанию", "quick_saving": "Сохраняется…", "card_status_loading": "Проверяем карточку…", "quick_scene_scope": "Выбор сцены действует для этой игры во всех видах."});
Object.assign(I18N["uk"], {"card_status_title": "Стан картки", "card_status_ready": "Готово — картка активна", "card_status_no_save": "Локальне збереження ще не знайдено.", "card_status_play": "Пограй і збережися один раз, щоб створити локальний сейв.", "card_status_reader_error": "Не вдалося прочитати збереження.", "card_status_unsupported": "Для цієї гри ще немає вбудованого або локального рідера.", "card_status_hidden": "Поля картки приховано поточними налаштуваннями.", "card_status_unavailable": "Сервіс карток недоступний. Онови, щоб перевірити знову.", "card_status_sfw": "Приховано налаштуваннями SFW або до завершення перевірки SFW.", "card_status_retry": "Повторити / Оновити", "card_status_fields": "Перейти до полів", "quick_saved_scope": "Поля збереження — ця гра", "quick_view_scope": "Оформлення — цей вигляд", "quick_library_scope": "Типове налаштування впливає й на інші ігри бібліотеки.", "quick_preset_hint": "Зміна пресета скидає вибір окремих полів.", "quick_reset_view": "Скинути оформлення вигляду", "quick_reset_fields": "Повернути типові поля картки", "quick_saving": "Зберігається…", "card_status_loading": "Перевіряємо картку…", "quick_scene_scope": "Вибір сцени діє для цієї гри в усіх виглядах."});
Object.assign(I18N["de"], {"card_status_title": "Kartenstatus", "card_status_ready": "Bereit — Karte aktiv", "card_status_no_save": "Noch kein lokaler Spielstand gefunden.", "card_status_play": "Spiele und speichere einmal für einen lokalen Spielstand.", "card_status_reader_error": "Spielstand konnte nicht gelesen werden.", "card_status_unsupported": "Noch kein integrierter oder lokaler Reader für dieses Spiel.", "card_status_hidden": "Kartenfelder sind durch die aktuellen Einstellungen verborgen.", "card_status_unavailable": "Kartendienst nicht verfügbar. Aktualisiere zur erneuten Prüfung.", "card_status_sfw": "Durch SFW-Einstellungen oder ausstehende SFW-Prüfung verborgen.", "card_status_retry": "Erneut versuchen / Aktualisieren", "card_status_fields": "Feldschalter anzeigen", "quick_saved_scope": "Spielstandsfelder — dieses Spiel", "quick_view_scope": "Aussehen — diese Ansicht", "quick_library_scope": "Der Bibliotheksstandard gilt auch für andere Spiele.", "quick_preset_hint": "Ein neues Preset setzt die einzelnen Feldschalter zurück.", "quick_reset_view": "Ansichtsanpassungen zurücksetzen", "quick_reset_fields": "Standardfelder der Karte verwenden", "quick_saving": "Wird gespeichert…", "card_status_loading": "Karte wird geprüft…", "quick_scene_scope": "Die Szenenauswahl gilt für dieses Spiel in allen Ansichten."});
Object.assign(I18N["es"], {"card_status_title": "Estado de la tarjeta", "card_status_ready": "Lista — tarjeta activa", "card_status_no_save": "Aún no se encontró un guardado local.", "card_status_play": "Juega y guarda una vez para crear un guardado local.", "card_status_reader_error": "No se pudo leer el guardado.", "card_status_unsupported": "Este juego aún no tiene lector integrado o local.", "card_status_hidden": "Los ajustes actuales ocultan los campos de la tarjeta.", "card_status_unavailable": "Servicio de tarjetas no disponible. Actualiza para comprobarlo.", "card_status_sfw": "Oculto por SFW o pendiente de verificación SFW.", "card_status_retry": "Reintentar / Actualizar", "card_status_fields": "Ver controles de campos", "quick_saved_scope": "Campos del guardado — este juego", "quick_view_scope": "Aspecto — esta vista", "quick_library_scope": "El valor de biblioteca afecta a otros juegos.", "quick_preset_hint": "Cambiar el preajuste restablece los controles de cada campo.", "quick_reset_view": "Restablecer ajustes de vista", "quick_reset_fields": "Usar campos de tarjeta predeterminados", "quick_saving": "Guardando…", "card_status_loading": "Comprobando tarjeta…", "quick_scene_scope": "La escena se aplica a este juego en todas las vistas."});
Object.assign(I18N["pt-br"], {"card_status_title": "Status do cartão", "card_status_ready": "Pronto — cartão ativo", "card_status_no_save": "Nenhum save local encontrado ainda.", "card_status_play": "Jogue e salve uma vez para criar um save local.", "card_status_reader_error": "Não foi possível ler o save.", "card_status_unsupported": "Este jogo ainda não tem leitor integrado ou local.", "card_status_hidden": "Os ajustes atuais ocultam os campos do cartão.", "card_status_unavailable": "Serviço de cartões indisponível. Atualize para verificar.", "card_status_sfw": "Oculto por SFW ou aguardando verificação SFW.", "card_status_retry": "Tentar de novo / Atualizar", "card_status_fields": "Ver controles dos campos", "quick_saved_scope": "Campos do save — este jogo", "quick_view_scope": "Aparência — esta visualização", "quick_library_scope": "O padrão da biblioteca afeta outros jogos.", "quick_preset_hint": "Mudar a predefinição redefine os controles de cada campo.", "quick_reset_view": "Redefinir ajustes da visualização", "quick_reset_fields": "Usar campos padrão do cartão", "quick_saving": "Salvando…", "card_status_loading": "Verificando cartão…", "quick_scene_scope": "A cena se aplica a este jogo em todas as visualizações."});
Object.assign(I18N["zh-cn"], {"card_status_title": "卡片状态", "card_status_ready": "已就绪 — 卡片已启用", "card_status_no_save": "尚未找到本地存档。", "card_status_play": "游玩并保存一次以创建本地存档。", "card_status_reader_error": "读取存档失败。", "card_status_unsupported": "此游戏尚无内置或本地存档读取器。", "card_status_hidden": "当前设置隐藏了卡片字段。", "card_status_unavailable": "卡片服务不可用，请刷新后重试。", "card_status_sfw": "已被 SFW 设置隐藏或正在等待 SFW 验证。", "card_status_retry": "重试 / 刷新", "card_status_fields": "查看字段开关", "quick_saved_scope": "存档字段 — 当前游戏", "quick_view_scope": "外观 — 当前视图", "quick_library_scope": "库默认设置也会影响其他游戏。", "quick_preset_hint": "更改预设会重置各字段的自定义开关。", "quick_reset_view": "重置视图覆盖设置", "quick_reset_fields": "使用默认存档卡片字段", "quick_saving": "正在保存…", "card_status_loading": "正在检查卡片…", "quick_scene_scope": "场景选择适用于此游戏的所有视图。"});
function cardSettingsStatus(card, layout, settings, installed=false, unavailable=false) {
  // Privacy first, even when a failed refresh leaves an older card in memory.
  if (card?.sfw_pending || card?.sfw_hidden || card?.sfw_suppressed || settings?.sfw_suppressed ||
      (typeof sfwSuppressed === 'function' && sfwSuppressed(card?.appid,card,settings))) return 'sfw';
  if (unavailable || !card || !layout || !settings || !card.progress_state) return 'unavailable';
  const state=card.progress_state;
  if (state==='no_save' || state==='save_not_found') return installed===true ? 'play' : 'no_save';
  if (state==='reader_error') return 'reader_error';
  if (state==='unsupported') return 'unsupported';
  if (state!=='ready') return 'unavailable';
  const display=card.display||{}, sections=layout.sections||{}, block=card.block||{};
  const story=display.story!==false && ((sections.place!==false && (block.title || block.sub)) ||
    (sections.objective!==false && (block.objective || block.objective_detail || block.detail)));
  const facts=display.facts!==false && (card.available_facts||card.facts||[]).some(f=>!f.hidden &&
    !(layout.hidden_facts||[]).includes(f.id) && !(display.hidden_fact_ids||[]).includes(f.id) && !(f.people && display.characters===false));
  const hidden=display.story===false || display.facts===false || sections.place===false || sections.objective===false ||
    (layout.hidden_facts||[]).length || (display.hidden_fact_ids||[]).length || (card.available_facts||[]).some(f=>f.hidden);
  return !story && !facts && hidden ? 'hidden' : 'ready';
}
function cardSettingsInstalled(appid) {
  try {
    const app=window.appStore?.GetAppOverviewByAppID?.(Number(appid));
    return app?.local_per_client_data?.installed===true || app?.BIsInstalled?.()===true;
  } catch (_) { return false; }
}
function CardSettingsStatus({state, retry, fields, text=t}) {
  return h('div',{className:'continue-card-status','data-card-status':state,role:'status','aria-live':'polite'},
    h('strong',null,text('card_status_title')+': '),text('card_status_'+(state==='play'?'no_save':state)),
    state==='play'?h('small',{style:{display:'block'}},text('card_status_play')):null,
    ['reader_error','unavailable'].includes(state)&&retry?h(DFL.ButtonItem,{layout:'below',onClick:retry},text('card_status_retry')):null,
    state==='hidden'&&fields?h(DFL.ButtonItem,{layout:'below',onClick:fields},text('card_status_fields')):null);
}
// END CARD SETTINGS STATUS

function continueMusicAllowed(settings) {
  const provider = settings?.music_provider || (settings?.standalone ? "auto" : "continue");
  const present = (window.DeckyPluginLoader?.plugins || []).some(p => p?.name === "Game Theme Music" || p?.name === "SDH-GameThemeMusic");
  return provider !== "theme" && (provider !== "auto" || !present);
}

// BEGIN EMPTY STATE UX — shared by Deck and the generated PC bundle.
const EMPTY_TEXT = {
  en: {
    no_save: "Play once to create a save — Continue? updates automatically.",
    save_not_found: "Save not found — open the game and save once, and the card will update.",
    unsupported: "Save progress is not supported for this game yet.",
    reader_error: "Save progress is unavailable right now. You can keep playing."
  },
  ru: {
    no_save: "Создай первое сохранение — Continue? обновится автоматически.",
    save_not_found: "Сейв не найден — открой игру и сохранись, карточка обновится.",
    unsupported: "Прогресс сохранений этой игры пока не поддерживается.",
    reader_error: "Сейчас не удалось прочитать прогресс. Можно продолжать играть."
  },
  uk: {
    no_save: "Створи перше збереження — Continue? оновиться автоматично.",
    save_not_found: "Збереження не знайдено — відкрий гру та збережися, картка оновиться.",
    unsupported: "Прогрес збережень цієї гри поки не підтримується.",
    reader_error: "Зараз не вдалося прочитати прогрес. Можна продовжувати грати."
  },
  de: {
    no_save: "Starte das Spiel einmal für einen Spielstand — Continue? aktualisiert sich automatisch.",
    save_not_found: "Spielstand nicht gefunden — starte das Spiel und speichere einmal, dann aktualisiert sich die Karte.",
    unsupported: "Spielstandsfortschritt wird für dieses Spiel noch nicht unterstützt.",
    reader_error: "Fortschritt ist gerade nicht verfügbar. Du kannst einfach weiterspielen."
  },
  es: {
    no_save: "Juega una vez para crear una partida guardada — Continue? se actualiza automáticamente.",
    save_not_found: "No se encontró el guardado — abre el juego y guarda una vez para actualizar la tarjeta.",
    unsupported: "El progreso de guardado aún no es compatible con este juego.",
    reader_error: "El progreso no está disponible ahora mismo. Puedes seguir jugando."
  },
  "pt-br": {
    no_save: "Jogue uma vez para criar um save — o Continue? atualiza automaticamente.",
    save_not_found: "Save não encontrado — abra o jogo e salve uma vez para atualizar o cartão.",
    unsupported: "O progresso de save ainda não é suportado neste jogo.",
    reader_error: "O progresso está indisponível no momento. Você pode continuar jogando."
  },
  "zh-cn": {
    no_save: "先游玩一次以创建存档，Continue? 会自动更新。",
    save_not_found: "未找到存档 — 打开游戏并保存一次，卡片将自动更新。",
    unsupported: "暂不支持读取此游戏的存档进度。",
    reader_error: "暂时无法读取存档进度，不影响正常游玩。"
  }
};
function emptyState(card, playedMins = null) {
  if (!card || card.progress_state === "ready") return null;
  // Only an explicit backend state can prove support or absence of a save.
  if (card.progress_state === "no_save") {
    const mins = (playedMins != null && Number.isFinite(Number(playedMins)))
      ? Number(playedMins)
      : Number(card.universal?.playtime_minutes || 0);
    return mins > 0 ? "save_not_found" : "no_save";
  }
  if (["save_not_found", "unsupported", "reader_error"].includes(card.progress_state)) return card.progress_state;
  return card.deck_error ? "reader_error" : null;
}
function emptyMessage(card, language, playedMins = null) {
  const state = emptyState(card, playedMins);
  const norm = String(language || "en").toLowerCase().replace(/_/g, "-");
  const code = EMPTY_TEXT[norm] ? norm : (({ pt: "pt-br", zh: "zh-cn" })[norm.split("-")[0]] || norm.split("-")[0]);
  return state ? (EMPTY_TEXT[code] || EMPTY_TEXT.en)[state] : "";
}
function renderEmptyState(card, language, createElement, playedMins = null) {
  const state = emptyState(card, playedMins);
  // Most library games have no save reader: their page stays clean (logo + Steam facts), no "not supported" line.
  if (!state || state === "unsupported" || card.display?.story === false) return null;
  return createElement("div", { className: "gh-empty", "data-state": state,
    role: "status", "aria-live": "polite", style: { fontSize: "15px", opacity: .8,
      lineHeight: 1.4, maxWidth: "90%", marginTop: "10px", pointerEvents: "none" } },
    emptyMessage(card, language, playedMins));
}
async function cardWithinDeadline(load, appid, name, ms = 2500) {
  let timer;
  try {
    const result = await Promise.race([
      Promise.resolve().then(load),
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error("card deadline")), ms); })
    ]);
    if (!result || typeof result !== "object" || Array.isArray(result)) throw new Error("invalid card response");
    return result;
  } catch {
    return { appid, name, block: null, facts: [], media: {}, progress_state: "reader_error" };
  } finally {
    clearTimeout(timer);
  }
}
// END EMPTY STATE UX

// BEGIN CARD META HELPERS — shared by Deck and the generated PC bundle.
function resolveCardPlaytime(ov, card) {
  if (ov && typeof ov.minutes_playtime_forever === "number" && Number.isFinite(ov.minutes_playtime_forever) && ov.minutes_playtime_forever >= 0) {
    if (ov.minutes_playtime_forever > 0) return ov.minutes_playtime_forever;
    if (ov.app_type === 1) return 0;
  }
  const bk = Number(card?.universal?.playtime_minutes || 0);
  return Number.isFinite(bk) && bk > 0 ? bk : 0;
}
// END CARD META HELPERS

function uiDocument() {
  return window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.document || document;
}
function uiBusy(doc = uiDocument()) { return gameRunning() || doc?.visibilityState === "hidden"; }

// One cheap state watcher suspends all DOM/media work intervals. Visibility events wake immediately;
// the fallback only reads MainRunningApp/document state when Steam does not send lifetime events.
const activityListeners = new Set();
let activityTimer = null, activityDoc = null, activityReg = null;
function activityBeat() {
  const doc = uiDocument();
  if (doc !== activityDoc) {
    activityDoc?.removeEventListener?.("visibilitychange", activityBeat);
    activityDoc = doc; doc?.addEventListener?.("visibilitychange", activityBeat);
  }
  for (const f of activityListeners) f();
}
function watchUIActivity(fn) {
  activityListeners.add(fn);
  if (activityTimer == null) {
    activityTimer = setInterval(activityBeat, 1500);
    try { activityReg = window.SteamClient?.GameSessions?.RegisterForAppLifetimeNotifications?.(activityBeat); } catch {}
  }
  activityBeat();
  return () => {
    activityListeners.delete(fn);
    if (activityListeners.size) return;
    clearInterval(activityTimer); activityTimer = null;
    activityDoc?.removeEventListener?.("visibilitychange", activityBeat); activityDoc = null;
    try { activityReg?.unregister(); } catch {} activityReg = null;
  };
}
function activeInterval(fn, ms, getDoc = uiDocument, onPause = () => {}) {
  let timer = null, active = null;
  const run = () => { if (!uiBusy(getDoc())) fn(); };
  const clean = watchUIActivity(() => {
    const next = !uiBusy(getDoc());
    if (next === active) return;
    active = next;
    if (timer != null) { clearInterval(timer); timer = null; }
    if (next) { run(); timer = setInterval(run, ms); } else onPause();
  });
  return () => { clean(); if (timer != null) clearInterval(timer); };
}
let lastMediaContext;
function watchMediaContext() {
  return watchUIActivity(() => {
    const running = gameRunning();
    if (running === lastMediaContext) return;
    lastMediaContext = running;
    call("set_media_context", running).catch(() => { if (lastMediaContext === running) lastMediaContext = undefined; });
  });
}

// Retry the legacy busy response, but never revive a request superseded by a newer game/source.
async function refreshMediaLatest(appid, name, source = null, alive = () => true) {
  let result = null;
  for (let attempt = 0; attempt < 5 && alive(); attempt++) {
    if (uiBusy()) return { deferred: "running" };
    result = await call("refresh_media", appid, name, false, source, false);
    if (!alive()) return null;
    if (result?.deferred !== "busy" && result?.deferred !== "queued") return result;
    if (attempt < 4) await new Promise(resolve => setTimeout(resolve, Math.min(8000, 1000 * 2 ** attempt)));
  }
  return result;
}

// ───────────── icons (line drawings, 24×24) ─────────────

const ICONS = {
  trophy: ["M8 21h8", "M12 17v4", "M7 4h10v5a5 5 0 0 1-10 0V4z", "M17 5h3v2a3 3 0 0 1-3 3", "M7 5H4v2a3 3 0 0 0 3 3"],
  bolt: ["M13 2 4 14h7l-1 8 9-12h-7l1-8z"],
  level: ["M3 17l6-6 4 4 8-8", "M15 7h6v6"],
  shield: ["M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z"],
  coins: ["M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3z", "M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6", "M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"],
  gem: ["M6 3h12l4 6-10 12L2 9l4-6z", "M2 9h20", "M12 21 8 9l4-6 4 6-4 12"],
  clock: ["M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z", "M12 7v5l3 2"],
  scroll: ["M4 4h11a3 3 0 0 1 3 3v13H7a3 3 0 0 1-3-3V4z", "M8 8h6", "M8 12h6"],
  book: ["M4 4h11a3 3 0 0 1 3 3v13H7a3 3 0 0 1-3-3V4z", "M8 8h6", "M8 12h6"],
  heart: ["M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z"],
  pie: ["M21 12A9 9 0 1 1 12 3v9h9z", "M15 3.5A9 9 0 0 1 20.5 9H15V3.5z"],
  check: ["M20 6 9 17l-5-5"],
  cards: ["M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z", "M9 8h6"],
  signpost: ["M12 3v18", "M5 6h11l3 3-3 3H5z"],
  hourglass: ["M6 2h12", "M6 22h12", "M7 2v3l5 7-5 7v3", "M17 2v3l-5 7 5 7v3"],
  mask: ["M12 2c4 0 7 3 7 8 0 6-3 11-7 12-4-1-7-6-7-12 0-5 3-8 7-8z", "M9 10h.01", "M15 10h.01"],
  shrine: ["M3 21h18", "M5 21V10l7-6 7 6v11", "M10 21v-5h4v5"],
  beast: ["M4 20l4-10 4 5 4-9 4 14z"],
  tooth: ["M7 3C5 3 4 5 4 7c0 3 2 5 2 9 0 3 1 5 2 5s2-3 2-5 1-2 2-2 2 0 2 2 1 5 2 5 2-2 2-5c0-4 2-6 2-9 0-2-1-4-3-4-2 0-3 1-5 1S9 3 7 3z"],
  raven: ["M3 14c2 0 4-1 6-4 1.5-2 3-3 5-3 1.5 0 2.5.7 3 1.5L21 8l-2.5 2.5c0 4-3 7.5-8 7.5l-2 3-.5-3.5L4 16z", "M15 9.5h.01"],
  wheel: ["M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm0 18a8 8 0 1 1 8-8 8 8 0 0 1-8 8z", "M12 6v6l4 2"],
  leaf: ["M11 20A7 7 0 0 1 4 13c0-4 3.5-7.5 8-11 4.5 3.5 8 7 8 11a7 7 0 0 1-7 7z", "M12 2v18"],
  moon: ["M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"],
  jump: ["M12 4a2 2 0 1 0 0-4 2 2 0 0 0 0 4z", "M4 14l5-3 3 2 4-4 4 2", "M9 11v6l-3 4", "M14 13v4l4 4"],
  hanger: ["M12 4a2 2 0 0 0-2 2c0 1.1.9 2 2 2h.5l-8 7.5A2 2 0 0 0 6 18h12a2 2 0 0 0 1.5-3.3L12 8"],
  sun: ["M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z", "M12 1v2", "M12 21v2", "M4.2 4.2l1.4 1.4", "M18.4 18.4l1.4 1.4", "M1 12h2", "M21 12h2", "M4.2 19.8l1.4-1.4", "M18.4 5.6l1.4-1.4"],
  bag: ["M6 7h12l-1 13H7L6 7z", "M9 7V6a3 3 0 0 1 6 0v1"],
  camera: ["M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z", "M12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"],
  eye: ["M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"],
  flag: ["M5 22V3", "M5 4h12l-2 4 2 4H5"],
  gamepad: ["M7 8h10a5 5 0 0 1 4.7 6.7l-1 3A2 2 0 0 1 17.5 19L15 17H9l-2.5 2a2 2 0 0 1-3.2-1.3l-1-3A5 5 0 0 1 7 8z", "M7 12v4", "M5 14h4", "M16 13h.01", "M19 15h.01"],
  key: ["M21 2l-9.6 9.6", "M15 5l4 4", "M7 21a5 5 0 1 1 0-10 5 5 0 0 1 0 10z"],
  map: ["M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3V6z", "M9 3v15", "M15 6v15"],
  "map-pin": ["M12 22s7-6.2 7-13a7 7 0 1 0-14 0c0 6.8 7 13 7 13z", "M12 12a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"],
  potion: ["M9 2h6", "M10 2v6l-5 9a3 3 0 0 0 3 4h8a3 3 0 0 0 3-4l-5-9V2", "M7 15h10"],
  puzzle: ["M8 3h4a3 3 0 1 1 3 3h6v6a3 3 0 1 0 0 6v3h-6a3 3 0 1 0-6 0H3v-6a3 3 0 1 1 0-6V3h5z"],
  skull: ["M5 11a7 7 0 1 1 14 0v5l-3 2v3H8v-3l-3-2v-5z", "M9 12h.01", "M15 12h.01", "M10 17h4"],
  smile: ["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M8 9h.01", "M16 9h.01", "M8 14s1.5 3 4 3 4-3 4-3"],
  star: ["M12 2l3 6 6.5 1-4.7 4.6 1.1 6.4-5.9-3-5.9 3 1.1-6.4L2.5 9 9 8l3-6z"],
  sword: ["M14 4l6-2-2 6-9 9-4 1 1-4 9-9z", "M5 13l6 6", "M4 20l2-2"],
};
Object.assign(ICONS, {
  activity: ICONS.level, award: ICONS.trophy, badge: ICONS.shield, bookmark: ICONS.book,
  "check-circle": ICONS.check, coin: ICONS.coins, disc: ICONS.wheel, "help-circle": ICONS.check,
  orb: ICONS.gem, percent: ICONS.pie, target: ICONS.level, trend: ICONS.level, zap: ICONS.bolt,
});
const BUILTIN_ICONS = {"flag":"M3 2h2v20H3z M5 3h15l-4 5 4 5H5z","gem":"M5 3h14l4 6-11 14L1 9z","clock":"M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22z M11 5h2v6l4 2-1 2-5-3z","trophy":"M6 2h12v3h4v4c0 4-3 6-6 6l-2 2v3h5v2H5v-2h5v-3l-2-2c-4 0-6-3-6-6V5h4z M4 7v2c0 2 1 3 3 4L6 7z M18 7l-1 6c2-1 3-2 3-4V7z","sword":"M20 1l3 1-2 7-10 9 3 3-2 2-4-4-4 4-3-3 4-4-3-3 2-2 3 3 9-10z","star":"M12 1l3.4 7 7.6 1-5.5 5.5 1.3 7.5-6.8-3.5-6.8 3.5 1.3-7.5L1 9l7.6-1z","shield":"M12 1l10 4v6c0 6-5 10-10 12C7 21 2 17 2 11V5z","level":"M2 17h5v6H2z M9 11h5v12H9z M16 3h6v20h-6z","sun":"M11 0h2v4h-2z M11 20h2v4h-2z M0 11h4v2H0z M20 11h4v2h-4z M3 2l3 3-1 2-3-3z M18 5l3-3 1 2-3 3z M2 21l3-3 2 1-3 3z M18 19l1-1 3 3-2 1z M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14z","scroll":"M5 1h14a3 3 0 0 1 3 3v3h-5v13a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3v-3h5V4a3 3 0 0 0-2-3z M17 4v1h3V4z M4 19v1a1 1 0 0 0 2 0v-1z","pie":"M13 1v10h10A11 11 0 0 0 13 1z M11 3A10 10 0 1 0 21 13H11z","moon":"M16 1A11 11 0 1 0 23 17 10 10 0 0 1 16 1z","heart":"M12 22L2 12C-4 5 6-3 12 4c6-7 16 1 10 8z","eye":"M1 12c5-10 17-10 22 0-5 10-17 10-22 0z M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z M12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6z","book":"M2 2h8l2 2 2-2h8v19h-8l-2 2-2-2H2z M11 5v14h2V5z","wheel":"M12 1a11 11 0 1 0 0 22 11 11 0 0 0 0-22z M11 3v6L7 5a8 8 0 0 1 4-2z M13 3a8 8 0 0 1 4 2l-4 4z M19 7a8 8 0 0 1 2 4h-6z M21 13a8 8 0 0 1-2 4l-4-4z M17 19a8 8 0 0 1-4 2v-6z M11 21a8 8 0 0 1-4-2l4-4z M5 17a8 8 0 0 1-2-4h6z M3 11a8 8 0 0 1 2-4l4 4z","coins":"M11 2a8 4 0 1 0 0 8 8 4 0 0 0 0-8z M3 8v4c3 4 13 4 16 0V8c-4 4-12 4-16 0z M3 14v4c3 4 13 4 16 0v-4c-4 4-12 4-16 0z","raven":"M2 20l6-8-5-7 9 4 2-5 4-2 3 4-3 2-1 6-4 3-2 6-2-1 1-5z","check":"M2 11l4-3 4 5L19 2l4 3-13 17z","coin":"M11 2a8 4 0 1 0 0 8 8 4 0 0 0 0-8z M3 8v4c3 4 13 4 16 0V8c-4 4-12 4-16 0z M3 14v4c3 4 13 4 16 0v-4c-4 4-12 4-16 0z","orb":"M5 3h14l4 6-11 14L1 9z","trend":"M2 17h5v6H2z M9 11h5v12H9z M16 3h6v20h-6z","activity":"M2 17h5v6H2z M9 11h5v12H9z M16 3h6v20h-6z","award":"M6 2h12v3h4v4c0 4-3 6-6 6l-2 2v3h5v2H5v-2h5v-3l-2-2c-4 0-6-3-6-6V5h4z M4 7v2c0 2 1 3 3 4L6 7z M18 7l-1 6c2-1 3-2 3-4V7z","badge":"M12 1l10 4v6c0 6-5 10-10 12C7 21 2 17 2 11V5z","bookmark":"M2 2h8l2 2 2-2h8v19h-8l-2 2-2-2H2z M11 5v14h2V5z","check-circle":"M2 11l4-3 4 5L19 2l4 3-13 17z","target":"M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z M12 5a7 7 0 1 1 0 14 7 7 0 0 1 0-14z M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M12 10.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3z","camera":"M9 4l-2 2H4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-3l-2-2H9z M12 9a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9z","bolt":"M11 0h2v4h-2z M11 20h2v4h-2z M0 11h4v2H0z M20 11h4v2h-4z M3 2l3 3-1 2-3-3z M18 5l3-3 1 2-3 3z M2 21l3-3 2 1-3 3z M18 19l1-1 3 3-2 1z M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14z","zap":"M11 0h2v4h-2z M11 20h2v4h-2z M0 11h4v2H0z M20 11h4v2h-4z M3 2l3 3-1 2-3-3z M18 5l3-3 1 2-3 3z M2 21l3-3 2 1-3 3z M18 19l1-1 3 3-2 1z M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14z"};
function Icon({ name }) {
  // a picture of the game's own (icons/<appid>/<id>.png, put there by _apply_icons), as on the PC: "img:"
  if (typeof name === "string" && name.startsWith("img:")) return h("img", { className: "gh-icon-img gh-icon-own", src: DATA + name.slice(4) });
  if (standaloneIcons) return h("svg", { viewBox: "0 0 24 24", fill: "currentColor" }, h("path", { fillRule: "evenodd", d: BUILTIN_ICONS[name] || 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z M12 5a7 7 0 1 1 0 14 7 7 0 0 1 0-14z' }));
  const d = ICONS[name] || ICONS.check;
  return h("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" },
    ...d.map((p, i) => h("path", { key: i, d: p })));
}

// ───────────── choice of the background: shared by the page and the "…" menu ─────────────
// The menu lives in another window but in the same JS module: the page tells which game is open, the menu changes the mode of its background, the
// page redraws.

let viewing = null;                       // { appid, name, media, mode, source, standalone }
// Invalidate requests even when React batches an A -> B -> A navigation.
let viewingGeneration = 0;
const viewListeners = new Set();
const bgListeners = new Set();
const sourceListeners = new Set();
const settingsListeners = new Set();
let standaloneIcons = false;
function setViewing(v) {
  if (viewing?.appid !== v?.appid) ++viewingGeneration;
  viewing = v; viewListeners.forEach(f => f(v));
}
function useViewing() {
  const [v, setV] = useState(viewing);
  useEffect(() => { viewListeners.add(setV); setV(viewing); return () => viewListeners.delete(setV); }, []);
  return v;
}
const BG_LABELS = Object.fromEntries(["auto", "trailer", "gameplay", "image", "steam"].map(key => [key, { get label() { return t(`bg_${key}`); } }]));
const SOURCE_LABELS = Object.fromEntries(["steam", "youtube", "recording"].map(key => [key, { get label() { return t(`source_${key}`); } }]));

// ───────────── look ─────────────
// The card is drawn at a base size and scaled to the free space (see fitPanel). Sizes are CSS px: Steam's page on the Deck is 854×534
// at DPR 1.5 (a screenshot has 1280×800). The bar at the bottom (40 px) is not counted: themes hide it, and the row with Play stands at the edge.

// Shared game visuals start
function gameColorContrast(first, second) {
  const luminance = color => {
    if (!/^#[0-9a-f]{6}$/i.test(color || "")) return null;
    const v = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255)
      .map(n => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4);
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2];
  };
  const a = luminance(first), b = luminance(second);
  return a === null || b === null ? 0 : (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
}
function gamePlayPalette(accent) {
  const foreground = "#0b1016";
  return { background: gameColorContrast(accent, foreground) >= 4.5 ? accent : "#ffffff", foreground };
}
function gamePlayCss(accent, appid) {
  const ab = DFL.appActionButtonClasses || {};
  if (!ab.PlayButtonContainer || !ab.ButtonChild || !/^[1-9][0-9]{0,9}$/.test(String(appid))) return "";
  const p = gamePlayPalette(accent);
  const button = `:root:root[data-continue-visual="${appid}"] .${ab.PlayButtonContainer} .${ab.ButtonChild}`;
  return `${[button,button+":hover",button+".gpfocus",button+":focus-visible"].join(",")}{background:${p.background}!important;color:${p.foreground}!important;border-radius:3px!important;box-shadow:0 4px 16px rgba(0,0,0,.55)!important}
${button} svg,${button} *{color:${p.foreground}!important;fill:currentColor}
${ab.ButtonText ? `${button} .${ab.ButtonText}{font-family:"Noto Serif",Georgia,serif!important;font-weight:700!important;letter-spacing:.16em!important;text-transform:uppercase!important}` : ""}
${button}.gpfocus,${button}:focus-visible{outline:2px solid #fff!important;outline-offset:3px!important;box-shadow:0 0 0 3px #0b1016,0 4px 16px rgba(0,0,0,.55)!important}
${ab.Disabled ? `:root:root[data-continue-visual="${appid}"] .${ab.PlayButtonContainer}.${ab.Disabled} .${ab.ButtonChild}{opacity:.55}` : ""}`;
}
function gameCardPaletteCss(palette, appid) {
  if (!/^[1-9][0-9]{0,9}$/.test(String(appid))) return "";
  const blue = palette === "courier-blue";
  if (!blue && palette !== "courier-black") return "";
  const root = `:root[data-continue-visual="${appid}"] .gh-root`;
  const ink = blue ? "#a5c3d1" : "#f6d34c";
  const shade = blue ? "5,15,23" : "8,8,7";
  return `${root} .gh-kicker{color:${ink}!important}
${root} .gh-sub,${root} .gh-fl{color:${blue ? "#cfdee6" : "#e4e1d3"}!important}
${root} .gh-fact:not(.gh-rowstart)::before{background:${ink}!important;opacity:.3}
${root} .gh-shade{background:linear-gradient(92deg,rgba(${shade},.94),rgba(${shade},.72) 18%,rgba(${shade},0) 58%),linear-gradient(0deg,rgba(${shade},.96),rgba(${shade},0) 52%)!important}`;
}
const GAME_RAIL_CSS = `
.gh-rule .gh-rail{display:block;position:static;width:auto;height:auto;max-width:100%;max-height:100%;object-fit:contain;pointer-events:none;opacity:0}
.gh-rule.gh-has-rail{--rail:min(24px,var(--gh-rail-limit,48px),var(--gh-rail-room,24px));display:flex;justify-content:center;align-items:flex-start;left:calc(0px - var(--rail) - 4px)!important;width:var(--rail)!important;height:var(--gh-rail-height,384px);bottom:auto;max-width:48px!important;background:none!important;border:0!important;border-radius:0!important}
.gh-rule.gh-has-rail::before,.gh-rule.gh-has-rail::after{display:none!important}
.gh-rule.gh-has-rail .gh-rail{opacity:1}`;
function GameRail({ visual }) {
  const [ready, setReady] = useState(false);
  return h("div", { className: "gh-rule" + (ready ? " gh-has-rail" : ""), "aria-hidden": true },
    visual?.rail ? h("img", { className: "gh-rail", src: visual.rail, alt: "", "aria-hidden": true,
      onLoad: e => setReady(e.currentTarget.naturalWidth > 0), onError: () => setReady(false) }) : null);
}
const gameVisualOwners = new WeakMap();
function useGameVisualDocument(appid, rootRef, enabled) {
  useLayoutEffect(() => {
    const root = rootRef.current?.ownerDocument?.documentElement;
    if (!root || !enabled) return;
    const owner = {}; gameVisualOwners.set(root, owner);
    root.setAttribute("data-continue-visual", String(appid));
    return () => {
      if (gameVisualOwners.get(root) === owner) {
        root.removeAttribute("data-continue-visual"); gameVisualOwners.delete(root);
      }
    };
  }, [appid, !!enabled]);
}
function gameAdaptiveCss(visual, appid, liveAccent) {
  if (!visual?.adaptive || visual.rail || visual.palette || !/^[1-9][0-9]{0,9}$/.test(String(appid))) return "";
  const accent = /^#[0-9a-f]{6}$/i.test(liveAccent || "") ? liveAccent
    : (/^#[0-9a-f]{6}$/i.test(visual.accent || "") ? visual.accent : "#d8c088");
  const shade = /^\d{1,2},\d{1,2},\d{1,2}$/.test(visual.shade_rgb || "") ? visual.shade_rgb : "6,8,12";
  const r = parseInt(accent.slice(1, 3), 16), g = parseInt(accent.slice(3, 5), 16), b = parseInt(accent.slice(5, 7), 16);
  const root = `:root[data-continue-visual="${appid}"] .gh-root`;
  return `${root} .gh-shade{background:linear-gradient(92deg,rgba(${shade},.93) 0%,rgba(${shade},.79) 34%,rgba(${shade},.36) 62%,rgba(${shade},0) 82%),linear-gradient(180deg,rgba(${shade},.46) 0%,rgba(${shade},0) 18%,rgba(${shade},.16) 60%,rgba(${shade},.88) 100%)!important}
${root} .gh-rule:not(.gh-has-rail){width:2px;background:linear-gradient(180deg,${accent} 0%,rgba(${r},${g},${b},.48) 55%,rgba(${r},${g},${b},.06) 100%)!important;box-shadow:0 0 12px rgba(${r},${g},${b},.35)}
${root} .gh-rule:not(.gh-has-rail)::before{content:"";position:absolute;left:-2.5px;top:-4px;width:7px;height:7px;background:${accent};transform:rotate(45deg);box-shadow:0 0 10px rgba(${r},${g},${b},.65)}
${root} .gh-kicker{color:${accent}!important;text-shadow:0 0 14px rgba(${r},${g},${b},.32),0 1px 6px rgba(0,0,0,.85)}
${root} .gh-fact svg{color:${accent};filter:drop-shadow(0 1px 6px rgba(0,0,0,.85)) drop-shadow(0 0 8px rgba(${r},${g},${b},.24))}`;
}
function extractHeroAccent(img) {
  try {
    if (typeof document === "undefined" || !img || !img.naturalWidth || !img.naturalHeight) return null;
    const c = document.createElement("canvas");
    c.width = 24; c.height = 14;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    if (!ctx) return null;
    ctx.drawImage(img, 0, 0, 24, 14);
    const data = ctx.getImageData(0, 0, 24, 14).data;
    const buckets = new Array(12).fill(0).map(() => ({ w: 0, r: 0, g: 0, b: 0 }));
    for (let i = 0; i < data.length; i += 4) {
      const r = data[i] / 255, g = data[i + 1] / 255, b = data[i + 2] / 255;
      const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min, l = (max + min) / 2;
      if (d < 0.12 || l < 0.12 || l > 0.90) continue;
      let h = max === r ? ((g - b) / d + (g < b ? 6 : 0)) : (max === g ? ((b - r) / d + 2) : ((r - g) / d + 4));
      const bi = Math.min(11, Math.floor((h / 6) * 12));
      const w = d * (1 - Math.abs(l - 0.52));
      buckets[bi].w += w; buckets[bi].r += data[i] * w; buckets[bi].g += data[i + 1] * w; buckets[bi].b += data[i + 2] * w;
    }
    let best = null;
    for (const bk of buckets) if (bk.w > 0.35 && (!best || bk.w > best.w)) best = bk;
    if (!best) return null;
    let r = best.r / best.w / 255, g = best.g / best.w / 255, b = best.b / best.w / 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
    let h = d === 0 ? 0 : (max === r ? ((g - b) / d + (g < b ? 6 : 0)) : (max === g ? ((b - r) / d + 2) : ((r - g) / d + 4))) / 6;
    let l = (max + min) / 2;
    let s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
    s = Math.max(0.28, Math.min(0.56, s));
    l = Math.max(0.64, Math.min(0.78, l));
    const hue2rgb = (p, q, t) => {
      if (t < 0) t += 1; if (t > 1) t -= 1;
      if (t < 1 / 6) return p + (q - p) * 6 * t;
      if (t < 1 / 2) return q;
      if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
      return p;
    };
    const toHex = li => {
      const q = li < 0.5 ? li * (1 + s) : li + s - li * s, p = 2 * li - q;
      const ch = [hue2rgb(p, q, h + 1 / 3), hue2rgb(p, q, h), hue2rgb(p, q, h - 1 / 3)];
      return "#" + ch.map(v => Math.round(Math.max(0, Math.min(255, v * 255))).toString(16).padStart(2, "0")).join("");
    };
    let hex = toHex(l);
    while (l < 0.86 && gameColorContrast(hex, "#0b1016") < 5.2) { l += 0.04; hex = toHex(l); }
    return gameColorContrast(hex, "#0b1016") >= 4.8 ? hex : null;
  } catch { return null; }
}
// Shared game visuals end

const CSS = (accent, hideSteamLogo) => `
.gh-root{position:absolute;left:0;top:0;right:0;height:534px;z-index:0;pointer-events:none;overflow:hidden}
.gh-bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;animation:gh-fade .8s ease}
@keyframes gh-fade{from{opacity:0}to{opacity:1}}
.gh-shade{position:absolute;inset:0;background:
 linear-gradient(90deg,rgba(6,8,12,.92) 0%,rgba(6,8,12,.8) 36%,rgba(6,8,12,.38) 62%,rgba(6,8,12,0) 80%),
 linear-gradient(180deg,rgba(6,8,12,.45) 0%,rgba(6,8,12,0) 18%,rgba(6,8,12,.15) 60%,rgba(6,8,12,.85) 100%)}
/* the shade above is made for one line of facts: more of them reach up to where a bright picture would drown them */
.gh-shade::before{content:"";position:absolute;left:0;right:0;bottom:0;height:var(--gh-tall-facts,0);
 background:linear-gradient(180deg,rgba(6,8,12,0),rgba(6,8,12,.42) 64px)}
.gh-panel{position:absolute;left:36px;top:40px;width:440px;color:#f1f4f7;transform-origin:0 0;animation:gh-in .5s ease}
.gh-root:has(~div[style*="--controls-overview-height"]) .gh-panel,div[style*="--controls-overview-height"]~.gh-root .gh-panel{opacity:0;transition:opacity .2s}
@keyframes gh-in{from{opacity:0}to{opacity:1}}
.gh-rule{position:absolute;left:-14px;top:2px;bottom:4px;width:2px;border-radius:1px;background:linear-gradient(180deg,rgba(255,255,255,.32),rgba(255,255,255,.04))}
.gh-logo{display:block;max-height:62px;max-width:290px;margin:0 0 14px;filter:drop-shadow(0 2px 10px rgba(0,0,0,.65))}
.gh-logo.gh-logo-dark{filter:invert(1) hue-rotate(180deg) drop-shadow(0 2px 10px rgba(0,0,0,.65))}
.gh-logo.gh-logo-halo{filter:drop-shadow(0 0 .5px rgba(255,255,255,.95)) drop-shadow(0 0 .5px rgba(255,255,255,.95)) drop-shadow(0 0 7px rgba(255,255,255,.35))}
.gh-logo-text{font-family:"Noto Serif","DejaVu Serif",Georgia,serif;font-size:26px;letter-spacing:.08em;text-transform:uppercase;margin:0 0 14px;text-shadow:0 2px 12px rgba(0,0,0,.7)}
.gh-kicker{font:700 11.5px/1 "Motiva Sans",Arial,sans-serif;letter-spacing:.18em;text-transform:uppercase;color:${accent};margin-bottom:8px}
.gh-title{font-family:"Noto Serif","DejaVu Serif","Liberation Serif",Georgia,serif;font-size:33px;line-height:1.08;font-weight:400;text-shadow:0 2px 12px rgba(0,0,0,.75)}
.gh-sub{font-family:"Noto Serif","DejaVu Serif","Liberation Serif",Georgia,serif;font-style:italic;font-size:21px;line-height:1.2;color:#e2e7ee;margin-top:5px;text-shadow:0 2px 10px rgba(0,0,0,.75)}
.gh-detail{font-family:"Noto Serif","DejaVu Serif","Liberation Serif",Georgia,serif;font-style:italic;font-size:14px;line-height:1.42;color:#d6dde6;margin-top:7px;display:-webkit-box;-webkit-line-clamp:20;-webkit-box-orient:vertical;overflow:hidden;text-shadow:0 1px 8px rgba(0,0,0,.8)}
.gh-lead{font-size:16px;line-height:1.45;margin-top:4px;color:#e4e9ef}
.gh-factbar{position:absolute;left:36px;bottom:92px;display:grid;column-gap:30px;row-gap:12px;align-items:center;color:#f1f4f7;transform-origin:0 100%;animation:gh-in .5s ease}
.gh-factbar.gh-flow{display:flex;flex-wrap:wrap}
.gh-factbar.gh-flow .gh-fact{flex:none}
.gh-factbar.gh-flow :is(.gh-people,.gh-wide,.gh-ic-span){flex-basis:100%}
.gh-fact{display:flex;align-items:center;gap:9px;white-space:nowrap}
.gh-fact svg{width:24px;height:24px;color:#eef2f6;flex:none}
.gh-fact.gh-people{grid-column:1/-1;flex-direction:column;align-items:flex-start;gap:7px;width:0;min-width:100%}
.gh-people .gh-hd{display:flex;gap:14px;align-items:baseline}
.gh-fact.gh-wide{grid-column:1/-1;width:0;min-width:100%}   /* a long line has a row of its own and does not widen the columns */   /* a row of its own; the columns of the others keep their width */
.gh-pp-row{display:flex;gap:16px;align-items:flex-end}
.gh-pp{display:flex;flex-direction:column;align-items:center;gap:3px;position:relative}
.gh-pp img{width:58px;height:58px;object-fit:contain;filter:drop-shadow(0 2px 6px rgba(0,0,0,.8))}
.gh-pp span{font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:#dfe5ec}
.gh-pp.dead img{opacity:.22;filter:grayscale(1)}.gh-pp.dead span{opacity:.4;text-decoration:line-through}
.gh-pp-ph{width:58px;height:58px;border-radius:50%;background:rgba(255,255,255,.15)}
.gh-fact.gh-icons{align-items:flex-start}
.gh-factbar:has(.gh-icons){align-items:start}
.gh-ic-row{display:flex;align-items:center;gap:9px;margin-top:6px;height:34px}
.gh-ic{position:relative;display:flex}
.gh-ic img{width:34px;height:34px;object-fit:contain;filter:drop-shadow(0 2px 5px rgba(0,0,0,.75))}
.gh-ic-ach .gh-ic-row{gap:7px}
.gh-ic-ach .gh-ic img{width:30px;height:30px;border-radius:50%;object-fit:cover;filter:none;
  box-shadow:0 0 0 1.5px rgba(201,168,118,.6),0 2px 6px rgba(0,0,0,.6)}
.gh-ic-ach .gh-ic img.gh-ic-steam-gray{filter:grayscale(1) brightness(.75)}
.gh-ic-ach .gh-ic:not(.gh-ic-got)::after{content:"";position:absolute;right:-3px;bottom:-3px;width:12px;height:12px;border-radius:50%;
  background:#1d1e21 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%23e6d6b4'%3E%3Cpath d='M7 10V8a5 5 0 0 1 10 0v2h1a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zm2 0h6V8a3 3 0 0 0-6 0z'/%3E%3C/svg%3E") center/7px no-repeat;box-shadow:0 0 0 1px rgba(201,168,118,.75)}
.gh-wrap{--gh-icg:6px}   /* a row wider than the screen: closer first, then on two lines */
.gh-wrap .gh-fact{max-width:100%}
.gh-wrap .gh-ic-row{flex-wrap:wrap;height:auto;row-gap:5px}
.gh-ic-ph{width:30px;height:30px;border-radius:50%;background:rgba(255,255,255,.12)}
.gh-fact.gh-ic-span{grid-column:1/-1}
.gh-fact.gh-ic-span::before{display:none!important}
.gh-ic-fav .gh-ic-row{gap:var(--gh-icg,10px)}
.gh-ic-fav .gh-ic{align-items:center;gap:3px}
.gh-ic-fav .gh-ic img{width:28px;height:28px}
.gh-ic-v{font:700 13px/1 "Motiva Sans",Arial,sans-serif;color:#fff;letter-spacing:0;text-shadow:0 1px 8px rgba(0,0,0,.9)}
.gh-factbar:has(.gh-ic-fav){column-gap:24px}
.gh-factbar:has(.gh-ic-fav) .gh-fact:not(.gh-rowstart)::before{left:calc(var(--gh-cg-half,12px) * -1)!important}
.gh-ic-zero img,.gh-ic-zero .gh-ic-v{opacity:.45}
.gh-ic-full .gh-ic-v,.gh-fv.gh-full{color:#e6c98a}
.gh-factbar:has(.gh-ic-fav) .gh-fl{font-family:"Motiva Sans",Arial,sans-serif!important;font-weight:700!important}

.gh-fact img.gh-icon-own{width:34px;height:34px;flex:none;object-fit:contain;filter:drop-shadow(0 2px 6px rgba(0,0,0,.8))}
.gh-fl{font:700 9.5px/1.15 "Motiva Sans",Arial,sans-serif;letter-spacing:.12em;text-transform:uppercase;color:#b4bfcc}
.gh-fv{font-family:"Noto Serif","DejaVu Serif","Liberation Serif",Georgia,serif;font-weight:700;font-size:16px;color:#fff;margin-top:2px}
.gh-fact,.gh-fv,.gh-fl{text-shadow:0 1px 8px rgba(0,0,0,.9)}
.gh-shot{position:absolute;right:28px;bottom:92px;border-radius:8px;overflow:hidden;box-shadow:0 10px 30px rgba(0,0,0,.7),0 0 0 1px rgba(255,255,255,.18);animation:gh-in .5s ease}
.gh-shot img{display:block;width:100%;height:100%;object-fit:cover}
.gh-shot div{position:absolute;left:0;right:0;bottom:0;padding:12px 9px 4px;background:linear-gradient(180deg,rgba(6,8,12,0),rgba(6,8,12,.9));display:flex;align-items:center;gap:5px;font:700 8.5px/1.2 "Motiva Sans",Arial,sans-serif;letter-spacing:.12em;text-transform:uppercase;color:#d0d8e2}
.gh-shot svg{width:12px;height:12px;color:${accent};flex:none}
@media (prefers-reduced-motion: reduce){.gh-bg,.gh-panel,.gh-factbar,.gh-shot{animation:none!important}}
${hideSteamLogo ? `.${DFL.appDetailsHeaderClasses?.BoxSizerContainer || "gh-none"},.${DFL.appDetailsHeaderClasses?.TopCapsule || "gh-none"}>div:has(svg>text){opacity:0!important}` : ""}
.hltb-info{display:none!important}
${playBarCss()}
${GAME_RAIL_CSS}
`;

// The row with Play and the round buttons has no box of its own, so the picture runs down to the edge of the window.
// Steam puts two layers under it: the row (dark in themes like Clean Gameview) and the whole page below the hero (.25).
// A Steam whose class names cannot be read hides them, and an update may add neighbours, so a missing name is replaced by
// the layer's place under the card, never by its number among the neighbours. The text gets a shadow for bright pictures;
// buttons have a background of their own.
function playBarCss() {
  const bs = DFL.basicAppDetailsSectionStylerClasses || {};
  const page = bs.AppDetailsRoot ? "." + bs.AppDetailsRoot : ".gh-root ~ .Panel > div > .Panel";
  const row = bs.PlaySection ? "." + bs.PlaySection : page + " > .Panel:first-child";
  return `${page},${row}{background:transparent!important;box-shadow:none!important}
${row} *{text-shadow:0 1px 6px rgba(0,0,0,.9),0 0 18px rgba(0,0,0,.6)}
${row} :where(button,button *,[role=button],[role=button] *){text-shadow:none}`;
}

// Fitting. The facts stand right above the row with Play and grow upwards: one line in the largest size that fits, else
// two lines as a grid (icon under icon). Groups of counters would stretch the columns of a grid, tear holes between the
// facts and push half of a long card out, so those flow from line to line like words, up to FIT.lines of them. Only when
// even that is not enough, the last and least important fact goes.
// The text above matters most, the description has to fit whole: first the type gets
// smaller, then the facts, then the column over a video gets wider and the type once more a little smaller than usual;
// after that the facts give back a line, and only in the very end the description is cut. The logo takes what is left.
const FIT = { width: 560, barRight: 826, top: 40, gap: 16, rootH: 534, barBottom: 92, barTop: 442, lines: 3,
  scales: [1.45, 1.35, 1.25, 1.15, 1.07, 1.0], tight: [0.94, 0.88], oneRow: [1.45, 1.35, 1.25, 1.15, 1.07, 1.0], twoRows: [1.25, 1.15, 1.07, 1.0],
  flow: [1.25, 1.15, 1.07, 1.0], logoH: [130, 112, 96, 84], logoMin: 66, logoW: 480 };

// The look for a big screen (PC, TV, a monitor at the Deck), in the units of the panel (x534/720 of the screen). There is
// room enough on it, so the type is never enlarged, only made smaller when something does not fit.
const FIT_DECK = { scales: FIT.scales, tight: FIT.tight, oneRow: FIT.oneRow, twoRows: FIT.twoRows, flow: FIT.flow, logoH: FIT.logoH, logoMin: FIT.logoMin, logoW: FIT.logoW };
const FIT_HUB = { scales: [1.0, 0.94, 0.88, 0.82], tight: [], oneRow: [1.0, 0.94, 0.88], twoRows: [1.0, 0.94], flow: [1.0, 0.94, 0.88], logoH: [85, 76, 68], logoMin: 52, logoW: 342 };
function useHubLook(on) { Object.assign(FIT, on ? FIT_HUB : FIT_DECK); }
const HUB_LOOK_CSS = `
.gh-kicker{font:400 12px/1.3 Georgia,"Times New Roman",serif!important;letter-spacing:.16em}
.gh-title{font-family:Georgia,"Times New Roman",serif;font-size:33.6px;line-height:1.08}
.gh-sub{font-family:Georgia,serif;font-size:22.7px;line-height:1.12}
.gh-detail{font-family:Georgia,serif;font-size:12.3px;line-height:1.55}
.gh-detail.gh-lead{font-size:14px;line-height:1.5}
.gh-fl{font:400 9.1px/1.18 Georgia,serif!important;letter-spacing:.12em}
.gh-fv{font-family:Georgia,serif;font-size:12.65px;line-height:1.24;font-weight:700;letter-spacing:.01em}
.gh-fact svg.gh-glyph{width:29px;height:29px}
.gh-fact .gh-icon-img{width:36px;height:36px}
`;

// The visible facts that open a line: the one before them stands further to the right.
function lineStarts(bar) {
  const shown = [...bar.querySelectorAll(".gh-fact")].filter(f => f.style.display !== "none");
  return new Set(shown.filter((f, i) => !i || f.offsetLeft <= shown[i - 1].offsetLeft));
}

function fitBar(bar, width, lines = FIT.lines, largest = Infinity) {
  const bottom = FIT.rootH - FIT.barBottom;
  if (!bar) return FIT.barTop = bottom;
  const facts = [...bar.querySelectorAll(".gh-fact")];
  const groups = bar.querySelector(".gh-icons");
  let count = facts.length;
  const tooWide = scale => bar.scrollWidth * scale > width + 1;
  const grid = (columns, scale) => {
    bar.classList.remove("gh-flow", "gh-wrap"); bar.style.width = "";
    bar.style.gridTemplateColumns = `repeat(${columns}, max-content)`;
    bar.style.transform = `scale(${scale})`;
    return !tooWide(scale);
  };
  const flow = (most, scale, wrap = false) => {
    bar.classList.add("gh-flow"); bar.classList.toggle("gh-wrap", wrap); bar.style.width = `${width / scale}px`;
    bar.style.gridTemplateColumns = "";
    bar.style.transform = `scale(${scale})`;
    return !tooWide(scale) && lineStarts(bar).size <= most;
  };
  const done = (scale, most) => {   // a narrow fact may still find room where the wide one before it did not
    for (const fact of facts.slice(count)) {
      fact.style.display = "";
      if (tooWide(scale) || lineStarts(bar).size > most) fact.style.display = "none";
    }
    return FIT.barTop = bottom - bar.offsetHeight * scale;
  };
  const show = () => facts.forEach((f, i) => { f.style.display = i < count ? "" : "none"; });
  for (; count > 1; count--) {
    show();
    for (const scale of FIT.oneRow) if (scale <= largest && grid(count, scale)) return done(scale, 1);
    if (count < 3 && !groups) continue;
    if (!groups) for (const scale of FIT.twoRows) if (scale <= largest && grid(Math.ceil(count / 2), scale)) return done(scale, 2);
    for (let line = 2; line <= lines; line++)
      for (const scale of FIT.flow) if (scale <= largest && flow(line, scale)) return done(scale, line);
    if (groups && flow(lines, FIT.flow.at(-1), true)) return done(FIT.flow.at(-1), lines);   // a group wider than the screen
  }
  show();
  return done(FIT.oneRow.find(scale => grid(1, scale)) || FIT.oneRow.at(-1), 1);
}

function fitPanel(el, bar, logo, barWidth, shot, video) {
  if (!el) return;
  fitText(el, bar, logo, barWidth, shot, video);
  const facts = FIT.rootH - FIT.barTop;   // from the edge of the window, 92 of it is the row with Play
  el.parentElement?.style.setProperty("--gh-tall-facts", bar && facts > 240 ? facts + 40 + "px" : "0px");
}

function fitText(el, bar, logo, barWidth, shot, video) {
  const det = el.querySelector(".gh-detail");
  // With a live background the text stays narrower, smaller and up to four lines, so that the video is seen.
  // Without one (a picture, a game that is not installed) the description is large and whole.
  const narrow = video ? 470 : FIT.width;
  const scales = video ? FIT.scales.filter(x => x <= 1.15) : FIT.scales;
  let avail = 0, scale = 1;
  // Under CSS zoom getBoundingClientRect() counts in the units of the panel up to Chrome 127 and in those of the screen
  // later; offsetHeight is the same in both.
  const fits = () => el.offsetHeight * scale <= avail;
  const setLogo = (hv, sc) => { if (logo) { logo.style.maxHeight = (hv / sc) + "px"; logo.style.maxWidth = (FIT.logoW / sc) + "px"; } };
  const grow = sc => {   // everything fits: the logo gets the rest of the room
    for (const hv of FIT.logoH) { setLogo(hv, sc); if (fits()) return; }
    setLogo(FIT.logoMin, sc);
  };
  // Smaller facts first, then the text over a video takes its full width, then smaller type, then one line less.
  const least = FIT.flow.at(-1);
  const steps = [...FIT.flow.map((size, i) => [FIT.lines, i ? size : Infinity, scales, narrow]), [FIT.lines, least, video ? scales : [], FIT.width],
    [FIT.lines, least, FIT.tight, FIT.width], [FIT.lines - 1, Infinity, scales, narrow]];
  for (const [lines, largest, sizes, width] of steps) {
    if (!sizes.length) continue;
    if (lines < FIT.lines && !bar.classList.contains("gh-flow")) break;   // no line to give back
    const barTop = fitBar(bar, barWidth, lines, largest);
    if (shot) {   // the picture of the save stands in line with the facts; below 100 a place can't be recognised on a Deck
      const hgt = bar ? Math.max(100, Math.min(130, FIT.rootH - FIT.barBottom - barTop)) : 118;
      shot.style.height = hgt + "px"; shot.style.width = Math.round(hgt * 16 / 9) + "px";
    }
    avail = barTop - FIT.top - FIT.gap;
    if (det) det.style.webkitLineClamp = video ? "4" : "20";
    for (const sc of sizes) {
      scale = sc;
      el.style.width = (width / sc) + "px";
      el.style.transform = `scale(${sc})`;
      // Bound the PNG by available space, independently of the text height.
      // Both image dimensions stay auto so either limit scales it uniformly.
      el.style.setProperty("--gh-rail-height", Math.max(0, avail / sc - 2) + "px");
      el.style.setProperty("--gh-rail-room", Math.max(8, el.offsetLeft / sc - 8) + "px");   // a larger text must not push it off the screen
      setLogo(FIT.logoMin, sc);
      if (fits()) { grow(sc); return; }
    }
    if (!bar) break;
  }
  el.style.width = FIT.width / scale + "px";
  for (const clamp of [6, 5, 4, 3, 2]) {   // the last resort: the description doesn't fit even in the smallest type
    if (det) det.style.webkitLineClamp = String(clamp);
    if (fits()) return;
  }
}

// ───────────── Steam's own row: story time beside the last session and the play time ─────────────
// Steam draws the row; we add clones of its own items, so they look the same, and shorten its long labels to make room before the buttons.

const PB_LABELS = new RegExp("^(" + [...new Set(Object.values(I18N).flatMap(d => d.steam_stats))].join("|") + ")$", "i");
const PB_SHORT = Object.fromEntries(Object.values(I18N).flatMap(d => d.steam_stats.slice(0, 3).map((label, i) => [label, { get label() { return t(["played", "last_played", "space"][i]); } }])));
function playBarStat(doc) {
  const labels = [...doc.querySelectorAll("div")].filter(d => d.childElementCount === 0 && PB_LABELS.test(d.textContent.trim()));
  const items = labels.map(l => l.parentElement?.parentElement).filter(Boolean);
  if (!items.length) {  // non-Steam games: Steam leaves the block of statistics empty, so we fill it ourselves
    const cls = DFL.playSectionClasses || {};
    const row = cls.GameStatsSection && doc.querySelector("." + cls.GameStatsSection);
    return row ? { row, template: null, labels: [] } : null;
  }
  const wrapped = it => it.parentElement?.classList.contains("tool-tip-source");
  const outer = it => wrapped(it) ? it.parentElement : it;
  return { row: outer(items[0]).parentElement, template: items.find(it => !wrapped(it)) || items[items.length - 1], labels };
}
function makeStat(doc, label, value) {  // an item of the row by Steam's own classes, when there is nothing to clone
  const cls = DFL.playSectionClasses || {};
  const el = (c, t) => { const d = doc.createElement("div"); d.className = c || ""; if (t != null) d.textContent = t; return d; };
  const stat = el(cls.GameStat), right = el(cls.GameStatRight);
  right.append(el(cls.PlayBarLabel, label), el(cls.PlayBarDetailLabel, value));
  stat.append(right);
  return stat;
}
// The story time stands in Steam's row only. What does not fit before the buttons is left out, not moved into the facts and not squeezed.
function usePlayBarHltb(rootRef, items) {
  const key = JSON.stringify(items);
  useEffect(() => {
    const labels = new Map(), rows = new Set(), nodes = new Set();
    const ensure = () => {
      const doc = rootRef.current?.ownerDocument;
      if (!doc || uiBusy(doc)) return;
      const found = doc && playBarStat(doc);
      if (!found) return;
      for (const l of found.labels) {
        const s = PB_SHORT[l.textContent.trim()];
        if (s) { if (!labels.has(l)) labels.set(l, { original: l.textContent, replacement: s.label }); l.textContent = s.label; }
      }
      if (!items.length || found.row.dataset.ghHltbDone === key) return;
      const { row, template: stat } = found;
      row.querySelectorAll("[data-gh-hltb]").forEach(n => n.remove());
      for (const it of items) {
        let c;
        if (stat) {
          c = stat.cloneNode(true);
          c.removeAttribute("tabindex");
          c.classList.remove("Focusable");
          const leafs = [...c.querySelectorAll("div")].filter(d => d.childElementCount === 0);
          if (leafs.length >= 2) { leafs[0].textContent = it.label; leafs[1].textContent = it.value; }
        } else c = makeStat(doc, it.label, it.value);
        c.setAttribute("data-gh-hltb", "1");
        nodes.add(c);
        row.appendChild(c);
      }
      const rr = row.getBoundingClientRect(), cy = rr.top + rr.height / 2;
      const right = [...doc.querySelectorAll(".Focusable")].map(b => b.getBoundingClientRect())
        .filter(r => r.width >= 40 && r.width <= 64 && Math.abs(r.top + r.height / 2 - cy) < 40 && r.left > rr.left + 60)
        .map(r => r.left);
      const limit = right.length ? Math.min(...right) - 12 : 840;
      const mine = [...row.querySelectorAll("[data-gh-hltb]")];
      const first = row.firstElementChild?.getBoundingClientRect().top ?? mine[0].getBoundingClientRect().top;
      const bad = n => { const r = n.getBoundingClientRect(); return r.right > limit || Math.abs(r.top - first) > 6; };
      while (mine.length && bad(mine[mine.length - 1])) mine.pop().remove();  // the completionist time leaves first, then the story time
      row.dataset.ghHltbDone = key;
      rows.add(row);
    };
    const stop = activeInterval(ensure, 800, () => rootRef.current?.ownerDocument || uiDocument());
    return () => {
      stop();
      for (const n of nodes) n.remove();
      for (const row of rows) if (row.dataset.ghHltbDone === key) delete row.dataset.ghHltbDone;
      for (const [label, text] of labels) if (label.textContent === text.replacement) label.textContent = text.original;
    };
  }, [key]);
}

// ───────────── buttons in Steam's row on the right: the store, and streaming from the PC for non-Steam shortcuts ─────────────
// They go into Steam's own row next to the controller and the settings, so the D-pad walks over them like over the others: SP_JSX is caught for the
// element with the class AppButtons.

let aliasMap = {};  // our shortcut → the copy of the same game on the PC (streaming)
const STORE_SVG = h("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", style: { width: "26px", height: "26px" } },
  h("path", { d: "M3 4h2.2l2.3 11h10.6l2-8H6.4" }), h("circle", { cx: 9.5, cy: 19.5, r: 1.4 }), h("circle", { cx: 17, cy: 19.5, r: 1.4 }));
const STREAM_SVG = h("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", style: { width: "26px", height: "26px" } },
  h("rect", { x: 3, y: 4, width: 18, height: 12, rx: 1.5 }), h("path", { d: "M8 20h8" }), h("path", { d: "M12 16v4" }), h("path", { d: "M10 8.5l4 1.5-4 1.5z" }));

function currentAppId() {
  try {
    const p = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_history?.location?.pathname || "";
    const m = p.match(/^\/library\/app\/(\d+)/);
    return m ? Number(m[1]) : null;
  } catch (e) { return null; }
}

// A dark logo is lost on the dark shade. Black ones are shown in light colours (the hue stays); a logo of which only
// some parts are black (Ghost of Tsushima, Forza Horizon) too, unless its light parts would be lost then: it gets a light edge.
function logoLook(d, w, hgt) {
  const turned = (r, g, b) => {   // what invert(1) hue-rotate(180deg) makes of it, the brightest channel
    r = 255 - r; g = 255 - g; b = 255 - b;
    return Math.min(255, Math.max(-.574 * r + 1.43 * g + .144 * b, .426 * r + .43 * g + .144 * b, .426 * r + 1.43 * g - .856 * b));
  };
  let sum = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 60) { sum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]; n++; }
  if (n <= 30) return "";
  if (sum / n < 70) return "invert";
  let parts = 0, lost = 0, lostTurned = 0;   // squares of 8 x 8 with something of the logo in them
  for (let y = 0; y < hgt; y += 8) for (let x = 0; x < w; x += 8) {
    let all = 0, ink = 0, seen = 0, seenTurned = 0;
    for (let v = y; v < Math.min(hgt, y + 8); v++) for (let u = x; u < Math.min(w, x + 8); u++) {
      const i = (v * w + u) * 4, r = d[i], g = d[i + 1], b = d[i + 2];
      all++;
      if (d[i + 3] < 204) continue;
      ink++;
      if (Math.max(r, g, b) > 80) seen++;
      if (turned(r, g, b) > 80) seenTurned++;
    }
    if (ink < all * .12) continue;
    parts++;
    if (seen < ink * .12 && ink < all * .9) lost++;   // a full square is a plate under the words, not a letter
    if (seenTurned < ink * .12) lostTurned++;
  }
  return lost <= parts * .39 ? "" : lostTurned <= parts * .05 ? "invert" : "halo";
}
// Measured on a copy of the picture: one from another address (Decky :1337, the PC service) without CORS would taint the
// canvas, and crossOrigin on the picture itself would keep it from loading when the header is missing.
const __ghLogoDark = new Map();
function logoIsDark(src) {   // "invert", "halo" or ""
  if (__ghLogoDark.has(src)) return Promise.resolve(__ghLogoDark.get(src));
  const measure = img => {
    const w = 96, hgt = Math.max(1, Math.round(w * img.naturalHeight / img.naturalWidth));
    const c = document.createElement("canvas"); c.width = w; c.height = hgt;
    const g = c.getContext("2d"); g.imageSmoothingQuality = "high"; g.drawImage(img, 0, 0, w, hgt);
    return logoLook(g.getImageData(0, 0, w, hgt).data, w, hgt);
  };
  return new Promise(res => {
    const img = new Image();
    if (!src.startsWith(location.origin)) img.crossOrigin = "anonymous";
    img.onload = () => { let v = ""; try { v = measure(img); } catch (e) {} __ghLogoDark.set(src, v); res(v); };
    img.onerror = () => { __ghLogoDark.set(src, ""); res(""); };
    img.src = src;
  });
}

// ───────────── ProtonDB ─────────────
// How well a game runs on Linux: a button on the right (opens the reports on protondb.com) and a mark on the cover in the library beside the Deck
// badge. Not on Windows, where it says nothing. Switched off with pdb_button / pdb_tiles.
const IS_LINUX = /linux/i.test(navigator.userAgent || "") && !/windows/i.test(navigator.userAgent || "");
const PDB = {
  native: { c: "#62c462", get ru() { return t("pdb_native"); } }, platinum: { c: "#b4c7dc", get ru() { return t("pdb_platinum"); } },
  gold: { c: "#cfb53b", get ru() { return t("pdb_gold"); } }, silver: { c: "#a8a8a8", get ru() { return t("pdb_silver"); } }, bronze: { c: "#cd7f32", get ru() { return t("pdb_bronze"); } },
  borked: { c: "#ff5c5c", get ru() { return t("pdb_borked"); } }, pending: { c: "#8a96a3", get ru() { return t("pdb_pending"); } }, none: { c: "#6b7682", get ru() { return t("pdb_none"); } },
};
let pdbPrefs = { pdb_button: true, pdb_tiles: true };
const pdbCache = new Map();
let _pdbLastSfwSig = "";
function _pdbSyncSfwCache(s) {
  const sig = JSON.stringify([!!s?.sfw_mode, Array.isArray(s?.sfw_hidden_appids) ? s.sfw_hidden_appids.map(String).sort() : []]);
  if (sig !== _pdbLastSfwSig) {
    _pdbLastSfwSig = sig;
    pdbCache.clear();
  }
}
function pdbGet(appid) {
  _pdbSyncSfwCache(pluginSettings);
  if (sfwSuppressed(appid, null, pluginSettings)) return Promise.resolve(null);
  if (!pdbCache.has(appid)) {
    const reqSig = _pdbLastSfwSig;
    const p = call("get_protondb", appid).then(v => {
      if (_pdbLastSfwSig !== reqSig || sfwSuppressed(appid, null, pluginSettings)) {
        pdbCache.delete(appid);
        return null;
      }
      return v;
    }).catch(() => null);
    pdbCache.set(appid, p);
  }
  return pdbCache.get(appid);
}
function pdbKey(v) { return v ? (PDB[v.tier] ? v.tier : (v.tier ? "pending" : "none")) : null; }
// The ProtonDB atom in the colour of the rating. Special states have a shape of their own: platinum a spark, native a tick, borked is crossed out,
// few or no reports are dashed.
function pdbSvg(tier, px) {
  const c = (PDB[tier] || PDB.none).c, dash = tier === "pending" || tier === "none" ? ' stroke-dasharray="2.2 2"' : "";
  const orb = a => `<ellipse cx="12" cy="12" rx="9.5" ry="3.6" transform="rotate(${a} 12 12)" fill="none" stroke="${c}" stroke-width="1.6"${dash}/>`;
  let extra = "";
  if (tier === "platinum") extra = `<path d="M19.5 1.5l.9 2 2 .9-2 .9-.9 2-.9-2-2-.9 2-.9z" fill="${c}"/>`;
  if (tier === "native") extra = `<path d="M15.5 19.5l2.2 2.2 4.3-4.6" fill="none" stroke="${c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;
  if (tier === "borked") extra = `<path d="M4 20L20 4" stroke="#14181d" stroke-width="4" stroke-linecap="round"/><path d="M4 20L20 4" stroke="${c}" stroke-width="2" stroke-linecap="round"/>`;
  return `<svg viewBox="0 0 24 24" width="${px}" height="${px}" style="display:block">${orb(0)}${orb(60)}${orb(120)}<circle cx="12" cy="12" r="2.1" fill="${c}"/>${extra}</svg>`;
}
function pdbOpen(appid) {
  const url = `https://www.protondb.com/app/${appid}`;
  try { DFL.Navigation.NavigateToExternalWeb(url); } catch (e) { try { SteamClient.URL.ExecuteSteamURL("steam://openurl/" + url); } catch (e2) { log("pdb", e2); } }
}

function patchLibraryPdb() {
  if (!IS_LINUX || !DFL.findClassModule) return () => {};
  // the classes sit in different modules of Steam: the compatibility mark in one, the tile of the library in another
  const m = DFL.findClassModule(x => x.SteamDeckCompatInfo && x.SteamDeckCompatLogo);
  // Vite-based Steam (12.2026) keeps no readable class names: the badge is the only element made of exactly two 20×20 icons
  const PAIR = 'svg[viewBox="0 0 20 20"]:first-child + svg[viewBox="0 0 20 20"]:last-child';
  const mb = DFL.findClassModule(x => x.LibraryItemBox) || {};
  const info = m ? String(m.SteamDeckCompatInfo).split(" ")[0] : null, box = mb.LibraryItemBox ? String(mb.LibraryItemBox).split(" ")[0] : null;
  let obs = null, doc = null, w = null, raf = 0, langReady = false, alive = true;
  languageReady.then(() => { langReady = true; if (alive) scan(); });
  const appidOf = el => {  // the appid of a tile comes from the React props, going up the tree
    const tile = (box && el.closest("." + box)) || el;  // the home screen has a tile of its own: start from the mark itself
    const k = Object.keys(tile).find(x => x.startsWith("__reactFiber"));
    let f = k ? tile[k] : null;
    for (let i = 0; f && i < 40; i++, f = f.return) {
      const p = f.memoizedProps || {};
      const a = p.app?.appid ?? p.appid ?? p.appOverview?.appid ?? p.overview?.appid;
      if (a) return Number(a);
    }
    return null;
  };
  let dirty = true, stopActivity = () => {};
  const paused = () => doc.hidden || (typeof uiBusy === "function" && uiBusy(doc));
  const resume = () => {
    if (alive && doc && langReady && dirty && !paused() && !raf) raf = w.requestAnimationFrame(scan);
  };
  const scan = () => {
    raf = 0;
    if (!alive || !doc) return;
    if (!langReady || paused()) { dirty = true; return; }
    dirty = false;
    if (!pdbPrefs.pdb_tiles) { doc.querySelectorAll(".gh-pdb-tile").forEach(e => e.remove()); return; }
    // a virtual list may show another game in the same tile
    doc.querySelectorAll(".gh-pdb-tile").forEach(e => { if (e.parentElement && Number(e.dataset.app) !== appidOf(e.parentElement)) e.remove(); });
    const badges = info ? [...doc.querySelectorAll("." + info)] : [...doc.querySelectorAll(PAIR)].map(e => e.parentElement);
    badges.forEach(el => {
      if (el.querySelector(":scope > .gh-pdb-tile")) return;
      const appid = appidOf(el);
      if (!appid || appid >= 0x80000000) return;
      const span = doc.createElement("span");
      span.className = "gh-pdb-tile"; span.dataset.app = appid;
      span.style.cssText = "display:inline-flex;align-items:center;margin:0 5px 0 2px";
      el.insertBefore(span, el.firstChild);
      pdbGet(appid).then(v => {
        const t = pdbKey(v);
        if (!alive || !t || t === "none") { span.style.display = "none"; return; }
        span.innerHTML = pdbSvg(t, 19);
        span.title = "ProtonDB: " + PDB[t].ru;
      });
    });
  };
  const start = () => {
    w = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow;
    if (!w?.document?.body) return false;
    doc = w.document;
    const own = n => n?.classList?.contains("gh-pdb-tile") || n?.parentElement?.closest?.(".gh-pdb-tile");
    obs = new w.MutationObserver(records => {
      if (!alive) return;
      if (paused()) { dirty = true; return; }
      if (records.length && records.every(r => own(r.target) || ([...r.addedNodes, ...r.removedNodes].length && [...r.addedNodes, ...r.removedNodes].every(own)))) return;
      dirty = true;
      resume();
    });
    obs.observe(doc.body, { childList: true, subtree: true });
    if (langReady) scan();
    doc.addEventListener("visibilitychange", resume);
    stopActivity = watchUIActivity(resume);
    return true;
  };
  const t = setInterval(() => { if (start()) clearInterval(t); }, 1000);
  return () => { alive = false; clearInterval(t); obs?.disconnect(); stopActivity(); doc?.removeEventListener("visibilitychange", resume); if (raf) w?.cancelAnimationFrame(raf); raf = 0; doc?.querySelectorAll(".gh-pdb-tile").forEach(e => e.remove()); };
}

function HubAppButtons() {
  useLanguage();
  const appid = currentAppId();
  const showPdb = IS_LINUX && pdbPrefs.pdb_button && appid && appid < 0x80000000;
  const [pdb, setPdb] = useState(null);
  useEffect(() => {
    let alive = true;
    setPdb(null);
    if (showPdb) pdbGet(appid).then(value => { if (alive) setPdb(value); });
    return () => { alive = false; };
  }, [appid, showPdb]);
  if (!appid || !DFL.Focusable) return null;
  const cls = DFL.playSectionClasses?.MenuButton || "";
  // the same gap as between Steam's own buttons
  const btn = (key, label, svg, go) => h(DFL.Focusable, { key, className: cls, role: "button", "aria-label": label,
    onActivate: go, onClick: go }, svg);
  const out = [];
  const tier = showPdb ? pdbKey(pdb) : null;
  if (tier) out.push(btn("gh-pdb", "ProtonDB: " + PDB[tier].ru + (pdb?.total ? t("pdb_reports", pdb.total) : ""),
    h("span", { style: { display: "flex" }, dangerouslySetInnerHTML: { __html: pdbSvg(tier, 26) } }), () => pdbOpen(appid)));
  const pc = aliasMap[String(appid)];
  if (pc) out.push(btn("gh-stream", t("stream"), STREAM_SVG, () => {
    // stream from the PC at once, like Stream for Steam games; with no PC in the network open the page of the copy with its button
    try {
      const cd = (window.appStore?.GetAppOverviewByAppID?.(pc)?.per_client_data || []).find(c => c.clientid && c.clientid !== "0" && c.installed);
      if (cd) SteamClient.Apps.StreamGame(pc, cd.clientid, -1);
      else DFL.Navigation.Navigate(`/library/app/${pc}`);
    } catch (e) { log("stream", e); }
  }));
  if (appid < 0x80000000) out.push(btn("gh-store", t("store"), STORE_SVG, () => {
    try { SteamClient.URL.ExecuteSteamURL(`steam://store/${appid}`); } catch (e) { log("store", e); }
  }));
  return out.length ? h(React.Fragment, null, ...out) : null;
}

function patchAppButtons() {
  const cls = DFL.basicAppDetailsSectionStylerClasses?.AppButtons;
  if (!cls) return () => {};
  return keepJsxLayer("buttons", function (fn, type, props, key) {
    if (!props || typeof props.className !== "string" || !props.className.split(" ").includes(cls)) return undefined;
    const kids = Array.isArray(props.children) ? props.children : [props.children];
    // an element with this class is created twice, the wrapper and the Panel inside: insert once
    if (kids.some(k => k && k.key === "gh-buttons")) return undefined;
    return fn.call(this, type, { ...props, children: [h(HubAppButtons, { key: "gh-buttons" }), ...kids] }, key);
  });
}

// ───────────── the panel "Where you left off" ─────────────

function useAchievements(appid) {
  const [a, setA] = useState(null);
  useEffect(() => {
    setA(null);
    let alive = true, tries = 0;
    try { window.appDetailsStore?.RequestAchievements?.(appid); } catch (e) {}
    const read = () => {
      try {
        const x = window.appDetailsStore?.GetAchievements?.(appid);
        if (x && x.nTotal > 0) {
          if (alive) setA({ got: x.nAchieved, total: x.nTotal });
          return true;
        }
      } catch (e) {}
      return false;
    };
    if (!read()) {
      const t = setInterval(() => { if (read() || ++tries > 45) clearInterval(t); }, 700);  // Steam may need half a minute to load the achievements
      return () => { alive = false; clearInterval(t); };
    }
    return () => { alive = false; };
  }, [appid]);
  return a;
}

// Some readers name single achievements ("left in this episode"). Steam alone knows their pictures, their names in the
// player's language and which ones are unlocked: {key: {image, name, done}}. It may need half a minute to load them.
// The name of a hidden one stays hidden until it is unlocked, as on Steam's own pages.
const namesAchievements = facts => (facts || []).some(f => (f?.groups || []).some(g => (g?.people || []).some(p => p?.ach_key)));
function watchAchievements(appid, use) {
  let left = 15, timer = 0;
  const ask = async () => {
    let answer = null;
    try { answer = await window.SteamClient?.Apps?.GetMyAchievementsForApp?.(String(appid)); if (typeof answer === "string") answer = JSON.parse(answer); } catch (_) {}
    if (!left) return;
    const list = {};
    for (const a of (Array.isArray(answer?.data?.rgAchievements) ? answer.data.rgAchievements : []))
      if (a?.strID && a.strImage) list[a.strID] = { image: a.strImage, name: a.bHidden && !a.bAchieved ? "" : a.strName || "", done: a.bAchieved === true };
    if (Object.keys(list).length) use(list);
    else if (--left) timer = setTimeout(ask, 2000);
  };
  ask();
  return () => { left = 0; clearTimeout(timer); };
}
function useAchievementList(appid, wanted) {
  const [list, setList] = useState({});
  useEffect(() => { setList({}); return wanted ? watchAchievements(appid, setList) : undefined; }, [appid, wanted]);
  return list;
}

function usePlaybackGate(videoRef, enabled) {
  // no video while a game runs, the Steam window is hidden or the screen is off: it would only cost battery
  useEffect(() => {
    if (!enabled) return;
    const motion = videoRef.current?.ownerDocument?.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)");
    const tick = () => {
      const v = videoRef.current;
      if (!v) return;
      const doc = v.ownerDocument;
      const busy = motion?.matches || gameRunning() || doc?.visibilityState === "hidden";
      if (busy && !v.paused) v.pause();
      else if (!busy && v.paused) v.play().catch(() => {});
    };
    // Rebind after a commit replaces the keyed video, and gate autoplay/load too.
    const v = videoRef.current;
    v?.addEventListener("play", tick);
    v?.addEventListener("loadeddata", tick);
    motion?.addEventListener("change", tick);
    const stop = watchUIActivity(tick);
    return () => { stop(); motion?.removeEventListener("change", tick); v?.removeEventListener("play", tick); v?.removeEventListener("loadeddata", tick); };
  });
}

function useReducedMotion(videoRef) {
  const read = () => !!uiDocument()?.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const [reduced, setReduced] = useState(read);
  useEffect(() => {
    const motion = uiDocument()?.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!motion) return;
    const changed = () => { if (motion.matches) videoRef.current?.pause(); setReduced(motion.matches); };
    changed();
    motion.addEventListener("change", changed);
    return () => motion.removeEventListener("change", changed);
  }, []);
  return reduced;
}

// BEGIN SCENE PACKS
// Local background packs (scene_packs.py). "scene:pack" follows the device clock, "scene:pack/scene" is pinned.
function sceneOptions(media) {
  return (media?.scene_packs || []).flatMap(pack => [
    ...(pack.mode ? [{ data: pack.mode, label: t("scene_auto", pack.name) }] : []),
    ...pack.scenes.map(scene => ({ data: scene.mode, label: pack.scenes.length > 1 ? `${pack.name}: ${scene.name}` : pack.name })),
  ]);
}
function pickScene(media, mode, now = new Date()) {
  if (!String(mode).startsWith("scene:")) return null;
  for (const pack of media?.scene_packs || []) {
    if (pack.mode === mode) {
      const minute = now.getHours() * 60 + now.getMinutes();
      const day = [...pack.scenes].sort((a, b) => a.from - b.from);
      return day.filter(scene => scene.from <= minute).pop() || day[day.length - 1];   // before the first start it is still last night
    }
    const scene = pack.scenes.find(item => item.mode === mode);
    if (scene) return scene;
  }
  return null;
}
function sceneFile(scene, wide) {
  if (wide === undefined) {
    const win = uiDocument()?.defaultView;
    wide = !!win && win.innerWidth / win.innerHeight >= 2.1;
  }
  return (wide ? scene.files.wide || scene.files.tv : scene.files.tv || scene.files.wide) || null;
}
// END SCENE PACKS

// Which video to play: what the player chose for this game comes before the general switch.
function pickVideo(media, mode, liveBg, ac, standalone = false, wide = undefined) {
  const m = media || {};
  if (uiDocument()?.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return null;
  if (standalone && (liveBg === "off" || (liveBg === "ac" && !ac))) return null;
  if (mode === "image" || mode === "steam") return null;
  const scene = pickScene(m, mode);
  if (scene) return sceneFile(scene, wide);
  if (mode === "gameplay") return m.rec || null;
  if (mode === "trailer") return m.trl || null;
  return m.loop && (liveBg === "always" || (liveBg === "ac" && ac)) ? m.loop : null;
}

function livePolicy(settings, power, home = false) {
  if (!settings?.standalone) return settings?.live_bg || "off";
  const preset = settings.preset || "light";
  if (preset === "maximum") return "always";
  if (home && preset === "light") return "off";
  return power?.ac ? "always" : "off";
}

function limitVideoWindow(video, media, relative, standalone) {
  if (!standalone || !video || !Number.isFinite(video.duration) || String(relative).startsWith("scenes/")) return;   // a scene is a whole loop
  const window = media?.video_windows?.[relative] || {};
  const start = Math.max(0, Number(window.start) || 0);
  const end = Math.min(video.duration, start + Math.min(20, Number(window.seconds) || 20));
  if (end > start && (video.currentTime < start || video.currentTime >= end - 0.05)) {
    try { video.currentTime = start; } catch (e) {}
  }
}

// BEGIN SFW POLICY
const sfwKnownAdult = new Set();
function sfwRememberMetadata(appid, metadata) {
  if (!appid || !metadata || typeof metadata !== "object") return;
  const ids = metadata?.content_descriptors?.ids;
  const hasDesc = Array.isArray(ids) && ids.some(x => String(x) === "3" || String(x) === "4");
  if (metadata.adult_game === true || metadata.is_adult === true || metadata.sfw_hidden === true || metadata.sfw_suppressed === true || hasDesc) {
    sfwKnownAdult.add(String(appid));
  }
}
function sfwSuppressed(appid, metadata, settings) {
  sfwRememberMetadata(appid, metadata);
  return !!metadata?.sfw_hidden || (settings?.sfw_mode === true &&
    (!!metadata?.adult_game || sfwKnownAdult.has(String(appid)) || (Array.isArray(settings.sfw_hidden_appids) &&
      settings.sfw_hidden_appids.some(id => String(id) === String(appid)))));
}
// END SFW POLICY

function useStandaloneMusic(appid, settings, media) {
  useEffect(() => {
    if (!settings?.standalone || settings.sfw_suppressed || !settings.theme_music_consent || !continueMusicAllowed(settings)) return;
    let alive = true, audio = null, stop = () => {}, busy;
    call("get_music_files").then(files => {
      if (!alive || !files?.[appid]) return;
      audio = new Audio(DATA + files[appid]); audio.loop = true; audio.volume = 0.5;
      stop = watchUIActivity(() => {
        const next = uiBusy() || !continueMusicAllowed(settings);
        if (next === busy) return;
        busy = next; if (next) audio.pause(); else audio.play().catch(() => {});
      });
    }).catch(() => {});
    return () => { alive = false; stop(); if (audio) { audio.pause(); audio.removeAttribute("src"); } };
  }, [appid, settings?.standalone, settings?.theme_music_consent, settings?.music_provider, settings?.sfw_suppressed, media]);
}

const SAVE_DATE = new RegExp("^(" + Object.values(I18N).map(d => d.save_prefix).join("|") + ")");

// SH2 ECG vital monitor and survival dossier
function sh2VitalMeta(hp) {
  if (hp == null || hp < 0) return { key: "sh2_vital_unknown", color: "#9aa5b1" };
  if (hp > 70) return { key: "sh2_vital_fine", color: "#7ec89b" };
  if (hp > 35) return { key: "sh2_vital_caution", color: "#e2b25e" };
  if (hp > 15) return { key: "sh2_vital_danger", color: "#df6b3a" };
  if (hp > 0) return { key: "sh2_vital_critical", color: "#ff6b6b" };
  return { key: "sh2_vital_unknown", color: "#9aa5b1" };
}
function sh2FmtDur(secs) {
  const hrs = Math.floor((secs || 0) / 3600), mins = Math.floor(((secs || 0) % 3600) / 60);
  return (hrs ? withUnit(hrs, "hour") + " " : "") + withUnit(mins, "minute");
}
const TROPHY_MODAL_CSS = `.gh-tr-pill{cursor:pointer;pointer-events:auto;border-radius:6px}.gh-tr-pill.gh-tr-focused,.gh-tr-focused{outline:2px solid rgba(255,255,255,.82);outline-offset:2px;background:rgba(255,255,255,.14)!important}.gh-tr-overlay{position:fixed;inset:0;background:rgba(4,7,11,.84);z-index:8950;display:flex;align-items:center;justify-content:center;pointer-events:auto}.gh-tr-box{background:#0d1219;border:1px solid rgba(255,255,255,.14);border-radius:10px;padding:18px 22px;width:min(760px,92vw);max-height:82vh;display:flex;flex-direction:column;color:#e8eef5;font-size:13px;position:relative;box-sizing:border-box}.gh-tr-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px;padding-right:28px}.gh-tr-title{font-size:17px;font-weight:700}.gh-tr-pct{font-size:13px;font-weight:600;color:#9fc5f8;white-space:nowrap}.gh-tr-bar{height:5px;border-radius:99px;background:rgba(255,255,255,.1);overflow:hidden;margin-bottom:12px}.gh-tr-bar>i{display:block;height:100%;background:linear-gradient(90deg,#62a8ff,#ffd27a)}.gh-tr-grades{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}.gh-tr-gchip{padding:4px 9px;border-radius:99px;font-size:11px;font-weight:600;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12)}.gh-tr-tabs{display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap}.gh-tr-tab{padding:6px 12px;border-radius:6px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.05);color:#9fb0c2;cursor:pointer;font-size:12px;pointer-events:auto}.gh-tr-tab.active{background:rgba(255,255,255,.16);color:#fff;border-color:rgba(255,255,255,.28)}.gh-tr-list{flex:1;min-height:0;overflow-y:auto;display:flex;flex-direction:column;gap:6px;padding-right:4px}.gh-tr-row{display:flex;align-items:center;gap:12px;padding:9px 11px;border-radius:7px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07)}.gh-tr-row.locked{opacity:.72}.gh-tr-ico{width:38px;height:38px;border-radius:6px;flex:none;object-fit:cover;background:rgba(255,255,255,.06);display:flex;align-items:center;justify-content:center}.gh-tr-txt{flex:1;min-width:0}.gh-tr-name{font-weight:600;color:#f1f5f9;word-break:break-word}.gh-tr-desc{font-size:12px;color:#98a8b8;margin-top:2px;word-break:break-word}.gh-tr-meta{text-align:right;flex:none;font-size:11px;color:#98a8b8}.gh-tr-close{position:absolute;top:12px;right:14px;background:none;border:none;color:#9fb0c2;font-size:22px;cursor:pointer;line-height:1;padding:2px 7px;border-radius:5px}`;
const TROPHY_GRADE_COLORS = { platinum: "#b6d8ff", gold: "#ffd27a", silver: "#d5dde8", bronze: "#d99a6c", achievement: "#8fd19e" };
const TROPHY_GRADE_KEYS = { platinum: "trophy_platinum", gold: "trophy_gold", silver: "trophy_silver", bronze: "trophy_bronze" };
function TrophyBadgeSvg({ grade }) {
  const color = TROPHY_GRADE_COLORS[grade] || TROPHY_GRADE_COLORS.achievement;
  return h("svg", { width: 22, height: 22, viewBox: "0 0 24 24", fill: "none", "aria-hidden": true },
    h("path", { d: "M7 4h10v5a5 5 0 0 1-10 0V4Zm-3 1h3v3a3 3 0 0 1-3-3Zm16 0h-3v3a3 3 0 0 0 3-3ZM12 14v4m-4 2h8", stroke: color, strokeWidth: "1.8", strokeLinecap: "round", strokeLinejoin: "round" }));
}
// Native dialog is also a top-layer fallback when a host exposes no ReactDOM portal.
function cardDialogPortal(node, opener) {
  const dom = window.SP_REACTDOM || window.SP_REACT_DOM || window.ReactDOM;
  const doc = opener?.ownerDocument || window.document;
  return dom?.createPortal && doc?.body ? dom.createPortal(node, doc.body) : node;
}
function useCardDialog(ref, onClose, openedBy) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const node = ref.current, doc = node?.ownerDocument || window.document;
    const opener = openedBy || doc?.activeElement;
    if (node?.showModal && !node.open) node.showModal();
    const focusable = () => [...node?.querySelectorAll('[tabindex="0"],button,input,select,textarea,a[href]') || []]
      .filter(el => !el.disabled && el.getClientRects().length);
    focusable()[0]?.focus({preventScroll:true});
    const onKey = e => {
      if (e.key === 'Escape' || e.key === 'GamepadB') {
        e.preventDefault?.(); e.stopPropagation?.(); close.current();
      } else if (e.key === 'Tab' && node) {
        const items = focusable(), at = items.indexOf(doc.activeElement);
        if (!items.length) { e.preventDefault(); node.focus(); }
        else if (at < 0 || (!e.shiftKey && at === items.length - 1) || (e.shiftKey && at === 0)) {
          e.preventDefault(); items[e.shiftKey ? items.length - 1 : 0].focus();
        }
      }
    };
    const win = doc?.defaultView || window;
    win.addEventListener('keydown',onKey,true);
    return () => {
      win.removeEventListener('keydown',onKey,true);
      if (node?.open) node.close?.();
      if (opener?.isConnected) opener.focus({preventScroll:true});
    };
  },[]);
}
const completionPercent = (got, total) => {
  if (!Number.isFinite(got) || !Number.isFinite(total) || total <= 0) return 0;
  return got >= total ? 100 : Math.min(99, Math.round(Math.max(0, got) / total * 100));
};
let cardTabSerial = 0;
function useCardTabId() {
  const id = useRef(null);
  if (id.current === null) id.current = 'gh-card-tabs-' + ++cardTabSerial;
  return id.current;
}
function TrophyModal({ appid, name, summary, onClose, opener }) {
  const tabId = useCardTabId();
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [tab, setTab] = useState("earned");
  const [showHidden, setShowHidden] = useState(false);
  useEffect(() => {
    let alive = true;
    call("get_trophies", appid, name || "").then(r => {
      if (!alive) return;
      if (r && r.ok) {
        setData(r);
        if ((r.unlocked || 0) === 0 && (r.total || 0) > 0) setTab("locked");
      } else { setError(true); }
    }).catch(() => { if (alive) setError(true); });
    return () => { alive = false; };
  }, [appid, name]);
  const dialogRef = useRef(null);
  useCardDialog(dialogRef, onClose, opener);
  const FocusEl = (typeof DFL !== "undefined" && DFL?.Focusable) || "div";
  const all = data?.items || [];
  const earned = all.filter(x => x.unlocked).sort((a, b) => (b.unlock_time || 0) - (a.unlock_time || 0));
  const locked = all.filter(x => !x.unlocked);
  const visible = tab === "earned" ? earned : locked;
  const shownUnlocked = data ? data.unlocked : (summary?.unlocked || 0);
  const shownTotal = data ? data.total : (summary?.total || 0);
  const pct = completionPercent(shownUnlocked, shownTotal);
  const panelProps = { id: tabId + "-panel", role: "tabpanel", "aria-labelledby": tabId + "-" + tab };
  const grades = data?.grades || summary?.grades || {};
  const isGraded = !!(data ? data.graded : summary?.graded);
  const scrollInto = e => { try { (e.currentTarget || e.target)?.scrollIntoView({ block: "center", behavior: "smooth" }); } catch (_) {} };
  const fmtDate = ts => {
    if (!ts) return "";
    try { return new Date(ts * 1000).toLocaleDateString(intlLocale(), { day: "numeric", month: "short", year: "numeric" }); } catch (_) { return ""; }
  };
  return cardDialogPortal(h("dialog", { ref: dialogRef, className: "gh-tr-overlay", role: "dialog", "aria-modal": "true", "aria-label": t("trophies_label"), tabIndex: -1,
      onCancel: e => { e.preventDefault?.(); onClose(); }, onClick: e => { if (e.target === e.currentTarget) onClose(); },
      style: { margin: 0, padding: 0, border: 0, width: "100vw", height: "100vh", maxWidth: "none", maxHeight: "none", boxSizing: "border-box" } },
    h("style", null, TROPHY_MODAL_CSS),
    h(FocusEl, { className: "gh-tr-box", "flow-children": "column", onCancel: onClose, onCancelButton: onClose, onClick: e => e.stopPropagation() },
      h(FocusEl, { className: "gh-tr-close", role: "button", tabIndex: 0, focusClassName: "gh-tr-focused",
        onActivate: onClose, onCancel: onClose, onClick: onClose, "aria-label": t("close") }, "×"),
      h("div", { className: "gh-tr-head" },
        h("div", { className: "gh-tr-title" }, (data?.title || summary?.title || name || t("trophies_label"))),
        h("div", { className: "gh-tr-pct" }, `${shownUnlocked} / ${shownTotal} · ${pct}%`)),
      h("div", { className: "gh-tr-bar" }, h("i", { style: { width: `${Math.min(100, pct)}%` } })),
      isGraded ? h("div", { className: "gh-tr-grades" },
        ...["platinum", "gold", "silver", "bronze"].map(g => {
          const st = grades[g];
          if (!st || !st.total) return null;
          return h("span", { key: g, className: "gh-tr-gchip", style: { color: TROPHY_GRADE_COLORS[g] } },
            `${t(TROPHY_GRADE_KEYS[g])}: ${st.got}/${st.total}`);
        })) : null,
      h(FocusEl, { className: "gh-tr-tabs", role: "tablist", "aria-label": t("trophies_label"), "flow-children": "row" },
        h(FocusEl, { className: "gh-tr-tab" + (tab === "earned" ? " active" : ""), role: "tab", id: tabId + "-earned", "aria-selected": String(tab === "earned"), "aria-controls": tabId + "-panel", tabIndex: 0, focusClassName: "gh-tr-focused",
          onActivate: () => setTab("earned"), onCancel: onClose, onClick: () => setTab("earned") }, `${t("trophies_earned")} (${earned.length})`),
        h(FocusEl, { className: "gh-tr-tab" + (tab === "locked" ? " active" : ""), role: "tab", id: tabId + "-locked", "aria-selected": String(tab === "locked"), "aria-controls": tabId + "-panel", tabIndex: 0, focusClassName: "gh-tr-focused",
          onActivate: () => setTab("locked"), onCancel: onClose, onClick: () => setTab("locked") }, `${t("trophies_locked")} (${locked.length})`),
        locked.some(x => x.hidden) ? h(FocusEl, { className: "gh-tr-tab", role: "button", tabIndex: 0, focusClassName: "gh-tr-focused",
          onActivate: () => setShowHidden(v => !v), onCancel: onClose, onClick: () => setShowHidden(v => !v) },
          showHidden ? t("trophies_hide_hidden") : t("trophies_show_hidden")) : null),
      error ? h("div", { ...panelProps, style: { padding: "18px 4px", color: "#f39c9c" } }, t("trophies_error"))
      : !data ? h("div", { ...panelProps, style: { padding: "18px 4px", color: "#9fb0c2" } }, t("trophies_loading"))
      : !visible.length ? h("div", { ...panelProps, style: { padding: "18px 4px", color: "#9fb0c2" } }, t("trophies_empty"))
      : h(FocusEl, { ...panelProps, className: "gh-tr-list", "flow-children": "column" },
          ...visible.map((it, idx) => {
            const masked = !it.unlocked && it.hidden && !showHidden;
            return h(FocusEl, { key: it.id || idx, className: "gh-tr-row" + (it.unlocked ? "" : " locked"),
              tabIndex: 0, focusClassName: "gh-tr-focused", onFocus: scrollInto, onGamepadFocus: scrollInto, onCancel: onClose },
              h("div", { className: "gh-tr-ico" },
                !masked && it.icon_data_url ? h("img", { src: it.icon_data_url, alt: "", className: "gh-tr-ico" })
                : h(TrophyBadgeSvg, { grade: it.grade })),
              h("div", { className: "gh-tr-txt" },
                h("div", { className: "gh-tr-name" }, masked ? t("trophies_hidden") : it.name),
                h("div", { className: "gh-tr-desc" }, masked ? "•••" : (it.desc || ""))),
              h("div", { className: "gh-tr-meta" },
                isGraded && it.grade && TROPHY_GRADE_KEYS[it.grade]
                  ? h("div", { style: { color: TROPHY_GRADE_COLORS[it.grade], fontWeight: 600 } }, t(TROPHY_GRADE_KEYS[it.grade])) : null,
                it.unlocked && it.unlock_time ? h("div", null, fmtDate(it.unlock_time)) : null));
          })))), opener);
}
function TrophyPill({ summary, appid, name }) {
  const [open, setOpen] = useState(false);
  const openerRef = useRef(null);
  const openDialog = e => { if (e?.currentTarget?.ownerDocument) openerRef.current = e.currentTarget; setOpen(true); };
  const FocusEl = (typeof DFL !== "undefined" && DFL?.Focusable) || "div";
  const pct = completionPercent(summary.unlocked, summary.total);
  return h("div", { style: { display: "contents" } },
    h(FocusEl, { className: "gh-fact gh-tr-pill", role: "button", tabIndex: 0, focusClassName: "gh-tr-focused",
      onFocus: e => { openerRef.current = e.currentTarget; }, onActivate: openDialog, onClick: openDialog,
      onKeyDown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDialog(e); } } },
      h(Icon, { name: "trophy" }),
      h("div", null,
        h("div", { className: "gh-fl" }, t("trophies_label")),
        h("div", { className: "gh-fv" }, `${summary.unlocked} / ${summary.total} · ${pct}%`))),
    open ? h(TrophyModal, { appid, name, summary, opener: openerRef.current, onClose: () => setOpen(false) }) : null);
}

// Live in-game trophy toast dispatcher: Decky Gamescope toaster on SteamOS + DOM corner fallback in Steam UI.
const __ghTrophyToastCleanup = new Set();
function clearDomTrophyToasts() {
  for (const fn of [...__ghTrophyToastCleanup]) { try { fn(); } catch {} }
  __ghTrophyToastCleanup.clear();
  try {
    const win = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow || window;
    win?.document?.getElementById("continue-trophy-toast-host")?.remove();
  } catch {}
}
function showDomTrophyToast(ev) {
  try {
    const win = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow || window;
    const doc = win?.document || document;
    if (!doc?.body) return;
    let host = doc.getElementById("continue-trophy-toast-host");
    if (!host) {
      host = doc.createElement("div");
      host.id = "continue-trophy-toast-host";
      Object.assign(host.style, {
        position: "fixed", right: "24px", bottom: "24px", zIndex: "9999",
        display: "flex", flexDirection: "column", gap: "8px", pointerEvents: "none", maxWidth: "380px",
      });
      doc.body.appendChild(host);
    }
    const accent = TROPHY_GRADE_COLORS[ev?.grade] || TROPHY_GRADE_COLORS.achievement;
    const card = doc.createElement("div");
    Object.assign(card.style, {
      background: "rgba(13,18,25,.95)", border: "1px solid rgba(255,255,255,.16)",
      borderLeft: `5px solid ${accent}`, borderRadius: "8px", padding: "11px 14px",
      color: "#f1f5f9", fontFamily: "'Motiva Sans','Segoe UI',Arial,sans-serif",
      display: "flex", alignItems: "center", gap: "11px",
      boxShadow: "0 10px 28px rgba(0,0,0,.55)", opacity: "0", transform: "translateY(10px)",
      transition: "opacity .24s ease, transform .24s ease",
    });
    if (typeof ev?.icon_data_url === "string" && ev.icon_data_url.startsWith("data:image/")) {
      const img = doc.createElement("img");
      img.src = ev.icon_data_url;
      img.alt = "";
      Object.assign(img.style, { width: "44px", height: "44px", borderRadius: "8px", objectFit: "cover", flex: "none" });
      card.appendChild(img);
    } else {
      const NS = "http://www.w3.org/2000/svg";
      const badge = doc.createElement("div");
      Object.assign(badge.style, {
        width: "44px", height: "44px", borderRadius: "50%", flex: "none",
        background: "rgba(255,255,255,.06)", border: `2px solid ${accent}`,
        display: "flex", alignItems: "center", justifyContent: "center",
      });
      const svg = doc.createElementNS(NS, "svg");
      svg.setAttribute("viewBox", "0 0 24 24");
      svg.setAttribute("width", "22");
      svg.setAttribute("height", "22");
      const cup = doc.createElementNS(NS, "path");
      cup.setAttribute("d", "M6 4h12v3a6 6 0 0 1-5 5.9V16h3v2H8v-2h3v-3.1A6 6 0 0 1 6 7V4zm-2 2h2v3a3 3 0 0 1-2-3zm14 0h2a3 3 0 0 1-2 3V6z");
      cup.setAttribute("fill", accent);
      svg.appendChild(cup);
      badge.appendChild(svg);
      card.appendChild(badge);
    }
    const textWrap = doc.createElement("div");
    Object.assign(textWrap.style, { minWidth: "0", flex: "1" });
    const hdrRow = doc.createElement("div");
    Object.assign(hdrRow.style, { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" });
    const hdr = doc.createElement("div");
    hdr.textContent = String(ev?.header || t("trophies_label")).toUpperCase();
    Object.assign(hdr.style, { fontSize: "10px", fontWeight: "700", letterSpacing: ".08em", color: accent });
    hdrRow.appendChild(hdr);
    const gKey = TROPHY_GRADE_KEYS[ev?.grade];
    if (gKey) {
      const gPill = doc.createElement("span");
      gPill.textContent = String(t(gKey)).toUpperCase();
      Object.assign(gPill.style, { fontSize: "9px", fontWeight: "700", letterSpacing: ".06em", color: accent, opacity: ".85" });
      hdrRow.appendChild(gPill);
    }
    const ttl = doc.createElement("div");
    ttl.textContent = String(ev?.name || "");
    Object.assign(ttl.style, { fontSize: "14px", fontWeight: "700", marginTop: "2px", color: "#fff", wordBreak: "break-word" });
    textWrap.appendChild(hdrRow);
    textWrap.appendChild(ttl);
    if (ev?.desc) {
      const sub = doc.createElement("div");
      sub.textContent = String(ev.desc);
      Object.assign(sub.style, { fontSize: "12px", color: "#a5b4c4", marginTop: "2px", wordBreak: "break-word" });
      textWrap.appendChild(sub);
    }
    card.appendChild(textWrap);
    while (host.children.length >= 4) host.firstChild?.remove?.();
    host.appendChild(card);
    win.requestAnimationFrame?.(() => { card.style.opacity = "1"; card.style.transform = "translateY(0)"; });
    let t1 = null, t2 = null;
    const cleanup = () => {
      if (t1 != null) { try { win.clearTimeout?.(t1); } catch {} t1 = null; }
      if (t2 != null) { try { win.clearTimeout?.(t2); } catch {} t2 = null; }
      __ghTrophyToastCleanup.delete(cleanup);
      try { card.remove(); } catch {}
    };
    __ghTrophyToastCleanup.add(cleanup);
    t1 = win.setTimeout?.(() => {
      t1 = null;
      card.style.opacity = "0"; card.style.transform = "translateY(8px)";
      t2 = win.setTimeout?.(() => { t2 = null; cleanup(); }, 280);
    }, 4400);
  } catch {}
}
function dispatchLiveTrophyToast(ev) {
  if (!ev || !ev.name) return;
  if (ev.win_shown) return;
  let shownNative = false;
  try {
    const deckyToast = (typeof DFL !== "undefined" && DFL?.toaster?.toast)
      || window.__DECKY_SECRET_INTERNALS?.toaster?.toast
      || window.toaster?.toast;
    if (typeof deckyToast === "function") {
      const gKey = TROPHY_GRADE_KEYS[ev.grade];
      const gLbl = gKey ? String(t(gKey)).toUpperCase() : "";
      deckyToast({
        title: gLbl ? `🏆 ${gLbl} · ${String(ev.name)}` : `🏆 ${String(ev.name)}`,
        body: String(ev.desc || ev.header || ""),
        duration: 4500,
        sound: -1,
      });
      shownNative = true;
    }
  } catch {}
  if (!shownNative) showDomTrophyToast(ev);
}
function startTrophyToastPoller() {
  let alive = true;
  let inFlight = false;
  let lastPoll = -Infinity, wasRunning = null;
  const tick = async () => {
    if (!alive || inFlight || (pluginSettings?.trophy_toast_enabled === false && pluginSettings?.trophy_sound_enabled !== true)) return;
    const running = gameRunning();
    const changed = running !== wasRunning;
    if (!changed && Date.now() - lastPoll < (running ? 1500 : 15000)) return;
    wasRunning = running; lastPoll = Date.now();
    inFlight = true;
    try {
      const list = await call("poll_trophy_toasts", running);
      if (alive && Array.isArray(list) && list.length) {
        list.forEach(dispatchLiveTrophyToast);
        sourceListeners.forEach(f => { try { f(null); } catch {} });
      }
    } catch {} finally { inFlight = false; }
  };
  let id = null, scheduledRunning = null;
  const stopActivity = watchUIActivity(() => {
    const running = gameRunning();
    if (running !== scheduledRunning) {
      scheduledRunning = running;
      if (id != null) clearInterval(id);
      id = setInterval(tick, running ? 1500 : 15000);
    }
    if (running !== wasRunning) tick();
  });
  return () => { alive = false; clearInterval(id); stopActivity(); if (typeof clearDomTrophyToasts === "function") clearDomTrophyToasts(); };
}

function TrophySettingsControls({ settings, update, pcStyle = false }) {
  useLanguage();
  const [raUser, setRaUser] = useState("");
  const [raKey, setRaKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [isErr, setIsErr] = useState(false);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const toastsEnabled = settings.trophy_toast_enabled !== false;
  const sendTest = async () => {
    if (busy) return;
    if (!toastsEnabled) {
      setIsErr(false);
      setStatus(t("trophy_alerts_disabled_msg"));
      return;
    }
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("test_trophy_toast");
      if (!mounted.current) return;
      if (r?.ok) {
        if (r.disabled || !r.toast) {
          setStatus(t("trophy_alerts_disabled_msg"));
        } else {
          dispatchLiveTrophyToast(r.toast);
          setStatus(t("trophy_test_sent"));
        }
      } else { setIsErr(true); setStatus(t("trophies_error")); }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("trophies_error")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const saveRa = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("set_ra_credentials", raUser.trim(), raKey.trim());
      if (!mounted.current) return;
      if (r?.ok) { setRaKey(""); setStatus(t("ra_saved_msg")); }
      else { setIsErr(true); setStatus(t("ra_err_msg")); }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("ra_err_msg")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const field = (label, val, setVal, isSecret = false) => h(DFL.TextField || "input", {
    label, "aria-label": label, placeholder: label, value: val, maxLength: 64,
    type: isSecret ? "password" : "text", bIsPassword: isSecret, disabled: busy,
    autoComplete: "off", spellCheck: false,
    onChange: e => setVal(typeof e === "string" ? e : e?.target?.value || ""),
  });
  return h("div", { className: "gh-trophy-settings", style: { padding: pcStyle ? "10px 0" : "4px 0" } },
    pcStyle ? h("h3", null, t("trophy_alerts_title")) : null,
    h(DFL.ToggleField, { label: t("trophy_toast_enabled"), checked: settings.trophy_toast_enabled !== false,
      disabled: busy, onChange: v => update("trophy_toast_enabled", v) }),
    h(DFL.ToggleField, { label: t("trophy_sound_enabled"), checked: settings.trophy_sound_enabled === true,
      disabled: busy, onChange: v => update("trophy_sound_enabled", v) }),
    h(DFL.ButtonItem, { layout: "below", disabled: busy || !toastsEnabled, onClick: sendTest }, t("trophy_test_btn")),
    h(DFL.ToggleField, { label: t("ra_toggle_label"), checked: settings.ra_enabled === true,
      disabled: busy, onChange: v => update("ra_enabled", v) }),
    settings.ra_enabled === true ? h(React.Fragment, null,
      field(t("ra_user_label"), raUser, setRaUser, false),
      field(t("ra_key_label"), raKey, setRaKey, true),
      h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: saveRa }, t("resume_note_save"))) : null,
    status ? h("div", { role: isErr ? "alert" : "status", style: { fontSize: "12px", marginTop: "6px", color: isErr ? "#f0a890" : "#b8d0e8" } }, status) : null);
}

const NON_STEAM_EMU_OPTIONS = [
  { data: "", labelKey: "non_steam_emu_auto" },
  { data: "rpcs3", label: "RPCS3 (PS3)" },
  { data: "shadps4", label: "shadPS4 (PS4)" },
  { data: "ppsspp", label: "PPSSPP (PSP)" },
  { data: "pcsx2", label: "PCSX2 (PS2)" },
  { data: "dolphin", label: "Dolphin" },
  { data: "retroarch", label: "RetroArch" },
  { data: "custom", labelKey: "non_steam_emu_custom" },
];
// Games described by other players: one shared list from the project's GitHub page, off until the player turns it on.
function useCommunityCatalog(settings, update) {
  const [state, setState] = useState(null);
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);
  const on = settings?.community_catalog === true;
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    if (!on) { setState(null); return; }
    let cancelled = false;
    // A check that has just finished knows more than this first look, whichever answer comes first.
    call("get_community_catalog").then(r => { if (!cancelled) setState(old => old && (old.checked || 0) >= (r?.checked || 0) ? old : r); }).catch(() => {});
    return () => { cancelled = true; };
  }, [on]);
  const showCard = () => sourceListeners.forEach(f => { try { f(viewing?.appid); } catch {} });
  const check = async () => {
    setBusy(true);
    let next = null;
    try { next = await call("refresh_community_catalog"); } catch {}
    if (mounted.current) { setState(old => next || { ...old, error: "network" }); setBusy(false); }
    showCard();
  };
  const change = async value => {
    if (busy || await update("community_catalog", value) === false) return;
    if (value) await check(); else showCard();
  };
  const games = state?.games || 0;
  const text = !on ? "" : busy ? t("catalog_checking") : !state ? ""
    : state.error ? (games ? t("catalog_kept", games) : t("catalog_failed"))
    : !state.checked ? "" : games ? t("catalog_state", games, dateRu(state.checked)) : t("catalog_empty");
  return { on, busy, failed: !busy && !!state?.error, text, change, check };
}
function CommunityCatalogControls({ settings, update }) {
  useLanguage();
  const list = useCommunityCatalog(settings, update);
  return h(React.Fragment, null,
    h(DFL.ToggleField, { label: t("catalog_title"), description: t("catalog_desc"), checked: list.on, disabled: list.busy, onChange: list.change }),
    list.text ? h("div", { role: list.failed ? "alert" : "status", style: { fontSize: "12px", lineHeight: "1.4", margin: "4px 0 8px", color: list.failed ? "#f0a890" : "#b8c2cc" } }, list.text) : null,
    list.on ? h(DFL.ButtonItem, { layout: "below", disabled: list.busy, onClick: list.check }, t("catalog_now")) : null);
}
function NonSteamAndCommunityControls({ appid, name = "", pcStyle = false }) {
  useLanguage();
  const aid = Number(appid);
  const validAid = Number.isInteger(aid) && aid > 0;
  const isNonSteam = validAid && aid >= 2147483648;
  const [open, setOpen] = useState(isNonSteam);
  // A Steam game that Continue? already reads needs neither a description file nor a link to an emulator.
  const [needed, setNeeded] = useState(isNonSteam);
  const [emu, setEmu] = useState("");
  const [tid, setTid] = useState("");
  const [raId, setRaId] = useState("");
  const [customDir, setCustomDir] = useState("");
  const [customNames, setCustomNames] = useState([]);
  const [author, setAuthor] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [isErr, setIsErr] = useState(false);
  const mounted = useRef(true);
  const savedLinkRef = useRef({});
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    let cancelled = false;
    setOpen(isNonSteam); setNeeded(isNonSteam);
    savedLinkRef.current = {};
    setEmu(""); setTid(""); setRaId("");
    setStatus(""); setIsErr(false);
    if (!validAid) return;
    call("get_non_steam_link", aid, String(name || "")).then(r => {
      if (cancelled || !mounted.current) return;
      setNeeded(isNonSteam || (!r?.built_in && !r?.sfw_suppressed));
      if (!r?.ok) return;
      const lnk = r.link || {};
      const res = r.resolved || {};
      savedLinkRef.current = { ...lnk };
      setEmu(String(lnk.emulator || res.emulator || ""));
      setTid(String(lnk.title_id || res.title_id || ""));
      setRaId(lnk.ra_game_id ? String(lnk.ra_game_id) : "");
    }).catch(() => { if (!cancelled && mounted.current) setNeeded(true); });
    return () => { cancelled = true; };
  }, [aid, isNonSteam, name, validAid]);
  useEffect(() => {
    let cancelled = false;
    setAuthor("");
    if (!validAid) return;
    const look = id => {
      if (id != null && Number(id) !== aid) return;
      call("get_community_catalog", aid).then(r => { if (!cancelled) setAuthor(String(r?.reader?.author || "")); }).catch(() => {});
    };
    look();
    sourceListeners.add(look);
    return () => { cancelled = true; sourceListeners.delete(look); };
  }, [aid, validAid]);
  useEffect(() => {
    if (!open || emu !== "custom") return;
    let cancelled = false;
    call("get_custom_emu_roots").then(r => {
      if (cancelled || !mounted.current || !r?.ok) return;
      setCustomNames(Array.isArray(r.names) ? r.names : []);
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [open, emu]);
  if (!validAid || !needed) return null;
  const emuOpts = NON_STEAM_EMU_OPTIONS.map(o => ({ data: o.data, label: o.label || t(o.labelKey) }));
  const isValidTid = s => !s || (/^[A-Za-z0-9][A-Za-z0-9_-]{2,31}$/.test(s) && s.replace(/[-_]+/g, "").length >= 4);
  const isValidRa = s => !s || /^[1-9][0-9]{0,7}$/.test(s);
  const addCustomFolder = async () => {
    if (busy || !customDir.trim()) return;
    const tidTrim = tid.trim();
    const raTrim = raId.trim();
    if (!isValidTid(tidTrim) || !isValidRa(raTrim)) {
      setIsErr(true);
      setStatus(t("non_steam_err_msg"));
      return;
    }
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("set_custom_emu_roots", [customDir.trim()], true);
      if (!mounted.current) return;
      if (r?.ok) {
        setCustomDir("");
        setCustomNames(Array.isArray(r.names) ? r.names : []);
        const prev = savedLinkRef.current || {};
        const payload = { emulator: "custom" };
        if (prev.reader_appid) payload.reader_appid = prev.reader_appid;
        if (tidTrim) payload.title_id = tidTrim.toUpperCase();
        if (raTrim) payload.ra_game_id = raTrim;
        const lr = await call("set_non_steam_link", aid, payload).catch(() => null);
        if (!mounted.current) return;
        if (lr?.ok) {
          savedLinkRef.current = { ...(lr.link || payload) };
          setStatus(t("non_steam_custom_added_msg"));
        } else {
          const preserved = { ...prev, emulator: "custom" };
          const lr2 = await call("set_non_steam_link", aid, preserved).catch(() => null);
          if (!mounted.current) return;
          if (lr2?.ok) savedLinkRef.current = { ...(lr2.link || preserved) };
          setIsErr(true);
          setStatus(`${t("non_steam_custom_added_msg")} — ${t("non_steam_err_msg")}`);
        }
        sourceListeners.forEach(f => { try { f(aid); } catch {} });
      } else {
        setIsErr(true);
        setStatus(r?.error === "limit_reached" ? t("non_steam_custom_dirs_limit") : t("non_steam_custom_dirs_err"));
      }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("non_steam_custom_dirs_err")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const clearCustomFolders = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("set_custom_emu_roots", [], false);
      if (!mounted.current) return;
      if (r?.ok) {
        setCustomNames([]);
        setStatus(t("non_steam_custom_cleared_msg"));
        sourceListeners.forEach(f => { try { f(aid); } catch {} });
      } else { setIsErr(true); setStatus(t("non_steam_custom_dirs_err")); }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("non_steam_custom_dirs_err")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const saveLink = async () => {
    if (busy) return;
    const tidTrim = tid.trim();
    const raTrim = raId.trim();
    if (!isValidTid(tidTrim) || !isValidRa(raTrim)) {
      setIsErr(true);
      setStatus(t("non_steam_err_msg"));
      return;
    }
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const prev = savedLinkRef.current || {};
      const payload = {};
      if (prev.reader_appid) payload.reader_appid = prev.reader_appid;
      if (emu) payload.emulator = emu;
      if (tidTrim) payload.title_id = tidTrim.toUpperCase();
      if (raTrim) payload.ra_game_id = raTrim;
      const r = await call("set_non_steam_link", aid, Object.keys(payload).length ? payload : null);
      if (!mounted.current) return;
      if (r?.ok) {
        savedLinkRef.current = { ...(r.link || {}) };
        setStatus(t("non_steam_saved_msg"));
        sourceListeners.forEach(f => { try { f(aid); } catch {} });
      } else { setIsErr(true); setStatus(t("non_steam_err_msg")); }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("non_steam_err_msg")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const clearLink = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("set_non_steam_link", aid, null);
      if (!mounted.current) return;
      if (r?.ok) {
        savedLinkRef.current = {};
        setEmu(""); setTid(""); setRaId("");
        setStatus(t("non_steam_saved_msg"));
        sourceListeners.forEach(f => { try { f(aid); } catch {} });
      } else { setIsErr(true); setStatus(t("non_steam_err_msg")); }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("non_steam_err_msg")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const importReader = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("import_community_reader", aid);
      if (!mounted.current) return;
      if (r?.ok) {
        setStatus(t("community_import_ok"));
        sourceListeners.forEach(f => { try { f(aid); } catch {} });
      } else { setIsErr(true); setStatus(t("community_import_none")); }
    } catch { if (mounted.current) { setIsErr(true); setStatus(t("community_import_none")); } }
    finally { if (mounted.current) setBusy(false); }
  };
  const field = (label, val, setVal, maxLen = 32) => h(DFL.TextField || "input", {
    label, "aria-label": label, placeholder: label, value: val, maxLength: maxLen,
    disabled: busy, autoComplete: "off", spellCheck: false,
    onChange: e => setVal(typeof e === "string" ? e : e?.target?.value || ""),
  });
  return h(DFL.PanelSectionRow, null, h("div", { className: "gh-nonsteam-controls", style: { padding: pcStyle ? "10px 0" : "4px 0" } },
    author ? h("div", { style: { fontSize: "12px", lineHeight: "1.4", marginBottom: "6px", color: "#b8c2cc" } }, t("community_by", author)) : null,
    h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: importReader }, t("community_import_btn")),
    h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => setOpen(o => !o) }, t("non_steam_link_title") + (open ? " \u25b4" : " \u25be")),
    open ? h("div", { style: { marginTop: "6px" } },
      h(DFL.DropdownItem, { label: t("non_steam_emu_label"), rgOptions: emuOpts, selectedOption: emu, disabled: busy,
        onChange: o => setEmu(String(o?.data ?? "")) }),
      emu === "custom" ? h("div", { style: { margin: "6px 0", padding: "6px 8px", borderRadius: "6px", background: "rgba(255,255,255,.04)" } },
        h("div", { style: { fontSize: "11px", color: "#9fb0c2", marginBottom: "4px" } },
          customNames.length ? customNames.join(", ") : t("non_steam_custom_dirs_empty")),
        field(t("non_steam_custom_dirs_label"), customDir, setCustomDir, 400),
        h(DFL.ButtonItem, { layout: "below", disabled: busy || !customDir.trim(), onClick: addCustomFolder }, t("non_steam_custom_add_btn")),
        customNames.length ? h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: clearCustomFolders }, t("non_steam_custom_clear_btn")) : null) : null,
      field(t("non_steam_tid_label"), tid, setTid, 32),
      field(t("non_steam_ra_label"), raId, setRaId, 12),
      h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: saveLink }, t("non_steam_save_btn")),
      h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: clearLink }, t("non_steam_clear_btn"))) : null,
    status ? h("div", { role: isErr ? "alert" : "status", style: { fontSize: "12px", marginTop: "6px", color: isErr ? "#f0a890" : "#b8d0e8" } }, status) : null));
}

const SH2_ECG_CSS = `@keyframes sh2EcgPulse{from{stroke-dashoffset:120}to{stroke-dashoffset:0}}.sh2-ecg-wrap{display:flex;align-items:center;gap:9px;cursor:pointer;pointer-events:auto;border-radius:6px}.sh2-ecg-focused,.sh2-dos-focused{outline:2px solid rgba(255,255,255,.78);outline-offset:2px;background:rgba(255,255,255,.12)!important}.sh2-ecg-svg path{stroke-dasharray:120;animation:sh2EcgPulse 1.8s linear infinite}.sh2-ecg-critical .sh2-ecg-svg path{animation-duration:.7s;filter:drop-shadow(0 0 3px #dc2c2c)}.sh2-dos-overlay{position:fixed;inset:0;background:rgba(0,0,0,.78);z-index:8900;display:flex;align-items:center;justify-content:center;pointer-events:auto}.sh2-dos-box{background:#0d1117;border:1px solid rgba(255,255,255,.12);border-radius:8px;padding:18px 22px;min-width:300px;max-width:460px;max-height:76vh;overflow-y:auto;color:#e4e9ef;font-size:13px;position:relative}.sh2-dos-tabs{display:flex;gap:4px;margin-bottom:14px}.sh2-dos-tab{flex:1;padding:6px 10px;border:1px solid rgba(255,255,255,.12);border-radius:4px;background:rgba(255,255,255,.05);color:#9aa5b1;cursor:pointer;text-align:center;font-size:12px;pointer-events:auto}.sh2-dos-tab.sh2-active{background:rgba(255,255,255,.14);color:#e4e9ef;border-color:rgba(255,255,255,.22)}.sh2-dos-row{display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid rgba(255,255,255,.06)}.sh2-dos-row:last-child{border-bottom:0}.sh2-dos-lbl{color:#8fa0b0}.sh2-dos-val{font-weight:600;text-align:right;max-width:60%}.sh2-dos-sec{margin-top:12px;margin-bottom:4px;font-size:10px;text-transform:uppercase;letter-spacing:.07em;color:#8fa0b0}.sh2-dos-close{position:absolute;top:10px;right:14px;background:none;border:none;color:#8fa0b0;font-size:20px;cursor:pointer;pointer-events:auto;line-height:1;padding:2px 6px;border-radius:4px}.sh2-dos-title{font-size:14px;font-weight:700;margin-bottom:12px;padding-right:28px}@media(prefers-reduced-motion:reduce){.sh2-ecg-svg path{animation:none}}`;
function Sh2EcgSvg({ hp }) {
  const { color } = sh2VitalMeta(hp);
  return h("svg", { className: "sh2-ecg-svg", width: 66, height: 28, viewBox: "0 0 66 28", fill: "none" },
    h("path", { d: "M2 17 H14 L19 12 L23 20 L29 4 L35 25 L41 11 L46 17 H64", stroke: color, strokeWidth: "2", strokeLinecap: "round", strokeLinejoin: "round" }));
}
function Sh2DossierModal({ dossier, onClose, opener }) {
  const tabId = useCardTabId();
  const [tab, setTab] = useState(0);
  const dialogRef = useRef(null);
  useCardDialog(dialogRef, onClose, opener);
  const FocusEl = (typeof DFL !== "undefined" && DFL?.Focusable) || "div";
  const panelProps = { id: tabId + "-panel", role: "tabpanel", "aria-labelledby": tabId + "-" + tab };
  const dos = dossier || {};
  const vm = sh2VitalMeta(dos.health);
  return cardDialogPortal(h("dialog", { ref: dialogRef, className: "sh2-dos-overlay", role: "dialog", "aria-modal": "true", "aria-label": t("sh2_dossier_label"), tabIndex: -1,
      onCancel: e => { e.preventDefault?.(); onClose(); }, onClick: e => { if (e.target === e.currentTarget) onClose(); },
      style: { margin: 0, padding: 0, border: 0, width: "100vw", height: "100vh", maxWidth: "none", maxHeight: "none", boxSizing: "border-box" } },
    h("style", null, SH2_ECG_CSS),
    h(FocusEl, { className: "sh2-dos-box", "flow-children": "column", onCancel: onClose, onCancelButton: onClose, onClick: e => e.stopPropagation() },
      h(FocusEl, { className: "sh2-dos-close", role: "button", tabIndex: 0, focusClassName: "sh2-dos-focused",
        onActivate: onClose, onCancel: onClose, onClick: onClose, "aria-label": t("close") }, "×"),
      h("div", { className: "sh2-dos-title" }, t("sh2_dossier_label")),
      h(FocusEl, { className: "sh2-dos-tabs", role: "tablist", "aria-label": t("sh2_dossier_label"), "flow-children": "row" },
        h(FocusEl, { className: "sh2-dos-tab" + (tab === 0 ? " sh2-active" : ""), role: "tab", id: tabId + "-0", "aria-selected": String(tab === 0), "aria-controls": tabId + "-panel", tabIndex: 0,
          focusClassName: "sh2-dos-focused", onActivate: () => setTab(0), onCancel: onClose, onClick: () => setTab(0) }, t("sh2_vitals_tab")),
        h(FocusEl, { className: "sh2-dos-tab" + (tab === 1 ? " sh2-active" : ""), role: "tab", id: tabId + "-1", "aria-selected": String(tab === 1), "aria-controls": tabId + "-panel", tabIndex: 0,
          focusClassName: "sh2-dos-focused", onActivate: () => setTab(1), onCancel: onClose, onClick: () => setTab(1) }, t("sh2_pocket_tab"))
      ),
      tab === 0
        ? h("div", panelProps,
            h("div", { className: "sh2-dos-row", style: { alignItems: "center" } },
              h(Sh2EcgSvg, { hp: dos.health }),
              h("span", { className: "sh2-dos-val", style: { color: vm.color } },
                dos.health != null ? dos.health + "% — " + t(vm.key) : t("sh2_vital_unknown"))),
            dos.drinks != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_drinks_label")),
              h("span", { className: "sh2-dos-val" }, dos.drinks)) : null,
            dos.syringes != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_syringes_label")),
              h("span", { className: "sh2-dos-val" }, dos.syringes)) : null,
            dos.combat_difficulty ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_combat_diff_label")),
              h("span", { className: "sh2-dos-val" }, dos.combat_difficulty)) : null,
            dos.puzzle_difficulty ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_puzzle_diff_label")),
              h("span", { className: "sh2-dos-val" }, dos.puzzle_difficulty)) : null,
            dos.play_seconds ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("universal_playtime")),
              h("span", { className: "sh2-dos-val" }, sh2FmtDur(dos.play_seconds))) : null,
            dos.stats?.kills_total != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_kills_label")),
              h("span", { className: "sh2-dos-val" }, dos.stats.kills_total)) : null,
            (dos.weapons || []).length > 0 ? h("div", null,
              h("div", { className: "sh2-dos-sec" }, t("sh2_weapons_label")),
              ...(dos.weapons || []).map((w, i) => h("div", { key: i, className: "sh2-dos-row" },
                h("span", { className: "sh2-dos-lbl" }, w.name || w.id),
                h("span", { className: "sh2-dos-val" }, w.total_ammo != null ? w.total_ammo : (w.kind !== "ranged" ? "—" : "?"))
              ))
            ) : null,
            (dos.loose_ammo || []).length > 0 ? h("div", null,
              h("div", { className: "sh2-dos-sec" }, t("sh2_ammo_label")),
              ...(dos.loose_ammo || []).map((a, i) => h("div", { key: i, className: "sh2-dos-row" },
                h("span", { className: "sh2-dos-lbl" }, a.name || a.id),
                h("span", { className: "sh2-dos-val" }, a.qty)
              ))
            ) : null
          )
        : h("div", panelProps,
            (dos.pocket || []).length > 0 ? h("div", null,
              h("div", { className: "sh2-dos-sec" }, t("sh2_pocket_label")),
              ...(dos.pocket || []).map((p, i) => h("div", { key: i, className: "sh2-dos-row" },
                h("span", { className: "sh2-dos-lbl" }, p.name || p.id),
                h("span", { className: "sh2-dos-val" }, p.qty > 1 ? "×" + p.qty : "✓")
              ))
            ) : null,
            dos.photos?.got != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_photos_label")),
              h("span", { className: "sh2-dos-val" }, dos.photos.got + " / " + (dos.photos.total || 26))) : null,
            dos.memos?.got != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_memos_label")),
              h("span", { className: "sh2-dos-val" }, dos.memos.got)) : null,
            dos.maps?.got != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_maps_label")),
              h("span", { className: "sh2-dos-val" }, dos.maps.got)) : null,
            dos.glimpses?.got != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_glimpses_label")),
              h("span", { className: "sh2-dos-val" }, dos.glimpses.got + " / " + (dos.glimpses.total || 26))) : null,
            dos.stats?.distance_km != null ? h("div", { className: "sh2-dos-row" },
              h("span", { className: "sh2-dos-lbl" }, t("sh2_distance_label")),
              h("span", { className: "sh2-dos-val" }, withUnit(dos.stats.distance_km, "kilometer"))) : null
          )
    )
  ), opener);
}
function Sh2EcgPill({ dossier }) {
  const [open, setOpen] = useState(false);
  const openerRef = useRef(null);
  const openDialog = e => { if (e?.currentTarget?.ownerDocument) openerRef.current = e.currentTarget; setOpen(true); };
  const FocusEl = (typeof DFL !== "undefined" && DFL?.Focusable) || "div";
  const vm = sh2VitalMeta(dossier?.health);
  const isCrit = dossier?.health != null && dossier.health > 0 && dossier.health <= 15;
  return h("div", { style: { display: "contents" } },
    h(FocusEl, { className: "gh-fact sh2-ecg-wrap" + (isCrit ? " sh2-ecg-critical" : ""),
        role: "button", focusClassName: "sh2-ecg-focused",
        onFocus: e => { openerRef.current = e.currentTarget; }, onActivate: openDialog, onClick: openDialog, tabIndex: 0,
        onKeyDown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDialog(e); } } },
      h(Sh2EcgSvg, { hp: dossier?.health }),
      h("div", null,
        h("div", { className: "gh-fl" }, t("sh2_dossier_label")),   // the card already shows "Condition" for health; this pill opens the dossier
        h("div", { className: "gh-fv", style: { color: vm.color, fontWeight: 600 } },
          dossier?.health != null ? dossier.health + "% · " + t(vm.key) : t(vm.key))
      )
    ),
    open ? h(Sh2DossierModal, { dossier, opener: openerRef.current, onClose: () => setOpen(false) }) : null
  );
}

function GameHubPanel({ appid }) {
  const language = useLanguage();
  const ov = window.appStore?.GetAppOverviewByAppID?.(appid);
  const name = ov?.display_name || "";
  const [card, setCard] = useState(null);
  const [hltb, setHltb] = useState(null);
  const [about, setAbout] = useState(null);
  const [power, setPower] = useState({ ac: false });
  const [settings, setSettings] = useState({ live_bg: "always" });
  const [steamLogo, setSteamLogo] = useState(null);
  const [ownHero, setOwnHero] = useState(false);
  const [logoFailed, setLogoFailed] = useState(false);
  const [logoTone, setLogoTone] = useState({});   // {src, look}: what logoIsDark says about the logo on the card
  const [shotFailed, setShotFailed] = useState(null);
  const [liveAccent, setLiveAccent] = useState(null);
  const [, setTick] = useState(0);
  const rootRef = useRef(null), videoRef = useRef(null), panelRef = useRef(null), barRef = useRef(null), logoRef = useRef(null), shotRef = useRef(null);
  const ach = useAchievements(appid);
  const achList = useAchievementList(appid, namesAchievements(card?.facts));
  const sfwHidden = sfwSuppressed(appid, card, settings);
  useStandaloneMusic(appid, { ...settings, sfw_suppressed: sfwHidden, sfw_adult: !!card?.adult_game }, card?.media);

  useEffect(() => {
    let alive = true;
    setCard(null); setHltb(null); setAbout(null); setLiveAccent(null);
    (async () => {
      try {
        const [c, p, s] = await Promise.all([cardWithinDeadline(() => localizedCall("get_card", appid, name), appid, name), cardWithinDeadline(() => call("get_power"), appid, name), cardWithinDeadline(() => call("get_settings"), appid, name)]);
        if (!alive) return;
        setCard(c); setPower(p || { ac: false }); setSettings(s || {});
        standaloneIcons = !!c?.standalone;
        if (!sfwSuppressed(appid,c,s) && IS_LINUX && s?.standalone && !uiBusy()) prepareDeckTheme(appid,name,false,()=>alive).catch(e=>log("music",e));
        if (!sfwSuppressed(appid,c,s)) {
          if (c?.hltb) setHltb(c.hltb);
          else localizedCall("get_hltb", appid, name).then(x => { if (alive) setHltb(x || null); }).catch(() => {});
          localizedCall("get_about", appid).then(x => { if (alive) { sfwRememberMetadata(appid, x); setAbout(x); } }).catch(() => {});
        } else if (c?.sfw_pending) {
          localizedCall("get_about", appid).then(async x => {
            if (!alive) return;
            sfwRememberMetadata(appid, x);
            if (x && !x.is_adult && !sfwSuppressed(appid, null, s)) {
              const updated = await cardWithinDeadline(() => localizedCall("get_card", appid, name), appid, name).catch(() => null);
              if (alive && updated && !sfwSuppressed(appid, updated, s)) {
                setCard(updated);
                setAbout(x);
                if (updated?.hltb) setHltb(updated.hltb);
                else localizedCall("get_hltb", appid, name).then(hres => { if (alive) setHltb(hres || null); }).catch(() => {});
              }
            }
          }).catch(() => {});
        }
        if (alive && !sfwSuppressed(appid,c,s) && s?.standalone && p?.ac && !uiBusy()) {
          refreshMediaLatest(appid, name, null, () => alive).then(async r => {
            if (!alive || !r?.ok || (r.cached && !r.theme)) return;
            const updated = await cardWithinDeadline(() => localizedCall("get_card", appid, name), appid, name);
            if (alive) setCard(updated);
          }).catch(e => log("standalone media", e));
        }
      } catch (e) { log("get_card", e); if (alive) setCard({ appid, name, progress_state: "reader_error" }); }
    })();
    const stop = activeInterval(async () => { try { const p = await call("get_power"); if (alive) setPower(p); } catch (e) {} }, 60000);
    return () => { alive = false; stop(); };
  }, [appid, language]);

  useEffect(() => {
    let alive = true, busy = false;
    let first = true;
    const stop = activeInterval(async () => {
      if (first) { first = false; return; }
      if (busy) return;
      busy = true;
      try {
        const next = await cardWithinDeadline(() => localizedCall("get_card", appid, name), appid, name);
        if (alive) setCard(next);
      } finally { busy = false; }
    }, 15000);
    return () => { alive = false; stop(); };
  }, [appid, name, language]);

  useEffect(() => {  // the background mode was changed in the "…" menu
    const f = (id, mode) => { if (id === appid) setCard(c => c && ({ ...c, bg_mode: mode })); };
    bgListeners.add(f);
    return () => bgListeners.delete(f);
  }, [appid]);

  useEffect(() => {
    let alive = true, generation = 0;
    const f = async ns => {
      if (!alive) return;
      const current = ++generation; setSettings(ns);
      const card = await cardWithinDeadline(() => localizedCall("get_card", appid, name), appid, name).catch(() => null);
      if (alive && current === generation) setCard(card);
    };
    settingsListeners.add(f);
    return () => { alive = false; settingsListeners.delete(f); };
  }, [appid, name, language]);

  useEffect(() => {
    if (!settings.standalone) return;
    return watchMediaContext();
  }, [settings.standalone]);

  useEffect(() => {  // the source was changed in the "…" menu
    let alive = true, generation = 0;
    const f = async (id) => {
      if (!alive || (id != null && id !== appid)) return;
      const current = ++generation, card = await cardWithinDeadline(() => localizedCall("get_card", appid, name), appid, name).catch(() => null);
      if (alive && current === generation) setCard(card);
    };
    sourceListeners.add(f);
    return () => { alive = false; sourceListeners.delete(f); };
  }, [appid, name, language]);

  useEffect(() => {  // the "…" menu has to know which game is open
    if (!card) return;
    setViewing({ appid, name, media: card.media || {}, mode: card.bg_mode || "auto",
      source: card.bg_source || "steam", standalone: !!card.standalone });
    return () => { if (viewing?.appid === appid) setViewing(null); };
  }, [appid, card]);

  useEffect(() => {  // Steam's logo, when we have none of our own: from the header of the page once Steam puts it there
    setSteamLogo(null);
    setLogoFailed(false);
    let tries = 0;
    const t = setInterval(() => {
      const doc = rootRef.current?.ownerDocument;
      if (!doc || uiBusy(doc)) return;
      const img = doc.querySelector(`.${DFL.appDetailsHeaderClasses?.TitleImageContainer || "gh-none"} img`);
      const src = img?.getAttribute("src") || "";
      if (img?.complete && img.naturalWidth > 0 && /logo/i.test(src) && (src.includes(String(appid)) || src.includes("customimages"))) {
        setSteamLogo(new URL(src, doc.baseURI).href); clearInterval(t);
      } else if (++tries > 15) clearInterval(t);
    }, 200);
    return () => clearInterval(t);
  }, [appid, card]);

  useEffect(() => {  // art the owner set for this game in Steam (SteamGridDB) stays the background
    setOwnHero(false);
    let tries = 0;
    const look = () => {
      const found = !!rootRef.current?.ownerDocument?.querySelector(`img[src*="/customimages/${appid}_hero."]`);
      if (found) setOwnHero(true);
      return found || ++tries > 15;
    };
    if (look()) return;
    const t = setInterval(() => { if (look()) clearInterval(t); }, 200);
    return () => clearInterval(t);
  }, [appid]);

  // story time goes into Steam's row (and the pace of this playthrough by the time played)
  const pbItems = [];
  const playedMins = typeof resolveCardPlaytime === "function" ? resolveCardPlaytime(ov, card) : (ov?.minutes_playtime_forever || card?.universal?.playtime_minutes || 0);
  const playedH = playedMins / 60;
  if (hltb?.main) {
    const mainH = Number(hltb.main);
    const pace = (playedH >= 0.5 && mainH > 0)
      ? (playedH < mainH ? `~${hours(playedH)} / ${hours(mainH)} ${t("hour_short")} (${Math.min(99, Math.round(playedH * 100 / mainH))}%)` : `~${hours(playedH)} / ${hours(mainH)} ${t("hour_short")}`)
      : `~${hours(hltb.main)} ${t("hour_short")}`;
    pbItems.push({ label: t("story"), value: pace });
  }
  if (hltb?.complete) pbItems.push({ label: t("completionist"), value: `~${hours(hltb.complete)} ${t("hour_short")}` });
  usePlayBarHltb(rootRef, card && !sfwHidden ? pbItems : []);

  const mode = card?.bg_mode || "auto";
  const reducedMotion = useReducedMotion(videoRef);
  const selectedVideo = card && !sfwHidden && !reducedMotion ? pickVideo(card.media, mode, livePolicy(settings, power), power.ac, !!card.standalone) : null;
  const [failedVideo, setFailedVideo] = useState(null);
  useEffect(() => { setFailedVideo(null); }, [selectedVideo]);
  const videoRel = selectedVideo && failedVideo !== selectedVideo ? selectedVideo : null;
  const scene = pickScene(card?.media, mode);
  const [, setSceneAt] = useState(null);
  useEffect(() => {  // the pack changes with the local clock while the page stays open
    if (!scene) return;
    return activeInterval(() => setSceneAt(pickScene(card.media, mode)?.mode), 30000);
  }, [card, mode]);
  const hasShot = !!card?.media?.shot && shotFailed !== card.media.shot;
  const barWidth = FIT.barRight - 36 - (hasShot ? 250 : 0);
  usePlaybackGate(videoRef, !!videoRel);
  useEffect(() => {  // the same video as on the home screen goes on without a restart
    const v = videoRef.current;
    if (!v || !videoRel) return;
    const src = DATA + videoRel;
    seekResume(v, src);
    const stop = activeInterval(() => { if (!v.paused) notePos(src, v.currentTime); }, 400, () => v.ownerDocument);
    return () => { if (!v.paused) notePos(src, v.currentTime); stop(); };
  }, [videoRel, !!card]);
  useLayoutEffect(() => {  // fit the block to the screen after every change of its content
    const run = () => { if (!uiBusy(rootRef.current?.ownerDocument)) fitPanel(panelRef.current, barRef.current, logoRef.current, barWidth, shotRef.current, !!videoRel); };
    run();
    const t = setTimeout(run, 500);  // fonts and the logo have arrived
    return () => clearTimeout(t);
  });
  useEffect(() => {  // Detached CORS accent probe (like logoIsDark) — never breaks visible <img> on Decky :1337
    if (sfwHidden || !card?.visual?.adaptive || !card?.media?.wall || videoRel || mode === "steam") return;
    let alive = true;
    try {
      const probe = new Image();
      probe.crossOrigin = "anonymous";
      probe.onload = () => {
        if (!alive) return;
        try { const c = extractHeroAccent(probe); if (c) setLiveAccent(c); } catch (_) {}
      };
      probe.onerror = () => {};
      probe.src = DATA + card.media.wall;
    } catch (_) {}
    return () => { alive = false; };
  }, [appid, sfwHidden, card?.visual?.adaptive, card?.media?.wall, videoRel, mode]);
  useGameVisualDocument(appid, rootRef, !!card?.standalone && !sfwHidden);
  if (sfwHidden) return null;
  if (!card) return h("div", { ref: rootRef, className: "gh-root", "data-appid": String(appid), "data-progress-state": card?.progress_state || "loading" });

  const accent = (card.visual?.adaptive && liveAccent) || card.visual?.accent || card.accent || "#c8a96a";
  // "Where you left off" only when it is known. A save without a readable place and games without data have no big line: the room goes to the
  // description.
  let block = card.block;
  if (block && !block.title && !(card.facts || []).length) block = null;
  if (!block) block = { kicker: "", title: "", sub: "", detail: "" };
  const norm = t => String(t || "").toLowerCase().replace(/[«»"().,:·—-]/g, " ").replace(/\s+/g, " ").trim();
  if (block.sub && block.title && norm(block.title).includes(norm(block.sub))) block = { ...block, sub: "" };  // "Hogwarts (Year 1…)" + "Year 1…"
  const originalMark = about?.original_language ? ` · ${t("original_description")}` : "";
  const lead = block.title ? (SAVE_DATE.test(block.detail || "") ? "" : block.detail) : ((about?.short || "") + originalMark);
  const detail = block.title ? (lead || "") : lead;
  const universalKicker = (!block.title && !block.kicker && card.display?.story !== false && about)
    ? [...(Array.isArray(about.genres) ? about.genres.slice(0, 2) : []), about.year || ""].filter(Boolean).join(" · ")
    : "";
  if (universalKicker) block = { ...block, kicker: universalKicker };

  // The order is the importance: what the save says comes first, Steam's count of achievements after it (a narrow row hides the last ones). Games
  // without a reader get live tiles from Steam.
  const isUniversalCard = !block.title && !(card.facts || []).length;
  const facts = [];
  let promotedNextAch = false, promotedRecMarker = false;
  if (card.layout_sections?.achievements !== false) {
  if (ach?.got > 0) facts.push({ icon: card.ach_icon || "trophy", label: t("achievements"), value: `${ach.got} / ${ach.total} · ${completionPercent(ach.got, ach.total)}%`, full: ach.got >= ach.total });
  if (!ach && card.universal?.achievements_total > 0 && card.universal?.achievements_unlocked > 0 && card.display?.achievements !== false)
    facts.push({ icon: card.ach_icon || "trophy", label: t("achievements"), value: `${card.universal.achievements_unlocked} / ${card.universal.achievements_total} · ${completionPercent(card.universal.achievements_unlocked, card.universal.achievements_total)}%` });
  if (!ach?.latest && card.universal?.last_achievement_name && card.display?.latest_achievement !== false && isUniversalCard && !facts.some(f => f.label === t("last_achievement")))
    facts.push({ bpField: "last_achievement", icon: "trophy", label: t("last_achievement"), value: card.universal.last_achievement_name });
  if (isUniversalCard && card.universal?.next_achievement_name && card.display?.achievements !== false && facts.length < 4) {
    promotedNextAch = true;
    const nxtVal = card.universal.next_achievement_name + (card.universal.next_achievement_progress ? ` · ${card.universal.next_achievement_progress}` : "");
    facts.push({ bpField: "fact_next_goal", icon: "target", label: t("fact_next_goal"), value: nxtVal });
  }
  }
  if (isUniversalCard && card.universal?.last_recording_marker && facts.length < 4) {
    promotedRecMarker = true;
    facts.push({ bpField: "fact_recording", icon: "camera", label: t("fact_recording"), value: card.universal.last_recording_marker });
  }
  // The backend layout owns chip visibility, including playtime and custom text.
  if (card.trophies_summary?.total > 0 && card.layout_sections?.achievements !== false && card.display?.achievements !== false)
    facts.push({ bpField: "trophies_label", kind: "trophies", summary: card.trophies_summary, appid, name });
  // Steam's own achievement count is in the row; a reader's save-based count would repeat the label.
  for (const fact of facts) {
    if (!fact.bpField) fact.bpField = ['achievements','last_achievement','fact_next_goal','fact_recording'].find(key => fact.label === t(key)) || (fact.kind === 'trophies' ? 'trophies_label' : undefined);
  }
  const steamAchShown = facts.some(f => f.label === t("achievements"));
  const saved = (card.facts || []).filter(f => !(steamAchShown && f?.id === "achievements"));
  if (card.sh2_dossier) saved.push({ id: "sh2_ecg", kind: "sh2_ecg", dossier: card.sh2_dossier });
  facts.unshift(...saved);

  // a logo the player chose in Steam (customimages) comes before ours
  const logo = logoFailed ? null : (steamLogo && steamLogo.includes("customimages") ? steamLogo
    : (card.media?.logo ? DATA + card.media.logo : steamLogo));
  const onLogo = e => {  // a cover instead of a logo (a tall picture) is no logo: the title is written as text
    const im = e.currentTarget;
    if (im.naturalHeight > im.naturalWidth * 0.85) { setLogoFailed(true); return; }
    setTick(t => t + 1);
    logoIsDark(im.src).then(look => { if (look) setLogoTone(old => old.src === logo && old.look === look ? old : { src: logo, look }); }).catch(() => {});
  };
  const bg = videoRel ? h("video", { key: videoRel, ref: videoRef, className: "gh-bg", src: DATA + videoRel, style: scene ? { objectPosition: `center ${scene.focus_y}%` } : undefined, autoPlay: true, muted: true, loop: true, playsInline: true,
      onError: () => setFailedVideo(videoRel),
      onLoadedMetadata: e => limitVideoWindow(e.currentTarget, card.media, videoRel, !!card.standalone),
      onTimeUpdate: e => limitVideoWindow(e.currentTarget, card.media, videoRel, !!card.standalone) })
    : (mode !== "steam" && card.media?.wall && !(ownHero && mode === "auto") ? h("img", { className: "gh-bg", src: DATA + card.media.wall }) : null);

  const universalItems = [
    !promotedNextAch && card.universal?.next_achievement_name && card.layout_sections?.achievements !== false && card.display?.achievements !== false ? h("span", { key: "next-ach", style: { color: "#b6d8ff" } },
      t("universal_next_achievement", card.universal.next_achievement_name + (card.universal.next_achievement_progress ? ` (${card.universal.next_achievement_progress})` : ""))) : null,
    !promotedRecMarker && card.universal?.last_recording_marker ? h("span", { key: "rec-marker", style: { color: "#cfe0ee" } }, card.universal.last_recording_marker)
      : (card.universal?.recording_markers_count > 0 ? h("span", { key: "rec-markers" }, t("universal_recording_markers", card.universal.recording_markers_count)) : null),
    card.universal?.recording_clips_count > 0 ? h("span", { key: "rec-clips" }, t("universal_recording_clips", card.universal.recording_clips_count)) : null,
    card.universal?.screenshot_data_url ? h("img", { key: "shot", src: card.universal.screenshot_data_url,
      style: { maxHeight: "48px", maxWidth: "80px", borderRadius: "3px", objectFit: "cover", opacity: "0.85" },
      alt: card.universal.screenshot_source === "clip" ? t("universal_clip_label") : t("universal_screenshot_label") }) : null,
  ].filter(Boolean);

  return h("div", { ref: rootRef, className: "gh-root", "data-appid": String(appid), "data-progress-state": card?.progress_state || "loading" },
    h("style", null, CSS(accent, !!(block.title || facts.length || detail || card.media?.wall || videoRel))),
    card.sh2_dossier ? h("style", { key: "sh2css" }, SH2_ECG_CSS) : null,
    card.trophies_summary?.total > 0 && card.layout_sections?.achievements !== false && card.display?.achievements !== false ? h("style", { key: "trcss" }, TROPHY_MODAL_CSS) : null,
    card.standalone ? h("style", null, gamePlayCss(card.visual?.adaptive ? accent : card.visual?.accent, appid) + gameCardPaletteCss(card.visual?.palette, appid) + gameAdaptiveCss(card.visual, appid, liveAccent)) : null,
    bg,
    h("div", { className: "gh-shade" }),
    h("div", { ref: panelRef, className: "gh-panel" },
      h(GameRail, { key: String(appid) + ":" + (card.visual?.rail_sha256 || "legacy"), visual: card.visual }),
      logo ? h("img", { key: logo, ref: logoRef, className: "gh-logo" + (logoTone.src !== logo ? "" : logoTone.look === "halo" ? " gh-logo-halo" : " gh-logo-dark"), src: logo, onError: () => setLogoFailed(true), onLoad: onLogo })
        : h("div", { className: "gh-logo-text" }, name),
      block.kicker ? h("div", { className: "gh-kicker" }, block.kicker) : null,
      block.title ? h("div", { className: "gh-title" }, block.title) : null,
      block.sub ? h("div", { className: "gh-sub" }, block.sub) : null,
      detail ? h("div", { className: "gh-detail" + (block.title ? "" : " gh-lead") }, detail) : null,
      ov && !isInstalledGame(ov) ? null : renderEmptyState(card, language, h, playedMins),   // "open the game and save" needs an installed game
      card.session_recap && !(card.display?.story === false && card.display?.achievements === false && card.display?.playtime === false) ? h("div", {
        className: "gh-session-recap",
        style: { fontSize: "11px", color: "#9fc5f8", lineHeight: "1.35", maxWidth: "90%", marginTop: "5px", pointerEvents: "none" } }, card.session_recap) : null,
      card.note ? h("div", { className: "gh-resume-note", style: { fontSize: "13px", color: "#dfe5ec", fontStyle: "italic",
        lineHeight: "1.45", maxWidth: "90%", marginTop: "8px", whiteSpace: "pre-wrap", wordBreak: "break-word",
        pointerEvents: "none" } }, card.note) : null,
      (card.controls || card.universal?.auto_controls) ? h("div", { className: "gh-resume-controls", style: { fontSize: "11px", color: "#8fa0b0",
        lineHeight: "1.4", maxWidth: "90%", marginTop: "4px", whiteSpace: "pre-wrap", wordBreak: "break-word",
        borderLeft: "2px solid #4a6070", paddingLeft: "6px", pointerEvents: "none" } },
        card.controls || t("universal_auto_controls", card.universal.auto_controls)) : null,
      universalItems.length ? h("div", { className: "gh-universal", style: { fontSize: "12px", color: "#9fb0c2", marginTop: "6px",
        display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center", pointerEvents: "none" } }, ...universalItems) : null),
    hasShot ? h("div", { ref: shotRef, className: "gh-shot" },
      h("img", { src: DATA + card.media.shot, alt: "", onError: () => setShotFailed(card.media.shot) }),
      h("div", null, h(Icon, { name: "camera" }), t("save_frame"))) : null,
    facts.length ? h("div", { ref: barRef, className: "gh-factbar" },
      ...facts.map((f, i) => f.people && f.people.length
        ? h("div", { key: i, "data-fact": f.id, className: "gh-fact gh-people" + (f.cls ? " " + f.cls : "") },
            h("div", { className: "gh-hd" }, h("div", { className: "gh-fl" }, f.label), h("div", { className: "gh-fv" }, f.value)),
            h("div", { className: "gh-pp-row" }, ...f.people.map(pp => h("div", { key: pp.name, className: "gh-pp" + (pp.alive ? "" : " dead") + (pp.cls ? " " + pp.cls : "") },
              pp.icon && pp.icon.startsWith("img:") ? h("img", { src: DATA + pp.icon.slice(4) }) : h("div", { className: "gh-pp-ph" }),
              h("span", null, pp.name)))))
        : f.groups ? f.groups.map((g, gi) => h("div", { key: i + "-" + gi, "data-fact": f.id, className: "gh-fact gh-icons gh-ic-" + (g.kind || "x") + (g.wide ? " gh-ic-span" : "") },
            h("div", null, h("div", { className: "gh-fl" }, g.label),
              h("div", { className: "gh-ic-row" }, ...(g.people || []).map(pp => {
                const own = pp.ach_key ? achList[pp.ach_key] : null, name = own ? own.name : pp.name;
                const src = pp.icon && pp.icon.startsWith("img:") ? DATA + pp.icon.slice(4) : own?.image;
                return h("div", { key: pp.key || pp.name,
                    // A counter without a number is a picture of a thing that is found (bright) or still missing (dim).
                    className: "gh-ic" + (own?.done ? " gh-ic-got" : !pp.value && !pp.total ? "" : !pp.done ? " gh-ic-zero"
                      : pp.value && pp.total && pp.done >= pp.total ? " gh-ic-full" : ""),
                    title: [name, pp.value || (pp.total ? (pp.done || 0) + "/" + pp.total : "")].filter(Boolean).join(" ") },
                  src ? h("img", { src, alt: name, className: own && !own.done ? "gh-ic-steam-gray" : undefined }) : h("div", { className: "gh-ic-ph" }),
                  pp.value ? h("span", { className: "gh-ic-v" }, pp.value) : null);
              })))))
        : f.kind === "sh2_ecg" ? h(Sh2EcgPill, { key: i, "data-fact": f.id, dossier: f.dossier })
        : f.kind === "trophies" ? h(TrophyPill, { key: i, "data-bp-field": f.bpField, summary: f.summary, appid: f.appid, name: f.name })
        : h("div", { key: i, "data-fact": f.id, "data-bp-field": f.bpField, className: "gh-fact" + (f.label === t("last_achievement") ? " gh-wide" : "") }, h(Icon, { name: f.icon }),
            h("div", null, h("div", { className: "gh-fl" }, f.label), h("div", { className: "gh-fv" + (f.full ? " gh-full" : "") }, f.value))))) : null);
}

// An external monitor or a dock (1920×1080: Steam draws 1500×844 CSS px at DPR 1.28). The panel is measured in the CSS px of the Deck's own
// screen (854×534), so .gh-root is zoomed to the height of the window, as on the PC, and the row with Play (80 CSS px) is 80/zoom units of the
// panel. On the Deck's own screen zoom = 1.
const DECK_H = 534, PLAY_BAR = 80, BAR_GAP = 12;
// Desktop Big Picture (26.11.2026, Linux Mint, 1920×1080 at DPR 1.42 → 1353×761 CSS): Steam draws the hero as only the
// first ~351 CSS-px of the page and puts the Play row *below* it, so scaling to the window height stretched .gh-root over
// the Activity feed ("Latest update" was covered by the fact bar). Scale to the hero's real height instead; when the hero
// fills the window (Deck screen, dock) the Play row lies inside it and the old numbers come out unchanged.
// The panel is spliced in right after the hero (InnerContainer children: [hero, <style>, .gh-root, PlaySection, Activity…]),
// so the hero is only ever looked for BEFORE the <style>: on the first paint the hero can still be 0 px tall while the
// Activity feed below is ~1800 px, and latching onto it zoomed the panel ×3. Steam's TopCapsule is preferred; a 0-px
// hero is still returned so the ResizeObserver can watch it grow (deckGeometry falls back to the window meanwhile).
const HERO_MIN = 100;
function heroOf(styleEl) {
  const parent = styleEl?.parentElement;
  if (!parent) return null;
  const top = DFL.appDetailsHeaderClasses?.TopCapsule;
  const before = [];
  for (let c = styleEl.previousElementSibling; c; c = c.previousElementSibling)
    if (c.tagName === "DIV" && !c.classList.contains("gh-root")) before.push(c);   // nearest first
  return (top && before.find(c => c.classList.contains(top) || c.querySelector?.("." + top))) ||
    before.find(c => c.offsetHeight > HERO_MIN) || before[0] || null;
}
// Clean Gameview (Deck theme) shortens the TopCapsule by the Play bar (854×534: capsule 454, header image still 534) and
// draws the transparent Play row over the image. Taken literally that clipped .gh-root/.gh-bg 80 px above the bar with a
// hard seam, so a hero that ends within one Play bar (+24) of the window bottom — or up to two bars when the header image
// itself still fills the window — counts as the full window with the bar inside. The desktop Big Picture band (351 of
// 761) is far outside both windows and stays a band.
function deckGeometry(win, hero) {
  const W = win.innerWidth, H = win.innerHeight;
  const measured = hero && hero.offsetHeight > HERO_MIN ? Math.min(hero.offsetHeight, H) : H;   // never taller than the window
  const bgCls = DFL.appDetailsHeaderClasses?.HeaderBackgroundImage;
  const bg = hero && bgCls ? hero.querySelector?.("." + bgCls) : null;
  const bgFills = !!bg && bg.offsetHeight >= H - 4, gap = H - measured;
  const heroH = gap <= PLAY_BAR + 24 || (bgFills && gap <= 2 * PLAY_BAR) ? H : measured;
  const barInside = heroH >= H - 4;
  const bar = (barInside ? PLAY_BAR : 0) + BAR_GAP;
  let s = heroH / DECK_H, rootH = DECK_H;
  if (s < 1) { s = 1; rootH = heroH; }   // short hero band: keep the Deck text size, only shorten .gh-root
  if (Math.abs(s - 1) < 0.02) return { s: 1, rootH, barBottom: bar, barRight: W - 28, barInside };
  return { s, rootH: DECK_H, barBottom: bar / s, barRight: W / s - 28, barInside };
}
// Re-measure whenever the window, the hero or the set of siblings changes. Steam may mount (or replace) the hero after our
// first paint, so the ResizeObserver follows whatever heroOf() returns now instead of the element seen at mount; a
// MutationObserver on the container catches late/replaced heroes, and a few timed retries cover hosts without observers.
function watchHero(styleEl, win, onChange) {
  let seen = null, ro = null, mo = null, dead = false;
  const RO = typeof win.ResizeObserver === "function" ? win.ResizeObserver : null;
  const MO = typeof win.MutationObserver === "function" ? win.MutationObserver : null;
  const run = () => {
    if (dead) return;
    const hero = heroOf(styleEl);
    if (hero !== seen) {
      if (ro && seen) ro.unobserve(seen);
      if (hero && RO) { ro = ro || new RO(run); ro.observe(hero); }
      seen = hero;
    }
    onChange(deckGeometry(win, hero));
  };
  run();
  win.addEventListener("resize", run);
  const parent = styleEl.parentElement;
  if (parent && MO) { mo = new MO(run); mo.observe(parent, { childList: true }); }
  const timers = [120, 450, 1500].map(t => win.setTimeout(run, t));
  return () => {
    dead = true; win.removeEventListener("resize", run);
    if (ro) ro.disconnect(); if (mo) mo.disconnect();
    for (const t of timers) win.clearTimeout(t);
  };
}
// A failure inside our panel must never take Steam's game page down: Steam's own error boundary would replace the
// whole page with "Something went wrong" and keep it there until Refresh, even on other games.
const ContinueBoundary = typeof React.Component !== "function" ? ({ children }) => children : class extends React.Component {
  constructor(props) { super(props); this.state = { failed: false }; }
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error) { log("panel error", String(error?.stack || error).slice(0, 800)); }
  componentDidUpdate(prev) { if (this.state.failed && prev.appid !== this.props.appid) this.setState({ failed: false }); }
  render() { return this.state.failed ? null : this.props.children; }
};

function DeckPanel({ appid }) {
  const ref = useRef(null);
  const [g, setG] = useState(null);
  useLayoutEffect(() => {
    const el = ref.current, w = el?.ownerDocument?.defaultView;
    if (!w) return;
    return watchHero(el, w, n =>
      setG(p => p && p.s === n.s && p.rootH === n.rootH && p.barBottom === n.barBottom && p.barRight === n.barRight ? p : n));
  }, []);
  if (g) { FIT.rootH = g.rootH; FIT.barBottom = g.barBottom; FIT.barRight = g.barRight; useHubLook(g.s !== 1); }
  // a monitor or a TV: the sizes of the big screen; the Deck's own screen: large, scaled up when there is room
  const parts = [];
  if (g && g.s !== 1) parts.push(`.gh-root{zoom:${g.s};--gh-rail-limit:${48 / g.s}px}`);
  if (g && g.rootH !== DECK_H) parts.push(`.gh-root{height:${g.rootH}px!important}`);   // the base rule is injected later and would win otherwise
  if (g && g.barBottom !== PLAY_BAR + BAR_GAP) parts.push(`.gh-factbar,.gh-shot{bottom:${g.barBottom}px!important}`);
  if (g && g.s !== 1) parts.push(HUB_LOOK_CSS);
  const css = parts.join("");
  return h(React.Fragment, null, h("style", { ref }, css), g ? h(ContinueBoundary, { key: appid, appid }, h(GameHubPanel, { appid })) : null);
}

function patchAppPage() {
  return routerHook.addPatch("/library/app/:appid", (tree) => {
    const routeProps = DFL.findInReactTree(tree, (x) => x?.renderFunc);
    if (routeProps) {
      let appid = null;
      const patchHandler = DFL.createReactTreePatcher([
        (t) => {
          const children = DFL.findInReactTree(t, (x) => x?.props?.children?.props?.overview)?.props?.children;
          appid = children?.props?.overview?.appid ?? null;
          return children;
        },
      ], (_, ret) => {
        try {
          const container = DFL.findInReactTree(ret, (x) => Array.isArray(x?.props?.children) &&
            x?.props?.className?.includes(DFL.appDetailsClasses.InnerContainer));
          if (typeof container !== "object" || !appid) return ret;
          const old = container.props.children.findIndex(c => String(c?.key || "").startsWith("gamehub-panel"));
          const panel = h(DeckPanel, { key: "gamehub-panel:" + appid, appid });
          if (old < 0) container.props.children.splice(1, 0, panel);
          else if (container.props.children[old]?.props?.appid !== appid) container.props.children.splice(old, 1, panel);
        } catch (e) { log("app page patch failed", String(e?.stack || e).slice(0, 600)); }   // Steam's page renders without us
        return ret;
      });
      DFL.afterPatch(routeProps, "renderFunc", patchHandler);
    }
    return tree;
  });
}

// ───────────── the library opens on its FIRST tab ─────────────
// Steam remembers the last tab (SteamUIStore.m_LastLibraryTab) and opens it. We read the first tab from the tabs themselves (TabMaster or the PC
// build may replace them) and forget the remembered one when the library is left for the home screen. Back from the page of a game: the same tab.
let firstLibraryTab = null;

// Copies of non-Steam shortcuts from the PC are games of their own on the Deck. They are hidden: the card of the local one has a button for
// streaming. The tab with the games of the PC keeps them.
const PC_TAB = new RegExp("^(" + Object.values(I18N).map(d => d.pc_tab).join("|") + ")$", "i");
function pcCopies() { return new Set(Object.values(aliasMap).map(Number)); }
function withoutCopies(coll, hide) {
  if (!coll?.allApps || !coll.allApps.some(a => hide.has(a.appid))) return null;
  const apps = coll.allApps.filter(a => !hide.has(a.appid)), vis = (coll.visibleApps || coll.allApps).filter(a => !hide.has(a.appid));
  const c = Object.create(coll);  // the methods of the collection stay, only the lists are replaced
  const own = { allApps: apps, visibleApps: vis, apps: new Map(apps.map(a => [a.appid, a])),
    GetAppCountWithToolsFilter: f => vis.filter(a => f.Matches(a)).length };
  // defineProperty, not an assignment: allApps of Steam's collections is a getter of the prototype
  for (const k in own) Object.defineProperty(c, k, { value: own[k], writable: true, configurable: true, enumerable: true });
  return c;
}
function hideCopiesInTab(tab, hide) {
  if (!tab?.content || PC_TAB.test(String(tab.title || ""))) return tab;
  const direct = tab.content.props?.collection, inner = tab.content.props?.children?.props?.collection;
  const c = withoutCopies(direct || inner, hide);
  if (!c) return tab;
  const content = direct ? React.cloneElement(tab.content, { collection: c })
    : React.cloneElement(tab.content, {}, React.cloneElement(tab.content.props.children, { collection: c }));
  // the number on a tab: Steam's tabs have collection/count (counted again), TabMaster has its own (left alone)
  const addon = tab.renderTabAddon;
  const renderTabAddon = addon && (() => { const el = addon(); return el?.props && "collection" in el.props
    ? React.cloneElement(el, { collection: c, count: c.visibleApps.length }) : el; });
  return { ...tab, content, renderTabAddon };
}
const CONTINUE_PC_TAB = "ContinueFromPC";
const NATIVE_LIBRARY_TABS = new Set(["AllGames", "Installed", "GreatOnDeck", "GreatOnMachine", "SteamOSCompatible", "Xbox", "PS4", "PS5", "Favorites", "RemotePlay", "Collections", "DesktopApps", "Soundtracks"]);
function otherTabMaster() {
  try { return (window.DeckyPluginLoader?.plugins || []).some(p => /tab\s*master/i.test(p?.name || "")); } catch { return false; }
}
function libraryCollectionProjection(base, title, fromPC) {
  const collection = Object.create(base);
  const list = visible => {
    const cs = window.collectionStore, key = visible ? "visibleApps" : "allApps";
    const sources = [cs?.allGamesCollection || base, cs?.deckDesktopApps];
    const out = [], seen = new Set(), copies = pcCopies();
    for (const source of sources) for (const app of source?.[key] || []) {
      if (!app || !(app.app_type === 1 || app.app_type === 1073741824)) continue;
      if (/^Proton|Steam Linux Runtime|Steamworks|EmulationStation|Steam ROM Manager|EmuDeck|Decky|Heroic|Lutris/i.test(app.display_name || "")) continue;
      const include = fromPC ? Array.isArray(app.remote_per_client_data) && app.remote_per_client_data.some(client => !!client?.installed)
        : !!app.local_per_client_data?.installed && !copies.has(Number(app.appid));
      if (include && !seen.has(app.appid)) { seen.add(app.appid); out.push(app); }
    }
    return out;
  };
  // Keep Steam's real collection id: the native filter dialog resolves it through collectionStore.
  Object.defineProperties(collection, {
    allApps: { get: () => list(false), configurable: true },
    visibleApps: { get: () => list(true), configurable: true },
    apps: { get: () => new Map(list(false).map(app => [app.appid, app])), configurable: true },
    displayName: { get: () => title, configurable: true },
    GetAppCountWithToolsFilter: { value: filter => list(true).filter(app => !filter || (typeof filter.Matches === "function" && filter.Matches(app))).length, configurable: true }
  });
  return collection;
}
function continueLibraryProps(props) {
  const original = props.tabs?.__continueOriginalTabs || props.tabs;
  const unchanged = () => original === props.tabs ? props : { ...props, tabs: original,
    activeTab: props.activeTab === CONTINUE_PC_TAB ? (original.find(tab => tab.id === "Installed")?.id || original[0]?.id) : props.activeTab };
  if (pluginSettings.library_tabs !== true || otherTabMaster() || !Array.isArray(original)) return unchanged();
  if (original.some(tab => !tab || !NATIVE_LIBRARY_TABS.has(tab.id) || /tab\s*master/i.test(String(tab.footer?.onMenuActionDescription || "")))) return unchanged();
  const template = original.find(tab => tab.id === "AllGames"), content = template?.content;
  const direct = content?.props?.collection, grid = direct ? content : content?.props?.children;
  const base = window.collectionStore?.allGamesCollection || grid?.props?.collection;
  if (!grid?.type || !grid?.props?.collection || !Array.isArray(base?.allApps) || !Array.isArray(base?.visibleApps)) return unchanged();
  const make = (id, title, remote) => {
    const collection = libraryCollectionProjection(base, title, remote);
    const projected = React.cloneElement(grid, { collection });
    return { ...template, id, title,
      content: direct ? projected : React.cloneElement(content, { value: { ...(content.props.value || {}), label: title }, children: projected }),
      renderTabAddon: (...args) => {
        const addon = template.renderTabAddon?.(...args);
        return addon?.props ? React.cloneElement(addon, { collection, count: collection.visibleApps.length }) : null;
      }
    };
  };
  const tabs = [make("Installed", t("library_installed"), false),
    ...(IS_LINUX ? [make(CONTINUE_PC_TAB, t("pc_tab"), true)] : []),   // on the PC itself there is no other PC to show
    ...original.filter(tab => tab.id !== "Installed")];
  Object.defineProperty(tabs, "__continueOriginalTabs", { value: original });
  const path = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_history?.location?.pathname;
  // Steam's parent clamps unknown ids before creating this element. Its route still identifies our tab.
  const fromPC = IS_LINUX && (path === "/library/tab/" + CONTINUE_PC_TAB || path === "/library/tab/" + CONTINUE_PC_TAB + "/");
  return { ...props, tabs, activeTab: fromPC ? CONTINUE_PC_TAB : props.activeTab };
}

function patchLibraryDefaultTab() {
  const unLayer = keepJsxLayer("libtab", (fn, type, props, key) => {
    if (props && Array.isArray(props.tabs) && props.onShowTab && props.tabs.some(t => t && t.id === "AllGames")) {
      if (otherTabMaster()) return;
      const nativeProps = props;
      try { props = continueLibraryProps(props); } catch (error) { log("library tabs", error); }
      firstLibraryTab = props.tabs[0]?.id || firstLibraryTab;
      const hide = pcCopies();
      if (hide.size && !props.tabs.__ghNoCopies) {
        try { const tabs = props.tabs.map(t => hideCopiesInTab(t, hide)); tabs.__ghNoCopies = true; return fn.call(null, type, { ...props, tabs }, key); } catch (e) {}
      }
      if (props !== nativeProps) return fn.call(null, type, props, key);
    }
  });
  let last = "";
  const t = setInterval(() => {
    try {
      const st = window.SteamUIStore, path = st?.WindowStore?.GamepadUIMainWindowInstance?.m_history?.location?.pathname || "";
      if (otherTabMaster()) { last = path; return; }
      if (path !== last) {
        if (path === "/library/home" && firstLibraryTab && st.m_LastLibraryTab) st.m_LastLibraryTab = { strActiveTab: firstLibraryTab };
        last = path;
      }
    } catch (e) {}
  }, 700);
  return () => {
    clearInterval(t); unLayer();
    const store = window.SteamUIStore;
    if (store?.m_LastLibraryTab?.strActiveTab === CONTINUE_PC_TAB) store.m_LastLibraryTab = { strActiveTab: "Installed" };
  };
}

// ───────────── home screen: installed games first ─────────────
// Steam builds Recent games from what was played here, bought and installed, and from the 15th place on adds games of other devices. Its
// collections cannot be written to (mobx), so we catch the elements of the carousel and of the background: both have props.games (appids) and a
// callback for the focus. Installed games keep Steam's order, the other installed ones follow by date.

// Installed on THIS device: shortcuts and games of the PC (streaming) also come with installed=true, but without local_per_client_data.
function isInstalledGame(ov) {
  if (!ov || !(ov.app_type === 1 || ov.app_type === 1073741824)) return false;
  if (/^Proton|Steam Linux Runtime|Steamworks/i.test(ov.display_name || "")) return false;
  const local = ov.local_per_client_data;
  return local ? !!local.installed : (ov.app_type === 1 && !!ov.installed);
}

function installedFirst(games) {
  const as = window.appStore;
  const out = [], seen = new Set(pcCopies());
  for (const id of games) {
    if (id === 0) { out.push(id); continue; }  // the placeholder for the current game stays as it is
    const ov = as.GetAppOverviewByAppID(id);
    if (isInstalledGame(ov) && !seen.has(id)) { out.push(id); seen.add(id); }
  }
  const cs = window.collectionStore;
  // the collection of games on this device leaves out non-Steam shortcuts (emulators, other launchers): they are taken separately
  const shortcuts = (cs?.deckDesktopApps?.visibleApps || cs?.deckDesktopApps?.allApps || [])
    .filter(ov => ov.app_type === 1073741824 && !/EmulationStation|Steam ROM Manager|EmuDeck|Decky|Heroic|Lutris/i.test(ov.display_name || ""));
  const favs = new Set((cs?.GetCollection?.("favorite")?.allApps || []).map(ov => ov.appid));
  const recency = ov => Math.max(ov.rt_last_time_locally_played || 0, ov.rt_last_time_played || 0);
  const rest = [...(cs?.localGamesCollection?.visibleApps || []), ...shortcuts]
    .filter(ov => isInstalledGame(ov) && !seen.has(ov.appid))
    .sort((a, b) => (favs.has(b.appid) - favs.has(a.appid)) || (recency(b) - recency(a)));
  for (const ov of rest) if (!seen.has(ov.appid)) { out.push(ov.appid); seen.add(ov.appid); }
  return out.slice(0, 20);
}

function isHomeGamesProps(p) {
  return p && Array.isArray(p.games) && p.games.length && p.games.every(Number.isInteger) &&
    ("onItemFocus" in p || "refOnItemFocus" in p);
}

// A layer over SP_JSX that sees every element Steam creates. The function itself must not be replaced: Decky 4 puts a stub in its place for its own
// checks and then brings back the one it remembered from before the plugins, and a layer was gone a second after the start. So jsx and jsxs are
// properties: a foreign write changes only the base, our layers are applied on every read.
const jsxLayers = [];
let jsxChains = new WeakMap(), jsxInside = false, unhookJsx = null;
const jsxBase = new WeakMap();   // our function -> the one it was built on
function layeredJsx(base) {
  if (typeof base !== "function" || !jsxLayers.length) return base;
  let made = jsxChains.get(base);
  if (made) return made;
  const chain = jsxLayers.reduce((fn, layer) => function (type, props, key) {
    // This hook sees every element Steam renders: a throw here would break Steam's own UI, not just our part.
    if (layer.gone) return fn.call(this, type, props, key);   // unloaded, but another plugin's wrapper still holds this chain
    let r;
    try { r = layer.handle.call(this, fn, type, props, key); }
    catch (e) { if (!layer.failed) { layer.failed = true; log("jsx layer " + layer.name + " failed", String(e?.stack || e).slice(0, 600)); } }
    return r !== undefined ? r : fn.call(this, type, props, key);
  }, base);
  // Another plugin may wrap the function it read from us; the inner copy must not apply the layers again.
  made = function (type, props, key) {
    if (jsxInside) return base.call(this, type, props, key);
    jsxInside = true;
    try { return chain.call(this, type, props, key); } finally { jsxInside = false; }
  };
  jsxChains.set(base, made); jsxBase.set(made, base);
  return made;
}
function hookJsx(J) {
  const undo = [];
  for (const method of ["jsx", "jsxs"]) {
    const before = Object.getOwnPropertyDescriptor(J, method);
    if (!before?.configurable) { log("jsx hook unavailable", method); continue; }
    let value = before.value;   // `before` may itself be such a property of another copy of this code
    const get = () => layeredJsx(before.get ? before.get.call(J) : value);
    const set = fn => { fn = jsxBase.get(fn) || fn; if (before.set) before.set.call(J, fn); else value = fn; };
    Object.defineProperty(J, method, { configurable: true, enumerable: before.enumerable, get, set });
    undo.push(() => {
      if (Object.getOwnPropertyDescriptor(J, method)?.get !== get) return;   // someone hooked over us: pass through
      Object.defineProperty(J, method, before.get ? before : { ...before, value });
    });
  }
  return () => undo.forEach(f => f());
}
function keepJsxLayer(name, handle) {
  const J = window.SP_JSX;
  if (!J) return () => {};
  const layer = { name, handle };
  jsxLayers.push(layer); jsxChains = new WeakMap();
  if (!unhookJsx) unhookJsx = hookJsx(J);
  return () => {
    const at = jsxLayers.indexOf(layer);
    if (at < 0) return;
    layer.gone = true;
    jsxLayers.splice(at, 1); jsxChains = new WeakMap();
    if (!jsxLayers.length) { unhookJsx(); unhookJsx = null; }
  };
}

function patchHome() {
  return keepJsxLayer("home", (fn, type, props, key) => {
    if (isHomeGamesProps(props)) {
      try { return fn.call(null, type, { ...props, games: installedFirst(props.games) }, key); } catch (e) {}
    } else if (!pluginSettings.standalone && props && Array.isArray(props.tabs) && props.tabs.some(t => t && t.id === "WhatsNew")) {
      return null;  // What's New, Friends, Recommended: a theme hid the block, but the D-pad still fell into it
    }
  });
}



// ───────────── video and music go on between the home screen and the page of a game ─────────────
// Positions are written every 0.4 s; a new element with the same file starts at the same place if less than 8 s have passed (plus that time, looped
// by the length).
// Tools in Steam that run all the time (DSX, DualSenseX): their start does NOT mean that a game holds the screen.
const UTIL_APPS = new Set([1812620]);
function gameRunning() {
  const a = window.SteamUIStore?.MainRunningApp;
  return !!a && !UTIL_APPS.has(Number(a.appid));
}
const mediaPos = new Map();  // key (file name) -> {t, at}
window.__ghMediaPos = mediaPos;
const mediaKey = src => String(src || "").startsWith("music:") ? src : decodeURIComponent(String(src || "").split("?")[0].split("/").pop() || "");
function notePos(src, t) { const k = mediaKey(src); if (k && t > 0) mediaPos.set(k, { t, at: Date.now() }); }
function resumePos(src) {
  const p = mediaPos.get(mediaKey(src));
  return p && Date.now() - p.at < 8000 ? p.t + (Date.now() - p.at) / 1000 : null;
}
function seekResume(el, src) {  // set the position once the length is known
  const t = resumePos(src);
  if (t == null) return;
  const go = () => { try { const d = el.duration; el.currentTime = d && isFinite(d) ? t % d : t; } catch (e) {} };
  if (el.readyState >= 1) go(); else el.addEventListener("loadedmetadata", go, { once: true });
}
// Game Theme Music creates its Audio in this same context: put the position in before play() and write it down while it plays
function patchMediaResume() {
  const proto = window.HTMLMediaElement?.prototype;
  if (!proto || proto.__ghPlay) return () => {};
  const orig = proto.play;
  const samplers = new Map(); let active = true;
  const wrapped = function (...a) {
    try {
      const rawSrc = this.currentSrc || this.src || "";
      const page = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_history?.location?.pathname || "";
      const am = /library\/app\/(\d+)/.exec(page);
      const src = /^data:audio\//.test(rawSrc) && am ? "music:" + am[1] : "";
      if (active && src && !samplers.has(this)) {
        seekResume(this, src);
        let idle = 0;
        const stop = activeInterval(() => {
          if (!this.paused) { idle = 0; notePos(src, this.currentTime); }
          else if (++idle > 50) { samplers.get(this)?.(); samplers.delete(this); }
        }, 400, () => this.ownerDocument || uiDocument());
        samplers.set(this, stop);
      }
    } catch (e) {}
    return orig.apply(this, a);
  };
  proto.play = wrapped; proto.__ghPlay = wrapped;
  return () => {
    active = false;
    for (const stop of samplers.values()) stop(); samplers.clear();
    if (proto.play === wrapped) proto.play = orig;
    if (proto.__ghPlay === wrapped) delete proto.__ghPlay;
  };
}
let unpatchMediaResume = null;

// ───────────── home screen: live background and description of the selected game ─────────────
// Steam draws a full-screen library_hero.jpg under the carousel. Right after that picture, in the same parent, goes our layer: the video of the
// game, its logo and a short description. It follows the Live background setting and the choice made for the game, and stops while a game runs.
const homeLiveCache = new Map();   // appid -> {card, about, t}
function pruneHomeLiveCache() {
  const now = Date.now();
  for (const [id, value] of homeLiveCache) if (now - value.t >= 120000) homeLiveCache.delete(id);
  while (homeLiveCache.size > 64) homeLiveCache.delete(homeLiveCache.keys().next().value);
}
async function homeLiveInfo(appid, name, alive = () => true) {
  pruneHomeLiveCache();
  const c = homeLiveCache.get(appid);
  if (c && !sfwSuppressed(appid, c.card, pluginSettings)) { homeLiveCache.delete(appid); homeLiveCache.set(appid, c); return c; }
  let card = await localizedCall("get_card", Number(appid), name).catch(() => null);
  let about = null;
  if (alive() && !sfwSuppressed(appid, card, pluginSettings)) {
    about = await localizedCall("get_about", Number(appid)).catch(() => null);
    sfwRememberMetadata(appid, about);
  }
  if (alive() && !sfwSuppressed(appid,card,pluginSettings) && card?.standalone && !uiBusy()) {
    const made = await refreshMediaLatest(Number(appid), name, null, alive).catch(() => null);
    if (alive() && made?.ok && (!made.cached || made.theme)) card = await localizedCall("get_card", Number(appid), name).catch(() => card);
  }
  const v = { card, about, t: Date.now() };
  if (alive()) { homeLiveCache.delete(appid); homeLiveCache.set(appid, v); pruneHomeLiveCache(); }
  return v;
}

function patchHomeLive() {
  let doc = null, alive = true, cur = null, vwrap = null, panel = null, settings = {}, power = { ac: false }, busyTick = 0;
  let motion = null, motionDoc = null;
  const motionChanged = () => { if (motion?.matches) vwrap?.querySelector("video")?.pause(); cur = null; };
  let audio = null, audioFor = null, musicTimer = null, musicFiles = null, unContext = null, configGeneration = 0, musicGeneration = 0;
  const HERO = /(?:\/(?:assets|clientassets\/libraryhero)\/(\d+)\/(?:[0-9a-f]+\/)?library_hero|\/hero4k\/(\d+)\.|\/media\/(\d+)_hero\.)/;
  const heroId = im => {
    const raw = im.getAttribute("data-continue-hero-original") || im.getAttribute("src") || "";
    const m = HERO.exec(raw);
    return m ? (m[1] || m[2] || m[3]) : null;
  };
  const refreshCfg = async () => {
    const generation = ++configGeneration;
    try {
      const [nextSettings, nextPower] = await Promise.all([call("get_settings"), call("get_power")]);
      if (!alive || generation !== configGeneration) return;
      settings = nextSettings || {}; power = nextPower || { ac: false };
      if (settings.standalone && !unContext) unContext = watchMediaContext();
      if (!continueMusicAllowed(settings)) stopMusic(true);
    } catch (e) {}
  };
  const remove = () => { for (const e of [vwrap, panel]) { try { e && e.remove(); } catch (x) {} } vwrap = null; panel = null; cur = null; };
  // the active background: the library_hero picture with the highest opacity (the neighbour fades out beside it)
  const findHero = () => {
    const vw = doc.documentElement.clientWidth;
    let best = null, bo = 0.5;
    for (const im of doc.querySelectorAll('img[src*="library_hero"], img[src*="/hero4k/"], img[src*="/media/"], img[data-continue-hero-original]')) {
      if (!heroId(im)) continue;
      const r = im.getBoundingClientRect();
      if (r.width < vw * 0.85) continue;
      const o = parseFloat(doc.defaultView.getComputedStyle(im).opacity);
      if (o > bo) { best = im; bo = o; }
    }
    return best;
  };
  const build = (hero) => {
    // the video goes next to the picture in the same layer, so it follows Steam's scale and parallax
    const v = doc.createElement("div");
    v.id = "gh-homelive";
    v.style.cssText = "position:absolute;pointer-events:none;overflow:hidden;opacity:0;transition:opacity .5s";
    v.innerHTML = '<video muted loop playsinline style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0;transition:opacity .6s"></video>';
    hero.after(v);
    // text and shade go into the layer above, which has no scale, so they do not move with the parallax
    const host = hero.parentElement?.parentElement || hero.parentElement;
    const t = doc.createElement("div");
    t.id = "gh-homelive-text";
    t.style.cssText = "position:absolute;inset:0;pointer-events:none;opacity:0;transition:opacity .5s";
    t.innerHTML = '<div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.62) 0%,rgba(0,0,0,.18) 42%,rgba(0,0,0,0) 62%,rgba(0,0,0,.4) 100%),linear-gradient(90deg,rgba(0,0,0,.5) 0%,rgba(0,0,0,0) 62%)"></div>'
      + '<div style="position:absolute;left:36px;top:40px;width:560px;font-family:\'Noto Serif\',\'DejaVu Serif\',Georgia,serif;color:#e9eef3;text-shadow:0 1px 8px rgba(0,0,0,.85)">'
      + '<img class="gh-hl-logo" style="display:none;max-width:520px;max-height:150px;object-fit:contain;object-position:left center;margin-bottom:0;filter:drop-shadow(0 2px 8px rgba(0,0,0,.7))">'
      + '<div class="gh-hl-name" style="display:none;font-size:46px;font-weight:600;line-height:1.1"></div>'
      + '</div>';
    host.appendChild(t);
    vwrap = v; panel = t;
  };
  const place = (hero) => {
    vwrap.style.left = hero.offsetLeft + "px"; vwrap.style.top = hero.offsetTop + "px";
    vwrap.style.width = hero.offsetWidth + "px"; vwrap.style.height = hero.offsetHeight + "px";
    const k = Math.max(1, Math.min(2.2, doc.documentElement.clientWidth / 854));  // the Deck's screen is 854 px wide; on the PC (about 1348) everything is larger
    if (panel && panel.children[1]) panel.children[1].style.zoom = String(k);
  };
  const hide = () => { if (vwrap) vwrap.style.opacity = "0"; if (panel) panel.style.opacity = "0"; };
  const apply = async (appid) => {
    const ov = window.appStore?.GetAppOverviewByAppID?.(Number(appid));
    const name = ov?.display_name || "";
    const targetDoc = doc;
    const valid = () => alive && !!vwrap && cur === appid && doc === targetDoc && !uiBusy(doc);
    const info = await homeLiveInfo(appid, name, valid);
    if (!valid()) return;
    const card = info.card;
    if (typeof sfwSuppressed === "function" && sfwSuppressed(appid,card,settings)) { hide(); vwrap?.querySelector("video")?.pause(); stopMusic(true); return; }
    const v = vwrap.querySelector("video"), logo = panel.querySelector(".gh-hl-logo"), nm = panel.querySelector(".gh-hl-name");
    const rel = card ? pickVideo(card.media, card.bg_mode || "auto", livePolicy(settings, power, true), power.ac, !!card.standalone) : null;
    const lg = card?.media?.logo ? DATA + card.media.logo : null;
    if (!card || (!rel && !lg)) { hide(); v.removeAttribute("src"); v.removeAttribute("data-src"); return; }  // no video and no logo: Steam's own picture
    if (rel) {
      const src = DATA + rel;
      v.ontimeupdate = () => limitVideoWindow(v, card.media, rel, !!card.standalone);
      v.onloadedmetadata = v.ontimeupdate;
      v.style.objectPosition = `center ${pickScene(card.media, card.bg_mode)?.focus_y ?? 50}%`;
      if (v.getAttribute("data-src") !== src) {
        v.style.opacity = "0"; v.setAttribute("data-src", src); v.src = src;
        v.onplaying = () => { v.style.opacity = "1"; };
        seekResume(v, src);
        v.play().catch(() => {});
      }
      vwrap.style.opacity = "1";
    } else {
      vwrap.style.opacity = "0"; v.pause(); v.removeAttribute("src"); v.removeAttribute("data-src");
    }
    if (lg) { logo.style.display = "block"; nm.style.display = "none"; if (logo.getAttribute("src") !== lg) logo.src = lg; logo.onerror = () => { logo.style.display = "none"; nm.style.display = "block"; nm.textContent = name; }; }
    else { logo.style.display = "none"; nm.style.display = "block"; nm.textContent = name; }
    panel.style.opacity = "1";
  };
  // music of the game on the home screen: the theme file of Game Theme Music (data/…/music); it fades in and out and stays out of the way of the page
  // of a game
  const MUSIC = "http://127.0.0.1:1337/plugins/Game%20Theme%20Music/data/music/";
  const fadeTo = (a, target, done) => {
    clearInterval(a._ghFade);
    const step = (target - a.volume) / 10; let n = 0;
    const iv = setInterval(() => { a.volume = Math.min(1, Math.max(0, a.volume + step)); if (++n >= 10) { clearInterval(iv); a._ghFade = null; a.volume = target; if (done) done(); } }, 50);
    a._ghFade = iv;
  };
  const stopMusic = (immediate = false) => {
    ++musicGeneration;
    clearTimeout(musicTimer); musicTimer = null;
    const a = audio; audio = null; audioFor = null;
    if (a) {
      const remove = () => { try { a._continueController?.close(); a.pause(); a.removeAttribute("src"); a.remove(); } catch (e) {} };
      if (immediate) { clearInterval(a._ghFade); remove(); } else fadeTo(a, 0, remove);
    }
  };
  const playMusic = (appid) => {
    if (typeof sfwSuppressed === "function" && sfwSuppressed(appid, typeof homeLiveCache !== "undefined" ? homeLiveCache.get(appid)?.card : null, settings)) { stopMusic(true); return; }
    if (!continueMusicAllowed(settings)) { stopMusic(true); return; }
    if (audioFor === appid) return;
    stopMusic();
    audioFor = appid;
    const generation = musicGeneration;
    musicTimer = setTimeout(async () => {  // no music for every game while somebody scrolls fast
      try {
        const targetDoc = doc;
        if (!alive || cur !== appid || uiBusy(doc) || !continueMusicAllowed(settings)) return;
        let url = null;
        if (typeof pcBusy === "function") {  // PC: the theme from the media folder, as on the page of a game
          const rel = await call("get_theme", Number(appid), window.appStore?.GetAppOverviewByAppID?.(Number(appid))?.display_name || "");
          url = rel ? DATA + rel : null;
        } else {
          if (settings.standalone && IS_LINUX) {
            await prepareDeckTheme(Number(appid),window.appStore?.GetAppOverviewByAppID?.(Number(appid))?.display_name||"",false,()=>alive&&cur===appid&&generation===musicGeneration);
            if(!alive||generation!==musicGeneration)return;
            musicFiles = (await call("get_music_files")) || {};
          } else if (!musicFiles) musicFiles = (await call("get_music_files")) || {};
          url = musicFiles[appid] ? (String(musicFiles[appid]).includes("/") ? DATA + musicFiles[appid] : MUSIC + encodeURIComponent(musicFiles[appid])) : null;
        }
        if (!alive || generation !== musicGeneration || cur !== appid || doc !== targetDoc || uiBusy(doc) || !continueMusicAllowed(settings)) return;
        if(!url) { audioFor=null; return; }
        if(settings.standalone && IS_LINUX) {
          stopMusic(true);audioFor=appid;
          const ctl=createDeckMusicPlayer(doc,url,settings.music_volume??.4,()=>uiBusy(doc)||!continueMusicAllowed(settings),window.SteamClient?.User);
          audio=ctl.audio;audio.volume=0;fadeTo(audio,settings.music_volume??.4);audio._continueController=ctl;seekResume(audio,"music:"+appid);return;
        }
        const a = doc.createElement("audio");
        a.src = url; a.loop = true; a.volume = 0; a.preload = "auto";
        doc.body.appendChild(a);
        audio = a;
        seekResume(a, "music:" + appid);
        await a.play();
        if (!alive || audio !== a || doc !== targetDoc || uiBusy(doc)) { a.pause(); a.remove(); return; }
        fadeTo(a, 0.5);
      } catch (e) { log("homemusic", e); }
    }, 700);
  };
  const tick = () => {
    try {
      if (!alive) { remove(); stopMusic(true); return; }
      // Steam rebuilds the Big Picture window (closed and opened), so the document is looked up at every step
      const d2 = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.document;
      if (!d2?.body) { remove(); stopMusic(true); return; }
      if (d2 !== doc) { remove(); stopMusic(true); doc = d2; }
      if (motionDoc !== doc) {
        motion?.removeEventListener("change", motionChanged);
        motionDoc = doc;
        motion = doc.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)");
        motion?.addEventListener("change", motionChanged);
      }
      // Power must refresh even when Balanced has disabled both Home features.
      if (++busyTick % 40 === 0) refreshCfg();
      const busy = typeof pcBusy === "function" ? pcBusy(doc) : uiBusy(doc);
      if (busy) { vwrap?.querySelector("video")?.pause(); stopMusic(true); return; }
      const live = !motion?.matches && settings.home_live !== false && livePolicy(settings, power, true) !== "off";
      const music = settings.home_music !== false && (!settings.standalone || settings.theme_music_consent) && continueMusicAllowed(settings);
      if (!live && !music) { if (vwrap) remove(); stopMusic(true); return; }
      const path = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_history?.location?.pathname || "";
      const hero = /library\/home/.test(path) ? findHero() : null;
      const hid = hero ? heroId(hero) : null;
      if (!hid) { remove(); stopMusic(); return; }
      if (typeof sfwSuppressed === "function" && sfwSuppressed(hid, typeof homeLiveCache !== "undefined" ? homeLiveCache.get(hid)?.card : null, settings)) { hide(); vwrap?.querySelector("video")?.pause(); stopMusic(true); return; }
      if (!live) { if (vwrap) remove(); }
      else {
        if (vwrap && (!vwrap.isConnected || vwrap.parentElement !== hero.parentElement)) remove();
        if (!vwrap) build(hero);
        place(hero);
      }
      if (cur !== hid) { cur = hid; if (vwrap) { hide(); apply(hid); } }
      if (vwrap) {
        const v = vwrap.querySelector("video");
        if (v.getAttribute("src")) {
          if ((busy || motion?.matches) && !v.paused) v.pause(); else if (!busy && !motion?.matches && v.paused) v.play().catch(() => {});
          if (!v.paused) notePos(v.getAttribute("src"), v.currentTime);
        }
      }
      if (music) playMusic(hid); else if (audio || musicTimer) stopMusic(true);
      if (audio && !audio.paused && audioFor) notePos("music:" + audioFor, audio.currentTime);
    } catch (e) { log("homelive", e); }
  };
  const deckSettingsChanged = next => {
    if(!IS_LINUX || !next?.standalone)return;
    settings=next;
    if(!next.home_music || !next.theme_music_consent || !continueMusicAllowed(next))stopMusic(true);
    else if(audio)fadeTo(audio,Math.max(0,Math.min(1,next.music_volume??.4)));
  };
  settingsListeners.add(deckSettingsChanged);
  window.__ghHomeLive = () => ({ cur, audioFor, hasAudio: !!audio, timer: !!musicTimer, files: musicFiles && Object.keys(musicFiles).length, settings, alive });
  let stopTick = () => {};
  const start = () => {
    const w = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow;
    if (!w?.document?.body) return false;
    doc = w.document;
    refreshCfg().then(() => {
      if (alive) stopTick = activeInterval(tick, 400, uiDocument, () => { vwrap?.querySelector("video")?.pause(); stopMusic(true); });
    });
    return true;
  };
  const t = setInterval(() => { if (start()) clearInterval(t); }, 1000);
  return () => { alive = false; motion?.removeEventListener("change", motionChanged); settingsListeners.delete(deckSettingsChanged); clearInterval(t); stopTick(); unContext?.(); remove(); stopMusic(true); };
}
let unpatchHomeLive = null;
function applyHomeLiveSetting(on) {
  if (on && !unpatchHomeLive) unpatchHomeLive = patchHomeLive();
  else if (!on && unpatchHomeLive) { unpatchHomeLive(); unpatchHomeLive = null; }
}
function homeLiveRefresh() { homeLiveCache.clear(); if (unpatchHomeLive) { unpatchHomeLive(); unpatchHomeLive = patchHomeLive(); } }  // new settings are read at once

// ───────────── themes -> Game Theme Music ─────────────
// It keeps the chosen track in IndexedDB "game-theme-music-cache" (localforage, key = appid). We put a track in when there is no entry, when the
// entry is ours or was found automatically (empty audioUrl). A choice made by hand stays.

async function applyHubMusic() {
  try {
    const map = await call("get_music_map");
    const ids = Object.keys(map || {});
    if (!ids.length) return 0;
    const db = await new Promise((res, rej) => { const q = indexedDB.open("game-theme-music-cache"); q.onsuccess = () => res(q.result); q.onerror = rej; });
    if (!db.objectStoreNames.contains("keyvaluepairs")) { db.close(); return 0; }
    let n = 0;
    for (const appid of ids) {
      const cur = await new Promise(r => { const g = db.transaction("keyvaluepairs").objectStore("keyvaluepairs").get(appid); g.onsuccess = () => r(g.result); g.onerror = () => r(null); });
      if (cur && cur.by !== "gamehub" && cur.audioUrl) continue;  // chosen by hand
      if (cur && cur.videoId === map[appid]) continue;
      await new Promise(r => { const tx = db.transaction("keyvaluepairs", "readwrite"); tx.objectStore("keyvaluepairs").put({ videoId: map[appid], audioUrl: "", by: "gamehub" }, appid); tx.oncomplete = r; tx.onerror = r; });
      n++;
    }
    db.close();
    return n;
  } catch (e) { log("music", e); return 0; }
}

// ───────────── the "…" menu ─────────────

// The card of the current game in the "…" menu: to remember in the middle of a game where you are and what comes next. The same data as on the page.
function NowPlaying() {
  useLanguage();
  const [cur, setCur] = useState(null);
  useEffect(() => {
    const app = window.SteamUIStore?.MainRunningApp;
    if (!app?.appid) return;
    localizedCall("get_card", app.appid, app.display_name || "").then(c => setCur({ app, c })).catch(() => {});
  }, []);
  const b = cur?.c?.block;
  if (!b) return null;
  const facts = (cur.c.facts || []).slice(0, 3);
  return h(DFL.PanelSection, { title: t("now", cur.app.display_name || "") },
    h(DFL.PanelSectionRow, null, h("div", { style: { lineHeight: "1.35" } },
      b.kicker ? h("div", { style: { fontSize: "11px", letterSpacing: ".14em", textTransform: "uppercase", color: "#c8a96a", marginBottom: "4px" } }, b.kicker) : null,
      h("div", { style: { fontSize: "18px", color: "#fff", fontFamily: "Noto Serif, DejaVu Serif, serif" } }, b.title),
      b.sub ? h("div", { style: { fontSize: "15px", color: "#dfe5ec", fontStyle: "italic", fontFamily: "Noto Serif, DejaVu Serif, serif", marginTop: "2px" } }, b.sub) : null,
      b.detail ? h("div", { style: { fontSize: "13px", color: "#b8c2cc", fontStyle: "italic", marginTop: "6px" } }, b.detail) : null,
      facts.length ? h("div", { style: { fontSize: "13px", color: "#dfe5ec", marginTop: "8px" } },
        facts.map(f => `${f.label}: ${f.value}`).join(" · ")) : null)));
}

async function setGameBackground(appid, mode) {
  const res = await call("set_game_bg", appid, mode).catch(() => null);
  if (!res) return false;
  if (viewing?.appid === appid) setViewing({ ...viewing, mode });
  bgListeners.forEach(f => f(appid, mode));
  return true;
}
// Import and removal of local background packs. Shared by the Deck panel and PC settings.
function ScenePacks({ appid, media, Button }) {
  const item = (key, onClick, label) => Button ? h(Button, { key, disabled: state.busy, onClick }, label)
    : h(DFL.ButtonItem, { key, layout: "below", disabled: state.busy, onClick }, label);
  const [state, setState] = useState({ busy: false, text: "", error: false }), [armed, setArmed] = useState(null);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  useEffect(() => { setArmed(null); setState({ busy: false, text: "", error: false }); }, [appid]);
  const reload = () => sourceListeners.forEach(f => { try { f(appid); } catch {} });
  const done = (text, error = false) => { if (live.current) setState({ busy: false, text, error }); };
  const changeBackground = async mode => {
    // The shared helper converts bridge rejections to false.
    if (!await setGameBackground(appid, mode)) throw new Error("background");
  };
  const add = async () => {
    if (state.busy) return;
    setArmed(null); setState({ busy: true, text: t("scene_copying"), error: false });
    try {
      const current = viewing?.appid === appid ? String(viewing.mode || "") : "", playing = current.startsWith("scene:");
      if (playing) await changeBackground("auto");   // an update replaces files that may be on screen
      const r = await call("import_scene_pack", appid);
      if (!r?.ok) {
        if (playing) await changeBackground(current);
        return done(t({ not_found: "scene_not_found", no_space: "scene_no_space", busy: "scene_busy", limit: "scene_limit" }[r?.error] || "scene_damaged"), true);
      }
      await changeBackground(r.mode);
      reload(); done(t("scene_import_ok"));
    } catch { done(t("scene_failed"), true); }
    finally { if (live.current) setState(s => ({ ...s, busy: false })); }
  };
  const remove = async pack => {
    if (state.busy) return;
    const id = pack.scenes[0].mode.slice(6).split("/")[0];
    if (armed !== id) { setArmed(id); return; }
    setArmed(null); setState({ busy: true, text: "", error: false });
    try {
      const current = viewing?.appid === appid ? String(viewing.mode || "") : "";
      const mine = current === `scene:${id}` || current.startsWith(`scene:${id}/`);
      if (mine) await changeBackground("auto");   // Windows cannot remove a video that is playing
      const r = await call("remove_scene_pack", appid, id);
      if (!r?.ok && mine) await changeBackground(current);
      reload(); done(r?.ok ? "" : t("scene_busy"), !r?.ok);
    } catch { done(t("scene_failed"), true); }
    finally { if (live.current) setState(s => ({ ...s, busy: false })); }
  };
  const buttons = [item("add", add, t("scene_import")),
    ...(media?.scene_packs || []).map(pack => {
      const id = pack.scenes[0].mode.slice(6).split("/")[0];
      return item("pack-" + id, () => remove(pack), t(armed === id ? "scene_remove_confirm" : "scene_remove", pack.name));
    })];
  return h("div", null,
    Button ? h(DFL.Focusable, { className: "cps-choices", "flow-children": "row", style: { margin: "14px 0 10px" } }, ...buttons) : buttons,
    state.text ? h("div", { role: state.error ? "alert" : "status", style: { fontSize: "12px", marginTop: "6px", color: state.error ? "#f0a890" : "#b8d0e8" } }, state.text) : null);
}

// Background of the open page: automatic, trailer, own recording or picture. The choice is kept for every game.
function GameBgPicker() {
  useLanguage();
  const v = useViewing();
  const request = useRef(0), mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; ++request.current; }; }, [v?.appid]);
  if (!v) return null;
  const m = v.media || {};
  const opts = [{ data: "auto", label: BG_LABELS.auto.label }];
  if (m.trl) opts.push({ data: "trailer", label: BG_LABELS.trailer.label });
  if (m.rec) opts.push({ data: "gameplay", label: BG_LABELS.gameplay.label });
  if (m.wall || v.mode === "image") opts.push({ data: "image", label: BG_LABELS.image.label });
  opts.push(...sceneOptions(m));
  opts.push({ data: "steam", label: BG_LABELS.steam.label });
  const pick = o => setGameBackground(v.appid, o.data);
  const sourceOpts = ["steam", "youtube", "recording"].map(key => ({ data: key, label: SOURCE_LABELS[key].label }));
  const pickSource = async o => {
    const generation = viewingGeneration, id = ++request.current;
    const active = () => mounted.current && generation === viewingGeneration && id === request.current && viewing?.appid === v.appid;
    const res = await call("set_game_source", v.appid, o.data).catch(() => null);
    if (!res || !active()) return;
    setViewing({ ...viewing, source: o.data });
    sourceListeners.forEach(f => f(v.appid, o.data));
    const valid = () => active() && viewing?.source === o.data;
    refreshMediaLatest(v.appid, v.name || "", o.data, valid).then(r => { if (valid() && r?.ok) sourceListeners.forEach(f => f(v.appid, o.data)); }).catch(() => {});
  };
  return h(DFL.PanelSection, { title: t("background", v.name || "") },
    h(DFL.PanelSectionRow, null, h(DFL.DropdownItem, {
      label: t("game_live"),
      description: m.trl || m.rec || m.scene_packs?.length ? undefined : t("no_video"),
      rgOptions: opts, selectedOption: opts.some(o => o.data === v.mode) ? v.mode : "auto", onChange: pick })),
    v.standalone ? h(DFL.PanelSectionRow, null, h(DFL.DropdownItem, {
      label: t("source_for_game"), rgOptions: sourceOpts, selectedOption: v.source || "steam", onChange: pickSource })) : null,
    h(DFL.PanelSectionRow, null, h(ScenePacks, { appid: v.appid, media: m })));
}

// BEGIN SAVE REQUEST UX
function bundleStatus(result) {
  if (result?.ok) {
    const filename = /^continue-save-request-\d+\.zip$/.test(result.archive || "") ? result.archive : "continue-save-request.zip";
    const count = Number.isSafeInteger(result.file_count) && result.file_count >= 0 ? result.file_count : 0;
    return t("bundle_saved", filename, count);
  }
  return t(String(result?.error || "").startsWith("No save files found") ? "bundle_no_saves" : "bundle_failed");
}
function CollectSaveBundle({ appid: selectedAppId } = {}) {
  useLanguage();
  const v = useViewing();
  const appid = selectedAppId || currentAppId() || v?.appid;
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [asked, setAsked] = useState(false);
  const activeApp = useRef(appid);
  activeApp.current = appid;
  useEffect(() => {
    setResult(null); setBusy(false); setAsked(false);
    if (!appid) return;
    // Saves are sent in to get a new game added; a game that is already read has no use for the button.
    call("get_non_steam_link", appid, "").then(r => { if (activeApp.current === appid) setAsked(!!r?.ok && !r.built_in && !r.sfw_suppressed); }).catch(() => {});
  }, [appid]);
  if (!appid || !asked) return null;
  const collect = async () => {
    if (busy) return;
    setBusy(true); setResult(null);
    try {
      const reply = await call("collect_save_request_bundle", appid);
      if (activeApp.current === appid) setResult(reply);
    } catch { if (activeApp.current === appid) setResult({ ok: false }); }
    finally { if (activeApp.current === appid) setBusy(false); }
  };
  return h(DFL.PanelSectionRow, null,
    h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: collect }, t("collect_save")),
    busy || result ? h("div", { role: "status", style: { fontSize: "12px", lineHeight: "1.4", marginTop: "6px" } },
      busy ? t("bundle_collecting") : bundleStatus(result)) : null);
}
// END SAVE REQUEST UX

// BEGIN PROFILE SYNC UX
function safeProfileName(name) {
  return /^continue-profile[A-Za-z0-9._-]*\.json$/.test(name || "") ? name : "continue-profile.json";
}
function safeProfileLoc(loc) {
  return loc === "Desktop" || loc === "Downloads" ? loc : "Downloads";
}
function safeCount(n) {
  return Number.isSafeInteger(n) && n >= 0 ? n : 0;
}
function safeLanAddr(addr) {
  return /^\d{1,3}(?:\.\d{1,3}){3}:\d{4,5}$/.test(addr || "") ? addr : "";
}
function safeLanPin(pin) {
  return /^\d{6}$/.test(pin || "") ? pin : "";
}
function lanErrText(code) {
  if (code === "invalid_address") return t("lan_err_addr");
  if (code === "invalid_pin") return t("lan_err_pin");
  if (code === "locked") return t("lan_err_locked");
  if (code === "expired") return t("lan_err_expired");
  if (code === "unreachable") return t("lan_err_unreachable");
  if (code === "profile_changed") return t("profile_changed");
  return t("profile_failed");
}
function ProfileSyncControls({ pcStyle = false } = {}) {
  useLanguage();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [isErr, setIsErr] = useState(false);
  const [preview, setPreview] = useState(null);
  const [lanShare, setLanShare] = useState(null);
  const [lanOpen, setLanOpen] = useState(false);
  const [lanAddr, setLanAddr] = useState("");
  const [lanPin, setLanPin] = useState("");
  const [lanPreview, setLanPreview] = useState(null);
  const [lanPeers, setLanPeers] = useState([]);
  const mounted = useRef(true);
  const lanRevision = useRef(0), lanChecked = useRef(false);
  useEffect(() => {
    mounted.current = true;
    let alive = true, inFlight = false;
    const deadline = Date.now() + Math.max(0, Number(lanShare?.expires_in) || 0) * 1000;
    const refresh = async () => {
      if (alive && lanShare?.active && Date.now() >= deadline) {
        ++lanRevision.current;
        setLanShare(null); setStatus(t("lan_err_expired"));
        return;
      }
      if (!alive || inFlight) return;
      inFlight = true;
      const revision = lanRevision.current;
      try {
        const r = await call("lan_share_status");
        if (!alive || revision !== lanRevision.current) return;
        setLanShare(r?.active ? r : null);
      } catch {
        if (alive && revision === lanRevision.current) setLanShare(null);
      } finally { inFlight = false; }
    };
    if (!lanChecked.current || lanShare?.active) { lanChecked.current = true; refresh(); }
    const timer = lanShare?.active ? setInterval(refresh, 1000) : null;
    return () => { alive = false; mounted.current = false; clearInterval(timer); };
  }, [!!lanShare?.active]);

  const doExport = async () => {
    if (busy) return;
    setBusy(true); setPreview(null); setLanPreview(null); setStatus(""); setIsErr(false);
    try {
      const r = await call("export_profile_file");
      if (!mounted.current) return;
      if (r?.ok) {
        setStatus(t("profile_exported", safeProfileLoc(r.location), safeProfileName(r.filename),
          safeCount(r.notes_count), safeCount(r.layouts_count)));
      } else {
        setIsErr(true); setStatus(t("profile_failed"));
      }
    } catch {
      if (mounted.current) { setIsErr(true); setStatus(t("profile_failed")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const doPreviewImport = async () => {
    if (busy) return;
    setBusy(true); setPreview(null); setLanPreview(null); setStatus(""); setIsErr(false);
    try {
      const r = await call("import_latest_profile", "merge", true);
      if (!mounted.current) return;
      if (r?.ok) {
        const notesDelta = safeCount(r.notes_added) + safeCount(r.notes_updated);
        const layoutsDelta = safeCount(r.layouts_added) + safeCount(r.layouts_updated);
        setPreview(r);
        setStatus(t("profile_preview", safeProfileLoc(r.location), safeProfileName(r.filename), notesDelta, layoutsDelta));
      } else if (r?.error === "not_found") {
        setIsErr(true); setStatus(t("profile_not_found"));
      } else if (r?.error === "profile_changed") {
        setIsErr(true); setStatus(t("profile_changed"));
      } else {
        setIsErr(true); setStatus(t("profile_failed"));
      }
    } catch {
      if (mounted.current) { setIsErr(true); setStatus(t("profile_failed")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const doConfirmImport = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const expectedSha = typeof preview?.sha256 === "string" ? preview.sha256 : null;
      const r = await call("import_latest_profile", "merge", false, expectedSha);
      if (!mounted.current) return;
      setPreview(null);
      if (r?.ok) {
        const notesDelta = safeCount(r.notes_added) + safeCount(r.notes_updated);
        const layoutsDelta = safeCount(r.layouts_added) + safeCount(r.layouts_updated);
        setStatus(t("profile_imported", notesDelta, layoutsDelta));
        sourceListeners.forEach(f => { try { f(null); } catch {} });
      } else if (r?.error === "not_found") {
        setIsErr(true); setStatus(t("profile_not_found"));
      } else if (r?.error === "profile_changed") {
        setIsErr(true); setStatus(t("profile_changed"));
      } else {
        setIsErr(true); setStatus(t("profile_failed"));
      }
    } catch {
      if (mounted.current) { setPreview(null); setIsErr(true); setStatus(t("profile_failed")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const doLanStart = async () => {
    if (busy) return;
    ++lanRevision.current;
    setBusy(true); setPreview(null); setLanPreview(null); setStatus(""); setIsErr(false);
    try {
      const r = await call("lan_share_start");
      if (!mounted.current) return;
      if (r?.ok && r?.active) {
        setLanShare(r);
        // The live share row owns the PIN/countdown; never duplicate a stale PIN in status.
        setStatus("");
      } else {
        setIsErr(true); setStatus(t("profile_failed"));
      }
    } catch {
      if (mounted.current) { setIsErr(true); setStatus(t("profile_failed")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const doLanStop = async () => {
    if (busy) return;
    ++lanRevision.current;
    setBusy(true);
    try {
      await call("lan_share_stop");
      if (mounted.current) { setLanShare(null); setStatus(""); setIsErr(false); }
    } catch {} finally { if (mounted.current) setBusy(false); }
  };

  const doLanDiscover = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const r = await call("lan_share_discover", 1.2);
      if (!mounted.current) return;
      const peers = Array.isArray(r?.peers) ? r.peers : [];
      setLanPeers(peers);
      if (!peers.length) { setStatus(t("lan_scan_none")); }
      else if (peers.length === 1 && peers[0]?.address) { setLanAddr(safeLanAddr(peers[0].address)); }
    } catch {
      if (mounted.current) { setLanPeers([]); setStatus(t("lan_scan_none")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const doLanPreview = async () => {
    if (busy) return;
    setBusy(true); setPreview(null); setLanPreview(null); setStatus(""); setIsErr(false);
    try {
      const r = await call("lan_receive_profile", lanAddr.trim(), lanPin.trim(), "merge", true, null);
      if (!mounted.current) return;
      if (r?.ok) {
        const notesDelta = safeCount(r.notes_added) + safeCount(r.notes_updated);
        const layoutsDelta = safeCount(r.layouts_added) + safeCount(r.layouts_updated);
        setLanPreview(r);
        setStatus(t("lan_preview_msg", safeLanAddr(r.peer), notesDelta, layoutsDelta));
      } else {
        setIsErr(true); setStatus(lanErrText(r?.error));
      }
    } catch {
      if (mounted.current) { setIsErr(true); setStatus(t("lan_err_unreachable")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const doLanConfirm = async () => {
    if (busy) return;
    setBusy(true); setStatus(""); setIsErr(false);
    try {
      const expectedSha = typeof lanPreview?.sha256 === "string" ? lanPreview.sha256 : null;
      const r = await call("lan_receive_profile", lanAddr.trim(), lanPin.trim(), "merge", false, expectedSha);
      if (!mounted.current) return;
      setLanPreview(null);
      if (r?.ok) {
        const notesDelta = safeCount(r.notes_added) + safeCount(r.notes_updated);
        const layoutsDelta = safeCount(r.layouts_added) + safeCount(r.layouts_updated);
        setLanOpen(false); setLanPin("");
        setStatus(t("profile_imported", notesDelta, layoutsDelta));
        sourceListeners.forEach(f => { try { f(null); } catch {} });
      } else {
        setIsErr(true); setStatus(lanErrText(r?.error));
      }
    } catch {
      if (mounted.current) { setLanPreview(null); setIsErr(true); setStatus(t("lan_err_unreachable")); }
    } finally { if (mounted.current) setBusy(false); }
  };

  const lanInput = (label, value, setVal, placeholder, maxLength) => h(DFL.TextField || "input", {
    label, "aria-label": label, placeholder, value, maxLength, disabled: busy, autoComplete: "off", spellCheck: false,
    onChange: e => setVal(typeof e === "string" ? e : e?.target?.value || ""),
  });

  if (pcStyle) {
    const mkBtn = (label, fn, primary = false) => h(DFL.Focusable, {
      className: "cps-btn" + (primary ? " primary" : ""), role: "button", tabIndex: 0,
      "aria-disabled": !!busy, onClick: busy ? undefined : fn, onActivate: busy ? undefined : fn
    }, label);
    return h("div", { className: "cps-row choices" },
      h("div", { className: "cps-label" }, t("profile_sync_title"), h("small", null, t("profile_sync_desc"))),
      h(DFL.Focusable, { className: "cps-choices", "flow-children": "row" },
        mkBtn(t("profile_export"), doExport),
        mkBtn(t("profile_import"), doPreviewImport),
        lanShare?.active ? mkBtn(t("lan_stop"), doLanStop) : mkBtn(t("lan_share"), doLanStart),
        mkBtn(t("lan_receive"), () => { setLanOpen(o => !o); setLanPreview(null); })),
      lanShare?.active ? h("div", { className: "cps-status", role: "status" },
        h("div", null, t("lan_sharing_info", safeLanAddr(lanShare.address), safeLanPin(lanShare.pin), safeCount(lanShare.expires_in)))) : null,
      lanOpen ? h("div", { style: { marginTop: "10px" } },
        h(DFL.Focusable, { className: "cps-choices", "flow-children": "row", style: { marginBottom: "8px" } },
          mkBtn(t("lan_scan_btn"), doLanDiscover),
          ...lanPeers.map(p => mkBtn(`${p.device || "Continue"} · ${safeLanAddr(p.address)}`, () => setLanAddr(safeLanAddr(p.address))))),
        lanInput(t("lan_addr_label"), lanAddr, setLanAddr, "IP:54321", 32),
        lanInput(t("lan_pin_label"), lanPin, setLanPin, "123456", 12),
        h(DFL.Focusable, { className: "cps-choices", "flow-children": "row" },
          mkBtn(t("lan_preview_btn"), doLanPreview, !lanPreview),
          lanPreview ? mkBtn(t("profile_import_confirm"), doLanConfirm, true) : null,
          mkBtn(t("dialog_cancel"), () => { setLanOpen(false); setLanPreview(null); }))) : null,
      preview ? h(DFL.Focusable, { className: "cps-choices", "flow-children": "row" },
        mkBtn(t("profile_import_confirm"), doConfirmImport, true),
        mkBtn(t("dialog_cancel"), () => { setPreview(null); setStatus(""); setIsErr(false); })) : null,
      status ? h("div", { className: "cps-status" + (isErr ? " error" : ""), role: isErr ? "alert" : "status" }, status) : null);
  }

  return h(React.Fragment, null,
    h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: doExport,
      description: t("profile_sync_desc") }, t("profile_export"))),
    h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: doPreviewImport },
      t("profile_import"))),
    h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy,
      onClick: lanShare?.active ? doLanStop : doLanStart }, lanShare?.active ? t("lan_stop") : t("lan_share"))),
    lanShare?.active ? h(DFL.PanelSectionRow, null, h("div", { role: "status", style: { fontSize: "12px", lineHeight: "1.4", color: "#cfe0f0" } },
      h("div", null, t("lan_sharing_info", safeLanAddr(lanShare.address), safeLanPin(lanShare.pin), safeCount(lanShare.expires_in))))) : null,
    h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy,
      onClick: () => { setLanOpen(o => !o); setLanPreview(null); } }, t("lan_receive"))),
    lanOpen ? h(React.Fragment, null,
      h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: doLanDiscover }, t("lan_scan_btn"))),
      ...lanPeers.map(p => h(DFL.PanelSectionRow, { key: p.address },
        h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => setLanAddr(safeLanAddr(p.address)) },
          `${p.device || "Continue"} · ${safeLanAddr(p.address)}`))),
      h(DFL.PanelSectionRow, null, lanInput(t("lan_addr_label"), lanAddr, setLanAddr, "IP:54321", 32)),
      h(DFL.PanelSectionRow, null, lanInput(t("lan_pin_label"), lanPin, setLanPin, "123456", 12)),
      h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: doLanPreview }, t("lan_preview_btn"))),
      lanPreview ? h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: doLanConfirm }, t("profile_import_confirm"))) : null) : null,
    preview ? h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: doConfirmImport },
      t("profile_import_confirm"))) : null,
    preview ? h(DFL.PanelSectionRow, null, h(DFL.ButtonItem, { layout: "below", disabled: busy,
      onClick: () => { setPreview(null); setStatus(""); setIsErr(false); } }, t("dialog_cancel"))) : null,
    status ? h(DFL.PanelSectionRow, null, h("div", { role: isErr ? "alert" : "status",
      style: { fontSize: "12px", lineHeight: "1.4", color: isErr ? "#f0a890" : "#b8c2cc" } }, status)) : null);
}
// END PROFILE SYNC UX

// The note "where I stopped": an editor in the Quick Access panel (Deck) and in PcSettings (PC).
function NoteEditor({ appid: explicitAppid = null, pcStyle = false, text = t } = {}) {
  useLanguage();
  const v = useViewing();
  const targetAppid = explicitAppid || v?.appid || null;
  const [entry, setEntry] = useState(undefined);
  const [editing, setEditing] = useState(false);
  const [draftNote, setDraftNote] = useState("");
  const [draftControls, setDraftControls] = useState("");
  const [busy, setBusy] = useState(false);
  const [errMsg, setErrMsg] = useState("");
  const mounted = useRef(true);
  const noteRef = useRef(null);
  const controlsRef = useRef(null);
  const activeAppid = useRef(targetAppid), requestGeneration = useRef(0), loadGeneration = useRef(0);
  activeAppid.current = targetAppid;
  useEffect(() => {
    mounted.current = true;
    let alive = true;
    ++requestGeneration.current;
    setBusy(false); setErrMsg("");
    if (!targetAppid) { setEntry(undefined); setEditing(false); return () => { mounted.current = false; alive = false; }; }
    const loadEntry = () => {
      const generation = ++loadGeneration.current;
      call("get_resume_entry", targetAppid)
        .then(e => { if (alive && generation === loadGeneration.current) setEntry(e || { note: "", controls: "", updated_at: null }); })
        .catch(() => { if (alive && generation === loadGeneration.current) setEntry({ note: "", controls: "", updated_at: null }); });
    };
    setEntry(undefined); setEditing(false);
    loadEntry();
    const onSource = id => { if (alive && (id == null || id === targetAppid)) loadEntry(); };
    sourceListeners.add(onSource);
    return () => { mounted.current = false; alive = false; sourceListeners.delete(onSource); };
  }, [targetAppid]);
  // Continue? never asks the player to write anything down; notes made in earlier versions stay readable, editable and removable.
  if (!targetAppid || entry === undefined || !(editing || entry.note || entry.controls)) return null;
  const note = entry.note || "";
  const controls = entry.controls || "";
  const textareaStyle = { width: "100%", background: "rgba(255,255,255,.08)", color: "#e8edf3", border: "1px solid #4a6070",
    borderRadius: "4px", padding: "8px", fontSize: "13px", resize: "none", boxSizing: "border-box" };
  const pcTextareaStyle = { resize: "none" };
  const saveErrText = () => (typeof t === "function" && t("settings_save_error")) || (typeof text === "function" && text("error")) || "Could not save.";
  const save = async () => {
    const generation = ++requestGeneration.current;
    ++loadGeneration.current;
    const current = () => mounted.current && activeAppid.current === targetAppid && generation === requestGeneration.current;
    setBusy(true); setErrMsg("");
    try {
      const stored = await call("set_resume_note", targetAppid, draftNote, draftControls);
      if (!current()) return;
      if (!stored || typeof stored !== "object" || stored.error) {
        setErrMsg(saveErrText());
        return;
      }
      setEntry(stored);
      setEditing(false);
      sourceListeners.forEach(f => { try { f(targetAppid); } catch {} });
    } catch {
      if (current()) setErrMsg(saveErrText());
    } finally { if (current()) setBusy(false); }
  };
  const clear = async () => {
    const generation = ++requestGeneration.current;
    ++loadGeneration.current;
    const current = () => mounted.current && activeAppid.current === targetAppid && generation === requestGeneration.current;
    setBusy(true); setErrMsg("");
    try {
      const stored = await call("set_resume_note", targetAppid, "", "");
      if (!current()) return;
      if (!stored || typeof stored !== "object" || stored.error) {
        setErrMsg(saveErrText());
        return;
      }
      setEntry({ note: "", controls: "", updated_at: null });
      setEditing(false);
      sourceListeners.forEach(f => { try { f(targetAppid); } catch {} });
    } catch {
      if (current()) setErrMsg(saveErrText());
    } finally { if (current()) setBusy(false); }
  };
  const FocusWrap = DFL.Focusable || "div";
  if (pcStyle) {
    const mkBtn = (label, fn, primary = false) => h(DFL.Focusable, {
      className: "cps-btn" + (primary ? " primary" : ""), role: "button", tabIndex: 0,
      "aria-disabled": !!busy, onClick: busy ? undefined : fn, onActivate: busy ? undefined : fn
    }, label);
    return h("div", { className: "cps-row choices" },
      h("div", { className: "cps-label" }, text("resume_notes"), h("small", null, text("resume_notes_detail"))),
      errMsg ? h("div", { role: "alert", className: "cps-alert", style: { fontSize: "12px", color: "#f0a890", marginTop: "6px" } }, errMsg) : null,
      editing ? h(React.Fragment, null,
        h(FocusWrap, { className: "cps-ta-wrap", tabIndex: 0, style: { marginTop: "10px" },
          onActivate: () => noteRef.current?.focus(), onClick: () => noteRef.current?.focus() },
          h("textarea", { ref: noteRef, value: draftNote, onChange: e => setDraftNote(e.target.value), maxLength: 240,
            placeholder: text("note_placeholder"), rows: 3, style: pcTextareaStyle })),
        h("small", { style: { marginTop: "8px", marginBottom: "4px" } }, text("controls_label")),
        h(FocusWrap, { className: "cps-ta-wrap", tabIndex: 0,
          onActivate: () => controlsRef.current?.focus(), onClick: () => controlsRef.current?.focus() },
          h("textarea", { ref: controlsRef, value: draftControls, onChange: e => setDraftControls(e.target.value), maxLength: 160,
            placeholder: text("controls_placeholder"), rows: 2, style: pcTextareaStyle })),
        h(DFL.Focusable, { className: "cps-choices", "flow-children": "row" },
          mkBtn(text("note_save"), save, true),
          mkBtn(text("cancel"), () => { setErrMsg(""); setEditing(false); })))
      : h(React.Fragment, null,
        note ? h("div", { style: { fontSize: "13px", color: "#dfe5ec", lineHeight: "1.45", marginTop: "8px", whiteSpace: "pre-wrap", wordBreak: "break-word" } }, note) : null,
        controls ? h("div", { style: { fontSize: "12px", color: "#8fa0b0", lineHeight: "1.4", marginTop: "6px", whiteSpace: "pre-wrap", wordBreak: "break-word", borderLeft: "2px solid #4a6070", paddingLeft: "8px" } }, controls) : null,
        h(DFL.Focusable, { className: "cps-choices", "flow-children": "row" },
          mkBtn(text((note || controls) ? "note_edit" : "note_add"), () => { setErrMsg(""); setDraftNote(note); setDraftControls(controls); setEditing(true); }),
          (note || controls) ? mkBtn(text("note_clear"), clear) : null)));
  }
  return h(DFL.PanelSection, { title: t("resume_note_label") },
    errMsg ? h(DFL.PanelSectionRow, null, h("div", { role: "alert", style: { fontSize: "12px", color: "#f0a890" } }, errMsg)) : null,
    editing ? h(React.Fragment, null,
      h(DFL.PanelSectionRow, null,
        h(FocusWrap, { onActivate: () => noteRef.current?.focus(), onClick: () => noteRef.current?.focus() },
          h("textarea", { ref: noteRef, value: draftNote, onChange: e => setDraftNote(e.target.value), maxLength: 240,
            placeholder: t("resume_note_placeholder"), rows: 3, style: textareaStyle }))),
      h(DFL.PanelSectionRow, null,
        h("div", { style: { fontSize: "11px", color: "#8fa0b0", marginBottom: "4px" } }, t("controls_label")),
        h(FocusWrap, { onActivate: () => controlsRef.current?.focus(), onClick: () => controlsRef.current?.focus() },
          h("textarea", { ref: controlsRef, value: draftControls, onChange: e => setDraftControls(e.target.value), maxLength: 160,
            placeholder: t("controls_placeholder"), rows: 2, style: textareaStyle }))),
      h(DFL.PanelSectionRow, null, h("div", { style: { display: "flex", gap: "8px" } },
        rowButton(t("resume_note_save"), save, busy),
        rowButton(t("dialog_cancel"), () => { setErrMsg(""); setEditing(false); }, busy))))
    : h(React.Fragment, null,
      note ? h(DFL.PanelSectionRow, null, h("div", { style: { fontSize: "13px", color: "#dfe5ec", lineHeight: "1.45", whiteSpace: "pre-wrap", wordBreak: "break-word" } }, note)) : null,
      controls ? h(DFL.PanelSectionRow, null, h("div", { style: { fontSize: "12px", color: "#8fa0b0", lineHeight: "1.4", whiteSpace: "pre-wrap", wordBreak: "break-word", borderLeft: "2px solid #4a6070", paddingLeft: "8px" } }, controls)) : null,
      h(DFL.PanelSectionRow, null, h("div", { style: { display: "flex", gap: "8px" } },
        rowButton(t((note || controls) ? "resume_note_edit" : "resume_note_add"), () => { setErrMsg(""); setDraftNote(note); setDraftControls(controls); setEditing(true); }),
        (note || controls) ? rowButton(t("resume_note_clear"), clear, busy) : null))));
}

// Updates: the backend looks at GitHub Releases once a day; Decky itself installs them, with its own dialog and a check of the SHA-256.
const firstLine = t => (String(t).split(String.fromCharCode(10)).find(x => x.trim()) || "").trim();
function UpdateRow() {
  useLanguage();
  const [u, setU] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [prepared, setPrepared] = useState(false);
  const [outcome, setOutcome] = useState(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    let timer;
    const refreshOutcome = async () => {
      try {
        const status = await call("pc_update_status");
        if (mounted.current) {
          setOutcome(status?.last_result || null);
          if (status?.last_result) { setNotice(""); setPrepared(false); }
        }
      } catch (_) {}
    };
    call("check_update", false).then(v => {
      if (!mounted.current) return;
      setU(v);
      if (v?.platform === "pc") {
        refreshOutcome();
        timer = setInterval(refreshOutcome, 2000);
      }
    }).catch(() => {});
    return () => { mounted.current = false; clearInterval(timer); };
  }, []);
  if (!u || u.dev) return null;  // a working copy of the owner: no updates
  const install = async () => {
    if (busy || prepared) return;
    setBusy(true);
    setNotice("");
    setOutcome(null);
    try {
      if (u.platform === "pc") {
        setNotice(t("update_installing"));
        let result = await call("apply_pc_update");
        for (let attempt = 0; attempt < 600 && mounted.current && result?.pending; attempt++) {
          await new Promise(resolve => setTimeout(resolve, 500));
          if (!mounted.current) return;
          result = await call("pc_update_status");
        }
        if (!mounted.current) return;
        if (result?.pending || !result?.ok) throw new Error("PC update failed");
        setPrepared(true); setNotice(t("update_restart"));
      } else {
        await window.DeckyBackend.call("utilities/install_plugin", u.url, manifest.name, u.latest, u.sha256, 2);
      }
    }
    catch (e) { if (mounted.current) setNotice(t("update_failed")); log("update", e); }
    if (mounted.current) setBusy(false);
  };
  const recheck = async () => {
    setBusy(true);
    try { const next = await call("check_update", true); if (mounted.current) setU(next); } catch {}
    if (mounted.current) setBusy(false);
  };
  const resultVersion = outcome?.version || u.current;
  const resultNotice = !outcome ? "" :
    (outcome.outcome === "updated" ? t("update_result_updated", resultVersion) :
     outcome.outcome === "rolled_back" ? t("update_result_rolled_back", resultVersion) : t("update_result_failed", resultVersion)) +
    (outcome.outcome === "updated" ? "" : " " + t("update_result_hint"));
  return h(DFL.PanelSectionRow, null, u.available && !u.error
    ? h(DFL.ButtonItem, { layout: "below", disabled: busy || prepared, onClick: install,
        description: t("version_now", u.current) + (u.notes ? " · " + firstLine(u.notes) : "") }, u.platform === "pc" ? t("install_update") + " · " + u.latest : t("update_to", u.latest))
    : h(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: recheck,
        description: !u.error && u.latest ? t("version_latest", u.latest) : t("update_offline") }, t("version_check", u.current)),
    notice || resultNotice ? h("div", { role: "status", style: { fontSize: "12px", lineHeight: "1.4" } }, notice || resultNotice) : null);
}

// ───────────── brightness bar: like the one for the volume ─────────────
// Idea and markup after decky-brightness-bar (Raşit Ayaz, BSD-3-Clause; see NOTICE). Our own code, without colour settings. When Brightness Bar
// itself is installed we stay silent, so there are never two bars.
let brightBarOn = true;
let brightQuietUntil = 0;  // around sleep and wake Steam changes the brightness by itself: no bar then
function otherBrightnessBar() {
  try { return (window.DeckyPluginLoader?.plugins || []).some(p => p?.name === "Brightness Bar"); } catch { return false; }
}
let useComposition;
function compositionHook() {
  if (useComposition !== undefined) return useComposition;
  useComposition = null;
  try {
    const find = DFL.findModuleChild || DFL.findModuleExport;
    useComposition = find(m => {
      if (!m || typeof m !== "object") return undefined;
      for (const k in m) {
        let f; try { f = m[k]; } catch { continue; }
        if (typeof f !== "function") continue;
        let s; try { s = Function.prototype.toString.call(f); } catch { continue; }
        if (s.includes("AddMinimumCompositionStateRequest") && s.includes("ChangeMinimumCompositionStateRequest") &&
            s.includes("RemoveMinimumCompositionStateRequest") && !s.includes("m_mapCompositionStateRequests")) return f;
      }
      return undefined;
    }) || DFL.findVar?.(f => {   // Vite-based Steam keeps the hook inside its chunk
      if (typeof f !== "function") return false;
      const s = Function.prototype.toString.call(f);
      return s.length < 2000 && s.includes("AddMinimumCompositionStateRequest") && s.includes("RemoveMinimumCompositionStateRequest");
    }) || null;
  } catch (e) { log("brightness: composition", e); }
  return useComposition;
}
function CompositionRequest() { const f = compositionHook(); if (f) f(1); return null; }  // 1 = over the game, like a notification
function SunIcon() {
  return h("svg", { viewBox: "0 0 24 24", width: 20, height: 20, fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" },
    h("circle", { cx: 12, cy: 12, r: 4.5 }),
    h("path", { d: "M12 1.5v2.5M12 20v2.5M1.5 12H4M20 12h2.5M4.6 4.6l1.8 1.8M17.6 17.6l1.8 1.8M4.6 19.4l1.8-1.8M17.6 6.4l1.8-1.8" }));
}
function BrightnessBar() {
  const [pct, setPct] = useState(0);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    let hideTimer = null;
    const t0 = Date.now();
    const reg = window.SteamClient?.System?.Display?.RegisterForBrightnessChanges?.(d => {
      setPct(Math.round((d?.flBrightness || 0) * 100));
      // Steam calls back right after the subscription (about 20 ms) with the CURRENT brightness: without this the bar appeared by itself on every
      // start and every new window
      if (!brightBarOn || otherBrightnessBar() || Date.now() - t0 < 600 || Date.now() < brightQuietUntil) { setVisible(false); return; }
      setVisible(true);
      clearTimeout(hideTimer);
      hideTimer = setTimeout(() => setVisible(false), 1000);
    });
    return () => { clearTimeout(hideTimer); try { reg?.unregister(); } catch {} };
  }, []);
  return h("div", { style: {
      position: "fixed", left: 8, top: 8, width: 236, zIndex: 7001,  // Steam's volume bar has 7000
      display: "flex", alignItems: "center", gap: 12, padding: "7px 16px", borderRadius: 10,
      background: "#0e141b", color: "#dfe3e6", boxShadow: visible ? "0 0 10px rgb(0 0 0 / 50%)" : "none",
      transform: `translateY(${visible ? 0 : -150}%)`, transition: "transform .22s cubic-bezier(0,.73,.48,1)" } },
    visible ? h(CompositionRequest) : null,
    h(SunIcon),
    h("div", { style: { flexGrow: 1, height: 6, borderRadius: 3, background: "#3b4148" } },
      h("span", { style: { display: "block", height: "100%", width: `${pct}%`, borderRadius: 3, background: "#1a9fff" } })));
}
function installBrightnessBar(on) {
  brightBarOn = on !== false;
  if (!IS_LINUX || !routerHook?.addGlobalComponent || !window.SteamClient?.System?.Display?.RegisterForBrightnessChanges) return () => {};
  routerHook.addGlobalComponent("ContinueBrightnessBar", BrightnessBar);
  const quiet = () => { brightQuietUntil = Date.now() + 6000; };
  const regs = [];
  try { regs.push(window.SteamClient?.User?.RegisterForPrepareForSystemSuspendProgress?.(quiet)); } catch {}
  try { regs.push(window.SteamClient?.User?.RegisterForResumeSuspendedGamesProgress?.(quiet)); } catch {}
  return () => {
    try { routerHook.removeGlobalComponent("ContinueBrightnessBar"); } catch {}
    for (const r of regs) { try { r?.unregister(); } catch {} }
  };
}

// A long text to read with a controller: the focus walks through it in pieces, so every line comes into view.
function ReviewText({ text }) {
  const parts = String(text).match(/(?:[^\n]*\n){1,12}|[^\n]+$/g) || [];
  return parts.map((part, i) => h(DFL.Focusable, { key: i, onActivate: () => {}, className: "gh-review" },
    h("pre", { style: { margin: 0, fontSize: 11, lineHeight: 1.4, textAlign: "left", whiteSpace: "pre-wrap", overflowWrap: "anywhere" } }, part)));
}
function ReviewDialog({ title, description, preview, accept, cancel, busy }) {
  return h(DFL.PanelSection, null,
    h("div", { role: "dialog", "aria-modal": true, "aria-label": title,
      style: { maxWidth: "100%", minWidth: 0, overflowWrap: "anywhere" } },
      h("h2", { style: { fontSize: 18, lineHeight: 1.3, margin: "8px 0" } }, title),
      h("p", { style: { fontSize: 13, lineHeight: 1.5, margin: "4px 0 8px" } }, description),
      preview ? h(DFL.Focusable, { "flow-children": "column", onCancelButton: cancel,
        style: { display: "block", width: "100%", maxHeight: "34vh", overflowY: "auto", overflowX: "hidden", marginBottom: 12 } },
        h(ReviewText, { text: preview })) : null,
      h(DFL.PanelSectionRow, null, h("div", { style: { display: "grid", gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", gap: 8 } },
        rowButton(t("dialog_cancel"), cancel, busy),
        rowButton(t(preview ? "report_save" : "dialog_accept"), accept, busy)))));
}

// Music: setup of the downloader, the theme of a game, the player and its settings.
const DM_TEXT = {
  en: {
    music:'Music', enable:'Enable automatic music', disable:'Disable automatic music',
    detail:'The first setup downloads about 180 MB and takes about half a minute; connect the charger at 30% battery or below. After that themes also download on battery, video is prepared only while charging.',
    consent:'Continue? downloads yt-dlp and audio tools into its own folder and looks for game themes on YouTube. No account is needed, SteamOS is not changed.',
    card:'On the game page', home:'On Home', volume:'Music volume', game:'This game', auto:'Automatic theme', none:'No music', retry:'Try again',
    update:'Update music downloader', rollback:'Restore previous downloader', setup_required:'Music needs setup', preparing:'Preparing music…',
    waiting:'The theme will be prepared when you open a game', ready:'Theme ready', disabled:'Music disabled',
    error:'Could not prepare the theme. Try again or update the downloader.', busy:'Preparation is already running',
    deferred:'Waiting: close the game or charge the battery above 15%.', failed:'The setup did not finish. Try again when you are online.',
    version:'Downloader', note:'These settings are for all games. “This game” changes only the open one.',
    charging_required:'Music setup needs more than 30% battery or a connected charger. Close the game first.',
    python3_required:'Music needs the Python 3 that comes with SteamOS. Restore it, then try again.',
    youtube_blocked:'YouTube refused the request for now. Try again later.', theme_no_candidate:'No theme found. Try again later.',
    theme_title_filtered:'Nothing found that matches this game. Try again later.', theme_timeout:'Preparing the theme took too long. Try again.',
    theme_encode_failed:'Could not process the audio. Try again or update the downloader.',
    theme_format_unavailable:'No suitable audio format. Try again later or update the downloader.',
    theme_network_error:'Could not connect to the music source. Check the internet and try again.',
    theme_download_failed:'The theme could not be downloaded. Try again later.',
    theme_file_busy:'The audio file is in use. Close the other player and try again.',
    sfw_hidden:'Hidden: this game is for adults. You can change that in the Continue? settings.'
  },
  ru: {
    music:'Музыка', enable:'Включить автоматическую музыку', disable:'Выключить автоматическую музыку',
    detail:'Первая настройка скачает около 180 МБ и займёт примерно полминуты; если заряда 30% или меньше, подключи зарядку. Потом темы скачиваются и от батареи, видео готовится только на зарядке.',
    consent:'Continue? скачает yt-dlp и инструменты для звука в свою папку и будет искать темы игр на YouTube. Аккаунт не нужен, SteamOS не меняется.',
    card:'На странице игры', home:'На главной', volume:'Громкость музыки', game:'Эта игра', auto:'Автоматическая тема', none:'Без музыки',
    retry:'Попробовать ещё раз', update:'Обновить загрузчик музыки', rollback:'Вернуть прежний загрузчик', setup_required:'Музыку нужно настроить',
    preparing:'Готовлю музыку…', waiting:'Тема подготовится, когда откроешь игру', ready:'Тема готова', disabled:'Музыка выключена',
    error:'Не удалось подготовить тему. Попробуй ещё раз или обнови загрузчик.', busy:'Подготовка уже идёт',
    deferred:'Ожидание: закрой игру или заряди батарею выше 15%.', failed:'Настройка не завершилась. Попробуй снова, когда будет интернет.',
    version:'Загрузчик', note:'Эти настройки для всех игр. «Эта игра» меняет только открытую.',
    charging_required:'Для настройки музыки нужен заряд выше 30% или подключённая зарядка. Сначала закрой игру.',
    python3_required:'Для музыки нужен Python 3 из SteamOS. Восстанови его и попробуй снова.',
    youtube_blocked:'YouTube пока отклонил запрос. Попробуй позже.', theme_no_candidate:'Тема не нашлась. Попробуй позже.',
    theme_title_filtered:'Подходящего к этой игре не нашлось. Попробуй позже.',
    theme_timeout:'Подготовка темы заняла слишком много времени. Попробуй ещё раз.',
    theme_encode_failed:'Не удалось обработать звук. Попробуй ещё раз или обнови загрузчик.',
    theme_format_unavailable:'Нет подходящего формата звука. Попробуй позже или обнови загрузчик.',
    theme_network_error:'Не удалось подключиться к источнику музыки. Проверь интернет и попробуй снова.',
    theme_download_failed:'Тема не скачалась. Попробуй позже.', theme_file_busy:'Аудиофайл занят. Закрой другой плеер и попробуй снова.',
    sfw_hidden:'Скрыто: это игра для взрослых. Изменить можно в настройках Continue?.'
  },
  uk: {
    music:'Музика', enable:'Увімкнути автоматичну музику', disable:'Вимкнути автоматичну музику',
    detail:'Перше налаштування завантажить близько 180 МБ і триватиме приблизно пів хвилини; якщо заряду 30% або менше, підключи зарядку. Далі теми завантажуються й від батареї, відео готується лише під час заряджання.',
    consent:'Continue? завантажить yt-dlp та інструменти для звуку у свою теку й шукатиме теми ігор на YouTube. Обліковий запис не потрібен, SteamOS не змінюється.',
    card:'На сторінці гри', home:'На головній', volume:'Гучність музики', game:'Ця гра', auto:'Автоматична тема', none:'Без музики',
    retry:'Спробувати ще раз', update:'Оновити завантажувач музики', rollback:'Повернути попередній завантажувач',
    setup_required:'Музику потрібно налаштувати', preparing:'Готую музику…', waiting:'Тема підготується, коли відкриєш гру', ready:'Тема готова',
    disabled:'Музику вимкнено', error:'Не вдалося підготувати тему. Спробуй ще раз або онови завантажувач.', busy:'Підготовка вже триває',
    deferred:'Очікування: закрий гру або заряди батарею вище 15%.', failed:'Налаштування не завершилося. Спробуй знову, коли буде інтернет.',
    version:'Завантажувач', note:'Ці налаштування для всіх ігор. «Ця гра» змінює лише відкриту.',
    charging_required:'Для налаштування музики потрібен заряд вище 30% або підключена зарядка. Спочатку закрий гру.',
    python3_required:'Для музики потрібен Python 3 зі SteamOS. Віднови його та спробуй знову.',
    youtube_blocked:'YouTube поки відхилив запит. Спробуй пізніше.', theme_no_candidate:'Тема не знайшлася. Спробуй пізніше.',
    theme_title_filtered:'Нічого відповідного до цієї гри не знайшлося. Спробуй пізніше.',
    theme_timeout:'Підготовка теми тривала надто довго. Спробуй ще раз.',
    theme_encode_failed:'Не вдалося обробити звук. Спробуй ще раз або онови завантажувач.',
    theme_format_unavailable:'Немає відповідного формату звуку. Спробуй пізніше або онови завантажувач.',
    theme_network_error:'Не вдалося підключитися до джерела музики. Перевір інтернет і спробуй знову.',
    theme_download_failed:'Тема не завантажилася. Спробуй пізніше.', theme_file_busy:'Аудіофайл зайнятий. Закрий інший програвач і спробуй знову.',
    sfw_hidden:'Приховано: це гра для дорослих. Змінити можна в налаштуваннях Continue?.'
  },
  de: {
    music:'Musik', enable:'Automatische Musik aktivieren', disable:'Automatische Musik deaktivieren',
    detail:'Die erste Einrichtung lädt etwa 180 MB und dauert ungefähr eine halbe Minute; schließe bei 30% Akku oder weniger das Ladegerät an. Danach wird Titelmusik auch im Akkubetrieb geladen, Videos werden nur beim Laden vorbereitet.',
    consent:'Continue? lädt yt-dlp und Audio-Werkzeuge in den eigenen Ordner und sucht Titelmusik auf YouTube. Kein Konto nötig, SteamOS bleibt unverändert.',
    card:'Auf der Spielseite', home:'Auf der Startseite', volume:'Musiklautstärke', game:'Dieses Spiel', auto:'Automatische Titelmusik',
    none:'Keine Musik', retry:'Erneut versuchen', update:'Musik-Downloader aktualisieren', rollback:'Vorherigen Downloader wiederherstellen',
    setup_required:'Musik muss eingerichtet werden', preparing:'Musik wird vorbereitet…',
    waiting:'Die Titelmusik wird vorbereitet, sobald du ein Spiel öffnest', ready:'Titelmusik bereit', disabled:'Musik deaktiviert',
    error:'Die Titelmusik konnte nicht vorbereitet werden. Versuche es erneut oder aktualisiere den Downloader.',
    busy:'Die Vorbereitung läuft bereits', deferred:'Warten: Schließe das Spiel oder lade den Akku über 15%.',
    failed:'Die Einrichtung wurde nicht abgeschlossen. Versuche es erneut, sobald du online bist.', version:'Downloader',
    note:'Diese Einstellungen gelten für alle Spiele. „Dieses Spiel“ ändert nur das geöffnete.',
    charging_required:'Für die Musikeinrichtung sind mehr als 30% Akku oder ein angeschlossenes Ladegerät nötig. Schließe zuerst das Spiel.',
    python3_required:'Für Musik wird das Python 3 von SteamOS benötigt. Stelle es wieder her und versuche es erneut.',
    youtube_blocked:'YouTube hat die Anfrage vorerst abgelehnt. Versuche es später erneut.',
    theme_no_candidate:'Keine Titelmusik gefunden. Versuche es später erneut.',
    theme_title_filtered:'Nichts gefunden, das zu diesem Spiel passt. Versuche es später erneut.',
    theme_timeout:'Die Vorbereitung der Titelmusik hat zu lange gedauert. Versuche es erneut.',
    theme_encode_failed:'Der Ton konnte nicht verarbeitet werden. Versuche es erneut oder aktualisiere den Downloader.',
    theme_format_unavailable:'Kein passendes Audioformat verfügbar. Versuche es später erneut oder aktualisiere den Downloader.',
    theme_network_error:'Keine Verbindung zur Musikquelle. Prüfe das Internet und versuche es erneut.',
    theme_download_failed:'Die Titelmusik konnte nicht geladen werden. Versuche es später erneut.',
    theme_file_busy:'Die Audiodatei wird verwendet. Schließe den anderen Player und versuche es erneut.',
    sfw_hidden:'Ausgeblendet: Dieses Spiel ist ab 18. Das lässt sich in den Continue?-Einstellungen ändern.'
  },
  es: {
    music:'Música', enable:'Activar música automática', disable:'Desactivar música automática',
    detail:'La primera configuración descarga unos 180 MB y tarda alrededor de medio minuto; con 30% de batería o menos, conecta el cargador. Después los temas también se descargan con batería y el vídeo se prepara solo al cargar.',
    consent:'Continue? descarga yt-dlp y herramientas de audio en su propia carpeta y busca los temas de los juegos en YouTube. No hace falta cuenta y SteamOS no cambia.',
    card:'En la página del juego', home:'En Inicio', volume:'Volumen de música', game:'Este juego', auto:'Tema automático', none:'Sin música',
    retry:'Reintentar', update:'Actualizar descargador de música', rollback:'Restaurar descargador anterior',
    setup_required:'La música requiere configuración', preparing:'Preparando música…', waiting:'El tema se preparará cuando abras un juego',
    ready:'Tema listo', disabled:'Música desactivada', error:'No se pudo preparar el tema. Inténtalo de nuevo o actualiza el descargador.',
    busy:'La preparación ya está en curso', deferred:'En espera: cierra el juego o carga la batería por encima del 15%.',
    failed:'La configuración no terminó. Inténtalo de nuevo cuando tengas conexión.', version:'Descargador',
    note:'Estos ajustes son para todos los juegos. «Este juego» cambia solo el abierto.',
    charging_required:'La configuración de música necesita más del 30% de batería o un cargador conectado. Cierra primero el juego.',
    python3_required:'La música necesita el Python 3 de SteamOS. Restáuralo e inténtalo de nuevo.',
    youtube_blocked:'YouTube rechazó la solicitud por ahora. Inténtalo más tarde.',
    theme_no_candidate:'No se encontró ningún tema. Inténtalo más tarde.',
    theme_title_filtered:'No se encontró nada que corresponda a este juego. Inténtalo más tarde.',
    theme_timeout:'La preparación del tema tardó demasiado. Inténtalo de nuevo.',
    theme_encode_failed:'No se pudo procesar el audio. Inténtalo de nuevo o actualiza el descargador.',
    theme_format_unavailable:'No hay un formato de audio adecuado. Inténtalo más tarde o actualiza el descargador.',
    theme_network_error:'No hay conexión con la fuente de música. Comprueba internet e inténtalo de nuevo.',
    theme_download_failed:'No se pudo descargar el tema. Inténtalo más tarde.',
    theme_file_busy:'El archivo de audio está en uso. Cierra el otro reproductor e inténtalo de nuevo.',
    sfw_hidden:'Oculto: es un juego para adultos. Puedes cambiarlo en los ajustes de Continue?.'
  },
  'pt-br': {
    music:'Música', enable:'Ativar música automática', disable:'Desativar música automática',
    detail:'A primeira configuração baixa cerca de 180 MB e leva mais ou menos meio minuto; com 30% de bateria ou menos, conecte o carregador. Depois os temas também baixam na bateria, e o vídeo é preparado só carregando.',
    consent:'O Continue? baixa o yt-dlp e ferramentas de áudio para a própria pasta e procura os temas dos jogos no YouTube. Não precisa de conta e o SteamOS não muda.',
    card:'Na página do jogo', home:'Na tela inicial', volume:'Volume da música', game:'Este jogo', auto:'Tema automático', none:'Sem música',
    retry:'Tentar novamente', update:'Atualizar baixador de música', rollback:'Restaurar baixador anterior',
    setup_required:'A música precisa ser configurada', preparing:'Preparando música…', waiting:'O tema será preparado quando você abrir um jogo',
    ready:'Tema pronto', disabled:'Música desativada', error:'Não foi possível preparar o tema. Tente novamente ou atualize o baixador.',
    busy:'A preparação já está em andamento', deferred:'Aguardando: feche o jogo ou carregue a bateria acima de 15%.',
    failed:'A configuração não terminou. Tente novamente quando houver internet.', version:'Baixador',
    note:'Estas configurações valem para todos os jogos. “Este jogo” muda só o jogo aberto.',
    charging_required:'A configuração de música precisa de mais de 30% de bateria ou carregador conectado. Feche o jogo primeiro.',
    python3_required:'A música precisa do Python 3 do SteamOS. Restaure-o e tente novamente.',
    youtube_blocked:'O YouTube recusou o pedido por enquanto. Tente mais tarde.', theme_no_candidate:'Nenhum tema encontrado. Tente mais tarde.',
    theme_title_filtered:'Nada encontrado que combine com este jogo. Tente mais tarde.',
    theme_timeout:'O preparo do tema demorou demais. Tente novamente.',
    theme_encode_failed:'Não foi possível processar o áudio. Tente novamente ou atualize o baixador.',
    theme_format_unavailable:'Não há um formato de áudio adequado. Tente mais tarde ou atualize o baixador.',
    theme_network_error:'Sem conexão com a fonte de música. Verifique a internet e tente novamente.',
    theme_download_failed:'Não foi possível baixar o tema. Tente mais tarde.',
    theme_file_busy:'O arquivo de áudio está em uso. Feche o outro reprodutor e tente novamente.',
    sfw_hidden:'Oculto: é um jogo adulto. Dá para mudar nas configurações do Continue?.'
  },
  'zh-cn': {
    music:'音乐', enable:'启用自动音乐', disable:'停用自动音乐', detail:'首次设置约下载 180 MB，需要约半分钟；电量不高于 30% 时请连接充电器。之后主题音乐可用电池下载，视频仅在充电时准备。',
    consent:'Continue? 会把 yt-dlp 和音频工具下载到自己的文件夹，并在 YouTube 上查找游戏主题音乐。无需账号，不会更改 SteamOS。', card:'在游戏页面', home:'在主页', volume:'音乐音量', game:'此游戏',
    auto:'自动主题', none:'无音乐', retry:'重试', update:'更新音乐下载器', rollback:'恢复上一版下载器', setup_required:'需要设置音乐', preparing:'正在准备音乐…', waiting:'打开游戏时会准备主题音乐',
    ready:'主题已就绪', disabled:'音乐已停用', error:'无法准备主题音乐。请重试或更新下载器。', busy:'准备任务已在运行中', deferred:'等待中：请关闭游戏或将电量充至 15% 以上。', failed:'设置未完成。请在联网后重试。',
    version:'下载器', note:'这些设置适用于所有游戏。“此游戏”只更改当前打开的游戏。', charging_required:'音乐设置需要电量高于 30% 或已连接充电器。请先关闭游戏。',
    python3_required:'音乐功能需要 SteamOS 自带的 Python 3。请恢复后重试。', youtube_blocked:'YouTube 暂时拒绝了请求，请稍后重试。', theme_no_candidate:'未找到主题音乐，请稍后重试。',
    theme_title_filtered:'没有找到与此游戏匹配的内容，请稍后重试。', theme_timeout:'准备主题音乐用时过长，请重试。', theme_encode_failed:'无法处理音频。请重试或更新下载器。',
    theme_format_unavailable:'没有合适的音频格式。请稍后重试或更新下载器。', theme_network_error:'无法连接音乐来源。请检查网络后重试。', theme_download_failed:'主题音乐下载失败，请稍后重试。',
    theme_file_busy:'音频文件正在使用。请关闭其他播放器后重试。', sfw_hidden:'已隐藏：这是成人游戏。可在 Continue? 设置中更改。'
  }
};
// The question before the download first says how large it is.
for (const text of Object.values(DM_TEXT)) text.consent = text.detail + ' ' + text.consent;
function dm(key) { return DM_TEXT[LANGUAGE]?.[key] || DM_TEXT.en[key] || key; }
function createDeckMusicPlayer(doc,url,volume,busy,userApi) {
  let closed=false,sleeping=false,pending=false,generation=0,ramp=null,removed=false;
  const audio=doc.createElement('audio');audio.src=url;audio.loop=true;audio.preload='auto';audio.hidden=true;
  audio.volume=Math.max(0,Math.min(1,Number.isFinite(volume)?volume:.4));
  doc.body.appendChild(audio);
  const remove=()=>{audio.pause();if(removed)return;removed=true;clearInterval(ramp);audio.removeAttribute('src');audio.load?.();audio.remove();};
  const setVolume=(value,ms=0,done)=>{
    value=Math.max(0,Math.min(1,Number.isFinite(value)?value:.4));clearInterval(ramp);
    if(!ms){audio.volume=value;done?.();return;}
    const from=audio.volume,at=Date.now();ramp=setInterval(()=>{
      const k=Math.min(1,(Date.now()-at)/ms);audio.volume=from+(value-from)*k;
      if(k===1){clearInterval(ramp);done?.();}
    },40);
  };
  const tick=()=>{
    if(closed)return;
    if(sleeping || doc.visibilityState==='hidden' || busy()) { ++generation;pending=false;if(!audio.paused)audio.pause(); }
    else if(audio.paused&&!pending){
      pending=true;const attempt=++generation;
      audio.play().then(()=>{
        if(closed){remove();return;}
        if(attempt!==generation||sleeping||doc.visibilityState==='hidden'||busy())audio.pause();
      }).catch(()=>{}).finally(()=>{if(attempt===generation)pending=false;});
    }
  };
  const registrations=[];
  try { const r=userApi?.RegisterForPrepareForSystemSuspendProgress?.(()=>{sleeping=true;tick();});if(r)registrations.push(r); }catch{}
  try { const r=userApi?.RegisterForResumeSuspendedGamesProgress?.(()=>{sleeping=false;tick();});if(r)registrations.push(r); }catch{}
  doc.addEventListener?.('visibilitychange',tick);const interval=setInterval(tick,500);tick();
  return {audio,setVolume,close(fadeMs=0){if(closed)return;closed=true;++generation;clearInterval(interval);doc.removeEventListener?.('visibilitychange',tick);
    for(const r of registrations)try{if(typeof r==='function')r();else r.unregister?.();}catch{}
    if(fadeMs&&!audio.paused)setVolume(0,fadeMs,remove);else remove();}};
}
// Steam popups share an origin, but may host independent plugin realms. Settings
// are persisted before publishing; this event path adds no backend polling.
const CONTINUE_MUSIC_CHANNEL='continue-music-settings-v1';
const musicSettingsSender=Math.random().toString(36).slice(2);
let musicSettingsSequence=0;
function publishContinueMusicSettings(settings) {
  if(!settings?.standalone || typeof BroadcastChannel!=='function')return;
  try {
    const channel=new BroadcastChannel(CONTINUE_MUSIC_CHANNEL);
    channel.postMessage({type:'settings',sender:musicSettingsSender,seq:++musicSettingsSequence,settings});
    channel.close();
  }catch{}
}
function subscribeContinueMusicSettings(apply) {
  if(typeof BroadcastChannel!=='function')return ()=>{};
  try {
    const channel=new BroadcastChannel(CONTINUE_MUSIC_CHANNEL),seen=new Map();
    channel.onmessage=event=>{
      const msg=event.data;
      // Local Set listeners already received this sender's snapshot. Reject
      // duplicates and stale deliveries without restarting volume ramps.
      if(msg?.type!=='settings'||msg.sender===musicSettingsSender||typeof msg.sender!=='string'||
         !Number.isSafeInteger(msg.seq)||msg.seq<1||msg.seq<=(seen.get(msg.sender)||0)||!msg.settings?.standalone)return;
      if(seen.size>=24&&!seen.has(msg.sender))seen.delete(seen.keys().next().value);
      seen.set(msg.sender,msg.seq);apply(msg.settings);
    };
    return ()=>channel.close();
  }catch{return ()=>{};}
}
function useDeckMusic(appid,settings,media,busy=uiBusy) {
  const settingsRef=useRef(settings),applyRef=useRef(null);
  useEffect(()=>{
    let alive=true,player=null,file=null,generation=0,preparation=0,enabled=false;
    const allowed=()=>!!settingsRef.current?.standalone && settingsRef.current.hub_music!==false &&
      !settingsRef.current.sfw_suppressed && !(typeof sfwSuppressed === "function" && sfwSuppressed(appid,null,settingsRef.current)) &&
      !!settingsRef.current.theme_music_consent && continueMusicAllowed(settingsRef.current) &&
      settingsRef.current.music_choices?.[appid]!=='none';
    const refresh=async(id=appid,prepare=false)=>{
      if(Number(id)!==Number(appid)||!alive||!allowed())return;
      const request=++generation,valid=()=>alive&&request===generation&&allowed();
      try {
        const files=await call('get_music_files');
        if(!valid())return;
        const next=files?.[appid]||null;
        if(!next&&prepare){
          // Source notifications refresh file reads while this job is pending.
          // Only a new preparation, disabling music or unmounting cancels it.
          const task=++preparation,preparing=()=>alive&&task===preparation&&allowed();
          const name=window.appStore?.GetAppOverviewByAppID?.(Number(appid))?.display_name||'';
          if(IS_LINUX)await prepareDeckTheme(appid,name,false,preparing);
          else await refreshMediaLatest(appid,name,null,preparing);
          if(preparing())return refresh(appid);
          return;
        }
        if(next===file&&(player||!next))return;
        player?.close();player=null;file=next;
        const doc=uiDocument();if(!file||!doc?.body)return;
        const volume=settingsRef.current.music_volume??.4;
        player=createDeckMusicPlayer(doc,DATA+file,volume,()=>busy(doc)||!allowed(),window.SteamClient?.User);
        if(player.audio.dataset)player.audio.dataset.continueTheme=String(appid);
        const audio=player.audio;
        audio.ontimeupdate=()=>{if(!audio.paused)notePos('music:'+appid,audio.currentTime);};
        if(!IS_LINUX){player.setVolume(0);player.setVolume(volume,1500);}
        seekResume(player.audio,'music:'+appid);
      }catch{}
    };
    // UI callbacks, cross-context events and React props share one lifecycle.
    const apply=next=>{
      const sfw_adult=next.sfw_adult??settingsRef.current?.sfw_adult;
      settingsRef.current={...next,sfw_adult,sfw_suppressed:next.sfw_suppressed===true||(typeof sfwSuppressed === "function" && sfwSuppressed(appid,{adult_game:sfw_adult},next))};
      const wasEnabled=enabled;enabled=allowed();
      if(!enabled){++generation;++preparation;player?.close();player=null;file=null;return;}
      if(player)player.setVolume(next.music_volume??.4,200);
      else if(!wasEnabled)refresh(appid,true);
    };
    applyRef.current=apply;settingsListeners.add(apply);sourceListeners.add(refresh);
    const unsubscribe=subscribeContinueMusicSettings(apply);
    apply(settingsRef.current);
    return ()=>{alive=false;++generation;++preparation;unsubscribe();settingsListeners.delete(apply);sourceListeners.delete(refresh);
      if(applyRef.current===apply)applyRef.current=null;player?.close(600);};
  },[appid]);
  useEffect(()=>{settingsRef.current=settings;applyRef.current?.(settings);},[appid,settings?.standalone,settings?.hub_music,settings?.theme_music_consent,settings?.music_provider,settings?.music_choices?.[appid],settings?.music_volume,settings?.sfw_mode,settings?.sfw_hidden_appids,settings?.sfw_suppressed]);
}
if(IS_LINUX)useStandaloneMusic=useDeckMusic;

async function resolveDeckMusicJob(result,alive=()=>true,appid=null,cancelled=()=>false) {
  if(!result?.pending||!result.job)return result;
  for(let attempt=0;attempt<400&&!cancelled();attempt++){
    const state=await call('music_job_status',result.job);
    if(cancelled())return {ok:false,cancelled:true};
    if(state?.done){if(appid){sourceListeners.forEach(f=>f(Number(appid)));homeLiveRefresh();}return state.result;}
    await new Promise(resolve=>setTimeout(resolve,1000));
  }
  return {ok:false,error:cancelled()?'cancelled':'timeout'};
}
async function prepareDeckTheme(appid,name,force=false,alive=()=>true) {
  // A different game may still own the single download worker. Keep only the
  // current view interested; an obsolete Home/card request never retries.
  for(let attempt=0;attempt<240&&alive();attempt++) {
    const result=await resolveDeckMusicJob(await call('refresh_music',Number(appid),name||'',force),alive,appid,()=>!alive());
    if(!alive())return {ok:false,cancelled:true};
    if(result?.deferred!=='busy') {
      if(result?.ok)sourceListeners.forEach(f=>f(Number(appid)));
      return result;
    }
    await new Promise(resolve=>setTimeout(resolve,1500));
  }
  return {ok:false,error:alive()?'timeout':'cancelled'};
}
function DeckMusicSection({ provider = null } = {}) {
  useLanguage();
  const [settings,setSettings]=useState(null),[status,setStatus]=useState(null),[busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[consent,setConsent]=useState(false);
  const mounted=useRef(true);const target=viewing?.appid;
  const request=useRef(0),generation=viewingGeneration;
  const current=()=>mounted.current&&generation===viewingGeneration&&viewing?.appid===target;
  const refresh=async()=>{
    if(!current())return;
    const id=++request.current;
    const [s,st]=await Promise.all([call('get_settings'),call('get_deck_music_status',target||null)]);
    if(current()&&id===request.current){setSettings(s);setStatus(st);}
  };
  useEffect(()=>{mounted.current=true;refresh().catch(()=>{});const timer=setInterval(()=>refresh().catch(()=>{}),2500);
    return ()=>{mounted.current=false;++request.current;clearInterval(timer);};},[target,generation]);
  // Decky's dropdown trampoline may unmount this section before onChange's RPC
  // resolves. Only local React state belongs behind the mounted guard.
  const publish=(s,restartHome=true)=>{pluginSettings=s;publishContinueMusicSettings(s);settingsListeners.forEach(f=>{try{f(s);}catch{}});if(restartHome){homeLiveRefresh();sourceListeners.forEach(f=>target&&f(target));}if(mounted.current)setSettings(s);};
  const change=async(k,v)=>{const ns=await call('set_setting',k,v);if(ns?.write_error){const clean={...ns};delete clean.write_error;if(mounted.current){setSettings(clean);setNotice((typeof t==='function'&&t('settings_save_error'))||dm('failed'));}return;}if(mounted.current)setNotice('');publish(ns,k!=='music_volume');};
  const run=async action=>{setBusy(true);setNotice('');try{
    const r=await resolveDeckMusicJob(await action(),()=>mounted.current,target);
    if(!mounted.current)return;
    if(!r?.ok || r.status==='usable_old')setNotice(dm(!!DM_TEXT.en[r?.reason]?r.reason:r?.deferred==='busy'?'busy':r?.deferred==='charging_required'?'charging_required':r?.deferred?'deferred':'failed'));
    publish(await call('get_settings'));await refresh();
    if(r?.ok&&target)prepareDeckTheme(target,viewing?.name||'',false,()=>mounted.current).catch(()=>{});
  }catch{if(mounted.current)setNotice(dm('failed'));}finally{if(mounted.current)setBusy(false);}};
  if(consent)return h(ReviewDialog,{title:dm('enable'),description:dm('consent'),busy,cancel:()=>setConsent(false),accept:()=>{setConsent(false);run(()=>call('setup_deck_music',true,false));}});
  const row=content=>h(DFL.PanelSectionRow,null,content);
  return h(DFL.PanelSection,{title:dm('music')},
    provider?row(provider):null,
    row(h('div',{style:{fontSize:12,lineHeight:1.5,color:'#b8c2cc'}},dm('detail'))),
    notice?row(h('div',{role:'status'},notice)):null,
    row(h('div',{role:'status',style:{fontSize:12}},dm(busy?'preparing':status?.state||'setup_required'))),
    !settings?.theme_music_consent||!status?.runtime?.ready?row(h(DFL.ButtonItem,{layout:'below',disabled:busy,onClick:()=>setConsent(true)},dm('enable'))):h(React.Fragment,null,
      row(h(DFL.ToggleField,{label:dm('card'),checked:settings.hub_music!==false,onChange:v=>change('hub_music',v)})),
      row(h(DFL.ToggleField,{label:dm('home'),checked:settings.home_music!==false,onChange:v=>change('home_music',v)})),
      row(h(DFL.DropdownItem,{label:dm('volume'),rgOptions:[0,20,40,60,80,100].map(v=>({data:v,label:v+'%'})),selectedOption:Math.round((settings.music_volume??.4)*100),onChange:o=>change('music_volume',o.data/100)})),
      target?row(h(DFL.DropdownItem,{label:dm('game'),rgOptions:[{data:'auto',label:dm('auto')},{data:'none',label:dm('none')}],selectedOption:settings.music_choices?.[target]||'auto',onChange:async o=>{const r=await call('set_music_choice',target,o.data);if(!r?.ok){if(mounted.current)setNotice((typeof t==='function'&&t('settings_save_error'))||dm('failed'));return;}if(mounted.current)setNotice('');publish(r.settings);if(o.data==='auto')run(()=>call('refresh_music',target,viewing?.name||'',true));}})):null,
      target?row(h(DFL.ButtonItem,{layout:'below',disabled:busy,onClick:()=>run(()=>call('refresh_music',target,viewing?.name||'',true))},dm('retry'))):null,
      row(h(DFL.ButtonItem,{layout:'below',disabled:busy,onClick:()=>run(()=>call('update_music_loader',true,false))},dm('update'))),
      status?.rollback_available?row(h(DFL.ButtonItem,{layout:'below',disabled:busy,onClick:()=>run(()=>call('update_music_loader',true,true))},dm('rollback'))):null,
      row(h(DFL.ButtonItem,{layout:'below',disabled:busy,onClick:()=>run(async()=>{for(const k of ['hub_music','home_music','theme_music_consent']){const ns=await call('set_setting',k,false);if(ns?.write_error)return {ok:false,error:ns.write_error};}return {ok:true};})},dm('disable'))),
      status?.loader?.version?row(h('div',{style:{fontSize:11,color:'#8b99a6'}},dm('version')+': '+status.loader.version)):null));
}

// Shared Deck / PC controls. Saving an ID does not grant network consent.
// Shared by Deck QAM and the PC bundle. All user strings are React text nodes.
function cardLayoutChange(layout, action, id, value, ids=[]) {
  const next=JSON.parse(JSON.stringify(layout)), without=list=>(list||[]).filter(x=>x!==id);
  // A field switched by hand is in one of the two lists and stays that way, whatever "how much to show" says.
  if(action==='toggle') {next.hidden_facts=without(next.hidden_facts);next.shown_facts=without(next.shown_facts);next[value?'shown_facts':'hidden_facts'].push(id);}
  if(action==='details') {next.details=value;next.hidden_facts=[];next.shown_facts=[];}
  if(action==='section') next.sections[id]=value;
  if(action==='move') {
    const order=[...new Set([...ids,...next.fact_order])], index=order.indexOf(id), target=index+value;
    if(index>=0&&target>=0&&target<order.length) [order[index],order[target]]=[order[target],order[index]];
    next.fact_order=order;
  }
  if(action==='remove') {next.custom_facts=next.custom_facts.filter(f=>f.id!==id);for(const list of ['hidden_facts','shown_facts','fact_order'])next[list]=without(next[list]);}
  if(action==='edit') next.custom_facts=next.custom_facts.map(f=>f.id===id?{...f,...value}:f);
  if(action==='increment') next.custom_facts=next.custom_facts.map(f=>f.id===id&&/^-?\d+$/.test(f.value)?{...f,value:String(BigInt(f.value)+BigInt(value))}:f);
  if(action==='add'&&next.custom_facts.length<8) {
    const used=new Set(next.custom_facts.map(f=>f.id));let n=1;while(used.has('custom_'+n))n++;
    next.custom_facts.push({id:'custom_'+n,label:value.label,value:value.value});
  }
  return next;
}
// Side-by-side buttons. Steam gives an inline field button at least 160 px, which
// pushes a pair past the edge of the 300 px Quick Access panel.
function rowButton(title,onClick,disabled=false,style=null,label=null) {
  return DFL.DialogButton ? h(DFL.DialogButton,{disabled,onClick,'aria-label':label||undefined,
      style:{minWidth:0,width:'auto',flex:'1 1 0',padding:'8px 6px',fontSize:13,lineHeight:1.25,...style}},title)
    : h(DFL.ButtonItem,{disabled,onClick},label||title);
}
function PanelFold({title,children}) {
  const [open,setOpen]=useState(false);
  return h(React.Fragment,null,
    h(DFL.PanelSectionRow,null,h(DFL.ButtonItem,{layout:'below','aria-expanded':open,onClick:()=>setOpen(x=>!x)},title+(open?' \u25b4':' \u25be'))),
    open?h(DFL.PanelSectionRow,null,children):null);
}
function CardLayoutEditor({appid, name='', settings={}, update, text=t, heading=true}) {
  const [layout,setLayout]=useState(null),[facts,putFacts]=useState([]),[hasNote,setHasNote]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [label,setLabel]=useState(''),[value,setValue]=useState('');
  const [statusCard,setStatusCard]=useState(null),[readFailed,setReadFailed]=useState(false);
  const reload=useRef(null),fieldControls=useRef(null);
  const pending=useRef(false),request=useRef(null),generation=useRef(0);
  if(request.current?.appid!==appid)request.current={appid,alive:false,loaded:false};
  const owner=request.current, current=()=>request.current===owner&&owner.alive;
  const setCard=c=>{setStatusCard(c);putFacts(c?.available_facts||[]);setHasNote(!!(c?.note||c?.controls));};
  useEffect(()=>{
    let cancelled=false;
    owner.alive=true;pending.current=false;setBusy(false);
    setLayout(null);setCard(null);setReadFailed(false);setError('');setLabel('');setValue('');
    const loadLayout=()=>{
      const id=++generation.current;
      if(appid)Promise.allSettled([call('get_card_layout',appid),call('get_card',appid,name)]).then(([saved,fresh])=>{
        if(cancelled||!current()||id!==generation.current)return;
        const l=saved.status==='fulfilled'?saved.value:null,c=fresh.status==='fulfilled'?fresh.value:null;
        owner.loaded=!!(l?.sections&&c&&typeof c==='object');
        setLayout(owner.loaded?l:null);if(c)setCard(c);setReadFailed(!owner.loaded);
      }).catch(()=>{if(!cancelled&&current()&&id===generation.current)setReadFailed(true);});
    };
    reload.current=loadLayout;loadLayout();
    const onSource=id=>{if(!cancelled&&current()&&id==null)loadLayout();};
    if(typeof sourceListeners!=='undefined')sourceListeners.add(onSource);
    return ()=>{cancelled=true;owner.alive=false;++generation.current;if(typeof sourceListeners!=='undefined')sourceListeners.delete(onSource);};
  },[appid]);
  const run=async(next,reset=false)=>{
    if(!current()||!owner.loaded||pending.current)return false;
    const id=++generation.current,valid=()=>current()&&id===generation.current;
    pending.current=id;setBusy(true);setError('');
    try {const stored=reset?await call('reset_card_layout',appid):await call('set_card_layout',appid,next);
      if(!valid())return false;
      if(!stored||typeof stored!=='object'||stored.error)throw new Error(stored?.error||'write_failed');
      const card=await call('get_card',appid,name);
      if(!valid())return false;
      setLayout(stored);setCard(card);setReadFailed(false);
      if(typeof sourceListeners!=='undefined')sourceListeners.forEach(f=>f(appid));
      return true;
    }catch{if(valid())setError(text('card_layout_error'));return false;}
    finally{if(current()&&pending.current===id){pending.current=false;setBusy(false);}}
  };
  const change=(action,id,v)=>run(cardLayoutChange(layout,action,id,v,facts.map(f=>f.id)));
  const changeSetting=async(key,value)=>{
    try {const ok=await update(key,value);if(ok===false||!current())return;if(typeof sourceListeners!=='undefined'&&appid)sourceListeners.forEach(f=>f(appid));}
    catch{if(current())setError(text('card_layout_error'));}
  };
  const button=(title,fn,disabled=false)=>h(DFL.ButtonItem,{layout:'below',onClick:fn,disabled:busy||disabled},title);
  const small=(title,fn,disabled=false,style=null,label=null)=>rowButton(title,fn,busy||disabled,style,label);
  // The arrows sit beside the switch; without Steam's plain button they fall back to their own line.
  const beside=!!DFL.DialogButton, arrow={flex:'0 0 34px',padding:'8px 0'};
  const twoLines={display:'-webkit-box',WebkitBoxOrient:'vertical',WebkitLineClamp:2,overflow:'hidden'};
  const levels=['few','main','all'].map(k=>({data:k,label:text('card_details_'+k)}));
  const input=(title,current,onChange,maxLength)=>h(DFL.TextField||'input',{label:title,'aria-label':title,placeholder:title,value:current,maxLength,disabled:busy,onChange:e=>onChange(typeof e==='string'?e:e?.target?.value||'')});
  const evidence=cardSettingsStatus({...statusCard,appid},layout,settings,cardSettingsInstalled(appid),readFailed);
  const status=evidence!=='sfw'&&!readFailed&&!layout?'loading':evidence;
  const statusRow=h(CardSettingsStatus,{state:status,retry:()=>reload.current?.(),fields:()=>{
    const hidden=facts.find(f=>f.hidden),key=layout?.sections.place===false?'section.place'
      :layout?.sections.objective===false?'section.objective':hidden?'fact.'+hidden.id:'details';
    const group=fieldControls.current?.querySelector?.('.continue-card-fields');
    const node=[...(group?.querySelectorAll?.('[data-field]')||[])].find(n=>n.dataset.field===key)||group;
    node?.scrollIntoView?.({block:'nearest'});
    node?.querySelector?.('button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]')?.focus?.();
  },text});
  if(status==='sfw'||readFailed)return statusRow;
  return h('div',{ref:fieldControls,'data-field':'saved-fields'},heading?h('h3',null,text('quick_saved_scope')):null,
    statusRow,busy?h('div',{role:'status'},text('quick_saving')):null,
    update?h(DFL.DropdownItem,{label:text('card_details'),description:text('quick_library_scope'),selectedOption:settings.card_details||'main',rgOptions:levels,onChange:o=>changeSetting('card_details',o.data)}):null,
    current()&&owner.loaded&&layout?h('div',{className:'continue-card-fields'},
      facts.some(f=>!f.custom)?h(DFL.DropdownItem,{label:text('card_details_game'),'data-field':'details',description:text('quick_preset_hint'),selectedOption:layout.details||'same',disabled:busy,
        rgOptions:[{data:'same',label:text('card_details_same')},...levels],onChange:o=>change('details',null,o.data==='same'?null:o.data)}):null,
      ...facts.map((fact,index)=>{
        const toggle=h(DFL.ToggleField,{'data-field':'fact.'+fact.id,label:fact.value?fact.label+': '+fact.value:fact.label,description:fact.inside?h('div',{style:twoLines},fact.inside):undefined,checked:!fact.hidden,disabled:busy,onChange:v=>change('toggle',fact.id,v)});
        const arrows=[small('\u2191',()=>change('move',fact.id,-1),index===0,arrow,'\u2191 '+text('card_layout_up')),
          small('\u2193',()=>change('move',fact.id,1),index===facts.length-1,arrow,'\u2193 '+text('card_layout_down'))];
        return beside
          ? h(DFL.Focusable,{key:fact.id,'data-field':'fact.'+fact.id,'flow-children':'row',style:{display:'flex',alignItems:'center',gap:4}},h('div',{style:{flex:'1 1 0',minWidth:0,paddingRight:16}},toggle),...arrows)
          : h('div',{key:fact.id,'data-field':'fact.'+fact.id},toggle,h(DFL.Focusable||'div',{'flow-children':'row',style:{display:'flex',gap:4}},...arrows));
      }),
      ...['place','objective','achievements','note','screenshot'].filter(k=>k!=='note'||hasNote||layout.sections.note===false).map(k=>h('div',{key:k,'data-field':'section.'+k},h(DFL.ToggleField,{label:text('card_layout_'+k),checked:layout.sections[k]!==false,disabled:busy,onChange:v=>change('section',k,v)}))),
      ...layout.custom_facts.map(f=>h(CustomCardFactEditor,{key:f.id,fact:f,busy,text,save:v=>change('edit',f.id,v),remove:()=>change('remove',f.id),increment:n=>change('increment',f.id,n)})),
      input(text('card_layout_label'),label,setLabel,40),input(text('card_layout_value'),value,setValue,60),
      button(text('card_layout_add'),async()=>{if(await change('add',null,{label:label.trim(),value})){if(current()){setLabel('');setValue('');}}},!label.trim()||layout.custom_facts.length>=8),
      button(text('quick_reset_fields'),()=>run(null,true))):null,
    error?h('div',{role:'alert'},error):null);
}
function CustomCardFactEditor({fact,busy,text,save,remove,increment}) {
  const [label,setLabel]=useState(fact.label),[value,setValue]=useState(fact.value);
  useEffect(()=>{setLabel(fact.label);setValue(fact.value);},[fact.label,fact.value]);
  const input=(key,v,set,maxLength)=>h(DFL.TextField||'input',{label:text(key),'aria-label':text(key),placeholder:text(key),value:v,maxLength,disabled:busy,onChange:e=>set(typeof e==='string'?e:e?.target?.value||'')});
  const button=(title,fn,disabled=false)=>rowButton(title,fn,busy||disabled);
  return h('div',null,input('card_layout_label',label,setLabel,40),input('card_layout_value',value,setValue,60),
    h(DFL.Focusable||'div',{'flow-children':'row',style:{display:'flex',gap:4,margin:'6px 0'}},button(text('card_layout_save'),()=>save({label,value}),!label.trim()),button(text('card_layout_remove'),remove)),
    /^-?\d+$/.test(fact.value)?h(DFL.Focusable||'div',{'flow-children':'row',style:{display:'flex',gap:4}},button('+1',()=>increment(1)),button('-1',()=>increment(-1))):null);
}

function TekkenWavuSettings({settings, update, text=t}) {
  const [draft,setDraft]=useState(settings.tekken_id||"");
  const [busy,setBusy]=useState(false);
  const [status,setStatus]=useState("");
  useEffect(()=>{setDraft(settings.tekken_id||"");setStatus("");},[settings.tekken_id,settings.tekken_wavu_enabled]);
  const valid=/^[A-Za-z0-9]{12}$/.test(draft.replace(/[- ]/g,""));
  const saved=valid&&draft.replace(/[- ]/g,"")===(settings.tekken_id||"");
  const run=async fn=>{setBusy(true);try{await fn();}catch{setStatus(text('tekken_wavu_unavailable'));}finally{setBusy(false);}};
  return h('div',{className:'gh-tekken-wavu',style:{padding:'12px 0'}},
    h('h3',null,text('tekken_wavu_title')),
    h(DFL.ToggleField,{label:text('tekken_wavu_enabled'),description:text('tekken_wavu_privacy'),checked:settings.tekken_wavu_enabled===true,
      disabled:busy,onChange:v=>run(()=>update('tekken_wavu_enabled',v))}),
    h(DFL.TextField||'input',{label:text('tekken_wavu_id'),'aria-label':text('tekken_wavu_id'),
      placeholder:'XXXX-XXXX-XXXX',value:draft,maxLength:24,autoComplete:'off',spellCheck:false,
      disabled:busy,onChange:e=>{setDraft(typeof e==='string'?e:e.target.value);setStatus('');}}),
    h(DFL.ButtonItem,{layout:'below',disabled:busy||(!valid&&draft.trim()!==''),onClick:()=>run(()=>update('tekken_id',draft.trim()))},t('resume_note_save')),
    h(DFL.ButtonItem,{layout:'below',disabled:busy||settings.tekken_wavu_enabled!==true||!saved,
      onClick:()=>run(async()=>{const result=await call('refresh_tekken_wavu');
        setStatus(text(result?.ok?(result?.stale?'tekken_wavu_stale':'tekken_wavu_source'):'tekken_wavu_unavailable'));
        if(viewing)sourceListeners.forEach(f=>f(viewing.appid));})},text('tekken_wavu_refresh')),
    status?h('p',{role:'status'},status):null);
}

function QamContent() {
  useLanguage();
  const cardGame = typeof useViewing === "function" ? useViewing() : (typeof viewing !== "undefined" ? viewing : null);
  const [st, setSt] = useState(null);
  const [s, setS] = useState(null);
  const [notice, showNotice] = useState("");
  const [noticeAt, setNoticeAt] = useState("main");
  const setNotice = (text, place = "main") => { setNoticeAt(place); showNotice(text); };   // beside the control that caused it
  const [dialog, setDialog] = useState(null);
  const [reportBusy, setReportBusy] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    call("get_status").then(x => { if (mounted.current) setSt(x); }).catch(() => {});
    call("get_settings").then(x => { if (mounted.current) setS(x); }).catch(() => {});
    return () => { mounted.current = false; };
  }, []);
  const upd = async (k, v) => {
    const ns = await call("set_setting", k, v);
    if (!mounted.current) return false;
    if (ns?.write_error) {
      const clean = { ...ns }; delete clean.write_error;
      setS(clean);
      setNotice(t("settings_save_error") || String(ns.write_error), ["preset", "bg_source", "disk_limit_gb", "youtube_consent", "recording_enabled", "live_bg"].includes(k) ? "media" : "look");
      if (k === "hide_launch_notice") applyLaunchNoticeSetting(!!clean.hide_launch_notice);
      if (k === "home_installed_first") applyHomeSetting(!!clean.home_installed_first);
      if (k === "brightness_bar") brightBarOn = clean.brightness_bar !== false;
      if (k === "pdb_button") pdbPrefs.pdb_button = clean.pdb_button !== false;
      if (k === "pdb_tiles") pdbPrefs.pdb_tiles = clean.pdb_tiles !== false;
      return false;
    }
    pluginSettings = ns || {}; setS(ns);
    settingsListeners.forEach(f => f(ns));
    setNotice("");
    if (ns.standalone) {
      if (k === "bg_source" && viewing) {
        const target = viewing, valid = () => mounted.current && viewing?.appid === target.appid;
        refreshMediaLatest(target.appid, target.name || "", null, valid).then(r => { if (valid() && r?.ok) sourceListeners.forEach(f => f(target.appid)); }).catch(() => {});
      }
    }
    if (k === "hide_launch_notice") applyLaunchNoticeSetting(!!ns.hide_launch_notice);
    if (k === "home_installed_first") applyHomeSetting(!!ns.home_installed_first);
    if (k === "brightness_bar") brightBarOn = ns.brightness_bar !== false;
    if (k === "pdb_button") pdbPrefs.pdb_button = ns.pdb_button !== false;
    if (k === "pdb_tiles") pdbPrefs.pdb_tiles = ns.pdb_tiles !== false;
    if (k === "hub_music" && ns.hub_music) applyHubMusic();
    if (["home_live", "home_music", "music_provider", "preset", "bg_source", "sfw_mode", "sfw_hidden_appids"].includes(k)) { applyHomeLiveSetting(true); homeLiveRefresh(); }
    return true;
  };
  const opts = [{ data: "ac", label: t("charging") }, { data: "always", label: t("always") }, { data: "off", label: t("off") }];
  const presets = ["light", "balanced", "maximum"].map(x => ({ data: x, label: t(`preset_${x}`) }));
  const sources = ["steam", "youtube", "recording"].map(x => ({ data: x, label: t(`source_${x}`) }));
  const limits = [1, 2, 4, 8].map(x => ({ data: x, label: withUnit(x, "gigabyte") }));
  const musicProviders = ["auto", "theme", "continue"].map(x => ({ data: x, label: t(`music_${x}`) }));
  const youtubeConsent = async v => {
    if (v) { const r = await call("install_ytdlp", true, true).catch(() => null); if (!mounted.current) return; setNotice(r?.ok ? "" : t(r?.deferred ? "media_deferred" : "media_setup_failed"), "media");
      const ns = await call("get_settings"); if (!mounted.current) return; pluginSettings = ns || {}; setS(ns); settingsListeners.forEach(f => f(ns)); }
    else await upd("youtube_consent", false);
  };
  const clearCache = async () => {
    try {
      const result = await call("clear_media_cache");
      if (!mounted.current) return;
      setNotice(t(result?.ok ? "clear_cache_done" : result?.deferred === "busy" ? "clear_cache_busy" : "clear_cache_failed"), "media");
      if (!result?.ok) return;
      homeLiveRefresh(); sourceListeners.forEach(f => viewing && f(viewing.appid));
      const status = await call("get_status");
      if (mounted.current) setSt(status);
    } catch { if (mounted.current) setNotice(t("clear_cache_failed"), "media"); }
  };
  const collectReport = async () => {
    setReportBusy(true);
    try {
      const result = await call("preview_tester_report");
      if (!result?.ok) throw Error(result?.error || "unavailable");
      setDialog({ title: t("report_title"), description: t("report_privacy"), preview: result.preview,
        accept: async () => { setReportBusy(true); try {
          const saved = await call("save_tester_report", result.token);
          setNotice(saved?.ok ? t("report_saved", saved.folder, saved.filename) : t("report_failed", saved?.error || "unavailable"), "help");
        } catch (e) { setNotice(t("report_failed", String(e)), "help"); } finally { setReportBusy(false); setDialog(null); } } });
    } catch (e) { setNotice(t("report_failed", String(e)), "help"); } finally { setReportBusy(false); }
  };
  const askYoutube = value => value ? setDialog({ title: t("consent_title"), description: t("consent_youtube"),
    accept: async () => { setDialog(null); await youtubeConsent(true); } }) : youtubeConsent(false);
  if (s?.standalone && dialog) return h(ReviewDialog, { ...dialog, busy: reportBusy, cancel: () => setDialog(null) });
  const row = (content, props) => content ? h(DFL.PanelSectionRow, props || null, content) : null;
  const toggle = (key, label, checked, extra) => row(h(DFL.ToggleField, { label: t(label), checked, onChange: v => upd(key, v), ...extra }));
  const message = place => notice && noticeAt === place ? row(h("div", { role: "status", style: { fontSize: "12px", lineHeight: "1.4" } }, notice)) : null;
  const alone = !!s?.standalone, music = alone && IS_LINUX;
  const provider = s ? h(DFL.DropdownItem, { label: t("music_provider"), rgOptions: musicProviders,
    selectedOption: s.music_provider || (alone ? "auto" : "continue"), onChange: o => upd("music_provider", o.data) }) : null;
  return h(React.Fragment, null, h(NowPlaying), h(GameBgPicker), h(NoteEditor),
    h(DFL.PanelSection, null,
      h(PanelFold, { title: t("quick_saved_scope") },
        h(CardLayoutEditor, { key: cardGame?.appid || 0, appid: cardGame?.appid, name: cardGame?.name, settings: s || {}, update: upd, heading: false })),
      cardGame?.appid ? h(NonSteamAndCommunityControls, { key: "ns-" + cardGame.appid, appid: cardGame.appid, name: cardGame.name }) : null),
    s && Number(viewing?.appid) === 1778820 ? h(DFL.PanelSection, { title: t("tekken_wavu_title") }, row(h(TekkenWavuSettings, { settings: s, update: upd }))) : null,
    h(DFL.PanelSection, null,
      h(UpdateRow),
      message("main"),
      row(h("div", { style: { fontSize: "13px", lineHeight: "1.5", color: "#b8c2cc", whiteSpace: "pre-line" } },
        st ? (st.standalone ? t(st.save_games == null ? "standalone_status_unknown" : "standalone_status_partial", st.save_games ?? 0, st.cached_backgrounds || 0)
          : t("hub_status", st.hub_cards) + (st.synced_at ? t("synced", dateRu(st.synced_at), ago(st.synced_at)) : t("not_synced")) +
            t("reader_status", st.deck_readers.length, st.hltb_cached)) : "…"))),
    h(DFL.PanelSection, { title: t("group_look") },
      row(h(StartupMovieToggle)),
      s ? h(React.Fragment, null,
        toggle("hide_launch_notice", "hide_launch_notice", !!s.hide_launch_notice),
        IS_LINUX ? toggle("brightness_bar", "brightness", s.brightness_bar !== false,
          { description: t(otherBrightnessBar() ? "brightness_other" : "brightness_desc"), disabled: otherBrightnessBar() }) : null,
        alone ? null : toggle("home_live", "home_live", s.home_live !== false, { description: t("home_live_desc") }),
        alone ? null : toggle("home_music", "home_music", s.home_music !== false, { description: t("home_music_desc") }),
        toggle("library_tabs", "library_tabs", s.library_tabs === true,
          { description: t(otherTabMaster() ? "library_tabs_conflict" : "library_tabs_desc"), disabled: otherTabMaster() }),
        toggle("home_installed_first", "installed_first", !!s.home_installed_first),
        toggle("sfw_mode", "sfw_mode", s.sfw_mode === true),
        toggle("universal_steam_facts", "universal_facts_toggle", s.universal_steam_facts !== false, { description: t("universal_facts_desc") }),
        row(h(CommunityCatalogControls, { settings: s, update: upd })),
        IS_LINUX ? toggle("pdb_button", "pdb_page", s.pdb_button !== false, { description: t("pdb_page_desc") }) : null,
        IS_LINUX ? toggle("pdb_tiles", "pdb_tiles", s.pdb_tiles !== false, { description: t("pdb_tiles_desc") }) : null) : null,
      message("look")),
    s ? h(DFL.PanelSection, { title: t("group_backgrounds") }, alone ? h(React.Fragment, null,
      row(h(DFL.DropdownItem, { label: t("preset"), description: t("preset_desc"), rgOptions: presets, selectedOption: s.preset || "light", onChange: o => upd("preset", o.data) })),
      row(h(DFL.DropdownItem, { label: t("bg_source"), rgOptions: sources, selectedOption: s.bg_source || "steam", onChange: o => upd("bg_source", o.data) })),
      row(h(DFL.DropdownItem, { label: t("disk_limit"), rgOptions: limits, selectedOption: Number(s.disk_limit_gb || 2), onChange: o => upd("disk_limit_gb", Number(o.data)) })),
      row(h(DFL.ToggleField, { label: t("youtube_optin"), description: t("youtube_desc"), checked: !!s.youtube_consent, onChange: askYoutube })),
      toggle("recording_enabled", "recording_optin", !!s.recording_enabled, { description: t("recording_desc") }),
      row(h(DFL.ButtonItem, { layout: "below", onClick: clearCache }, t("clear_cache"))),
      message("media"))
      : row(h(DFL.DropdownItem, { label: t("live_policy"), description: t("live_policy_desc"), rgOptions: opts, selectedOption: s.live_bg, onChange: o => upd("live_bg", o.data) }))) : null,
    music ? h(DeckMusicSection, { provider }) : s ? h(DFL.PanelSection, { title: t("music_provider") }, row(provider),
      alone ? null : toggle("hub_music", "hub_music", !!s.hub_music, { description: t("hub_music_desc") })) : null,
    s ? h(DFL.PanelSection, { title: t("trophy_alerts_title") }, row(h(TrophySettingsControls, { settings: s, update: upd }))) : null,
    h(DFL.PanelSection, { title: t("group_help") },
      s ? h(ProfileSyncControls) : null,
      h(CollectSaveBundle),
      alone ? row(h(DFL.ButtonItem, { layout: "below", onClick: collectReport, disabled: reportBusy, description: t("report_description") },
        t(reportBusy ? "report_busy" : "report_collect"))) : null,
      message("help")));
}

function HubIcon() {
  return h("svg", { viewBox: "0 0 24 24", width: "1em", height: "1em", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round" },
    h("path", { d: "M3 7l9-4 9 4-9 4-9-4z" }), h("path", { d: "M3 12l9 4 9-4" }), h("path", { d: "M3 17l9 4 9-4" }));
}

let unpatchHome = null;
function applyHomeSetting(on) {
  if (on && !unpatchHome) {
    unpatchHome = patchHome();
  } else if (!on && unpatchHome) { unpatchHome(); unpatchHome = null; }
}

// ───────────── battery of the controller in per cent in Steam's header ─────────────
// Steam draws only a bar next to the controller (a component with batteryLevel 0..1). The system battery of the Deck is the same component and is
// left alone: Steam gives the controller a batteryCriticalThreshold of 0.1, and ControllerStore has a wireless controller with the same charge.
function padBatteryInfo(level) {
  const pads = (window.ControllerStore?.m_controllerList || []).filter(c => c && c.eControllerType !== 4 && (c.bBluetooth || c.bWireless));
  const pct = Math.round(level * 100);
  return pads.find(c => Math.abs((c.ucBatteryLevel ?? -100) - pct) <= 1) || null;
}
function patchPadBattery() {
  return keepJsxLayer("padbat", function (fn, type, props, key) {
    if (typeof type === "function" && props && typeof props.batteryLevel === "number" && "acState" in props
        && props.batteryCriticalThreshold === 0.1) {
      try {
        const pad = padBatteryInfo(props.batteryLevel);
        if (pad) {
          const pct = Math.round(props.batteryLevel * 100);
          // the block of the icon is narrow and fixed (the battery is absolute inside): the number stands to its right, and the block grows by its
          // width so that it does not cover the next icon
          return h(React.Fragment, { key }, fn.call(null, type, props),
            h("span", { className: "gh-padpct", style: { position: "absolute", left: "100%", top: "50%", transform: "translateY(-50%)",
              marginLeft: "4px", font: "600 14px/1 \"Motiva Sans\",Arial,sans-serif", whiteSpace: "nowrap",
              color: props.batteryLevel <= 0.1 ? "#E01D79" : "inherit" } }, pct + "%"),
            h("style", null, "div:has(> .gh-padpct){margin-right:38px}"));
        }
      } catch (e) {}
    }
  });
}

// ───────────── Steam's startup movie on/off ─────────────
// Steam has no switch of its own, only a choice of movies. "Off" is a local movie of 0.2 s of black (the backend puts assets/gh_no_startup.webm into
// config/uioverrides/movies); the earlier choice is remembered in our settings and comes back with "On". The setting is Steam's own, so it also works
// when the Deck starts.
const NO_MOVIE = "/uioverrides/movies/gh_no_startup.webm";
let __ghSettingsApi = null;
// Vite-based Steam (12.2026) has no module registry and does not export its settings store. The same client settings
// message is available from SteamClient; only the three startup-movie fields are read and written.
const MOVIE_FIELDS = { 16000: ["startup_movie_id", "id"], 16001: ["startup_movie_local_path", "text"], 16002: ["startup_movie_shuffle", "flag"] };
function readMovieSettings(data, out) {
  const bytes = new Uint8Array(data.buffer || data, data.byteOffset || 0, data.byteLength);
  let at = 0;
  const varint = () => {
    let value = 0n, shift = 0n, byte;
    do {
      if (at >= bytes.length || shift > 63n) throw new Error("settings message");
      byte = bytes[at++]; value |= BigInt(byte & 127) << shift; shift += 7n;
    } while (byte & 128);
    return value;
  };
  while (at < bytes.length) {
    const tag = Number(varint()), wire = tag & 7, field = MOVIE_FIELDS[tag >>> 3];
    if (wire === 0) {
      const value = varint();
      if (field?.[1] === "id") out[field[0]] = String(value);
      else if (field?.[1] === "flag") out[field[0]] = value !== 0n;
    } else if (wire === 2) {
      const size = Number(varint());
      if (at + size > bytes.length) throw new Error("settings message");
      if (field?.[1] === "text") out[field[0]] = new TextDecoder().decode(bytes.subarray(at, at + size));
      at += size;
    } else if (wire === 1) at += 8;
    else if (wire === 5) at += 4;
    else throw new Error("settings message");
  }
  return out;
}
function writeMovieSetting(name, value) {
  const [id, [, kind]] = Object.entries(MOVIE_FIELDS).find(([, field]) => field[0] === name);
  const bytes = [], varint = n => { n = BigInt(n); do { const low = Number(n & 127n); n >>= 7n; bytes.push(n ? low | 128 : low); } while (n); };
  varint(Number(id) * 8 + (kind === "text" ? 2 : 0));
  if (kind === "text") { const text = new TextEncoder().encode(String(value)); varint(text.length); bytes.push(...text); }
  else varint(kind === "flag" ? (value ? 1 : 0) : value || 0);
  return btoa(String.fromCharCode(...bytes));
}
function clientSettingsApi() {
  const settings = window.SteamClient?.Settings;
  if (!settings?.RegisterForSettingsArrayChanges || !settings.SetSetting) return null;
  const store = { m_ClientSettings: null };
  const listener = settings.RegisterForSettingsArrayChanges(data => {
    try { store.m_ClientSettings = readMovieSettings(data, { ...store.m_ClientSettings }); } catch (e) { log("client settings", e); }
  });
  return { store, stop: () => listener?.unregister?.(), set: async (name, value) => {
    // Without the current choice there is nothing to restore later, so do not overwrite it.
    if (!store.m_ClientSettings) throw new Error("Steam settings are not loaded yet");
    await settings.SetSetting(writeMovieSetting(name, value));
    store.m_ClientSettings = { ...store.m_ClientSettings, [name]: value };
  } };
}
function steamSettingsApi() {
  if (__ghSettingsApi) return __ghSettingsApi;
  if (!window.webpackChunksteamui) return __ghSettingsApi = clientSettingsApi();
  let req;
  window.webpackChunksteamui.push([[Symbol("gh-settings")], {}, r => { req = r; }]);
  let set = null, store = null;
  for (const id of Object.keys(req.m)) {
    let m; try { m = req(id); } catch (e) { continue; }
    if (!m || typeof m !== "object") continue;
    for (const k of Object.keys(m)) {
      let v; try { v = m[k]; } catch (e) { continue; }
      if (!set && typeof v === "function" && v.length === 2) {
        const src = Function.prototype.toString.call(v);
        if (src.includes("SteamClient.Settings.SetSetting(") && src.includes("serializeBinaryToWriter")) set = v;
      }
      if (!store && v && typeof v === "object" && typeof v.GetClientSetting === "function" && "m_ClientSettings" in v) store = v;
    }
    if (set && store) break;
  }
  if (set && store) __ghSettingsApi = { set, store };
  return __ghSettingsApi;
}
function startupMovieOn() {
  const api = steamSettingsApi();
  return !api || api.store.m_ClientSettings?.startup_movie_local_path !== NO_MOVIE;
}
async function setStartupMovie(on) {
  const api = steamSettingsApi();
  if (!api) throw new Error("Steam settings API was not found");
  const cs = api.store.m_ClientSettings;
  if (!cs) throw new Error("Steam settings are not loaded yet");
  const failed = () => new Error(t("settings_save_error"));
  const valid = s => s && typeof s === "object" && !("write_error" in s) && !s.error && typeof s.startup_movie_prev?.id === "string" &&
    typeof s.startup_movie_prev.path === "string" && typeof s.startup_movie_prev.shuffle === "boolean";
  if (!on) {
    if (cs.startup_movie_local_path === NO_MOVIE) return startupMovieOn();
    if (cs.startup_movie_local_path !== NO_MOVIE) {
      const prev = { id: String(cs.startup_movie_id ?? "0"), path: cs.startup_movie_local_path || "", shuffle: !!cs.startup_movie_shuffle };
      const matches = s => valid(s) && Object.keys(prev).every(k => s.startup_movie_prev[k] === prev[k]);
      const saved = await call("set_setting", "startup_movie_prev", prev);
      if (!matches(saved) || !matches(await call("get_settings"))) throw failed();
    }
    if (await call("ensure_blank_movie") !== true) throw failed();
    await api.set("startup_movie_shuffle", false);
    await api.set("startup_movie_id", "0");
    await api.set("startup_movie_local_path", NO_MOVIE);
  } else if (cs.startup_movie_local_path === NO_MOVIE) {
    const saved = await call("get_settings");
    if (!valid(saved)) throw failed();
    const prev = saved.startup_movie_prev;
    await api.set("startup_movie_id", prev.id || "0");
    await api.set("startup_movie_local_path", prev.path || "");
    await api.set("startup_movie_shuffle", !!prev.shuffle);
  }
  return startupMovieOn();
}
function StartupMovieToggle() {
  useLanguage();
  const [on, setOn] = useState(startupMovieOn());
  const [error, setError] = useState("");
  return h(DFL.ToggleField, { label: t("startup_movie"), description: error || t("startup_movie_desc"),
    checked: on, onChange: v => { setError(""); return setStartupMovie(v).then(setOn).catch(e => {
      log("startup movie", e); setError(t("settings_save_error"));
    }); } });
}

// ───────────── launch screen without the controller layout and the resolution ─────────────
// When a game starts, Steam draws the controller, the name of the layout and the maximum resolution over the page, on top of our panel. Only these
// two blocks are hidden: the logo, the status and the button that skips shader processing stay. The classes come from Steam's own style module.
function launchNoticeCss() {
  // Vite-based Steam keeps no readable class names; the overlay is the only node that sets this variable. Its direct child
  // without focus is the layout preview, and the resolution notice is the middle one of three rows above the status.
  if (!window.webpackChunksteamui) return `div[style*="--controls-overview-height"]>div:nth-child(2):not(.Focusable):not(.Panel),
div[style*="--controls-overview-height"]>:is(.Focusable,.Panel)>div:nth-child(2):not(:last-child){display:none!important}`;
  try {
    let req;
    window.webpackChunksteamui.push([[Symbol("gh-launch")], {}, r => { req = r; }]);
    for (const id of Object.keys(req.m)) {
      let m; try { m = req(id); } catch (e) { continue; }
      const c = m?.default && typeof m.default === "object" ? m.default : m;
      if (c && typeof c.ControlOverviewContainer === "string" && typeof c.GameResolution === "string" && c.ControllerInterstitialAnimationContainer)
        return `.${c.ControlOverviewContainer},.${c.GameResolution}{display:none!important}`;
    }
  } catch (e) { log("launch notice", e); }
  return "";
}
function ensureLaunchNoticeHidden() {
  const css = launchNoticeCss();
  if (!css) return () => {};
  const owned = new Set();
  const put = () => {
    try {
      const d = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.document;
      if (!d?.head || uiBusy(d) || d.getElementById("gh-launch-notice")) return;
      const st = d.createElement("style"); st.id = "gh-launch-notice"; st.textContent = css; d.head.appendChild(st);
      owned.add(st);
    } catch (e) {}
  };
  const stop = activeInterval(put, 3000);
  return () => {
    stop();
    for (const style of owned) style.remove(); owned.clear();
  };
}

let unLaunchNotice = null;
function applyLaunchNoticeSetting(on) {
  if (on && !unLaunchNotice) unLaunchNotice = ensureLaunchNoticeHidden();
  else if (!on && unLaunchNotice) { unLaunchNotice(); unLaunchNotice = null; }
}

var index = DFL.definePlugin(() => {
  let mounted = true;
  try { steamSettingsApi(); } catch (e) { log("steam settings", e); }   // the first message arrives a moment later
  const appPatch = patchAppPage();
  const unpatchPadBat = patchPadBattery();
  const unpatchButtons = patchAppButtons();
  const unpatchLibTab = patchLibraryDefaultTab();
  const unpatchPdb = patchLibraryPdb();
  const stopTrophyPoller = startTrophyToastPoller();
  let unBright = () => {};
  call("get_aliases").then(m => { if (mounted) aliasMap = m || {}; }).catch(() => {});
  // names out of the games follow Steam's language (ddsaves: without a line in it English, then Russian)
  languageReady.catch(e => log("language", e));
  call("get_settings").then(s => {
    if (!mounted) return;
    pluginSettings = s || {}; lastMediaContext = undefined;
    applyLaunchNoticeSetting(s?.hide_launch_notice ?? !s?.standalone);
    pdbPrefs = { pdb_button: s?.pdb_button !== false, pdb_tiles: s?.pdb_tiles !== false };
    unBright = installBrightnessBar(s?.brightness_bar);
    applyHomeSetting(s?.home_installed_first ?? !s?.standalone);
    applyHomeLiveSetting(true);
    if (!unpatchMediaResume) unpatchMediaResume = patchMediaResume();
    if (s?.hub_music !== false) applyHubMusic().then(n => n && log(`hub themes enabled: ${n}`));
  }).catch(e => log("settings", e));
  return {
    title: h("div", { className: DFL.staticClasses?.Title }, "Continue?"),
    content: h(QamContent),
    icon: h(HubIcon),
    onDismount() {
      mounted = false;
      routerHook.removePatch("/library/app/:appid", appPatch);
      unpatchLibTab();
      unpatchPdb();
      stopTrophyPoller();
      unBright();
      unpatchButtons();
      unpatchPadBat();
      applyLaunchNoticeSetting(false);
      if (unpatchHome) { unpatchHome(); unpatchHome = null; }
      if (unpatchHomeLive) { unpatchHomeLive(); unpatchHomeLive = null; }
      if (unpatchMediaResume) { unpatchMediaResume(); unpatchMediaResume = null; }
      __ghSettingsApi?.stop?.(); __ghSettingsApi = null;
    },
  };
});

export { index as default };
