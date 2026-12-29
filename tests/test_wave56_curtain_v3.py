"""Offline Wave 56 tests. Native rendering uses a hidden window, never Steam."""
from __future__ import annotations

import base64
import ctypes
import json
import os
import struct
import sys
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
for directory in ('tests/pc', 'pc', 'plugin/py_modules', 'plugin'):
    if str(ROOT / directory) not in sys.path:
        sys.path.insert(0, str(ROOT / directory))

import gamehub_bp
import launch_curtain as curtain
import test_desktop_page as desktop
from ddsaves import _common
from test_desktop_page import browser  # noqa: F401


def _manifest(root, folder):
    path = root / 'steamapps/appmanifest_123.acf'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'"AppState"\n{{\n"appid" "123"\n"installdir"\t"{folder}"\n}}', encoding='utf-8')
    return path


def test_launch_http_uses_only_local_manifest(tmp_path, monkeypatch):
    libs = [tmp_path / 'one', tmp_path / 'two']
    _manifest(libs[0], 'Wrong').write_text('"appid" "321" "installdir" "Wrong"')
    _manifest(libs[1], 'God of War Ragnarok')
    monkeypatch.setattr(_common, 'steam_roots', lambda: libs)
    start = Mock(return_value={'started': True})
    monkeypatch.setattr(curtain, 'start_curtain', start)
    server = gamehub_bp.media_server(tmp_path, 0)
    server.backend = SimpleNamespace(is_sfw_hidden=lambda _: False, call=lambda *_: {'launch_curtain': True})
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        def post(appid, accent, motion, **extra):
            data = json.dumps(dict(appid=appid, expected_dir='spoof', accent_hex=accent,
                                   reduced_motion=motion, **extra)).encode()
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/launch_curtain',
                                        data, timeout=5) as response:
                assert json.load(response)['started']
            return start.call_args.kwargs

        options = post(123, '#AA22bb', True, clean_scene=True)
        assert options['clean_scene'] is True
        assert options['expected_dir'] == 'God of War Ragnarok'
        assert options['reduced_motion'] is True and options['accent_hex'] == '#aa22bb'
        options = post('123', '#ffffff;url(bad)', 'true')
        assert options['clean_scene'] is False
        assert options['expected_dir'] is options['accent_hex'] is None
        assert options['reduced_motion'] is False
    finally:
        server.shutdown()
        server.server_close()
        worker.join(2)


def test_manifest_bounds_and_links(tmp_path, monkeypatch):
    root = tmp_path / 'library'
    monkeypatch.setattr(_common, 'steam_roots', lambda: [root])
    for folder in ('../escape', 'other\\folder', '..', 'C:other', ' ', 'game.'):
        _manifest(root, folder)
        assert gamehub_bp._curtain_install_dir(123) is None
    path = _manifest(root, 'Valid')
    for prefix in ('', '// "appid" "123"\n', '"appid" "456"\n', '"appid" "123"\n"appid" "123"\n'):
        path.write_text(prefix + '"installdir" "Unverified"')
        assert gamehub_bp._curtain_install_dir(123) is None
    _manifest(root, 'Valid')
    with path.open('ab') as f:
        f.write(b' ' * (512 * 1024))
    assert gamehub_bp._curtain_install_dir(123) is None
    assert gamehub_bp._curtain_install_dir(True) is None
    outside = _manifest(tmp_path / 'elsewhere', 'Other')
    path.unlink()
    try:
        path.symlink_to(outside)
    except OSError:
        # Windows without developer mode: simulate a junction on steamapps.
        _manifest(root, 'Valid')
        original = _common._is_link_or_reparse
        monkeypatch.setattr(_common, '_is_link_or_reparse', lambda p: p == path.parent or original(p))
    assert gamehub_bp._curtain_install_dir(123) is None


def _library_vdf(root, directory, libraries):
    vdf = root / directory / 'libraryfolders.vdf'
    vdf.parent.mkdir(parents=True, exist_ok=True)
    vdf.write_text(''.join(f'"path" {json.dumps(str(p))}\n' for p in libraries), encoding='utf-8')
    return vdf


