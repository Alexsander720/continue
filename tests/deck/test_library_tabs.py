"""The optional library tabs: "Installed" and "From PC" on the Deck, only "Installed" on Windows."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_library_tabs_follow_the_device():
    run = subprocess.run(['node', str(Path(__file__).with_name('library_tabs.cjs')), str(ROOT)],
                         capture_output=True, text=True, encoding='utf-8', timeout=20)
    assert run.returncode == 0, run.stdout + run.stderr
    assert 'Library tabs: PASS' in run.stdout
