"""Wave 52. Real offline Chromium bundle, synthetic windows, no live Steam access."""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

ROOT = Path(__file__).resolve().parents[1]
for directory in ('tests/pc', 'pc', 'plugin/py_modules', 'plugin'):
    if str(ROOT / directory) not in sys.path:
        sys.path.insert(0, str(ROOT / directory))

import gamehub_bp
import launch_curtain as curtain
import test_desktop_drives as drives
import test_desktop_page as desktop
import test_desktop_tidy as tidy
from test_desktop_page import browser  # noqa: F401


@pytest.mark.parametrize('exe', ['REDlauncher.exe', 'REDprelauncher.exe', 'EAApp.exe',
    'UbisoftGameLauncher64.exe', 'RockstarGamesLauncher.exe', 'SocialClubHelper.exe',
    'LauncherPatcher.exe', '2KLauncher.exe', 'LauncherPatcher64.exe', 'steamwebhelper.exe'])
def test_launcher_never_settles_as_game(exe):
    assert curtain._ignored_exe('fixture\\Apps\\' + exe)
    assert not curtain._ignored_exe('RedDeadRedemption.exe')


def test_splash_size_and_class(monkeypatch):
    bounds = (-5120, -300, 5120, 1440)
    assert not curtain._substantial_window(curtain.wt.RECT(-3000, 0, -2040, 540), bounds)
    assert curtain._substantial_window(curtain.wt.RECT(-3000, 0, -1080, 1080), bounds)
    user = Mock()
    user.EnumWindows.side_effect = lambda cb, _: [cb(i, 0) for i in (1, 2)]
    user.IsIconic.return_value = False
    def rect(hwnd, ptr):
        ptr._obj.left, ptr._obj.top, ptr._obj.right, ptr._obj.bottom = -3000, 0, -1080, 1080
        return 1
    def window_class(hwnd, buf, size):
        buf.value = 'SplashScreenClass' if hwnd == 1 else 'UnrealWindow'
        return len(buf.value)
    user.GetWindowRect.side_effect = rect
    user.GetClassNameW.side_effect = window_class
    monkeypatch.setattr(curtain, '_get_win32', lambda: (user, None, None))
    monkeypatch.setattr(curtain, '_is_cloaked', lambda h: False)
    monkeypatch.setattr(curtain, '_hwnd_exe_name', lambda h: 'game.exe')
    assert curtain._find_new_game_window(set(), 30, bounds) == 2


@pytest.fixture
def window(monkeypatch):
    user, gdi, kernel = Mock(), Mock(), Mock()
    user.CreateWindowExW.return_value = 452
    user.PeekMessageW.return_value = 0
    user.GetAsyncKeyState.return_value = 0
    clock = SimpleNamespace(now=0.)
    def sleep(dt):
        clock.now += dt
        assert clock.now < 12
    monkeypatch.setattr(curtain, 'time', SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep))
    monkeypatch.setattr(curtain, '_get_win32', lambda: (user, gdi, kernel))
    monkeypatch.setattr(curtain, '_ensure_wnd_class', lambda: True)
    monkeypatch.setattr(curtain, '_resolve_monitor_rect', lambda *_: (-1080, -400, 1080, 1920))
    monkeypatch.setattr(curtain, '_snapshot_large_windows', lambda **kwargs: set())
    event = threading.Event()
    def run():
        curtain._run_curtain_window(None, 'Fixture', 9, 1, .55, False, event)
        user.DestroyWindow.assert_called_once_with(452)
        assert 452 not in curtain._PAINT_STATE and 452 not in curtain._PAINT_CACHE
    return user, clock, event, run


@pytest.mark.parametrize('keys', [{27}, {1}, {2}, {18, 9}])
def test_escape_click_or_alt_tab_releases_even_without_focus(window, keys):
    user, clock, event, run = window
    # The launch click may still be down at window creation.
    user.GetAsyncKeyState.side_effect = lambda vk: -32768 if (
        (vk == 1 and clock.now < .15) or (vk in keys and clock.now >= .5)) else 0
    run()
    assert .5 <= clock.now < .65
    assert user.SetLayeredWindowAttributes.call_args.args[2] == 0


