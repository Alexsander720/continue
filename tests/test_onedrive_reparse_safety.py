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


def test_security_common_read_rejects_parent_swap_before_open(tmp_path, monkeypatch):
    from ddsaves import _common
    source, private = tmp_path / 'source', tmp_path / 'private'
    source.mkdir()
    private.mkdir()
    target = source / 'save.dat'
    target.write_bytes(b'public fixture')
    (private / target.name).write_bytes(b'private fixture')
    original = _common._linked_path
    swapped = False
    def swap_after_check(path):
        nonlocal swapped
        result = original(path)
        if Path(path) == target and not swapped:
            swapped = True
            source.rename(tmp_path / 'original')
            if sys.platform == 'win32':
                import subprocess
                subprocess.run(['cmd', '/c', 'mklink', '/J', str(source), str(private)], check=True, capture_output=True)
            else:
                source.symlink_to(private, target_is_directory=True)
        return result
    monkeypatch.setattr(_common, '_linked_path', swap_after_check)
    try:
        with pytest.raises((OSError, ValueError)):
            _common.read_bytes(target)
        assert (private / target.name).read_bytes() == b'private fixture'
        assert (tmp_path / 'original' / target.name).read_bytes() == b'public fixture'
    finally:
        if swapped:
            source.rmdir() if sys.platform == 'win32' else source.unlink()


def test_security_common_read_allows_cloud_placeholder_and_share_delete(tmp_path, monkeypatch):
    import os
    from ddsaves import _common
    folder = tmp_path / 'cloud'
    folder.mkdir()
    path = folder / 'save.dat'
    path.write_bytes(b'original')
    original_lstat = Path.lstat
    monkeypatch.setattr(Path, 'lstat', lambda p: _cloud_stat() if p == folder else original_lstat(p))
    assert _common.read_bytes(path) == b'original'
    assert _common.read_prefix(path, 4) == b'orig'
    original_read = os.read
    replaced = False
    def replace_while_open(fd, size):
        nonlocal replaced
        if not replaced:
            replaced = True
            path.replace(folder / 'previous.dat')
            path.write_bytes(b'replacement')
        return original_read(fd, size)
    monkeypatch.setattr(os, 'read', replace_while_open)
    assert _common.read_bytes(path) == b'original'
    assert path.read_bytes() == b'replacement'
    assert (folder / 'previous.dat').read_bytes() == b'original'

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
        ("ddsaves.crash_bandicoot", "is_unsafe_path"),
        ("ddsaves.cult_of_the_lamb", "is_unsafe_path"),
        ("ddsaves.cyberpunk2077", "is_unsafe_path"),
        ("ddsaves.dead_cells", "_unsafe"),
        ("ddsaves.death_stranding_dc", "_unsafe"),
        ("ddsaves.dispatch", "_unsafe"),
        ("ddsaves.ghost_of_tsushima", "is_unsafe_path"),
        ("ddsaves._supergiant", "is_unsafe_path"),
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
        "ddsaves._common",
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


def _wsl_lx_symlink_stat(mode: int = stat.S_IFREG | 0o644):
    return types.SimpleNamespace(
        st_mode=mode,
        st_file_attributes=0x400,
        st_reparse_tag=0xA000001D,  # IO_REPARSE_TAG_LX_SYMLINK (name surrogate bit 0x20000000 set)
        st_size=512,
        st_mtime_ns=9_999_999_999_999_999_999,
    )


