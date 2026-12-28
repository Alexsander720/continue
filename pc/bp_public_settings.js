// One native Steam entry for Continue?; global defaults and explicit game overrides.
const PC_SETTINGS_TEXT = {
  en: {
    intro:'Your library, ready to continue.', intro_detail:'The place and the objective come from your saves on this PC. The background is prepared when you open a game.',
    start:'Start here', library:'Library', card:'Game card', backgrounds:'Backgrounds', music:'Music', appearance:'Appearance', connections:'Connections',
    settings:'Settings', defaults:'All games', this_game:'This game', inherit:'Use global settings', reset:'Reset this section', back:'Close',
    card_detail:'Choose what appears on the card. Changes here never alter your saves.', game_detail:'Only this game changes. The rest follows the settings for all games.',
    story:'Where you left off', description:'Game description', facts:'Save details', characters:'Characters and survival', achievements:'Achievement count', latest_achievement:'Latest achievement', playtime:'Playtime and completion estimates',
    individual:'Details in this save', no_facts:'There is no save data for this game yet.', 
    live:'Live backgrounds', live_detail:'Muted video behind the game card. A still image stays visible while a video prepares or when no suitable video is available.',
    quality:'Video quality limit', quality_detail:'The upper limit. Steam usually has trailers up to 1080p, 4K is rare. Smaller videos are not stretched.',
    cache:'Media storage limit', cache_detail:'One limit for downloaded backgrounds and music. When it is reached, the oldest ones are removed. Games and saves are not touched.',
    fallback:'Find missing backgrounds on YouTube', fallback_detail:'Only for games you open, and only when Steam has no trailer.',
    consent_video:'Allow Continue? to look for background videos on YouTube and download them for the games I open. They count towards the storage limit.',
    consent_music:'Allow Continue? to look for theme music on YouTube and download it for the games I open. It counts towards the storage limit. No YouTube account is needed.',
    enable_music:'Enable automatic music', music_detail:'Set it up once for the whole library. A theme is picked when you open a game; the music button is only for choosing another track.',
    music_card:'On game pages', music_home:'On Home', volume:'Volume', choose_track:'Choose a track for this game', music_off:'Automatic music is off', music_ready:'Automatic music is enabled',
    music_preparing:'Preparing music…', music_missing:'No suitable track is available yet', refresh:'Try again', consent_title:'Optional download', allow:'Allow and enable', cancel:'Cancel', preparing:'Preparing…',
    ready:'Ready', waiting:'Waiting for download', unavailable:'No suitable video found', disabled:'Disabled in settings', paused:'Downloads pause while a game runs or on battery', error:'Could not finish. Try again.',
    clear:'Clear downloaded media', clear_detail:'Removes only the downloaded backgrounds and music. They come back when you open a game.',
    mode:'Background for this game', automatic:'Automatic', still:'Still image', native:'Steam artwork',
    tabs:'Continue? library tabs', tabs_detail:'Adds an Installed tab to the library. Leave this off if another plugin manages your tabs.',
    installed:'Show installed games first on Home', rounded:'Rounded Steam controls', glyphs:'Controller symbols', custom:'Continue? style', steam:'Steam default', pads:'Controller support icons',
    advanced:'More appearance options', advanced_detail:'Optional CSS Loader themes and detailed visual tweaks.', movie:'Steam startup video',
    artwork:'Custom covers and logos', artwork_detail:'Optional SteamGridDB connection. Create an account, open its API page, generate your personal key, then paste it in the artwork picker. The key stays on this PC.',
    api_page:'Open SteamGridDB API page', art_picker:'Set up artwork', key_ready:'Your SteamGridDB key is saved', key_missing:'No SteamGridDB key is set',
    core_ready:'Game cards work without an account', setup_optional:'Optional: enable music', art_optional:'Optional: change artwork', 
    info:'Settings apply immediately. B / Esc closes this window.', on:'On', off:'Off', home_video:'Live background on Home', home_video_detail:'Uses the prepared background of the selected game.',
    storage:'Downloaded', request:'Prepare this game now', no_manual:'Music is picked automatically. Search for a track yourself only if you want another one.'
  },
  ru: {
    intro:'Твоя библиотека. Можно продолжать.', intro_detail:'Место и цель берутся из твоих сохранений на этом ПК. Фон готовится, когда открываешь игру.',
    start:'Начало', library:'Библиотека', card:'Карточка игры', backgrounds:'Фоны', music:'Музыка', appearance:'Оформление', connections:'Подключения',
    settings:'Настройки', defaults:'Все игры', this_game:'Эта игра', inherit:'Как в общих настройках', reset:'Сбросить этот раздел', back:'Закрыть',
    card_detail:'Выбери, что показывать на карточке. Сохранения игры от этого не меняются.', game_detail:'Меняется только эта игра. Остальное берётся из общих настроек.',
    story:'Где вы остановились', description:'Описание игры', facts:'Данные сохранения', characters:'Персонажи и кто жив', achievements:'Количество достижений', latest_achievement:'Последнее достижение', playtime:'Наиграно и время прохождения',
    individual:'Детали этого сохранения', no_facts:'Для этой игры пока нет данных из сохранения.', 
    live:'Живые фоны', live_detail:'Видео без звука за карточкой игры. Пока оно готовится или подходящего ролика нет, остаётся обычная картинка.',
    quality:'Максимальное качество видео', quality_detail:'Верхняя граница. В Steam трейлеры обычно до 1080p, 4K бывает редко. Маленькое видео не растягивается.',
    cache:'Место для фонов и музыки', cache_detail:'Один предел для скачанных фонов и музыки. Когда место кончается, удаляются самые старые. Игры и сохранения не затрагиваются.',
    fallback:'Искать недостающие фоны на YouTube', fallback_detail:'Только для игр, которые ты открываешь, и только если в Steam нет трейлера.',
    consent_video:'Разрешаю Continue? искать на YouTube и скачивать фоновые видео для игр, которые я открываю. Они займут место в пределах заданного лимита.',
    consent_music:'Разрешаю Continue? искать на YouTube и скачивать музыку для игр, которые я открываю. Она займёт место в пределах заданного лимита. Аккаунт YouTube не нужен.',
    enable_music:'Включить автоматическую музыку', music_detail:'Настраивается один раз для всей библиотеки. Тема подбирается, когда открываешь игру. Кнопка музыки нужна, только если захочешь другой трек.',
    music_card:'На страницах игр', music_home:'На главной', volume:'Громкость', choose_track:'Выбрать трек для этой игры', music_off:'Автоматическая музыка выключена', music_ready:'Автоматическая музыка включена',
    music_preparing:'Готовим музыку…', music_missing:'Подходящий трек пока не найден', refresh:'Попробовать ещё раз', consent_title:'Загрузка по желанию', allow:'Разрешить и включить', cancel:'Отмена', preparing:'Готовим…',
    ready:'Готово', waiting:'Ожидает загрузки', unavailable:'Подходящее видео не найдено', disabled:'Выключено в настройках', paused:'Загрузки на паузе во время игры или при работе от батареи', error:'Не получилось завершить. Попробуй ещё раз.',
    clear:'Очистить загруженные фоны и музыку', clear_detail:'Удаляет только загруженные фоны и музыку. Когда откроешь игру, они загрузятся снова.',
    mode:'Фон для этой игры', automatic:'Автоматически', still:'Обычная картинка', native:'Обложка Steam',
    tabs:'Вкладки Continue? в библиотеке', tabs_detail:'Добавляет в библиотеку вкладку «Установлено». Не включай, если вкладками управляет другой плагин.',
    installed:'Установленные игры первыми на главной', rounded:'Скруглённые элементы Steam', glyphs:'Символы контроллера', custom:'Стиль Continue?', steam:'Стандарт Steam', pads:'Значки поддержки контроллера',
    advanced:'Больше настроек оформления', advanced_detail:'Дополнительные темы CSS Loader и подробные визуальные настройки.', movie:'Видеозаставка Steam',
    artwork:'Свои обложки и логотипы', artwork_detail:'Необязательное подключение SteamGridDB. Создай аккаунт, открой страницу API, сгенерируй личный ключ и вставь его в окно картинок. Ключ хранится на этом ПК.',
    api_page:'Открыть страницу API SteamGridDB', art_picker:'Настроить картинки', key_ready:'Твой ключ SteamGridDB сохранён', key_missing:'Ключ SteamGridDB ещё не задан',
    core_ready:'Карточки работают без аккаунта', setup_optional:'По желанию: включи музыку', art_optional:'По желанию: замени картинки', 
    info:'Изменения применяются сразу. B / Esc закрывает окно.', on:'Вкл', off:'Выкл', home_video:'Живой фон на главной', home_video_detail:'Использует готовый фон выбранной игры.',
    storage:'Загружено', request:'Подготовить эту игру сейчас', no_manual:'Музыка подбирается сама. Искать трек вручную нужно, только если хочется другой.'
  },
  uk: {
    intro:'Твоя бібліотека. Можна продовжувати.', intro_detail:'Місце й ціль беруться з твоїх збережень на цьому ПК. Тло готується, коли відкриваєш гру.',
    start:'Початок', library:'Бібліотека', card:'Картка гри', backgrounds:'Тло', music:'Музика', appearance:'Оформлення', connections:'Підключення',
    settings:'Налаштування', defaults:'Усі ігри', this_game:'Ця гра', inherit:'Як у загальних налаштуваннях', reset:'Скинути цей розділ', back:'Закрити',
    card_detail:'Обери, що показувати на картці. Збереження гри від цього не змінюються.', game_detail:'Змінюється лише ця гра. Решта береться із загальних налаштувань.',
    story:'Де ви зупинилися', description:'Опис гри', facts:'Дані збереження', characters:'Персонажі та хто живий', achievements:'Кількість досягнень', latest_achievement:'Останнє досягнення', playtime:'Зіграно та час проходження',
    individual:'Деталі цього збереження', no_facts:'Для цієї гри поки немає даних зі збереження.', 
    live:'Живе тло', live_detail:'Відео без звуку за карткою гри. Поки воно готується або відповідного ролика немає, залишається звичайне зображення.',
    quality:'Максимальна якість відео', quality_detail:'Верхня межа. У Steam трейлери зазвичай до 1080p, 4K буває рідко. Мале відео не розтягується.',
    cache:'Місце для тла та музики', cache_detail:'Одна межа для завантажених фонів і музики. Коли місце закінчується, видаляються найстаріші. Ігри та збереження не зачіпаються.',
    fallback:'Шукати відсутнє тло на YouTube', fallback_detail:'Лише для ігор, які ти відкриваєш, і лише якщо у Steam немає трейлера.',
    consent_video:'Дозволяю Continue? шукати на YouTube та завантажувати фонові відео для ігор, які я відкриваю. Вони займуть місце в межах заданого ліміту.',
    consent_music:'Дозволяю Continue? шукати на YouTube та завантажувати музику для ігор, які я відкриваю. Вона займе місце в межах заданого ліміту. Обліковий запис YouTube не потрібен.',
    enable_music:'Увімкнути автоматичну музику', music_detail:'Налаштовується один раз для всієї бібліотеки. Тема підбирається, коли відкриваєш гру. Кнопка музики потрібна, лише якщо захочеш інший трек.',
    music_card:'На сторінках ігор', music_home:'На головній', volume:'Гучність', choose_track:'Обрати трек для цієї гри', music_off:'Автоматична музика вимкнена', music_ready:'Автоматична музика ввімкнена',
    music_preparing:'Готуємо музику…', music_missing:'Відповідний трек поки не знайдено', refresh:'Спробувати знову', consent_title:'Завантаження за бажанням', allow:'Дозволити й увімкнути', cancel:'Скасувати', preparing:'Готуємо…',
    ready:'Готово', waiting:'Очікує завантаження', unavailable:'Відповідне відео не знайдено', disabled:'Вимкнено в налаштуваннях', paused:'Завантаження призупинено під час гри або роботи від батареї', error:'Не вдалося завершити. Спробуй знову.',
    clear:'Очистити завантажене тло та музику', clear_detail:'Видаляє лише завантажене тло й музику. Коли відкриєш гру, вони завантажаться знову.',
    mode:'Тло цієї гри', automatic:'Автоматично', still:'Звичайне зображення', native:'Обкладинка Steam',
    tabs:'Вкладки Continue? у бібліотеці', tabs_detail:'Додає в бібліотеку вкладку «Встановлено». Не вмикай, якщо вкладками керує інший плагін.',
    installed:'Встановлені ігри першими на головній', rounded:'Заокруглені елементи Steam', glyphs:'Символи контролера', custom:'Стиль Continue?', steam:'Стандарт Steam', pads:'Значки підтримки контролера',
    advanced:'Більше налаштувань оформлення', advanced_detail:'Додаткові теми CSS Loader та докладні візуальні налаштування.', movie:'Відеозаставка Steam',
    artwork:'Власні обкладинки й логотипи', artwork_detail:'Необов’язкове підключення SteamGridDB. Створи обліковий запис, відкрий сторінку API, згенеруй особистий ключ і встав його у вікно зображень. Ключ зберігається на цьому ПК.',
    api_page:'Відкрити сторінку API SteamGridDB', art_picker:'Налаштувати зображення', key_ready:'Твій ключ SteamGridDB збережено', key_missing:'Ключ SteamGridDB ще не задано',
    core_ready:'Картки працюють без облікового запису', setup_optional:'За бажанням: увімкни музику', art_optional:'За бажанням: заміни зображення', 
    info:'Зміни застосовуються одразу. B / Esc закриває вікно.', on:'Увімк.', off:'Вимк.', home_video:'Живе тло на головній', home_video_detail:'Використовує готове тло обраної гри.',
    storage:'Завантажено', request:'Підготувати цю гру зараз', no_manual:'Музика підбирається сама. Шукати трек вручну потрібно, лише якщо хочеться інший.'
  }
};
for (const [code,labels] of Object.entries({en:['Update music downloader','Restore previous downloader','Previous downloader kept; update failed. Try again later.'],ru:['Обновить загрузчик музыки','Вернуть прежний загрузчик','Обновление не удалось; сохранён прежний загрузчик. Повтори позже.'],uk:['Оновити завантажувач музики','Повернути попередній завантажувач','Оновлення не вдалося; збережено попередній завантажувач. Повтори пізніше.']})) Object.assign(PC_SETTINGS_TEXT[code],{loader_update:labels[0],loader_rollback:labels[1],loader_old:labels[2]});
Object.assign(PC_SETTINGS_TEXT.en,{"youtube_blocked": "YouTube refused the request for now. Try again later.", "theme_no_candidate": "No theme found. Try again later.", "theme_title_filtered": "Nothing found that matches this game. Try again later.", "theme_timeout": "Preparing the theme took too long. Try again.", "theme_encode_failed": "Could not process the audio. Try again or update the downloader.", "theme_format_unavailable": "No suitable audio format. Try again later or update the downloader.", "theme_network_error": "Could not connect to the music source. Check the internet and try again.", "theme_download_failed": "The theme could not be downloaded. Try again later.", "theme_file_busy": "The audio file is in use. Close the other player and try again.", "sfw_hidden": "Hidden: this game is for adults. You can change that in the Continue? settings."});
Object.assign(PC_SETTINGS_TEXT.ru,{"youtube_blocked": "YouTube пока отклонил запрос. Попробуй позже.", "theme_no_candidate": "Тема не нашлась. Попробуй позже.", "theme_title_filtered": "Подходящего к этой игре не нашлось. Попробуй позже.", "theme_timeout": "Подготовка темы заняла слишком много времени. Попробуй ещё раз.", "theme_encode_failed": "Не удалось обработать звук. Попробуй ещё раз или обнови загрузчик.", "theme_format_unavailable": "Нет подходящего формата звука. Попробуй позже или обнови загрузчик.", "theme_network_error": "Не удалось подключиться к источнику музыки. Проверь интернет и попробуй снова.", "theme_download_failed": "Тема не скачалась. Попробуй позже.", "theme_file_busy": "Аудиофайл занят. Закрой другой плеер и попробуй снова.", "sfw_hidden": "Скрыто: это игра для взрослых. Изменить можно в настройках Continue?."});
Object.assign(PC_SETTINGS_TEXT.uk,{"youtube_blocked": "YouTube поки відхилив запит. Спробуй пізніше.", "theme_no_candidate": "Тема не знайшлася. Спробуй пізніше.", "theme_title_filtered": "Нічого відповідного до цієї гри не знайшлося. Спробуй пізніше.", "theme_timeout": "Підготовка теми тривала надто довго. Спробуй ще раз.", "theme_encode_failed": "Не вдалося обробити звук. Спробуй ще раз або онови завантажувач.", "theme_format_unavailable": "Немає відповідного формату звуку. Спробуй пізніше або онови завантажувач.", "theme_network_error": "Не вдалося підключитися до джерела музики. Перевір інтернет і спробуй знову.", "theme_download_failed": "Тема не завантажилася. Спробуй пізніше.", "theme_file_busy": "Аудіофайл зайнятий. Закрий інший програвач і спробуй знову.", "sfw_hidden": "Приховано: це гра для дорослих. Змінити можна в налаштуваннях Continue?."});

