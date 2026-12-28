"""Desktop Steam library drive filter (pc/desktop_drives.js + Backend.get_drive_filter). Offline fixtures, temp dirs only."""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path

import pytest

from test_desktop_page import ROOT, bundle, browser, shots  # noqa: F401  (pytest fixtures)
from test_pc_bundle_playwright_e2e import _load_gamehub, _mini_react_harness_js

SETTINGS = {"desktop_page": True, "desktop_video": True, "desktop_drive_filter": True, "desktop_drive": "",
            "standalone": True, "preset": "balanced", "live_bg": "always"}
LANGS = ["en", "ru", "uk", "de", "es", "pt-br", "zh-cn"]
KEYS = ["drive_filter", "drive_filter_desc", "drive_all", "drive_tip_all", "drive_tip", "drive_free", "drive_item", "drive_items", "desktop_disk", "drive_not_saved", "drive_retry"]


@pytest.mark.parametrize('name', ['MatchesImpl', 'MatchesScoredImpl', 'hash', 'bIsEmpty', 'Reset', 'ClearFilter'])
@pytest.mark.parametrize('failure', ['locked', 'throws'])
def test_prototype_installation_preflights_and_rolls_back(browser, name, failure):
    pre = """() => {
      const base=window.__BaseFilter.prototype,name=NAME;
      const define=Object.defineProperty;
      if(FAILURE==='locked'){
        define(base,name,{...Object.getOwnPropertyDescriptor(base,name),configurable:false});
      }else{
        Object.defineProperty=function(target,key,descriptor){
          if(target===base && key===name && descriptor!==window.__originalDescriptors[name])throw Error('Fixture redefine failure');
          return define(target,key,descriptor);
        };
      }
      window.__beforeDescriptors=Object.getOwnPropertyDescriptors(base);
      window.__restoreDefine=()=>{Object.defineProperty=define;};
    }""".replace('NAME', json.dumps(name)).replace('FAILURE', json.dumps(failure))
    page = mount(browser, pre=pre)
    check = """() => Object.entries(window.__beforeDescriptors).every(([key,before])=>{
      const after=Object.getOwnPropertyDescriptor(window.__BaseFilter.prototype,key);
      return ['value','get','set','writable','enumerable','configurable'].every(k=>before[k]===after[k]);
    })"""
    assert page.evaluate(check)
    assert page.evaluate('window.__folderRegs') == 0
    assert page.locator('.continue-drv-sidebar,.continue-drv-shelf').count() == 0
    listeners = page.evaluate('window.__dt.listeners()')
    page.evaluate('window.__restoreDefine();window.__continueDriveFilter.dispose()')
    assert page.evaluate('window.__dt.listeners()') == [listeners[0] - 1, listeners[1] - 1, listeners[2]]
    page.evaluate('window.__ghPC.unload()')
    assert page.evaluate(check)
    assert page.evaluate('window.__folderRegs') == 0
    assert page._errors == []
    page.close()


@pytest.mark.parametrize('container', ['.continue-drv-sidebar', '.continue-drv-shelf'])
def test_keyboard_focus_survives_selection_render(browser, container):
    page = mount(browser)
    button = page.locator(container + ' [data-drive="E:"]')
    button.focus()
    page.keyboard.press('Enter')
    assert page.evaluate('document.activeElement.dataset.drive') == 'E:'
    assert page.locator(container).evaluate('(el) => el.contains(document.activeElement)')
    page.close()


def test_drive_saves_are_serial_and_latest_choice_wins(browser):
    page = mount(browser, pre=r"""() => {
      const original = window.__ghBridge;
      window.__pendingSaves = []; window.__savedDrive = null;
      window.__ghBridge = raw => {
        const req = JSON.parse(raw);
        if (req.method !== 'set_setting' || req.args[0] !== 'desktop_drive') return original(raw);
        window.__pendingSaves.push(() => {
          window.__savedDrive = req.args[1];
          window.__ghPC.reply(req.id, true, {}, req.generation);
        });
      };
    }""")
    page.wait_for_selector('.continue-drv-sidebar [data-drive="E:"]')
    page.evaluate('window.__continueDriveFilter.set("E:"); window.__continueDriveFilter.set("C:"); window.__continueDriveFilter.set(null)')
    assert page.evaluate('window.__pendingSaves.length') == 1
    page.evaluate('window.__pendingSaves.shift()()')
    page.wait_for_function('window.__pendingSaves.length === 1')
    page.evaluate('window.__pendingSaves.shift()()')
    page.wait_for_timeout(50)
    assert page.evaluate('window.__savedDrive') == ''
    assert page.evaluate('window.__pendingSaves.length') == 0
    page.close()


