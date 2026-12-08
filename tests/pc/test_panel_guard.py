"""Big Picture game pages crashed on every game whose style entry has no hub CSS (TEKKEN 8, Crash, Dispatch...)."""
import subprocess
from pathlib import Path


def test_style_entries_and_panel_boundary_never_break_the_page():
    result = subprocess.run(['node', str(Path(__file__).with_name('panel_guard.cjs'))],
                            capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr
