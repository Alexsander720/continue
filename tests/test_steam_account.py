"""Two people on one Deck or PC: a card never shows the other one's hours, achievements, pictures or save.

Synthetic files only. unittest, so that it also runs on a plain Linux system together with the sandbox tests."""
from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))
sys.modules.setdefault("decky", types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR=tempfile.gettempdir(), logger=None))

import community_readers  # noqa: E402
import deck_saves  # noqa: E402
import reader_sandbox  # noqa: E402
import session_delta  # noqa: E402
import steam_account  # noqa: E402
import steam_local_facts  # noqa: E402
from ddsaves import (_common, god_of_war_ragnarok, horizon_forbidden_west, life_is_strange_2,  # noqa: E402
                     the_last_of_us_part_ii, uncharted_lot)

FIRST = 0x0110000100000000
ANN, BOB = 100001, 200002
GAME = 391540


def login(account, name="player", **fields):
    rows = "".join(f'\t\t"{key}"\t\t"{value}"\n' for key, value in {"PersonaName": name, **fields}.items())
    return f'\t"{FIRST + account}"\n\t{{\n{rows}\t}}\n'


def bvdf(node):
    out = b""
    for key, value in node.items():
        name = key.encode() + b"\x00"
        if isinstance(value, dict):
            out += b"\x00" + name + bvdf(value)
        elif isinstance(value, int):
            out += b"\x02" + name + struct.pack("<I", value)
        else:
            out += b"\x01" + name + value.encode() + b"\x00"
    return out + b"\x08"


def test_stats_without_login_never_wildcard_shared_accounts(tmp_path, monkeypatch):
    stats = tmp_path / 'appcache/stats'
    stats.mkdir(parents=True)
    userdata = tmp_path / 'userdata'
    for account in (101, 202):
        (userdata / str(account)).mkdir(parents=True)
    (stats / 'UserGameStatsSchema_42.bin').write_bytes(bvdf({'42': {'stats': {'1': {'bits': {
        '0': {'display': {'name': {'english': 'PRIVATE OTHER PLAYER'}}}}}}}}))
    (stats / 'UserGameStats_202_42.bin').write_bytes(bvdf({'cache': {'1': {
        'data': 1, 'AchievementTimes': {'0': 1234}}}}))
    monkeypatch.setattr(steam_account, '_running_account', lambda: 0)
    monkeypatch.setattr(steam_local_facts, '_steam_userdata_dirs', lambda: [userdata])
    assert steam_account.signed_in(tmp_path) is None
    assert list(steam_account.uid_dirs(userdata)) == []
    facts = steam_local_facts.get_facts(42)
    assert 'achievements_unlocked' not in facts
    assert 'PRIVATE OTHER PLAYER' not in json.dumps(facts)
    # The sole local account is allowed; a stale stats cache for another account is not.
    (userdata / '101').rmdir()
    assert steam_local_facts.get_facts(42)['achievements_unlocked'] == 1
    (userdata / '202').rename(userdata / '101')
    assert 'achievements_unlocked' not in steam_local_facts.get_facts(42)


class Device(unittest.TestCase):
    """One Steam installation that both have used; `sign_in` says who sits in front of it."""

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.top = Path(holder.name).resolve()
        self.home = self.top / "home"
        self.steam = self.home / ".local/share/Steam"
        for folder in ("steamapps", "config", "userdata", "appcache/stats"):
            (self.steam / folder).mkdir(parents=True)
        self.prefix = self.steam / "steamapps/compatdata"
        env = {k: v for k, v in os.environ.items()
               if k not in ("CONTINUE_STEAM_USERDATA_DIR", "ProgramFiles(x86)", "ProgramFiles", "ProgramW6432",
                            "USERPROFILE", "LOCALAPPDATA", "APPDATA", "OneDrive", "OneDriveConsumer",
                            "XDG_CONFIG_HOME", "XDG_DATA_HOME")}
        env.update(CONTINUE_HOME=str(self.home), HOME=str(self.home), USERPROFILE=str(self.home))
        for patch in (mock.patch.dict(os.environ, env, clear=True),
                      mock.patch.object(steam_account, "_running_account", lambda: 0),
                      mock.patch.object(_common, "steam_roots", lambda: [self.steam]),
                      mock.patch.object(_common, "steam_libraries", lambda: [self.steam]),
                      mock.patch.object(_common, "documents_dirs", lambda: []),
                      mock.patch.object(steam_local_facts, "_steam_userdata_dirs", lambda: [self.steam / "userdata"])):
            patch.start()
            self.addCleanup(patch.stop)
        self.sign_in(ANN)

    def logins(self, text):
        (self.steam / "config/loginusers.vdf").write_text('"users"\n{\n' + text + "}\n", encoding="utf-8")

    def sign_in(self, account):
        self.logins("".join(login(who, Timestamp=2000 if who == account else 1000) for who in (ANN, BOB)))

    def write(self, path, data=b"x", age=0):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (1_790_000_000 - age, 1_790_000_000 - age))
        return path