@pytest.mark.parametrize('failure', ['reject', 'write_error'])
def test_drive_failure_is_inline_and_retries_only_latest_choice(browser, failure):
    page = mount(browser, pre=r"""() => {
      const original=window.__ghBridge;window.__writes=[];window.__acks=[];
      window.__ghBridge=raw=>{
        const r=JSON.parse(raw);
        if(r.method!=='set_setting'||r.args[0]!=='desktop_drive')return original(raw);
        window.__writes.push(r.args[1]);window.__acks.push((mode)=>
          window.__ghPC.reply(r.id,mode!=='reject',mode==='write_error'?{write_error:'fixture'}:{},r.generation));
      };
    }""")
    page.evaluate('window.__continueDriveFilter.set("E:");window.__continueDriveFilter.set("C:");window.__continueDriveFilter.set(null)')
    page.evaluate('(mode)=>window.__acks.shift()(mode)', failure)
    page.wait_for_function('window.__writes.length===2')
    assert page.evaluate('window.__writes') == ['E:', '']
    assert page.locator('.continue-drv-status').count() == 0, 'old refusal must not replace latest choice'
    page.evaluate('(mode)=>window.__acks.shift()(mode)', failure)
    status = page.locator('.continue-drv-sidebar .continue-drv-status')
    status.wait_for()
    assert 'Not saved' in status.inner_text() and status.get_attribute('role') == 'status'
    assert page.evaluate('window.__continueDriveFilter.active') is None
    assert matches(page) == [True] * 5
    status.get_by_role('button', name='Not saved — Retry').click()
    page.wait_for_function('window.__writes.length===3')
    assert page.evaluate('window.__writes') == ['E:', '', '']
    page.wait_for_function('document.querySelector(".continue-drv-sidebar .continue-drv-status button")?.disabled')
    assert status.is_visible() and status.get_by_role('button').is_disabled()
    page.evaluate('window.__acks.shift()("success")')  # legacy acknowledgement with no echo
    page.wait_for_function('!document.querySelector(".continue-drv-status")')
    page.evaluate('window.__continueDriveFilter.set("C:")')
    page.evaluate('(mode)=>window.__acks.shift()(mode)', failure)
    status.wait_for()
    assert page.evaluate('window.__continueDriveFilter.active') == 'C:', 'session filtering remains available'
    assert matches(page) == [True, False, False, False, False]
    page.evaluate('window.__continueDriveFilter.dispose()')
    assert page.locator('[data-continue-drive-ui]').count() == 0
    assert not page._errors
    page.close()


@pytest.mark.parametrize('lang,single,plural', [('en', '1 game', '2 games'), ('de', '1 Spiel', '2 Spiele'),
    ('es', '1 juego', '2 juegos'), ('pt-br', '1 jogo', '2 jogos'), ('ru', 'игр: 1', 'игр: 2'),
    ('uk', 'ігор: 1', 'ігор: 2'), ('zh-cn', '1 个游戏', '2 个游戏')])
def test_tooltip_counts_all_languages(browser, lang, single, plural):
    page = mount(browser)
    page.wait_for_selector('.continue-drv-sidebar [data-drive="C:"]')
    page.evaluate('(lang) => window.__dt.language(lang)', lang)
    title = page.locator('.continue-drv-sidebar [data-drive="C:"]').get_attribute('title')
    assert title.endswith(single)
    page.evaluate('window.__filters.current.search = "Beta"; window.__continueDriveFilter.set("E:")')
    assert page.locator('.continue-drv-sidebar [data-drive="C:"]').get_attribute('title').endswith(plural.replace('2', '0'))
    page.evaluate('window.__filters.current.search = ""; window.collectionStore.allAppsCollection.visibleApps = window.__apps.slice(0,3); window.__continueDriveFilter.set(null)')
    assert plural in page.locator('.continue-drv-sidebar [data-drive="E:"]').get_attribute('title')
    page.close()


def mount(browser, settings=None, pre=None, **config):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(2500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body="<html></html>"))
    page.goto("https://fixture.invalid/library/home")
    page.set_content((ROOT / "tests/pc/desktop_drives_fixture.html").read_text(encoding="utf-8"))
    page.evaluate(_mini_react_harness_js())
    page.evaluate((ROOT / "tests/pc/desktop_drives_fixture.cjs").read_text(encoding="utf-8"),
                  {"settings": {**SETTINGS, **(settings or {})}, **config})
    if pre:
        page.evaluate(pre)
    source, _ = bundle()
    page.add_script_tag(content=source)
    page.wait_for_function("window.__dt && window.__ghPC && window.__continueDriveFilter")
    page.evaluate("() => window.__dt.language('en')")
    page._errors = errors
    return page


def matches(page, filter_name="current"):
    return page.evaluate(f"() => window.__apps.map(a => window.__filters.{filter_name}.Matches(a))")


