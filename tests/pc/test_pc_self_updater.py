"""Offline updater contract tests. All installations and releases are synthetic."""
import hashlib
import importlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import threading
import time
import types
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'pc'))


def updater():
    assert (ROOT / 'pc/self_update.py').is_file(), 'stdlib self-updater is missing'
    return importlib.import_module('self_update')


def release(folder, extra=None, version='0.2.0'):
    archive = folder / 'continue-pc-0.2.0.zip'
    entries = {'Continue/RELEASE.json': json.dumps({'channel': 'public', 'version': version, 'platform': 'windows'}),
               'Continue/pc/gamehub_bp.py': '# new service', 'Continue/plugin/main.py': '# new plugin',
               'Continue/plugin/dist/index.js': '// new frontend', 'Continue/LICENSE': 'fixture',
               'Continue/NOTICE.md': 'fixture'}
    entries.update(extra or {})
    with zipfile.ZipFile(archive, 'w') as stream:
        for name, value in entries.items():
            stream.writestr(name, value)
    checksum = archive.with_name(archive.name + '.sha256')
    checksum.write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name + '\n')
    return archive, checksum


def install(folder):
    target = folder / 'app'
    target.mkdir()
    (target / 'RELEASE.json').write_text(json.dumps({'channel': 'public', 'version': '0.1.0'}))
    (target / 'old.txt').write_text('previous installation')
    for name in ['DATA/notes.json', 'cache/image.bin', 'resume_notes.json', 'card_layout.json', 'settings.json', 'settings/custom.json', 'data/resume_notes.json']:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('user content ' + name)
    return target


def test_valid_checksum_clean_swap_preserves_data_and_explicit_rollback(tmp_path):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path, {'Continue/settings.json': 'release defaults', 'Continue/DATA/notes.json': 'defaults'})
    assert mod.verify_sha256_file(archive, checksum) is True
    mod.stage_update_zip(archive, checksum, target)
    assert not (target / 'old.txt').exists()
    assert (target / 'pc/gamehub_bp.py').read_text() == '# new service'
    for name in ['DATA/notes.json', 'cache/image.bin', 'resume_notes.json', 'card_layout.json', 'settings.json', 'settings/custom.json', 'data/resume_notes.json']:
        assert (target / name).read_text() == 'user content ' + name
    assert (tmp_path / 'app.prev/old.txt').read_text() == 'previous installation'
    (target / 'resume_notes.json').write_text('note written after update')
    (target / 'card_layout.json').write_text('layout written after update')
    (target / 'settings.json').write_text('settings changed after update')
    mod.rollback_update(target)
    assert (target / 'old.txt').read_text() == 'previous installation'
    assert (target / 'resume_notes.json').read_text() == 'note written after update'
    assert (target / 'card_layout.json').read_text() == 'layout written after update'
    assert (target / 'settings.json').read_text() == 'settings changed after update'


