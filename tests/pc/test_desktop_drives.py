"""Desktop Steam library drive filter (pc/desktop_drives.js + Backend.get_drive_filter). Offline fixtures, temp dirs only."""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path

import pytest

from test_desktop_page import ROOT, bundle, browser, shots  # noqa: F401  (pytest fixtures)
from test_pc_bundle_playwright_e2e import _load_gamehub, _mini_react_harness_js

SETTINGS = {"desktop_page": True, "desktop_video": True, "desktop_drive_filter": True, "desktop_drive": "",
            "standalone": True, "preset": "balanced", "live_bg": "always"}
LANGS = ["en", "ru", "uk", "de", "es", "pt-br", "zh-cn"]
KEYS = ["drive_filter", "drive_filter_desc", "drive_all", "drive_tip_all", "drive_tip", "drive_free", "drive_items", "desktop_disk"]


def mount(browser, settings=None, **config):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(2500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body="<html></html>"))
    page.goto("https://fixture.invalid/library/home")
    page.set_content((ROOT / "tests/pc/desktop_drives_fixture.html").read_text(encoding="utf-8"))
    page.evaluate(_mini_react_harness_js())
    page.evaluate((ROOT / "tests/pc/desktop_drives_fixture.cjs").read_text(encoding="utf-8"),
                  {"settings": {**SETTINGS, **(settings or {})}, **config})
    source, _ = bundle()
    page.add_script_tag(content=source)
    page.wait_for_function("window.__dt && window.__ghPC && window.__continueDriveFilter")
    page.evaluate("() => window.__dt.language('en')")
    page._errors = errors
    return page


def matches(page, filter_name="current"):
    return page.evaluate(f"() => window.__apps.map(a => window.__filters.{filter_name}.Matches(a))")


def patched(page):
    return page.evaluate("() => Object.entries(window.__originalDescriptors).some(([k, d]) => {"
                         " const now = Object.getOwnPropertyDescriptor(window.__BaseFilter.prototype, k);"
                         " return (now.value || now.get) !== (d.value || d.get); })")


def test_drive_filter_renders_counts_and_filters_desktop_only(browser, shots):
    page = mount(browser)
    page.wait_for_selector(".continue-drv-shelf .continue-drv-btn[data-drive='E:'] .continue-drv-cnt")
    page.wait_for_function("document.querySelector(\".continue-drv-shelf [data-drive='E:'] .continue-drv-cnt\").textContent === '3'")
    shelf = page.locator(".continue-drv-shelf .continue-drv-btn")
    assert shelf.all_text_contents() == ["All", "C:1", "E:3"]  # flex items: innerText would add line breaks
    assert page.locator(".continue-drv-sidebar .continue-drv-btn").count() == 3
    assert page.locator(".continue-drv-lbl").inner_text().upper() == "DISK"
    # pills sit right after the sort drop-down, sidebar bar right under the search row
    assert page.evaluate("document.querySelector('.continue-drv-shelf').previousElementSibling.className") == "w2"
    assert page.evaluate("document.querySelector('.continue-drv-sidebar').previousElementSibling.className") == "search"
    tip = page.locator(".continue-drv-shelf [data-drive='E:']").get_attribute("title")
    assert "Drive E: (Games)" in tip and "E:\\SteamLibrary" in tip and "free of" in tip and "3 games" in tip
    assert matches(page) == [True] * 5

    page.locator(".continue-drv-shelf [data-drive='E:']").click()
    # Alpha is on C:, the Remote Play shortcut is not installed here
    assert matches(page) == [False, True, True, True, False]
    assert page.evaluate("window.__filters.current.MatchesScoredImpl(window.__apps[0])") == 0
    assert page.evaluate("window.__filters.current.hash") != 7
    assert page.evaluate("window.__filters.current.bIsEmpty") is False
    assert matches(page, "clone") == [False, True, True, True, False]       # shelf clones follow the choice
    assert matches(page, "gamepad") == [True] * 5                           # Big Picture filters untouched
    assert matches(page, "vr") == [True] * 5
    assert matches(page, "collection") == [True] * 5                        # dynamic collections keep their own filter
    assert page.evaluate("window.__setCalls") == [["desktop_drive", "E:"]]
    page.wait_for_selector(".continue-drv-sidebar [data-drive='E:'].is-active")
    assert page.locator(".continue-drv-shelf [data-drive='E:']").get_attribute("aria-pressed") == "true"
    page.screenshot(path=str(shots / "desktop_drive_filter.png"))

    page.locator(".continue-drv-sidebar [data-drive='']").click()
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__setCalls")[-1] == ["desktop_drive", ""]
    assert page._errors == []
    page.close()