def patched(page):
    return page.evaluate("() => Object.entries(window.__originalDescriptors).some(([k, d]) => {"
                         " const now = Object.getOwnPropertyDescriptor(window.__BaseFilter.prototype, k);"
                         " return (now.value || now.get) !== (d.value || d.get); })")


IDLE = {
    'hidden': ("Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>window.__off?'hidden':'visible'})"),
    'game': ("document.hasFocus=()=>!window.__off;Object.defineProperty(window.SteamUIStore,'MainRunningApp',{configurable:true,get:()=>window.__off?{appid:1}:null})"),
}


@pytest.mark.parametrize('mode', list(IDLE))
def test_library_is_not_walked_while_nobody_can_see_it(browser, mode):
    page = mount(browser)
    page.wait_for_selector('.continue-drv-shelf')
    page.evaluate(IDLE[mode])
    page.evaluate("""() => { window.__reads=0; const app=window.__apps[0], id=app.appid;
      Object.defineProperty(app,'appid',{configurable:true,get(){window.__reads++;return id;}}); window.__off=true; }""")
    page.wait_for_timeout(3300)
    assert page.evaluate('window.__reads') == 0
    page.evaluate('window.__off=false')
    page.wait_for_function('window.__reads > 0')
    assert page._errors == []
    page.close()


def test_harden_drive_hot_unplug(browser):
    folders=[{'strDriveName':d,'strFolderPath':d+'\\Library','vecApps':[{'nAppID':i}]}
             for d,i in [('C:',10),('E:',20),('F:',30)]]
    page=mount(browser, folders=folders, driveData={'shortcuts':{},'drives':{}})
    page.wait_for_selector(".continue-drv-shelf [data-drive='F:']")
    page.evaluate("window.__continueDriveFilter.set('F:')")
    assert matches(page)==[False,False,True,False,False]
    page.evaluate('f=>window.__setFolders(f)', folders[:2])
    page.wait_for_function("window.__continueDriveFilter.active===null")
    page.wait_for_selector(".continue-drv-shelf [data-drive=''].is-active")
    assert matches(page)==[True]*5
    page.evaluate('f=>window.__setFolders(f)', folders[:1])
    page.wait_for_function("document.querySelectorAll('[data-continue-drive-ui]').length===0")
    assert matches(page)==[True]*5
    page.evaluate('window.__setFolders([])')
    page.wait_for_function('window.__continueDriveFilter.drives().length===0')
    assert matches(page)==[True]*5
    page.close()


def test_harden_filter_reactions_search_clear_sort_and_restore(browser):
    page=mount(browser)
    page.wait_for_selector('.continue-drv-shelf')
    page.wait_for_timeout(100)  # initial backend refresh has settled
    page.evaluate("""() => {
      const f=window.__filters.current;
      const run=()=>{window.__reactions++; f.hash;f.bIsEmpty;f.Matches(window.__apps[0]);
        const sym=Object.getOwnPropertySymbols(f.m_filterSpec)[0];f.m_filterSpec[sym].keysAtom_.reportObserved();};
      window.__reaction=run;run();window.__reaction=null;window.__reactions=0;
      window.__continueDriveFilter.set('E:');
    }""")
    assert page.evaluate('window.__reactions') == 1
    page.evaluate("window.__filters.current.search='Beta'")
    assert matches(page)==[False,True,False,False,False]
    assert matches(page,'collection')==[True]*5
    page.evaluate('window.__apps.reverse()')  # sorting preserves per-app answers
    assert matches(page)==[False,False,False,True,False]
    page.evaluate('window.__filters.current.ClearFilter()')
    assert matches(page)==[True]*5
    page.evaluate("""() => {window.uiStore.m_currentAppFilter=new (Object.getPrototypeOf(window.__filters.current).constructor)();
      window.__continueDriveFilter.dispose();window.__continueDriveFilter.dispose();}""")
    assert page.evaluate("""() => Object.entries(window.__originalDescriptors).every(([key,old])=>{
      const now=Object.getOwnPropertyDescriptor(window.__BaseFilter.prototype,key);
      return Reflect.ownKeys(old).length===Reflect.ownKeys(now).length && Reflect.ownKeys(old).every(k=>old[k]===now[k]);})""")
    assert page._errors==[]
    page.close()


