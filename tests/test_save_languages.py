"""A save may hold text in the language the game is played in: such a card must not depend on one language."""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))

from ddsaves import horizon_forbidden_west, uncharted_lot  # noqa: E402


@pytest.mark.parametrize('value', [99.94, 99.95, 99.96, 99.999, 100.0, 112.0])
def test_security_raw_completion_never_rounds_up_early(tmp_path, monkeypatch, value):
    from ddsaves import _common, hollow_knight, spider_man_2 as sm
    monkeypatch.setenv('CONTINUE_LANG', 'en')
    path = tmp_path / 'synthetic.save'
    path.write_bytes(b'fixture')
    hk = hollow_knight._card({'completionPercentage': value}, path)
    assert hk['progress']['completion'] == value
    expected = _common.percent(value)
    assert next(f['value'] for f in hk['facts'] if f['id'] == 'completion') == expected
    monkeypatch.setattr(sm, 'tables', lambda: {'missions': {}, 'districts': [], 'meta': {'mission_graph_asset': '0', 'difficulty': {}}})
    monkeypatch.setattr(sm, 'save_systems', lambda _: {
        'ObjectiveSystem': {'SystemData': {'Obj': {}}, 'GraphDataTable': {'0': {'NodeDataTable': {}, 'GraphAsset': 0}}},
        'CollectibleSystemGame': {'TypeSaveData': {}}, 'HeroSystem': {}, 'SaveFile': {'GamePercent': value / 100}, 'DifficultySystem': {}})
    card = sm.read(path)
    assert card['progress']['game_percent'] == pytest.approx(value)
    assert card['facts'][0]['value'] == expected
    if value < 100:
        assert expected != '100%'


