"""Synthetic releases, profiles and Windows fixtures only. No lifecycle scripts run."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import threading
import types
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

PC = Path(__file__).resolve().parents[1] / 'pc'
sys.path.insert(0, str(PC))
import public_update as public
import self_update as verified
import sync_profile as cli


def marker(folder, version):
    folder.mkdir(exist_ok=True)
    (folder / 'RELEASE.json').write_text(json.dumps({'channel': 'public', 'version': version}))


@pytest.fixture
def package(tmp_path):
    marker(tmp_path / 'app', '0.1.0')
    zip_path = tmp_path / 'continue-pc-0.2.0.zip'
    checksum = zip_path.with_suffix('.zip.sha256')

    def build(extra=None, content='checked payload'):
        with zipfile.ZipFile(zip_path, 'w') as archive:
            for member in sorted(public.REQUIRED):
                archive.writestr(member, json.dumps({'channel': 'public', 'version': '0.2.0'})
                                 if member == 'RELEASE.json' else content)
            if extra:
                archive.writestr(extra, 'extra')
        checksum.write_text(hashlib.sha256(zip_path.read_bytes()).hexdigest())
        return zip_path, checksum
    return build


@pytest.mark.parametrize('name', ['COM¹.txt', 'nul .txt', 'conout$', 'bad?.dat', 'pc///', 'LICENSE/child/'])
def test_windows_archive_aliases(tmp_path, package, name):
    archive, checksum = package(name)
    with pytest.raises(ValueError):
        verified.stage_update_zip(archive, checksum, tmp_path / 'app')
    assert not (tmp_path / 'update-journal.json').exists()


@pytest.mark.parametrize('kind', ['link', 'crc', 'truncated', 'oversize'])
def test_bad_archive_rejected_before_stop(tmp_path, package, kind, monkeypatch):
    entry = zipfile.ZipInfo('extra')
    if kind == 'link':
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    archive, checksum = package(entry)
    raw = archive.read_bytes()
    if kind == 'crc':
        raw = raw.replace(b'checked payload', b'damaged payload', 1)
    elif kind == 'truncated':
        raw = raw[:-16]
    elif kind == 'oversize':
        monkeypatch.setattr(verified, 'MAX_DOWNLOAD', len(raw) - 1)
    archive.write_bytes(raw)
    checksum.write_text(hashlib.sha256(raw).hexdigest())
    with pytest.raises(ValueError):
        verified.VerifiedUpdater(tmp_path).apply_verified(archive, checksum, stop=lambda: pytest.fail('stop'))
    assert public._marker(tmp_path / 'app') == '0.1.0'


def test_public_extract_uses_inspected_bytes(tmp_path, package, monkeypatch):
    updater = public.PublicUpdater(tmp_path)
    archive, checksum = package()
    inspect = updater._inspect

    def replace_after_check(*args):
        result = inspect(*args)
        package(content='unverified replacement')
        return result

    monkeypatch.setattr(updater, '_inspect', replace_after_check)
    result = updater.apply(archive, checksum.read_text(), stop=lambda: None, start=lambda *a: None,
                           health=lambda *a: True)
    assert result['ok']
    assert (tmp_path / 'app/pc/gamehub_bp.py').read_text() == 'checked payload'


def test_helper_pins_checksum_across_exit_and_stop(tmp_path, package, monkeypatch):
    archive, checksum = package()
    updater = verified.VerifiedUpdater(tmp_path)
    monkeypatch.setattr(updater, '_pythonw', lambda: 'unused')
    monkeypatch.setattr(verified.subprocess, 'Popen', lambda args, **kwargs: args)
    command = updater.spawn_verified_helper(archive, checksum, wait_pid=42)
    expected = command[command.index('--sha256') + 1]
    assert expected == checksum.read_text()
    package(content='replacement')
    with pytest.raises(ValueError, match='checksum'):
        updater.apply_verified(archive, checksum, expected_sha256=expected, stop=lambda: pytest.fail('stop'))
    result = updater.apply_verified(archive, checksum, stop=lambda: package(content='another replacement'),
                                    start=lambda *a: None, health=lambda *a: True)
    assert not result['ok'] and result['version'] == '0.1.0'
    assert public._marker(tmp_path / 'app') == '0.1.0'


@pytest.mark.parametrize('failure', ['copy', 'spawn'])
def test_failed_helper_publication(tmp_path, package, monkeypatch, failure):
    archive, checksum = package()
    updater = verified.VerifiedUpdater(tmp_path)
    helper = tmp_path / 'update-helper.py'
    helper.write_text('previous')
    monkeypatch.setattr(updater, '_pythonw', lambda: 'unused')

    def fail(*args, **kwargs):
        raise OSError('fixture')

    if failure == 'copy':
        monkeypatch.setattr(verified.os, 'fsync', fail)
    monkeypatch.setattr(verified.subprocess, 'Popen', fail)
    with pytest.raises(OSError, match='fixture'):
        updater.spawn_verified_helper(archive, checksum, wait_pid=42)
    assert not list(tmp_path.glob('self-update-*'))
    assert not list(tmp_path.glob('*.tmp-*'))
    assert helper.read_bytes() == (b'previous' if failure == 'copy' else (PC / 'public_update.py').read_bytes())


def test_rollback_refuses_unowned_backup(tmp_path, package):
    package()
    marker(tmp_path / 'app.prev', '0.0.1')
    (tmp_path / 'app.prev/.continue-update-owner.json').write_text('[]')
    with pytest.raises(ValueError, match='ownership'):
        verified.rollback_update(tmp_path / 'app')
    assert public._marker(tmp_path / 'app') == '0.1.0'
    assert public._marker(tmp_path / 'app.prev') == '0.0.1'


def recovery_fixture(root):
    updater = public.PublicUpdater(root)
    stage, backup = root / ('app.next-' + '1' * 32), root / ('app.previous-' + '1' * 32)
    marker(updater.app, '0.2.0')
    marker(backup, '0.1.0')
    journal = dict(stage=stage.name, backup=backup.name, state='swapped', current='0.1.0', next='0.2.0')
    public._write_json(updater.journal, journal)
    return updater, stage, backup, journal


@pytest.mark.parametrize('field', ['backup', 'app', 'confirmed', 'rolled_back', 'stage'])
def test_recovery_refuses_mismatched_trees(tmp_path, field):
    updater, stage, backup, journal = recovery_fixture(tmp_path)
    if field == 'backup':
        marker(backup, '0.0.9')
    elif field == 'stage':
        journal['stage'] = 'app.next-foreign'
    else:
        marker(updater.app, '0.3.0')
        if field != 'app':
            journal['state'] = field
    public._write_json(updater.journal, journal)
    with pytest.raises(public.UpdateError):
        updater.recover(stop=lambda: pytest.fail('stop'), start=lambda *a: pytest.fail('start'))
    assert updater.journal.is_file() and backup.is_dir() and updater.app.is_dir()


def test_recover_again_after_partial_cleanup(tmp_path, monkeypatch):
    updater, stage, backup, _ = recovery_fixture(tmp_path)

    def interrupt(path):
        (path / 'RELEASE.json').unlink()
        raise OSError('cleanup interrupted')

    with monkeypatch.context() as patch:
        patch.setattr(updater, '_remove', interrupt)
        with pytest.raises(OSError, match='cleanup interrupted'):
            updater.recover(stop=lambda: None, start=lambda *a: pytest.fail('early restart'))
    assert public._marker(updater.app) == '0.1.0' and not backup.exists()
    result = updater.recover(stop=lambda: None, start=lambda *a: None, health=lambda *a: True)
    assert result['rolled_back'] and not updater.journal.exists() and not stage.exists()


@pytest.mark.parametrize('implementation', ['verified', 'public'])
def test_cleanup_denied_after_commit(tmp_path, package, monkeypatch, implementation):
    archive, checksum = package()
    updater = verified.VerifiedUpdater(tmp_path)
    unlink = Path.unlink

    def locked(path, *args, **kwargs):
        if path == updater.journal:
            raise PermissionError('locked')
        return unlink(path, *args, **kwargs)

    options = dict(stop=lambda: None, start=lambda *a: None, health=lambda *a: True)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'unlink', locked)
        result = (updater.apply_verified(archive, checksum, **options) if implementation == 'verified'
                  else updater.apply(archive, checksum.read_text(), **options))
    assert result['ok'] and result['cleanup_pending']
    assert updater.recover(stop=lambda: pytest.fail('stop'))['version'] == '0.2.0'
    assert not updater.journal.exists()


def test_failed_confirmation_write_rolls_back(tmp_path, package, monkeypatch):
    archive, checksum = package()
    updater = public.PublicUpdater(tmp_path)
    write = public._write_json

    def fail(path, value):
        if value.get('state') == 'confirmed':
            raise OSError('full disk')
        write(path, value)

    monkeypatch.setattr(public, '_write_json', fail)
    versions = []
    result = updater.apply(archive, checksum.read_text(), stop=lambda: None,
                           start=lambda app, nonce, version: versions.append(version), health=lambda *a: True)
    assert result['rolled_back'] and versions == ['0.2.0', '0.1.0']
    assert public._marker(updater.app) == '0.1.0'


def link_dir(target, link, monkeypatch):
    if os.name == 'nt':
        import _winapi
        try:
            _winapi.CreateJunction(str(target), str(link))
        except PermissionError:
            # Restricted Windows tokens may forbid creating any reparse point.
            link.mkdir(exist_ok=True)
            resolve, is_link = Path.resolve, Path.is_symlink
            monkeypatch.setattr(Path, 'resolve', lambda p, *a, **kw: target if p == link else resolve(p, *a, **kw))
            monkeypatch.setattr(Path, 'is_symlink', lambda p: p == link or is_link(p))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_linked_ancestor_and_subdirectory(tmp_path, package, monkeypatch, capsys):
    archive, checksum = package()
    outside = tmp_path / 'outside'
    outside.mkdir()
    link = tmp_path / 'linked'
    link_dir(outside, link, monkeypatch)
    with pytest.raises(public.UpdateError):
        public.PublicUpdater(link / 'root')
    stage = tmp_path / 'stage'
    stage.mkdir()
    link_dir(outside, stage / 'pc', monkeypatch)
    _, release = public.PublicUpdater(tmp_path)._inspect(archive, checksum.read_text())
    with pytest.raises(public.UpdateError):
        release.extract(stage)
    assert not list(outside.iterdir())
    (tmp_path / 'in.json').write_text('{"schema":1}')
    assert cli.main(['import', str(link / '..' / 'in.json'), '--data-dir', str(tmp_path)]) == 1
    assert 'symlink' in capsys.readouterr().err


@pytest.mark.parametrize('helper', [public, verified])
@pytest.mark.parametrize('linked', ['app', 'ancestor', None])
def test_helper_rechecks_restart_path_after_wait(tmp_path, package, monkeypatch, helper, linked):
    archive, checksum = package()
    args = ['--root', str(tmp_path), '--wait-pid', '42', '--sha256', checksum.read_text()]
    args += (['--apply', str(archive)] if helper is public else
             ['--archive', str(archive), '--checksum', str(checksum)])
    # Simulate a reparse point appearing after the constructor checked the root.
    rejected = tmp_path / 'app' if linked == 'app' else tmp_path
    is_link = public._is_link
    starts = []

    def replace_path(pid):
        if linked:
            monkeypatch.setattr(public, '_is_link', lambda path: path == rejected or is_link(path))
        archive.unlink()

    monkeypatch.setattr(helper, 'wait_for_pid', replace_path)
    monkeypatch.setattr(public.PublicUpdater, '_start', lambda self, app, nonce, version: starts.append(version))
    monkeypatch.setattr(public.PublicUpdater, '_health', lambda *a: True)
    assert helper.main(args) == 1
    assert starts == ([] if linked else ['0.1.0'])
    result = json.loads((tmp_path / 'update-result.json').read_text())
    assert result['restarted_previous' if helper is public else 'restarted'] is (linked is None)


def test_xdg_link_anchor_but_no_links_below(tmp_path, monkeypatch, capsys):
    anchor = tmp_path / 'data'
    anchor.mkdir()
    link_dir(anchor, tmp_path / 'xdg', monkeypatch)
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'xdg'))
    monkeypatch.setattr(cli, 'sys', types.SimpleNamespace(platform='linux', stderr=sys.stderr))
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    payload = tmp_path / 'profile.json'
    payload.write_text('{"schema":1,"resume_notes":{}}')
    assert cli.main(['import', str(payload)]) == 0
    data = anchor / 'continue-bp/data'
    assert (data / 'resume_notes.json').is_file()
    data.rename(anchor / 'elsewhere')
    link_dir(anchor / 'elsewhere', data, monkeypatch)
    assert cli.main(['import', str(payload)]) == 1
    assert 'symlink' in capsys.readouterr().err
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path) + '\n')
    assert cli.main(['import', str(payload)]) == 1


def test_windows_missing_data_and_relative_localappdata(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'sys', types.SimpleNamespace(platform='win32'))
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    monkeypatch.setenv('LOCALAPPDATA', 'relative')
    base = tmp_path / 'AppData/Local/Continue'
    assert cli._default_data_dir() == base / 'data'
    base.mkdir(parents=True)
    (base / 'resume_notes.json').write_text('{}')
    assert cli._default_data_dir() == base


def test_profiles_preserved_on_invalid_input_and_export_collision(tmp_path, capsys):
    live = tmp_path / 'resume_notes.json'
    live.write_text('{}')
    assert cli.main(['export', '--out', str(live), '--overwrite', '--data-dir', str(tmp_path)]) == 1
    assert 'live profile' in capsys.readouterr().err
    bad = tmp_path / 'bad.json'
    bad.write_text('[' * 5000 + ']' * 5000)
    assert cli.main(['import', str(bad), '--data-dir', str(tmp_path)]) == 1
    assert not json.loads(capsys.readouterr().err)['ok']
    assert live.read_text() == '{}'


@pytest.mark.parametrize('operation', ['export', 'import'])
@pytest.mark.parametrize('directory, name', [
    ('data', 'resume_notes.json. '),
    ('DATA. ', 'CARD_LAYOUT.JSON'),
    ('data ..', '.profile-transaction.json...'),
])
def test_windows_live_profile_aliases(tmp_path, monkeypatch, capsys, operation, directory, name):
    monkeypatch.setattr(cli, 'sys', types.SimpleNamespace(platform='win32', stderr=sys.stderr))
    data = tmp_path / 'data'
    data.mkdir()
    target = tmp_path / directory / name
    monkeypatch.setattr(cli.profile_sync, operation + '_profile_file',
                        lambda *a, **kw: pytest.fail('live file reached profile I/O'))
    args = ['export', '--overwrite', '--out'] if operation == 'export' else ['import']
    assert cli.main([*args, str(target), '--data-dir', str(data)]) == 1
    assert 'live profile' in json.loads(capsys.readouterr().err)['error']


def test_invalid_pin_before_network(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.lan_sync, 'receive_profile_from_lan', lambda *a, **kw: pytest.fail('network'))
    assert cli.main(['lan-receive', '127.0.0.1:4321', '１２３４５６', '--data-dir', str(tmp_path)]) == 1
    assert json.loads(capsys.readouterr().err)['error'] == 'invalid_pin'


@pytest.mark.parametrize('interrupt', [True, False])
def test_lan_cleanup_and_no_repeated_pin(tmp_path, monkeypatch, capsys, interrupt):
    class Session:
        closed = False

        def __init__(self, data_dir, ttl_seconds):
            assert data_dir == tmp_path and ttl_seconds == 600

        def status(self):
            return {'active': not self.closed, 'pin': '' if self.closed else '123456'}

        def close(self):
            Session.closed = True

    def fail(_):
        raise KeyboardInterrupt if interrupt else OSError('fixture')

    monkeypatch.setattr(cli.lan_sync, 'LanShareSession', Session)
    monkeypatch.setattr('time.sleep', fail)
    assert cli.main(['lan-share', '--ttl', '9' * 400, '--data-dir', str(tmp_path)]) == (0 if interrupt else 1)
    assert Session.closed
    output = capsys.readouterr()
    assert output.out.count('123456') == 1
    if interrupt:
        assert '"active": false' in output.out
    else:
        assert not json.loads(output.err)['ok']


PS = shutil.which('powershell.exe')
windows = pytest.mark.skipif(not PS or os.name != 'nt', reason='Windows PowerShell 5.1')


def run_fixture(folder, script):
    prefix = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
. (Join-Path $env:W53_PC 'windows_common.ps1')
"""
    harness = folder / 'fixture.ps1'
    harness.write_text(prefix + script, encoding='utf-8-sig')
    result = subprocess.run([PS, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(harness)],
                            cwd=folder, capture_output=True, stdin=subprocess.DEVNULL, timeout=45,
                            env={**os.environ, 'W53_PC': str(PC), 'W53_PY': sys.executable},
                            text=True, encoding='utf-8', errors='replace')
    assert result.returncode == 0, (result.stdout, result.stderr)
    return result.stdout.strip()


