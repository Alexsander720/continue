"""The Quick Access panel: buttons stay inside 300 px, sections are titled, results appear beside their button."""
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('script', ['panel_layout.cjs', 'card_layout_settings.cjs'])
def test_panel(script):
    run = subprocess.run(['node', str(Path(__file__).with_name(script)), str(ROOT)],
                         capture_output=True, text=True, encoding='utf-8', timeout=20)
    assert run.returncode == 0, run.stdout + run.stderr
    assert 'PASS' in run.stdout