class SignedInTests(Device):
    def test_the_old_mark_and_the_new_list_without_it(self):
        self.logins(login(ANN, MostRecent=0, Timestamp=9000) + login(BOB, MostRecent=1, Timestamp=10))
        self.assertEqual(steam_account.signed_in(self.steam), BOB)
        self.logins(login(ANN, AutoLogin=1, timestamp=1000) + login(BOB, AutoLogin=0, timestamp=2000))
        self.assertEqual(steam_account.signed_in(self.steam), BOB, "the latest sign-in, whoever Steam starts with")
        self.logins(login(ANN, AutoLogin=0) + login(BOB, AutoLogin=1))
        self.assertEqual(steam_account.signed_in(self.steam), BOB)

    def test_names_cannot_break_the_list(self):
        for name in ('{ "', '\\" "timestamp" "9999" }', "}}}}", ""):
            self.logins(login(ANN, name.replace('"', '\\"') if not name.startswith("\\") else name, timestamp=1000)
                        + login(BOB, timestamp=2000))
            self.assertEqual(steam_account.signed_in(self.steam), BOB, name)

    def test_the_running_client_decides_when_the_account_belongs_here(self):
        with mock.patch.object(steam_account, "_running_account", lambda: BOB):
            self.assertEqual(steam_account.signed_in(self.steam), BOB)
        with mock.patch.object(steam_account, "_running_account", lambda: 777):
            self.assertEqual(steam_account.signed_in(self.steam), ANN, "an account of another Steam folder")

    def test_unknown_identity_fails_closed_for_multiple_accounts(self):
        (self.steam / "config/loginusers.vdf").unlink()
        for account in (ANN, BOB):
            (self.steam / "userdata" / str(account)).mkdir()
        self.assertIsNone(steam_account.signed_in(self.steam))
        self.assertEqual(steam_account.others([self.steam]), {str(a) for a in (ANN, BOB, FIRST + ANN, FIRST + BOB)})
        self.assertEqual(steam_account.tag([self.steam]), "identity_unknown")
        self.assertEqual(list(steam_local_facts._uid_dirs(self.steam / "userdata")), [])
        self.assertEqual(_common.steam_userdata(GAME, "remote"), [])
        self.assertEqual(community_readers._roots(str(GAME), "remote"), [])
        self.assertEqual(session_delta.observe_and_recap(self.top, GAME, place="A", player=steam_account.tag([self.steam])), "")
        self.assertFalse((self.top / "last_seen_cards.json").exists())
        for broken in (b"", b'"users"', b'"users" { "x" { "timestamp" "1" } }', b"\xff\x00{{{", b'"users" { "1" { "a'):
            (self.steam / "config/loginusers.vdf").write_bytes(broken)
            self.assertIsNone(steam_account.signed_in(self.steam), broken)

    def test_single_account_without_identity_still_works(self):
        (self.steam / "config/loginusers.vdf").unlink()
        folder = self.steam / f"userdata/{ANN}"
        folder.mkdir()
        self.assertEqual(list(steam_local_facts._uid_dirs(folder.parent)), [folder])
        self.assertEqual(steam_account.tag([self.steam]), "")

    def test_shortcuts_are_filtered_before_dedup_and_prefix_lookup(self):
        import non_steam_resolver
        import shortcut_places
        aid = 3000000001
        for who in (ANN, BOB):
            prefix = self.top / f"prefix_{who}"
            (prefix / "drive_c/users/steamuser").mkdir(parents=True)
            entries = {"0": {"appid": aid, "AppName": "Fixture", "Exe": "fixture.exe",
                             "LaunchOptions": f'WINEPREFIX="{prefix}"'}}
            if who == ANN:
                entries["1"] = {"appid": aid + 1, "AppName": "Other only", "Exe": "other.exe"}
            self.write(self.steam / f"userdata/{who}/config/shortcuts.vdf", bvdf({"shortcuts": entries}))
        self.sign_in(BOB)
        entries = non_steam_resolver.list_shortcuts([self.steam / "userdata"])
        self.assertEqual([e["appid"] for e in entries], [aid])
        self.assertIn(f"prefix_{BOB}", entries[0]["launch_options"])
        places = shortcut_places.find(aid, [self.steam / "userdata"])
        self.assertEqual(places["users"], [str(self.top / f"prefix_{BOB}/drive_c/users/steamuser")])

    def test_explicit_empty_shortcut_prefix_keeps_its_isolation_context(self):
        import non_steam_resolver
        import shortcut_places
        aid = 3000000001
        own = self.top / "empty_prefix"
        own.mkdir()
        (self.steam / f"steamapps/compatdata/{aid}/pfx/drive_c/users/steamuser").mkdir(parents=True)
        entry = {"appid": aid, "computed_appid": aid, "exe": "fixture.exe",
                 "launch_options": f'WINEPREFIX="{own}"'}
        with mock.patch.object(non_steam_resolver, "list_shortcuts", return_value=[entry]):
            self.assertEqual(shortcut_places.find(aid), {"users": [], "folders": []})

    def test_the_others_are_known_from_the_list_and_from_their_folders(self):
        for name in ("0", "300003", "anonymous", str(ANN)):
            (self.steam / "userdata" / name).mkdir()
        expected = {str(BOB), str(FIRST + BOB), "300003", str(FIRST + 300003)}
        self.assertEqual(steam_account.others([self.steam]), expected)
        self.assertEqual(steam_account.others([]), frozenset())

    def test_what_is_remembered_has_a_name_per_player_that_is_not_the_account(self):
        ann = steam_account.tag([self.steam])
        self.sign_in(BOB)
        bob = steam_account.tag([self.steam])
        self.assertNotEqual(ann, bob)
        for tag, account in ((ann, ANN), (bob, BOB)):
            self.assertRegex(tag, r"\A[0-9a-f]{12}\Z")
            self.assertNotIn(str(account), tag)
        self.logins(login(ANN, timestamp=5))
        self.assertEqual(steam_account.tag([self.steam]), "", "one player needs no name")