def test_drive_filter_persisted_choice_and_steam_reset(browser):
    page = mount(browser, {"desktop_drive": "E:"})
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    assert matches(page) == [False, True, True, True, False]
    assert page.evaluate("window.__setCalls") == []
    page.evaluate("window.__filters.current.search = 'Beta'; window.__filters.current.Reset()")
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__setCalls") == [["desktop_drive", ""]]
    page.wait_for_selector(".continue-drv-shelf [data-drive=''].is-active")
    page.close()


def test_drive_filter_setting_off_restores_native_and_back(browser):
    page = mount(browser, {"desktop_drive_filter": False, "desktop_drive": "E:"})
    page.wait_for_timeout(200)
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert not patched(page)
    assert matches(page) == [True] * 5
    page.evaluate("() => window.__dt.publish({...window.__fixture.settings, desktop_drive_filter: true, desktop_drive: 'E:'})")
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    assert patched(page)
    assert matches(page) == [False, True, True, True, False]
    page.evaluate("() => window.__dt.publish({...window.__fixture.settings, desktop_page: false, desktop_drive: 'E:'})")
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert not patched(page)
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__folderRegs") == 0
    assert page._errors == []
    page.close()


def test_drive_filter_single_drive_is_hidden_and_never_filters(browser):
    folders = [{"strDriveName": "C:", "strFolderPath": "C:\\Steam", "vecApps": [{"nAppID": 10}, {"nAppID": 20}]}]
    page = mount(browser, {"desktop_drive": "E:"}, folders=folders, driveData={"shortcuts": {}, "drives": {}})
    page.wait_for_timeout(300)
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert matches(page) == [True] * 5  # a saved drive that is not present never hides games
    page.close()


def test_drive_filter_unload_and_reinjection_are_clean(browser):
    page = mount(browser, {"desktop_drive": "E:"})
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    source, _ = bundle()
    page.add_script_tag(content=source)
    page.wait_for_timeout(300)
    page.wait_for_selector(".continue-drv-shelf [data-drive='E:'].is-active")
    assert page.locator(".continue-drv-shelf").count() == 1
    assert page.locator(".continue-drv-sidebar").count() == 1
    assert page.locator("#continue-drive-css").count() == 1
    assert matches(page) == [False, True, True, True, False]
    assert page.evaluate("window.__folderRegs") == 1
    page.evaluate("window.__ghPC.unload()")
    assert page.locator("[data-continue-drive-ui]").count() == 0
    assert not patched(page)
    assert matches(page) == [True] * 5
    assert page.evaluate("window.__folderRegs") == 0
    page.close()


def test_drive_filter_no_desktop_window_no_ui(browser):
    page = mount(browser, desktop=False, gamepad=True)
    page.wait_for_timeout(300)
    assert page.locator("[data-continue-drive-ui]").count() == 0
    page.close()


def test_drive_filter_seven_languages(browser):
    page = mount(browser)
    page.wait_for_selector(".continue-drv-shelf .continue-drv-btn")
    for lang in LANGS:
        missing = page.evaluate("([lang, keys]) => keys.filter(k => typeof window.__dt.i18n[lang]?.[k] !== 'string')", [lang, KEYS])
        assert missing == [], (lang, missing)
    page.evaluate("() => window.__dt.language('ru')")
    page.wait_for_function("document.querySelector(\".continue-drv-shelf [data-drive='']\").innerText === 'Все'")
    assert page.locator(".continue-drv-lbl").inner_text().upper() == "ДИСК"
    page.evaluate("() => window.__dt.language('zh-cn')")
    page.wait_for_function("document.querySelector(\".continue-drv-shelf [data-drive='']\").innerText === '全部'")
    page.close()