@windows
@pytest.mark.parametrize('location, unplugged', [
    ('missing', False), ('moved', False), ('current', False), ('missing', True), ('moved', True),
])
def test_status_json_steam_drift(tmp_path, location, unplugged):
    profile = tmp_path / "Їжак's & (50%)"
    steam, root = profile / 'steam', profile / 'LocalAppData/Continue'
    steam.mkdir(parents=True)
    root.mkdir(parents=True)
    fake = profile / 'pythonw.exe'
    fake.touch()
    if location != 'missing':
        (steam / 'steam.exe').touch()
    if location == 'moved':
        (steam / 'steamapps').mkdir()
        (steam / 'steamapps/libraryfolders.vdf').write_bytes(b'\0broken')
    recorded = profile / 'old' if location == 'moved' else steam
    if unplugged:
        import ctypes
        drives = ctypes.windll.kernel32.GetLogicalDrives()
        letter = next(chr(65 + i) for i in reversed(range(26)) if not drives & (1 << i))
        recorded = Path(letter + ':\\Steam')
    (profile / '.continue-fixture-profile').write_text(json.dumps(
        dict(profile=str(profile), steam=str(steam), fixture=True)))
    manifest = dict(root=root, app=root / 'app', data=root / 'data', logs=root / 'logs',
                    steam=recorded, debug_flag=recorded / '.cef-enable-remote-debugging', debug_flag_created=False,
                    task_name='ContinueBigPicture', schema=1, install_id='a' * 32, version='0.3.0',
                    pythonw=fake, python_console=profile / 'python.exe', python_created=False, mode='owner-theme')
    (root / 'install.json').write_text(json.dumps(manifest, default=str))
    (root / 'service_ready.json').write_text('{broken')
    output = run_fixture(tmp_path, r"""
        $p = (Get-ChildItem -LiteralPath $PWD -Directory)[0].FullName
        & (Join-Path $env:W53_PC 'status.ps1') -Json -NonInteractive -FixtureProfile $p -FixtureSteam (Join-Path $p 'steam') -FixturePython (Join-Path $p 'pythonw.exe')
        exit $LASTEXITCODE
    """)
    status = json.loads(output)
    assert status['steam_location'] == location and status['installed']
    assert status['app'] == str(root / 'app')
    assert status['control_port'] == 0 and not status['debug_flag']
    assert not (profile / 'fixture_state.json').exists()