class CardFactsTests(Device):
    def setUp(self):
        super().setUp()
        for account, minutes, age in ((ANN, 60, 500), (BOB, 6000, 0)):
            folder = self.steam / "userdata" / str(account)
            self.write(folder / "config/localconfig.vdf", (
                '"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" { "%d" { "LastPlayed" "%d" "Playtime" "%d" } } } } } }'
                % (GAME, 1_790_000_000 - age, minutes)).encode())
            self.write(folder / f"760/remote/{GAME}/screenshots/2026_1.png", b"\x89PNG\r\n\x1a\n" + str(account).encode(), age)
            self.write(folder / f"gamerecordings/timelines/timeline_{GAME}_20260101_120000.json", json.dumps(
                {"daterecorded": str(1_790_000_000 - age), "entries": [{"title": f"marker {account}", "time": "1"}]}).encode())
            self.write(folder / f"gamerecordings/clips/clip_{GAME}_20260101_120000/thumbnail.jpg", b"\xff\xd8\xff", age)
            self.write(folder / f"config/controller_configs/apps/{GAME}/controller.vdf", b"{}", age)
        stats = self.steam / "appcache/stats"
        bits = {str(n): {"name": f"A{n}", "display": {"name": {"english": f"Achievement {n}"}, "hidden": "0"}} for n in range(5)}
        self.write(stats / f"UserGameStatsSchema_{GAME}.bin", bvdf({str(GAME): {"stats": {"1": {"type": "4", "bits": bits}}}}))
        for account, mask in ((ANN, 0b1), (BOB, 0b1111)):
            self.write(stats / f"UserGameStats_{account}_{GAME}.bin", bvdf({"cache": {"1": {
                "data": mask, "AchievementTimes": {str(n): 1_700_000_000 + n for n in range(5) if mask >> n & 1}}}}))

    def test_each_player_sees_their_own(self):
        facts = steam_local_facts.get_facts(GAME, language="en")
        self.assertEqual((facts["playtime_minutes"], facts["last_played_ts"]), (60, 1_790_000_000 - 500))
        self.assertEqual((facts["achievements_unlocked"], facts["last_achievement_name"]), (1, "Achievement 0"))
        self.assertIn(str(ANN), facts["screenshot_path"])
        self.assertEqual((facts["recording_clips_count"], facts["last_recording_marker"]), (1, f"marker {ANN}"))
        preview = steam_local_facts.read_latest_screenshot_preview(GAME)
        self.assertEqual(preview["mtime"], 1_790_000_000 - 500)
        self.sign_in(BOB)
        facts = steam_local_facts.get_facts(GAME, language="en")
        self.assertEqual((facts["playtime_minutes"], facts["achievements_unlocked"]), (6000, 4))
        self.assertIn(str(BOB), facts["screenshot_path"])
        self.assertEqual((facts["recording_clips_count"], facts["last_recording_marker"]), (1, f"marker {BOB}"))
        self.assertEqual(steam_local_facts.read_latest_screenshot_preview(GAME)["mtime"], 1_790_000_000)

    def test_a_newcomer_has_nothing_yet(self):
        self.logins(login(ANN, timestamp=1) + login(BOB, timestamp=2) + login(300003, "new", timestamp=3))
        self.assertEqual(steam_local_facts.get_facts(GAME, language="en"), {})
        (self.steam / "userdata/300003").mkdir()
        self.assertEqual(steam_local_facts.get_facts(GAME, language="en"), {})
        self.assertFalse(steam_local_facts.read_latest_screenshot_preview(GAME)["ok"])

    def test_the_layout_of_the_buttons_is_the_players_too(self):
        seen = []
        with mock.patch.object(steam_local_facts, "parse_steam_input_controls",
                               lambda text, language=None: seen.append(text) or ""):
            self.write(self.steam / f"userdata/{ANN}/config/controller_configs/apps/{GAME}/controller.vdf", b"ann")
            self.write(self.steam / f"userdata/{BOB}/config/controller_configs/apps/{GAME}/controller.vdf", b"bob")
            steam_local_facts.get_facts(GAME)
        self.assertEqual(seen, ["ann"])