def test_update_records_backup_and_helper_ownership_and_preserves_unknown_backup(tmp_path, monkeypatch):
    mod = updater()
    target = install(tmp_path)
    (tmp_path / 'install.json').write_text(json.dumps({'install_id': 'a' * 32}))
    archive, checksum = release(tmp_path)
    client = mod.VerifiedUpdater(tmp_path)
    monkeypatch.setattr(client, '_pythonw', lambda: 'never-executed-fixture')
    monkeypatch.setattr(mod.subprocess, 'Popen', lambda *args, **kwargs: types.SimpleNamespace(pid=4242))
    client.spawn_verified_helper(archive, checksum, wait_pid=1111)
    helper = next(tmp_path.glob('self-update-*'))
    assert (helper / '.continue-update-owner.json').exists(), 'helper ownership receipt missing'
    mod.stage_update_zip(archive, checksum, target)
    receipt = json.loads((tmp_path / 'app.prev/.continue-update-owner.json').read_text())
    assert receipt['install_id'] == 'a' * 32 and receipt['kind'] == 'backup'
    # Replacing a receipt with an unrelated user's directory must not grant
    # future updates permission to delete its contents.
    (tmp_path / 'app.prev/.continue-update-owner.json').unlink()
    (tmp_path / 'app.prev/foreign.txt').write_text('unknown user file')
    newer, newer_sum = release(tmp_path)
    with pytest.raises(ValueError, match='ownership'):
        mod.stage_update_zip(newer, newer_sum, target)
    assert (tmp_path / 'app.prev/foreign.txt').read_text() == 'unknown user file'


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows file attributes and sharing locks')
@pytest.mark.parametrize('failure', ['sharing_lock', 'read_only'])
def test_failed_backup_cleanup_preserves_receipt_and_retries(tmp_path, monkeypatch, failure):
    import ctypes
    from ctypes import wintypes
    mod = updater()
    target = install(tmp_path)
    backup = tmp_path / 'app.prev'
    backup.mkdir()
    # Receipt first deliberately exercises the destructive enumeration order.
    mod._claim_artifact(backup, 'backup')
    receipt = backup / '.continue-update-owner.json'
    original = receipt.read_bytes()
    locked = backup / 'gamehub_bp.py'
    locked.write_text('old service')
    archive, checksum = release(tmp_path)
    handle = None
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    assert kernel.SetFileAttributesW(str(receipt), 2)
    if failure == 'sharing_lock':
        handle = kernel.CreateFileW(str(locked), 0x80000000, 1, None, 3, 0, None)
        assert handle != wintypes.HANDLE(-1).value
    else:
        locked.chmod(stat.S_IREAD)
        # Represent a persistent denial after the bounded read-only retry.
        monkeypatch.setattr(mod.os, 'chmod', lambda *a, **kw: None)
    try:
        with pytest.raises(PermissionError) as error:
            mod.stage_update_zip(archive, checksum, target)
        assert error.value.winerror == (32 if handle else 5)
        assert receipt.read_bytes() == original
        assert receipt.stat().st_file_attributes & 2, 'hidden receipt attribute was lost'
        assert mod._owned_artifact(backup, 'backup')
        assert (target / 'old.txt').exists()
    finally:
        if handle:
            kernel.CloseHandle(handle)
        monkeypatch.undo()
        if locked.exists():
            locked.chmod(stat.S_IWRITE)
    assert mod.stage_update_zip(archive, checksum, target)['ok']
    assert mod._owned_artifact(backup, 'backup')


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows read-only attribute')
def test_read_only_backup_file_is_removed_by_bounded_retry(tmp_path):
    mod = updater()
    target = install(tmp_path)
    backup = tmp_path / 'app.prev'
    backup.mkdir()
    mod._claim_artifact(backup, 'backup')
    (backup / 'readonly.py').write_text('old')
    (backup / 'readonly.py').chmod(stat.S_IREAD)
    archive, checksum = release(tmp_path)
    assert mod.stage_update_zip(archive, checksum, target)['ok']