// Words shared with the Deck live in I18N; a key of either table never reaches the screen as it is.
const psText = key => (PC_SETTINGS_TEXT[LANGUAGE] || PC_SETTINGS_TEXT.en)[key] || (I18N[LANGUAGE] || I18N.en)[key] || PC_SETTINGS_TEXT.en[key] || key;
const tidyAvailable = () => window.__continueDesktopTidy?.available === true;
const PC_SETTINGS_CSS = `
.DialogContent:has(.cps){width:min(1040px,92vw)!important;max-height:90vh!important;padding:0!important}
.cps{width:100%;box-sizing:border-box;color:#e8edf3;font:15px/1.45 "Motiva Sans",Arial,sans-serif;background:linear-gradient(140deg,#1c2a38,#131e29);border:1px solid #394957;border-radius:8px;overflow:hidden}
.cps-header{display:flex;align-items:center;gap:20px;padding:22px 28px;border-bottom:1px solid #34414d}.cps-brand{font:700 25px Georgia,serif;letter-spacing:.04em;flex:1}.cps-sub{color:#9fb0c2;font-size:13px}
.cps-layout{display:grid;grid-template-columns:200px minmax(0,1fr);height:min(620px,66vh)}.cps-nav{padding:18px 12px;border-right:1px solid #34414d;overflow-y:auto}.cps-content{padding:26px 30px;overflow:auto;min-width:0;scroll-padding:12px}
.cps h2{font:400 27px Georgia,serif;margin:0 0 10px}.cps h3{font-size:15px;letter-spacing:.02em;margin:24px 0 10px}.cps p{color:#aebfd0;margin:0 0 18px}.cps small{display:block;color:#9fb0c2;font-size:13px;margin-top:4px}
.cps-btn{display:inline-flex;justify-content:center;align-items:center;gap:8px;padding:10px 16px;background:rgba(255,255,255,.08);color:#e8edf3!important;border:1px solid transparent;border-radius:5px;cursor:pointer;min-height:22px;box-sizing:content-box}
.cps .gh-review{padding:0 8px;border-radius:4px}.cps .gh-review.gpfocus,.cps .gh-review:focus{outline:2px solid #64839d;background:rgba(255,255,255,.06)}
.cps-btn[aria-disabled=true]{opacity:.5;cursor:default}.cps-btn.gpfocus,.cps-btn:focus,.cps-btn:focus-within,.cps-btn:hover{outline:2px solid #fff;outline-offset:-2px;background:#e8edf3!important;color:#101820!important}.cps-btn.selected{background:#334c63;border-color:#64839d}.cps-btn.primary{background:linear-gradient(135deg,#eef4fb,#cadbf0);color:#101820!important;font-weight:600}
.cps-nav .cps-btn{display:flex;justify-content:flex-start;margin-bottom:6px}.cps-nav .cps-btn.selected{border-left:3px solid #dae8f7}
.cps-row{display:flex;gap:20px;align-items:center;padding:16px 0;border-bottom:1px solid rgba(255,255,255,.08)}.cps-label{flex:1;min-width:0}.cps-row .cps-btn{flex-shrink:0}.cps-row.choices{display:block}.cps-choices{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.cps-choices .cps-btn{min-width:60px}.cps-scope{margin-bottom:20px}.cps-scope .cps-btn{flex:1}.cps-item{display:inline-block;vertical-align:top;margin:8px 8px 0 0}.cps-part [role=status],.cps-part [role=alert]{margin:8px 0}.cps-line{display:flex;gap:6px;flex-shrink:0}.cps-line .cps-btn{padding:10px 13px}.cps .cps-row+p{margin-top:18px}.cps-status{margin:16px 0;padding:12px 16px;background:#223448;border-left:3px solid #83a7c8;color:#d4e2ef}.cps-status.error{border-color:#dda78d}.cps-footer{padding:14px 28px;border-top:1px solid #34414d;display:flex;align-items:center;gap:20px}.cps-footer small{flex:1;margin:0}
.cps input[type="text"],.cps input[type="password"],.cps input:not([type]),.cps textarea{width:100%;box-sizing:border-box;padding:9px 12px;border-radius:5px;border:1px solid #4a6070;background:rgba(255,255,255,.08);color:#e8edf3;font:14px/1.3 "Motiva Sans",Arial,sans-serif}.cps input:focus,.cps textarea:focus{outline:2px solid #fff;background:rgba(255,255,255,.14)}
.cps .cps-field{margin:10px 0;max-width:560px}.cps .cps-field-label{font-size:13px;color:#aebfd0;margin-bottom:5px}.cps .cps-input-wrap,.cps .cps-ta-wrap{display:block;width:100%;box-sizing:border-box;border-radius:5px}.cps .cps-input-wrap.gpfocus,.cps .cps-ta-wrap.gpfocus{outline:2px solid #fff;outline-offset:2px;background:rgba(255,255,255,.08)}.cps .cps-input-wrap.gpfocus input,.cps .cps-ta-wrap.gpfocus textarea{background:rgba(255,255,255,.14)}
@media(max-width:800px){.cps-layout{grid-template-columns:160px minmax(0,1fr)}.cps-content{padding:18px}.cps-header{padding:18px}.cps-row{gap:10px}.cps-choices .cps-btn{min-width:40px}}
`;
Object.assign(PC_SETTINGS_TEXT.en,{gb:'GB',mb:'MB',glyph_detail:'Choose the button symbols yourself. Steam default takes them from Steam Input.',glyph_preview:'Button symbols preview',pads_detail:'Changes the icon style. Support information still comes from Steam.'});
Object.assign(PC_SETTINGS_TEXT.ru,{gb:'ГБ',mb:'МБ',glyph_detail:'Выбери символы кнопок сам. «Стандарт Steam» берёт их из Steam Input.',glyph_preview:'Образцы символов кнопок',pads_detail:'Меняется вид значков. Сведения о поддержке по-прежнему берём из Steam.'});
Object.assign(PC_SETTINGS_TEXT.uk,{gb:'ГБ',mb:'МБ',glyph_detail:'Обери символи кнопок сам. «Стандарт Steam» бере їх зі Steam Input.',glyph_preview:'Зразки символів кнопок',pads_detail:'Змінюється вигляд значків. Відомості про підтримку й надалі беремо зі Steam.'});
Object.assign(PC_SETTINGS_TEXT.en,{pad_xbox:'Xbox (color)',pad_sense:'PlayStation DualSense (white)',pad_shock:'PlayStation DualShock (color)',pad_deck:'Steam Deck',pad_controller:'Steam Controller'});
Object.assign(PC_SETTINGS_TEXT.ru,{pad_xbox:'Xbox (цветные)',pad_sense:'PlayStation DualSense (белые)',pad_shock:'PlayStation DualShock (цветные)',pad_deck:'Steam Deck',pad_controller:'Steam Controller'});
Object.assign(PC_SETTINGS_TEXT.uk,{pad_xbox:'Xbox (кольорові)',pad_sense:'PlayStation DualSense (білі)',pad_shock:'PlayStation DualShock (кольорові)',pad_deck:'Steam Deck',pad_controller:'Steam Controller'});
PC_SETTINGS_TEXT["de"] = {"intro": "Deine Bibliothek — bereit weiterzuspielen.", "intro_detail": "Ort und Ziel stammen aus deinen Spielständen auf diesem PC. Der Hintergrund wird vorbereitet, wenn du ein Spiel öffnest.", "start": "Start", "library": "Bibliothek", "card": "Spielkarte", "backgrounds": "Hintergründe", "music": "Musik", "appearance": "Darstellung", "connections": "Verbindungen", "settings": "Einstellungen", "defaults": "Alle Spiele", "this_game": "Dieses Spiel", "inherit": "Globale Einstellungen nutzen", "reset": "Abschnitt zurücksetzen", "back": "Schließen", "card_detail": "Wähle, was auf der Karte erscheint. Spielstände werden nie verändert.", "game_detail": "Ändert nur dieses Spiel. Alles andere folgt den Einstellungen für alle Spiele.", "story": "Wo du aufgehört hast", "description": "Spielbeschreibung", "facts": "Spielstanddetails", "characters": "Charaktere und Status", "achievements": "Errungenschaften", "latest_achievement": "Letzte Errungenschaft", "playtime": "Spielzeit und Dauer", "individual": "Details in diesem Spielstand", "no_facts": "Für dieses Spiel gibt es noch keine Daten aus einem Spielstand.", "live": "Live-Hintergründe", "live_detail": "Stummes Video hinter der Spielkarte. Solange es lädt, bleibt ein Standbild sichtbar.", "quality": "Max. Videoqualität", "quality_detail": "Die Obergrenze. Steam hat Trailer meist bis 1080p, 4K ist selten. Kleinere Videos werden nicht hochskaliert.", "cache": "Medienspeicher-Limit", "cache_detail": "Eine Grenze für geladene Hintergründe und Musik. Ist sie erreicht, werden die ältesten entfernt. Spiele und Spielstände bleiben unberührt.", "fallback": "Fehlende Hintergründe auf YouTube suchen", "fallback_detail": "Nur für Spiele, die du öffnest, und nur wenn Steam keinen Trailer hat.", "consent_video": "Continue? erlauben, auf YouTube Hintergrundvideos für geöffnete Spiele zu suchen und zu laden. Nutzt Internet und Cache.", "consent_music": "Continue? erlauben, auf YouTube Titelmusik für geöffnete Spiele zu suchen und zu laden. Kein YouTube-Konto nötig.", "enable_music": "Automatische Musik aktivieren", "music_detail": "Einmal für die ganze Bibliothek einrichten. Die Titelmusik wird ausgewählt, wenn du ein Spiel öffnest; die Musiktaste brauchst du nur für einen anderen Titel.", "music_card": "Auf Spielseiten", "music_home": "Auf der Startseite", "volume": "Lautstärke", "choose_track": "Titel für dieses Spiel wählen", "music_off": "Automatische Musik ist aus", "music_ready": "Automatische Musik ist aktiv", "music_preparing": "Musik wird vorbereitet…", "music_missing": "Noch kein passender Titel gefunden", "refresh": "Erneut versuchen", "consent_title": "Optionaler Download", "allow": "Erlauben & aktivieren", "cancel": "Abbrechen", "preparing": "Wird vorbereitet…", "ready": "Bereit", "waiting": "Wartet auf Download", "unavailable": "Kein passendes Video gefunden", "disabled": "In Einstellungen deaktiviert", "paused": "Downloads pausieren im Spiel oder im Akkubetrieb", "error": "Konnte nicht abgeschlossen werden. Erneut versuchen.", "clear": "Geladene Medien leeren", "clear_detail": "Löscht zwischengespeicherte Hintergründe und Musik. Sie werden bei Bedarf neu geladen.", "mode": "Hintergrund für dieses Spiel", "automatic": "Automatisch", "still": "Standbild", "native": "Steam-Artwork", "tabs": "Continue?-Bibliothekstabs", "tabs_detail": "Fügt der Bibliothek einen Tab „Installiert“ hinzu. Ausgeschaltet lassen, wenn ein anderes Plugin die Tabs verwaltet.", "installed": "Installierte Spiele zuerst auf Startseite", "rounded": "Abgerundete Steam-Elemente", "glyphs": "Controller-Symbole", "custom": "Continue?-Stil", "steam": "Steam-Standard", "pads": "Controller-Support-Icons", "advanced": "Weitere Darstellungsoptionen", "advanced_detail": "Optionale CSS-Loader-Themen und visuelle Feineinstellungen.", "movie": "Steam-Startvideo", "artwork": "Eigene Cover und Logos", "artwork_detail": "Optional. Lege ein SteamGridDB-Konto an, öffne dort die API-Seite, erzeuge deinen persönlichen Schlüssel und füge ihn im Bilderfenster ein. Der Schlüssel bleibt auf diesem PC.", "api_page": "SteamGridDB-API-Seite öffnen", "art_picker": "Artwork einrichten", "key_ready": "Dein SteamGridDB-Schlüssel ist gespeichert", "key_missing": "Kein SteamGridDB-Schlüssel gesetzt", "core_ready": "Spielkarten funktionieren ohne Konto", "setup_optional": "Optional: Musik aktivieren", "art_optional": "Optional: Artwork ändern", "info": "Änderungen gelten sofort. B / Esc schließt das Fenster.", "on": "Ein", "off": "Aus", "home_video": "Live-Hintergrund auf Startseite", "home_video_detail": "Nutzt den vorbereiteten Hintergrund des ausgewählten Spiels.", "storage": "Heruntergeladen", "request": "Dieses Spiel jetzt vorbereiten", "no_manual": "Die Musik wird automatisch ausgewählt. Selbst suchen musst du nur, wenn du einen anderen Titel willst.", "loader_update": "Musik-Downloader aktualisieren", "loader_rollback": "Vorherigen Downloader wiederherstellen", "loader_old": "Vorheriger Downloader beibehalten; Update fehlgeschlagen.", "youtube_blocked": "YouTube hat die Anfrage vorerst abgelehnt. Versuche es später erneut.", "theme_no_candidate": "Keine Titelmusik gefunden. Versuche es später erneut.", "theme_title_filtered": "Nichts gefunden, das zu diesem Spiel passt. Versuche es später erneut.", "theme_timeout": "Die Vorbereitung der Titelmusik hat zu lange gedauert. Versuche es erneut.", "theme_encode_failed": "Der Ton konnte nicht verarbeitet werden. Versuche es erneut oder aktualisiere den Downloader.", "theme_format_unavailable": "Kein passendes Audioformat verfügbar. Versuche es später erneut oder aktualisiere den Downloader.", "theme_network_error": "Keine Verbindung zur Musikquelle. Prüfe das Internet und versuche es erneut.", "theme_download_failed": "Die Titelmusik konnte nicht geladen werden. Versuche es später erneut.", "theme_file_busy": "Die Audiodatei wird verwendet. Schließe den anderen Player und versuche es erneut.", "gb": "GB", "mb": "MB", "glyph_detail": "Wähle die Tastensymbole selbst. Der Steam-Standard nimmt sie aus Steam Input.", "glyph_preview": "Vorschau der Tastensymbole", "pads_detail": "Ändert nur den Icon-Stil. Unterstützungsdaten kommen weiterhin von Steam.", "pad_xbox": "Xbox (farbig)", "pad_sense": "PlayStation DualSense (weiß)", "pad_shock": "PlayStation DualShock (farbig)", "pad_deck": "Steam Deck", "pad_controller": "Steam Controller"};
PC_SETTINGS_TEXT["es"] = {"intro": "Tu biblioteca, lista para continuar.", "intro_detail": "El lugar y el objetivo salen de tus partidas en este PC. El fondo se prepara al abrir un juego.", "start": "Inicio", "library": "Biblioteca", "card": "Tarjeta de juego", "backgrounds": "Fondos", "music": "Música", "appearance": "Apariencia", "connections": "Conexiones", "settings": "Ajustes", "defaults": "Todos los juegos", "this_game": "Este juego", "inherit": "Usar ajustes globales", "reset": "Restablecer sección", "back": "Cerrar", "card_detail": "Elige qué aparece en la tarjeta. Esto nunca modifica tus partidas guardadas.", "game_detail": "Solo cambia este juego. El resto sigue los ajustes de todos los juegos.", "story": "Donde lo dejaste", "description": "Descripción del juego", "facts": "Detalles del guardado", "characters": "Personajes y estado", "achievements": "Conteo de logros", "latest_achievement": "Último logro", "playtime": "Tiempo jugado y duración", "individual": "Detalles de este guardado", "no_facts": "Aún no hay datos de una partida para este juego.", "live": "Fondos animados", "live_detail": "Vídeo silenciado detrás de la tarjeta. Mientras se prepara queda una imagen fija.", "quality": "Límite de calidad de vídeo", "quality_detail": "El límite superior. Steam suele tener tráileres hasta 1080p; 4K es raro. Los vídeos más pequeños no se estiran.", "cache": "Límite de almacenamiento", "cache_detail": "Un solo límite para fondos y música descargados. Al alcanzarlo, se borran los más antiguos. Los juegos y las partidas no se tocan.", "fallback": "Buscar fondos faltantes en YouTube", "fallback_detail": "Solo para los juegos que abras y solo si Steam no tiene tráiler.", "consent_video": "Permitir a Continue? buscar y descargar vídeos de fondo en YouTube para juegos que abra. Usa internet y caché.", "consent_music": "Permitir a Continue? buscar y descargar música en YouTube para juegos que abra. No requiere cuenta.", "enable_music": "Activar música automática", "music_detail": "Se configura una vez para toda la biblioteca. El tema se elige al abrir un juego; el botón de música solo hace falta para elegir otra pista.", "music_card": "En páginas de juego", "music_home": "En Inicio", "volume": "Volumen", "choose_track": "Elegir pista para este juego", "music_off": "Música automática desactivada", "music_ready": "Música automática activada", "music_preparing": "Preparando música…", "music_missing": "Aún no hay pista adecuada", "refresh": "Reintentar", "consent_title": "Descarga opcional", "allow": "Permitir y activar", "cancel": "Cancelar", "preparing": "Preparando…", "ready": "Listo", "waiting": "Esperando descarga", "unavailable": "No se encontró vídeo adecuado", "disabled": "Desactivado en ajustes", "paused": "Descargas pausadas al jugar o en batería", "error": "No se pudo completar. Inténtalo de nuevo.", "clear": "Vaciar medios descargados", "clear_detail": "Elimina fondos y música en caché. Se descargarán de nuevo al abrir juegos.", "mode": "Fondo para este juego", "automatic": "Automático", "still": "Imagen fija", "native": "Arte de Steam", "tabs": "Pestañas de Continue?", "tabs_detail": "Añade a la biblioteca la pestaña «Instalados». Déjalo apagado si otro complemento gestiona las pestañas.", "installed": "Mostrar juegos instalados primero en Inicio", "rounded": "Controles redondeados de Steam", "glyphs": "Símbolos del mando", "custom": "Estilo Continue?", "steam": "Predeterminado de Steam", "pads": "Iconos de soporte de mando", "advanced": "Más opciones visuales", "advanced_detail": "Temas opcionales de CSS Loader y ajustes detallados.", "movie": "Vídeo de inicio de Steam", "artwork": "Portadas y logos propios", "artwork_detail": "Opcional. Crea una cuenta en SteamGridDB, abre su página de API, genera tu clave personal y pégala en la ventana de imágenes. La clave se queda en este PC.", "api_page": "Abrir página API de SteamGridDB", "art_picker": "Configurar portadas", "key_ready": "Tu clave de SteamGridDB está guardada", "key_missing": "No hay clave de SteamGridDB", "core_ready": "Las tarjetas funcionan sin cuenta", "setup_optional": "Opcional: activar música", "art_optional": "Opcional: cambiar portadas", "info": "Los cambios se aplican al instante. B / Esc cierra esta ventana.", "on": "Sí", "off": "No", "home_video": "Fondo animado en Inicio", "home_video_detail": "Usa el fondo preparado del juego seleccionado.", "storage": "Descargado", "request": "Preparar este juego ahora", "no_manual": "La música se elige sola. Busca una pista solo si quieres otra.", "loader_update": "Actualizar descargador de música", "loader_rollback": "Restaurar descargador anterior", "loader_old": "Se mantuvo el descargador anterior; la actualización falló.", "youtube_blocked": "YouTube rechazó la solicitud por ahora. Inténtalo más tarde.", "theme_no_candidate": "No se encontró ningún tema. Inténtalo más tarde.", "theme_title_filtered": "No se encontró nada que corresponda a este juego. Inténtalo más tarde.", "theme_timeout": "La preparación del tema tardó demasiado. Inténtalo de nuevo.", "theme_encode_failed": "No se pudo procesar el audio. Inténtalo de nuevo o actualiza el descargador.", "theme_format_unavailable": "No hay un formato de audio adecuado. Inténtalo más tarde o actualiza el descargador.", "theme_network_error": "No hay conexión con la fuente de música. Comprueba internet e inténtalo de nuevo.", "theme_download_failed": "No se pudo descargar el tema. Inténtalo más tarde.", "theme_file_busy": "El archivo de audio está en uso. Cierra el otro reproductor e inténtalo de nuevo.", "gb": "GB", "mb": "MB", "glyph_detail": "Elige tú los símbolos de los botones. El predeterminado de Steam los toma de Steam Input.", "glyph_preview": "Vista previa de símbolos", "pads_detail": "Solo cambia el estilo del icono. Los datos siguen viniendo de Steam.", "pad_xbox": "Xbox (color)", "pad_sense": "PlayStation DualSense (blanco)", "pad_shock": "PlayStation DualShock (color)", "pad_deck": "Steam Deck", "pad_controller": "Steam Controller"};
PC_SETTINGS_TEXT["pt-br"] = {"intro": "Sua biblioteca, pronta para continuar.", "intro_detail": "O lugar e o objetivo vêm dos seus saves neste PC. O fundo é preparado quando você abre um jogo.", "start": "Início", "library": "Biblioteca", "card": "Cartão do jogo", "backgrounds": "Fundos", "music": "Música", "appearance": "Aparência", "connections": "Conexões", "settings": "Configurações", "defaults": "Todos os jogos", "this_game": "Este jogo", "inherit": "Usar padrões globais", "reset": "Redefinir seção", "back": "Fechar", "card_detail": "Escolha o que aparece no cartão. Isso nunca altera seus saves.", "game_detail": "Muda só este jogo. O resto segue as configurações de todos os jogos.", "story": "Onde você parou", "description": "Descrição do jogo", "facts": "Detalhes do save", "characters": "Personagens e status", "achievements": "Contagem de conquistas", "latest_achievement": "Última conquista", "playtime": "Tempo jogado e estimativa", "individual": "Detalhes deste save", "no_facts": "Ainda não há dados de save para este jogo.", "live": "Fundos animados", "live_detail": "Vídeo mudo atrás do cartão. Enquanto prepara, uma imagem fixa permanece visível.", "quality": "Limite de qualidade de vídeo", "quality_detail": "O limite superior. O Steam costuma ter trailers até 1080p; 4K é raro. Vídeos menores não são esticados.", "cache": "Limite de armazenamento", "cache_detail": "Um único limite para fundos e músicas baixados. Ao atingi-lo, os mais antigos são removidos. Jogos e saves não são tocados.", "fallback": "Buscar fundos ausentes no YouTube", "fallback_detail": "Só para os jogos que você abrir e só se o Steam não tiver trailer.", "consent_video": "Permitir que o Continue? pesquise e baixe vídeos de fundo no YouTube para jogos que eu abrir. Usa internet e cache.", "consent_music": "Permitir que o Continue? pesquise e baixe músicas no YouTube para jogos que eu abrir. Sem conta do YouTube.", "enable_music": "Ativar música automática", "music_detail": "Configure uma vez para toda a biblioteca. O tema é escolhido ao abrir um jogo; o botão de música serve só para trocar de faixa.", "music_card": "Nas páginas de jogo", "music_home": "No Início", "volume": "Volume", "choose_track": "Escolher faixa para este jogo", "music_off": "Música automática desativada", "music_ready": "Música automática ativada", "music_preparing": "Preparando música…", "music_missing": "Nenhuma faixa adequada encontrada", "refresh": "Tentar novamente", "consent_title": "Download opcional", "allow": "Permitir e ativar", "cancel": "Cancelar", "preparing": "Preparando…", "ready": "Pronto", "waiting": "Aguardando download", "unavailable": "Nenhum vídeo adequado encontrado", "disabled": "Desativado nas configurações", "paused": "Downloads pausados ao jogar ou na bateria", "error": "Não foi possível concluir. Tente novamente.", "clear": "Limpar mídia baixada", "clear_detail": "Remove fundos e músicas em cache. Podem ser baixados de novo ao abrir jogos.", "mode": "Fundo deste jogo", "automatic": "Automático", "still": "Imagem fixa", "native": "Arte do Steam", "tabs": "Abas do Continue?", "tabs_detail": "Adiciona à biblioteca a aba “Instalados”. Deixe desligado se outro plugin gerencia as abas.", "installed": "Mostrar jogos instalados primeiro no Início", "rounded": "Controles arredondados do Steam", "glyphs": "Símbolos do controle", "custom": "Estilo Continue?", "steam": "Padrão do Steam", "pads": "Ícones de suporte a controle", "advanced": "Mais opções visuais", "advanced_detail": "Temas opcionais do CSS Loader e ajustes visuais.", "movie": "Vídeo de inicialização do Steam", "artwork": "Capas e logos personalizados", "artwork_detail": "Opcional. Crie uma conta no SteamGridDB, abra a página de API, gere sua chave pessoal e cole na janela de imagens. A chave fica neste PC.", "api_page": "Abrir página da API SteamGridDB", "art_picker": "Configurar capas", "key_ready": "Sua chave SteamGridDB está salva", "key_missing": "Nenhuma chave SteamGridDB definida", "core_ready": "Os cartões funcionam sem conta", "setup_optional": "Opcional: ativar música", "art_optional": "Opcional: trocar capas", "info": "Alterações aplicadas na hora. B / Esc fecha esta janela.", "on": "Lig.", "off": "Desl.", "home_video": "Fundo animado no Início", "home_video_detail": "Usa o fundo preparado do jogo selecionado.", "storage": "Baixado", "request": "Preparar este jogo agora", "no_manual": "A música é escolhida sozinha. Procure uma faixa só se quiser outra.", "loader_update": "Atualizar baixador de música", "loader_rollback": "Restaurar baixador anterior", "loader_old": "Baixador anterior mantido; a atualização falhou.", "youtube_blocked": "O YouTube recusou o pedido por enquanto. Tente mais tarde.", "theme_no_candidate": "Nenhum tema encontrado. Tente mais tarde.", "theme_title_filtered": "Nada encontrado que combine com este jogo. Tente mais tarde.", "theme_timeout": "O preparo do tema demorou demais. Tente novamente.", "theme_encode_failed": "Não foi possível processar o áudio. Tente novamente ou atualize o baixador.", "theme_format_unavailable": "Não há um formato de áudio adequado. Tente mais tarde ou atualize o baixador.", "theme_network_error": "Sem conexão com a fonte de música. Verifique a internet e tente novamente.", "theme_download_failed": "Não foi possível baixar o tema. Tente mais tarde.", "theme_file_busy": "O arquivo de áudio está em uso. Feche o outro reprodutor e tente novamente.", "gb": "GB", "mb": "MB", "glyph_detail": "Escolha você os símbolos dos botões. O padrão do Steam usa os do Steam Input.", "glyph_preview": "Prévia dos símbolos de botão", "pads_detail": "Altera apenas o estilo dos ícones. Os dados de suporte continuam vindo do Steam.", "pad_xbox": "Xbox (colorido)", "pad_sense": "PlayStation DualSense (branco)", "pad_shock": "PlayStation DualShock (colorido)", "pad_deck": "Steam Deck", "pad_controller": "Steam Controller"};
PC_SETTINGS_TEXT["zh-cn"] = {"intro": "你的游戏库，随时继续。", "intro_detail": "地点和目标来自本机存档。打开游戏时自动准备背景。", "start": "快速开始", "library": "游戏库", "card": "游戏卡片", "backgrounds": "动态背景", "music": "音乐", "appearance": "外观", "connections": "外部连接", "settings": "设置", "defaults": "所有游戏", "this_game": "当前游戏", "inherit": "跟随全局设置", "reset": "重置本项", "back": "关闭", "card_detail": "选择卡片上显示的内容，绝不会修改你的游戏存档。", "game_detail": "只更改此游戏，其余项沿用所有游戏的设置。", "story": "上次游玩位置", "description": "游戏简介", "facts": "存档详情", "characters": "角色与存活状态", "achievements": "成就进度", "latest_achievement": "最新成就", "playtime": "游玩与通关时长", "individual": "本存档具体条目", "no_facts": "此游戏暂无存档数据。", "live": "动态背景", "live_detail": "卡片后方静音循环视频。准备期间或无视频时保持静态图。", "quality": "视频清晰度上限", "quality_detail": "画质上限。Steam 预告片通常最高 1080p，4K 较少见。较小的视频不会被拉伸。", "cache": "媒体缓存上限", "cache_detail": "下载的背景与音乐共用一个上限。达到上限时删除最旧的文件，不会触碰游戏和存档。", "fallback": "在 YouTube 查找缺失背景", "fallback_detail": "仅针对你打开的游戏，且仅在 Steam 没有预告片时。", "consent_video": "允许 Continue? 为打开的游戏在 YouTube 检索并下载背景视频，会使用网络与缓存空间。", "consent_music": "允许 Continue? 为打开的游戏在 YouTube 检索并下载主题曲，无需 YouTube 账号。", "enable_music": "启用自动游戏音乐", "music_detail": "整个游戏库只需设置一次。打开游戏时会选好主题音乐；只有想换曲目时才需要音乐按钮。", "music_card": "在游戏页面", "music_home": "在主页", "volume": "音量", "choose_track": "为此游戏更换曲目", "music_off": "自动音乐已关闭", "music_ready": "自动音乐已开启", "music_preparing": "正在准备音乐…", "music_missing": "暂未找到合适曲目", "refresh": "重试", "consent_title": "可选下载", "allow": "允许并启用", "cancel": "取消", "preparing": "准备中…", "ready": "就绪", "waiting": "等待下载", "unavailable": "未找到合适视频", "disabled": "已在设置中禁用", "paused": "游戏运行中或电池供电时暂停下载", "error": "未能完成，请重试。", "clear": "清除已下载媒体", "clear_detail": "仅删除背景与音乐缓存，打开游戏时可重新获取。", "mode": "当前游戏背景", "automatic": "自动", "still": "静态图片", "native": "Steam 原生封面", "tabs": "Continue? 库标签页", "tabs_detail": "在库中添加“已安装”标签页。如果标签页由其他插件管理，请保持关闭。", "installed": "主页优先显示已安装游戏", "rounded": "圆角 Steam 控件", "glyphs": "手柄按键图标", "custom": "Continue? 风格", "steam": "Steam 默认", "pads": "手柄支持图标", "advanced": "更多外观选项", "advanced_detail": "可选 CSS Loader 主题与精细视觉设置。", "movie": "Steam 启动动画", "artwork": "自定义封面与徽标", "artwork_detail": "可选。注册 SteamGridDB 账号，打开其 API 页面，生成个人密钥，然后粘贴到图片窗口中。密钥只保存在这台电脑上。", "api_page": "打开 SteamGridDB API 页面", "art_picker": "设置封面图", "key_ready": "SteamGridDB 密钥已保存", "key_missing": "尚未设置 SteamGridDB 密钥", "core_ready": "游戏卡片无需账号即可使用", "setup_optional": "可选：开启背景音乐", "art_optional": "可选：更换封面图", "info": "更改立即生效。按 B / Esc 关闭窗口。", "on": "开", "off": "关", "home_video": "主页动态背景", "home_video_detail": "使用所选游戏已准备好的背景视频。", "storage": "已下载", "request": "立即准备此游戏", "no_manual": "音乐会自动选择。只有想换曲目时才需要手动搜索。", "loader_update": "更新音乐下载器", "loader_rollback": "恢复上一版下载器", "loader_old": "已保留旧版下载器，更新失败请稍后重试。", "youtube_blocked": "YouTube 暂时拒绝了请求，请稍后重试。", "theme_no_candidate": "未找到主题音乐，请稍后重试。", "theme_title_filtered": "没有找到与此游戏匹配的内容，请稍后重试。", "theme_timeout": "准备主题音乐用时过长，请重试。", "theme_encode_failed": "无法处理音频。请重试或更新下载器。", "theme_format_unavailable": "没有合适的音频格式。请稍后重试或更新下载器。", "theme_network_error": "无法连接音乐来源。请检查网络后重试。", "theme_download_failed": "主题音乐下载失败，请稍后重试。", "theme_file_busy": "音频文件正在使用。请关闭其他播放器后重试。", "gb": "GB", "mb": "MB", "glyph_detail": "自行选择按键图标。Steam 默认会使用 Steam Input 的图标。", "glyph_preview": "按键图标预览", "pads_detail": "仅更改图标样式，手柄支持信息仍来自 Steam。", "pad_xbox": "Xbox（彩色）", "pad_sense": "PlayStation DualSense（白色）", "pad_shock": "PlayStation DualShock（彩色）", "pad_deck": "Steam Deck", "pad_controller": "Steam Controller"};
// Universal card + resume notes i18n
Object.assign(PC_SETTINGS_TEXT.en,{universal_steam_facts:'Data from Steam',resume_notes:'Resume note',resume_notes_detail:'A short personal note shown on the game card — where you left off.',note_add:'Add note',note_edit:'Edit',note_save:'Save',note_clear:'Clear',note_placeholder:'Where I left off…',controls_label:'Controls / keybinds',controls_placeholder:'LT/RT — aim/fire…',universal_screenshot:'Steam screenshots'});
Object.assign(PC_SETTINGS_TEXT.ru,{universal_steam_facts:'Данные Steam',resume_notes:'Заметка',resume_notes_detail:'Короткая личная заметка на карточке игры — где остановился.',note_add:'Добавить заметку',note_edit:'Изменить',note_save:'Сохранить',note_clear:'Удалить',note_placeholder:'На чём остановился…',controls_label:'Управление / подсказки',controls_placeholder:'LT/RT — прицел/выстрел…',universal_screenshot:'Скриншоты Steam'});
Object.assign(PC_SETTINGS_TEXT.uk,{universal_steam_facts:'Дані Steam',resume_notes:'Нотатка',resume_notes_detail:'Коротка особиста нотатка на картці гри — де зупинився.',note_add:'Додати нотатку',note_edit:'Змінити',note_save:'Зберегти',note_clear:'Видалити',note_placeholder:'На чому зупинився…',controls_label:'Керування / підказки',controls_placeholder:'LT/RT — приціл/постріл…',universal_screenshot:'Знімки екрана Steam'});
Object.assign(PC_SETTINGS_TEXT.de,{universal_steam_facts:'Daten aus Steam',resume_notes:'Notiz',resume_notes_detail:'Eine kurze persönliche Notiz auf der Spielkarte — wo aufgehört.',note_add:'Notiz hinzufügen',note_edit:'Bearbeiten',note_save:'Speichern',note_clear:'Löschen',note_placeholder:'Wo ich aufgehört habe…',controls_label:'Steuerung / Tasten',controls_placeholder:'LT/RT — Zielen/Schießen…',universal_screenshot:'Steam-Screenshots'});
Object.assign(PC_SETTINGS_TEXT.es,{universal_steam_facts:'Datos de Steam',resume_notes:'Nota personal',resume_notes_detail:'Una nota corta que aparece en la tarjeta del juego — donde lo dejaste.',note_add:'Añadir nota',note_edit:'Editar',note_save:'Guardar',note_clear:'Borrar',note_placeholder:'Donde lo dejé…',controls_label:'Controles / teclas',controls_placeholder:'LT/RT — apuntar/disparar…',universal_screenshot:'Capturas de Steam'});
Object.assign(PC_SETTINGS_TEXT['pt-br'],{universal_steam_facts:'Dados do Steam',resume_notes:'Nota pessoal',resume_notes_detail:'Uma nota curta exibida no cartão do jogo — onde você parou.',note_add:'Adicionar nota',note_edit:'Editar',note_save:'Salvar',note_clear:'Limpar',note_placeholder:'Onde eu parei…',controls_label:'Controles / teclas',controls_placeholder:'LT/RT — mirar/atirar…',universal_screenshot:'Capturas do Steam'});
Object.assign(PC_SETTINGS_TEXT['zh-cn'],{universal_steam_facts:'Steam 数据',resume_notes:'个人备注',resume_notes_detail:'显示在游戏卡片上的简短备注——上次停在哪里。',note_add:'添加备注',note_edit:'编辑',note_save:'保存',note_clear:'清除',note_placeholder:'上次停在哪里…',controls_label:'操控 / 按键',controls_placeholder:'LT/RT — 瞄准/射击…',universal_screenshot:'Steam 截图'});
Object.assign(PC_SETTINGS_TEXT.en,{note_placeholder:"Where you left off, next objective, or controls (e.g. RB = parry)...",install_update:"Install update"});
Object.assign(PC_SETTINGS_TEXT.ru,{note_placeholder:"Где остановился, следующая цель или управление (например, RB = парирование)...",install_update:"Установить обновление"});
Object.assign(PC_SETTINGS_TEXT.uk,{note_placeholder:"Де зупинився, наступна ціль або керування (наприклад, RB = парирування)...",install_update:"Встановити оновлення"});
Object.assign(PC_SETTINGS_TEXT.de,{note_placeholder:"Letzter Stand, nächstes Ziel oder Steuerung (z. B. RB = Parieren)...",install_update:"Update installieren"});
Object.assign(PC_SETTINGS_TEXT.es,{note_placeholder:"Dónde lo dejaste, próximo objetivo o controles (p. ej., RB = parar ataque)...",install_update:"Instalar actualización"});
Object.assign(PC_SETTINGS_TEXT['pt-br'],{note_placeholder:"Onde parou, próximo objetivo ou controles (ex.: RB = aparar)...",install_update:"Instalar atualização"});
Object.assign(PC_SETTINGS_TEXT['zh-cn'],{note_placeholder:"上次进度、下个目标或操作提示（如 RB = 招架）...",install_update:"安装更新"});
PC_SETTINGS_TEXT["de"].sfw_hidden="Ausgeblendet: Dieses Spiel ist ab 18. Das lässt sich in den Continue?-Einstellungen ändern.";
PC_SETTINGS_TEXT["es"].sfw_hidden="Oculto: es un juego para adultos. Puedes cambiarlo en los ajustes de Continue?.";
PC_SETTINGS_TEXT["pt-br"].sfw_hidden="Oculto: é um jogo adulto. Dá para mudar nas configurações do Continue?.";
PC_SETTINGS_TEXT["zh-cn"].sfw_hidden="已隐藏：这是成人游戏。可在 Continue? 设置中更改。";
Object.assign(PC_SETTINGS_TEXT["en"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "TEKKEN 8 ranked card (Wavu Wank)", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "Your Tekken ID is sent to the public site wank.wavu.wiki, at most every 30 minutes.", "tekken_wavu_refresh": "Refresh ranked card", "tekken_wavu_source": "Wavu Wank (ranked replays)", "tekken_wavu_stale": "Cached data; refresh unavailable", "tekken_wavu_unavailable": "Ranked replay data is unavailable"});
Object.assign(PC_SETTINGS_TEXT["ru"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Рейтинговая карточка TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "Твой Tekken ID отправляется на открытый сайт wank.wavu.wiki, не чаще раза в 30 минут.", "tekken_wavu_refresh": "Обновить рейтинговую карточку", "tekken_wavu_source": "Wavu Wank (рейтинговые повторы)", "tekken_wavu_stale": "Данные из кеша; обновление недоступно", "tekken_wavu_unavailable": "Данные рейтинговых повторов недоступны"});
Object.assign(PC_SETTINGS_TEXT["uk"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Рейтингова картка TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "Твій Tekken ID надсилається на відкритий сайт wank.wavu.wiki, не частіше ніж раз на 30 хвилин.", "tekken_wavu_refresh": "Оновити рейтингову картку", "tekken_wavu_source": "Wavu Wank (рейтингові повтори)", "tekken_wavu_stale": "Дані з кешу; оновлення недоступне", "tekken_wavu_unavailable": "Дані рейтингових повторів недоступні"});
Object.assign(PC_SETTINGS_TEXT["de"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "TEKKEN 8 Ranglistenkarte (Wavu Wank)", "tekken_wavu_id": "Tekken-ID", "tekken_wavu_privacy": "Deine Tekken ID wird an die öffentliche Seite wank.wavu.wiki gesendet, höchstens alle 30 Minuten.", "tekken_wavu_refresh": "Ranglistenkarte aktualisieren", "tekken_wavu_source": "Wavu Wank (Ranglisten-Replays)", "tekken_wavu_stale": "Gespeicherte Daten; Aktualisierung nicht verfügbar", "tekken_wavu_unavailable": "Ranglisten-Replaydaten sind nicht verfügbar"});
Object.assign(PC_SETTINGS_TEXT["es"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Tarjeta clasificatoria de TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "ID de Tekken", "tekken_wavu_privacy": "Tu Tekken ID se envía al sitio público wank.wavu.wiki, como máximo cada 30 minutos.", "tekken_wavu_refresh": "Actualizar tarjeta clasificatoria", "tekken_wavu_source": "Wavu Wank (repeticiones clasificatorias)", "tekken_wavu_stale": "Datos en caché; actualización no disponible", "tekken_wavu_unavailable": "Datos de repeticiones clasificatorias no disponibles"});
Object.assign(PC_SETTINGS_TEXT["pt-br"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "Cartão ranqueado de TEKKEN 8 (Wavu Wank)", "tekken_wavu_id": "ID de Tekken", "tekken_wavu_privacy": "Seu Tekken ID é enviado ao site público wank.wavu.wiki, no máximo a cada 30 minutos.", "tekken_wavu_refresh": "Atualizar cartão ranqueado", "tekken_wavu_source": "Wavu Wank (replays ranqueados)", "tekken_wavu_stale": "Dados em cache; atualização indisponível", "tekken_wavu_unavailable": "Dados de replays ranqueados indisponíveis"});
Object.assign(PC_SETTINGS_TEXT["zh-cn"], {"tekken_wavu_title": "TEKKEN 8 (Wavu)", "tekken_wavu_enabled": "TEKKEN 8 排名卡片（Wavu Wank）", "tekken_wavu_id": "Tekken ID", "tekken_wavu_privacy": "你的 Tekken ID 会发送到公开网站 wank.wavu.wiki，最多每 30 分钟一次。", "tekken_wavu_refresh": "刷新排名卡片", "tekken_wavu_source": "Wavu Wank（排名赛回放）", "tekken_wavu_stale": "缓存数据；暂时无法刷新", "tekken_wavu_unavailable": "排名赛回放数据不可用"});
Object.assign(PC_SETTINGS_TEXT.en,{sfw_mode:'No card or video in adult games',sfw_hide_game:'Treat this game as adult',media_tools_download:'Initial setup also downloads the media tools: ',start_universal:'Every game has a card',start_universal_detail:'38 games show where you stopped. The others show achievements, the last screenshot and controls.'});
Object.assign(PC_SETTINGS_TEXT.ru,{sfw_mode:'Без карточки и видео в играх для взрослых',sfw_hide_game:'Считать эту игру взрослой',media_tools_download:'При первой настройке также загрузим инструменты обработки: ',start_universal:'Карточка есть у каждой игры',start_universal_detail:'38 игр показывают, где ты остановился. Остальные показывают достижения, последний скриншот и кнопки контроллера.'});
Object.assign(PC_SETTINGS_TEXT.uk,{sfw_mode:'Без картки й відео в іграх для дорослих',sfw_hide_game:'Вважати цю гру дорослою',media_tools_download:'Під час першого налаштування також завантажимо інструменти обробки: ',start_universal:'Картка є в кожної гри',start_universal_detail:'38 ігор показують, де ти зупинився. Решта показує досягнення, останній знімок екрана й кнопки контролера.'});
Object.assign(PC_SETTINGS_TEXT.de,{sfw_mode:'Keine Karte und kein Video in Spielen ab 18',sfw_hide_game:'Dieses Spiel wie ab 18 behandeln',media_tools_download:'Die Ersteinrichtung lädt zusätzlich die Medien-Tools herunter: ',start_universal:'Jedes Spiel hat eine Karte',start_universal_detail:'38 Spiele zeigen, wo du aufgehört hast. Die anderen zeigen Errungenschaften, den letzten Screenshot und die Steuerung.'});
Object.assign(PC_SETTINGS_TEXT.es,{sfw_mode:'Sin tarjeta ni vídeo en juegos para adultos',sfw_hide_game:'Tratar este juego como adulto',media_tools_download:'La configuración inicial también descarga las herramientas multimedia: ',start_universal:'Cada juego tiene su tarjeta',start_universal_detail:'38 juegos muestran dónde lo dejaste. Los demás muestran logros, la última captura y los controles.'});
Object.assign(PC_SETTINGS_TEXT['pt-br'],{sfw_mode:'Sem cartão nem vídeo em jogos adultos',sfw_hide_game:'Tratar este jogo como adulto',media_tools_download:'A configuração inicial também baixa as ferramentas de mídia: ',start_universal:'Todo jogo tem um cartão',start_universal_detail:'38 jogos mostram onde você parou. Os outros mostram conquistas, a última captura e os controles.'});
Object.assign(PC_SETTINGS_TEXT['zh-cn'],{sfw_mode:'成人游戏不显示卡片和视频',sfw_hide_game:'将此游戏视为成人游戏',media_tools_download:'首次设置还会下载媒体处理工具：',start_universal:'每款游戏都有卡片',start_universal_detail:'38 款游戏会显示你上次停在哪里，其他游戏显示成就、最近截图和手柄按键。'});
Object.assign(PC_SETTINGS_TEXT["en"],{desktop_rest:"Music, library tabs and the look of Big Picture are set in Big Picture itself: Continue? in its main menu.",desktop_page_back:"To bring it back, open Continue? in the main menu of Big Picture."});
Object.assign(PC_SETTINGS_TEXT["ru"],{desktop_rest:"Музыка, вкладки библиотеки и оформление Big Picture настраиваются в самом Big Picture: пункт Continue? в его главном меню.",desktop_page_back:"Чтобы вернуть её, открой Continue? в главном меню Big Picture."});
Object.assign(PC_SETTINGS_TEXT["uk"],{desktop_rest:"Музика, вкладки бібліотеки й оформлення Big Picture налаштовуються в самому Big Picture: пункт Continue? у його головному меню.",desktop_page_back:"Щоб повернути її, відкрий Continue? у головному меню Big Picture."});
Object.assign(PC_SETTINGS_TEXT["de"],{desktop_rest:"Musik, Bibliotheks-Tabs und das Aussehen von Big Picture stellst du in Big Picture selbst ein: Continue? im Hauptmenü.",desktop_page_back:"Zurückholen kannst du sie im Hauptmenü von Big Picture unter Continue?."});
Object.assign(PC_SETTINGS_TEXT["es"],{desktop_rest:"La música, las pestañas de la biblioteca y el aspecto de Big Picture se ajustan en el propio Big Picture: Continue? en su menú principal.",desktop_page_back:"Para recuperarla, abre Continue? en el menú principal de Big Picture."});
Object.assign(PC_SETTINGS_TEXT["pt-br"],{desktop_rest:"A música, as abas da biblioteca e a aparência do Big Picture são configuradas no próprio Big Picture: Continue? no menu principal.",desktop_page_back:"Para trazê-la de volta, abra Continue? no menu principal do Big Picture."});
Object.assign(PC_SETTINGS_TEXT["zh-cn"],{desktop_rest:"音乐、库标签页和大屏幕模式的外观请在大屏幕模式中设置：主菜单里的 Continue?。",desktop_page_back:"要恢复显示，请在大屏幕模式的主菜单中打开 Continue?。"});
Object.assign(PC_SETTINGS_TEXT.en,{
  active_now:"What's active right now", desktop_window:'Ordinary Steam window', storage_heading:'Storage',
  optional:'Optional', automatic_music:'Automatic music', artwork_connections:'Artwork & connections',
  sfw_mode_detail:'Hide cards, videos and music for games Steam marks as adult.',
  sfw_hide_game_detail:'Mark this game as adult to hide its card, video and music when the adult filter is on.',
  home_installed_first_detail:'Show installed games before uninstalled games on Home.',
  needs_desktop:'Turn on Desktop Steam game page first.', needs_live:'Turn on Live backgrounds first.',
  needs_achievements:'Turn on Achievement count first.', tabs_managed:'TabMaster already manages your library tabs.',
  art_needs_game:'Open a game page first to choose artwork for it.'
});
Object.assign(PC_SETTINGS_TEXT.ru,{
  active_now:'Что сейчас включено', desktop_window:'Обычное окно Steam', storage_heading:'Хранилище',
  optional:'По желанию', automatic_music:'Автоматическая музыка', artwork_connections:'Обложки и подключения',
  sfw_mode_detail:'Скрывает карточки, видео и музыку в играх, которые Steam помечает как игры для взрослых.',
  sfw_hide_game_detail:'Пометь игру как взрослую, чтобы при включённом фильтре скрыть её карточку, видео и музыку.',
  home_installed_first_detail:'На главной установленные игры идут перед теми, которые ты ещё не установил.',
  needs_desktop:'Сначала включи «Страница игры в обычном Steam».', needs_live:'Сначала включи «Живые фоны».',
  needs_achievements:'Сначала включи счётчик достижений.', tabs_managed:'Вкладками библиотеки уже управляет TabMaster.',
  art_needs_game:'Сначала открой страницу игры, чтобы выбрать для неё обложку или логотип.'
});
Object.assign(PC_SETTINGS_TEXT.uk,{
  active_now:'Що зараз увімкнено', desktop_window:'Звичайне вікно Steam', storage_heading:'Сховище',
  optional:'За бажанням', automatic_music:'Автоматична музика', artwork_connections:'Обкладинки й підключення',
  sfw_mode_detail:'Приховує картки, відео й музику в іграх, які Steam позначає як ігри для дорослих.',
  sfw_hide_game_detail:'Познач гру як дорослу, щоб за ввімкненого фільтра приховати її картку, відео й музику.',
  home_installed_first_detail:'На головній встановлені ігри йдуть перед тими, які ти ще не встановив.',
  needs_desktop:'Спершу ввімкни «Сторінка гри у звичайному Steam».', needs_live:'Спершу ввімкни «Живе тло».',
  needs_achievements:'Спершу ввімкни лічильник досягнень.', tabs_managed:'Вкладками бібліотеки вже керує TabMaster.',
  art_needs_game:'Спершу відкрий сторінку гри, щоб вибрати для неї обкладинку чи логотип.'
});
Object.assign(PC_SETTINGS_TEXT.de,{
  active_now:'Was gerade aktiv ist', desktop_window:'Normales Steam-Fenster', storage_heading:'Speicherplatz',
  optional:'Freiwillig', automatic_music:'Automatische Musik', artwork_connections:'Bilder und Verbindungen',
  sfw_mode_detail:'Blendet Karten, Videos und Musik bei Spielen aus, die Steam als Spiele für Erwachsene kennzeichnet.',
  sfw_hide_game_detail:'Markiere dieses Spiel als Spiel für Erwachsene. Bei aktivem Filter werden Karte, Video und Musik ausgeblendet.',
  home_installed_first_detail:'Auf der Startseite erscheinen installierte Spiele vor nicht installierten.',
  needs_desktop:'Aktiviere zuerst die Spielseite im normalen Steam-Fenster.', needs_live:'Aktiviere zuerst die Live-Hintergründe.',
  needs_achievements:'Aktiviere zuerst die Anzahl der Erfolge.', tabs_managed:'TabMaster verwaltet bereits deine Bibliotheks-Tabs.',
  art_needs_game:'Öffne zuerst eine Spielseite, um Bilder für das Spiel auszuwählen.'
});
Object.assign(PC_SETTINGS_TEXT.es,{
  active_now:'Qué está activo ahora', desktop_window:'Ventana normal de Steam', storage_heading:'Almacenamiento',
  optional:'Opcional', automatic_music:'Música automática', artwork_connections:'Imágenes y conexiones',
  sfw_mode_detail:'Oculta las tarjetas, los vídeos y la música de los juegos que Steam marca para adultos.',
  sfw_hide_game_detail:'Marca este juego para adultos para ocultar su tarjeta, vídeo y música cuando el filtro esté activo.',
  home_installed_first_detail:'En Inicio, los juegos instalados aparecen antes que los que no están instalados.',
  needs_desktop:'Activa primero la página del juego en la ventana normal de Steam.', needs_live:'Activa primero los fondos animados.',
  needs_achievements:'Activa primero el contador de logros.', tabs_managed:'TabMaster ya gestiona las pestañas de tu biblioteca.',
  art_needs_game:'Abre primero la página de un juego para elegir sus imágenes.'
});
Object.assign(PC_SETTINGS_TEXT['pt-br'],{
  active_now:'O que está ativo agora', desktop_window:'Janela normal do Steam', storage_heading:'Armazenamento',
  optional:'Opcional', automatic_music:'Música automática', artwork_connections:'Artes e conexões',
  sfw_mode_detail:'Oculta cartões, vídeos e músicas de jogos que o Steam marca como conteúdo adulto.',
  sfw_hide_game_detail:'Marque este jogo como adulto para ocultar o cartão, o vídeo e a música quando o filtro estiver ativo.',
  home_installed_first_detail:'Na página inicial, os jogos instalados aparecem antes dos que não estão instalados.',
  needs_desktop:'Ative primeiro a página do jogo na janela normal do Steam.', needs_live:'Ative primeiro os fundos animados.',
  needs_achievements:'Ative primeiro o contador de conquistas.', tabs_managed:'O TabMaster já gerencia as abas da sua biblioteca.',
  art_needs_game:'Abra primeiro a página de um jogo para escolher as imagens dele.'
});
Object.assign(PC_SETTINGS_TEXT['zh-cn'],{
  active_now:'当前启用的功能', desktop_window:'Steam 普通窗口', storage_heading:'存储空间',
  optional:'可选', automatic_music:'自动播放音乐', artwork_connections:'游戏美术与连接',
  sfw_mode_detail:'对 Steam 标记为成人内容的游戏隐藏卡片和视频，并关闭音乐。',
  sfw_hide_game_detail:'将此游戏标记为成人游戏。开启成人内容过滤后，将隐藏其卡片和视频，并关闭音乐。',
  home_installed_first_detail:'在主页上将已安装的游戏排在未安装的游戏前面。',
  needs_desktop:'请先启用 Steam 普通窗口的游戏页面。', needs_live:'请先启用动态背景。',
  needs_achievements:'请先启用成就计数。', tabs_managed:'TabMaster 已在管理你的游戏库标签页。',
  art_needs_game:'请先打开任意游戏页面，再为该游戏选择图片。'
});
function pcControllerChoices() {
  return [['owner',psText('custom')],['native',psText('steam')],['xbox',psText('pad_xbox')],['playstation',psText('pad_sense')],['dualshock',psText('pad_shock')],['steam',psText('pad_deck')],['steam_controller',psText('pad_controller')]];
}
// Big Picture turns Enter into its own "OK"; in the ordinary window the key reaches the button itself.
const pcPressKey = activate => e => {
  if (!activate || e.repeat || (e.key !== 'Enter' && e.key !== ' ')) return;
  const doc = e.currentTarget?.ownerDocument;
  const origin = [...(window.SteamUIStore?.WindowStore?.SteamUIWindows || [])].find(w => doc && w.BrowserWindow?.document === doc);
  if (!pcDialogHost(origin)?.desktop) return;
  e.preventDefault(); e.stopPropagation(); activate();
};
function PcSettingsButton({ children, onClick, selected, disabled, primary, label, current }) {
  const activate = disabled ? undefined : onClick, onKeyDown = pcPressKey(activate);
  return h(DFL.Focusable, {className:'cps-btn'+(selected?' selected':'')+(primary?' primary':''), role:'button', tabIndex:0,
    'aria-label':label || (typeof children === 'string' ? children : undefined), 'aria-disabled':!!disabled, 'aria-pressed':selected == null ? undefined : !!selected, 'aria-current':current ? 'page' : undefined,
    onClick:activate,onActivate:activate,onKeyDown}, children);
}
function usePcPlaytimeVisibility(rootRef, hidden) {
  useEffect(()=>{
    if(!hidden)return;
    const changed=new Map();
    const names=new Set(Object.values(I18N).flatMap(d=>[d.steam_stats?.[0],d.played]).filter(Boolean).map(x=>x.trim().toLowerCase()));
    const update=()=>{
      const doc=rootRef.current?.ownerDocument;
      if(!doc)return;
      for(const label of playBarStat(doc)?.labels||[]){
        if(!names.has(label.textContent.trim().toLowerCase()))continue;
        const cls=DFL.playSectionClasses?.GameStat;
        let node=(cls?label.closest('.'+cls):null)||label.parentElement?.parentElement;
        if(node?.parentElement?.classList.contains('tool-tip-source'))node=node.parentElement;
        if(node){if(!changed.has(node))changed.set(node,node.style.display);node.style.display='none';}
      }
    };
    const stop=activeInterval(update,800,()=>rootRef.current?.ownerDocument||uiDocument());
    return()=>{stop();for(const[node,value]of changed)if(node.style.display==='none')node.style.display=value;};
  },[hidden]);
}
async function publishPcSettings(settings) {
  pluginSettings = settings || {};
  publishContinueMusicSettings(pluginSettings);
  settingsListeners.forEach(f => { try { f(pluginSettings); } catch {} });
  applyLaunchNoticeSetting(!!pluginSettings.hide_launch_notice);
  applyHomeSetting(!!pluginSettings.home_installed_first);
  applyHomeLiveSetting(true); homeLiveRefresh();
}
async function enablePcMusic() {
  const installed = await resolvePcMediaJob(await call('install_ytdlp', true, false, 'theme'));
  if (!installed?.ok) return installed;
  const s1 = await call('set_setting','hub_music',true);
  if (s1?.write_error) return {ok:false,error:s1.write_error};
  const settings = await call('set_setting','home_music',true);
  if (settings?.write_error) return {ok:false,error:settings.write_error};
  await publishPcSettings(settings);
  if (viewing) { const target=viewing; refreshMediaLatest(target.appid,target.name || '',null,()=>true).then(() => sourceListeners.forEach(f=>f(target.appid))).catch(()=>{}); }
  return {ok:true,settings};
}
livePolicy = function(settings,power,home=false) {
  if (settings?.live_bg==='off' || (home&&settings?.home_live===false)) return 'off';
  return settings?.live_bg==='ac'&&!power?.ac?'off':'always';
};
refreshMediaLatest = async function(appid,name,source=null,alive=()=>true,force=false) {
  if (!alive() || uiBusy()) return {ok:false,deferred:'running'};
  return resolvePcMediaJob(await call('refresh_media',appid,name,false,source,force),alive,appid);
};
async function resolvePcMediaJob(result,alive=()=>true,appid=null) {
  const superseded=()=>({ok:false,deferred:'superseded'});
  if (!alive()) return superseded();
  if (!result?.pending || !result.job) return result;
  let mediaSignature='';
  const notify=()=>{
    for(const f of sourceListeners){if(!alive())return;f(appid);}
    if(alive())homeLiveRefresh();
  };
  for (let attempt=0;attempt<600;attempt++) {
    if(!alive())return superseded();
    const state=await call('media_job_status',result.job);
    if(!alive())return superseded();
    if (state?.done) { if(appid)notify(); return alive()?state.result:superseded(); }
    if (appid && attempt%2===0) {
      if(!alive())return superseded();
      const media=await call('get_pc_media_status',appid).catch(()=>null);
      if(!alive())return superseded();
      const next=JSON.stringify([media?.background?.file,media?.music?.file]);
      if(next!==mediaSignature){mediaSignature=next;notify();}
    }
    if(!alive())return superseded();
    await new Promise(resolve=>setTimeout(resolve,1500));
    if(!alive())return superseded();
  }
  return {ok:false,deferred:alive()?'timeout':'superseded'};
}

