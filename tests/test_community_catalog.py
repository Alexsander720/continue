"""The optional list of games described by other players: download, storage, order of sources, switch and texts.

Everything runs against a server on this machine; the real address is only checked as a constant.
"""
import asyncio
import http.server
import importlib
import json
import logging
import subprocess
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "plugin/py_modules"), str(ROOT / "plugin")]
import community_catalog as catalog   # noqa: E402
import community_readers as readers   # noqa: E402
from ddsaves import _common   # noqa: E402

GAME = 4242420   # no built-in reader has this id
WEEK, HOUR = 7 * 86400, 3600


def definition(level_path="player.level", **changes):
    return {"version": 1, "name": "Indie Quest", "author": "someone", "format": "json", "root": "documents",
            "path": "Indie/save.json", "facts": [{"id": "level", "label": "Level", "path": level_path}], **changes}


def document(readers_=None, **changes):
    return json.dumps({"version": 1, "updated": "2026-12-23",
                       "readers": {str(GAME): definition()} if readers_ is None else readers_, **changes}).encode()


@pytest.fixture
def data(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "Documents/Indie").mkdir(parents=True)
    (home / "Documents/Indie/save.json").write_text('{"player": {"level": 7, "coins": 30}}', encoding="utf-8")
    monkeypatch.setattr(_common, "deck_home", lambda: home)
    monkeypatch.setattr(_common, "steam_libraries", lambda: [])
    monkeypatch.setattr(_common, "steam_roots", lambda: [])
    monkeypatch.setattr(_common, "documents_dirs", lambda: [])
    catalog.clear(tmp_path / "data")
    return tmp_path / "data"


def fill(data, body=None, now=1_000_000.0, etag='"one"'):
    return catalog.refresh(data, now=now, download=lambda tag: (document() if body is None else body, etag))


def value(data, appid=GAME):
    card = readers.read(appid, data)
    return card and card["facts"][0]["value"]


# ───── the download itself ─────
class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append((self.path, dict(self.headers)))
        self.server.answer(self)

    def log_message(self, *args):
        pass