@windows
def test_dry_diagnostics_one_json_document(tmp_path):
    output = run_fixture(tmp_path, r"""
        & (Join-Path $env:W53_PC 'diagnose.ps1') -DryRun -Json
        exit $LASTEXITCODE
    """)
    assert json.loads(output)['hints']


@windows
def test_transaction_errors_preserve_evidence(tmp_path):
    # Statically inspect the install entry point. Exercise only mockable helper functions.
    text = (PC / 'install.ps1').read_text(encoding='utf-8-sig')
    assert text.index('Write-ContinueJson $transactionPath $committed') < text.index('$transaction = $committed')
    assert text.index('Stop-ContinueInstallTrial') < text.index('Remove-ContinuePath $context.App')
    source = (PC / 'windows_common.ps1').read_text(encoding='utf-8-sig')
    fault = source.replace('$stream.Write($bytes,0,$bytes.Length); $stream.Flush($true)',
                           "$stream.WriteByte(123); throw 'disk full'")
    assert fault != source
    (tmp_path / 'fault.ps1').write_text(fault, encoding='utf-8-sig')
    assert run_fixture(tmp_path, r"""
        function Stop-ContinueService { throw 'still running' }
        function Get-ContinueTask { throw 'must not mutate tasks' }
        function Stop-ContinueTask { throw 'must not stop task' }
        function Unregister-ContinueTask { throw 'must not unregister task' }
        try { Stop-ContinueInstallTrial @{} $null; throw 'ignored' } catch {
            if ($_.Exception.Message -ne 'still running') { throw }
        }
        function Get-ItemProperty { return @{SteamPath='relative'} }
        $script:ContinueContext = @{Fixture=$false}
        try { Get-ContinueSteamPath; throw 'accepted relative Steam root' } catch {
            if ($_.Exception.Message -notlike 'Steam was not found*') { throw }
        }
        function Test-ContinueRecordedSteam { return $false }
        function Assert-ContinueSafePath { throw 'probed moved Steam' }
        Remove-ContinueInstallFlagStage @{flag_stage='stale.tmp';next=@{steam='stale'}}
        $receipt = Join-Path $PWD 'receipt.json'
        Write-ContinueJson $receipt @{version=1}
        Write-ContinueJson $receipt @{version=2}
        . .\fault.ps1
        try { Write-ContinueJson $receipt @{version=3}; throw 'ignored' } catch {
            if ($_.Exception.Message -ne 'disk full') { throw }
        }
        (Read-ContinueJson $receipt).version
    """) == '2'
    assert not list(tmp_path.glob('receipt.json.tmp-*'))