def test_cancel_during_composition_never_shows(window):
    user, clock, event, run = window
    user.ReleaseDC.side_effect = lambda *_: event.set()
    run()
    user.ShowWindow.assert_not_called()


def test_failed_layer_setup_never_shows(window):
    user, clock, event, run = window
    user.SetLayeredWindowAttributes.return_value = 0
    run()
    user.ShowWindow.assert_not_called()


def test_release_failure_does_not_orphan_completed_cache():
    user, gdi = Mock(), Mock()
    user.ReleaseDC.side_effect = OSError('release')
    gdi.CreateCompatibleDC.return_value = 81
    gdi.CreateCompatibleBitmap.return_value = 82
    gdi.SelectObject.return_value = 83
    with pytest.raises(OSError, match='release'):
        curtain._create_frame_cache(user, gdi, 44, None, '', 1080, 1920)
    assert call(81, 83) in gdi.SelectObject.call_args_list
    gdi.DeleteDC.assert_called_once_with(81)
    assert gdi.DeleteObject.call_args_list.count(call(82)) == 1


def test_failed_bitmap_reselection_deletes_dc_before_bitmap():
    gdi = Mock()
    gdi.SelectObject.side_effect = OSError('bad restore')
    with pytest.raises(OSError):
        curtain._delete_frame_cache(gdi, (10, 11, 12))
    assert gdi.mock_calls.index(call.DeleteDC(10)) < gdi.mock_calls.index(call.DeleteObject(11))


def test_dismiss_during_decode_cannot_resurrect_old_frame(monkeypatch):
    monkeypatch.delenv('CONTINUE_NO_LAUNCH_CURTAIN', raising=False)
    def decode(_):
        curtain.dismiss()
        return b'old'
    monkeypatch.setattr(curtain, 'decode_bmp_b64', decode)
    monkeypatch.setattr(curtain, '_run_curtain_win32', Mock())
    try:
        assert not curtain.start_curtain(bmp_b64='old')['started']
        curtain._run_curtain_win32.assert_not_called()
    finally:
        curtain.dismiss()


def test_thread_start_failure_clears_owner(monkeypatch):
    monkeypatch.delenv('CONTINUE_NO_LAUNCH_CURTAIN', raising=False)
    monkeypatch.setattr(threading.Thread, 'start', Mock(side_effect=RuntimeError('no thread')))
    try:
        with pytest.raises(RuntimeError):
            curtain.start_curtain()
        assert curtain._ACTIVE_STOP is curtain._ACTIVE_THREAD is None
    finally:
        curtain.dismiss()


def test_session_close_joins_all_curtains(monkeypatch):
    monkeypatch.delenv('CONTINUE_NO_LAUNCH_CURTAIN', raising=False)
    started, finished = threading.Event(), []
    def hold(*args):
        started.set()
        args[6].wait(2)
        finished.append(threading.current_thread())
    monkeypatch.setattr(curtain, '_get_win32', lambda: (Mock(), Mock(), Mock()))
    monkeypatch.setattr(curtain, '_run_curtain_window', hold)
    session = SimpleNamespace(ws=Mock(), reader=Mock())
    try:
        for _ in range(12):
            started.clear()
            curtain.start_curtain()
            assert started.wait(2)
        gamehub_bp.Session.close(session)
        assert len(finished) == 12 and not any(worker.is_alive() for worker in finished)
        assert curtain._ACTIVE_THREAD is curtain._ACTIVE_STOP is None
    finally:
        curtain.dismiss()


