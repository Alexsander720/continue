"""The PC settings in a real browser with the real backend: one switch per line, words instead of ids."""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import pytest

import test_pc_bundle_playwright_e2e as shared

ROOT = Path(__file__).resolve().parents[2]
GAME = 2322010
LANGUAGES = {"english": "Close", "russian": "Закрыть", "ukrainian": "Закрити", "german": "Schließen", "spanish": "Cerrar",
             "brazilian": "Fechar", "schinese": "关闭"}
SECTIONS = ("start", "library", "card", "backgrounds", "music", "appearance", "connections")
SAVE = {
    "save": {"place": "Alfheim - The Barrens", "objective": "After Ragnar\u00f6k", "observed_at": 1, "progress": {}},
    "facts": [
        {"id": "silver", "icon": "coin", "label": "Silver", "value": "387 502"},
        {"id": "play_time", "icon": "clock", "label": "Play time", "value": "49 h"},
        {"id": "gow_favors", "groups": [{"kind": "fav", "label": "Favors of the Nine Realms", "people": [
            {"key": "midgard", "name": "Midgard", "done": 36, "total": 48, "value": "36/48"}]}]},
        {"id": "alive_count", "icon": "people", "label": "Alive", "value": "8 / 8"},
    ],
}


class Settings:
    """One settings dialog, opened from the page of a game."""

    def __init__(self, page, backend, source, root):
        self.page, self.backend, self.source, self.root = page, backend, source, root

    def open(self, section="card", language="english"):
        self.page.goto("https://steamloopback.host/", wait_until="load")
        self.page.evaluate(shared._mini_react_harness_js())
        self.page.evaluate(shared._steam_stubs_js())
        self.page.evaluate("language => { window.SteamClient.Settings = { GetCurrentLanguage: () => Promise.resolve(language) }; }", language)
        self.page.add_script_tag(content=self.source)
        self.page.evaluate("""([section, page]) => { window.DFL.showModalRaw = () => {};
            window.__PW_MOUNT__('appRoot', window.__CARD__.PcSettings, { closeModal: () => {}, initialSection: section, page }); }""", [section, GAME])
        self.settled()
        self.page.wait_for_function("word => document.querySelector('.cps-footer .cps-btn').textContent === word", arg=LANGUAGES[language])
        self.settled()

    def settled(self):
        self.page.wait_for_function("""() => document.querySelector('.cps-content h2') && !document.querySelector('.cps-status.busy')
            && !document.querySelector('.cps-content > p[role=status]')""")

    def text(self):
        return self.page.locator(".cps-content").inner_text()

    def go(self, index):
        self.page.locator(".cps-nav .cps-btn").nth(index).click()
        self.settled()

    def rows(self):
        """{name of the line: what its switch says}, in the order of the page."""
        return dict(self.page.evaluate("""() => [...document.querySelectorAll('.cps-content .cps-row')].map(row =>
            [row.querySelector('.cps-label')?.firstChild?.textContent || '', row.querySelector('.cps-btn')?.textContent || ''])"""))

    def press(self, name, button=0):
        row = self.page.locator(".cps-content .cps-row").filter(has=self.page.locator(".cps-label", has_text=re.compile("^" + re.escape(name))))
        row.locator(".cps-btn").nth(button).click()
        self.wait()

    def click(self, name):
        self.page.locator(".cps-content .cps-btn", has_text=re.compile("^" + re.escape(name) + "$")).first.click()
        self.wait()

    def wait(self):
        self.page.wait_for_timeout(120)
        self.settled()
        self.page.wait_for_timeout(120)

    def card(self):
        return self.backend.call("get_card", [GAME, "God of War"])

    def layout(self):
        return json.loads((self.root / "data" / "card_layout.json").read_text(encoding="utf-8")).get(str(GAME))


@pytest.fixture(scope="module")
def chromium():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, args=["--disable-features=LocalNetworkAccessChecks"])
        except Exception as exc:
            pytest.skip(f"chromium unavailable: {type(exc).__name__}")
        yield browser
        browser.close()