def test_harden_5000_matches_no_per_app_parsing(browser):
    apps=[{'appid':100+i,'name':str(i),'app_type':1} for i in range(5000)]
    folders=[{'strDriveName':drive,'vecApps':[{'nAppID':app['appid']} for app in apps[offset::2]]}
             for offset,drive in enumerate(['C:','E:'])]
    page=mount(browser,folders=folders,driveData={'shortcuts':{},'drives':{}})
    page.wait_for_selector('.continue-drv-shelf')
    page.evaluate("window.__continueDriveFilter.set('E:')")
    result=page.evaluate("""apps => {
      let sorts=0, scans=0;
      const sort=Array.prototype.sort;
      Array.prototype.sort=function(...args){sorts++;return sort.apply(this,args);};
      // Real libraries have a handful of collections (7 on the owner's PC); the scan is per collection, never per app.
      const collections=Array.from({length:50},()=>({m_filter:{}}));
      collections[Symbol.iterator]=function*(){for(let i=0;i<this.length;i++){scans++;yield this[i];}};
      window.collectionStore.userCollections=collections;
      // Refresh boundaries may rebuild indexes; hot Matches calls must not.
      window.__dt.language('en'); sorts=scans=0;
      const start=performance.now();let accepted=0;
      for(const app of apps)accepted+=window.__filters.clone.Matches(app);
      const ms=performance.now()-start;Array.prototype.sort=sort;
      return {sorts,scans,accepted,ms};
    }""",apps)
    print('5000 Matches:',result)
    assert result['accepted']==2500
    assert result['sorts']==0
    assert result['scans']<=len(apps)*50                                  # O(collections) per call, no per-app work
    page.close()


def test_harden_new_dynamic_collection_is_native_immediately(browser):
    page=mount(browser)
    page.wait_for_selector('.continue-drv-shelf')
    page.evaluate("window.__continueDriveFilter.set('E:')")
    assert page.evaluate("""() => {
      const collection=new (Object.getPrototypeOf(window.__filters.current).constructor)();
      window.collectionStore.userCollections=[{m_filter:collection}];
      return window.__apps.every(app=>collection.Matches(app));
    }""")
    page.close()


@pytest.mark.parametrize('change', ['member', 'map', 'reuse'])
def test_harden_same_size_collection_edits(browser, change):
    page=mount(browser)
    page.wait_for_selector('.continue-drv-shelf')
    page.evaluate("window.__continueDriveFilter.set('E:')")
    assert page.evaluate("""change => {
      const cs=window.collectionStore;
      cs.m_mapCollectionsFromStorage=new Map([['one',{m_filter:{}}]]);
      const f=change==='reuse' ? window.__filters.clone : new window.__BaseFilter();
      f.Matches(window.__apps[0]); // also exercise a previously classified shelf clone
      if(change==='map') cs.m_mapCollectionsFromStorage.set('one',{m_filter:f});
      else cs.userCollections[0].m_filter=f;
      return f.Matches(window.__apps[0]);
    }""",change)
    page.close()


def test_harden_collection_watches_restore_current_values_and_native_descriptors(browser):
    page=mount(browser,settings={'desktop_drive_filter':False})
    assert page.evaluate("""() => {
      const record=window.collectionStore.userCollections[0], before=Object.getOwnPropertyDescriptor(record,'m_filter');
      const list=window.collectionStore.userCollections, index=Object.getOwnPropertyDescriptor(list,'0');
      const map=new Map([['one',{m_filter:{}}]]);window.collectionStore.m_mapCollectionsFromStorage=map;
      window.__dt.publish({...window.__fixture.settings,desktop_drive_filter:true});
      const f=new window.__BaseFilter();record.m_filter=f;
      window.__continueDriveFilter.dispose();window.__continueDriveFilter.dispose();
      const after=Object.getOwnPropertyDescriptor(record,'m_filter'), restoredIndex=Object.getOwnPropertyDescriptor(list,'0');
      return record.m_filter===f && after.value===f && after.writable===before.writable &&
        after.enumerable===before.enumerable && after.configurable===before.configurable &&
        Reflect.ownKeys(index).every(k=>index[k]===restoredIndex[k]) &&
        ['set','delete','clear'].every(k=>!Object.hasOwn(map,k)) &&
        ['push','pop','shift','unshift','splice','sort','reverse','copyWithin','fill'].every(k=>!Object.hasOwn(list,k));
    }""")
    page.close()


@pytest.mark.parametrize('kind',['map','accessor'])
def test_harden_collection_reentrant_native_notification(browser,kind):
    page=mount(browser,settings={'desktop_drive_filter':False})
    assert page.evaluate("""kind => {
      const cs=window.collectionStore, f=new window.__BaseFilter();let reaction=null, result=false;
      if(kind==='map') {
        class NativeMap extends Map {set(k,v){super.set(k,v);reaction?.();return this;}}
        cs.m_mapCollectionsFromStorage=new NativeMap([['one',{m_filter:{}}]]);
      } else {
        let value=cs.userCollections[0].m_filter;
        Object.defineProperty(cs.userCollections[0],'m_filter',{configurable:true,
          get:()=>value,set:v=>{value=v;reaction?.();}});
      }
      window.__dt.publish({...window.__fixture.settings,desktop_drive_filter:true});
      window.__continueDriveFilter.set('E:');
      reaction=()=>{result=f.Matches(window.__apps[0]);};
      if(kind==='map')cs.m_mapCollectionsFromStorage.set('one',{m_filter:f});
      else cs.userCollections[0].m_filter=f;
      return result;
    }""",kind)
    page.close()


