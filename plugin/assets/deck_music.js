// Standalone Deck additions. The export inserts this inside the existing bundle.
const DM_TEXT = {
  en:{music:'Music',enable:'Enable automatic music',detail:'Set up once. Themes are prepared when you open games. Short audio downloads can run on battery; video preparation waits for charging.',consent:'Download optional media tools (about 174 MiB plus yt-dlp) into Continue?, then find themes on YouTube. No account is needed. Continue? does not change SteamOS.',card:'On the game page',home:'On Home',volume:'Music volume',game:'This game',auto:'Automatic theme',none:'No music',retry:'Try again',update:'Update music downloader',rollback:'Restore previous downloader',setup_required:'Music needs setup',preparing:'Preparing music…',waiting:'The theme will be prepared when you open a game',ready:'Theme ready',disabled:'Music disabled',error:'Could not prepare the theme. Try again or update the downloader.',busy:'Preparation is already running',deferred:'Waiting: close the game or charge the battery above 15%.',failed:'Setup failed. Try again when your connection is available.',version:'Downloader',note:'Global settings. “This game” changes only the open game.'},
  ru:{music:'Музыка',enable:'Включить автоматическую музыку',detail:'Настрой один раз. Темы готовятся при открытии игр. Короткое аудио загружается и на батарее; видео готовится при зарядке.',consent:'Скачать инструменты медиа (около 174 МиБ плюс yt-dlp) в папку Continue?, затем искать темы на YouTube. Аккаунт не нужен. SteamOS не изменяется.',card:'На странице игры',home:'На главной',volume:'Громкость музыки',game:'Эта игра',auto:'Автоматическая тема',none:'Без музыки',retry:'Попробовать ещё раз',update:'Обновить загрузчик музыки',rollback:'Вернуть прежний загрузчик',setup_required:'Музыку нужно настроить',preparing:'Готовлю музыку…',waiting:'Тема подготовится при открытии игры',ready:'Тема готова',disabled:'Музыка выключена',error:'Не удалось подготовить тему. Повтори попытку или обнови загрузчик.',busy:'Подготовка уже идёт',deferred:'Ожидание: закрой игру или заряди батарею выше 15%.',failed:'Настройка не завершилась. Повтори при доступном интернете.',version:'Загрузчик',note:'Общие настройки. «Эта игра» меняет только открытую игру.'},
  uk:{music:'Музика',enable:'Увімкнути автоматичну музику',detail:'Налаштуй один раз. Теми готуються під час відкриття ігор. Коротке аудіо завантажується й від батареї; відео готується під час заряджання.',consent:'Завантажити інструменти медіа (близько 174 МіБ плюс yt-dlp) у папку Continue?, потім шукати теми на YouTube. Обліковий запис не потрібен. SteamOS не змінюється.',card:'На сторінці гри',home:'На головній',volume:'Гучність музики',game:'Ця гра',auto:'Автоматична тема',none:'Без музики',retry:'Спробувати ще раз',update:'Оновити завантажувач музики',rollback:'Повернути попередній завантажувач',setup_required:'Музику потрібно налаштувати',preparing:'Готую музику…',waiting:'Тема підготується під час відкриття гри',ready:'Тема готова',disabled:'Музику вимкнено',error:'Не вдалося підготувати тему. Повтори спробу або онови завантажувач.',busy:'Підготовка вже триває',deferred:'Очікування: закрий гру або заряди батарею вище 15%.',failed:'Налаштування не завершено. Повтори за доступного інтернету.',version:'Завантажувач',note:'Загальні налаштування. «Ця гра» змінює лише відкриту гру.'}
};
function dm(key) { return DM_TEXT[LANGUAGE]?.[key] || DM_TEXT.en[key] || key; }
DM_TEXT.en.disable='Disable automatic music';DM_TEXT.ru.disable='Выключить автоматическую музыку';DM_TEXT.uk.disable='Вимкнути автоматичну музику';
DM_TEXT.en.detail='First setup: ~180 MB, about half a minute; connect the charger at 30% battery or below. Themes download on battery; video preparation needs charging.';
DM_TEXT.ru.detail='Первая настройка ~180 МБ, около полуминуты; при заряде 30% и ниже подключи зарядку. Темы загружаются на батарее; видео готовится при зарядке.';
DM_TEXT.uk.detail='Перше налаштування ~180 МБ, близько пів хвилини; за заряду 30% і нижче підключи зарядку. Теми завантажуються від батареї; відео готується під час заряджання.';
DM_TEXT.en.consent=DM_TEXT.en.detail+' Download optional media tools into Continue?, then find themes on YouTube. No account is needed. SteamOS stays unchanged.';
DM_TEXT.ru.consent=DM_TEXT.ru.detail+' Скачать инструменты медиа в папку Continue?, затем искать темы на YouTube. Аккаунт не нужен. SteamOS не изменяется.';
DM_TEXT.uk.consent=DM_TEXT.uk.detail+' Завантажити інструменти медіа у папку Continue?, потім шукати теми на YouTube. Обліковий запис не потрібен. SteamOS не змінюється.';
DM_TEXT.en.charging_required='Music setup needs more than 30% battery or a connected charger. Close the game first.';
DM_TEXT.ru.charging_required='Для настройки музыки нужен заряд выше 30% или подключённая зарядка. Сначала закрой игру.';
DM_TEXT.uk.charging_required='Для налаштування музики потрібен заряд вище 30% або підключена зарядка. Спочатку закрий гру.';
DM_TEXT.en.python3_required='Music needs system Python 3. Restore Python 3 in SteamOS, then try again.';
DM_TEXT.ru.python3_required='Для музыки нужен системный Python 3. Восстанови Python 3 в SteamOS и повтори попытку.';
DM_TEXT.uk.python3_required='Для музики потрібен системний Python 3. Віднови Python 3 у SteamOS і повтори спробу.';