def test_curtain_library_probe_budget(tmp_path, monkeypatch):
    root = tmp_path / 'Steam'
    libraries = [tmp_path / f'library{i}' for i in range(90)]
    vdf = _library_vdf(root, 'steamapps', libraries)
    _manifest(libraries[63], 'BeyondBudget')  # Steam itself occupies the first slot.
    monkeypatch.setattr(_common, 'steam_roots', lambda: [root])
    monkeypatch.setattr(_common, '_LIBS', [])
    monkeypatch.delenv(_common.LIBRARIES_ENV, raising=False)
    probes = []
    is_dir = Path.is_dir

    def track(path):
        if path.name == 'steamapps':
            probes.append(path.parent)
        return is_dir(path)

    read = Mock(wraps=_common.read_prefix)
    monkeypatch.setattr(Path, 'is_dir', track)
    monkeypatch.setattr(_common, 'read_prefix', read)
    assert gamehub_bp._curtain_install_dir(123) is None
    manifests = [p.parent.parent for (p, _), _kwargs in read.call_args_list if p.suffix == '.acf']
    assert len(probes) <= 64 and len(manifests) <= 64
    assert set(probes + manifests) <= {root, *libraries[:63]}
    assert any(p == vdf and size <= 512 * 1024 + 1 for (p, size), _kwargs in read.call_args_list)
    _manifest(libraries[62], 'LastAllowed')
    assert gamehub_bp._curtain_install_dir(123) == 'LastAllowed'


@pytest.mark.parametrize('directory', ['steamapps', 'config'])
def test_curtain_library_vdf_bounds_and_links(tmp_path, monkeypatch, directory):
    root, library = tmp_path / 'Steam', tmp_path / 'library'
    monkeypatch.setattr(_common, 'steam_roots', lambda: [root])
    _manifest(library, 'Valid')
    vdf = _library_vdf(root, directory, [library])
    assert gamehub_bp._curtain_install_dir(123) == 'Valid'
    with vdf.open('ab') as stream:
        stream.write(b' ' * (512 * 1024))
    assert gamehub_bp._curtain_install_dir(123) is None
    vdf.unlink()
    target = _library_vdf(tmp_path, 'outside', [library])
    try:
        vdf.symlink_to(target)
    except OSError:
        # Simulate a reparse point when Windows denies symlink creation.
        _library_vdf(root, directory, [library])
        original = _common._is_link_or_reparse
        monkeypatch.setattr(_common, '_is_link_or_reparse', lambda p: p == vdf or original(p))
    assert gamehub_bp._curtain_install_dir(123) is None


@pytest.mark.parametrize('exe', """
chrome msedge firefox opera brave telegram discord obs64 spotify code windowsterminal wt notepad
steamtours larianlauncher paradoxlauncher bethesdanetlauncher hoyolauncher hyp capcomlauncher
eaanticheat.gameservice eaanticheat.gameservicelauncher easyanticheat_eos beservice_x64
pspc_sdk_runtime unrealcefsubprocess crashreportclient shadercompileworker wgc gog_galaxy_client
battleyeLauncher vanguard_helper eaanticheat64 easyanticheatBoot crashreporter pspc_sdk_test
""".split())
def test_ignored_even_under_game_folder(exe):
    assert curtain._ignored_exe('SteamApps/Common/Game/' + exe.upper() + '.EXE')


def test_expected_dir_grace_and_priority(monkeypatch):
    folder = 'God of War Ragnarok'
    base = 'Library/SteamApps/Common/' + folder
    paths = {1: base + '/CHROME.exe', 2: base + '_fake/game.exe',
             3: base + '/../other/game.exe', 4: 'external/game.exe',
             5: base.replace('SteamApps', 'notsteamapps') + '/game.exe',
             6: base + '/bin/BattlEyeSvc.exe', 7: '', 8: base + '/real.exe', 9: base + '/own.exe'}
    monkeypatch.setattr(curtain, '_snapshot_large_windows', lambda **_: set(paths))
    monkeypatch.setattr(curtain, '_hwnd_exe_path', paths.get)
    def find(elapsed, hint=folder):
        return curtain._find_new_game_window({8}, 9, expected_dir=hint, elapsed_s=elapsed)

    assert find(2.499) is None
    assert find(2.5) == 2
    assert find(0, '') == find(0, None) == 2
    paths[10] = base.upper() + r'\Bin\game.exe'
    assert find(0) == find(3) == find(0, base) == 10
    del paths[10], paths[2], paths[3], paths[5]
    assert find(2.4) is None and find(2.6) == 4
    del paths[4]
    assert find(10) is None