def _bvdf_shortcuts(items):
    def s(tag, key):
        return bytes([tag]) + key.encode() + b"\0"
    out = s(0x00, "shortcuts")
    for i, item in enumerate(items):
        out += s(0x00, str(i))
        for key, value in item.items():
            out += (s(0x02, key) + struct.pack("<I", value & 0xFFFFFFFF)) if isinstance(value, int) else (s(0x01, key) + str(value).encode() + b"\0")
        out += b"\x08"
    return out + b"\x08\x08"


def test_backend_get_drive_filter_and_desktop_drive_setting(tmp_path, monkeypatch):
    mod = _load_gamehub()
    app = tmp_path / "app"
    app.mkdir()
    (app / "RELEASE.json").write_text('{"channel":"public","version":"0.2.0"}', encoding="utf-8")
    steam = tmp_path / "steam"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n "0" { "path" "C:\\\\Steam" }\n "1" { "path" "F:\\\\SteamLibrary" }\n}\n', encoding="utf-8")
    (steam / "userdata" / "123" / "config").mkdir(parents=True)
    (steam / "userdata" / "123" / "config" / "shortcuts.vdf").write_bytes(_bvdf_shortcuts([
        {"appid": 0x80000001, "AppName": "Odyssey", "Exe": '"C:\\Emu\\eden.exe"', "StartDir": '"C:\\Emu"',
         "LaunchOptions": '-g "E:\\Games\\Switch\\Odyssey.nsp"'},
    ]))
    cfg = mod.Config(app, root=tmp_path / "data", steam=steam)
    cfg.plugin = ROOT / "plugin"
    from ddsaves import _common
    monkeypatch.setattr(_common, "steam_libraries", lambda: [])
    import public_drives
    monkeypatch.setattr(public_drives, "drive_usage", lambda d: {"drive": d, "label": "", "total": 100, "free": 40})
    cfg.root.mkdir(parents=True)
    (cfg.root / "settings.json").write_text('{"trophy_toast_enabled":false,"trophy_sound_enabled":false}', encoding="utf-8", newline="\n")
    backend = mod.Backend(cfg)
    try:
        assert "get_drive_filter" in backend.PUBLIC
        data = backend.call("get_drive_filter", [])
        assert data["shortcuts"] == {str(0x80000001): "E:"}
        assert sorted(data["drives"]) == ["C:", "E:", "F:"]
        assert "Odyssey" not in json.dumps(data) and "Games" not in json.dumps(data)  # no names or paths leave the backend
        assert backend.call("get_drive_filter", []) is data  # 30 s cache
        with pytest.raises(ValueError):
            backend.call("get_drive_filter", ["x"])
        settings = backend.call("get_settings", [])
        assert settings["desktop_drive_filter"] is True and settings["desktop_drive"] == ""
        assert backend.call("set_setting", ["desktop_drive", "E:"])["desktop_drive"] == "E:"
        for bad in ["e:", "E:\\", "EE:", "E", 5, None]:
            assert backend.call("set_setting", ["desktop_drive", bad])["desktop_drive"] == "E:"
        assert backend.call("set_setting", ["desktop_drive", ""])["desktop_drive"] == ""
        assert backend.call("set_setting", ["desktop_drive_filter", False])["desktop_drive_filter"] is False
        assert backend.call("set_setting", ["desktop_drive_filter", "no"])["desktop_drive_filter"] is False
    finally:
        backend.close()


def test_drive_filter_bundled_hashed_and_packaged():
    source, version = bundle()
    assert "continue-drv-shelf" in source and "get_drive_filter" in source
    for f in ("tools/build_pc_zip.py", "tests/test_pc_build.py"):
        text = (ROOT / f).read_text(encoding="utf-8")
        assert '"desktop_drives.js"' in text and '"public_drives.py"' in text
    assert os.path.isfile(ROOT / "pc/public_drives.py")