@windows
def test_atomic_journal_backup_cleanup_failure_is_nonfatal(tmp_path):
    source = (PC / 'windows_common.ps1').read_text(encoding='utf-8-sig')
    fault = source.replace('[IO.File]::Delete($backup)', "throw 'locked JSON backup'")
    assert fault != source
    (tmp_path / 'fault.ps1').write_text(fault, encoding='utf-8-sig')
    output = run_fixture(tmp_path, r"""
        . .\fault.ps1
        $journal = Join-Path $PWD 'install-transaction.json'
        Write-ContinueJson $journal @{state='started'}
        $WarningPreference = 'Stop'
        Write-ContinueJson $journal @{state='committed'}
        (Read-ContinueJson $journal).state
    """)
    assert 'locked JSON backup' in output and output.endswith('committed')
    backup, = tmp_path.glob('install-transaction.json.tmp-*.previous')
    assert json.loads(backup.read_text())['state'] == 'started'


@windows
@pytest.mark.parametrize('recover', [False, True])
def test_install_backup_cleanup_is_outside_rollback(tmp_path, recover):
    # Exercise just the post-commit cleanup with a synthetic profile and a locked backup.
    source = (PC / 'install.ps1').read_text(encoding='utf-8-sig')
    cleanup = source.index('Clear-ContinueCommittedInstall $recovery')
    assert source.index('Remove-ContinuePath $stage') < cleanup < source.index('Exit-ContinueLifecycleLock')
    backup = tmp_path / ('app-backup-' + 'a' * 32)
    backup.mkdir()
    entry = tmp_path / 'app/pc/gamehub_bp.py'
    entry.parent.mkdir(parents=True)
    entry.write_text('committed')
    (tmp_path / 'fixture_state.json').write_text(json.dumps({'fail_remove': str(backup)}))
    journal = dict(schema=1, state='committed', stage='app-stage-' + 'b' * 32,
                   backup=backup.name, old={'version': 'previous'}, next={'version': 'current'})
    (tmp_path / 'install-transaction.json').write_text(json.dumps(journal))
    action = 'Restore-ContinueInstallTransaction -FromBootstrap' if recover else 'Clear-ContinueCommittedInstall $null'
    output = run_fixture(tmp_path, r"""
        $script:ContinueContext = @{Root=$PWD.Path; Fixture=$true
            App=(Join-Path $PWD 'app'); Manifest=(Join-Path $PWD 'install.json')
            StatePath=(Join-Path $PWD 'fixture_state.json')}
        function Assert-ContinueManifest($Manifest,[switch]$ProfileOnly) {}
        function Get-ContinueTask { return $null }
        function Stop-ContinueService { throw 'tried to roll back' }
    """ + action + "\n'installed'")
    assert 'Fixture cleanup failure' in output and output.endswith('installed')
    assert entry.read_text() == 'committed'
    assert backup.is_dir() and not (tmp_path / 'install-transaction.json').exists()