@pytest.fixture
def settings(chromium, tmp_path, monkeypatch):
    mod = shared._load_gamehub()
    steam, root = tmp_path / "steam", tmp_path / "runtime"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "userdata" / "123456").mkdir(parents=True)
    (root / "data").mkdir(parents=True)
    (root / "app").mkdir()
    (root / "app" / "RELEASE.json").write_text(json.dumps({"channel": "public", "version": "0.3.0", "platform": "windows"}), encoding="utf-8")
    (root / "update.json").write_text(json.dumps({"checked_at": time.time(), "rel": {"version": "0.3.1", "sha256": "a" * 64}}), encoding="utf-8")
    original = mod.read_json
    monkeypatch.setattr(mod, "read_json", lambda p, **kw: {"channel": "public", "version": "0.3.0"} if Path(p).name == "RELEASE.json" else original(p, **kw))
    stop = threading.Event()
    server = mod.media_server(root / "data", 0, token="card", stop_event=stop, version="0.3.0")
    config = mod.Config(ROOT, root=root, steam=steam, media_port=server.server_port)
    backend = mod.Backend(config)
    if getattr(backend.plugin, "_trophy_watcher", None) is not None:
        backend.plugin._trophy_watcher.configure(win_overlay_enabled=False, sound_enabled=False)
    about = {"short_description": "x", "is_adult": False, "content_descriptors": {"ids": []}}
    backend.plugin._fetch_about = staticmethod(lambda *a, **kw: about)
    backend.plugin._get_about_raw = lambda *a, **kw: shared._async_val(about)

    async def save(appid, places):
        return json.loads(json.dumps(SAVE)) if appid == GAME else None
    backend.plugin._read_card_save = save
    server.backend = backend
    threading.Thread(target=server.serve_forever, daemon=True).start()
    source, _ = mod.build_bundle(config)
    tail = source.rfind("})();")
    source = source[:tail] + "\n;window.__CARD__ = { PcSettings, t, psText };\n" + source[tail:]
    context = chromium.new_context(viewport={"width": 1280, "height": 800})
    context.route("https://steamloopback.host/", lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8",
                  body="<!doctype html><meta charset=utf-8><body style='background:#0e141b'><div id=heroStage></div><div id=appRoot></div>"))
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def bridge(method, args):
        try:
            return {"ok": True, "value": backend.call(method, args or [])}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    page.expose_function("__pyBridge", bridge)
    try:
        yield Settings(page, backend, source, root)
        assert errors == []
    finally:
        context.close()
        server.shutdown()
        server.server_close()
        stop.set()
        backend.close()


def test_every_section_speaks_in_words(settings):
    """A key of a table, an id of a field or a missing text must never reach the player, in any language."""
    for language in LANGUAGES:
        settings.open("start", language)
        for index, section in enumerate(SECTIONS):
            settings.go(index)
            shown = settings.text()
            assert len(shown) > 40, (language, section)
            for raw in (r"\b[a-z]+(?:_[a-z0-9]+)+\b", r"undefined", r"\bnull\b", r"\[object", r"\bNaN\b", r": :", r":\s*$"):
                found = re.search(raw, shown, re.MULTILINE)
                assert not found, (language, section, found[0], shown[max(0, found.start() - 60):found.end() + 20])
            box = settings.page.evaluate("() => { const c = document.querySelector('.cps-content'); return [c.scrollWidth, c.clientWidth]; }")
            assert box[0] <= box[1], (language, section, "wider than the dialog", box)