def test_hidden_or_disabled_http_cancels_and_rejects_reordered_art(tmp_path, monkeypatch):
    server = gamehub_bp.media_server(tmp_path, 0)
    settings = {'launch_curtain': True}
    server.backend = SimpleNamespace(is_sfw_hidden=lambda id: id == 22, call=lambda *_: settings)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    start = Mock(return_value={'started': True})
    monkeypatch.setattr(curtain, 'start_curtain', start)
    base = time.time_ns() // 1000
    def post(appid, order):
        body = json.dumps({'appid': appid, 'order': base + order}).encode()
        with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/launch_curtain', body, timeout=5) as r:
            return json.load(r)
    try:
        for hidden, order in ((True, 30), (False, 50)):
            event = threading.Event()
            monkeypatch.setattr(curtain, '_ACTIVE_STOP', event)
            if hidden:
                with pytest.raises(urllib.error.HTTPError) as exc:
                    post(22, order)
                assert exc.value.code == 404
                exc.value.close()
            else:
                settings['launch_curtain'] = False
                assert post(11, order)['disabled']
            assert event.is_set()
            settings['launch_curtain'] = True
            assert not post(11, order - 1)['started']
        server.stop_event.set()
        assert not post(11, 60)['started']
        start.assert_not_called()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(2)


def test_composition_matches_display_before_native_cover_crop(browser):
    page = browser.new_page()
    try:
        source = (ROOT / 'pc/bp_suffix.js').read_text(encoding='utf-8')
        source = source[source.index('function _pcEncodeCanvasBmp24('):source.index('try { window.__ghPC?.unload')]
        page.add_script_tag(content=source)
        for width, height in ((3440, 1440), (5120, 1440), (1080, 1920), (1920, 1080)):
            for dpi in (1, 1.25, 1.5, 2):
                frame = page.evaluate("""([w,h]) => {
                  const gradient = (...args) => ({addColorStop(){}});
                  let draws=[], fills=[], radial, bottom;
                  const ctx={getImageData:()=>({}),drawImage:(...args)=>draws.push(args.slice(1)),
                    createRadialGradient:(...a)=>{radial=a;return gradient()},
                    createLinearGradient:(...a)=>{bottom=a;return gradient()},fillRect:(...args)=>fills.push(args)};
                  const doc={querySelector:()=>null,defaultView:{screen:{width:w,height:h}},
                    createElement:()=>({getContext:()=>ctx})};
                  const background={src:'/apps/7/hero.png',naturalWidth:3840,naturalHeight:2160};
                  const logo={src:'/apps/7/logo.png',naturalWidth:1200,naturalHeight:400,complete:true,
                    getBoundingClientRect:()=>({width:120,height:40})};
                  window.__continueDesktopPage={launchContext:()=>({doc,appid:7,background,logo})};
                  _pcEncodeCanvasBmp24=cv=>({w:cv.width,h:cv.height,draws,fills,radial,bottom});
                  return _pcCaptureStageBmpB64(doc,7);
                }""", [round(width/dpi), round(height/dpi)])
                w, h = frame['w'], frame['h']
                assert abs((w / h) / (width / height) - 1) < .003
                assert (54 + ((w*3 + 3) & ~3)*h)*4/3 < 6*1024*1024 - 1024
                bg, logo, (x, y) = frame['draws']
                assert abs(bg[2]/bg[3] - w/h) < .001
                assert abs(logo[2] - 3*logo[3]) <= 2
                left, top, cw, ch = curtain._cover_crop(w, h, width, height)
                assert left < x < x + logo[2] < left + cw
                assert top < y < y + logo[3] < top + ch
                assert frame['fills'] == [[0, 0, w, h]] * 2
                assert frame['bottom'][-1] == h and frame['radial'][3:5] == [w/2, h/2]
    finally:
        page.close()