def crash_during_extraction(root, archive, checksum, implementation):
    """Real abrupt child exit, without exception/finally cleanup or live services."""
    script = '''
import hashlib, os, pathlib, shutil, sys
sys.path.insert(0, sys.argv[1])
import self_update, public_update
root, archive, checksum = map(pathlib.Path, sys.argv[2:5])
copy = shutil.copyfileobj
count = 0
def crash(*args):
    global count
    copy(*args)
    count += 1
    if count == 2:
        os._exit(86)
shutil.copyfileobj = crash
if sys.argv[5] in ('verified', 'direct'):
    options = {'_journal': root / 'update-journal.json'} if sys.argv[5] == 'verified' else {}
    self_update.stage_update_zip(archive, checksum, root / 'app', **options)
else:
    public_update.PublicUpdater(root).apply(archive, hashlib.sha256(archive.read_bytes()).hexdigest(), stop=lambda: None)
'''
    result = subprocess.run([sys.executable, '-B', '-c', script, str(ROOT / 'pc'),
                             str(root), str(archive), str(checksum), implementation],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 86, result.stdout + result.stderr


@pytest.mark.parametrize('implementation', ['verified', 'public', 'direct'])
def test_staging_journal_is_flushed_before_stage_directory_exists(tmp_path, monkeypatch, implementation):
    mod = updater()
    import public_update
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    mkdir, fsync = Path.mkdir, mod.os.fsync
    flushed, selected = [], []
    def sync(fd):
        fsync(fd)
        flushed.append(fd)
    def create(path, *args, **kwargs):
        if path.name.startswith('app.next-'):
            intent = json.loads((tmp_path / 'update-journal.json').read_text())
            assert intent['state'] == 'staging' and intent['stage'] == path.name
            assert flushed, 'journal must be durable before creating a stage'
            assert not path.exists()
            selected.append(path)
            raise OSError('synthetic stage creation failure')
        return mkdir(path, *args, **kwargs)
    monkeypatch.setattr(mod.os, 'fsync', sync)
    monkeypatch.setattr(Path, 'mkdir', create)
    with pytest.raises(OSError, match='stage creation failure'):
        if implementation in ('verified', 'direct'):
            options = {'_journal': tmp_path / 'update-journal.json'} if implementation == 'verified' else {}
            mod.stage_update_zip(archive, checksum, target, **options)
        else:
            public_update.PublicUpdater(tmp_path).apply(archive, hashlib.sha256(archive.read_bytes()).hexdigest())
    assert len(selected) == 1
    assert not (tmp_path / 'update-journal.json').exists()
    assert (target / 'old.txt').exists()


@pytest.mark.parametrize('implementation', ['verified', 'public'])
def test_selected_stage_collision_does_not_claim_or_delete_existing_directory(tmp_path, monkeypatch, implementation):
    mod = updater()
    import public_update
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    stage = tmp_path / ('app.next-' + 'c' * 32)
    stage.mkdir()
    (stage / 'keep').write_text('unrecorded directory')
    monkeypatch.setattr(mod.uuid, 'uuid4', lambda: types.SimpleNamespace(hex='c' * 32))
    with pytest.raises((ValueError, public_update.UpdateError), match='already exists'):
        if implementation == 'verified':
            mod.stage_update_zip(archive, checksum, target)
        else:
            public_update.PublicUpdater(tmp_path).apply(archive, hashlib.sha256(archive.read_bytes()).hexdigest())
    assert (stage / 'keep').read_text() == 'unrecorded directory'
    assert not (tmp_path / 'update-journal.json').exists()


@pytest.mark.parametrize('implementation', ['verified', 'public', 'direct'])
def test_extraction_crash_records_stage_and_recovers_without_rollback(tmp_path, implementation):
    mod = updater()
    target = install(tmp_path)
    backup = tmp_path / 'app.prev'
    backup.mkdir()
    mod._claim_artifact(backup, 'backup')
    (backup / 'RELEASE.json').write_text(json.dumps({'channel': 'public', 'version': '0.0.1'}))
    retained = {p.name: p.read_bytes() for p in backup.iterdir()}
    unknown = tmp_path / 'app.next-unknown'
    unknown.mkdir()
    (unknown / 'keep').write_text('foreign')
    archive, checksum = release(tmp_path)
    crash_during_extraction(tmp_path, archive, checksum, implementation)
    journal = tmp_path / 'update-journal.json'
    intent = json.loads(journal.read_text())
    assert intent['state'] == 'staging'
    stage = tmp_path / intent['stage']
    assert stage.is_dir()
    from public_update import PublicUpdater
    result = PublicUpdater(tmp_path).recover(stop=lambda: pytest.fail('staging must not stop service'),
        start=lambda *a: pytest.fail('bootstrap starts unchanged app'), health=lambda *a: True)
    assert result['recovered'] and not result['rolled_back']
    assert not stage.exists() and not journal.exists()
    assert (target / 'old.txt').exists()
    assert retained == {p.name: p.read_bytes() for p in backup.iterdir()}
    assert (unknown / 'keep').read_text() == 'foreign'


@pytest.mark.parametrize('bad', ['0' * 64, 'malformed', 'f' * 63 + '  continue-pc-0.2.0.zip', 'f' * 64 + '  other.zip', ''])
def test_rejects_missing_malformed_or_mismatched_checksum(tmp_path, bad):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    checksum.write_text(bad)
    with pytest.raises((ValueError, OSError)):
        mod.stage_update_zip(archive, checksum, target)
    assert (target / 'old.txt').is_file()
    checksum.unlink()
    with pytest.raises((ValueError, OSError)):
        mod.verify_sha256_file(archive, checksum)


@pytest.mark.parametrize('name', ['../evil.txt', '/evil.txt', 'Continue/../evil.txt', 'C:/evil.txt', 'Continue/..\\evil.txt', 'Continue/NUL.txt', 'Continue/file:stream'])
def test_zip_slip_is_rejected_before_install_changes(tmp_path, name):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path, {name: 'evil'})
    with pytest.raises(ValueError):
        mod.stage_update_zip(archive, checksum, target)
    assert (target / 'old.txt').exists()
    assert not (tmp_path / 'evil.txt').exists()


