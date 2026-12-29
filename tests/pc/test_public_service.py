"""Public PC runtime tests: temporary application only, never owner Steam."""
import importlib.util
import json
import socket
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SOURCE = (Path(__file__).resolve().parents[2] / 'pc')


@pytest.mark.parametrize('store_error', [OSError('offline'), ValueError('bad JSON'), AttributeError('bad shape')])
def test_hltb_supplied_title_does_not_require_store(tmp_path, monkeypatch, store_error):
    sys.path.insert(0, str(SOURCE))
    import hltb_stdlib
    calls = []
    def response(url, headers=None, data=None):
        calls.append(url)
        if 'steampowered' in url:
            raise store_error
        if '/init?' in url:
            return {'token': 'offline-token'}
        assert json.loads(data)['searchTerms'] == ['portal']
        return {'data': [{'game_name': 'Portal', 'comp_main': 36000}]}
    monkeypatch.setattr(hltb_stdlib.HLTB, '_json', staticmethod(response))
    h = hltb_stdlib.HLTB(tmp_path)
    assert h._lookup(400, 'Portal', False)['main'] == 10
    assert not any('steampowered' in url for url in calls)
    assert hltb_stdlib.HLTB(tmp_path).cached(400)['main'] == 10


@pytest.mark.parametrize('store_reply', [OSError('timeout'), ValueError('malformed JSON'), []])
def test_hltb_optional_store_failure_after_supplied_title_miss(tmp_path, monkeypatch, store_reply):
    sys.path.insert(0, str(SOURCE))
    import hltb_stdlib
    calls = []
    def response(url, *args):
        calls.append(url)
        if 'steampowered' in url:
            if isinstance(store_reply, Exception):
                raise store_reply
            return store_reply
        return {'token': 'offline-token', 'data': []}
    monkeypatch.setattr(hltb_stdlib.HLTB, '_json', staticmethod(response))
    h = hltb_stdlib.HLTB(tmp_path)
    assert h._lookup(400, 'Supplied Title', False) is None
    assert 'howlongtobeat' in calls[0] and 'steampowered' in calls[-1]
    assert '400' in h.cache


def module():
    assert (SOURCE / 'gamehub_bp.py').exists(), 'public entrypoint missing'
    sys.path.insert(0, str(SOURCE))
    spec = importlib.util.spec_from_file_location('continue_public_service', SOURCE / 'gamehub_bp.py')
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize('cdp_host', ['127.0.0.1', 'localhost'])
def test_loopback_requests_bypass_environment_and_system_proxies(tmp_path, monkeypatch, cdp_host):
    """Exercise the real urllib handler chain without connecting any socket."""
    import io
    import types
    mod = module()
    import public_theme_cdp
    import pc_cdp
    hosts = []
    class Capture(urllib.request.HTTPHandler):
        def http_open(self, req):
            hosts.append(req.host)
            if req.selector.endswith('/json'):
                body = [{'title': 'SharedJSContext', 'webSocketDebuggerUrl': 'ws://127.0.0.1:18080/devtools/fixture'}]
            else:
                body = {'service': 'ContinueBigPicture', 'pid': 4242}
            response = urllib.response.addinfourl(io.BytesIO(json.dumps(body).encode()), {}, req.full_url, 204 if req.data is not None else 200)
            response.msg = 'OK'
            return response
    # getproxies covers registry/system proxy configuration as well as env vars.
    monkeypatch.setattr(urllib.request, 'getproxies', lambda: {'http': 'http://fixtureproxy.invalid:3128'})
    monkeypatch.setattr(urllib.request, 'proxy_bypass', lambda host: False)
    build = urllib.request.build_opener
    monkeypatch.setattr(urllib.request, 'build_opener', lambda *handlers: build(*handlers, Capture()))
    monkeypatch.setattr(urllib.request, '_opener', None)
    config = types.SimpleNamespace(cef=f'http://{cdp_host}:18080', cdp_port=18080)
    assert mod.shared_ctx_ws(config)
    theme = public_theme_cdp.ThemeInjector.__new__(public_theme_cdp.ThemeInjector)
    theme.config = config
    assert theme.targets()
    monkeypatch.setattr(pc_cdp, 'BASE', config.cef)
    assert pc_cdp.targets()
    (tmp_path / 'service_ready.json').write_text(json.dumps({'pid': 4242, 'media_port': 18793, 'cdp_port': 18080, 'token': 'fixture'}))
    assert mod.status(tmp_path)['service_alive']
    assert mod.stop_service(tmp_path)
    # External downloads still inherit the default proxy.
    with urllib.request.urlopen('http://downloads.invalid/fixture', timeout=1):
        pass
    assert hosts[:-1] == [f'{cdp_host}:18080'] * 3 + ['127.0.0.1:18793', '127.0.0.1:18080', '127.0.0.1:18793']
    assert hosts[-1] == 'fixtureproxy.invalid:3128'