def test_harden_nonconfigurable_collection_stays_native(browser):
    page=mount(browser,settings={'desktop_drive_filter':False})
    assert page.evaluate("""() => {
      const record=window.collectionStore.userCollections[0];
      Object.defineProperty(record,'m_filter',{value:record.m_filter,writable:true,configurable:false});
      window.__dt.publish({...window.__fixture.settings,desktop_drive_filter:true});
      window.__continueDriveFilter.set('E:');
      const f=new window.__BaseFilter();record.m_filter=f;
      const native=f.Matches(window.__apps[0]);window.__continueDriveFilter.dispose();
      return native && record.m_filter===f && !Object.getOwnPropertyDescriptor(record,'m_filter').configurable;
    }""")
    page.close()


@pytest.mark.parametrize('mutation',['pop_push','truncate_push','truncate_assign'])
def test_harden_collection_array_repopulation(browser,mutation):
    page=mount(browser)
    page.wait_for_selector('.continue-drv-shelf')
    assert page.evaluate("""mutation => {
      window.__continueDriveFilter.set('E:');
      const list=window.collectionStore.userCollections, f=new window.__BaseFilter();
      if(mutation==='pop_push')list.pop();else list.length=0;
      if(mutation==='truncate_assign')list[0]={m_filter:f};else list.push({m_filter:f});
      return f.Matches(window.__apps[0]);
    }""",mutation)
    page.close()


def test_harden_collection_reinstalls_deleted_index_watch(browser):
    page=mount(browser)
    page.wait_for_selector('.continue-drv-shelf')
    assert page.evaluate("""() => {
      window.__continueDriveFilter.set('E:');
      const list=window.collectionStore.userCollections;
      list.pop();list.push({m_filter:new window.__BaseFilter()});
      window.__dt.language('en');
      const f=new window.__BaseFilter();list[0]={m_filter:f};
      return f.Matches(window.__apps[0]);
    }""")
    page.close()


def test_drive_filter_renders_counts_and_filters_desktop_only(browser, shots):
    page = mount(browser)
    page.wait_for_selector(".continue-drv-shelf .continue-drv-btn[data-drive='E:'] .continue-drv-cnt")
    page.wait_for_function("document.querySelector(\".continue-drv-shelf [data-drive='E:'] .continue-drv-cnt\").textContent === '3'")
    shelf = page.locator(".continue-drv-shelf .continue-drv-btn")
    assert shelf.all_text_contents() == ["All", "C:1", "E:3"]  # flex items: innerText would add line breaks
    assert page.locator(".continue-drv-sidebar .continue-drv-btn").count() == 3
    assert page.locator(".continue-drv-lbl").inner_text().upper() == "DISK"
    # pills sit right after the sort drop-down, sidebar bar right under the search row
    assert page.evaluate("document.querySelector('.continue-drv-shelf').previousElementSibling.className") == "w2"
    assert page.evaluate("document.querySelector('.continue-drv-sidebar').previousElementSibling.className") == "search"
    tip = page.locator(".continue-drv-shelf [data-drive='E:']").get_attribute("title")
    assert "Drive E: (Games)" in tip and "E:\\Games\\Steam" in tip and "free of" in tip and "3 games" in tip
    assert matches(page) == [True] * 5

    page.locator(".continue-drv-shelf [data-drive='E:']").click()
    # Alpha is on C:, the Remote Play shortcut is not installed here
    assert matches(page) == [False, True, True, True, False]
    assert page.evaluate("window.__filters.current.MatchesScoredImpl(window.__apps[0])") == 0
    assert page.evaluate("window.__filters.current.hash") != 7
    assert page.evaluate("window.__filters.current.bIsEmpty") is False
    assert matches(page, "clone") == [False, True, True, True, False]       # shelf clones follow the choice
    assert matches(page, "gamepad") == [True] * 5                           # Big Picture filters untouched
    assert matches(page, "vr") == [True] * 5
    assert matches(page, "collection") == [True] * 5                        # dynamic collections keep their own filter
    assert page.evaluate("window.__setCalls") == [["desktop_drive", "E:"]]
    page.wait_for_selector(".continue-drv-sidebar [data-drive='E:'].is-active")
    assert page.locator(".continue-drv-shelf [data-drive='E:']").get_attribute("aria-pressed") == "true"
    page.screenshot(path=str(shots / "desktop_drive_filter.png"))

    page.locator(".continue-drv-sidebar [data-drive='']").click()
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__setCalls")[-1] == ["desktop_drive", ""]
    assert page._errors == []
    page.close()


