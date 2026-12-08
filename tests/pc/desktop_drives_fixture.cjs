// In-memory Steam library (AppFilter prototypes, collections, install folders) + bridge for the drive filter.
config => {
  window.__fixture = config;
  window.__setCalls = [];
  class BaseFilter {
    constructor() { this.m_filterSpec = {}; this.search = ''; }
    MatchesImpl(app) { return !this.search || app.name.includes(this.search); }
    MatchesScoredImpl(app) { return this.MatchesImpl(app) ? 1 : 0; }
    get hash() { return 7; }
    get bIsEmpty() { return !this.search; }
    Reset() { this.search = ''; }
    ClearFilter() { this.search = ''; }
    Matches(app) { return this.MatchesImpl(app); }
  }
  class DesktopFilter extends BaseFilter {}
  window.__BaseFilter = BaseFilter;
  // Minimal synchronous MobX atom protocol: a reaction that observes multiple atoms
  // runs once for each notification unless the caller batches or chooses one atom.
  const mobx=Symbol('mobx fixture');
  window.__reactions=0;
  class Atom {
    constructor(){this.readers=new Set();}
    reportObserved(){if(window.__reaction)this.readers.add(window.__reaction);}
    reportChanged(){for(const f of this.readers)f();}
  }
  window.__originalDescriptors = Object.fromEntries(['MatchesImpl', 'MatchesScoredImpl', 'hash', 'bIsEmpty', 'Reset', 'ClearFilter']
    .map(name => [name, Object.getOwnPropertyDescriptor(BaseFilter.prototype, name)]));
  const filters = {current: new DesktopFilter(), gamepad: new DesktopFilter(), vr: new DesktopFilter(), clone: new DesktopFilter(), collection: new DesktopFilter()};
  window.__filters = filters;
  for(const f of Object.values(filters)){
    const atom=new Atom(); f.m_filterSpec[mobx]={keysAtom_:atom};
    f[mobx]={values_:new Map([['m_filterSpec',atom]])};
  }
  const apps = [
    {appid: 10, name: 'Alpha', app_type: 1},
    {appid: 20, name: 'Beta', app_type: 1},
    {appid: 30, name: 'Gamma', app_type: 1},
    {appid: 2147483649, name: 'Shortcut', app_type: 1073741824, local_per_client_data: {installed: true}},
    {appid: 2147483650, name: 'Remote', app_type: 1073741824, local_per_client_data: {installed: false}},
  ];
  window.__apps = apps;
  const folders = config.folders || [
    {strDriveName: 'C:', strFolderPath: 'C:\\Program Files (x86)\\Steam', strUserLabel: '', nFreeSpace: 600 * 1024 ** 3, nCapacity: 1900 * 1024 ** 3, vecApps: [{nAppID: 10}]},
    {strDriveName: 'E:', strFolderPath: 'E:\\Games\\Steam', strUserLabel: 'Games', nFreeSpace: 20 * 1024 ** 3, nCapacity: 3700 * 1024 ** 3, vecApps: [{nAppID: 20}, {nAppID: 30}]},
  ];
  window.uiStore = {m_currentAppFilter: filters.current, m_collectionsAppFilterGamepad: filters.gamepad, m_collectionsAppFilterVR: filters.vr};
  window.collectionStore = {allGamesCollection: {visibleApps: apps}, allAppsCollection: {visibleApps: apps}, userCollections: [{m_filter: filters.collection}]};
  window.installFolderStore = {AllInstallFolders: folders};
  window.appStore = {GetAppOverviewByAppID: id => ({appid: id, display_name: 'Fixture game'})};
  const win = {BrowserWindow: window, IsDesktopUIWindow: () => config.desktop !== false, IsGamepadUIWindow: () => !!config.gamepad,
    m_history: {location: {pathname: '/library/home'}, listen: () => () => {}}};
  window.SteamUIStore = {WindowStore: {SteamUIWindows: [win]}};
  window.__folderRegs = 0;
  window.SteamClient = {Settings: {GetCurrentLanguage: () => Promise.resolve('english')},
    InstallFolder: {GetInstallFolders: () => Promise.resolve(folders),
      RegisterForInstallFolderChanges: cb => { window.__folderChanged=cb; window.__folderRegs++; return {unregister() { window.__folderRegs--; }}; }}};
  window.__setFolders=next=>{folders.splice(0,folders.length,...next);window.__folderChanged?.();};
  // Source shape matters: bp_prelude discovers Steam's Focusable by its destructured prop list.
  const Focusable = function(p){const{"flow-children":a,"onActivate":b,"onCancel":c,"focusClassName":d,"focusWithinClassName":e}=p||{};return window.SP_REACT.createElement('div',p,p?.children);};
  const modules = [{Focusable},
    {TopCapsule: 'fixture_TopCapsule', TitleImageContainer: 'fixture_TitleImageContainer', HeaderBackgroundImage: 'fixture_HeaderBackgroundImage'},
    {PlayBarDetailLabel: 'fixture_PlayBarDetailLabel', PlayBar: 'fixture_PlayBar', GameStatsSection: 'fixture_GameStatsSection'},
    {PlayButton: 'fixture_PlayButton', PlayButtonContainer: 'fixture_PlayButtonContainer', ButtonText: 'fixture_ButtonText'},
    {HeaderLoaded: 'fixture_HeaderLoaded', InnerContainer: 'fixture_InnerContainer'}];
  const req = Object.assign(id => modules[id], {m: Object.fromEntries(modules.map((_, i) => [i, () => {}])), c: {}});
  window.webpackChunksteamui = []; window.webpackChunksteamui.push = ([, , cb]) => cb(req);
  const settings = {...config.settings};
  window.__ghBridge = raw => {
    const {id, method, args,generation} = JSON.parse(raw);
    let value = null;
    if (method === 'get_settings') value = {...settings};
    if (method === 'set_setting') { window.__setCalls.push(args); settings[args[0]] = args[1]; value = {...settings}; }
    if (method === 'get_drive_filter') value = config.driveData === undefined
      ? {shortcuts: {'2147483649': 'E:', '2147483650': 'E:'}, drives: {'C:': {drive: 'C:', label: 'System', total: 1900 * 1024 ** 3, free: 600 * 1024 ** 3}, 'E:': {drive: 'E:', label: 'Games', total: 3700 * 1024 ** 3, free: 20 * 1024 ** 3}}}
      : config.driveData;
    if (method === 'get_power') value = {ac: true};
    Promise.resolve().then(() => window.__ghPC.reply(id, true, value,generation));
  };
}