def test_bootstrap_retries_and_resets_backoff_on_context_change():
    mod=module()
    class Session:
        context_revision=0
        calls=0
        marker=None
        def evaluate(self,js,**kwargs):
            if js=='ready':return True
            if js=='bundle':
                self.calls+=1
                if self.calls<2:raise RuntimeError('transient')
                self.marker='version'
                return
            return self.marker
    s=Session();retry=mod.InjectionRetry()
    assert not retry.tick(s,'bundle','version','ready',now=0)
    assert not retry.tick(s,'bundle','version','ready',now=2)
    assert s.calls==1
    assert retry.tick(s,'bundle','version','ready',now=3)
    assert not retry.tick(s,'bundle','version','ready',now=4)
    assert s.calls==2
    s.marker=None;s.context_revision+=1
    assert retry.tick(s,'bundle','version','ready',now=4)
    assert s.calls==3


def test_partial_bundle_failure_clears_marker_and_retries():
    mod = module()
    class Session:
        context_revision = 0
        marker = None
        attempts = 0
        def evaluate(self, js, **kwargs):
            if js == 'ready':
                return True
            if js == 'bundle':
                self.attempts += 1
                self.marker = 'version'
                if self.attempts == 1:
                    raise RuntimeError('desktop module failed after suffix')
            elif '.ver = null' in js:
                self.marker = None
            return self.marker
    session = Session()
    retry = mod.InjectionRetry()
    assert not retry.tick(session, 'bundle', 'version', 'ready', now=0)
    assert session.marker is None, 'partial injection must not retain a successful marker'
    assert retry.tick(session, 'bundle', 'version', 'ready', now=3)
    assert session.attempts == 2


def test_idle_injection_checks_marker_without_webpack_discovery():
    mod = module()
    class Session:
        context_revision = 0
        marker = 'version'
        discovery = 0
        evaluations = 0
        def evaluate(self, js, **kwargs):
            self.evaluations += 1
            if js == 'ready':
                self.discovery += 1
                return True
            assert js != 'bundle'
            return self.marker
    session = Session()
    retry = mod.InjectionRetry()
    for tick in range(20):
        assert not retry.tick(session, 'bundle', 'version', 'ready', now=tick * 3)
    print(f'idle evaluations/min={session.evaluations}; full discovery/min={session.discovery}')
    assert session.discovery == 0
    assert session.evaluations == 20