@windows
def test_runtime_archive_path_guards(tmp_path):
    for number, name in enumerate(('dir/../bad', 'file:stream', 'COM¹.txt', 'dir./file', 'path//item')):
        with zipfile.ZipFile(tmp_path / f'{number}.zip', 'w') as z:
            z.writestr(name, 'fixture')
    assert run_fixture(tmp_path, r"""
        $script:ContinueContext = @{Root=$PWD.Path;Fixture=$true}
        foreach ($file in Get-ChildItem -LiteralPath $PWD -Filter '*.zip') {
            try { Expand-ContinueRuntime $file.FullName (Join-Path $PWD 'stage'); throw 'accepted unsafe name' }
            catch { if ($_.Exception.Message -ne 'Unsafe Python archive entry.') { throw } }
        }
        'rejected'
    """) == 'rejected'
    assert not (tmp_path / 'stage').exists()


def diagnostic_function(name):
    text = (PC / 'diagnose.ps1').read_text(encoding='utf-8-sig')
    return 'function ' + name + text.split('function ' + name, 1)[1].split('\nfunction ', 1)[0] + '\n'


@windows
def test_owned_child_timeout_and_inherited_pipes(tmp_path):
    (tmp_path / 'slow.py').write_text("""
import os, time
from pathlib import Path
Path('probe.pid').write_text(str(os.getpid()))
time.sleep(20)
""")
    (tmp_path / 'holder.py').write_text("""
import subprocess, sys
subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(5)'], stdout=sys.stdout, stderr=sys.stderr)
print('3.14.0')
""")
    script = diagnostic_function('Invoke-ContinuePythonVersionProbe') + r"""
        $script:ContinueContext = @{Fixture=$false}
        try { Invoke-ContinueCaptured $env:W53_PY 'slow.py' 2; throw 'no timeout' }
        catch { if ($_.Exception.Message -notlike 'Command timed out*') { throw } }
        $childId = [int](Get-Content -LiteralPath '.\probe.pid')
        if (Get-Process -Id $childId -ErrorAction SilentlyContinue) { throw 'child still running' }
        try { Invoke-ContinueCaptured $env:W53_PY 'holder.py' 10; throw 'ignored inherited pipe' }
        catch { if ($_.Exception.Message -notlike 'Command output timed out*') { throw } }
        if ($null -ne (Invoke-ContinuePythonVersionProbe $env:W53_PY 'holder.py')) { throw 'inherited diagnostic pipe' }
        if (-not (Invoke-ContinuePythonVersionProbe $env:W53_PY)) { throw 'ordinary probe failed' }
        'reaped'
    """
    assert run_fixture(tmp_path, script) == 'reaped'