class SaveTests(Device):
    def test_newest_skips_the_other_players_folder(self):
        for spelling in (str, lambda account: str(FIRST + account)):
            mine = self.write(self.top / "game" / spelling(ANN) / "a.sav", age=500)
            theirs = self.write(self.top / "game" / spelling(BOB) / "a.sav")
            stranger = self.write(self.top / "game" / "76561100000000000" / "a.sav", age=900)
            self.assertEqual(_common.newest([mine, theirs, stranger]), mine)
            self.assertEqual(_common.own_saves([mine, theirs, stranger]), [mine, stranger], "only known accounts are skipped")
            self.assertIsNone(_common.newest([theirs]))
            self.sign_in(BOB)
            self.assertEqual(_common.newest([mine, theirs]), theirs)
            self.sign_in(ANN)

    def test_steam_cloud_folders(self):
        for account in (ANN, BOB):
            self.write(self.steam / f"userdata/{account}/{GAME}/remote/save.dat")
        self.assertEqual(_common.steam_userdata(GAME, "remote"), [self.steam / f"userdata/{ANN}/{GAME}/remote"])
        self.sign_in(BOB)
        self.assertEqual(_common.steam_userdata(GAME, "remote"), [self.steam / f"userdata/{BOB}/{GAME}/remote"])

    def test_a_community_definition(self):
        data = self.top / "data"
        (data / "community_readers").mkdir(parents=True)
        base = {"version": 1, "format": "json", "facts": [{"id": "level", "label": {"en": "Level"}, "path": "level"}]}
        level = lambda: community_readers.read(GAME, data)["facts"][0]["value"]  # noqa: E731
        for spec, folder in (
                ({"root": "localappdata", "path": "Game/YOUR_STEAM_ID/save.json", "account_dir_wildcard": True},
                 lambda account: self.home / f"AppData/Local/Game/{FIRST + account}/save.json"),
                ({"root": "remote", "path": "save.json"},
                 lambda account: self.steam / f"userdata/{account}/{GAME}/remote/save.json")):
            (data / f"community_readers/{GAME}.json").write_text(json.dumps({**base, **spec}), encoding="utf-8")
            paths = {who: self.write(folder(who), json.dumps({"level": who}).encode()) for who in (BOB, ANN)}
            os.utime(paths[BOB].parent, (1_800_000_000, 1_800_000_000))
            self.assertEqual(level(), f"{ANN:,}", spec)
            self.sign_in(BOB)
            self.assertEqual(level(), f"{BOB:,}", spec)
            self.sign_in(ANN)

    def test_every_reader_with_an_account_folder(self):
        """The newest file of each game lies in the other player's folder; no reader may come back with it."""
        user = "pfx/drive_c/users/steamuser"
        both = {FIRST + ANN: 500, FIRST + BOB: 0}
        games = {
            god_of_war_ragnarok: (2322010, "Saved Games/God of War Ragnarok/{id}/GOWRSAVE00", "default_dirs"),
            horizon_forbidden_west: (2420110, "Documents/Horizon Forbidden West Complete Edition/{id}/slot.dat", "default_dirs"),
            the_last_of_us_part_ii: (2531310, "Documents/The Last of Us Part II/{id}/savedata/SAVEFILE00A/USR-DATA", "default_dirs"),
            life_is_strange_2: (532210, "AppData/Local/Dontnod/{id}/LIS2/Saved/SaveGames/GameSave_Slot0.sav", "default_dirs"),
            uncharted_lot: (1659420, "Saved Games/Uncharted Legacy of Thieves Collection/users/{id}/1/saves/a.save", "default_dirs"),
        }
        for module, (appid, path, lister) in games.items():
            for account, age in both.items():
                self.write(self.prefix / str(appid) / user / path.format(id=account), age=age)
            with mock.patch.object(module, "documents_dirs", lambda: [], create=True):    # not the Documents of whoever runs the test
                found = getattr(module, lister)()
            self.assertTrue(found, module.__name__)
            self.assertTrue(all(str(FIRST + ANN) in str(p) for p in found), (module.__name__, found))

    def test_a_reader_that_forgets_is_stopped_at_the_door(self):
        theirs = self.write(self.top / "game" / str(FIRST + BOB) / "a.sav")
        mine = self.write(self.top / "game" / str(FIRST + ANN) / "a.sav")
        card = {**_common.empty(), "facts": [{"icon": "", "label": "Level", "value": "9"}]}
        with mock.patch.object(reader_sandbox, "status", lambda: {"sandboxed": False}):
            with mock.patch.object(reader_sandbox, "_in_process", lambda slug: {**card, "source_path": str(theirs)}):
                got = reader_sandbox.read_card("celeste")
                self.assertEqual((got["facts"], got.get("source_path")), ([], None))
                self.assertIsNone(deck_saves.read(504230, self.top / "data"))
            with mock.patch.object(reader_sandbox, "_in_process", lambda slug: {**card, "source_path": str(mine)}):
                self.assertEqual(reader_sandbox.read_card("celeste")["facts"], card["facts"])

    @unittest.skipIf(os.name == "nt", "the sandbox exists on Linux")
    def test_the_sandbox_child_is_told_whom_to_skip(self):
        if not reader_sandbox.status()["sandboxed"]:
            self.skipTest("no working bwrap")
        user = self.prefix / "1659420/pfx/drive_c/users/steamuser/Saved Games/Uncharted Legacy of Thieves Collection/users"
        for account, age in ((ANN, 500), (BOB, 0)):
            self.write(user / f"{account}/1/saves/a.save", age=age)
        answer = types.SimpleNamespace(stdout=b"null", stderr=b"", returncode=0)
        with mock.patch.object(reader_sandbox, "sandbox_exec", return_value=answer) as run:
            reader_sandbox.read_card("uncharted_lot", 1659420)
        self.assertEqual(run.call_args[0][3]["CONTINUE_OTHER_ACCOUNTS"], ",".join(sorted((str(BOB), str(FIRST + BOB)))))