def test_rapid_launch_switch_then_suppressed_game_dismisses_without_capture(browser):
    page = desktop.mount(browser, settings={**desktop.SETTINGS, 'launch_curtain': True,
                                          'sfw_mode': True, 'sfw_hidden_appids': [444]})
    try:
        desktop.hero(page)
        events = page.evaluate("""() => {
          const events=[];
          window.fetch=(url,init)=>{events.push({url,...JSON.parse(init.body)});return Promise.resolve({ok:true})};
          const play=()=>document.querySelector('#play').click();
          play();play();
          window.__navigate('/library/app/333');play();
          window.__navigate('/library/app/444');play();
          return events;
        }""")
        assert [e['appid'] for e in events if not e['url'].endswith('/dismiss')] == [2124490, 333]
        assert events[-1]['url'].endswith('/dismiss')
        assert set(events[-1]) == {'url', 'order'}
        assert [e['order'] for e in events] == sorted(set(e['order'] for e in events))
        assert not page._desktop_errors
    finally:
        page.close()


def test_wrong_app_card_cannot_become_current_video(browser):
    page = desktop.mount(browser)
    try:
        desktop.hero(page)
        page.evaluate("""() => {
          window.__before=__cardReplies;
          window.__navigate('/library/app/333'); // fixture still returns app 2124490
        }""")
        page.wait_for_function('__cardReplies>__before')
        assert page.locator('video.continue-desktop-video,.continue-desktop-overlay').count() == 0
    finally:
        page.close()


def test_105_routes_and_repeated_fact_only_refresh_release_listeners(browser, monkeypatch):
    source, version = desktop.bundle()
    counters = """window.__preexistingMO=new Set(__activeMO);
      window.__intervals=new Set();
      const scheduleInterval=window.setInterval, cancelInterval=window.clearInterval;
      window.setInterval=(...args)=>{const id=scheduleInterval(...args);__intervals.add(id);return id};
      window.clearInterval=id=>{__intervals.delete(id);cancelInterval(id)};
    """
    monkeypatch.setattr(desktop, 'bundle', lambda: (counters + source, version))
    page = desktop.mount(browser)
    try:
        desktop.hero(page)
        counts = page.evaluate("""async () => {
          const observers=new Set(), handlers=new Set(), Native=window.ResizeObserver;
          window.ResizeObserver=class extends Native {
            observe(...args){observers.add(this);return super.observe(...args)}
            disconnect(){observers.delete(this);return super.disconnect()}
          };
          const add=document.addEventListener.bind(document),remove=document.removeEventListener.bind(document);
          document.addEventListener=(key,fn,opts)=>{if(opts===true && ['pointerdown','keydown'].includes(key))handlers.add(fn);add(key,fn,opts)};
          document.removeEventListener=(key,fn,opts)=>{handlers.delete(fn);remove(key,fn,opts)};
          const stats=()=>[[...__activeMO].filter(o=>!__preexistingMO.has(o)).length,
            __activeIO.size,__routeListeners.size,__intervals.size,observers.size,handlers.size];
          const frame=()=>new Promise(requestAnimationFrame);
          const result=[];
          for(let n=0;n<105;n++){
            const id=n===104?2124490:1000+n;
            __fixture.card.appid=id;
            __navigate('/library/app/'+id);
            await frame();
            if(document.querySelector('.continue-desktop-overlay')?.dataset.appid!==String(id)) throw Error('wrong route '+id);
            if(n===1 || n===104) result.push(stats());
          }
          for(let n=0;n<12;n++){
            __fixture.card.facts[0].value=String(n);
            __dt.source();await frame();
          }
          result.push(stats());
          __ghPC.unload();
          result.push(stats());
          return result;
        }""")
        assert counts[0] == counts[1] == counts[2], counts
        assert counts[0][-2:] == [1, 2]
        assert counts[3] == [0] * 6
        assert not page._desktop_errors
    finally:
        page.close()