@windows
def test_loopback_limits_and_no_redirect(tmp_path):
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            if self.path == '/redirect':
                self.send_response(302)
                self.send_header('Location', '/unexpected')
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            try:
                self.wfile.write(b'{"ok":true}' if self.path == '/small' else b' ' * 2100000 + b'{}')
            except OSError:
                pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            script = diagnostic_function('Invoke-ContinueLoopbackGet') + "$base = '" + base + "'\n" + r"""
                if (-not (Invoke-ContinueLoopbackJson "$base/small").ok) { throw 'lost JSON' }
                if (-not (Invoke-ContinueLoopbackGet "$base/small").Ok) { throw 'lost diagnostic' }
                if ((Invoke-ContinueLoopbackGet "$base/redirect").Ok) { throw 'followed redirect' }
                if ((Invoke-ContinueLoopbackGet "$base/big").Ok) { throw 'unbounded diagnostic' }
                try { Invoke-ContinueLoopbackJson "$base/big"; throw 'unbounded status' }
                catch { if ($_.Exception.Message -notlike '*response limit*') { throw } }
                'bounded'
            """
            assert run_fixture(tmp_path, script) == 'bounded'
            assert '/unexpected' not in paths
        finally:
            server.shutdown()
            thread.join(3)


@pytest.mark.parametrize('which', ['public', 'verified'])
def test_mkdir_race_keeps_unowned_stage(tmp_path, package, monkeypatch, which):
    archive, checksum = package()
    real_mkdir = Path.mkdir

    def collision(path, *args, **kwargs):
        if path.name.startswith('app.next-'):
            real_mkdir(path)
            (path / 'unrelated').write_text('keep')
        return real_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'mkdir', collision)
    with pytest.raises(FileExistsError):
        if which == 'public':
            public.PublicUpdater(tmp_path).apply(archive, checksum.read_text(), stop=lambda: pytest.fail('stop'))
        else:
            verified.stage_update_zip(archive, checksum, tmp_path / 'app')
    assert next(tmp_path.glob('app.next-*/unrelated')).read_text() == 'keep'
    assert not (tmp_path / 'update-journal.json').exists()