class FilesTests(Device):
    def test_a_save_request_never_contains_the_other_players_save(self):
        import save_request_bundle
        # Discovery requires the actual installed title to identify Documents/Game.
        self.write(self.steam / f'steamapps/appmanifest_{GAME}.acf',
                   f'"AppState" {{ "appid" "{GAME}" "name" "Game" }}'.encode())
        for account in (ANN, BOB):
            self.write(self.steam / f"userdata/{account}/{GAME}/remote/save.dat", str(account).encode())
            self.write(self.prefix / f"{GAME}/pfx/drive_c/users/steamuser/Documents/Game/{FIRST + account}/slot.dat",
                       str(FIRST + account).encode())
        self.write(self.prefix / f"{GAME}/pfx/drive_c/users/steamuser/Documents/Game/shared.dat", b"shared")
        (self.top / "out").mkdir()
        with mock.patch.object(save_request_bundle, "is_windows", lambda: False):
            save_request_bundle.collect_bundle(GAME, out=self.top / "out", libraries=[self.steam], home=self.home)
        import zipfile
        with zipfile.ZipFile(next((self.top / "out").rglob("*.zip"))) as archive:
            saves = {archive.read(name) for name in archive.namelist() if name.startswith("saves/")}
        self.assertEqual(saves, {str(ANN).encode(), str(FIRST + ANN).encode(), b"shared"})

    def test_backgrounds_come_from_the_players_own_recordings(self):
        import standalone_media
        for account in (ANN, BOB):
            self.write(self.steam / f"userdata/{account}/gamerecordings/clips/clip_{GAME}_20260101_120000/video.mp4")
        manager = standalone_media.MediaManager.__new__(standalone_media.MediaManager)
        manager.now = lambda: 1_790_000_000 + 10 ** 6
        with mock.patch.object(standalone_media.MediaManager, "_steam_roots", staticmethod(lambda: [self.steam])):
            self.assertEqual([p.parts[-5] for p in manager.recording_candidates(GAME)], [str(ANN)])
            (self.steam / "config/loginusers.vdf").unlink()
            self.assertEqual(len(manager.recording_candidates(GAME)), 2)