def test_missing_release_marker_is_rejected(tmp_path):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    with zipfile.ZipFile(archive, 'w') as stream:
        stream.writestr('file.txt', 'no marker')
    checksum.write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
    with pytest.raises(ValueError):
        mod.stage_update_zip(archive, checksum, target)
    assert (target / 'old.txt').exists()


def test_failed_swap_automatically_restores_previous_install(tmp_path, monkeypatch):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    original = mod.os.replace
    def fail_swap(source, destination):
        if Path(destination) == target and Path(source).name != 'app.prev':
            raise OSError('synthetic locked file')
        return original(source, destination)
    monkeypatch.setattr(mod.os, 'replace', fail_swap)
    with pytest.raises(OSError):
        mod.stage_update_zip(archive, checksum, target)
    assert (target / 'old.txt').read_text() == 'previous installation'
    assert (target / 'settings.json').read_text() == 'user content settings.json'


@pytest.mark.parametrize('url', ['http://github.com/Alexsander720/continue/releases/a.zip', 'https://example.org/a.zip',
    'https://github.com/other/repo/a.zip', 'https://github.com/Alexsander720/continue.evil/a.zip',
    'https://github.com@evil.test/a.zip', 'https://objects.githubusercontent.com.evil.test/a.zip',
    'https://github.com/Alexsander720/continue/../other/a.zip'])
def test_download_rejects_untrusted_origins_without_network(tmp_path, url, monkeypatch):
    mod = updater()
    monkeypatch.setattr(mod.urllib.request, 'build_opener', lambda *a: pytest.fail('unsafe network request'))
    with pytest.raises(ValueError):
        mod.download_verified_release({'url': url, 'sha256_url': url + '.sha256'}, tmp_path)


def test_download_validates_redirect_before_connecting():
    mod = updater()
    with pytest.raises(ValueError):
        mod._Redirect().redirect_request(None, None, 302, '', {}, 'http://example.org/payload')


def test_backend_public_and_no_automatic_install():
    import gamehub_bp
    assert 'apply_pc_update' in gamehub_bp.Backend.PUBLIC
    assert callable(getattr(gamehub_bp.Backend, 'apply_pc_update', None))
    source = (ROOT / 'pc/gamehub_bp.py').read_text(encoding='utf-8')
    tick = source.split('def update_tick():', 1)[1].split('url_seen =', 1)[0]
    assert 'spawn' not in tick and 'download' not in tick


def test_verified_download_fetches_both_assets_and_verifies(tmp_path, monkeypatch):
    mod = updater()
    archive, checksum = release(tmp_path)
    url = 'https://github.com/Alexsander720/continue/releases/download/v0.2.0/' + archive.name
    requested = []
    def download(address, destination, limit):
        requested.append(address)
        destination.write_bytes(checksum.read_bytes() if address.endswith('.sha256') else archive.read_bytes())
    monkeypatch.setattr(mod, '_download', download)
    path, sha = mod.download_verified_release({'url': url, 'sha256_url': url + '.sha256'}, tmp_path / 'staging')
    assert requested == [url + '.sha256', url]
    assert mod.verify_sha256_file(path, sha)
    checksum.write_text('0' * 64)
    with pytest.raises(ValueError):
        mod.download_verified_release({'url': url, 'sha256_url': url + '.sha256'}, tmp_path / 'staging')


def test_metadata_fetch_does_not_use_legacy_permissive_redirects(tmp_path, monkeypatch):
    mod = updater()
    client = mod.VerifiedUpdater(tmp_path)
    def opener(*handlers):
        redirect = next(h for h in handlers if isinstance(h, mod.urllib.request.HTTPRedirectHandler))
        assert isinstance(redirect, mod._Redirect)
        for forbidden in (
            'https://evil.example.invalid/asset',
            'https://github.com/otheruser/continue/releases/download/v0.2.0/a.sha256',
            'http://release-assets.githubusercontent.com/asset',
        ):
            with pytest.raises(ValueError):
                redirect.redirect_request(None, None, 302, '', {}, forbidden)
        raise ValueError('synthetic rejected redirect')
    monkeypatch.setattr(mod.urllib.request, 'build_opener', opener)
    with pytest.raises(ValueError):
        client.fetch('https://github.com/Alexsander720/continue/releases/download/v0.2.0/a.sha256', 4096)


