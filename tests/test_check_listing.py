import json
from pathlib import Path
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import check_listing  # noqa: E402


def package(tmp_path, name="continue-deck-0.3.0.zip", top="Continue", skip=(), plugin=None, package_json=None):
    source = ROOT / "plugin"
    files = {
        "plugin.json": {**json.loads((source / "plugin.json").read_text(encoding="utf-8")), **(plugin or {})},
        "package.json": {**json.loads((source / "package.json").read_text(encoding="utf-8")), "version": "0.3.0",
                         **(package_json or {})},
        "main.py": "", "dist/index.js": "", "LICENSE": "",
    }
    archive = tmp_path / name
    with zipfile.ZipFile(archive, "w") as zipped:
        for path, body in files.items():
            if path not in skip:
                zipped.writestr(f"{top}/{path}", body if isinstance(body, str) else json.dumps(body))
    return archive


def test_shipped_metadata_identifies_the_repository(tmp_path):
    archive = package(tmp_path)
    assert check_listing.problems(archive, "v0.3.0") == []
    with zipfile.ZipFile(archive) as zipped:   # issue 7 asked for this exact string
        assert json.loads(zipped.read("Continue/package.json"))["repository"] == "https://github.com/Alexsander720/continue"


@pytest.mark.parametrize("change, expected", [
    (dict(package_json={"repository": ""}), "must declare"),
    (dict(package_json={"repository": {"type": "git", "url": "https://github.com/SteamDeckHomebrew/decky-plugin-template"}}),
     "must declare"),
    (dict(package_json={"version": "0.0.1"}), "not a release version"),
    (dict(package_json={"version": "0.2.9"}), "offered forever"),
    (dict(plugin={"name": "Continue?"}), "keep the name"),
    (dict(plugin={"flags": None}), "flags list"),
    (dict(plugin={"publish": {"description": "text", "image": ""}}), "publish.image"),
    (dict(plugin={"publish": {"description": "text", "image": check_listing.RAW + "docs/img/missing.png"}}), "publish.image"),
    (dict(plugin={"publish": {"description": " ", "image": check_listing.RAW + "docs/img/decky-store-banner.png"}}),
     "description is empty"),
    (dict(skip=("package.json",)), "missing package.json"),
    (dict(top="continue-main"), "one top folder"),
    (dict(name="continue-pc-0.3.0.zip"), "continue-deck"),
])
def test_a_broken_listing_is_named(tmp_path, change, expected):
    found = check_listing.problems(package(tmp_path, **change), "v0.3.0")
    assert any(expected in line for line in found), found
