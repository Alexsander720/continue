"""Interface layers survive Decky 4, which periodically restores the original SP_JSX functions."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_layers_survive_decky_restoring_jsx():
    run = subprocess.run(['node', str(Path(__file__).with_name('jsx_layers.cjs')), str(ROOT / 'plugin/dist/index.js')],
                         capture_output=True, text=True, encoding='utf-8', timeout=20)
    assert run.returncode == 0, run.stdout + run.stderr
    assert '"status":"PASS"' in run.stdout