def test_selected_release_version_must_match_download_name(tmp_path, monkeypatch):
    mod = updater()
    monkeypatch.setattr(mod, '_download', lambda *a: pytest.fail('download with inconsistent version'))
    url = 'https://github.com/Alexsander720/continue/releases/download/v0.2.0/continue-pc-0.2.0.zip'
    with pytest.raises(ValueError):
        mod.download_verified_release({'latest': '0.3.0', 'url': url, 'sha256_url': url + '.sha256'}, tmp_path)


def test_data_copy_error_leaves_install_and_previous_backup_unchanged(tmp_path, monkeypatch):
    mod = updater()
    target = install(tmp_path)
    backup = tmp_path / 'app.prev'
    backup.mkdir()
    (backup / 'prior.txt').write_text('previous backup')
    mod._claim_artifact(backup, 'backup')
    archive, checksum = release(tmp_path)
    def fail(*args, **kwargs):
        raise OSError('synthetic full disk')
    monkeypatch.setattr(mod.shutil, 'copy2', fail)
    with pytest.raises(OSError):
        mod.stage_update_zip(archive, checksum, target)
    assert (target / 'old.txt').is_file()
    assert (backup / 'prior.txt').read_text() == 'previous backup'


def test_archive_changed_after_validation_cannot_be_installed(tmp_path, monkeypatch):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    inspect = mod._inspect
    def change_after_inspection(path, installation):
        result = inspect(path, installation)
        with zipfile.ZipFile(path) as stream:
            contents = {name: stream.read(name) for name in stream.namelist()}
        contents['Continue/pc/gamehub_bp.py'] = b'changed after verification'
        with zipfile.ZipFile(path, 'w') as stream:
            for name, data in contents.items():
                stream.writestr(name, data)
        return result
    monkeypatch.setattr(mod, '_inspect', change_after_inspection)
    with pytest.raises(ValueError):
        mod.stage_update_zip(archive, checksum, target)
    assert (target / 'old.txt').is_file()


def test_failed_service_health_restores_install_and_restarts_previous(tmp_path):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    started = []
    result = mod.VerifiedUpdater(tmp_path).apply_verified(archive, checksum,
        start=lambda app, nonce, version: started.append(version),
        health=lambda nonce, version: version == '0.1.0', stop=lambda: None)
    assert not result['ok'] and result['restarted']
    assert result['version'] == '0.1.0'
    assert started == ['0.2.0', '0.1.0']
    assert (target / 'old.txt').exists()
    assert not (tmp_path / 'update-journal.json').exists()


@pytest.mark.parametrize('ok,restarted,expected', [(True, True, 'updated'), (False, True, 'rolled_back'), (False, False, 'failed')])
def test_backend_reads_last_update_result_even_when_written_after_restart(tmp_path, ok, restarted, expected):
    import gamehub_bp
    backend = gamehub_bp.Backend.__new__(gamehub_bp.Backend)
    backend.config = types.SimpleNamespace(root=tmp_path, version='0.1.0')
    backend.update_gate = threading.Lock()
    backend.update_status = {'pending': False}
    assert not backend.call('pc_update_status', []).get('last_result')
    # The helper writes after the new process's health handshake, so reading
    # only in Backend.__init__ would miss this result.
    (tmp_path / 'update-result.json').write_text(json.dumps({
        'ok': ok, 'restarted': restarted, 'version': '0.1.0', 'at': time.time(),
        'error': 'unsafe path must not reach UI'}), encoding='utf-8')
    result = backend.call('pc_update_status', []).get('last_result')
    assert result and result['outcome'] == expected
    assert result['version'] == '0.1.0'
    assert 'error' not in result