def test_drive_filter_persisted_choice_and_steam_reset(browser):
    page = mount(browser, {"desktop_drive": "E:"})
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    assert matches(page) == [False, True, True, True, False]
    assert page.evaluate("window.__setCalls") == []
    page.evaluate("window.__filters.current.search = 'Beta'; window.__filters.current.Reset()")
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__setCalls") == [["desktop_drive", ""]]
    page.wait_for_selector(".continue-drv-shelf [data-drive=''].is-active")
    page.close()


def test_drive_filter_setting_off_restores_native_and_back(browser):
    page = mount(browser, {"desktop_drive_filter": False, "desktop_drive": "E:"})
    page.wait_for_timeout(200)
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert not patched(page)
    assert matches(page) == [True] * 5
    page.evaluate("() => window.__dt.publish({...window.__fixture.settings, desktop_drive_filter: true, desktop_drive: 'E:'})")
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    assert patched(page)
    assert matches(page) == [False, True, True, True, False]
    page.evaluate("() => window.__dt.publish({...window.__fixture.settings, desktop_page: false, desktop_drive: 'E:'})")
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert not patched(page)
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__folderRegs") == 0
    assert page._errors == []
    page.close()


def test_drive_filter_single_drive_is_hidden_and_never_filters(browser):
    folders = [{"strDriveName": "C:", "strFolderPath": "C:\\Steam", "vecApps": [{"nAppID": 10}, {"nAppID": 20}]}]
    page = mount(browser, {"desktop_drive": "E:"}, folders=folders, driveData={"shortcuts": {}, "drives": {}})
    page.wait_for_timeout(300)
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert matches(page) == [True] * 5  # a saved drive that is not present never hides games
    page.close()


def test_drive_filter_unload_and_reinjection_are_clean(browser):
    page = mount(browser, {"desktop_drive": "E:"})
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    source, _ = bundle()
    page.add_script_tag(content=source)
    page.wait_for_timeout(300)
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    assert page.locator(".continue-drv-shelf").count() == 1
    assert page.locator(".continue-drv-sidebar").count() == 1
    assert page.locator("#continue-drive-css").count() == 1
    assert matches(page) == [False, True, True, True, False]
    assert page.evaluate("window.__folderRegs") == 1
    page.evaluate("window.__ghPC.unload()")
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert not patched(page)
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__folderRegs") == 0
    page.close()


def test_drive_filter_no_desktop_window_no_ui(browser):
    page = mount(browser, desktop=False, gamepad=True)
    page.wait_for_timeout(300)
    assert page.locator("[data-continue-drive-ui]").count() == 0
    page.close()


def test_drive_filter_seven_languages(browser):
    page = mount(browser)
    page.wait_for_selector(".continue-drv-shelf .continue-drv-btn")
    for lang in LANGS:
        missing = page.evaluate("([lang, keys]) => keys.filter(k => typeof window.__dt.i18n[lang]?.[k] !== 'string')", [lang, KEYS])
        assert missing == [], (lang, missing)
    page.evaluate("() => window.__dt.language('ru')")
    page.wait_for_function("document.querySelector(\".continue-drv-shelf [data-drive='']\").innerText === 'Все'")
    assert page.locator(".continue-drv-lbl").inner_text().upper() == "ДИСК"
    page.evaluate("() => window.__dt.language('zh-cn')")
    page.wait_for_function("document.querySelector(\".continue-drv-shelf [data-drive='']\").innerText === '全部'")
    page.close()


def _bvdf_shortcuts(items):
    def s(tag, key):
        return bytes([tag]) + key.encode() + b"\0"
    out = s(0x00, "shortcuts")
    for i, item in enumerate(items):
        out += s(0x00, str(i))
        for key, value in item.items():
            out += (s(0x02, key) + struct.pack("<I", value & 0xFFFFFFFF)) if isinstance(value, int) else (s(0x01, key) + str(value).encode() + b"\0")
        out += b"\x08"
    return out + b"\x08\x08"