def _mock_win32_platform(monkeypatch):
    monkeypatch.setattr(curtain, 'os', SimpleNamespace(name='nt', environ=os.environ, getpid=os.getpid))
    if not hasattr(ctypes, 'WINFUNCTYPE'):
        monkeypatch.setattr(ctypes, 'WINFUNCTYPE', ctypes.CFUNCTYPE, raising=False)


@pytest.mark.parametrize('success', [True, False])
def test_process_path_normalized_and_query_handle_closed(monkeypatch, success):
    _mock_win32_platform(monkeypatch)
    user, kernel = Mock(), Mock()
    user.GetWindowThreadProcessId.side_effect = lambda _, pid: setattr(pid._obj, 'value', os.getpid()+1)
    kernel.OpenProcess.return_value = 55
    def query(handle, flags, buf, size):
        assert handle == 55 and len(buf) == size._obj.value
        buf.value = 'Library/SteamApps/Common/Title/../Title/Bin/PLAY.EXE'
        return success
    kernel.QueryFullProcessImageNameW.side_effect = query
    monkeypatch.setattr(curtain, '_get_win32', lambda: (user, None, kernel))
    assert curtain._hwnd_exe_path(34) == (r'library\steamapps\common\title\bin\play.exe' if success else '')
    kernel.OpenProcess.assert_called_once_with(0x1000, False, os.getpid()+1)
    kernel.CloseHandle.assert_called_once_with(55)


@pytest.mark.parametrize('bad', [None, True, 99, {}, '#fff', 'aabbcc', '#000000\n', '#xyz000',
                                 '#112233ff', ' #abcdef', '#abc123; color:red', 'rgb(1,2,3)'])
def test_untrusted_accent(bad):
    assert curtain.validate_accent_hex(bad) is None
    assert curtain.validate_accent_hex('#0aC3FF') == '#0ac3ff'


@pytest.mark.parametrize('dims', [(1280, 720, 1920, 1080), (720, 1280, 1080, 1920),
                                  (1920, 1080, 3440, 1440), (16, 16, 320, 200)])
def test_zoom_is_centered_eased_and_bounded(dims):
    sx, sy, w, h = curtain._cover_crop(*dims)
    crops = [curtain._zoom_crop(*dims, i / 30) for i in range(181)]
    assert crops[0] == (sx, sy, w, h) == curtain._zoom_crop(*dims, -1)
    assert crops[-1] == curtain._zoom_crop(*dims, 100)
    for i, (x, y, cw, ch) in enumerate(crops):
        assert 0 < cw <= w and 0 < ch <= h
        assert (2*x + cw, 2*y + ch) == (2*sx + w, 2*sy + h)
        if i:
            assert cw <= crops[i-1][2] and ch <= crops[i-1][3]
    for index, zoom in [(45, 1.001875), (90, 1.015), (180, 1.03)]:
        assert abs(crops[index][2] - w / zoom) <= 1
        assert abs(crops[index][3] - h / zoom) <= 1


def _bmp():
    pixels = bytes([64, 128, 192]) * (320 * 180)
    return (struct.pack('<2sIHHI', b'BM', len(pixels)+54, 0, 0, 54)
            + struct.pack('<IiiHHIIiiII', 40, 320, 180, 1, 24, 0, len(pixels), 0, 0, 0, 0)
            + pixels)


@pytest.fixture
def worker_window(monkeypatch):
    _mock_win32_platform(monkeypatch)
    user, gdi, kernel = Mock(), Mock(), Mock()
    user.CreateWindowExW.return_value = 77
    user.PeekMessageW.return_value = user.GetAsyncKeyState.return_value = 0
    monkeypatch.setattr(curtain, '_get_win32', lambda: (user, gdi, kernel))
    monkeypatch.setattr(curtain, '_ensure_wnd_class', lambda: True)
    monkeypatch.setattr(curtain, '_resolve_monitor_rect', lambda *_: (0, 0, 640, 360))
    clock = SimpleNamespace(now=0.)
    clock.monotonic = lambda: clock.now
    clock.sleep = lambda dt: setattr(clock, 'now', clock.now + dt)
    monkeypatch.setattr(curtain, 'time', clock)
    return user, gdi, clock


