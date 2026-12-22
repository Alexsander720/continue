"""Decky exports a class map as `undefined` after a Steam update moves it; that must not stop the plugin from loading."""
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]


# SteamOS 3.9.8 with Decky 3.2.9 (December 2026) had no staticClasses and no quickAccessMenuClasses.
@pytest.mark.parametrize('missing', ['', 'staticClasses,quickAccessMenuClasses',
                                     'staticClasses,appDetailsClasses,appDetailsHeaderClasses,playSectionClasses,'
                                     'basicAppDetailsSectionStylerClasses,appActionButtonClasses'])
def test_bundle_loads_without_optional_class_maps(missing):
    run = subprocess.run(['node', str(Path(__file__).with_name('plugin_loads.cjs')), str(ROOT / 'plugin/dist/index.js'), missing],
                         capture_output=True, text=True, encoding='utf-8', timeout=20)
    assert run.returncode == 0, run.stdout + run.stderr
    assert '"status":"PASS"' in run.stdout