def test_backend_get_drive_filter_and_desktop_drive_setting(tmp_path, monkeypatch):
    mod = _load_gamehub()
    app = tmp_path / "app"
    app.mkdir()
    (app / "RELEASE.json").write_text('{"channel":"public","version":"0.2.0"}', encoding="utf-8")
    steam = tmp_path / "steam"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "0" { "path" "C:\\\\Steam" }\n "1" { "path" "F:\\\\SteamLibrary" }\n}\n', encoding="utf-8")
    (steam / "userdata" / "123" / "config").mkdir(parents=True)
    (steam / "userdata" / "123" / "config" / "shortcuts.vdf").write_bytes(_bvdf_shortcuts([
        {"appid": 0x80000001, "AppName": "Odyssey", "Exe": '"C:\\Emu\\emu.exe"', "StartDir": '"C:\\Emu"',
         "LaunchOptions": '-g "E:\\Games\\Switch\\Odyssey.nsp"'},
    ]))
    cfg = mod.Config(app, root=tmp_path / "data", steam=steam)
    cfg.plugin = ROOT / "plugin"
    from ddsaves import _common
    monkeypatch.setattr(_common, "steam_libraries", lambda: [])
    import public_drives
    monkeypatch.setattr(public_drives, "drive_usage", lambda d: {"drive": d, "label": "", "total": 100, "free": 40})
    cfg.root.mkdir(parents=True)
    (cfg.root / "settings.json").write_text('{"trophy_toast_enabled":false,"trophy_sound_enabled":false}', encoding="utf-8", newline="\n")
    backend = mod.Backend(cfg)
    try:
        assert "get_drive_filter" in backend.PUBLIC
        data = backend.call("get_drive_filter", [])
        assert data["shortcuts"] == {str(0x80000001): "E:"}
        assert sorted(data["drives"]) == ["C:", "E:", "F:"]
        assert "Odyssey" not in json.dumps(data) and "Games" not in json.dumps(data)  # no names or paths leave the backend
        assert backend.call("get_drive_filter", []) is data  # 30 s cache
        with pytest.raises(ValueError):
            backend.call("get_drive_filter", ["x"])
        settings = backend.call("get_settings", [])
        assert settings["desktop_drive_filter"] is True and settings["desktop_drive"] == ""
        assert backend.call("set_setting", ["desktop_drive", "E:"])["desktop_drive"] == "E:"
        for bad in ["e:", "E:\\", "EE:", "E", 5, None]:
            assert backend.call("set_setting", ["desktop_drive", bad])["desktop_drive"] == "E:"
        assert backend.call("set_setting", ["desktop_drive", ""])["desktop_drive"] == ""
        assert backend.call("set_setting", ["desktop_drive_filter", False])["desktop_drive_filter"] is False
        assert backend.call("set_setting", ["desktop_drive_filter", "no"])["desktop_drive_filter"] is False
    finally:
        backend.close()


def test_drive_filter_bundled_hashed_and_packaged():
    source, version = bundle()
    assert "continue-drv-shelf" in source and "get_drive_filter" in source
    for f in ("tools/build_pc_zip.py", "tests/test_pc_build.py"):
        text = (ROOT / f).read_text(encoding="utf-8")
        assert '"desktop_drives.js"' in text and '"public_drives.py"' in text
    assert os.path.isfile(ROOT / "pc/public_drives.py")


def test_harden_backend_cache_missing_and_unreadable(tmp_path, monkeypatch):
    # Exercise the real public dispatch without starting the service or plugin workers.
    from types import SimpleNamespace
    import public_drives
    import non_steam_resolver
    mod=_load_gamehub()
    backend=mod.Backend.__new__(mod.Backend)
    backend.config=SimpleNamespace(steam=tmp_path/'steam')
    monkeypatch.setattr(public_drives,'drive_usage',lambda d:None)
    clock=[100.0]
    monkeypatch.setattr(mod.time,'monotonic',lambda:clock[0])
    assert backend.call('get_drive_filter',[])=={'shortcuts':{},'drives':{}}
    config=backend.config.steam/'userdata'/'1'/'config'
    config.mkdir(parents=True)
    vdf=config/'shortcuts.vdf'
    vdf.write_bytes(_bvdf_shortcuts([{'appid':2147483649,'Exe':r'E:\Games\sample.exe'}]))
    clock[0]+=29
    assert backend.call('get_drive_filter',[])['shortcuts']=={}
    clock[0]+=1
    assert backend.call('get_drive_filter',[])['shortcuts']=={'2147483649':'E:'}
    vdf.write_bytes(_bvdf_shortcuts([{'appid':2147483649,'Exe':r'F:\Games\sample.exe'}]))
    clock[0]+=30
    assert backend.call('get_drive_filter',[])['shortcuts']=={'2147483649':'F:'}
    monkeypatch.setattr(non_steam_resolver,'bounded_read_bytes',lambda *a,**k: (_ for _ in ()).throw(PermissionError('fixture')))
    clock[0]+=30
    assert backend.call('get_drive_filter',[])=={'shortcuts':{},'drives':{}}
    # An unreadable libraryfolders.vdf is independent of shortcuts parsing.
    library=backend.config.steam/'steamapps'/'libraryfolders.vdf'
    library.parent.mkdir(parents=True)
    library.write_text('"libraryfolders" {}',encoding='utf-8')
    original=Path.read_text
    denied=[]
    def deny_library(path,*args,**kwargs):
        if path==library:
            denied.append(path)
            raise PermissionError('fixture')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',deny_library)
    clock[0]+=30
    assert backend.call('get_drive_filter',[])=={'shortcuts':{},'drives':{}}
    assert denied==[library]