def test_exclusive_json_temp_collision(tmp_path, monkeypatch):
    monkeypatch.setattr(public.uuid, 'uuid4', lambda: types.SimpleNamespace(hex='fixture'))
    temporary = tmp_path / 'state.json.tmp-fixture'
    temporary.write_text('unrelated')
    with pytest.raises(FileExistsError):
        public._write_json(tmp_path / 'state.json', {'ok': True})
    assert temporary.read_text() == 'unrelated'


def test_verified_staging_cleanup_restarts_previous(tmp_path, package, monkeypatch):
    archive, checksum = package()
    updater = verified.VerifiedUpdater(tmp_path)
    versions = []

    def fail(archive, checksum, target, **options):
        public._write_json(updater.journal, dict(state='staging', current='0.1.0', next='0.2.0',
                           backup='app.prev', retain_backup=True, stage='app.next-' + '1' * 32))
        raise OSError('interrupted cleanup')

    monkeypatch.setattr(verified, 'stage_update_zip', fail)
    result = updater.apply_verified(archive, checksum, stop=lambda: None,
                                    start=lambda app, nonce, version: versions.append(version), health=lambda *a: True)
    assert result['restarted'] and versions == ['0.1.0']


def test_confirmed_preserves_unrelated_backup(tmp_path):
    updater, stage, backup, journal = recovery_fixture(tmp_path)
    marker(backup, '0.0.3')
    public._write_json(updater.journal, {**journal, 'state': 'confirmed'})
    with pytest.raises(public.UpdateError, match='unrelated backup'):
        updater.recover(stop=lambda: pytest.fail('stop'))
    assert public._marker(backup) == '0.0.3' and updater.journal.exists()