def test_one_game_has_one_row_per_line(settings):
    settings.open()
    rows = settings.rows()
    assert list(rows) == ["Where you left off", "Objective", "Achievements", "Latest achievement", "Playtime and completion estimates",
                          "Game description", "Last screenshot", "Save details", "How much to show", "Silver", "Play time",
                          "Favors of the Nine Realms", "Alive"]
    # Steam shows the play time itself, so the time from the save waits for the player.
    assert [name for name, state in rows.items() if state != "On"] == ["How much to show", "Play time"]

    settings.press("Silver")
    assert settings.rows()["Silver"] == "Off" and settings.layout()["hidden_facts"] == ["silver"]
    assert [f["id"] for f in settings.card()["facts"]] == ["gow_favors", "alive_count"]
    settings.press("Silver")
    settings.press("Play time")
    assert settings.rows()["Silver"] == "On" and settings.layout()["hidden_facts"] == []

    settings.press("Favors of the Nine Realms", 1)   # up
    assert [f["id"] for f in settings.card()["facts"]] == ["silver", "gow_favors", "play_time", "alive_count"]
    assert list(settings.rows())[9:] == ["Silver", "Favors of the Nine Realms", "Play time", "Alive"]
    settings.press("Silver", 2)   # down
    assert [f["id"] for f in settings.card()["facts"]][:2] == ["gow_favors", "silver"]

    settings.press("Save details")
    assert "Silver" not in settings.rows() and settings.card()["facts"] == []
    settings.press("Save details")
    assert settings.rows()["Silver"] == "On" and len(settings.card()["facts"]) == 4


def test_how_much_one_game_shows_and_its_reset(settings):
    settings.open()
    chosen = lambda: settings.page.locator(".cps-content .cps-row.choices .cps-btn.selected").all_inner_texts()
    assert chosen() == ["Essentials"]
    settings.click("Everything")
    assert chosen() == ["Everything"] and settings.rows()["Play time"] == "On" and len(settings.card()["facts"]) == 4
    settings.press("Alive")
    settings.click("Brief")
    assert chosen() == ["Brief"] and settings.layout()["hidden_facts"] == [], "a new choice starts anew"
    assert [f["id"] for f in settings.card()["facts"]] == ["silver", "gow_favors", "alive_count"]

    settings.press("Objective")
    settings.press("Silver")
    settings.press("Playtime and completion estimates")
    fields = settings.page.locator(".cps-content input")
    fields.nth(0).fill("Runs")
    fields.nth(1).fill("3")
    settings.click("Save")
    assert settings.rows()["Runs"] == "On" and fields.nth(0).input_value() == ""
    settings.click("Use default saved-card fields")
    rows = settings.rows()
    assert chosen() == ["Essentials"] and rows["Objective"] == rows["Silver"] == rows["Playtime and completion estimates"] == "On"
    assert "Runs" in rows, "the field the player wrote must survive a reset"
    assert settings.backend.call("get_card_preferences", [GAME])["game"] == {}


def test_a_line_hidden_for_all_games_can_come_back_for_one(settings):
    settings.open()
    settings.click("All games")
    assert "Silver" not in settings.rows()
    settings.press("Where you left off")
    settings.press("Characters and survival")
    settings.page.locator(".cps-scope .cps-btn").nth(1).click()
    settings.wait()
    rows = settings.rows()
    assert (rows["Where you left off"], rows["Objective"], rows["Alive"]) == ("Off", "Off", "Off")
    assert not (settings.card().get("block") or {}).get("title")

    settings.press("Where you left off")
    rows = settings.rows()
    assert (rows["Where you left off"], rows["Objective"]) == ("On", "Off"), "its neighbour keeps the state it had"
    assert settings.card()["block"]["title"] == "Alfheim" and not settings.card()["block"].get("objective")
    settings.press("Alive")
    assert settings.rows()["Alive"] == "On" and "alive_count" in [f["id"] for f in settings.card()["facts"]]
    assert settings.backend.call("get_card_preferences", [None])["global"]["story"] is False


def test_fields_hidden_by_an_older_version_stay_hidden_until_switched_on(settings):
    settings.backend.call("set_card_preference", [GAME, "hidden_fact_ids", ["silver", "gow_favors"]])
    settings.open()
    rows = settings.rows()
    assert (rows["Silver"], rows["Favors of the Nine Realms"], rows["Alive"]) == ("Off", "Off", "On")
    settings.press("Silver")
    assert settings.rows()["Silver"] == "On"
    assert [f["id"] for f in settings.card()["facts"]] == ["silver", "alive_count"]


