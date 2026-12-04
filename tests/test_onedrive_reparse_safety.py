"""Regression tests ensuring Windows 11 OneDrive cloud placeholders (0x9000xxxx)
are allowed while real NTFS junctions/symlinks (0xA0000003/0xA000000C) and legacy
synthetic mocks (st_file_attributes=0x400 without st_reparse_tag) remain rejected
across all save readers and core runtime modules.
"""
from __future__ import annotations

import importlib
import stat
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
PC_DIR = ROOT / "pc"
for p in (PY_MODULES, PC_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def _cloud_stat(mode: int = stat.S_IFDIR | 0o755):
    return types.SimpleNamespace(
        st_mode=mode,
        st_file_attributes=0x400,
        st_reparse_tag=0x9000101A,  # IO_REPARSE_TAG_CLOUD_6 / OneDrive Files On-Demand
    )


def _junction_stat(mode: int = stat.S_IFDIR | 0o755):
    return types.SimpleNamespace(
        st_mode=mode,
        st_file_attributes=0x400,
        st_reparse_tag=0xA0000003,  # IO_REPARSE_TAG_MOUNT_POINT
    )


def _symlink_tag_stat(mode: int = stat.S_IFREG | 0o644):
    return types.SimpleNamespace(
        st_mode=mode,
        st_file_attributes=0x400,
        st_reparse_tag=0xA000000C,  # IO_REPARSE_TAG_SYMLINK
    )


def _legacy_mock_stat(mode: int = stat.S_IFDIR | 0o755):
    return types.SimpleNamespace(
        st_mode=mode,
        st_file_attributes=0x400,
    )


@pytest.mark.parametrize(
    "module_name,fn_name",
    [
        ("ddsaves.balatro", "_unsafe"),
        ("ddsaves.celeste", "_unsafe"),
        ("ddsaves.crash_bandicoot", "_unsafe"),
        ("ddsaves.cult_of_the_lamb", "_unsafe_path"),
        ("ddsaves.cyberpunk2077", "_unsafe"),
        ("ddsaves.dead_cells", "_unsafe"),
        ("ddsaves.dispatch", "_unsafe"),
        ("ddsaves.ghost_of_tsushima", "_unsafe"),
        ("ddsaves.hades", "_unsafe"),
        ("ddsaves.hades2", "_unsafe"),
        ("ddsaves.silent_hill_f", "_unsafe"),
        ("ddsaves.stardew_valley", "_unsafe"),
    ],
)
def test_v020_readers_allow_onedrive_cloud_and_reject_junctions(module_name, fn_name, tmp_path, monkeypatch):
    mod = importlib.import_module(module_name)
    checker = getattr(mod, fn_name)
    target = tmp_path / "cloud_docs" / "save.dat"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"payload")
    orig_lstat = Path.lstat

    # 1. OneDrive Files On-Demand placeholder on ancestor -> ALLOWED
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda p: _cloud_stat() if p == target.parent else orig_lstat(p),
    )
    assert checker(target) is False

    # 2. Real NTFS mount-point junction on ancestor -> REJECTED
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda p: _junction_stat() if p == target.parent else orig_lstat(p),
    )
    assert checker(target) is True

    # 3. Legacy mock without st_reparse_tag -> REJECTED
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda p: _legacy_mock_stat() if p == target.parent else orig_lstat(p),
    )
    assert checker(target) is True


@pytest.mark.parametrize(
    "module_name",
    [
        "card_layout",
        "community_readers",
        "loader_transaction",
        "public_game_assets",
        "save_request_bundle",
        "steam_local_facts",
    ],
)
def test_core_runtime_stat_is_link_onedrive_policy(module_name):
    mod = importlib.import_module(module_name)
    fn = mod._stat_is_link
    assert fn(_cloud_stat()) is False
    assert fn(_cloud_stat(stat.S_IFREG | 0o644)) is False
    assert fn(_junction_stat()) is True
    assert fn(_symlink_tag_stat()) is True
    assert fn(_legacy_mock_stat()) is True
    assert fn(types.SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)) is True


def test_deck_media_runtime_and_pc_update_and_gamehub_bp_onedrive_policy(tmp_path, monkeypatch):
    import deck_media_runtime
    import public_update
    import gamehub_bp

    # deck_media_runtime
    assert deck_media_runtime.DeckMediaRuntime._stat_is_link(_cloud_stat()) is False
    assert deck_media_runtime.DeckMediaRuntime._stat_is_link(_junction_stat()) is True
    assert deck_media_runtime.DeckMediaRuntime._stat_is_link(_legacy_mock_stat()) is True

    # pc/public_update._is_link
    probe = tmp_path / "sync_folder"
    probe.mkdir()
    orig_lstat = Path.lstat
    monkeypatch.setattr(Path, "lstat", lambda p: _cloud_stat() if p == probe else orig_lstat(p))
    assert public_update._is_link(probe) is False
    monkeypatch.setattr(Path, "lstat", lambda p: _junction_stat() if p == probe else orig_lstat(p))
    assert public_update._is_link(probe) is True
    monkeypatch.setattr(Path, "lstat", lambda p: _legacy_mock_stat() if p == probe else orig_lstat(p))
    assert public_update._is_link(probe) is True

    # pc/gamehub_bp.MediaHandler.resolve under OneDrive cloud placeholder vs junction
    media_dir = tmp_path / "covers"
    media_dir.mkdir()
    img = media_dir / "hero.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    handler = types.SimpleNamespace(
        path="/covers/hero.png",
        server=types.SimpleNamespace(data=tmp_path),
    )

    monkeypatch.setattr(Path, "lstat", lambda p: _cloud_stat() if p == media_dir else orig_lstat(p))
    assert gamehub_bp.MediaHandler.resolve(handler) == img.resolve()

    monkeypatch.setattr(Path, "lstat", lambda p: _junction_stat() if p == media_dir else orig_lstat(p))
    assert gamehub_bp.MediaHandler.resolve(handler) is None
