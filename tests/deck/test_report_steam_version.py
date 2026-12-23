"""A tester's report names the running Steam client, whatever channel and architecture it came from."""
import os
import platform

import tester_report


def manifest(root, name, version):
    folder = root / 'package'
    folder.mkdir(exist_ok=True)
    (folder / f'steam_client_{name}.manifest').write_text(f'"steamrt64"\n{{\n\t"version"\t\t"{version}"\n\t"files"\n', encoding='utf-8')


def test_newest_manifest_is_the_running_client(tmp_path):
    manifest(tmp_path, 'steamdeck_stable_ubuntu12', 1792618285)
    manifest(tmp_path, 'steamdeck_stable_steamrt64', 1797451042)
    manifest(tmp_path, 'steamdeck_publicbeta_steamrt64', 1792192922)
    assert tester_report.versions(tmp_path, None, tmp_path)['steam'] == '1797451042'


def test_missing_steam_is_not_an_error(tmp_path):
    assert tester_report.versions(tmp_path, None, tmp_path)['steam'] is None
    assert tester_report.versions(tmp_path, None, None)['steam'] is None


def test_report_names_the_system_and_python(tmp_path):
    """A PC report without them left the question "which Windows?" for the next message."""
    found = tester_report.versions(tmp_path, None, tmp_path)
    assert found['python'] == platform.python_version()
    assert ('windows' in found) == (os.name == 'nt')
    versions = {'windows': '10.0.26300', 'python': '3.14.0'}   # cleaning private data must not eat them
    assert tester_report.sanitize({'versions': versions}, []) == {'versions': versions}
