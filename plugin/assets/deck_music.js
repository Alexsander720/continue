// Standalone Deck additions. The export inserts this inside the existing bundle.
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