class SessionTests(Device):
    def recap(self, minutes, **more):
        return session_delta.observe_and_recap(self.top / "data", GAME, playtime_min=minutes, now=1000.0 + minutes,
                                               player=steam_account.tag([self.steam]), **more)

    def test_the_last_session_is_the_players_own(self):
        self.assertEqual(self.recap(60), "")
        self.sign_in(BOB)
        self.assertEqual(self.recap(6000), "", "not 99 hours played since Ann looked at the page")
        self.assertIn("30", self.recap(6030))
        self.sign_in(ANN)
        self.assertIn("20", self.recap(80), "Ann's own snapshot is still there")
        stored = json.loads((self.top / "data/last_seen_cards.json").read_text("utf-8"))
        self.assertEqual(len(stored), 2)
        self.assertFalse([key for key in stored if str(ANN) in key or str(BOB) in key])

    def test_one_account_keeps_the_snapshots_it_has(self):
        self.logins(login(ANN, timestamp=5))
        self.recap(60)
        self.assertEqual(list(json.loads((self.top / "data/last_seen_cards.json").read_text("utf-8"))), [str(GAME)])
        self.assertIn("40", self.recap(100))

    def test_a_strange_name_is_not_stored(self):
        for player in ("x", "../a", "A" * 12, "0" * 11):
            self.assertEqual(session_delta.observe_and_recap(self.top / "data", GAME, playtime_min=5, player=player), "")
        self.assertFalse((self.top / "data/last_seen_cards.json").exists())