@pytest.mark.parametrize('language', ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'])
def test_security_positive_builtin_fact_sources(tmp_path, monkeypatch, language):
    from ddsaves import inscryption, sally_face
    monkeypatch.setenv('CONTINUE_LANG', language)
    path = tmp_path / 'fixture.save'
    path.write_bytes(b'fixture')
    table = __import__('json').loads(sally_face.TABLE.read_text(encoding='utf-8'))
    scene_id, scene = next((k, v) for k, v in table['scenes'].items() if v.get('episode'))
    state = {'scene_id': int(scene_id), 'scene_name': scene['name'],
             'inventory': [{'id': int(next(iter(table['items']))), 'quantity': 1}]}
    monkeypatch.setattr(sally_face.reader, 'dump', lambda _: {'progress': state, 'profile': {'linked_variables': {'24': '0'}}})
    sally = sally_face.read(path)
    run = {'playerLives': 2, 'maxPlayerLives': 3, 'currency': 4, 'playerDeck': {'cardIds': []}}
    data = {inscryption.T['ascension_flag']: True, 'ascensionData': {'currentRun': run, 'challengeLevel': 2,
            'conqueredChallenges': [next(iter(inscryption.CHALLENGES))],
            'conqueredStarterDecks': [next(iter(inscryption.STARTER_DECKS))],
            'stats': {'allTimeStats': [{'type': int(key), 'value': 2} for key, meta in inscryption.T['stat_types'].items()
                                     if meta['enum_name'] in ('Victories', 'MostDamageDealt')]}}}
    cards = [sally, inscryption._read_data(data, {}, path),
             uncharted(tmp_path, 'Fixture chapter', '18% Complete (2 hr 1 min)', 'Collected 2 Treasures')]
    assert 'place' in sally['proven']
    for card in cards:
        assert card['facts']
        for fact in card['facts']:
            sources = card.get('fact_sources', {})
            assert sources.get(fact['id']) in card['proven'], fact
            for group in fact.get('groups', []):
                for counter in group.get('people', []):
                    assert sources.get(counter['key']) in card['proven'], counter


def test_security_sally_locked_goals_do_not_reveal_names(tmp_path, monkeypatch):
    import json
    from ddsaves import sally_face
    path = tmp_path / 'fixture.save'
    path.write_bytes(b'fixture')
    table = json.loads(sally_face.TABLE.read_text(encoding='utf-8'))
    scene_id, scene = next((k, v) for k, v in table['scenes'].items() if v.get('episode'))
    state = {'scene_id': int(scene_id), 'scene_name': scene['name'], 'inventory': []}
    monkeypatch.setattr(sally_face.reader, 'dump', lambda _: {'progress': state, 'profile': {'linked_variables': {'24': '0'}}})
    card = sally_face.read(path)
    assert card['progress']['episode_achievements_left_count'] > 0
    assert not card['progress']['episode_achievements_left']


@pytest.mark.parametrize('language,expected', [
    ('en', '7 December 2026'), ('ru', '7 декабря 2026'), ('uk', '7 грудня 2026'),
    ('de', '7 Dezember 2026'), ('es', '7 diciembre 2026'), ('pt-br', '7 dezembro 2026'),
    ('zh-cn', '2026年12月7日')])
def test_security_chinese_date_order(monkeypatch, language, expected):
    import time
    import ui_i18n
    monkeypatch.setenv('CONTINUE_LANG', language)
    stamp = time.mktime((2026, 12, 7, 12, 0, 0, 0, 0, -1))
    assert ui_i18n.date_text(stamp) == expected
    assert expected in ui_i18n.authored_value('Сохранение от 7 декабря 2026')
    if language == 'zh-cn':
        assert ui_i18n._translated_date('7 декабря') == '12月7日'


def uncharted(folder, *lines, minutes=121):
    raw = bytearray(0xA20)
    raw[:4] = bytes.fromhex("91ea0000")
    text = "\n".join(lines).encode("utf-8")
    raw[0x108:0x108 + len(text)] = text
    struct.pack_into("<I", raw, 0x9F0, minutes * 60000)
    path = folder / "W.save"
    path.write_bytes(raw)
    return uncharted_lot.read(path)


@pytest.mark.parametrize("lines,minutes,title", [
    (("5. Hector Alcázar", "18% Complete (2 hr 1 min)", "Collected 2 Treasures"), 121, "5. Hector Alcázar"),
    (("5. Гектор Алькасар", "18% Завершено (2 ч. 1 мин.)", "Найдено сокровищ: 2"), 121, "5. Hector Alcázar"),
    (("5. Kapitel fünf", "18 % abgeschlossen (2 Std. 1 Min.)", "2 Schätze gefunden"), 121, "5. Kapitel fünf"),
    (("5. Beşinci bölüm", "%18 Tamamlandı (2 sa 1 dk)", "2 Hazine Toplandı"), 121, "5. Beşinci bölüm"),
    (("5. Kapitel fünf", "18 % abgeschlossen (45 Min.)", "2 Schätze gefunden"), 45, "5. Kapitel fünf"),
])
def test_uncharted_in_any_language(tmp_path, monkeypatch, lines, minutes, title):
    monkeypatch.setenv("CONTINUE_LANG", "en")
    out = uncharted(tmp_path, *lines, minutes=minutes)
    assert out["chapter"] == title
    assert out["progress"]["completion_percent"] == 18
    assert out["progress"]["treasures_collected"] == 2
    assert out["progress"]["play_time_minutes"] == minutes


@pytest.mark.parametrize("lines", [
    ("5. Hector Alcázar", "18% Complete (3 hr 1 min)", "Collected 2 Treasures"),       # not the time of the file
    ("5. Hector Alcázar", "118% Complete (2 hr 1 min)", "Collected 2 Treasures"),
    ("5. Hector Alcázar", "18% Complete (2 hr 1 min)", "Collected 2 of 9 Treasures"),  # not the text we know
    ("5. Hector Alcázar", "18% Complete (2 hr 1 min)"),
    ("", "18% Complete (2 hr 1 min)", "Collected 2 Treasures"),
])
def test_uncharted_shows_nothing_it_is_not_sure_of(tmp_path, lines):
    assert uncharted(tmp_path, *lines)["facts"] == []


@pytest.mark.parametrize("caption,level", [
    ("The Broken Sky - Level 11 - 02:58:46", 11),
    ("Сломанные небеса - 11-й уровень - 02:58:46", 11),
    ("Der zerbrochene Himmel - Stufe 11 - 02:58:46", 11),
    ("破碎的天空 - 11级 - 02:58:46", 11),
    ("The Broken Sky - Level - 02:58:46", None),
])
def test_horizon_in_any_language(tmp_path, caption, level):
    image = b"\0" * 16
    body = bytearray(0x194)
    text = caption.encode("utf-8")
    body[0x14:0x14 + len(text)] = text
    size = horizon_forbidden_west.HEADER_SIZE
    raw = body.ljust(size, b"\0")
    struct.pack_into("<4sIIII", raw, 0, b"GGDS", 1, horizon_forbidden_west.SAVE_TYPE_ID, 0, len(image))
    path = tmp_path / "manualsave0.dat"
    path.write_bytes(bytes(raw) + image)
    out = horizon_forbidden_west.read(path)
    assert out["chapter"] == caption.split(" - ")[0]
    assert out["progress"].get("aloy_level") == level
    assert out["progress"]["play_time_seconds"] == 10726
