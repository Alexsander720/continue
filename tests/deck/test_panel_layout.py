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


def test_card_layout_helper_accepts_single_line_and_multiline(tmp_path):
    import re
    source = (ROOT / 'plugin/dist/index.js').read_text(encoding='utf-8')
    single = re.sub(r'const completionPercent = .*?\n};', lambda match: ' '.join(match[0].splitlines()), source, count=1, flags=re.S)
    assert single != source
    (tmp_path / 'plugin/dist').mkdir(parents=True)
    (tmp_path / 'plugin/dist/index.js').write_text(single, encoding='utf-8')
    result = subprocess.run(['node', str(Path(__file__).with_name('card_layout_settings.cjs')), str(tmp_path)],
                            capture_output=True, text=True, encoding='utf-8', timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