class SlotTests(Device):
    """"Where from → where to" compares only two moments of one playthrough."""
    HOUR = 3600

    def seen(self, place, hours=None, slot="a" * 12, minutes=None, at=0, wall_at=None, **more):
        return session_delta.observe_and_recap(
            self.top / "data", GAME, place=place, slot=slot, save_seconds=None if hours is None else hours * self.HOUR,
            playtime_min=minutes, observed_at=1000.0 + at * self.HOUR,
            now=1000.0 + (at if wall_at is None else wall_at) * self.HOUR, **more)

    def test_one_playthrough_in_a_file_per_save(self):
        self.seen("Caves", 5, "a" * 12, 300, run_id="profile_a")
        self.assertIn("Caves → Harbour", self.seen("Harbour", 6, "b" * 12, 360, at=30, run_id="profile_a"))
        self.assertIn("Harbour → Tower", self.seen("Tower", 6.9, "a" * 12, 410, at=60, run_id="profile_a"))

    def test_another_slot_a_new_game_and_an_old_save(self):
        for hours in (0.1, 4.9, 9):   # a new game, an older save, somebody's longer playthrough
            with self.subTest(hours=hours):
                (self.top / "data/last_seen_cards.json").unlink(missing_ok=True)
                self.seen("Caves", 5, "a" * 12, 300)
                recap = self.seen("Village", hours, "b" * 12, 360, at=30)
                self.assertIn("+", recap)
                self.assertNotIn("Caves", recap)
                self.assertIn("Village → Market", self.seen("Market", hours + 1, "b" * 12, 420, at=60))

    def test_a_game_that_steam_does_not_count(self):
        self.seen("Caves", 5, "a" * 12)
        self.assertEqual(self.seen("Village", 0.2, "b" * 12, at=30), "")
        self.assertIn("Village → Market", self.seen("Market", 1, "b" * 12, at=60))
        self.assertEqual(self.seen("Ruins", 30, "b" * 12, at=61), "", "29 hours cannot pass in one")

    def test_a_save_without_a_clock_is_the_same_only_in_the_same_file(self):
        self.seen("Caves", minutes=300)
        self.assertIn("Caves → Harbour", self.seen("Harbour", minutes=360, at=30))
        recap = self.seen("Village", slot="b" * 12, minutes=420, at=60)
        self.assertIn("+", recap)
        self.assertNotIn("→", recap)

    def test_steam_writes_the_hours_later_than_the_game_saves(self):
        self.seen("Caves", 5, "a" * 12, 300, run_id="profile_a")
        self.assertEqual(self.seen("Harbour", 7, "b" * 12, 300, at=30, run_id="profile_a"), "")
        self.assertIn("Caves → Harbour", self.seen("Harbour", 7, "b" * 12, 420, at=30, run_id="profile_a"))

    def test_the_line_goes_when_an_older_save_comes_back(self):
        self.seen("Caves", 5, minutes=300)
        self.assertIn("Caves → Harbour", self.seen("Harbour", 6, minutes=360, at=30))
        self.assertIn("Caves → Harbour", self.seen("Harbour", 6, minutes=360, at=30), "looking again changes nothing")
        recap = self.seen("Caves", 5, minutes=360, at=0, wall_at=31)   # Old save, advancing wall clock.
        self.assertIn("+", recap)
        self.assertNotIn("→", recap)

    def test_an_unreadable_save_does_not_break_the_chain(self):
        self.seen("Caves", 5, "a" * 12, 300, run_id="profile_a")
        self.seen("", None, "", 360, at=30)
        self.assertIn("Caves → Harbour", self.seen("Harbour", 6.5, "b" * 12, 400, at=31, run_id="profile_a"))

    def test_the_card_passes_what_identifies_the_save(self):
        path = self.top / "Save" / "slot1.dat"
        card = {**_common.empty(), "place": "Caves", "source_path": str(path), "play_seconds": 60.0}
        with mock.patch.object(reader_sandbox, "read_card", lambda slug, appid=None: card):
            save = deck_saves.read(504230, self.top / "data")["save"]
        self.assertEqual(save["play_seconds"], 60.0)
        self.assertRegex(save["slot"], r"\A[0-9a-f]{12}\Z")
        self.assertNotIn("slot1", json.dumps(save))


if __name__ == "__main__":
    unittest.main()
