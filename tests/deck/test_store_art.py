"""The still background is clean library art, never the store header with the title painted in."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
from standalone_media import MediaManager  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 64
STORE = {"header_image": "https://shared.example/42/header.jpg", "name": "Fixture"}


def manager(tmp_path, available):
    m = MediaManager(tmp_path)
    asked = []

    def download(url, dst, **_):
        asked.append(url.rsplit("/", 1)[1])
        if asked[-1] not in available:
            raise OSError("404")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(JPEG)

    m._download_atomic = Mock(side_effect=download)
    return m, asked


@pytest.mark.parametrize("available,asked_for,wall", [
    ({"library_hero_2x.jpg", "library_hero.jpg"}, ["library_hero_2x.jpg"], "media/42_hero.jpg"),
    ({"library_hero.jpg"}, ["library_hero_2x.jpg", "library_hero.jpg"], "media/42_hero.jpg"),
    ({"header.jpg"}, ["library_hero_2x.jpg", "library_hero.jpg"], None),
])
def test_sharpest_library_art_wins_and_header_is_never_used(tmp_path, available, asked_for, wall):
    m, asked = manager(tmp_path, available)
    m._cache_store_images(42, STORE)
    assert [name for name in asked if "logo" not in name] == asked_for
    assert m.media_for(42, {}).get("wall") == wall


def test_header_cached_by_an_older_version_is_dropped(tmp_path):
    m, _ = manager(tmp_path, set())
    m.media.mkdir(parents=True)
    old, other = m.media / "42_wall.jpg", m.media / "43_wall.jpg"
    old.write_bytes(JPEG)
    other.write_bytes(JPEG)
    assert m.media_for(42, {}).get("wall") is None  # not shown even before the refresh
    m._cache_store_images(42, STORE)
    assert not old.exists() and other.exists()


def test_cached_art_is_not_downloaded_again(tmp_path):
    m, asked = manager(tmp_path, {"library_hero_2x.jpg"})
    m._cache_store_images(42, STORE)
    asked.clear()
    m._cache_store_images(42, STORE)
    assert not [name for name in asked if "hero" in name]