def test_drive_disable_and_unplug_fence_late_folder_results(browser):
    page = drives.mount(browser, {'desktop_drive': 'E:'}, driveData={'shortcuts': {}, 'drives': {}},
        pre="""() => {
          const api=SteamClient.InstallFolder;
          window.__pending=[];
          api.GetInstallFolders=()=>new Promise(resolve=>{
            const old=structuredClone(installFolderStore.AllInstallFolders);
            __pending.push(()=>resolve(old));
          });
          api.RegisterForInstallFolderChanges=cb=>{window.__folderChanged=cb;__folderRegs++;return ()=>__folderRegs--};
        }""")
    try:
        page.wait_for_selector('.continue-drv-shelf')
        state = page.evaluate("""async () => {
          const publish=on=>__dt.publish({...__fixture.settings,desktop_drive_filter:on});
          const unplug=__folderChanged;
          await publish(false);
          const off=[__folderRegs, __continueDriveFilter.active, document.querySelectorAll('[data-continue-drive-ui]').length];
          installFolderStore.AllInstallFolders.splice(1);
          await publish(true);
          unplug();
          __pending[0]();
          await new Promise(resolve=>setTimeout(resolve,80));
          return {off,drives:__continueDriveFilter.drives(),active:__continueDriveFilter.active,regs:__folderRegs};
        }""")
        assert state == {'off': [0, None, 0], 'drives': ['C:'], 'active': None, 'regs': 1}
        assert drives.matches(page) == [True] * 5
        assert not page._errors
    finally:
        page.close()


def test_drive_empty_install_set_and_long_changed_label_without_count_change(browser):
    page = drives.mount(browser, {'desktop_drive': 'E:'}, driveData={'shortcuts': {}, 'drives': {}})
    try:
        page.wait_for_selector('.continue-drv-shelf')
        page.evaluate("""() => {
          const folder=installFolderStore.AllInstallFolders[1];
          folder.strUserLabel='Replacement '+ 'Диск'.repeat(1000);
          __folderChanged();
        }""")
        page.wait_for_timeout(120)
        btn = page.locator(".continue-drv-sidebar [data-drive='E:']")
        assert 'Replacement' in btn.get_attribute('title')
        assert btn.bounding_box()['width'] < 180
        page.evaluate("""() => {
          for(const folder of installFolderStore.AllInstallFolders)folder.vecApps=[];
          __folderChanged();
        }""")
        page.wait_for_timeout(120)
        assert drives.matches(page) == [True] * 5
        assert page.locator('[data-continue-drive-ui]').count() == 0
        assert not page._errors
    finally:
        page.close()


@pytest.mark.parametrize('selector', ['#left', '#columns', '.fixture-ev-AppActivityDay'])
def test_tidy_class_drift_does_not_hide_the_whole_feed(browser, selector):
    page = tidy.mount(browser)
    try:
        page.locator('.continue-tidy-ach').wait_for()
        page.evaluate("sel=>document.querySelectorAll(sel).forEach(n=>n.className='steam-renamed')", selector)
        page.wait_for_timeout(150)
        assert page.locator('#player-event').is_visible()
        if selector != '.fixture-ev-AppActivityDay':
            assert page.locator('[data-continue-tidy-ui],[data-continue-tidy]').count() == 0
        tidy.publish(page, desktop_tidy=False)
        assert not page.locator('[data-continue-tidy-hidden],[data-continue-tidy-ui],[data-continue-tidy]').count()
        assert not page._tidy_errors
    finally:
        page.close()


def test_route_invalidation_precedes_next_play_and_pending_never_captures(browser):
    page = desktop.mount(browser, settings={**desktop.SETTINGS, 'launch_curtain': True})
    try:
        desktop.hero(page)
        page.evaluate("""() => {
          window.__events=[];
          window.fetch=(url,init)=>{__events.push(url.split('/').pop());return Promise.resolve({ok:true})};
          document.querySelector('#play').click();
          __fixture.card={appid:666,sfw_pending:true};
          __navigate('/library/app/666');
        }""")
        page.wait_for_function("!document.querySelector('.continue-desktop-overlay')")
        page.wait_for_timeout(90)
        assert page.evaluate('__events') == ['launch_curtain', 'dismiss']
        page.locator('#play').click()
        assert page.evaluate('__events') == ['launch_curtain', 'dismiss']
    finally:
        page.close()