@pytest.mark.parametrize('motion,frame', [(False, True), (True, True), (True, False)])
def test_wait_phase_motion_only_with_art(worker_window, motion, frame):
    user, gdi, _ = worker_window
    curtain._run_curtain_window(_bmp() if frame else None, '', 2, .4, .2, True,
                                threading.Event(), reduced_motion=not motion, accent_hex='#ff0000')
    if motion and frame:
        assert 59 <= user.InvalidateRect.call_count <= 61
        assert gdi.StretchDIBits.call_count > 1
        colors = {c.args[1] for c in gdi.SetDCBrushColor.call_args_list}
        assert len(colors) > 10 and 0 < min(colors) < max(colors) <= 255
    else:
        user.InvalidateRect.assert_not_called()
        gdi.SetDCBrushColor.assert_not_called()
        assert gdi.StretchDIBits.call_count == int(frame)
    gdi.DeleteDC.assert_called_once()
    user.DestroyWindow.assert_called_once_with(77)


@pytest.mark.parametrize('motion', [True, False])
def test_start_clean_scene_holds_one_blit_then_fades(worker_window, monkeypatch, motion):
    user, gdi, clock = worker_window
    monkeypatch.delenv('CONTINUE_NO_LAUNCH_CURTAIN', raising=False)
    monkeypatch.setattr(curtain, '_resolve_monitor_rect', lambda *_: (0, 0, 320, 180))
    zoom = Mock(wraps=curtain._zoom_crop)
    monkeypatch.setattr(curtain, '_zoom_crop', zoom)
    result = curtain.start_curtain(bmp_b64=base64.b64encode(_bmp()).decode(), title='Game',
                                   clean_scene=True, reduced_motion=not motion, preview_only=True,
                                   max_wait_s=2, accent_hex='#ff0000')
    assert result['started'] and result['has_frame']
    with curtain._LOCK:
        worker = curtain._ACTIVE_THREAD
    if worker:
        worker.join(5)
        assert not worker.is_alive()
    assert clock.now >= 2 + .28 + .55
    gdi.StretchDIBits.assert_called_once()
    assert gdi.StretchDIBits.call_args.args[1:9] == (0, 0, 320, 180, 0, 0, 320, 180)
    zoom.assert_not_called()
    gdi.SetDCBrushColor.assert_not_called()
    user.FillRect.assert_not_called()
    user.DrawTextW.assert_not_called()
    user.InvalidateRect.assert_not_called()
    alpha = [call.args[2] for call in user.SetLayeredWindowAttributes.call_args_list]
    fade = alpha[alpha.index(255):]
    assert fade == sorted(fade, reverse=True) and fade[-1] == 0 and len(set(fade)) > 10
    gdi.DeleteDC.assert_called_once()
    gdi.DeleteObject.assert_called_once()
    user.DestroyWindow.assert_called_once_with(77)


@pytest.mark.parametrize('directory,earliest', [('Target', .2), ('Target_fake', 2.5)])
def test_worker_grace_runs_from_fade_in_and_preserves_settle(worker_window, monkeypatch, directory, earliest):
    _, _, clock = worker_window
    monkeypatch.setattr(curtain, '_snapshot_large_windows', lambda **_: {44} if clock.now else set())
    monkeypatch.setattr(curtain, '_hwnd_exe_path', lambda _: f'Steamapps/Common/{directory}/game.exe')
    curtain._run_curtain_window(None, '', 9, .4, .2, False, threading.Event(), expected_dir='Target')
    assert earliest + .4 + .2 <= clock.now < earliest + .4 + .2 + .15


@pytest.mark.skipif(os.name != 'nt', reason='Win32 GDI')
def test_real_gdi_50_ticks_no_leaks():
    user, gdi, kernel = curtain._get_win32()
    count = user.GetGuiResources
    count.argtypes, count.restype = [ctypes.c_void_p, ctypes.c_ulong], ctypes.c_ulong
    pixel = gdi.GetPixel
    pixel.argtypes, pixel.restype = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int], ctypes.c_ulong
    hwnd = user.CreateWindowExW(0, 'STATIC', '', 0x80000000, 0, 0, 640, 360,
                                None, None, kernel.GetModuleHandleW(None), None)
    assert hwnd
    try:
        parsed = curtain.parse_bmp24(_bmp())
        before = count(-1, 0)
        cache = curtain._create_frame_cache(user, gdi, hwnd, parsed, '', 640, 360)
        assert cache
        try:
            allocated = count(-1, 0)
            assert allocated >= before + 2
            previous = None
            for tick in range(50):
                previous = curtain._animate_frame(user, gdi, hwnd, cache[0], parsed, 640, 360,
                                                  tick / 8, (255, 0, 0), previous)
                assert previous is not None
                assert pixel(cache[0], 20, 357) == 0x4080c0
                assert 0 < pixel(cache[0], 20, 358) == pixel(cache[0], 20, 359) <= 255
            assert count(-1, 0) == allocated
        finally:
            curtain._delete_frame_cache(gdi, cache)
        delta = count(-1, 0) - before
        print(f'50 native ticks, GDI delta: {delta}')
        assert delta == 0
    finally:
        user.DestroyWindow(hwnd)