DM_TEXT.en.youtube_blocked='YouTube temporarily declined the request; try again later.';
DM_TEXT.ru.youtube_blocked='YouTube временно отклонил запрос; повтори позже.';
DM_TEXT.uk.youtube_blocked='YouTube тимчасово відхилив запит; спробуй пізніше.';
Object.assign(DM_TEXT.en,{"youtube_blocked": "YouTube temporarily declined the request; try again later.", "theme_no_candidate": "No theme found. Try again later.", "theme_title_filtered": "Search results did not match this game. Try again later.", "theme_timeout": "Theme preparation timed out. Try again.", "theme_encode_failed": "Could not process the audio. Try again or repair the media tools.", "theme_format_unavailable": "No compatible audio format is available. Try again later or update the downloader.", "theme_network_error": "Could not connect to the music source. Check your connection and try again.", "theme_download_failed": "The music source returned an unknown download error. Try again later."});
Object.assign(DM_TEXT.ru,{"youtube_blocked": "YouTube временно отклонил запрос; повтори позже.", "theme_no_candidate": "Тема не найдена. Повтори позже.", "theme_title_filtered": "Результаты поиска не совпали с игрой. Повтори позже.", "theme_timeout": "Время подготовки музыки истекло. Повтори попытку.", "theme_encode_failed": "Не удалось обработать аудио. Повтори попытку или восстанови инструменты медиа.", "theme_format_unavailable": "Совместимый формат аудио недоступен. Повтори позже или обнови загрузчик.", "theme_network_error": "Не удалось подключиться к источнику музыки. Проверь интернет и повтори попытку.", "theme_download_failed": "Источник музыки вернул неизвестную ошибку загрузки. Повтори позже."});
Object.assign(DM_TEXT.uk,{"youtube_blocked": "YouTube тимчасово відхилив запит; спробуй пізніше.", "theme_no_candidate": "Тему не знайдено. Спробуй пізніше.", "theme_title_filtered": "Результати пошуку не відповідають грі. Спробуй пізніше.", "theme_timeout": "Час підготовки музики минув. Спробуй знову.", "theme_encode_failed": "Не вдалося обробити аудіо. Спробуй знову або віднови інструменти медіа.", "theme_format_unavailable": "Сумісний формат аудіо недоступний. Спробуй пізніше або онови завантажувач.", "theme_network_error": "Не вдалося підключитися до джерела музики. Перевір інтернет і спробуй знову.", "theme_download_failed": "Джерело музики повернуло невідому помилку завантаження. Спробуй пізніше."});