def test_short_escape_between_poll_ticks(window):
    user, clock, event, run = window
    taps = iter([0, 1])
    # Bit zero can also report a complete key press between polls. Its initial
    # value belongs to the previous session and must not trigger cancellation.
    user.GetAsyncKeyState.side_effect = lambda key: (
        (next(taps, 0) if clock.now >= .5 else int(clock.now == 0)) if key == 27 else 0)
    run()
    assert .5 <= clock.now < .7


def test_native_bounds_changed_during_handoff_avoids_cropped_logo(window, monkeypatch):
    user, clock, event, run = window
    frame = (1280, 720, b'', b'')
    monkeypatch.setattr(curtain, 'parse_bmp24', lambda _: frame)
    compose = Mock(return_value=None)
    monkeypatch.setattr(curtain, '_create_frame_cache', compose)
    user.ShowWindow.side_effect = lambda *_: event.set()
    # The Steam window moved from landscape to portrait while the POST was in flight.
    curtain._run_curtain_window(b'frame', 'Title', 1, .4, .2, True, event)
    assert compose.call_args.args[3:7] == (None, 'Title', 1080, 1920)


def test_service_finally_cancels_without_an_active_cdp_session(monkeypatch, tmp_path):
    config = SimpleNamespace(root=tmp_path, data=tmp_path / 'data', media_port=0, version='test',
                             ready=tmp_path / 'ready.json', token='test')
    stop = threading.Event()
    active = threading.Event()
    def fail_start(_):
        monkeypatch.setattr(curtain, '_ACTIVE_STOP', active)
        raise RuntimeError('fixture shutdown')
    monkeypatch.setattr(gamehub_bp, 'Backend', fail_start)
    with pytest.raises(RuntimeError, match='fixture shutdown'):
        gamehub_bp._serve_locked(config, stop)
    assert stop.is_set() and active.is_set()


def test_tidy_unknown_actor_is_not_filtered_as_foreign(browser):
    page = tidy.mount(browser, settings={'desktop_activity': 'mine'})
    try:
        page.locator('.continue-tidy-ach').wait_for()
        page.evaluate("document.querySelector('#my-event .fixture-ev-ActorName').className='renamed'")
        page.wait_for_timeout(110)
        assert page.locator('#my-event').is_visible()
        assert not page.locator('#player-event').is_visible()
    finally:
        page.close()


def test_http_rechecks_sfw_after_blocking_settings_read(tmp_path, monkeypatch):
    server = gamehub_bp.media_server(tmp_path, 0)
    hidden = threading.Event()
    def settings(*_):
        hidden.set()
        return {'launch_curtain': True, 'sfw_mode': True}
    server.backend = SimpleNamespace(call=settings, is_sfw_hidden=lambda _: hidden.is_set())
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    start = Mock(return_value={'started': True})
    monkeypatch.setattr(curtain, 'start_curtain', start)
    try:
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/launch_curtain',
                                   b'{"appid":22}', timeout=5).close()
        assert exc.value.code == 404
        exc.value.close()
        start.assert_not_called()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(2)


def test_scored_search_retains_native_arguments(browser):
    page = drives.mount(browser, {'desktop_drive': 'E:'}, pre="""() => {
      __BaseFilter.prototype.MatchesScoredImpl=function(app,term,score){
        return app.name===term ? score : 0;
      };
    }""")
    try:
        page.wait_for_selector('.continue-drv-shelf')
        assert page.evaluate("""() => __apps.slice(0,3).map(app=>
          __filters.current.MatchesScoredImpl(app,app.name,42))""") == [0, 42, 42]
        assert not page._errors
    finally:
        page.close()