@pytest.fixture(scope='module')
def webm(browser):
    return desktop.synthetic_webm(browser)


@pytest.mark.parametrize('live', [True, False])
def test_bp_sfw_enable_blocks_play_until_fresh_card(browser, webm, live):
    settings = {**desktop.SETTINGS, 'launch_curtain': True, 'sfw_mode': False,
                'live_bg': 'always' if live else 'off'}
    page = desktop.mount(browser, desktop.CARD, settings, desktop=False, gamepad=True,
                         real_media=webm if live else None)
    try:
        page.evaluate('__dt.bp()')
        page.wait_for_function("document.querySelector('.gh-panel .gh-title')?.textContent === 'SOUTH VALE'")
        if live:
            page.wait_for_function("document.querySelector('video.gh-bg')?.readyState >= 2")
        page.evaluate("""() => {
          const bridge = window.__ghBridge;
          window.cards = [];
          window.__ghBridge = raw => {
            const rpc = JSON.parse(raw);
            if (rpc.method === 'get_card') cards.push(rpc);
            else bridge(raw);
          };
          __dt.call('get_card', 2124490);
          return __dt.publish({...__fixture.settings, sfw_mode:true});
        }""")
        page.wait_for_function("cards.filter(r => r.args[0] === 2124490).length >= 2")
        if live:
            page.wait_for_function("document.querySelector('video.gh-bg')?.readyState >= 2")
        result = page.evaluate("""async live => {
          const [stale, refresh] = cards.filter(r => r.args[0] === 2124490);
          const reply = (rpc, value) => __ghPC.reply(rpc.id, true, value, rpc.generation);
          const root = document.querySelector('.gh-root[data-appid="2124490"]');
          if (!live) {
            const canvas = document.createElement('canvas'), art = new Image();
            art.src = canvas.toDataURL();
            art.className = 'gh-bg';
            art.dataset.appid = '2124490';
            root.querySelectorAll('img.gh-bg').forEach(img => img.remove());
            root.append(art);
            await art.decode();
          }
          const events = [], proto = CanvasRenderingContext2D.prototype;
          for (const name of ['drawImage', 'fillText', 'getImageData']) {
            const original = proto[name];
            proto[name] = function(...args) {
              events.push(name);
              return original.apply(this, args);
            };
          }
          window.fetch = (url, init) => {
            if (url.endsWith('/api/launch_curtain') && init.method === 'POST')
              events.push(JSON.parse(init.body).bmp_b64 ? 'BMP POST' : 'POST');
            return Promise.resolve({ok:true});
          };
          const play = () => document.querySelector('#play').click();
          play(); // Old video/art and subtitle are mounted, refresh still in flight.
          reply(stale, __fixture.card);
          play();
          reply(refresh, {sfw_pending:true});
          play();
          const blocked = events.splice(0);
          __dt.call('get_card', 2124490);
          reply(cards.at(-1), __fixture.card);
          play(); // Blocked clicks must not consume the launch debounce.
          return {blocked, allowed:events, clicks:__played};
        }""", live)
        assert result['clicks'] == 4
        assert result['blocked'] == []
        assert result['allowed'].count('BMP POST') == 1
        assert 'drawImage' in result['allowed']
        assert ('fillText' in result['allowed']) == (not live)
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.fixture(params=['desktop', 'bp'])
def surface(request, browser):
    is_desktop = request.param == 'desktop'
    def capture(card, reduced=False, accent='#12aBcD', video=None, blocked=None, taint=False):
        settings = {**desktop.SETTINGS, 'live_bg': 'always' if video else 'off', 'launch_curtain': True}
        page = desktop.mount(browser, card, settings, desktop=is_desktop, gamepad=not is_desktop,
                             real_media=video)
        try:
            page.emulate_media(reduced_motion='reduce' if reduced else 'no-preference')
            if not is_desktop:
                page.evaluate('__dt.bp()')
            page.wait_for_function('window.__cardReplies > 0')
            page.evaluate('() => new Promise(requestAnimationFrame)')
            if video:
                page.wait_for_function("""() => {
                  const v=document.querySelector('video.continue-desktop-video, video.gh-bg');
                  return v?.readyState >= 2 && v.videoWidth === 160 && !v.paused;
                }""")
            result = page.evaluate("""async ([desktop, accent, live, blocked, taint]) => {
              const canvas=document.createElement('canvas');
              canvas.width=320; canvas.height=180;
              const ctx=canvas.getContext('2d');
              ctx.fillStyle='#233142'; ctx.fillRect(0,0,320,180);
              const hero=new Image(), logo=new Image();
              hero.dataset.appid=logo.dataset.appid='2124490';
              hero.src=canvas.toDataURL();
              ctx.fillStyle='#ffa000'; ctx.fillRect(0,0,320,180);
              logo.src=canvas.toDataURL();
              await Promise.all([hero.decode(),logo.decode()]);
              // Leave owned native art available even if policy removed the Continue card.
              document.querySelector('.fixture_HeaderBackgroundImage').replaceChildren(hero);
              document.querySelector('#logo').replaceChildren(logo);
              const root=document.querySelector('.gh-root[data-appid="2124490"]');
              if (!desktop && root) {
                root.querySelectorAll('img.gh-bg,.gh-logo').forEach(n=>n.remove());
                const bg=hero.cloneNode(), mark=logo.cloneNode();
                bg.className='gh-bg'; mark.className='gh-logo'; root.append(bg,mark);
                await Promise.all([bg.decode(),mark.decode()]);
              }
              const owner=desktop ? document.querySelector('.continue-desktop-overlay') : root;
              owner?.style.setProperty('--cd-accent',accent);
              const video=document.querySelector('video.continue-desktop-video, video.gh-bg');
              if (live && !(video?.readyState >= 2 && video.videoWidth === 160)) throw Error('No frame');
              if (blocked) {
                // Both replies land while the old live DOM is still on screen.
                const calls=[];
                window.__ghBridge=raw=>calls.push(JSON.parse(raw));
                __dt.call('get_card',2124490);
                __dt.call('get_card',2124490);
                const [old,latest]=calls;
                __ghPC.reply(latest.id,true,{[blocked]:true},latest.generation);
                __ghPC.reply(old.id,true,{appid:2124490,progress_state:'ready'},old.generation);
              }
              const requests=[], text=[], draws=[];
              let rawFrame=null;
              const proto=CanvasRenderingContext2D.prototype, fill=proto.fillText, draw=proto.drawImage;
              proto.fillText=function(line,x,y) {
                text.push({line,x,y,align:this.textAlign,width:this.measureText(line).width});
                return fill.apply(this,arguments);
              };
              proto.drawImage=function(src,x,y) {
                draws.push({x,y,w:src.width,h:src.height,layer:src instanceof HTMLCanvasElement,
                            video:src===video,crop:src===video ? [...arguments].slice(1) : null});
                if (taint && src===video) throw new DOMException('Tainted frame','SecurityError');
                draw.apply(this,arguments);
                // Freeze the actual decoded frame at draw time. Playback can advance
                // during encoding, so drawing the video again is not a stable oracle.
                if (src===video) rawFrame=this.getImageData(0,0,this.canvas.width,this.canvas.height);
              };
              window.fetch=(url,init)=>{
                const {bmp_b64,...payload}=JSON.parse(init.body);
                const bytes=atob(bmp_b64||'');
                const int=i=>bytes.charCodeAt(i)+256*bytes.charCodeAt(i+1);
                const w=int(18), h=int(22);
                const pixel=(x,y)=>[2,1,0].map(i=>bytes.charCodeAt(54+(h-1-y)*((w*3+3)&~3)+3*x+i));
                const line=pixel(Math.round(w/2),Math.round(h*.76));
                let mismatches=0;
                if (live && !taint && w && h) {
                  // Compare every BGR pixel, including the logo, text, vignette and bar regions.
                  const rgba=rawFrame.data;
                  for(let y=0;y<h;y++) {
                    let p=54+(h-1-y)*((w*3+3)&~3), i=y*w*4;
                    for(let x=0;x<w;x++,p+=3,i+=4)
                      if (bytes.charCodeAt(p)!==rgba[i+2] || bytes.charCodeAt(p+1)!==rgba[i+1]
                          || bytes.charCodeAt(p+2)!==rgba[i]) mismatches++;
                  }
                }
                requests.push({payload,hasBMP:bytes.startsWith('BM'),w,h,line,bpp:int(28),mismatches,
                               logo:pixel(Math.round(w/2),Math.round(h*.6))});
                return Promise.resolve({ok:true});
              };
              try { document.querySelector('#play').click(); }
              finally { proto.fillText=fill; proto.drawImage=draw; }
              return {requests,text,draws};
            }""", [is_desktop, accent, bool(video), blocked, taint])
            assert not page._desktop_errors
            return result
        finally:
            page.close()
    return capture