def test_old_helper_invocation_pins_before_wait(tmp_path, package, monkeypatch):
    archive, checksum = package()
    expected = checksum.read_text()
    observed = []

    def change(pid):
        package(content='replacement')

    def observe(self, archive, checksum, *, expected_sha256):
        observed.append(expected_sha256)
        return {'ok': False}

    monkeypatch.setattr(verified, 'wait_for_pid', change)
    monkeypatch.setattr(verified.VerifiedUpdater, 'apply_verified', observe)
    assert verified.main(['--archive', str(archive), '--root', str(tmp_path), '--checksum', str(checksum),
                          '--wait-pid', '42']) == 1
    assert observed == [expected] and checksum.read_text() != expected


@pytest.mark.parametrize('outcome', ['exited', 'still_running', 'linked_app'])
def test_legacy_checksum_failure_waits_before_restart(tmp_path, package, monkeypatch, outcome):
    archive, checksum = package()
    checksum.write_text('0' * 64)
    events = []

    def wait(pid):
        events.append(('wait', pid))
        if outcome == 'still_running':
            raise public.UpdateError('timeout')
        package()  # A later valid checksum cannot revive the rejected download.

    if outcome == 'linked_app':
        real = public._is_link
        monkeypatch.setattr(public, '_is_link', lambda path: path == tmp_path / 'app' or real(path))
    monkeypatch.setattr(verified, 'wait_for_pid', wait)
    monkeypatch.setattr(verified.VerifiedUpdater, 'apply_verified', lambda *a, **kw: pytest.fail('applied'))
    monkeypatch.setattr(verified.VerifiedUpdater, '_start',
                        lambda self, app, nonce, version: events.append(('start', app, version)))
    monkeypatch.setattr(verified.VerifiedUpdater, '_health', lambda *a: True)
    assert verified.main(['--archive', str(archive), '--root', str(tmp_path), '--checksum', str(checksum),
                          '--wait-pid', '42']) == 1
    restarted = outcome == 'exited'
    assert events == [('wait', 42)] + ([('start', tmp_path / 'app', '0.1.0')] if restarted else [])
    result = json.loads((tmp_path / 'update-result.json').read_text())
    assert not result['ok'] and result['restarted'] is restarted


@windows
def test_started_trial_missing_task_before_restore(tmp_path):
    # Use the shared recovery function with synthetic ownership and no OS adapters.
    script = r"""
        $script:ContinueContext = @{Root=$PWD.Path; App=(Join-Path $PWD 'app'); Manifest=(Join-Path $PWD 'install.json'); Fixture=$true}
        $path = Join-Path $PWD 'install-transaction.json'
        $backup = 'app-backup-' + ('a' * 32)
        [void][IO.Directory]::CreateDirectory((Join-Path $PWD $backup))
        $journal = @{schema=1; old=@{version='previous'}; next=@{version='trial'}; state='started'
                     backup=$backup; stage=('app-stage-' + ('b' * 32))}
        Write-ContinueJson $path $journal
        function Assert-ContinueManifest($Manifest,[switch]$ProfileOnly) {}
        function Get-ContinueTask { return $null }
        function Stop-ContinueService($Manifest,[switch]$DirectOnly) {
            if ($DirectOnly -and $Manifest.version -eq 'trial') { throw 'live trial' }
            throw 'wrong stop'
        }
        function Remove-ContinuePath { throw 'premature cleanup' }
        function Register-ContinueTask { throw 'premature registration' }
        try { Restore-ContinueInstallTransaction -FromBootstrap; throw 'no guard' }
        catch { if ($_.Exception.Message -ne 'live trial') { throw } }
        if (-not (Test-Path -LiteralPath $path) -or -not (Test-Path -LiteralPath $backup)) { throw 'lost recovery' }
        'guarded'
    """
    assert run_fixture(tmp_path, script) == 'guarded'


def test_linked_journal_blocks_restart(tmp_path, package, monkeypatch):
    archive, checksum = package()
    journal = tmp_path / 'update-journal.json'
    journal.write_text('{}')
    real = public._is_link
    monkeypatch.setattr(public, '_is_link', lambda path: path == journal or real(path))
    monkeypatch.setattr(verified, 'wait_for_pid', lambda pid: None)
    monkeypatch.setattr(verified.VerifiedUpdater, '_start', lambda *a: pytest.fail('unsafe restart'))
    with pytest.raises(public.UpdateError, match='journal'):
        public.PublicUpdater(tmp_path).recover()
    assert verified.main(['--archive', str(archive), '--root', str(tmp_path), '--checksum', str(checksum),
                          '--sha256', checksum.read_text(), '--wait-pid', '42']) == 1
    assert journal.read_text() == '{}'
    assert not json.loads((tmp_path / 'update-result.json').read_text())['restarted']