def test_rpc_generation_rejects_old_context_reply_with_reused_request_id():
    import subprocess
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const pre=fs.readFileSync('pc/bp_prelude.js','utf8'),suffix=fs.readFileSync('pc/bp_suffix.js','utf8');
const bridge=pre.slice(pre.indexOf('const __ghPending'),pre.indexOf('const routerHook'));
const reply=suffix.match(/  reply\(id, ok, value, generation\) \{[\s\S]*?\n  \},/)[0].trim().replace(/,$/,'');
const messages=[],window={__ghBridge:raw=>messages.push(JSON.parse(raw))};
function context(){vm.runInNewContext(bridge+';const _pcReleaseCurtain=()=>{};window.__ghPC={'+reply+'};window.request=call;', {window,setTimeout:()=>0,clearTimeout:()=>{}});}
(async()=>{
 context();window.request('get_card',111);
 context();let resolved=false,value;
 window.request('get_settings').then(v=>{resolved=true;value=v});
 assert.equal(messages[0].id,messages[1].id);
 window.__ghPC.reply(messages[0].id,true,{appid:111,old_context:true},messages[0].generation);
 await Promise.resolve();assert(!resolved,'old game reply resolved new settings request');
 window.__ghPC.reply(messages[1].id,true,{settings:true},messages[1].generation);
 await Promise.resolve();assert(resolved && value.settings);
 console.log('RPC_GENERATIONS_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
'''
    result = subprocess.run(['node', '-e', script], cwd=SOURCE.parent, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


def test_rpc_replies_survive_unrelated_contexts_but_not_a_lost_origin():
    import types
    mod = module()
    session = mod.Session.__new__(mod.Session)
    session.context_revision, session.cleared, session.gone_contexts = 1, 0, set()
    sent, calls = [], []
    session.send = lambda method, params, **kwargs: sent.append(params)
    payload = json.dumps({'id': 1, 'generation': 'client-one', 'method': 'get_settings', 'args': []})

    def during(change=lambda: None):
        def call(*args):
            calls.append(1)
            change()
            return {'fixture': True}
        session.backend = types.SimpleNamespace(call=call)
        session.handle(payload, context_id=77, cleared=0)

    during()
    assert len(sent) == 1 and sent[0]['contextId'] == 77 and 'client-one' in sent[0]['expression']
    def unrelated():
        session.context_revision += 1
        session.gone_contexts.add(78)
    during(unrelated)
    assert len(sent) == 2, 'an iframe opening or closing must not drop a live window reply'
    during(lambda: session.gone_contexts.add(77))
    assert len(sent) == 2, 'reply from destroyed context must be discarded'
    during()
    assert len(calls) == 3, 'queued call of a destroyed context must be discarded before backend dispatch'
    session.gone_contexts, session.cleared = set(), 1
    during()
    assert len(calls) == 3, 'queued call from before a page reload must be discarded'


def test_reader_tracks_lost_contexts():
    mod = module()
    session = mod.Session.__new__(mod.Session)
    session.alive, session.context_revision, session.cleared, session.gone_contexts = True, 0, 0, set()
    session.lock, session.waiting, session.backend, session.pool = threading.Lock(), {}, None, None
    events = [{'method': 'Runtime.executionContextCreated', 'params': {'context': {'id': 5}}},
              {'method': 'Runtime.executionContextDestroyed', 'params': {'executionContextId': 5}}]
    session.ws = type('Ws', (), {'recv': lambda self: json.dumps(events.pop(0)) if events else (_ for _ in ()).throw(OSError())})()
    session.read_loop()
    assert session.context_revision == 2 and session.gone_contexts == {5} and session.cleared == 0


@pytest.mark.parametrize('shared_pool', [False, True])
@pytest.mark.parametrize('payload,dispatch', [
    ('[]', None), ('null', None), ('1', None), ('"hi"', None), ('{bad', None),
    (None, None), ([], None), (1, None), (' ' * 65537, None),
    ('[' * 2000 + '0' + ']' * 2000, None),
    ('{"method":[]}', 'fast'), ('{"method":{}}', 'fast'),
    ('{"method":"get_settings"}', 'fast'), ('{"method":"get_about"}', 'slow'),
], ids=['array', 'null', 'number', 'string', 'malformed', 'nonstring-null', 'nonstring-list',
        'nonstring-number', 'oversized', 'recursive', 'method-list', 'method-dict', 'fast', 'slow'])
def test_binding_payload_cannot_disconnect_reader(payload, dispatch, shared_pool):
    from concurrent.futures import Future
    from types import SimpleNamespace

    mod = module()
    session = mod.Session.__new__(mod.Session)
    session.alive, session.context_revision, session.cleared, session.gone_contexts = True, 0, 0, set()
    pending, queued = Future(), []
    session.lock, session.waiting, session.backend = threading.Lock(), {7: pending}, object()
    session.pool = SimpleNamespace(submit=lambda *args: queued.append(('fast', args)))
    session.slow_pool = session.pool if shared_pool else SimpleNamespace(submit=lambda *args: queued.append(('slow', args)))
    events = [
        {'method': 'Runtime.bindingCalled', 'params': {'name': '__ghBridge', 'payload': payload, 'executionContextId': 5}},
        {'method': 'Runtime.executionContextCreated', 'params': {'context': {'id': 5}}},
        {'id': 7, 'result': {'fixture': True}},
    ]
    def recv():
        if events:
            return json.dumps(events.pop(0))
        session.alive = False
        return '{}'
    session.ws = SimpleNamespace(recv=recv)
    session.read_loop()
    assert session.context_revision == 1
    assert pending.result(timeout=0)['result'] == {'fixture': True}
    assert [name for name, _ in queued] == ([] if dispatch is None else ['fast' if shared_pool else dispatch])
    if queued:
        assert queued[0][1][1:] == (payload, 5, 0)


def test_send_deadline_interrupts_stalled_writer():
    import time
    mod=module();s=mod.Session.__new__(mod.Session)
    released=threading.Event()
    class Socket:
        def send(self,*args):released.wait(2)
        def abort(self):released.set()
    s.ws=Socket();s.lock=threading.Lock();s.seq=0;s.waiting={};s.alive=True
    started=time.monotonic()
    with pytest.raises(TimeoutError):s.send('fixture',timeout=.03)
    assert time.monotonic()-started<.5
    assert not s.waiting and not s.alive


def test_port_conflict_retries_then_reports_nonzero(tmp_path,monkeypatch):
    import types
    mod=module();waits=[];attempts=[]
    config=types.SimpleNamespace(root=tmp_path,data=tmp_path/'data',media_port=8793,token='fixture',version='0.1.4',ready=tmp_path/'service_ready.json')
    config.ready.write_text('{}')
    def occupied(*args):attempts.append(1);raise OSError('occupied fixture')
    monkeypatch.setattr(mod,'media_server',occupied)
    stop=types.SimpleNamespace(wait=lambda seconds:waits.append(seconds) or False)
    assert mod.serve(config,stop)==3
    assert len(attempts)==5 and waits==[3,3,3,3]
    assert not config.ready.exists()
    assert json.loads((tmp_path/'service-error.json').read_text())['error']=='media_port_occupied'


def test_release_marker_is_required(tmp_path):
    mod = module()
    with pytest.raises(ValueError, match='RELEASE'):
        mod.Config(tmp_path / 'app', tmp_path)


@pytest.fixture
def media(tmp_path):
    mod = module()
    data = tmp_path / 'data'
    data.mkdir()
    (data / 'movie.mp4').write_bytes(b'0123456789')
    (tmp_path / 'secret.mp4').write_bytes(b'private')
    server = mod.media_server(data, 0, token='fixture-token')
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server, tmp_path
    finally:
        server.shutdown()
        server.server_close()
        worker.join(3)


def response(media, target='/movie.mp4', headers=None, method='GET'):
    server, _ = media
    req = urllib.request.Request('http://127.0.0.1:%s%s' % (server.server_port, target), headers=headers or {}, method=method)
    try:
        return urllib.request.urlopen(req, timeout=3)
    except urllib.error.HTTPError as exc:
        return exc


def test_health_reports_current_injection_instead_of_stale_disk_record(media):
    server, _ = media
    for state in ['waiting_steam', 'waiting_components', 'injected', 'waiting_steam']:
        server.injection_state = state
        with response(media, '/__continue_health') as result:
            assert json.load(result).get('injection') == state


def test_media_range_head(media):
    with response(media, headers={'Range': 'bytes=2-5'}) as r:
        assert r.status == 206
        assert r.headers['Content-Range'] == 'bytes 2-5/10'
        assert r.read() == b'2345'
    with response(media, headers={'Range': 'bytes=-3'}) as r:
        assert r.read() == b'789'
    with response(media, method='HEAD') as r:
        assert r.headers['Content-Length'] == '10'
        assert r.read() == b''
    assert response(media, headers={'Range': 'bytes=50-'}).code == 416
    assert response(media, headers={'Range': 'bytes=0-1,3-4'}).code == 416


@pytest.mark.parametrize('target', ['/../secret.mp4', '/%2e%2e/secret.mp4', '/%252e%252e/secret.mp4', '/C:/secret.mp4', '/%5csecret.mp4', '//secret.mp4', '/hub/movie.mp4', '/own/movie.mp4'])
def test_media_rejects_escape(media, target):
    assert response(media, target).code in (400, 404)


def test_media_host_and_header_limit(media):
    assert response(media, headers={'Host': 'evil.invalid'}).code == 403
    assert response(media, headers={'X-Large': 'x' * 17000}).code == 431


def test_media_symlink_outside(media):
    server, root = media
    try:
        (root / 'data/link.mp4').symlink_to(root / 'secret.mp4')
    except OSError:
        pytest.skip('Windows symlink privilege unavailable; junction tested in E2E')
    assert response(media, '/link.mp4').code == 404


def test_public_hltb_uses_stdlib_and_offline_is_empty(tmp_path, monkeypatch):
    assert (SOURCE / 'hltb_stdlib.py').exists(), 'stdlib HLTB missing'
    spec = importlib.util.spec_from_file_location('test_hltb_stdlib', SOURCE / 'hltb_stdlib.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    import asyncio
    monkeypatch.setattr(mod.urllib.request, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(OSError('offline')))
    hltb = mod.HLTB(str(tmp_path))
    assert asyncio.run(hltb.get(10, 'Fixture')) is None


def test_none_stdout_does_not_break_import(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'stdout', None)
    assert module().log is not None

def test_theme_controls_do_not_wait_for_slow_game_metadata():
    import asyncio
    import types
    import time
    mod=module();backend=mod.Backend.__new__(mod.Backend)
    backend.gate=threading.RLock();backend.theme_gate=threading.Lock()
    started=threading.Event();release=threading.Event()
    async def about(_appid):
        started.set()
        while not release.is_set():
            await asyncio.sleep(.01)
        return None
    backend.plugin=types.SimpleNamespace(get_about=about)
    backend.themes=types.SimpleNamespace(METHODS={'themes_list'},call=lambda method,args:['fixture'])
    backend.PUBLIC=mod.Backend.PUBLIC|backend.themes.METHODS
    backend.loop=asyncio.new_event_loop()
    loop_thread=threading.Thread(target=backend.loop.run_forever);loop_thread.start()
    reader=threading.Thread(target=lambda:backend.call('get_about',[42]));reader.start()
    assert started.wait(2)
    timer=threading.Timer(.4,release.set);timer.start()
    try:
        at=time.monotonic()
        assert backend.call('themes_list',[])==['fixture']
        assert time.monotonic()-at<.2,'Theme UI must not queue behind external metadata'
    finally:
        release.set();timer.cancel();reader.join(2)
        backend.loop.call_soon_threadsafe(backend.loop.stop);loop_thread.join(2);backend.loop.close()


def test_service_lock_rejects_second_instance_and_can_be_reacquired(tmp_path):
    mod = module()
    first = mod.ServiceLock(tmp_path)
    second = mod.ServiceLock(tmp_path)
    assert first.acquire()
    try:
        assert not second.acquire()
    finally:
        first.close()
    assert second.acquire()
    second.close()


def test_r18_media_cors_pna_queue_size_patch_home_live_and_bridge_pool_isolation(tmp_path):
    """Regression (VERIFY-R17 #5, #8 + bridge starvation): CORS/PNA for steamloopback.host, backlog 64, patchHomeLive hero regex, and fast/slow bridge pools."""
    import concurrent.futures
    import http.client
    import importlib.util
    import subprocess
    import time
    import types

    mod = module()
    media_dir = tmp_path / 'media'
    media_dir.mkdir(parents=True)
    (media_dir / '367520_hero.jpg').write_bytes(b'\xff\xd8\xff\xe0' + b'A' * 64)
    srv = mod.media_server(tmp_path, 0)
    assert srv.request_queue_size >= 64

    # Check tools/preview.py backlog too
    repo_root = Path(__file__).resolve().parents[2]
    prev_spec = importlib.util.spec_from_file_location('_preview_check', repo_root / 'tools/preview.py')
    prev_mod = importlib.util.module_from_spec(prev_spec)
    prev_spec.loader.exec_module(prev_mod)
    assert prev_mod._PreviewHTTPServer.request_queue_size >= 64

    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    port = srv.server_address[1]
    try:
        # 1. Allowed Steam loopback origin receives CORS + PNA on OPTIONS & GET
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('OPTIONS', '/media/367520_hero.jpg', headers={
            'Origin': 'https://steamloopback.host',
            'Access-Control-Request-Private-Network': 'true',
        })
        opt = conn.getresponse()
        opt.read()
        assert opt.status == 204
        assert opt.getheader('Access-Control-Allow-Origin') == 'https://steamloopback.host'
        assert opt.getheader('Access-Control-Allow-Private-Network') == 'true'
        assert 'Origin' in (opt.getheader('Vary') or '')

        conn.request('GET', '/media/367520_hero.jpg', headers={'Origin': 'https://steamloopback.host'})
        get_ok = conn.getresponse()
        body = get_ok.read()
        assert get_ok.status == 200 and len(body) == 68
        assert get_ok.getheader('Access-Control-Allow-Origin') == 'https://steamloopback.host'
        assert get_ok.getheader('Access-Control-Allow-Private-Network') == 'true'

        # 2. Untrusted foreign origin gets 403 on OPTIONS and no ACAO on GET
        conn.request('OPTIONS', '/media/367520_hero.jpg', headers={'Origin': 'https://evil.example'})
        opt_bad = conn.getresponse()
        opt_bad.read()
        assert opt_bad.status == 403
        conn.request('GET', '/media/367520_hero.jpg', headers={'Origin': 'https://evil.example'})
        get_bad = conn.getresponse()
        get_bad.read()
        assert get_bad.status == 200
        assert get_bad.getheader('Access-Control-Allow-Origin') is None
        conn.close()
    finally:
        srv.shutdown()
        srv.server_close()

    # 3. Session routes slow network RPCs to slow_pool so get_card/get_settings never starve
    assert 'get_about' in mod.SLOW_BRIDGE_METHODS and 'get_hltb' in mod.SLOW_BRIDGE_METHODS
    assert 'get_protondb' in mod.SLOW_BRIDGE_METHODS and 'refresh_media' in mod.SLOW_BRIDGE_METHODS
    assert 'get_card' not in mod.SLOW_BRIDGE_METHODS and 'get_settings' not in mod.SLOW_BRIDGE_METHODS

    fast_pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    slow_pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    release_slow = threading.Event()
    slow_entered = threading.Event()
    fast_done = threading.Event()
    try:
        sess = object.__new__(mod.Session)
        sess.backend = types.SimpleNamespace()
        sess.pool = fast_pool
        sess.slow_pool = slow_pool
        sess.lock = threading.Lock()
        sess.waiting = {}
        sess.alive = True
        sess.context_revision = 0
        sess.cleared, sess.gone_contexts = 0, set()
        payloads = [
            json.dumps({'method': 'Runtime.bindingCalled', 'params': {'name': '__ghBridge', 'payload': json.dumps({'id': 1, 'method': 'get_about', 'args': [367520]})}}),
            json.dumps({'method': 'Runtime.bindingCalled', 'params': {'name': '__ghBridge', 'payload': json.dumps({'id': 2, 'method': 'get_card', 'args': [367520]})}}),
        ]
        idx = {'n': 0}
        def _fake_recv():
            if idx['n'] < len(payloads):
                p = payloads[idx['n']]
                idx['n'] += 1
                if idx['n'] == 2:
                    slow_entered.wait(2)
                return p
            fast_done.wait(2)
            sess.alive = False
            raise ConnectionError('done')
        def _fake_handle(raw, context_id, revision):
            m = json.loads(raw)['method']
            if m == 'get_about':
                slow_entered.set()
                release_slow.wait(3)
            elif m == 'get_card':
                fast_done.set()
        sess.ws = types.SimpleNamespace(recv=_fake_recv)
        sess.handle = _fake_handle
        t0 = time.monotonic()
        sess.read_loop()
        assert fast_done.is_set(), 'get_card starved behind slow get_about!'
        assert time.monotonic() - t0 < 1.5
    finally:
        release_slow.set()
        fast_pool.shutdown(wait=True)
        slow_pool.shutdown(wait=True)

    # 4. patchHomeLive HERO regex & heroId recognize hashed Steam paths, /media/<id>_hero.jpg, and data-continue-hero-original
    node_script = r'''
const fs = require('fs'), assert = require('assert');
const src = fs.readFileSync('plugin/dist/index.js', 'utf8');
const fnStart = src.indexOf('function patchHomeLive()');
const body = src.slice(fnStart, fnStart + 2500);
const mHero = body.match(/const HERO = (\/.*\/);/);
assert(mHero, 'HERO regex not found');
const HERO = eval(mHero[1]);
const extract = raw => { const m = HERO.exec(raw); return m ? (m[1] || m[2] || m[3]) : null; };
assert.equal(extract('https://steamloopback.host/assets/367520/library_hero.jpg'), '367520');
assert.equal(extract('https://steamloopback.host/assets/367520/abcdef0123456789abcdef0123456789abcdef01/library_hero.jpg'), '367520');
assert.equal(extract('http://127.0.0.1:8793/hero4k/367520.jpg'), '367520');
assert.equal(extract('http://127.0.0.1:8793/media/367520_hero.jpg'), '367520');
assert(body.includes('data-continue-hero-original'), 'heroId/findHero must inspect data-continue-hero-original');
assert(body.includes('img[src*="/media/"]'), 'findHero must match swapped /media/ hero imgs');
'''
    res = subprocess.run(['node', '-e', node_script], cwd=repo_root, capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stdout + res.stderr


def test_r19_api_note_and_card_layout_cors_pna_and_options_post(tmp_path):
    """Regression (VERIFY-R18 #3): /api/note, /api/card_layout, /__continue_health and error responses send CORS/PNA and OPTIONS allows POST."""
    import sys
    import threading
    import types
    import urllib.error
    import urllib.request

    mod = module()
    repo_root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repo_root / 'plugin' / 'py_modules'))
    from resume_notes import ResumeNotes

    data = tmp_path / 'data'
    data.mkdir(parents=True)
    srv = mod.media_server(data, 0)
    srv.notes = ResumeNotes(str(data / 'resume_notes.json'))
    srv.backend = types.SimpleNamespace(
        call=lambda method, args: {'sections': {'note': True}, 'custom_facts': [], 'method': method},
        is_sfw_hidden=lambda _aid: False,
    )
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        origin = 'https://steamloopback.host'
        # 1. OPTIONS preflight allows POST + GET + HEAD + OPTIONS
        req_opt = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/note/367520',
            method='OPTIONS',
            headers={'Origin': origin, 'Access-Control-Request-Method': 'POST'},
        )
        with urllib.request.urlopen(req_opt, timeout=5) as resp:
            assert resp.status == 204
            assert resp.headers.get('Access-Control-Allow-Origin') == origin
            assert resp.headers.get('Access-Control-Allow-Private-Network') == 'true'
            methods = {m.strip() for m in (resp.headers.get('Access-Control-Allow-Methods') or '').split(',')}
            assert {'GET', 'HEAD', 'POST', 'OPTIONS'} <= methods

        # 2. POST & GET /api/note and /api/card_layout and /__continue_health return CORS/PNA headers
        for url, method, payload in (
            (f'http://127.0.0.1:{port}/api/note/367520', 'POST', b'{"note":"boss tip","controls":"LB"}'),
            (f'http://127.0.0.1:{port}/api/note/367520', 'GET', None),
            (f'http://127.0.0.1:{port}/api/card_layout/367520', 'POST', b'{"sections":{"note":true}}'),
            (f'http://127.0.0.1:{port}/api/card_layout/367520', 'GET', None),
            (f'http://127.0.0.1:{port}/__continue_health', 'GET', None),
        ):
            req = urllib.request.Request(
                url, data=payload, method=method,
                headers={'Origin': origin, 'Sec-Fetch-Site': 'cross-site', 'Content-Type': 'application/json'} if payload else {'Origin': origin, 'Sec-Fetch-Site': 'cross-site'},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                assert resp.status == 200, (method, url)
                assert resp.headers.get('Access-Control-Allow-Origin') == origin, (method, url)
                assert resp.headers.get('Access-Control-Allow-Private-Network') == 'true', (method, url)
                assert resp.headers.get('Vary') == 'Origin', (method, url)

        # 3. Error response (404) from trusted origin still sends CORS/PNA; untrusted origin or no-Origin cross-site gets 403
        req_404 = urllib.request.Request(f'http://127.0.0.1:{port}/media/missing_999.jpg', headers={'Origin': origin})
        with pytest.raises(urllib.error.HTTPError) as exc_404:
            urllib.request.urlopen(req_404, timeout=5)
        assert exc_404.value.code == 404
        assert exc_404.value.headers.get('Access-Control-Allow-Origin') == origin

        for bad_hdrs in (
            {'Origin': 'https://evil.example', 'Sec-Fetch-Site': 'cross-site', 'Content-Type': 'application/json'},
            {'Sec-Fetch-Site': 'cross-site', 'Content-Type': 'application/json'},
        ):
            req_evil = urllib.request.Request(
                f'http://127.0.0.1:{port}/api/note/367520',
                data=b'{"note":"evil"}', method='POST',
                headers=bad_hdrs,
            )
            with pytest.raises(urllib.error.HTTPError) as exc_evil:
                urllib.request.urlopen(req_evil, timeout=5)
            assert exc_evil.value.code == 403
            assert exc_evil.value.headers.get('Access-Control-Allow-Origin') is None

        # 4. Rejected POSTs read their body first: a body that arrives after an early reply resets the connection
        #    on Windows, and the client sees an abort instead of the 403.
        import socket
        import time
        for path, extra in (('/api/note/367520', 'Origin: https://evil.example\r\n'), ('/no/such/route', '')):
            body = b'{"note":"' + b'x' * 2000 + b'"}'
            head = (f'POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{extra}Content-Type: application/json\r\n'
                    f'Content-Length: {len(body)}\r\n\r\n').encode()
            with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
                sock.sendall(head)
                time.sleep(0.3)
                try:
                    sock.sendall(body)
                    reply = sock.recv(4096)
                except (ConnectionResetError, ConnectionAbortedError) as exc:
                    reply = repr(exc).encode()
            assert reply.startswith((b'HTTP/1.0 403', b'HTTP/1.1 403')), (path, reply[:80])
    finally:
        srv.shutdown()
        srv.server_close()