def test_r5_bug2_wsl_lx_symlink_and_permission_error_in_profile_sync_and_pc_modules(tmp_path, monkeypatch):
    import profile_sync
    import public_customization
    import public_media_runtime
    import public_update

    # 1. pc/public_customization, pc/public_media_runtime, pc/public_update:
    #    allow OneDrive (0x9000xxxx), reject WSL LX symlink (0xA000001D) and fail-closed on PermissionError
    probe = tmp_path / "sync_probe"
    probe.mkdir()
    orig_lstat = Path.lstat
    for fn in (
        public_customization._is_link_or_junction,
        public_media_runtime._is_link_or_junction,
        public_update._is_link,
    ):
        monkeypatch.setattr(Path, "lstat", lambda p: _cloud_stat() if p == probe else orig_lstat(p))
        assert fn(probe) is False
        monkeypatch.setattr(Path, "lstat", lambda p: _wsl_lx_symlink_stat() if p == probe else orig_lstat(p))
        assert fn(probe) is True

        def _deny(p, _orig=orig_lstat):
            if p == probe:
                raise PermissionError(13, "Access denied", str(p))
            return _orig(p)

        monkeypatch.setattr(Path, "lstat", _deny)
        assert fn(probe) is True

    # 2. profile_sync: newer WSL LX symlink in Downloads must NOT shadow or crash import of a valid older profile
    monkeypatch.setattr(Path, "lstat", orig_lstat)
    src_data = tmp_path / "src_data"
    dst_data = tmp_path / "dst_data"
    downloads = tmp_path / "Downloads"
    src_data.mkdir()
    dst_data.mkdir()
    downloads.mkdir()

    from resume_notes import ResumeNotes
    ResumeNotes(str(src_data / "resume_notes.json")).set_entry("413150", "Valid backup", "A=jump")
    valid_export = downloads / "continue-profile-20261204-120000.json"
    profile_sync.export_profile_file(src_data, valid_export)

    lx_shadow = downloads / "continue-profile-20261204-235959.json"
    lx_shadow.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(
        Path,
        "lstat",
        lambda p: _wsl_lx_symlink_stat() if p == lx_shadow else orig_lstat(p),
    )
    res = profile_sync.import_latest_profile_from_downloads(
        dst_data, home=tmp_path, dry_run=True
    )
    assert res["ok"] is True, res
    assert res["filename"] == valid_export.name
    assert res["notes_added"] == 1

    # 3. profile_sync TOCTOU fallback: if ranked[0] turns unreadable/invalid right at open, fall back to ranked[1]
    monkeypatch.setattr(Path, "lstat", orig_lstat)
    bad_newer = downloads / "continue-profile-20261204-235958.json"
    bad_newer.write_text("{corrupt json", encoding="utf-8")
    res2 = profile_sync.import_latest_profile_from_downloads(
        dst_data, home=tmp_path, dry_run=True
    )
    assert res2["ok"] is True, res2
    assert res2["filename"] == valid_export.name


@pytest.mark.parametrize("entry", ["sgdb", "sgdb/1.png"])
@pytest.mark.parametrize("reparse_stat", [_cloud_stat(), _junction_stat(), _legacy_mock_stat()])
def test_sgdb_eviction_refuses_all_reparse_points(tmp_path, monkeypatch, entry, reparse_stat):
    import sgdb_cache

    folder = tmp_path / "sgdb"
    folder.mkdir()
    thumb = folder / "1.png"
    thumb.write_bytes(b"keep")
    original = Path.lstat
    monkeypatch.setattr(Path, "lstat", lambda p: reparse_stat if p == tmp_path / entry else original(p))
    assert sgdb_cache.prune(tmp_path, limit=0) == {"removed": 0, "bytes": 0}
    assert thumb.read_bytes() == b"keep"


def test_r5_bug2_and_item7_repo_wide_no_raw_0x400_or_missing_name_surrogate_bit():
    import re

    violations = []
    for p in sorted(ROOT.rglob("*.py")):
        if any(part in {".git", "dist", "cache", "__pycache__", "tests"} for part in p.parts):
            continue
        if p.name.startswith("test_"):
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        lines = txt.splitlines()
        for idx, line in enumerate(lines):
            if re.search(r"0x0*400\b|FILE_ATTRIBUTE_REPARSE_POINT", line):
                ctx = "\n".join(lines[max(0, idx - 6) : min(len(lines), idx + 2)])
                is_zip_attr = "external_attr" in line or "flags & 0x400" in line
                # Eviction is deliberately stricter than save reads: no cloud
                # placeholders or other reparse tags are eligible for deletion.
                strict_eviction = (p == ROOT / "plugin/py_modules/sgdb_cache.py"
                                   and 'getattr(st, "st_reparse_tag", 0)' in line)
                if "0x20000000" not in ctx and not is_zip_attr and not strict_eviction:
                    violations.append(f"raw 0x400 without 0x20000000 guard: {p.relative_to(ROOT)}:{idx + 1}")
            if re.search(r"\bin\s+_WIN_LINK_TAGS\b", line):
                ctx = "\n".join(lines[max(0, idx - 2) : min(len(lines), idx + 2)])
                if "0x20000000" not in ctx and "_WIN_NAME_SURROGATE_BIT" not in ctx:
                    violations.append(f"_WIN_LINK_TAGS check without 0x20000000: {p.relative_to(ROOT)}:{idx + 1}")
    assert violations == [], "\n".join(violations)