function PcCommunityCatalog({settings,update,toggle,button}) {
  const list=useCommunityCatalog(settings,update);
  return h(React.Fragment,null,toggle(t('catalog_title'),list.on,list.change,t('catalog_desc'),list.busy),
    list.on?h('div',{className:'cps-row'},h('div',{className:'cps-label',role:list.failed?'alert':'status'},h('small',null,list.text)),button(t('catalog_now'),list.check,list.busy?{disabled:true}:{})):null);
}
// Lines that "All games" can hide for every game at once.
const PC_CARD_RULES = { place:'story', objective:'story', achievements:'achievements' };
// The card of one game: every line is a row with its own toggle, and the details of the save also move up and down.
function PcGameCard({appid, name, prefs, settings, run, toggle, choices, button:B}) {
  const [layout,setLayout]=useState(null),[card,setCard]=useState({}),[failed,setFailed]=useState(false),[editing,setEditing]=useState('');
  const [label,setLabel]=useState(''),[value,setValue]=useState('');
  const fieldsRef=useRef(null),readGeneration=useRef(0);
  const mounted=useRef(true);
  const load=async()=>{
    const generation=++readGeneration.current;
    const [saved,fresh]=await Promise.allSettled([call('get_card_layout',appid),localizedCall('get_card',appid,name)]);
    if(!mounted.current||generation!==readGeneration.current)return;
    const layout=saved.status==='fulfilled'?saved.value:null,card=fresh.status==='fulfilled'?fresh.value:null;
    if(card)setCard(card);
    if(!layout?.sections||!card||typeof card!=='object'){setFailed(true);return;}
    setLayout(layout);setFailed(false);
  };
  useEffect(()=>{
    const read=()=>load().catch(()=>{if(mounted.current)setFailed(true);});
    const changed=id=>{if(id==null)read();};   // settings of the other device have arrived
    mounted.current=true;setLayout(null);setCard({});setFailed(false);read();sourceListeners.add(changed);
    return()=>{mounted.current=false;++readGeneration.current;sourceListeners.delete(changed);};
  },[appid]);
  const evidence=cardSettingsStatus({...card,appid},layout,settings,cardSettingsInstalled(appid),failed);
  const state=evidence!=='sfw'&&!failed&&!layout?'loading':evidence;
  const statusRow=h(CardSettingsStatus,{state,retry:()=>load().catch(()=>{if(mounted.current)setFailed(true);}),fields:()=>{
    const hidden=(card.available_facts||[]).find(f=>f.hidden||(card.display?.hidden_fact_ids||[]).includes(f.id));
    const key=card.display?.facts===false?'facts':card.display?.story===false||layout?.sections.place===false?'place'
      :layout?.sections.objective===false?'objective':hidden?'fact.'+hidden.id:'place';
    const node=[...(fieldsRef.current?.querySelectorAll?.('[data-card-fields]')||[])].find(n=>n.dataset.cardFields===key);
    node?.scrollIntoView?.({block:'nearest'});
    node?.querySelector?.('button:not(:disabled),[tabindex="0"]')?.focus?.();
  }});
  if(state==='sfw'||failed||!layout)return statusRow;
  const all=prefs?.effective||{},gone=all.hidden_fact_ids||[];
  // A line is on only when neither this game nor "All games" hides it.
  const on=key=>layout.sections[key]!==false&&all[PC_CARD_RULES[key]]!==false;
  const factOn=f=>!f.hidden&&!gone.includes(f.id)&&!(f.people&&all.characters===false);
  const facts=card.available_facts||[];
  const save=(work,own={})=>run(async()=>{
    for(const key of Object.keys(own))await call('set_card_preference',appid,key,own[key]);
    const stored=await work();
    if(stored&&!stored.sections)throw new Error(psText('card_layout_error'));
    await load();sourceListeners.forEach(f=>f(appid));
  });
  const store=(next,own)=>save(()=>call('set_card_layout',appid,next),own);
  const change=(action,id,v)=>store(cardLayoutChange(layout,action,id,v,facts.map(f=>f.id)));
  const own=(key,v)=>save(()=>null,{[key]:v});
  const setLine=(key,v)=>{
    // Switching a line on here also lifts the switch of "All games" for this game; its neighbour keeps the state it had.
    const sections={...layout.sections},lift={},rule=PC_CARD_RULES[key];
    if(v&&rule&&all[rule]===false){lift[rule]=true;for(const other in PC_CARD_RULES)if(PC_CARD_RULES[other]===rule)sections[other]=false;}
    sections[key]=v;return store({...layout,sections},lift);
  };
  const setFact=(f,v)=>{
    const lift={};
    if(v&&gone.includes(f.id))lift.hidden_fact_ids=gone.filter(id=>id!==f.id);
    if(v&&f.people&&all.characters===false)lift.characters=true;
    return store(cardLayoutChange(layout,'toggle',f.id,v),lift);
  };
  const line=key=>h('div',{'data-card-fields':key},toggle(psText('card_layout_'+key),on(key),v=>setLine(key,v)));
  const field=(f,i)=>h(React.Fragment,{key:f.id},h('div',{className:'cps-row','data-card-fields':'fact.'+f.id},
    h('div',{className:'cps-label'},f.label,f.value||f.inside?h('small',null,f.value||f.inside):null),
    h(DFL.Focusable,{className:'cps-line','flow-children':'row'},
      B(psText(factOn(f)?'on':'off'),()=>setFact(f,!factOn(f)),{selected:factOn(f),label:f.label+': '+psText(factOn(f)?'on':'off')}),
      B('\u2191',()=>change('move',f.id,-1),{disabled:i===0,label:f.label+': '+psText('card_layout_up')}),
      B('\u2193',()=>change('move',f.id,1),{disabled:i===facts.length-1,label:f.label+': '+psText('card_layout_down')}),
      f.custom?B(psText('note_edit'),()=>setEditing(x=>x===f.id?'':f.id),{selected:editing===f.id}):null)),
    f.custom&&editing===f.id?h(CustomCardFactEditor,{fact:f,busy:false,text:psText,save:v=>change('edit',f.id,v),remove:()=>change('remove',f.id),increment:n=>change('increment',f.id,n)}):null);
  // Place and goal exist only where a save can be read.
  const known=!!(facts.some(f=>!f.custom)||card.block||!on('place')||!on('objective'));
  const typed=set=>e=>set(typeof e==='string'?e:e?.target?.value||'');
  return h('div',{ref:fieldsRef,'data-field':'saved-fields'},statusRow,
    h(NoteEditor,{key:'note-'+appid,appid,pcStyle:true,text:psText}),
    known?line('place'):null,known?line('objective'):null,line('achievements'),
    on('achievements')?toggle(psText('latest_achievement'),all.latest_achievement!==false,v=>own('latest_achievement',v)):null,
    toggle(psText('playtime'),all.playtime!==false,v=>own('playtime',v)),
    toggle(psText('description'),all.description!==false,v=>own('description',v)),
    line('screenshot'),card.note||card.controls||layout.sections.note===false?line('note'):null,
    h('h3',null,psText('individual')),
    facts.length?h(React.Fragment,null,h('div',{'data-card-fields':'facts'},toggle(psText('facts'),all.facts!==false,v=>own('facts',v))),all.facts===false?null:h(React.Fragment,null,
      facts.some(f=>!f.custom)?choices(t('card_details'),card.card_details,cardDetailChoices(),v=>change('details',null,v),t('quick_preset_hint')):null,facts.map(field))):h('p',null,psText('no_facts')),
    layout.custom_facts.length<8?h(React.Fragment,null,h('h3',null,psText('card_layout_add')),
      h(DFL.TextField,{label:psText('card_layout_label'),value:label,maxLength:40,onChange:typed(setLabel)}),
      h(DFL.TextField,{label:psText('card_layout_value'),value,maxLength:60,onChange:typed(setValue)}),
      B(psText('card_layout_save'),async()=>{if(await change('add',null,{label:label.trim(),value})&&mounted.current){setLabel('');setValue('');}},label.trim()?{}:{disabled:true})):null,
    h(NonSteamAndCommunityControls,{key:'ns-'+appid,appid,name,pcStyle:true}),h(CollectSaveBundle,{appid}),
    h('div',{className:'cps-choices'},B(t('quick_reset_fields'),()=>save(async()=>{await call('reset_card_preferences',appid);return call('reset_card_layout',appid);}))));
}
function PcSettings({closeModal, initialSection='start', page=0, desktop: hostDesktop}) {
  useLanguage(); useViewing();
  const appid = page || currentAppId();
  // Opened from the banner of the ordinary window: only what changes something there. The rest is one button away in Big Picture.
  const desktop = useRef(hostDesktop ?? !!pcDialogHost()?.desktop).current;
  const name = appid ? window.appStore?.GetAppOverviewByAppID?.(appid)?.display_name || String(appid) : '';
  const [section,setSection]=useState(initialSection),[scope,setScope]=useState(appid?'game':'global');
  const [s,setS]=useState(null),[prefs,setPrefs]=useState(null),[status,setStatus]=useState(null),[themes,setThemes]=useState([]),[keyState,setKeyState]=useState(null);
  const [notice,setNotice]=useState(null),[busy,setBusy]=useState(false),[consent,setConsent]=useState(null),[movie,setMovie]=useState(startupMovieOn());
  const [report,setReport]=useState(null),[reportSaved,setReportSaved]=useState('');
  const mounted=useRef(true),busyRef=useRef(false),noticeEpochRef=useRef(0);
  const clearNotice=()=>{noticeEpochRef.current++;setNotice(null);};
  const showNotice=(epoch,kind,text)=>{
    if(mounted.current&&epoch===noticeEpochRef.current)setNotice({kind,text});
  };
  const refresh=async(epoch=noticeEpochRef.current)=>{
    const jobs=[call('get_settings'),call('get_card_preferences',appid || null),call('get_pc_media_status',appid || null),call('themes_list'),call('sgdb_status')];
    const results=await Promise.allSettled(jobs); if(!mounted.current)return;
    const setters=[setS,setPrefs,setStatus,setThemes,setKeyState];
    results.forEach((r,i)=>{if(r.status==='fulfilled')setters[i](r.value);else showNotice(epoch,'error',psText('error'));});
  };
  useEffect(()=>{mounted.current=true;refresh();return()=>{mounted.current=false;};},[appid,LANGUAGE]);
  useEffect(()=>{if(!['music','backgrounds'].includes(section))return;const timer=setInterval(()=>call('get_pc_media_status',appid||null).then(r=>mounted.current&&setStatus(r)).catch(()=>{}),3000);return()=>clearInterval(timer);},[section,appid]);
  const openSection=k=>{setSection(k);setConsent(null);setReport(null);clearNotice();};
  const run=async(fn)=>{
    if(busyRef.current)return false;
    busyRef.current=true;
    setBusy(true);
    clearNotice();
    const epoch=noticeEpochRef.current;
    try {
      const r=await fn(epoch);
      if(r?.status==='usable_old')throw new Error(psText('loader_old'));
      if(r?.ok===false)throw new Error(r.deferred?psText('paused'):psText('error'));
      await refresh(epoch);
      return true;
    } catch(e) {
      log('settings action',e);
      const text=Object.values(PC_SETTINGS_TEXT[LANGUAGE]||PC_SETTINGS_TEXT.en).includes(e?.message)?e.message:psText('error');
      showNotice(epoch,'error',text);
      return false;
    } finally {
      busyRef.current=false;
      if(mounted.current)setBusy(false);
    }
  };
  const update=(key,value)=>run(async()=>{const ns=await call('set_setting',key,value);if(ns?.write_error){const clean={...ns};delete clean.write_error;if(mounted.current)setS(clean);throw new Error(psText('error'));}await publishPcSettings(ns);if(mounted.current)setS(ns);});
  const pref=(key,value)=>run(async()=>{setPrefs(await call('set_card_preference',null,key,value));await publishPcSettings(await call('get_settings'));});
  const B=(label,fn,options={})=>h(PcSettingsButton,{onClick:fn,disabled:busy,...options},label);
  const note=text=>h('p',null,text);
  const toggle=(label,checked,fn,detail,disabled=false)=>h('div',{className:'cps-row'},h('div',{className:'cps-label'},label,detail?h('small',null,detail):null),B(psText(checked?'on':'off'),()=>fn(!checked),{selected:checked,disabled:disabled||busy,label:label+': '+psText(checked?'on':'off')}));
  const dependentToggle=(label,checked,fn,detail,...reasons)=>{
    const hints=reasons.filter(Boolean);
    return toggle(label,checked,fn,[detail,...hints].filter(Boolean).join(' '),hints.length>0);
  };
  const overviewRow=(title,detail,target)=>h('div',{className:'cps-row'},
    h('div',{className:'cps-label'},psText(title),h('small',null,detail)),
    B(psText(target),()=>openSection(target),{label:psText(title)+' · '+psText(target)}));
  const choices=(label,value,options,fn,detail)=>h('div',{className:'cps-row choices'},h('div',{className:'cps-label'},label,detail?h('small',null,detail):null),h(DFL.Focusable,{className:'cps-choices','flow-children':'row'},...options.map(([v,text])=>B(text,()=>fn(v),{key:String(v),selected:value===v}))));
  const scopePicker=()=>h(React.Fragment,null,h(DFL.Focusable,{className:'cps-choices cps-scope','flow-children':'row'},B(psText('defaults'),()=>setScope('global'),{selected:scope==='global'}),B(psText('this_game')+(name?' · '+name:''),()=>setScope('game'),{selected:scope==='game',disabled:!appid})),note(psText(scope==='game'?'game_detail':'card_detail')));
  const mediaState=kind=>{
    const info=status?.[kind] || {};
    const fallback=kind==='music'?(!s?.theme_music_consent||!s?.hub_music?'disabled':info.file?'ready':'waiting'):s?.live_bg==='off'?'disabled':info.file?'ready':'waiting';
    const labels={ready:'ready',downloading:kind==='music'?'music_preparing':'preparing',unavailable:kind==='music'?'music_missing':'unavailable',disabled:'disabled',setup_required:'music_off',deferred:'paused',waiting:'waiting',error:'error'};
    return h('div',{className:'cps-status',role:'status'},psText(labels[info.reason] || (PC_SETTINGS_TEXT.en[info.state] ? info.state : labels[info.state||fallback]) || 'waiting'),info.source?h('small',null,(info.source==='youtube'?'YouTube':'Steam')+(info.effective_quality?' · '+info.effective_quality+'p':'')):null);
  };
  const reportCall=async(...args)=>{const r=await call(...args);if(!r?.ok)throw new Error(t('report_failed',r?.error||'unavailable'));return r;};
  const collectReport=()=>run(async()=>{const r=await reportCall('preview_tester_report');if(mounted.current){setReportSaved('');setReport(r);}});
  const saveReport=()=>run(async()=>{const r=await reportCall('save_tester_report',report.token);if(mounted.current){setReport(null);setReportSaved(t('report_saved',r.folder,r.filename));}});
  let content=null;
  if(consent)content=h(React.Fragment,null,h('h2',null,psText('consent_title')),note(psText(consent==='music'?'consent_music':'consent_video')),
    status?.runtime?.download_bytes>0?note(psText('media_tools_download')+Math.ceil(status.runtime.download_bytes/1048576)+' '+psText('mb')+'.'):null,
    h(DFL.Focusable,{className:'cps-choices','flow-children':'row'},B(psText('allow'),()=>run(async()=>{
    const purpose=consent;setConsent(null);
    if(purpose==='music')return enablePcMusic();
    const r=await resolvePcMediaJob(await call('install_ytdlp',true,false,'youtube'),()=>mounted.current);if(r?.ok){const mf=await call('set_setting','media_fallback',true);if(mf?.write_error)return {ok:false,error:mf.write_error};await publishPcSettings(mf);}return r;
  }),{primary:true}),B(psText('cancel'),()=>setConsent(null))));
  else if(!s)content=section==='card'&&appid?h(CardSettingsStatus,{
    state:sfwSuppressed(appid,null,pluginSettings)?'sfw':notice?'unavailable':'loading',
    retry:()=>{clearNotice();refresh();}}):note(t('pc_loading'));
  else if(report)content=h(React.Fragment,null,h('h2',null,t('report_title')),note(t('report_privacy')),h(ReviewText,{text:report.preview}),
    h(DFL.Focusable,{className:'cps-choices','flow-children':'row'},B(t('report_save'),saveReport,{primary:true}),B(psText('cancel'),()=>setReport(null))));
  else if(section==='start')content=h(React.Fragment,null,h('h2',null,psText('intro')),note(psText('intro_detail')),
    h('div',{className:'cps-status'},'✓ '+psText('core_ready')),
    h('h3',null,psText('active_now')),
    overviewRow('start_universal',psText('ready')+' · '+psText('start_universal_detail'),'card'),
    overviewRow('desktop_window',psText(s.desktop_page!==false?'on':'off'),'backgrounds'),
    overviewRow('launch_curtain',psText(s.launch_curtain===true?'on':'off')+' · '+psText('optional'),'backgrounds'),
    desktop?null:overviewRow('automatic_music',psText(s.theme_music_consent&&(s.hub_music||s.home_music)?'music_ready':'setup_optional'),'music'),
    overviewRow('artwork_connections',keyState?.configured?psText('key_ready'):psText('optional')+' · '+psText('key_missing'),'connections'),
    h(UpdateRow),
    h('div',{className:'cps-row'},h('div',{className:'cps-label',role:'status'},h('small',null,reportSaved||t('report_description'))),B(t('report_collect'),collectReport)),
    desktop?note(psText('desktop_rest')):null);
  else if(section==='card')content=h(React.Fragment,null,h('h2',null,psText('card')),scopePicker(),
    scope==='game'&&appid?h(PcGameCard,{key:appid,appid,name,prefs,settings:s,run,toggle,choices,button:B}):h(React.Fragment,null,
      choices(t('card_details'),s.card_details||'main',cardDetailChoices(),v=>update('card_details',v),t('card_details_desc')),
      ...['story','facts','characters','achievements','latest_achievement','playtime','description'].map(k=>
        dependentToggle(psText(k),prefs?.global?.[k]!==false,v=>pref(k,v),null,
          k==='latest_achievement'&&prefs?.global?.achievements===false&&psText('needs_achievements'))),
      h('div',{className:'cps-choices'},B(psText('reset'),()=>run(async()=>{
        await call('reset_card_preferences',null);
        const saved=await call('set_setting','card_details','main');if(saved?.write_error)throw new Error(psText('error'));
        await publishPcSettings(await call('get_settings'));
      })))));
  else if(section==='backgrounds'){
    const needsDesktop=s.desktop_page===false&&psText('needs_desktop');
    const needsLive=s.live_bg==='off'&&psText('needs_live');
    const tidy=tidyAvailable();
    content=h(React.Fragment,null,h('h2',null,psText('backgrounds')),
      h('h3',null,psText('live')),
      toggle(psText('live'),s.live_bg!=='off',v=>update('live_bg',v?'always':'off'),psText('live_detail')),
      desktop?null:dependentToggle(psText('home_video'),s.home_live!==false,v=>update('home_live',v),psText('home_video_detail'),needsLive),
      choices(psText('quality'),s.media_quality||1080,[[720,'720p'],[1080,'1080p'],[2160,'4K']],v=>update('media_quality',v),psText('quality_detail')),
      toggle(psText('fallback'),!!s.media_fallback&&!!s.youtube_consent,v=>v&&!s.youtube_consent?setConsent('video'):update('media_fallback',v),psText('fallback_detail')),

      h('h3',null,psText('desktop_window')),
      toggle(t('desktop_page'),s.desktop_page!==false,v=>update('desktop_page',v),t('desktop_page_desc')+(desktop?' '+psText('desktop_page_back'):'')),
      dependentToggle(t('desktop_video'),s.desktop_video!==false,v=>update('desktop_video',v),t('desktop_video_desc'),needsDesktop,needsLive),
      dependentToggle(t('drive_filter'),s.desktop_drive_filter!==false,v=>update('desktop_drive_filter',v),t('drive_filter_desc'),needsDesktop),
      dependentToggle(t('desktop_tidy'),s.desktop_tidy===true,v=>update('desktop_tidy',v),
        tidy?t('desktop_tidy_desc'):null,!tidy&&t('desktop_tidy_unsupported'),needsDesktop),

      h('h3',null,psText('launch_curtain')),
      toggle(psText('launch_curtain'),s.launch_curtain===true,v=>update('launch_curtain',v),psText('launch_curtain_detail')),
      s.launch_curtain===true?h('div',{className:'cps-choices'},B(psText('launch_curtain_test'),()=>run(async epoch=>{
        const r=await _pcTestLaunchCurtain(desktop);
        if(!r?.ok||r.started!==true)throw new Error(psText('error'));
        showNotice(epoch,'info',psText('launch_curtain_tested'));
        return r;
      }))):null,

      appid?h(React.Fragment,null,h('h3',null,psText('this_game')+' · '+name),
        choices(psText('mode'),viewing?.appid===appid?viewing.mode:s.game_bg?.[appid]||'auto',[['auto',psText('automatic')],['image',psText('still')],...sceneOptions(viewing?.appid===appid?viewing.media:null).map(o=>[o.data,o.label]),['steam',psText('native')]],v=>run(async()=>{const res=await call('set_game_bg',appid,v);if(!res)throw new Error(psText('error'));bgListeners.forEach(f=>f(appid,v));})),
        h(ScenePacks,{appid,media:viewing?.appid===appid?viewing.media:null,Button:PcSettingsButton}),
        viewing?.appid===appid&&String(viewing.mode||'').startsWith('scene:')?null:mediaState('background'),
        B(psText('request'),()=>run(async()=>{const r=await refreshMediaLatest(appid,name,null,()=>mounted.current);sourceListeners.forEach(f=>f(appid));return r;}))):null,

      h('h3',null,psText('storage_heading')),
      choices(psText('cache'),s.disk_limit_gb||2,[2,4,8,16,64].map(v=>[v,v+' '+psText('gb')]),v=>update('disk_limit_gb',v),psText('cache_detail')),
      h('div',{className:'cps-row'},h('div',{className:'cps-label'},psText('storage')+': '+Math.round((status?.bytes||0)/1048576)+' '+psText('mb'),h('small',null,psText('clear_detail'))),B(psText('clear'),()=>run(async()=>{const r=await call('clear_media_cache');homeLiveRefresh();sourceListeners.forEach(f=>f(appid));return r;}))));
  }
  else if(section==='music')content=h(React.Fragment,null,h('h2',null,psText('music')),note(psText('music_detail')),
    !s.theme_music_consent?B(psText('enable_music'),()=>setConsent('music'),{primary:true}):h(React.Fragment,null,
      toggle(psText('music_card'),s.hub_music!==false,v=>update('hub_music',v)),toggle(psText('music_home'),s.home_music!==false,v=>update('home_music',v)),
      choices(psText('volume'),Math.round((s.music_volume??.4)*100),[0,20,40,60,80,100].map(v=>[v,v+'%']),v=>update('music_volume',v/100))),
    s.theme_music_consent?h('div',{className:'cps-choices'},B(psText('loader_update'),()=>run(async()=>resolvePcMediaJob(await call('update_music_loader',true,false)))),status?.rollback_available?B(psText('loader_rollback'),()=>run(async()=>resolvePcMediaJob(await call('update_music_loader',true,true)))):null):null,
    appid?h(React.Fragment,null,h('h3',null,name),mediaState('music'),h('div',{className:'cps-choices'},B(psText('choose_track'),()=>openMusicPicker(appid)),B(psText('refresh'),()=>run(async()=>{const r=await refreshMediaLatest(appid,name,null,()=>mounted.current,true);sourceListeners.forEach(f=>f(appid));return r;})))):null);
  else if(section==='library')content=h(React.Fragment,null,h('h2',null,psText('library')),
    desktop?null:dependentToggle(psText('tabs'),s.library_tabs===true,v=>update('library_tabs',v),psText('tabs_detail'),otherTabMaster()&&psText('tabs_managed')),
    desktop?null:toggle(psText('installed'),!!s.home_installed_first,v=>update('home_installed_first',v),psText('home_installed_first_detail')),
    toggle(psText('universal_steam_facts'),s.universal_steam_facts!==false,v=>update('universal_steam_facts',v),t('universal_facts_desc')),
    typeof useCommunityCatalog==='function'?h(PcCommunityCatalog,{settings:s,update,toggle,button:B}):null,
    toggle(psText('sfw_mode'),s.sfw_mode===true,v=>update('sfw_mode',v),psText('sfw_mode_detail')),
    appid?toggle(psText('sfw_hide_game'),(s.sfw_hidden_appids||[]).some(id=>String(id)===String(appid)),v=>update('sfw_hidden_appids',v?[...new Set([...(s.sfw_hidden_appids||[]),appid])]:(s.sfw_hidden_appids||[]).filter(id=>String(id)!==String(appid))),psText('sfw_hide_game_detail')):null,
    typeof ProfileSyncControls==='function'?h(ProfileSyncControls,{pcStyle:true}):null);
  else if(section==='appearance')content=h(React.Fragment,null,h('h2',null,psText('appearance')),
    toggle(psText('rounded'),!!themes.find(x=>x.name==='Round')?.active,v=>run(async()=>setThemes(await call('themes_set','Round',null,v)))),
    choices(psText('glyphs'),s.pc_glyphs||'owner',pcControllerChoices(),v=>update('pc_glyphs',v),psText('glyph_detail')),
    PC_CONTROLLER_FAMILIES.includes(s.pc_glyphs)?h('div',{className:'cps-choices','aria-label':psText('glyph_preview')},...['a','b','x','y','back','start','lb','rb','lt','rt'].map(k=>h('img',{key:k,alt:k.toUpperCase(),src:pcControllerGlyph('https://steamloopback.host/steaminputglyphs/xbox_button_'+k+'.svg',s.pc_glyphs),style:{width:32,height:32}}))):null,
    choices(psText('pads'),s.pc_pads||'owner',pcControllerChoices(),v=>update('pc_pads',v),psText('pads_detail')),
    toggle(psText('movie'),movie,v=>run(async()=>setMovie(await setStartupMovie(v)))),
    h('div',{className:'cps-row'},h('div',{className:'cps-label'},psText('advanced'),h('small',null,psText('advanced_detail'))),B(psText('settings'),openThemes)));
  else if(section==='connections')content=h(React.Fragment,null,h('h2',null,psText('connections')),
    typeof TrophySettingsControls==='function'?h(TrophySettingsControls,{settings:s,update,pcStyle:true}):null,
    h(TekkenWavuSettings,{settings:s,update,text:psText}),
    h('h3',null,psText('artwork')),note(psText('artwork_detail')),h('div',{className:'cps-status'},psText(keyState?.configured?'key_ready':'key_missing')),
    h('div',{className:'cps-choices'},B(psText('api_page'),()=>DFL.Navigation.NavigateToExternalWeb('https://www.steamgriddb.com/profile/preferences/api')),
      B(psText('art_picker'),()=>openArtPicker(appid||0),{disabled:!appid})),
    appid?null:note(psText('art_needs_game')));
  return h(DFL.ModalRoot,{closeModal,onCancel:closeModal,bAllowFullSize:true},h('style',null,PC_SETTINGS_CSS),
    h(DFL.Focusable,{className:'cps','flow-children':'column',onCancelButton:closeModal},
      h('div',{className:'cps-header'},h('div',{className:'cps-brand'},'Continue?'),h('div',{className:'cps-sub'},psText('settings'))),
      h(DFL.Focusable,{className:'cps-layout','flow-children':'row'},
        h(DFL.Focusable,{className:'cps-nav','flow-children':'column'},...['start','library','card','backgrounds','music','appearance','connections'].filter(k=>!desktop||(k!=='music'&&k!=='appearance')).map(k=>B(psText(k),()=>openSection(k),{key:k,selected:section===k,current:section===k}))),
        h(DFL.Focusable,{className:'cps-content','flow-children':'column'},content,notice?h('div',notice.kind==='error'
          ?{className:'cps-status error',role:'alert'}:{className:'cps-status',role:'status'},notice.text):null,busy?h('div',{className:'cps-status busy',role:'status'},psText('preparing')):null)),
      h('div',{className:'cps-footer'},h('small',null,psText('info'),h('br'),'Continue? by Doctor_Nerd — github.com/Alexsander720/continue'),B(psText('back'),closeModal,{disabled:false}))));
}