@pytest.mark.parametrize('age,version,shown', [(10, '0.1.0', True), (2 * 86400, '0.1.0', False), (10, '0.0.9', False)])
def test_backend_hides_stale_or_foreign_update_results(tmp_path, age, version, shown):
    import gamehub_bp
    backend = gamehub_bp.Backend.__new__(gamehub_bp.Backend)
    backend.config = types.SimpleNamespace(root=tmp_path, version='0.1.0')
    (tmp_path / 'update-result.json').write_text(json.dumps({
        'ok': False, 'restarted': True, 'version': version, 'at': time.time() - age}), encoding='utf-8')
    assert bool(backend.last_update_result()) is shown


def test_update_row_displays_persisted_outcomes_and_polls_after_reconnect(tmp_path):
    import subprocess
    source = ROOT / 'plugin/dist/index.js'
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync(process.argv[1],'utf8');
const row=src.slice(src.indexOf('function UpdateRow()'),src.indexOf('// ───────────── brightness bar'));
(async()=>{
for(const outcome of ['updated','rolled_back','failed']) {
  const states=[],effects=[],timers=[];let cursor=0,result=null,requests=0;
  const env={useLanguage(){},useState(v){const i=cursor++;if(!(i in states))states[i]=v;return[states[i],v=>states[i]=v]},
    useRef:()=>({current:true}),useEffect:f=>effects.push(f),LANGUAGE:'en',log(){},
    t:(k,...a)=>k+':'+a.join(','),h:(type,props,...children)=>({type,props,children}),DFL:{},
    setInterval:f=>(timers.push(f),timers.length),clearInterval(){},setTimeout,
    call:async method=>{if(method==='check_update')return{platform:'pc',current:'0.1.0',latest:'0.2.0',available:true};
      if(method==='apply_pc_update')return{ok:true,prepared:true};
      if(method==='pc_update_status'){requests++;return{last_result:result}};throw Error(method)}};
  vm.runInNewContext(row+';this.render=UpdateRow',env);
  cursor=0;env.render();effects[0]();for(let n=0;n<10;n++)await Promise.resolve();
  cursor=0;await env.render().children[0].props.onClick();
  result={outcome,version:'0.1.0',at:123};
  assert(timers.length,'must poll result written after service health/reconnect');
  for(const timer of timers)await timer();for(let n=0;n<10;n++)await Promise.resolve();
  cursor=0;const tree=JSON.stringify(env.render());
  assert(tree.includes('update_result_'+outcome),'missing '+outcome+': '+tree);
  assert(tree.includes('0.1.0'),'missing version');
  if(outcome!=='updated')assert(tree.includes('update_result_hint'),'missing retry/diagnose hint');
}
console.log('UPDATE_OUTCOMES_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
'''
    result = subprocess.run(['node', '-e', script, str(source)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_update_outcome_text_matches_all_seven_i18n_tables():
    script = r'''
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync('plugin/dist/index.js','utf8');
const chunk=source.slice(source.indexOf('const I18N = {'),source.indexOf('// I18N_END'));
const assigns=fs.readFileSync('pc/bp_suffix.js','utf8').split('\n').filter(s=>s.startsWith('Object.assign(I18N')).join('\n');
const context={};vm.runInNewContext(chunk+'\n'+assigns+'\nthis.tables=I18N;',context);
console.log(JSON.stringify(context.tables));
'''
    result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=10, check=True)
    tables = json.loads(result.stdout)
    keys = ['update_result_updated', 'update_result_rolled_back', 'update_result_failed', 'update_result_hint']
    for language in ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn']:
        for key in keys:
            text = tables[language][key]
            assert text.strip() and '?' not in text
            assert language == 'en' or text != tables['en'][key]
            assert ('{0}' in text) == (key != 'update_result_hint')


def test_swap_journal_allows_existing_bootstrap_to_recover_after_interruption(tmp_path):
    mod = updater()
    target = install(tmp_path)
    archive, checksum = release(tmp_path)
    class PowerLoss(BaseException):
        pass
    def lose_power(*args):
        raise PowerLoss()
    with pytest.raises(PowerLoss):
        mod.VerifiedUpdater(tmp_path).apply_verified(archive, checksum, start=lose_power, stop=lambda: None)
    assert (tmp_path / 'update-journal.json').exists()
    from public_update import PublicUpdater
    restored = PublicUpdater(tmp_path).recover(stop=lambda: None, start=lambda *a: None, health=lambda *a: True)
    assert restored['rolled_back']
    assert (target / 'old.txt').exists()


def test_backend_explicit_action_downloads_once_and_does_not_claim_restart(tmp_path, monkeypatch):
    import gamehub_bp
    mod = updater()
    backend = gamehub_bp.Backend.__new__(gamehub_bp.Backend)
    backend.config = types.SimpleNamespace(root=tmp_path, version='0.1.0')
    backend.update_gate = threading.Lock()
    backend.stop_event = threading.Event()
    backend.update_status = {'pending': False}
    entered, finish, helpers = threading.Event(), threading.Event(), []
    class FakeUpdater:
        def __init__(self, root):
            pass
        def check(self, force=False):
            entered.set()
            assert finish.wait(3)
            return {'available': True, 'latest': '0.2.0', 'sha256_url': 'fixture'}
        def spawn_verified_helper(self, *args, **kwargs):
            helpers.append(kwargs['wait_pid'])
    monkeypatch.setattr(mod, 'VerifiedUpdater', FakeUpdater)
    monkeypatch.setattr(mod, 'download_verified_release', lambda *a: ('archive', 'checksum'))
    monkeypatch.setattr(gamehub_bp, 'is_windows', lambda: True)
    timers = []
    class Timer:
        def __init__(self, delay, callback):
            timers.append(callback)
        def start(self):
            pass
    monkeypatch.setattr(gamehub_bp.threading, 'Timer', Timer)
    assert backend.apply_pc_update()['pending']
    assert entered.wait(2)
    assert backend.apply_pc_update()['pending']
    finish.set()
    until = time.monotonic() + 3
    while backend.update_status.get('pending') and time.monotonic() < until:
        time.sleep(.01)
    assert len(helpers) == 1
    assert backend.update_status['prepared']
    assert backend.update_status['restarted'] is False
    assert not backend.stop_event.is_set()
    assert len(timers) == 1


def test_backend_declines_missing_verified_release_without_download(tmp_path, monkeypatch):
    import gamehub_bp
    mod = updater()
    backend = gamehub_bp.Backend.__new__(gamehub_bp.Backend)
    backend.config = types.SimpleNamespace(root=tmp_path, version='0.1.0')
    backend.update_gate, backend.stop_event = threading.Lock(), threading.Event()
    backend.update_status = {'pending': False}
    monkeypatch.setattr(gamehub_bp, 'is_windows', lambda: True)
    monkeypatch.setattr(mod, 'VerifiedUpdater', lambda *a: types.SimpleNamespace(check=lambda **k: {'available': False}))
    monkeypatch.setattr(mod, 'download_verified_release', lambda *a: pytest.fail('download without release'))
    backend.apply_pc_update()
    until = time.monotonic() + 3
    while backend.update_status.get('pending') and time.monotonic() < until:
        time.sleep(.01)
    assert backend.update_status['ok'] is False
    assert backend.update_status['error']
    assert not backend.stop_event.is_set()


def test_ui_strings_and_safe_bundle_status():
    script = r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const index=fs.readFileSync('plugin/dist/index.js','utf8');
const chunk=index.slice(index.indexOf('const I18N = {'),index.indexOf('// I18N_END'));
const ctx={}; vm.runInNewContext(chunk+';this.tables=I18N;',ctx);
const pcs=fs.readFileSync('pc/bp_public_settings.js','utf8');
const pctx={};vm.runInNewContext(pcs.slice(0,pcs.indexOf('function pcControllerChoices()'))+';this.tables=PC_SETTINGS_TEXT;',pctx);
for(const lang of ['en','ru','uk','de','es','pt-br','zh-cn']) {
  for(const key of ['collect_save','bundle_saved','bundle_no_saves','bundle_failed','install_update','update_installing','update_failed','update_restart'])
    assert(ctx.tables[lang][key],lang+'.'+key);
  assert(ctx.tables[lang].resume_note_placeholder.includes('RB'),lang);
  assert(pctx.tables[lang].note_placeholder.includes('RB'),lang);
  assert(pctx.tables[lang].install_update,lang);
}
assert(index.includes('call("collect_save_request_bundle", appid)'));
assert(index.includes('call("apply_pc_update")'));
assert(pcs.includes('h(CollectSaveBundle'));
const bundle=index.slice(index.indexOf('function bundleStatus('),index.indexOf('// END SAVE REQUEST UX'));
assert(!/innerHTML/.test(bundle));
const bctx={t:(k,...a)=>[k,...a].join('|')};vm.runInNewContext(bundle.split('function CollectSaveBundle')[0]+';this.status=bundleStatus;',bctx);
assert(!bctx.status({ok:true,archive:'C:'+String.fromCharCode(92)+['Users','private','x.zip'].join(String.fromCharCode(92)),file_count:2}).includes('private'));
console.log('UPDATER_UI_PARITY_OK 7');
"""
    proc = subprocess.run(['node', '-e', script], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8')
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_release_assets_cdn_redirect_allowed_and_foreign_rejected():
    """Regression (VERIFY-R16 #2): GitHub Releases 302 redirect to release-assets.githubusercontent.com must be allowed."""
    import urllib.request
    mod = updater()
    cdn_url = 'https://release-assets.githubusercontent.com/github-production-release-asset/123/continue-pc-0.2.0.zip?sig=abc'
    assert mod._url(cdn_url) == cdn_url
    redir = mod._Redirect()
    req = urllib.request.Request('https://github.com/Alexsander720/continue/releases/download/v0.2.0/continue-pc-0.2.0.zip')
    redirected = redir.redirect_request(req, None, 302, 'Found', {}, cdn_url)
    assert redirected is not None and redirected.full_url == cdn_url
    for bad in (
        'https://evil-release-assets.githubusercontent.com.attacker.test/a.zip',
        'http://release-assets.githubusercontent.com/a.zip',
        'https://github.com/otheruser/continue/releases/download/v0.2.0/a.zip',
    ):
        with pytest.raises(ValueError):
            mod._url(bad)
        with pytest.raises(ValueError):
            redir.redirect_request(req, None, 302, 'Found', {}, bad)


@pytest.mark.parametrize('verified', [False, True])
@pytest.mark.parametrize('foreign', [False, True])
def test_cold_recovery_stops_authenticated_survivor_before_restore(tmp_path, monkeypatch, verified, foreign):
    import io
    import public_update
    import gamehub_bp
    target = install(tmp_path)
    backup = tmp_path / ('app.previous-' + 'a' * 32)
    target.rename(backup)
    target.mkdir()
    (target / 'RELEASE.json').write_text(json.dumps({'channel': 'public', 'version': '0.2.0'}))
    journal = tmp_path / 'update-journal.json'
    journal.write_text(json.dumps({'state': 'swapped', 'stage': 'app.next-' + 'b' * 32,
        'backup': backup.name, 'current': '0.1.0', 'next': '0.2.0', 'nonce': 'fixture-nonce'}))
    token = 'fixture-' + 'credential' * 3
    (tmp_path / 'service_ready.json').write_text(json.dumps({'pid': 4242, 'version': '0.2.0',
        'media_port': 18793, 'token': token}))
    lock = gamehub_bp.ServiceLock(tmp_path)
    assert lock.acquire()
    calls = []
    class Response(io.BytesIO):
        status = 204
    class Opener:
        def open(self, req, **kwargs):
            url = req.full_url if hasattr(req, 'full_url') else req
            calls.append(url)
            assert backup.exists() and (target / 'RELEASE.json').exists()
            if url.endswith('/__continue_health'):
                return Response(json.dumps({'service': 'other' if foreign else 'ContinueBigPicture',
                    'pid': 4242, 'version': '0.2.0'}).encode())
            assert req.get_header('X-continue-token') == token
            threading.Timer(0.1, lock.close).start()
            return Response(b'')
    monkeypatch.setattr(public_update.urllib.request, 'build_opener', lambda *a: Opener())
    instance = updater().VerifiedUpdater(tmp_path) if verified else public_update.PublicUpdater(tmp_path)
    try:
        if foreign:
            with pytest.raises(public_update.UpdateError):
                instance.recover(start=lambda *a: None, health=lambda *a: True)
            assert backup.exists() and journal.exists()
        else:
            assert instance.recover(start=lambda *a: None, health=lambda *a: True)['rolled_back']
            assert calls[-1].endswith('/__continue_stop')
            assert (target / 'old.txt').exists()
    finally:
        lock.close()
