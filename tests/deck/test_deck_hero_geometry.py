"""Deck game-page overlay geometry: real heroOf()/deckGeometry() from plugin/dist/index.js under Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / 'plugin/dist/index.js').is_file() and (Path(__file__).resolve().parents[1] / 'dist/index.js').is_file():
    ROOT = Path(__file__).resolve().parents[1]   # plugin ZIP layout: tests/ next to dist/
SCRIPT = Path(__file__).with_name('test_deck_hero_geometry.cjs')
CASES = [
    'deck_handheld_854x534_full_hero',
    'deck_docked_1500x844_full_hero',
    'deck_clean_gameview_854x534_capsule454_bg534',
    'desktop_bigpicture_1353x761_hero_band_351',
    'initial_mount_capsule0_activity1800',
    'edge_hero_taller_than_window_is_clamped',
    'edge_no_preceding_sibling_falls_back_to_window',
    'edge_detached_style_and_null_hero',
    'late_hero_mount_and_replacement_are_observed',
]


@pytest.fixture(scope='module')
def report():
    if not shutil.which('node'):
        pytest.skip('node is not installed')
    r = subprocess.run(['node', str(SCRIPT), str(ROOT)], capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert r.stdout.strip(), r.stderr
    data = json.loads(r.stdout)
    data['_rc'] = r.returncode
    return data


@pytest.mark.parametrize('case', CASES)
def test_hero_geometry(report, case):
    got = {x['name']: x for x in report['results']}
    assert case in got, f'scenario {case} missing from Node run'
    assert got[case]['status'] == 'PASS', got[case].get('error')


def test_node_exit_code(report):
    assert report['_rc'] == 0 and report['status'] == 'PASS', report['failures']


def test_desktop_bigpicture_fixed_band(report):
    g = {x['name']: x for x in report['results']}['desktop_bigpicture_1353x761_hero_band_351']['geometry']
    assert g == {'s': 1, 'rootH': 351, 'barBottom': 12, 'barRight': 1325}
