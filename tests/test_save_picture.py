"""The picture a game keeps next to its save: what is accepted, copied, dropped and shown on the card."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / 'plugin/py_modules'
if str(MODULES) not in sys.path:
    sys.path.insert(0, str(MODULES))

import card_layout  # noqa: E402
import deck_saves  # noqa: E402
import reader_sandbox  # noqa: E402
import save_picture  # noqa: E402
from standalone_media import MediaManager  # noqa: E402

JPG = b'\xff\xd8\xff\xe0' + b'jpeg' * 60 + b'\xff\xd9'
PNG = b'\x89PNG\r\n\x1a\n' + b'png0' * 60
WEBP = b'RIFF\x10\x00\x00\x00WEBPVP8 ' + b'webp' * 60
APP = 362680
TIME = 1_700_000_000


@pytest.fixture
def place(tmp_path):
    folder, data = tmp_path / 'game', tmp_path / 'data'
    folder.mkdir()
    data.mkdir()
    save = folder / 'FranBow_0.save'
    save.write_bytes(b'save')
    os.utime(save, (TIME, TIME))

    def picture(raw=JPG, name='FranBow_0.jpg', at=TIME):
        path = folder / name
        path.write_bytes(raw)
        os.utime(path, (at, at))
        return path

    def publish(path, source=save, appid=APP):
        return save_picture.publish(None if path is None else str(path), source and str(source), appid, str(data))

    def cached():
        media = data / 'media'
        return sorted(p.name for p in media.iterdir()) if media.is_dir() else []

    return types.SimpleNamespace(folder=folder, data=data, save=save, picture=picture, publish=publish, cached=cached)


@pytest.mark.parametrize('raw, name, copy', [
    (JPG, 'FranBow_0.jpg', '362680_save.jpg'), (JPG, 'shot.JPEG', '362680_save.jpg'),
    (PNG, 'screenshot.png', '362680_save.png'), (WEBP, 'shot.webp', '362680_save.webp')])
def test_accepted_picture_is_copied_with_its_time(place, raw, name, copy):
    source = place.picture(raw, name)
    assert place.publish(source) == f'media/{copy}?v={TIME * 1000}'
    assert place.cached() == [copy]
    assert (place.data / 'media' / copy).read_bytes() == raw == source.read_bytes()
    assert int((place.data / 'media' / copy).stat().st_mtime) == TIME


@pytest.mark.parametrize('raw, name', [
    (PNG, 'FranBow_0.jpg'), (JPG, 'FranBow_0.png'), (b'<svg onload=1>', 'FranBow_0.svg'), (b'<html>', 'FranBow_0.jpg'),
    (b'GIF89a' + b'x' * 40, 'FranBow_0.gif'), (JPG, 'FranBow_0'), (b'', 'FranBow_0.jpg')])
def test_anything_else_is_refused(place, raw, name):
    assert place.publish(place.picture(raw, name)) is None
    assert place.cached() == []


def test_huge_file_is_refused(place, monkeypatch):
    monkeypatch.setattr(save_picture, 'MAX_BYTES', len(JPG))
    assert place.publish(place.picture()) is not None
    refused = place.publish(place.picture(JPG + b'0'))
    assert refused is None and place.cached() == []


def test_only_the_folder_of_the_save(place, tmp_path):
    outside = tmp_path / 'private.jpg'
    outside.write_bytes(JPG)
    os.utime(outside, (TIME, TIME))
    for path in (outside, place.folder / '..' / 'private.jpg', 'FranBow_0.jpg', '', None, place.folder, 5):
        assert place.publish(path) is None
    good = place.picture()
    assert place.publish(good, source=None) is None
    assert place.publish(good, source=tmp_path / 'other' / 'FranBow_0.save') is None
    assert place.publish(good, appid='x') is None
    assert save_picture.publish(str(good), str(place.save), APP, None) is None


def test_link_is_refused(place, tmp_path):
    target = tmp_path / 'private.jpg'
    target.write_bytes(JPG)
    os.utime(target, (TIME, TIME))
    link = place.folder / 'FranBow_0.jpg'
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip('host does not permit symlinks')
    assert place.publish(link) is None


def test_picture_of_another_save_is_refused(place):
    limit = save_picture.SAME_SAVE_SECONDS
    for shift, taken in ((0, True), (limit, True), (-limit, True), (limit + 5, False), (-limit - 5, False)):
        assert bool(place.publish(place.picture(at=TIME + shift))) is taken, shift


def test_new_save_replaces_the_copy_and_its_address(place):
    first = place.publish(place.picture())
    os.utime(place.save, (TIME + 900, TIME + 900))
    second = place.publish(place.picture(JPG + b'2', at=TIME + 900))
    assert first != second and place.cached() == ['362680_save.jpg']
    assert (place.data / 'media/362680_save.jpg').read_bytes() == JPG + b'2'
    # the game changed the format: one copy per game
    assert place.publish(place.picture(PNG, 'FranBow_0.png', at=TIME + 900)).startswith('media/362680_save.png')
    assert place.cached() == ['362680_save.png']


def test_unchanged_picture_is_not_written_again(place, monkeypatch):
    source = place.picture()
    address = place.publish(source)
    monkeypatch.setattr(save_picture, '_copy', lambda *a: pytest.fail('copied again'))
    assert place.publish(source) == address


def test_copy_goes_away_with_the_picture_and_never_touches_other_games(place):
    place.publish(place.picture())
    for name in ('1091500_save.png', '362680_steam.mp4', '36268_save.jpg'):
        (place.data / 'media' / name).write_bytes(b'x')
    (place.folder / 'FranBow_0.jpg').unlink()
    assert place.publish(place.folder / 'FranBow_0.jpg') is None
    assert place.cached() == ['1091500_save.png', '362680_steam.mp4', '36268_save.jpg']


def test_half_written_picture_leaves_nothing(place, monkeypatch):
    source = place.picture()
    monkeypatch.setattr(save_picture, 'bounded_read_bytes', lambda *a, **k: JPG[:20])   # the game writes it right now
    assert place.publish(source) is None and place.cached() == []


def test_failed_write_leaves_no_part_file(place, monkeypatch):
    monkeypatch.setattr(save_picture.os, 'replace', lambda *a: (_ for _ in ()).throw(PermissionError()))
    assert place.publish(place.picture()) is None and place.cached() == []


def test_sandbox_passes_the_name_only_as_text():
    assert reader_sandbox.validate_card({'save_picture': '/x/a.jpg'})['save_picture'] == '/x/a.jpg'
    for value in (5, ['a.jpg'], {'path': 'a.jpg'}, None):
        assert reader_sandbox.validate_card({'save_picture': value})['save_picture'] is None


def card_of(monkeypatch, place, picture, appid=APP):
    raw = {'place': 'My Sober Day', 'chapter': 'Chapter 1', 'progress': {'room': 'Franroom'}, 'unproven': [],
           'facts': [{'id': 'purse', 'label': 'In the purse', 'value': 'Golden hook'}],
           'observed_at': float(TIME), 'source_path': str(place.save), 'save_picture': picture and str(picture)}
    monkeypatch.setattr(reader_sandbox, 'read_card', lambda slug, app: json.loads(json.dumps(raw)))
    return deck_saves.read(appid, str(place.data))


def test_reader_picture_becomes_the_shot(place, monkeypatch):
    got = card_of(monkeypatch, place, place.picture())
    assert got['shot'] == f'media/362680_save.jpg?v={TIME * 1000}' and got['save']['chapter'] == 'Chapter 1'
    assert str(place.folder) not in json.dumps(got)
    assert card_of(monkeypatch, place, None)['shot'] is None and place.cached() == []


def test_switched_off_picture_is_not_on_the_card(tmp_path):
    card = {'facts': [], 'media': {'shot': 'media/362680_save.jpg?v=1', 'logo': 'l'}}
    card_layout.set_game_layout(tmp_path, APP, {'sections': {'screenshot': False}})
    result = card_layout.apply_card_layout(card, APP, tmp_path)
    assert not result['media'].get('shot') and result['media']['logo'] == 'l'


def test_every_registered_reader_is_in_the_package():
    shipped = {p.stem for p in (MODULES / 'ddsaves').glob('*.py')}
    named = {appid: fn.slug for appid, fn in deck_saves.READERS.items() if hasattr(fn, 'slug')}
    assert len(named) > 30 and set(named.values()) <= shipped
    for appid in (2950340, 245280, 1689620):   # LEGO Harry Potter, ENSLAVED, BLEACH: not in the public package
        assert appid not in deck_saves.READERS


# ---- media cache --------------------------------------------------------------------------------------------------

def fill(media, names, age=0):
    media.mkdir(parents=True, exist_ok=True)
    for name in names:
        (media / name).write_bytes(b'x' * 1000)
        os.utime(media / name, (TIME - age, TIME - age))


def test_save_pictures_neither_count_as_games_nor_push_backgrounds_out(tmp_path):
    media = tmp_path / 'media'
    fill(media, ['10_steam.mp4', '20_steam.mp4'], age=5000)
    fill(media, ['362680_save.jpg', '1091500_save.png', '10_save.webp'])
    manager = MediaManager(str(tmp_path))
    manager._max_games = 2
    assert manager.status()['cached_games'] == 2
    assert manager.enforce_limit(2)['removed_games'] == 0
    manager._max_games = 1
    assert manager.enforce_limit(2)['removed_games'] == 1
    assert len([p for p in media.iterdir() if p.name.endswith('_steam.mp4')]) == 1
    assert {'362680_save.jpg', '1091500_save.png', '10_save.webp'} <= {p.name for p in media.iterdir()}
    assert manager.clear()['ok'] and not list(media.iterdir())   # «Clear cache» removes them; the next card copies again


# ---- the whole card -----------------------------------------------------------------------------------------------

@pytest.fixture
def plugin(tmp_path, monkeypatch):
    decky = types.ModuleType('decky')
    decky.DECKY_PLUGIN_RUNTIME_DIR = str(tmp_path)
    decky.logger = types.SimpleNamespace(warning=lambda *a: None, info=lambda *a: None)
    monkeypatch.setitem(sys.modules, 'decky', decky)
    hltb = types.ModuleType('hltb')
    hltb.HLTB = type('HLTB', (), {})
    monkeypatch.setitem(sys.modules, 'hltb', hltb)
    spec = importlib.util.spec_from_file_location('_picture_main', ROOT / 'plugin/main.py')
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    monkeypatch.setattr(main.Plugin, '_is_standalone', lambda self: True)
    instance = main.Plugin()
    instance._apply_icons = lambda *args: None
    instance._media = lambda: types.SimpleNamespace(media_for=lambda *args: {})
    return instance


@pytest.mark.parametrize('own', [True, False])
def test_an_old_steam_screenshot_does_not_stand_beside_the_save_picture(plugin, monkeypatch, own):
    import steam_local_facts

    async def save(*_):
        return {'save': {'place': 'My Sober Day', 'chapter': 'Chapter 1', 'observed_at': 1, 'progress': {}}, 'facts': [],
                'sub': '', 'detail': '', 'shot': 'media/362680_save.jpg?v=1' if own else None}

    asked = []
    plugin._read_card_save = save
    monkeypatch.setattr(steam_local_facts, 'get_facts', lambda *a, **k: {'screenshot_path': 'x', 'has_screenshot': True,
                                                                          'playtime_minutes': 5})
    monkeypatch.setattr(steam_local_facts, 'read_latest_screenshot_preview',
                        lambda *a, **k: asked.append(a) or None)
    card = asyncio.run(plugin.get_card(APP, 'Fran Bow'))
    assert card['media'].get('shot') == ('media/362680_save.jpg?v=1' if own else None)
    assert card['block']['title'] == 'My Sober Day'
    assert bool(asked) is not own