Object.assign(PC_SETTINGS_TEXT["en"], {launch_curtain:"Smooth start of a game",launch_curtain_detail:"The background of the card fades into the game, so the desktop does not flash in between.",launch_curtain_test:"Test transition",launch_curtain_tested:"The test transition has started."});
Object.assign(PC_SETTINGS_TEXT["ru"], {launch_curtain:"Плавный переход в игру",launch_curtain_detail:"Фон карточки плавно сменяется игрой, рабочий стол между ними не мелькает.",launch_curtain_test:"Проверить переход",launch_curtain_tested:"Пробный переход запущен."});
Object.assign(PC_SETTINGS_TEXT["uk"], {launch_curtain:"Плавний перехід у гру",launch_curtain_detail:"Тло картки плавно змінюється грою, робочий стіл між ними не блимає.",launch_curtain_test:"Перевірити перехід",launch_curtain_tested:"Пробний перехід запущено."});
Object.assign(PC_SETTINGS_TEXT["de"], {launch_curtain:"Sanfter Übergang ins Spiel",launch_curtain_detail:"Der Hintergrund der Karte geht in das Spiel über, der Desktop blitzt dazwischen nicht auf.",launch_curtain_test:"Übergang testen",launch_curtain_tested:"Der Probeübergang läuft."});
Object.assign(PC_SETTINGS_TEXT["es"], {launch_curtain:"Paso suave al juego",launch_curtain_detail:"El fondo de la tarjeta se funde con el juego y el escritorio no aparece entre medias.",launch_curtain_test:"Probar transición",launch_curtain_tested:"La transición de prueba ha empezado."});
Object.assign(PC_SETTINGS_TEXT["pt-br"], {launch_curtain:"Passagem suave para o jogo",launch_curtain_detail:"O fundo do cartão dá lugar ao jogo aos poucos, sem o desktop piscar no meio.",launch_curtain_test:"Testar transição",launch_curtain_tested:"A transição de teste começou."});
Object.assign(PC_SETTINGS_TEXT["zh-cn"], {launch_curtain:"平滑进入游戏",launch_curtain_detail:"卡片背景平滑过渡到游戏画面，中间不会闪现桌面。",launch_curtain_test:"测试过渡效果",launch_curtain_tested:"测试过渡已开始。"});