DM_TEXT.en.theme_file_busy='The audio file is in use. Close its other player and try again.';
DM_TEXT.ru.theme_file_busy='Аудиофайл занят. Закрой другой плеер и повтори попытку.';
DM_TEXT.uk.theme_file_busy='Аудіофайл зайнятий. Закрий інший програвач і спробуй знову.';
DM_TEXT.de={
  music:'Musik',enable:'Automatische Musik aktivieren',disable:'Automatische Musik deaktivieren',
  detail:'Ersteinrichtung: ~180 MB, etwa eine halbe Minute; bei 30% Akku oder weniger das Ladegerät anschließen. Themen werden im Akkubetrieb geladen; Videovorbereitung benötigt Netzbetrieb.',
  card:'Auf der Spielseite',home:'Auf der Startseite',volume:'Musiklautstärke',game:'Dieses Spiel',auto:'Automatisches Thema',none:'Keine Musik',
  retry:'Erneut versuchen',update:'Musik-Downloader aktualisieren',rollback:'Vorherigen Downloader wiederherstellen',
  setup_required:'Musik muss eingerichtet werden',preparing:'Musik wird vorbereitet…',waiting:'Das Thema wird vorbereitet, sobald du ein Spiel öffnest',
  ready:'Thema bereit',disabled:'Musik deaktiviert',error:'Thema konnte nicht vorbereitet werden. Versuche es erneut oder aktualisiere den Downloader.',
  busy:'Vorbereitung läuft bereits',deferred:'Warten: Schließe das Spiel oder lade den Akku über 15%.',failed:'Einrichtung fehlgeschlagen. Versuche es erneut, sobald eine Verbindung besteht.',
  version:'Downloader',note:'Globale Einstellungen. „Dieses Spiel“ ändert nur das geöffnete Spiel.',
  charging_required:'Für die Musikeinrichtung sind mehr als 30% Akku oder ein angeschlossenes Ladegerät nötig. Schließe zuerst das Spiel.',
  python3_required:'Für Musik wird das System-Python 3 benötigt. Stelle Python 3 in SteamOS wieder her und versuche es erneut.',
  youtube_blocked:'YouTube hat die Anfrage vorübergehend abgelehnt; versuche es später erneut.',
  theme_no_candidate:'Kein Thema gefunden. Versuche es später erneut.',
  theme_title_filtered:'Die Suchergebnisse passen nicht zu diesem Spiel. Versuche es später erneut.',
  theme_timeout:'Zeitüberschreitung bei der Themenvorbereitung. Versuche es erneut.',
  theme_encode_failed:'Audio konnte nicht verarbeitet werden. Versuche es erneut oder repariere die Medien-Tools.',
  theme_format_unavailable:'Kein kompatibles Audioformat verfügbar. Versuche es später erneut oder aktualisiere den Downloader.',
  theme_network_error:'Keine Verbindung zur Musikquelle möglich. Prüfe deine Verbindung und versuche es erneut.',
  theme_download_failed:'Die Musikquelle hat einen unbekannten Downloadfehler gemeldet. Versuche es später erneut.',
  theme_file_busy:'Die Audiodatei wird verwendet. Schließe den anderen Player und versuche es erneut.'
};
DM_TEXT.de.consent=DM_TEXT.de.detail+' Optionale Medien-Tools in Continue? herunterladen und dann Themen auf YouTube suchen. Kein Konto nötig. SteamOS bleibt unverändert.';
DM_TEXT.es={
  music:'Música',enable:'Activar música automática',disable:'Desactivar música automática',
  detail:'Configuración inicial: ~180 MB, alrededor de medio minuto; conecta el cargador con 30% de batería o menos. Los temas se descargan con batería; la preparación de vídeo requiere carga.',
  card:'En la página del juego',home:'En Inicio',volume:'Volumen de música',game:'Este juego',auto:'Tema automático',none:'Sin música',
  retry:'Reintentar',update:'Actualizar descargador de música',rollback:'Restaurar descargador anterior',
  setup_required:'La música requiere configuración',preparing:'Preparando música…',waiting:'El tema se preparará cuando abras un juego',
  ready:'Tema listo',disabled:'Música desactivada',error:'No se pudo preparar el tema. Inténtalo de nuevo o actualiza el descargador.',
  busy:'La preparación ya está en curso',deferred:'En espera: cierra el juego o carga la batería por encima del 15%.',failed:'Error de configuración. Inténtalo de nuevo cuando tengas conexión.',
  version:'Descargador',note:'Ajustes globales. «Este juego» cambia solo el juego abierto.',
  charging_required:'La configuración de música necesita más del 30% de batería o un cargador conectado. Cierra primero el juego.',
  python3_required:'La música necesita Python 3 del sistema. Restaura Python 3 en SteamOS e inténtalo de nuevo.',
  youtube_blocked:'YouTube rechazó temporalmente la solicitud; inténtalo más tarde.',
  theme_no_candidate:'No se encontró ningún tema. Inténtalo más tarde.',
  theme_title_filtered:'Los resultados de búsqueda no coinciden con este juego. Inténtalo más tarde.',
  theme_timeout:'Se agotó el tiempo al preparar el tema. Inténtalo de nuevo.',
  theme_encode_failed:'No se pudo procesar el audio. Inténtalo de nuevo o repara las herramientas multimedia.',
  theme_format_unavailable:'No hay ningún formato de audio compatible disponible. Inténtalo más tarde o actualiza el descargador.',
  theme_network_error:'No se pudo conectar con la fuente de música. Comprueba tu conexión e inténtalo de nuevo.',
  theme_download_failed:'La fuente de música devolvió un error de descarga desconocido. Inténtalo más tarde.',
  theme_file_busy:'El archivo de audio está en uso. Cierra el otro reproductor e inténtalo de nuevo.'
};
DM_TEXT.es.consent=DM_TEXT.es.detail+' Descarga herramientas multimedia opcionales en Continue? y busca temas en YouTube. No requiere cuenta. SteamOS no se modifica.';
DM_TEXT['pt-br']={
  music:'Música',enable:'Ativar música automática',disable:'Desativar música automática',
  detail:'Configuração inicial: ~180 MB, cerca de meio minuto; conecte o carregador com 30% de bateria ou menos. Temas baixam na bateria; o preparo de vídeo exige carregador.',
  card:'Na página do jogo',home:'Na tela inicial',volume:'Volume da música',game:'Este jogo',auto:'Tema automático',none:'Sem música',
  retry:'Tentar novamente',update:'Atualizar baixador de música',rollback:'Restaurar baixador anterior',
  setup_required:'A música precisa ser configurada',preparing:'Preparando música…',waiting:'O tema será preparado quando você abrir um jogo',
  ready:'Tema pronto',disabled:'Música desativada',error:'Não foi possível preparar o tema. Tente novamente ou atualize o baixador.',
  busy:'A preparação já está em andamento',deferred:'Aguardando: feche o jogo ou carregue a bateria acima de 15%.',failed:'Falha na configuração. Tente novamente quando houver conexão.',
  version:'Baixador',note:'Configurações globais. “Este jogo” altera apenas o jogo aberto.',
  charging_required:'A configuração de música precisa de mais de 30% de bateria ou carregador conectado. Feche o jogo primeiro.',
  python3_required:'A música precisa do Python 3 do sistema. Restaure o Python 3 no SteamOS e tente novamente.',
  youtube_blocked:'O YouTube recusou a solicitação temporariamente; tente novamente mais tarde.',
  theme_no_candidate:'Nenhum tema encontrado. Tente novamente mais tarde.',
  theme_title_filtered:'Os resultados da busca não correspondem a este jogo. Tente novamente mais tarde.',
  theme_timeout:'Tempo esgotado ao preparar o tema. Tente novamente.',
  theme_encode_failed:'Não foi possível processar o áudio. Tente novamente ou repare as ferramentas de mídia.',
  theme_format_unavailable:'Nenhum formato de áudio compatível está disponível. Tente novamente mais tarde ou atualize o baixador.',
  theme_network_error:'Não foi possível conectar à fonte de música. Verifique sua conexão e tente novamente.',
  theme_download_failed:'A fonte de música retornou um erro de download desconhecido. Tente novamente mais tarde.',
  theme_file_busy:'O arquivo de áudio está em uso. Feche o outro reprodutor e tente novamente.'
};
DM_TEXT['pt-br'].consent=DM_TEXT['pt-br'].detail+' Baixe ferramentas de mídia opcionais no Continue? e busque temas no YouTube. Não precisa de conta. O SteamOS permanece inalterado.';
DM_TEXT['zh-cn']={
  music:'音乐',enable:'启用自动音乐',disable:'停用自动音乐',
  detail:'首次设置约 ~180 MB，耗时约半分钟；电量 30% 及以下时请连接充电器。主题音频可在电池下下载；视频准备需要充电。',
  card:'在游戏页面',home:'在主页',volume:'音乐音量',game:'此游戏',auto:'自动主题',none:'无音乐',
  retry:'重试',update:'更新音乐下载器',rollback:'恢复上一版下载器',
  setup_required:'需要设置音乐',preparing:'正在准备音乐…',waiting:'打开游戏时将自动准备主题音乐',
  ready:'主题已就绪',disabled:'音乐已停用',error:'无法准备主题音乐。请重试或更新下载器。',
  busy:'准备任务已在运行中',deferred:'等待中：请关闭游戏或将电量充至 15% 以上。',failed:'设置失败。请在网络可用时重试。',
  version:'下载器',note:'全局设置。“此游戏”仅更改当前打开的游戏。',
  charging_required:'音乐设置需要电量高于 30% 或已连接充电器。请先关闭游戏。',
  python3_required:'音乐功能需要系统 Python 3。请在 SteamOS 中恢复 Python 3 后重试。',
  youtube_blocked:'YouTube 暂时拒绝了请求；请稍后重试。',
  theme_no_candidate:'未找到匹配的主题音乐。请稍后重试。',
  theme_title_filtered:'搜索结果与此游戏不匹配。请稍后重试。',
  theme_timeout:'主题准备超时。请重试。',
  theme_encode_failed:'无法处理音频。请重试或修复媒体工具。',
  theme_format_unavailable:'没有可用的兼容音频格式。请稍后重试或更新下载器。',
  theme_network_error:'无法连接到音乐源。请检查网络连接后重试。',
  theme_download_failed:'音乐源返回了未知的下载错误。请稍后重试。',
  theme_file_busy:'音频文件正在使用中。请关闭其他播放器后重试。'
};
DM_TEXT['zh-cn'].consent=DM_TEXT['zh-cn'].detail+' 将可选媒体工具下载到 Continue?，然后在 YouTube 上查找主题音乐。无需账号，不会修改 SteamOS。';
for (const [_l,_m] of Object.entries({en:'Hidden while Safe / Stream mode is enabled.',ru:'Скрыто, пока включён режим безопасности / стрима.',uk:'Приховано, поки ввімкнено режим безпеки / стриму.',de:'Ausgeblendet, solange der Safe-/Stream-Modus aktiv ist.',es:'Oculto mientras el modo seguro / stream está activado.','pt-br':'Oculto enquanto o modo seguro / stream está ativado.','zh-cn':'安全 / 直播模式开启时已隐藏。'})) { if (DM_TEXT[_l]) DM_TEXT[_l].sfw_hidden=_m; }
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
    let alive=true,player=null,file=null,generation=0,enabled=false;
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
          const name=window.appStore?.GetAppOverviewByAppID?.(Number(appid))?.display_name||'';
          if(IS_LINUX)await prepareDeckTheme(appid,name,false,valid);
          else await refreshMediaLatest(appid,name,null,valid);
          if(valid())return refresh(appid);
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
      if(!enabled){++generation;player?.close();player=null;file=null;return;}
      if(player)player.setVolume(next.music_volume??.4,200);
      else if(!wasEnabled)refresh(appid,true);
    };
    applyRef.current=apply;settingsListeners.add(apply);sourceListeners.add(refresh);
    const unsubscribe=subscribeContinueMusicSettings(apply);
    apply(settingsRef.current);
    return ()=>{alive=false;++generation;unsubscribe();settingsListeners.delete(apply);sourceListeners.delete(refresh);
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
  const refresh=async()=>{
    const [s,st]=await Promise.all([call('get_settings'),call('get_deck_music_status',target||null)]);
    if(mounted.current){setSettings(s);setStatus(st);}
  };
  useEffect(()=>{mounted.current=true;refresh().catch(()=>{});const timer=setInterval(()=>refresh().catch(()=>{}),2500);
    return ()=>{mounted.current=false;clearInterval(timer);};},[target]);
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