def test_harden_shortcut_drive_unplugged(browser):
    page=mount(browser, driveData={'shortcuts':{'2147483649':'F:'},'drives':{'F:':{'total':100,'free':40}}})
    page.wait_for_selector(".continue-drv-shelf [data-drive='F:']")
    page.evaluate("window.__continueDriveFilter.set('F:')")
    assert matches(page)==[False,False,False,True,False]
    page.evaluate("window.__fixture.driveData.drives={}; window.__folderChanged()")
    page.wait_for_function('window.__continueDriveFilter.active===null')
    assert matches(page)==[True]*5
    page.wait_for_selector(".continue-drv-shelf [data-drive=''].is-active")
    page.close()


def test_drive_filter_waits_for_a_late_steam_filter_store(browser):
    # Steam can publish its filter store after Continue? received settings: the pills must appear once it does.
    page = mount(browser, pre="() => { window.__lateFilter = window.uiStore.m_currentAppFilter; window.uiStore.m_currentAppFilter = null; }")
    page.wait_for_timeout(1700)
    assert page.locator(".continue-drv-shelf .continue-drv-btn").count() == 0
    page.evaluate("() => { window.uiStore.m_currentAppFilter = window.__lateFilter; }")
    page.wait_for_function("document.querySelectorAll('.continue-drv-shelf .continue-drv-btn').length === 3", timeout=4000)
    page.locator(".continue-drv-shelf [data-drive='E:']").click()
    assert matches(page) == [False, True, True, True, False]
    assert page._errors == []
    page.close()


# Steam lists a running game's overlay before its own library window, and both call themselves desktop windows.
OVERLAY_FIRST = """() => {
  const store=window.SteamUIStore.WindowStore, main=store.SteamUIWindows[0], frame=document.createElement('iframe');
  document.body.append(frame);
  main.IsMainDesktopWindow=()=>true;
  const overlay={BrowserWindow:frame.contentWindow,IsDesktopUIWindow:()=>true,IsGamepadUIWindow:()=>false,IsMainDesktopWindow:()=>false};
  store.SteamUIWindows=[overlay,main];
}"""


def test_filter_stays_in_the_library_while_a_game_overlay_exists(browser):
    page = mount(browser)
    page.locator('.continue-drv-shelf').wait_for()
    page.evaluate(OVERLAY_FIRST)
    page.wait_for_timeout(2500)
    assert page.locator('.continue-drv-shelf').count() == 1
    assert page.locator('.continue-drv-sidebar').count() == 1
    assert page.evaluate("document.querySelector('iframe').contentDocument.querySelectorAll('[data-continue-drive-ui]').length") == 0
    page.close()



def test_release_requires_working_bubblewrap_before_local_ci():
    ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
    release = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
    install = ci[ci.index('      - name: Install bubblewrap'):ci.index('      - name: Install Python test dependencies')]
    verify = ci[ci.index('      - name: Verify Linux bubblewrap'):ci.index('      - name: Check local Markdown')]
    assert install in release and verify in release
    assert release.index('assert t.HAVE_BWRAP') < release.index('python tools/local_ci.py')


@pytest.mark.parametrize('container', ['.continue-drv-sidebar', '.continue-drv-shelf'])
def test_selected_drive_keyboard_ring_and_text_contrast(browser, container):
    page = mount(browser)
    try:
        button = page.locator(container + ' [data-drive="E:"]')
        button.focus()
        page.keyboard.press('Enter')
        page.keyboard.press('Tab')
        page.keyboard.press('Shift+Tab')
        assert button.evaluate("el => el.matches(':focus-visible') && el.classList.contains('is-active')")
        style = button.evaluate("""el => {
            const s = getComputedStyle(el);
            return [s.outlineStyle, s.outlineWidth, s.outlineColor, s.outlineOffset, s.backgroundImage, s.color];
        }""")
        assert style[:4] == ['solid', '2px', 'rgb(255, 255, 255)', '2px']
        assert 'rgb(0, 112, 188)' in style[4] and 'rgb(0, 95, 164)' in style[4]
        assert style[5] == 'rgb(255, 255, 255)'
        # Both endpoints of this monotone gradient must meet WCAG AA with white text.
        for rgb in [(0, 112, 188), (0, 95, 164)]:
            linear = [v / 255 / 12.92 if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4 for v in rgb]
            luminance = sum(v * w for v, w in zip(linear, [.2126, .7152, .0722]))
            assert 1.05 / (luminance + .05) >= 4.5
    finally:
        page.close()