def test_settings_for_all_games(settings):
    settings.open()
    settings.click("All games")
    assert list(settings.rows()) == ["How much to show", "Where you left off", "Save details", "Characters and survival", "Achievement count",
                                     "Latest achievement", "Playtime and completion estimates", "Game description"]
    settings.click("Everything")
    assert len(settings.card()["facts"]) == 4
    settings.press("Achievement count")
    assert settings.page.locator(".cps-content .cps-row", has_text="Latest achievement").locator(".cps-btn").get_attribute("aria-disabled") == "true"
    settings.click("Reset this section")
    assert len(settings.card()["facts"]) == 3 and settings.rows()["Achievement count"] == "On"
    assert settings.backend.call("get_card_preferences", [None])["global"]["achievements"] is True


def test_games_that_are_read_already_offer_no_description_file(settings):
    settings.open()
    assert "JSON" not in settings.text() and "Collect save for game request" not in settings.text()
    settings.backend.plugin._read_card_save = lambda *a, **kw: shared._async_val(None)
    settings.page.evaluate("""page => window.__PW_MOUNT__('appRoot', window.__CARD__.PcSettings, { closeModal: () => {}, initialSection: 'card', page })""", 105600)
    settings.wait()
    settings.page.wait_for_function("""() => ['JSON', 'Collect save for game request'].every(text =>
        document.querySelector('.cps-content').textContent.includes(text))""")
    assert "Where you left off" not in settings.rows(), "nothing to switch where no save can be read"


def test_report_is_read_in_pieces_before_it_is_saved(settings, monkeypatch, tmp_path):
    """The whole text can be read with a controller, nothing is written without the second button, and cancelling keeps nothing."""
    import tester_report
    full = {"schema": 1, "language": "en", "log_tail": "\n".join(f"line {n}" for n in range(60)), "games": [], "last": "END OF REPORT"}
    monkeypatch.setattr(tester_report, "collect", lambda *a: full)
    saved = []

    def save(payload):   # never the real Desktop
        saved.append(json.loads(payload))
        path = tmp_path / "Desktop" / "continue-report.zip"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"zip")
        return path
    monkeypatch.setattr(tester_report, "save", save)

    settings.open("start")
    settings.click("Collect a developer report")
    shown = settings.text()
    assert "Review the report" in shown and "END OF REPORT" in shown and "line 59" in shown
    pieces = settings.page.locator(".cps-content .gh-review")
    assert "".join(pieces.all_text_contents()) == tester_report.encode(full)
    assert saved == []
    settings.click("Cancel")
    assert settings.page.locator(".cps-content .gh-review").count() == 0 and saved == []

    settings.click("Collect a developer report")
    settings.click("Save ZIP")
    assert saved == [full]
    assert "Saved: Desktop/continue-report.zip" in settings.text()


@pytest.mark.parametrize('language', LANGUAGES)
def test_failed_report_says_so(settings, monkeypatch, language):
    import tester_report

    def broken(*a):
        raise OSError("no log")
    monkeypatch.setattr(tester_report, "collect", broken)
    settings.open("start", language)
    settings.click(settings.page.evaluate("__CARD__.t('report_collect')"))
    assert settings.page.locator(".cps-content .gh-review").count() == 0
    assert settings.page.locator('.cps-status.error').inner_text() == settings.page.evaluate("__CARD__.psText('error')")
    assert 'OSError' not in settings.text()


@pytest.mark.parametrize('language', LANGUAGES)
def test_choices_and_section_expose_selected_state(settings, language):
    settings.open('backgrounds', language)
    nav = settings.page.locator('.cps-nav [aria-current="page"]')
    assert nav.count() == 1
    assert nav.get_attribute('aria-pressed') == 'true'
    for index in (0, 1):
        choices = settings.page.locator('.cps-row.choices .cps-choices').nth(index)
        assert choices.locator('[aria-pressed="true"]').count() == 1
        first = choices.locator('.cps-btn').first
        first.click()
        settings.settled()
        assert first.get_attribute('aria-pressed') == 'true'
        assert choices.locator('[aria-pressed="true"]').count() == 1