def test_clean_scene_only_decoded_video_pixels(surface, webm):
    result = surface({**desktop.CARD, 'media': {'rec': 'media/fixture.webm'}}, video=webm)
    request, = result['requests']
    assert request['payload']['clean_scene'] is True
    assert request['hasBMP'] and request['bpp'] == 24 and request['mismatches'] == 0
    assert (request['w'], request['h']) == (1440, 900)
    assert not result['text']
    draw, = result['draws']
    # A 160x90 video on a 16:10 monitor loses exactly 8 pixels from each side.
    assert draw['video'] and draw['crop'] == [8, 0, 144, 90, 0, 0, request['w'], request['h']]


def test_failed_video_capture_falls_back_to_styled_image(surface, webm):
    result = surface({**desktop.CARD, 'media': {'rec': 'media/fixture.webm'}}, video=webm, taint=True)
    request, = result['requests']
    assert request['payload']['clean_scene'] is False and request['hasBMP']
    assert result['draws'][0]['video'] and result['draws'][-1]['layer']
    assert result['text'][0]['line'] == 'SOUTH VALE'


@pytest.mark.parametrize('flag', ['sfw_hidden', 'sfw_pending', 'sfw_suppressed', 'adult_game', 'is_adult'])
def test_privacy_reply_blocks_ready_video_and_stale_card(surface, webm, flag):
    result = surface({**desktop.CARD, 'media': {'rec': 'media/fixture.webm'}}, video=webm, blocked=flag)
    assert result == {'requests': [], 'text': [], 'draws': []}