@pytest.fixture
def site(monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    server.seen = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(catalog, "URL", f"http://127.0.0.1:{server.server_port}/catalog-v1.json")
    for name in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(catalog.urllib.request, "getproxies", lambda: {})
    yield server
    server.shutdown()
    server.server_close()


def reply(code=200, body=b"", **headers):
    def answer(request):
        request.send_response(code)
        for key, text in {"Content-Length": str(len(body)), **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
            request.send_header(key, text)
        request.end_headers()
        request.wfile.write(body)
    return answer


def test_address_is_this_projects_own_file():
    assert catalog.URL == "https://raw.githubusercontent.com/Alexsander720/continue/main/community_readers/catalog-v1.json"


def test_download_sends_nothing_about_the_player(data, site):
    site.answer = reply(body=document(), ETag='"one"')
    state = catalog.refresh(data)
    assert (state["games"], state["updated"], state["error"]) == (1, "2026-12-23", None) and state["checked"]
    path, headers = site.seen[0]
    assert path == "/catalog-v1.json"   # no query, no game
    assert {k.lower() for k in headers} <= {"host", "user-agent", "accept", "accept-encoding", "connection"}
    assert headers["User-Agent"] == "Continue"
    assert value(data) == "7"


def test_unchanged_list_costs_an_empty_answer(data, site):
    site.answer = reply(body=document(), ETag='"one"')
    catalog.refresh(data, now=1000.0)
    site.answer = reply(304)
    state = catalog.refresh(data, now=2000.0)
    assert site.seen[1][1]["If-None-Match"] == '"one"'
    assert (state["games"], state["checked"], state["error"]) == (1, 2000.0, None)


@pytest.mark.parametrize("answer, error", [
    (reply(404), "missing"), (reply(500), "network"),
    (reply(302, Location="https://example.com/other.json"), "network"),
    (reply(body=b"<html>sign in to this Wi-Fi</html>"), "damaged"),
    (reply(body=document()[:-9]), "damaged"),
])
def test_failed_download_keeps_the_saved_list(data, site, answer, error):
    fill(data)
    site.answer = answer
    state = catalog.refresh(data, now=2_000_000.0)
    assert (state["games"], state["error"], state["checked"]) == (1, error, 1_000_000.0)
    assert value(data) == "7" and len(site.seen) == 1   # a redirect is not followed


def test_no_connection_and_first_failure_leave_nothing_behind_but_the_reason(data, monkeypatch):
    monkeypatch.setattr(catalog, "URL", "http://127.0.0.1:9/catalog-v1.json")   # nobody listens there
    monkeypatch.setattr(catalog.urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(catalog, "TIMEOUT", 1)
    state = catalog.refresh(data)
    assert (state["games"], state["error"], state["checked"]) == (0, "network", None)
    assert value(data) is None


def test_endless_and_oversized_answers_stop(data, site, monkeypatch):
    monkeypatch.setattr(catalog, "MAX_BYTES", 1000)
    site.answer = reply(body=b"x" * 5000)
    assert catalog.refresh(data)["error"] == "damaged"
    monkeypatch.setattr(catalog, "MAX_BYTES", 10 ** 6)
    monkeypatch.setattr(catalog, "DEADLINE", 0)

    def drip(request):
        request.send_response(200)
        request.end_headers()
        try:
            for _ in range(200):
                request.wfile.write(b" ")
                request.wfile.flush()
        except OSError:
            pass
    site.answer = drip
    assert catalog.refresh(data)["error"] == "network"


# ───── what is accepted ─────
def test_bad_entries_are_left_out_one_by_one(data):
    body = document({
        str(GAME): definition(), "4242421": definition(author=""), "4242422": definition(root="/etc"),
        "4242423": definition(path="../../secret.json"), "4242424": {**definition(), "run": "calc"}, "01": definition(),
        "4242425": "text", "4242426": None, "4242427": {k: v for k, v in definition().items() if k != "name"},
        "4242428": definition(facts=[{"id": f"f{n}", "label": "x" * 500, "path": "a", "map": {str(k): "y" * 500 for k in range(20)}}
                                     for n in range(32)]),
    })
    assert fill(data, body)["games"] == 1
    assert catalog.entry(GAME, data)["name"] == "Indie Quest" and catalog.entry(4242424, data) is None


@pytest.mark.parametrize("body", [
    b"", b"[]", b"null", b"{}", document(version=2), document(version=True), document(readers_=[]), b"\xff\xfe\x00",
    document({"1": {"broken": True}}),
])
def test_a_file_that_is_not_the_list_is_refused(body):
    with pytest.raises(ValueError):
        catalog.accept(body)


def test_a_hundred_thousand_brackets_are_only_a_damaged_file(data):
    assert fill(data, b"[" * 100_000)["error"] == "damaged"


def test_empty_list_and_odd_date_are_fine():
    assert catalog.accept(document({}, updated="soon")) == ({}, "")
    assert catalog.accept(b"\xef\xbb\xbf" + document())[1] == "2026-12-23"


@pytest.mark.parametrize("raw", [b"", b"not json", b"[]", b'{"version": 1, "readers": []}', b'{"version": 9, "readers": {}}',
                                 b'{"version": 1, "readers": {"4242420": 5, "x": {"name": "X"}}}'])
def test_spoiled_storage_reads_as_no_list(data, raw):
    data.mkdir(parents=True, exist_ok=True)
    (data / catalog.FILE).write_bytes(raw)
    assert catalog.entry(GAME, data) is None and value(data) is None
    assert catalog.due(data) and catalog.status(data)["error"] is None
    assert fill(data)["games"] == 1   # and the next download repairs it


# ───── when to look again ─────
def test_checked_once_a_week_and_retried_less_and_less_often(data):
    assert catalog.due(data)
    fill(data, now=1000.0)
    assert not catalog.due(data, now=1000.0 + WEEK - 1) and catalog.due(data, now=1000.0 + WEEK)

    def broken(tag):
        raise OSError("no network")
    now = 1000.0 + WEEK
    for pause in (HOUR, 6 * HOUR, 24 * HOUR, 24 * HOUR):
        catalog.refresh(data, now=now, download=broken)
        assert not catalog.due(data, now=now + pause - 1) and catalog.due(data, now=now + pause)
        now += pause
    fill(data, now=now)
    assert catalog.status(data)["error"] is None and not catalog.due(data, now=now + HOUR)


def test_a_clock_that_ran_ahead_does_not_stop_the_checks(data):
    fill(data, now=9_000_000.0)
    assert catalog.due(data, now=1000.0)
    catalog.refresh(data, now=9_000_000.0, download=lambda tag: (b"x", ""))
    assert catalog.due(data, now=1000.0)


# ───── the switch ─────
def test_switched_off_during_a_download(data):
    def slow(tag):
        catalog.clear(data)
        return document(), ""
    assert catalog.refresh(data, download=slow)["games"] == 0
    assert not (data / catalog.FILE).exists()
    asked = catalog.turn()   # seen on, switched off before the worker thread got to it
    catalog.clear(data)
    catalog.refresh(data, asked, download=lambda tag: (document(), ""))
    assert not (data / catalog.FILE).exists() and value(data) is None


def test_file_that_cannot_be_deleted_is_emptied(data, monkeypatch):
    fill(data)

    def locked(self, *args, **kwargs):
        raise PermissionError("in use")
    monkeypatch.setattr(type(data), "unlink", locked)
    catalog.clear(data)
    assert catalog.status(data)["games"] == 0 and value(data) is None


def test_no_room_for_the_list_is_reported(data, monkeypatch):
    def full(*args):
        raise OSError("disk full")
    monkeypatch.setattr(catalog, "_save", full)
    assert fill(data)["error"] == "storage"


# ───── order of sources ─────
def test_own_file_wins_and_a_broken_one_is_not_papered_over(data):
    fill(data)
    assert readers.about(GAME, data) == {"source": "list", "author": "someone"} and readers.has_reader(GAME, data)
    own = data / "community_readers" / f"{GAME}.json"
    own.parent.mkdir(parents=True)
    own.write_text(json.dumps({k: v for k, v in definition("player.coins").items() if k not in ("name", "author")}), encoding="utf-8")
    assert value(data) == "30" and readers.about(GAME, data) == {"source": "file", "author": None}
    own.write_text("{", encoding="utf-8")
    assert value(data) is None and not readers.has_reader(GAME, data)
    own.unlink()
    assert value(data) == "7"


def test_built_in_reader_always_wins(data):
    import deck_saves
    built_in = next(iter(deck_saves.READERS))
    fill(data, document({str(built_in): definition(), str(GAME): definition()}))
    before = catalog.entry
    asked = []
    try:
        catalog.entry = lambda appid, where: asked.append(appid) or before(appid, where)
        deck_saves.read(built_in, data)
        assert asked == []
        assert deck_saves.read(GAME, data)["facts"][0]["value"] == "7" and asked == [str(GAME)]
    finally:
        catalog.entry = before


@pytest.mark.parametrize("title, found", [("Indie Quest", GAME), ("INDIE QUEST™ (Epic)", GAME), ("Indie Quest [GOG]", GAME),
                                          ("Indie Quest 2", None), ("Quest", None), ("", None), (None, None)])
def test_non_steam_copy_is_found_by_its_exact_title(data, title, found):
    fill(data)
    assert catalog.match(title, data) == found


# ───── the plugin around it ─────
@pytest.fixture
def plugin(data, monkeypatch):
    fake = types.ModuleType("decky")
    fake.logger, fake.DECKY_PLUGIN_RUNTIME_DIR = logging.getLogger("catalogue"), str(data)
    monkeypatch.setitem(sys.modules, "decky", fake)
    hltb = types.ModuleType("hltb")
    hltb.HLTB = lambda *_: types.SimpleNamespace(cached=lambda _: None)
    monkeypatch.setitem(sys.modules, "hltb", hltb)
    monkeypatch.delitem(sys.modules, "main", raising=False)
    main = importlib.import_module("main")
    monkeypatch.setattr(main, "DATA", str(data))
    data.mkdir(parents=True, exist_ok=True)
    (data / "settings.json").write_text('{"universal_steam_facts": false}', encoding="utf-8")
    return main.Plugin()


def test_off_by_default_and_the_switch_does_all_of_it(plugin, data, site):
    async def scenario():
        site.answer = reply(body=document(), ETag='"one"')
        assert (await plugin.get_settings())["community_catalog"] is False
        assert (await plugin.refresh_community_catalog())["enabled"] is False and not site.seen   # off: no request at all
        assert (await plugin.get_card(GAME))["progress_state"] == "unsupported"
        for wrong in ("yes", 1, None):
            assert (await plugin.set_setting("community_catalog", wrong))["community_catalog"] is False

        assert (await plugin.set_setting("community_catalog", True))["community_catalog"] is True
        state = await plugin.refresh_community_catalog()
        assert (state["enabled"], state["games"], len(site.seen)) == (True, 1, 1)
        card = await plugin.get_card(GAME)
        assert card["progress_state"] == "ready" and card["facts"][0]["value"] == "7"
        assert (await plugin.get_community_catalog(GAME))["reader"] == {"source": "list", "author": "someone"}
        assert (await plugin.get_community_catalog(1145360))["reader"] is None   # built in

        await plugin.set_setting("community_catalog", False)
        assert not (data / catalog.FILE).exists()
        assert (await plugin.get_card(GAME))["progress_state"] == "unsupported"
    asyncio.run(scenario())


def test_opening_a_card_checks_the_list_in_the_background_only_when_it_is_time(plugin, data, monkeypatch):
    release, calls = threading.Event(), []

    def download(tag):
        calls.append(tag)
        release.wait(10)
        return document(), '"one"'
    monkeypatch.setattr(catalog, "_download", download)

    async def scenario():
        await plugin.get_card(GAME)
        assert calls == []   # the switch is off
        await plugin.set_setting("community_catalog", True)
        await asyncio.wait_for(plugin.get_card(GAME), 5)   # does not wait for the network
        await asyncio.wait_for(plugin.get_card(GAME), 5)
        release.set()
        await plugin._catalog_job[1]
        assert len(calls) == 1 and (await plugin.get_card(GAME))["progress_state"] == "ready"
        assert len(calls) == 1
    asyncio.run(scenario())


def test_a_list_left_from_before_is_removed_at_start_when_the_switch_is_off(plugin, data):
    fill(data)
    asyncio.run(plugin._main())
    assert not (data / catalog.FILE).exists()
    asyncio.run(plugin.set_setting("community_catalog", True))
    fill(data)
    asyncio.run(plugin._main())
    assert (data / catalog.FILE).exists()


def test_unreadable_settings_do_not_delete_the_list(plugin, data):
    asyncio.run(plugin.set_setting("community_catalog", True))
    fill(data)
    (data / "settings.json").write_text("{", encoding="utf-8")
    asyncio.run(plugin._main())
    assert (data / catalog.FILE).exists()


def test_non_steam_copy_shows_the_card_and_the_author(plugin, data, monkeypatch):
    import non_steam_resolver
    copy = 0x80000001
    monkeypatch.setattr(non_steam_resolver, "list_shortcuts", lambda **_: [
        {"appid": copy, "computed_appid": copy, "appname": "Indie Quest (GOG)", "exe": "", "launch_options": "", "tags": []}])

    async def scenario():
        await plugin.set_setting("community_catalog", True)
        fill(data, now=__import__("time").time())
        card = await plugin.get_card(copy, "Indie Quest (GOG)")
        assert card["facts"][0]["value"] == "7"
        assert (await plugin.get_community_catalog(copy))["reader"]["author"] == "someone"
    asyncio.run(scenario())


# ───── what a definition can say since 0.3.0 ─────
def extract(data, field, content, fmt="json"):
    home = _common.deck_home()
    (home / "Documents/Indie/save.json").write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    own = data / "community_readers" / f"{GAME}.json"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text(json.dumps(definition(format=fmt, facts=[{"id": "x", "label": "X", **field}])), encoding="utf-8")
    return value(data)


SIDE = {"Side.Done./Game/A##1": "true", "Side.Done./Game/B##1": "false", "Side.Open./Game/A##1": "true", "Total.Jumps": "81"}
LEVELS = {"levels": [{"id": 1, "state": {"done": True}}, {"id": 2, "state": {"done": False}}, {"id": 3, "state": {"done": True}}, 5]}


@pytest.mark.parametrize("field, content, shown", [
    ({"path": "Total.Jumps"}, SIDE, "81"),                                             # a key with a dot of its own
    ({"path": "a.b.c"}, {"a": {"b": {"c": 1}}, "a.b.c": 2}, "1"),                      # the plain reading comes first
    ({"path": "a.b.c"}, {"a": {"b": {}}, "a.b": {"c": 2}}, "2"),
    ({"path": "a.b.1"}, {"a.b": [7, 8]}, "8"),
    ({"path": "a.b"}, {"a": 5}, None),
    ({"path": "$", "count": {"key_prefix": "Side.Done.", "is": "true"}}, SIDE, "1"),
    ({"path": "$", "count": {"key_prefix": "Side."}}, SIDE, "3"),
    ({"path": "levels", "count": True}, LEVELS, "4"),
    ({"path": "levels", "count": {"field": "state.done", "is": True}, "suffix": " / 3"}, LEVELS, "2 / 3"),
    ({"path": "levels", "count": {"field": "id", "is": 3.0}}, LEVELS, "1"),
    ({"path": "levels", "count": {"key_prefix": "x"}}, LEVELS, "0"),                   # a list has no keys
    ({"path": "levels.0.id", "count": True}, LEVELS, None),                            # a number is not a collection
    ({"path": "levels.-2.id"}, LEVELS, "3"),                                           # from the end of a list
    ({"path": "levels.-9.id"}, LEVELS, None),
    ({"path": "levels.0.state.done", "map": {"true": "Yes", "false": "No"}}, LEVELS, "Yes"),
    ({"path": "levels.1.state.done", "map": {"True": "Yes", "False": "No"}}, LEVELS, "No"),
    ({"path": "a", "suffix": " m"}, {"a": 1234567}, "1,234,567 m"),                    # written as the language does
    ({"path": "a"}, {"a": "31225"}, "31,225"),
    ({"path": "a"}, {"a": 2077}, "2077"),                                              # may be a year
    ({"path": "a", "map": {"31225": "Den"}}, {"a": 31225}, "Den"),
    ({"path": "a"}, {"a": "007007"}, "007007"),
])
def test_dotted_keys_counts_and_booleans(data, field, content, shown):
    assert extract(data, field, content) == shown


@pytest.mark.parametrize("field, fmt", [
    ({"path": "$"}, "json"), ({"path": "$.a", "count": True}, "json"), ({"path": "a", "count": False}, "json"),
    ({"path": "a", "count": {}}, "json"), ({"path": "a", "count": {"where": 1}}, "json"), ({"path": "a", "count": {"field": "b"}}, "json"),
    ({"path": "a", "count": {"is": None}}, "json"), ({"path": "a", "count": {"field": "b..c", "is": 1}}, "json"),
    ({"path": "a", "count": {"key_prefix": ""}}, "json"), ({"path": "a.b", "count": True}, "ini"), ({"path": "a/b", "count": True}, "xml"),
    ({"pattern": "(a)", "count": True}, "regex"),
])
def test_count_rules_that_are_refused(field, fmt):
    with pytest.raises(ValueError):
        readers._schema(definition(format=fmt, facts=[{"id": "x", "label": "X", **field}]))


@pytest.mark.parametrize("key, bad", [("name", ""), ("name", "x" * 121), ("author", "a\nb"), ("author", 5), ("author", "x" * 61), ("name", "  ")])
def test_name_and_author_are_short_plain_text(key, bad):
    with pytest.raises(ValueError):
        readers._schema(definition(**{key: bad}))


def test_a_line_can_wait_for_the_player(data):
    import card_layout
    facts = [{"id": key, "label": key, "path": key, **({"extra": True} if key in "cd" else {})} for key in "abcd"]
    (_common.deck_home() / "Documents/Indie/save.json").write_text('{"a": 1, "b": 2, "c": 3, "d": 4}', encoding="utf-8")
    (data / "community_readers").mkdir(parents=True, exist_ok=True)
    (data / "community_readers/777777.json").write_text(json.dumps(definition(facts=facts)), encoding="utf-8")
    shown = card_layout.apply_card_layout({"facts": readers.read(777777, str(data))["facts"]}, 777777, data)
    assert [fact["id"] for fact in shown["facts"]] == ["a", "b"] and len(shown["available_facts"]) == 4
    with pytest.raises(ValueError):
        readers._schema(definition(facts=[{"id": "x", "label": "X", "path": "a", "extra": 1}]))


def test_place_cannot_be_a_count():
    with pytest.raises(ValueError):
        readers._schema(definition(place={"path": "a", "count": True}))


# ───── the list in this repository ─────
def test_the_list_in_the_repository_is_built_from_its_definitions():
    done = subprocess.run([sys.executable, "-I", str(ROOT / "tools/build_community_catalog.py"), "--check"],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stdout + done.stderr


SHIPPED = {
    2001120: ({"LastSaveChapter": "x", "SideContent.Unlock.A": "true", "SideContent.Complete.A": "true", "Bench.0": "true", "Bench.4": "true",
               "ProfileCounter.TotalJumps": "8121", "ProfileCounter.TrickPointsZoe": "31225"},
              None, {"side_stories": "1 / 12", "benches": "2 / 6", "jumps": "8121", "tricks_zoe": "31,225"}),
    2101390: ({"RecentPlayedScene": "S002", "StageDatas": [{"id": "S001", "isComplete": True}, {"id": "S002", "isComplete": False}]},
              "The Sus Fox", {"levels": "1 / 27"}),
    2582320: ({"CurrentCompletedIds": [{"Progress": "EProgressionState::Finished", "ChapterId": {"PrimaryAssetName": "CH_Kiss"}},
                                       {"Progress": "EProgressionState::Started", "ChapterId": {"PrimaryAssetName": "CH_TheRun"}}]},
              "The Run", {"chapters": "1 / 34"}),
}


@pytest.mark.parametrize("appid", sorted(int(path.stem) for path in (ROOT / "community_readers").glob("[0-9]*.json")))
def test_every_shared_description_reads_a_save_of_its_game(appid, monkeypatch):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    spec = json.loads((ROOT / f"community_readers/{appid}.json").read_text(encoding="utf-8"))
    readers._schema(spec)
    if appid not in SHIPPED:
        pytest.skip("a small example of its save would be welcome in SHIPPED")
    content, place, facts = SHIPPED[appid]
    card = readers._card({**spec, "format": "json"}, json.dumps(content).encode(), "save", None)
    assert (card.get("place"), {fact["id"]: fact["value"] for fact in card["facts"]}) == (place, facts)


def test_settings_controls_run():
    done = subprocess.run(["node", str(ROOT / "tests/deck/community_catalog.cjs"), str(ROOT)],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stdout + done.stderr