def test_canvas_save_and_accent_in_real_bmp(surface):
    card = {**desktop.CARD, 'block': {'title': '  South\n   Vale  ', 'sub': 'Do not include objective'}}
    result = surface(card, reduced=True)
    request, = result['requests']
    payload = request['payload']
    assert request['hasBMP'] and request['bpp'] == 24
    assert payload['clean_scene'] is False
    assert request['logo'] == [255, 160, 0]
    assert payload['reduced_motion'] is True and payload['fade_s'] == .2
    assert payload['accent_hex'].lower() == '#12abcd'
    assert request['line'] == [0x12, 0xab, 0xcd]
    assert 'Vale' not in json.dumps(payload)
    text, = result['text']
    assert text['line'] == 'South Vale'
    assert text['align'] == 'center' and abs(text['x'] - request['w']/2) <= 1
    layer, = [d for d in result['draws'] if d['layer']]
    assert abs(layer['x'] + layer['w']/2 - text['x']) <= 1
    assert layer['y'] + layer['h'] < text['y'] < request['h']


def test_canvas_limits_and_no_save(surface, request):
    result = surface({**desktop.CARD, 'block': {'title': 'Chapter ' + '山' * 100}},
                     accent='#ffffff; background: red')
    req, = result['requests']
    assert req['payload']['reduced_motion'] is False
    styles = json.loads((ROOT / 'plugin/assets/game_styles.json').read_text(encoding='utf-8'))
    expected_accent = '#b0120e' if request.node.callspec.params.get('surface') == 'desktop' else styles[str(desktop.CARD['appid'])]['accent']
    assert req['payload']['accent_hex'] == expected_accent
    text, = result['text']
    assert text['line'].endswith('…') and len(text['line']) <= 72
    assert text['width'] <= req['w'] * .84
    result = surface({**desktop.CARD, 'progress_state': 'no_save', 'block': None})
    assert result['requests'][0]['hasBMP'] and not result['text']


@pytest.mark.parametrize('flag', ['sfw_pending', 'sfw_hidden', 'sfw_suppressed', 'adult_game', 'is_adult'])
def test_protected_card_never_captured(surface, flag):
    result = surface({**desktop.CARD, flag: True})
    assert result == {'requests': [], 'text': [], 'draws': []}
